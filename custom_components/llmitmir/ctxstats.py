"""Monitoring der Kontextauslastung: wie voll der Kontext der Modelle im Alltag ist und wie oft gekürzt wird.

Bei jedem Modellaufruf eines Laufs (Chat, Code, geplante Aufgabe, Teilaufgabe) zählt LLMitMir, wie voll der Kontext
war: Tokens der Anfrage plus Antwort im Verhältnis zur Kontextgröße, mit der LLMitMir für das Modell rechnet
(``ctxlimit.effective``). Dazu, ob der Verlauf gekürzt wurde, ob der Server „zu lang“ gemeldet hat und ob statt älterer
Nachrichten eine Zusammenfassung mitging. Am Ende eines Laufs zählt zusätzlich der höchste Stand des Laufs, damit lange
Läufe mit vielen Schritten das Bild nicht verzerren.

Gespeichert werden **nur Zähler**: je Tag, Modell und Art des Laufs eine Verteilung in 10-%-Stufen und ein paar Summen.
Keine Inhalte, keine Chat-IDs, keine Personen (Entscheidung im MR: für die Frage „passt der Regler, sind die Modelle
zu klein?“ reicht das Modell; ein Personenbezug wäre eine Leistungskontrolle ohne Nutzen für die Einstellung).

Ab 60–70 % Füllung werden Modelle nach Erfahrung des Nutzers merklich schlechter („wird dümmer“-Bereich); die Schwelle
stellt der Admin ein (``clean_config``). Das Modul kennt Home Assistant nicht, damit ``tests/`` es prüfen kann.
"""
from __future__ import annotations

from typing import Any

STEP = 10                  # Breite einer Stufe in Prozent
BUCKETS = 11               # 0–10 %, 10–20 %, …, 90–100 %, ab 100 % (über der Grenze: der Server hätte abgelehnt)
HIGH = 80                  # ab hier warnt auch das Eingabefeld (composer.ts)
WARN_DEFAULT = 60          # „wird dümmer“ ab hier (Nutzer, 30.11.2026)
WARN_CHOICES = (50, 60, 70)
# Lange Chats zusammenfassen (ADR 0017): ab dieser Füllung. Claude Code (~83 %), Codex und Cursor (90 %), Roo Code
# (100 %) fassen später zusammen, alle mit großen Fenstern und eigenem Puffer für die Antwort. LLMitMir kürzt je nach
# Modell ab 75–90 % (modelswitch.budget_share) und fasst mindestens 5 Punkte davor zusammen (compact_pct) – kleine
# Modelle also früher. 80 % seit 01.12.2026 (Nutzer: „ein bisschen höher“), vorher 70 %.
COMPACT_DEFAULT = 80
COMPACT_CHOICES = (60, 65, 70, 75, 80, 85)
COMPACT_OLD_DEFAULT = 70   # bis 01.12.2026 gespeichert, auch ohne bewusste Wahl → gilt als „Standard“
CONFIG_V = 2               # Format der Einstellung: ab 2 heißt compact_at None „Standard“, eine Zahl ist gewählt
KEEP_DAYS = 400            # so lange bleiben die Tageszähler (danach stündlich gelöscht)
RANGES = (1, 7, 30, 90, 365)

LOCAL, EXTERNAL = "local", "external"   # Hauptanbieter (lokale Modelle, z. B. SAIA) bzw. externe Modelle
KINDS = ("chat", "code", "task", "sub")  # Chat, Code-Session, geplante Aufgabe/Kachel, Teilaufgabe (Unterchat)
# Zusammenfassung beim Modellwechsel (ADR 0010), bei langem Chat (ADR 0017) bzw. von Hand („Session zusammenfassen“)
SUMMARY_KINDS = ("switch", "auto", "manual")


# ------------------------------------------------------------------ messen
def fill(tokens: Any, size: Any) -> float:
    """Füllung in Prozent (0, wenn die Kontextgröße unbekannt ist)."""
    try:
        t, s = float(tokens or 0), float(size or 0)
    except (TypeError, ValueError):
        return 0.0
    return max(0.0, t * 100 / s) if s > 0 else 0.0


def bucket(pct: float) -> int:
    """Stufe zu einer Füllung: 0 = unter 10 %, 9 = 90–100 %, 10 = ab 100 %."""
    if pct >= 100:
        return BUCKETS - 1
    return max(0, min(BUCKETS - 2, int(pct // STEP)))


def kind_of(chat_kind: str, is_sub: bool, task: bool) -> str:
    """Art des Laufs für die Auswertung."""
    if is_sub:
        return "sub"
    if task:
        return "task"
    return "code" if chat_kind == "code" else "chat"


def _entry(data: dict, day: str, model: str, cls: str, kind: str) -> dict:
    days = data.setdefault("days", {})
    m = days.setdefault(str(day), {}).setdefault(str(model or "?"), {})
    e = m.setdefault(kind if kind in KINDS else "chat", {})
    e.setdefault("cls", cls if cls in (LOCAL, EXTERNAL) else LOCAL)
    for k in ("n", "sum", "max", "cut", "drop", "retry", "sumu", "runs", "rcut"):
        e.setdefault(k, 0)
    e.setdefault("b", [0] * BUCKETS)
    e.setdefault("rb", [0] * BUCKETS)
    e.setdefault("summ", {})
    return e


def record_call(data: dict, day: str, model: str, cls: str, kind: str, pct: float, *, shortened: int = 0,
                dropped: int = 0, retried: bool = False, summary_used: bool = False) -> None:
    """Einen Modellaufruf zählen. ``shortened``/``dropped``: alte Werkzeugergebnisse gekürzt bzw. Nachrichten
    weggelassen (``agent._fit_context``), ``retried``: der Server hatte „zu lang“ gemeldet, ``summary_used``: eine
    Zusammenfassung ging statt älterer Nachrichten mit."""
    e = _entry(data, day, model, cls, kind)
    pct = max(0.0, float(pct or 0))
    e["n"] += 1
    e["b"][bucket(pct)] += 1
    e["sum"] = round(e["sum"] + pct, 1)
    e["max"] = max(e["max"], round(pct, 1))
    if shortened or dropped:
        e["cut"] += 1
    if dropped:
        e["drop"] += 1
    if retried:
        e["retry"] += 1
    if summary_used:
        e["sumu"] += 1


def record_run(data: dict, day: str, model: str, cls: str, kind: str, peak: float, cut: bool) -> None:
    """Ende eines Laufs: höchster Stand des Laufs und ob er irgendwo gekürzt wurde."""
    e = _entry(data, day, model, cls, kind)
    e["runs"] += 1
    e["rb"][bucket(max(0.0, float(peak or 0)))] += 1
    if cut:
        e["rcut"] += 1


def record_summary(data: dict, day: str, model: str, cls: str, kind: str, why: str) -> None:
    """Eine Zusammenfassung ist entstanden (für das Modell, das danach weiterarbeitet)."""
    e = _entry(data, day, model, cls, kind)
    why = why if why in SUMMARY_KINDS else "auto"
    e["summ"][why] = int(e["summ"].get(why) or 0) + 1


def prune(data: dict, oldest_day: str) -> bool:
    """Tage vor ``oldest_day`` (JJJJ-MM-TT) löschen. True, wenn sich etwas geändert hat."""
    days = data.get("days") or {}
    old = [d for d in days if d < oldest_day]
    for d in old:
        days.pop(d, None)
    return bool(old)


# ------------------------------------------------------------------ auswerten
def _add(a: list[int], b: list[int]) -> None:
    for i, v in enumerate(b[:len(a)]):
        a[i] += int(v or 0)


def _sum_from(dist: list[int], pct: int) -> int:
    return sum(dist[min(BUCKETS - 1, max(0, pct // STEP)):])


def quantile(dist: list[int], q: float) -> int | None:
    """Untere Grenze der Stufe, in der das Quantil ``q`` liegt (z. B. 40 für „40–50 %“), None ohne Werte."""
    total = sum(dist)
    if total <= 0:
        return None
    need, acc = q * total, 0
    for i, v in enumerate(dist):
        acc += v
        if acc >= need and v:
            return i * STEP
    return (BUCKETS - 1) * STEP


def _share(n: int, total: int) -> float:
    return round(n * 100 / total, 1) if total else 0.0


def _blank() -> dict:
    return {"calls": 0, "sum": 0.0, "max": 0.0, "cut": 0, "drop": 0, "retry": 0, "sumu": 0, "runs": 0, "rcut": 0,
            "dist": [0] * BUCKETS, "run_dist": [0] * BUCKETS, "summaries": {k: 0 for k in SUMMARY_KINDS}}


def _merge(acc: dict, e: dict) -> None:
    acc["calls"] += int(e.get("n") or 0)
    acc["sum"] += float(e.get("sum") or 0)
    acc["max"] = max(acc["max"], float(e.get("max") or 0))
    for k in ("cut", "drop", "retry", "sumu", "runs", "rcut"):
        acc[k] += int(e.get(k) or 0)
    _add(acc["dist"], e.get("b") or [])
    _add(acc["run_dist"], e.get("rb") or [])
    for k, v in (e.get("summ") or {}).items():
        if k in acc["summaries"]:
            acc["summaries"][k] += int(v or 0)


def _finish(acc: dict, warn: int) -> dict:
    n, runs, dist, rdist = acc["calls"], acc["runs"], acc["dist"], acc["run_dist"]
    out = {
        "calls": n, "runs": runs, "dist": dist, "run_dist": rdist,
        "mean": round(acc["sum"] / n, 1) if n else None, "max": round(acc["max"], 1),
        "median": quantile(dist, 0.5), "p90": quantile(dist, 0.9),
        "over_warn": _share(_sum_from(dist, warn), n), "over_high": _share(_sum_from(dist, HIGH), n),
        "over_full": _share(dist[-1], n),
        "cut": _share(acc["cut"], n), "drop": _share(acc["drop"], n), "retry": acc["retry"], "sumu": _share(acc["sumu"], n),
        "runs_over_warn": _share(_sum_from(rdist, warn), runs), "runs_over_high": _share(_sum_from(rdist, HIGH), runs),
        "runs_cut": _share(acc["rcut"], runs),
        "summaries": dict(acc["summaries"]),
        "counts": {"over_warn": _sum_from(dist, warn), "over_high": _sum_from(dist, HIGH), "cut": acc["cut"],
                   "drop": acc["drop"], "runs_over_high": _sum_from(rdist, HIGH), "runs_cut": acc["rcut"]},
    }
    return out


def report(data: dict, since_day: str, warn: int = WARN_DEFAULT, until_day: str = "9999-12-31") -> dict:
    """Auswertung für den Admin: je Modell (lokal zuerst), je Art des Laufs und je Tag, dazu Summen je Klasse."""
    warn = clean_warn(warn)
    models: dict[str, dict] = {}
    for day, per_model in sorted((data.get("days") or {}).items()):
        if not since_day <= day <= until_day:
            continue
        for model, per_kind in (per_model or {}).items():
            for kind, e in (per_kind or {}).items():
                if not isinstance(e, dict):
                    continue
                cls = e.get("cls") if e.get("cls") in (LOCAL, EXTERNAL) else LOCAL
                mm = models.setdefault(model, {"cls": cls, "all": _blank(), "kinds": {}, "days": {}})
                if cls == EXTERNAL:
                    mm["cls"] = EXTERNAL  # einmal extern gezählt: bleibt in der externen Liste
                _merge(mm["all"], e)
                _merge(mm["kinds"].setdefault(kind, _blank()), e)
                _merge(mm["days"].setdefault(day, _blank()), e)
    rows, totals = [], {LOCAL: _blank(), EXTERNAL: _blank()}
    for model, mm in models.items():
        row = {"model": model, "cls": mm["cls"], **_finish(mm["all"], warn),
               "kinds": {k: _finish(v, warn) for k, v in mm["kinds"].items()},
               "days": [{"day": d, "calls": v["calls"], "over_warn": _sum_from(v["dist"], warn),
                         "over_high": _sum_from(v["dist"], HIGH), "cut": v["cut"],
                         "summaries": sum(v["summaries"].values())} for d, v in sorted(mm["days"].items())]}
        rows.append(row)
        _merge_back(totals[mm["cls"]], mm["all"])
    rows.sort(key=lambda r: (r["cls"] != LOCAL, -r["calls"], r["model"]))
    return {"warn": warn, "high": HIGH, "step": STEP, "since": since_day, "models": rows,
            "totals": {k: _finish(v, warn) for k, v in totals.items()}}


def _merge_back(acc: dict, src: dict) -> None:
    """Eine schon zusammengezählte Summe (``_blank``-Form) in eine andere addieren."""
    acc["calls"] += src["calls"]
    acc["sum"] += src["sum"]
    acc["max"] = max(acc["max"], src["max"])
    for k in ("cut", "drop", "retry", "sumu", "runs", "rcut"):
        acc[k] += src[k]
    _add(acc["dist"], src["dist"])
    _add(acc["run_dist"], src["run_dist"])
    for k in SUMMARY_KINDS:
        acc["summaries"][k] += src["summaries"].get(k, 0)


# ------------------------------------------------------------------ Einstellung
def clean_warn(v: Any) -> int:
    try:
        n = int(v)
    except (TypeError, ValueError):
        return WARN_DEFAULT
    return n if n in WARN_CHOICES else WARN_DEFAULT


def clean_compact(v: Any) -> int | None:
    """Gewählte Schwelle oder None (= Standard, folgt ``COMPACT_DEFAULT``, auch wenn sich der ändert)."""
    if v in (None, "", "default"):
        return None
    try:
        n = int(v)
    except (TypeError, ValueError):
        return None
    return n if n in COMPACT_CHOICES else None


def clean_config(c: Any) -> dict:
    """Admin → Kontextauslastung: Zählen an/aus, ab wann „wird dümmer“, lange Chats zusammenfassen an/aus und ab wann.

    ``compact_at`` ist die gewählte Schwelle oder None (Standard). Gespeichert wurde bis 01.12.2026 immer eine Zahl,
    auch wenn niemand etwas gewählt hatte; die alte Vorgabe 70 % in diesem Format gilt deshalb als Standard. Jede andere
    Zahl hat der Admin bewusst gewählt und bleibt."""
    c = c if isinstance(c, dict) else {}
    at = clean_compact(c.get("compact_at"))
    if int(c.get("v") or 0) < CONFIG_V and at == COMPACT_OLD_DEFAULT:
        at = None
    return {"enabled": c.get("enabled", True) is not False, "warn": clean_warn(c.get("warn", WARN_DEFAULT)),
            "compact": c.get("compact", True) is not False, "compact_at": at, "v": CONFIG_V}


def compact_at(cfg: dict) -> int:
    """Schwelle in Prozent, mit der gerechnet wird (gewählt oder Standard)."""
    return int(cfg.get("compact_at") or COMPACT_DEFAULT)


def clean_days(v: Any) -> int:
    try:
        n = int(v)
    except (TypeError, ValueError):
        return 7
    return n if n in RANGES else 7

"""Nutzung je Modell für die Seite „Nutzung“ in den persönlichen Einstellungen (ohne Home Assistant testbar).

Die Tageszähler der Person (``UserStore.meta["usage"]``) bekommen je Tag einen Abschnitt ``models``::

    {"2026-11-30": {"requests": 12, "prompt": …, "completion": …,
                    "models": {"llama-3.3-70b": {"requests": 9, "prompt": …, "completion": …, "task_requests": 2}}}}

Nur Zahlen, keine Inhalte. Die Kosten externer Modelle stehen weiter im Ledger der Abrechnung (``pricing.py``);
``report`` legt beides je Modell zusammen.
"""

from __future__ import annotations

from datetime import date, timedelta

FIELDS = ("requests", "prompt", "completion")
# Zeiträume der Seite in Tagen (1 = heute). Die Tageszähler reichen 120 Tage zurück (storage.add_usage).
RANGES = (1, 7, 30, 90)
# Schutz gegen unbegrenztes Wachstum: mehr Modelle an einem Tag kommen unter „anderes Modell“ zusammen
MAX_MODELS_PER_DAY = 80
OTHER = "?"


def add(day: dict, model: str, prompt: int, completion: int, requests: int = 1, *, task: bool = False) -> None:
    """Einen Modellaufruf im Tageszähler ``day`` dem Modell zuschreiben."""
    model = str(model or "").strip() or OTHER
    models = day.setdefault("models", {})
    if model not in models and len(models) >= MAX_MODELS_PER_DAY:
        model = OTHER
    m = models.setdefault(model, {"requests": 0, "prompt": 0, "completion": 0})
    m["requests"] += int(requests or 0)
    m["prompt"] += int(prompt or 0)
    m["completion"] += int(completion or 0)
    if task:
        m["task_requests"] = int(m.get("task_requests") or 0) + int(requests or 0)


def since_day(days: int, today: date | None = None) -> str:
    """Erster Tag eines Zeitraums von ``days`` Tagen bis heute (1 = nur heute)."""
    today = today or date.today()
    return (today - timedelta(days=max(1, int(days)) - 1)).isoformat()


def report(usage_days: dict, ledger_days: dict | None, since: str) -> list[dict]:
    """Je Modell die Summen ab ``since`` (einschließlich): Anfragen, Tokens, davon Aufgaben, Euro.

    ``usage_days``: Tageszähler der Person; ``ledger_days``: ``ledger[user_id]`` der Abrechnung
    ({Tag: {Modell: {"eur", "requests", …}}}). Sortiert nach Tokens, dann Anfragen, absteigend.
    """
    out: dict[str, dict] = {}

    def row(model: str) -> dict:
        return out.setdefault(model, {"model": model, "requests": 0, "prompt": 0, "completion": 0,
                                      "task_requests": 0, "eur": 0.0, "days": 0})

    for day, u in (usage_days or {}).items():
        if day < since or not isinstance(u, dict):
            continue
        for model, m in (u.get("models") or {}).items():
            if not isinstance(m, dict):
                continue
            r = row(model)
            for k in FIELDS:
                r[k] += int(m.get(k) or 0)
            r["task_requests"] += int(m.get("task_requests") or 0)
            r["days"] += 1
    for day, per in (ledger_days or {}).items():
        if day < since or not isinstance(per, dict):
            continue
        for model, c in per.items():
            if isinstance(c, dict) and float(c.get("eur") or 0):
                row(model)["eur"] += float(c.get("eur") or 0)
    for r in out.values():
        r["eur"] = round(r["eur"], 4)
    return sorted(out.values(), key=lambda r: (-(r["prompt"] + r["completion"]), -r["requests"], r["model"]))


def untracked(usage_days: dict, since: str) -> dict:
    """Anfragen und Tokens ab ``since``, die keinem Modell zugeordnet sind (gezählt vor dieser Version)."""
    out = {"requests": 0, "tokens": 0}
    for day, u in (usage_days or {}).items():
        if day < since or not isinstance(u, dict):
            continue
        ms = [m for m in (u.get("models") or {}).values() if isinstance(m, dict)]
        out["requests"] += max(0, int(u.get("requests") or 0) - sum(int(m.get("requests") or 0) for m in ms))
        tok = int(u.get("prompt") or 0) + int(u.get("completion") or 0)
        out["tokens"] += max(0, tok - sum(int(m.get("prompt") or 0) + int(m.get("completion") or 0) for m in ms))
    return out


def ranges(usage_days: dict, ledger_days: dict | None, today: date | None = None) -> dict:
    """Alle Zeiträume der Seite auf einmal: {"1": {"models": [...], "untracked": {...}}, "7": …}."""
    res = {}
    for n in RANGES:
        s = since_day(n, today)
        res[str(n)] = {"since": s, "models": report(usage_days, ledger_days, s), "untracked": untracked(usage_days, s)}
    return res

"""Modellgruppen: der Admin ordnet alle Modelle aller Anbieter in benannte Gruppen – ohne Home Assistant testbar.

Gruppen dienen nur der Ordnung im Modellmenü (Reihenfolge, Hinweistext, eingeklappt). Sie ändern weder die Freigabe
je Person (``model_access``) noch die Notfall-Reihenfolge der Anbieter noch die Limits. Jedes Modell steht in genau
einer Gruppe; ein Modell ohne Gruppe steht unter „Nicht zugeordnet“ (wird nicht gespeichert).

Gespeichert unter ``model_groups`` in der Admin-Konfiguration::

    {"groups": [{"id", "name", "hint", "collapsed"}],   # Reihenfolge = Reihenfolge im Menü
     "assign": {Modellschlüssel: Gruppen-ID},            # Schlüssel wie in model_access (providers.model_key)
     "order":  [Modellschlüssel, …],                     # vom Admin gezogene Reihenfolge (innerhalb der Gruppen)
     "seen":   {Modellschlüssel: Zeitpunkt}}             # zuletzt angeboten – für das Aufräumen nach 90 Tagen
"""

from __future__ import annotations

import re
import secrets
from typing import Any

KEY = "model_groups"
FORGET_DAYS = 90          # Zuordnungen von Modellen, die so lange nicht mehr angeboten werden, entfallen
SEEN_STEP = 86400.0       # „zuletzt angeboten“ höchstens einmal am Tag fortschreiben (spart Speichervorgänge)
NAME_MAX = 60
HINT_MAX = 300
MAX_GROUPS = 30
ORDER_MAX = 500           # so viele Modelle merkt sich die Reihenfolge höchstens
EXTERN = "Extern"
LOCAL = "{name} lokal"


def new_id() -> str:
    return "g" + secrets.token_hex(4)


def _short_name(provider_name: str) -> str:
    """„SAIA (GWDG / KISSKI)“ → „GWDG“: steht in Klammern eine Einrichtung, zählt sie; sonst der Name selbst."""
    n = str(provider_name or "").strip()
    m = re.search(r"\(([^)/]+)", n)
    if m and m.group(1).strip():
        return m.group(1).strip()
    return n


def clean(v: Any, old: dict | None = None) -> dict:
    """Gruppen säubern: eindeutige IDs, Namen nicht leer, Zuordnungen nur zu vorhandenen Gruppen. ``seen`` kommt aus
    dem alten Stand (die Oberfläche schickt es nicht)."""
    v = v if isinstance(v, dict) else {}
    groups, ids = [], set()
    for g in v.get("groups") or []:
        if not isinstance(g, dict) or len(groups) >= MAX_GROUPS:
            continue
        gid = str(g.get("id") or "").strip()[:20] or new_id()
        if gid in ids:
            gid = new_id()
        ids.add(gid)
        name = " ".join(str(g.get("name") or "").split())[:NAME_MAX] or "Gruppe"
        groups.append({"id": gid, "name": name, "hint": str(g.get("hint") or "").strip()[:HINT_MAX],
                       "collapsed": bool(g.get("collapsed"))})
    assign = {str(k): str(gid) for k, gid in (v.get("assign") or {}).items() if k and str(gid) in ids}
    order: list[str] = []
    for k in v.get("order") or []:
        k = str(k or "")[:200]
        if k and k not in order and len(order) < ORDER_MAX:
            order.append(k)
    seen_src = (old or {}).get("seen") if old is not None else v.get("seen")
    seen = {}
    for k, ts in (seen_src or {}).items():
        try:
            seen[str(k)] = float(ts)
        except (TypeError, ValueError):
            continue
    return {"groups": groups, "assign": assign, "order": order, "seen": seen}


def catalog(main_known: list[dict], ext_models: list[dict]) -> list[dict]:
    """Alle Modelle, die gerade angeboten werden: die des Hauptanbieters (ohne „nicht mehr angeboten“) und die der
    eingeschalteten externen Anbieter. Je Modell: key, name, external (läuft außerhalb), billed (kostenpflichtig)."""
    out = []
    for m in main_known or []:
        if m.get("gone") or not m.get("id"):
            continue
        out.append({"key": m["id"], "name": m.get("name") or m["id"], "external": bool(m.get("external")), "billed": False})
    for m in ext_models or []:
        out.append({"key": m["key"], "name": m.get("name") or m["key"], "external": True, "billed": True})
    return out


def migrate(cfg: dict, cat: list[dict], provider_name: str, now: float) -> bool:
    """Einmalig zwei Startgruppen anlegen: „{Hauptanbieter} lokal“ und „Extern“ (weitergeleitete und kostenpflichtige
    Modelle) und alle jetzt bekannten Modelle zuordnen. Läuft nur, solange ``model_groups`` fehlt – und erst, wenn
    Modelle bekannt sind (sonst stünden nach der ersten Modellliste alle unter „Nicht zugeordnet“)."""
    if KEY in cfg or not cat:
        return False
    short = _short_name(provider_name)
    local = {"id": new_id(), "name": LOCAL.format(name=short) if short else "Lokal", "hint": "", "collapsed": False}
    ext = {"id": new_id(), "name": EXTERN, "hint": "", "collapsed": False}
    assign = {m["key"]: (ext["id"] if m["external"] else local["id"]) for m in cat}
    cfg[KEY] = {"groups": [local, ext], "assign": assign, "seen": {m["key"]: round(now, 1) for m in cat}}
    return True


def touch(mg: dict, cat: list[dict], now: float) -> bool:
    """„Zuletzt angeboten“ fortschreiben und Zuordnungen vergessen, deren Modell seit 90 Tagen fehlt. True = geändert."""
    seen = mg.setdefault("seen", {})
    assign = mg.setdefault("assign", {})
    changed = False
    offered = {m["key"] for m in cat}
    for k in offered:
        if now - float(seen.get(k) or 0) >= SEEN_STEP:
            seen[k] = round(now, 1)
            changed = True
    for k in list(assign):
        if k in offered:
            continue
        if k not in seen:  # zugeordnet, aber nie als angeboten gesehen: ab jetzt zählen
            seen[k] = round(now, 1)
            changed = True
        elif now - float(seen[k]) > FORGET_DAYS * 86400:
            del assign[k]
            seen.pop(k, None)
            if k in (mg.get("order") or []):
                mg["order"] = [x for x in mg["order"] if x != k]
            changed = True
    for k in list(seen):  # weder angeboten noch zugeordnet: nichts zu merken
        if k not in offered and k not in assign:
            del seen[k]
            changed = True
    return changed


def group_of(mg: dict | None, key: str) -> str | None:
    """Gruppen-ID eines Modells, None = nicht zugeordnet."""
    mg = mg or {}
    gid = (mg.get("assign") or {}).get(key)
    return gid if gid and any(g.get("id") == gid for g in mg.get("groups") or []) else None


def rank(mg: dict | None, key: str) -> int | None:
    """Platz eines Modells in der Reihenfolge des Admins (None = nicht gezogen: dahinter nach Preis und Eignung)."""
    order = (mg or {}).get("order") or []
    return order.index(key) if key in order else None


def unassigned(mg: dict | None, keys) -> list[str]:
    return [k for k in keys if group_of(mg, k) is None]


def view(mg: dict | None) -> list[dict]:
    """Was der Chat über die Gruppen erfährt: ID, Name, Hinweis, eingeklappt – in Admin-Reihenfolge."""
    return [{"id": g["id"], "name": g["name"], "hint": g.get("hint") or "", "collapsed": bool(g.get("collapsed"))}
            for g in (mg or {}).get("groups") or []]


def removed(old: dict | None, new: dict | None) -> list[str]:
    """Namen der Gruppen, die ``new`` gegenüber ``old`` nicht mehr enthält (Löschen braucht eine Rückfrage)."""
    keep = {g.get("id") for g in (new or {}).get("groups") or [] if isinstance(g, dict)}
    return [g.get("name") or "" for g in (old or {}).get("groups") or [] if g.get("id") not in keep]

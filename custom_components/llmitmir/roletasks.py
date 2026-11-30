"""Pflichtaufgaben: geplante Aufgaben, die der Admin Rollen vorgibt (HA-frei, getestet in tests/test_roletasks.py).

Die **Definition** liegt zentral in den Admin-Einstellungen (``role_tasks``). Bei jeder Person, die eine der Rollen hat,
steht eine **Instanz** in ihren geplanten Aufgaben (``origin = "role"``, ID ``rt-<Definition>``). Die Instanz trägt
nur den Laufzustand (nächster Lauf, letzte Läufe, letzte Meldung, Verbrauch) und das, was die Person selbst einbringt:
welche eigenen Zugänge die Aufgabe nutzt (``cred_allow``). Alles andere schreibt ``sync`` bei jeder Änderung und vor
jedem Lauf aus der Definition neu – eine Admin-Änderung gilt damit sofort bei allen, und niemand kann die Instanz
dauerhaft verändern. Wer die Rolle verliert, verliert die Instanz; die alten Lauf-Chats bleiben bei der Person.

Pflichtaufgaben laufen **als die Person** (ihr Schlüssel, ihre Zugänge, ihre Rechte), nur mit Modellen des
Hauptanbieters (nie extern, auch nicht als Notfall) und ohne Pause. Ihr Ergebnis geht nur an die Person.

**Kosten (ADR-0013):** Sie zählen auf das Tageskontingent der Person. Ist es aufgebraucht, laufen sie weiter, bis das
eigene Tagesbudget der Pflichtaufgabe (``budget_requests_day``, Modellaufrufe je Person und Tag) verbraucht ist;
0 heißt: kein Budget darüber hinaus, also wie das Kontingent der Person.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date, timedelta
from typing import Any, Callable

from .cron import parse_cron, schedule_to_cron
from .org import ROLE_ALL

ORIGIN_ROLE = "role"
PREFIX = "rt-"
MAX_ROLE_TASKS = 50
PROMPT_MAX = 20000
NOTIFY = ("always", "on_change", "error", "never")
USAGE_DAYS = 14
_ID = re.compile(r"^[A-Za-z0-9_-]{1,32}$")

# Felder, die die Definition festlegt; die Person ändert keines davon
DEFINED = ("name", "prompt", "schedule", "model", "tool_groups", "allow_write", "notify", "heavy", "central_skill_id")
# Was eine Instanz bei einer Person immer hat (unabhängig von der Definition)
FIXED = {"origin": ORIGIN_ROLE, "project_id": None, "external_fallback": False, "requires": [], "requires_note": "",
         "share": {"users": {}}}


def _clip(v: Any, n: int) -> str:
    return str(v or "").strip()[:n]


def _strs(value: Any, n: int = 60) -> list[str]:
    out: list[str] = []
    for v in value if isinstance(value, (list, tuple)) else []:
        v = _clip(v, n)
        if v and v not in out:
            out.append(v)
    return out


def _content_hash(d: dict) -> str:
    keys = (*DEFINED, "needs_creds", "roles", "enabled", "budget_requests_day", "description")
    return hashlib.sha1(json.dumps({k: d.get(k) for k in keys}, sort_keys=True, default=str).encode()).hexdigest()[:12]


def clean(raw: Any, *, role_ids: set[str], skill_ids: set[str], is_external: Callable[[str], bool],
          cred_types: set[str], old: list | None = None) -> list[dict]:
    """Pflichtaufgaben aus der Admin-Oberfläche prüfen. ``old``: bisherige Definitionen (für die Fassung)."""
    prev = {d.get("id"): d for d in old or [] if isinstance(d, dict)}
    out: list[dict] = []
    seen: set[str] = set()
    for i, d in enumerate(raw if isinstance(raw, list) else []):
        if not isinstance(d, dict):
            continue
        name = _clip(d.get("name"), 100)
        if not name:
            raise ValueError("Eine Pflichtaufgabe braucht einen Namen.")
        if name.casefold() in seen:
            raise ValueError(f"Die Pflichtaufgabe „{name}“ gibt es doppelt.")
        seen.add(name.casefold())
        did = str(d.get("id") or "").strip()
        if not _ID.match(did):
            did = "p" + hashlib.sha1(f"{name}:{i}".encode()).hexdigest()[:10]
        prompt = str(d.get("prompt") or "").strip()
        if not prompt:
            raise ValueError(f"„{name}“: Der Auftrag fehlt.")
        if len(prompt) > PROMPT_MAX:
            raise ValueError(f"„{name}“: Der Auftrag ist zu lang (höchstens {PROMPT_MAX} Zeichen).")
        sched = d.get("schedule") if isinstance(d.get("schedule"), dict) else {"type": "daily", "time": "08:00"}
        try:
            cron = schedule_to_cron(sched)
            if cron is None:
                raise ValueError("eine Pflichtaufgabe läuft wiederkehrend, nicht einmalig")
            parse_cron(cron)
        except (ValueError, TypeError, KeyError) as e:
            raise ValueError(f"„{name}“: Der Zeitplan ist ungültig ({e}).") from None
        roles = _strs(d.get("roles"), 40)
        if not roles:
            raise ValueError(f"„{name}“: Mindestens eine Rolle wählen (oder „Alle“).")
        unknown = [r for r in roles if r not in role_ids]
        if unknown:
            raise ValueError(f"„{name}“: Die Rolle „{unknown[0]}“ gibt es nicht.")
        model = _clip(d.get("model"), 200)
        if model and is_external(model):
            raise ValueError(f"„{name}“: Pflichtaufgaben laufen nur mit Modellen des Hauptanbieters, nie extern.")
        sid = _clip(d.get("central_skill_id"), 40) or None
        if sid and sid not in skill_ids:
            raise ValueError(f"„{name}“: Den zentralen Skill gibt es nicht.")
        needs = _strs(d.get("needs_creds"), 20)
        bad = [t for t in needs if t not in cred_types]
        if bad:
            raise ValueError(f"„{name}“: Unbekannte Zugangsart „{bad[0]}“.")
        try:
            budget = max(0, min(10_000, int(d.get("budget_requests_day") or 0)))
        except (TypeError, ValueError):
            raise ValueError(f"„{name}“: Das Budget ist eine ganze Zahl.") from None
        item = {"id": did, "name": name, "description": _clip(d.get("description"), 600), "prompt": prompt,
                "schedule": sched, "roles": roles, "model": model or None,
                "tool_groups": _strs(d.get("tool_groups"), 30) or None, "allow_write": _strs(d.get("allow_write"), 80),
                "notify": d.get("notify") if d.get("notify") in NOTIFY else "on_change", "heavy": bool(d.get("heavy")),
                "central_skill_id": sid, "needs_creds": needs, "budget_requests_day": budget,
                "enabled": d.get("enabled", True) is not False}
        old_d = prev.get(did) or {}
        item["version"] = int(old_d.get("version") or 0) + (1 if _content_hash(item) != old_d.get("hash") else 0)
        item["hash"] = _content_hash(item)
        out.append(item)
    if len(out) > MAX_ROLE_TASKS:
        raise ValueError(f"Höchstens {MAX_ROLE_TASKS} Pflichtaufgaben.")
    return out


def applies(defn: dict, roles: set[str]) -> bool:
    """Gilt die Definition für eine Person mit diesen Rollen?"""
    r = set(defn.get("roles") or [])
    return bool(defn.get("enabled", True)) and (ROLE_ALL in r or bool(r & roles))


def task_id(defn_id: str) -> str:
    return PREFIX + defn_id


def is_role_task(task: dict | None) -> bool:
    return bool(task) and task.get("origin") == ORIGIN_ROLE


def missing_creds(defn: dict, cred_allow: list[str], creds: dict) -> list[str]:
    """Zugangsarten, die die Aufgabe braucht, für die die Person noch keinen eigenen Zugang zugeordnet hat."""
    have = {(creds.get(c) or {}).get("type") for c in cred_allow or []}
    return [t for t in defn.get("needs_creds") or [] if t not in have]


def materialize(defn: dict, old: dict | None, creds: dict, now_ts: float) -> dict:
    """Die Instanz bei einer Person: Definition + fester Rahmen + Laufzustand und Zugänge der Person."""
    old = dict(old or {})
    cred_allow = [c for c in old.get("cred_allow") or [] if c in creds]
    missing = missing_creds(defn, cred_allow, creds)
    task = dict(old)
    task.update({k: defn.get(k) for k in DEFINED})
    task.update(json.loads(json.dumps(FIXED)))
    task.update({"id": task_id(defn["id"]), "role_task_id": defn["id"], "role_version": defn.get("version") or 0,
                 "cred_allow": cred_allow, "enabled": not missing, "setup_missing": missing,
                 "created": old.get("created") or now_ts, "runs": list(old.get("runs") or [])})
    if not task.get("central_skill_id"):
        task.pop("central_skill_id", None)
    task.pop("pending_approval", None)   # niemand außer dem Admin ändert den Auftrag
    task.pop("cred_allow_migrated", None)
    return task


_COMPARE = (*DEFINED, *FIXED, "role_version", "cred_allow", "enabled", "setup_missing")


def sync(tasks: dict, defs: list[dict], roles: set[str], creds: dict, now_ts: float) -> tuple[list[dict], list[dict]]:
    """Instanzen der Person an die Definitionen angleichen – **in place**, damit ein laufender Lauf dasselbe Objekt
    behält. Ergebnis: (neue oder geänderte Instanzen, entfernte Instanzen)."""
    wanted = {task_id(d["id"]): d for d in defs if applies(d, roles)}
    changed: list[dict] = []
    removed: list[dict] = []
    for tid, t in list(tasks.items()):
        if is_role_task(t) and tid not in wanted:
            removed.append(tasks.pop(tid))
    for tid, d in wanted.items():
        cur = tasks.get(tid)
        if cur is not None and not is_role_task(cur):
            continue   # eine eigene Aufgabe mit derselben ID (praktisch ausgeschlossen) bleibt unberührt
        new = materialize(d, cur, creds, now_ts)
        if cur is None:
            tasks[tid] = new
            changed.append(new)
        elif any(cur.get(k) != new.get(k) for k in _COMPARE):
            cur.clear()
            cur.update(new)
            changed.append(cur)
    return changed, removed


def set_creds(task: dict, defn: dict, cred_allow: list[str], creds: dict) -> dict:
    """Das Einzige, was die Person an einer Pflichtaufgabe ändert: welche eigenen Zugänge sie nutzt."""
    task["cred_allow"] = [c for c in cred_allow if c in creds]
    task["setup_missing"] = missing_creds(defn, task["cred_allow"], creds)
    task["enabled"] = not task["setup_missing"]
    return task


def locked_error(task: dict) -> str:
    return (f"„{task.get('name') or 'Aufgabe'}“ gibt deine Organisation vor – ändern, pausieren oder löschen kann sie "
            "nur der Admin. Du kannst nur festlegen, welche deiner Zugänge sie nutzt.")


# ------------------------------------------------------------------ Verbrauch und Budget
def count(task: dict, requests: int = 1, tokens: int = 0, day: date | None = None) -> None:
    """Verbrauch der Pflichtaufgabe bei dieser Person (eigens ausgewiesen, zusätzlich zum Kontingent der Person)."""
    day = day or date.today()
    usage = task.setdefault("role_usage", {})
    u = usage.setdefault(day.isoformat(), {"requests": 0, "tokens": 0})
    u["requests"] += int(requests or 0)
    u["tokens"] += int(tokens or 0)
    cutoff = (day - timedelta(days=USAGE_DAYS)).isoformat()
    for d in [d for d in usage if d < cutoff]:
        usage.pop(d, None)


def budget_left(task: dict, defn: dict | None, day: date | None = None) -> bool:
    """Darf die Pflichtaufgabe trotz aufgebrauchtem Kontingent der Person weiterlaufen?"""
    budget = int((defn or {}).get("budget_requests_day") or 0)
    if budget <= 0:
        return False
    used = ((task.get("role_usage") or {}).get((day or date.today()).isoformat()) or {}).get("requests", 0)
    return used < budget


def by_id(defs: list[dict], did: str | None) -> dict | None:
    return next((d for d in defs or [] if did and d.get("id") == did), None)


def person_view(defn: dict, task: dict | None, role_names: dict[str, str]) -> dict:
    """Für die Liste „Vorgegeben“ der Person: was läuft, wann, für welche Rolle, was noch fehlt."""
    from .cron import describe

    return {"id": defn["id"], "task_id": task_id(defn["id"]), "name": defn["name"], "description": defn.get("description") or "",
            "schedule_text": describe(defn["schedule"]), "roles": [role_names.get(r, r) for r in defn.get("roles") or []],
            "allow_write": list(defn.get("allow_write") or []), "needs_creds": list(defn.get("needs_creds") or []),
            "setup_missing": list((task or {}).get("setup_missing") or []), "version": defn.get("version") or 0}

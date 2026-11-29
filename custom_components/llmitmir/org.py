"""Organisation und Rollen: Teams, Gruppen, Leitungen, Berichtsweg (HA-frei, getestet in tests/test_org.py).

**Organisation** ist ein Baum aus *Einheiten*: Team → Gruppe → (vorbereitet, in der Oberfläche ausgeblendet)
Geschäftsführung. Jede Einheit hat Mitglieder und eine oder mehrere Leitungen, je als *Leitung* oder *Stellvertretung*
(Doppelspitze, fusionierte Gruppen mit z. B. 2× Leitung und 2× Stellvertretung). Leitung und Stellvertretung sind
gleichberechtigt; sie unterscheiden sich nur in der Bezeichnung.

**Berichtsweg** (``report_to``): Berichtet wird an eine *Einheit*, nicht an eine Person – alle ihre Leitungen lesen
mit (Paket 21: gemeinsamer Ordner). Wer eine Einheit leitet, berichtet an die übergeordnete Einheit; wer Mitglied ist,
an seine Stammeinheit. Hat die Zieleinheit keine Leitung, geht der Bericht eine Ebene höher.

**Rollen** sind Etiketten, an denen zentrale Skills und Pflichtaufgaben hängen. Die festen Rollen ergeben sich aus dem
Baum (Teammitglied, Teamleitung, Gruppenleitung, Geschäftsführung; Stellvertretungen zählen mit), freie Rollen legt der
Admin an und füllt sie von Hand. ``all`` steht für alle Personen. Rollen erben nichts voneinander.

**Grundsatz (ADR-0013):** Eine Leitungsrolle gibt keinerlei Zugriff auf Daten anderer Personen. Dieses Modul kennt
deshalb nur Namen und Zuordnungen; nirgends leitet sich daraus ein Recht auf Chats, Projekte, Dateien oder Kosten ab.

Ist die Funktion ausgeschaltet (``enabled`` falsch, Vorgabe), gilt für alle nur die Rolle ``all``.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any

LEVEL_TEAM, LEVEL_GROUP, LEVEL_TOP = "team", "group", "top"
LEVELS = (LEVEL_TEAM, LEVEL_GROUP, LEVEL_TOP)
_RANK = {LEVEL_TEAM: 0, LEVEL_GROUP: 1, LEVEL_TOP: 2}
KIND_LEAD, KIND_DEPUTY = "lead", "deputy"
KINDS = (KIND_LEAD, KIND_DEPUTY)
SOURCES = ("manual", "ldap")   # ldap: vorbereitet für einen späteren Abgleich, heute nur „manual“

ROLE_ALL = "all"
ROLE_MEMBER, ROLE_TEAM_LEAD, ROLE_GROUP_LEAD, ROLE_TOP_LEAD = "member", "team_lead", "group_lead", "top_lead"
BUILTIN = (ROLE_MEMBER, ROLE_TEAM_LEAD, ROLE_GROUP_LEAD, ROLE_TOP_LEAD)
_LEAD_ROLE = {LEVEL_TEAM: ROLE_TEAM_LEAD, LEVEL_GROUP: ROLE_GROUP_LEAD, LEVEL_TOP: ROLE_TOP_LEAD}

DEFAULT_LABELS = {LEVEL_TEAM: "Team", LEVEL_GROUP: "Gruppe", LEVEL_TOP: "Geschäftsführung"}
DEFAULT_ROLE_NAMES = {ROLE_ALL: "Alle", ROLE_MEMBER: "Teammitglied", ROLE_TEAM_LEAD: "Teamleitung",
                      ROLE_GROUP_LEAD: "Gruppenleitung", ROLE_TOP_LEAD: "Geschäftsführung"}
KIND_LABELS = {KIND_LEAD: "Leitung", KIND_DEPUTY: "Stellvertretung"}

MAX_UNITS, MAX_ROLES, MAX_PEOPLE_PER_UNIT = 200, 50, 500
_ID = re.compile(r"^[A-Za-z0-9_-]{1,40}$")


def empty() -> dict:
    return {"enabled": False, "rev": 0, "labels": dict(DEFAULT_LABELS), "units": {},
            "roles": {r: {"name": DEFAULT_ROLE_NAMES[r], "description": ""} for r in BUILTIN}}


def _clip(v: Any, n: int) -> str:
    return str(v or "").strip()[:n]


def slugify(name: str) -> str:
    """Stabiler, ASCII-sicherer Ordnername (Paket 21: Nextcloud-Baum Gruppe → Team → Person)."""
    s = unicodedata.normalize("NFKD", str(name or "").replace("ß", "ss")).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return s[:40] or "einheit"


def _ids(value: Any) -> list[str]:
    out: list[str] = []
    for v in value if isinstance(value, (list, tuple)) else []:
        v = str(v or "").strip()
        if v and v not in out:
            out.append(v)
    return out


def clean(raw: Any, known: set[str] | None = None, old: dict | None = None) -> dict:
    """Organisation aus der Admin-Oberfläche prüfen. ``known``: Personen, die es gibt (sonst keine Prüfung).

    Regeln: höchstens drei Ebenen, die übergeordnete Einheit liegt immer eine Ebene höher (so gibt es keine Kreise);
    jede Person hat höchstens eine Stammeinheit; wer eine Einheit leitet, ist dort nicht zugleich Mitglied.
    """
    raw = raw if isinstance(raw, dict) else {}
    old = old if isinstance(old, dict) else {}
    out = empty()
    out["enabled"] = bool(raw.get("enabled"))
    out["rev"] = int(old.get("rev") or 0)
    labels = raw.get("labels") if isinstance(raw.get("labels"), dict) else {}
    out["labels"] = {lv: _clip(labels.get(lv), 40) or DEFAULT_LABELS[lv] for lv in LEVELS}

    def person(uid: str, where: str) -> str:
        if known is not None and uid not in known:
            raise ValueError(f"{where}: Diese Person gibt es nicht (mehr).")
        return uid

    units_raw = raw.get("units") if isinstance(raw.get("units"), dict) else {}
    if len(units_raw) > MAX_UNITS:
        raise ValueError(f"Höchstens {MAX_UNITS} Teams und Gruppen.")
    units: dict[str, dict] = {}
    slugs: set[str] = set()
    names: set[tuple[str, str]] = set()
    for key, u in units_raw.items():
        if not isinstance(u, dict):
            continue
        uid = str(u.get("id") or key or "").strip()
        if not _ID.match(uid):
            raise ValueError("Ungültige Kennung einer Einheit.")
        name = _clip(u.get("name"), 80)
        if not name:
            raise ValueError("Ein Team bzw. eine Gruppe braucht einen Namen.")
        level = u.get("level") if u.get("level") in LEVELS else LEVEL_TEAM
        if (level, name.casefold()) in names:
            raise ValueError(f"„{name}“ gibt es doppelt.")
        names.add((level, name.casefold()))
        prev = (old.get("units") or {}).get(uid) or {}
        slug = slugify(u.get("slug") or prev.get("slug") or name)   # bleibt beim Umbenennen gleich
        base, n = slug, 2
        while slug in slugs:
            slug = f"{base[:36]}-{n}"
            n += 1
        slugs.add(slug)
        where = f"„{name}“"
        leads: list[dict] = []
        for e in u.get("leads") if isinstance(u.get("leads"), list) else []:
            e = e if isinstance(e, dict) else {"user_id": e}
            pid = str(e.get("user_id") or "").strip()
            if not pid or any(x["user_id"] == pid for x in leads):
                continue
            leads.append({"user_id": person(pid, where), "kind": e.get("kind") if e.get("kind") in KINDS else KIND_LEAD})
        members = [person(p, where) for p in _ids(u.get("members"))]
        both = {x["user_id"] for x in leads} & set(members)
        if both:
            raise ValueError(f"{where}: Wer die Einheit leitet, ist dort nicht zugleich Mitglied.")
        if len(leads) + len(members) > MAX_PEOPLE_PER_UNIT:
            raise ValueError(f"{where}: höchstens {MAX_PEOPLE_PER_UNIT} Personen.")
        units[uid] = {"id": uid, "name": name, "slug": slug, "level": level,
                      "parent": str(u.get("parent") or "").strip() or None, "leads": leads, "members": members,
                      "source": u.get("source") if u.get("source") in SOURCES else "manual"}
    for u in units.values():
        p = u["parent"]
        if p is None:
            continue
        parent = units.get(p)
        if parent is None:
            raise ValueError(f"„{u['name']}“: Die übergeordnete Einheit gibt es nicht.")
        if _RANK[parent["level"]] <= _RANK[u["level"]]:
            raise ValueError(f"„{u['name']}“: Die übergeordnete Einheit muss eine Ebene höher liegen "
                             f"({out['labels'][LEVEL_TEAM]} → {out['labels'][LEVEL_GROUP]} → {out['labels'][LEVEL_TOP]}).")
    home: dict[str, str] = {}
    for u in units.values():
        for p in u["members"]:
            if p in home:
                raise ValueError(f"Eine Person kann nur in einer Einheit Mitglied sein („{units[home[p]]['name']}“ und "
                                 f"„{u['name']}“). Weitere Zugehörigkeiten gehen über freie Rollen.")
            home[p] = u["id"]
    out["units"] = units

    roles_raw = raw.get("roles") if isinstance(raw.get("roles"), dict) else {}
    roles: dict[str, dict] = {}
    seen: set[str] = set()
    for rid in BUILTIN:
        r = roles_raw.get(rid) if isinstance(roles_raw.get(rid), dict) else {}
        roles[rid] = {"name": _clip(r.get("name"), 60) or DEFAULT_ROLE_NAMES[rid],
                      "description": _clip(r.get("description"), 2000)}
        seen.add(roles[rid]["name"].casefold())
    for rid, r in roles_raw.items():
        if rid in BUILTIN or rid == ROLE_ALL or not isinstance(r, dict):
            continue
        if not _ID.match(str(rid)):
            raise ValueError("Ungültige Kennung einer Rolle.")
        name = _clip(r.get("name"), 60)
        if not name:
            raise ValueError("Eine Rolle braucht einen Namen.")
        if name.casefold() in seen or name.casefold() == DEFAULT_ROLE_NAMES[ROLE_ALL].casefold():
            raise ValueError(f"Die Rolle „{name}“ gibt es doppelt.")
        seen.add(name.casefold())
        roles[rid] = {"name": name, "description": _clip(r.get("description"), 2000),
                      "members": [person(p, f"Rolle „{name}“") for p in _ids(r.get("members"))]}
    if len(roles) - len(BUILTIN) > MAX_ROLES:
        raise ValueError(f"Höchstens {MAX_ROLES} eigene Rollen.")
    out["roles"] = roles
    return out


def stored(org: Any) -> dict:
    """Die gespeicherte Organisation, auch wenn sie fehlt oder alt ist (ohne Prüfung der Personen)."""
    if not isinstance(org, dict) or not org:
        return empty()
    try:
        return clean(org, old=org)
    except ValueError:  # beschädigt: lieber ohne Organisation als mit falscher
        return empty()


def _units(org: dict) -> dict[str, dict]:
    return (org or {}).get("units") or {}


def home_unit(org: dict, user_id: str) -> str | None:
    """Stammeinheit (Mitgliedschaft) einer Person."""
    return next((u["id"] for u in _units(org).values() if user_id in u["members"]), None)


def led_units(org: dict, user_id: str) -> list[tuple[str, str]]:
    """Einheiten, die die Person leitet: [(Einheit, lead|deputy)]."""
    return [(u["id"], e["kind"]) for u in _units(org).values() for e in u["leads"] if e["user_id"] == user_id]


def readers(org: dict, unit_id: str | None) -> list[str]:
    """Alle Leitungen einer Einheit (Leitung und Stellvertretung): Sie lesen, was an die Einheit berichtet wird."""
    u = _units(org).get(unit_id or "")
    return [e["user_id"] for e in u["leads"]] if u else []


def roles_of(org: dict, user_id: str) -> set[str]:
    """Rollen einer Person. Ohne eingeschaltete Organisation nur ``all``."""
    out = {ROLE_ALL}
    if not (org or {}).get("enabled"):
        return out
    units = _units(org)
    if home_unit(org, user_id):
        out.add(ROLE_MEMBER)
    for uid, _kind in led_units(org, user_id):
        out.add(_LEAD_ROLE[units[uid]["level"]])
    for rid, r in ((org or {}).get("roles") or {}).items():
        if rid not in BUILTIN and user_id in (r.get("members") or []):
            out.add(rid)
    return out


def role_ids(org: dict) -> set[str]:
    """Alle Rollen, die man zuweisen kann (fest, frei und ``all``)."""
    return {ROLE_ALL, *BUILTIN, *((org or {}).get("roles") or {})}


def role_name(org: dict, rid: str) -> str:
    if rid == ROLE_ALL:
        return DEFAULT_ROLE_NAMES[ROLE_ALL]
    r = ((org or {}).get("roles") or {}).get(rid) or {}
    return r.get("name") or DEFAULT_ROLE_NAMES.get(rid) or rid


def _climb(org: dict, unit_id: str | None) -> tuple[str | None, list[str]]:
    """Die erste Einheit ab ``unit_id`` aufwärts, die eine Leitung hat – und die übersprungenen ohne Leitung."""
    units, skipped = _units(org), []
    while unit_id and unit_id in units:
        if units[unit_id]["leads"]:
            return unit_id, skipped
        skipped.append(unit_id)
        unit_id = units[unit_id]["parent"]
    return None, skipped


def report_to(org: dict, user_id: str) -> list[dict]:
    """Wohin eine Person berichtet: [{"unit", "as", "skipped"}] – ``as`` ist die Einheit, die sie leitet, oder
    ``member``. Mehrere Ziele, wenn jemand Einheiten unter verschiedenen Gruppen leitet. Leer ohne Organisation."""
    if not (org or {}).get("enabled"):
        return []
    units = _units(org)
    starts: list[tuple[str | None, str]] = [(units[u]["parent"], u) for u, _k in led_units(org, user_id)]
    h = home_unit(org, user_id)
    if h:
        starts.append((h, "member"))
    out: list[dict] = []
    for start, via in starts:
        target, skipped = _climb(org, start)
        if target and not any(x["unit"] == target for x in out):
            out.append({"unit": target, "as": via, "skipped": skipped})
    return out


def reports(org: dict, user_id: str) -> dict[str, dict]:
    """Wer an die Einheiten berichtet, die die Person leitet: {Einheit: {"members", "units"}} – direkte Mitglieder und
    die Einheiten direkt darunter (deren Leitungen berichten). Für Paket 21/22; gibt nur Namen frei, keine Daten."""
    if not (org or {}).get("enabled"):
        return {}
    units = _units(org)
    out: dict[str, dict] = {}
    for uid, _kind in led_units(org, user_id):
        out[uid] = {"members": list(units[uid]["members"]),
                    "units": [u["id"] for u in units.values() if u["parent"] == uid]}
    return out


def subtree(org: dict, unit_id: str) -> list[str]:
    """Die Einheit und alle darunter (Sicht eines Leitungs-Dashboards, Paket 22)."""
    units = _units(org)
    if unit_id not in units:
        return []
    out, todo = [], [unit_id]
    while todo:
        cur = todo.pop(0)
        out.append(cur)
        todo += [u["id"] for u in units.values() if u["parent"] == cur]
    return out


def people(org: dict) -> set[str]:
    """Alle Personen, die die Organisation nennt (Mitglieder, Leitungen, freie Rollen)."""
    out: set[str] = set()
    for u in _units(org).values():
        out.update(u["members"])
        out.update(e["user_id"] for e in u["leads"])
    for rid, r in ((org or {}).get("roles") or {}).items():
        if rid not in BUILTIN:
            out.update(r.get("members") or [])
    return out


def warnings(org: dict, allowed: set[str] | None = None, names: dict | None = None) -> list[str]:
    """Hinweise für den Admin: Einheiten ohne Leitung, Teams ohne Gruppe, Personen ohne Zugriff auf LLMitMir."""
    names = names or {}
    labels = (org or {}).get("labels") or DEFAULT_LABELS
    out: list[str] = []
    for u in _units(org).values():
        if not u["leads"]:
            target, _ = _climb(org, u["parent"])
            up = _units(org)[target]["name"] if target else None
            out.append(f"„{u['name']}“ hat keine Leitung – " + (f"Berichte gehen an „{up}“." if up else
                                                                   "Berichte gehen an niemanden."))
        if u["level"] == LEVEL_TEAM and not u["parent"]:
            out.append(f"{labels.get(LEVEL_TEAM, 'Team')} „{u['name']}“ gehört zu keiner {labels.get(LEVEL_GROUP, 'Gruppe')}.")
    if allowed is not None:
        for p in sorted(people(org) - allowed):
            out.append(f"{names.get(p) or p} darf LLMitMir nicht nutzen – Vorgaben gelten erst mit Zugriff.")
    return out


def changes_needing_confirm(old: dict, new: dict) -> list[str]:
    """Heikle Änderungen (Rückfrage in der Oberfläche): einschalten, Einheiten löschen, Leitungen ändern."""
    out: list[str] = []
    if new.get("enabled") and not (old or {}).get("enabled"):
        out.append("Rollen & Teams einschalten (Datenschutz und Mitbestimmung beachten)")
    ou, nu = _units(old), _units(new)
    for uid in ou.keys() - nu.keys():
        out.append(f"„{ou[uid]['name']}“ löschen")
    for uid in ou.keys() & nu.keys():
        if sorted((e["user_id"], e["kind"]) for e in ou[uid]["leads"]) != \
                sorted((e["user_id"], e["kind"]) for e in nu[uid]["leads"]):
            out.append(f"Leitung von „{nu[uid]['name']}“ ändern")
    return out


def person_view(org: dict, user_id: str, names: dict | None = None) -> dict:
    """Was eine Person über die Organisation sieht (Transparenz): ihre Stammeinheit mit Leitungen und Mitgliedern,
    die Einheiten, die sie leitet, wohin sie berichtet (mit den Leitungen dort) und ihre Rollen. Den ganzen Baum
    sieht nur der Admin."""
    names = names or {}
    if not (org or {}).get("enabled"):
        return {"enabled": False}
    units = _units(org)
    labels = org.get("labels") or DEFAULT_LABELS

    def lead_list(u: dict) -> list[dict]:
        return [{"user_id": e["user_id"], "name": names.get(e["user_id"]) or e["user_id"], "kind": e["kind"],
                 "kind_label": KIND_LABELS[e["kind"]]} for e in u["leads"]]

    def unit(uid: str, with_members: bool) -> dict:
        u = units[uid]
        v = {"id": uid, "name": u["name"], "level": u["level"], "level_label": labels.get(u["level"]),
             "leads": lead_list(u)}
        if with_members:
            v["members"] = [{"user_id": p, "name": names.get(p) or p} for p in u["members"]]
        return v

    h = home_unit(org, user_id)
    return {"enabled": True,
            "home": unit(h, True) if h else None,
            "leads": [dict(unit(uid, True), kind=kind, kind_label=KIND_LABELS[kind]) for uid, kind in led_units(org, user_id)],
            "report_to": [unit(t["unit"], False) for t in report_to(org, user_id)],
            "roles": [{"id": r, "name": role_name(org, r)} for r in sorted(roles_of(org, user_id) - {ROLE_ALL})]}

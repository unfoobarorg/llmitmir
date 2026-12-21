"""Konnektoren: vom Admin vorbereitete Anbindungen an andere Systeme, die jede Person mit dem eigenen Konto verbindet.

Ein Konnektor ist eine Vorlage für einen Zugang: Typ (wie bei Zugängen), feste Felder, die der Admin vorgibt (z. B. die
Adresse der Nextcloud), erlaubte Server, eine Anmeldeart (Formular oder Nextcloud Login Flow v2) und optional eine
Anleitung für das Modell. Verbindet eine Person den Konnektor, entsteht ein Zugang der Art „eigener LLMitMir-Zugang“
mit ``connector_id`` – die festen Felder setzt LLMitMir bei jedem Speichern und Laden neu, die Person trägt nur ihre
eigenen Felder ein (oder bekommt sie vom Login Flow: ein App-Passwort in ihrem Nutzerkontext).

Eine Person kann denselben Konnektor mehrfach verbinden (z. B. GitLab mit je einem Token für mehrere Projekte): jede
Verbindung ist ein eigener Zugang mit eigenem Namen. Skills und Verbindungen sind frei zugeordnet (n:n, ADR-0021): Steht
die Id einer Verbindung in ``skill["credentials"]``, gehört der Skill zu ihr – ein Skill kann an mehreren Verbindungen
hängen, eine Verbindung mehrere Skills haben. Skills sind normale Skills (auf der Seite „Skills“ änderbar); „Trennen“ einer
Verbindung löst nur die Zuordnung. Der Zugang einer Verbindung selbst ändert die Person nur über die Seite „Plugins →
Konnektoren“ – in der Liste „Zugänge“ ist er ausgegraut, damit nichts versehentlich verloren geht.

Eingerichtet wird ein Konnektor in einem geführten Chat: Der Admin hinterlegt dafür eine Einrichtungsanleitung
(``setup``), das Modell führt Frage für Frage durch, Geheimnisse trägt die Person in ein Formular ein (``konnektor_verbinden``),
nie in den Chat. Direkt nach einer erfolgreichen Verbindung legt sie fest, wofür der Zugang verwendet werden darf.

Ist ein Konnektor ausgeschaltet oder gelöscht, sind seine Zugänge gesperrt (kein Modell sieht sie). Ob Personen
daneben noch freie Zugänge anlegen dürfen, entscheidet der Admin (``credentials_policy.free_credentials``).

HA-frei; ``flow_*`` bekommen die HTTP-Sitzung von außen.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
import urllib.parse
from typing import Any

from . import credentials as C
from . import datarules as DR
from . import datenklasse as DK

LOGIN_FORM, LOGIN_NEXTCLOUD, LOGIN_MATRIX = "form", "nextcloud_flow", "matrix_device"
LOGINS = (LOGIN_FORM, LOGIN_NEXTCLOUD, LOGIN_MATRIX)
MAX_USERS = 200
# Wer einen Konnektor verbinden darf (Nutzer, 29.11.2026): alle Personen oder nur die eingetragenen – leer heißt dann
# niemand. Neue Konnektoren beginnen mit „Nur diese Personen“ (Oberfläche); keine Black-List.
AUD_ALL, AUD_LIST = "all", "list"
AUDIENCES = (AUD_ALL, AUD_LIST)
MAX_CONNECTORS = 30
FLOW_TIMEOUT = 20 * 60        # so lange wartet LLMitMir auf die Anmeldung im Login Flow
FLOW_INTERVAL = 3             # Sekunden zwischen zwei Abfragen
INSTRUCTIONS_MAX = 8000
MAX_CUSTOM_FIELDS = 20        # Felder eines Konnektors vom Typ Sonstiges
FIELD_RE = re.compile(r"^[A-Za-z0-9_]{1,40}$")  # wie in {{cred:Zugang:feld}}


def _clip(v: Any, n: int) -> str:
    return str(v or "").strip()[:n]


def _cid(raw: dict, i: int) -> str:
    v = str(raw.get("id") or "").strip()
    if re.match(r"^[A-Za-z0-9_-]{1,40}$", v):
        return v
    return f"kn{i}-" + hashlib.sha1(json.dumps(raw, sort_keys=True, default=str).encode()).hexdigest()[:6]


def _type_fields(typ: str) -> list[str]:
    """Felder eines Typs, die eine Person überhaupt sieht (ohne automatisch gesetzte und veraltete)."""
    spec = C.TYPES.get(typ) or {}
    hidden = set(spec.get("hidden") or []) | set(spec.get("obsolete") or [])
    return [f for f in spec.get("fields") or [] if f not in hidden]


def fields_of(k: dict) -> list[str]:
    """Alle Felder, die der Konnektor verwendet (fest vorgegeben oder von der Person eingetragen).

    Typ Sonstiges: die Felder, die der Admin anlegt (ältere Konnektoren ohne Liste: die festen Felder).
    Andere Typen: die Felder des Typs ohne die, die der Admin als „nicht verwendet“ abgeschaltet hat."""
    if k.get("type") == "other":
        custom = k.get("custom_fields")
        if custom is None:
            return [f for f in k.get("fixed") or {} if FIELD_RE.match(str(f))]
        return [f["name"] for f in custom]
    off = set(k.get("disabled") or [])
    return [f for f in _type_fields(k.get("type") or "") if f not in off]


def user_fields(k: dict | str, fixed: dict | None = None) -> list[str]:
    """Felder, die die Person selbst einträgt: alle verwendeten Felder, die der Admin nicht fest vorgibt.

    Aufruf mit dem Konnektor oder (älter) mit Typ und festen Feldern."""
    if isinstance(k, str):
        k = {"type": k, "fixed": fixed or {}}
    fx = k.get("fixed") or {}
    return [f for f in fields_of(k) if f not in fx]


def secret_of(k: dict) -> set[str]:
    """Geheime Felder: die des Typs, beim Typ Sonstiges die, die der Admin als geheim markiert."""
    if k.get("type") == "other":
        return {f["name"] for f in k.get("custom_fields") or [] if f.get("secret")}
    return set((C.TYPES.get(k.get("type") or "") or {}).get("secret") or [])


def labels_of(k: dict) -> dict[str, str]:
    """Beschriftungen der Felder: die des Typs, beim Typ Sonstiges die des Admins."""
    labels = dict((C.TYPES.get(k.get("type") or "") or {}).get("labels") or {})
    for f in k.get("custom_fields") or []:
        if f.get("label"):
            labels[f["name"]] = f["label"]
    return labels


def _stale(k: dict, fields: dict) -> list[str]:
    """Felder eines Zugangs, die der Konnektor nicht (mehr) verwendet – sie fliegen beim Angleichen raus."""
    if k.get("type") == "other":
        keep = set(fields_of(k))
        return [f for f in fields if f not in keep]
    off = set(k.get("disabled") or [])
    return [f for f in fields if f in off]


def _clean_custom(raw: Any, fixed: Any, name: str) -> list[dict]:
    """Felder eines Konnektors vom Typ Sonstiges: Name (für {{cred:Zugang:name}}), Beschriftung, geheim ja/nein."""
    if not isinstance(raw, list):
        # ältere Konnektoren: nur feste Felder, keine Liste – daraus die Felder machen
        raw = [{"name": f} for f in (fixed or {}) if FIELD_RE.match(str(f))] if isinstance(fixed, dict) else []
    out: list[dict] = []
    seen: set[str] = set()
    for f in raw:
        if not isinstance(f, dict):
            continue
        n = str(f.get("name") or "").strip()
        if not n:
            continue  # leere Zeile im Formular
        if not FIELD_RE.match(n):
            raise ValueError(f"„{name}“: Feldname „{n[:40]}“ – bitte nur Buchstaben, Ziffern und _ verwenden.")
        if n.casefold() in seen:
            raise ValueError(f"„{name}“: Das Feld „{n}“ gibt es doppelt.")
        seen.add(n.casefold())
        out.append({"name": n, "label": _clip(f.get("label"), 80), "secret": bool(f.get("secret"))})
    if len(out) > MAX_CUSTOM_FIELDS:
        raise ValueError(f"„{name}“: Höchstens {MAX_CUSTOM_FIELDS} Felder.")
    return out


def clean(raw: Any, old: list | None = None, pflicht: bool = False) -> list[dict]:
    """Konnektoren aus den Admin-Einstellungen prüfen. Geheime Felder lassen sich nicht fest vorgeben.

    Datenklasse und „personenbezogen“ (datenklasse.py): mit ``pflicht`` (Gruppen-Policy aktiv) muss ein neuer Konnektor
    eine Klasse haben; ``old`` sind die bisher gespeicherten Konnektoren (neu = ID dort unbekannt)."""
    known = {k.get("id"): k for k in old or [] if isinstance(k, dict)}
    out: list[dict] = []
    seen: set[str] = set()
    for i, k in enumerate(raw if isinstance(raw, list) else []):
        if not isinstance(k, dict):
            continue
        name = _clip(k.get("name"), 80)
        typ = k.get("type")
        if not name:
            raise ValueError("Ein Konnektor braucht einen Namen.")
        if name.casefold() in seen:
            raise ValueError(f"Den Konnektor „{name}“ gibt es doppelt.")
        seen.add(name.casefold())
        if typ not in C.TYPES:
            raise ValueError(f"„{name}“: unbekannter Typ (möglich: {', '.join(C.TYPES)}).")
        spec = C.TYPES[typ]
        custom: list[dict] = []
        disabled: list[str] = []
        if typ == "other":
            # Sonstiges: der Admin legt die Felder selbst an – sonst hätte die Person nichts einzutragen
            custom = _clean_custom(k.get("custom_fields"), k.get("fixed"), name)
            if not custom:
                raise ValueError(f"„{name}“: Lege beim Typ Sonstiges mindestens ein Feld an.")
            secret = {f["name"] for f in custom if f["secret"]}
            allowed = [f["name"] for f in custom]
        else:
            # Felder, die dieser Konnektor nicht braucht: die Person sieht sie nicht, die Prüfung verlangt sie nicht
            off = {str(f) for f in k.get("disabled") or []} if isinstance(k.get("disabled"), list) else set()
            disabled = [f for f in _type_fields(typ) if f in off]
            secret = set(spec.get("secret") or [])
            allowed = [f for f in _type_fields(typ) if f not in off]
            if not allowed:
                raise ValueError(f"„{name}“: Mindestens ein Feld muss verwendet werden.")
        fixed = {}
        for f, v in (k.get("fixed") or {}).items():
            v = _clip(v, 500)
            if not v or f in disabled:
                continue
            if f in secret:
                raise ValueError(f"„{name}“: das geheime Feld „{f}“ trägt jede Person selbst ein.")
            if f not in allowed and f not in spec.get("fields", []):
                raise ValueError(f"„{name}“: Feld „{f}“ gibt es beim Typ {spec['label']} nicht.")
            if f not in allowed:
                continue  # Feld des Typs, das nicht mehr verwendet wird
            fixed[str(f)[:60]] = v
        login = k.get("login") if k.get("login") in LOGINS else LOGIN_FORM
        if login == LOGIN_NEXTCLOUD and (typ != "webdav" or not fixed.get("url")):
            raise ValueError(f"„{name}“: Der Nextcloud Login Flow braucht den Typ Nextcloud/WebDAV mit fester Adresse.")
        if typ == "matrix":
            # Matrix gibt es nur mit Geräte-Anmeldung (kein Formular für Tokens) und fester https-Adresse des Servers
            login = LOGIN_MATRIX
            if not str(fixed.get("url") or "").startswith("https://"):
                raise ValueError(f"„{name}“: Ein Matrix-Konnektor braucht die feste https-Adresse des Matrix-Servers.")
            fixed = {"url": fixed["url"].rstrip("/")}
        elif login == LOGIN_MATRIX:
            raise ValueError(f"„{name}“: Die Matrix-Anmeldung gibt es nur beim Typ Matrix.")
        if login == LOGIN_NEXTCLOUD and {"username", "password"} & set(disabled):
            raise ValueError(f"„{name}“: Der Nextcloud Login Flow braucht die Felder Benutzername und Passwort.")
        mcp = None
        if k.get("mcp"):
            from . import mcp as MCP

            if typ not in MCP.TYPES or not str(fixed.get("url") or "").startswith("https://"):
                raise ValueError(f"„{name}“: Ein MCP-Server braucht den Typ Bearer-Token, API-Key oder Basic Auth und eine "
                                 "feste https-Adresse.")
            if secret & set(disabled):
                raise ValueError(f"„{name}“: Ein MCP-Server braucht das geheime Feld des Typs.")
            mcp = {"tools": MCP.clean_tools((k.get("mcp") or {}).get("tools") if isinstance(k.get("mcp"), dict) else [])}
        services = None
        if spec.get("services"):
            services = [s for s in (k.get("services") or spec.get("default_services") or []) if s in spec["services"]]
            if not services:
                raise ValueError(f"„{name}“: wähl aus, wofür der Konnektor gilt.")
        out.append({"id": _cid(k, i), "name": name, "type": typ, "description": _clip(k.get("description"), 500),
                    "fixed": fixed, "disabled": disabled, "custom_fields": custom, "login": login, "hosts": C.clean_hosts(k.get("hosts") or []),
                    "services": services, "instructions": _clip(k.get("instructions"), INSTRUCTIONS_MAX),
                    # Einrichtungsanleitung für den geführten Chat (nur das Modell im Einrichtungs-Chat sieht sie)
                    "setup": _clip(k.get("setup"), INSTRUCTIONS_MAX),
                    "rules": DR.clean_rules(k.get("rules"), name), "mcp": mcp,
                    **_audience(k),
                    # Datenklasse (KI-Strategie P0.3): nur der Admin setzt sie; Zugänge des Konnektors erben sie
                    **DK.konnektor_felder(k, known.get(k.get("id")) if k.get("id") else None, pflicht, name),
                    "enabled": k.get("enabled", True) is not False})
    if len(out) > MAX_CONNECTORS:
        raise ValueError(f"Höchstens {MAX_CONNECTORS} Konnektoren.")
    return out


def _users(raw: Any) -> list[str]:
    items = raw if isinstance(raw, list) else []
    out = [str(u).strip()[:64] for u in items if str(u or "").strip()]
    if len(out) > MAX_USERS:
        raise ValueError(f"Höchstens {MAX_USERS} Personen je Konnektor.")
    return list(dict.fromkeys(out))


def audience(k: dict) -> str:
    """Stellung des Schalters. Ältere Konnektoren ohne Schalter: mit Liste „Nur diese Personen“, ohne Liste „Alle
    Personen“ – so ändert sich für sie nichts (bisher hieß eine leere Liste alle)."""
    aud = k.get("audience")
    if aud in AUDIENCES:
        return aud
    return AUD_LIST if k.get("users") else AUD_ALL


def new_audience(raw: Any, old: Any) -> Any:
    """Neue Konnektoren (ID noch nicht gespeichert) ohne Schalter bekommen „Nur diese Personen“ – also erst für niemanden.
    Bestehende ohne Schalter behalten ihr bisheriges Verhalten (audience)."""
    known = {k.get("id") for k in old or [] if isinstance(k, dict)}
    for k in raw if isinstance(raw, list) else []:
        if isinstance(k, dict) and k.get("audience") not in AUDIENCES and (not k.get("id") or k.get("id") not in known):
            k["audience"] = AUD_LIST
    return raw


def _audience(k: dict) -> dict:
    """Schalter und Liste für die gespeicherte Fassung: bei „Alle Personen“ gibt es keine Liste."""
    aud = audience(k)
    return {"audience": aud, "users": _users(k.get("users")) if aud == AUD_LIST else []}


def allowed_for(k: dict, user_id: str) -> bool:
    """Darf diese Person den Konnektor verbinden und nutzen? „Alle Personen“: ja; „Nur diese Personen“: nur wer in der
    Liste steht – eine leere Liste heißt niemand."""
    if audience(k) == AUD_ALL:
        return True
    return user_id in (k.get("users") or [])


def by_id(cfg: dict, cid: str | None) -> dict | None:
    return next((k for k in cfg.get("connectors") or [] if k["id"] == cid), None) if cid else None


def enabled(cfg: dict) -> list[dict]:
    return [k for k in cfg.get("connectors") or [] if k.get("enabled", True)]


def free_allowed(cfg: dict) -> bool:
    return (cfg.get("credentials_policy") or {}).get("free_credentials", True) is not False


def locked(cred: dict, cfg: dict, user_id: str | None = None) -> bool:
    """Zugang eines Konnektors, den es nicht (mehr) gibt, der ausgeschaltet ist oder den diese Person nicht (mehr) nutzen
    darf (Schalter „Nur diese Personen“): gesperrt."""
    cid = cred.get("connector_id")
    if not cid:
        return False
    k = by_id(cfg, cid)
    if k is None or not k.get("enabled", True):
        return True
    return user_id is not None and not allowed_for(k, user_id)


def public_view(k: dict) -> dict:
    """Was jede Person vom Konnektor sieht (ohne Anleitung für das Modell)."""
    return {"id": k["id"], "name": k["name"], "type": k["type"], "description": k.get("description", ""),
            "login": k["login"], "fixed": dict(k.get("fixed") or {}), "user_fields": user_fields(k),
            "secret": sorted(secret_of(k)), "labels": {f["name"]: f["label"] for f in k.get("custom_fields") or [] if f.get("label")},
            "disabled": list(k.get("disabled") or []),
            "services": k.get("services"), "has_setup": bool(k.get("setup")),
            # Datenklasse des Konnektors (gilt für seine Zugänge); ohne Angabe die Regel für den Bestand
            "datenklasse": DK.konnektor_klasse(k), "personenbezogen": bool(k.get(DK.FELD_PB)),
            # Datenregeln: Personen sehen, dass es welche gibt und wofür (Name und Bereich), nicht als Schalter
            "rules": [{"name": r["name"], "scope": r.get("scope", "")} for r in k.get("rules") or [] if r.get("enabled", True)],
            "mcp_tools": [t["name"] for t in (k.get("mcp") or {}).get("tools") or [] if t.get("enabled", True)]
            if k.get("mcp") else None}


def connection_raw(k: dict, fields: dict, existing: dict | None = None, name: str | None = None) -> dict:
    """Eingabe für ``manage.build_credential``: feste Felder des Konnektors, eigene Felder der Person."""
    own = {f: str(v) for f, v in (fields or {}).items() if f in user_fields(k)}
    raw = {"id": (existing or {}).get("id"), "name": name or (existing or {}).get("name") or k["name"], "type": k["type"],
           "fields": {**own, **(k.get("fixed") or {})}, "scope": "dedicated", "hosts": list(k.get("hosts") or []),
           "notes": (existing or {}).get("notes") or f"Verbunden über den Konnektor „{k['name']}“."}
    if k.get("services") is not None:
        raw["services"] = list(k["services"])
    if k["type"] == "other":
        raw["secret_fields"] = sorted(secret_of(k))
    stale = _stale(k, (existing or {}).get("fields") or {})
    if stale:
        raw["remove_fields"] = stale
    return raw


def enforce(cred: dict, k: dict) -> bool:
    """Feste Felder, Server, Art und Dienste des Konnektors am Zugang durchsetzen. True, wenn sich etwas änderte."""
    def state() -> str:
        return json.dumps([cred.get("fields"), cred.get("hosts"), cred.get("scope"), cred.get("services"),
                           cred.get("secret_fields"), cred.get("unused_fields")], sort_keys=True)

    before = state()
    fields = {**(cred.get("fields") or {}), **(k.get("fixed") or {})}
    for f in _stale(k, fields):
        fields.pop(f, None)  # Feld, das der Konnektor nicht (mehr) verwendet
    cred["fields"] = fields
    if k["type"] == "other":
        cred["secret_fields"] = sorted(secret_of(k))
    if k.get("disabled"):
        cred["unused_fields"] = list(k["disabled"])  # die Prüfung verlangt sie dann nicht (credcheck.py)
    else:
        cred.pop("unused_fields", None)
    cred["hosts"] = list(k.get("hosts") or [])
    # Matrix läuft über das persönliche Konto der Person (vom Admin mit dem Konnektor freigegeben), sonst eigener Zugang
    cred["scope"] = "personal" if k["type"] == "matrix" else "dedicated"
    if k.get("services") is not None:
        cred["services"] = list(k["services"])
        cred["access"] = {s: (cred.get("access") or {}).get(s, "read") for s in k["services"]}
    return state() != before


def sync(meta: dict, cfg: dict) -> int:
    """Alle Zugänge einer Person an ihre Konnektoren angleichen (nach Änderungen des Admins). Zahl der geänderten."""
    n = 0
    for cred in (meta.get("credentials") or {}).values():
        k = by_id(cfg, cred.get("connector_id"))
        if k and enforce(cred, k):
            cred.pop("check", None)  # andere Adresse: die alte Prüfung sagt nichts mehr aus
            n += 1
    return n


def connection_of(creds: dict, cid: str) -> dict | None:
    return next((c for c in creds.values() if c.get("connector_id") == cid), None)


def connections_of(creds: dict, cid: str) -> list[dict]:
    """Alle Verbindungen einer Person mit diesem Konnektor (ältere zuerst)."""
    return sorted((c for c in creds.values() if c.get("connector_id") == cid), key=lambda c: c.get("created") or 0)


def connection_ids(skill: dict, creds: dict) -> list[str]:
    """Die Verbindungen (Zugänge eines Konnektors), zu denen der Skill gehört – in der Reihenfolge seiner Zugangsliste."""
    return [cid for cid in skill.get("credentials") or [] if (creds.get(cid) or {}).get("connector_id")]


def skills_of(skills: dict, cred_id: str) -> list[dict]:
    """Alle Skills, die zu einer Verbindung gehören (nach Name sortiert)."""
    return sorted((s for s in skills.values() if cred_id in (s.get("credentials") or [])),
                  key=lambda s: str(s.get("name") or "").casefold())


def hidden_skills(skills: dict, creds: dict, usable: dict) -> set[str]:
    """Skills, die ein Lauf nicht sieht: Sie haben Verbindungen, aber keine davon ist hier nutzbar (Konnektor aus oder
    gesperrt, bei einem externen Modell nicht freigegeben). Ein Skill ohne Verbindung ist nie betroffen; mit mehreren
    reicht eine nutzbare."""
    out = set()
    for sid, s in skills.items():
        conns = connection_ids(s, creds)
        if conns and not any(c in usable for c in conns):
            out.add(sid)
    return out


def set_links(skills: dict, cred_id: str, add: list[str] | None = None, remove: list[str] | None = None) -> list[str]:
    """Skills einer Verbindung zuordnen (``add``) oder lösen (``remove``), je als Skill-Ids. Gibt die Ids der geänderten Skills
    zurück. Der Skill bleibt, wie er ist; nur seine Zugangsliste ändert sich."""
    changed = []
    for sid in add or []:
        s = skills.get(sid)
        if s is not None and cred_id not in (s.get("credentials") or []):
            s["credentials"] = [*(s.get("credentials") or []), cred_id]
            changed.append(sid)
    for sid in remove or []:
        s = skills.get(sid)
        if s is not None and cred_id in (s.get("credentials") or []):
            s["credentials"] = [c for c in s["credentials"] if c != cred_id]
            changed.append(sid)
    return changed


def migrate_skills(meta: dict) -> int:
    """Vor ADR-0021 gehörte ein Skill über ``connection_id`` (und ``connector_id``) fest zu einer Verbindung; die Id stand schon
    in seiner Zugangsliste. Jetzt zählt nur die Zugangsliste: die beiden Felder entfallen (Rückgabe: Zahl geänderter Skills)."""
    n = 0
    creds = meta.get("credentials") or {}
    for s in (meta.get("skills") or {}).values():
        if "connection_id" not in s and "connector_id" not in s:
            continue
        cid = s.pop("connection_id", None)
        s.pop("connector_id", None)
        if cid and cid in creds and cid not in (s.get("credentials") or []):
            s["credentials"] = [*(s.get("credentials") or []), cid]
        n += 1
    return n


def owner_hint(cred: dict, cfg: dict, what: str) -> str:
    """Meldung, wenn der Zugang einer Verbindung außerhalb der Konnektor-Seite geändert werden soll."""
    k = by_id(cfg, cred.get("connector_id"))
    name = k["name"] if k else "einem Konnektor"
    return (f"{what} „{cred.get('name')}“ gehört zum Konnektor „{name}“ und lässt sich nur auf der Seite "
            "„Konnektoren“ ändern oder löschen – sonst funktioniert der Konnektor nicht mehr.")


def clean_options(k: dict, cred: dict, opts: dict) -> dict:
    """Wofür eine Verbindung verwendet werden darf – direkt nach dem Verbinden gewählt (Assistent der Konnektoren).

    Exchange-Typen: je Dienst des Konnektors „read“ oder „write“. Andere Typen: ``readonly`` (nur lesen) ja/nein.
    Dazu die Freigabe für externe Modelle und ein Ablaufdatum. Nicht genannte Einstellungen bleiben, wie sie sind."""
    out: dict[str, Any] = {}
    svc = cred.get("services") if cred.get("services") is not None else k.get("services")
    if isinstance(opts.get("access"), dict) and svc:
        out["access"] = {s: ("write" if opts["access"].get(s) == "write" else "read") for s in svc}
    if "readonly" in opts and not (C.TYPES.get(k["type"]) or {}).get("services"):
        out["readonly"] = bool(opts["readonly"])
    if "external" in opts:
        out["external"] = bool(opts["external"])
    if "valid_until" in opts:
        v = str(opts.get("valid_until") or "").strip()
        if v and not re.match(r"^\d{4}-\d{2}-\d{2}$", v):
            raise ValueError("Ablaufdatum bitte als JJJJ-MM-TT.")
        out["valid_until"] = v
    return out


def options_text(cred: dict) -> str:
    """Kurz, wofür die Verbindung verwendet werden darf (für das Modell im Einrichtungs-Chat)."""
    if cred.get("services"):
        acc = C.access_text(cred)
        rights = ", ".join(f"{n}: {r}" for n, r in acc.items())
    else:
        rights = "nur lesen" if C.read_only(cred) else "lesen und schreiben"
    parts = [f"Rechte: {rights}"]
    parts.append("für externe Modelle freigegeben" if cred.get("external") else "für externe Modelle gesperrt")
    if cred.get("valid_until"):
        parts.append(f"gültig bis {cred['valid_until']}")
    return "; ".join(parts)


def setup_prompt(k: dict, cred: dict | None, skills: list[dict] | None, person: str) -> str:
    """Abschnitt im Systemprompt des geführten Einrichtungs-Chats."""
    spec = C.TYPES.get(k["type"]) or {}
    labels = labels_of(k)
    secret = secret_of(k)
    own = [labels.get(f, f) + (f" (Feld `{f}`)" if k["type"] == "other" else "") + (" – geheim" if f in secret else "")
           for f in user_fields(k)]
    fixed = [f"{labels.get(f, f)} = {v}" for f, v in (k.get("fixed") or {}).items()]
    lines = [
        f"## Einrichtung des Konnektors „{k['name']}“",
        f"Dieser Chat ist ein geführter Einrichtungs-Assistent: Du richtest mit {person} den Konnektor „{k['name']}“ "
        f"({spec.get('label', k['type'])}) ein" + (f" – genauer: die bestehende Verbindung „{cred['name']}“ ändern" if cred else "")
        + ". So gehst du vor:",
        "1. Begrüße kurz und erkläre in ein, zwei Sätzen, was der Konnektor kann. Dann führe Schritt für Schritt durch "
        "die Anleitung unten: **immer nur eine Frage oder ein Schritt pro Nachricht**, warte auf die Antwort, hilf bei "
        "Problemen. Kurze, klare Sätze, nummerierte Klickwege mit den Namen, die die Person auf dem Bildschirm sieht.",
        "2. Passwörter, Tokens und Schlüssel schreibt die Person **nie** in den Chat. Sobald sie die Anmeldedaten bereit "
        "hat, rufe `konnektor_verbinden` auf: Dann erscheint ein Formular, in das sie sie einträgt – du siehst sie nie. "
        "Schreibt sie trotzdem ein Geheimnis in den Chat, bitte sie, es zu widerrufen bzw. zu ändern und das neue ins "
        "Formular einzutragen. Im Formular wählt sie nach erfolgreicher Verbindung auch, wofür der Zugang verwendet werden "
        "darf (nur lesen oder auch schreiben, externe Modelle). Schlägt die Prüfung fehl, hilf bei der Fehlersuche und "
        "rufe das Werkzeug erneut auf.",
        "3. Nach erfolgreicher Verbindung frag, ob ein Skill hinterlegt werden soll, damit LLMitMir diesen Zugang immer "
        "auf eine bestimmte Art verwendet (z. B. welches Projekt, welche Ordner, welche Regeln). Wenn ja: Erfrage das "
        "Nötige, formuliere den Skill und lege ihn mit `konnektor_skill` an – die Person bestätigt ihn. Der Skill wird "
        "dieser Verbindung zugeordnet; ein vorhandener Skill lässt sich mit `skill_save` (Feld `zugaenge`) zuordnen.",
        "4. Fasse zum Schluss in zwei, drei Sätzen zusammen, was eingerichtet ist. Zugang und Skill findet die Person "
        "später auf der Seite „Plugins → Konnektoren“.",
        f"Die Person trägt selbst ein: {', '.join(own) or 'nichts (Anmeldung im Browser)'}."
        + (f" Fest vorgegeben vom Admin: {'; '.join(fixed)}." if fixed else "")
        + (f" Nicht verwendet (nicht danach fragen): {', '.join(labels.get(f, f) for f in k['disabled'])}."
           if k.get("disabled") else ""),
    ]
    if k.get("login") == LOGIN_MATRIX:
        lines.append("Anmeldung mit dem Matrix-Konto: Im Formular klickt die Person auf „Mit Matrix anmelden“, öffnet den "
                     "Link und bestätigt den Code mit ihrem Konto. Danach gibt sie einmal den Sicherheitsschlüssel aus "
                     "Element ein (Element: Einstellungen → Sicherheit → Sicherung) und legt ein Entsperr-Kennwort fest. "
                     "Beides nie in den Chat. Danach wählt sie die Räume, die LLMitMir sehen darf.")
    if k.get("login") == LOGIN_NEXTCLOUD:
        lines.append("Anmeldung über den Nextcloud Login Flow: Im Formular klickt die Person auf „Mit Nextcloud anmelden“, "
                     "meldet sich im neuen Fenster an und erlaubt den Zugriff; LLMitMir bekommt ein eigenes App-Passwort.")
    if spec.get("hint"):
        lines.append(f"Hinweis zum Typ: {spec['hint']}")
    if k.get("description"):
        lines.append(f"Beschreibung des Admins: {k['description']}")
    lines.append("### Einrichtungsanleitung des Admins\n" + (k.get("setup") or "(Keine eigene Anleitung hinterlegt – "
                 "erkläre allgemein, woher die Person die Anmeldedaten bekommt, z. B. ein App-Passwort oder ein eigener "
                 "Token mit möglichst wenigen Rechten.)"))
    if cred:
        lines.append(f"Bestehende Verbindung „{cred['name']}“: {options_text(cred)}."
                     + (f" Zugehörige Skills: {', '.join('„' + s['name'] + '“' for s in skills)} – ändern mit `konnektor_skill` "
                        "(Name angeben)." if skills else ""))
    return "\n".join(lines)


_NUMBERED = re.compile(r"^(.*\S) \((\d+)\)$")


def unique_name(creds: dict, base: str, own_id: str | None = None) -> str:
    """``base``, oder – ist der Name vergeben – der erste freie ``Stamm (n)`` ab 2. Eine Nummer am Ende zählt weiter
    statt sich zu verdoppeln: „GitLab (2)“ vergeben → „GitLab (3)“, nicht „GitLab (2) (2)“. Ohne Obergrenze (Konnektoren
    lassen sich beliebig oft verbinden). Gegenstück im Frontend: ``freeName`` in ``conngroups.ts``."""
    names = {str(c.get("name") or "").casefold() for c in creds.values() if c.get("id") != own_id}
    if base.casefold() not in names:
        return base
    m = _NUMBERED.match(base)
    stem = m.group(1) if m else base
    n = 2
    while f"{stem} ({n})".casefold() in names:
        n += 1
    return f"{stem} ({n})"


def prompt_section(creds: dict, cfg: dict) -> str:
    """Anleitungen der verbundenen Konnektoren für den Systemprompt (nur für sichtbare Zugänge)."""
    parts = []
    for c in creds.values():
        k = by_id(cfg, c.get("connector_id"))
        if not k or not k.get("enabled", True):
            continue
        rules = DR.prompt_lines([r for r in k.get("rules") or [] if r.get("enabled", True)])
        body = "\n\n".join(x for x in (k.get("instructions") or "", rules) if x)
        if body:
            parts.append(f"### {k['name']} (Zugang „{c['name']}“)\n{body}")
    if not parts:
        return ""
    return ("## Konnektoren\nDiese Anbindungen hat der Admin vorbereitet; die Anleitungen gelten für die Arbeit mit "
            "dem jeweiligen Zugang.\n\n" + "\n\n".join(parts))


# ------------------------------------------------------------------ Nextcloud Login Flow v2

def nextcloud_base(url: str) -> str:
    """Basisadresse der Nextcloud aus der WebDAV-Adresse (alles vor /remote.php)."""
    u = str(url or "").strip().rstrip("/")
    i = u.find("/remote.php")
    if i >= 0:
        u = u[:i]
    parts = urllib.parse.urlsplit(u)
    if parts.scheme != "https" or not parts.hostname:
        raise ValueError("Der Login Flow braucht eine https-Adresse der Nextcloud.")
    return u


async def flow_start(session, base: str) -> dict:
    """Login Flow beginnen → {"login": URL für den Browser, "endpoint", "token"} (nur an die Nextcloud selbst)."""
    async with session.post(f"{base}/index.php/login/v2", headers={"User-Agent": "LLMitMir", "OCS-APIRequest": "true"},
                            timeout=20) as r:
        if r.status != 200:
            raise ValueError(f"Die Nextcloud lehnt den Login Flow ab (HTTP {r.status}).")
        data = await r.json(content_type=None)
    poll = data.get("poll") or {}
    login, endpoint, token = data.get("login"), poll.get("endpoint"), poll.get("token")
    if not (login and endpoint and token):
        raise ValueError("Unerwartete Antwort der Nextcloud auf den Login Flow.")
    for u in (login, endpoint):
        if not str(u).startswith("https://") or C.host_of(u) != C.host_of(base):
            raise ValueError("Die Nextcloud verweist für den Login auf einen anderen Server – abgebrochen.")
    return {"login": login, "endpoint": endpoint, "token": token}


async def flow_poll(session, endpoint: str, token: str) -> dict | None:
    """Einmal nachfragen: None, solange die Person sich noch nicht angemeldet hat; sonst loginName und appPassword."""
    async with session.post(endpoint, data={"token": token}, headers={"User-Agent": "LLMitMir"}, timeout=20) as r:
        if r.status == 404:
            return None
        if r.status != 200:
            raise ValueError(f"Login Flow: HTTP {r.status}")
        data = await r.json(content_type=None)
    if not data.get("loginName") or not data.get("appPassword"):
        raise ValueError("Login Flow: Antwort ohne Anmeldedaten.")
    return {"username": data["loginName"], "password": data["appPassword"]}


def flow_expired(started: float, now_ts: float | None = None) -> bool:
    return (now_ts or time.time()) - started > FLOW_TIMEOUT

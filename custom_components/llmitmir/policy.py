"""Zentrale Prüfungen für Zugänge: Freigabe je Agent und Einstufung (HA-frei, testbar).

**Freigabe je Agent.** Ein Zugang ist in einem Chat oder Cowork erst nutzbar, wenn die Person ihn freigibt:
*einmal* (nur dieser Aufruf), *für diesen Chat/dieses Cowork* (``chat["cred_ok"]``) oder *nicht* (der Lauf macht ohne
ihn weiter). Vorab erlaubt sind die Zugänge, die einem Projekt zugeordnet sind (``project["credentials"]``) – für alle
Chats und Coworks darin. Teilaufgaben nutzen die Freigaben ihres Hauptchats. Unbeaufsichtigte Läufe (geplante
Aufgaben, Kacheln) fragen nie: Erlaubt ist nur, was die Aufgabe (``task["cred_allow"]``) oder ihr Projekt vorab erlaubt.

**Werkzeuggruppen im Projekt.** Ein vorab erlaubter Zugang nützt nur, wenn auch seine Werkzeuge da sind. Darum schaltet
ein Projekt in seinen Chats und Coworks die Werkzeuggruppen seiner Zugänge ein (``project_groups``, z. B. „dav“ für
Nextcloud, „mcp“ für einen MCP-Konnektor), dazu die Gruppen, die dort mit „Immer erlauben“ freigegeben wurden
(``project["grant_groups"]``). Was das Projekt unter „Werkzeuge & Freigaben“ ausgeschaltet hat, bleibt aus; schreibende
Aktionen fragen weiter wie eingestellt.

**Einstufung.** Jeder Zugang hat eine Art (``cred["scope"]``): ein eigener LLMitMir-Zugang im Nutzerkontext des
Zielsystems (empfohlen), die persönlichen Zugangsdaten der Person (abgeraten) oder ein zentraler Systemzugang (nur,
wenn der Admin es erlaubt). Ohne Erlaubnis sind zentrale Zugänge gesperrt – kein Modell sieht oder nutzt sie.
"""
from __future__ import annotations

from typing import Any

# Einstufung eines Zugangs
SCOPE_DEDICATED, SCOPE_PERSONAL, SCOPE_CENTRAL = "dedicated", "personal", "central"
SCOPES = (SCOPE_DEDICATED, SCOPE_PERSONAL, SCOPE_CENTRAL)
SCOPE_LABELS = {
    SCOPE_DEDICATED: "Eigener LLMitMir-Zugang in meinem Nutzerkontext",
    SCOPE_PERSONAL: "Meine persönlichen Zugangsdaten",
    SCOPE_CENTRAL: "Zentraler Systemzugang",
}
# Argument „art“ des Werkzeugs credential_save
SCOPE_WORDS = {"eigener": SCOPE_DEDICATED, "persoenlich": SCOPE_PERSONAL, "persönlich": SCOPE_PERSONAL,
               "zentral": SCOPE_CENTRAL, **{s: s for s in SCOPES}}

# Ergebnis der Prüfung
ALLOW, DENY, ASK = "allow", "deny", "ask"

# Tipps je Zugangstyp: wie man einen eigenen Zugang im Nutzerkontext anlegt
TYPE_TIPS = {
    "webdav": "Nextcloud: unter Einstellungen → Sicherheit ein eigenes App-Passwort „LLMitMir“ erzeugen – nicht das "
              "Login-Passwort. Es lässt sich jederzeit einzeln widerrufen.",
    "basic": "Ein eigenes Konto oder ein eigenes App-Passwort für LLMitMir anlegen, mit nur den nötigen Rechten.",
    "bearer": "Einen eigenen Token für LLMitMir erzeugen (z. B. GitLab: Personal oder Project Access Token) – mit "
              "minimalen Rechten und Ablaufdatum.",
    "gitlab": "Im GitLab unter Profil → Access Tokens einen eigenen Token für LLMitMir erzeugen (Personal oder Project Access Token) – "
              "mit dem Recht read_api, Ablaufdatum und sonst nichts.",
    "header": "Einen eigenen API-Schlüssel nur für LLMitMir erzeugen, mit minimalen Rechten.",
    "telegram": "Einen eigenen Bot über @BotFather anlegen, der nur für LLMitMir da ist.",
    "imap": "Wenn möglich ein App-Passwort für LLMitMir statt des Postfach-Passworts verwenden.",
    "ews": "Wenn der Server es erlaubt, ein eigenes Konto oder App-Passwort für LLMitMir verwenden.",
    "matrix": "Matrix läuft mit deinem eigenen Konto als eigenes Gerät „LLMitMir“ – nur über den Konnektor des Admins. "
              "Das Gerät kannst du jederzeit in der Kontoverwaltung deines Matrix-Servers abmelden.",
    "gwdg": "Die GWDG kennt keine App-Passwörter für Exchange – hier geht es nur mit den persönlichen Zugangsdaten. "
            "Dann bitte „Meine persönlichen Zugangsdaten“ wählen.",
    "other": "Einen eigenen Zugang nur für LLMitMir anlegen, im Nutzerkontext und mit minimalen Rechten.",
}

GENERAL_HINT = ("Für LLMitMir bitte einen **eigenen Zugang** verwenden, der im Zielsystem in deinem Nutzerkontext läuft "
                "(z. B. ein App-Passwort oder ein eigener Token mit minimalen Rechten). Nicht deine persönlichen "
                "Anmeldedaten und keine zentralen Systemzugänge – die nur im Notfall und nur, wenn der Admin es erlaubt.")


def clean_scope(value: Any, allow_central: bool, old: str | None = None, required: bool = True) -> str | None:
    """Einstufung prüfen. Ohne Angabe bleibt die alte (oder keine, wenn nicht verlangt)."""
    if value in (None, ""):
        if old:
            return old
        if required:
            raise ValueError("Wähl die Art des Zugangs: eigener LLMitMir-Zugang (empfohlen), persönliche Zugangsdaten "
                             "oder zentraler Systemzugang.")
        return None
    scope = SCOPE_WORDS.get(str(value).strip().casefold())
    if scope is None:
        raise ValueError(f"Unbekannte Art „{value}“ (möglich: eigener, persoenlich, zentral).")
    if scope == SCOPE_CENTRAL and not allow_central and old != SCOPE_CENTRAL:
        raise ValueError("Zentrale Systemzugänge hat der Admin nicht erlaubt. Bitte einen eigenen Zugang im Nutzerkontext "
                         "anlegen.")
    return scope


def locked(cred: dict, allow_central: bool) -> bool:
    """Gesperrt, weil zentral und vom Admin nicht erlaubt."""
    return cred.get("scope") == SCOPE_CENTRAL and not allow_central


def scope_hint(cred_type: str, scope: str | None) -> str:
    """Hinweis für Formular und Änderungskarte."""
    parts = [TYPE_TIPS.get(cred_type or "", TYPE_TIPS["other"])]
    if scope == SCOPE_PERSONAL:
        parts.append("Persönliche Zugangsdaten geben dem Modell alle deine Rechte – nur nutzen, wenn es keinen eigenen "
                     "Zugang gibt.")
    elif scope == SCOPE_CENTRAL:
        parts.append("Ein zentraler Systemzugang ist nicht an dich gebunden und hat oft weitreichende Rechte – nur im "
                     "Notfall.")
    return " ".join(parts)


def _ids(value: Any) -> set[str]:
    return {str(x) for x in value} if isinstance(value, (list, tuple, set)) else set()


def cred_verdict(cred_id: str, *, chat: dict | None = None, root: dict | None = None, project: dict | None = None,
                 task: dict | None = None, run_ok: set | None = None, run_no: set | None = None) -> tuple[str, str]:
    """Darf dieser Agent den Zugang nutzen? → (ALLOW | DENY | ASK, Quelle).

    ``root`` ist der Hauptchat einer Teilaufgabe, ``run_ok``/``run_no`` sind Antworten aus dem laufenden Lauf."""
    if run_no and cred_id in run_no:
        return DENY, "run"
    if run_ok and cred_id in run_ok:
        return ALLOW, "run"
    if project and cred_id in _ids(project.get("credentials")):
        return ALLOW, "project"
    if task is not None:
        if cred_id in _ids(task.get("cred_allow")) or cred_id == ((task.get("env") or {}).get("zugang") or None):
            # der Zugang des Ordners, den die Eigentümerin bzw. der Eigentümer der Aufgabe gewählt hat (Code)
            return ALLOW, "task"
        return DENY, "task"
    for c in (chat, root):
        if c and cred_id in _ids(c.get("cred_ok")):
            return ALLOW, "chat"
    return ASK, ""


def grant(chat: dict, cred_id: str) -> bool:
    """„Für diesen Chat erlauben“ merken. True, wenn sich etwas geändert hat."""
    ok = list(chat.get("cred_ok") or [])
    if cred_id in ok:
        return False
    chat["cred_ok"] = ok + [cred_id]
    return True


def revoke(chat: dict, cred_id: str) -> bool:
    ok = list(chat.get("cred_ok") or [])
    if cred_id not in ok:
        return False
    chat["cred_ok"] = [x for x in ok if x != cred_id]
    return True


def migrate_tasks(meta: dict) -> int:
    """Einmalig beim Update auf 1.3.0: Aufgaben ohne eigene Zugangsliste bekommen alle Zugänge, die es gerade gibt –
    sonst stünden sie nach dem Update ohne ihre Zugänge da. ``cred_allow_migrated`` markiert sie zur Durchsicht."""
    all_ids = sorted((meta.get("credentials") or {}).keys())
    n = 0
    for task in (meta.get("tasks") or {}).values():
        if isinstance(task, dict) and "cred_allow" not in task:
            task["cred_allow"] = list(all_ids)
            if all_ids:
                task["cred_allow_migrated"] = True
            n += 1
    return n


def clean_cred_allow(value: Any, creds: dict) -> list[str]:
    """Zugangsliste einer Aufgabe: nur vorhandene Zugänge, Namen oder IDs."""
    out: list[str] = []
    for v in value if isinstance(value, (list, tuple)) else []:
        v = str(v or "").strip()
        hit = creds.get(v) or next((c for c in creds.values() if str(c.get("name", "")).casefold() == v.casefold()), None)
        if hit is None:
            raise ValueError(f"Zugang „{v}“ gibt es nicht.")
        if hit["id"] not in out:
            out.append(hit["id"])
    return out


# Werkzeuggruppen, mit denen ein Zugang eines Typs genutzt wird (Exchange je Dienst, siehe cred_groups)
TYPE_GROUPS: dict[str, frozenset[str]] = {
    "webdav": frozenset({"dav"}),
    "basic": frozenset({"http"}),
    "bearer": frozenset({"http"}),
    "header": frozenset({"http"}),
    "telegram": frozenset({"http"}),
    "imap": frozenset({"mail"}),
    "matrix": frozenset({"matrix"}),
}


def _credentials():
    """credentials.py erst beim Gebrauch laden: policy.py wird in Tests auch ohne Paket geladen (changes.py)."""
    try:
        from . import credentials
    except ImportError:
        from importlib import util as _u
        from pathlib import Path as _P

        spec = _u.spec_from_file_location("lm_policy_credentials", _P(__file__).with_name("credentials.py"))
        credentials = _u.module_from_spec(spec)
        spec.loader.exec_module(credentials)
    return credentials


def cred_groups(cred: dict, mcp: bool = False) -> set[str]:
    """Werkzeuggruppen, die ein Zugang braucht. ``mcp``: der Zugang verbindet einen Konnektor mit MCP-Werkzeugen."""
    t = cred.get("type") or ""
    C = _credentials()
    g = set(TYPE_GROUPS.get(t, ()))
    if t in ("ews", "gwdg"):
        if C.access(cred, "mail"):
            g.add("mail")
        if C.access(cred, "calendar") or C.access(cred, "contacts"):
            g.add("ews" if C.is_ews(cred) else "dav")  # ältere GWDG-Zugänge über DavMail: CalDAV
    if t == "other" and cred.get("fields"):
        g.add("http")  # Sonstiges mit eigenen Feldern (z. B. Adresse und Token): über {{cred:…}} in HTTP-Anfragen
    if mcp:
        g.add("mcp")
    return g


def project_groups(project: dict | None, creds: dict, mcp_cred_ids: set | None = None) -> set[str]:
    """Werkzeuggruppen, die ein Projekt in seinen Chats und Coworks ohne Rückfrage einschaltet: die seiner vorab
    erlaubten Zugänge (nur die hier nutzbaren aus ``creds``) und die dort mit „Immer erlauben“ freigegebenen."""
    if not project:
        return set()
    g = {str(x) for x in project.get("grant_groups") or []}
    mcp_ids = mcp_cred_ids or set()
    for cid in _ids(project.get("credentials")):
        if (c := creds.get(cid)) is not None:
            g |= cred_groups(c, cid in mcp_ids)
    return g


def grant_group(project: dict, group: str) -> bool:
    """„Immer erlauben“ für eine Werkzeuggruppe im Projekt merken. True, wenn sich etwas geändert hat."""
    cur = list(project.get("grant_groups") or [])
    if group in cur:
        return False
    project["grant_groups"] = cur + [group]
    return True


# ---------------------------------------------------------------------------------- Zugänge: einmal je Kategorie
# Ein Zugang fragt nicht je Aufruf, sondern einmal je Art der Nutzung (Rückmeldung 30.11.2026, mit und ohne
# Auto-Modus): „Darf ich mit ‚Exchange‘: Kontakte suchen?“ – „Für diesen Chat erlauben“ gilt dann im ganzen Chat samt
# Teilaufgaben (am Hauptchat gemerkt, ``chat["cred_cats"]``), nicht dauerhaft. Schreibendes fragt außerhalb des
# Auto-Modus weiter einzeln (eigene Karte).
CAT_LABELS = {
    "mail_lesen": "Mails lesen", "mail_aendern": "Mails ändern", "mail_senden": "Mails senden",
    "kalender_lesen": "Kalender lesen", "kalender_aendern": "Termine ändern",
    "kontakte": "Kontakte suchen", "kontakte_aendern": "Kontakte ändern",
    "dateien_lesen": "Dateien lesen", "dateien_schreiben": "Dateien schreiben",
    "abrufen": "Daten abrufen", "senden": "Daten senden", "werkbank": "in der Werkbank nutzen",
}
_TOOL_CATS = {
    "mail_folders": "mail_lesen", "mail_list": "mail_lesen", "mail_read": "mail_lesen",
    "mail_change": "mail_aendern", "mail_send": "mail_senden",
    "ews_events": "kalender_lesen", "caldav_events": "kalender_lesen", "caldav_changes": "kalender_lesen",
    "ews_save": "kalender_aendern", "ews_contacts": "kontakte",
    "dav_list": "dateien_lesen", "dav_read": "dateien_lesen", "dav_write": "dateien_schreiben",
    "web_fetch": "abrufen", "shell": "werkbank",
}
CATS_MAX = 50  # so viele Kategorien merkt sich ein Chat je Zugang höchstens


def category(name: str, args: dict, label: str = "") -> tuple[str, str]:
    """Art der Nutzung eines Zugangs durch diesen Aufruf: (Schlüssel, Bezeichnung für die Karte)."""
    args = args if isinstance(args, dict) else {}
    if name == "caldav_entry":
        key = "kalender_lesen" if str(args.get("aktion") or "suchen").casefold() == "suchen" else "kalender_aendern"
    elif name == "dav_request":
        pfad = str(args.get("pfad") or "").strip("/").casefold()
        read = str(args.get("methode") or "").upper() in {"GET", "PROPFIND", "REPORT", "OPTIONS", "HEAD"}
        if pfad.startswith("calendars"):
            key = "kalender_lesen" if read else "kalender_aendern"
        elif pfad.startswith("addressbooks"):
            key = "kontakte" if read else "kontakte_aendern"
        else:
            key = "dateien_lesen" if read else "dateien_schreiben"
    elif name == "http_request":
        key = "abrufen" if str(args.get("methode") or "GET").upper() in ("GET", "HEAD") else "senden"
    elif name in _TOOL_CATS:
        key = _TOOL_CATS[name]
    else:
        return f"tool:{name}", label or name  # Konnektoren, MCP: je Werkzeug
    return key, CAT_LABELS[key]


def cat_allowed(chat: dict | None, cred_id: str, cat: str) -> bool:
    cats = (chat or {}).get("cred_cats")
    return isinstance(cats, dict) and cat in (cats.get(cred_id) or [])


def grant_cat(chat: dict, cred_id: str, cat: str) -> bool:
    """Art der Nutzung für diesen Zugang im Chat erlauben (am Hauptchat, gilt für seine Teilaufgaben). True, wenn neu."""
    cats = chat.get("cred_cats") if isinstance(chat.get("cred_cats"), dict) else {}
    chat["cred_cats"] = cats
    lst = list(cats.get(cred_id) or [])
    if cat in lst:
        return False
    cats[cred_id] = (lst + [cat])[-CATS_MAX:]
    return True


def revoke_cats(chat: dict, cred_ids: set[str]) -> bool:
    """Erlaubte Arten dieser Zugänge im Chat zurücknehmen (Admin: Freigaben entziehen). True, wenn sich etwas änderte."""
    cats = chat.get("cred_cats")
    if not isinstance(cats, dict) or not any(c in cats for c in cred_ids):
        return False
    chat["cred_cats"] = {k: v for k, v in cats.items() if k not in cred_ids}
    return True

"""Credentials ("Zugänge"): types, placeholder resolution and scrubbing.

The model never sees secret values. Tools take the *name* of a credential and inject
authentication server-side; free-form requests may contain placeholders
``{{cred:<name>:<field>}}`` which are replaced right before the request is sent.
Every tool result is scrubbed of all secret values of the user.
"""
from __future__ import annotations

import json
import re
from datetime import date
from typing import Any

# So viele Tage vor dem Ablaufdatum warnt die Oberfläche (und ein fehlgeschlagener Aufruf nennt den Grund)
EXPIRY_WARN_DAYS = 14

# type -> (fields in order, secret fields)
TYPES: dict[str, dict[str, Any]] = {
    "webdav": {"label": "Nextcloud / WebDAV / CalDAV", "fields": ["url", "username", "password", "share_token"],
               "secret": {"password"}, "hint": "url = Basis-URL, z. B. https://cloud.example.org (oder Freigabe-Link)"},
    "basic": {"label": "HTTP Basic Auth", "fields": ["url", "username", "password"], "secret": {"password"}},
    "bearer": {"label": "Bearer-Token", "fields": ["url", "token"], "secret": {"token"}},
    # GitLab als eigener Typ (wie Bearer-Token, aber für Laien verständlich): nur Adresse und Token. LLMitMir liest bei der
    # Prüfung Ablauf und Rechte des Tokens selbst aus (credcheck.py) und meldet fehlende Rechte.
    "gitlab": {"label": "GitLab", "fields": ["url", "token"], "secret": {"token"},
               "labels": {"url": "Adresse des GitLab-Servers", "token": "Access Token"},
               "placeholders": {"url": "https://gitlab.example.org"},
               "hint": "Adresse deines GitLab-Servers und ein eigener Access Token (GitLab: Profil → Access Tokens, mindestens "
                       "das Recht read_api, mit Ablaufdatum). Soll LLMitMir Code damit Dateien anlegen und ändern, braucht der "
                       "Token das Recht api – read_repository und write_repository gelten nur für git selbst, nicht für die "
                       "GitLab-API. LLMitMir prüft den Token selbst: Gültigkeit, Ablaufdatum und Rechte."},
    "header": {"label": "API-Key im Header", "fields": ["url", "header", "key"], "secret": {"key"}},
    "telegram": {"label": "Telegram-Bot", "fields": ["token", "chat_ids"], "secret": {"token"}},
    "imap": {"label": "E-Mail (IMAP/SMTP)", "fields": ["imap_host", "smtp_host", "username", "password"], "secret": {"password"}},
    # Matrix (Element) mit dem persönlichen Konto: entsteht nur über die Geräte-Anmeldung eines Konnektors (ws.py,
    # matrix_auth.py). Tokens und Schlüssel liegen verschlüsselt im Tresor (matrix_vault.py) – entsperrt nur mit dem
    # Kennwort der Person, nach jedem Neustart gesperrt. Räume sind opt-in (Liste „rooms“ am Zugang).
    "matrix": {"label": "Matrix (Element)", "fields": ["url", "auth_url", "user_id", "device_id", "client_id", "vault"],
               "secret": {"vault"},
               "hidden": ["auth_url", "user_id", "device_id", "client_id", "vault"],
               "labels": {"url": "Matrix-Server", "user_id": "Konto", "device_id": "Gerät"},
               "placeholders": {"url": "https://matrix.example.org"},
               "hint": "Matrix-Konto (z. B. Element): Anmeldung im Browser als eigenes Gerät „LLMitMir“, dann einmal den "
                       "Sicherheitsschlüssel aus Element eingeben und ein Entsperr-Kennwort festlegen. Nach jedem "
                       "Neustart von Home Assistant ist der Zugang gesperrt, bis du ihn entsperrst."},
    "other": {"label": "Sonstiges (Schlüssel/Wert)", "fields": [], "secret": set()},
    # Exchange Web Services als eigener Typ: beliebiger Exchange-Server mit eigenen Endpunkten (Kalender, Kontakte).
    # Wer nur einen Exchange hat (nicht die GWDG), trägt Adresse, Benutzer und Passwort selbst ein.
    "ews": {"label": "Exchange (EWS)", "fields": ["url", "username", "password"], "secret": {"password"},
            "services": {"mail": "E-Mail-Postfach", "calendar": "Kalender", "contacts": "Kontakte"},
            "service_fields": {},
            "default_services": ["mail", "calendar", "contacts"],
            "labels": {"url": "EWS-Adresse", "username": "Benutzername", "password": "Passwort"},
            "placeholders": {"url": "https://server.example.org/EWS/Exchange.asmx",
                             "username": "z. B. vorname.nachname@example.org oder DOMAIN\\benutzer"},
            "hint": "Exchange Web Services: die Adresse der Exchange.asmx deines Servers, dazu Benutzername und Passwort. "
                    "Postfach, Kalender und Kontakte laufen alle über diese eine Schnittstelle – kein IMAP, kein SMTP."},
    # GWDG-Exchange (Uni-Konto) – wie in calmerge gibt die Person nur E-Mail-Adresse und Passwort an und wählt, wofür der
    # Zugang gilt (Postfach, Kalender, Kontakte). Kalender und Kontakte laufen über EWS mit den Endpunkten der GWDG,
    # das Postfach über IMAP/SMTP – alles setzt LLMitMir beim Speichern selbst.
    "gwdg": {"label": "GWDG-Exchange (Uni-Konto)", "fields": ["username", "login", "password"],
             "secret": {"password"},
             "services": {"mail": "E-Mail-Postfach", "calendar": "Kalender", "contacts": "Kontakte"},
             "service_fields": {"mail": ["ews_url"], "calendar": ["ews_url"], "contacts": ["ews_url"]},
             "default_services": ["calendar"],
             "readonly": ["ews_url"],
             # die Adresse setzt LLMitMir selbst – sie steht im Hinweis, nicht als Feld im Formular
             "hidden": ["ews_url"],
             # Felder früherer Versionen (DavMail-Kalender und -Kontakte, IMAP/SMTP): nicht anzeigen, beim Speichern weg
             "obsolete": ["url", "contacts_url", "imap_host", "smtp_host"],
             "labels": {"username": "E-Mail-Adresse", "login": "Benutzerkennung", "password": "Passwort",
                        "ews_url": "EWS-Adresse"},
             "placeholders": {"username": "vorname.nachname@gwdg.de", "login": "z. B. emuste1",
                              "ews_url": "Wird automatisch gesetzt"},
             "hint": "Dein Konto im GWDG-Exchange. Trag deine GWDG-E-Mail-Adresse, deine Benutzerkennung und dein "
                     "Passwort ein und wähl, wofür der Zugang gilt – ohne @ wird bei der Adresse @gwdg.de ergänzt. "
                     "Die Benutzerkennung ist der Teil vor dem @, wenn sie bei dir anders lautet (z. B. emuste1), trag "
                     "sie hier ein: Angemeldet wird als gwdg\\kennung. Alles läuft über Exchange Web Services "
                     "(email.gwdg.de/EWS/Exchange.asmx): Postfach, Kalender und Kontakte – so wie die GWDG es für "
                     "Exchange-Konten beschreibt. Weitere Adressen brauchst du nicht."},
}

MATRIX_USAGE = ("matrix_rooms (freigegebene Räume), matrix_read, matrix_search, matrix_members (wer ist im Raum, mit "
                "welcher Rolle); matrix_send nur nach Freigabe und nicht "
                "bei „nur lesen“. Nur die freigegebenen Räume, auch verschlüsselte. Ist der Zugang gesperrt, ohne ihn "
                "weiterarbeiten und die Person bitten, ihn zu entsperren. Tokens gibt LLMitMir nicht heraus.")
MATRIX_NO_SECRET = "Die Anmeldedaten eines Matrix-Zugangs gibt LLMitMir nicht heraus. Nutze die matrix_*-Werkzeuge."

GWDG_DAVMAIL = "https://davmail.gwdg.de:1080"
GWDG_EWS = "https://email.gwdg.de/EWS/Exchange.asmx"  # Exchange Web Services der GWDG
# IMAP/SMTP der GWDG – nur noch für ältere Zugänge, die diese Felder schon haben (neue laufen ganz über EWS)
GWDG_IMAP = "email.gwdg.de:993"
GWDG_SMTP = "email.gwdg.de:587"
ACCESS_LABELS = {"read": "nur lesen", "write": "lesen und schreiben"}
GWDG_USAGE = ("Postfach: mail_folders, mail_list, mail_read; mail_send und mail_change nur bei „lesen und schreiben“. "
              "Kalender: ews_events (auch caldav_events), anlegen/ändern/löschen mit ews_save. "
              "Kontakte: ews_contacts. Das Passwort gibt LLMitMir nicht heraus (kein {{cred:…:password}}, "
              "kein http_request) – so gilt die Einstellung „nur lesen“ wirklich.")
GWDG_NO_SECRET = ("Das Passwort eines Exchange-Zugangs gibt LLMitMir nicht heraus – damit „nur lesen“ wirklich gilt. "
                  "Nutze mail_*, ews_events, ews_contacts und ews_save mit zugang.")


def gwdg_email(value: str) -> str:
    """GWDG-Benutzername als E-Mail-Adresse: ohne @ wird @gwdg.de ergänzt, alles klein (wie calmerge)."""
    v = str(value or "").strip()
    if not v:
        return ""
    if "@" not in v:
        v += "@gwdg.de"
    return v.lower()


def gwdg_root(email: str) -> str:
    """DavMail-Stamm eines GWDG-Kontos (darunter liegen calendar/, contacts/, inbox/ …)."""
    import urllib.parse

    return f"{GWDG_DAVMAIL}/users/{urllib.parse.quote(email, safe='@')}/"


def gwdg_url(email: str) -> str:
    """Kalender-Adresse im DavMail-Gateway der GWDG – dieselbe, die calmerge erzeugt."""
    return gwdg_root(email) + "calendar/"


def is_gwdg(cred: dict) -> bool:
    """GWDG-Exchange-Zugang: eigener Typ oder (ältere Zugänge) eine DavMail-Adresse der GWDG als URL."""
    return cred.get("type") == "gwdg" or "davmail.gwdg.de:1080" in str((cred.get("fields") or {}).get("url") or "")


def is_ews(cred: dict) -> bool:
    """Läuft dieser Zugang über Exchange Web Services?

    Ja beim Typ ``ews`` (beliebiger Exchange) und beim GWDG-Exchange, solange dort keine alte DavMail-Adresse steht –
    die GWDG nutzt EWS mit ihren eigenen Endpunkten, ältere Zugänge bleiben über DavMail erreichbar.
    """
    t = cred.get("type")
    if t == "ews":
        return True
    if t != "gwdg":
        return False
    f = cred.get("fields") or {}
    return not str(f.get("url") or "").startswith("http") or "davmail.gwdg.de" not in str(f.get("url") or "")


GITLAB_TOKEN_PREFIX = "glpat-"  # Vorgabe von GitLab für Personal-, Project- und Group-Access-Tokens


def is_gitlab(cred: dict) -> bool:
    """Ist das ein GitLab-Token, dessen Ablauf und Rechte LLMitMir selbst auslesen darf?

    Ja beim Typ „GitLab“ und bei einem Bearer-Token, den die Person als GitLab-Token markiert hat (``gitlab``), dessen Token mit dem Vorsatz
    ``glpat-`` beginnt oder dessen Servername „gitlab“ enthält (``gitlab.example.org``, ``git-gitlab.example.org``).
    Viele Instanzen vergeben andere Vorsätze, deshalb zählt der Vorsatz allein nicht. Die Adresse der GitLab-Instanz
    ist frei (``fields.url``) – fest eingetragen ist nichts.
    """
    if cred.get("type") == "gitlab":
        return True
    if cred.get("type") != "bearer":
        return False
    if cred.get("gitlab"):
        return True
    f = cred.get("fields") or {}
    return str(f.get("token") or "").strip().startswith(GITLAB_TOKEN_PREFIX) or "gitlab" in host_of(f.get("url") or "")


def gitlab_base(url: str) -> str:
    """Stamm der GitLab-Instanz aus der eingetragenen Adresse – auch mit Unterpfad (``https://host/gitlab``).

    Eine Adresse, die schon auf ``/api/v4`` oder eine Seite der Instanz zeigt, wird auf den Stamm gekürzt.
    """
    v = str(url or "").strip().split("?")[0].split("#")[0].rstrip("/")
    i = v.find("/api/")
    return v[:i] if i > 0 else v


def ews_endpoint(cred: dict) -> str:
    """EWS-Adresse (…/EWS/Exchange.asmx): beim GWDG-Zugang fest gesetzt, beim Typ ``ews`` selbst eingetragen."""
    f = cred.get("fields") or {}
    if cred.get("type") == "gwdg":
        return str(f.get("ews_url") or GWDG_EWS)
    return str(f.get("ews_url") or f.get("url") or "").strip()


def ews_account(cred: dict) -> tuple[str, str]:
    r"""(Benutzername, Passwort) für die EWS-Anmeldung.

    Beim GWDG-Zugang ist der Benutzername die **Kennung** (``emuste1``), nicht die E-Mail-Adresse: Angemeldet wird als
    ``gwdg\kennung``. Steht keine Kennung im Zugang, gilt der Teil der Adresse vor dem @.
    """
    f = cred.get("fields") or {}
    if cred.get("type") == "gwdg":
        login = str(f.get("login") or "").strip()
        if login:
            return login, str(f.get("password") or "")
        return gwdg_email(f.get("username") or "").partition("@")[0], str(f.get("password") or "")
    return str(f.get("username") or "").strip(), str(f.get("password") or "")


def ews_sender(cred: dict) -> str:
    """Absenderadresse für gesendete Nachrichten – beim GWDG-Zugang die E-Mail-Adresse, nicht die Kennung."""
    f = cred.get("fields") or {}
    if cred.get("type") == "gwdg":
        return gwdg_email(f.get("username") or "")
    return str(f.get("username") or "").strip()


def ews_domain(cred: dict) -> str:
    r"""Domäne für die NTLM-Anmeldung.

    Der GWDG-Exchange nimmt nur NTLM an und erwartet dort ``gwdg\userid`` – die Domäne ist also ``gwdg``.
    Steht im Benutzernamen schon eine Domäne (``DOMAIN\benutzer``), gilt die. Bei anderen Exchange-Servern
    bleibt sie leer, dann entscheidet der Server über die Domäne des Kontos.
    """
    f = cred.get("fields") or {}
    raw = str(f.get("username") or "").strip()
    if "\\" in raw:
        return raw.partition("\\")[0].strip()
    if cred.get("type") == "gwdg" or "gwdg.de" in str(f.get("url") or "") + str(f.get("ews_url") or ""):
        return "gwdg"
    return ""


def gwdg_account(cred: dict) -> tuple[str, str]:
    """(E-Mail, DavMail-Stamm) eines GWDG-Zugangs. Bei älteren WebDAV-Zugängen mit DavMail-URL kommt die Adresse aus der
    URL, falls kein Benutzername eingetragen ist."""
    f = cred.get("fields") or {}
    email = gwdg_email(f.get("username") or "")
    if not email:
        m = re.search(r"davmail\.gwdg\.de:1080/users/([^/]+)", str(f.get("url") or ""))
        if m:
            import urllib.parse

            email = gwdg_email(urllib.parse.unquote(m.group(1)))
    return email, (gwdg_root(email) if email else "")


def services(cred: dict) -> list[str]:
    """Wofür ein Zugang gilt (Postfach, Kalender, Kontakte).

    GWDG-Exchange: die angehakten Dienste. Typ ``ews``: Kalender und/oder Kontakte. Ältere WebDAV-Zugänge mit
    DavMail-URL: Kalender.
    """
    t = cred.get("type")
    if t == "ews":
        known = TYPES["ews"]["services"]
        picked = cred.get("services")
        if picked is None:
            picked = TYPES["ews"]["default_services"]
        return [k for k in known if k in picked]
    known = TYPES["gwdg"]["services"]
    if t != "gwdg":
        return ["calendar"] if is_gwdg(cred) else []
    picked = cred.get("services")
    if picked is None:
        picked = TYPES["gwdg"]["default_services"]
    return [k for k in known if k in picked]


def access(cred: dict, service: str) -> str:
    """Recht eines Zugangs für einen Dienst: "" (nicht freigegeben), "read" oder "write".

    GWDG-Exchange: je angehaktem Dienst, ohne Angabe nur lesen. Ältere WebDAV-Zugänge mit DavMail-URL: Kalender, nur
    lesen. Ein gewöhnlicher IMAP/SMTP-Zugang darf im Postfach alles (dort gibt es keine Einstellung).
    """
    t = cred.get("type")
    if t == "imap":
        return "write" if service == "mail" else ""
    if service not in services(cred):
        return ""
    if t not in ("gwdg", "ews"):
        return "read"
    return "write" if (cred.get("access") or {}).get(service) == "write" else "read"


def read_only(cred: dict) -> bool:
    """Zugang ohne Dienste (Nextcloud, Token, API-Key …), den die Person auf „nur lesen“ gestellt hat.

    Schreibende Werkzeugaufrufe mit diesem Zugang lehnt LLMitMir ab, ebenso Befehle in der Werkbank, die ihn über
    Platzhalter nutzen (dort lässt sich nicht erkennen, ob sie schreiben). Exchange-Zugänge regeln das je Dienst."""
    return bool(cred.get("readonly")) and not (TYPES.get(cred.get("type") or "") or {}).get("services")


def access_text(cred: dict) -> dict[str, str]:
    """{"E-Mail-Postfach": "nur lesen", …} für Modell und Änderungsvorschau."""
    names = TYPES["ews" if cred.get("type") == "ews" else "gwdg"]["services"]
    return {names.get(s, s): ACCESS_LABELS[access(cred, s)] for s in services(cred)}


def normalize_fields(typ: str, fields: dict, picked: list[str] | None = None) -> dict:
    """Felder vor dem Speichern vereinheitlichen.

    GWDG: E-Mail-Adresse normalisieren und die EWS-Adresse der GWDG setzen, sobald ein Dienst gewählt ist –
    Postfach, Kalender und Kontakte laufen alle über diesen einen Endpunkt.
    Typ ``ews``: nur die Felder des Typs behalten, die EWS-Adresse bleibt wie eingetragen (eigener Server).
    """
    if typ == "ews":
        t = TYPES["ews"]
        return {k: v for k, v in fields.items() if k in t["fields"] or str(v or "").strip()}
    if typ != "gwdg":
        return fields
    t = TYPES["gwdg"]
    auto = {k for ks in t["service_fields"].values() for k in ks} | set(t.get("obsolete") or [])
    # leere Reste eines anderen Typs, alle automatisch erzeugten Felder und die Adressen früherer Versionen weg –
    # die gewählten kommen gleich neu dazu
    out = {k: v for k, v in fields.items() if k in t["fields"] or (k not in auto and str(v or "").strip())}
    email = gwdg_email(out.get("username") or "")
    out["username"] = email
    # Benutzerkennung: ohne Angabe die aus der Adresse – gespeichert wird sie immer, damit die Anmeldung eindeutig ist
    login = str(out.get("login") or "").strip()
    out["login"] = login or email.partition("@")[0]
    picked = t["default_services"] if picked is None else picked
    if email and picked:
        out["ews_url"] = GWDG_EWS
    return out


PLACEHOLDER = re.compile(r"\{\{\s*cred:([^:}]+):([A-Za-z0-9_]+)\s*\}\}")

# ------------------------------------------------------------------ erlaubte Server je Zugang
# Ein Zugang geht nur an seine Server: die aus seinen Adressfeldern (url, imap_host …), die Voreinstellung seines Typs
# und die, die die Person ausdrücklich erlaubt hat (Liste „hosts“, auch „*.example.org“). Für jeden anderen Server
# fragt LLMitMir zuerst; „Immer erlauben“ trägt den Server in die Liste ein. Unbeaufsichtigte Läufe fragen nicht –
# dort gilt nur die Liste.
MAX_HOSTS = 30
HOST_RE = re.compile(r"^(\*\.)?[a-z0-9]([a-z0-9\-]{0,62}[a-z0-9])?(\.[a-z0-9]([a-z0-9\-]{0,62}[a-z0-9])?)*$|^\[?[0-9a-f:.]+\]?$")
TYPE_HOSTS = {"telegram": ["api.telegram.org"], "gwdg": ["email.gwdg.de"]}
_URL_FIELDS = ("url", "ews_url", "contacts_url", "auth_url")
_HOST_FIELDS = ("imap_host", "smtp_host")


def host_of(value: str) -> str:
    """Rechnername aus einer Adresse oder einem „host:port“ (klein geschrieben, ohne Port)."""
    import urllib.parse

    v = str(value or "").strip()
    if not v:
        return ""
    if "://" not in v:
        v = "//" + v
    try:
        return (urllib.parse.urlsplit(v).hostname or "").lower().rstrip(".")
    except ValueError:
        return ""


def clean_hosts(raw) -> list[str]:
    """Die Liste „Erlaubte Server“ aus dem Formular: Liste oder Text (Komma, Leerzeichen, Zeilen)."""
    items = raw if isinstance(raw, list) else re.split(r"[\s,;]+", str(raw or ""))
    out = []
    for item in items:
        h = str(item or "").strip().lower()
        if not h:
            continue
        wildcard = h.startswith("*.")
        h = ("*." if wildcard else "") + host_of(h[2:] if wildcard else h)
        if h in ("", "*.") or not HOST_RE.match(h):
            raise ValueError(f"„{item}“ ist kein Servername (z. B. api.example.org oder *.example.org).")
        if h not in out:
            out.append(h)
    if len(out) > MAX_HOSTS:
        raise ValueError(f"Höchstens {MAX_HOSTS} erlaubte Server je Zugang.")
    return out


def auto_hosts(cred: dict) -> list[str]:
    """Server, die sich aus dem Zugang selbst ergeben (Adressfelder, Voreinstellung des Typs)."""
    f = cred.get("fields") or {}
    out = [host_of(f.get(k)) for k in _URL_FIELDS + _HOST_FIELDS if f.get(k)]
    out += TYPE_HOSTS.get(cred.get("type") or "", [])
    return [h for h in dict.fromkeys(out) if h]


def hosts(cred: dict) -> list[str]:
    """Alle Server, an die dieser Zugang ohne Rückfrage gehen darf."""
    return list(dict.fromkeys(auto_hosts(cred) + [h for h in cred.get("hosts") or [] if isinstance(h, str)]))


def host_allowed(cred: dict, url: str) -> bool:
    host = host_of(url)
    if not host:
        return False
    for allowed in hosts(cred):
        if allowed.startswith("*.") and (host.endswith(allowed[1:]) or host == allowed[2:]):
            return True
        if host == allowed:
            return True
    return False


def allow_host(cred: dict, url: str) -> bool:
    """„Immer erlauben“: den Server in die Liste des Zugangs eintragen (True, wenn neu)."""
    host = host_of(url)
    if not host or host_allowed(cred, url):
        return False
    cred["hosts"] = clean_hosts([*(cred.get("hosts") or []), host])
    return True


def _strings(value: Any):
    """Alle Texte in einem Wert (Schlüssel und Werte von Objekten, Listen) – unverändert, nicht als JSON."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield str(k)
            yield from _strings(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from _strings(v)
    elif value is not None:
        yield str(value)


def placeholder_names(*values: Any) -> list[str]:
    """Namen aus allen Platzhaltern {{cred:Name:feld}} in den Werten, in Reihenfolge.

    Gesucht wird in den Texten selbst, genau wie ``resolve_placeholders`` sie später sieht – nicht in ihrer
    JSON-Form, deren Escapes einen Namen anders aussehen ließen als beim Auflösen."""
    names: list[str] = []
    for v in values:
        for s in _strings(v):
            names += [m.group(1).strip() for m in PLACEHOLDER.finditer(s)]
    return list(dict.fromkeys(names))


def creds_in(creds: dict[str, dict], *texts, zugang: str | None = None) -> list[dict]:
    """Die Zugänge, die ein Aufruf benutzt: „zugang“ und jeder Platzhalter {{cred:Name:feld}} in den Texten."""
    names = ([zugang] if zugang else []) + placeholder_names(*texts)
    out = []
    for n in names:
        c = find(creds, n)
        if c and c not in out:
            out.append(c)
    return out


def foreign_creds(used: list[dict], url: str, approved: set | None = None) -> list[dict]:
    """Die benutzten Zugänge, für die der Server dieser Adresse (noch) nicht erlaubt ist."""
    host = host_of(url)
    approved = approved or set()
    return [c for c in used if not host_allowed(c, url) and (c.get("id"), host) not in approved]


def foreign_host_error(creds_: list[dict], url: str) -> str:
    names = ", ".join(f"„{c.get('name')}“" for c in creds_)
    return (f"Der Zugang {names} ist für den Server {host_of(url) or '?'} nicht freigegeben. Erlaubt sind nur die Server "
            "des Zugangs (Seite „Plugins → Zugänge“ → „Erlaubte Server“); in einem Chat fragt LLMitMir vorher nach.")


def secret_fields(cred: dict) -> set[str]:
    t = TYPES.get(cred.get("type") or "other", TYPES["other"])
    extra = set(cred.get("secret_fields") or [])
    return set(t["secret"]) | extra


def expiry(cred: dict, today: "date | None" = None) -> dict:
    """Ablauf eines Zugangs: {"date": "JJJJ-MM-TT", "days": n, "expired": bool, "soon": bool}.

    ``days`` ist negativ, wenn das Datum vorbei ist. Ohne Ablaufdatum ist alles None/False.
    """
    raw = str(cred.get("valid_until") or "").strip()
    if not raw:
        return {"date": "", "days": None, "expired": False, "soon": False}
    try:
        until = date.fromisoformat(raw[:10])
    except ValueError:
        return {"date": raw, "days": None, "expired": False, "soon": False}
    days = (until - (today or date.today())).days
    return {"date": until.isoformat(), "days": days, "expired": days < 0, "soon": 0 <= days <= EXPIRY_WARN_DAYS}


def find(creds: dict[str, dict], name_or_id: str) -> dict | None:
    if not name_or_id:
        return None
    if name_or_id in creds:
        return creds[name_or_id]
    low = str(name_or_id).strip().casefold()
    for c in creds.values():
        if str(c.get("name", "")).casefold() == low:
            return c
    return None


def describe_for_model(creds: dict[str, dict], allowed: set[str] | None = None) -> list[dict]:
    """Non-secret overview for the system prompt."""
    out = []
    for c in creds.values():
        if allowed is not None and c["id"] not in allowed:
            continue
        sec = secret_fields(c)
        item = {"name": c.get("name"), "typ": c.get("type"),
                "felder": {k: (v if k not in sec else "(geheim)") for k, v in (c.get("fields") or {}).items() if v},
                "server": hosts(c) or "noch keiner – der erste Aufruf fragt nach",
                "notiz": (c.get("notes") or "")[:300]}
        if is_gwdg(c):
            # wofür die Person den GWDG-Zugang freigegeben hat, mit welchem Recht – und womit das Modell ihn nutzt
            item["dienste"] = access_text(c)
            item["nutzung"] = GWDG_USAGE
        if c.get("type") == "matrix":
            item["felder"] = {k: v for k, v in item["felder"].items() if k in ("url", "user_id")}
            item["raeume"] = [r.get("name") or r.get("id") for r in c.get("rooms") or [] if isinstance(r, dict)] \
                or "noch keiner freigegeben"
            item["nutzung"] = MATRIX_USAGE
        if read_only(c) and not is_gwdg(c):
            item["recht"] = "nur lesen – schreibende Aufrufe (POST, PUT, DELETE, Schreibwerkzeuge, Werkbank-Befehle) lehnt LLMitMir ab"
        out.append(item)
    return out


def resolve_placeholders(text: str, creds: dict[str, dict], allowed: set[str] | None = None) -> str:
    def rep(m: re.Match) -> str:
        c = find(creds, m.group(1))
        if not c or (allowed is not None and c["id"] not in allowed):
            raise PermissionError(f"Zugang „{m.group(1)}“ nicht verfügbar")
        if is_gwdg(c) and m.group(2) in secret_fields(c):
            # mit dem Passwort ließe sich jede Lese-/Schreib-Einstellung umgehen (IMAP, SMTP, DavMail direkt)
            raise PermissionError(GWDG_NO_SECRET)
        if c.get("type") == "matrix":
            # Raumauswahl, „nur lesen“ und Sperre gelten nur über die matrix_*-Werkzeuge
            raise PermissionError(MATRIX_NO_SECRET)
        val = (c.get("fields") or {}).get(m.group(2))
        if val is None:
            raise KeyError(f"Zugang „{m.group(1)}“ hat kein Feld „{m.group(2)}“")
        return str(val)

    return PLACEHOLDER.sub(rep, text) if isinstance(text, str) else text


def variants(value: str) -> set[str]:
    """The forms in which a secret can come back from a service: as is, URL-encoded, JSON- or HTML-escaped and in
    Base64 (standard and URL-safe, with and without padding)."""
    import base64
    import html
    import urllib.parse

    v = str(value)
    out = {v, urllib.parse.quote(v, safe=""), urllib.parse.quote_plus(v), json.dumps(v)[1:-1], html.escape(v)}
    raw = v.encode()
    for enc in (base64.b64encode(raw).decode(), base64.urlsafe_b64encode(raw).decode()):
        out |= {enc, enc.rstrip("=")}
    return {x for x in out if len(x) >= 4}


def secret_values(creds: dict[str, dict]) -> list[str]:
    """Everything to black out: each secret in all its forms, plus Basic-Auth credentials (user:password in Base64)."""
    import base64

    vals: set[str] = set()
    for c in creds.values():
        f = c.get("fields") or {}
        for k in secret_fields(c):
            v = f.get(k)
            if v and len(str(v)) >= 4:
                vals |= variants(str(v))
        if c.get("type") in ("webdav", "basic", "imap", "gwdg") and f.get("password"):
            user = f.get("username") or f.get("share_token") or ""
            pair = base64.b64encode(f"{user}:{f['password']}".encode()).decode()
            vals |= {pair, pair.rstrip("=")}
    return sorted(vals, key=len, reverse=True)


def note_use(cred: dict, model: str | None = None, external: bool = False, ts: float | None = None) -> dict:
    """Zaehlt eine Nutzung des Zugangs fuer die Anzeige auf der Seite „Zugaenge“.

    ``uses``/``last_used`` zaehlen jede Nutzung durch ein Werkzeug, ``ext_uses``/``ext_last`` nur die durch
    externe Modelle (kostenpflichtig oder vom Hauptanbieter als extern gekennzeichnet; dort zusaetzlich ``ext_uses_since`` seit der letzten Geheimnis-Aenderung).
    """
    import time

    ts = round(time.time(), 3) if ts is None else ts
    cred["uses"] = int(cred.get("uses") or 0) + 1
    cred["last_used"] = ts
    if model:
        cred["last_model"] = model
    if external:
        cred["ext_uses_since"] = int(cred.get("ext_uses_since", cred.get("ext_uses")) or 0) + 1
        cred["ext_uses"] = int(cred.get("ext_uses") or 0) + 1
        cred["ext_last"] = ts
        cred["ext_last_since"] = ts
        if model:
            cred["ext_last_model"] = model
    return cred


def secret_changes(old: dict, new: dict) -> bool:
    """True if a secret field of a Zugang got another value (or was removed): the old form is no longer valid."""
    sec = secret_fields(old) | secret_fields(new)
    of, nf = old.get("fields") or {}, new.get("fields") or {}
    return any((of.get(k) or "") != (nf.get(k) or "") for k in sec if of.get(k))


def scrub(text: str, secrets_: list[str]) -> str:
    if not isinstance(text, str):
        return text
    for s in secrets_:
        if s in text:
            text = text.replace(s, "•••")
    return text


def scrub_obj(obj: Any, secrets_: list[str]) -> Any:
    """``scrub`` for every string in a nested structure (requests to external models)."""
    if not secrets_:
        return obj
    if isinstance(obj, str):
        return scrub(obj, secrets_)
    if isinstance(obj, list):
        return [scrub_obj(x, secrets_) for x in obj]
    if isinstance(obj, dict):
        return {k: (v if k in ("signature", "data") else scrub_obj(v, secrets_)) for k, v in obj.items()}
    return obj


def auth_for(cred: dict) -> tuple[dict, Any]:
    """Headers and aiohttp BasicAuth for a credential."""
    import aiohttp

    f = cred.get("fields") or {}
    t = cred.get("type")
    if t == "gwdg":
        return {}, aiohttp.BasicAuth(gwdg_email(f.get("username") or ""), f.get("password") or "")
    if t in ("webdav", "basic", "imap"):
        user = f.get("username") or f.get("share_token") or ""
        return {}, aiohttp.BasicAuth(user, f.get("password") or "")
    if t in ("bearer", "gitlab"):
        return {"Authorization": f"Bearer {f.get('token', '')}"}, None
    if t == "header":
        return {f.get("header") or "X-API-Key": f.get("key", "")}, None
    return {}, None


# ---------------------------------------------------------------- Menü der Liste: Umbenennen, Duplizieren
def clean_name(creds: dict[str, dict], cid: str, name: Any) -> str:
    """Neuer Name eines Zugangs: nicht leer, höchstens 80 Zeichen, unter den Zugängen eindeutig (Groß/Klein egal)."""
    new = str(name or "").strip()[:80]
    if not new:
        raise ValueError("Name fehlt")
    if any(o.get("id") != cid and str(o.get("name", "")).casefold() == new.casefold() for o in creds.values()):
        raise ValueError("Es gibt schon einen Zugang mit diesem Namen")
    return new


def copy_name(creds: dict[str, dict], name: str) -> str:
    """Name einer Kopie: „X (Kopie)“, bei Bedarf „X (Kopie 2)“ … (der Name bleibt unter 80 Zeichen)."""
    names = {str(c.get("name", "")).casefold() for c in creds.values()}
    base = str(name)[:70]
    for n in range(1, 100):
        cand = f"{base} (Kopie)" if n == 1 else f"{base} (Kopie {n})"
        if cand.casefold() not in names:
            return cand
    raise ValueError("Zu viele Kopien dieses Zugangs")


# Was eine Kopie übernimmt: Einstellungen, nicht die Geschichte des Zugangs (Prüfung, Nutzung, Änderungen des Geheimnisses)
_COPY_KEYS = ("type", "notes", "valid_until", "secret_fields", "external", "hosts", "readonly", "scope", "services", "access", "gitlab", "projects",
              "datenklasse", "personenbezogen")


def duplicate(old: dict, new_id: str, name: str, ts: Any) -> dict:
    """Kopie eines Zugangs: gleiche Einstellungen (auch die Freigabe für externe Modelle), aber **ohne Geheimnisse** –
    Passwort und Token trägt die Person neu ein. Keine Verknüpfungen (Skills, Projekte, Aufgaben), keine Prüfung, keine
    Nutzungszähler. Das „Gültig bis“ eines GitLab-Zugangs gehört zum alten Token und bleibt weg (die Prüfung liest das des neuen).
    Eine Kopie eines Konnektor-Zugangs gibt es nicht (er gehört zur Verbindung)."""
    if old.get("type") == "matrix":
        # Konto, Gerät und Client-ID sind nicht geheim, gehören aber zum Gerät „LLMitMir“ und seinem Tresor – eine Kopie
        # wäre dasselbe Gerät ohne Schlüssel. Ein weiteres Gerät entsteht nur über eine neue Anmeldung beim Konnektor.
        raise ValueError("Einen Matrix-Zugang kann man nicht kopieren – verbinde den Konnektor ein weiteres Mal "
                         "(neues Gerät, eigene Anmeldung).")
    if old.get("connector_id"):
        raise ValueError("Der Zugang gehört zu einem Konnektor und lässt sich nicht kopieren.")
    secret = secret_fields(old)
    cred = {k: json.loads(json.dumps(old[k])) for k in _COPY_KEYS if k in old}
    cred["fields"] = {k: v for k, v in (old.get("fields") or {}).items() if k not in secret}
    if is_gitlab(old):
        cred.pop("valid_until", None)  # bei GitLab-Zugängen aus dem Token gelesen: Ablauf des alten Tokens, nicht des neuen
    cred.update(id=new_id, name=name, created=ts, updated=ts)
    return cred

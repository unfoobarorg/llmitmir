"""LLMitMir Code: die Arbeitsumgebung einer Code-Session (pure, unit-tested).

Code ersetzt Cowork (ADR-0016). Eine Code-Session ist ein Chat mit ``kind = "code"`` und genau einer **Umgebung**
(``chat["env"]``):

- ``arbeitsbereich``: wie früher beim Cowork – Anhänge und Ergebnisdateien im Chat (Standard).
- ``gitlab``: ein Ordner in einem GitLab-Repo, gelesen und geschrieben über die GitLab-API direkt aus Home Assistant
  (kein Klon, keine Sandbox). Alle Änderungen einer Antwort werden am Ende **ein Commit** auf dem gewählten Branch.
- ``nextcloud``: ein Ordner in einer Nextcloud, direkt per WebDAV.

Regeln, die dieses Modul festlegt (der Prompt beschreibt sie nur):

- Geschrieben wird nur im gewählten Ordner (``inner_path``), gelesen auch – außer den ``CLAUDE.md`` der Ordner darüber.
- Wie Claude Code: Beim Start gelten die ``CLAUDE.md`` des Ordners und aller Ordner darüber bis zur Wurzel
  (``md_chain``); die ``CLAUDE.md`` eines Unterordners kommt dazu, sobald dort gelesen oder geschrieben wird
  (``sub_md``).
- Konflikte: Wer eine vorhandene Datei überschreibt, muss sie vorher gelesen haben. Hat sie sich seitdem geändert
  (GitLab ``last_commit_id``, Nextcloud ETag), entscheidet die Person (neu anwenden, Kopie, überschreiben);
  unbeaufsichtigt entsteht immer eine Kopie (``conflict_copy``).
- Größe je Datei begrenzt (Admin, Standard 50 MB, gilt für GitLab- und Nextcloud-Ordner). Größere Dateien gehören
  nicht in den Ordner – auch nicht über einen lokalen Klon –, sie bleiben im Chat zum Herunterladen.
"""
from __future__ import annotations

import base64
import posixpath
import re
import urllib.parse
from datetime import datetime
from typing import Any

from . import gitlabprojects as GP

ART_WORKSPACE = "arbeitsbereich"
ART_GITLAB = "gitlab"
ART_NEXTCLOUD = "nextcloud"
ARTS = (ART_WORKSPACE, ART_GITLAB, ART_NEXTCLOUD)
LABELS = {ART_WORKSPACE: "Arbeitsbereich", ART_GITLAB: "GitLab", ART_NEXTCLOUD: "Nextcloud"}

KIND_CODE = "code"
KIND_COWORK = "cowork"   # frühere Art; beim Laden wird daraus "code"

INDEX_NAME = "CLAUDE.md"
INDEX_MAX_CHARS = 30_000       # je CLAUDE.md
INDEX_TOTAL_MAX_CHARS = 60_000  # alle zusammen im Systemprompt
DEFAULT_MAX_FILE_MB = 50
READ_MAX_CHARS = 60_000        # Text je code_read ohne Zeilenbereich

# Antworten auf die Konfliktkarte (agent.answer_permission)
CONFLICT_TOOL = "code_conflict"
REAPPLY, COPY, OVERWRITE = "reapply", "copy", "overwrite"
CONFLICT_ANSWERS = (REAPPLY, COPY, OVERWRITE)

# Schreibende Code-Werkzeuge: eine Freigabe „Im Ordner schreiben“ gilt für Schreiben, Ändern, Verschieben und das
# Umstellen des Branches (``code_branch``, legt bei Bedarf einen Branch an).
WRITE_TOOLS = ("code_write", "code_edit", "code_move", "code_branch")
DELETE_TOOL = "code_delete"


# ------------------------------------------------------------------ Art des Chats
def is_code_kind(kind: Any) -> bool:
    return kind in (KIND_CODE, KIND_COWORK)


def migrate_kind(chat: dict) -> bool:
    """Ein früheres Cowork wird eine Code-Session mit Umgebung „Arbeitsbereich“. True, wenn sich etwas geändert hat."""
    if not isinstance(chat, dict) or chat.get("kind") != KIND_COWORK:
        return False
    chat["kind"] = KIND_CODE
    chat.setdefault("env", {"art": ART_WORKSPACE})
    return True


def migrate_meta(meta: dict) -> int:
    """Die Chat-Übersicht einer Person umstellen (Coworks → Code). Liefert die Anzahl."""
    n = 0
    for summary in (meta.get("chats") or {}).values():
        if isinstance(summary, dict) and summary.get("kind") == KIND_COWORK:
            summary["kind"] = KIND_CODE
            n += 1
    return n


# ------------------------------------------------------------------ Umgebung
def clean_path(value: Any) -> str:
    """Ordner- oder Dateipfad ohne führenden/abschließenden Schrägstrich; ``..`` und leere Teile sind verboten."""
    raw = str(value or "").replace("\\", "/").strip()
    parts = [p for p in raw.split("/") if p not in ("", ".")]
    if any(p == ".." for p in parts):
        raise ValueError("Pfade mit „..“ sind nicht erlaubt")
    if any(len(p) > 255 or "\0" in p for p in parts):
        raise ValueError("Ungültiger Pfad")
    return "/".join(parts)


def clean_env(value: Any, creds: dict | None = None, *, select: bool = True) -> dict:
    """Eine Umgebung aus der Oberfläche oder einer Aufgabe prüfen und auf die bekannten Felder kürzen.

    ``creds`` (id → Zugang) prüft, ob der Zugang existiert und zur Art passt. ``select`` prüft bei GitLab zusätzlich die
    Projektauswahl des Zugangs (gitlabprojects.py); nur die Ordnerwahl (Projekte listen) schaltet das ab."""
    if not value:
        return {"art": ART_WORKSPACE}
    if not isinstance(value, dict):
        raise ValueError("Umgebung muss ein Objekt sein")
    art = value.get("art") or ART_WORKSPACE
    if art not in ARTS:
        raise ValueError(f"Unbekannte Umgebung „{art}“")
    if art == ART_WORKSPACE:
        return {"art": ART_WORKSPACE}
    cred_id = str(value.get("zugang") or "").strip()
    if not cred_id:
        raise ValueError("Für diese Umgebung fehlt der Zugang")
    if creds is not None:
        c = creds.get(cred_id)
        if not c:
            raise ValueError("Zugang unbekannt")
        if art == ART_GITLAB and not is_gitlab_cred(c):
            raise ValueError(f"„{c.get('name')}“ ist kein GitLab-Zugang")
        if art == ART_NEXTCLOUD and c.get("type") != "webdav":
            raise ValueError(f"„{c.get('name')}“ ist kein Nextcloud-Zugang")
    env = {"art": art, "zugang": cred_id, "ordner": clean_path(value.get("ordner"))}
    if art == ART_GITLAB:
        projekt = str(value.get("projekt") or "").strip().strip("/")
        if not projekt or not re.fullmatch(r"[A-Za-z0-9_.\-/]{1,255}", projekt):
            raise ValueError("GitLab-Projekt fehlt oder ist ungültig (Pfad wie gruppe/repo oder Nummer)")
        if creds is not None and select and not GP.allows(creds[cred_id], projekt):
            raise ValueError(GP.denied_message(creds[cred_id], projekt))
        env["projekt"] = projekt
        branch = str(value.get("branch") or "").strip()
        if branch and not re.fullmatch(r"[A-Za-z0-9_.\-/]{1,200}", branch):
            raise ValueError("Ungültiger Branch")
        env["branch"] = branch  # leer = Standard-Branch des Projekts
    return env


def active(env: Any) -> bool:
    """Arbeitet die Session in einem Ordner (GitLab oder Nextcloud)? Dann gibt es die Code-Werkzeuge."""
    return isinstance(env, dict) and env.get("art") in (ART_GITLAB, ART_NEXTCLOUD) and bool(env.get("zugang"))


def env_of(chat: dict, parent: dict | None = None) -> dict:
    """Umgebung eines Chats; Teilaufgaben arbeiten in der Umgebung ihres Hauptchats."""
    env = chat.get("env")
    if not env and parent is not None:
        env = parent.get("env")
    return env if isinstance(env, dict) else {"art": ART_WORKSPACE}


def describe(env: dict, cred_name: str = "") -> str:
    """Kurzer Text für Prompt und Oberfläche, z. B. „GitLab · Zugang › gruppe/repo › docs (main)“."""
    art = env.get("art") or ART_WORKSPACE
    if art == ART_WORKSPACE:
        return LABELS[ART_WORKSPACE]
    parts = [LABELS[art]]
    if cred_name:
        parts.append(cred_name)
    if art == ART_GITLAB:
        parts.append(env.get("projekt") or "")
    out = " › ".join(p for p in parts if p) + " › /" + (env.get("ordner") or "")
    if art == ART_GITLAB:
        out += f" ({env.get('branch') or 'Standard-Branch'})"
    return out


def is_gitlab_cred(cred: dict) -> bool:
    """GitLab-Zugang: Typ „GitLab“ oder ein Bearer-Token mit Haken „GitLab“ bzw. einem Token, das mit ``glpat-`` beginnt."""
    if cred.get("type") == "gitlab":
        return True
    if cred.get("type") != "bearer":
        return False
    token = str((cred.get("fields") or {}).get("token") or "")
    return bool(cred.get("gitlab")) or token.startswith("glpat-")


# Code liest und schreibt über die GitLab-API: Schreiben braucht das Recht „api“. read_repository und write_repository
# gelten nur für git selbst (clone, push), nicht für die API – read_api reicht nur zum Lesen.
GITLAB_WRITE_SCOPE = "api"
GITLAB_SCOPE_HINT = ("Dem GitLab-Token fehlt das Recht „api“ – damit kann Code nur lesen. read_repository und "
                     "write_repository gelten nur für git clone/push, nicht für die GitLab-API. Bitte in GitLab einen "
                     "Token mit „api“ erzeugen und im Zugang eintragen.")


def gitlab_write_missing(cred: dict) -> bool:
    """True, wenn die letzte Prüfung des Zugangs die Rechte des Tokens kennt und „api“ fehlt (credcheck.py)."""
    scopes = (cred.get("check") or {}).get("scopes")
    return isinstance(scopes, list) and bool(scopes) and GITLAB_WRITE_SCOPE not in scopes


def gitlab_server(cred: dict) -> str:
    """Server eines GitLab-Zugangs (``gitlab.example.org``) – zum Gruppieren in der Ordnerwahl."""
    url = str((cred.get("fields") or {}).get("url") or "").strip()
    try:
        return (urllib.parse.urlparse(url).hostname or "").lower()
    except ValueError:
        return ""


def gitlab_api(cred: dict) -> str:
    """Basis der GitLab-API aus der Adresse des Zugangs (auch mit Unterpfad; ``/api/…`` am Ende wird abgeschnitten)."""
    url = str((cred.get("fields") or {}).get("url") or "").strip().rstrip("/")
    if not url:
        raise ValueError("Im GitLab-Zugang fehlt die Adresse")
    url = re.sub(r"/api(/v\d+)?(/.*)?$", "", url)
    p = urllib.parse.urlparse(url)
    if p.scheme not in ("https", "http") or not p.netloc:
        raise ValueError("Die Adresse des GitLab-Zugangs ist ungültig")
    return url + "/api/v4"


def project_ref(projekt: str) -> str:
    """Projekt für die API: Nummer bleibt, ein Pfad wird URL-kodiert (gruppe%2Frepo)."""
    return projekt if projekt.isdigit() else urllib.parse.quote(projekt, safe="")


def env_options(creds: dict, disabled: set[str] | None = None, read_only=None) -> list[dict]:
    """Alle Arten fürs Popup: immer alle drei, nicht eingerichtete mit Grund (ausgegraut).

    ``read_only(cred)`` sagt, ob ein Zugang nur lesen darf (credentials.read_only)."""
    disabled = disabled or set()
    read_only = read_only or (lambda _c: False)
    # GitLab: gruppiert nach Server (mehrere GitLabs, z. B. Projekt und Arbeit), darin nach Name
    gl = sorted((c for c in creds.values() if is_gitlab_cred(c)),
                key=lambda c: (gitlab_server(c), str(c.get("name") or "").lower()))
    nc = sorted((c for c in creds.values() if c.get("type") == "webdav" and not c.get("disabled")),
                key=lambda c: str(c.get("name") or "").lower())
    out = [{"art": ART_WORKSPACE, "label": LABELS[ART_WORKSPACE], "ok": True, "zugaenge": []}]
    for art, lst, hint in ((ART_GITLAB, gl, "Noch kein GitLab-Zugang – unter Plugins → Zugänge einen Zugang vom Typ "
                                             "„GitLab“ anlegen (Token mit dem Recht „api“)."),
                           (ART_NEXTCLOUD, nc, "Noch kein Nextcloud-Zugang – unter Plugins → Konnektoren oder Zugänge anlegen.")):
        zs = []
        for c in lst:
            z = {"id": c["id"], "name": c.get("name") or "", "nur_lesen": bool(read_only(c))}
            if art == ART_GITLAB:
                z["server"] = gitlab_server(c)
                if gitlab_write_missing(c):
                    z["nur_lesen"], z["hinweis"] = True, "nur lesen – dem Token fehlt das Recht „api“"
            zs.append(z)
        item = {"art": art, "label": LABELS[art], "ok": bool(lst) and art not in disabled, "zugaenge": zs}
        if art in disabled:
            item["grund"], item["gesperrt"] = "Vom Admin für dich gesperrt.", True
        elif not lst:
            item["grund"] = hint
        out.append(item)
    # nicht eingerichtete nach unten
    return [o for o in out if o["ok"]] + [o for o in out if not o["ok"]]


def rules(cfg: dict, user_id: str) -> dict:
    """Admin-Regeln für Code: ``{"off": bool, "arts_off": set, "max_file_mb": float}``.

    ``cfg["code"] = {"max_file_mb": 50, "users": {user_id: {"off": True, "arts_off": ["gitlab"]}}}`` – die Oberfläche
    dafür kommt mit dem Auto-Save des Admin-Bereichs; ohne Eintrag ist alles erlaubt."""
    code = cfg.get("code") if isinstance(cfg.get("code"), dict) else {}
    u = (code.get("users") or {}).get(user_id) or {}
    try:
        mb = float(code.get("max_file_mb")) if code.get("max_file_mb") not in (None, "") else DEFAULT_MAX_FILE_MB
    except (TypeError, ValueError):
        mb = DEFAULT_MAX_FILE_MB
    return {"off": bool(u.get("off")), "arts_off": {a for a in (u.get("arts_off") or []) if a in ARTS},
            "max_file_mb": mb}


MAX_FILE_MB_LIMIT = 300   # mehr nimmt GitLab ohnehin nicht an (Standard-Grenze je Anfrage)


def clean_config(value: Any) -> dict:
    """Admin → Code speichern: Grenze je Datei (0 = keine) und je Person Code bzw. einzelne Arten aus."""
    v = value if isinstance(value, dict) else {}
    try:
        mb = float(v.get("max_file_mb")) if v.get("max_file_mb") not in (None, "") else DEFAULT_MAX_FILE_MB
    except (TypeError, ValueError) as e:
        raise ValueError("Die Grenze je Datei ist eine Zahl in MB.") from e
    if not 0 <= mb <= MAX_FILE_MB_LIMIT:
        raise ValueError(f"Die Grenze je Datei liegt zwischen 0 und {MAX_FILE_MB_LIMIT} MB.")
    users = {}
    for uid, u in (v.get("users") or {}).items():
        if not isinstance(u, dict):
            continue
        entry = {}
        if u.get("off"):
            entry["off"] = True
        arts = sorted({a for a in (u.get("arts_off") or []) if a in (ART_GITLAB, ART_NEXTCLOUD)})
        if arts:
            entry["arts_off"] = arts
        if entry:
            users[str(uid)[:64]] = entry  # nur Abweichungen speichern
    return {"max_file_mb": mb, "users": users}


# ------------------------------------------------------------------ weitere Ordner (ADR 0018)
# Neben dem Hauptordner (``chat["env"]``) kann eine Code-Session weitere Ordner haben (``chat["env_extra"]``): von der
# Person hinzugefügt – gleichwertig mit dem Hauptordner – oder nach einer Rückfrage des Modells freigegeben (Recht
# „lesen“ oder „schreiben“). Die Code-Werkzeuge wählen ihn mit ``ordner`` (Kurzname); ohne gilt der Hauptordner.
MAX_EXTRA = 5
RIGHT_READ, RIGHT_WRITE = "lesen", "schreiben"
SOURCE_PERSON, SOURCE_GRANT = "person", "freigabe"
FOLDER_TOOL = "code_ordner"          # Freigabekarte „Zugriff auf einen weiteren Ordner“


def backend_key(env: dict) -> str:
    """Welcher Speicher hinter einem Ordner steht: gleiches GitLab-Projekt und Branch bzw. gleiche Nextcloud = ein
    gemeinsamer Stand (ein Commit je Projekt und Antwort)."""
    if env.get("art") == ART_GITLAB:
        return f"gitlab|{env.get('zugang')}|{env.get('projekt')}|{env.get('branch') or ''}"
    return f"{env.get('art')}|{env.get('zugang')}"


def same_folder(a: dict, b: dict) -> bool:
    return backend_key(a) == backend_key(b) and (a.get("ordner") or "") == (b.get("ordner") or "")


def _short_name(env: dict) -> str:
    base = (env.get("ordner") or "").rsplit("/", 1)[-1] or (env.get("projekt") or "").rsplit("/", 1)[-1] or env.get("art") or "ordner"
    name = re.sub(r"[^\w.\- ]", "", base, flags=re.UNICODE).strip()[:40]
    return name or "ordner"


def clean_name(value: Any) -> str:
    name = re.sub(r"[^\w.\- ]", "", str(value or ""), flags=re.UNICODE).strip()[:40]
    if not name:
        raise ValueError("Name des Ordners fehlt (Buchstaben, Ziffern, Punkt, Minus, Leerzeichen)")
    return name


def add_extra(main: dict, extras: list[dict], env: Any, creds: dict | None, source: str = SOURCE_PERSON,
              right: str = RIGHT_WRITE, name: Any = None) -> dict:
    """Einen weiteren Ordner aufnehmen (geprüft wie der Hauptordner). Gibt den Eintrag zurück; ``extras`` wird ergänzt.

    Einen Ordner, den es schon gibt, nimmt LLMitMir nicht doppelt auf – eine neue Freigabe „schreiben“ hebt das Recht an."""
    e = clean_env(env, creds)
    if not active(e):
        raise ValueError("Ein weiterer Ordner liegt in GitLab oder in der Nextcloud")
    if right not in (RIGHT_READ, RIGHT_WRITE):
        raise ValueError("Recht ist „lesen“ oder „schreiben“")
    if active(main) and same_folder(main, e):
        raise ValueError("Das ist schon der Hauptordner dieser Session")
    for x in extras:
        if same_folder(x, e):
            if right == RIGHT_WRITE:
                x["recht"] = RIGHT_WRITE
            return x
    if len(extras) >= MAX_EXTRA:
        raise ValueError(f"Höchstens {MAX_EXTRA} weitere Ordner je Session")
    taken = {x.get("name") for x in extras}
    base = clean_name(name) if name else _short_name(e)
    n, i = base, 2
    while n in taken:
        n, i = f"{base}-{i}", i + 1
    item = {**e, "name": n, "recht": right if source == SOURCE_GRANT else RIGHT_WRITE, "quelle": source}
    extras.append(item)
    return item


def clean_extras(value: Any, creds: dict | None = None) -> list[dict]:
    """Gespeicherte bzw. übergebene Liste weiterer Ordner prüfen (unbekannte Felder fallen weg)."""
    out: list[dict] = []
    for v in value if isinstance(value, list) else []:
        if isinstance(v, dict):
            add_extra({}, out, v, creds, v.get("quelle") if v.get("quelle") in (SOURCE_PERSON, SOURCE_GRANT) else SOURCE_PERSON,
                      v.get("recht") if v.get("recht") in (RIGHT_READ, RIGHT_WRITE) else RIGHT_READ, v.get("name"))
    return out


def extras_of(chat: dict, parent: dict | None = None) -> list[dict]:
    """Weitere Ordner eines Chats; Teilaufgaben arbeiten in denen ihres Hauptchats."""
    ex = chat.get("env_extra")
    if ex is None and parent is not None:
        ex = parent.get("env_extra")
    return [x for x in ex or [] if isinstance(x, dict) and active(x)]


def pick_folder(main: dict, extras: list[dict], name: Any) -> dict:
    """Ordner für einen Werkzeugaufruf: ``ordner`` leer = Hauptordner, sonst der weitere Ordner mit diesem Namen.

    Die Anzeige ``name@branch`` (``label``) gilt ebenfalls: Der Teil ab ``@`` wird ignoriert – der Kurzname bleibt
    derselbe, wenn der Ordner den Branch wechselt."""
    n = str(name or "").strip().split("@", 1)[0].strip()
    if not n or (active(main) and n in ("haupt", "hauptordner")):
        return main
    for x in extras:
        if x.get("name") == n:
            return x
    names = ", ".join(f"„{x.get('name')}“" for x in extras) or "keine"
    raise ValueError(f"Keinen weiteren Ordner „{n}“ – vorhanden: {names}. Für einen anderen Ordner code_ordner_anfragen nutzen.")


def can_write(env: dict) -> bool:
    """Hauptordner und von der Person hinzugefügte Ordner: ja; per Rückfrage freigegebene nur mit Recht „schreiben“."""
    return env.get("quelle") != SOURCE_GRANT or env.get("recht") == RIGHT_WRITE


# ------------------------------------------------------------------ Branch eines Ordners (Entscheidung 23.12.2026)
# Ein Ordner darf seinen Branch wechseln, statt für jeden Feature-Branch einen weiteren Ordner anzufragen. Das Recht
# bleibt dasselbe: Umstellen nur bei Ordnern mit Schreibrecht, nie auf einen geschützten Branch. Gelöschte Branches
# (z. B. nach dem Merge) erkennt ``code_status`` und markiert den Ordner (``BRANCH_GONE``).
BRANCH_TOOL = "code_branch"
RETURN_TOOL = "code_ordner_zurueckgeben"
BRANCH_GONE = "branch_fehlt"
MAIN_NAME = "hauptordner"
_BRANCH_RE = re.compile(r"[A-Za-z0-9_.\-/]{1,200}")


def clean_branch(value: Any) -> str:
    """Name eines Branches: die Zeichen wie in ``clean_env``, dazu die Regeln von Git, die hier leicht passieren
    (kein ``..``, kein ``/`` am Anfang oder Ende, kein ``.lock``)."""
    b = str(value or "").strip()
    if not b:
        raise ValueError("Branch fehlt")
    if (not _BRANCH_RE.fullmatch(b) or ".." in b or "//" in b or b.startswith(("/", "-", ".")) or b.endswith(("/", "."))
            or b.endswith(".lock")):
        raise ValueError(f"Ungültiger Branch „{b}“ (Buchstaben, Ziffern, _ . - /)")
    return b


def label(env: dict, branch: str = "") -> str:
    """Anzeige eines Ordners in Werkzeugausgaben und Oberfläche: ``homeassistant@feature/searxng``. Der Hauptordner
    heißt „hauptordner“; ohne bekannten Branch (Standard-Branch) bleibt es beim Namen."""
    name = str(env.get("name") or MAIN_NAME)
    b = (branch or env.get("branch") or "") if env.get("art") == ART_GITLAB else ""
    return f"{name}@{b}" if b else name


def same_place(a: dict, b: dict) -> bool:
    """Gleicher Ordner, Branch egal: gleiche Art, gleicher Zugang, gleiches Projekt, gleicher Pfad. So bleibt ein Pfad
    im selben Projekt ein Eintrag (nicht ``name``, ``name-2`` je Feature-Branch)."""
    return (a.get("art") == b.get("art") and a.get("zugang") == b.get("zugang")
            and (a.get("projekt") or "") == (b.get("projekt") or "") and (a.get("ordner") or "") == (b.get("ordner") or ""))


def with_branch(env: dict, branch: str) -> dict:
    """Derselbe Ordner auf einem anderen Branch – eine neue Kopie (der alte Eintrag bleibt für den Commit am Ende der
    Antwort unverändert). Recht, Quelle und Name bleiben; die Markierung „Branch gelöscht“ fällt weg."""
    if env.get("art") != ART_GITLAB:
        raise ValueError("Branches gibt es nur bei GitLab-Ordnern")
    out = {k: v for k, v in env.items() if k != BRANCH_GONE}
    out["branch"] = clean_branch(branch)
    return out


def branch_switch_check(target: dict, main: dict, extras: list[dict], current: dict) -> str | None:
    """Darf ``current`` auf ``target`` (gleicher Ordner, neuer Branch) umgestellt werden? Liefert den Grund der
    Ablehnung oder None. Abgelehnt wird, wenn ein anderer Ordner der Session genau das schon ist."""
    for x in [main, *extras]:
        if x is current or not active(x):
            continue
        if same_folder(x, target):
            return (f"Diesen Ordner auf Branch „{target.get('branch')}“ hat die Session schon: "
                    f"„{label(x)}“. Den nutzen (ordner=„{x.get('name') or MAIN_NAME}“).")
    return None


def mark_branch(env: dict, exists: bool) -> bool:
    """Ergebnis des Abgleichs in ``code_status`` am Ordner merken. True, wenn sich etwas geändert hat."""
    if exists and env.get(BRANCH_GONE):
        env.pop(BRANCH_GONE, None)
        return True
    if not exists and not env.get(BRANCH_GONE):
        env[BRANCH_GONE] = True
        return True
    return False


def branch_gone_hint(env: dict) -> str:
    who = env.get("name") or ""
    give_back = (f" oder mit {RETURN_TOOL} (ordner=„{who}“) zurückgeben" if env.get("quelle") == SOURCE_GRANT else "")
    return (f"Den Branch „{env.get('branch')}“ gibt es nicht mehr (gelöscht, z. B. nach dem Merge). Der Ordner ist so "
            f"nicht nutzbar: mit {BRANCH_TOOL} auf einen bestehenden oder neuen Branch umstellen{give_back}.")


def remove_extra(extras: list[dict], name: Any) -> dict:
    """Einen weiteren Ordner zurückgeben (``code_ordner_zurueckgeben``): nur einen, den das Modell selbst angefragt hat
    (Quelle ``freigabe``). Entfernt ihn aus ``extras`` und gibt ihn zurück; sonst ValueError mit Grund."""
    n = str(name or "").strip().split("@", 1)[0].strip()
    if not n or n in ("haupt", MAIN_NAME):
        raise ValueError("Den Hauptordner gibt man nicht zurück – nur weitere Ordner, die du selbst angefragt hast.")
    x = next((x for x in extras if x.get("name") == n), None)
    if x is None:
        names = ", ".join(f"„{x.get('name')}“" for x in extras) or "keine"
        raise ValueError(f"Keinen weiteren Ordner „{n}“ – vorhanden: {names}.")
    if x.get("quelle") != SOURCE_GRANT:
        raise ValueError(f"„{n}“ hat die Person selbst hinzugefügt – nur sie kann ihn entfernen.")
    extras.remove(x)
    return x


def cred_in_use(cred_id: str, folders: list[dict]) -> bool:
    """Nutzt noch ein Ordner diesen Zugang? Sonst fällt beim Zurückgeben auch die Freigabe des Zugangs weg – sonst
    wären Nextcloud/HTTP mit ihm danach nicht mehr auf Ordner begrenzt (``folder_guard``)."""
    return any(active(f) and f.get("zugang") == cred_id for f in folders)


def _within(path: str, base: str) -> bool:
    return not base or path == base or path.startswith(base + "/")


# Bereiche unter /remote.php/dav/, die Dateien außerhalb von files/ erreichen (Papierkorb, alte Fassungen, Uploads)
_NC_FILE_TREES = ("trashbin", "versions", "uploads")


def _dot_segments(path: str) -> bool:
    """Enthält der Pfad (auch kodiert) ein ``..``-Segment? Dann lässt sich die Prüfung per Normalisierung umgehen."""
    for p in (path, urllib.parse.unquote(path)):
        if any(s == ".." for s in p.replace("\\", "/").split("/")):
            return True
    return False


def _dav_rel(raw: str, absolute_only: bool) -> str | None:
    """Pfad relativ zu ``/remote.php/dav/`` (``files/<user>/…``, ``calendars/…``); der alte Endpunkt
    ``/remote.php/webdav/…`` wird als ``files/-/…`` gemeldet. None, wenn die Adresse nicht auf WebDAV zeigt."""
    p = urllib.parse.unquote(urllib.parse.urlparse(raw).path if "://" in raw else raw)
    if "/remote.php/dav/" in p:
        return p.split("/remote.php/dav/", 1)[1].lstrip("/")
    if m := re.search(r"/remote\.php/webdav(?:/|$)", p):
        return "files/-/" + p[m.end():].lstrip("/")
    return None if absolute_only else p.lstrip("/")


def _nc_files_path(rel: str | None) -> str | None:
    """Pfad ab der Nextcloud-Wurzel für Adressen auf Dateien, sonst None (Kalender, Kontakte …)."""
    if rel is not None and rel.startswith("files/"):
        return "/".join(rel.split("/")[2:])
    return None


def _dotdot_dav(folders: list[dict]) -> str:
    """„..“ in dav_*/http_request: gesperrt, mit den Wurzeln der Ordner dieser Session als Hinweis."""
    roots = ", ".join(f"„{label(f)}“ = " + (f"{f.get('projekt')} " if f.get("art") == ART_GITLAB else "")
                      + "/" + (f.get("ordner") or "") for f in folders) or "keine"
    return ("Pfade mit „..“ sind nicht erlaubt – den Pfad ohne „..“ ab der Wurzel angeben. Ordner dieser Code-Session: "
            f"{roots}. Für Dateien in einem Ordner besser die code_*-Werkzeuge mit ordner nutzen; liegt das Ziel "
            "außerhalb, mit code_ordner_anfragen um Zugriff bitten.")


def _nc_path_guard(path: str | None, nc: list[dict]) -> str | None:
    if path is None:
        return None
    try:
        path = clean_path(path)
    except ValueError:
        return _dotdot_dav(nc)
    if any(_within(path, f.get("ordner") or "") for f in nc):
        return None
    where = ", ".join(f"/{f.get('ordner') or ''}" for f in nc)
    return (f"/{path} liegt außerhalb der Ordner dieser Code-Session ({where}). Für einen anderen Ordner mit "
            "code_ordner_anfragen um Zugriff bitten.")


def folder_guard(tool: str, args: dict, cred_id: str, folders: list[dict]) -> str | None:
    """Nextcloud- und HTTP-Werkzeuge in einer Code-Session mit Ordnern: Mit dem Zugang eines Ordners nur innerhalb der
    freigegebenen Ordner (ADR 0018). Liefert den Grund der Ablehnung oder None.

    Dateiadressen zählen auch über den alten Endpunkt ``/remote.php/webdav/`` und als Ziel von MOVE/COPY; Papierkorb,
    Versionen und Uploads sowie ``..``-Segmente sind gesperrt. Kalender und Kontakte (``dav_request`` außerhalb von
    ``files/``) und Zugänge, die zu keinem Ordner gehören, prüft das nicht – dort gilt wie bisher die Freigabe je
    Zugang."""
    mine = [f for f in folders if f.get("zugang") == cred_id and active(f)]
    if not mine:
        return None
    nc = [f for f in mine if f.get("art") == ART_NEXTCLOUD]
    gl = [f for f in mine if f.get("art") == ART_GITLAB]
    path: str | None = None
    if tool in ("dav_request", "http_request"):
        raw = str(args.get("pfad") or args.get("url") or "")
        if _dot_segments(urllib.parse.urlparse(raw).path if "://" in raw else raw):
            return _dotdot_dav(mine)
    if tool in ("dav_list", "dav_read", "dav_write") and nc:
        path = urllib.parse.unquote(str(args.get("pfad") or ""))
    elif tool in ("dav_request", "http_request") and nc:
        # MOVE/COPY: auch das Ziel muss in einem Ordner der Session liegen
        dest = next((str(v) for k, v in (args.get("header") or {}).items() if str(k).lower() == "destination"), "")
        if dest and (why := _nc_path_guard(_nc_files_path(_dav_rel(dest, True)), nc)):
            return why
        rel = _dav_rel(raw, tool == "http_request")
        path = _nc_files_path(rel)
        if rel is not None and rel.split("/", 1)[0] in _NC_FILE_TREES:
            return ("Papierkorb, Versionen und Uploads gehören zu keinem Ordner dieser Code-Session. Für einen anderen "
                    "Ordner mit code_ordner_anfragen um Zugriff bitten.")
    if path is not None:
        return _nc_path_guard(path, nc)
    if tool == "http_request" and gl:
        url = str(args.get("url") or "")
        p = urllib.parse.urlparse(url).path
        refs = {f"/projects/{project_ref(f['projekt'])}" for f in gl} | {f"/projects/{f['projekt']}" for f in gl}
        cands = {p, urllib.parse.unquote(p)}
        if any(c.endswith(r) or f"{r}/" in c for c in cands for r in refs):
            return None
        names = ", ".join(sorted({f["projekt"] for f in gl}))
        return (f"Mit diesem GitLab-Zugang sind in dieser Code-Session nur die Projekte der Ordner erlaubt ({names}). "
                "Für ein anderes Projekt mit code_ordner_anfragen um Zugriff bitten.")
    return None


# ------------------------------------------------------------------ Pfade mit „..“ (Meldung ans Modell, 23.12.2026)
# „..“ bleibt gesperrt (clean_path). Das Modell bekommt aber eine Meldung, die beim ersten Mal den richtigen Weg zeigt:
# Wurzel des Ordners, wohin der Pfad zeigen würde, und den passenden Ausweg. Aufgelöst oder zugelassen wird nichts.
def dotdot_target(env: dict, rel: Any) -> dict | None:
    """Enthält ``rel`` ein ``..``? Dann ``{"pfad": Pfad ab der Wurzel}``, auf den es vom Ordner aus zeigen würde, bzw.
    ``{"ausserhalb": True}``, wenn es über die Wurzel hinausgeht. None = kein ``..`` (dann gilt clean_path)."""
    raw = str(rel or "").replace("\\", "/").strip()
    parts = [p for p in raw.split("/") if p not in ("", ".")]
    if ".." not in parts:
        return None
    stack = [p for p in (env.get("ordner") or "").split("/") if p]
    for p in parts:
        if p == "..":
            if not stack:
                return {"ausserhalb": True}
            stack.pop()
        else:
            stack.append(p)
    return {"pfad": "/".join(stack)}


def _same_store(a: dict, b: dict) -> bool:
    """Gleiches Repo bzw. gleiche Nextcloud (Branch egal) – dort lässt sich ein Pfad ab der Wurzel vergleichen."""
    return (a.get("art") == b.get("art") and a.get("zugang") == b.get("zugang")
            and (a.get("projekt") or "") == (b.get("projekt") or ""))


def folder_for_path(env: dict, full: str, folders: list[dict]) -> dict | None:
    """Ordner der Session (gleicher Speicher wie ``env``), in dem ``full`` (ab der Wurzel) liegt – der tiefste zuerst."""
    hits = [f for f in folders if active(f) and _same_store(f, env) and _within(full, f.get("ordner") or "")]
    return max(hits, key=lambda f: len(f.get("ordner") or ""), default=None)


def dotdot_message(env: dict, rel: Any, folders: list[dict], *, write: bool = False, protected: bool = False) -> str:
    """Meldung für einen Pfad mit ``..``: Pfade gelten relativ zum Ordner, der Ordner mit Wurzel, das gemeinte Ziel und
    der Ausweg – ein anderer Ordner der Session (mit ``code_branch``, wenn dessen Branch geschützt ist und geschrieben
    werden soll) oder ``code_ordner_anfragen`` mit dem passenden Pfad. ``protected``: der passende Ordner steht auf einem
    geschützten Branch (der Aufrufer fragt GitLab)."""
    tgt = dotdot_target(env, rel) or {}
    root = "/" + (env.get("ordner") or "")
    where = "das Repo" if env.get("art") == ART_GITLAB else "die Nextcloud"
    out = (f"„{rel}“ geht nicht: Pfade gelten relativ zum Ordner, „..“ ist gesperrt. "
           f"„{label(env)}“ umfasst nur {root}.")
    if tgt.get("ausserhalb"):
        return out + f" Der Pfad zeigt über die Wurzel hinaus aus {where} heraus – das geht in keinem Ordner."
    full = tgt.get("pfad") or ""
    out += f" Gemeint ist wohl /{full} (ab der Wurzel)."
    f = folder_for_path(env, full, folders)
    if f is env:
        return out + f" Das liegt in diesem Ordner: pfad=„{outer_to_rel(env, full)}“ (ohne „..“)."
    if f is not None:
        name = f.get("name") or MAIN_NAME
        inner = outer_to_rel(f, full)
        out += f" Das liegt im Ordner „{label(f)}“: ordner=„{name}“, pfad=„{inner}“."
        if write and not can_write(f):
            return out + (" Dort darfst du nur lesen – zum Schreiben mit code_ordner_anfragen (recht „schreiben“, "
                          f"pfad „{f.get('ordner') or ''}“) fragen.")
        if write and f.get(BRANCH_GONE):
            return out + f" Sein Branch ist gelöscht: erst mit {BRANCH_TOOL} umstellen."
        if write and protected:
            return out + (f" Er steht auf einem geschützten Branch: vor dem Schreiben mit {BRANCH_TOOL} (ordner=„{name}“, "
                          "neu=true) einen eigenen Branch abzweigen.")
        return out
    ask = posixpath.dirname(full) if full and posixpath.splitext(full)[1] else full
    proj = f", projekt „{env.get('projekt')}“" if env.get("art") == ART_GITLAB else ""
    return out + (f" Kein Ordner dieser Session umfasst das. Mit code_ordner_anfragen (pfad „{ask}“{proj}, recht "
                  f"„{RIGHT_WRITE if write else RIGHT_READ}“, kurzer Grund) um Zugriff bitten.")


# ------------------------------------------------------------------ Pfade
def inner_path(env: dict, rel: Any) -> str:
    """Pfad relativ zum gewählten Ordner → Pfad ab der Wurzel des Repos bzw. der Nextcloud. Verlässt nie den Ordner."""
    base = env.get("ordner") or ""
    rel_s = clean_path(rel)
    return f"{base}/{rel_s}".strip("/") if base else rel_s


def outer_to_rel(env: dict, full: str) -> str:
    """Pfad ab der Wurzel → relativ zum gewählten Ordner (für Ergebnisse an das Modell)."""
    base = env.get("ordner") or ""
    full = full.strip("/")
    if not base:
        return full
    return full[len(base) + 1:] if full.startswith(base + "/") else ("" if full == base else full)


def md_chain(ordner: str) -> list[str]:
    """CLAUDE.md-Dateien, die beim Start gelten: Wurzel zuerst, zuletzt die des gewählten Ordners."""
    parts = [p for p in (ordner or "").split("/") if p]
    out = [INDEX_NAME]
    for i in range(1, len(parts) + 1):
        out.append("/".join(parts[:i]) + "/" + INDEX_NAME)
    return out


def sub_md(env: dict, full: str, is_dir: bool = False) -> list[str]:
    """CLAUDE.md der Unterordner zwischen dem gewählten Ordner und ``full`` (Pfad ab der Wurzel), äußerste zuerst."""
    base = [p for p in (env.get("ordner") or "").split("/") if p]
    parts = [p for p in full.strip("/").split("/") if p]
    if not is_dir:
        parts = parts[:-1]
    if parts[:len(base)] != base:
        return []
    out = []
    for i in range(len(base) + 1, len(parts) + 1):
        out.append("/".join(parts[:i]) + "/" + INDEX_NAME)
    return out


def index_block(files: list[tuple[str, str]]) -> str:
    """Die gelesenen CLAUDE.md als Abschnitt für den Systemprompt (gekürzt, Gesamtgrenze)."""
    out, total = [], 0
    for path, text in files:
        text = (text or "").strip()
        if not text:
            continue
        if len(text) > INDEX_MAX_CHARS:
            text = text[:INDEX_MAX_CHARS] + "\n… (gekürzt)"
        if total + len(text) > INDEX_TOTAL_MAX_CHARS:
            out.append(f"### /{path}\n(nicht geladen – zu lang; bei Bedarf mit code_read lesen)")
            continue
        total += len(text)
        out.append(f"### /{path}\n{text}")
    return "\n\n".join(out)


# ------------------------------------------------------------------ Konflikte
def conflict_copy(path: str, when: datetime) -> str:
    """Name der Konfliktkopie neben der Datei: ``notiz (Konflikt LLMitMir 2026-11-29 14-03).md``."""
    head, name = posixpath.split(path)
    stem, ext = posixpath.splitext(name)
    if stem.startswith(".") and not ext:
        stem, ext = name, ""
    new = f"{stem} (Konflikt LLMitMir {when.strftime('%Y-%m-%d %H-%M')}){ext}"
    return posixpath.join(head, new) if head else new


def too_big(size: int, max_mb: Any, werkbank: bool = False) -> str:
    """Leer, wenn die Datei klein genug ist – sonst der Grund. Mit ``werkbank`` (eingerichtet) zusätzlich der Weg, die
    Datei in der Sandbox zu verarbeiten und nur kleinere Ergebnisse in den Ordner zu schreiben."""
    try:
        limit = float(max_mb) if max_mb not in (None, "") else DEFAULT_MAX_FILE_MB
    except (TypeError, ValueError):
        limit = DEFAULT_MAX_FILE_MB
    if limit > 0 and size > limit * 1024 * 1024:
        return (f"Die Datei ist {size / 1024 / 1024:.1f} MB groß, in einem Ordner sind höchstens {limit:g} MB je Datei "
                "erlaubt. Sie gehört nicht ins Repo oder in den Ordner, auch nicht über einen lokalen Klon. Sie bleibt im "
                "Chat (Arbeitsbereich) und lässt sich dort herunterladen."
                + (" In der Werkbank liegt sie unter /workspace/: Dort kannst du sie verarbeiten (z. B. entpacken oder "
                   "umwandeln) und nur Ergebnisse unter der Grenze in den Ordner schreiben." if werkbank else ""))
    return ""


READ_MIN_MB = 30   # so viel liest LLMitMir immer, auch wenn die Admin-Grenze (gilt fürs Schreiben) darunter liegt


def read_limit(max_mb: float) -> int:
    """Größte Datei in Bytes, die ganz gelesen wird: die Admin-Grenze, bei „keine Grenze“ (0) ``MAX_FILE_MB_LIMIT``."""
    return int(max(max_mb if max_mb > 0 else MAX_FILE_MB_LIMIT, READ_MIN_MB) * 1024 * 1024)


def read_too_big(name: str, size: int | None, limit: int) -> str:
    """Meldung für eine Datei, die nicht ganz gelesen werden kann (``size`` None = Größe unbekannt)."""
    top = f"{limit / 1024 / 1024:g} MB"
    if size is None or size <= limit:
        return f"„{name}“ ist größer als {top}. Mehr liest LLMitMir je Datei nicht, deshalb wurde sie nicht geladen."
    mb = f"{size / 1024 / 1024:.1f}".removesuffix(".0").replace(".", ",")
    return f"„{name}“ ist {mb} MB groß, LLMitMir liest höchstens {top} je Datei. Sie wurde nicht geladen."


def is_text(data: bytes) -> bool:
    """Grobe Erkennung: UTF-8 ohne Nullbytes gilt als Text."""
    if b"\0" in data[:8192]:
        return False
    try:
        data[:65536].decode("utf-8")
    except UnicodeDecodeError as e:
        return e.start > 65530  # nur am Ende abgeschnitten
    return True


def line_slice(text: str, von: Any = None, bis: Any = None) -> tuple[str, int]:
    """Zeilen ``von``–``bis`` (1-basiert, einschließlich) mit Zeilennummern; dazu die Gesamtzahl der Zeilen."""
    lines = text.splitlines()
    n = len(lines)
    try:
        a = max(1, int(von)) if von not in (None, "") else 1
        b = min(n, int(bis)) if bis not in (None, "") else n
    except (TypeError, ValueError) as e:
        raise ValueError("von_zeile/bis_zeile müssen Zahlen sein") from e
    width = len(str(max(b, 1)))
    return "\n".join(f"{i:>{width}}  {lines[i - 1]}" for i in range(a, b + 1)), n


def replace_once(text: str, alt: str, neu: str) -> str:
    """Genau eine Textstelle ersetzen (wie anleitung_ersetzen) – sonst ValueError mit Grund."""
    if not alt:
        raise ValueError("„alt“ darf nicht leer sein")
    n = text.count(alt)
    if n == 0:
        raise ValueError("Die Textstelle „alt“ kommt in der Datei nicht vor – Datei neu lesen und genau übernehmen")
    if n > 1:
        raise ValueError(f"Die Textstelle „alt“ kommt {n}-mal vor – mehr Kontext angeben, damit sie eindeutig ist")
    return text.replace(alt, neu, 1)


# ------------------------------------------------------------------ GitLab-Commit
def commit_message(title: str, zwecke: list[str], model: str, task_name: str = "") -> str:
    """Commit-Text aus Chat-Titel (oder Aufgabe) und den Zwecken der Änderungen, mit Co-Author-Zeile."""
    seen, items = set(), []
    for z in zwecke:
        z = " ".join(str(z or "").split())
        if z and z not in seen:
            seen.add(z)
            items.append(z)
    head = (f"Aufgabe {task_name}: " if task_name else (f"{title.strip()}: " if (title or "").strip() else ""))
    first = items[0] if items else "Änderungen aus LLMitMir"
    subject = (head + first)[:72].rstrip()
    body = "\n".join(f"- {z}" for z in items[1:])
    trailer = f"Co-Authored-By: LLMitMir ({model})" if model else "Co-Authored-By: LLMitMir"
    return subject + ("\n\n" + body if body else "") + "\n\n" + trailer


def commit_actions(pending: dict[str, dict]) -> list[dict]:
    """Gesammelte Änderungen (Pfad → Änderung) als Aktionen für die Commits-API von GitLab.

    Eine Änderung ist ``{"action": create|update|delete|move, "data": bytes, "von": alter Pfad,
    "last_commit_id": …}``. Binärdateien gehen als base64."""
    out = []
    for path, ch in pending.items():
        act = {"action": ch["action"], "file_path": path}
        if ch["action"] == "move":
            act["previous_path"] = ch["von"]
        if ch["action"] in ("create", "update") or (ch["action"] == "move" and ch.get("data") is not None):
            data: bytes = ch.get("data") or b""
            if is_text(data):
                act.update(content=data.decode("utf-8"), encoding="text")
            else:
                act.update(content=base64.b64encode(data).decode("ascii"), encoding="base64")
        if ch.get("last_commit_id") and ch["action"] in ("update", "move", "delete"):
            act["last_commit_id"] = ch["last_commit_id"]
        out.append(act)
    return out


def looks_like_conflict(status: int, text: str) -> bool:
    """Lehnt GitLab einen Commit ab, weil sich eine Datei geändert hat? (Annahme: 400 mit Hinweis im Text.)"""
    t = (text or "").lower()
    return status in (400, 409) and any(w in t for w in ("changed", "modified", "last_commit_id", "has been updated"))


def versioned(env: dict) -> bool:
    """Lässt sich eine Änderung in dieser Umgebung zurückholen? Für den Auto-Modus (Paket 16): GitLab über die
    Historie, Nextcloud über Versionen und Papierkorb (Annahme: Standard-Apps aktiv), der Arbeitsbereich nicht."""
    return (env or {}).get("art") in (ART_GITLAB, ART_NEXTCLOUD)

"""Code-Werkzeuge: in einem GitLab- oder Nextcloud-Ordner arbeiten (LLMitMir Code, ADR-0016).

Die Regeln (Ordnergrenze, CLAUDE.md, Konflikte, Commit-Text) stehen HA-frei in ``codeenv.py``. Hier wohnen nur die
Anbindungen:

- **GitLab** über die REST-API (Tree, Files, Commits) direkt aus Home Assistant. Schreiben sammelt die Änderungen
  im Lauf (``_state(ctx)["pending"]``); ``flush`` macht daraus am Ende der Antwort **einen** Commit. Das Token geht
  nur an die Adresse des Zugangs, ohne Weiterleitungen.
- **Nextcloud** per WebDAV wie ``tools/dav.py``: Schreiben sofort, mit ``If-Match`` auf das zuletzt gelesene ETag.

Gelesene Stände (GitLab ``last_commit_id``, Nextcloud ETag) merkt sich der Chat in ``chat["code_seen"]`` (weitere
Ordner: ``chat["code_seen_extra"][Speicher]``).

**Mehrere Ordner (ADR 0018):** Jeder Werkzeugaufruf wählt mit ``ordner`` den Hauptordner oder einen weiteren Ordner
(``chat["env_extra"]``). Der gewählte Ordner gilt für diesen Aufruf (``_CUR``, je asyncio-Task), der Stand der Änderungen
je Speicher (ein GitLab-Projekt mit Branch bzw. eine Nextcloud): ein Commit je Projekt und Antwort.
"""
from __future__ import annotations

import base64
import contextvars
import functools
import json
import mimetypes
import posixpath
import urllib.parse
from datetime import datetime
from typing import Any

import aiohttp
from multidict import CIMultiDict

from .. import chatfiles as CF
from .. import diffs as DF
from .. import codeenv as CE
from .. import gitlabprojects as GP
from . import Tool, obj, read_body, register
from .dav import PROPFIND, NS, _auth, files_base

TIMEOUT = aiohttp.ClientTimeout(total=90)
PICK_TIMEOUT = aiohttp.ClientTimeout(total=20)  # Projektliste für die Auswahl: lieber früh Fehler als ein hängender Dialog
MAX_READ_BYTES = 30_000_000
MAX_LIST = 2000


class CodeError(Exception):
    pass


class TooLarge(CodeError):
    """Eine Antwort passte nicht unter die Lesegrenze. Abgeschnittenes wird nie weitergegeben."""

    def __init__(self, text: str, size: int | None = None) -> None:
        super().__init__(text)
        self.size = size


def _size(headers, *names: str) -> int | None:
    return next((int(v) for n in names if (v := str(headers.get(n) or "")).isdigit()), None)


# ------------------------------------------------------------------ Zustand je Lauf
# Ordner des laufenden Werkzeugaufrufs (None = Hauptordner). Eine ContextVar, weil mehrere Aufrufe parallel laufen können.
_CUR: contextvars.ContextVar[dict | None] = contextvars.ContextVar("llmitmir_code_folder", default=None)


def _fresh() -> dict:
    return {"pending": {}, "zwecke": [], "md_loaded": set(), "branch": None, "env": None}


def _state(ctx) -> dict:
    """Stand dieses Laufs für den Speicher des aktuellen Ordners (GitLab-Projekt mit Branch bzw. Nextcloud)."""
    states = getattr(ctx, "_code_states", None)
    if states is None:
        states = {}
        ctx._code_states = states
    e = env(ctx)
    st = states.get(CE.backend_key(e))
    if st is None:
        st = states[CE.backend_key(e)] = _fresh()
    if st["env"] is None:
        st["env"] = e
    return st


def main_env(ctx) -> dict:
    return ctx.code_env if hasattr(ctx, "code_env") else CE.env_of(ctx.chat, getattr(ctx, "root_chat", None))


def extras(ctx) -> list[dict]:
    """Weitere Ordner der Session (Teilaufgaben: die des Hauptchats)."""
    if hasattr(ctx, "code_extra"):
        return ctx.code_extra
    return CE.extras_of(ctx.chat, getattr(ctx, "root_chat", None))


def env(ctx) -> dict:
    cur = _CUR.get()
    return cur if cur is not None else main_env(ctx)


def env_for(ctx, a: dict) -> dict:
    """Ordner eines Werkzeugaufrufs (``ordner`` leer = Hauptordner); unbekannter Name → ValueError."""
    return CE.pick_folder(main_env(ctx), extras(ctx), (a or {}).get("ordner"))


def _seen(ctx) -> dict:
    e = env(ctx)
    if CE.backend_key(e) == CE.backend_key(main_env(ctx)):
        return ctx.chat.setdefault("code_seen", {})
    return ctx.chat.setdefault("code_seen_extra", {}).setdefault(CE.backend_key(e), {})


async def _dotdot(ctx, e: dict, a: dict, write: bool) -> str | None:
    """Pfad mit „..“ (pfad, von, nach): gesperrt wie bisher, aber mit einer Meldung, die den Weg zeigt
    (CE.dotdot_message). Soll in einen Ordner auf geschütztem Branch geschrieben werden, fragt das GitLab einmal."""
    for key in ("pfad", "von", "nach"):
        rel = (a or {}).get(key)
        tgt = CE.dotdot_target(e, rel)
        if tgt is None:
            continue
        folders = [main_env(ctx), *extras(ctx)]
        f = CE.folder_for_path(e, tgt.get("pfad") or "", folders) if not tgt.get("ausserhalb") else None
        protected = False
        if write and f is not None and f is not e and f.get("art") == CE.ART_GITLAB and CE.can_write(f):
            token = _CUR.set(f)
            try:
                be = backend(ctx)
                info = await be.branch_info(await be.branch())
                protected = bool(info and info.get("protected"))
            except (CodeError, PermissionError, ValueError):
                pass  # nur für den Hinweis
            finally:
                _CUR.reset(token)
        return CE.dotdot_message(e, rel, folders, write=write, protected=protected)
    return None


def in_folder(write: bool = False):
    """Werkzeug im Ordner aus ``ordner`` ausführen; schreibend nur, wenn der Ordner das erlaubt (CE.can_write)."""
    def deco(fn):
        @functools.wraps(fn)
        async def run(ctx, a: dict):
            try:
                e = env_for(ctx, a)
            except ValueError as err:
                return f"Fehler: {err}"
            if (why := await _dotdot(ctx, e, a, write)):
                return f"Fehler: {why}"
            if write and not CE.can_write(e):
                return (f"Fehler: Im Ordner „{e.get('name')}“ darfst du nur lesen. Für Schreiben mit "
                        "code_ordner_anfragen (recht „schreiben“) fragen.")
            token = _CUR.set(e if e is not main_env(ctx) else None)
            try:
                return await fn(ctx, a)
            finally:
                _CUR.reset(token)
        return run
    return deco


def _cred(ctx, e: dict) -> dict:
    c = ctx.creds.get(e.get("zugang") or "")
    if not c:
        raise PermissionError("Der Zugang dieser Umgebung ist nicht verfügbar (gelöscht, gesperrt oder für externe "
                              "Modelle nicht freigegeben).")
    if ctx.allowed_creds is not None and c["id"] not in ctx.allowed_creds:
        raise PermissionError(f"Der Zugang „{c.get('name')}“ ist in diesem Projekt nicht freigegeben.")
    return c


def cred_name(ctx) -> str:
    """Name des Zugangs der Umgebung (für Freigabe, Protokoll und den Platzhalter ``zugang`` in den Argumenten)."""
    e = env(ctx)
    c = ctx.store.meta["credentials"].get(e.get("zugang") or "") if CE.active(e) else None
    return (c or {}).get("name") or ""


def cred_name_for(ctx, tool_name: str, a: dict) -> str:
    """Zugang eines Werkzeugaufrufs: der des Ordners aus ``ordner`` (agent.py setzt ihn als ``zugang`` ein).
    ``code_ordner_anfragen`` hat keinen – dort entscheidet die Freigabekarte des Ordners."""
    if tool_name == "code_ordner_anfragen":
        return ""
    try:
        e = env_for(ctx, a)
    except ValueError:
        return ""  # unbekannter Ordner: das Werkzeug meldet sich selbst
    token = _CUR.set(e)
    try:
        return cred_name(ctx)
    finally:
        _CUR.reset(token)


def backend(ctx):
    e = env(ctx)
    if not CE.active(e):
        raise PermissionError("Diese Session arbeitet im Arbeitsbereich – dort gelten file_list/file_read/file_write.")
    c = _cred(ctx, e)
    return GitLab(ctx, e, c) if e["art"] == CE.ART_GITLAB else Nextcloud(ctx, e, c)


# ------------------------------------------------------------------ GitLab
class GitLab:
    art = CE.ART_GITLAB

    def __init__(self, ctx, e: dict, cred: dict) -> None:
        self.ctx, self.env, self.cred = ctx, e, cred
        GP.check(cred, e["projekt"])  # nur ausgewählte Projekte (leere Auswahl = alle), PermissionError mit klarer Meldung
        self.api = CE.gitlab_api(cred)
        self.proj = CE.project_ref(e["projekt"])
        token = str((cred.get("fields") or {}).get("token") or "")
        if not token:
            raise PermissionError(f"Im Zugang „{cred.get('name')}“ fehlt das Token.")
        self.h = {"Authorization": f"Bearer {token}"}

    async def _req(self, method: str, path: str, *, params: dict | None = None, js: Any = None,
                   limit: int = MAX_READ_BYTES) -> tuple[int, dict, bytes]:
        url = f"{self.api}/projects/{self.proj}{path}"
        try:
            async with self.ctx.session.request(method, url, headers=self.h, params=params, json=js, timeout=TIMEOUT,
                                                allow_redirects=False) as r:
                body, cut = await read_body(r, limit) if method != "HEAD" else (b"", False)
                if 300 <= r.status < 400:
                    raise CodeError(f"GitLab leitet weiter (HTTP {r.status}) – Adresse des Zugangs prüfen.")
                if cut and r.status < 400:
                    raise TooLarge("Die Antwort von GitLab ist zu groß und kam nicht vollständig an.",
                                   _size(r.headers, "X-Gitlab-Size"))
                return r.status, CIMultiDict(r.headers), body  # Groß-/Kleinschreibung egal (ETag, Etag, etag)
        except aiohttp.ClientError as e:
            raise CodeError(f"Keine Verbindung zu GitLab ({type(e).__name__}: {e})") from e

    @staticmethod
    def _err(status: int, body: bytes) -> str:
        try:
            msg = json.loads(body or b"{}").get("message") or ""
        except ValueError:
            msg = ""
        hint = {401: "Token ungültig oder abgelaufen", 403: "keine Berechtigung (Token braucht „api“ zum Schreiben)",
                404: "Projekt oder Pfad nicht gefunden"}.get(status, "")
        return f"GitLab HTTP {status}" + (f": {hint}" if hint else "") + (f" ({msg})" if msg else "")

    async def branch(self) -> str:
        st = _state(self.ctx)
        if st["branch"]:
            return st["branch"]
        b = self.env.get("branch") or await self.default_branch()
        st["branch"] = b
        return b

    async def default_branch(self) -> str:
        s, _h, body = await self._req("GET", "")
        if s >= 400:
            raise CodeError(self._err(s, body))
        return json.loads(body).get("default_branch") or "main"

    async def branch_info(self, name: str) -> dict | None:
        """Angaben zu einem Branch (``protected``, ``can_push`` – GitLab beachtet dabei auch Muster wie ``release-*``);
        None = gibt es nicht.

        GitLab antwortet auch mit 404, wenn das Projekt fehlt oder das Token es nicht sehen darf. Darum gilt ein Branch nur
        als „gibt es nicht“, wenn das Projekt erreichbar ist (eigene Abfrage, nicht der Meldungstext); sonst CodeError mit
        dem Projektfehler – ``code_status`` markiert den Ordner dann nicht als „Branch gelöscht“."""
        s, _h, body = await self._req("GET", f"/repository/branches/{urllib.parse.quote(name, safe='')}", limit=200_000)
        if s == 404:
            ps, _ph, pbody = await self._req("GET", "", limit=200_000)
            if ps >= 400:
                raise CodeError(self._err(ps, pbody))
            return None
        if s >= 400:
            raise CodeError(self._err(s, body))
        return json.loads(body or b"{}")

    async def create_branch(self, name: str, ref: str) -> dict:
        s, _h, body = await self._req("POST", "/repository/branches", params={"branch": name, "ref": ref}, limit=200_000)
        if s >= 400:
            raise CodeError(self._err(s, body))
        return json.loads(body or b"{}")

    async def list(self, full: str, recursive: bool) -> list[dict]:
        ref = await self.branch()
        out, page = [], 1
        while len(out) < MAX_LIST:
            s, h, body = await self._req("GET", "/repository/tree", params={
                "path": full, "ref": ref, "per_page": 100, "page": page, "recursive": "true" if recursive else "false"})
            if s == 404 and page == 1:
                return []
            if s >= 400:
                raise CodeError(self._err(s, body))
            items = json.loads(body or b"[]")
            out += [{"pfad": i["path"], "ordner": i.get("type") == "tree"} for i in items]
            nxt = h.get("X-Next-Page") or h.get("x-next-page")
            if not nxt or not items:
                break
            page = int(nxt)
        # Änderungen dieses Laufs, die noch nicht committet sind
        pend = _state(self.ctx)["pending"]
        have = {i["pfad"] for i in out}
        prefix = f"{full}/" if full else ""
        for p, ch in pend.items():
            if ch["action"] in ("create", "update", "move") and p.startswith(prefix) and p not in have:
                if recursive or "/" not in p[len(prefix):]:
                    out.append({"pfad": p, "ordner": False, "neu": True})
            if ch["action"] == "delete" or ch.get("weg"):
                out = [i for i in out if i["pfad"] != p]
        return out[:MAX_LIST]

    async def get(self, full: str) -> tuple[bytes, str] | None:
        pend = _state(self.ctx)["pending"].get(full)
        if pend is not None:
            if pend["action"] == "delete" or pend.get("weg"):
                return None
            if pend.get("data") is not None:
                return pend["data"], pend.get("last_commit_id") or ""
        ref = await self.branch()
        limit = _read_limit(self.ctx)
        try:  # der Inhalt kommt als Base64 (4/3 der Größe) in JSON
            s, _h, body = await self._req("GET", f"/repository/files/{urllib.parse.quote(full, safe='')}",
                                          params={"ref": ref}, limit=limit * 4 // 3 + 100_000)
        except TooLarge as e:
            raise TooLarge(CE.read_too_big(posixpath.basename(full), e.size, limit), e.size) from e
        if s == 404:
            return None
        if s >= 400:
            raise CodeError(self._err(s, body))
        js = json.loads(body)
        data = base64.b64decode(js.get("content") or "")
        if len(data) > limit:
            raise TooLarge(CE.read_too_big(posixpath.basename(full), len(data), limit), len(data))
        return data, js.get("last_commit_id") or ""

    async def version(self, full: str) -> str | None:
        """Aktuelle ``last_commit_id`` der Datei (None = gibt es nicht)."""
        ref = await self.branch()
        s, h, body = await self._req("HEAD", f"/repository/files/{urllib.parse.quote(full, safe='')}", params={"ref": ref})
        if s == 404:
            return None
        if s >= 400:
            raise CodeError(self._err(s, body))
        return h.get("X-Gitlab-Last-Commit-Id") or ""

    async def commit(self, message: str, actions: list[dict]) -> tuple[int, dict | str]:
        branch = await self.branch()
        s, _h, body = await self._req("POST", "/repository/commits",
                                      js={"branch": branch, "commit_message": message, "actions": actions})
        if s >= 400:
            try:
                return s, json.loads(body or b"{}").get("message") or body.decode("utf-8", "ignore")[:300]
            except ValueError:
                return s, body.decode("utf-8", "ignore")[:300]
        return s, json.loads(body)


# ------------------------------------------------------------------ Nextcloud
class Nextcloud:
    art = CE.ART_NEXTCLOUD

    def __init__(self, ctx, e: dict, cred: dict) -> None:
        self.ctx, self.env, self.cred = ctx, e, cred
        self.base = files_base(cred)
        self.auth = _auth(cred)

    def url(self, full: str) -> str:
        return f"{self.base}/{'/'.join(urllib.parse.quote(p) for p in full.split('/'))}" if full else f"{self.base}/"

    async def _req(self, method: str, full: str, *, data: bytes | str | None = None, headers: dict | None = None,
                   limit: int = MAX_READ_BYTES) -> tuple[int, dict, bytes]:
        try:
            async with self.ctx.session.request(method, self.url(full), data=data, auth=self.auth, headers=headers or {},
                                                timeout=TIMEOUT, allow_redirects=False) as r:
                body, cut = await read_body(r, limit) if method not in ("HEAD", "PUT", "DELETE", "MOVE", "MKCOL") else (b"", False)
                if cut and r.status < 400:
                    raise TooLarge("Die Antwort der Nextcloud ist zu groß und kam nicht vollständig an.",
                                   _size(r.headers, "Content-Length"))
                return r.status, CIMultiDict(r.headers), body  # Groß-/Kleinschreibung egal (ETag, Etag, etag)
        except aiohttp.ClientError as e:
            raise CodeError(f"Keine Verbindung zur Nextcloud ({type(e).__name__}: {e})") from e

    async def list(self, full: str, recursive: bool) -> list[dict]:
        import xml.etree.ElementTree as ET

        out, todo = [], [(full, 1)]
        depth = 4 if recursive else 1
        while todo and len(out) < MAX_LIST:
            rel, lvl = todo.pop(0)
            s, _h, xml = await self._req("PROPFIND", rel + "/" if rel else "", data=PROPFIND, headers={"Depth": "1"})
            if s == 404 and rel == full:
                return []
            if s >= 400:
                raise CodeError(f"Nextcloud HTTP {s} bei /{rel}")
            for resp in ET.fromstring(xml).findall("d:response", NS)[1:]:
                name = urllib.parse.unquote(resp.findtext("d:href", "", NS)).rstrip("/").rsplit("/", 1)[-1]
                prop = resp.find("d:propstat/d:prop", NS)
                is_dir = prop is not None and prop.find("d:resourcetype/d:collection", NS) is not None
                rp = f"{rel}/{name}" if rel else name
                item = {"pfad": rp, "ordner": is_dir}
                if prop is not None and not is_dir:
                    item["groesse"] = int(prop.findtext("d:getcontentlength", "0", NS) or 0)
                out.append(item)
                if is_dir and lvl < depth:
                    todo.append((rp, lvl + 1))
        return out[:MAX_LIST]

    async def get(self, full: str) -> tuple[bytes, str] | None:
        limit = _read_limit(self.ctx)
        try:
            s, h, body = await self._req("GET", full, limit=limit)
        except TooLarge as e:
            raise TooLarge(CE.read_too_big(posixpath.basename(full), e.size, limit), e.size) from e
        if s == 404:
            return None
        if s >= 400:
            raise CodeError(f"Nextcloud HTTP {s} beim Lesen von /{full}")
        return body, (h.get("ETag") or "").strip('"')

    async def version(self, full: str) -> str | None:
        s, h, _b = await self._req("HEAD", full)
        if s == 404:
            return None
        if s >= 400:
            raise CodeError(f"Nextcloud HTTP {s} bei /{full}")
        return (h.get("ETag") or "").strip('"')

    async def _mkdirs(self, full: str) -> None:
        parts = full.split("/")[:-1]
        for i in range(1, len(parts) + 1):
            s, _h, _b = await self._req("MKCOL", "/".join(parts[:i]))
            if s not in (201, 405, 301, 302):  # 405 = gibt es schon
                if s >= 400 and s != 409:
                    raise CodeError(f"Nextcloud HTTP {s}: Ordner /{'/'.join(parts[:i])} nicht angelegt")

    async def put(self, full: str, data: bytes, etag: str | None) -> tuple[int, str]:
        """``etag`` = zuletzt gelesenes ETag (If-Match), None = neue Datei (If-None-Match: *), "" = ohne Prüfung."""
        headers = {"If-Match": f'"{etag}"'} if etag else ({"If-None-Match": "*"} if etag is None else {})
        s, h, _b = await self._req("PUT", full, data=data, headers=headers)
        if s == 409:  # Elternordner fehlt
            await self._mkdirs(full)
            s, h, _b = await self._req("PUT", full, data=data, headers=headers)
        return s, (h.get("ETag") or "").strip('"')

    async def delete(self, full: str, etag: str | None) -> int:
        s, _h, _b = await self._req("DELETE", full, headers={"If-Match": f'"{etag}"'} if etag else {})
        return s

    async def move(self, src: str, dst: str) -> int:
        await self._mkdirs(dst)
        s, _h, _b = await self._req("MOVE", src, headers={"Destination": self.url(dst), "Overwrite": "F"})
        return s


# ------------------------------------------------------------------ gemeinsame Hilfen
def _rel(ctx, full: str) -> str:
    return CE.outer_to_rel(env(ctx), full)


async def _sub_index(ctx, be, full: str, is_dir: bool = False) -> dict:
    """CLAUDE.md der Unterordner auf dem Weg zu ``full`` – je Lauf einmal, wie Claude Code."""
    st = _state(ctx)
    found = {}
    for p in CE.sub_md(env(ctx), full, is_dir):
        if p in st["md_loaded"]:
            continue
        st["md_loaded"].add(p)
        try:
            got = await be.get(p)
        except CodeError:
            continue
        if got:
            text = got[0].decode("utf-8", "ignore")
            found["/" + _rel(ctx, p)] = text[:CE.INDEX_MAX_CHARS]
    return {"claude_md_unterordner": found} if found else {}


async def _conflict(ctx, rel: str) -> str:
    """Die Datei hat sich seit dem Lesen geändert: Person fragen (Karte), unbeaufsichtigt immer eine Kopie."""
    if ctx.task is not None:
        return CE.COPY
    decision = await ctx.manager.ask_permission(ctx.run, {
        "tool": CE.CONFLICT_TOOL, "label": "Datei wurde zwischendurch geändert", "icon": "mdi:file-alert-outline",
        "args": {"pfad": rel, "umgebung": CE.LABELS.get(env(ctx).get("art"), "")}, "choices": list(CE.CONFLICT_ANSWERS)})
    ctx._decided(decision if decision in ("deny", "skip") else "once")
    return decision if decision in CE.CONFLICT_ANSWERS else "deny"


def _max_mb(ctx) -> float:
    if hasattr(ctx, "max_mb"):  # Seitenbereich (_ui)
        return ctx.max_mb
    return CE.rules(ctx.manager.config.data, ctx.user_id)["max_file_mb"]


def _read_limit(ctx) -> int:
    return CE.read_limit(_max_mb(ctx))


async def _data_from(ctx, a: dict) -> bytes:
    if a.get("aus_arbeitsbereich"):
        return await ctx.store.async_read_file("chat", ctx.files_id, str(a["aus_arbeitsbereich"]))
    if "inhalt" not in a:
        raise ValueError("„inhalt“ oder „aus_arbeitsbereich“ angeben")
    return str(a.get("inhalt") or "").encode("utf-8")


def _note_zweck(ctx, a: dict, default: str) -> None:
    _state(ctx)["zwecke"].append(str(a.get("zweck") or "").strip() or default)


async def _store(ctx, be, full: str, data: bytes, last_id: str | None, a: dict, verb: str) -> dict:
    """Eine Datei schreiben bzw. für den Commit vormerken. ``last_id`` None = neue Datei."""
    rel = _rel(ctx, full)
    if be.art == CE.ART_GITLAB:
        pend = _state(ctx)["pending"]
        old = pend.get(full)
        if old and old["action"] == "create":
            action = "create"
        else:
            action = "create" if last_id is None else "update"
        pend[full] = {"action": action, "data": data, "last_commit_id": last_id or ""}
        _note_zweck(ctx, a, f"{verb} {rel}")
        return {"ok": True, "pfad": rel, "bytes": len(data), "commit": "am Ende der Antwort"}
    s, etag = await be.put(full, data, last_id)
    if s == 412:
        return {"konflikt": True}
    if s >= 400:
        raise CodeError(f"Nextcloud HTTP {s} beim Schreiben von /{rel}")
    _seen(ctx)[full] = etag
    _note_zweck(ctx, a, f"{verb} {rel}")
    return {"ok": True, "pfad": rel, "bytes": len(data)}


async def _write_checked(ctx, be, full: str, data: bytes, a: dict, verb: str, seen_id: str | None = None) -> Any:
    """Schreiben mit Konfliktprüfung: vorhandene Dateien nur mit bekanntem, aktuellem Stand."""
    rel = _rel(ctx, full)
    if (why := CE.too_big(len(data), _max_mb(ctx), getattr(ctx.manager, "werkbank", None) is not None)):
        return f"Fehler: {why}"
    pend = _state(ctx)["pending"].get(full) if be.art == CE.ART_GITLAB else None
    if pend is not None and pend["action"] in ("create", "update"):
        return await _store(ctx, be, full, data, pend.get("last_commit_id") or None, a, verb)
    current = await be.version(full)
    if current is None:
        res = await _store(ctx, be, full, data, None, a, verb)
    else:
        seen = seen_id if seen_id is not None else _seen(ctx).get(full)
        if seen is None:
            return (f"Fehler: /{rel} gibt es schon und ist in diesem Chat noch nicht gelesen. Erst mit code_read lesen, "
                    "dann schreiben – oder code_edit für eine gezielte Änderung nutzen.")
        use = current
        if not current or seen != current:  # ohne Versionskennung lässt sich nichts prüfen: wie ein Konflikt
            choice = await _conflict(ctx, rel)
            if choice == CE.REAPPLY:
                _seen(ctx).pop(full, None)
                return (f"Fehler: /{rel} wurde geändert, seit du sie gelesen hast. Die Person möchte, dass du die Datei "
                        "neu liest und deine Änderung auf den neuen Stand anwendest.")
            if choice == CE.COPY:
                return await _write_copy(ctx, be, full, data, a, verb)
            if choice != CE.OVERWRITE:
                return f"Abgelehnt: /{rel} wurde nicht geschrieben (Konflikt, die Person hat abgelehnt)."
        res = await _store(ctx, be, full, data, use, a, verb)
    if res.get("konflikt"):  # Nextcloud: zwischen Prüfen und Schreiben geändert
        choice = await _conflict(ctx, rel)
        if choice == CE.COPY:
            return await _write_copy(ctx, be, full, data, a, verb)
        if choice == CE.OVERWRITE:
            res = await _store(ctx, be, full, data, "", a, verb)
        else:
            return f"Fehler: /{rel} wurde zwischendurch geändert – neu lesen und die Änderung neu anwenden."
    return res | await _sub_index(ctx, be, full)


async def _write_copy(ctx, be, full: str, data: bytes, a: dict, verb: str) -> dict:
    copy = CE.conflict_copy(full, datetime.now())
    res = await _store(ctx, be, copy, data, None, a, f"{verb} (Konfliktkopie)")
    return res | {"hinweis": f"/{_rel(ctx, full)} wurde zwischendurch geändert. Deine Fassung liegt als Kopie unter "
                             f"/{_rel(ctx, copy)} – das im Bericht nennen."}


# ------------------------------------------------------------------ Diff (diffs.py)
def _folder_label(ctx) -> str:
    """Kurzer Name des Ordners für die Diff-Ansicht: Name des weiteren Ordners, sonst Projekt/Pfad."""
    e = env(ctx)
    path = "/".join(p for p in (str(e.get("projekt") or ""), str(e.get("ordner") or "").strip("/")) if p)
    return str(e.get("name") or path or CE.LABELS.get(e.get("art"), ""))


async def _before(be, full: str) -> bytes | int | None:
    """Inhalt vor der Änderung (GitLab: auch noch nicht committete Änderungen dieses Laufs); None = gibt es nicht,
    eine Zahl = zu groß zum Lesen, nur die Größe."""
    try:
        got = await be.get(full)
    except TooLarge as e:
        return e.size or _read_limit(be.ctx)
    except CodeError:
        return None
    return got[0] if got else None


def _note_write(ctx, res: Any, full: str, before: bytes | int | None, data: bytes) -> None:
    """Geschrieben: im Diff vormerken. Eine Konfliktkopie ist eine neue Datei neben der alten."""
    if not isinstance(res, dict) or not res.get("ok") or not res.get("pfad"):
        return
    DF.note(ctx, _folder_label(ctx), res["pfad"], before if res["pfad"] == _rel(ctx, full) else None, data)


# ------------------------------------------------------------------ Werkzeuge
def _write_blocked(be) -> str | None:
    """GitLab-Token ohne Recht „api“: gleich beim Schreiben ablehnen, nicht erst beim Commit am Ende der Antwort."""
    if be.art == CE.ART_GITLAB and CE.gitlab_write_missing(be.cred):
        return f"Fehler: {CE.GITLAB_SCOPE_HINT}"
    return None


def _commit_error(s: int, res: Any) -> str:
    """Abgelehnter Commit im Klartext; fehlende Rechte (403, „insufficient_scope“) mit dem Hinweis auf „api“."""
    if s == 403:
        return f"Commit abgelehnt (HTTP 403): {CE.GITLAB_SCOPE_HINT}"
    if s == 401:
        return "Commit abgelehnt (HTTP 401): GitLab hat den Token abgelehnt (abgelaufen, zurückgezogen oder falsch kopiert?)"
    return f"Commit abgelehnt (HTTP {s}): {res}"


@in_folder(write=False)
async def code_list(ctx, a: dict):
    be = backend(ctx)
    full = CE.inner_path(env(ctx), a.get("pfad"))
    items = await be.list(full, bool(a.get("rekursiv")))
    entries = [dict(i, pfad=_rel(ctx, i["pfad"]) + ("/" if i.get("ordner") else "")) for i in items]
    return {"ordner": "/" + _rel(ctx, full), "eintraege": entries} | await _sub_index(ctx, be, full, is_dir=True)


@in_folder(write=False)
async def code_read(ctx, a: dict):
    be = backend(ctx)
    full = CE.inner_path(env(ctx), a.get("pfad"))
    rel = _rel(ctx, full)
    got = await be.get(full)
    if got is None:
        return f"Fehler: /{rel} gibt es nicht"
    data, ver = got
    if ver and full not in _state(ctx)["pending"]:
        _seen(ctx)[full] = ver
    extra = await _sub_index(ctx, be, full)
    if a.get("speichern_als"):
        info = await CF.save(ctx, str(a["speichern_als"]), data)
        await ctx.emit_files()
        return {"ok": True, "gespeichert": info, "hinweis": "Liegt im Arbeitsbereich (file_read, Werkbank)."} | extra
    if CE.is_text(data):
        text = data.decode("utf-8", "ignore")
        if a.get("von_zeile") or a.get("bis_zeile"):
            body, n = CE.line_slice(text, a.get("von_zeile"), a.get("bis_zeile"))
            return {"pfad": rel, "zeilen_gesamt": n, "inhalt": body} | extra
        if len(text) > CE.READ_MAX_CHARS:
            return {"pfad": rel, "inhalt": text[:CE.READ_MAX_CHARS],
                    "hinweis": f"Gekürzt ({len(text)} Zeichen) – mit von_zeile/bis_zeile weiterlesen."} | extra
        return {"pfad": rel, "inhalt": text} | extra
    from .files import extract_document

    ctype = mimetypes.guess_type(full)[0] or ""
    out = await extract_document(ctx, posixpath.basename(full), data, ctype, frage=a.get("frage"), bild=a.get("bild"))
    return ({"pfad": rel, "inhalt": out} if isinstance(out, str) else {"pfad": rel, "ergebnis": out}) | extra


@in_folder(write=True)
async def code_write(ctx, a: dict):
    be = backend(ctx)
    if (blocked := _write_blocked(be)):
        return blocked
    full = CE.inner_path(env(ctx), a.get("pfad"))
    if not CE.clean_path(a.get("pfad")):
        return "Fehler: Dateipfad fehlt"
    data = await _data_from(ctx, a)
    before = await _before(be, full)
    res = await _write_checked(ctx, be, full, data, a, "Geschrieben:")
    _note_write(ctx, res, full, before, data)
    return res


@in_folder(write=True)
async def code_edit(ctx, a: dict):
    be = backend(ctx)
    if (blocked := _write_blocked(be)):
        return blocked
    full = CE.inner_path(env(ctx), a.get("pfad"))
    got = await be.get(full)
    if got is None:
        return f"Fehler: /{_rel(ctx, full)} gibt es nicht"
    data, ver = got
    if not CE.is_text(data):
        return "Fehler: Keine Textdatei – mit code_write ganz ersetzen"
    try:
        new = CE.replace_once(data.decode("utf-8"), str(a.get("alt") or ""), str(a.get("neu") or ""))
    except ValueError as e:
        return f"Fehler: {e}"
    # gerade frisch gelesen: der Stand ist aktuell (außer jemand schreibt in genau diesem Moment)
    res = await _write_checked(ctx, be, full, new.encode("utf-8"), a, "Geändert:", seen_id=ver)
    _note_write(ctx, res, full, data, new.encode("utf-8"))
    return res


@in_folder(write=True)
async def code_move(ctx, a: dict):
    be = backend(ctx)
    if (blocked := _write_blocked(be)):
        return blocked
    e = env(ctx)
    src, dst = CE.inner_path(e, a.get("von")), CE.inner_path(e, a.get("nach"))
    if not src or not dst or src == dst:
        return "Fehler: „von“ und „nach“ angeben (verschiedene Pfade)"
    if await be.version(dst) is not None:
        return f"Fehler: /{_rel(ctx, dst)} gibt es schon"
    if be.art == CE.ART_GITLAB:
        pend = _state(ctx)["pending"]
        old = pend.pop(src, None)
        if old and old["action"] == "create":
            pend[dst] = old  # im selben Lauf angelegt: einfach unter dem neuen Namen anlegen
        else:
            ver = await be.version(src)
            if ver is None:
                return f"Fehler: /{_rel(ctx, src)} gibt es nicht"
            pend[dst] = {"action": "move", "von": src, "last_commit_id": ver,
                         "data": old.get("data") if old else None}
            pend[src] = {"action": "delete", "weg": True, "intern": True}
        _note_zweck(ctx, a, f"Verschoben: {_rel(ctx, src)} → {_rel(ctx, dst)}")
        DF.note_moved(ctx, _folder_label(ctx), _rel(ctx, src), _rel(ctx, dst))
        return {"ok": True, "von": _rel(ctx, src), "nach": _rel(ctx, dst), "commit": "am Ende der Antwort"}
    s = await be.move(src, dst)
    if s >= 400:
        return f"Fehler: Nextcloud HTTP {s} beim Verschieben"
    _seen(ctx).pop(src, None)
    _note_zweck(ctx, a, f"Verschoben: {_rel(ctx, src)} → {_rel(ctx, dst)}")
    DF.note_moved(ctx, _folder_label(ctx), _rel(ctx, src), _rel(ctx, dst))
    return {"ok": True, "von": _rel(ctx, src), "nach": _rel(ctx, dst)}


@in_folder(write=True)
async def code_delete(ctx, a: dict):
    be = backend(ctx)
    if (blocked := _write_blocked(be)):
        return blocked
    full = CE.inner_path(env(ctx), a.get("pfad"))
    rel = _rel(ctx, full)
    if not CE.clean_path(a.get("pfad")):
        return "Fehler: Den gewählten Ordner selbst löscht LLMitMir nicht"
    before = await _before(be, full)
    res = await _delete(ctx, be, a, full, rel)
    if isinstance(res, dict) and before is not None:
        DF.note(ctx, _folder_label(ctx), rel, before, None)
    return res


async def _delete(ctx, be, a: dict, full: str, rel: str) -> dict | str:
    if be.art == CE.ART_GITLAB:
        pend = _state(ctx)["pending"]
        if (old := pend.get(full)) and old["action"] == "create":
            pend.pop(full)
            return {"ok": True, "pfad": rel, "hinweis": "Im selben Lauf angelegt – wieder verworfen."}
        ver = await be.version(full)
        if ver is None:
            return f"Fehler: /{rel} gibt es nicht (Ordner löscht man über ihre Dateien)"
        pend[full] = {"action": "delete", "last_commit_id": _seen(ctx).get(full) or ver}
        _note_zweck(ctx, a, f"Gelöscht: {rel}")
        return {"ok": True, "pfad": rel, "commit": "am Ende der Antwort", "wiederherstellbar": "über die Git-Historie"}
    s = await be.delete(full, _seen(ctx).get(full))
    if s == 412:
        return f"Fehler: /{rel} wurde geändert, seit du sie gelesen hast – nicht gelöscht. Neu lesen und die Person fragen."
    if s >= 400:
        return f"Fehler: Nextcloud HTTP {s} beim Löschen"
    _seen(ctx).pop(full, None)
    _note_zweck(ctx, a, f"Gelöscht: {rel}")
    return {"ok": True, "pfad": rel, "wiederherstellbar": "über den Papierkorb der Nextcloud (Annahme: aktiv)"}


def _emit_chat(ctx) -> None:
    """Die Oberfläche über geänderte Ordner informieren (Kopfzeile, Reiter Umgebung, Chips im Eingabefeld)."""
    try:
        ctx.manager.emit(ctx.user_id, {"type": "chat", "chat": ctx.store.chat_summary(ctx.chat)})
    except Exception:  # noqa: BLE001 - nur Anzeige
        pass


def _pending_count(ctx, e: dict) -> int:
    st = (getattr(ctx, "_code_states", None) or {}).get(CE.backend_key(e))
    return len([1 for ch in (st or {}).get("pending", {}).values() if not ch.get("intern")])


async def _status_one(ctx) -> dict:
    """Stand eines Ordners. GitLab mit festem Branch: gleicht ab, ob es den Branch noch gibt (gelöscht nach dem Merge?),
    und merkt das Ergebnis am Ordner (``CE.BRANCH_GONE``, in der Oberfläche sichtbar)."""
    e = env(ctx)
    out = {"ordner": CE.label(e), "wurzel": "/" + (e.get("ordner") or ""), "umgebung": CE.describe(e, cred_name(ctx)),
           "versioniert": CE.versioned(e)}
    if e.get("art") == CE.ART_GITLAB:
        be = backend(ctx)
        if e.get("branch"):
            info = await be.branch_info(e["branch"])
            if CE.mark_branch(e, info is not None):
                ctx._code_marked = True
            if info is None:
                out.update(branch=e["branch"], branch_geloescht=True, hinweis=CE.branch_gone_hint(e))
            elif info.get("protected"):
                out["geschuetzt"] = True
                if CE.can_write(e):
                    out["hinweis"] = (f"Der Branch „{e['branch']}“ ist geschützt. Für Änderungen mit {CE.BRANCH_TOOL} "
                                      "(neu=true) einen eigenen Branch abzweigen – keinen weiteren Ordner anfragen.")
        if "branch_geloescht" not in out:
            out["branch"] = await be.branch()
            out["ordner"] = CE.label(e, out["branch"])
        pend = _state(ctx)["pending"]
        prefix = (e.get("ordner") or "") + "/" if e.get("ordner") else ""
        out["noch_nicht_committet"] = [{"pfad": _rel(ctx, p), "aktion": ch["action"]}
                                       for p, ch in pend.items() if not ch.get("intern") and p.startswith(prefix)]
    return out


async def code_status(ctx, a: dict):
    ctx._code_marked = False
    try:
        out = await _status_one(ctx)
    except (CodeError, PermissionError, ValueError) as err:  # z. B. Projekt fehlt: melden, nichts markieren
        out = {"ordner": CE.label(main_env(ctx)), "fehler": str(err)}
    more = []
    for x in extras(ctx):
        token = _CUR.set(x)
        try:
            more.append({"ordner": CE.label(x), "recht": "lesen und schreiben" if CE.can_write(x) else "nur lesen",
                         "quelle": "selbst angefragt" if x.get("quelle") == CE.SOURCE_GRANT else "von der Person"}
                        | await _status_one(ctx))
        except (CodeError, PermissionError, ValueError) as err:
            more.append({"ordner": CE.label(x), "fehler": str(err)})
        finally:
            _CUR.reset(token)
    if more:
        out["weitere_ordner"] = more
    if ctx._code_marked:
        _emit_chat(ctx)
    return out


@in_folder(write=True)
async def code_branch(ctx, a: dict):
    """Einen Ordner mit Schreibrecht auf einen anderen Branch stellen, bei Bedarf einen neuen anlegen (Entscheidung
    23.12.2026). Das Recht bleibt dasselbe; geschützte Branches sind als Ziel gesperrt. Der Kurzname bleibt – ein Pfad
    im selben Projekt ist ein Eintrag. Noch nicht committete Änderungen gehen am Ende der Antwort auf den alten Branch."""
    e = env(ctx)
    if e.get("art") != CE.ART_GITLAB:
        return "Fehler: Branches gibt es nur bei GitLab-Ordnern."
    try:
        target = CE.clean_branch(a.get("branch"))
        base = CE.clean_branch(a.get("von")) if str(a.get("von") or "").strip() else ""
    except ValueError as err:
        return f"Fehler: {err}"
    old = e.get("branch") or ""
    if target == old and not e.get(CE.BRANCH_GONE):
        return {"ok": True, "ordner": CE.label(e), "hinweis": "Der Ordner steht schon auf diesem Branch."}
    main = main_env(ctx)
    is_main = e is main
    new = CE.with_branch(e, target)
    if why := CE.branch_switch_check(new, main, extras(ctx), e):
        return f"Fehler: {why}"
    created = False
    try:
        be = backend(ctx)
        info = await be.branch_info(target)  # Projekt fehlt/nicht sichtbar: CodeError, kein „gibt es nicht“
        if info is None:
            if not a.get("neu"):
                return (f"Fehler: Den Branch „{target}“ gibt es nicht. Zum Anlegen neu=true setzen (abgezweigt von "
                        "„von“, sonst vom aktuellen Branch des Ordners).")
            if blocked := _write_blocked(be):
                return blocked
            if not base:
                base = old if old and not e.get(CE.BRANCH_GONE) else await be.default_branch()
            info = await be.create_branch(target, base)
            created = True
    except (CodeError, PermissionError) as err:
        return f"Fehler: {err}"
    if info.get("protected"):
        return (f"Fehler: Der Branch „{target}“ ist geschützt"
                + (" (gerade angelegt – eine Regel des Projekts schützt ihn)" if created else "")
                + f". Auf geschützte Branches stellt LLMitMir keinen Ordner um. Einen eigenen Branch abzweigen: "
                  f"{CE.BRANCH_TOOL} mit neu=true und einem anderen Namen.")
    if is_main:
        ctx.chat["env"] = new
        ctx.chat.pop("code_seen", None)  # gelesene Stände gelten nur auf dem alten Branch
    else:
        lst = ctx.chat.get("env_extra")
        lst = [dict(x) for x in extras(ctx)] if lst is None else lst  # Teilaufgabe: die Ordner des Hauptchats
        i = next((i for i, x in enumerate(lst) if x.get("name") == e.get("name")), None)
        if i is None:
            return f"Fehler: Den Ordner „{e.get('name')}“ gibt es nicht mehr."
        lst[i] = new
        ctx.chat["env_extra"] = lst
        (ctx.chat.get("code_seen_extra") or {}).pop(CE.backend_key(e), None)
    _emit_chat(ctx)
    hint = f"Der Kurzname bleibt: bei code_* weiter ordner=„{new.get('name') or ''}“ angeben" if not is_main else \
        "Der Hauptordner arbeitet jetzt auf diesem Branch (code_* ohne ordner)"
    n = _pending_count(ctx, e)
    if n:
        hint += f". {n} noch nicht committete Änderung(en) gehen am Ende der Antwort auf „{old or 'Standard-Branch'}“"
    out = {"ok": True, "ordner": CE.label(new), "branch": target, "vorher": old or "Standard-Branch", "hinweis": hint + "."}
    if created:
        out["angelegt_von"] = base
    if info.get("can_push") is False:
        out["warnung"] = "Das Token darf auf diesen Branch nicht pushen – Commits werden abgelehnt."
    return out


async def code_ordner_zurueckgeben(ctx, a: dict):
    """Einen selbst angefragten weiteren Ordner wieder abgeben (Entscheidung 23.12.2026). Gibt nur Rechte ab: Nutzt
    kein Ordner der Session den Zugang mehr, fällt auch dessen Freigabe für den Chat weg – sonst wären Nextcloud/HTTP mit
    ihm nicht mehr auf Ordner begrenzt."""
    from .. import policy as P

    lst = [dict(x) for x in extras(ctx)] if ctx.chat.get("env_extra") is None else ctx.chat["env_extra"]
    try:
        gone = CE.remove_extra(lst, a.get("ordner"))
    except ValueError as err:
        return f"Fehler: {err}"
    ctx.chat["env_extra"] = lst
    (ctx.chat.get("code_seen_extra") or {}).pop(CE.backend_key(gone), None)
    revoked = False
    cred_id = gone.get("zugang") or ""
    if not CE.cred_in_use(cred_id, [main_env(ctx), *lst]):
        revoked = P.revoke(ctx.chat, cred_id)
        root = getattr(ctx, "root_chat", None)
        if isinstance(root, dict) and root is not ctx.chat and not CE.cred_in_use(
                cred_id, [CE.env_of(root), *CE.extras_of(root)]):
            revoked = P.revoke(root, cred_id) or revoked
    _emit_chat(ctx)
    out = {"ok": True, "zurueckgegeben": CE.label(gone)}
    if revoked:
        out["zugang"] = "Die Freigabe des Zugangs für diesen Chat ist ebenfalls entfallen."
    if n := _pending_count(ctx, gone):
        out["hinweis"] = f"{n} Änderung(en) aus diesem Ordner werden am Ende der Antwort noch committet."
    return out


async def code_ordner_anfragen(ctx, a: dict):
    """Zugriff auf einen Ordner außerhalb der Session erbitten (ADR 0018): Die Person entscheidet per Karte –
    *lesen*, *lesen und schreiben* oder ablehnen. Eine Zusage gilt für diesen Chat; der Ordner wird ein weiterer Ordner.
    Geplante Aufgaben fragen nie: Sie arbeiten nur in den Ordnern, die die Aufgabe mitbringt."""
    from .. import credentials as C
    from .. import policy as P

    if ctx.task is not None:
        return "Fehler: Geplante Aufgaben arbeiten nur in ihren eigenen Ordnern – hier ist keine Rückfrage möglich."
    main = main_env(ctx)
    name = str(a.get("mit_zugang") or "").strip()
    cred = C.find(ctx.creds, name) if name else ctx.creds.get(main.get("zugang") or "")
    if not cred:
        return f"Fehler: Zugang „{name}“ gibt es hier nicht (gesperrt oder für externe Modelle nicht freigegeben)."
    art = CE.ART_GITLAB if CE.is_gitlab_cred(cred) else CE.ART_NEXTCLOUD if cred.get("type") == "webdav" else ""
    if not art:
        return f"Fehler: „{cred.get('name')}“ ist weder ein GitLab- noch ein Nextcloud-Zugang."
    if CE.dotdot_target({}, a.get("pfad")) is not None:
        return ("Fehler: pfad gilt hier ab der Wurzel des Repos bzw. der Nextcloud, nicht relativ zu einem Ordner – ohne "
                "„..“ angeben (z. B. „ci“, leer für die Wurzel).")
    want = CE.RIGHT_WRITE if str(a.get("recht") or "").strip() == CE.RIGHT_WRITE else CE.RIGHT_READ
    projekt, branch = a.get("projekt"), a.get("branch")
    if art == CE.ART_GITLAB and not projekt and main.get("zugang") == cred["id"]:
        projekt, branch = main.get("projekt"), branch or main.get("branch")  # anderer Pfad im selben Repo
    try:
        e = CE.clean_env({"art": art, "zugang": cred["id"], "projekt": projekt, "ordner": a.get("pfad"),
                          "branch": branch}, {cred["id"]: cred})
    except ValueError as err:
        return f"Fehler: {err}"
    for x in [main, *extras(ctx)]:
        if CE.active(x) and CE.same_folder(x, e) and (want == CE.RIGHT_READ or CE.can_write(x)):
            return {"ok": True, "ordner": x.get("name") or "", "hinweis": "Diesen Ordner hast du schon."}
    # Gleicher Pfad im selben Projekt, nur ein anderer Branch: kein weiterer Ordner, sondern den vorhandenen umstellen
    same = next((x for x in [main, *extras(ctx)] if CE.active(x) and CE.same_place(x, e)), None)
    if same is not None and CE.can_write(same) and art == CE.ART_GITLAB:
        return {"ok": False, "ordner": CE.label(same),
                "hinweis": (f"Diesen Ordner hast du schon als „{CE.label(same)}“. Für einen anderen Branch keinen weiteren "
                            f"Ordner anfragen, sondern ihn mit {CE.BRANCH_TOOL} umstellen (ordner=„"
                            f"{same.get('name') or CE.MAIN_NAME}“, branch=…, neu=true für einen neuen Branch).")}
    where = CE.describe(e, cred.get("name") or "")
    decision = await ctx.manager.ask_permission(ctx.run, {
        "tool": CE.FOLDER_TOOL, "label": "Zugriff auf einen weiteren Ordner", "icon": "mdi:folder-key-outline",
        "args": {"ordner": where, "grund": str(a.get("grund") or "")[:500], "recht": want}})
    ctx._decided(decision if decision in ("once", "always", "deny", "skip") else "deny")
    if decision not in ("once", "always"):
        return f"Abgelehnt: Die Person hat den Zugriff auf {where} nicht erlaubt. Ohne diesen Ordner weiterarbeiten."
    right = CE.RIGHT_WRITE if decision == "always" else CE.RIGHT_READ
    lst = ctx.chat.get("env_extra")
    if lst is None:
        lst = ctx.chat["env_extra"] = [dict(x) for x in extras(ctx)]  # Teilaufgabe: die Ordner des Hauptchats mitnehmen
    old = next((x for x in lst if x.get("quelle") == CE.SOURCE_GRANT and CE.same_place(x, e)), None)
    try:
        if old is not None:  # nur lesen freigegeben, jetzt anderer Branch oder mehr Recht: derselbe Eintrag
            item = {k: v for k, v in old.items() if k != CE.BRANCH_GONE}
            item["branch"] = e.get("branch") or ""
            item["recht"] = CE.RIGHT_WRITE if CE.RIGHT_WRITE in (right, old.get("recht")) else CE.RIGHT_READ
            (ctx.chat.get("code_seen_extra") or {}).pop(CE.backend_key(old), None)
            lst[lst.index(old)] = item
        else:
            item = CE.add_extra(main, lst, e, None, CE.SOURCE_GRANT, right)
    except ValueError as err:
        return f"Fehler: {err}"
    P.grant(ctx.chat, cred["id"])  # die Karte war die Freigabe des Zugangs für diesen Ordner
    try:
        ctx.manager.emit(ctx.user_id, {"type": "chat", "chat": ctx.store.chat_summary(ctx.chat)})
    except Exception:  # noqa: BLE001 - nur Anzeige
        pass
    token = _CUR.set(item)
    try:
        index = await _prepare_one(ctx)
    except (CodeError, PermissionError, ValueError):
        index = ""
    finally:
        _CUR.reset(token)
    out = {"ok": True, "ordner": CE.label(item), "recht": "lesen und schreiben" if CE.can_write(item) else "nur lesen",
           "hinweis": f"Bei code_* jetzt ordner=„{item['name']}“ angeben."}
    return out | ({"claude_md": index} if index else {})


# ------------------------------------------------------------------ Lauf-Anfang und -Ende (agent.py)
async def prepare(ctx) -> str:
    """CLAUDE.md des Ordners und der Ordner darüber laden (Systemprompt), auch für die weiteren Ordner. Liefert den
    Abschnitt oder ""."""
    out = await _prepare_one(ctx)
    for x in extras(ctx):
        token = _CUR.set(x)
        try:
            block = await _prepare_one(ctx)
        finally:
            _CUR.reset(token)
        if block:
            out += f"\n\n### Weiterer Ordner „{x.get('name')}“\n" + block
    return out


async def _prepare_one(ctx) -> str:
    e = env(ctx)
    if not CE.active(e):
        return ""
    try:
        be = backend(ctx)
    except (PermissionError, ValueError):
        return ""
    st = _state(ctx)
    found = []
    for p in CE.md_chain(e.get("ordner") or ""):
        st["md_loaded"].add(p)
        try:
            got = await be.get(p)
        except CodeError:
            continue
        if got:
            found.append((p, got[0].decode("utf-8", "ignore")))
    return CE.index_block(found)


async def flush(ctx) -> dict | None:
    """Gesammelte GitLab-Änderungen als **einen** Commit je Projekt schreiben. None = nichts zu tun.

    Mehrere Projekte (weitere Ordner): das Ergebnis des ersten, die übrigen unter ``weitere``."""
    results = []
    for st in list((getattr(ctx, "_code_states", None) or {}).values()):
        token = _CUR.set(st["env"])
        try:
            res = await _flush_one(ctx, st)
        finally:
            _CUR.reset(token)
        if res:
            results.append(res)
    if not results:
        return None
    return results[0] | ({"weitere": results[1:]} if len(results) > 1 else {})


async def _version_after(be, full: str, res) -> str:
    """``last_commit_id`` einer Datei nach dem eigenen Commit: die volle Commit-ID (GitLab setzt sie für jede
    Datei des Commits); fehlt sie in der Antwort, einmal nachfragen. Leer = unbekannt (dann gilt: neu lesen)."""
    cid = (res or {}).get("id") if isinstance(res, dict) else ""
    if cid:
        return str(cid)
    try:
        return (await be.version(full)) or ""
    except CodeError:
        return ""


async def _flush_one(ctx, st: dict) -> dict | None:
    if not st["pending"]:
        return None
    pend = {p: ch for p, ch in st["pending"].items() if not ch.get("intern")}
    if not pend:
        return None
    try:
        be = backend(ctx)
        model = ctx.chat.get("model") or ""
        title = "" if ctx.task is not None else (ctx.chat.get("title") or "")
        msg = CE.commit_message(title, st["zwecke"], model, (ctx.task or {}).get("name") or "")
        s, res = await be.commit(msg, CE.commit_actions(pend))
        copies: list[str] = []
        committed = pend
        if s >= 400 and CE.looks_like_conflict(s, str(res)):
            # jemand hat zwischendurch geändert: betroffene Dateien als Kopie, der Rest normal
            fixed: dict[str, dict] = {}
            for p, ch in pend.items():
                if ch["action"] in ("update", "delete", "move") and ch.get("last_commit_id"):
                    cur = await be.version(p if ch["action"] != "move" else ch["von"])
                    if cur != ch["last_commit_id"]:
                        if ch["action"] == "update":
                            cp = CE.conflict_copy(p, datetime.now())
                            fixed[cp] = {"action": "create", "data": ch["data"]}
                            copies.append(_rel(ctx, cp))
                        continue  # Löschen/Verschieben einer geänderten Datei: weglassen
                fixed[p] = ch
            s, res = await be.commit(msg, CE.commit_actions(fixed)) if fixed else (200, {})
            committed = {p: ch for p, ch in fixed.items() if p in pend}  # Konfliktkopien zählen nicht als „gelesen“
        st["pending"].clear()
        st["zwecke"].clear()
        if s >= 400:
            return {"fehler": _commit_error(s, res)}
        for p, ch in pend.items():
            _seen(ctx).pop(p, None)  # Löschen, Verschieben, Konfliktfälle: vor dem nächsten Überschreiben neu lesen
        for p, ch in committed.items():
            if ch["action"] in ("create", "update"):
                # Selbst geschrieben = bekannt: der Stand nach dem eigenen Commit gilt als gelesen. Ändert später
                # jemand anders die Datei, stimmt er nicht mehr und der Konfliktweg greift wie gewohnt.
                if ver := await _version_after(be, p, res):
                    _seen(ctx)[p] = ver
        return {"ok": True, "id": (res or {}).get("short_id") or "", "url": (res or {}).get("web_url") or "",
                "branch": await be.branch(), "dateien": len(pend), "kopien": copies, "text": msg.split("\n", 1)[0]}
    except (CodeError, PermissionError, ValueError) as e:
        st["pending"].clear()
        return {"fehler": f"Commit nicht möglich: {e}"}


# ------------------------------------------------------------------ Oberfläche (ws.py)
async def browse(session, cred: dict, art: str, projekt: str = "", ordner: str = "", branch: str = "") -> dict:
    """Für das Popup: GitLab-Projekte eines Zugangs bzw. Unterordner eines Ordners (nur Ordner)."""
    class _Ctx:  # minimaler Kontext für die Anbindungen
        pass

    c = _Ctx()
    c.session, c.chat, c.task = session, {}, None
    if art == CE.ART_GITLAB and not projekt:
        sel = GP.selection(cred)
        if sel:  # Auswahl des Zugangs: nur diese Projekte zur Ordnerwahl anbieten
            return {"projekte": [{"pfad": p["path"], "name": p.get("name") or p["path"], "branch": ""} for p in sel]}
        api = CE.gitlab_api(cred)
        token = str((cred.get("fields") or {}).get("token") or "")
        try:
            async with session.get(f"{api}/projects", headers={"Authorization": f"Bearer {token}"}, timeout=TIMEOUT,
                                   allow_redirects=False, params={"membership": "true", "simple": "true",
                                                                  "per_page": 100, "order_by": "last_activity_at"}) as r:
                body = await r.read()
                if r.status >= 400:
                    raise CodeError(GitLab._err(r.status, body))
        except aiohttp.ClientError as e:
            raise CodeError(f"Keine Verbindung zu GitLab ({type(e).__name__})") from e
        return {"projekte": [{"pfad": p.get("path_with_namespace"), "name": p.get("name_with_namespace") or p.get("name"),
                              "branch": p.get("default_branch") or ""} for p in json.loads(body or b"[]")]}
    e = {"art": art, "zugang": cred["id"], "ordner": CE.clean_path(ordner), "projekt": projekt, "branch": branch}
    be = GitLab(c, e, cred) if art == CE.ART_GITLAB else Nextcloud(c, e, cred)
    items = await be.list(e["ordner"], False)
    return {"ordner": e["ordner"], "unterordner": sorted(i["pfad"].rsplit("/", 1)[-1] for i in items if i.get("ordner"))}


async def projects_page(session, cred: dict, page: int = 1, search: str = "") -> dict:
    """Projektauswahl (Plugins → Konnektor-Karte): eine Seite der Projekte, in denen das Token Mitglied ist.
    Gleiche Regeln wie sonst für ausgehende Anfragen an GitLab: Adresse aus dem Zugang (gitlab_api), keine Weiterleitung,
    Zeitlimit, begrenzte Antwortgröße."""
    api = CE.gitlab_api(cred)
    token = str((cred.get("fields") or {}).get("token") or "")
    if not token:
        raise CodeError("Im Zugang fehlt das Token.")
    try:
        async with session.get(f"{api}/projects", headers={"Authorization": f"Bearer {token}"}, timeout=PICK_TIMEOUT,
                               allow_redirects=False, params=GP.query(page, search)) as r:
            body, cut = await read_body(r, GP.MAX_BODY)
            status, headers = r.status, CIMultiDict(r.headers)
    except aiohttp.ClientError as e:
        raise CodeError(f"Keine Verbindung zu GitLab ({type(e).__name__})") from e
    except TimeoutError as e:
        raise CodeError("GitLab antwortet zu langsam (Zeitlimit 20 Sekunden).") from e
    if 300 <= status < 400:
        raise CodeError(f"GitLab leitet weiter (HTTP {status}) – Adresse des Zugangs prüfen.")
    if status >= 400:
        raise CodeError(GP.http_message(status))
    if cut:
        raise CodeError("Die Antwort von GitLab ist zu groß.")
    try:
        return GP.parse_page(body, headers, max(1, int(page or 1)), GP.selection(cred))
    except ValueError as e:
        raise CodeError(str(e)) from e


def _new_name(name: str) -> str:
    """Name eines neuen Ordners bzw. Projekts: ein Pfadteil, ohne Schrägstrich."""
    n = str(name or "").strip()
    if not n or "/" in n or "\\" in n or n in (".", "..") or len(n) > 100:
        raise CodeError("Bitte einen Namen ohne Schrägstrich angeben (höchstens 100 Zeichen).")
    return n


async def mkdir(session, cred: dict, ordner: str, name: str) -> dict:
    """Ordnerwahl → „Neuer Ordner“ (Nextcloud): legt ``ordner/name`` an und gibt den neuen Pfad zurück.

    Bei GitLab gibt es keine leeren Ordner – dort entsteht er beim ersten Schreiben, die Oberfläche wählt ihn nur."""
    full = "/".join(p for p in (CE.clean_path(ordner), _new_name(name)) if p)
    full = CE.clean_path(full)
    e = {"art": CE.ART_NEXTCLOUD, "zugang": cred["id"], "ordner": ""}
    be = _ui(session, cred, e)
    s, _h, _b = await be._req("MKCOL", full)
    if s == 405:
        raise CodeError(f"/{full} gibt es schon.")
    if s >= 400:
        raise CodeError(f"Nextcloud HTTP {s}: Ordner /{full} nicht angelegt")
    return {"ordner": full}


async def new_project(session, cred: dict, name: str) -> dict:
    """Ordnerwahl → „Neues Projekt“ (GitLab): ein privates Projekt im eigenen Namensraum, mit README (damit es einen
    Standard-Branch gibt). Braucht das Recht „api“."""
    if CE.gitlab_write_missing(cred):
        raise CodeError(CE.GITLAB_SCOPE_HINT)
    api, n = CE.gitlab_api(cred), _new_name(name)
    token = str((cred.get("fields") or {}).get("token") or "")
    try:
        async with session.request("POST", f"{api}/projects", headers={"Authorization": f"Bearer {token}"},
                                   timeout=TIMEOUT, allow_redirects=False,
                                   json={"name": n, "visibility": "private", "initialize_with_readme": True}) as r:
            body, _cut = await read_body(r, 200_000)
            status = r.status
    except aiohttp.ClientError as e:
        raise CodeError(f"Keine Verbindung zu GitLab ({type(e).__name__})") from e
    if status == 403:
        raise CodeError(CE.GITLAB_SCOPE_HINT)
    if status == 400 and b"already been taken" in (body or b""):
        raise CodeError("Ein Projekt mit diesem Namen gibt es in deinem GitLab schon.")
    if status >= 400:
        raise CodeError(f"GitLab HTTP {status}: Projekt nicht angelegt")
    p = json.loads(body or b"{}")
    return {"pfad": p.get("path_with_namespace") or "", "name": p.get("name_with_namespace") or p.get("name") or "",
            "branch": p.get("default_branch") or "", "id": p.get("id")}


# ------------------------------------------------------------------ Seitenbereich: Dateien und Editor (Paket 15d)
UI_TEXT_MAX = 2_000_000   # so viel Text öffnet der Editor


class Conflict(CodeError):
    """Die Datei hat sich geändert, seit der Editor sie geöffnet hat."""


def _ui(session, cred: dict, env: dict, max_mb: float = CE.DEFAULT_MAX_FILE_MB):
    class _Ctx:
        pass

    c = _Ctx()
    c.session, c.chat, c.task = session, {}, None
    c.code_env, c.max_mb = env, max_mb
    return GitLab(c, env, cred) if env["art"] == CE.ART_GITLAB else Nextcloud(c, env, cred)


def web_url(cred: dict, env: dict, branch: str, rel: str = "", is_dir: bool = True) -> str:
    """Adresse des Ordners bzw. der Datei in der Weboberfläche (GitLab), sonst leer."""
    if env.get("art") != CE.ART_GITLAB:
        return ""
    base = CE.gitlab_api(cred)[: -len("/api/v4")]
    path = CE.inner_path(env, rel)
    kind = "tree" if is_dir else "blob"
    return f"{base}/{env.get('projekt')}/-/{kind}/{urllib.parse.quote(branch, safe='')}/{urllib.parse.quote(path)}".rstrip("/")


async def ui_list(session, cred: dict, env: dict, rel: str = "") -> dict:
    """Dateibrowser: Einträge eines Unterordners (relativ zum Ordner der Session), Ordner zuerst."""
    be = _ui(session, cred, env)
    full = CE.inner_path(env, rel)
    items = await be.list(full, False)
    branch = await be.branch() if be.art == CE.ART_GITLAB else ""
    entries = sorted(({"pfad": CE.outer_to_rel(env, i["pfad"]), "name": i["pfad"].rsplit("/", 1)[-1],
                       "ordner": bool(i.get("ordner")), "groesse": i.get("groesse")} for i in items),
                     key=lambda x: (not x["ordner"], x["name"].lower()))
    return {"ordner": CE.outer_to_rel(env, full), "branch": branch, "eintraege": entries,
            "web": web_url(cred, env, branch, rel) if branch else ""}


async def ui_read(session, cred: dict, env: dict, rel: str, max_mb: float = CE.DEFAULT_MAX_FILE_MB) -> dict:
    """Editor: eine Datei öffnen. Text bis UI_TEXT_MAX kommt mit Inhalt, sonst nur die Angaben."""
    be = _ui(session, cred, env, max_mb)
    full = CE.inner_path(env, rel)
    got = await be.get(full)
    if got is None:
        raise CodeError(f"/{CE.outer_to_rel(env, full)} gibt es nicht")
    data, ver = got
    out = {"pfad": CE.outer_to_rel(env, full), "groesse": len(data), "version": ver, "text": CE.is_text(data)}
    if out["text"] and len(data) <= UI_TEXT_MAX:
        out["inhalt"] = data.decode("utf-8", "ignore")
    if be.art == CE.ART_GITLAB:
        out["web"] = web_url(cred, env, await be.branch(), rel, is_dir=False)
    return out


async def ui_write(session, cred: dict, env: dict, rel: str, text: str, version: str | None, max_mb: float) -> dict:
    """Editor: die Person speichert selbst. ``version`` = Stand beim Öffnen (None = neue Datei).

    GitLab: ein Commit je Speichern („Bearbeitet in LLMitMir: …“) mit ``last_commit_id``. Nextcloud: PUT mit If-Match.
    Hat sich die Datei geändert, wirft das ``Conflict`` – nichts wird überschrieben."""
    be = _ui(session, cred, env)
    if (blocked := _write_blocked(be)):
        raise CodeError(blocked.removeprefix("Fehler: "))
    full = CE.inner_path(env, rel)
    if not CE.clean_path(rel):
        raise CodeError("Dateipfad fehlt")
    data = text.encode("utf-8")
    if (why := CE.too_big(len(data), max_mb)):
        raise CodeError(why)
    current = await be.version(full)
    if (current is None) != (version is None) or (version is not None and current != version):
        raise Conflict("Die Datei wurde geändert, seit du sie geöffnet hast.")
    if be.art == CE.ART_GITLAB:
        act = {"action": "create" if version is None else "update", "data": data, "last_commit_id": version or ""}
        msg = f"Bearbeitet in LLMitMir: {CE.outer_to_rel(env, full)}"
        s, res = await be.commit(msg, CE.commit_actions({full: act}))
        if s >= 400:
            if CE.looks_like_conflict(s, str(res)):
                raise Conflict("Die Datei wurde geändert, seit du sie geöffnet hast.")
            raise CodeError(_commit_error(s, res))
        return {"ok": True, "version": await be.version(full) or "", "commit": (res or {}).get("short_id") or "",
                "url": (res or {}).get("web_url") or ""}
    s, etag = await be.put(full, data, version)
    if s == 412:
        raise Conflict("Die Datei wurde geändert, seit du sie geöffnet hast.")
    if s >= 400:
        raise CodeError(f"Nextcloud HTTP {s} beim Speichern")
    return {"ok": True, "version": etag}


# ------------------------------------------------------------------ Registrierung
_P = {"type": "string", "description": "Pfad relativ zum gewählten Ordner, z. B. „notizen/idee.md“"}
_Z = {"type": "string", "description": "Kurz, wozu die Änderung dient (geht in den Commit-Text)"}
_O = {"type": "string", "description": "Weiterer Ordner (Kurzname aus dem Systemprompt); leer = Hauptordner"}

register(Tool("code_list", "code", "Listet den Ordner der Code-Umgebung (GitLab oder Nextcloud) bzw. einen Unterordner.",
              obj({"ordner": _O, "pfad": _P, "rekursiv": {"type": "boolean"}}), code_list, label="Ordner ansehen", icon="mdi:folder-outline"))
register(Tool("code_read", "code", "Liest eine Datei aus dem Ordner der Code-Umgebung (Text mit Zeilennummern bei "
              "Zeilenbereich; PDF, Bilder über das Bildmodell). speichern_als legt sie in den Arbeitsbereich.",
              obj({"ordner": _O, "pfad": _P, "von_zeile": {"type": "integer"}, "bis_zeile": {"type": "integer"},
                   "speichern_als": {"type": "string"}, "frage": {"type": "string"}, "bild": {"type": "boolean"}}, ["pfad"]),
              code_read, label="Datei lesen", icon="mdi:file-eye-outline"))
register(Tool("code_write", "code", "Legt eine Datei im Ordner an oder ersetzt sie ganz (vorhandene vorher mit code_read "
              "lesen). Fehlende Unterordner entstehen von selbst. Bei GitLab wird am Ende der Antwort committet.",
              obj({"ordner": _O, "pfad": _P, "inhalt": {"type": "string"}, "aus_arbeitsbereich": {"type": "string"}, "zweck": _Z}, ["pfad"]),
              code_write, write=True, label="Datei schreiben", icon="mdi:file-edit-outline"))
register(Tool("code_edit", "code", "Ersetzt in einer Textdatei des Ordners genau eine Textstelle („alt“ muss genau "
              "einmal vorkommen).",
              obj({"ordner": _O, "pfad": _P, "alt": {"type": "string"}, "neu": {"type": "string"}, "zweck": _Z}, ["pfad", "alt", "neu"]),
              code_edit, write=True, label="Datei ändern", icon="mdi:file-replace-outline"))
register(Tool("code_move", "code", "Verschiebt oder benennt eine Datei im Ordner um.",
              obj({"ordner": _O, "von": _P, "nach": _P, "zweck": _Z}, ["von", "nach"]), code_move, write=True,
              label="Datei verschieben", icon="mdi:file-move-outline"))
register(Tool("code_delete", "code", "Löscht eine Datei im Ordner (GitLab: über die Historie wiederherstellbar).",
              obj({"ordner": _O, "pfad": _P, "zweck": _Z}, ["pfad"]), code_delete, write=True, label="Datei löschen",
              icon="mdi:file-remove-outline"))
register(Tool("code_status", "code", "Zeigt die Ordner (Kurzname@Branch), bei GitLab die noch nicht committeten Änderungen, "
              "und prüft, ob es den Branch jedes Ordners noch gibt (gelöscht nach dem Merge?) bzw. ob er geschützt ist.",
              obj({}), code_status, label="Umgebung", icon="mdi:source-branch"))
register(Tool("code_branch", "code", "Stellt einen GitLab-Ordner mit Schreibrecht auf einen anderen Branch um – mit "
              "neu=true auf einen neuen, abgezweigt von „von“ (sonst vom aktuellen Branch). Der Weg für Änderungen, wenn "
              "der Ordner auf einem geschützten Branch steht oder sein Branch gelöscht ist; statt einen weiteren Ordner "
              "anzufragen. Geschützte Branches sind als Ziel gesperrt. Der Kurzname des Ordners bleibt.",
              obj({"ordner": _O, "branch": {"type": "string", "description": "Ziel-Branch, z. B. feature/searxng"},
                   "neu": {"type": "boolean", "description": "Branch anlegen, falls es ihn nicht gibt"},
                   "von": {"type": "string", "description": "nur mit neu: Basis-Branch; leer = aktueller Branch"},
                   "zweck": {"type": "string", "description": "Kurz, wozu der Branch-Wechsel dient (sieht die Person in "
                                                              "der Freigabe; geht in keinen Commit-Text)"}}, ["branch"]),
              code_branch, write=True, label="Branch umstellen", icon="mdi:source-branch-sync"))
register(Tool("code_ordner_zurueckgeben", "code", "Gibt einen weiteren Ordner, den du selbst mit code_ordner_anfragen "
              "bekommen hast, wieder ab (z. B. nach dem Merge, wenn sein Branch gelöscht ist). Danach ist er nicht mehr "
              "in der Session; Ordner der Person und der Hauptordner bleiben.",
              obj({"ordner": {"type": "string", "description": "Kurzname des weiteren Ordners"}}, ["ordner"]),
              code_ordner_zurueckgeben, label="Ordner zurückgeben", icon="mdi:folder-remove-outline"))

register(Tool("code_ordner_anfragen", "code", "Bittet die Person um Zugriff auf einen Ordner außerhalb dieser Session "
              "(anderer Pfad, anderes GitLab-Projekt oder anderer Zugang) – nicht für einen anderen Branch eines "
              "vorhandenen Ordners, dafür code_branch. Nur nutzen, wenn die Aufgabe es wirklich braucht; "
              "Grund kurz nennen. Die Person entscheidet: lesen, lesen und schreiben oder ablehnen.",
              obj({"mit_zugang": {"type": "string", "description": "Name des Zugangs; leer = Zugang des Hauptordners"},
                   "projekt": {"type": "string", "description": "nur GitLab: gruppe/repo"},
                   "pfad": {"type": "string", "description": "Ordner ab der Wurzel des Repos bzw. der Nextcloud"},
                   "branch": {"type": "string", "description": "nur GitLab, leer = Standard-Branch"},
                   "recht": {"type": "string", "enum": ["lesen", "schreiben"]},
                   "grund": {"type": "string", "description": "Wozu der Zugriff nötig ist (sieht die Person)"}}, ["grund"]),
              code_ordner_anfragen, label="Weiteren Ordner anfragen", icon="mdi:folder-key-outline"))

"""Per-user storage for LLMitMir.

Layout below <config>/.storage/llmitmir/:
  <user_id>/meta.json          settings, projects, skills, credentials, tasks, chat index, usage
  <user_id>/chats/<id>.json     one file per chat / cowork / task run (messages)
  <user_id>/files/<scope>/...   attachments, project files, cowork workspaces
  <user_id>/tiles/<id>.json     the last data of a dashboard tile (dashboards.py), with its time series
Global admin config lives in the regular HA store (llmitmir.config).
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import secrets
import shutil
import time
from datetime import date, timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util.file import write_utf8_file_atomic

from . import automode as AM
from . import datalock as DL
from . import usagemodels as UM
from . import subchats as SC
from . import policy as P
from . import codeenv as CE
from . import connectors as CN
from . import sections as SEC
from .const import (BILLING_STORE_KEY, CONFIG_STORE_KEY, CTXSTATS_STORE_KEY, EWS_STORE_KEY, KEY_SHARED, MELDUNGEN_STORE_KEY,
                    STORAGE_VERSION, TASK_KEY_SAME, TILE_PARALLEL, TILE_RUN_BUDGET)

SAFE_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def new_id(prefix: str = "") -> str:
    return prefix + secrets.token_hex(6)


def now() -> float:
    return round(time.time(), 3)


def _check_id(value: str) -> str:
    if not isinstance(value, str) or not SAFE_ID.match(value):
        raise ValueError("invalid id")
    return value


def safe_name(name: str) -> str:
    """File name without path tricks."""
    name = os.path.basename(str(name or "").replace("\\", "/")).strip()
    name = re.sub(r"[\x00-\x1f<>:\"|?*]", "_", name)
    if not name or name in (".", ".."):
        name = "datei"
    return name[:180]


def rel_name(name: str) -> str:
    """Name einer Datei, wie er in ihrem Ordner liegt (auch in Unterordnern)."""
    return "/".join(safe_name(p) for p in str(name).replace("\\", "/").split("/") if p not in ("", ".", ".."))


def _write_unique(directory: str, name: str, data: bytes) -> str:
    """Schreibt die Datei unter einem freien Namen: „bild.png“, „bild (2).png“, „bild (3).png“ …
    Anlegen mit O_EXCL, damit zwei gleichzeitige Uploads nicht denselben Namen bekommen."""
    stem, ext = os.path.splitext(name)
    for n in range(1, 1000):
        candidate = name if n == 1 else f"{stem} ({n}){ext}"
        path = os.path.join(directory, candidate)
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666)
        except FileExistsError:
            continue
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        return path
    raise ValueError("zu viele Dateien mit demselben Namen")


DEFAULT_CONFIG: dict[str, Any] = {
    "provider": {"preset": "saia", "name": "SAIA (GWDG / KISSKI)", "base_url": "https://chat-ai.academiccloud.de/v1",
                 "transcription_model": "whisper-large-v3"},
    "key_mode": KEY_SHARED,
    "shared_key": "",
    "user_keys": {},          # user_id -> key (admin-entered)
    "task_key_mode": TASK_KEY_SAME,
    "shared_task_key": "",    # central key for scheduled tasks
    "task_usage": {},         # key fingerprint -> day -> usage of all scheduled tasks on that key
    "allowed_users": [],      # user ids allowed to use the panel (admins always may configure)
    "quota_default": {"requests_day": 0, "tokens_day": 0},   # 0 = unlimited
    "quota_users": {},        # user_id -> {"requests_day", "tokens_day"}
    "models": {"enabled": [], "defaults": {}, "context": {}, "known": [], "auto_enable_new": True},
    # Websuche (websearch.py): Dienst, Recherchestufen (Standard und Höchststufe), Rückfall auf DuckDuckGo, Engine-Listen
    # je Stufe (leer = Vorgabe im Code)
    "search": {"provider": "duckduckgo", "searxng_url": "", "depth_default": "normal", "depth_max": "gruendlich",
               "ddg_fallback": True, "engines": {}},
    # Suchindex der globalen Suche im Arbeitsspeicher (search.py): höchstens so viele Chats, alle Personen zusammen
    "search_index": {"limit": 5000},
    # Eigene Hintergrundbilder (backgrounds.py): höchstens so viele je Person, 0 = ausgeschaltet
    "backgrounds": {"limit": 20},
    # Eigene Stimme des Roboters (speech.py, Microsoft-Edge-Vorlesedienst): ausgeschaltet nimmt das Panel die
    # Sprachausgabe von Home Assistant oder des Browsers – dann geht kein Antworttext an Microsoft
    "speech": {"enabled": True},
    "werkbank": {"url": "", "token": ""},
    "views": {"default": "choice", "users": {}},   # simple (Laien) or expert view, see views.py
    "notify_devices": {"overrides": {}},   # device key -> user id, where an admin corrected the link, see notifydevices.py
    # AI providers in the admin's order (providers.py): the main provider above plus usage-billed external ones
    "providers": [],
    "model_access": {},       # model key -> [user ids]; external models: nobody unless listed, main models: everybody
    "billing": {"usd_eur": 0.86, "prices": {}, "limits": {}, "limit_default": 0, "fallback_model": ""},
    # Dashboards: Modell-Läufe je Person und Tag (0 = ohne Grenze) und gleichzeitige Läufe der Kachel-Spur
    "dashboards": {"tile_budget": TILE_RUN_BUDGET, "tile_parallel": TILE_PARALLEL},
    # Zugriffsprotokoll (audit.py): Aufbewahrung in Tagen
    "audit": {"retention_days": 180},
    # Zugänge (policy.py): zentrale Systemzugänge nur, wenn der Admin sie erlaubt (Vorgabe: aus)
    "credentials_policy": {"allow_central": False},
    # zentrale Skills und Skill-Richtlinien je Installation (skillcheck.py)
    "central_skills": [],
    "skill_policies": [],
    # Nutzerverwaltung mit AD/LDAP (idm.py) – Vorgabe aus
    "idm": {"enabled": False, "managed": {}},
    # Rollen & Teams (org.py) und Pflichtaufgaben je Rolle (roletasks.py) – Vorgabe aus (ADR-0013)
    "org": {},
    "role_tasks": [],
    # Meldestelle für Admins (meldestelle.py): Absender, Empfänger, Uhrzeit; leer = nichts geht nach außen
    "meldestelle": {},
}


class ConfigStore:
    """Admin configuration (global)."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._store = Store(hass, STORAGE_VERSION, CONFIG_STORE_KEY, private=True)
        self.data: dict[str, Any] = {}

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        merged = json.loads(json.dumps(DEFAULT_CONFIG))
        for k, v in data.items():
            if isinstance(v, dict) and isinstance(merged.get(k), dict):
                merged[k].update(v)
            else:
                merged[k] = v
        self.data = merged

    async def async_save(self) -> None:
        await self._store.async_save(self.data)

    def schedule_save(self, delay: float = 10.0) -> None:
        self._store.async_delay_save(lambda: self.data, delay)


class EwsStore:
    """Was LLMitMir über die EWS-Server gelernt hat – je Zugang die passende Feld-Schreibweise.

    Exchange-Server unterscheiden sich darin, ob sie Nachrichtenfelder unter ``item:`` oder ``message:``
    erwarten. Die Aushandlung (ews.negotiate_mail_fields) dauert ein paar Anfragen; das Ergebnis wird hier
    festgehalten, damit sie nur einmal nötig ist. Der Schlüssel ist die EWS-Adresse plus Benutzername, nicht die
    Zugangs-ID – so gilt das Gelernte auch, wenn der Zugang neu angelegt wird.
    """

    def __init__(self, hass: HomeAssistant) -> None:
        self._store = Store(hass, STORAGE_VERSION, EWS_STORE_KEY, private=True)
        self.data: dict[str, Any] = {"fields": {}}

    async def async_load(self) -> None:
        from . import ewstakt

        data = await self._store.async_load() or {}
        self.data = {"fields": dict(data.get("fields") or {})}
        # Takt je Konto (ADR-0019): gelerntes Budget und „gesperrt bis“, nur Zahlen und Zeiten
        ewstakt.load_all(data.get("takt"))
        ewstakt.set_on_change(self.schedule_save)

    def _snapshot(self) -> dict[str, Any]:
        from . import ewstakt

        return {**self.data, "takt": ewstakt.dump_all()}

    async def async_save(self) -> None:
        await self._store.async_save(self._snapshot())

    def schedule_save(self, delay: float = 10.0) -> None:
        self._store.async_delay_save(self._snapshot, delay)

    def fields(self, key: str) -> dict[str, str]:
        """Die gemerkte Feldbelegung eines Servers (leer, wenn noch nichts ausgehandelt wurde)."""
        return dict((self.data.get("fields") or {}).get(key) or {})

    def remember(self, key: str, fields: dict[str, str]) -> None:
        self.data.setdefault("fields", {})[key] = dict(fields)


class BillingStore:
    """Permanent cost ledger of usage-billed models (pricing.book): user -> day -> model -> tokens and euros."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._store = Store(hass, STORAGE_VERSION, BILLING_STORE_KEY, private=True)
        self.data: dict[str, Any] = {"ledger": {}}

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        data.setdefault("ledger", {})
        self.data = data

    async def async_save(self) -> None:
        await self._store.async_save(self.data)

    def schedule_save(self, delay: float = 5.0) -> None:
        self._store.async_delay_save(lambda: self.data, delay)

    @property
    def ledger(self) -> dict:
        return self.data["ledger"]


class CtxStatsStore:
    """Monitoring der Kontextauslastung (ctxstats.py): Tageszähler je Modell und Art des Laufs, keine Personen."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._store = Store(hass, STORAGE_VERSION, CTXSTATS_STORE_KEY, private=True)
        self.data: dict[str, Any] = {"days": {}}

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        data.setdefault("days", {})
        self.data = data

    async def async_save(self) -> None:
        await self._store.async_save(self.data)

    def schedule_save(self, delay: float = 30.0) -> None:
        self._store.async_delay_save(lambda: self.data, delay)


class MeldungenStore:
    """Meldestelle (meldestelle.py): Meldungen und was davon schon verschickt ist. Wird immer sofort geschrieben."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._store = Store(hass, STORAGE_VERSION, MELDUNGEN_STORE_KEY, private=True)

    async def async_load(self) -> dict | None:
        return await self._store.async_load()

    async def async_save(self, stand: dict) -> None:
        await self._store.async_save(stand)


class UserStore:
    """All data of one HA user."""

    def __init__(self, hass: HomeAssistant, user_id: str) -> None:
        self.hass = hass
        self.user_id = _check_id(user_id)
        self.base = hass.config.path(".storage", "llmitmir", self.user_id)
        self.meta: dict[str, Any] = {}
        self.lock = asyncio.Lock()
        self._chat_cache: dict[str, dict] = {}
        self._tile_cache: dict[str, dict] = {}
        # Stand je Chat für die Oberfläche (chat_rev): zählt jedes Speichern; der Präfix ändert sich mit jedem Start
        self._revs: dict[str, int] = {}
        self._boot = new_id()
        self._save_handle: asyncio.TimerHandle | None = None
        # Schreibvorgänge dieser Person nacheinander: Der Stand wird erst unter der Sperre erfasst, so kann ein älterer
        # Stand nie nach einem neueren auf der Platte landen (zwei Executor-Jobs liefen sonst gleichzeitig).
        self._write_lock = asyncio.Lock()

    # ---------------------------------------------------------------- meta
    async def async_load(self) -> None:
        def _load() -> dict:
            p = os.path.join(self.base, "meta.json")
            if os.path.exists(p):
                with open(p, encoding="utf-8") as fh:
                    return json.load(fh)
            return {}

        meta = await self.hass.async_add_executor_job(_load)
        meta.setdefault("settings", {})
        for key in ("projects", "skills", "credentials", "tasks", "chats", "usage", "import_tokens", "dashboards", "tiles", "sections", "backgrounds"):
            meta.setdefault(key, {})
        meta.setdefault("memory", "")
        # Benachrichtigungen auf der Startseite (inbox.py) – eine Liste, kein Verzeichnis
        if not isinstance(meta.get("inbox"), list):
            meta["inbox"] = []
        # 1.3.0: Zugänge brauchen eine Freigabe je Agent – bestehende Aufgaben behalten die Zugänge, die es gibt
        migrated = P.migrate_tasks(meta)
        # Code ersetzt Cowork (ADR-0016): die Übersicht sofort, jeder Chat beim nächsten Laden (async_get_chat)
        migrated += CE.migrate_meta(meta)
        # Projekte und Sektionen gehören genau einem Modus, Chat oder Code (sections.migrate_modes)
        migrated += SEC.migrate_modes(meta)
        # Skills und Verbindungen sind frei zugeordnet (ADR-0021): connection_id/connector_id am Skill entfallen
        migrated += CN.migrate_skills(meta)
        self.meta = meta
        if migrated:
            self.schedule_save(5)

    def _write(self, rel: str, data: Any) -> None:
        """Schreiben (im Thread). ``data`` ist schon fertiger JSON-Text (``_snapshot``) oder ein Objekt."""
        path = os.path.join(self.base, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        text = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)
        write_utf8_file_atomic(path, text, private=True)

    @staticmethod
    def _snapshot(data: Any) -> str:
        """Stand zum Schreiben festhalten – einmal als Text im Event-Loop (der Chat kann sich danach weiter ändern).

        Vorher: ``json.loads(json.dumps(…))`` als Kopie im Loop und im Thread noch einmal ``json.dumps`` – bei großen
        Chats (Werkzeugergebnisse, Bilder) doppelte Arbeit, die Home Assistant kurz anhielt."""
        return json.dumps(data, ensure_ascii=False)

    async def async_save_meta(self) -> None:
        if self._save_handle:  # eine verzögerte Speicherung ist hiermit erledigt
            self._save_handle.cancel()
            self._save_handle = None
        async with self._write_lock:
            data = self._snapshot(self.meta)
            await self.hass.async_add_executor_job(self._write, "meta.json", data)

    def schedule_save(self, delay: float = 2.0) -> None:
        if self._save_handle:
            self._save_handle.cancel()
        self._save_handle = self.hass.loop.call_later(
            delay, lambda: self.hass.async_create_task(self.async_save_meta()))

    async def async_flush(self) -> None:
        """Eine noch verzögerte Speicherung sofort ausführen (Entladen, Herunterfahren) – danach liegt kein Timer mehr."""
        if self._save_handle:
            await self.async_save_meta()

    # ---------------------------------------------------------------- chats
    async def async_get_chat(self, chat_id: str) -> dict | None:
        _check_id(chat_id)
        if chat_id in self._chat_cache:
            return self._chat_cache[chat_id]
        if chat_id not in self.meta["chats"]:
            return None

        def _load() -> dict | None:
            p = os.path.join(self.base, "chats", f"{chat_id}.json")
            if not os.path.exists(p):
                return None
            with open(p, encoding="utf-8") as fh:
                return json.load(fh)

        chat = await self.hass.async_add_executor_job(_load)
        if chat is not None:
            CE.migrate_kind(chat)  # früheres Cowork: wird beim nächsten Speichern als Code geschrieben
            self._chat_cache[chat_id] = chat
            if len(self._chat_cache) > 30:
                self._chat_cache.pop(next(iter(self._chat_cache)))
        return chat

    async def async_read_chats(self, chat_ids, transform=None) -> list:
        """Mehrere Chats in einem Rutsch von der Platte lesen – für die Suche, ohne den Zwischenspeicher zu berühren.

        Über ``async_get_chat`` würden 400 Chats den Zwischenspeicher (30 Chats) jedes Mal komplett durchwerfen.
        ``transform(chat)`` läuft mit im Thread (z. B. Text für den Suchindex falten), fehlende Dateien fallen weg.
        """
        ids = [c for c in chat_ids if c in self.meta["chats"]]
        for cid in ids:
            _check_id(cid)
        folder = os.path.join(self.base, "chats")

        def _load_all() -> list:
            out = []
            for cid in ids:
                try:
                    with open(os.path.join(folder, f"{cid}.json"), encoding="utf-8") as fh:
                        chat = json.load(fh)
                except (OSError, ValueError):
                    continue
                CE.migrate_kind(chat)
                out.append(transform(chat) if transform else chat)
            return out

        return await self.hass.async_add_executor_job(_load_all)

    def chat_rev(self, chat_id: str) -> str:
        """Kennung des gespeicherten Stands eines Chats (nur im Arbeitsspeicher). Gleiche Kennung = die Oberfläche hat
        den Chat schon so; ``chat/get`` schickt ihn dann nicht noch einmal ganz."""
        return f"{self._boot}:{self._revs.get(chat_id, 0)}"

    def cached_chat(self, chat_id: str | None) -> dict | None:
        """Ein Chat, der gerade im Speicher ist (z. B. der laufende Hauptchat einer Teilaufgabe) – ohne Laden."""
        return self._chat_cache.get(chat_id or "")

    def chat_summary(self, chat: dict) -> dict:
        return {k: chat.get(k) for k in ("id", "kind", "title", "project_id", "task_id", "model", "model_auto", "created",
                                        "updated", "pinned", "status", "usage", "tools", "last_seen", "voice",
                                        "no_thinking", "effort", "tile_id", "connector_setup", "task_setup", "color", "section_id", "bg",
                                        "env", "env_extra", "skills_loaded",
                                        # Titel vom Modell oder selbst benannt? (chattitle.similar_titles liest den Index)
                                        "title_auto", "title_gen")} | SC.summary_fields(chat) | {
            "messages": len(chat.get("messages") or []), "queued": len(chat.get("queued") or []),
            "automode": AM.summary(chat),  # Auto-Modus des Chats (automode.py)
            # interne Daten im Verlauf: externe Modelle gesperrt (datalock.py)
            DL.KEY: DL.summary(chat)} | DL.klasse_summary(chat)  # höchste berührte Datenklasse (modellgate.py)

    async def async_save_chat(self, chat: dict, keep_updated: bool = False) -> str:
        """Speichern; zurück kommt die Kennung genau dieses Stands (``chat_rev``), auch wenn während des Schreibens
        schon das nächste Speichern kommt."""
        if not keep_updated or not chat.get("updated"):
            chat["updated"] = now()
        self._chat_cache[chat["id"]] = chat
        self._revs[chat["id"]] = self._revs.get(chat["id"], 0) + 1
        rev = self.chat_rev(chat["id"])
        self.meta["chats"][chat["id"]] = self.chat_summary(chat)
        async with self._write_lock:
            data = self._snapshot(chat)
            await self.hass.async_add_executor_job(self._write, f"chats/{chat['id']}.json", data)
        self.schedule_save(0.5)
        return rev

    async def async_delete_chat(self, chat_id: str) -> None:
        _check_id(chat_id)
        self._chat_cache.pop(chat_id, None)
        self._revs.pop(chat_id, None)
        self.meta["chats"].pop(chat_id, None)

        def _rm() -> None:
            p = os.path.join(self.base, "chats", f"{chat_id}.json")
            if os.path.exists(p):
                os.remove(p)
            shutil.rmtree(os.path.join(self.base, "files", "chat", chat_id), ignore_errors=True)

        await self.hass.async_add_executor_job(_rm)
        await self.async_save_meta()

    # ---------------------------------------------------------------- tile data (dashboards)
    async def async_get_tile_data(self, tile_id: str) -> dict | None:
        """The last record of a tile (status, headline, data, time series) – None before the first write."""
        _check_id(tile_id)
        if tile_id in self._tile_cache:
            return self._tile_cache[tile_id]

        def _load() -> dict | None:
            p = os.path.join(self.base, "tiles", f"{tile_id}.json")
            if not os.path.exists(p):
                return None
            try:
                with open(p, encoding="utf-8") as fh:
                    return json.load(fh)
            except (OSError, ValueError):
                return None

        rec = await self.hass.async_add_executor_job(_load)
        if rec is not None:
            self._tile_cache[tile_id] = rec
            if len(self._tile_cache) > 200:
                self._tile_cache.pop(next(iter(self._tile_cache)))
        return rec

    async def async_save_tile_data(self, tile_id: str, record: dict) -> None:
        _check_id(tile_id)
        self._tile_cache[tile_id] = record
        data = json.loads(json.dumps(record, default=str))
        await self.hass.async_add_executor_job(self._write, f"tiles/{tile_id}.json", data)

    async def async_delete_tile_data(self, tile_id: str) -> None:
        _check_id(tile_id)
        self._tile_cache.pop(tile_id, None)

        def _rm() -> None:
            p = os.path.join(self.base, "tiles", f"{tile_id}.json")
            if os.path.exists(p):
                os.remove(p)

        await self.hass.async_add_executor_job(_rm)

    # ---------------------------------------------------------------- files
    def file_dir(self, scope: str, owner: str) -> str:
        if scope not in ("chat", "project", "skill", "import", "background"):
            raise ValueError("invalid scope")
        return os.path.join(self.base, "files", scope, _check_id(owner))

    def file_path(self, scope: str, owner: str, name: str) -> str:
        d = self.file_dir(scope, owner)
        path = os.path.normpath(os.path.join(d, rel_name(name)))
        if not path.startswith(d + os.sep):
            raise ValueError("invalid path")
        return path

    async def async_list_files(self, scope: str, owner: str) -> list[dict]:
        d = self.file_dir(scope, owner)

        def _ls() -> list[dict]:
            out = []
            if not os.path.isdir(d):
                return out
            for root, _dirs, files in os.walk(d):
                for f in files:
                    full = os.path.join(root, f)
                    out.append({"name": os.path.relpath(full, d).replace(os.sep, "/"), "size": os.path.getsize(full),
                                "modified": round(os.path.getmtime(full))})
            return sorted(out, key=lambda x: x["name"])

        return await self.hass.async_add_executor_job(_ls)

    async def async_write_file(self, scope: str, owner: str, name: str, data: bytes, unique: bool = False) -> dict:
        """Datei ablegen. ``unique``: nie eine vorhandene Datei überschreiben, sondern „bild (2).png“ anlegen –
        so bleiben zwei Screenshots mit demselben Namen beide erhalten (Uploads, Mail-Anhänge)."""
        path = self.file_path(scope, owner, name)
        d = self.file_dir(scope, owner)

        def _w() -> str:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            if not unique:
                with open(path, "wb") as fh:
                    fh.write(data)
                return path
            return _write_unique(os.path.dirname(path), os.path.basename(path), data)

        written = await self.hass.async_add_executor_job(_w)
        return {"name": os.path.relpath(written, d).replace(os.sep, "/"), "size": len(data)}

    async def async_read_file(self, scope: str, owner: str, name: str) -> bytes:
        path = self.file_path(scope, owner, name)

        def _r() -> bytes:
            with open(path, "rb") as fh:
                return fh.read()

        return await self.hass.async_add_executor_job(_r)

    async def async_iter_file(self, scope: str, owner: str, name: str, chunk: int = 1024 * 1024):
        """Datei in Stücken lesen (große Dateien nicht ganz in den Arbeitsspeicher, z. B. für die Werkbank)."""
        path = self.file_path(scope, owner, name)
        fh = await self.hass.async_add_executor_job(lambda: open(path, "rb"))
        try:
            while True:
                part = await self.hass.async_add_executor_job(fh.read, chunk)
                if not part:
                    break
                yield part
        finally:
            await self.hass.async_add_executor_job(fh.close)

    async def async_delete_file(self, scope: str, owner: str, name: str) -> None:
        path = self.file_path(scope, owner, name)
        await self.hass.async_add_executor_job(lambda: os.path.exists(path) and os.remove(path))

    async def async_delete_scope(self, scope: str, owner: str) -> None:
        d = self.file_dir(scope, owner)
        await self.hass.async_add_executor_job(lambda: shutil.rmtree(d, ignore_errors=True))

    # ---------------------------------------------------------------- usage
    def add_usage(self, prompt: int, completion: int, requests: int = 1, task: bool = False,
                  separate: bool = False, external: bool = False, model: str = "") -> dict:
        """Count usage. ``task``: scheduled task run; ``separate``: on a task key other than the normal key;
        ``external``: a usage-billed external model (limited in euros, not by the daily quota); ``model``: counted per model too
        (page "Nutzung", usagemodels.py)."""
        day = date.today().isoformat()
        u = self.meta["usage"].setdefault(day, {"requests": 0, "prompt": 0, "completion": 0})
        prompt, completion = int(prompt or 0), int(completion or 0)
        u["requests"] += requests
        u["prompt"] += prompt
        u["completion"] += completion
        if task:
            u["task_requests"] = u.get("task_requests", 0) + requests
            u["task_prompt"] = u.get("task_prompt", 0) + prompt
            u["task_completion"] = u.get("task_completion", 0) + completion
        if separate or external:
            u["sep_requests"] = u.get("sep_requests", 0) + requests
            u["sep_tokens"] = u.get("sep_tokens", 0) + prompt + completion
        if model:
            UM.add(u, model, prompt, completion, requests, task=task)
        if external:
            u["ext_requests"] = u.get("ext_requests", 0) + requests
            u["ext_tokens"] = u.get("ext_tokens", 0) + prompt + completion
        cutoff = (date.today() - timedelta(days=120)).isoformat()
        for d in [d for d in self.meta["usage"] if d < cutoff]:
            self.meta["usage"].pop(d, None)
        self.schedule_save()
        return u

    def usage_today(self) -> dict:
        return self.meta["usage"].get(date.today().isoformat(), {"requests": 0, "prompt": 0, "completion": 0})

    def usage_period(self, start: date) -> dict:
        """Sum of all days from ``start`` (inclusive) to today – for "diese Woche" and "dieser Monat"."""
        out = {"requests": 0, "prompt": 0, "completion": 0}
        first = start.isoformat()
        for day, u in self.meta["usage"].items():
            if day >= first:
                for k in out:
                    out[k] += int(u.get(k) or 0)
        return out


def mask_credential(cred: dict, secret_fields: set[str]) -> dict:
    """Credential for the UI list: secret values replaced by a marker."""
    from . import credentials as C  # local import: credentials does not import storage

    out = {k: v for k, v in cred.items() if k != "fields"}
    out["fields"] = {k: ("•••" if k in secret_fields and v else v) for k, v in (cred.get("fields") or {}).items()}
    out["expiry"] = C.expiry(cred)  # Ablaufdatum für die Warnung in der Liste
    out["auto_hosts"] = C.auto_hosts(cred)  # Server aus den Adressfeldern – gelten immer, zusätzlich zu „hosts“
    return out

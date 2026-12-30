"""Websocket API for the LLMitMir panel. Every command is scoped to the calling HA user."""
from __future__ import annotations

import asyncio
import base64
import binascii
import functools
import logging
import secrets
import time
from typing import Any

import aiohttp
import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback

from . import voice as VO
from . import audit as AU
from . import policy as P
from . import dateifrage as FR
from . import datalock as DL
from . import skillcheck as SK
from . import configrev as CR
from . import connectors as CN
from . import datenklasse as DK
from . import klassenantrag as KA
from . import mcp as MCP
from . import auditexport as AX
from . import idm as IDM
from . import dashboards as DB
from . import colors as CO
from . import sections as SEC
from . import backgrounds as BG
from . import codeenv as CE
from . import gitlabprojects as GP
from . import search as SE
from . import credcheck as CK
from . import credentials as C
from . import ctxlimit as CL
from . import ctxstats as CS
from . import sttstats as STT
from . import inbox as IB
from . import manage as M
from . import models as MS
from . import modellfreigabe as MF
from . import modelgroups as MG
from . import effort as EF
from . import notifydevices as ND
from . import pricing as PR
from . import retention as RT
from . import subchats as SC
from . import usagemodels as UM
from . import automode as AM
from . import providers as PV
from . import sharing as SH
from . import org as ORG
from . import roletasks as RTK
from . import taskedit as TE
from . import speech as SP
from . import views as V
from . import websearch as WSR
from . import i18n as I18N
from . import messages as MSG
from . import styleprofile as SPR
from . import skillsauto as SA
from .const import (DOMAIN, KEY_MODES, KEY_SHARED, KIND_CHAT, KIND_CODE, KIND_COWORK, KIND_TASK_RUN, KNOWN_CONTEXT, ORIGIN_DASHBOARD,
                    PRESETS, TASK_KEY_CHOICES, TASK_KEY_MODES, TASK_KEY_OWN, TILE_RUN_BUDGET, VERSION)
from .scheduler import describe, next_run, schedule_to_cron
from .storage import mask_credential, new_id, now
from .claude_client import available as claude_available
from .tools import GROUPS, REGISTRY

MASK = "•••"


def _mgr(hass: HomeAssistant):
    return hass.data[DOMAIN]["manager"]


_LOGGER = logging.getLogger(__name__)

# Langsame Befehle landen mit Dauer im Debug-Log (logger: custom_components.llmitmir.ws) – leichtes Nachverfolgen,
# wo die Oberfläche wartet, ohne zusätzliche Messwerkzeuge.
SLOW_COMMAND = 0.5


def command(schema: dict, admin: bool = False):
    """Register helper: access check, user store, error handling."""

    def deco(func):
        @websocket_api.websocket_command(schema)
        @websocket_api.async_response
        @functools.wraps(func)
        async def handler(hass, connection, msg):
            m = hass.data.get(DOMAIN, {}).get("manager")
            if m is None:  # Eintrag entladen (Neuladen, Fehler beim Einrichten): klare Meldung statt KeyError
                connection.send_error(msg["id"], "not_loaded", "LLMitMir ist gerade nicht geladen")
                return
            user = connection.user
            if admin and not user.is_admin:
                connection.send_error(msg["id"], "unauthorized", "Nur für Admins")
                return
            if not admin and not m.allowed(user):
                connection.send_error(msg["id"], "unauthorized", "Kein Zugriff auf LLMitMir")
                return
            st = await m.user_store(user.id)
            started = time.monotonic()
            try:
                res = await func(hass, connection, msg, m, user, st)
            except CR.Conflict as e:  # Auto-Save: jemand hat inzwischen gespeichert (configrev.py)
                connection.send_error(msg["id"], "conflict", str(e))
                return
            except CR.NeedsConfirm as e:  # heikle Änderung: die Oberfläche fragt nach und schickt confirmed mit
                connection.send_error(msg["id"], "confirm", str(e))
                return
            except (ValueError, KeyError, PermissionError) as e:
                connection.send_error(msg["id"], "invalid", str(e))
                return
            finally:
                took = time.monotonic() - started
                if took > SLOW_COMMAND:
                    _LOGGER.debug("Langsamer Befehl %s: %.2f s", msg.get("type"), took)
            if res is not _NO_RESULT:
                connection.send_result(msg["id"], res)

        HANDLERS.append(handler)
        return handler

    return deco


_NO_RESULT = object()
HANDLERS: list = []


def _t(s: str) -> dict:
    return {vol.Required("type"): f"{DOMAIN}/{s}"}


async def _autosave_guard(hass, user, old: dict | None, msg: dict, what: str, sensitive: list[str]) -> None:
    """Auto-Save eines Objekts (Projekt, Aufgabe, Skill, Zugang, Einstellungen): Version prüfen (``base`` = die Version,
    die die Oberfläche kennt), dann heikle Änderungen nur mit ``confirmed`` (configrev.py)."""
    if CR.obj_stale(old, msg.get("base")):
        by = (old or {}).get("changed_by") or ""
        if by == user.id:
            raise CR.Conflict(what, me=True)
        u = await hass.auth.async_get_user(by) if by else None
        raise CR.Conflict(what, u.name if u else "")
    if sensitive and not msg.get("confirmed"):
        raise CR.NeedsConfirm(sensitive)


def _models_for_users(m, user_id: str) -> list[dict]:
    return m.models_for_user(user_id)


async def _run_chats(owner_st, task: dict) -> list[dict]:
    """The last runs of a task as short chat records – for people the task is shared with (their own chat list does
    not hold the owner's runs). Runs are stored newest first."""
    out = []
    for cid in (task.get("runs") or [])[:10]:
        c = await owner_st.async_get_chat(cid)
        if c:
            out.append({"id": c["id"], "title": c.get("title"), "status": c.get("status"),
                        "updated": c.get("updated"), "usage": c.get("usage") or {}})
    return out


def _task_view(m, user_id: str, t: dict, owner_id: str | None = None, names: dict | None = None,
               run_chats: list[dict] | None = None) -> dict:
    out = {k: v for k, v in t.items() if not k.startswith("_")}
    out["schedule_text"] = describe(t.get("schedule") or {})
    out["werkbank_missing"] = "werkbank" in (t.get("requires") or []) and m.werkbank is None
    owner_id = owner_id or user_id
    rights = m.task_rights(owner_id, t, user_id)
    out["owner_id"] = owner_id
    out["owner_name"] = (names or {}).get(owner_id) or ""
    out["shared"] = owner_id != user_id
    out["can_edit"] = rights["edit"]
    out["can_notify"] = rights["notify"]
    out["share"] = {"users": [{"user_id": uid, "name": (names or {}).get(uid) or uid, "edit": bool(e.get("edit")),
                               "notify": bool(e.get("notify"))}
                              for uid, e in ((t.get("share") or {}).get("users") or {}).items()]}
    out["share_text"] = SH.summary(t.get("share"), names)
    if t.get("central_skill_id"):
        # nach einem Vorschlag des Admins eingerichtet: Name des zentralen Skills (leer, wenn es ihn nicht mehr gibt)
        out["central_skill_name"] = (SK.central_by_id(m.config.data, t["central_skill_id"]) or {}).get("name") or ""
    pend = t.get("pending_approval") or {}
    if pend:
        # ein geänderter Auftrag wartet auf die Bestätigung der Eigentümerin bzw. des Eigentümers (taskedit.py)
        out["pending_by_name"] = (names or {}).get(pend.get("by")) or ""
    if RTK.is_role_task(t):
        # Pflichtaufgabe (roletasks.py): gibt die Organisation vor – die Person ordnet nur ihre Zugänge zu
        out["can_edit"] = False
        out["locked"] = True
        defn = RTK.by_id(m.role_defs(), t.get("role_task_id"))
        if defn:
            out["role_task"] = RTK.person_view(defn, t, m.role_names())
        out.pop("role_usage", None)
    if run_chats is not None:
        out["run_chats"] = run_chats
    return out


async def _org_mine(m, user) -> dict:
    """Was die Person über ihre Organisation sieht (Transparenz, ADR-0013): Einheit, Leitungen, Rollen, Vorgaben."""
    org = m.org()
    if not org.get("enabled"):
        return {"enabled": False}
    roles = m.roles_of(user.id)
    names = await _names(m, ORG.people(org))
    view = ORG.person_view(org, user.id, names)
    st = await m.user_store(user.id)
    rn = m.role_names()
    view["role_tasks"] = [RTK.person_view(d, st.meta["tasks"].get(RTK.task_id(d["id"])), rn)
                          for d in m.role_defs() if RTK.applies(d, roles)]
    view["role_skills"] = [s for s in SK.visible_central(m.config.data, st.meta["tasks"], roles, rn) if s.get("roles")]
    return view


async def _names(m, user_ids) -> dict:
    """User id -> name, for everybody involved in a task (owner and people it is shared with)."""
    out = {}
    for uid in dict.fromkeys([u for u in user_ids if u]):
        out[uid] = await m.user_name(uid)
    return out


def _speech_view(m) -> dict:
    """Die feste Stimme des Roboters – nicht verfügbar, wenn der Admin sie ausgeschaltet hat (Panel nimmt dann HA/Browser)."""
    info = SP.info()
    on = SP.enabled(m.config.data)
    return dict(info, available=bool(info["available"] and on), disabled_by_admin=not on)


def _project_view(p: dict) -> dict:
    return dict(p)


async def _tasks_view(m, user) -> list[dict]:
    """Own tasks plus the ones other people shared with this person (marked with the owner's name)."""
    st = await m.user_store(user.id)
    shared = await m.shared_tasks(user.id)
    ids = [user.id] + [uid for uid, _ in shared]
    for t in st.meta["tasks"].values():
        ids += SH.users(t.get("share")) + [(t.get("pending_approval") or {}).get("by")]
    ids += [(t.get("pending_approval") or {}).get("by") for _uid, t in shared]
    names = await _names(m, ids)
    # own tasks: the panel finds their runs in the own chat list – no need to read run chats from disk here.
    # Tasks of dashboard tiles are not listed here at all (boards.view -> tile_tasks, short form).
    out = [_task_view(m, user.id, t, user.id, names) for t in st.meta["tasks"].values()
           if t.get("origin") != ORIGIN_DASHBOARD]
    for uid, t in shared:
        out.append(_task_view(m, user.id, t, uid, names, await _run_chats(await m.user_store(uid), t)))
    return out


async def _bootstrap(hass, m, user, st) -> dict:
    s = dict(st.meta["settings"])
    s["has_own_key"] = bool(s.pop("own_key", ""))
    # Lebensdauer der Chats und Coworks außerhalb von Projekten (ohne Angabe der Standard)
    s["retention_days"] = RT.user_days(st.meta["settings"])
    s["has_own_task_key"] = bool(s.pop("own_task_key", ""))
    # Benachrichtigungen auf der Startseite (inbox.py)
    s["inbox_mode"] = IB.clean_mode(st.meta["settings"].get("inbox_mode"))
    s["inbox_minutes"] = IB.minutes(st.meta["settings"])
    s["inbox_muted"] = IB.muted(st.meta["settings"])
    # Schreibstil aus Korrekturen lernen: immer ein Wert, damit „Rückgängig“ (Auto-Save) einen Vorwert hat
    s["style_learn"] = SPR.learn_enabled(st.meta["settings"])
    # Teilaufgaben: was gerade gilt (auch ohne eigene Wahl)
    s["sub_mode_effective"] = m.sub_mode(user.id)
    # The device this person actually uses (own choice, else their only device) – the panel shows its name
    devices = ND.apply_links(await ND.async_devices(hass), m.config.data.get("notify_devices"))
    device = ND.resolve(ND.for_user(devices, user.id), user.id, st.meta["settings"])
    s["notify_device"] = device["key"] if device else ""
    s["notify_device_name"] = device["name"] if device else ""
    s.pop("notify_service", None)
    sched = m.scheduler
    runs = {r.chat_id: {"run_id": r.id, "status": r.status, "detail": r.detail, "started": r.started, "hint": r.hint,
                        "steps": r.steps}
            for r in m.runs.values() if r.user_id == user.id}
    perms = [info for (uid, fut, info) in m.permissions.values() if uid == user.id and not fut.done()]
    return {
        "version": VERSION,
        "user": {"id": user.id, "name": user.name, "is_admin": user.is_admin},
        "view": m.view(user.id),
        "automode_allowed": m.automode_allowed(user.id),  # Auto-Modus (automode.py), nur in der Expertenansicht
        "provider": {"name": (m.config.data.get("provider") or {}).get("name"), "preset": (m.config.data.get("provider") or {}).get("preset"),
                     "hint": m.preset().get("hint", "")},
        "key_mode": m.config.data.get("key_mode"),
        "messages": MSG.clean_config(m.config.data.get("messages")),  # Nachricht schreiben / Schreibstil (Admin)
        "settings": s,
        "memory": st.meta.get("memory", ""),
        "projects": [dict(p, retention_days=RT.project_days(p)) for p in st.meta["projects"].values()],
        "sections": SEC.ordered(st.meta["sections"]),
        "backgrounds": {"images": BG.listing(st.meta["backgrounds"]), "limit": _bg_limit(m)},
        "skills": list(st.meta["skills"].values()),
        "credentials": [dict(mask_credential(c, C.secret_fields(c)), **DK.zugang_ansicht(c, m.config.data))
                        for c in st.meta["credentials"].values()],
        "credential_types": {k: {"label": v["label"], "fields": v["fields"], "secret": sorted(v["secret"]), "hint": v.get("hint", ""),
                                 "readonly": v.get("readonly", []), "labels": v.get("labels", {}),
                                 "obsolete": v.get("obsolete", []), "hidden": v.get("hidden", []),
                                 "placeholders": v.get("placeholders", {}), "services": v.get("services", {}),
                                 "service_fields": v.get("service_fields", {}),
                                 "default_services": v.get("default_services", []),
                                 "required": list(CK.REQUIRED.get(k, ()))}  # ohne diese Felder ist keine Prüfung möglich
                             for k, v in C.TYPES.items()},
        "tasks": await _tasks_view(m, user),
        # Aufgaben-Vorschläge des Admins an zentralen Skills und die zentralen Skills, die die Person über eine
        # eingerichtete Aufgabe nutzt (sichtbar, nicht änderbar) – skillcheck.py
        "task_suggestions": SK.suggestions_view(m.config.data, st.meta["tasks"], st.meta["settings"].get("hidden_suggestions"),
                                                m.roles_of(user.id)),
        # dazu die rollenbasierten (Paket 17) mit dem Hinweis, für welche Rolle sie gelten
        "used_central_skills": SK.visible_central(m.config.data, st.meta["tasks"], m.roles_of(user.id), m.role_names()),
        # Organisation und Vorgaben für diese Person (org.py, roletasks.py) – nur, wenn der Admin sie eingeschaltet hat
        "org": await _org_mine(m, user),
        # Dashboards, Kacheln und die Kurzform der Kachel-Aufgaben (boards.py)
        "boards": await m.boards.view(user) if m.boards else None,
        "inbox": IB.prune(st.meta.get("inbox"), now(), IB.minutes(st.meta["settings"])),
        "chats": sorted(st.meta["chats"].values(), key=lambda c: c.get("updated") or 0, reverse=True),
        "models": (models := _models_for_users(m, user.id)),
        "model_groups": m.groups_view(),
        "model_top": m.model_top(user.id, models),  # meistgenutzte Modelle der Person (modeluse.py)
        "defaults": m.defaults_view(user.id),
        "external": m.external_view(user.id),
        "tool_groups": GROUPS,
        "tools": {n: {"group": t.group, "label": t.label, "icon": t.icon, "write": bool(t.write),
                      # immer eigene Bestätigung: Änderungsvorschläge und Nachrichten (nur über das Popup, ADR 0020) –
                      # tauchen deshalb in keiner Liste dauerhafter Freigaben auf
                      "confirm": t.preview is not None or MSG.popup_only(n), "popup": MSG.popup_only(n)}
                  for n, t in REGISTRY.items()},
        "usage": m.usage_snapshot(user.id),
        "queue": sched.queue_info(user.id) if sched else {},
        "runs": runs,
        "permissions": perms,
        "transcription": bool((m.config.data.get("provider") or {}).get("transcription_model")),
        "stt": MF.sprache_stand(m),   # Sperre der Spracherkennung, nur mit Gruppen-Policy (modellfreigabe.py)
        # Die feste Stimme des Roboters (eigene Sprachausgabe, auf jedem Gerät gleich)
        "speech": _speech_view(m),
        # Lebensdauer: Standard (aus), Vorschlag beim Einschalten und Obergrenze für Projekt und Einstellungen
        "retention": {"default": RT.DEFAULT_DAYS, "suggest": RT.SUGGEST_DAYS, "max": RT.MAX_DAYS},
        "werkbank": {"configured": m.werkbank is not None},
        "code_off": CE.rules(m.config.data, user.id)["off"],   # Admin → Code: für diese Person aus
        "maintenance": m.maintenance.view(),
        "meldungen": m.meldestelle.kurz() if user.is_admin else None,  # Zahl in der Navigation (meldestelle.py)
        # Zugänge (policy.py): Arten, Tipps je Typ und ob der Admin zentrale Systemzugänge erlaubt
        "cred_policy": {"allow_central": M.allow_central(m), "scopes": P.SCOPE_LABELS, "tips": P.TYPE_TIPS,
                        "hint": P.GENERAL_HINT, "free_credentials": CN.free_allowed(m.config.data)},
        # Konnektoren (connectors.py): was der Admin vorbereitet hat – ohne die Anleitung für das Modell
        "connectors": [CN.public_view(k) for k in CN.enabled(m.config.data) if CN.allowed_for(k, user.id)],
    }


# ---------------------------------------------------------------- bootstrap / events
@command(_t("bootstrap"))
async def ws_bootstrap(hass, conn, msg, m, user, st):
    await m.ensure_models(user.id)
    return await _bootstrap(hass, m, user, st)


@websocket_api.websocket_command(_t("access"))
@callback
def ws_access(hass, conn, msg):
    m = hass.data.get(DOMAIN, {}).get("manager")
    if m is None:
        conn.send_result(msg["id"], {"allowed": False, "is_admin": conn.user.is_admin, "configured": False})
        return
    conn.send_result(msg["id"], {"allowed": m.allowed(conn.user), "is_admin": conn.user.is_admin,
                                 "configured": bool(m.config.data.get("provider", {}).get("base_url"))})


HANDLERS.append(ws_access)


@command(_t("subscribe"))
async def ws_subscribe(hass, conn, msg, m, user, st):
    """Ereignisse an dieses Fenster – je Verbindung und Person genau einmal.

    Vorher legte jeder Aufruf ein eigenes Abo an. Meldete sich dieselbe Seite ein zweites Mal an
    (Panel neu eingehängt, Einstellungen gespeichert, Neuverbindung), bekam sie jedes Textstück
    doppelt, dreifach oder achtfach: Die halbe Antwort stand mehrfach im Chat, bis die fertige
    Nachricht sie wieder zusammenzog."""
    subs = m.conn_subs(conn)
    entry = subs.get(user.id)
    if entry is None:
        entry = {"msg_ids": []}

        @callback
        def forward(event: dict) -> None:
            # die jüngste noch offene Anmeldung dieses Fensters bekommt die Ereignisse
            if entry["msg_ids"]:
                conn.send_message(websocket_api.event_message(entry["msg_ids"][-1], event))

        entry["unsub"] = m.subscribe(user.id, forward)
        subs[user.id] = entry
    entry["msg_ids"].append(msg["id"])

    @callback
    def drop() -> None:
        if msg["id"] in entry["msg_ids"]:
            entry["msg_ids"].remove(msg["id"])
        if not entry["msg_ids"] and subs.get(user.id) is entry:
            subs.pop(user.id, None)
            entry["unsub"]()
            m.drop_conn_subs(conn)

    conn.subscriptions[msg["id"]] = drop
    conn.send_result(msg["id"])
    return _NO_RESULT


def _inbox_view(st) -> list[dict]:
    """Die Karten, die die Startseite gerade zeigt (innerhalb der Anzeigedauer der Person)."""
    return IB.prune(st.meta.get("inbox"), now(), IB.minutes(st.meta["settings"]))


@command(_t("inbox/dismiss") | {vol.Optional("entry_id"): str, vol.Optional("chat_id"): str})
async def ws_inbox_dismiss(hass, conn, msg, m, user, st):
    """Eine Karte entfernen (Wischen bzw. „×“) – oder alle eines Chats."""
    nid, cid = msg.get("entry_id"), msg.get("chat_id")
    if not nid and not cid:
        raise ValueError("entry_id oder chat_id fehlt")
    st.meta["inbox"] = [e for e in st.meta.get("inbox") or []
                        if not ((nid and e.get("id") == nid) or (cid and e.get("chat_id") == cid))]
    await st.async_save_meta()
    items = _inbox_view(st)
    m.emit(user.id, {"type": "inbox", "items": items})
    return {"items": items}


@command(_t("inbox/clear"))
async def ws_inbox_clear(hass, conn, msg, m, user, st):
    """Alle Karten entfernen („Alle löschen“)."""
    st.meta["inbox"] = []
    await st.async_save_meta()
    m.emit(user.id, {"type": "inbox", "items": []})
    return {"items": []}


@command(_t("inbox/mute") | {vol.Required("chat_id"): str, vol.Optional("mute", default=True): bool})
async def ws_inbox_mute(hass, conn, msg, m, user, st):
    """Einen Quellchat stummschalten (Long Touch) oder wieder anschalten."""
    cid = msg["chat_id"]
    st.meta["settings"]["inbox_muted"] = IB.mute(IB.muted(st.meta["settings"]), cid, bool(msg.get("mute", True)))
    if msg.get("mute", True):
        st.meta["inbox"] = IB.drop_chat(st.meta.get("inbox"), cid)
    await st.async_save_meta()
    items = _inbox_view(st)
    m.emit(user.id, {"type": "inbox", "items": items})
    return {"items": items, "muted": IB.muted(st.meta["settings"])}


# ---------------------------------------------------------------- chats
async def _chat_for(m, user, chat_id: str) -> tuple[Any, dict]:
    """(store, chat) – own chat first, then a run of a task somebody shared with this person."""
    st = await m.user_store(user.id)
    chat = await st.async_get_chat(chat_id)
    if chat:
        return st, chat
    for uid, other in (await m.all_stores()).items():
        if uid == user.id or chat_id not in other.meta["chats"]:
            continue
        chat = await other.async_get_chat(chat_id)
        if not chat or chat.get("kind") != KIND_TASK_RUN or not chat.get("task_id"):
            continue
        found = await m.task_owner(user.id, chat["task_id"])
        if found and found[0] == uid:
            return other, chat
    raise ValueError("Chat nicht gefunden")


@command(_t("chat/get") | {vol.Required("chat_id"): str, vol.Optional("rev"): str})
async def ws_chat_get(hass, conn, msg, m, user, st):
    cst, chat = await _chat_for(m, user, msg["chat_id"])
    if cst is st:
        await m.ensure_lock(st, chat)  # alter Verlauf: einmal nach internen Daten durchsuchen (Schloss im Modellmenü)
    # eine Teilaufgabe zeigt die Dateien ihres Hauptchats (gemeinsamer Arbeitsbereich)
    files = await cst.async_list_files("chat", SC.root_id(chat))
    rev = cst.chat_rev(chat["id"])
    # Die Oberfläche hat genau diesen Stand schon: nicht den ganzen Verlauf noch einmal schicken. Nie während eines
    # Laufs – dann ändert sich der Chat im Speicher, bevor er gespeichert wird.
    if msg.get("rev") == rev and not any(r.chat_id == chat["id"] for r in m.runs.values()):
        return {"unchanged": True, "rev": rev, "files": files}
    return {"chat": chat, "files": files, "rev": rev}


@command(_t("chat/sub_report") | {vol.Required("chat_id"): str})
async def ws_chat_sub_report(hass, conn, msg, m, user, st):
    """„Jetzt melden“: die aktuelle Zusammenfassung einer Teilaufgabe sofort an den Hauptchat schicken."""
    return await m.report_sub(user.id, msg["chat_id"])


@command(_t("chat/branch") | {vol.Required("chat_id"): str, vol.Required("message_id"): str})
async def ws_chat_branch(hass, conn, msg, m, user, st):
    """„Als Teilaufgabe weiterarbeiten“: aus einer Nachricht eine Teilaufgabe des Chats machen."""
    chat = await st.async_get_chat(msg["chat_id"])
    if not chat:
        raise ValueError("Chat nicht gefunden")
    root = await st.async_get_chat(SC.root_id(chat)) or chat
    src = next((x for x in chat.get("messages") or [] if x.get("id") == msg["message_id"]), None)
    text = SC.message_text(src).strip()
    if not text:
        raise ValueError("Diese Nachricht hat keinen Text")
    sub = await m.create_sub(user.id, root["id"], text, von=SC.VON_PERSON)
    return st.chat_summary(sub)


@command(_t("chat/create") | {vol.Optional("kind", default=KIND_CHAT): vol.In([KIND_CHAT, KIND_CODE, KIND_COWORK]),
                               vol.Optional("project_id"): vol.Any(str, None), vol.Optional("model"): vol.Any(str, None),
                               vol.Optional("tools"): vol.Any([str], None), vol.Optional("voice", default=False): bool,
                               vol.Optional("env"): vol.Any(dict, None), vol.Optional("env_extra"): vol.Any([dict], None),
                               vol.Optional("skills"): vol.Any([str], None), vol.Optional("skills_off"): vol.Any([str], None)})
async def ws_chat_create(hass, conn, msg, m, user, st):
    env = None
    if msg["kind"] in (KIND_CODE, KIND_COWORK):
        env = _code_env_check(m, user.id, st, msg.get("env") or _project_env(st, msg.get("project_id")))
    extra: list[dict] = []
    for x in (msg.get("env_extra") or []) if env is not None else []:
        _code_extra_add(m, user.id, st, env, extra, x)
    chat = await m.create_chat(user.id, msg["kind"], msg.get("project_id"), msg.get("model"), tools=msg.get("tools"),
                               voice=msg["voice"], env=env, skills=msg.get("skills"),
                               skills_off=msg.get("skills_off"))
    if extra:
        chat["env_extra"] = extra
        for x in extra:
            P.grant(chat, x["zugang"])  # selbst hinzugefügt = für diese Session erlaubt
        await st.async_save_chat(chat, keep_updated=True)
    return st.chat_summary(chat)


# ------------------------------------------------------------------ LLMitMir Code (codeenv.py, tools/code.py)
def _code_creds(m, st) -> dict:
    """Zugänge, die die Person für Code nutzen darf (wie ToolContext.creds ohne externes Modell)."""
    cfg = m.config.data
    central = bool((cfg.get("credentials_policy") or {}).get("allow_central"))
    return {k: c for k, c in st.meta["credentials"].items() if not P.locked(c, central) and not CN.locked(c, cfg, st.user_id)}


def _project_env(st, project_id: str | None) -> dict | None:
    """Standard-Ordner eines Projekts (Feld ``code_env``): neue Code-Sessions im Projekt starten dort."""
    return ((st.meta["projects"].get(project_id or "") or {}).get("code_env")) or None


def _code_env_check(m, user_id: str, st, env: Any) -> dict:
    rules = CE.rules(m.config.data, user_id)
    if rules["off"]:
        raise PermissionError("Code ist für dich ausgeschaltet – bitte den Admin fragen.")
    clean = CE.clean_env(env, _code_creds(m, st))
    if clean["art"] in rules["arts_off"]:
        raise PermissionError(f"{CE.LABELS[clean['art']]} ist für dich gesperrt – bitte den Admin fragen.")
    return clean


@command(_t("code/options"))
async def ws_code_options(hass, conn, msg, m, user, st):
    rules = CE.rules(m.config.data, user.id)
    return {"off": rules["off"], "max_file_mb": rules["max_file_mb"],
            "arten": CE.env_options(_code_creds(m, st), rules["arts_off"], read_only=C.read_only)}


@command(_t("code/browse") | {vol.Required("art"): vol.In([CE.ART_GITLAB, CE.ART_NEXTCLOUD]), vol.Required("zugang"): str,
                              vol.Optional("projekt", default=""): str, vol.Optional("ordner", default=""): str,
                              vol.Optional("branch", default=""): str})
async def ws_code_browse(hass, conn, msg, m, user, st):
    from .tools import code as CODE

    cred = _code_creds(m, st).get(msg["zugang"])
    if not cred:
        raise ValueError("Zugang unbekannt")
    CE.clean_env({"art": msg["art"], "zugang": cred["id"], "projekt": msg["projekt"] or "x", "ordner": msg["ordner"]},
                 {cred["id"]: cred}, select=False)
    try:
        return await CODE.browse(m.session, cred, msg["art"], msg["projekt"], msg["ordner"], msg["branch"])
    except CODE.CodeError as e:
        raise ValueError(str(e)) from e


def _code_write_cred(m, user, st, zugang: str, art: str) -> dict:
    """Zugang für „Neuer Ordner“ bzw. „Neues Projekt“: nutzbar, passende Art, nicht auf „nur lesen“."""
    rules = CE.rules(m.config.data, user.id)
    if rules["off"] or art in rules["arts_off"]:
        raise PermissionError("Code bzw. diese Art von Ordner ist für dich gesperrt – bitte den Admin fragen.")
    cred = _code_creds(m, st).get(zugang)
    if not cred:
        raise ValueError("Zugang unbekannt")
    CE.clean_env({"art": art, "zugang": cred["id"], "projekt": "x"}, {cred["id"]: cred}, select=False)
    if C.read_only(cred):
        raise PermissionError(f"Der Zugang „{cred.get('name')}“ ist auf „nur lesen“ gestellt.")
    return cred


@command(_t("code/mkdir") | {vol.Required("zugang"): str, vol.Optional("ordner", default=""): str, vol.Required("name"): str})
async def ws_code_mkdir(hass, conn, msg, m, user, st):
    """Ordnerwahl → „Neuer Ordner“ in der Nextcloud (bei GitLab entsteht er beim ersten Schreiben)."""
    from .tools import code as CODE

    cred = _code_write_cred(m, user, st, msg["zugang"], CE.ART_NEXTCLOUD)
    try:
        return await CODE.mkdir(m.session, cred, msg["ordner"], msg["name"])
    except CODE.CodeError as e:
        raise ValueError(str(e)) from e


@command(_t("code/new_project") | {vol.Required("zugang"): str, vol.Required("name"): str})
async def ws_code_new_project(hass, conn, msg, m, user, st):
    """Ordnerwahl → „Neues Projekt“: ein privates GitLab-Projekt im eigenen Namensraum."""
    from .tools import code as CODE

    cred = _code_write_cred(m, user, st, msg["zugang"], CE.ART_GITLAB)
    try:
        res = await CODE.new_project(m.session, cred, msg["name"])
    except CODE.CodeError as e:
        raise ValueError(str(e)) from e
    if GP.restricted(cred) and res.get("pfad"):
        # Auswahl aktiv: das eben angelegte eigene Projekt gehört dazu, sonst ließe es sich nicht öffnen
        cred["projects"] = GP.clean_selection([*GP.selection(cred), {"id": res.get("id") or 0, "path": res["pfad"], "name": res.get("name")}])
        cred["updated"] = now()
        await st.async_save_meta()
        m.emit(user.id, {"type": "meta", "section": "credentials"})
    return res


def _gitlab_cred(m, st, cid: str) -> dict:
    """GitLab-Zugang der Person für die Projektauswahl (nutzbar, nicht gesperrt)."""
    cred = _code_creds(m, st).get(cid)
    if not cred or not C.is_gitlab(cred):
        raise ValueError("GitLab-Zugang nicht gefunden.")
    return cred


@command(_t("gitlab/projects") | {vol.Required("credential_id"): str, vol.Optional("page", default=1): vol.All(int, vol.Range(min=1, max=GP.MAX_PAGE)),
                                  vol.Optional("search", default=""): vol.All(str, vol.Length(max=100))})
async def ws_gitlab_projects(hass, conn, msg, m, user, st):
    """Auswahldialog: eine Seite der Projekte des Tokens (mit Suche). ``selected`` markiert die schon freigegebenen."""
    from .tools import code as CODE

    cred = _gitlab_cred(m, st, msg["credential_id"])
    try:
        res = await CODE.projects_page(m.session, cred, msg["page"], msg["search"])
    except (CODE.CodeError, ValueError) as e:
        raise ValueError(str(e)) from e
    return {**res, "selected": GP.selection(cred)}


@command(_t("gitlab/projects_save") | {vol.Required("credential_id"): str, vol.Required("projects"): list})
async def ws_gitlab_projects_save(hass, conn, msg, m, user, st):
    """Freigegebene Projekte speichern. Leere Liste = alle Projekte des Tokens (wie bisher)."""
    cred = _gitlab_cred(m, st, msg["credential_id"])
    cred["projects"] = GP.clean_selection(msg["projects"])
    cred["updated"] = now()
    await st.async_save_meta()
    m.emit(user.id, {"type": "meta", "section": "credentials"})
    return {"projects": cred["projects"]}


async def _chat_folder(m, user, st, chat_id: str) -> tuple[dict, dict, dict]:
    """Chat, Umgebung und Zugang für den Seitenbereich (Dateien, Editor). Teilaufgaben nehmen den Ordner des Hauptchats."""
    chat = await st.async_get_chat(chat_id)
    if not chat or not (CE.is_code_kind(chat.get("kind")) or (chat.get("kind") == KIND_TASK_RUN and CE.active(chat.get("env")))):
        raise ValueError("Nur Code-Sessions haben einen Ordner")
    root = await st.async_get_chat(SC.root_id(chat)) if chat.get("parent_id") else None
    env = CE.env_of(chat, root)
    if not CE.active(env):
        raise ValueError("Diese Session arbeitet im Arbeitsbereich")
    rules = CE.rules(m.config.data, user.id)
    if rules["off"] or env["art"] in rules["arts_off"]:
        raise PermissionError("Code bzw. diese Art von Ordner ist für dich gesperrt – bitte den Admin fragen.")
    cred = _code_creds(m, st).get(env.get("zugang") or "")
    if not cred:
        raise ValueError("Der Zugang dieses Ordners ist nicht verfügbar")
    return chat, env, cred


@command(_t("code/files") | {vol.Required("chat_id"): str, vol.Optional("pfad", default=""): str})
async def ws_code_files(hass, conn, msg, m, user, st):
    """Seitenbereich → Dateien: ein Unterordner des Ordners der Session."""
    from .tools import code as CODE

    _chat, env, cred = await _chat_folder(m, user, st, msg["chat_id"])
    try:
        return await CODE.ui_list(m.session, cred, env, msg["pfad"])
    except CODE.CodeError as e:
        raise ValueError(str(e)) from e


@command(_t("code/file_get") | {vol.Required("chat_id"): str, vol.Required("pfad"): str})
async def ws_code_file_get(hass, conn, msg, m, user, st):
    """Seitenbereich → Editor: eine Datei öffnen."""
    from .tools import code as CODE

    _chat, env, cred = await _chat_folder(m, user, st, msg["chat_id"])
    try:
        return await CODE.ui_read(m.session, cred, env, msg["pfad"],
                                  CE.rules(m.config.data, user.id)["max_file_mb"])
    except CODE.CodeError as e:
        raise ValueError(str(e)) from e


@command(_t("code/file_put") | {vol.Required("chat_id"): str, vol.Required("pfad"): str, vol.Required("inhalt"): str,
                                vol.Optional("version"): vol.Any(str, None)})
async def ws_code_file_put(hass, conn, msg, m, user, st):
    """Seitenbereich → Editor: die Person speichert selbst (GitLab: ein Commit, Nextcloud: mit ETag)."""
    from .tools import code as CODE

    _chat, env, cred = await _chat_folder(m, user, st, msg["chat_id"])
    if C.read_only(cred):
        raise PermissionError(f"Der Zugang „{cred.get('name')}“ ist auf „nur lesen“ gestellt.")
    try:
        return await CODE.ui_write(m.session, cred, env, msg["pfad"], msg["inhalt"], msg.get("version"),
                                   CE.rules(m.config.data, user.id)["max_file_mb"])
    except CODE.Conflict as e:
        conn.send_error(msg["id"], "conflict", str(e))
        return _NO_RESULT
    except CODE.CodeError as e:
        raise ValueError(str(e)) from e


def _code_extra_add(m, user_id: str, st, main: dict, extra: list[dict], env: Any) -> dict:
    """Weiteren Ordner aufnehmen – mit denselben Prüfungen wie der Hauptordner (Admin-Regeln, Zugang, Art)."""
    rules = CE.rules(m.config.data, user_id)
    if rules["off"]:
        raise PermissionError("Code ist für dich ausgeschaltet – bitte den Admin fragen.")
    creds = _code_creds(m, st)
    art = (env or {}).get("art") if isinstance(env, dict) else None
    if art in rules["arts_off"]:
        raise PermissionError(f"{CE.LABELS[art]} ist für dich gesperrt – bitte den Admin fragen.")
    return CE.add_extra(main, extra, env, creds, CE.SOURCE_PERSON, CE.RIGHT_WRITE, (env or {}).get("name"))


@command(_t("chat/env_extra") | {vol.Required("chat_id"): str, vol.Optional("add"): vol.Any(dict, None),
                                 vol.Optional("remove"): vol.Any(str, None)})
async def ws_chat_env_extra(hass, conn, msg, m, user, st):
    """Weitere Ordner einer Code-Session (ADR 0018): hinzufügen (gleichwertig mit dem Hauptordner) oder entfernen –
    auch per Rückfrage freigegebene. Teilaufgaben übernehmen die Liste des Hauptchats."""
    chat = await st.async_get_chat(msg["chat_id"])
    if not chat or not CE.is_code_kind(chat.get("kind")):
        raise ValueError("Nur Code-Sessions haben Ordner")
    if SC.is_sub(chat):
        raise ValueError("Eine Teilaufgabe arbeitet in den Ordnern ihres Hauptchats")
    # auch während einer Antwort und laufender Teilaufgaben (Rückmeldung 04.12.2026): Werkzeuge und Systemprompt lesen
    # die Ordner bei jedem Schritt neu, der laufende Lauf arbeitet mit demselben Chat-Objekt (Cache des Speichers)
    extra = [dict(x) for x in CE.extras_of(chat)]
    if msg.get("add"):
        item = _code_extra_add(m, user.id, st, CE.env_of(chat), extra, msg["add"])
        P.grant(chat, item["zugang"])
    if msg.get("remove"):
        gone = next((x for x in extra if x.get("name") == msg["remove"]), None)
        if gone is None:
            raise ValueError("Diesen Ordner gibt es hier nicht")
        extra.remove(gone)
        (chat.get("code_seen_extra") or {}).pop(CE.backend_key(gone), None)
    chat["env_extra"] = extra
    await st.async_save_chat(chat, keep_updated=True)
    for sub_id in SC.descendants(st.meta["chats"], chat["id"]):
        sub = await st.async_get_chat(sub_id)
        if sub is not None:
            sub["env_extra"] = [dict(x) for x in extra]
            await st.async_save_chat(sub, keep_updated=True)
    m.emit(user.id, {"type": "chat", "chat": st.chat_summary(chat)})
    return {"env_extra": extra}


@command(_t("chat/skills") | {vol.Required("chat_id"): str, vol.Required("skill_id"): str, vol.Required("on"): bool})
async def ws_chat_skills(hass, conn, msg, m, user, st):
    """Einen eigenen Skill in diesem Chat fest laden oder wieder herausnehmen (`/skill`, Session Rail, ADR-0022).
    Gilt ab der nächsten Anfrage, auch während eine Antwort läuft."""
    chat = await st.async_get_chat(msg["chat_id"])
    if not chat or chat.get("kind") not in (KIND_CHAT, KIND_CODE):
        raise ValueError("Chat nicht gefunden")
    if msg["on"] and msg["skill_id"] not in st.meta["skills"]:
        raise ValueError("Skill nicht gefunden")
    loaded = SA.toggle(chat.get("skills_loaded") or [], msg["skill_id"], msg["on"])
    if loaded:
        chat["skills_loaded"] = loaded
    else:
        chat.pop("skills_loaded", None)
    await st.async_save_chat(chat, keep_updated=True)
    m.emit(user.id, {"type": "chat", "chat": st.chat_summary(chat)})
    return {"skills_loaded": loaded}


@command(_t("chat/env") | {vol.Required("chat_id"): str, vol.Required("env"): vol.Any(dict, None)})
async def ws_chat_env(hass, conn, msg, m, user, st):
    """Ordner einer Code-Session wählen oder wechseln (beim Start und während der Arbeit)."""
    chat = await st.async_get_chat(msg["chat_id"])
    if not chat or not CE.is_code_kind(chat.get("kind")):
        raise ValueError("Nur Code-Sessions haben einen Ordner")
    if SC.is_sub(chat):
        raise ValueError("Eine Teilaufgabe arbeitet im Ordner ihres Hauptchats")
    # auch während einer Antwort: der nächste Schritt arbeitet im neuen Ordner (siehe chat/env_extra)
    env = _code_env_check(m, user.id, st, msg["env"])
    chat["env"] = env
    chat.pop("code_seen", None)  # gelesene Stände gelten nur im alten Ordner
    if CE.active(env):
        P.grant(chat, env["zugang"])  # selbst gewählt = für diese Session erlaubt
    await st.async_save_chat(chat, keep_updated=True)
    for sub_id in SC.descendants(st.meta["chats"], chat["id"]):
        sub = await st.async_get_chat(sub_id)
        if sub is not None:
            sub["env"] = dict(env)
            sub.pop("code_seen", None)
            await st.async_save_chat(sub, keep_updated=True)
    m.emit(user.id, {"type": "chat", "chat": st.chat_summary(chat)})
    return st.chat_summary(chat)


@command(_t("chat/update") | {vol.Required("chat_id"): str, vol.Optional("title"): str, vol.Optional("pinned"): bool,
                               vol.Optional("project_id"): vol.Any(str, None), vol.Optional("model"): str,
                               vol.Optional("tools"): vol.Any([str], None), vol.Optional("no_thinking"): bool,
                               vol.Optional("effort"): vol.Any(str, None),
                               vol.Optional("sub_melden"): bool, vol.Optional("color"): vol.Any(str, None)})
async def ws_chat_update(hass, conn, msg, m, user, st):
    chat = await st.async_get_chat(msg["chat_id"])
    if not chat:
        raise ValueError("Chat nicht gefunden")
    if SC.is_sub(chat) and ("pinned" in msg or "project_id" in msg):
        raise ValueError("Eine Teilaufgabe gehört zu ihrem Hauptchat – anheften oder verschieben lässt sich nur der Hauptchat")
    target = st.meta["projects"].get(msg.get("project_id") or "")
    if target and SEC.mode_of(target) != SEC.chat_mode(chat):
        raise ValueError("Das Projekt gehört zum anderen Modus – Chats stehen in Chat-Projekten, Code-Sessions in Code-Projekten")
    if "project_id" in msg and msg["project_id"] != chat.get("project_id"):
        await M.klasse_vor_umzug(m, st, chat)
    for k in ("title", "pinned", "project_id", "model", "tools", "no_thinking"):
        if k in msg:
            chat[k] = msg[k][:120] if k == "title" else msg[k]
    if "effort" in msg:
        chat["effort"] = EF.clean(msg["effort"])  # Effort dieses Chats, "" = Standard des Modells (effort.py)
    if msg.get("project_id"):
        chat["section_id"] = ""  # im Projekt steht der Chat in der Sektion seines Projekts (sections.py)
    if "title" in msg:
        chat["title_auto"] = False  # selbst benannt: LLMitMir schreibt den Titel nicht mehr neu (chattitle)
    if "color" in msg:
        chat["color"] = CO.clean(msg["color"])   # Farbmarke (colors.py), "" = keine
    if "sub_melden" in msg and chat.get("sub") is not None:
        chat["sub"]["melden"] = bool(msg["sub_melden"])  # „Ergebnisse an den Hauptchat melden“
    await st.async_save_chat(chat, keep_updated=True)  # moving/renaming does not make a chat "new"
    m.emit(user.id, {"type": "chat", "chat": st.chat_summary(chat)})
    if "project_id" in msg:
        # die Teilaufgaben (beide Ebenen) ziehen mit ihrem Hauptchat um
        for sub_id in SC.descendants(st.meta["chats"], chat["id"]):
            sub = await st.async_get_chat(sub_id)
            if sub and sub.get("project_id") != chat.get("project_id"):
                sub["project_id"] = chat.get("project_id")
                await st.async_save_chat(sub, keep_updated=True)
                m.emit(user.id, {"type": "chat", "chat": st.chat_summary(sub)})
    return st.chat_summary(chat)


@command(_t("chat/automode") | {vol.Required("chat_id"): str, vol.Required("on"): bool,
                                 vol.Optional("confirmed", default=False): bool})
async def ws_chat_automode(hass, conn, msg, m, user, st):
    """Auto-Modus eines Chats ein- oder ausschalten (automode.py, ADR 0012). Einschalten ist heikel: nur mit
    ``confirmed``. Teilaufgaben folgen ihrem Hauptchat, geplante Aufgaben kennen ihn nicht."""
    chat = await st.async_get_chat(msg["chat_id"])
    if not chat:
        raise ValueError("Chat nicht gefunden")
    if msg["on"]:
        if not m.automode_allowed(user.id) or m.simple(user.id):
            raise ValueError("Der Auto-Modus ist für dich nicht freigegeben.")
        if chat.get("kind") not in (KIND_CHAT, KIND_CODE, KIND_COWORK) or SC.is_sub(chat):
            raise ValueError("Den Auto-Modus gibt es nur in Chats und Code-Sessions – Teilaufgaben folgen ihrem Hauptchat.")
        if not msg["confirmed"]:
            raise ValueError("Bitte bestätigen: Im Auto-Modus handelt LLMitMir ohne zu fragen.")
    AM.set_mode(chat, msg["on"])
    await st.async_save_chat(chat, keep_updated=True)
    m.emit(user.id, {"type": "chat", "chat": st.chat_summary(chat)})
    return AM.summary(chat)


@command(_t("chat/seen") | {vol.Required("chat_id"): str})
async def ws_chat_seen(hass, conn, msg, m, user, st):
    """Chat geoeffnet: alles bis jetzt gilt als gelesen (Punkt in der Seitenleiste verschwindet)."""
    chat = await st.async_get_chat(msg["chat_id"])
    if not chat:
        raise ValueError("Chat nicht gefunden")
    chat["last_seen"] = now()
    before = st.chat_rev(chat["id"])
    after = await st.async_save_chat(chat, keep_updated=True)  # ansehen macht einen Chat nicht "neu"
    m.emit(user.id, {"type": "chat", "chat": st.chat_summary(chat)})
    # Stand davor und danach: Kannte die Oberfläche den Stand davor, hat sie mit last_seen auch den danach. So bleibt
    # chat/get beim nächsten Öffnen "unchanged", obwohl das Ansehen selbst gespeichert hat.
    return {"ok": True, "last_seen": chat["last_seen"], "rev_before": before, "rev": after}


async def _delete_chat(m, user, st, chat_id: str) -> None:
    """Stop a running chat, drop its sandbox and its files, then forget it."""
    await m.delete_chat(user.id, chat_id)


@command(_t("chat/delete") | {vol.Required("chat_id"): str})
async def ws_chat_delete(hass, conn, msg, m, user, st):
    await _delete_chat(m, user, st, msg["chat_id"])
    return {"ok": True}


@command(_t("chat/delete_many") | {vol.Required("chat_ids"): vol.All([str], vol.Length(min=1, max=200))})
async def ws_chat_delete_many(hass, conn, msg, m, user, st):
    """Delete several chats at once (multi-select in the sidebar); unknown ids are skipped."""
    deleted = []
    for chat_id in dict.fromkeys(msg["chat_ids"]):  # keep order, drop duplicates
        if chat_id not in st.meta["chats"]:
            continue
        await _delete_chat(m, user, st, chat_id)
        deleted.append(chat_id)
    return {"ok": True, "deleted": deleted}


def _search_index(m) -> SE.ChatIndex:
    """Der Suchindex mit der aktuellen Höchstzahl des Admins."""
    idx = m.chat_index
    idx.limit = SE.clean_limit((m.config.data.get("search_index") or {}).get("limit"))
    return idx


async def _search_docs(hass, m, user_id: str, st, metas: list[dict]) -> list:
    """Einträge der Chats ``metas`` für die Suche: aus dem Index, fehlende oder geänderte werden gelesen.

    Ohne Index (Höchstzahl 0) werden die jüngsten ``SE.FALLBACK_CHATS`` je Suche von der Platte gelesen.
    """
    idx = _search_index(m)
    meta_of = st.meta["chats"]

    def doc(chat):
        return SE.make_doc(chat, meta_of.get(chat.get("id")))

    if not idx.enabled:
        newest = sorted(metas, key=lambda c: c.get("updated") or 0, reverse=True)[:SE.FALLBACK_CHATS]
        return await st.async_read_chats([c["id"] for c in newest], doc)
    todo, _covered = idx.plan(user_id, list(meta_of.values()))
    fresh = await st.async_read_chats(todo, doc) if todo else []
    for d in fresh:
        idx.put_doc(user_id, d)
    have = {d.id: d for d in idx.docs(user_id)}
    have.update({d.id: d for d in fresh})   # falls der Index inzwischen für eine andere Person Platz gemacht hat
    return [have[c["id"]] for c in metas if c.get("id") in have]


@command(_t("search") | {vol.Required("text"): str, vol.Optional("tab", default="all"): vol.In(SE.TABS),
                         vol.Optional("filters", default={}): dict,
                         vol.Optional("sort", default="relevance"): vol.In(SE.SORTS),
                         vol.Optional("limit", default=30): int})
async def ws_search(hass, conn, msg, m, user, st):
    """Globale Suche (Popup): Chats mit Inhalt, Projekte und geplante Aufgaben – die relevantesten zuerst.

    Syntax, Bewertung und Index stehen in ``search.py``. Ohne Suchtext, aber mit Filter (``/farbe:blau``) kommt
    alles, was zum Filter passt. Zu Chats kommen bis zu drei Ausschnitte mit markierten Treffern.
    """
    q = SE.parse(msg["text"])
    filters = SE.clean_filters(msg["filters"])
    tab = msg["tab"]
    limit = max(1, min(int(msg.get("limit") or 30), SE.MAX_RESULTS))
    out = {"query": q.text, "items": [], "searched": 0, "total": 0, "indexed": _search_index(m).enabled}
    if q.empty and not filters:
        return out
    now_ = time.time()
    items: list[dict] = []
    if tab not in ("projects", "artifacts"):
        metas = [c for c in st.meta["chats"].values() if SE.chat_passes(c, tab, filters)]
        if q.empty:   # nur Filter: alles, was passt – ohne Index und ohne Dateien zu lesen
            docs = [SE.Doc(c["id"], (), "", "", c.get("updated") or 0) for c in metas if c.get("id")]
            ranked = SE.rank(q, docs, now_)
        else:
            docs = await _search_docs(hass, m, user.id, st, metas)
            ranked = await hass.async_add_executor_job(SE.rank, q, docs, now_)
        out["searched"], out["total"] = len(docs), len(metas)
        for s, title_hit, d in ranked[:SE.MAX_RESULTS * 2]:
            c = st.meta["chats"].get(d.id) or {}
            items.append({"type": "chat", "id": d.id, "title": c.get("title") or "", "kind": c.get("kind") or "",
                          "tab": SE.chat_tab(c), "updated": c.get("updated") or 0, "score": round(s, 3),
                          "title_hit": title_hit, "project_id": c.get("project_id"), "color": CO.clean(c.get("color")),
                          "model": c.get("model") or "", "tile_id": c.get("tile_id"), "parent_id": c.get("parent_id"),
                          "status": c.get("status"), "hits": []})
    if tab in ("all", "projects"):
        docs = [SE.project_doc(p) for p in st.meta["projects"].values() if SE.item_passes(p, "project", tab, filters)]
        for s, title_hit, d in SE.rank(q, docs, now_):
            p = st.meta["projects"][d.id]
            items.append({"type": "project", "id": d.id, "title": p.get("name") or "", "updated": d.updated,
                          "score": round(s, 3), "title_hit": title_hit, "color": CO.clean(p.get("color")),
                          "icon": p.get("icon") or ""})
    if tab in ("all", "scheduled"):
        tasks = {t["id"]: t for t in await _tasks_view(m, user) if SE.item_passes(t, "task", tab, filters)}
        for s, title_hit, d in SE.rank(q, [SE.task_doc(t) for t in tasks.values()], now_):
            t = tasks[d.id]
            items.append({"type": "task", "id": d.id, "title": t.get("name") or "", "updated": d.updated,
                          "score": round(s, 3), "title_hit": title_hit, "schedule_text": t.get("schedule_text") or "",
                          "enabled": t.get("enabled", True), "shared": bool(t.get("shared"))})
    items = SE.sort_items(items, msg["sort"])[:limit]
    # Ausschnitte nur für die Chats, die tatsächlich angezeigt werden (in einem Rutsch, im Thread)
    want = [x["id"] for x in items if x["type"] == "chat"]
    if want and not q.empty:
        found = dict(await st.async_read_chats(want, lambda chat: (chat.get("id"), SE.chat_hits(chat, q))))
        for x in items:
            if x["type"] == "chat":
                x["hits"] = found.get(x["id"]) or []
    out["items"] = items
    return out


@command(_t("chat/send") | {vol.Required("chat_id"): str, vol.Required("text"): str,
                             vol.Optional("attachments"): [str], vol.Optional("model"): str,
                             vol.Optional("tools"): vol.Any([str], None), vol.Optional("voice", default=False): bool,
                             vol.Optional("amend", default=False): bool})
async def ws_chat_send(hass, conn, msg, m, user, st):
    run_id = await m.send(user, msg["chat_id"], msg["text"], msg.get("attachments"), msg.get("model"), msg.get("tools"),
                          voice=msg["voice"], amend=msg["amend"])
    return {"run_id": run_id}


@command(_t("chat/resume") | {vol.Required("chat_id"): str})
async def ws_chat_resume(hass, conn, msg, m, user, st):
    """Eine wartende Nachricht von Hand starten (nach Stopp oder Fehler)."""
    await m.resume_queued(user, msg["chat_id"])
    return {"ok": True}


@command(_t("chat/unqueue") | {vol.Required("chat_id"): str, vol.Required("message_id"): str})
async def ws_chat_unqueue(hass, conn, msg, m, user, st):
    """Eine Nachricht zurücknehmen, die noch auf das Ende des laufenden Laufs wartet."""
    return {"queued": await m.unqueue(user.id, msg["chat_id"], msg["message_id"])}


@command(_t("chat/retry") | {vol.Required("chat_id"): str})
async def ws_chat_retry(hass, conn, msg, m, user, st):
    chat = await st.async_get_chat(msg["chat_id"])
    if not chat:
        raise ValueError("Chat nicht gefunden")
    while chat["messages"] and chat["messages"][-1]["role"] != "user":
        chat["messages"].pop()
    if not chat["messages"]:
        raise ValueError("Nichts zu wiederholen")
    await st.async_save_chat(chat)
    return {"run_id": m.start_run(user, chat), "chat": chat}


@command(_t("chat/switch_model") | {vol.Required("chat_id"): str, vol.Required("model"): str})
async def ws_chat_switch_model(hass, conn, msg, m, user, st):
    """Move a chat to another model; a running answer continues on it from the current step."""
    return await m.switch_model(user.id, msg["chat_id"], msg["model"])


@command(_t("chat/compact") | {vol.Required("chat_id"): str})
async def ws_chat_compact(hass, conn, msg, m, user, st):
    """„Session verdichten“ in der Session Rail: den älteren Verlauf jetzt zusammenfassen (ADR 0017, von Hand)."""
    return await m.compact_now(user, msg["chat_id"])


@command(_t("chat/switch_check") | {vol.Required("chat_id"): str, vol.Required("model"): str})
async def ws_chat_switch_check(hass, conn, msg, m, user, st):
    """Before a model switch: does the history fit, what can the model not do, which models fit (modelswitch.py)."""
    return await m.switch_check(user.id, msg["chat_id"], msg["model"])


@command(_t("chat/stop") | {vol.Required("chat_id"): str})
async def ws_chat_stop(hass, conn, msg, m, user, st):
    return {"stopped": m.stop(user.id, msg["chat_id"])}


@command(_t("chat/stop_tree") | {vol.Required("chat_id"): str})
async def ws_chat_stop_tree(hass, conn, msg, m, user, st):
    """„Alle anhalten“: Hauptchat und alle seine Teilaufgaben (beide Ebenen)."""
    return {"stopped": await m.stop_tree(user.id, msg["chat_id"])}


@command(_t("permission/answer") | {vol.Required("permission_id"): str, vol.Required("decision"): vol.In(["once", "always", "category", "lots", "wrap", "stop", "deny", "skip", "edit", *CE.CONFLICT_ANSWERS, *FR.ANTWORTEN]),
                                    vol.Optional("edit"): dict, vol.Optional("draft", default=""): str})
async def ws_permission(hass, conn, msg, m, user, st):
    # „edit“: Antwort aus dem Popup „Nachricht schreiben“ (Knopf „Bearbeiten“ an der Karte) – das Werkzeug sendet mit den
    # geänderten Feldern. Weicht der Text stark vom Entwurf des Modells ab, lernt das Stilprofil daraus (wie im Popup).
    ok = m.answer_permission(user.id, msg["permission_id"], msg["decision"], msg.get("edit"))
    if ok and msg["decision"] == "edit":
        from . import ws_messages as WM

        WM._maybe_learn(hass, m, user, st, {"draft": msg["draft"]}, str((msg.get("edit") or {}).get("text") or ""))
    return {"ok": ok}


@command(_t("files") | {vol.Required("scope"): vol.In(["chat", "project", "skill"]), vol.Required("owner"): str})
async def ws_files(hass, conn, msg, m, user, st):
    return await st.async_list_files(msg["scope"], msg["owner"])


@command(_t("file/delete") | {vol.Required("scope"): vol.In(["chat", "project", "skill"]), vol.Required("owner"): str,
                               vol.Required("name"): str})
async def ws_file_delete(hass, conn, msg, m, user, st):
    await st.async_delete_file(msg["scope"], msg["owner"], msg["name"])
    return await st.async_list_files(msg["scope"], msg["owner"])


@command(_t("file/save_text") | {vol.Required("scope"): vol.In(["project", "skill"]), vol.Required("owner"): str,
                                  vol.Required("name"): str, vol.Required("content"): str})
async def ws_file_save_text(hass, conn, msg, m, user, st):
    await st.async_write_file(msg["scope"], msg["owner"], msg["name"], msg["content"].encode("utf-8"))
    return await st.async_list_files(msg["scope"], msg["owner"])


# ---------------------------------------------------------------- projects
@command(_t("project/save") | {vol.Required("project"): dict, vol.Optional("base"): vol.Any(None, int), vol.Optional("confirmed"): bool})
async def ws_project_save(hass, conn, msg, m, user, st):
    p = msg["project"]
    pid = p.get("id") or new_id("p")
    await _autosave_guard(hass, user, st.meta["projects"].get(pid), msg, "project",
                          CR.project_sensitive(st.meta["projects"].get(pid), p))
    old = st.meta["projects"].get(pid, {"created": now()})
    keep = ("name", "description", "instructions", "icon", "color", "credentials", "skills", "credentials_only",
            "skills_only", "model_chat", "model_agent", "tool_groups", "grant_groups", "permissions", "no_external",
            "retention_days")
    for k in ("model_chat", "model_agent"):
        if m.is_external(p.get(k) or ""):
            raise ValueError("Externe Modelle lassen sich nicht als Standard eines Projekts festlegen – nur im Chat auswählen.")
    proj = dict(old, **{k: p[k] for k in keep if k in p}, id=pid, updated=now())
    # Datenklasse (KI-Strategie P0.3): neue Projekte beginnen mit „intern“, Aufgaben erben sie
    proj.update(DK.projekt_felder(p, old))
    for k in ("skills", "skills_auto"):  # verfügbar / bei jedem neuen Chat geladen (ADR-0022)
        if k in p:
            proj[k] = SA.clean_ids(p[k], st.meta["skills"])
    if "code_env" in p:  # Standard-Ordner für neue Code-Sessions im Projekt (codeenv.py)
        env = CE.clean_env(p["code_env"], _code_creds(m, st)) if p["code_env"] else None
        if env and CE.active(env):
            proj["code_env"] = env
        else:
            proj.pop("code_env", None)
    # Das Kennzeichen „von LLMitMir angelegt“ (Projekt „Gespräche“) bleibt, auch wenn die Person das Projekt
    # umbenennt oder die Frist ändert – daran findet LLMitMir es beim nächsten Gespräch wieder.
    if old.get("auto"):
        proj["auto"] = old["auto"]
    if not str(proj.get("name") or "").strip():
        raise ValueError("Name fehlt")
    if "color" in proj:
        proj["color"] = CO.clean(proj.get("color"))   # Farbmarke (colors.py), "" = keine
    # Modus (Chat | Code): ein neues Projekt bekommt den gewählten, ein bestehendes behält seinen (Wechsel: mode/set)
    proj["mode"] = SEC.mode_of(old) if "mode" in old else SEC.clean_mode(p.get("mode"))
    # Lebensdauer der Chats und Coworks dieses Projekts (0 = unbegrenzt, ohne Angabe 7 Tage)
    proj["retention_days"] = RT.clean_days(proj.get("retention_days"))
    M.klasse_pruefen(m, user.id, KA.PROJEKT, old, proj, user.is_admin)  # Lockern nur über einen Admin (klassenantrag.py)
    CR.obj_bump(proj, old, user.id)
    st.meta["projects"][pid] = proj
    await st.async_save_meta()
    m.emit(user.id, {"type": "meta", "section": "projects"})
    return proj


@command(_t("project/delete") | {vol.Required("project_id"): str, vol.Optional("delete_chats", default=False): bool})
async def ws_project_delete(hass, conn, msg, m, user, st):
    pid = msg["project_id"]
    if not msg["delete_chats"]:  # die Chats bleiben ohne Projekt: vorher seine Datenklasse an ihnen festhalten
        for cid in [i for i, c in st.meta["chats"].items() if c.get("project_id") == pid]:
            chat = await st.async_get_chat(cid)
            if chat and await M.klasse_vor_umzug(m, st, chat):
                await st.async_save_chat(chat, keep_updated=True)
    st.meta["projects"].pop(pid, None)
    for cid, c in list(st.meta["chats"].items()):
        if cid not in st.meta["chats"]:
            continue  # als Teilaufgabe mit ihrem Hauptchat schon gelöscht
        if c.get("project_id") == pid:
            if msg["delete_chats"]:
                # derselbe Weg wie beim Löschen von Hand: Lauf anhalten, Sandbox, Teilaufgaben und Karten mit weg
                await m.delete_chat(user.id, cid)
            else:
                chat = await st.async_get_chat(cid)
                if chat:
                    chat["project_id"] = None
                    await st.async_save_chat(chat)
    await st.async_delete_scope("project", pid)
    await st.async_save_meta()
    m.emit(user.id, {"type": "meta", "section": "all"})
    return {"ok": True}


# ---------------------------------------------------------------- Sektionen (sections.py)
@command(_t("section/save") | {vol.Required("section"): dict})
async def ws_section_save(hass, conn, msg, m, user, st):
    """Sektion anlegen oder ändern (Name, Farbe, auf/zu)."""
    sec = SEC.save(st.meta["sections"], msg["section"], new_id("s"), now(), CO.clean)
    await st.async_save_meta()
    m.emit(user.id, {"type": "meta", "section": "sections"})
    return sec


@command(_t("section/move") | {vol.Required("section_id"): str, vol.Required("step"): vol.All(int, vol.Range(min=-50, max=50))})
async def ws_section_move(hass, conn, msg, m, user, st):
    """Eine Sektion in der Seitenleiste nach oben (-1) oder unten (+1) verschieben."""
    SEC.move(st.meta["sections"], msg["section_id"], msg["step"])
    await st.async_save_meta()
    m.emit(user.id, {"type": "meta", "section": "sections"})
    return {"sections": SEC.ordered(st.meta["sections"])}


@command(_t("project/order") | {vol.Required("ids"): [str]})
async def ws_project_order(hass, conn, msg, m, user, st):
    """Reihenfolge der Projekte in der Seitenleiste setzen (Ziehen; ``ids`` = die Projekte einer Gruppe in neuer Folge)."""
    ids = SEC.order_projects(st.meta["projects"], msg["ids"])
    await st.async_save_meta()
    m.emit(user.id, {"type": "meta", "section": "projects"})
    return {"ids": ids}


@command(_t("mode/set") | {vol.Required("kind"): vol.In(["project", "section"]), vol.Required("item_id"): str,
                           vol.Required("mode"): vol.In(list(SEC.MODES))})
async def ws_mode_set(hass, conn, msg, m, user, st):
    """Ein Projekt oder eine Sektion in den anderen Modus (Chat | Code) verschieben. Der Inhalt zieht mit: Ein Projekt
    verlässt eine Sektion des alten Modus, eine Sektion nimmt ihre Projekte mit und entlässt Chats des anderen Modus."""
    mode = SEC.clean_mode(msg["mode"])
    if msg["kind"] == "project":
        proj = st.meta["projects"].get(msg["item_id"])
        if not proj:
            raise ValueError("Projekt nicht gefunden")
        proj["mode"] = mode
        if proj.get("section_id") and SEC.mode_of(st.meta["sections"].get(proj["section_id"])) != mode:
            proj["section_id"] = ""
        proj["updated"] = now()
        await st.async_save_meta()
        m.emit(user.id, {"type": "meta", "section": "projects"})
        return proj
    sec = st.meta["sections"].get(msg["item_id"])
    if not sec:
        raise ValueError("Sektion nicht gefunden")
    sec["mode"] = mode
    sec["updated"] = now()
    for proj in st.meta["projects"].values():
        if proj.get("section_id") == sec["id"]:
            proj["mode"] = mode
    for cid in SEC.members(st.meta["chats"], sec["id"]):
        chat = await st.async_get_chat(cid)
        if chat and SEC.chat_mode(chat) != mode:
            chat["section_id"] = ""
            await st.async_save_chat(chat, keep_updated=True)
    await st.async_save_meta()
    m.emit(user.id, {"type": "meta", "section": "all"})
    return sec


@command(_t("section/delete") | {vol.Required("section_id"): str})
async def ws_section_delete(hass, conn, msg, m, user, st):
    """Sektion löschen. Projekte und Chats darin bleiben erhalten und werden lose."""
    sid = msg["section_id"]
    if sid not in st.meta["sections"]:
        raise ValueError("Sektion nicht gefunden")
    chat_ids = SEC.members(st.meta["chats"], sid)
    SEC.release(st.meta["sections"], st.meta["projects"], sid)
    for cid in chat_ids:
        chat = await st.async_get_chat(cid)
        if chat:
            chat["section_id"] = ""
            await st.async_save_chat(chat, keep_updated=True)
    await st.async_save_meta()
    m.emit(user.id, {"type": "meta", "section": "all"})
    return {"ok": True}


@command(_t("section/assign") | {vol.Required("kind"): vol.In(["project", "chat"]), vol.Required("item_id"): str,
                                 vol.Optional("section_id"): vol.Any(str, None)})
async def ws_section_assign(hass, conn, msg, m, user, st):
    """Ein Projekt oder einen Chat ohne Projekt in eine Sektion legen (leer = aus der Sektion nehmen)."""
    sid = SEC.valid(st.meta["sections"], msg.get("section_id"))
    if msg.get("section_id") and not sid:
        raise ValueError("Sektion nicht gefunden")
    if msg["kind"] == "project":
        proj = st.meta["projects"].get(msg["item_id"])
        if not proj:
            raise ValueError("Projekt nicht gefunden")
        SEC.check_assign(st.meta["sections"], sid, SEC.mode_of(proj))
        proj["section_id"] = sid
        proj["updated"] = now()
        await st.async_save_meta()
        m.emit(user.id, {"type": "meta", "section": "projects"})
        return proj
    chat = await st.async_get_chat(msg["item_id"])
    if not chat:
        raise ValueError("Chat nicht gefunden")
    if SC.is_sub(chat):
        raise ValueError("Eine Teilaufgabe steht bei ihrem Hauptchat – nur der Hauptchat lässt sich einer Sektion zuordnen")
    if chat.get("project_id"):
        raise ValueError("Dieser Chat liegt in einem Projekt und steht in dessen Sektion – ordne das Projekt zu")
    SEC.check_assign(st.meta["sections"], sid, SEC.chat_mode(chat))
    chat["section_id"] = sid
    await st.async_save_chat(chat, keep_updated=True)  # Einsortieren macht einen Chat nicht „neu“
    m.emit(user.id, {"type": "chat", "chat": st.chat_summary(chat)})
    return st.chat_summary(chat)


# ---------------------------------------------------------------- Hintergründe (backgrounds.py)
def _bg_limit(m) -> int:
    """Höchstzahl eigener Bilder je Person (Admin, 0 = aus)."""
    return BG.clean_limit((m.config.data.get("backgrounds") or {}).get("limit", BG.MAX_IMAGES))


@command(_t("background/set") | {vol.Required("kind"): vol.In(["project", "chat", "section"]), vol.Required("item_id"): str,
                                 vol.Optional("bg"): vol.Any(dict, None)})
async def ws_background_set(hass, conn, msg, m, user, st):
    """Hintergrund eines Projekts, Chats oder einer Sektion setzen (``bg`` leer = keiner). Ein Muster hat seine eigene Farbe
    (``bg.color``) und ändert die Farbmarke des Eintrags nicht; ohne eigene Farbe braucht der Eintrag eine Farbmarke."""
    bg = BG.clean(msg.get("bg"))
    BG.check_image_known(bg, st.meta["backgrounds"])
    if bg and bg["kind"] == "image" and not _bg_limit(m):
        raise ValueError("Eigene Bilder sind ausgeschaltet")

    def apply(item: dict) -> None:
        if bg and bg["kind"] == "pattern" and not bg.get("color") and not CO.clean(item.get("color")):
            raise ValueError("Ein Muster braucht eine Farbe")
        item["bg"] = bg

    kind = msg["kind"]
    if kind == "chat":
        chat = await st.async_get_chat(msg["item_id"])
        if not chat:
            raise ValueError("Chat nicht gefunden")
        if SC.is_sub(chat):
            raise ValueError("Eine Teilaufgabe steht bei ihrem Hauptchat – nur der Hauptchat bekommt einen Hintergrund")
        apply(chat)
        await st.async_save_chat(chat, keep_updated=True)
        m.emit(user.id, {"type": "chat", "chat": st.chat_summary(chat)})
        return st.chat_summary(chat)
    item = (st.meta["projects"] if kind == "project" else st.meta["sections"]).get(msg["item_id"])
    if not item:
        raise ValueError("Projekt nicht gefunden" if kind == "project" else "Sektion nicht gefunden")
    apply(item)
    await st.async_save_meta()
    m.emit(user.id, {"type": "meta", "section": "projects" if kind == "project" else "sections"})
    return item


@command(_t("background/add") | {vol.Required("name"): str, vol.Required("data"): str})
async def ws_background_add(hass, conn, msg, m, user, st):
    """Eigenes Bild hochladen (base64). Der Server prüft es und kodiert es neu (backgrounds.normalize_image)."""
    limit = _bg_limit(m)
    images = st.meta["backgrounds"]
    if limit <= 0:
        raise ValueError("Eigene Bilder sind ausgeschaltet")
    if len(images) >= limit:
        raise ValueError(f"Du hast schon {len(images)} Bilder – lösche zuerst eines")
    if len(msg["data"]) > BG.UPLOAD_MAX * 4 // 3 + 16:
        raise ValueError("Das Bild ist größer als 2 MB")
    try:
        raw = base64.b64decode(msg["data"], validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("Das Bild lässt sich nicht lesen") from None
    data, w, h = await hass.async_add_executor_job(BG.normalize_image, raw)
    iid = new_id()
    await st.async_write_file("background", "img", BG.image_path(iid), data)
    entry = BG.add_image(images, iid, msg["name"], w, h, len(data), now(), limit)
    await st.async_save_meta()
    m.emit(user.id, {"type": "meta", "section": "backgrounds"})
    return entry


@command(_t("background/delete") | {vol.Required("image_id"): str})
async def ws_background_delete(hass, conn, msg, m, user, st):
    """Eigenes Bild löschen. Wo es als Hintergrund dient, fällt der Hintergrund weg."""
    iid = msg["image_id"]
    if iid not in st.meta["backgrounds"]:
        raise ValueError("Bild nicht gefunden")
    st.meta["backgrounds"].pop(iid)
    BG.drop_refs(iid, st.meta["projects"], st.meta["sections"])
    for cid, c in list(st.meta["chats"].items()):
        if (c.get("bg") or {}).get("image") == iid:
            chat = await st.async_get_chat(cid)
            if chat:
                chat["bg"] = None
                await st.async_save_chat(chat, keep_updated=True)
    await st.async_delete_file("background", "img", BG.image_path(iid))
    await st.async_save_meta()
    m.emit(user.id, {"type": "meta", "section": "all"})
    return {"ok": True}


# ---------------------------------------------------------------- skills
def _guard_connector_item(m, item: dict | None, what: str, via_connector: bool) -> None:
    """Zugang einer Konnektor-Verbindung nur über die Seite „Plugins → Konnektoren“ ändern (``via_connector``). Skills sind
    seit ADR-0021 frei zugeordnet und nicht mehr gesperrt."""
    if item and item.get("connector_id") and not via_connector:
        raise ValueError(CN.owner_hint(item, m.config.data, what))


@command(_t("skill/save") | {vol.Required("skill"): dict, vol.Optional("via_connector", default=False): bool,   # via_connector, connection_id: nur noch
                             vol.Optional("connection_id"): vol.Any(str, None),                                # für ältere Fenster, ohne Wirkung (ADR-0021)
                             vol.Optional("base"): vol.Any(None, int), vol.Optional("confirmed"): bool})
async def ws_skill_save(hass, conn, msg, m, user, st):
    old = st.meta["skills"].get(msg["skill"].get("id") or "")
    await _autosave_guard(hass, user, old, msg, "skill", [])
    # Auto-Save: geprüft wird erst, wenn eine Weile nichts mehr geändert wurde (sonst bei jeder Tipp-Pause)
    skill = await M.save_skill(m, user.id, st, msg["skill"], check_delay=SKILL_CHECK_DELAY)
    CR.obj_bump(skill, old, user.id)
    await st.async_save_meta()
    return skill


SKILL_CHECK_DELAY = 30.0   # Skill-Prüfung nach dem Speichern im Panel (Auto-Save)
CRED_CHECK_DELAY = 5.0     # Zugang erst prüfen, wenn eine Weile nichts mehr geändert wurde


@command(_t("skill/delete") | {vol.Required("skill_id"): str, vol.Optional("via_connector", default=False): bool})  # via_connector: ohne Wirkung
async def ws_skill_delete(hass, conn, msg, m, user, st):
    await M.delete_skill(m, user.id, st, msg["skill_id"])
    return {"ok": True}


@command(_t("connector/skills") | {vol.Required("credential_id"): str, vol.Optional("add", default=list): [str],
                                   vol.Optional("remove", default=list): [str]})
async def ws_connector_skills(hass, conn, msg, m, user, st):
    """Seite „Plugins → Konnektoren“: Skills einer Verbindung zuordnen (``add``) oder von ihr lösen (``remove``). Die Skills
    bleiben normale Skills (ADR-0021)."""
    skills = await M.link_skills(m, user.id, st, msg["credential_id"], msg["add"], msg["remove"])
    return {"skills": [{"id": s["id"], "name": s["name"]} for s in skills]}


# ---------------------------------------------------------------- credentials
async def _check_one(m, st, user_id: str, cid: str) -> dict | None:
    """Einen Zugang pruefen, Ergebnis am Zugang merken und an die Oberflaeche melden."""
    c = st.meta["credentials"].get(cid)
    if not c:
        return None
    if c.get("type") == "matrix":
        # Matrix: Prüfung nur mit entsperrtem Tresor (whoami mit frischem Token); gesperrt ist kein Fehler
        try:
            r = await m.matrix.check(user_id, c, m.session, st.async_save_meta)
        except (ValueError, PermissionError, aiohttp.ClientError, asyncio.TimeoutError) as e:
            r = {"ok": False, "message": str(e)[:300] or type(e).__name__}
        res = {**CK._result(r["ok"], r["message"]), **({"locked": True} if r.get("locked") else {})}
    else:
        res = await CK.check_credential(m.session, c)
    c = st.meta["credentials"].get(cid)  # waehrend der Pruefung geloescht oder ersetzt?
    if not c:
        return None
    until_changed = CK.apply_result(c, res)  # GitLab nennt das Ablaufdatum: als „Gültig bis“ übernehmen
    st.schedule_save(1.0)
    m.emit(user_id, {"type": "cred_check", "id": cid, "check": res})
    if until_changed:
        m.emit(user_id, {"type": "meta", "section": "credentials"})
    return res


@command(_t("credential/save") | {vol.Required("credential"): dict, vol.Optional("via_connector", default=False): bool,
                                  vol.Optional("base"): vol.Any(None, int), vol.Optional("confirmed"): bool})
async def ws_cred_save(hass, conn, msg, m, user, st):
    old = st.meta["credentials"].get(msg["credential"].get("id") or "")
    _guard_connector_item(m, old, "Der Zugang", msg["via_connector"])
    await _autosave_guard(hass, user, old, msg, "credential", CR.credential_sensitive(
        old, msg["credential"], C.secret_fields(old) if old else set()))
    cred = await M.save_credential(m, user.id, st, msg["credential"], admin=user.is_admin)
    CR.obj_bump(cred, old, user.id)
    await st.async_save_meta()
    # Nach dem Speichern im Hintergrund pruefen: ein falsch eingetragenes Passwort faellt so sofort auf, ohne dass das
    # Speichern auf eine Zeitueberschreitung warten muss. Nur wenn sich Adresse, Anmeldung oder Geheimnis geaendert
    # haben (build_credential verwirft dann die alte Pruefung) – und erst nach einer kurzen Ruhe (Auto-Save).
    if cred.get("type") != "other" and (old is None or "check" not in cred):
        _check_later(hass, m, st, user.id, cred["id"])
    return dict(mask_credential(cred, C.secret_fields(cred)), **DK.zugang_ansicht(cred, m.config.data))


def _check_later(hass, m, st, user_id: str, cid: str) -> None:
    timers = m.__dict__.setdefault("_cred_check_timers", {})
    old = timers.pop(cid, None)
    if old is not None:
        old.cancel()
    if CRED_CHECK_DELAY <= 0:  # Tests
        hass.async_create_task(_check_one(m, st, user_id, cid))
        return
    timers[cid] = hass.loop.call_later(CRED_CHECK_DELAY, lambda: (timers.pop(cid, None),
                                                                  hass.async_create_task(_check_one(m, st, user_id, cid))))


# ---------------------------------------------------------------- Konnektoren (connectors.py)
def _connector(m, cid: str, user_id: str | None = None) -> dict:
    k = CN.by_id(m.config.data, cid)
    if not k or not k.get("enabled", True) or (user_id is not None and not CN.allowed_for(k, user_id)):
        raise ValueError("Diesen Konnektor gibt es nicht (mehr).")
    return k


def _connection(st, k: dict, credential_id: str | None) -> dict | None:
    """Bestehende Verbindung dieses Konnektors (zum Ändern) oder None für eine neue."""
    if not credential_id:
        return None
    c = st.meta["credentials"].get(credential_id)
    if not c or c.get("connector_id") != k["id"]:
        raise ValueError("Diese Verbindung gibt es nicht (mehr).")
    return c


def _form(m, user_id: str, permission_id: str | None) -> dict | None:
    """Das Formular im Einrichtungs-Chat (Werkzeug ``konnektor_verbinden``), zu dem eine Eingabe gehört."""
    if not permission_id:
        return None
    item = m.permissions.get(permission_id)
    if not item or item[0] != user_id or item[1].done() or not isinstance(item[2].get("connector_form"), dict):
        raise ValueError("Dieses Formular ist nicht mehr offen.")
    return item[2]["connector_form"]


async def _connect(hass, m, user_id: str, st, k: dict, fields: dict, credential_id: str | None = None,
                   name: str | None = None, check: bool = False) -> dict:
    """Verbindung anlegen (neu, auch mehrfach je Konnektor) oder ihre Anmeldedaten erneuern."""
    creds = st.meta["credentials"]
    existing = _connection(st, k, credential_id)
    base = str(name or "").strip()[:80] or (existing or {}).get("name") or k["name"]
    name = CN.unique_name(creds, base, (existing or {}).get("id"))
    cred = await M.save_credential(m, user_id, st, CN.connection_raw(k, fields, existing, name), connector=k)
    if cred.get("type") != "other":
        if check:
            await _check_one(m, st, user_id, cred["id"])
        else:
            hass.async_create_task(_check_one(m, st, user_id, cred["id"]))
    return st.meta["credentials"].get(cred["id"], cred)


@command(_t("connector/connect") | {vol.Required("connector_id"): str, vol.Optional("fields"): dict,
                                    vol.Optional("credential_id"): vol.Any(str, None), vol.Optional("name"): vol.Any(str, None),
                                    vol.Optional("check", default=False): bool,
                                    vol.Optional("permission_id"): vol.Any(str, None)})
async def ws_connector_connect(hass, conn, msg, m, user, st):
    """Konnektor mit den eigenen Anmeldedaten verbinden – neu (``credential_id`` leer, auch mehrfach) oder eine bestehende
    Verbindung erneuern. Feste Felder setzt der Konnektor. ``check`` wartet auf die Prüfung (Assistent)."""
    k = _connector(m, msg["connector_id"], user.id)
    if k["login"] == CN.LOGIN_MATRIX:
        raise ValueError("Matrix verbindest du mit „Mit Matrix anmelden“ (Geräte-Anmeldung), nicht mit einem Formular.")
    form = _form(m, user.id, msg.get("permission_id"))
    cred = await _connect(hass, m, user.id, st, k, msg.get("fields") or {}, msg.get("credential_id"), msg.get("name"),
                          check=msg["check"])
    if form is not None:
        form["credential_id"] = cred["id"]  # verbunden, auch wenn die Person den zweiten Schritt abbricht
    return mask_credential(cred, C.secret_fields(cred))


@command(_t("connector/options") | {vol.Required("credential_id"): str, vol.Optional("access"): dict,
                                    vol.Optional("readonly"): bool, vol.Optional("external"): bool,
                                    vol.Optional("valid_until"): vol.Any(str, None), vol.Optional("name"): str,
                                    vol.Optional("permission_id"): vol.Any(str, None)})
async def ws_connector_options(hass, conn, msg, m, user, st):
    """Zweiter Schritt des Assistenten: wofür die Verbindung verwendet werden darf (und ihr Name). Mit ``permission_id``
    schließt das das Formular im Einrichtungs-Chat ab."""
    c = st.meta["credentials"].get(msg["credential_id"])
    if not c or not c.get("connector_id"):
        raise ValueError("Diese Verbindung gibt es nicht (mehr).")
    k = _connector(m, c["connector_id"], user.id)
    form = _form(m, user.id, msg.get("permission_id"))
    c.update(CN.clean_options(k, c, msg))
    c.pop("setup_pending", None)  # Matrix: Einrichtung abgeschlossen
    if str(msg.get("name") or "").strip():
        c["name"] = CN.unique_name(st.meta["credentials"], str(msg["name"]).strip()[:80], c["id"])
    c["updated"] = now()
    await st.async_save_meta()
    m.emit(user.id, {"type": "meta", "section": "credentials"})
    if form is not None:
        form.update(credential_id=c["id"], done=True)
        m.answer_permission(user.id, msg["permission_id"], "once")
    return mask_credential(c, C.secret_fields(c))


@command(_t("connector/disconnect") | {vol.Required("credential_id"): str})
async def ws_connector_disconnect(hass, conn, msg, m, user, st):
    """Verbindung trennen: Der Zugang wird gelöscht; ihre Skills bleiben, nur die Zuordnung fällt weg (ADR-0021)."""
    c = st.meta["credentials"].get(msg["credential_id"])
    if not c or not c.get("connector_id"):
        raise ValueError("Diese Verbindung gibt es nicht (mehr).")
    released = [s["name"] for s in CN.skills_of(st.meta["skills"], c["id"])]
    await M.delete_credential(m, user.id, st, c["id"])
    return {"ok": True, "skills": released}


@command(_t("connector/setup_chat") | {vol.Required("connector_id"): str, vol.Optional("credential_id"): vol.Any(str, None)})
async def ws_connector_setup_chat(hass, conn, msg, m, user, st):
    """Geführte Einrichtung: eigener Chat, in dem das Modell nach der Anleitung des Admins Schritt für Schritt hilft."""
    k = _connector(m, msg["connector_id"], user.id)
    existing = _connection(st, k, msg.get("credential_id"))
    chat = await m.create_chat(user.id, KIND_CHAT, None, None, tools=["web"])
    chat["connector_setup"] = {"connector_id": k["id"], "credential_id": (existing or {}).get("id")}
    chat["title"] = (f"Einrichtung: {existing['name']}" if existing else f"Einrichtung: {k['name']}")[:100]
    await st.async_save_chat(chat)
    m.emit(user.id, {"type": "chat", "chat": st.chat_summary(chat)})
    text = (f"Ich möchte meine Verbindung „{existing['name']}“ zum Konnektor „{k['name']}“ ändern." if existing
            else f"Ich möchte den Konnektor „{k['name']}“ einrichten.")
    await m.send(user, chat["id"], text)
    return st.chat_summary(chat)


@command(_t("connector/flow_start") | {vol.Required("connector_id"): str, vol.Optional("credential_id"): vol.Any(str, None),
                                       vol.Optional("name"): vol.Any(str, None),
                                       vol.Optional("permission_id"): vol.Any(str, None)})
async def ws_connector_flow_start(hass, conn, msg, m, user, st):
    """Nextcloud Login Flow v2: Anmeldeseite öffnen lassen, im Hintergrund auf das App-Passwort warten."""
    k = _connector(m, msg["connector_id"], user.id)
    if k["login"] != CN.LOGIN_NEXTCLOUD:
        raise ValueError("Dieser Konnektor wird mit einem Formular verbunden.")
    _connection(st, k, msg.get("credential_id"))
    form = _form(m, user.id, msg.get("permission_id"))
    for fid in [f for f, x in m.flows.items() if now() - x["started"] > 3600]:
        m.flows.pop(fid, None)
    info = await CN.flow_start(m.session, CN.nextcloud_base(k["fixed"]["url"]))
    fid = new_id("f")
    m.flows[fid] = {"user": user.id, "connector_id": k["id"], "status": "waiting", "started": now(),
                    "credential_id": msg.get("credential_id"), "name": msg.get("name"), "form": form}
    hass.async_create_background_task(_flow_run(hass, m, user.id, fid, k, info), f"llmitmir login flow {fid}")
    return {"flow_id": fid, "login": info["login"]}


async def _flow_run(hass, m, user_id: str, fid: str, k: dict, info: dict) -> None:
    flow = m.flows[fid]
    try:
        while not CN.flow_expired(flow["started"]):
            await asyncio.sleep(CN.FLOW_INTERVAL)
            if flow.get("status") != "waiting":
                return  # abgebrochen
            try:
                res = await CN.flow_poll(m.session, info["endpoint"], info["token"])
            except (aiohttp.ClientError, asyncio.TimeoutError):
                continue  # kurz nicht erreichbar: weiter warten
            if res:
                st = await m.user_store(user_id)
                cred = await _connect(hass, m, user_id, st, k, res, flow.get("credential_id"), flow.get("name"),
                                      check=True)
                if flow.get("form") is not None:
                    flow["form"]["credential_id"] = cred["id"]
                flow.update(status="done", credential_id=cred["id"])
                break
        else:
            flow["status"] = "expired"
    except Exception as e:  # noqa: BLE001 - die Person soll den Grund sehen
        flow.update(status="error", error=f"{e}"[:300])
    m.emit(user_id, {"type": "connector_flow", "flow_id": fid, "status": flow["status"]})


@command(_t("connector/flow_status") | {vol.Required("flow_id"): str, vol.Optional("cancel"): bool})
async def ws_connector_flow_status(hass, conn, msg, m, user, st):
    flow = m.flows.get(msg["flow_id"])
    if not flow or flow["user"] != user.id:
        raise ValueError("Unbekannte Anmeldung")
    if msg.get("cancel") and flow["status"] == "waiting":
        flow["status"] = "cancelled"
    out = {k: flow.get(k) for k in ("status", "error", "credential_id")}
    c = st.meta["credentials"].get(flow.get("credential_id") or "")
    if c:
        out["credential"] = mask_credential(c, C.secret_fields(c))
    return out


# ---------------------------------------------------------------- Matrix (matrix_auth.py, matrix_client.py)
MATRIX_FLOW_MAX = 30 * 60  # so lange wartet LLMitMir auf die Bestätigung im Browser und die Einrichtung


def _matrix_cred(st, cid: str) -> dict:
    c = st.meta["credentials"].get(cid)
    if not c or c.get("type") != "matrix":
        raise ValueError("Matrix-Zugang nicht gefunden.")
    return c


def _matrix_flow(m, user_id: str, fid: str) -> dict:
    flow = m.matrix.flows.get(fid)
    if not flow or flow["user"] != user_id:
        raise ValueError("Unbekannte Matrix-Anmeldung.")
    return flow


@command(_t("matrix/login_start") | {vol.Required("connector_id"): str, vol.Optional("credential_id"): vol.Any(str, None),
                                     vol.Optional("name"): vol.Any(str, None)})
async def ws_matrix_login_start(hass, conn, msg, m, user, st):
    """Geräte-Anmeldung beginnen: Code und Link für den Browser, im Hintergrund auf die Bestätigung warten."""
    from . import matrix_auth as MA
    from . import matrix_client as MX

    k = _connector(m, msg["connector_id"], user.id)
    if k["login"] != CN.LOGIN_MATRIX:
        raise ValueError("Dieser Konnektor ist kein Matrix-Konnektor.")
    # früh prüfen: ohne die Verschlüsselungspakete soll sich niemand erst im Browser anmelden und Kennwort sowie
    # Sicherheitsschlüssel eingeben, um dann „Unknown error“ zu sehen (Befund 02.12.2026)
    await asyncio.to_thread(MX.require_encryption)
    existing = _connection(st, k, msg.get("credential_id"))
    for fid in [f for f, x in m.matrix.flows.items() if now() - x["started"] > MATRIX_FLOW_MAX and x["status"] != "done"]:
        await m.matrix.drop_flow(fid, m.session)  # liegen gebliebene Anmeldung: Gerät wieder abmelden
    base = MA.homeserver_base(k["fixed"]["url"])
    try:
        meta = await m.matrix.auth_meta(m.session, base)
        client_id = await MA.register(m.session, meta, MA.CLIENT_URI)
        device_id = MA.new_device_id()
        info = await MA.device_start(m.session, meta, client_id, device_id)
    except (aiohttp.ClientError, asyncio.TimeoutError) as e:
        raise ValueError(f"Der Matrix-Server ist nicht erreichbar ({type(e).__name__}).") from e
    fid = new_id("mx")
    m.matrix.flows[fid] = {"user": user.id, "connector_id": k["id"], "credential_id": (existing or {}).get("id"),
                           "name": msg.get("name"), "status": "waiting", "started": now(), "base": base, "meta": meta,
                           "client_id": client_id, "device_id": device_id, "info": info}
    hass.async_create_background_task(_matrix_flow_run(m, user.id, fid), f"llmitmir matrix login {fid}")
    return {"flow_id": fid, "user_code": info["user_code"], "verification_uri": info["verification_uri"],
            "verification_uri_complete": info["verification_uri_complete"], "expires_at": info["expires_at"]}


async def _matrix_flow_run(m, user_id: str, fid: str) -> None:
    from . import matrix_auth as MA
    from . import matrix_client as MX

    flow = m.matrix.flows[fid]
    info = flow["info"]
    interval = info["interval"]
    try:
        while time.time() < info["expires_at"]:
            await asyncio.sleep(interval)
            if flow.get("status") != "waiting":
                return  # abgebrochen
            try:
                tokens = await MA.device_poll(m.session, flow["meta"], flow["client_id"], info["device_code"])
            except MA.Pending as p:
                interval += 5 if p.slow_down else 0
                continue
            except (aiohttp.ClientError, asyncio.TimeoutError):
                continue  # kurz nicht erreichbar: weiter warten
            who = await MX.Api(m.session, flow["base"], tokens["access_token"]).get("/_matrix/client/v3/account/whoami")
            if who.get("device_id") not in (None, flow["device_id"]):
                raise ValueError("Der Server hat ein anderes Gerät angemeldet als angefragt – abgebrochen.")
            flow.update(status="confirmed", tokens=tokens, user_id=str(who.get("user_id") or ""))
            break
        else:
            flow["status"] = "expired"
    except Exception as e:  # noqa: BLE001 - die Person soll den Grund sehen
        flow.update(status="error", error=f"{e}"[:300])
    m.emit(user_id, {"type": "matrix_flow", "flow_id": fid, "status": flow["status"]})


@command(_t("matrix/login_status") | {vol.Required("flow_id"): str, vol.Optional("cancel"): bool})
async def ws_matrix_login_status(hass, conn, msg, m, user, st):
    flow = _matrix_flow(m, user.id, msg["flow_id"])
    if msg.get("cancel") and flow["status"] in ("waiting", "confirmed"):
        await m.matrix.drop_flow(msg["flow_id"], m.session)  # schon bestätigt: Gerät wieder abmelden
        return {"status": "cancelled"}
    # progress: Stand einer laufenden Einrichtung (matrix/setup) – die Oberfläche fragt ihn währenddessen ab
    return {k: flow.get(k) for k in ("status", "error", "user_id", "credential_id", "progress")}


@command(_t("matrix/setup") | {vol.Required("flow_id"): str, vol.Required("passphrase"): str,
                               vol.Required("recovery_key"): str})
async def ws_matrix_setup(hass, conn, msg, m, user, st):
    """Nach der Bestätigung im Browser: Entsperr-Kennwort festlegen, Sicherheitsschlüssel einmal eingeben.

    Legt den Zugang an (oder erneuert eine Verbindung), kreuzsigniert das LLMitMir-Gerät und liest die Schlüsselsicherung
    ein. Der Sicherheitsschlüssel wird nicht gespeichert."""
    from . import matrix_vault as MV

    flow = _matrix_flow(m, user.id, msg["flow_id"])
    if flow["status"] != "confirmed" or not flow.get("tokens"):
        raise ValueError("Die Anmeldung ist noch nicht bestätigt (oder abgelaufen).")
    MV.check_passphrase(msg["passphrase"])
    from . import matrix_auth as MA
    from . import matrix_client as MX

    await asyncio.to_thread(MX.require_encryption)  # vor forget(): die alte Verbindung bleibt, wenn es ohnehin nicht ginge

    if MA.needs_refresh(flow["tokens"]):
        # der Access-Token der Anmeldung gilt nur Minuten – wer erst den Wiederherstellungsschlüssel suchen musste, kommt
        # sonst mit einem abgelaufenen Token hier an (Test mit echtem Server, 30.11.2026)
        flow["tokens"] = await MA.refresh(m.session, flow["meta"], flow["client_id"], flow["tokens"])
    k = _connector(m, flow["connector_id"], user.id)
    creds = st.meta["credentials"]
    existing = creds.get(flow.get("credential_id") or "")
    if existing is not None:
        await m.matrix.forget(user.id, existing, m.session, st.base)  # altes Gerät abmelden, alten Speicher löschen
    name = CN.unique_name(creds, str(flow.get("name") or "").strip()[:80] or (existing or {}).get("name") or k["name"],
                          (existing or {}).get("id"))
    cred = dict(existing or {"id": new_id("k"), "created": now(), "notes": f"Verbunden über den Konnektor „{k['name']}“."},
                name=name, type="matrix", connector_id=k["id"])
    cred["fields"] = {"url": flow["base"], "auth_url": flow["meta"]["issuer"], "user_id": flow["user_id"],
                      "device_id": flow["device_id"], "client_id": flow["client_id"]}
    CN.enforce(cred, k)
    cred.setdefault("rooms", [])

    def progress(step: str, done: int = 0, total: int = 0) -> None:
        flow["progress"] = {"step": step, "done": done, "total": total}  # auch aus dem Hilfs-Thread der Übernahme

    try:
        res = await m.matrix.setup(user.id, cred, m.session, st.base, flow["tokens"], msg["passphrase"],
                                   msg["recovery_key"], progress)
    except (aiohttp.ClientError, asyncio.TimeoutError) as e:
        raise ValueError(f"Der Matrix-Server ist nicht erreichbar ({type(e).__name__}).") from e
    finally:
        flow.pop("progress", None)
    cred.pop("check", None)
    cred["setup_pending"] = True  # bis Räume und Rechte gesetzt sind („Fertig“ im Formular, connector/options)
    cred["updated"] = now()
    creds[cred["id"]] = cred
    await st.async_save_meta()
    flow.update(status="done", tokens=None, credential_id=cred["id"])
    m.emit(user.id, {"type": "meta", "section": "credentials"})
    return {"credential": mask_credential(cred, C.secret_fields(cred)), **res}


@command(_t("matrix/unlock") | {vol.Required("credential_id"): str, vol.Required("passphrase"): str})
async def ws_matrix_unlock(hass, conn, msg, m, user, st):
    c = _matrix_cred(st, msg["credential_id"])
    await m.matrix.unlock(user.id, c, msg["passphrase"])
    m.emit(user.id, {"type": "matrix_lock", "id": c["id"], "unlocked": True})
    hass.async_create_task(_check_one(m, st, user.id, c["id"]))
    return {"unlocked": True}


@command(_t("matrix/lock") | {vol.Required("credential_id"): str})
async def ws_matrix_lock(hass, conn, msg, m, user, st):
    c = _matrix_cred(st, msg["credential_id"])
    await m.matrix.lock(user.id, c["id"])
    m.emit(user.id, {"type": "matrix_lock", "id": c["id"], "unlocked": False})
    return {"unlocked": False}


@command(_t("matrix/status"))
async def ws_matrix_status(hass, conn, msg, m, user, st):
    # left: freigegebene Räume, die das Konto verlassen hat (aus dem letzten Abgleich oder vermerkt bei matrix/rooms)
    return {cid: {"unlocked": m.matrix.unlocked(user.id, cid), "rooms": len(c.get("rooms") or []),
                  "left": sorted(set(m.matrix.left_rooms(user.id, c)) | {r["id"] for r in c.get("rooms") or [] if isinstance(r, dict) and r.get("left")})}
            for cid, c in st.meta["credentials"].items() if c.get("type") == "matrix"}


@command(_t("matrix/rooms") | {vol.Required("credential_id"): str})
async def ws_matrix_rooms(hass, conn, msg, m, user, st):
    """Alle Räume des Kontos zur Auswahl (nur entsperrt): Name, verschlüsselt, Mitglieder, freigegeben ja/nein."""
    c = _matrix_cred(st, msg["credential_id"])
    try:
        client = await m.matrix.client(user.id, c, m.session, st.base, st.async_save_meta)
    except (aiohttp.ClientError, asyncio.TimeoutError) as e:
        raise ValueError(f"Der Matrix-Server ist nicht erreichbar ({type(e).__name__}).") from e
    allowed = {r["id"]: r for r in c.get("rooms") or [] if isinstance(r, dict)}
    rows = [{**r, "allowed": r["id"] in allowed} for r in await m.matrix.room_list(client, m.session)]
    joined = {r["id"] for r in rows}
    # freigegeben, aber nicht mehr Mitglied (verlassen oder gelöscht): zeigen, damit die Person sie abwählen kann
    rows += [{"id": rid, "name": r.get("name") or rid, "alias": r.get("alias") or "", "encrypted": False, "members": 0,
              "direct": False, "allowed": True, "left": True} for rid, r in allowed.items() if rid not in joined]
    # am Zugang vermerken, damit die Karte verlassene Räume auch ohne Abgleich gelb zeigt
    changed = False
    for rid, r in allowed.items():
        if bool(r.get("left")) != (rid not in joined):
            r["left"] = rid not in joined
            changed = True
    if changed:
        await st.async_save_meta()
        m.emit(user.id, {"type": "meta", "section": "credentials"})
    return {"rooms": sorted(rows, key=lambda r: (not r["allowed"], str(r["name"]).casefold()))}


@command(_t("matrix/rooms_save") | {vol.Required("credential_id"): str, vol.Required("rooms"): [str]})
async def ws_matrix_rooms_save(hass, conn, msg, m, user, st):
    """Freigegebene Räume speichern (opt-in). Namen kommen vom Server, solange entsperrt; sonst bleiben die alten."""
    c = _matrix_cred(st, msg["credential_id"])
    wanted = list(dict.fromkeys(str(r).strip() for r in msg["rooms"] if str(r).strip().startswith("!")))[:200]
    old = {r["id"]: r for r in c.get("rooms") or [] if isinstance(r, dict)}
    known = {}
    if m.matrix.unlocked(user.id, c["id"]):
        client = await m.matrix.client(user.id, c, m.session, st.base, st.async_save_meta)
        known = {r["id"]: {"id": r["id"], "name": r["name"], "alias": r["alias"]} for r in await m.matrix.room_list(client, m.session)}
    c["rooms"] = [known.get(rid) or old.get(rid) or {"id": rid, "name": rid} for rid in wanted
                  if rid in known or rid in old]
    c["updated"] = now()
    await st.async_save_meta()
    m.emit(user.id, {"type": "meta", "section": "credentials"})
    return {"rooms": c["rooms"]}


@command(_t("credential/reveal") | {vol.Required("credential_id"): str})
async def ws_cred_reveal(hass, conn, msg, m, user, st):
    c = st.meta["credentials"].get(msg["credential_id"])
    if not c:
        raise ValueError("Zugang nicht gefunden")
    return c


@command(_t("credential/delete") | {vol.Required("credential_id"): str, vol.Optional("via_connector", default=False): bool})
async def ws_cred_delete(hass, conn, msg, m, user, st):
    _guard_connector_item(m, st.meta["credentials"].get(msg["credential_id"]), "Der Zugang", msg["via_connector"])
    await M.delete_credential(m, user.id, st, msg["credential_id"])
    return {"ok": True}


@command(_t("credential/rename") | {vol.Required("credential_id"): str, vol.Required("name"): str,
                                     vol.Optional("via_connector", default=False): bool})
async def ws_cred_rename(hass, conn, msg, m, user, st):
    """Menü ⋯ der Zugangsliste: nur den Namen ändern (nicht über credential/save – der verlangt bei einer Kopie
    ohne Passwort erst ein neues)."""
    old = st.meta["credentials"].get(msg["credential_id"])
    # Verbindungen eines Konnektors (z. B. Matrix) benennt man auf der Seite „Konnektoren“ um (via_connector)
    _guard_connector_item(m, old, "Der Zugang", msg["via_connector"])
    cred = await M.rename_credential(m, user.id, st, msg["credential_id"], msg["name"])
    CR.obj_bump(cred, cred, user.id)
    await st.async_save_meta()
    return mask_credential(cred, C.secret_fields(cred))


@command(_t("credential/duplicate") | {vol.Required("credential_id"): str})
async def ws_cred_duplicate(hass, conn, msg, m, user, st):
    """Menü ⋯ der Zugangsliste: Kopie ohne Geheimnisse; die Oberfläche öffnet sie zum Eintragen des neuen Passworts."""
    _guard_connector_item(m, st.meta["credentials"].get(msg["credential_id"]), "Der Zugang", False)
    cred = await M.duplicate_credential(m, user.id, st, msg["credential_id"], admin=user.is_admin)
    CR.obj_bump(cred, None, user.id)
    await st.async_save_meta()
    return mask_credential(cred, C.secret_fields(cred))


@command(_t("credential/check") | {vol.Required("credential_id"): str})
async def ws_cred_check(hass, conn, msg, m, user, st):
    """Prueft einen Zugang mit einer harmlosen Leseanfrage und merkt sich das Ergebnis (rot in der Liste)."""
    if msg["credential_id"] not in st.meta["credentials"]:
        raise ValueError("Zugang nicht gefunden")
    return await _check_one(m, st, user.id, msg["credential_id"])


@command(_t("credential/hosts") | {vol.Required("credential_id"): str, vol.Required("hosts"): [str]})
async def ws_cred_hosts(hass, conn, msg, m, user, st):
    """Nur die Liste „Erlaubte Server“ eines Zugangs ändern (Einstellungen → Datenschutz & Freigaben → Erlaubte Server).

    Eigener Befehl statt credential/save: Der speichert den ganzen Zugang und würde Felder, die nicht mitgeschickt
    werden (Notiz), leeren. Die Server aus den Adressfeldern gelten immer und stehen hier nicht drin."""
    c = st.meta["credentials"].get(msg["credential_id"])
    if not c:
        raise ValueError("Zugang nicht gefunden")
    if C.is_gwdg(c):
        raise ValueError("Ein GWDG-Exchange-Zugang geht nur an die Server der GWDG – weitere lassen sich nicht erlauben.")
    auto = set(C.auto_hosts(c))
    c["hosts"] = [h for h in C.clean_hosts(msg["hosts"]) if h not in auto]
    c["updated"] = now()
    await st.async_save_meta()
    m.emit(user.id, {"type": "meta", "section": "credentials"})
    return mask_credential(c, C.secret_fields(c))


@command(_t("credential/diagnose") | {vol.Required("credential_id"): str})
async def ws_cred_diagnose(hass, conn, msg, m, user, st):
    """Zeigt, was der Exchange auf die einzelnen Anfragen antwortet – fuer die Fehlersuche."""
    cred = st.meta["credentials"].get(msg["credential_id"])
    if not cred:
        raise ValueError("Zugang nicht gefunden")
    from . import credcheck as CC

    async with aiohttp.ClientSession() as session:
        return await CC.ews_diagnose(session, cred)


@command(_t("credential/check_all"))
async def ws_cred_check_all(hass, conn, msg, m, user, st):
    """Alle Zugaenge pruefen (Knopf „Alle prüfen“ auf der Seite „Plugins → Zugänge“)."""
    ids = list(st.meta["credentials"])
    results = await asyncio.gather(*(_check_one(m, st, user.id, cid) for cid in ids))
    return {"checks": {cid: res for cid, res in zip(ids, results) if res}}


# ---------------------------------------------------------------- tasks
async def _task_for(m, user, task_id: str, need_edit: bool = False) -> tuple[str, Any, dict]:
    """(owner id, owner store, task) of a task this person may see – and change, if need_edit."""
    found = await m.task_owner(user.id, task_id)
    if not found:
        raise ValueError("Aufgabe nicht gefunden")
    owner_id, owner_st, task = found
    rights = m.task_rights(owner_id, task, user.id)
    if need_edit and not rights["edit"]:
        raise PermissionError("Diese Aufgabe gehört jemand anderem – du darfst sie nur ansehen.")
    return owner_id, owner_st, task


@command(_t("task/save") | {vol.Required("task"): dict, vol.Optional("base"): vol.Any(None, int), vol.Optional("confirmed"): bool})
async def ws_task_save(hass, conn, msg, m, user, st):
    # Die Verknüpfung mit einem zentralen Skill entsteht nur im Einrichtungs-Chat eines Vorschlags (skillcheck.py)
    t = {k: v for k, v in msg["task"].items() if k != "central_skill_id"}
    owner_id, owner_st, old = user.id, st, None
    if t.get("id"):
        owner_id, owner_st, old = await _task_for(m, user, t["id"], need_edit=True)
    if RTK.is_role_task(old):
        raise PermissionError(RTK.locked_error(old))  # nur die Zugänge: task/role_credentials
    await _autosave_guard(hass, user, old, msg, "task", [])  # Version; heikle Änderungen erst nach den Rechten (unten)
    editor = old is not None and owner_id != user.id
    if not editor:
        ext = m.external_view(user.id)
        tm = t.get("model") or ""
        if MF.gesperrt(m.config.data, tm):  # nicht freigegeben (modellfreigabe.py)
            if tm != ((old or {}).get("model") or ""):
                raise ValueError(MF.sperre(m, user.id, tm))
            tm = ""  # schon vorher eingestellt: Der Rest lässt sich speichern, der Lauf lehnt ab
        if (t.get("external_fallback") or PV.is_external(tm)) and not (ext["has_access"] and ext["consent"]):
            raise ValueError("Für externe Modelle braucht es eine Freigabe durch den Admin und deine Zustimmung (Einstellungen → Modelle → Externe Modelle).")
        if m.is_external(tm) and not ext["consent"]:
            raise ValueError("Für externe Modelle fehlt noch deine Zustimmung (Einstellungen → Modelle → Externe Modelle).")
        if m.is_external(tm) and not m.may_use_model(user.id, tm):
            raise ValueError("Dieses Modell ist für dich nicht freigegeben.")
    new_prompt = False
    if editor:
        # Jemand, mit dem die Aufgabe geteilt ist (taskedit.py): Name, Zeitplan, Benachrichtigung sofort; ein neuer
        # Auftrag erst nach Bestätigung; womit die Aufgabe läuft (Freigaben, Werkzeuge, Modell …) nie.
        changed = [k for k in TE.owner_only_changes(old, t) if k != "share"]
        if changed:
            raise PermissionError(TE.owner_only_error(changed))
        t = {k: v for k, v in t.items() if k != "share"}
        t.update({k: old.get(k) for k in TE.OWNER_ONLY if k != "share"})
        new_prompt = old.get("origin") != ORIGIN_DASHBOARD and TE.prompt_changed(old, t)
    if old is not None and old.get("origin") == ORIGIN_DASHBOARD:
        # a tile's task: the prompt is the tile's description, the sharing is the tile's – the rest may change here
        from homeassistant.util import dt as dt_util

        t = dict(t, prompt=old.get("prompt") or "", share=None)
        DB.check_interval(t.get("schedule") or old.get("schedule") or {}, dt_util.now())
        if t.get("enabled") and old.get("paused") == "unplaced":
            raise ValueError("Die Kachel liegt auf keinem Dashboard – platziere sie, dann läuft die Aufgabe wieder.")
    await _autosave_guard(hass, user, None, msg, "task", CR.task_sensitive(old, t))
    task = await M.save_task(m, owner_id, owner_st, t)
    CR.obj_bump(task, old, user.id)
    await owner_st.async_save_meta()
    if new_prompt:
        task["pending_approval"] = TE.pending(old, user.id, now())
        await owner_st.async_save_meta()
        await m.tell_owner_pending(owner_id, task, user.id)
    elif not editor and task.pop("pending_approval", None) is not None:
        await owner_st.async_save_meta()  # wer die Aufgabe besitzt und speichert, hat den neuen Auftrag gesehen
    if task.get("origin") == ORIGIN_DASHBOARD:
        await m.boards.emit_boards([owner_id])
        return m.boards.tile_task_row(owner_st, task)
    m.emit_task(owner_id, task)
    names = await _names(m, [owner_id, *SH.users(task.get("share")), (task.get("pending_approval") or {}).get("by")])
    return _task_view(m, user.id, task, owner_id, names, await _run_chats(owner_st, task))


@command(_t("task/suggestion_chat") | {vol.Required("skill_id"): str})
async def ws_task_suggestion_chat(hass, conn, msg, m, user, st):
    """Vorgeschlagene Aufgabe einrichten: eigener Chat, in dem das Modell Schritt für Schritt durch die Einrichtung führt
    und die Aufgabe am Ende mit `task_save` anlegt (die Person bestätigt die Änderungskarte)."""
    found = SK.suggestion_of(m.config.data, msg["skill_id"])
    if not found:
        raise ValueError("Diesen Vorschlag gibt es nicht mehr.")
    _skill, sug = found
    chat = await m.create_chat(user.id, KIND_CHAT, None, None)
    chat["task_setup"] = {"skill_id": msg["skill_id"]}
    chat["title"] = f"Einrichtung: {sug['title']}"[:100]
    await st.async_save_chat(chat)
    m.emit(user.id, {"type": "chat", "chat": st.chat_summary(chat)})
    await m.send(user, chat["id"], I18N.tr(f"Ich möchte die vorgeschlagene Aufgabe „{sug['title']}“ einrichten.", m.lang(user.id)))
    return st.chat_summary(chat)


@command(_t("task/suggestion_hide") | {vol.Required("skill_id"): str, vol.Optional("hidden", default=True): bool})
async def ws_task_suggestion_hide(hass, conn, msg, m, user, st):
    """Einen Vorschlag unter „Geplant“ ausblenden (oder wieder zeigen) – nur für diese Person."""
    hidden = [x for x in st.meta["settings"].get("hidden_suggestions") or [] if x != msg["skill_id"]]
    if msg["hidden"]:
        hidden.append(msg["skill_id"])
    st.meta["settings"]["hidden_suggestions"] = hidden[-100:]
    await st.async_save_meta()
    m.emit(user.id, {"type": "meta", "section": "tasks"})
    return {"hidden": msg["hidden"]}


@command(_t("task/approve") | {vol.Required("task_id"): str, vol.Required("approve"): bool})
async def ws_task_approve(hass, conn, msg, m, user, st):
    """Einen von jemand anderem geänderten Auftrag bestätigen (die Aufgabe läuft wieder) oder verwerfen."""
    owner_id, owner_st, task = await _task_for(m, user, msg["task_id"])
    if owner_id != user.id:
        raise PermissionError("Bestätigen kann nur, wem die Aufgabe gehört.")
    pend = task.pop("pending_approval", None)
    if not pend:
        raise ValueError("Es wartet keine Änderung auf Bestätigung.")
    if not msg["approve"]:
        task["prompt"] = pend.get("prompt_before") or task.get("prompt") or ""
        if task.get("origin") == ORIGIN_DASHBOARD and m.boards:
            await m.boards.restore_description(owner_id, task, pend)
    task["updated"] = now()
    await owner_st.async_save_meta()
    if task.get("origin") == ORIGIN_DASHBOARD and m.boards:
        await m.boards.emit_boards(await m.boards.audience(owner_id, (owner_st.meta["tiles"].get(task.get("tile_id") or "") or {}).get("share")))
        return m.boards.tile_task_row(owner_st, task)
    m.emit_task(owner_id, task)
    names = await _names(m, [owner_id, *SH.users(task.get("share")), (task.get("pending_approval") or {}).get("by")])
    return _task_view(m, user.id, task, owner_id, names, await _run_chats(owner_st, task))


@command(_t("task/delete") | {vol.Required("task_id"): str})
async def ws_task_delete(hass, conn, msg, m, user, st):
    owner_id, owner_st, _task = await _task_for(m, user, msg["task_id"], need_edit=True)
    if owner_id != user.id:
        raise PermissionError("Nur wer die Aufgabe angelegt hat, kann sie löschen.")
    if _task.get("origin") == ORIGIN_DASHBOARD:
        raise ValueError("Diese Aufgabe gehört zu einer Kachel – lösche die Kachel (Dashboards → Bearbeiten).")
    await M.delete_task(m, owner_id, owner_st, msg["task_id"])
    return {"ok": True}


@command(_t("task/run_now") | {vol.Required("task_id"): str})
async def ws_task_run(hass, conn, msg, m, user, st):
    owner_id, _owner_st, _task = await _task_for(m, user, msg["task_id"], need_edit=True)
    if _task.get("pending_approval"):
        raise PermissionError("Der Auftrag wurde geändert und wartet auf die Bestätigung der Eigentümerin bzw. des "
                              "Eigentümers – vorher läuft die Aufgabe nicht.")
    if _task.get("origin") == ORIGIN_DASHBOARD:
        return {"position": await m.boards.run_now(user, owner_id, _task.get("tile_id") or "")}
    if RTK.is_role_task(_task) and _task.get("setup_missing"):
        raise ValueError("Diese Pflichtaufgabe braucht erst einen eigenen Zugang: " + ", ".join(
            C.TYPES.get(t, {}).get("label", t) for t in _task["setup_missing"]) + ".")
    pos = m.scheduler.enqueue(owner_id, msg["task_id"], "manuell")
    if owner_id != user.id:
        # The run belongs to the owner, but the person who started it should see it in their queue
        m.emit(user.id, {"type": "tasks_queue", "queue": m.scheduler.queue_info(user.id)})
    return {"position": pos}


@command(_t("task/runs") | {vol.Required("task_id"): str})
async def ws_task_runs(hass, conn, msg, m, user, st):
    """The last runs of a task (short chat records) – loaded when a tile's task is opened in „Geplant“."""
    _owner_id, owner_st, task = await _task_for(m, user, msg["task_id"])
    return {"runs": await _run_chats(owner_st, task)}


# ---------------------------------------------------------------- dashboards and tiles (boards.py)
def _keyed(msg: dict) -> tuple[str, str]:
    return DB.split_key(msg["key"])


@command(_t("dashboards/list"))
async def ws_dashboards_list(hass, conn, msg, m, user, st):
    return await m.boards.view(user)


@command(_t("dashboard/save") | {vol.Required("dashboard"): dict})
async def ws_dashboard_save(hass, conn, msg, m, user, st):
    return await m.boards.save_dashboard(user, msg["dashboard"])


@command(_t("dashboard/delete") | {vol.Required("key"): str})
async def ws_dashboard_delete(hass, conn, msg, m, user, st):
    owner, did = _keyed(msg)
    await m.boards.delete_dashboard(user, owner, did)
    return {"ok": True}


@command(_t("dashboard/share") | {vol.Required("key"): str, vol.Required("users"): [dict], vol.Optional("all"): vol.Any(None, dict)})
async def ws_dashboard_share(hass, conn, msg, m, user, st):
    owner, did = _keyed(msg)
    return await m.boards.share(user, "dashboard", owner, did, msg["users"], msg.get("all", "keep") if "all" in msg else "keep")


@command(_t("dashboard/place") | {vol.Required("key"): str, vol.Required("tile"): str})
async def ws_dashboard_place(hass, conn, msg, m, user, st):
    owner, did = _keyed(msg)
    tile_owner, tid = DB.split_key(msg["tile"])
    tile = await m.boards.tile(tile_owner, tid)
    if not tile or not m.boards.rights(tile_owner, tile, user.id)["view"]:
        raise PermissionError("Diese Kachel ist nicht für dich freigegeben.")
    return await m.boards.place(user, owner, did, tile_owner, tid)


@command(_t("tile/save") | {vol.Required("tile"): dict, vol.Optional("place"): vol.Any(None, str)})
async def ws_tile_save(hass, conn, msg, m, user, st):
    place = None
    if msg.get("place"):
        po, pd = DB.split_key(msg["place"])
        d = await m.boards.dashboard(po, pd)
        if not d or not m.boards.rights(po, d, user.id)["edit"]:
            raise PermissionError("Auf diesem Dashboard darfst du nichts ändern.")
        place = {"owner": po, "id": pd}
    return await m.boards.save_tile(user, msg["tile"], place)


@command(_t("tile/delete") | {vol.Required("key"): str})
async def ws_tile_delete(hass, conn, msg, m, user, st):
    owner, tid = _keyed(msg)
    await m.boards.delete_tile(user, owner, tid)
    return {"ok": True}


@command(_t("tile/share") | {vol.Required("key"): str, vol.Required("users"): [dict], vol.Optional("all"): vol.Any(None, dict)})
async def ws_tile_share(hass, conn, msg, m, user, st):
    owner, tid = _keyed(msg)
    return await m.boards.share(user, "tile", owner, tid, msg["users"], msg.get("all") if "all" in msg else "keep")


@command(_t("tile/notify") | {vol.Required("key"): str, vol.Required("on"): bool})
async def ws_tile_notify(hass, conn, msg, m, user, st):
    owner, tid = _keyed(msg)
    await m.boards.set_notify(user, owner, tid, msg["on"])
    return {"ok": True}


@command(_t("tile/data") | {vol.Required("keys"): [str]})
async def ws_tile_data(hass, conn, msg, m, user, st):
    """The last records of tiles this person may see (key -> record; missing or not visible: left out)."""
    from .boards import public_record

    out = {}
    for k in msg["keys"][:200]:
        try:
            owner, tid = DB.split_key(k)
        except ValueError:
            continue
        tile = await m.boards.tile(owner, tid)
        if tile and m.boards.rights(owner, tile, user.id)["view"]:
            out[k] = public_record(await m.boards.record(owner, tid))
    return {"records": out}


@command(_t("tile/run") | {vol.Required("key"): str})
async def ws_tile_run(hass, conn, msg, m, user, st):
    owner, tid = _keyed(msg)
    return {"position": await m.boards.run_now(user, owner, tid)}


@command(_t("tile/clear") | {vol.Required("key"): str})
async def ws_tile_clear(hass, conn, msg, m, user, st):
    owner, tid = _keyed(msg)
    await m.boards.clear_data(user, owner, tid)
    return {"ok": True}


@command(_t("task/share") | {vol.Required("task_id"): str, vol.Required("users"): [dict]})
async def ws_task_share(hass, conn, msg, m, user, st):
    """Who else sees the task, who may change it and who gets a notification of their own (owner only)."""
    owner_id, owner_st, task = await _task_for(m, user, msg["task_id"])
    if owner_id != user.id:
        raise PermissionError("Wer mit wem teilt, entscheidet nur, wem die Aufgabe gehört.")
    if RTK.is_role_task(task):
        raise PermissionError(RTK.locked_error(task))
    allowed = {u.id for u in await _users(hass) if m.allowed(u)}
    users = SH.clean(msg["users"])
    unknown = [uid for uid in users if uid not in allowed]
    if unknown:
        raise ValueError("Diese Person darf LLMitMir nicht nutzen: " + ", ".join(unknown))
    task["share"] = {"users": users}
    task["updated"] = now()
    owner_st.meta["tasks"][task["id"]] = task
    await owner_st.async_save_meta()
    m.emit_task(owner_id, task)
    names = await _names(m, [owner_id, *users])
    return _task_view(m, user.id, task, owner_id, names, await _run_chats(owner_st, task))


@command(_t("task/role_credentials") | {vol.Required("task_id"): str, vol.Required("credentials"): [str]})
async def ws_task_role_credentials(hass, conn, msg, m, user, st):
    """Das Einzige, was eine Person an einer Pflichtaufgabe ändert: welche eigenen Zugänge sie nutzt (roletasks.py).
    Der Admin sieht die Zugänge der Personen nicht – deshalb ordnet die Person sie selbst zu."""
    task = st.meta["tasks"].get(msg["task_id"])
    if not RTK.is_role_task(task):
        raise ValueError("Das ist keine Pflichtaufgabe.")
    defn = RTK.by_id(m.role_defs(), task.get("role_task_id"))
    if defn is None:
        raise ValueError("Diese Pflichtaufgabe gibt es nicht mehr.")
    ids = P.clean_cred_allow(msg["credentials"], st.meta["credentials"])
    RTK.set_creds(task, defn, ids, st.meta["credentials"])
    task["updated"] = now()
    m.scheduler.plan(user.id, task)
    await st.async_save_meta()
    m.emit_task(user.id, task)
    return _task_view(m, user.id, task, user.id, await _names(m, [user.id]), await _run_chats(st, task))


@command(_t("org/mine"))
async def ws_org_mine(hass, conn, msg, m, user, st):
    """Organisation aus Sicht der Person: Einheit, Leitungen, wohin sie berichtet, Rollen und ihre Vorgaben."""
    return await _org_mine(m, user)


@command(_t("task/people"))
async def ws_task_people(hass, conn, msg, m, user, st):
    """Everybody who may use LLMitMir – the people a task can be shared with (never the own person)."""
    out = []
    for u in await _users(hass):
        if u.id == user.id or not m.allowed(u):
            continue
        out.append({"id": u.id, "name": u.name})
    return {"people": sorted(out, key=lambda x: x["name"].casefold())}


@command(_t("task/preview") | {vol.Required("schedule"): dict})
async def ws_task_preview(hass, conn, msg, m, user, st):
    from homeassistant.util import dt as dt_util

    out, t = [], dt_util.now()
    for _ in range(5):
        n = next_run(msg["schedule"], t)
        if not n:
            break
        out.append(n.isoformat())
        t = n
    return {"next": out, "text": describe(msg["schedule"]), "cron": schedule_to_cron(msg["schedule"])}


# ---------------------------------------------------------------- settings / usage / misc
@command(_t("settings/save") | {vol.Required("settings"): dict, vol.Optional("base"): vol.Any(None, int), vol.Optional("confirmed"): bool})
async def ws_settings_save(hass, conn, msg, m, user, st):
    s = msg["settings"]
    cur = st.meta["settings"]
    await _autosave_guard(hass, user, cur, msg, "settings", CR.settings_sensitive(cur, s))
    before = _settings_snapshot(st)
    for k in ("model_chat", "model_agent", "model_sub"):
        if m.is_external(s.get(k) or ""):
            raise ValueError("Externe Modelle lassen sich nicht als Standard festlegen – nur im Chat oder bei einer Aufgabe auswählen.")
    for k in ("model_chat", "model_agent", "model_sub", "permissions", "chat_tools", "show_reasoning", "send_on_enter"):
        if k in s:
            cur[k] = s[k]
    if "skills_auto" in s:
        # Skills, die in jedem neuen Chat geladen sind (Einstellungen → Plugins → Skills, ADR-0022)
        cur["skills_auto"] = SA.clean_ids(s["skills_auto"], st.meta["skills"])
    if "switch_quiet" in s:
        # Modellwechsel: „Nicht mehr nachfragen“ für den Hinweis auf viele Tokens bei kostenlosen Modellen (modelswitch.py)
        cur["switch_quiet"] = bool(s["switch_quiet"])
    if "usage_absolute" in s:
        # Limits zeigt das Panel als Prozent; auf Wunsch zusätzlich mit genauen Zahlen (Anfragen, Tokens, Euro)
        cur["usage_absolute"] = bool(s["usage_absolute"])
    if "voice_name" in s:
        # Rufname im Gespräch: darauf hört der Roboter, wenn länger nichts gesagt wurde
        cur["voice_name"] = VO.clean_name(s["voice_name"])
    if "retention_days" in s:
        # Lebensdauer der Chats und Coworks außerhalb von Projekten (0 = unbegrenzt)
        cur["retention_days"] = RT.clean_days(s["retention_days"])
    if "automode_new" in s:
        # Auto-Modus (ADR 0012): neue Coworks starten im Auto-Modus – nur mit Freigabe des Admins
        if s["automode_new"] and not m.automode_allowed(user.id):
            raise ValueError("Der Auto-Modus ist für dich nicht freigegeben.")
        cur["automode_new"] = bool(s["automode_new"])
    if "sub_mode" in s:
        # Teilaufgaben: aus, nur auf Wunsch oder automatisch (leer = Standard der Ansicht)
        if s["sub_mode"] not in (None, "", *SC.MODES):
            raise ValueError("Ungültige Einstellung für Teilaufgaben")
        cur["sub_mode"] = s["sub_mode"] or None
    if "permission_push" in s:
        # Wartende Freigaben aufs Handy melden, wenn kein Panel verbunden ist (Standard: an)
        cur["permission_push"] = bool(s["permission_push"])
    if "style_learn" in s:
        # Schreibstil aus Korrekturen lernen (styleprofile.py, Standard: an)
        cur["style_learn"] = bool(s["style_learn"])
    if "permission_timeout_min" in s:
        # 0 = ohne Antwort eine Stunde warten und dann ablehnen; sonst nach so vielen Minuten ohne die Aktion weitermachen
        try:
            mins = int(s["permission_timeout_min"] or 0)
        except (TypeError, ValueError):
            raise ValueError("Wartezeit muss eine Zahl in Minuten sein") from None
        cur["permission_timeout_min"] = max(0, min(mins, 1440))
    if "inbox_mode" in s:
        # Benachrichtigungen auf der Startseite: automatisch, immer oder aus
        cur["inbox_mode"] = IB.clean_mode(s["inbox_mode"])
    if "inbox_minutes" in s:
        # Anzeigedauer in Minuten, 0 = bleibt stehen, bis die Person sie entfernt
        cur["inbox_minutes"] = IB.clean_minutes(s["inbox_minutes"])
    if "inbox_muted" in s:
        cur["inbox_muted"] = [str(c) for c in (s["inbox_muted"] or []) if c][:200]
    if "notify_device" in s:
        # Only a device that belongs to this person – the link is set in Home Assistant (or by an admin)
        key = str(s["notify_device"] or "")
        own = ND.for_user(await _devices(hass, m), user.id)
        if key and not any(d["key"] == key for d in own):
            raise ValueError("Dieses Gerät gehört nicht zu deinem Benutzer")
        cur["notify_device"] = key
        cur.pop("notify_service", None)  # replaced by the device choice
    if "own_key" in s and s["own_key"] != MASK:
        cur["own_key"] = str(s["own_key"]).strip()
    if "own_task_key" in s and s["own_task_key"] != MASK:
        cur["own_task_key"] = str(s["own_task_key"]).strip()
    if "task_key_choice" in s:
        choice = s["task_key_choice"] or "same"
        if choice not in TASK_KEY_CHOICES:
            raise ValueError("Ungültige Auswahl für den Aufgaben-Schlüssel")
        allowed = m.task_key_info(user.id, st)["allowed"]
        if choice not in allowed:
            raise ValueError("Diese Auswahl ist nicht möglich – der Admin legt fest, welche Schlüssel geplante Aufgaben "
                             "nutzen dürfen")
        if choice == "own" and not cur.get("own_task_key") and choice != m.task_key_info(user.id, st)["choice"]:
            # Nur beim Wechsel auf "eigener Schluessel" verlangen. Wer im Modus "eigene Schluessel
            # verpflichtend" noch keinen hat, kann trotzdem speichern – die Oberflaeche warnt dann.
            raise ValueError("Bitte einen Schlüssel für geplante Aufgaben eintragen")
        if choice == "shared" and choice != cur.get("task_key_choice") and not m.config.data.get("shared_task_key"):
            raise ValueError("Es gibt keinen zentralen Aufgaben-Schlüssel – bitte den Admin fragen")
        cur["task_key_choice"] = choice
    if "view" in s:
        if s["view"] not in V.VIEWS:
            raise ValueError("Ungültige Ansicht")
        cur_view = m.view(user.id)
        if cur_view["locked"] and s["view"] != cur_view["view"]:
            raise ValueError("Die Ansicht legt der Admin fest")
        cur["view"] = s["view"]
    if "memory" in s:
        st.meta["memory"] = str(s["memory"])[:20000]
    if "language" in s:
        # Sprache der Oberfläche: „auto“ folgt dem Profil in Home Assistant (i18n.py)
        cur["language"] = I18N.clean_choice(s["language"])
    if "speech_lang" in s:
        # Sprache beim Sprechen: eigene Wahl, unabhängig von der Oberfläche; „auto“ = selbst erkennen
        cur["speech_lang"] = I18N.clean_speech(s["speech_lang"])
    if "ui_lang" in s:
        # die Sprache, die das Panel tatsächlich zeigt – für Push-Nachrichten, Sprachausgabe und den Systemprompt
        ui = I18N.clean_ui(s["ui_lang"])
        if ui:
            cur["ui_lang"] = ui
    if _settings_snapshot(st) != before:  # nur echte Änderungen zählen (nicht die Sprache, die das Panel meldet)
        CR.obj_bump(cur, cur, user.id)
    await st.async_save_meta()
    m.emit(user.id, {"type": "usage", "usage": m.usage_snapshot(user.id)})
    return {"ok": True, "rev": int(cur.get("rev") or 0)}


def _settings_snapshot(st) -> str:
    import json

    s = {k: v for k, v in st.meta["settings"].items() if k not in ("rev", "changed_by", "ui_lang")}
    return json.dumps([s, st.meta.get("memory") or ""], sort_keys=True, default=str)


@command(_t("usage/history"))
async def ws_usage_history(hass, conn, msg, m, user, st):
    tk = m.task_key_info(user.id, st)["key"]
    # je Modell für die Seite „Nutzung“: nur die eigenen Zähler der Person (usagemodels.py)
    by_model = UM.ranges(st.meta["usage"], (m.billing.ledger or {}).get(user.id))
    return {"days": st.meta["usage"], "snapshot": m.usage_snapshot(user.id), "by_model": by_model,
            "task_key_days": m.task_key_usage(tk)["days"] if tk else [],
            "external": {"months": PR.months(m.billing.ledger, user.id, 12), "days": PR.days(m.billing.ledger, user.id),
                         "names": {x["key"]: x["name"] for x in m.ext_models()}}}


@command(_t("external/consent") | {vol.Required("accept"): bool})
async def ws_external_consent(hass, conn, msg, m, user, st):
    """The person read the explanation about external models and agrees (or takes it back)."""
    if msg["accept"]:
        st.meta["settings"]["external_consent"] = now()
    else:
        st.meta["settings"].pop("external_consent", None)
        for t in st.meta["tasks"].values():  # without consent no task may move there either
            t["external_fallback"] = False
    await st.async_save_meta()
    m.emit(user.id, {"type": "usage", "usage": m.usage_snapshot(user.id)})
    m.emit_models()
    return {"ok": True, "external": m.external_view(user.id)}


async def _devices(hass, m) -> list[dict]:
    """All push devices with the person they belong to (Home Assistant's link, corrected by admins)."""
    return ND.apply_links(await ND.async_devices(hass), m.config.data.get("notify_devices"))


@command(_t("notify_devices"))
async def ws_notify_devices(hass, conn, msg, m, user, st):
    """The devices of this person only – names as people know them, never identifiers."""
    own = ND.for_user(await _devices(hass, m), user.id)
    chosen = ND.resolve(own, user.id, st.meta["settings"])
    return {"devices": [{"key": d["key"], "name": d["name"], "available": d["available"]} for d in own],
            "selected": chosen["key"] if chosen else ""}


@command(_t("import/token"))
async def ws_import_token(hass, conn, msg, m, user, st):
    tok = secrets.token_urlsafe(24)
    st.meta["import_tokens"] = {k: v for k, v in st.meta["import_tokens"].items() if v.get("expires", 0) > time.time()}
    st.meta["import_tokens"][tok] = {"expires": time.time() + 24 * 3600, "created": now()}
    await st.async_save_meta()
    hass.data[DOMAIN]["import_tokens"][tok] = user.id
    return {"token": tok, "path": f"/api/llmitmir/import/{tok}", "expires": st.meta["import_tokens"][tok]["expires"]}


# ---------------------------------------------------------------- admin
def _admin_view(m, users, devices: list[dict] | None = None) -> dict:
    cfg = m.config.data
    usage = {}
    for u in users:
        st = m.users.get(u.id)
        usage[u.id] = st.usage_today() if st else None
    return {
        "provider": cfg.get("provider"),
        "presets": {k: {"name": v["name"], "base_url": v["base_url"], "hint": v["hint"],
                        "transcription_model": v["transcription_model"]} for k, v in PRESETS.items()},
        "key_mode": cfg.get("key_mode"), "key_modes": list(KEY_MODES),
        "shared_key": MASK if cfg.get("shared_key") else "",
        "user_keys": {uid: MASK for uid, k in (cfg.get("user_keys") or {}).items() if k},
        "task_key_mode": cfg.get("task_key_mode"), "task_key_modes": list(TASK_KEY_MODES),
        "shared_task_key": MASK if cfg.get("shared_task_key") else "",
        "task_usage": _task_usage_view(m),
        "allowed_users": cfg.get("allowed_users") or [],
        "quota_default": cfg.get("quota_default"), "quota_users": cfg.get("quota_users") or {},
        "models": cfg.get("models"), "known_context": KNOWN_CONTEXT,
        "learned_context": CL.view((cfg.get("models") or {}).get("context_learned"), time.time()), "models_live": m.models_for_users(all_known=True),
        "auto_models": {r: MS.pick(m.live_models(), r) or "" for r in MS.ROLES},
        "automode": AM.clean_cfg(cfg.get("automode")),
        "search": WSR.view(cfg.get("search")),
        "search_index": _search_index(m).stats(),
        "backgrounds": {"limit": _bg_limit(m)},
        "ctx_monitor": m.ctx_monitor(),
        "speech": {"enabled": SP.enabled(cfg), "installed": SP.available()},
        "messages": MSG.clean_config(cfg.get("messages")),
        "werkbank": {"url": (cfg.get("werkbank") or {}).get("url", ""), "token": MASK if (cfg.get("werkbank") or {}).get("token") else ""},
        "users": [{"id": u.id, "name": u.name, "is_admin": u.is_admin, "is_active": u.is_active,
                   "view": (m.users[u.id].meta["settings"].get("view") if u.id in m.users else None),
                   "has_own_task_key": bool(u.id in m.users and m.users[u.id].meta["settings"].get("own_task_key")),
                   "has_own_key": bool(u.id in m.users and m.users[u.id].meta["settings"].get("own_key"))} for u in users],
        "views": V.clean(cfg.get("views")),
        "notify_devices": [{"key": d["key"], "name": d["name"], "service": d["service"], "entity_id": d["entity_id"],
                            "user_id": d["user_id"], "source": d["source"], "available": d["available"],
                            "linked_by_admin": bool(d.get("linked_by_admin"))} for d in (devices or [])],
        "notify_overrides": (cfg.get("notify_devices") or {}).get("overrides") or {},
        "usage_today": usage,
        "key_limits": {"shared": m.provider.key_state(cfg["shared_key"]).snapshot()} if cfg.get("shared_key") else {},
        "providers": [_provider_view(m, p) for p in m.providers()],
        "provider_info": PV.INFO,
        "ext_models": [{k: v for k, v in x.items()} for x in m.ext_models()],
        # Modellgruppen (modelgroups.py): ohne „seen“ – das pflegt nur der Server
        "model_groups": {k: v for k, v in MG.clean(cfg.get(MG.KEY)).items() if k != "seen"},
        # Effort-Stufen je Modell für den Standard im Modell-Popup (effort.py); leer = Modell kennt keinen Effort
        "effort_levels": {x["key"]: m.effort_levels(x["key"]) for x in m.group_catalog()},
        "list_prices": PR.KNOWN_USD,
        "model_access": cfg.get("model_access") or {},
        # Wirksame Klasse lokal/extern/unklar (modellzulassung.py): danach richtet sich die Freigabe je Person (may_use_model).
        # Eigenes Feld: ``external`` in ``models`` bleibt die Angabe des Anbieters
        "model_klassen": {x["id"]: m.modellklasse(x["id"]) for x in (cfg.get("models") or {}).get("known") or [] if x.get("id")},
        "billing": {k: (cfg.get("billing") or {}).get(k) for k in ("usd_eur", "prices", "limits", "limit_default", "fallback_model")},
        "costs": {u.id: {"months": PR.months(m.billing.ledger, u.id, 12), "limit": m.ext_limit(u.id)} for u in users},
        "sdk": claude_available(),
        "code": CE.clean_config(cfg.get("code")),   # Admin → Code (codeenv.py)
        "subchats": m.sub_config() | {"code_defaults": m.sub_defaults, "ranges": SC.LIMIT_RANGE,
                                      "neigung_names": list(SC.NEIGUNG)},
        "dashboards": {"tile_budget": (cfg.get("dashboards") or {}).get("tile_budget", TILE_RUN_BUDGET),
                       "tile_parallel": m.boards.parallel() if m.boards else 1},
        "audit": {"retention_days": m.audit_retention(), "export": AX.view((cfg.get("audit") or {}).get("export") or {}),
                  "export_state": m.export_state},
        "credentials_policy": {"allow_central": M.allow_central(m), "free_credentials": CN.free_allowed(cfg),
                               "lock_chats": DL.enabled(cfg)},
        "idm": IDM.view(cfg.get("idm") or {}),
        # Auto-Save: Stand je Bereich, den die Oberfläche beim Speichern als „base“ zurückschickt (configrev.py)
        "revisions": {k: CR.rev(cfg.get(CR.REVISIONS), k) for k in (cfg.get(CR.REVISIONS) or {})},
        "auth_providers": sorted({p.type for p in m.hass.auth.auth_providers}),
        "connectors": cfg.get("connectors") or [],
        # zentrale Skills und Skill-Richtlinien (skillcheck.py) – nur in dieser Admin-Ansicht sichtbar
        "central_skills": cfg.get("central_skills") or [], "skill_policies": cfg.get("skill_policies") or [],
        "skill_presets": SK.PRESETS,
        "cred_scopes": _cred_scopes(m, users),
        # Rollen & Teams (org.py) und Pflichtaufgaben (roletasks.py) – Bereiche „org“ und „role_tasks“ von admin/save
        "org": m.org(), "role_tasks": m.role_defs(), "org_info": _org_info(m, users),
    }


def _cred_scopes(m, users) -> dict:
    """Je Person: wie viele Zugänge welcher Art sie hat (geladene Personen) – für den Überblick des Admins."""
    out = {}
    for u in users:
        st = m.users.get(u.id)
        if not st:
            continue
        counts = {s: 0 for s in P.SCOPES} | {"none": 0}
        for c in st.meta["credentials"].values():
            counts[c.get("scope") if c.get("scope") in P.SCOPES else "none"] += 1
        if any(counts.values()):
            out[u.id] = counts
    return out


def _provider_view(m, p: dict) -> dict:
    out = {k: v for k, v in p.items() if k != "key"}
    if p["id"] != PV.MAIN:
        out["key"] = MASK if p.get("key") else ""
        out["state"] = m.ext_state(p["id"])
    return out


def _task_usage_view(m) -> dict:
    """Usage of all scheduled tasks on the central task key and on the shared normal key."""
    cfg = m.config.data
    out = {}
    for name, key in (("central", cfg.get("shared_task_key")), ("shared", cfg.get("shared_key"))):
        if key and (name == "central" or cfg.get("key_mode") == KEY_SHARED):
            out[name] = m.task_key_usage(key) | {"limits": m.provider.key_state(key).snapshot()}
    return out


async def _users(hass):
    return [u for u in await hass.auth.async_get_users() if not u.system_generated]


@command(_t("admin/get"), admin=True)
async def ws_admin_get(hass, conn, msg, m, user, st):
    return _admin_view(m, await _users(hass), await _devices(hass, m))


@command(_t("transcribe/check") | {vol.Optional("chat"): str, vol.Optional("projekt"): str, vol.Optional("neu"): bool,
                                    vol.Optional("zugaenge"): [str], vol.Optional("gespraech"): bool})
async def ws_transcribe_check(hass, conn, msg, m, user, st):
    """Vor der Aufnahme: Darf hier gesprochen werden? Dieselbe Prüfung wie beim Abschreiben (http.TranscribeView)."""
    chat, zusatz, bekannt = await MF.ort(m, st, msg.get("chat") or "", msg.get("projekt") or "", bool(msg.get("neu")),
                                         msg.get("zugaenge") or [], bool(msg.get("gespraech")))
    return {"grund": MF.sprache_grund(m, user.id, st, chat, zusatz, bekannt, notieren=False) or ""}


@command(_t("admin/save") | {vol.Required("config"): dict, vol.Optional("base"): dict, vol.Optional("confirmed"): bool,
                              vol.Optional("undo"): bool}, admin=True)
async def ws_admin_save(hass, conn, msg, m, user, st):
    c = msg["config"]
    cfg = m.config.data
    # Auto-Save (configrev.py): erst prüfen, dann ändern – ein Konflikt oder eine fehlende Bestätigung ändert nichts
    if old := CR.stale(cfg.get(CR.REVISIONS), msg.get("base"), list(c)):
        by = (cfg.get(CR.REVISIONS) or {}).get(old[0], {}).get("by") or ""
        u = await hass.auth.async_get_user(by) if by else None
        raise CR.Conflict(old[0], u.name if u and by != user.id else "")
    if "connectors" in c:  # neue Konnektoren: erst für niemanden (Schalter „Nur diese Personen“)
        c["connectors"] = CN.new_audience(c["connectors"], cfg.get("connectors"))
    # Rollen & Teams: Organisation, Rollen an zentralen Skills und Pflichtaufgaben vorab prüfen (ADR-0013)
    plan = _org_plan(m, c, await _users(hass)) if {"org", "role_tasks", "central_skills"} & set(c) else None
    if not msg.get("confirmed") and (what := CR.admin_sensitive(cfg, c, user.id) + (plan["confirm"] if plan else [])):
        raise CR.NeedsConfirm(what)
    cfg_before = AU.config_snapshot(cfg)  # welche Bereiche sich ändern, kommt ins Zugriffsprotokoll (nur die Namen)
    if plan and "org" in c:
        cfg["org"] = plan["org"]
    if plan and "role_tasks" in c:
        cfg["role_tasks"] = plan["role_tasks"]
    if "provider" in c:
        p = c["provider"]
        if not str(p.get("base_url") or "").startswith("http"):
            raise ValueError("Basis-URL fehlt")
        cfg["provider"] = {"preset": p.get("preset") or "openai_compatible", "name": p.get("name") or "",
                           "base_url": p["base_url"].rstrip("/"), "transcription_model": p.get("transcription_model") or ""}
    if "key_mode" in c:
        if c["key_mode"] not in KEY_MODES:
            raise ValueError("Ungültiger Schlüsselmodus")
        cfg["key_mode"] = c["key_mode"]
    if "shared_key" in c and c["shared_key"] != MASK:
        cfg["shared_key"] = str(c["shared_key"]).strip()
    if "task_key_mode" in c:
        if c["task_key_mode"] not in TASK_KEY_MODES:
            raise ValueError("Ungültiger Modus für den Aufgaben-Schlüssel")
        cfg["task_key_mode"] = c["task_key_mode"]
    if "shared_task_key" in c and c["shared_task_key"] != MASK:
        cfg["shared_task_key"] = str(c["shared_task_key"]).strip()
    if cfg.get("task_key_mode") == TASK_KEY_OWN:
        # Eigene Schluessel verlangen heisst: kein zentraler Schluessel fuer Aufgaben mehr
        cfg["shared_task_key"] = ""
    if "user_keys" in c:
        keys = dict(cfg.get("user_keys") or {})
        for uid, k in c["user_keys"].items():
            if k == MASK:
                continue
            if k:
                keys[uid] = str(k).strip()
            else:
                keys.pop(uid, None)
        cfg["user_keys"] = keys
    for k in ("allowed_users", "quota_default", "quota_users"):
        if k in c:
            cfg[k] = c[k]
    if "search" in c:
        cfg["search"] = WSR.clean(c["search"])
    if "views" in c:
        cfg["views"] = V.clean(c["views"])
    if "automode" in c:
        cfg["automode"] = AM.clean_cfg(c["automode"])  # Auto-Modus je Person (automode.py, ADR 0012)
    if "speech" in c:
        cfg["speech"] = {"enabled": bool((c["speech"] or {}).get("enabled"))}
    if "messages" in c:
        # Nachricht schreiben und Schreibstil lernen (ADR 0015), beide Standard an
        cfg["messages"] = MSG.clean_config(c["messages"])
    if "notify_devices" in c:
        cfg["notify_devices"] = ND.clean_links(c["notify_devices"])
    if "werkbank" in c:
        wb = dict(cfg.get("werkbank") or {})
        wb["url"] = str(c["werkbank"].get("url") or "").strip().rstrip("/")
        if c["werkbank"].get("token") != MASK:
            wb["token"] = str(c["werkbank"].get("token") or "").strip()
        cfg["werkbank"] = wb
    if "providers" in c:
        old = {p["id"]: p for p in m.providers()}
        new = []
        for p in c["providers"]:
            pid = p.get("id")
            if pid not in old:
                continue
            q = dict(old[pid])
            if pid != PV.MAIN:
                q["enabled"] = bool(p.get("enabled"))
                q["mode"] = p.get("mode") if p.get("mode") in PV.MODES else "fallback"
                if p.get("key") != MASK:
                    q["key"] = str(p.get("key") or "").strip()
                if pid == PV.FOUNDRY:
                    q["endpoint"] = str(p.get("endpoint") or "").strip()
                    q["extra_models"] = [str(x).strip() for x in (p.get("extra_models") or []) if str(x).strip()][:30]
            new.append(q)
        cfg["providers"] = PV.normalize(new)
    if "model_access" in c:
        cfg["model_access"] = {str(k): [str(u) for u in (v or [])] for k, v in (c["model_access"] or {}).items() if v is not None}
    if "billing" in c:
        b = dict(cfg.get("billing") or {})
        nb = c["billing"] or {}
        if "usd_eur" in nb:
            rate = PR._num(nb.get("usd_eur"))
            if not rate or rate <= 0 or rate > 10:
                raise ValueError("Bitte einen gültigen Umrechnungskurs USD → EUR eintragen (z. B. 0,86).")
            b["usd_eur"] = rate
        if "prices" in nb:
            prices = {}
            for key, pr in (nb.get("prices") or {}).items():
                vals = {k: PR._num((pr or {}).get(k)) for k in PR.PRICE_KEYS}
                if vals["in"] is not None and vals["out"] is not None:
                    prices[key] = {k: v for k, v in vals.items() if v is not None}
            b["prices"] = prices
        if "limits" in nb:
            b["limits"] = {uid: PR._num(v) for uid, v in (nb.get("limits") or {}).items() if PR._num(v) is not None}
        if "limit_default" in nb:
            b["limit_default"] = PR._num(nb.get("limit_default")) or 0
        if "fallback_model" in nb:
            b["fallback_model"] = str(nb.get("fallback_model") or "")
        cfg["billing"] = b
    if "dashboards" in c:
        dc = c["dashboards"] or {}
        try:
            budget = max(0, min(10_000, int(dc.get("tile_budget", TILE_RUN_BUDGET))))
            parallel = max(1, min(3, int(dc.get("tile_parallel", 1))))
        except (TypeError, ValueError):
            raise ValueError("Budget und gleichzeitige Läufe sind ganze Zahlen.") from None
        cfg["dashboards"] = {"tile_budget": budget, "tile_parallel": parallel}
    if "code" in c:
        # Admin → Code: Grenze je Datei, Code bzw. GitLab/Nextcloud je Person aus
        cfg["code"] = CE.clean_config(c["code"])
    if "subchats" in c:
        # Admin → Teilaufgaben: Grenzen (Standard und je Person), Regler „Wie gern aufteilen?“, kleine Kontexte
        cfg["subchats"] = SC.clean_config(c["subchats"], m.sub_defaults)
    recheck = False
    if "central_skills" in c or "skill_policies" in c:
        before = SK.config_hash(cfg)
        if "central_skills" in c:
            # Rollen schon in _org_plan geprüft; eine Pflichtaufgabe, die einen gelöschten Skill nutzt, ebenfalls
            cfg["central_skills"] = SK.clean_central(c["central_skills"], ORG.role_ids(m.org()))
        if "skill_policies" in c:
            cfg["skill_policies"] = SK.clean_policies(c["skill_policies"])
        recheck = SK.config_hash(cfg) != before
    if "idm" in c:
        cfg["idm"] = IDM.clean(c["idm"], cfg.get("idm"))
    if "credentials_policy" in c:
        cp = c["credentials_policy"] or {}
        cfg["credentials_policy"] = {"allow_central": bool(cp.get("allow_central")),
                                     "free_credentials": cp.get("free_credentials", True) is not False,
                                     # Chats mit internen Daten für externe Modelle sperren (datalock.py), Standard: an
                                     "lock_chats": cp.get("lock_chats", True) is not False}
    if "connectors" in c:
        cfg["connectors"] = CN.clean(c["connectors"], cfg.get("connectors"), pflicht=DK.policy_aktiv(cfg))
        for st_ in list(m.users.values()):  # verbundene Zugänge an geänderte feste Felder angleichen
            if CN.sync(st_.meta, cfg):
                await st_.async_save_meta()
    if "audit" in c:
        a_old, a_new = dict(cfg.get("audit") or {}), c["audit"] or {}
        if "retention_days" in a_new:
            a_old["retention_days"] = AU.clean_retention(a_new.get("retention_days"))
        if "export" in a_new:
            a_old["export"] = AX.clean(a_new["export"], a_old.get("export"))
        cfg["audit"] = a_old
    if MG.KEY in c:
        cfg[MG.KEY] = MG.clean(c[MG.KEY], cfg.get(MG.KEY) or {})
    if "search_index" in c:
        # Höchstzahl des Suchindex; kleiner gestellt wird erst beim nächsten Suchen oder mit „Jetzt aufräumen“ gekürzt
        cfg["search_index"] = {"limit": SE.clean_limit((c["search_index"] or {}).get("limit"))}
    if "backgrounds" in c:
        # Höchstzahl eigener Hintergrundbilder je Person (0 = ausgeschaltet); vorhandene Bilder bleiben
        cfg["backgrounds"] = {"limit": BG.clean_limit((c["backgrounds"] or {}).get("limit"))}
    if "ctx_monitor" in c:
        # Monitoring der Kontextauslastung (ctxstats.py): an/aus, ab wann „wird dümmer“
        cfg["ctx_monitor"] = CS.clean_config(c["ctx_monitor"])
    if "models" in c:
        mm = dict(cfg.get("models") or {})
        for k in ("enabled", "defaults", "context", "auto_enable_new"):
            if k in c["models"]:
                mm[k] = c["models"][k]
        if "effort" in c["models"]:  # Effort-Standard je Modell (Modell-Popup, effort.py)
            mm["effort"] = EF.clean_defaults(c["models"]["effort"])
        cfg["models"] = mm
    changed = [k for k in AU.changed_sections(cfg_before, cfg) if k != CR.REVISIONS]
    if "provider" in changed:  # ein neues Modell für die Spracherkennung ist gesperrt: die Admins erfahren es
        await m.modelle_melden()
        await m.modelle_entschieden()
    if changed:
        cfg[CR.REVISIONS] = CR.bump(cfg.get(CR.REVISIONS), changed, user.id)
    await m.config.async_save()
    if changed:
        # Admin-Einstellungen (Sperren, Aufbewahrung, Export, Konnektoren, Richtlinien …): wer wann welchen Bereich
        _audit_admin(hass, m, user, "admin_undo" if msg.get("undo") else "admin_save", changed)
    if {"allowed_users", "org", "role_tasks"} & set(c):
        # Zugriff, Organisation oder Pflichtaufgaben geändert: Pflichtaufgaben bei allen Betroffenen angleichen
        await m.sync_all_role_tasks()
    if "subchats" in c:
        m.sub_slots.refill()  # höhere Grenze gilt sofort: wartende Teilaufgaben rücken nach
    for uid in list(m.subscribers):
        m.emit(uid, {"type": "meta", "section": "all"})
    m.emit_models()
    if recheck:  # Richtlinien oder zentrale Skills geändert: alle Skills neu prüfen – erst 30 s nach der letzten Änderung
        _recheck_later(hass, m)
    return _admin_view(m, await _users(hass), await _devices(hass, m))


# ---------------------------------------------------------------- Rollen & Teams (org.py, roletasks.py, ADR-0013)
def _org_info(m, users) -> dict:
    """Zusatz zur Admin-Ansicht: Rollen zum Zuweisen, Hinweise (Einheit ohne Leitung, Personen ohne Zugriff), Zugangsarten."""
    org = m.org()
    allowed = {u.id for u in users if m.allowed(u)}
    return {"roles": [{"id": r, "name": ORG.role_name(org, r), "builtin": r in ORG.BUILTIN or r == ORG.ROLE_ALL}
                      for r in [ORG.ROLE_ALL, *ORG.BUILTIN, *sorted(set(org.get("roles") or {}) - set(ORG.BUILTIN))]],
            "warnings": ORG.warnings(org, allowed, {u.id: u.name for u in users}),
            "credential_types": {k: v["label"] for k, v in C.TYPES.items()},
            "levels": list(ORG.LEVELS), "kinds": list(ORG.KINDS)}


def _org_plan(m, c: dict, users) -> dict:
    """Organisation, zentrale Skills (Rollen) und Pflichtaufgaben aus einem admin/save prüfen, **bevor** etwas geändert
    wird. Ergebnis: geprüfte Organisation und Pflichtaufgaben und die heiklen Änderungen (Rückfrage)."""
    cfg = m.config.data
    cur = m.org()
    new_org = ORG.clean(c["org"], {u.id for u in users}, old=cur) if "org" in c else cur
    rids = ORG.role_ids(new_org)
    skills = SK.clean_central(c["central_skills"], rids) if "central_skills" in c else (cfg.get("central_skills") or [])
    for s in skills:
        bad = [r for r in s.get("roles") or [] if r not in rids]
        if bad:
            raise ValueError(f"Der zentrale Skill „{s['name']}“ nutzt die Rolle „{ORG.role_name(cur, bad[0])}“ – erst dort entfernen.")
    old_defs = m.role_defs()
    defs = RTK.clean(c["role_tasks"] if "role_tasks" in c else old_defs, role_ids=rids, skill_ids={s["id"] for s in skills},
                     is_external=lambda k: PV.is_external(k) or m.is_external(k), cred_types=set(C.TYPES), old=old_defs)
    confirm = ORG.changes_needing_confirm(cur, new_org) if "org" in c else []
    prev = {d["id"]: d for d in old_defs}
    for d in defs:
        added = sorted(set(d["allow_write"]) - set((prev.get(d["id"]) or {}).get("allow_write") or []))
        if added:
            confirm.append(f"Pflichtaufgabe „{d['name']}“ darf ohne Rückfrage: {', '.join(added)}")
    return {"org": new_org, "role_tasks": defs, "confirm": confirm}


ADMIN_AUDIT_WINDOW = 60.0   # so lange zählen weitere Auto-Saves desselben Admins im selben Bereich als ein Eintrag
RECHECK_DELAY = 30.0        # Skill-Neuprüfung erst, wenn eine Weile nichts mehr geändert wurde


def _audit_admin(hass, m, user, tool: str, changed: list[str]) -> None:
    """Admin-Änderung protokollieren (nur Bereichsnamen). Rückgängig immer einzeln, Auto-Saves zusammengefasst."""
    target = {"object": AU.clip(", ".join(changed), 120)}
    if tool == "admin_undo" or ADMIN_AUDIT_WINDOW <= 0:  # Rückgängig immer einzeln; 0 = nicht zusammenfassen (Tests)
        m.audit.record(AU.EV_ADMIN, _admin_agent(user), "", tool=tool, target=target, outcome="ok", decision="rule")
        return
    co = m.__dict__.setdefault("_admin_audit", CR.Coalescer(ADMIN_AUDIT_WINDOW))
    key = (user.id, ", ".join(changed))
    if not co.hit(key, time.time()):
        return
    m.audit.record(AU.EV_ADMIN, _admin_agent(user), "", tool=tool, target=target, outcome="ok", decision="rule")

    hass.loop.call_later(ADMIN_AUDIT_WINDOW, _audit_flush, m, tool)


def _audit_flush(m, tool: str, now: float | None = None) -> None:
    """Abgelaufene Fenster: ein Eintrag mit Zähler für die nur gezählten Auto-Saves."""
    co = m.__dict__.get("_admin_audit")
    if co is None:
        return
    for (uid, objs), n in co.due((now or time.time()) + 0.01):
        m.audit.record(AU.EV_ADMIN, {"id": f"admin-{uid}", "kind": "admin", "owner": uid}, "", tool=tool,
                       target={"object": AU.clip(objs, 120)}, outcome="ok", decision="rule", count=n)


def _recheck_later(hass, m) -> None:
    old = m.__dict__.get("_recheck_timer")
    if old is not None:
        old.cancel()
    if RECHECK_DELAY <= 0:  # Tests
        m.__dict__["_recheck_timer"] = None
        SK.start(m, SK.recheck_all(m), "llmitmir skill recheck")
        return
    m.__dict__["_recheck_timer"] = hass.loop.call_later(
        RECHECK_DELAY, lambda: SK.start(m, SK.recheck_all(m), "llmitmir skill recheck"))


@command(_t("admin/search_index_trim"), admin=True)
async def ws_admin_search_index_trim(hass, conn, msg, m, user, st):
    """Knopf „Jetzt aufräumen“: den Suchindex sofort auf die eingestellte Höchstzahl kürzen (0 = ganz leeren)."""
    removed = _search_index(m).trim()
    return {"removed": removed, **m.chat_index.stats()}


@command(_t("admin/provider_refresh") | {vol.Required("provider_id"): vol.In(list(PV.EXTERNAL))}, admin=True)
async def ws_provider_refresh(hass, conn, msg, m, user, st):
    """Ask an external provider for its models (Foundry: which Claude deployments answer)."""
    from .provider import ProviderError

    try:
        found = await m.refresh_ext_models(msg["provider_id"])
    except ProviderError as e:
        raise ValueError(str(e)) from e
    if not found:
        raise ValueError("Keine Modelle gefunden. Bei Foundry: Deployment-Namen prüfen und unter „Weitere Deployments“ eintragen.")
    return _admin_view(m, await _users(hass), await _devices(hass, m))


@command(_t("admin/provider_remove") | {vol.Required("provider_id"): vol.In(list(PV.EXTERNAL))}, admin=True)
async def ws_provider_remove(hass, conn, msg, m, user, st):
    """„Anbieter löschen“: Zugang und Modelle leeren, Freigaben, Preise und Gruppenzuordnungen des Anbieters entfernen."""
    new = PV.remove(m.config.data, msg["provider_id"])
    for k in ("providers", "model_access", "billing", "model_groups", "governance"):
        if k in new:
            m.config.data[k] = new[k]
    m._ext.pop(msg["provider_id"], None)
    m.sync_groups(save=False)
    await m.config.async_save()
    m.emit_models()
    return _admin_view(m, await _users(hass), await _devices(hass, m))


@command(_t("admin/models_refresh") | {vol.Optional("key"): str}, admin=True)
async def ws_models_refresh(hass, conn, msg, m, user, st):
    key = msg.get("key") if msg.get("key") and msg.get("key") != MASK else m.key_for(user.id, st) or m.config.data.get("shared_key")
    if not key:
        raise ValueError("Zum Laden der Modelle wird ein Schlüssel gebraucht")
    m._models_at = 0
    if not await m.refresh_models(key=key, max_age=0):
        raise ValueError("Modellliste konnte nicht geladen werden (Schlüssel und Basis-URL prüfen)")
    return _admin_view(m, await _users(hass), await _devices(hass, m))


@command(_t("admin/werkbank_test") | {vol.Optional("url"): str, vol.Optional("token"): str}, admin=True)
async def ws_werkbank_test(hass, conn, msg, m, user, st):
    from .werkbank import Werkbank, WerkbankError

    cfg = m.config.data.get("werkbank") or {}
    url = (msg.get("url") or cfg.get("url") or "").strip().rstrip("/")
    token = msg.get("token") if msg.get("token") and msg.get("token") != MASK else cfg.get("token", "")
    if not url or not token:
        raise ValueError("URL und Token eintragen")
    try:
        return {"ok": True, **(await Werkbank(m.session, url, token).health())}
    except WerkbankError as e:
        return {"ok": False, "error": str(e)}


@command(_t("admin/search_test") | {vol.Optional("search"): dict}, admin=True)
async def ws_search_test(hass, conn, msg, m, user, st):
    """Websuche testen: eine Suche über alle Engines bis zur Höchststufe, Antwort je Engine (ok, CAPTCHA, 429 …)."""
    from .tools.web import search_probe

    res = await search_probe(m.session, msg.get("search") or m.config.data.get("search"))
    if res.get("error"):  # in der Sprache der Person (Panel und Provisionierung)
        res["error"] = I18N.tr(res["error"], m.lang(user.id))
    return res


# ---------------------------------------------------------------- Kontextauslastung (nur Admins, ctxstats.py)
@command(_t("admin/ctx_stats") | {vol.Optional("days"): int}, admin=True)
async def ws_admin_ctx_stats(hass, conn, msg, m, user, st):
    """Wie voll der Kontext der Modelle war: je Modell (lokal und extern getrennt), Art des Laufs und Tag – nur Zahlen."""
    from datetime import timedelta

    from homeassistant.util import dt as dt_util

    days = CS.clean_days(msg.get("days"))
    since = (dt_util.now().date() - timedelta(days=days - 1)).isoformat()
    cfg = m.ctx_monitor()
    res = CS.report(m.ctxstats.data, since, cfg["warn"])
    res.update(days=days, enabled=cfg["enabled"], ranges=list(CS.RANGES), keep_days=CS.KEEP_DAYS,
               context={r["model"]: m.context_size(r["model"]) for r in res["models"]},
               names={r["model"]: m.model_info(r["model"]).get("name") or r["model"] for r in res["models"]})
    return res


@command(_t("admin/ctx_stats_reset"), admin=True)
async def ws_admin_ctx_stats_reset(hass, conn, msg, m, user, st):
    """Alle Zähler der Kontextauslastung löschen (nach einer Änderung an Modellen oder Regler neu anfangen)."""
    m.ctxstats.data = {"days": {}}
    await m.ctxstats.async_save()
    m.audit.record(AU.EV_ADMIN, _admin_agent(user), "", tool="ctx_stats_reset", target={"object": "Kontextauslastung"},
                   outcome="ok", decision="rule")
    return {"ok": True}


# ---------------------------------------------------------------- Tempo der Spracherkennung (nur Admins, sttstats.py)
@command(_t("admin/stt_stats") | {vol.Optional("kind"): str}, admin=True)
async def ws_admin_stt_stats(hass, conn, msg, m, user, st):
    """Zeiten der letzten Abschriften (nur Zahlen, nur im Arbeitsspeicher): Median und 95-%-Wert je Abschnitt."""
    kind = msg.get("kind")
    return m.sttstats.report(kind if kind in STT.KINDS else None)


@command(_t("admin/stt_stats_reset"), admin=True)
async def ws_admin_stt_stats_reset(hass, conn, msg, m, user, st):
    """Die gemessenen Zeiten der Spracherkennung verwerfen (z. B. nach einem Wechsel des Anbieters)."""
    m.sttstats.clear()
    return {"ok": True}


# ---------------------------------------------------------------- Zugriffsprotokoll (nur Admins)
@command(_t("admin/audit") | {vol.Optional("filters"): dict, vol.Optional("limit"): int}, admin=True)
async def ws_admin_audit(hass, conn, msg, m, user, st):
    """Ereignisse des Zugriffsprotokolls (neueste zuerst) mit Übersicht – nur Metadaten, nie Inhalte."""
    res = await m.audit.async_query(msg.get("filters"), msg.get("limit") or AU.QUERY_MAX)
    ids = {e.get("user") for e in res["events"]} | {a.get("owner") for a in m.audit.agents.values()}
    agents = {e.get("agent") for e in res["events"]} | {e.get("parent") for e in res["events"]}
    res["agents"] = {k: v for k, v in m.audit.agents.items() if k in agents}
    res["names"] = await _names(m, [i for i in ids if i])
    res["retention_days"] = m.audit_retention()
    return res


@command(_t("admin/mcp_tools") | {vol.Required("url"): str, vol.Required("auth_type"): vol.In(list(MCP.TYPES)),
                                  vol.Optional("fields"): dict}, admin=True)
async def ws_admin_mcp_tools(hass, conn, msg, m, user, st):
    """Werkzeuge eines MCP-Servers abrufen – als Vorschlag zum Freigeben (alle aus). Die Anmeldedaten gelten nur für
    diesen Abruf und werden nicht gespeichert."""
    cred = {"type": msg["auth_type"], "fields": {str(k): str(v) for k, v in (msg.get("fields") or {}).items()}}
    try:
        tools = await MCP.Client(m.session, msg["url"].strip(), cred, timeout=30).list_tools()
    except MCP.McpError as e:
        raise ValueError(str(e)) from None
    except (aiohttp.ClientError, asyncio.TimeoutError) as e:
        raise ValueError(f"MCP-Server nicht erreichbar: {type(e).__name__}") from None
    return {"tools": MCP.from_server(tools)}


@command(_t("admin/skill_checks"), admin=True)
async def ws_admin_skill_checks(hass, conn, msg, m, user, st):
    """Skills mit Befunden oder ausstehender Prüfung (alle Personen) – Name und Befund, nie der Text des Skills."""
    stores = await m.all_stores()
    names = await _names(m, list(stores))
    total = sum(len(s.meta["skills"]) for s in stores.values())
    return {"rows": SK.overview(stores, names), "total": total}


@command(_t("admin/skill_recheck"), admin=True)
async def ws_admin_skill_recheck(hass, conn, msg, m, user, st):
    """Alle Skills sofort neu prüfen (im Hintergrund)."""
    SK.start(m, SK.recheck_all(m, only_due=False), "llmitmir skill recheck")
    return {"started": True}


# ---------------------------------------------------------------- Trusted-AI-Zentrale (auditexport.py)
def _admin_agent(user) -> dict:
    return {"id": f"admin-{user.id}", "kind": "admin", "owner": user.id}


@command(_t("admin/agent_stop") | {vol.Required("agent_id"): str}, admin=True)
async def ws_admin_agent_stop(hass, conn, msg, m, user, st):
    """Einen laufenden Agenten anhalten (alle seine Läufe samt Teilaufgaben)."""
    runs = [r for r in list(m.runs.values()) if r.agent_id == msg["agent_id"]]
    for r in runs:
        m.stop(r.user_id, r.id)
    m.audit.record(AU.EV_ADMIN, _admin_agent(user), "", tool="agent_stop", target={"object": msg["agent_id"]},
                   outcome="ok", decision="rule")
    return {"stopped": len(runs)}


@command(_t("admin/revoke") | {vol.Required("user_id"): str, vol.Optional("credential_id"): vol.Any(None, str),
                               vol.Optional("projects"): bool}, admin=True)
async def ws_admin_revoke(hass, conn, msg, m, user, st):
    """Freigaben zentral entziehen: „für diesen Chat erlaubt“ in allen Chats, die Zugangslisten der Aufgaben und auf
    Wunsch die Vorab-Freigabe in Projekten – für einen Zugang oder alle Zugänge einer Person."""
    other = await m.user_store(msg["user_id"])
    ids = {msg["credential_id"]} if msg.get("credential_id") else set(other.meta["credentials"])
    counts = {"chats": 0, "tasks": 0, "projects": 0}
    for cid in list(other.meta["chats"]):
        chat = await other.async_get_chat(cid)
        if chat is not None and (AX.revoke(chat, ids, "cred_ok") | P.revoke_cats(chat, ids)):
            await other.async_save_chat(chat, keep_updated=True)
            counts["chats"] += 1
    for t in other.meta["tasks"].values():
        if AX.revoke(t, ids, "cred_allow"):
            counts["tasks"] += 1
    if msg.get("projects"):
        for p in other.meta["projects"].values():
            if AX.revoke(p, ids, "credentials"):
                counts["projects"] += 1
    await other.async_save_meta()
    m.emit(msg["user_id"], {"type": "meta", "section": "all"})
    names = sorted(other.meta["credentials"][i]["name"] for i in ids if i in other.meta["credentials"])
    m.audit.record(AU.EV_ADMIN, _admin_agent(user), "", tool="revoke",
                   target={"object": AU.clip(", ".join(names) or "alle", 120)},
                   creds=[{"id": i, "name": AU.clip(other.meta["credentials"][i]["name"], 80), "type": ""}
                          for i in sorted(ids) if i in other.meta["credentials"]][:20], outcome="ok", decision="rule")
    return counts


@command(_t("admin/anomalies"), admin=True)
async def ws_admin_anomalies(hass, conn, msg, m, user, st):
    """Auffälligkeiten der letzten 24 Stunden (gegenüber den 14 Tagen davor)."""
    return await _anomalies(hass, m)


async def _anomalies(hass, m) -> dict:
    from homeassistant.util import dt as dt_util

    await m.audit.async_flush()
    now_ts = time.time()
    events = await hass.async_add_executor_job(m.audit.files.read_since, now_ts - 15 * 86400)
    items = AX.anomalies(events, now_ts, tz_hour=lambda ts: dt_util.as_local(dt_util.utc_from_timestamp(ts)).hour)
    names = await _names(m, [i["user"] for i in items if i.get("user")])
    return {"items": [dict(i, user_name=names.get(i.get("user"), "")) for i in items]}


@command(_t("admin/audit_export_test"), admin=True)
async def ws_admin_audit_export_test(hass, conn, msg, m, user, st):
    """Ein Test-Ereignis an die eingestellten Ziele schicken und den Zustand zurückgeben."""
    ev = AU.make_event(AU.EV_ADMIN, _admin_agent(user), "", tool="export_test", outcome="ok", decision="auto")
    await m.export_events([ev], force=True)
    return {"state": m.export_state}


# ---------------------------------------------------------------- Nutzerverwaltung mit AD/LDAP (idm.py)
async def _idm_plan(hass, m) -> tuple[list[dict], int]:
    cfg = m.config.data.get("idm") or {}
    if not cfg.get("enabled"):
        raise ValueError("Die Nutzerverwaltung mit dem Verzeichnis ist ausgeschaltet.")
    try:
        entries = await hass.async_add_executor_job(IDM.read_directory, cfg)
    except ValueError:
        raise
    except Exception as e:  # noqa: BLE001 - Verbindung, Anmeldung, Suche: verständlich melden
        raise ValueError(f"Verzeichnis nicht lesbar: {type(e).__name__}: {e}"[:300]) from None
    users = [{"id": u.id, "name": u.name, "is_admin": u.is_admin, "is_active": u.is_active,
              "usernames": [c.data.get("username") for c in u.credentials if c.data and c.data.get("username")]}
             for u in await _users(hass)]
    return IDM.plan(entries, cfg, users, list(m.config.data.get("allowed_users") or [])), len(entries)


@command(_t("admin/idm_preview"), admin=True)
async def ws_admin_idm_preview(hass, conn, msg, m, user, st):
    """Probelauf: was der Abgleich mit dem Verzeichnis ändern würde – ändert nichts."""
    actions, n = await _idm_plan(hass, m)
    return {"actions": actions, "entries": n}


@command(_t("admin/idm_apply"), admin=True)
async def ws_admin_idm_apply(hass, conn, msg, m, user, st):
    """Abgleich ausführen (frisch geplant, nicht der alte Probelauf)."""
    actions, n = await _idm_plan(hass, m)
    res = await IDM.apply(hass, m, actions)
    m.audit.record(AU.EV_ADMIN, _admin_agent(user), "", tool="idm_sync",
                   target={"object": AU.clip(", ".join(f"{k} {v}" for k, v in res["counts"].items()) or "keine Änderung", 120)},
                   outcome="error" if res["errors"] else "ok", decision="rule")
    return dict(res, entries=n)


@command(_t("admin/audit_agents"), admin=True)
async def ws_admin_audit_agents(hass, conn, msg, m, user, st):
    """Verzeichnis aller Agenten mit erster/letzter Aktivität, Aufrufen und benutzten Zugängen."""
    await m.audit.async_flush()
    agents = sorted(m.audit.agents.values(), key=lambda a: a.get("last_seen") or 0, reverse=True)
    running = {r.agent_id for r in m.runs.values() if r.agent_id}
    names = await _names(m, [a.get("owner") for a in agents if a.get("owner")])
    return {"agents": agents, "names": names, "running": sorted(running), "retention_days": m.audit_retention()}


def async_register(hass: HomeAssistant) -> None:
    for h in HANDLERS:
        websocket_api.async_register_command(hass, h)


# Befehle für „Nachricht schreiben“ und das Stilprofil (registrieren sich über ``command`` in HANDLERS)
from . import ws_messages as _ws_messages  # noqa: E402,F401
# Befehle der Governance-Pakete (KI-Strategie, governance.py)
from . import ws_governance as _ws_governance  # noqa: E402,F401
# Meldestelle für Admins (meldestelle.py)
from . import ws_meldestelle as _ws_meldestelle  # noqa: E402,F401

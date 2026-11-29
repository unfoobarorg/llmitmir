"""Websocket-Befehle für „Nachricht schreiben“ und das Stilprofil (ADR 0015).

Generieren: ein Modellaufruf ohne Werkzeuge (``Manager.complete``) mit dem internen Standardmodell – das Modell
schreibt nur Text, es sendet nie. Senden: erst, wenn die Person „Annehmen + Versenden“ drückt (das Popup wartet davor
zehn Sekunden auf „Rückgängig“). Dafür gelten dieselben Regeln wie beim Werkzeug ``mail_send``: Der Zugang muss senden
dürfen und darf nicht auf „nur lesen“ stehen; das Zugriffsprotokoll hält Zugang und Ergebnis fest, nie den Inhalt.

Lernen aus Korrekturen (Standard an, abschaltbar): Weicht die gesendete Fassung stark vom Entwurf ab, leitet ein
internes Modell im Hintergrund eine Beobachtung ab und hängt sie an das Stilprofil – nie den Text.
"""
from __future__ import annotations

import logging
import time

import voluptuous as vol

from . import audit as AU
from . import connectors as CN
from . import credentials as C
from . import messages as MSG
from . import policy as P
from . import skillcheck as SK
from . import styleprofile as SP
from .provider import ProviderError
from .storage import new_id
from .tools import mail as ML
from .tools import style as STY
from .ws import command, _t

_LOGGER = logging.getLogger(__name__)


def enabled(cfg: dict) -> bool:
    """Admin-Schalter „Nachrichten generieren“ (Standard an)."""
    return (cfg.get("messages") or {}).get("enabled", True) is not False


class PanelContext:
    """Das, was die Mail-Werkzeuge vom Lauf brauchen – hier für die Person selbst im Panel (kein Modell)."""

    external = False
    allowed_creds = None
    files_id = ""
    task = None

    def __init__(self, m, user, st) -> None:
        self.manager, self.hass, self.session = m, m.hass, m.session
        self.user, self.user_id, self.store = user, user.id, st
        cfg = m.config.data
        central = bool((cfg.get("credentials_policy") or {}).get("allow_central"))
        self.creds = {k: c for k, c in st.meta["credentials"].items() if not P.locked(c, central) and not CN.locked(c, cfg)}

    async def emit_files(self) -> None:
        return None


def _senders(ctx: PanelContext) -> list[dict]:
    """Zugänge, mit denen die Person Mails senden kann."""
    return [{"name": c["name"], "ews": C.is_ews(c)} for c in sorted(ctx.creds.values(), key=lambda x: x["name"].casefold())
            if C.access(c, "mail") == "write" and not C.read_only(c)]


def _profile(m, st) -> dict | None:
    """Das Stilprofil, wenn es gerade ein Modell sehen darf (aktiv, Skill-Prüfung bestanden)."""
    s = SP.find_profile(st.meta["skills"])
    return s if s and s.get("enabled", True) and SK.usable(s) else None


def _recent(st) -> list[str]:
    return list((st.meta.get("messages") or {}).get("recent") or [])


@command(_t("message/options") | {vol.Optional("context"): dict})
async def ws_message_options(hass, conn, msg, m, user, st):
    cfg = m.config.data
    ctx = PanelContext(m, user, st)
    senders = _senders(ctx)
    prof = SP.find_profile(st.meta["skills"])
    return {"enabled": enabled(cfg), "channels": MSG.channels({MSG.MAIL} if senders else set()),
            "zugaenge": senders, "empfaenger": MSG.suggestions(MSG.clean_context(msg.get("context")), _recent(st)),
            "stil": {"vorhanden": prof is not None, "nutzbar": _profile(m, st) is not None},
            "lernen": SP.learn_enabled(st.meta["settings"]), "stil_lernen": STY.enabled(cfg)}


@command(_t("message/generate") | {vol.Required("channel"): str, vol.Optional("context"): dict,
                                    vol.Optional("prompt", default=""): str, vol.Optional("previous", default=""): str,
                                    vol.Optional("style", default=True): bool, vol.Optional("reference", default=True): bool})
async def ws_message_generate(hass, conn, msg, m, user, st):
    if not enabled(m.config.data):
        raise ValueError("Der Admin hat „Nachrichten generieren“ ausgeschaltet.")
    if msg["channel"] not in MSG.CHANNELS:
        raise ValueError("Diesen Kanal gibt es nicht.")
    context = MSG.clean_context(msg.get("context"))
    prof = _profile(m, st) if msg["style"] else None
    hints = [o["text"] for o in SP.observations(prof)] if prof else None
    messages = MSG.generate_messages(msg["channel"], context, msg["prompt"], (prof or {}).get("body") or "", hints,
                                     msg["previous"], msg["reference"])
    model = m.default_model(user.id, "chat")  # nie ein externes Modell (Stilprofil und Kontext bleiben intern)
    try:
        text = await m.complete(user.id, model, messages)
    except ProviderError as e:
        raise ValueError(f"Das Modell hat nicht geantwortet: {e}") from e
    draft = MSG.parse_draft(text, msg["channel"])
    if not draft.get("text"):
        raise ValueError("Das Modell hat keinen Entwurf geliefert – bitte noch einmal generieren.")
    if MSG.CHANNELS[msg["channel"]]["betreff"] and not draft.get("betreff") and context.get("betreff"):
        draft["betreff"] = MSG.reply_subject(context["betreff"])
    return dict(draft, model=model, stil=prof is not None)


@command(_t("message/send") | {vol.Required("channel"): str, vol.Required("zugang"): str, vol.Required("an"): str,
                                vol.Optional("cc", default=""): str, vol.Optional("bcc", default=""): str,
                                vol.Optional("betreff", default=""): str, vol.Required("text"): str,
                                vol.Optional("context"): dict, vol.Optional("draft", default=""): str})
async def ws_message_send(hass, conn, msg, m, user, st):
    if not enabled(m.config.data):
        raise ValueError("Der Admin hat „Nachrichten generieren“ ausgeschaltet.")
    if msg["channel"] != MSG.MAIL:
        raise ValueError("Diesen Kanal gibt es nicht.")
    to = MSG.check_addrs(msg["an"], required=True)
    MSG.check_addrs(msg["cc"])
    MSG.check_addrs(msg["bcc"])
    text = msg["text"].strip()
    if not text:
        raise ValueError("Der Text ist leer.")
    ctx = PanelContext(m, user, st)
    try:
        acc = ML._account(ctx, msg["zugang"], write=True)
    except ML.MailError as e:
        raise ValueError(str(e)) from e
    if C.read_only(acc["cred"]):
        raise ValueError(f"Der Zugang „{acc['cred']['name']}“ ist auf „nur lesen“ gestellt.")
    if not acc["ews"] and not acc["smtp"]:
        raise ValueError(f"Im Zugang „{acc['cred']['name']}“ fehlt der SMTP-Server.")
    context = MSG.clean_context(msg.get("context"))
    args = {"zugang": acc["cred"]["name"], "an": msg["an"], "cc": msg["cc"], "bcc": msg["bcc"],
            "betreff": msg["betreff"], "text": text}
    reply = context.get("antwort_auf")
    if reply and (not reply.get("zugang") or reply["zugang"].casefold() == acc["cred"]["name"].casefold()):
        args["antwort_auf"] = {"uid": reply["uid"], "ordner": reply["ordner"]}
    t0 = time.monotonic()
    result = await ML.deliver(ctx, acc, args, [])
    failed = isinstance(result, str)
    _audit(m, user.id, st, context, args, "error" if failed else "ok", round((time.monotonic() - t0) * 1000))
    if failed:
        raise ValueError(result.removeprefix("Fehler: "))
    st.meta.setdefault("messages", {})["recent"] = MSG.remember_recipients(_recent(st), to)
    await st.async_save_meta()
    if msg["draft"] and SP.strong_change(msg["draft"], text):
        hass.async_create_background_task(_learn(m, user.id, st, msg["draft"], text), "llmitmir style learn")
    return {"ok": True, "an": result.get("an"), "betreff": result.get("betreff"), "kopie": result.get("kopie"),
            "abgelehnt": result.get("abgelehnt")}


def _audit(m, user_id: str, st, context: dict, args: dict, outcome: str, ms: int) -> None:
    chat = (st.meta.get("chats") or {}).get(context.get("chat_id") or "") or {"id": "nachrichten"}
    allc = st.meta["credentials"]
    desc = AU.describe_call("mail_send", "mail", args, lambda n: C.find(allc, n))
    m.audit.record(AU.EV_TOOL, AU.agent_info(user_id, chat), new_id("r"), tool="mail_send", group="mail", write=True,
                   creds=desc["creds"], target=desc["target"], outcome=outcome, decision="once", ms=ms)


async def _learn(m, user_id: str, st, draft: str, final: str) -> None:
    """Eine Beobachtung aus einer starken Korrektur – im Hintergrund, Fehler bleiben ohne Folgen."""
    try:
        prof = SP.find_profile(st.meta["skills"])
        if prof is None or not SP.learn_enabled(st.meta["settings"]) or not STY.enabled(m.config.data):
            return
        text = await m.complete(user_id, m.default_model(user_id, "chat"), SP.observation_messages(draft, final),
                                interactive=False)
        obs = SP.clean_observation(text)
        prof = SP.find_profile(st.meta["skills"])  # kann sich inzwischen geändert haben
        if not obs or prof is None:
            return
        prof[SP.OBS_KEY] = SP.add_observation(SP.observations(prof), obs)
        await st.async_save_meta()
        m.emit(user_id, {"type": "meta", "section": "skills"})
    except Exception:  # noqa: BLE001
        _LOGGER.debug("Beobachtung zum Schreibstil nicht erfasst", exc_info=True)


@command(_t("style/get"))
async def ws_style_get(hass, conn, msg, m, user, st):
    prof = SP.find_profile(st.meta["skills"])
    obs = SP.observations(prof)
    return {"profil": {"id": prof["id"], "name": prof["name"], "nur_intern": bool(prof.get("internal_only"))} if prof else None,
            "beobachtungen": obs, "vorschlag": SP.suggest_due(obs), "lernen": SP.learn_enabled(st.meta["settings"]),
            "stil_lernen": STY.enabled(m.config.data)}


@command(_t("style/observation_delete") | {vol.Required("observation_id"): str})
async def ws_style_observation_delete(hass, conn, msg, m, user, st):
    prof = SP.find_profile(st.meta["skills"])
    if prof is None:
        raise ValueError("Es gibt kein Stilprofil.")
    prof[SP.OBS_KEY] = SP.remove_observation(SP.observations(prof), msg["observation_id"])
    await st.async_save_meta()
    m.emit(user.id, {"type": "meta", "section": "skills"})
    return {"ok": True, "beobachtungen": prof[SP.OBS_KEY]}


@command(_t("style/learn") | {vol.Required("on"): bool})
async def ws_style_learn(hass, conn, msg, m, user, st):
    st.meta["settings"]["style_learn"] = msg["on"]
    await st.async_save_meta()
    return {"ok": True, "lernen": msg["on"]}

"""Websocket-Befehle für „Nachricht schreiben“ und das Stilprofil (ADR 0015).

Generieren: ein Modellaufruf ohne Werkzeuge (``Manager.complete``) mit dem internen Standardmodell – das Modell
schreibt nur Text, es sendet nie. Senden: erst, wenn die Person „Annehmen + Versenden“ drückt (das Popup wartet davor
fünf Sekunden auf „Rückgängig“). Dafür gelten dieselben Regeln wie beim Werkzeug ``mail_send``: Der Zugang muss senden
dürfen und darf nicht auf „nur lesen“ stehen; das Zugriffsprotokoll hält Zugang und Ergebnis fest, nie den Inhalt.

Matrix (Paket 19b): Senden über ``tools.matrix.matrix_send`` mit dem persönlichen Konto, nur in freigegebene Räume. Ein
gesperrter Zugang sendet nichts; die Antwort sagt ``gesperrt``, damit das Popup das Entsperren anbietet.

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
    return MSG.clean_config(cfg.get("messages"))["enabled"]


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
        self.creds = {k: c for k, c in st.meta["credentials"].items() if not P.locked(c, central) and not CN.locked(c, cfg, self.user_id)}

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


def _signatures(st) -> tuple[list[dict], dict]:
    """Signaturen der Person und Standard je Mail-Zugang (nur E-Mail, messages.clean_signatures)."""
    box = st.meta.get("messages") or {}
    sigs = MSG.clean_signatures(box.get("signaturen"))
    return sigs, MSG.clean_signature_defaults(box.get("signatur_standard"), sigs)


def _recent(st) -> list[str]:
    return list((st.meta.get("messages") or {}).get("recent") or [])


def _matrix(m, user, ctx: PanelContext, st) -> list[dict]:
    """Matrix-Zugänge der Person mit freigegebenen Räumen und Sperrzustand (ohne Netz)."""
    return MSG.matrix_accounts(list(ctx.creds.values()), lambda cid: m.matrix.unlocked(user.id, cid),
                               (st.meta.get("messages") or {}).get("rooms"))


@command(_t("message/options") | {vol.Optional("context"): dict})
async def ws_message_options(hass, conn, msg, m, user, st):
    cfg = m.config.data
    ctx = PanelContext(m, user, st)
    senders = _senders(ctx)
    matrix = _matrix(m, user, ctx, st)
    prof = SP.find_profile(st.meta["skills"])
    available = ({MSG.MAIL} if senders else set()) | ({MSG.MATRIX} if matrix else set())
    sigs, sig_defaults = _signatures(st)
    return {"enabled": enabled(cfg), "channels": MSG.channels(available), "signaturen": sigs, "signatur_standard": sig_defaults,
            "zugaenge": senders, "matrix": matrix, "empfaenger": MSG.suggestions(MSG.clean_context(msg.get("context")), _recent(st)),
            "stil": {"vorhanden": prof is not None, "nutzbar": _profile(m, st) is not None},
            "lernen": SP.learn_enabled(st.meta["settings"]), "stil_lernen": STY.enabled(cfg)}


@command(_t("message/generate") | {vol.Required("channel"): str, vol.Optional("context"): dict,
                                    vol.Optional("prompt", default=""): str, vol.Optional("previous", default=""): str,
                                    vol.Optional("style", default=True): bool, vol.Optional("reference", default=True): bool,
                                    vol.Optional("signature", default=False): bool})
async def ws_message_generate(hass, conn, msg, m, user, st):
    if not enabled(m.config.data):
        raise ValueError("Der Admin hat „Nachrichten generieren“ ausgeschaltet.")
    if msg["channel"] not in MSG.CHANNELS:
        raise ValueError("Diesen Kanal gibt es nicht.")
    context = MSG.clean_context(msg.get("context"))
    prof = _profile(m, st) if msg["style"] else None
    hints = [o["text"] for o in SP.observations(prof)] if prof else None
    messages = MSG.generate_messages(msg["channel"], context, msg["prompt"], (prof or {}).get("body") or "", hints,
                                     msg["previous"], msg["reference"], await _history(st, context),
                                     signature=msg["signature"] and msg["channel"] == MSG.MAIL)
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


async def _history(st, context: dict) -> str:
    """Verlauf des Ursprungschats (nur eigene Chats der Person), im Hintergrund gelesen – es entsteht kein Chat.

    Überarbeiten im Popup kannte vorher nur den Text einer Antwort; jetzt kennt das Modell das Gespräch
    (Rückmeldung 04.12.2026). Fehlt der Chat oder ist die ID ungültig, geht es ohne Verlauf weiter."""
    cid = context.get("chat_id")
    if not cid:
        return ""
    try:
        chat = await st.async_get_chat(cid)
    except (ValueError, OSError):
        return ""
    return MSG.chat_history((chat or {}).get("messages"))


@command(_t("message/signatures") | {vol.Required("signaturen"): list, vol.Optional("standard"): dict})
async def ws_message_signatures(hass, conn, msg, m, user, st):
    """Signaturen speichern (nur die eigenen, ganze Liste): anlegen, ändern, löschen, Standard je Mail-Zugang."""
    sigs = MSG.clean_signatures(msg["signaturen"], lambda: new_id("sig"))
    box = st.meta.setdefault("messages", {})
    box["signaturen"] = sigs
    box["signatur_standard"] = MSG.clean_signature_defaults(msg.get("standard"), sigs)
    await st.async_save_meta()
    return {"signaturen": sigs, "signatur_standard": box["signatur_standard"]}


@command(_t("message/send") | {vol.Required("channel"): str, vol.Required("zugang"): str, vol.Optional("an", default=""): str,
                                vol.Optional("raum", default=""): str,
                                vol.Optional("cc", default=""): str, vol.Optional("bcc", default=""): str,
                                vol.Optional("betreff", default=""): str, vol.Required("text"): str,
                                vol.Optional("context"): dict, vol.Optional("draft", default=""): str})
async def ws_message_send(hass, conn, msg, m, user, st):
    if not enabled(m.config.data):
        raise ValueError("Der Admin hat „Nachrichten generieren“ ausgeschaltet.")
    if msg["channel"] == MSG.MATRIX:
        return await _send_matrix(hass, m, user, st, msg)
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
    _maybe_learn(hass, m, user, st, msg, text)
    return {"ok": True, "an": result.get("an"), "betreff": result.get("betreff"), "kopie": result.get("kopie"),
            "abgelehnt": result.get("abgelehnt")}


def _maybe_learn(hass, m, user, st, msg: dict, text: str) -> None:
    if msg["draft"] and SP.strong_change(msg["draft"], text):
        hass.async_create_background_task(_learn(m, user.id, st, msg["draft"], text), "llmitmir style learn")


async def _send_matrix(hass, m, user, st, msg: dict) -> dict:
    """Matrix (Paket 19b): über das persönliche Konto, nur in einen freigegebenen Raum. Der Klick ist die Freigabe
    (ADR 0015) – sonst gelten dieselben Regeln wie beim Werkzeug `matrix_send` („nur lesen“ sperrt, gesperrter Zugang
    sendet nichts). Gesperrt kommt als Ergebnis zurück, damit das Popup das Entsperren anbieten kann."""
    from .matrix_vault import Locked
    from .tools import matrix as MT

    text = msg["text"].strip()
    if not text:
        raise ValueError("Der Text ist leer.")
    ctx = PanelContext(m, user, st)
    account = next((a for a in _matrix(m, user, ctx, st) if a["name"].casefold() == msg["zugang"].casefold()
                    or a["id"] == msg["zugang"]), None)
    room = MSG.check_room(account, msg["raum"])
    if account["gesperrt"]:
        return {"ok": False, "gesperrt": True, "zugang_id": account["id"]}
    context = MSG.clean_context(msg.get("context"))
    args = {"zugang": account["name"], "raum": room["id"], "text": text}
    t0 = time.monotonic()
    try:
        result = await MT.matrix_send(ctx, args)
    except Locked:
        _audit(m, user.id, st, context, args, "error", round((time.monotonic() - t0) * 1000), "matrix_send", "matrix")
        return {"ok": False, "gesperrt": True, "zugang_id": account["id"]}
    except Exception as e:  # noqa: BLE001 – Matrix- und nio-Fehler als Meldung für die Person
        _audit(m, user.id, st, context, args, "error", round((time.monotonic() - t0) * 1000), "matrix_send", "matrix")
        raise ValueError(str(e) or type(e).__name__) from e
    _audit(m, user.id, st, context, args, "ok", round((time.monotonic() - t0) * 1000), "matrix_send", "matrix")
    msgs = st.meta.setdefault("messages", {})
    msgs["rooms"] = MSG.remember_room(msgs.get("rooms"), account["id"], room["id"])
    await st.async_save_meta()
    _maybe_learn(hass, m, user, st, msg, text)
    return {"ok": True, "raum": result.get("raum") or room["name"], "verschluesselt": result.get("verschluesselt")}


def _audit(m, user_id: str, st, context: dict, args: dict, outcome: str, ms: int, tool: str = "mail_send",
           group: str = "mail") -> None:
    chat = (st.meta.get("chats") or {}).get(context.get("chat_id") or "") or {"id": "nachrichten"}
    allc = st.meta["credentials"]
    desc = AU.describe_call(tool, group, args, lambda n: C.find(allc, n))
    m.audit.record(AU.EV_TOOL, AU.agent_info(user_id, chat), new_id("r"), tool=tool, group=group, write=True,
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

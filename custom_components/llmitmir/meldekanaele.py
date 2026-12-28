"""Wege nach außen für die Meldestelle (``meldestelle.py``, ADR-0029) und ihre Anbindung an LLMitMir.

- ``EmailKanal``  E-Mail über den Absender, den ein Admin eingerichtet hat. Ohne Home Assistant.
- ``PushKanal``   Zusatz, solange es Home Assistant gibt: Push an das Gerät des Admins (``notifydevices.py``).
- ``einrichten``  die einzige Stelle, an der Meldestelle und Home Assistant sich berühren.

Ein weiterer Kanal (z. B. ein Matrix-Bot) ist eine Klasse mit ``name``, ``aktiv``, ``ziele`` und ``senden`` und ein
Eintrag in ``einrichten``.
"""
from __future__ import annotations

import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr
from typing import Any, Awaitable, Callable

from . import mailbox as MB
from . import meldestelle as MS
from .meldestelle import Nachricht, Person, VersandFehler

EMAIL, PUSH = "email", "push"


def email_bauen(absender: str, an: str, n: Nachricht) -> EmailMessage:
    msg = MB.build_message(absender, an, n.betreff, f"{n.text}\n\n{n.fuss}\n{n.link}\n")
    msg.replace_header("From", formataddr(("LLMitMir", absender)))
    # Dieselbe Nachricht behält bei einer Wiederholung ihre Kennung: Viele Postfächer zeigen sie dann nur einmal
    msg.replace_header("Message-ID", f"<{n.kennung}@{absender.rsplit('@', 1)[-1]}>")
    msg["Auto-Submitted"] = "auto-generated"   # keine Abwesenheitsnotizen als Antwort (RFC 3834)
    return msg


def fehler_code(e: Exception) -> VersandFehler:
    """Fehler des Mailservers auf ein festes Wort abbilden; sein Text (mit Adressen) wird verworfen.
    Reihenfolge wichtig: Die Fehler von smtplib und ssl sind auch ``OSError``."""
    if isinstance(e, smtplib.SMTPRecipientsRefused):
        return VersandFehler("empfaenger", alle=False)
    if isinstance(e, smtplib.SMTPSenderRefused):
        return VersandFehler("absender")
    if isinstance(e, smtplib.SMTPAuthenticationError):
        return VersandFehler("anmeldung")
    if isinstance(e, smtplib.SMTPNotSupportedError):
        return VersandFehler("verschluesselung")
    if isinstance(e, ssl.SSLCertVerificationError):
        return VersandFehler("zertifikat")
    if isinstance(e, ssl.SSLError):
        return VersandFehler("verschluesselung")
    if isinstance(e, (smtplib.SMTPServerDisconnected, smtplib.SMTPConnectError)):
        return VersandFehler("verbindung")
    if isinstance(e, smtplib.SMTPException):
        return VersandFehler("server")
    if isinstance(e, OSError):
        return VersandFehler("verbindung")
    return VersandFehler("unbekannt")


class EmailKanal:
    name = EMAIL

    def __init__(self, einstellungen: Callable[[], dict], im_thread: Callable[..., Awaitable[Any]],
                 smtp: Callable[..., Any] = MB.smtp_send) -> None:
        self._einstellungen, self._im_thread, self._smtp = einstellungen, im_thread, smtp

    def aktiv(self) -> bool:
        return self._einstellungen()["email"]["an"]

    async def ziele(self, personen: list[Person]) -> dict[str, str]:
        e = self._einstellungen()
        if not (e["email"]["host"] and e["email"]["absender"]):
            return {}
        return {p.id: e["empfaenger"][p.id] for p in personen if e["empfaenger"].get(p.id)}

    async def senden(self, ziel: str, nachricht: Nachricht) -> None:
        e = self._einstellungen()["email"]
        try:
            # Jede Person bekommt ihre eigene E-Mail: Die Adressen der anderen stehen nirgends
            await self._im_thread(self._smtp, f"{e['host']}:{e['port']}", e["benutzer"], e["passwort"],
                                  email_bauen(e["absender"], ziel, nachricht), None, e["verschluesselung"])
        except Exception as err:  # noqa: BLE001 - wird auf ein festes Wort abgebildet
            raise fehler_code(err) from None


class PushKanal:
    """Push über Home Assistant: gleicher fester Text, der Link führt ins Panel."""

    name = PUSH

    def __init__(self, manager) -> None:
        self.m = manager

    def aktiv(self) -> bool:
        return MS.einstellungen(self.m.config.data)["push"]

    async def ziele(self, personen: list[Person]) -> dict[str, dict]:
        from . import notifydevices as ND

        geraete = ND.apply_links(await ND.async_devices(self.m.hass), self.m.config.data.get("notify_devices"))
        out = {}
        for p in personen:
            st = await self.m.user_store(p.id)
            if geraet := ND.resolve(ND.for_user(geraete, p.id), p.id, st.meta["settings"]):
                out[p.id] = geraet
        return out

    async def senden(self, ziel: dict, nachricht: Nachricht) -> None:
        from . import notifydevices as ND

        try:
            await ND.async_send(self.m.hass, ziel, nachricht.betreff, nachricht.text, url=f"/llmitmir{MS.PFAD}",
                                tag="llmitmir-meldestelle")
        except Exception:  # noqa: BLE001
            raise VersandFehler("geraet", alle=False) from None


def einrichten(manager, speicher) -> MS.Meldestelle:
    """Meldestelle für einen ``Manager``: ``speicher`` ist ``storage.MeldungenStore``."""
    hass = manager.hass

    def einstellungen() -> dict:
        return MS.einstellungen(manager.config.data)

    async def admins() -> list[Person]:
        out = []
        for u in await hass.auth.async_get_users():
            if u.is_admin and u.is_active and not u.system_generated:
                await manager.user_store(u.id)   # geladen, damit die Sprache der Person bekannt ist
                out.append(Person(u.id, manager.lang(u.id)))
        return out

    def jetzt():
        from homeassistant.util import dt as dt_util

        return dt_util.now()

    async def panels() -> None:
        for p in await admins():
            manager.emit(p.id, {"type": "meldungen", **stelle.kurz()})

    async def speichern() -> None:
        await speicher.async_save(stelle.stand)

    stelle = MS.Meldestelle(
        speichern=speichern, einstellungen=einstellungen, admins=admins, jetzt=jetzt,
        kanaele=[EmailKanal(einstellungen, hass.async_add_executor_job), PushKanal(manager)],
        geaendert=lambda: hass.async_create_background_task(panels(), "llmitmir meldungen anzeigen"),
        anstossen=lambda: hass.async_create_background_task(stelle.versenden(), "llmitmir meldungen versenden"))
    return stelle

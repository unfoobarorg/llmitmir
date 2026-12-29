"""Websocket-Befehle der Meldestelle (``meldestelle.py``, ADR-0029) – alle nur für Admins.

Oberfläche: Admin → Meldungen (``frontend/src/meldestelle.ts``). Jede Aktion steht im Zugriffsprotokoll, ohne Werte.
"""
from __future__ import annotations

import voluptuous as vol

from . import audit as AU
from . import configrev as CR
from . import datenklasse as DK
from . import meldekanaele as MK
from . import meldestelle as MS
from . import modellfreigabe as MF
from .meldestelle import Person
from .ws import _admin_agent, _t, command
from .ws_governance import _version_hoch, _version_pruefen


async def _admins(hass) -> dict[str, str]:
    return {u.id: u.name or "" for u in await hass.auth.async_get_users()
            if u.is_admin and u.is_active and not u.system_generated}


async def _ansicht(hass, m) -> dict:
    cfg, admins = m.config.data, await _admins(hass)
    e = MS.einstellungen_ansicht(cfg)
    e["empfaenger"] = {uid: a for uid, a in e["empfaenger"].items() if uid in admins}
    # Mit Gruppen-Policy ist ein neues Modell gesperrt: Die Meldung führt dorthin, wo ein Admin es freigibt
    freigabe = {MF.ART_NEU: MF.ZIEL} if DK.policy_aktiv(cfg) else {}
    meldungen = [{**x, "erledigt_von": admins.get(x["erledigt_von"], ""), "ziel": freigabe.get(x["art"], x["ziel"])}
                 for x in m.meldestelle.ansicht()]
    return {"meldungen": meldungen, "stoerungen": m.meldestelle.stoerungen(), "einstellungen": e,
            "admins": [{"id": uid, "name": name} for uid, name in admins.items()],
            "rev": CR.rev(cfg.get(CR.REVISIONS), MS.STORE_KEY)}


def _protokoll(m, user, tool: str, objekt: str, ok: bool = True) -> None:
    m.audit.record(AU.EV_ADMIN, _admin_agent(user), "", tool=tool, target={"object": AU.clip(objekt, 120)},
                   outcome="ok" if ok else "error", decision="rule")


@command(_t("meldestelle/get"), admin=True)
async def ws_meldestelle_get(hass, conn, msg, m, user, st):
    """Meldungen, Störungen des Versands und Einstellungen (Passwort nur als „•••“)."""
    return await _ansicht(hass, m)


@command(_t("meldestelle/save") | {vol.Required("einstellungen"): dict, vol.Optional("base"): int}, admin=True)
async def ws_meldestelle_save(hass, conn, msg, m, user, st):
    """Absender, Empfänger und Uhrzeit speichern."""
    admins = await _admins(hass)   # vor dem Lesen des Stands: danach kein await bis zum Speichern
    await _version_pruefen(hass, m, user, MS.STORE_KEY, msg.get("base"))
    alt = MS.einstellungen(m.config.data)
    neu = MS.einstellungen_pruefen(msg["einstellungen"], alt, admins)
    if felder := MS.geaenderte_felder(alt, neu):
        m.config.data[MS.STORE_KEY] = neu
        _version_hoch(m, user, MS.STORE_KEY)
        await m.config.async_save()
        _protokoll(m, user, "meldestelle_save", "Meldestelle: " + ", ".join(felder))
        await m.meldestelle.neu_versuchen()
    return await _ansicht(hass, m)


@command(_t("meldestelle/erledigt") | {vol.Required("meldung"): str, vol.Optional("erledigt", default=True): bool}, admin=True)
async def ws_meldestelle_erledigt(hass, conn, msg, m, user, st):
    """Eine Meldung für alle Admins abhaken oder wieder öffnen."""
    x = await m.meldestelle.erledigen(msg["meldung"], user.id, msg["erledigt"])
    _protokoll(m, user, "meldestelle_erledigt", f"Meldung {'erledigt' if msg['erledigt'] else 'wieder offen'}: {x['art']}")
    return await _ansicht(hass, m)


@command(_t("meldestelle/test"), admin=True)
async def ws_meldestelle_test(hass, conn, msg, m, user, st):
    """Testnachricht per E-Mail an die eigene, gespeicherte Adresse – mit den gespeicherten Einstellungen."""
    res = await m.meldestelle.testen(MK.EMAIL, Person(user.id, m.lang(user.id)))
    _protokoll(m, user, "meldestelle_test", "Meldestelle: Testnachricht", res["ok"])
    return {**res, **await _ansicht(hass, m)}

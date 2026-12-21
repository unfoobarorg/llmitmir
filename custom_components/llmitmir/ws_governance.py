"""Websocket-Befehle der Governance-Pakete (KI-Strategie).

Neue Befehle für Admin-Einstellungen der Prüfungen (``governance.py``) kommen hierher statt in ``ws.py``, damit sich
parallele Pakete nicht in ``ws.py`` begegnen. ``ws.py`` lädt dieses Modul einmal am Ende; ein Befehl meldet sich über
``command`` selbst in ``HANDLERS`` an::

    import voluptuous as vol

    from . import governance as GV
    from .ws import command, _t

    @command(_t("governance/<paket>/save") | {vol.Required("werte"): dict}, admin=True)
    async def ws_governance_<paket>_save(hass, conn, msg, m, user, st):
        ...

Admin-Einstellungen liegen in der Admin-Konfiguration unter ``GV.STORE_KEY`` (``governance``), je Paket ein
Unterschlüssel; lesen mit ``GV.einstellungen(m.config.data, "<paket>")``. Standardwerte stehen im Paket selbst.
Befehlsnamen beginnen mit ``governance/<paket>/``.
"""
from __future__ import annotations

import time

import voluptuous as vol

from . import audit as AU
from . import configrev as CR
from . import governance as GV
from . import modellzulassung as MZ
from . import org as ORG
from . import providers as PV
from . import rechte as RE
from .const import GOVERNANCE_KEY
from .ws import _admin_agent, _t, command


# ----------------------------------------------------------------- Modellzulassung (KI-Strategie P0.2)
def _mz_speichern(m, neu: dict) -> None:
    g = m.config.data.get(GOVERNANCE_KEY)
    g = dict(g) if isinstance(g, dict) else {}
    g[MZ.PAKET] = neu
    m.config.data[GOVERNANCE_KEY] = g


def _mz_protokoll(m, user, tool: str, objekt: str) -> None:
    m.audit.record(AU.EV_ADMIN, _admin_agent(user), "", tool=tool, target={"object": AU.clip(objekt, 120)},
                   outcome="ok", decision="rule")


def _mz_melden(m) -> None:
    """Offene Panels neu laden lassen (wie ``admin/save``): Das Ereignis „models“ allein aktualisiert das Modellmenü
    eines offenen Chats nicht."""
    for uid in list(m.subscribers):
        m.emit(uid, {"type": "meta", "section": "all"})
    m.emit_models()


@command(_t("governance/modellzulassung/get"), admin=True)
async def ws_governance_modellzulassung_get(hass, conn, msg, m, user, st):
    """Alle angebotenen Modelle mit Klasse und Zulassung, dazu Einträge zu Modellen, die gerade fehlen."""
    return MZ.ansicht(m.config.data, m.group_catalog())


@command(_t("governance/modellzulassung/modell") | {
    vol.Required("modell"): str,
    vol.Optional("klasse"): vol.In(MZ.KLASSEN),
    vol.Optional("zugelassen"): bool,
    vol.Optional("herkunft"): str,
    vol.Optional("lizenz"): str,
    vol.Optional("hosting"): str,
    vol.Optional("modellkarte"): str,
}, admin=True)
async def ws_governance_modellzulassung_modell(hass, conn, msg, m, user, st):
    """Klasse und Freigabe eines Modells festlegen."""
    werte = {k: msg[k] for k in ("klasse", "zugelassen", *MZ.TEXTFELDER, "modellkarte") if k in msg}
    alt = MZ.einstellungen(m.config.data)
    neu = MZ.setzen(alt, msg["modell"], werte, PV.is_external(msg["modell"]), user.id, time.time())
    _mz_speichern(m, neu)
    await m.config.async_save()
    _mz_protokoll(m, user, "modellzulassung", f"Modellzulassung: {msg['modell']}")
    _mz_melden(m)
    return MZ.ansicht(m.config.data, m.group_catalog())


@command(_t("governance/modellzulassung/entfernen") | {vol.Required("modell"): str}, admin=True)
async def ws_governance_modellzulassung_entfernen(hass, conn, msg, m, user, st):
    """Eintrag eines Modells löschen: Klasse und Freigabe sind danach wieder „nicht festgelegt“."""
    neu = MZ.entfernen(MZ.einstellungen(m.config.data), msg["modell"], m.group_catalog())
    _mz_speichern(m, neu)
    await m.config.async_save()
    _mz_protokoll(m, user, "modellzulassung", f"Modellzulassung entfernt: {msg['modell']}")
    _mz_melden(m)
    return MZ.ansicht(m.config.data, m.group_catalog())


@command(_t("governance/modellzulassung/schalten") | {
    vol.Required("aktiv"): bool, vol.Optional("confirmed"): bool}, admin=True)
async def ws_governance_modellzulassung_schalten(hass, conn, msg, m, user, st):
    """Zulassungsliste ein- oder ausschalten. Einschalten sperrt alle nicht zugelassenen Modelle: nur mit Bestätigung."""
    katalog = m.group_catalog()
    neu = MZ.schalten(MZ.einstellungen(m.config.data), msg["aktiv"], katalog)
    if msg["aktiv"] and not MZ.aktiv(m.config.data) and not msg.get("confirmed"):
        n = sum(1 for x in katalog if not (neu["modelle"].get(x["key"]) or {}).get("zugelassen"))
        raise CR.NeedsConfirm([f"Danach sind {n} nicht zugelassene Modelle nicht mehr wählbar"])
    _mz_speichern(m, neu)
    await m.config.async_save()
    _mz_protokoll(m, user, "modellzulassung", "Modellzulassung: " + ("ein" if msg["aktiv"] else "aus"))
    _mz_melden(m)
    return MZ.ansicht(m.config.data, m.group_catalog())


# ---------------------------------------------------------------------------------------------------------------------
# Rechte-Rollen (KI-Strategie P0.23, rechte.py). Die Admin-Oberfläche dazu fehlt noch.


@command(_t("governance/rechte/get"), admin=True)
async def ws_governance_rechte_get(hass, conn, msg, m, user, st):
    """Zuordnungen und je Person die geltenden Rechte-Rollen mit Herkunft (für die Admin-Ansicht)."""
    cfg = m.config.data
    e = RE.einstellungen(cfg)
    personen = []
    for u in await hass.auth.async_get_users():
        if u.system_generated or not u.is_active:
            continue
        personen.append({"user_id": u.id, "name": u.name, "zugriff": m.allowed(u),
                         "rollen": RE.rollen(cfg, u.id, ist_admin=u.is_admin), "herkunft": RE.herkunft(cfg, u.id)})
    return {"aktiv": RE.aktiv(cfg), "namen": RE.NAMEN, "zuweisbar": list(RE.ZUWEISBAR),
            "zuordnung": {k: e[k] for k in ("standard", "personen", "gruppen")},
            "beschaedigt": bool(e.get("beschaedigt")), "personen": personen}


@command(_t("governance/rechte/save") | {vol.Required("zuordnung"): dict}, admin=True)
async def ws_governance_rechte_save(hass, conn, msg, m, user, st):
    """Rechte-Rollen zuordnen (je Person, je Einheit, Standard). Jede Änderung kommt ins Zugriffsprotokoll."""
    cfg = m.config.data
    neu = RE.clean(msg["zuordnung"], ORG.stored(cfg.get("org")))
    if RE.selbst_vergeben(cfg, RE.mit_einstellungen(cfg, neu), user.id):
        raise PermissionError("Die Rolle „Datenschutz/Audit“ kann man sich nicht selbst geben – "
                              "das muss ein anderer Admin tun.")
    alt = RE.einstellungen(cfg)
    eintraege = RE.aenderungen(alt, neu)
    if not eintraege and not alt.get("beschaedigt"):
        return {"geaendert": 0}
    g = cfg.get(GV.STORE_KEY)
    cfg[GV.STORE_KEY] = {**(g if isinstance(g, dict) else {}), RE.PAKET: neu}
    await m.config.async_save()
    for f in eintraege:
        m.audit.record(AU.EV_ADMIN, _admin_agent(user), "", tool="rechte_save", decision="rule", **f)
    return {"geaendert": len(eintraege)}


@command(_t("governance/rechte/meine"))
async def ws_governance_rechte_meine(hass, conn, msg, m, user, st):
    """Die eigenen Rechte-Rollen und was ohne „Erweitert“ gesperrt ist (für Hinweise in der Oberfläche)."""
    cfg = m.config.data
    return {"aktiv": RE.aktiv(cfg), "rollen": RE.rollen(cfg, user.id, ist_admin=user.is_admin),
            "gesperrt": {art: RE.sperre(cfg, user.id, art) for art in RE.HINWEIS}}

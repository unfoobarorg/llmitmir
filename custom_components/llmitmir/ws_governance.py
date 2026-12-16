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

import voluptuous as vol

from . import audit as AU
from . import org as ORG
from . import governance as GV
from . import rechte as RE
from .ws import _admin_agent, _t, command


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

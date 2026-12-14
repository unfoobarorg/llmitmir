"""Websocket-Befehle der Governance-Pakete (KI-Strategie) – noch leer.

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

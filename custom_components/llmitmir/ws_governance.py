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
from . import datenklasse as DK
from . import governance as GV
from . import gruppenpolicy as GP
from . import klassenantrag as KA
from . import manage as M
from . import modellfreigabe as MF
from . import modellzulassung as MZ
from . import models as MS
from . import org as ORG
from . import policyadmin as PA
from . import providers as PV
from . import quellenklasse as QK
from . import rechte as RE
from .const import GOVERNANCE_KEY
from .storage import new_id
from .tools import GROUPS
from .ws import _admin_agent, _t, command


# ----------------------------------------------------------------- Versionen (ADR-0007), je Paket ein Schlüssel
async def _version_pruefen(hass, m, user, paket: str, base) -> None:
    """Wie ``admin/save``: Wer mit einem veralteten Stand speichert, bekommt einen Konflikt statt still zu überschreiben."""
    revs = m.config.data.get(CR.REVISIONS)
    if base is None or not CR.stale(revs, {paket: base}, [paket]):
        return
    by = ((revs or {}).get(paket) or {}).get("by") or ""
    u = await hass.auth.async_get_user(by) if by and by != user.id else None
    raise CR.Conflict(paket, u.name if u else "", me=by == user.id)


def _version_hoch(m, user, paket: str) -> None:
    m.config.data[CR.REVISIONS] = CR.bump(m.config.data.get(CR.REVISIONS), [paket], user.id)


def _panels_melden(m) -> None:
    """Offene Panels neu laden lassen (wie ``admin/save``): Das Ereignis „models“ allein aktualisiert das Modellmenü
    eines offenen Chats nicht."""
    for uid in list(m.subscribers):
        m.emit(uid, {"type": "meta", "section": "all"})
    m.emit_models()


# ----------------------------------------------------------------- Modellzulassung (KI-Strategie P0.2, E3)
def _personenlisten(m, user, neu_cfg: dict) -> None:
    """Personenlisten streichen, die sonst zur Freigabe eines externen Modells würden (modellfreigabe.py)."""
    if weg := MF.personen_zuruecksetzen(m.config.data, neu_cfg, m.group_catalog()):
        m.config.data["model_access"] = {k: v for k, v in m.config.data["model_access"].items() if k not in weg}
        _version_hoch(m, user, "model_access")
        for key in weg:
            _mz_protokoll(m, user, "modellzulassung", f"Personenfreigabe zurückgesetzt: {key}")


def _mz_setzen(m, user, neu: dict) -> None:
    cfg = MF.mit_zulassung(m.config.data, neu)
    _personenlisten(m, user, cfg)
    m.config.data[GOVERNANCE_KEY] = cfg[GOVERNANCE_KEY]


async def _mz_speichern(m, user, neu: dict) -> dict:
    """Speichern, offene Panels und die Meldestelle nachziehen; gibt die neue Ansicht zurück."""
    _mz_setzen(m, user, neu)
    await m.config.async_save()
    _panels_melden(m)
    await m.modelle_entschieden()
    return MF.ansicht(m)


def _mz_protokoll(m, user, tool: str, objekt: str) -> None:
    m.audit.record(AU.EV_ADMIN, _admin_agent(user), "", tool=tool, target={"object": AU.clip(objekt, 120)},
                   outcome="ok", decision="rule")


def _mz_chatmodelle(m) -> list[str]:
    """Wovon bei eingeschalteter Gruppen-Policy eines freigegeben bleiben muss (ADR-0030)."""
    return MF.chatmodelle(m) if DK.policy_aktiv(m.config.data) else []


@command(_t("governance/modellzulassung/get") | {vol.Optional("einschalten"): bool}, admin=True)
async def ws_governance_modellzulassung_get(hass, conn, msg, m, user, st):
    """Alle angebotenen Modelle mit Klasse und Zulassung, dazu Einträge zu Modellen, die gerade fehlen.
    ``einschalten``: für die Liste vor dem Einschalten der Gruppen-Policy."""
    return MF.ansicht(m, bool(msg.get("einschalten")))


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
    neu = MZ.setzen(alt, msg["modell"], werte, PV.is_external(msg["modell"]), user.id, time.time(),
                    DK.policy_aktiv(m.config.data), _mz_chatmodelle(m))
    _mz_protokoll(m, user, "modellzulassung", f"Modellzulassung: {msg['modell']}")
    return await _mz_speichern(m, user, neu)


# Mehrere Modelle auf einmal einstufen: Liste auf der Seite und beim Einschalten der Gruppen-Policy
_EINSTUFUNG = [vol.Schema({vol.Required("modell"): str, vol.Required("klasse"): vol.In((MZ.LOKAL, MZ.EXTERN)),
                           vol.Required("zugelassen"): bool, vol.Optional("herkunft"): str, vol.Optional("hosting"): str})]


def _einstufung_protokoll(m, user, zeilen: list[dict]) -> None:
    for z in zeilen:
        _mz_protokoll(m, user, "modellzulassung", f"Modellzulassung: {z['modell']}")


@command(_t("governance/modellzulassung/sammeln") | {vol.Required("modelle"): _EINSTUFUNG}, admin=True)
async def ws_governance_modellzulassung_sammeln(hass, conn, msg, m, user, st):
    """Klasse und Freigabe mehrerer Modelle festlegen: alle oder keins."""
    neu = MF.sammeln(MZ.einstellungen(m.config.data), msg["modelle"], user.id, time.time(), _mz_chatmodelle(m))
    _einstufung_protokoll(m, user, msg["modelle"])
    return await _mz_speichern(m, user, neu)


@command(_t("governance/modellzulassung/entfernen") | {vol.Required("modell"): str}, admin=True)
async def ws_governance_modellzulassung_entfernen(hass, conn, msg, m, user, st):
    """Eintrag eines Modells löschen: Klasse und Freigabe sind danach wieder „nicht festgelegt“."""
    policy = DK.policy_aktiv(m.config.data)
    katalog = [{"key": k} for k in _mz_chatmodelle(m)] if policy else m.group_catalog()
    neu = MZ.entfernen(MZ.einstellungen(m.config.data), msg["modell"], katalog, policy)
    _mz_protokoll(m, user, "modellzulassung", f"Modellzulassung entfernt: {msg['modell']}")
    return await _mz_speichern(m, user, neu)


@command(_t("governance/modellzulassung/schalten") | {
    vol.Required("aktiv"): bool, vol.Optional("confirmed"): bool}, admin=True)
async def ws_governance_modellzulassung_schalten(hass, conn, msg, m, user, st):
    """Zulassungsliste ein- oder ausschalten. Einschalten sperrt alle nicht zugelassenen Modelle: nur mit Bestätigung."""
    katalog = m.group_catalog()
    if not msg["aktiv"] and DK.policy_aktiv(m.config.data):
        raise ValueError("Solange die Gruppen-Policy eingeschaltet ist, gilt die Zulassungsliste immer.")
    neu = MZ.schalten(MZ.einstellungen(m.config.data), msg["aktiv"], katalog)
    if msg["aktiv"] and not MZ.aktiv(m.config.data) and not msg.get("confirmed"):
        n = sum(1 for x in katalog if not (neu["modelle"].get(x["key"]) or {}).get("zugelassen"))
        raise CR.NeedsConfirm([f"Zulassungsliste einschalten? Danach sind {n} nicht zugelassene Modelle nicht mehr wählbar."])
    _mz_protokoll(m, user, "modellzulassung", "Modellzulassung: " + ("ein" if msg["aktiv"] else "aus"))
    return await _mz_speichern(m, user, neu)


# ---------------------------------------------------------------------------------------------------------------------
# Rechte-Rollen (KI-Strategie P0.23, rechte.py). Oberfläche: Admin → Gruppen-Policy (policyadmin.ts).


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
            "beschaedigt": bool(e.get("beschaedigt")), "personen": personen,
            "wirksam": sorted(PA.ROLLEN_WIRKSAM), "rev": CR.rev(cfg.get(CR.REVISIONS), RE.PAKET)}


@command(_t("governance/rechte/save") | {vol.Required("zuordnung"): dict, vol.Optional("base"): int,
                                         vol.Optional("undo"): bool}, admin=True)
async def ws_governance_rechte_save(hass, conn, msg, m, user, st):
    """Rechte-Rollen zuordnen (je Person, je Einheit, Standard). Jede Änderung kommt ins Zugriffsprotokoll."""
    cfg = m.config.data
    await _version_pruefen(hass, m, user, RE.PAKET, msg.get("base"))
    neu = RE.clean(msg["zuordnung"], ORG.stored(cfg.get("org")))
    if RE.selbst_vergeben(cfg, RE.mit_einstellungen(cfg, neu), user.id):
        raise PermissionError("Die Rolle „Datenschutz/Audit“ kann man sich nicht selbst geben – "
                              "das muss ein anderer Admin tun.")
    alt = RE.einstellungen(cfg)
    eintraege = RE.aenderungen(alt, neu)
    if not eintraege and not alt.get("beschaedigt"):
        return {"geaendert": 0, "rev": CR.rev(cfg.get(CR.REVISIONS), RE.PAKET)}
    g = cfg.get(GV.STORE_KEY)
    cfg[GV.STORE_KEY] = {**(g if isinstance(g, dict) else {}), RE.PAKET: neu}
    _version_hoch(m, user, RE.PAKET)
    await m.config.async_save()
    for f in eintraege:
        m.audit.record(AU.EV_ADMIN, _admin_agent(user), "", tool="rechte_undo" if msg.get("undo") else "rechte_save",
                       decision="rule", **f)
    return {"geaendert": len(eintraege), "rev": CR.rev(cfg.get(CR.REVISIONS), RE.PAKET)}


@command(_t("governance/rechte/meine"))
async def ws_governance_rechte_meine(hass, conn, msg, m, user, st):
    """Die eigenen Rechte-Rollen und was ohne „Erweitert“ gesperrt ist (für Hinweise in der Oberfläche)."""
    cfg = m.config.data
    return {"aktiv": RE.aktiv(cfg), "rollen": RE.rollen(cfg, user.id, ist_admin=user.is_admin),
            "gesperrt": {art: RE.sperre(cfg, user.id, art) for art in RE.HINWEIS}}


# ---------------------------------------------------------------------------------------------------------------------
# Gruppen-Policy (KI-Strategie P0.22): Rechnen in gruppenpolicy.py, Pflege in policyadmin.py, Oberfläche policyadmin.ts


def _gp_ansicht(m) -> dict:
    cfg = m.config.data
    return {**PA.ansicht(cfg, m.group_catalog(), GROUPS), "rev": CR.rev(cfg.get(CR.REVISIONS), GP.PAKET)}


async def _gp_personen(hass, m) -> list[str]:
    """Personen mit Zugriff auf LLMitMir (für die Zahlen der Rückfrage und den Vergleich der wirksamen Policy)."""
    return [u.id for u in await hass.auth.async_get_users() if not u.system_generated and u.is_active and m.allowed(u)]


def _gp_ohne_lokales_modell(m, cfg: dict, personen: list[str]) -> int:
    """Wie viele Personen mit ``cfg`` kein lokales Modell wählen könnten. Eine kurze Störung eines Modells zählt nicht."""
    an = (cfg.get("models") or {}).get("enabled")
    return MF.ohne_lokales(cfg, [x for x in (cfg.get("models") or {}).get("known") or [] if not x.get("gone")
                                 and MS.can_chat(x) and (not an or x["id"] in an)], personen)


def _gp_sprache(m, cfg: dict) -> str:
    """Was nach dem Einschalten für die Spracherkennung gilt (``policyadmin.folgen``)."""
    s = MF.sprachmodell(cfg)
    if not s:
        return PA.SPRACHE_FEHLT
    if not MZ.eingestuft(cfg, s):
        return PA.SPRACHE_GESPERRT
    return PA.SPRACHE_EXTERN if MZ.klasse(cfg, s, bool(m.model_info(s).get("external"))) != MZ.LOKAL else ""


async def _gp_speichern(m, user, neu: dict, tool: str, eintrag: dict) -> None:
    m.config.data[GOVERNANCE_KEY] = PA.mit_einstellungen(m.config.data, neu)[GOVERNANCE_KEY]
    _version_hoch(m, user, GP.PAKET)
    await m.config.async_save()
    m.audit.record(AU.EV_ADMIN, _admin_agent(user), "", tool=tool, decision="rule", **eintrag)
    _panels_melden(m)  # Sperre und Abzeichen (P0.4/P0.5) erscheinen und verschwinden ohne Neuladen


@command(_t("governance/gruppenpolicy/get"), admin=True)
async def ws_governance_gruppenpolicy_get(hass, conn, msg, m, user, st):
    """Hauptschalter, Standard-Policy, Einheiten mit ihrer Policy und die Auswahl für die Felder."""
    return _gp_ansicht(m)


@command(_t("governance/gruppenpolicy/save") | {
    vol.Required("ziel"): str, vol.Required("policy"): vol.Any(None, dict), vol.Optional("base"): int,
    vol.Optional("confirmed"): bool, vol.Optional("undo"): bool}, admin=True)
async def ws_governance_gruppenpolicy_save(hass, conn, msg, m, user, st):
    """Policy für ``standard`` oder ``einheit:<id>`` speichern; ``policy: null`` entfernt sie. Lockern und Entfernen nur
    mit Bestätigung (ADR-0007)."""
    personen = await _gp_personen(hass, m)  # vor dem Lesen des Stands: danach kein await bis zum Speichern
    await _version_pruefen(hass, m, user, GP.PAKET, msg.get("base"))
    cfg = m.config.data
    neu = PA.speichern(cfg, msg["ziel"], msg["policy"])
    if not PA.geaendert(cfg, neu):
        return _gp_ansicht(m)
    if not msg.get("confirmed") and (what := PA.rueckfragen(cfg, msg["ziel"], neu, personen)):
        raise CR.NeedsConfirm(what)
    eintrag = PA.protokoll(GP.einstellungen(cfg), neu, msg["ziel"])
    await _gp_speichern(m, user, neu, "gruppenpolicy_undo" if msg.get("undo") else "gruppenpolicy_save", eintrag)
    return _gp_ansicht(m)


@command(_t("governance/gruppenpolicy/schalten") | {
    vol.Required("aktiv"): bool, vol.Optional("base"): int, vol.Optional("confirmed"): bool,
    vol.Optional("modelle"): _EINSTUFUNG}, admin=True)
async def ws_governance_gruppenpolicy_schalten(hass, conn, msg, m, user, st):
    """Hauptschalter (ADR-0023). Ein- und Ausschalten nur mit Bestätigung; die Rückfrage nennt die Folgen.

    ``modelle``: Einstufung aus der gemeinsamen Liste (ADR-0030). Sie zählt schon für die Rückfrage, gespeichert wird sie
    erst zusammen mit dem Schalter – wer abbricht, hat nichts geändert. Ohne freigegebenes Chatmodell geht es nicht."""
    await _version_pruefen(hass, m, user, GP.PAKET, msg.get("base"))
    cfg = m.config.data
    if GP.einstellungen(cfg)["aktiv"] == msg["aktiv"]:
        return _gp_ansicht(m)
    zeilen = msg.get("modelle") or [] if msg["aktiv"] else []
    mz = MF.sammeln(MZ.einstellungen(cfg), zeilen, user.id, time.time())
    if msg["aktiv"] and not MZ.hat_chatmodell(mz, MF.chatmodelle(m)):
        raise ValueError("Vor dem Einschalten mindestens ein Chatmodell als lokal oder extern einstufen und freigeben. Es muss "
                         "unter „Modelle“ eingeschaltet sein.")
    if not msg.get("confirmed"):
        if not msg["aktiv"]:
            raise CR.NeedsConfirm(PA.AUSSCHALTEN)
        bestand = PA.ohne_klasse(cfg, [s.meta for s in (await m.all_stores()).values()])
        personen = await _gp_personen(hass, m)
        dann, katalog = MF.mit_zulassung(m.config.data, mz), m.group_catalog()
        raise CR.NeedsConfirm(PA.folgen(cfg, personen, user.id, bestand, _gp_ohne_lokales_modell(m, dann, personen),
                                        MF.nicht_freigegeben(dann, katalog), len(katalog), _gp_sprache(m, dann)))
    neu = PA.schalten(cfg, msg["aktiv"])
    if msg["aktiv"]:
        mz = MF.einschalten(mz, MF.katalog(m, True))
        _personenlisten(m, user, MF.mit_zulassung(PA.mit_einstellungen(cfg, neu), mz))
        m.config.data[GOVERNANCE_KEY] = MF.mit_zulassung(cfg, mz)[GOVERNANCE_KEY]
        _einstufung_protokoll(m, user, zeilen)
    await _gp_speichern(m, user, neu, "gruppenpolicy_schalten", PA.protokoll_schalter(msg["aktiv"]))
    await m.modelle_entschieden()
    return _gp_ansicht(m)


@command(_t("governance/gruppenpolicy/meine"))
async def ws_governance_gruppenpolicy_meine(hass, conn, msg, m, user, st):
    """Welche Vorgaben für die eigene Person gelten und woher sie kommen (nur lesend)."""
    return PA.meine(m.config.data, user.id, GROUPS)


# ---------------------------------------------------------------------------------------------------------------------
# Eingebaute Quellen ohne eigene Datenklasse (quellenklasse.py, ADR-0032). Oberfläche: Admin → Gruppen-Policy


@command(_t("governance/quellen/get"), admin=True)
async def ws_governance_quellen_get(hass, conn, msg, m, user, st):
    """Welche Quellen ein Admin für alle gelockert hat."""
    return QK.ansicht(m.config.data)


@command(_t("governance/quellen/setzen") | {
    vol.Required("quelle"): vol.In(list(QK.LOCKERBAR)), vol.Required("gelockert"): bool,
    vol.Optional("confirmed"): bool}, admin=True)
async def ws_governance_quellen_setzen(hass, conn, msg, m, user, st):
    """Eine Quelle für alle lockern (nur mit Bestätigung, ADR-0007) oder wieder als intern zählen."""
    q, locker = msg["quelle"], msg["gelockert"]
    if (q in QK.gelockert(m.config.data)) != locker:
        if locker and not msg.get("confirmed"):
            raise CR.NeedsConfirm([f"{QK.LOCKERBAR[q]} lockern? Danach dürfen auch externe Modelle diese Daten verarbeiten."])
        m.config.data[GOVERNANCE_KEY] = QK.setzen(m.config.data, q, locker)
        await m.config.async_save()
        m.audit.record(AU.EV_ADMIN, _admin_agent(user), "", tool="quelle_gelockert" if locker else "quelle_intern",
                       decision="rule", **QK.protokoll(q, locker))
    return QK.ansicht(m.config.data)


# ---------------------------------------------------------------------------------------------------------------------
# Datenklasse lockern nur über einen Admin (klassenantrag.py): Die Person beantragt, der Admin entscheidet


@command(_t("governance/klasse/beantragen") | {
    vol.Required("art"): vol.In(KA.ARTEN), vol.Required("objekt"): str, vol.Required("klasse"): vol.In(DK.KLASSEN),
    vol.Required("grund"): str})
async def ws_governance_klasse_beantragen(hass, conn, msg, m, user, st):
    """Niedrigere Datenklasse für ein eigenes Projekt oder einen eigenen Zugang beantragen."""
    obj = st.meta[KA.SAMMLUNG[msg["art"]]].get(msg["objekt"])
    if not obj:
        raise ValueError("Projekt oder Zugang nicht gefunden")
    a = KA.stellen(m.config.data, msg["art"], obj, msg["klasse"], msg["grund"], new_id("a"), time.time())
    await st.async_save_meta()
    M.klasse_protokoll(m, user.id, msg["art"], obj, a["von"], a["nach"], "klasse_beantragt")
    m.emit(user.id, {"type": "meta", "section": KA.SAMMLUNG[msg["art"]]})
    return a


async def _ka_offene(hass, m) -> list[dict]:
    namen = {u.id: u.name for u in await hass.auth.async_get_users()}
    stores = await m.all_stores()
    return [{**x, "person_name": namen.get(x["person"]) or x["person"]}
            for x in KA.offene(m.config.data, [(uid, s.meta) for uid, s in stores.items()])]


@command(_t("governance/klasse/antraege"), admin=True)
async def ws_governance_klasse_antraege(hass, conn, msg, m, user, st):
    """Offene Anträge aller Personen: Name, Person, Klassen und Begründung, keine Inhalte."""
    return await _ka_offene(hass, m)


@command(_t("governance/klasse/entscheiden") | {
    vol.Required("person"): str, vol.Required("art"): vol.In(KA.ARTEN), vol.Required("objekt"): str,
    vol.Required("antrag"): str, vol.Required("genehmigt"): bool}, admin=True)
async def ws_governance_klasse_entscheiden(hass, conn, msg, m, user, st):
    """Antrag genehmigen oder ablehnen. Gibt die übrigen offenen Anträge zurück."""
    other = (await m.all_stores()).get(msg["person"])
    obj = other.meta[KA.SAMMLUNG[msg["art"]]].get(msg["objekt"]) if other else None
    a = KA.entscheiden(m.config.data, msg["art"], obj, msg["antrag"], msg["genehmigt"], user.id, time.time())
    if msg["genehmigt"]:
        CR.obj_bump(obj, obj, user.id)  # eine offene Seite der Person speichert sonst ihren alten Stand darüber
    await other.async_save_meta()
    M.klasse_protokoll(m, user.id, msg["art"], obj, a["von"], a["nach"],
                       "klasse_genehmigt" if msg["genehmigt"] else "klasse_abgelehnt", admin=True)
    m.emit(msg["person"], {"type": "meta", "section": KA.SAMMLUNG[msg["art"]]})
    return await _ka_offene(hass, m)

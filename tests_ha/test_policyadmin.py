"""Gruppen-Policy pflegen in einem echten Home Assistant (KI-Strategie P0.22): Schalter mit Rückfrage, Speichern mit
Version, Protokoll, Sicht der Person."""
from __future__ import annotations

DOMAIN = "llmitmir"


async def _ws(client, typ: str, **kw) -> dict:
    await client.send_json_auto_id({"type": f"{DOMAIN}/governance/{typ}", **kw})
    return await client.receive_json()


async def _ok(client, typ: str, **kw):
    msg = await _ws(client, typ, **kw)
    assert msg["success"], msg
    return msg["result"]


def _protokoll(m) -> list[tuple[str, str]]:
    return [(e.get("tool"), (e.get("target") or {}).get("object")) for e in m.audit._buffer if e.get("kind") == "admin_action"]


FREI = {"klasse": "lokal", "zugelassen": True, "herkunft": "H", "hosting": "O"}


def _chatmodell(m) -> None:
    """Ohne freigegebenes Chatmodell lässt sich die Gruppen-Policy nicht einschalten (ADR-0030)."""
    m.config.data["models"] = {"known": [{"id": "haus", "name": "Haus"}]}
    m.config.data["governance"] = {"modellzulassung": {"modelle": {"haus": FREI}}}


async def test_offene_fenster_erfahren_vom_umschalten(hass, llmitmir, hass_ws_client, hass_admin_user, hass_read_only_user):
    """Sperre und Abzeichen im Chat hängen an ``external.nur_lokal_ab``: Jedes offene Panel bekommt den neuen Stand."""
    m = llmitmir["manager"]
    _chatmodell(m)
    m.config.data["allowed_users"] = [hass_admin_user.id, hass_read_only_user.id]
    admin = await hass_ws_client(hass)
    gesehen: list[dict] = []
    m.subscribers.setdefault(hass_read_only_user.id, set()).add(gesehen.append)

    async def ereignisse(typ: str, **kw) -> list[dict]:
        gesehen.clear()
        await _ok(admin, typ, **kw)
        return [e for e in gesehen if e["type"] in ("meta", "models")]

    try:
        an = await ereignisse("gruppenpolicy/schalten", aktiv=True, confirmed=True)
        assert [e["type"] for e in an] == ["meta", "models"] and an[0]["section"] == "all"
        assert an[1]["external"]["nur_lokal_ab"] == "intern"
        assert await ereignisse("gruppenpolicy/schalten", aktiv=True) == []  # nichts geändert, nichts zu melden
        assert [e["type"] for e in await ereignisse("gruppenpolicy/save", ziel="standard", policy={"lebensdauer_tage": 30})] == ["meta", "models"]
        aus = await ereignisse("gruppenpolicy/schalten", aktiv=False, confirmed=True)
        assert [e["type"] for e in aus] == ["meta", "models"] and "nur_lokal_ab" not in aus[1]["external"]
    finally:
        m.subscribers[hass_read_only_user.id].discard(gesehen.append)


async def test_rueckfrage_warnt_ohne_lokales_modell(hass, llmitmir, hass_ws_client, hass_admin_user, hass_read_only_user):
    m = llmitmir["manager"]
    m.config.data["allowed_users"] = [hass_admin_user.id, hass_read_only_user.id]
    admin = await hass_ws_client(hass)

    async def frage() -> str:
        return (await _ws(admin, "gruppenpolicy/schalten", aktiv=True))["error"]["message"]

    m.config.data["models"] = {"known": [{"id": "haus", "name": "Haus"}, {"id": "fern", "name": "Fern", "external": True}]}
    m.config.data["governance"] = {"modellzulassung": {"modelle": {"haus": FREI}}}
    text = await frage()
    assert "nur noch lokale Modelle" in text and "Achtung" not in text
    # nur eine Person darf das lokale Modell benutzen
    m.config.data["model_access"] = {"haus": [hass_admin_user.id]}
    assert "Achtung: 1 von 2 Personen haben kein nutzbares lokales Modell" in await frage()
    # nur ein externes Modell freigegeben: Warnung, aber es geht
    m.config.data["model_access"] = {}
    m.config.data["governance"] = {"modellzulassung": {"aktiv": False, "modelle": {"haus": {**FREI, "klasse": "extern"}}}}
    assert "Achtung: Es gibt kein freigegebenes lokales Modell" in await frage()
    # „unklar“ zählt nicht als Freigabe: Ohne ein Chatmodell geht es gar nicht
    m.config.data["governance"] = {"modellzulassung": {"aktiv": False, "modelle": {"haus": {**FREI, "klasse": "unklar"}}}}
    assert "mindestens ein Chatmodell" in await frage()


async def test_policy_pflegen(hass, llmitmir, hass_ws_client, hass_admin_user, hass_read_only_user,
                              hass_read_only_access_token):
    m = llmitmir["manager"]
    _chatmodell(m)
    m.config.data["allowed_users"] = [hass_admin_user.id, hass_read_only_user.id]
    admin = await hass_ws_client(hass)
    person = await hass_ws_client(hass, hass_read_only_access_token)
    v = await _ok(admin, "gruppenpolicy/get")
    assert v["aktiv"] is False and v["rev"] == 0 and v["werkzeuggruppen"]

    # Nur Admins pflegen; die Person sieht ohne aktive Policy nichts
    for typ, kw in (("get", {}), ("save", {"ziel": "standard", "policy": {}}), ("schalten", {"aktiv": True})):
        assert (await _ws(person, f"gruppenpolicy/{typ}", **kw))["error"]["code"] == "unauthorized"
    assert (await _ok(person, "gruppenpolicy/meine"))["aktiv"] is False

    # Speichern mit Version, veralteter Stand ist ein Konflikt
    v = await _ok(admin, "gruppenpolicy/save", ziel="standard", policy={"lebensdauer_tage": 30}, base=0)
    assert v["rev"] == 1 and v["standard"]["lebensdauer_tage"] == 30
    alt = await _ws(admin, "gruppenpolicy/save", ziel="standard", policy={}, base=0)
    assert alt["error"]["code"] == "conflict"
    falsch = await _ws(admin, "gruppenpolicy/save", ziel="standard", policy={"lebensdauer_tage": 0}, base=1)
    assert falsch["error"]["code"] == "invalid" and "Lebensdauer von Chats" in falsch["error"]["message"]

    # Einschalten nur mit Rückfrage, die die Folgen nennt
    frage = await _ws(admin, "gruppenpolicy/schalten", aktiv=True, base=1)
    assert frage["error"]["code"] == "confirm" and "für 2 von 2 Personen" in frage["error"]["message"]
    assert (await _ok(admin, "gruppenpolicy/get"))["aktiv"] is False
    v = await _ok(admin, "gruppenpolicy/schalten", aktiv=True, base=1, confirmed=True)
    assert v["aktiv"] is True and v["rev"] == 2
    meine = await _ok(person, "gruppenpolicy/meine")
    assert [(f["feld"], f["wert"], f["durchgesetzt"]) for f in meine["felder"]] == [("lebensdauer_tage", 30, False)]
    assert (await _ok(person, "rechte/meine"))["gesperrt"]["code"]

    # Lockern fragt nach
    frage = await _ws(admin, "gruppenpolicy/save", ziel="standard", policy={}, base=2)
    assert frage["error"]["code"] == "confirm" and "lockern" in frage["error"]["message"]

    # Rechte-Rollen: Version und Protokoll
    r = await _ok(admin, "rechte/get")
    assert r["rev"] == 0 and r["wirksam"] == ["erweitert"]
    r = await _ok(admin, "rechte/save", zuordnung={"standard": ["erweitert"]}, base=0)
    assert r == {"geaendert": 1, "rev": 1}
    assert (await _ws(admin, "rechte/save", zuordnung={}, base=0))["error"]["code"] == "conflict"
    assert (await _ok(person, "rechte/meine"))["gesperrt"]["code"] is None

    frage = await _ws(admin, "gruppenpolicy/schalten", aktiv=False)
    assert frage["error"]["code"] == "confirm"
    assert (await _ok(admin, "gruppenpolicy/schalten", aktiv=False, confirmed=True))["aktiv"] is False
    eintraege = _protokoll(m)
    assert ("gruppenpolicy_save", "Gruppen-Policy: Standard: lebensdauer_tage") in eintraege
    assert ("gruppenpolicy_schalten", "Gruppen-Policy: ein") in eintraege
    assert ("gruppenpolicy_schalten", "Gruppen-Policy: aus") in eintraege
    assert ("rechte_save", "Rechte-Rollen: Standard: +erweitert") in eintraege

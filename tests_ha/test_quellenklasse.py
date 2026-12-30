"""Datenklasse eingebauter Quellen in einem echten Home Assistant (KI-Strategie E6): Lockern nur durch Admins, mit Rückfrage
und Protokoll; die Klasse an den Daten einer Kachel."""
from __future__ import annotations

from custom_components.llmitmir import quellenklasse as QK

DOMAIN = "llmitmir"


async def _ws(client, typ: str, **kw) -> dict:
    await client.send_json_auto_id({"type": f"{DOMAIN}/{typ}", **kw})
    return await client.receive_json()


def _protokoll(m) -> list[tuple[str, str]]:
    return [(e.get("tool"), (e.get("target") or {}).get("object")) for e in m.audit._buffer if e.get("kind") == "admin_action"]


async def test_admin_lockert_eine_quelle_mit_rueckfrage_und_protokoll(hass, llmitmir, hass_ws_client):
    m, admin = llmitmir["manager"], await hass_ws_client(hass)
    m.config.data["governance"] = {"gruppenpolicy": {"aktiv": True}}
    stand = (await _ws(admin, "governance/quellen/get"))["result"]
    assert [q["id"] for q in stand] == list(QK.LOCKERBAR) and not any(q["gelockert"] for q in stand)

    frage = await _ws(admin, "governance/quellen/setzen", quelle="kacheln", gelockert=True)
    assert frage["error"]["code"] == "confirm" and not QK.gelockert(m.config.data) and not _protokoll(m)

    ja = await _ws(admin, "governance/quellen/setzen", quelle="kacheln", gelockert=True, confirmed=True)
    assert [q["id"] for q in ja["result"] if q["gelockert"]] == ["kacheln"]
    assert m.config.data["governance"]["gruppenpolicy"] == {"aktiv": True}
    assert _protokoll(m) == [("quelle_gelockert", "Kacheln ohne Projekt: gelockert")]

    # strenger geht ohne Rückfrage; dasselbe noch einmal ändert und protokolliert nichts
    for _ in range(2):
        assert (await _ws(admin, "governance/quellen/setzen", quelle="kacheln", gelockert=False))["success"]
    assert not QK.gelockert(m.config.data)
    assert _protokoll(m)[1:] == [("quelle_intern", "Kacheln ohne Projekt: gilt als intern")]

    falsch = await _ws(admin, "governance/quellen/setzen", quelle="werkbank", gelockert=True, confirmed=True)
    assert not falsch["success"] and not QK.gelockert(m.config.data)


async def test_ohne_adminrecht_geht_nichts(hass, llmitmir, hass_ws_client, hass_read_only_access_token, hass_read_only_user):
    m = llmitmir["manager"]
    m.config.data["allowed_users"] = [hass_read_only_user.id]
    person = await hass_ws_client(hass, hass_read_only_access_token)
    assert not (await _ws(person, "governance/quellen/get"))["success"]
    assert not (await _ws(person, "governance/quellen/setzen", quelle="kacheln", gelockert=True, confirmed=True))["success"]
    assert not QK.gelockert(m.config.data) and not _protokoll(m)


async def test_daten_einer_kachel_behalten_die_hoechste_klasse(hass, llmitmir, hass_ws_client, hass_admin_user):
    m, admin = llmitmir["manager"], await hass_ws_client(hass)
    antwort = await _ws(admin, "tile/save", tile={"name": "Wert", "kind": "stat", "description": "Zahl",
                                                  "source": {"type": "model"}})
    assert antwort["success"], antwort
    uid = hass_admin_user.id
    st = await m.user_store(uid)
    kachel = next(iter(st.meta["tiles"].values()))
    daten = {"headline": "1", "status": "ok", "data": {"value": 1}}
    assert "klasse" not in await m.boards.write_data(uid, kachel, daten, by="chat")
    assert (await m.boards.write_data(uid, kachel, daten, by="chat", klasse="intern"))["klasse"] == "intern"
    assert (await m.boards.write_data(uid, kachel, daten, by="chat"))["klasse"] == "intern"
    await m.boards.clear_data(hass_admin_user, uid, kachel["id"])
    assert "klasse" not in await m.boards.write_data(uid, kachel, daten, by="chat")

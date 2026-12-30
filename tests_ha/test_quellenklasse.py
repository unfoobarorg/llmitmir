"""Datenklasse eingebauter Quellen in einem echten Home Assistant (KI-Strategie E6): Lockern nur durch Admins, mit Rückfrage
und Protokoll; die Klasse an den Daten einer Kachel."""
from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

from custom_components.llmitmir import datalock as DL
from custom_components.llmitmir import quellenklasse as QK
from custom_components.llmitmir.agent import Run, ToolContext
from custom_components.llmitmir.tools import REGISTRY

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
    assert "Kacheln ohne Projekt lockern? Danach dürfen auch externe" in frage["error"]["message"]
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


async def test_code_werkzeuge_auf_dem_echten_weg(hass, llmitmir, hass_admin_user):
    """``ToolContext.execute`` samt echtem Zurückgeben: Der öffentliche Ordner macht nichts intern, ein interner weiterer Ordner
    zählt auch noch, wenn er nicht mehr zur Session gehört."""
    m, uid = llmitmir["manager"], hass_admin_user.id
    m.config.data["governance"] = {"gruppenpolicy": {"aktiv": True}, "rechte": {"standard": ["erweitert"]}}
    st = await m.user_store(uid)
    for zid, name, klasse in (("z1", "Ablage", "intern"), ("z2", "Wetter", "oeffentlich")):
        st.meta["credentials"][zid] = {"id": zid, "name": name, "type": "webdav", "datenklasse": klasse, "fields": {
            "url": f"https://{name.lower()}.example.org", "username": "u", "password": "app-pw-123456"}}  # secret-scan:ignore (Platzhalter)
    st.meta["projects"]["p1"] = {"id": "p1", "name": "Offen", "datenklasse": "oeffentlich", "credentials": ["z1", "z2"]}
    chat = await m.create_chat(uid, "code", "p1")
    chat["env"] = {"art": "nextcloud", "zugang": "z2", "ordner": "wetter"}

    async def aufruf(name: str, args: dict) -> str | None:
        ctx = ToolContext(m, hass_admin_user, st, chat, Run(id="r1", user_id=uid, chat_id=chat["id"], kind="code"), None)
        res = await ctx.execute({"id": "t", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}})
        assert res["status"] == "ok", res
        return DL.klasse_von(chat)

    with patch.object(REGISTRY["code_read"], "handler", AsyncMock(return_value="Inhalt")):
        assert await aufruf("code_read", {"pfad": "a.md"}) == "oeffentlich"
        chat["env_extra"] = [{"art": "nextcloud", "zugang": "z1", "ordner": "plan", "name": "plan", "quelle": "freigabe",
                              "recht": "lesen"}]
        assert await aufruf("code_read", {"pfad": "b.md", "ordner": "plan"}) == "intern"
    assert await aufruf("code_ordner_zurueckgeben", {"ordner": "plan"}) == "intern"
    assert chat["env_extra"] == [] and not any(q["art"] == DL.Q_WERKZEUG for q in DL.klasse_quellen(chat))


async def test_bestandsliste_auf_dem_echten_weg(hass, llmitmir, hass_ws_client, hass_admin_user):
    """„Welche Projekte habe ich?“ lässt den Chat frei: Internes nur mit Namen, Vertrauliches nur als Anzahl, auch bei Kacheln."""
    m, uid, admin = llmitmir["manager"], hass_admin_user.id, await hass_ws_client(hass)
    st = await m.user_store(uid)
    for pid, name, klasse in (("p1", "Webseite", "oeffentlich"), ("p2", "Planung", "intern"), ("p3", "Personal", "vertraulich")):
        st.meta["projects"][pid] = {"id": pid, "name": name, "description": f"Text {pid}", "datenklasse": klasse}
    antwort = await _ws(admin, "tile/save", tile={"name": "Wert", "kind": "stat", "description": "Zahl", "source": {"type": "model"}})
    assert antwort["success"], antwort
    chat = await m.create_chat(uid, "chat")

    async def liste() -> str:
        ctx = ToolContext(m, hass_admin_user, st, chat, Run(id="r1", user_id=uid, chat_id=chat["id"], kind="chat"), None)
        res = await ctx.execute({"id": "t", "type": "function", "function": {"name": "llmitmir_info", "arguments": "{}"}})
        assert res["status"] == "ok", res
        return res["content"].split("# Bestand", 1)[1]

    ohne = await liste()
    assert "Text p3" in ohne and "Kachel Wert (stat, Modell)" in ohne and "Hier fehlen" not in ohne
    m.config.data["governance"] = {"gruppenpolicy": {"aktiv": True}}
    mit = await liste()
    assert "Text p1" in mit and "- Planung\n" in mit and "- Vertraulich, ohne Namen: 1\n" in mit and "- Kachel Wert\n" in mit
    assert not any(x in mit for x in ("Text p2", "Text p3", "Personal")) and DL.klasse_von(chat) is None

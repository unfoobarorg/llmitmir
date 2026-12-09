"""Modellgruppen gegen ein echtes Home Assistant: Startgruppen, Speichern im Admin, Gruppe im Modellmenü (modelgroups.py)."""
from __future__ import annotations

DOMAIN = "llmitmir"
KNOWN = [{"id": "llama", "name": "Llama", "status": "ready"},
         {"id": "saia-claude", "name": "Claude (SAIA)", "status": "ready", "external": True}]


async def _ws(client, typ: str, **kw) -> dict:
    await client.send_json_auto_id({"type": f"{DOMAIN}/{typ}", **kw})
    return await client.receive_json()


async def _ok(client, typ: str, **kw):
    msg = await _ws(client, typ, **kw)
    assert msg["success"], msg
    return msg["result"]


def _with_models(m) -> None:
    m.config.data["models"] = {"known": [dict(x) for x in KNOWN], "enabled": [x["id"] for x in KNOWN]}


async def test_start_groups_once_models_are_known(hass, llmitmir):
    m = llmitmir["manager"]
    assert "model_groups" not in m.config.data  # ohne Modelle noch keine Gruppen
    _with_models(m)
    assert m.sync_groups(save=False)
    mg = m.config.data["model_groups"]
    assert [g["name"] for g in mg["groups"]] == ["GWDG lokal", "Extern"]
    assert mg["assign"]["llama"] == mg["groups"][0]["id"] and mg["assign"]["saia-claude"] == mg["groups"][1]["id"]
    assert not m.sync_groups(save=False)  # nur einmal


async def test_admin_saves_groups_and_the_chat_sees_them(hass, llmitmir, hass_ws_client, hass_admin_user):
    m = llmitmir["manager"]
    _with_models(m)
    m.sync_groups(save=False)
    admin = await hass_ws_client(hass)
    view = await _ok(admin, "admin/get")
    mg = view["model_groups"]
    assert "seen" not in mg
    local, ext = mg["groups"]
    # umbenennen, Hinweis, eingeklappt, ein Modell nach „Nicht zugeordnet“: nicht heikel
    new = {"groups": [{**ext, "hint": "Keine sensiblen Daten.", "collapsed": True}, {**local, "name": "Hier"}],
           "assign": {"saia-claude": ext["id"]}}
    view = await _ok(admin, "admin/save", config={"model_groups": new}, base={"model_groups": 0})
    assert [g["name"] for g in view["model_groups"]["groups"]] == ["Extern", "Hier"]
    assert view["revisions"]["model_groups"] == 1
    assert m.config.data["model_groups"]["seen"]  # „zuletzt angeboten“ bleibt beim Server
    boot = await _ok(admin, "bootstrap")
    assert boot["model_groups"][0] == {"id": ext["id"], "name": "Extern", "hint": "Keine sensiblen Daten.", "collapsed": True}
    groups = {x["id"]: x.get("group") for x in boot["models"]}
    assert groups["llama"] is None  # steht im Chat unter „Weitere“
    # Gruppen ändern keine Freigaben: das externe Modell bekommt nur, wer gelistet ist
    assert "saia-claude" not in groups


async def test_deleting_a_group_needs_confirmation(hass, llmitmir, hass_ws_client):
    m = llmitmir["manager"]
    _with_models(m)
    m.sync_groups(save=False)
    admin = await hass_ws_client(hass)
    local, ext = (await _ok(admin, "admin/get"))["model_groups"]["groups"]
    cut = {"groups": [local], "assign": {"llama": local["id"]}}
    msg = await _ws(admin, "admin/save", config={"model_groups": cut})
    assert not msg["success"] and msg["error"]["code"] == "confirm" and "Extern" in msg["error"]["message"]
    assert len(m.config.data["model_groups"]["groups"]) == 2
    await _ok(admin, "admin/save", config={"model_groups": cut}, confirmed=True)
    assert [g["name"] for g in m.config.data["model_groups"]["groups"]] == ["GWDG lokal"]


async def test_admin_order_reaches_the_model_menu(hass, llmitmir, hass_ws_client):
    """D1: die gezogene Reihenfolge wird gespeichert und kommt als „rank“ im Modellmenü an."""
    m = llmitmir["manager"]
    _with_models(m)
    m.sync_groups(save=False)
    admin = await hass_ws_client(hass)
    mg = (await _ok(admin, "admin/get"))["model_groups"]
    view = await _ok(admin, "admin/save", config={"model_groups": {**mg, "order": ["llama", "llama", "neu"]}},
                     base={"model_groups": 0})
    assert view["model_groups"]["order"] == ["llama", "neu"]
    boot = await _ok(admin, "bootstrap")
    assert {x["id"]: x.get("rank") for x in boot["models"]}["llama"] == 0


async def test_most_used_models_reach_the_menu(hass, llmitmir, hass_ws_client, hass_admin_user):
    """D4: die meistgenutzten Modelle kommen als „model_top“ an – nur solche, die die Person nutzen darf."""
    from custom_components.llmitmir import modeluse as MU

    m = llmitmir["manager"]
    _with_models(m)
    st = await m.user_store(hass_admin_user.id)
    for _ in range(3):
        MU.count(st.meta, "llama")
    MU.count(st.meta, "saia-claude")  # extern und nicht freigegeben: erscheint nicht
    MU.count(st.meta, "gibt-es-nicht")
    admin = await hass_ws_client(hass)
    boot = await _ok(admin, "bootstrap")
    assert boot["model_top"] == ["llama"]

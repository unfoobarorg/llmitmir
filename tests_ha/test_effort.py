"""Effort gegen ein echtes Home Assistant (effort.py): Stufen je Modell, je Chat speichern, Standard im Admin."""
from __future__ import annotations

DOMAIN = "llmitmir"
KNOWN = [{"id": "openai-gpt-oss-120b", "name": "GPT OSS 120B", "status": "ready"},
         {"id": "qwen3-235b", "name": "Qwen3 235B", "status": "ready"}]


async def _ws(client, typ: str, **kw) -> dict:
    await client.send_json_auto_id({"type": f"{DOMAIN}/{typ}", **kw})
    return await client.receive_json()


async def _ok(client, typ: str, **kw):
    msg = await _ws(client, typ, **kw)
    assert msg["success"], msg
    return msg["result"]


async def test_effort_levels_chat_choice_and_admin_default(hass, llmitmir, hass_ws_client, hass_admin_user):
    m = llmitmir["manager"]
    m.config.data["models"] = {"known": [dict(x) for x in KNOWN], "enabled": [x["id"] for x in KNOWN]}
    admin = await hass_ws_client(hass)
    boot = await _ok(admin, "bootstrap")
    levels = {x["id"]: x.get("effort_levels") for x in boot["models"]}
    assert levels["openai-gpt-oss-120b"] == ["low", "medium", "high"] and levels["qwen3-235b"] == []
    # je Chat: gesäubert gespeichert, "" = Standard des Modells
    chat = await _ok(admin, "chat/create", kind="chat")
    await _ok(admin, "chat/update", chat_id=chat["id"], effort="HIGH")
    st = await m.user_store(hass_admin_user.id)
    assert (await st.async_get_chat(chat["id"]))["effort"] == "high"
    await _ok(admin, "chat/update", chat_id=chat["id"], effort="quatsch")
    assert (await st.async_get_chat(chat["id"]))["effort"] == ""
    # Standard je Modell im Admin (Modell-Popup)
    view = await _ok(admin, "admin/get")
    assert view["effort_levels"]["openai-gpt-oss-120b"] == ["low", "medium", "high"]
    models = {k: view["models"][k] for k in ("enabled", "defaults", "context") if k in view["models"]}
    view = await _ok(admin, "admin/save", config={"models": {**models, "effort": {"openai-gpt-oss-120b": "low", "qwen3-235b": ""}}},
                     base={"models": view["revisions"].get("models", 0)})
    assert m.config.data["models"]["effort"] == {"openai-gpt-oss-120b": "low"}
    run_chat = {"model": "openai-gpt-oss-120b", "effort": ""}
    assert m.effort_for(run_chat, "") == "low"           # Admin-Standard
    assert m.effort_for({**run_chat, "effort": "high"}, "") == "high"  # Wahl im Chat gewinnt
    assert m.effort_for({"model": "qwen3-235b", "effort": "high"}, "") == ""  # Modell ohne Effort

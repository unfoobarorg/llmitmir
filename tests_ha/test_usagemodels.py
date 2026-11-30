"""Seite „Nutzung“: Ein Chat zählt Anfragen und Tokens je Modell, usage/history liefert sie je Zeitraum – nur eigene Werte."""
from __future__ import annotations

import time

DOMAIN = "llmitmir"
MODEL = "glm-5.3"


async def _ws(client, typ: str, **kw) -> dict:
    await client.send_json_auto_id({"type": f"{DOMAIN}/{typ}", **kw})
    return await client.receive_json()


async def test_chat_counts_per_model_and_history_shows_own_values(hass, llmitmir, hass_ws_client, hass_admin_user):
    from custom_components.llmitmir import models as MS

    m = llmitmir["manager"]
    fresh = [{"id": MODEL, "name": "GLM 5.3", "status": "ready", "demand": 0, "input": ["text"], "output": ["text"]}]
    known, _ = MS.merge_known([], fresh, time.time())
    m.config.data["models"] = {"known": known, "enabled": [MODEL], "context": {MODEL: 32768}}
    m.config.data["shared_key"] = "sk-test"
    m._models_at = time.time()  # keine Abfrage beim Anbieter
    chat = await m.create_chat(hass_admin_user.id, "chat", model=MODEL)
    st = await m.user_store(hass_admin_user.id)
    chat = await st.async_get_chat(chat["id"])
    chat["title"] = "Nutzung"  # fester Titel: kein Titelaufruf im Hintergrund
    await st.async_save_chat(chat)

    async def fake_stream(key, body, **kw):
        yield {"choices": [{"delta": {"content": "Fertig"}}]}
        yield {"choices": [], "usage": {"prompt_tokens": 1200, "completion_tokens": 30}}

    m.provider.chat_stream = fake_stream
    admin = await hass_ws_client(hass)
    msg = await _ws(admin, "chat/send", chat_id=chat["id"], text="Hallo")
    assert msg["success"], msg
    await m.runs[msg["result"]["run_id"]].task

    res = (await _ws(admin, "usage/history"))["result"]
    assert set(res["by_model"]) == {"1", "7", "30", "90"}
    today = res["by_model"]["1"]
    row = next(r for r in today["models"] if r["model"] == MODEL)
    assert row["requests"] == 1 and row["prompt"] == 1200 and row["completion"] == 30 and row["eur"] == 0
    assert today["untracked"] == {"requests": 0, "tokens": 0}
    assert res["by_model"]["90"]["models"][0]["model"] == MODEL

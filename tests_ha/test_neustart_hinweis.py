"""Ein Neustart von Home Assistant bricht einen laufenden Auftrag ab – der Chat sagt es der Person (interrupted.py).

Vorher (Befund 01.12.2026): Wartete ein Lauf auf eine Freigabe-Karte und Home Assistant startete neu, war danach nur
noch die eigene Nachricht zu sehen – ohne Antwort und ohne Hinweis, dass man sie neu anstoßen muss.
"""
from __future__ import annotations

import asyncio
import time

DOMAIN = "llmitmir"
MODEL = "glm-5.3"


async def _ws(client, typ: str, **kw) -> dict:
    await client.send_json_auto_id({"type": f"{DOMAIN}/{typ}", **kw})
    return await client.receive_json()


def _with_models(m) -> None:
    from custom_components.llmitmir import models as MS

    fresh = [{"id": MODEL, "name": "GLM 5.3", "status": "ready", "demand": 0, "input": ["text"], "output": ["text"]}]
    known, _ = MS.merge_known([], fresh, time.time())
    m.config.data["models"] = {"known": known, "enabled": [MODEL]}
    m.config.data["shared_key"] = "sk-test"
    m._models_at = time.time()


async def test_a_run_cancelled_by_the_shutdown_leaves_a_note(hass, llmitmir, hass_ws_client, hass_admin_user):
    from custom_components.llmitmir import interrupted as IR

    m = llmitmir["manager"]
    _with_models(m)
    uid = hass_admin_user.id
    chat = await m.create_chat(uid, "chat", model=MODEL)
    events: list[dict] = []
    unsub = m.subscribe(uid, events.append)
    started = asyncio.Event()

    async def hanging_stream(key, body, **kw):
        started.set()
        await asyncio.Event().wait()  # der Anbieter antwortet nicht, bis der Neustart kommt
        yield {}

    m.provider.chat_stream = hanging_stream
    client = await hass_ws_client(hass)
    msg = await _ws(client, "chat/send", chat_id=chat["id"], text="Schreib Kim", tools=[])
    assert msg["success"], msg
    run = m.runs[msg["result"]["run_id"]]
    await asyncio.wait_for(started.wait(), 5)

    m.unloading = True  # so wie beim Herunterfahren: Home Assistant bricht die Hintergrund-Aufgaben ab
    run.task.cancel("Home Assistant is stopping")
    try:
        await run.task
    except asyncio.CancelledError:
        pass
    m.unloading = False

    st = await m.user_store(uid)
    saved = await st.async_get_chat(chat["id"])
    assert saved["status"] == "stopped" and saved["messages"][-1]["error"] == IR.NOTE
    assert saved["messages"][-1]["interrupted"] is True
    assert any(e.get("type") == "message" and e["message"].get("error") == IR.NOTE for e in events)
    unsub()


async def test_a_chat_still_running_after_a_hard_restart_gets_the_note_once(hass, llmitmir, hass_admin_user):
    from custom_components.llmitmir import interrupted as IR

    m = llmitmir["manager"]
    uid = hass_admin_user.id
    st = await m.user_store(uid)
    chat = {"id": "rs1", "kind": "chat", "model": MODEL, "title": "x", "status": "running",
            "messages": [{"id": "u1", "role": "user", "content": "Schreib Kim", "created": 1.0}]}
    await st.async_save_chat(chat)
    await st.async_flush()

    m.users.pop(uid)  # wie nach einem Neustart: die Daten der Person werden neu geladen
    st2 = await m.user_store(uid)
    healed = await st2.async_get_chat("rs1")
    assert healed["status"] == "stopped" and [x.get("error") for x in healed["messages"]] == [None, IR.NOTE]
    assert st2.meta["chats"]["rs1"]["status"] == "stopped"
    await st2.async_flush()

    m.users.pop(uid)  # noch ein Neustart: kein zweiter Hinweis
    st3 = await m.user_store(uid)
    assert len((await st3.async_get_chat("rs1"))["messages"]) == 2

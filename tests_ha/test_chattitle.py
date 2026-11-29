"""Chat-Titel aus dem Inhalt: nach der ersten Antwort schreibt ein sparsames Modell im Hintergrund einen kurzen Titel."""
from __future__ import annotations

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
    m._models_at = time.time()  # keine Abfrage beim Anbieter


def _fake(bodies: list[dict], title: str):
    async def fake_stream(key, body, **kw):
        bodies.append(body)
        is_title = body["messages"][0]["role"] == "system" and "Chats für eine Seitenleiste" in body["messages"][0]["content"]
        yield {"choices": [{"delta": {"content": title if is_title else "Hier ist die Antwort zum Thermostat."}}]}
    return fake_stream


async def _drain(hass, m) -> None:
    for _ in range(5):
        await hass.async_block_till_done()
        if not m._titling:
            break


async def test_title_comes_from_the_content_after_the_first_answer(hass, llmitmir, hass_ws_client, hass_admin_user):
    m = llmitmir["manager"]
    _with_models(m)
    bodies: list[dict] = []
    m.provider.chat_stream = _fake(bodies, "Titel: „Thermostat Wohnzimmer einbinden“.")
    admin = await hass_ws_client(hass)
    chat = await m.create_chat(hass_admin_user.id, "chat", model=MODEL)
    msg = await _ws(admin, "chat/send", chat_id=chat["id"], text="Hallo, kannst du mir kurz was erklären? Mein Thermostat",
                    tools=[])
    assert msg["success"], msg
    await m.runs[msg["result"]["run_id"]].task
    await _drain(hass, m)

    st = await m.user_store(hass_admin_user.id)
    chat = await st.async_get_chat(chat["id"])
    assert chat["title"] == "Thermostat Wohnzimmer einbinden"
    assert chat["title_auto"] is True and chat["title_gen"] == 1
    title_body = bodies[-1]
    assert title_body["chat_template_kwargs"] == {"enable_thinking": False}
    assert "Thermostat" in title_body["messages"][1]["content"]

    # eine zweite Frage schreibt den Titel nicht gleich wieder neu
    n = len(bodies)
    msg = await _ws(admin, "chat/send", chat_id=chat["id"], text="Und die Batterie?", tools=[])
    await m.runs[msg["result"]["run_id"]].task
    await _drain(hass, m)
    assert len(bodies) == n + 1


async def test_a_renamed_chat_keeps_its_name(hass, llmitmir, hass_ws_client, hass_admin_user):
    m = llmitmir["manager"]
    _with_models(m)
    bodies: list[dict] = []
    m.provider.chat_stream = _fake(bodies, "Thermostat Wohnzimmer")
    admin = await hass_ws_client(hass)
    chat = await m.create_chat(hass_admin_user.id, "chat", model=MODEL)
    assert (await _ws(admin, "chat/update", chat_id=chat["id"], title="Mein Name"))["success"]
    msg = await _ws(admin, "chat/send", chat_id=chat["id"], text="Wie stelle ich das Thermostat ein?", tools=[])
    await m.runs[msg["result"]["run_id"]].task
    await _drain(hass, m)

    st = await m.user_store(hass_admin_user.id)
    chat = await st.async_get_chat(chat["id"])
    assert chat["title"] == "Mein Name" and len(bodies) == 1

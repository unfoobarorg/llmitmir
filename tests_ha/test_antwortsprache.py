"""Sprache der Antwort (Rückmeldung 30.11.2026) gegen ein echtes Home Assistant.

Mit englischer Oberfläche bekommt das Modell die Regel „antworte in der Sprache der letzten Nachricht“ gleich nach der
Einleitung – nicht mehr „schreib auf Englisch, solange …“. Geplante Aufgaben schreiben ihren Bericht in der Sprache
der Oberfläche.
"""
from __future__ import annotations

import time

MODEL = "glm-5.3"


def _setup(m) -> None:
    from custom_components.llmitmir import models as MS

    fresh = [{"id": MODEL, "name": "GLM 5.3", "status": "ready", "demand": 0, "input": ["text"], "output": ["text"]}]
    known, _ = MS.merge_known([], fresh, time.time())
    m.config.data["models"] = {"known": known, "enabled": [MODEL]}
    m.config.data["shared_key"] = "sk-test"
    m._models_at = time.time()


async def test_english_interface_still_answers_in_the_language_of_the_message(hass, llmitmir, hass_admin_user):
    m = llmitmir["manager"]
    _setup(m)
    uid = hass_admin_user.id
    st = await m.user_store(uid)
    st.meta["settings"]["language"] = "en"
    assert m.lang(uid) == "en"
    chat = await m.create_chat(uid, "chat", model=MODEL)
    bodies: list[dict] = []

    async def fake(key, body, **kw):
        bodies.append(body)
        first = body["messages"][0]
        if "Chats für eine Seitenleiste" in str(first.get("content") or ""):
            yield {"choices": [{"delta": {"content": "Thermostat setup"}, "finish_reason": "stop"}]}
            return
        yield {"choices": [{"delta": {"content": "Gern, so geht es."}, "finish_reason": "stop"}]}

    m.provider.chat_stream = fake
    run_id = await m.send(hass_admin_user, chat["id"], "Wie binde ich mein Thermostat ein?", tools=[])
    await m.runs[run_id].task
    system = str(bodies[0]["messages"][0]["content"])
    rule = system.index("## Sprache der Antwort\nAntworte immer in der Sprache der letzten Nachricht der Person")
    assert rule < system.index("## Home Assistant")  # vor dem übrigen Wissen
    assert "auch wenn die Oberfläche auf Englisch steht" in system
    assert "Schreib deshalb auf Englisch" not in system and "Schreib den Bericht" not in system

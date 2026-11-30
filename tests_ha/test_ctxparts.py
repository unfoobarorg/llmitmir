"""Session Rail: Nach einer Antwort liegt am Chat der Kontext nach Art (chat.ctx), hochgerechnet auf die echten Tokens."""
from __future__ import annotations

import time

DOMAIN = "llmitmir"
MODEL = "glm-5.3"


async def _ws(client, typ: str, **kw) -> dict:
    await client.send_json_auto_id({"type": f"{DOMAIN}/{typ}", **kw})
    return await client.receive_json()


def _with_models(m, context: int) -> None:
    from custom_components.llmitmir import models as MS

    fresh = [{"id": MODEL, "name": "GLM 5.3", "status": "ready", "demand": 0, "input": ["text"], "output": ["text"]}]
    known, _ = MS.merge_known([], fresh, time.time())
    m.config.data["models"] = {"known": known, "enabled": [MODEL], "context": {MODEL: context}}
    m.config.data["shared_key"] = "sk-test"
    m._models_at = time.time()  # keine Abfrage beim Anbieter


async def test_answer_stores_context_by_kind_with_trimming_and_skills(hass, llmitmir, hass_ws_client, hass_admin_user):
    m = llmitmir["manager"]
    _with_models(m, 8192)
    m.config.data["ctx_monitor"] = {"compact": False}  # hier geht es ums Kürzen, nicht ums Zusammenfassen (ADR 0017)
    chat = await m.create_chat(hass_admin_user.id, "chat", model=MODEL)
    st = await m.user_store(hass_admin_user.id)
    st.meta["memory"] = "Ich heiße Test und mag kurze Antworten."
    chat = await st.async_get_chat(chat["id"])
    chat["title"] = "Langer Verlauf"  # fester Titel: kein Titelaufruf im Hintergrund
    chat["tools"] = ["skills"]
    # ein früh geladener Skill, danach viel Verlauf: beim Kürzen fällt er heraus
    chat["messages"].append({"id": "u0", "role": "user", "content": "Lade den Skill", "created": time.time()})
    chat["messages"].append({"id": "a0", "role": "assistant", "content": "",
                             "tool_calls": [{"id": "k1", "type": "function", "function": {"name": "skill_load", "arguments": "{}"}}]})
    chat["messages"].append({"id": "t0", "role": "tool", "tool_call_id": "k1", "name": "skill_load", "args": {"name": "Alt"},
                             "status": "ok", "content": "# Skill: Alt\nAlte Anleitung"})
    long = "Lorem ipsum dolor sit amet. " * 50
    for i in range(40):
        chat["messages"].append({"id": f"u{i + 1}", "role": "user", "content": f"Frage {i}: {long}", "created": time.time()})
        chat["messages"].append({"id": f"a{i + 1}", "role": "assistant", "content": f"Antwort {i}: {long}"})
    await st.async_save_chat(chat)

    async def fake_stream(key, body, **kw):
        yield {"choices": [{"delta": {"content": "Fertig"}}]}
        yield {"choices": [], "usage": {"prompt_tokens": 5000, "completion_tokens": 7}}

    m.provider.chat_stream = fake_stream
    admin = await hass_ws_client(hass)
    msg = await _ws(admin, "chat/send", chat_id=chat["id"], text="Und jetzt?", tools=["skills"])
    assert msg["success"], msg
    await m.runs[msg["result"]["run_id"]].task

    chat = await st.async_get_chat(chat["id"])
    ctx = chat["ctx"]
    assert ctx["model"] == MODEL and ctx["estimated"] is False
    assert sum(p["tokens"] for p in ctx["parts"]) == 5000 + 7
    kinds = {p["kind"] for p in ctx["parts"]}
    assert {"system", "instructions", "messages", "tools"} <= kinds
    toks = [p["tokens"] for p in ctx["parts"]]
    assert toks == sorted(toks, reverse=True)
    assert ctx["trimmed"]["dropped"] > 0                                   # der lange Verlauf wurde gekürzt
    assert {"name": "Alt", "source": "loaded", "tokens": 0, "state": "weg", "id": None, "central": False} in ctx["skills"]
    assert chat["usage"]["context_model"] == MODEL
    # chat/get liefert die Aufschlüsselung mit (die Rail liest sie dort)
    got = await _ws(admin, "chat/get", chat_id=chat["id"])
    assert got["result"]["chat"]["ctx"]["parts"] == ctx["parts"]

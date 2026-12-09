"""Schleifenschutz gegen ein echtes Home Assistant: Ein Modell, das immer denselben Aufruf macht, bekommt erst einen
Hinweis (Aufruf nicht ausgeführt) und wird dann mit einer verständlichen Meldung angehalten. Hört es nach dem Hinweis
auf, läuft die Antwort normal zu Ende."""
from __future__ import annotations

import json
import time

MODEL = "glm-5.3"


def _setup(m) -> None:
    from custom_components.llmitmir import models as MS

    fresh = [{"id": MODEL, "name": "GLM 5.3", "status": "ready", "demand": 0, "input": ["text"], "output": ["text"]}]
    known, _ = MS.merge_known([], fresh, time.time())
    m.config.data["models"] = {"known": known, "enabled": [MODEL]}
    m.config.data["shared_key"] = "sk-test"
    m._models_at = time.time()


def _same_call(i: int) -> dict:
    return {"choices": [{"delta": {"tool_calls": [{"index": 0, "id": f"t{i}", "function": {
        "name": "llmitmir_info", "arguments": json.dumps({"bereich": "skills"})}}]}, "finish_reason": "tool_calls"}]}


def _is_main(body: dict) -> bool:
    return "Chats für eine Seitenleiste" not in str(body["messages"][0].get("content") or "")


async def test_endless_same_call_is_stopped_with_a_clear_message(hass, llmitmir, hass_admin_user):
    from custom_components.llmitmir import loopguard as LG

    m = llmitmir["manager"]
    _setup(m)
    uid = hass_admin_user.id
    chat = await m.create_chat(uid, "chat", model=MODEL)
    st = await m.user_store(uid)
    n = 0

    async def fake(key, body, **kw):
        nonlocal n
        if not _is_main(body):
            yield {"choices": [{"delta": {"content": "Titel"}, "finish_reason": "stop"}]}
            return
        n += 1
        yield _same_call(n)

    m.provider.chat_stream = fake
    run_id = await m.send(hass_admin_user, chat["id"], "Welche Skills habe ich?", tools=[])
    await m.runs[run_id].task

    saved = await st.async_get_chat(chat["id"])
    tools = [x for x in saved["messages"] if x.get("role") == "tool"]
    done = [x for x in tools if not x.get("loop")]
    skipped = [x for x in tools if x.get("loop")]
    assert n == LG.STOP_AT                                   # nicht 100-mal: nach fünf gleichen Schritten Schluss
    assert len(done) == LG.WARN_AT - 1                       # ausgeführt nur, bis die Wiederholung erkannt ist
    assert len(skipped) == LG.STOP_AT - LG.WARN_AT + 1 and "Du wiederholst dich" in skipped[0]["content"]
    assert saved["last_run"]["status"] == "error"
    assert saved["messages"][-1]["error"].startswith("Abgebrochen: Das Modell hat 5-mal denselben Werkzeugaufruf")


async def test_model_that_stops_after_the_hint_finishes_normally(hass, llmitmir, hass_admin_user):
    m = llmitmir["manager"]
    _setup(m)
    uid = hass_admin_user.id
    chat = await m.create_chat(uid, "chat", model=MODEL)
    st = await m.user_store(uid)
    n = 0

    async def fake(key, body, **kw):
        nonlocal n
        if not _is_main(body):
            yield {"choices": [{"delta": {"content": "Titel"}, "finish_reason": "stop"}]}
            return
        n += 1
        if "Du wiederholst dich" in json.dumps(body["messages"][-1:], ensure_ascii=False):
            yield {"choices": [{"delta": {"content": "Du hast keine Skills."}, "finish_reason": "stop"}]}
        else:
            yield _same_call(n)

    m.provider.chat_stream = fake
    run_id = await m.send(hass_admin_user, chat["id"], "Welche Skills habe ich?", tools=[])
    await m.runs[run_id].task

    saved = await st.async_get_chat(chat["id"])
    assert saved["last_run"]["status"] == "done" and not saved["last_run"]["error"]
    assert saved["messages"][-1]["content"] == "Du hast keine Skills."


async def test_same_call_several_times_in_one_step_runs_once(hass, llmitmir, hass_admin_user):
    """Qwen-30B schickte im lokalen HA sechs gleiche Aufrufe in einem Schritt: der erste läuft, die Kopien nicht."""
    m = llmitmir["manager"]
    _setup(m)
    uid = hass_admin_user.id
    chat = await m.create_chat(uid, "chat", model=MODEL)
    st = await m.user_store(uid)
    n = 0

    async def fake(key, body, **kw):
        nonlocal n
        if not _is_main(body):
            yield {"choices": [{"delta": {"content": "Titel"}, "finish_reason": "stop"}]}
            return
        n += 1
        if n == 1:
            same = {"name": "llmitmir_info", "arguments": json.dumps({"teil": "skill", "name": "Testskill"})}
            yield {"choices": [{"delta": {"tool_calls": [{"index": i, "id": f"t{i}", "function": same} for i in range(3)]},
                                "finish_reason": "tool_calls"}]}
        else:
            yield {"choices": [{"delta": {"content": "Fertig."}, "finish_reason": "stop"}]}

    m.provider.chat_stream = fake
    run_id = await m.send(hass_admin_user, chat["id"], "Zeig mir den Testskill", tools=[])
    await m.runs[run_id].task

    saved = await st.async_get_chat(chat["id"])
    tools = [x for x in saved["messages"] if x.get("role") == "tool"]
    assert [bool(x.get("loop")) for x in tools] == [False, True, True]
    assert "steht in diesem Schritt schon einmal" in tools[1]["content"]
    assert [x["tool_call_id"] for x in tools] == ["t0", "t1", "t2"]
    assert saved["last_run"]["status"] == "done" and saved["messages"][-1]["content"] == "Fertig."

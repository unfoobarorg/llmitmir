"""Ein Chat bleibt nach einem Fehler des Anbieters nicht hängen, und eine neue Nachricht beantwortet offene Freigaben.

Vorher: Lehnte der Anbieter eine Anfrage ab (z. B. HTTP 400, weil ein GPT-Modell ``temperature`` nicht annimmt), kam
in der offenen Ansicht nur „Lauf beendet“ an – die Fehlermeldung stand gespeichert im Verlauf, wurde aber nie gesendet.
Die Ansicht zeigte kurz „Denkt nach …“ und dann nichts; jede weitere Nachricht scheiterte genauso unsichtbar.
"""
from __future__ import annotations

import asyncio
import time

DOMAIN = "llmitmir"
MODEL = "glm-5.3"
REFUSED = ('HTTP 400: {"error": {"message": "Unsupported value: \'temperature\' does not support 0.3 with this model. '
           'Only the default (1) value is supported.", "type": "invalid_request_error", "param": "temperature"}}')


async def _ws(client, typ: str, **kw) -> dict:
    await client.send_json_auto_id({"type": f"{DOMAIN}/{typ}", **kw})
    return await client.receive_json()


async def _run_ended(m, run_id: str) -> None:
    """Auf das Ende des Laufs warten. Endet er sofort (der Anbieter lehnt gleich ab), ist sein Eintrag schon weg,
    bevor der Test ihn nachschlägt – dann ist er eben schon fertig."""
    run = m.runs.get(run_id)
    if run is not None:
        await run.task


def _with_models(m) -> None:
    from custom_components.llmitmir import models as MS

    fresh = [{"id": MODEL, "name": "GLM 5.3", "status": "ready", "demand": 0, "input": ["text"], "output": ["text"]}]
    known, _ = MS.merge_known([], fresh, time.time())
    m.config.data["models"] = {"known": known, "enabled": [MODEL]}
    m.config.data["shared_key"] = "sk-test"
    m._models_at = time.time()  # keine Abfrage beim Anbieter


async def test_a_provider_error_reaches_the_open_view_and_the_chat_takes_the_next_message(
        hass, llmitmir, hass_ws_client, hass_admin_user):
    from custom_components.llmitmir.provider import ProviderError

    m = llmitmir["manager"]
    _with_models(m)
    uid = hass_admin_user.id
    chat = await m.create_chat(uid, "chat", model=MODEL)
    events: list[dict] = []
    unsub = m.subscribe(uid, events.append)
    calls: list[dict] = []

    async def fake_stream(key, body, **kw):
        calls.append(body)
        if len(calls) == 1:
            raise ProviderError(REFUSED)
        yield {"choices": [{"delta": {"content": "Fertig"}, "finish_reason": "stop"}]}

    m.provider.chat_stream = fake_stream
    admin = await hass_ws_client(hass)
    msg = await _ws(admin, "chat/send", chat_id=chat["id"], text="Hallo", tools=[])
    assert msg["success"], msg
    await _run_ended(m, msg["result"]["run_id"])

    # die Fehlermeldung kommt als Nachricht in der Ansicht an, nicht nur im gespeicherten Verlauf
    shown = [e["message"] for e in events if e.get("type") == "message" and e["message"].get("error")]
    assert len(shown) == 1 and "temperature" in shown[0]["error"]
    ends = [e for e in events if e.get("type") == "run" and e["status"] == "error"]
    assert ends and ends[-1]["detail"]["error"] == shown[0]["error"]
    # danach ist der Lauf wirklich frei: kein Eintrag mehr, Chat nicht mehr „läuft“
    assert not m.runs and m.active_run(chat["id"]) is None
    st = await m.user_store(uid)
    saved = await st.async_get_chat(chat["id"])
    assert saved["status"] == "error" and saved["messages"][-1]["id"] == shown[0]["id"]

    # die nächste Nachricht wird ganz normal beantwortet (nicht eingereiht)
    msg = await _ws(admin, "chat/send", chat_id=chat["id"], text="Noch einmal", tools=[])
    assert msg["success"] and msg["result"]["run_id"], msg
    await _run_ended(m, msg["result"]["run_id"])
    saved = await st.async_get_chat(chat["id"])
    assert saved["messages"][-1]["content"] == "Fertig" and saved["status"] == "idle" and not saved.get("queued")
    unsub()


async def test_a_failing_save_at_the_end_still_frees_the_run(hass, llmitmir, hass_admin_user):
    from custom_components.llmitmir.provider import ProviderError

    m = llmitmir["manager"]
    _with_models(m)
    uid = hass_admin_user.id
    chat = await m.create_chat(uid, "chat", model=MODEL)
    events: list[dict] = []
    unsub = m.subscribe(uid, events.append)

    async def fake_stream(key, body, **kw):
        raise ProviderError("HTTP 400: kaputt")
        yield {}  # noqa: B901 - Generator

    m.provider.chat_stream = fake_stream
    st = await m.user_store(uid)
    real_save = st.async_save_chat
    run_id = await m.send(hass_admin_user, chat["id"], "Hallo")
    task = m.runs[run_id].task

    async def broken_save(c, **kw):
        if c.get("last_run") or any(x.get("error") for x in c.get("messages") or []):
            raise OSError("Platte voll")
        return await real_save(c, **kw)

    st.async_save_chat = broken_save
    try:
        await task
    finally:
        st.async_save_chat = real_save
    assert not m.runs and m.active_run(chat["id"]) is None
    assert any(e.get("type") == "run" and e["status"] == "error" for e in events)
    unsub()


async def test_a_new_message_answers_open_cards_with_skip(hass, llmitmir, hass_admin_user):
    from custom_components.llmitmir.agent import Run

    m = llmitmir["manager"]
    _with_models(m)
    uid = hass_admin_user.id
    chat = await m.create_chat(uid, "cowork", model=MODEL)
    other = await m.create_chat(uid, "chat", model=MODEL)
    run = Run(id="r-test", user_id=uid, chat_id=chat["id"], kind="cowork")
    run_other = Run(id="r-other", user_id=uid, chat_id=other["id"], kind="chat")
    m.runs[run.id], m.runs[run_other.id] = run, run_other
    events: list[dict] = []
    unsub = m.subscribe(uid, events.append)

    async def asking(r, label):
        return await m.ask_permission(r, {"tool": "shell", "label": label, "args": {}})

    run.task = asyncio.ensure_future(asyncio.gather(asking(run, "Erste"), asking(run, "Zweite")))
    run_other.task = asyncio.ensure_future(asking(run_other, "Woanders"))
    for _ in range(50):
        if len(m.permissions) == 3:
            break
        await asyncio.sleep(0.01)
    assert len(m.permissions) == 3

    # die Person schreibt einfach weiter, statt die Karten zu beantworten
    assert await m.send(hass_admin_user, chat["id"], "Mach lieber etwas anderes") == ""
    assert await asyncio.wait_for(run.task, 2) == ["skip", "skip"]
    assert sum(1 for e in events if e.get("type") == "permission_done") == 2
    # die neue Nachricht wartet wie gewohnt auf das Ende des Laufs
    st = await m.user_store(uid)
    saved = await st.async_get_chat(chat["id"])
    assert [q["content"] for q in saved.get("queued") or []] == ["Mach lieber etwas anderes"]
    # die Karte im anderen Chat bleibt offen
    assert not run_other.task.done() and len(m.permissions) == 1
    m.stop(uid, run_other.id)
    assert await asyncio.wait_for(run_other.task, 2) == "deny"
    m.runs.clear()
    unsub()


async def test_an_answer_with_only_thoughts_ends_with_a_visible_message(hass, llmitmir, hass_admin_user):
    """Screenshot: Nach der Frage stand nur „Gedanken“, dann nichts – der Lauf war still als „fertig“ beendet."""
    from custom_components.llmitmir import i18n as I18N
    from custom_components.llmitmir import provider as PRV

    m = llmitmir["manager"]
    _with_models(m)
    uid = hass_admin_user.id
    st = await m.user_store(uid)
    events: list[dict] = []
    unsub = m.subscribe(uid, events.append)
    for finish, expected in (("stop", PRV.EMPTY_THOUGHT), ("length", PRV.EMPTY_LENGTH)):
        chat = await m.create_chat(uid, "chat", model=MODEL)

        async def fake_stream(key, body, _f=finish, **kw):
            yield {"choices": [{"delta": {"reasoning_content": "Welche Version …"}}]}
            yield {"choices": [{"delta": {}, "finish_reason": _f}], "usage": {"prompt_tokens": 5, "completion_tokens": 9}}

        m.provider.chat_stream = fake_stream
        run_id = await m.send(hass_admin_user, chat["id"], "Welche Version ist installiert?")
        await m.runs[run_id].task
        saved = await st.async_get_chat(chat["id"])
        last = saved["messages"][-1]
        assert last["role"] == "assistant" and last["error"] == I18N.t(expected, m.lang(uid)) and last["reasoning"] == "Welche Version …"
        assert saved["status"] == "idle" and not m.runs
        # die offene Ansicht bekommt die Nachricht mit Meldung
        assert any(e.get("type") == "message" and e["message"]["id"] == last["id"] and e["message"].get("error")
                   for e in events)
    unsub()

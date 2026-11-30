"""Modell mitten im Chat wechseln (modelswitch.py, ADR 0010) in einem echten Home Assistant: Prüfung vor dem Wechsel,
Zusammenfassung durch das Ausgangsmodell, Rückweg auf das große Modell mit vollem Verlauf, Filter für externe Modelle."""
from __future__ import annotations

import time

DOMAIN = "llmitmir"
ASK = "Fasse den bisherigen Verlauf"
TITLE = "Du benennst Chats"  # die Bitte um einen Titel (chattitle.py) zählt hier nicht


def _fake(bodies: list[dict], summary: str = "ZUSAMMENFASSUNG: zehn Fragen"):
    async def fake_stream(key, body, **kw):
        system = str(body["messages"][0]["content"])
        if TITLE not in system:
            bodies.append(body)
        text = "Titel" if TITLE in system else summary if ASK in system else "Antwort"
        yield {"choices": [{"delta": {"content": text}, "finish_reason": "stop"}]}

    return fake_stream


async def _ws(client, typ: str, **kw) -> dict:
    await client.send_json_auto_id({"type": f"{DOMAIN}/{typ}", **kw})
    return await client.receive_json()


def _with_models(m) -> None:
    from custom_components.llmitmir import models as MS

    fresh = [{"id": i, "name": i.capitalize(), "status": "ready", "demand": 0, "input": ["text"], "output": ["text"]}
             for i in ("gross", "mittel", "klein")]
    known, _ = MS.merge_known([], fresh, time.time())
    m.config.data["models"] = {"known": known, "enabled": [x["id"] for x in known],
                               "context": {"gross": 256_000, "mittel": 128_000, "klein": 8_000}}
    m.config.data["shared_key"] = "sk-test"
    m._models_at = time.time()  # keine Abfrage beim Anbieter


async def _long_chat(m, uid: str) -> tuple[dict, object]:
    """Ein Chat auf „gross“ mit zehn Runden (~25 000 Tokens) in der Expertenansicht."""
    st = await m.user_store(uid)
    st.meta["settings"]["view"] = "expert"
    chat = await m.create_chat(uid, "chat", model="gross")
    for i in range(10):
        chat["messages"] += [{"id": f"u{i}", "role": "user", "content": f"FRAGE{i} " + "x" * 4000, "created": time.time()},
                             {"id": f"a{i}", "role": "assistant", "content": f"ANTWORT{i} " + "y" * 4000, "created": time.time()}]
    chat["usage"]["context_model"] = "gross"
    await st.async_save_chat(chat)
    return chat, st


async def test_switch_to_a_smaller_model_summarizes_with_the_source_model_and_back_gets_everything(
        hass, llmitmir, hass_ws_client, hass_admin_user):
    m = llmitmir["manager"]
    _with_models(m)
    uid = hass_admin_user.id
    chat, st = await _long_chat(m, uid)
    admin = await hass_ws_client(hass)

    msg = await _ws(admin, "chat/switch_check", chat_id=chat["id"], model="klein")
    assert msg["success"], msg
    check = msg["result"]
    assert check["fits"] is False and check["context"] == 8_000 and check["source"] == "admin"
    assert check["warn"] is True and check["tokens"] > 20_000
    assert check["suggestions"] == ["mittel"]  # passt, ist nicht das gewählte und nicht das aktuelle Modell
    assert check["summarizer"]["id"] == "gross"
    assert (await _ws(admin, "chat/switch_check", chat_id=chat["id"], model="mittel"))["result"]["fits"] is True

    bodies: list[dict] = []
    m.provider.chat_stream = _fake(bodies)
    events: list[dict] = []
    unsub = m.subscribe(uid, events.append)
    assert (await _ws(admin, "chat/switch_model", chat_id=chat["id"], model="klein"))["success"]
    run_id = await m.send(hass_admin_user, chat["id"], "Weiter bitte")
    await m.runs[run_id].task

    ask, answer = bodies
    assert ask["model"] == "gross"  # das Ausgangsmodell fasst zusammen (Q5)
    assert "FRAGE0" in str(ask["messages"]) and "Weiter bitte" not in str(ask["messages"])  # letzte Runde wörtlich
    assert answer["model"] == "klein"
    assert "ZUSAMMENFASSUNG" in answer["messages"][0]["content"]  # im Systemprompt
    assert "FRAGE0" not in str(answer["messages"]) and "Weiter bitte" in str(answer["messages"])
    assert any(e.get("type") == "run" and e.get("status") == "summarizing" for e in events)

    saved = await st.async_get_chat(chat["id"])
    summary = [x for x in saved["messages"] if x["role"] == "summary"]
    assert len(summary) == 1 and summary[0]["by"] == "gross" and summary[0]["for"] == "klein"
    assert summary[0]["upto"] == "a9" and summary[0]["view"] == "intern"
    assert sum(1 for x in saved["messages"] if x["role"] == "user") == 11  # Originalnachrichten bleiben (Q6)
    assert saved["usage"]["context_model"] == "klein"
    # Session Rail (ctxparts.py): die Zusammenfassung erscheint als eigene Art „Zusammenfassung“
    assert any(p["kind"] == "summary" and p["tokens"] > 0 for p in saved["ctx"]["parts"])

    # zurück auf das große Modell: wieder der volle Verlauf, keine neue Zusammenfassung
    bodies.clear()
    assert (await _ws(admin, "chat/switch_model", chat_id=chat["id"], model="gross"))["success"]
    run_id = await m.send(hass_admin_user, chat["id"], "Und jetzt?")
    await m.runs[run_id].task
    assert len(bodies) == 1 and "FRAGE0" in str(bodies[0]["messages"])
    assert "ZUSAMMENFASSUNG" not in bodies[0]["messages"][0]["content"]
    unsub()


async def test_long_chat_without_a_switch_is_trimmed_when_summarizing_is_off(hass, llmitmir, hass_admin_user):
    """Admin hat „Lange Chats zusammenfassen“ ausgeschaltet (ADR 0017): Ohne Wechsel wird wie bisher gekürzt."""
    m = llmitmir["manager"]
    _with_models(m)
    m.config.data["ctx_monitor"] = {"compact": False}
    uid = hass_admin_user.id
    chat, st = await _long_chat(m, uid)
    chat["model"], chat["usage"]["context_model"] = "klein", "klein"
    await st.async_save_chat(chat)
    bodies: list[dict] = []
    m.provider.chat_stream = _fake(bodies)
    run_id = await m.send(hass_admin_user, chat["id"], "Weiter")
    await m.runs[run_id].task
    assert len(bodies) == 1 and bodies[0]["model"] == "klein"
    assert not any(x["role"] == "summary" for x in (await st.async_get_chat(chat["id"]))["messages"])


async def test_long_chat_is_summarized_by_its_own_model_and_counted(hass, llmitmir, hass_admin_user):
    """ADR 0017: Wächst ein Chat über die Schwelle (Standard 70 %), fasst das Modell des Chats den älteren Verlauf
    zusammen; das Modell bekommt Zusammenfassung und neuere Runden, die Originale bleiben, das Monitoring zählt „auto“.
    Im nächsten Lauf gilt die Zusammenfassung weiter, ohne neu zusammenzufassen."""
    m = llmitmir["manager"]
    _with_models(m)
    uid = hass_admin_user.id
    chat, st = await _long_chat(m, uid)
    chat["model"], chat["usage"]["context_model"] = "klein", "klein"
    await st.async_save_chat(chat)
    bodies: list[dict] = []
    m.provider.chat_stream = _fake(bodies)
    events: list[dict] = []
    unsub = m.subscribe(uid, events.append)
    run_id = await m.send(hass_admin_user, chat["id"], "Weiter")
    await m.runs[run_id].task

    ask, answer = bodies
    assert ask["model"] == "klein" and ASK in str(ask["messages"][0]["content"])  # das Modell des Chats selbst (3b)
    assert "zu lang für den Kontext" in ask["messages"][0]["content"]
    assert answer["model"] == "klein" and "ZUSAMMENFASSUNG" in answer["messages"][0]["content"]
    assert "FRAGE0" not in str(answer["messages"]) and "Weiter" in str(answer["messages"])
    assert any(e.get("type") == "run" and e.get("status") == "summarizing" and (e.get("detail") or {}).get("why") == "auto"
               for e in events)
    saved = await st.async_get_chat(chat["id"])
    summary = [x for x in saved["messages"] if x["role"] == "summary"]
    assert len(summary) == 1 and summary[0]["why"] == "auto" and summary[0]["by"] == "klein" and summary[0]["ctx"] == 8_000
    assert sum(1 for x in saved["messages"] if x["role"] == "user") == 11  # Originale bleiben
    day = next(iter(m.ctxstats.data["days"].values()))
    assert day["klein"]["chat"]["summ"] == {"auto": 1}

    bodies.clear()
    run_id = await m.send(hass_admin_user, chat["id"], "Und noch etwas")
    await m.runs[run_id].task
    assert len(bodies) == 1 and "ZUSAMMENFASSUNG" in bodies[0]["messages"][0]["content"]
    unsub()


async def test_a_subtask_summarizes_its_own_history_and_keeps_its_assignment(hass, llmitmir, hass_admin_user):
    """Teilaufgaben haben eigenes Modell und eigenen Verlauf: Wechselt eine auf ein kleineres Modell, fasst sie nur ihren
    Verlauf zusammen, ihr Auftrag (erste Nachricht) bleibt wörtlich, und der Hauptchat bleibt unberührt."""
    m = llmitmir["manager"]
    _with_models(m)
    uid = hass_admin_user.id
    main, st = await _long_chat(m, uid)
    sub = await m.create_sub(uid, main["id"], "AUFTRAG: Rechnungen prüfen", model="gross")
    sub["messages"] = [{"id": "s0", "role": "user", "content": "AUFTRAG: Rechnungen prüfen", "created": time.time()}]
    for i in range(10):
        sub["messages"] += [{"id": f"su{i}", "role": "user", "content": f"SUBFRAGE{i} " + "x" * 4000, "created": time.time()},
                            {"id": f"sa{i}", "role": "assistant", "content": f"SUBANTWORT{i} " + "y" * 4000, "created": time.time()}]
    sub["model"], sub["model_auto"] = "klein", False
    sub["usage"]["context_model"] = "gross"
    await st.async_save_chat(sub)
    bodies: list[dict] = []
    m.provider.chat_stream = _fake(bodies)
    run_id = await m.send(hass_admin_user, sub["id"], "Weiter bitte")
    await m.runs[run_id].task

    ask = [b for b in bodies if ASK in str(b["messages"][0]["content"])]
    answer = [b for b in bodies if b["model"] == "klein"]
    assert len(ask) == 1 and ask[0]["model"] == "gross"
    assert "AUFTRAG" not in str(ask[0]["messages"][1:])  # der Auftrag wird nicht mit zusammengefasst …
    text = str(answer[0]["messages"])
    assert "AUFTRAG: Rechnungen prüfen" in text and "SUBFRAGE0" not in text  # … sondern geht wörtlich mit
    assert "ZUSAMMENFASSUNG" in answer[0]["messages"][0]["content"]
    saved_sub = await st.async_get_chat(sub["id"])
    assert any(x["role"] == "summary" for x in saved_sub["messages"])
    saved_main = await st.async_get_chat(main["id"])
    assert not any(x["role"] == "summary" for x in saved_main["messages"])  # der Hauptchat behält seinen Verlauf


async def test_the_summary_input_uses_the_filters_for_external_models(hass, llmitmir, hass_admin_user):
    """ADR 0010: Ist eines der beiden Modelle extern, kommt ein Ergebnis aus einem gesperrten Zugang nicht hinein."""
    from custom_components.llmitmir.agent import Run, ToolContext

    m = llmitmir["manager"]
    _with_models(m)
    uid = hass_admin_user.id
    st = await m.user_store(uid)
    st.meta["credentials"]["c1"] = {"id": "c1", "name": "Nextcloud", "type": "webdav", "fields": {}}
    chat = await m.create_chat(uid, "chat", model="gross")
    msgs = [{"id": "u1", "role": "user", "content": "Lies die Liste"},
            {"id": "a1", "role": "assistant", "content": "", "tool_calls": [
                {"id": "t1", "type": "function", "function": {"name": "dav_read", "arguments": '{"zugang": "Nextcloud"}'}}]},
            {"id": "t1", "role": "tool", "tool_call_id": "t1", "args": {"zugang": "Nextcloud"}, "content": "GEHALTSLISTE"}]
    ctx = ToolContext(m, hass_admin_user, st, chat, Run(id="r1", user_id=uid, chat_id=chat["id"], kind="chat"), None)
    assert "GEHALTSLISTE" in str(ctx.history_view(msgs, False, False))
    view = str(ctx.history_view(msgs, True, False))
    assert "GEHALTSLISTE" not in view and "Nextcloud" in view

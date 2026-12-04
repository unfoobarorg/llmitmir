"""„Session verdichten“ in der Session Rail (Rückmeldung C5): von Hand zusammenfassen wie bei einem langen Chat
(ADR 0017), die letzte Runde bleibt wörtlich, und das Modell bekommt danach die Zusammenfassung."""
from __future__ import annotations

import time

DOMAIN = "llmitmir"
ASK = "Fasse den bisherigen Verlauf"
TITLE = "Du benennst Chats"


def _fake(bodies: list[dict]):
    async def fake_stream(key, body, **kw):
        system = str(body["messages"][0]["content"])
        if TITLE not in system:
            bodies.append(body)
        text = "Titel" if TITLE in system else "ZUSAMMENFASSUNG: zehn Fragen" if ASK in system else "Antwort"
        yield {"choices": [{"delta": {"content": text}, "finish_reason": "stop"}]}

    return fake_stream


async def _ws(client, typ: str, **kw) -> dict:
    await client.send_json_auto_id({"type": f"{DOMAIN}/{typ}", **kw})
    return await client.receive_json()


def _with_models(m) -> None:
    from custom_components.llmitmir import models as MS

    fresh = [{"id": "gross", "name": "Gross", "status": "ready", "demand": 0, "input": ["text"], "output": ["text"]}]
    known, _ = MS.merge_known([], fresh, time.time())
    m.config.data["models"] = {"known": known, "enabled": ["gross"], "context": {"gross": 256_000}}
    m.config.data["shared_key"] = "sk-test"
    m._models_at = time.time()


async def test_compact_by_hand_keeps_the_last_round_and_is_used_afterwards(hass, llmitmir, hass_ws_client, hass_admin_user):
    m = llmitmir["manager"]
    _with_models(m)
    uid = hass_admin_user.id
    st = await m.user_store(uid)
    st.meta["settings"]["view"] = "expert"
    chat = await m.create_chat(uid, "chat", model="gross")
    chat["title"] = "Lang"
    for i in range(10):
        chat["messages"] += [{"id": f"u{i}", "role": "user", "content": f"FRAGE{i} " + "x" * 400, "created": time.time()},
                             {"id": f"a{i}", "role": "assistant", "content": f"ANTWORT{i} " + "y" * 400, "created": time.time()}]
    await st.async_save_chat(chat)
    bodies: list[dict] = []
    m.provider.chat_stream = _fake(bodies)
    events: list[dict] = []
    unsub = m.subscribe(uid, events.append)
    admin = await hass_ws_client(hass)

    res = await _ws(admin, "chat/compact", chat_id=chat["id"])
    assert res["success"], res
    assert res["result"] == {"summarized": True, "reason": ""}
    assert len(bodies) == 1 and ASK in str(bodies[0]["messages"][0]["content"])
    assert "Die Person möchte" in bodies[0]["messages"][0]["content"]
    assert "FRAGE8" in str(bodies[0]["messages"]) and "FRAGE9" not in str(bodies[0]["messages"])  # letzte Runde bleibt
    assert any(e.get("type") == "run" and e.get("status") == "summarizing" and (e.get("detail") or {}).get("why") == "manual"
               for e in events)
    assert any(e.get("type") == "run" and e.get("status") == "done" for e in events)
    assert not m.active_run(chat["id"])
    saved = await st.async_get_chat(chat["id"])
    summary = [x for x in saved["messages"] if x["role"] == "summary"]
    assert len(summary) == 1 and summary[0]["why"] == "manual" and summary[0]["ctx"] == 256_000 and summary[0]["covered"] == 18
    # die Anzeige zeigt sofort die neue Füllung, nicht bis zur nächsten Antwort die alte (Rückmeldung 04.12.2026)
    shown = [e for e in events if e.get("type") == "usage" and e.get("chat_id") == chat["id"]]
    assert shown and 0 < shown[-1]["chat_usage"]["context"] < 600 and saved["usage"]["context"] < 600
    day = next(iter(m.ctxstats.data["days"].values()))
    assert day["gross"]["chat"]["summ"]["manual"] == 1          # Monitoring zählt „von Hand“ getrennt

    # die nächste Antwort bekommt die Zusammenfassung und die letzte Runde wörtlich, obwohl der Verlauf passen würde
    bodies.clear()
    run_id = await m.send(hass_admin_user, chat["id"], "Weiter")
    await m.runs[run_id].task
    assert len(bodies) == 1
    sent = str(bodies[0]["messages"])
    assert "ZUSAMMENFASSUNG" in str(bodies[0]["messages"][0]["content"]) and "FRAGE0" not in sent and "FRAGE9" in sent

    # meldet das Modell später einen größeren Kontext (oder es wird auf ein größeres gewechselt), gilt die von Hand
    # verdichtete Fassung weiter – vorher bekam das Modell dann wieder den ganzen Verlauf
    m.config.data["models"]["context"]["gross"] = 1_000_000
    bodies.clear()
    run_id = await m.send(hass_admin_user, chat["id"], "Und weiter")
    await m.runs[run_id].task
    assert len(bodies) == 1 and "FRAGE0" not in str(bodies[0]["messages"])
    assert "ZUSAMMENFASSUNG" in str(bodies[0]["messages"][0]["content"])
    unsub()


async def test_compact_by_hand_says_when_the_chat_is_too_short(hass, llmitmir, hass_ws_client, hass_admin_user):
    m = llmitmir["manager"]
    _with_models(m)
    chat = await m.create_chat(hass_admin_user.id, "chat", model="gross")
    st = await m.user_store(hass_admin_user.id)
    chat["messages"] += [{"id": "u0", "role": "user", "content": "Hallo", "created": time.time()},
                         {"id": "a0", "role": "assistant", "content": "Hi"}]
    await st.async_save_chat(chat)
    bodies: list[dict] = []
    m.provider.chat_stream = _fake(bodies)
    admin = await hass_ws_client(hass)
    res = await _ws(admin, "chat/compact", chat_id=chat["id"])
    assert res["success"] and res["result"] == {"summarized": False, "reason": "short"} and not bodies

"""Monitoring der Kontextauslastung: Ein Lauf zählt Füllung und Kürzen je Modell, admin/ctx_stats wertet aus."""
from __future__ import annotations

import json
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


async def test_run_counts_fill_and_trimming_per_model(hass, llmitmir, hass_ws_client, hass_admin_user):
    m = llmitmir["manager"]
    _with_models(m, 8192)
    m.config.data["ctx_monitor"] = {"compact": False}  # hier geht es ums Kürzen, nicht ums Zusammenfassen (ADR 0017)
    chat = await m.create_chat(hass_admin_user.id, "chat", model=MODEL)
    st = await m.user_store(hass_admin_user.id)
    chat = await st.async_get_chat(chat["id"])
    chat["title"] = "Langer Verlauf"  # fester Titel: kein Titelaufruf im Hintergrund
    long = "Lorem ipsum dolor sit amet. " * 50
    for i in range(40):
        chat["messages"].append({"id": f"u{i}", "role": "user", "content": f"Frage {i}: {long}", "created": time.time()})
        chat["messages"].append({"id": f"a{i}", "role": "assistant", "content": f"Antwort {i}: {long}"})
    await st.async_save_chat(chat)

    async def fake_stream(key, body, **kw):
        yield {"choices": [{"delta": {"content": "Fertig"}}]}
        yield {"choices": [], "usage": {"prompt_tokens": 6000, "completion_tokens": 100}}  # 6100 / 8192 = 74 %

    m.provider.chat_stream = fake_stream
    admin = await hass_ws_client(hass)
    msg = await _ws(admin, "chat/send", chat_id=chat["id"], text="Und jetzt?")
    assert msg["success"], msg
    await m.runs[msg["result"]["run_id"]].task

    res = (await _ws(admin, "admin/ctx_stats", days=7))["result"]
    row = next(r for r in res["models"] if r["model"] == MODEL)
    assert row["cls"] == "local" and row["calls"] == 1 and row["dist"][7] == 1
    assert row["over_warn"] == 100.0 and row["over_high"] == 0.0
    assert row["cut"] == 100.0                      # der lange Verlauf wurde gekürzt
    assert row["runs"] == 1 and row["runs_cut"] == 100.0
    assert set(row["kinds"]) == {"chat"}
    assert res["context"][MODEL] == 8192 and res["enabled"] is True
    # nur Zahlen: weder Person noch Chat noch Inhalt im Speicher
    stored = json.dumps(m.ctxstats.data)
    assert hass_admin_user.id not in stored and chat["id"] not in stored and "Lorem" not in stored

    # Schwelle 70 %: Auto-Save über admin/save, die Auswertung rechnet neu
    saved = await _ws(admin, "admin/save", config={"ctx_monitor": {"enabled": True, "warn": 70, "compact": False}})
    assert saved["success"], saved
    assert saved["result"]["ctx_monitor"] == {"enabled": True, "warn": 70, "compact": False, "compact_at": None, "v": 2}
    res = (await _ws(admin, "admin/ctx_stats", days=7))["result"]
    assert res["warn"] == 70 and res["models"][0]["over_warn"] == 100.0

    # ausgeschaltet: nichts mehr zählen
    await _ws(admin, "admin/save", config={"ctx_monitor": {"enabled": False, "warn": 70, "compact": False}})
    msg = await _ws(admin, "chat/send", chat_id=chat["id"], text="Noch einmal")
    await m.runs[msg["result"]["run_id"]].task
    res = (await _ws(admin, "admin/ctx_stats", days=7))["result"]
    assert res["models"][0]["calls"] == 1 and res["enabled"] is False

    # Zähler löschen
    assert (await _ws(admin, "admin/ctx_stats_reset"))["success"]
    assert (await _ws(admin, "admin/ctx_stats", days=7))["result"]["models"] == []


async def test_ctx_stats_is_admin_only(hass, llmitmir, hass_ws_client, hass_admin_user, hass_read_only_user,
                                       hass_read_only_access_token):
    admin = await hass_ws_client(hass)
    await _ws(admin, "admin/save", config={"allowed_users": [hass_admin_user.id, hass_read_only_user.id]}, confirmed=True)
    user = await hass_ws_client(hass, hass_read_only_access_token)
    # nicht-Admins bekommen die Auswertung nicht
    msg = await _ws(user, "admin/ctx_stats", days=7)
    assert not msg["success"]

"""Ordner einer Code-Session während einer laufenden Antwort ändern (Rückmeldung 04.12.2026): „Ordner wählen oder
anlegen“ und „Weiteren Ordner hinzufügen“ waren gesperrt, solange der Chat oder seine Teilaufgaben liefen."""
from __future__ import annotations

DOMAIN = "llmitmir"


async def _ws(client, typ: str, **kw) -> dict:
    await client.send_json_auto_id({"type": f"{DOMAIN}/{typ}", **kw})
    return await client.receive_json()


async def test_folders_can_change_while_an_answer_runs(hass, llmitmir, hass_ws_client, hass_admin_user):
    from custom_components.llmitmir.agent import Run

    m = llmitmir["manager"]
    uid = hass_admin_user.id
    st = await m.user_store(uid)
    chat = await m.create_chat(uid, "code")
    run = Run(id="r-test", user_id=uid, chat_id=chat["id"], kind=chat["kind"])
    m.runs[run.id] = run
    assert m.active_run(chat["id"])
    admin = await hass_ws_client(hass)
    try:
        res = await _ws(admin, "chat/env", chat_id=chat["id"], env={"art": "arbeitsbereich"})
        assert res["success"], res
        assert chat["env"]["art"] == "arbeitsbereich"           # derselbe Chat, mit dem der Lauf arbeitet
        assert (await st.async_get_chat(chat["id"])) is chat
        res = await _ws(admin, "chat/env_extra", chat_id=chat["id"], remove="gibt-es-nicht")
        assert not res["success"]                                # nur, weil es den Ordner nicht gibt
        assert "läuft" not in res["error"]["message"]           # nicht mehr wegen des Laufs abgelehnt
    finally:
        m.runs.pop(run.id, None)

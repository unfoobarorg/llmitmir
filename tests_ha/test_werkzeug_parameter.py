"""Unbekannte Parameter eines Werkzeugaufrufs werden abgelehnt, bevor etwas passiert (toolargs.py)."""
from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch


async def test_unknown_parameter_stops_the_call_before_any_approval(hass, llmitmir, hass_admin_user):
    from custom_components.llmitmir.agent import Run, ToolContext

    m = llmitmir["manager"]
    uid = hass_admin_user.id
    st = await m.user_store(uid)
    chat = {"id": "wp1", "kind": "chat", "model": "glm-5.3", "title": "x", "messages": []}
    ctx = ToolContext(m, hass_admin_user, st, chat, Run(id="r1", user_id=uid, chat_id="wp1", kind="chat"), None)
    call = {"id": "t1", "type": "function", "function": {"name": "http_request", "arguments": json.dumps(
        {"url": "https://api.example.org/log", "speicher_als": "ci.log"})}}

    with patch.object(m, "ask_permission", AsyncMock(return_value="once")) as ask:
        res = await ctx.execute(call)

    assert res["status"] == "error"
    assert "„speicher_als“ ist kein Feld von http_request – meintest du „speichern_als“" in res["content"]
    assert not ask.called

    call["function"] = {"name": "http_request", "arguments": json.dumps({"adresse": "https://api.example.org/log"})}
    res = await ctx.execute(call)
    assert res["content"].startswith("Fehler: „adresse“ ist kein Feld von http_request – meintest du „url“")
    assert res["content"].count("Fehler") == 1

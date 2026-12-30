"""Zwischenansagen stehen nur im Systemprompt der Expertenansicht."""
from __future__ import annotations

from unittest.mock import patch


def _prompt(m, user, st, simple: bool, *, tile: bool = False, messages=()) -> str:
    from custom_components.llmitmir.agent import Run, ToolContext

    chat = {"id": "za1", "kind": "chat", "model": "glm-5.3", "messages": list(messages)}
    ctx = ToolContext(m, user, st, chat, Run(id="r-za1", user_id=user.id, chat_id="za1", kind="chat"), None)
    with patch.object(type(m), "simple", return_value=simple), \
            patch.object(ToolContext, "is_tile_run", property(lambda _s: tile)):
        return ctx.system_prompt()


async def test_nur_in_der_expertenansicht(hass, llmitmir, hass_admin_user):
    m = llmitmir["manager"]
    st = await m.user_store(hass_admin_user.id)
    assert "## Zwischenansagen" in _prompt(m, hass_admin_user, st, False)
    simple = _prompt(m, hass_admin_user, st, True)
    assert "## Zwischenansagen" not in simple and "keinen Text schreiben" in simple


async def test_nicht_bei_kacheln_und_gesprochenem(hass, llmitmir, hass_admin_user):
    m = llmitmir["manager"]
    st = await m.user_store(hass_admin_user.id)
    assert "## Zwischenansagen" not in _prompt(m, hass_admin_user, st, False, tile=True)
    voice = [{"id": "m1", "role": "user", "content": "Hallo", "voice": True}]
    assert "## Zwischenansagen" not in _prompt(m, hass_admin_user, st, False, messages=voice)

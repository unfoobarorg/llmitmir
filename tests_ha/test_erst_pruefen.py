"""Änderungskarte übergangen: Schreibt die Person weiter, statt die Karte zu bestätigen, erfährt das Modell, dass sie
nicht abgelehnt, sondern etwas ergänzt hat – es soll klären und die Änderung danach angepasst neu vorschlagen. Der
Knopf „Ohne sie weitermachen“ bleibt beim bisherigen Text."""
from __future__ import annotations

import asyncio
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


def _is_main(body: dict) -> bool:
    return "Chats für eine Seitenleiste" not in str(body["messages"][0].get("content") or "")


_SAVE = {"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "t1", "function": {
    "name": "skill_save", "arguments": json.dumps({"name": "Matrix", "beschreibung": "Matrix-Räume lesen",
                                                   "anleitung": "Erst die Räume auflisten."})}}]},
    "finish_reason": "tool_calls"}]}


async def _card_then(hass, llmitmir, user, answer) -> str:
    """Das Modell schlägt einen Skill vor; ``answer(m, chat_id, pid)`` reagiert auf die Karte. Liefert das
    Werkzeugergebnis, das das Modell danach sieht."""
    m = llmitmir["manager"]
    _setup(m)
    chat = await m.create_chat(user.id, "chat", model=MODEL)
    st = await m.user_store(user.id)
    n = 0

    async def fake(key, body, **kw):
        nonlocal n
        if not _is_main(body):
            yield {"choices": [{"delta": {"content": "Titel"}, "finish_reason": "stop"}]}
            return
        n += 1
        if n == 1:
            yield _SAVE
        else:
            yield {"choices": [{"delta": {"content": "Gut, was ist noch offen?"}, "finish_reason": "stop"}]}

    m.provider.chat_stream = fake
    run_id = await m.send(user, chat["id"], "Bau mir einen Matrix-Skill, lies vorher Matrix aus.", tools=[])
    for _ in range(200):
        if m.permissions:
            break
        await asyncio.sleep(0.01)
    pid = next(iter(m.permissions))
    await answer(m, chat["id"], pid)
    await asyncio.wait_for(m.runs[run_id].task, timeout=10)
    for _ in range(200):  # die neue Nachricht läuft danach als eigener Lauf
        if not m.active_run(chat["id"]):
            break
        await asyncio.sleep(0.05)
    saved = await st.async_get_chat(chat["id"])
    tool = [x for x in saved["messages"] if x.get("role") == "tool"]
    assert len(tool) == 1 and tool[0]["status"] == "denied"
    assert not any(s.get("name") == "Matrix" for s in st.meta["skills"].values())  # nichts gespeichert
    return tool[0]["content"]


async def test_save_tools_tell_the_model_to_check_first(hass, llmitmir):
    from custom_components.llmitmir import selfdoc as SD
    from custom_components.llmitmir.tools import REGISTRY

    for name in ("skill_save", "task_save", "credential_save"):
        desc = REGISTRY[name].description
        assert SD.CHECK_FIRST in desc and SD.SOURCE_FAILED in desc and desc.endswith("Die Person sieht die Änderung und muss sie bestätigen."), name
    for name in ("skill_delete", "task_delete", "credential_delete"):
        assert SD.CHECK_FIRST not in REGISTRY[name].description, name


async def test_locked_or_expired_matrix_tells_the_model_to_stop(hass, llmitmir):
    from custom_components.llmitmir import matrix_auth as MA
    from custom_components.llmitmir import matrix_client as MX
    from custom_components.llmitmir import matrix_vault as MV
    from custom_components.llmitmir.tools import matrix as TM

    async def locked(ctx, a):
        MV.Vaults().get("u", "c1", "Uni")

    async def expired(ctx, a):
        raise MA.AuthError("Die Anmeldung ist abgelaufen – bitte den Matrix-Zugang neu verbinden.")

    async def other(ctx, a):
        raise MX.MatrixError("Raum nicht gefunden.")

    out = await TM._safe(locked)(None, {})
    assert out.startswith("Fehler: Der Matrix-Zugang „Uni“ ist gesperrt.") and out.endswith(TM.STOP)
    assert "weiterarbeiten" not in out
    assert (await TM._safe(expired)(None, {})).endswith(TM.STOP)
    assert await TM._safe(other)(None, {}) == "Fehler: Raum nicht gefunden."

    async def unknown(ctx, a):  # falscher Name: so meldet es tools/dav._cred
        raise PermissionError("Zugang „matrix_gwdg“ ist hier nicht verfügbar. Verfügbar: Matrix GWDG")

    assert await TM._safe(unknown)(None, {}) == ("Fehler: Zugang „matrix_gwdg“ ist hier nicht verfügbar. "
                                                 "Verfügbar: Matrix GWDG")  # nicht „Keine Verbindung …“


async def test_writing_instead_of_confirming_asks_to_clarify(hass, llmitmir, hass_admin_user):
    from custom_components.llmitmir import subchats as SC

    async def write(m, chat_id, pid):
        await m.send(hass_admin_user, chat_id, "Moment, nicht alles klar – erst Matrix prüfen.")

    assert await _card_then(hass, llmitmir, hass_admin_user, write) == SC.CHANGE_SUPERSEDED


async def test_skip_button_keeps_its_text(hass, llmitmir, hass_admin_user):
    from custom_components.llmitmir.agent import SKIP_TEXT

    async def skip(m, chat_id, pid):
        assert m.answer_permission(hass_admin_user.id, pid, "skip")

    assert await _card_then(hass, llmitmir, hass_admin_user, skip) == SKIP_TEXT

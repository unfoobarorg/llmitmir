"""Hinweis im Chat, wenn ein Neustart einen Lauf abbricht (interrupted.py) – ohne Home Assistant."""
from __future__ import annotations

import json
from pathlib import Path

from _lm import load

IR = load("interrupted")

EN = json.loads((Path(__file__).parent.parent / "custom_components" / "llmitmir" / "locales" / "en.json")
                .read_text(encoding="utf-8"))


def _ids():
    n = iter(range(100))
    return lambda: f"m{next(n)}"


def test_stale_finds_only_running_chats():
    meta = {"a": {"status": "running"}, "b": {"status": "idle"}, "c": {"status": "stopped"}, "d": {}, "e": None}
    assert IR.stale(meta) == ["a"]


def test_heal_adds_one_note_and_stops_the_chat():
    chat = {"status": "running", "messages": [{"role": "user", "content": "Schreib Kim"}],
            "last_run": {"started": 5.0, "steps": 3}, "progress": [{"text": "a", "status": "laeuft"}, {"status": "fertig"}]}
    msg = IR.heal(chat, _ids(), 9.0)
    assert msg == {"id": "m0", "role": "assistant", "created": 9.0, "content": "", "error": IR.NOTE, "interrupted": True}
    assert chat["messages"][-1] is msg and len(chat["messages"]) == 2
    assert chat["status"] == "stopped"
    assert chat["last_run"] == {"started": 5.0, "steps": 3, "status": "stopped", "error": IR.NOTE, "finished": 9.0,
                                "interrupted": True}
    assert [p["status"] for p in chat["progress"]] == ["offen", "fertig"]
    # beim nächsten Laden steht der Chat nicht mehr auf „läuft“: kein zweiter Hinweis
    assert IR.heal(chat, _ids(), 10.0) is None and len(chat["messages"]) == 2


def test_heal_drops_empty_stream_and_keeps_partial_answer():
    chat = {"status": "running", "messages": [{"role": "user", "content": "x"},
                                               {"role": "assistant", "content": "Halb", "streaming": True},
                                               {"role": "assistant", "content": "", "streaming": True}]}
    IR.heal(chat, _ids(), 1.0)
    assert [m.get("content") for m in chat["messages"]] == ["x", "Halb", ""]
    assert not any(m.get("streaming") for m in chat["messages"]) and chat["messages"][-1]["interrupted"]


def test_heal_leaves_finished_chats_alone():
    for status in ("idle", "stopped", "error", None):
        chat = {"status": status, "messages": []}
        assert IR.heal(chat, _ids(), 1.0) is None and chat["messages"] == []


def test_note_is_translated():
    assert EN.get(IR.NOTE)

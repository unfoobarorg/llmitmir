"""Effort je Modell und Chat (effort.py): wo es ihn gibt, welcher Wert gilt, Admin-Standards säubern."""
from __future__ import annotations

from _lm import load

EF = load("effort")
PM = load("params")


def test_levels_only_where_effort_works():
    assert EF.levels("claude-sonnet-4-6", claude=True) == ["low", "medium", "high"]
    assert EF.levels("claude-haiku-4-5", claude=True, legacy=True) == []
    assert EF.levels("openai-gpt-oss-120b", claude=False) == ["low", "medium", "high"]
    assert EF.levels("qwen3-235b-a22b", claude=False) == []  # nur Denken an/aus („Schnell antworten“)
    for mid in ("openai-gpt5", "openai-gpt5.1", "openai-gpt5-mini", "openai-o3", "openai-o3-mini", "o4-mini"):
        assert EF.levels(mid, claude=False) == ["low", "medium", "high"], mid
    for mid in ("openai-gpt4o", "openai-gpt41-mini", "mistral-large-4", "glm-5.3", "solo3x"):
        assert EF.levels(mid, claude=False) == [], mid
    # der Server hat reasoning_effort abgelehnt (params.py): kein Effort mehr anbieten
    assert EF.levels("openai-gpt-oss-120b", claude=False, dropped={"reasoning_effort"}) == []


def test_pick_chat_then_admin_then_fallback():
    lv = ["low", "medium", "high"]
    assert EF.pick("high", "low", "medium", lv) == "high"
    assert EF.pick("", "low", "medium", lv) == "low"
    assert EF.pick(None, None, "medium", lv) == "medium"
    assert EF.pick("unsinn", "", "", lv) == ""
    assert EF.pick("high", "low", "medium", []) == ""  # Modell ohne Effort


def test_clean_defaults():
    assert EF.clean_defaults({"a": "HIGH", "b": "", "c": "max?", "": "low"}) == {"a": "high"}
    assert EF.clean_defaults(None) == {}


def test_rejected_reasoning_effort_is_dropped_and_learned():
    assert "reasoning_effort" in PM.DROPPABLE
    store: dict = {}
    assert PM.learn(store, "openai-gpt-oss-120b", "reasoning_effort", 1000.0)
    assert "reasoning_effort" in PM.learned(store, "openai-gpt-oss-120b", 1001.0)

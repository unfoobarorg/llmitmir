"""Chat-Titel vom Modell (chattitle.py): Wer schreibt den Titel, und woran orientiert er sich (Rückmeldung 04.12.2026)."""
from __future__ import annotations

from _lm import load

CT = load("chattitle")


def _ext(m: str) -> bool:
    return m.startswith("deepseek/") or m.startswith("gemini/")


def test_external_chats_get_a_model_title_too():
    """Vorher: Standardmodell extern (z. B. nur DeepSeek) → nie ein Titel, nur der abgeschnittene Textanfang."""
    assert CT.pick_models("saia/klein", "deepseek/v4", _ext, external_ok=True) == ["saia/klein", "deepseek/v4"]
    assert CT.pick_models("deepseek/flash", "deepseek/v4", _ext, external_ok=True) == ["deepseek/flash", "deepseek/v4"]
    assert CT.pick_models("", "gemini/flash", _ext, external_ok=True) == ["gemini/flash"]
    # gesperrter oder rein interner Chat: nie extern
    assert CT.pick_models("deepseek/flash", "saia/gross", _ext, external_ok=False) == ["saia/gross"]
    assert CT.pick_models("deepseek/flash", "deepseek/v4", _ext, external_ok=False) == []
    assert CT.pick_models("saia/klein", "saia/klein", _ext, external_ok=False) == ["saia/klein"]


def test_similar_titles_prefer_the_project_then_the_newest():
    chats = {
        "c1": {"id": "c1", "title": "Neu", "kind": "chat", "updated": "2026-12-04T10:00"},
        "c2": {"id": "c2", "title": "Umzug Berlin – Kisten", "kind": "chat", "project_id": "p", "updated": "2026-11-01"},
        "c3": {"id": "c3", "title": "Heizung Wohnzimmer", "kind": "chat", "updated": "2026-12-03"},
        "c4": {"id": "c4", "title": "Teil", "kind": "chat", "parent_id": "c3", "updated": "2026-12-04"},
        "c5": {"id": "c5", "title": "Lauf", "kind": "chat", "task_id": "t", "updated": "2026-12-04"},
        "c6": {"id": "c6", "title": "Repo aufräumen", "kind": "code", "updated": "2026-12-04"},
        "c7": {"id": "c7", "title": CT.FALLBACK, "kind": "chat", "updated": "2026-12-04"},
        "c8": {"id": "c8", "title": "Steuer 2025", "kind": "chat", "updated": "2026-12-02"},
    }
    me = {"id": "c1", "kind": "chat", "project_id": "p"}
    assert CT.similar_titles(chats, me) == ["Umzug Berlin – Kisten", "Heizung Wohnzimmer", "Steuer 2025"]
    assert CT.similar_titles(chats, {"id": "c1"}, limit=2) == ["Heizung Wohnzimmer", "Steuer 2025"]
    assert CT.similar_titles(chats, {"id": "x", "kind": "code"}) == ["Repo aufräumen"]


def test_request_shows_other_titles_only_when_given():
    chat = {"messages": [{"role": "user", "content": "Wie packe ich Bücher für den Umzug?"},
                         {"role": "assistant", "content": "In kleine Kisten."}]}
    with_others = CT.request(chat, None, ["Umzug Berlin – Kisten", "Heizung Wohnzimmer"])
    assert "Titel anderer Chats:\n- Umzug Berlin – Kisten\n- Heizung Wohnzimmer" in with_others[1]["content"]
    assert "denselben Anfang" in with_others[0]["content"] and "nie genau" in with_others[0]["content"]
    plain = CT.request(chat)
    assert "anderer Chats" not in plain[1]["content"] and "denselben Anfang" not in plain[0]["content"]
    assert plain[1]["content"].startswith("Verlauf:\nPerson: Wie packe ich")

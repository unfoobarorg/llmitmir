"""Sektionen der Seitenleiste (sections.py) – ohne Home Assistant."""
from __future__ import annotations

import pytest

from _lm import load

SEC = load("sections")
CO = load("colors")

NOW = 1_800_000_000.0


def _save(secs, data, sid="s1", now=NOW):
    return SEC.save(secs, data, sid, now, CO.clean)


def test_new_section_gets_name_color_and_last_place():
    secs: dict = {}
    a = _save(secs, {"name": "  Arbeit   und  Büro "}, "a")
    b = _save(secs, {"name": "Privat", "color": "blue"}, "b", NOW + 1)
    assert a["name"] == "Arbeit und Büro"        # Leerraum zusammengezogen
    assert a["open"] is True and a["color"] == ""
    assert b["color"] == "blue" and b["order"] > a["order"]
    assert [s["id"] for s in SEC.ordered(secs)] == ["a", "b"]


def test_name_is_required_and_limited():
    secs: dict = {}
    with pytest.raises(ValueError):
        _save(secs, {"name": "   "})
    with pytest.raises(ValueError):
        _save(secs, {})
    long = _save(secs, {"name": "x" * 200}, "l")
    assert len(long["name"]) == SEC.NAME_MAX


def test_invalid_color_falls_away_and_unknown_id_is_refused():
    secs: dict = {}
    s = _save(secs, {"name": "A", "color": "#ff00ff"}, "a")
    assert s["color"] == ""                      # nur die zwölf Grundfarben
    with pytest.raises(ValueError):
        _save(secs, {"id": "gibtsnicht", "name": "B"})


def test_change_keeps_other_fields_and_open_is_saved():
    secs: dict = {}
    _save(secs, {"name": "A", "color": "red"}, "a")
    s = _save(secs, {"id": "a", "open": False})  # nur auf/zu ändern: Name und Farbe bleiben
    assert s["name"] == "A" and s["color"] == "red" and s["open"] is False
    s = _save(secs, {"id": "a", "name": "Neu"})
    assert s["name"] == "Neu" and s["open"] is False
    with pytest.raises(ValueError):
        _save(secs, {"id": "a", "name": ""})     # Umbenennen auf leer geht nicht


def test_limit_of_sections():
    secs: dict = {}
    for i in range(SEC.MAX_SECTIONS):
        _save(secs, {"name": f"S{i}"}, f"s{i}")
    with pytest.raises(ValueError):
        _save(secs, {"name": "zu viel"}, "x")
    _save(secs, {"id": "s0", "name": "Umbenennen geht weiter"})


def test_move_up_down_and_limits():
    secs: dict = {}
    for n in "abc":
        _save(secs, {"name": n.upper()}, n, NOW)
    ids = lambda: [s["id"] for s in SEC.ordered(secs)]  # noqa: E731
    assert ids() == ["a", "b", "c"]
    SEC.move(secs, "c", -1)
    assert ids() == ["a", "c", "b"]
    SEC.move(secs, "a", -1)                      # ganz oben bleibt oben
    assert ids() == ["a", "c", "b"]
    SEC.move(secs, "a", +5)                      # zu weit: ans Ende
    assert ids() == ["c", "b", "a"]
    with pytest.raises(ValueError):
        SEC.move(secs, "nix", 1)


def test_reorder_ignores_unknown_and_keeps_missing():
    secs: dict = {}
    for n in "abc":
        _save(secs, {"name": n}, n, NOW)
    out = SEC.reorder(secs, ["c", "zzz", "c", "a"])
    assert [s["id"] for s in out] == ["c", "a", "b"]   # b fehlte und rückt ans Ende
    assert sorted(s["order"] for s in out) == [1, 2, 3]


def test_valid_returns_known_ids_only():
    secs = {"a": {"id": "a"}}
    assert SEC.valid(secs, "a") == "a"
    assert SEC.valid(secs, "b") == ""
    assert SEC.valid(secs, None) == ""


def test_release_makes_projects_and_chats_loose_but_keeps_them():
    secs = {"a": {"id": "a", "name": "A"}, "b": {"id": "b", "name": "B"}}
    projects = {"p1": {"id": "p1", "section_id": "a"}, "p2": {"id": "p2", "section_id": "b"}, "p3": {"id": "p3"}}
    chats = {"c1": {"section_id": "a"}, "c2": {"section_id": "b"}, "c3": {}}
    assert SEC.members(chats, "a") == ["c1"]
    SEC.release(secs, projects, "a")
    assert list(secs) == ["b"]                   # B bleibt
    assert projects["p1"]["section_id"] == "" and projects["p2"]["section_id"] == "b"
    assert set(projects) == {"p1", "p2", "p3"}   # nichts wird gelöscht


def test_projects_get_a_manual_order_unknown_ids_fall_away():
    projects = {"p1": {}, "p2": {}, "p3": {"order": 9}}
    assert SEC.order_projects(projects, ["p2", "x", "p1", "p2"]) == ["p2", "p1"]
    assert projects["p2"]["order"] == 1 and projects["p1"]["order"] == 2
    assert projects["p3"]["order"] == 9      # nicht genannt: bleibt


# ---------------------------------------------------------------- Modus Chat | Code
def _meta():
    return {
        "projects": {"p_chat": {}, "p_code": {"section_id": "s_code"}, "p_mix": {}, "p_empty": {"section_id": "s_mix"}},
        "sections": {"s_code": {}, "s_mix": {}, "s_none": {}, "s_chatchat": {}},
        "chats": {
            "c1": {"kind": "chat", "project_id": "p_chat"},
            "c2": {"kind": "code", "project_id": "p_code"}, "c3": {"kind": "cowork", "project_id": "p_code"},
            "c4": {"kind": "chat", "project_id": "p_mix"}, "c5": {"kind": "code", "project_id": "p_mix"},
            "c6": {"kind": "code", "section_id": "s_mix"},
            "c7": {"kind": "chat", "section_id": "s_chatchat"},
            "c8": {"kind": "task_run", "project_id": "p_code"},               # Läufe geplanter Aufgaben zählen nicht
            "c9": {"kind": "chat", "project_id": "p_code", "parent_id": "c2"},  # Teilaufgaben zählen nicht
        }}


def test_modes_are_set_once_from_the_content_and_nothing_else_changes():
    meta = _meta()
    assert SEC.migrate_modes(meta) > 0
    pm = {k: v["mode"] for k, v in meta["projects"].items()}
    assert pm == {"p_chat": "chat", "p_code": "code", "p_mix": "chat", "p_empty": "chat"}
    sm = {k: v["mode"] for k, v in meta["sections"].items()}
    assert sm == {"s_code": "code", "s_mix": "chat", "s_none": "chat", "s_chatchat": "chat"}
    assert meta["projects"]["p_code"]["section_id"] == "s_code" and len(meta["chats"]) == 9   # nichts umgehängt
    meta["projects"]["p_chat"]["mode"] = "code"
    assert SEC.migrate_modes(meta) == 0 and meta["projects"]["p_chat"]["mode"] == "code"      # läuft nur einmal


def test_mode_helpers_default_to_chat():
    assert SEC.mode_of(None) == "chat" and SEC.mode_of({}) == "chat" and SEC.mode_of({"mode": "code"}) == "code"
    assert SEC.mode_of({"mode": "unsinn"}) == "chat"
    assert SEC.chat_mode({"kind": "code"}) == SEC.chat_mode({"kind": "cowork"}) == "code"
    assert SEC.chat_mode({"kind": "chat"}) == SEC.chat_mode({"kind": "task_run"}) == "chat"


def test_new_section_takes_the_given_mode_but_a_save_never_changes_it():
    secs: dict = {}
    a = _save(secs, {"name": "Code-Zeug", "mode": "code"}, "a")
    assert a["mode"] == "code"
    assert _save(secs, {"id": "a", "name": "Umbenannt", "mode": "chat"}, "x")["mode"] == "code"
    assert _save(secs, {"name": "Ohne Angabe"}, "b")["mode"] == "chat"


def test_an_item_only_goes_into_a_section_of_its_own_mode():
    secs = {"s1": {"mode": "code"}, "s2": {}}
    SEC.check_assign(secs, "s1", "code")
    SEC.check_assign(secs, "s2", "chat")
    SEC.check_assign(secs, "", "code")          # aus der Sektion nehmen geht immer
    for sid, mode in (("s1", "chat"), ("s2", "code")):
        with pytest.raises(ValueError):
            SEC.check_assign(secs, sid, mode)

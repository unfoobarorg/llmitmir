"""Modellgruppen (modelgroups.py): säubern, Startgruppen, „Nicht zugeordnet“, Aufräumen nach 90 Tagen."""
from __future__ import annotations

from _lm import load

MG = load("modelgroups")
CR = load("configrev")

DAY = 86400.0
KNOWN = [
    {"id": "llama", "name": "Llama"},
    {"id": "qwen", "name": "Qwen"},
    {"id": "saia-claude", "name": "Claude (SAIA)", "external": True},
    {"id": "old", "name": "Alt", "gone": True},
]
EXT = [{"key": "foundry:claude-sonnet", "name": "Claude Sonnet"}]


def cat():
    return MG.catalog(KNOWN, EXT)


def test_catalog_all_providers_without_gone():
    c = cat()
    assert [m["key"] for m in c] == ["llama", "qwen", "saia-claude", "foundry:claude-sonnet"]
    assert [m["external"] for m in c] == [False, False, True, True]
    assert [m["billed"] for m in c] == [False, False, False, True]


def test_migrate_two_start_groups():
    cfg = {}
    assert MG.migrate(cfg, cat(), "SAIA (GWDG / KISSKI)", 1000.0)
    mg = cfg[MG.KEY]
    assert [g["name"] for g in mg["groups"]] == ["GWDG lokal", "Extern"]
    local, ext = (g["id"] for g in mg["groups"])
    assert mg["assign"] == {"llama": local, "qwen": local, "saia-claude": ext, "foundry:claude-sonnet": ext}
    assert set(mg["seen"]) == set(mg["assign"])


def test_migrate_only_once_and_not_without_models():
    cfg = {}
    assert not MG.migrate(cfg, [], "SAIA", 1.0)
    assert MG.KEY not in cfg  # erst, wenn Modelle bekannt sind
    assert MG.migrate(cfg, cat(), "SAIA", 1.0)
    before = dict(cfg[MG.KEY])
    assert not MG.migrate(cfg, cat(), "SAIA", 2.0)
    assert cfg[MG.KEY] == before


def test_local_name_fallbacks():
    cfg = {}
    MG.migrate(cfg, cat(), "OpenAI", 1.0)
    assert cfg[MG.KEY]["groups"][0]["name"] == "OpenAI lokal"
    cfg = {}
    MG.migrate(cfg, cat(), "", 1.0)
    assert cfg[MG.KEY]["groups"][0]["name"] == "Lokal"


def test_clean_ids_names_and_assignments():
    out = MG.clean({"groups": [{"id": "a", "name": "  A  b ", "hint": " x ", "collapsed": 1}, {"id": "a", "name": ""}, "kaputt"],
                    "assign": {"m1": "a", "m2": "fehlt", "": "a"}, "seen": {"m1": "5", "m2": "x"}})
    assert out["groups"][0] == {"id": "a", "name": "A b", "hint": "x", "collapsed": True}
    assert out["groups"][1]["name"] == "Gruppe" and out["groups"][1]["id"] != "a"
    assert out["assign"] == {"m1": "a"}
    assert out["seen"] == {"m1": 5.0}


def test_clean_keeps_seen_from_server():
    old = {"seen": {"m1": 10.0}}
    out = MG.clean({"groups": [{"id": "a", "name": "A"}], "assign": {"m1": "a"}, "seen": {"m1": 999}}, old)
    assert out["seen"] == {"m1": 10.0}  # die Oberfläche bestimmt „zuletzt angeboten“ nicht


def test_unassigned_and_group_of():
    cfg = {}
    MG.migrate(cfg, cat(), "SAIA", 1.0)
    mg = cfg[MG.KEY]
    assert MG.unassigned(mg, ["llama", "neu"]) == ["neu"]
    assert MG.group_of(mg, "llama") == mg["groups"][0]["id"]
    mg["groups"] = mg["groups"][1:]  # Gruppe gelöscht, Zuordnung zeigt ins Leere → nicht zugeordnet
    assert MG.group_of(mg, "llama") is None


def test_touch_forgets_after_90_days():
    cfg = {}
    MG.migrate(cfg, cat(), "SAIA", 0.0)
    mg = cfg[MG.KEY]
    later = MG.catalog([k for k in KNOWN if k["id"] != "qwen"], EXT)  # qwen wird nicht mehr angeboten
    assert MG.touch(mg, later, 30 * DAY)
    assert "qwen" in mg["assign"]
    MG.touch(mg, later, 89 * DAY)
    assert "qwen" in mg["assign"]
    assert MG.touch(mg, later, 91 * DAY)
    assert "qwen" not in mg["assign"] and "qwen" not in mg["seen"]
    assert "llama" in mg["assign"]


def test_touch_writes_at_most_daily():
    cfg = {}
    MG.migrate(cfg, cat(), "SAIA", 0.0)
    assert not MG.touch(cfg[MG.KEY], cat(), 3600.0)
    assert MG.touch(cfg[MG.KEY], cat(), DAY)


def test_view_for_chat():
    cfg = {}
    MG.migrate(cfg, cat(), "SAIA", 0.0)
    v = MG.view(cfg[MG.KEY])
    assert [set(g) for g in v] == [{"id", "name", "hint", "collapsed"}] * 2
    assert MG.view(None) == []


def test_removed_and_sensitive():
    old = {"groups": [{"id": "a", "name": "A"}, {"id": "b", "name": "B"}], "assign": {}}
    new = {"groups": [{"id": "a", "name": "A neu"}], "assign": {}}
    assert MG.removed(old, new) == ["B"]
    assert CR.admin_sensitive({MG.KEY: old}, {MG.KEY: new}, "u") == ["Modellgruppe „B“ löschen"]
    # umbenennen, umsortieren, Modelle verschieben: nicht heikel
    moved = {"groups": [{"id": "b", "name": "B"}, {"id": "a", "name": "X"}], "assign": {"m": "b"}}
    assert CR.admin_sensitive({MG.KEY: old}, {MG.KEY: moved}, "u") == []


def test_order_is_cleaned_and_ranks_models():
    out = MG.clean({"groups": [{"id": "a", "name": "A"}], "assign": {"m1": "a", "m2": "a"},
                    "order": ["m2", "m1", "m2", "", None, "x" * 300]})
    assert out["order"][:2] == ["m2", "m1"] and len(out["order"]) == 3 and len(out["order"][2]) == 200
    assert MG.rank(out, "m2") == 0 and MG.rank(out, "m1") == 1 and MG.rank(out, "neu") is None
    assert MG.clean({"order": [f"m{i}" for i in range(MG.ORDER_MAX + 50)]})["order"][-1] == f"m{MG.ORDER_MAX - 1}"
    assert MG.clean({})["order"] == []


def test_touch_forgets_the_order_of_vanished_models():
    cfg = {}
    MG.migrate(cfg, cat(), "SAIA", 0.0)
    mg = cfg[MG.KEY]
    mg["order"] = ["qwen", "llama"]
    later = MG.catalog([k for k in KNOWN if k["id"] != "qwen"], EXT)
    MG.touch(mg, later, 91 * DAY)
    assert mg["order"] == ["llama"]

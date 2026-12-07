"""Standard-Skills und fest geladene Skills (skillsauto.py, ADR-0022)."""
from __future__ import annotations

from _lm import load

SA = load("skillsauto")
CP = load("ctxparts")

SKILLS = {
    "a": {"id": "a", "name": "Alpha", "description": "erste", "body": "Tu A."},
    "b": {"id": "b", "name": "Beta", "description": "", "body": "Tu B."},
    "c": {"id": "c", "name": "Gamma", "description": "dritte", "body": "x" * 100},
}


def test_clean_ids_nur_bekannte_ohne_doppelte():
    assert SA.clean_ids(["b", "zz", "a", "b", None], SKILLS) == ["b", "a"]
    assert SA.clean_ids("a", SKILLS) == []
    assert SA.clean_ids(None, SKILLS) == []


def test_initial_erst_projekt_dann_global():
    assert SA.initial({"skills_auto": ["a", "b"]}, {"skills_auto": ["c", "a"]}, SKILLS) == ["c", "a", "b"]
    assert SA.initial({}, None, SKILLS) == []
    # Die verfügbaren Skills des Projekts werden nicht geladen, nur „bei jedem neuen Chat geladen“
    assert SA.initial(None, {"skills": ["a"]}, SKILLS) == []


def test_toggle():
    assert SA.toggle(["a"], "b", True) == ["a", "b"]
    assert SA.toggle(["a", "b"], "a", True) == ["b", "a"]
    assert SA.toggle(["a", "b"], "a", False) == ["b"]


def test_pick_laesst_verbotene_weg_und_begrenzt(monkeypatch):
    got, skipped = SA.pick(["a", "b", "zz"], SKILLS, lambda s: s["id"] != "b")
    assert [s["id"] for s in got] == ["a"] and skipped == []
    monkeypatch.setattr(SA, "MAX_SKILLS", 1)
    got, skipped = SA.pick(["a", "c"], SKILLS, lambda s: True)
    assert [s["id"] for s in got] == ["a"] and [s["id"] for s in skipped] == ["c"]
    monkeypatch.setattr(SA, "MAX_SKILLS", 5)
    monkeypatch.setattr(SA, "MAX_CHARS", 60)
    got, skipped = SA.pick(["c", "a"], SKILLS, lambda s: True)  # Gamma ist zu lang, Alpha passt noch
    assert [s["id"] for s in got] == ["a"] and [s["id"] for s in skipped] == ["c"]


def test_block_text():
    assert SA.block([], []) == ""
    txt = SA.block([SKILLS["a"], SKILLS["b"]], [SKILLS["c"]])
    assert txt.startswith("## Geladene Skills")
    assert "### Alpha\nerste\n\nTu A." in txt and "### Beta\nTu B." in txt
    assert "„Gamma“" in txt


def test_index_order_projekt_zuerst():
    lst = list(SKILLS.values())
    order = SA.index_order(lst, {"skills": ["c"]})
    assert [(s["id"], p) for s, p in order] == [("c", True), ("a", False), ("b", False)]
    assert [p for _s, p in SA.index_order(lst, None)] == [False, False, False]


def test_ctxparts_zaehlt_fest_geladene_skills():
    sizes = CP.prompt_sizes(1000, {"skills": 300, "project": 100})
    assert sizes == {"system": 600, "skills": 300, "project": 100}
    sent = [{"role": "system", "content": "x" * 1000}, {"role": "user", "content": "hallo"}]
    out = CP.measure(sent, sizes, {}, [], pinned=[{"name": "Alpha", "id": "a", "chars": 300}])
    assert out["chars"]["skills"] == 300
    assert out["skills"] == [{"name": "Alpha", "id": "a", "source": "pinned", "chars": 300}]

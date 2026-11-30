"""Organisation und Rollen (org.py): Prüfungen, Rollen aus dem Baum, Berichtsweg, Sicht der Person (Paket 17)."""
from __future__ import annotations

import pytest
from _lm import load

ORG = load("org")

PEOPLE = {"tm1", "tm2", "tm3", "tla", "tla2", "tlb", "gl1", "gl2", "sgl1", "sgl2", "x"}


def _org(**extra):
    """Gruppe G (fusioniert: 2× Leitung, 2× Stellvertretung) mit Team A (Doppelspitze) und Team B."""
    raw = {"enabled": True, "units": {
        "g": {"name": "Gruppe Technik", "level": "group",
              "leads": [{"user_id": "gl1"}, {"user_id": "gl2"}, {"user_id": "sgl1", "kind": "deputy"},
                        {"user_id": "sgl2", "kind": "deputy"}]},
        "a": {"name": "Team Netz", "level": "team", "parent": "g",
              "leads": [{"user_id": "tla"}, {"user_id": "tla2", "kind": "deputy"}], "members": ["tm1", "tm2"]},
        "b": {"name": "Team Server", "level": "team", "parent": "g", "leads": [{"user_id": "tlb"}], "members": ["tm3"]},
    }, "roles": {"r1": {"name": "Einkauf", "members": ["tm1", "x"]}}}
    raw.update(extra)
    return ORG.clean(raw, PEOPLE)


def test_default_is_off_and_everybody_has_only_all():
    org = ORG.stored(None)
    assert org["enabled"] is False
    assert ORG.roles_of(org, "tm1") == {"all"}
    assert ORG.report_to(org, "tm1") == []
    assert ORG.person_view(org, "tm1") == {"enabled": False}
    off = _org(enabled=False)
    assert ORG.roles_of(off, "tl") == {"all"} and ORG.reports(off, "tla") == {}


def test_roles_follow_the_tree_and_deputies_count_as_leads():
    org = _org()
    assert ORG.roles_of(org, "tm1") == {"all", "member", "r1"}
    assert ORG.roles_of(org, "tla") == {"all", "team_lead"}
    assert ORG.roles_of(org, "tla2") == {"all", "team_lead"}   # Stellvertretung: gleiche Rolle (R5)
    assert ORG.roles_of(org, "sgl2") == {"all", "group_lead"}
    assert ORG.roles_of(org, "x") == {"all", "r1"}              # nur freie Rolle, ohne Einheit
    assert ORG.role_name(org, "member") == "Teammitglied"


def test_report_goes_to_the_unit_and_all_its_leads_read():
    org = _org()
    assert [t["unit"] for t in ORG.report_to(org, "tm1")] == ["a"]
    assert [t["unit"] for t in ORG.report_to(org, "tla2")] == ["g"]
    assert ORG.readers(org, "g") == ["gl1", "gl2", "sgl1", "sgl2"]   # fusionierte Gruppe: alle vier lesen
    assert ORG.readers(org, "a") == ["tla", "tla2"]
    assert ORG.report_to(org, "gl1") == []                           # keine Geschäftsführung angelegt
    assert ORG.reports(org, "gl2") == {"g": {"members": [], "units": ["a", "b"]}}
    assert ORG.subtree(org, "g") == ["g", "a", "b"]


def test_double_role_team_lead_and_deputy_group_lead():
    raw = _org()
    raw["units"]["g"]["leads"].append({"user_id": "tlb", "kind": "deputy"})
    org = ORG.clean(raw, PEOPLE)
    assert ORG.roles_of(org, "tlb") == {"all", "team_lead", "group_lead"}
    assert [t["unit"] for t in ORG.report_to(org, "tlb")] == ["g"]   # berichtet an die Gruppe und liest dort mit
    assert "tlb" in ORG.readers(org, "g")


def test_unit_without_lead_reports_one_level_up_and_warns():
    raw = _org()
    raw["units"]["b"]["leads"] = []
    org = ORG.clean(raw, PEOPLE)
    t = ORG.report_to(org, "tm3")
    assert t == [{"unit": "g", "as": "member", "skipped": ["b"]}]
    assert any("keine Leitung" in w and "Gruppe Technik" in w for w in ORG.warnings(org))


def test_rules_one_home_unit_lead_not_member_levels():
    raw = _org()
    raw["units"]["b"]["members"].append("tm1")
    with pytest.raises(ValueError, match="nur in einer Einheit"):
        ORG.clean(raw, PEOPLE)
    raw = _org()
    raw["units"]["a"]["members"].append("tla")
    with pytest.raises(ValueError, match="nicht zugleich Mitglied"):
        ORG.clean(raw, PEOPLE)
    raw = _org()
    raw["units"]["g"]["parent"] = "a"     # Gruppe unter einem Team: Kreis bzw. falsche Ebene
    with pytest.raises(ValueError, match="Ebene höher"):
        ORG.clean(raw, PEOPLE)
    raw = _org()
    raw["units"]["a"]["parent"] = "fehlt"
    with pytest.raises(ValueError, match="gibt es nicht"):
        ORG.clean(raw, PEOPLE)
    with pytest.raises(ValueError, match="Person gibt es nicht"):
        ORG.clean(_org(), {"tm1"})
    raw = _org()
    raw["roles"]["r2"] = {"name": "einkauf"}
    with pytest.raises(ValueError, match="doppelt"):
        ORG.clean(raw, PEOPLE)


def test_slug_is_stable_when_renamed():
    org = _org()
    assert org["units"]["a"]["slug"] == "team-netz"
    raw = dict(org, units=dict(org["units"]))
    raw["units"]["a"] = dict(org["units"]["a"], name="Team Netzwerk Süd", slug=None)
    again = ORG.clean(raw, PEOPLE, old=org)
    assert again["units"]["a"]["slug"] == "team-netz"
    assert ORG.slugify("Größe & Maß") == "grosse-mass"


def test_changes_needing_confirm():
    org = _org()
    off = ORG.clean(dict(org, enabled=False), PEOPLE)
    assert any("einschalten" in x for x in ORG.changes_needing_confirm(off, org))
    raw = dict(org, units={k: v for k, v in org["units"].items() if k != "b"})
    raw["units"]["a"] = dict(org["units"]["a"], leads=[{"user_id": "tla"}])
    msgs = ORG.changes_needing_confirm(org, ORG.clean(raw, PEOPLE))
    assert any("Team Server" in x and "löschen" in x for x in msgs)
    assert any("Leitung von „Team Netz“" in x for x in msgs)
    assert ORG.changes_needing_confirm(org, org) == []


def test_person_sees_own_unit_and_leads_above_but_not_the_tree():
    org = _org()
    v = ORG.person_view(org, "tm1", {"tla": "Anna"})
    assert v["home"]["name"] == "Team Netz"
    assert [x["name"] for x in v["home"]["leads"]] == ["Anna", "tla2"]
    assert [x["kind_label"] for x in v["home"]["leads"]] == ["Leitung", "Stellvertretung"]
    assert [x["user_id"] for x in v["home"]["members"]] == ["tm1", "tm2"]
    assert [u["id"] for u in v["report_to"]] == ["a"] and "members" not in v["report_to"][0]
    assert {r["id"] for r in v["roles"]} == {"member", "r1"}
    flat = repr(v)
    assert "Team Server" not in flat and "tm3" not in flat   # andere Teams sieht nur der Admin
    gl = ORG.person_view(org, "gl1")
    assert [u["id"] for u in gl["leads"]] == ["g"] and gl["home"] is None


def test_warnings_for_people_without_access():
    org = _org()
    w = ORG.warnings(org, allowed=PEOPLE - {"tm2"}, names={"tm2": "Bernd"})
    assert any("Bernd" in x and "nicht nutzen" in x for x in w)

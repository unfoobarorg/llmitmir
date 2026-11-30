"""Pflichtaufgaben (roletasks.py): Prüfung, Instanzen bei der Person, Sperren, Budget (Paket 17)."""
from __future__ import annotations

from datetime import date

import pytest
from _lm import load

RTK = load("roletasks")
SK = load("skillcheck")

ROLES = {"all", "member", "team_lead", "group_lead", "top_lead", "r1"}


def _defs(**over):
    raw = [dict({"id": "weekly", "name": "Weekly", "prompt": "Fasse meine Woche zusammen.",
                 "schedule": {"type": "weekly", "time": "15:00", "days": [4]}, "roles": ["member"],
                 "needs_creds": ["webdav"], "allow_write": ["dav_write"]}, **over)]
    return RTK.clean(raw, role_ids=ROLES, skill_ids={"z1"}, is_external=lambda k: k.startswith("ext:"),
                     cred_types={"webdav", "gitlab", "imap"})


CREDS = {"c1": {"id": "c1", "type": "webdav", "name": "Nextcloud"}, "c2": {"id": "c2", "type": "imap", "name": "Mail"}}


def test_definitions_are_validated():
    d = _defs()[0]
    assert d["version"] == 1 and d["notify"] == "on_change" and d["budget_requests_day"] == 0
    for over, msg in [({"prompt": ""}, "Auftrag"), ({"roles": []}, "Rolle"), ({"roles": ["nope"]}, "gibt es nicht"),
                      ({"model": "ext:claude"}, "Hauptanbieters"), ({"central_skill_id": "zz"}, "zentralen Skill"),
                      ({"needs_creds": ["fax"]}, "Zugangsart"), ({"schedule": {"type": "once", "at": "2026-12-01T08:00"}},
                                                                 "Zeitplan")]:
        with pytest.raises(ValueError, match=msg):
            _defs(**over)


def test_version_counts_only_real_changes():
    d1 = _defs()
    again = RTK.clean(d1, role_ids=ROLES, skill_ids=set(), is_external=lambda k: False, cred_types={"webdav"}, old=d1)
    assert again[0]["version"] == 1
    changed = RTK.clean([dict(d1[0], prompt="Neu")], role_ids=ROLES, skill_ids=set(), is_external=lambda k: False,
                        cred_types={"webdav"}, old=d1)
    assert changed[0]["version"] == 2


def test_sync_creates_updates_and_removes_instances_in_place():
    defs = _defs()
    tasks = {"own": {"id": "own", "name": "Eigene"}}
    changed, removed = RTK.sync(tasks, defs, {"all", "member"}, CREDS, 100.0)
    t = tasks["rt-weekly"]
    assert changed == [t] and removed == []
    assert t["origin"] == "role" and t["external_fallback"] is False and t["share"] == {"users": {}}
    assert t["enabled"] is False and t["setup_missing"] == ["webdav"]   # erst eigenen Zugang zuordnen
    RTK.set_creds(t, defs[0], ["c1"], CREDS)
    assert t["enabled"] is True and t["setup_missing"] == []
    t["last_run"] = {"status": "done"}
    t["prompt"] = "von Hand geändert"
    same = t
    defs2 = RTK.clean([dict(defs[0], prompt="Neuer Auftrag")], role_ids=ROLES, skill_ids=set(),
                      is_external=lambda k: False, cred_types={"webdav"}, old=defs)
    changed, _ = RTK.sync(tasks, defs2, {"all", "member"}, CREDS, 200.0)
    assert tasks["rt-weekly"] is same                       # gleiches Objekt: ein laufender Lauf merkt nichts
    assert same["prompt"] == "Neuer Auftrag" and same["role_version"] == 2
    assert same["cred_allow"] == ["c1"] and same["last_run"] == {"status": "done"}   # Zustand der Person bleibt
    _, removed = RTK.sync(tasks, defs2, {"all", "team_lead"}, CREDS, 300.0)   # Rolle verloren
    assert [r["id"] for r in removed] == ["rt-weekly"] and set(tasks) == {"own"}


def test_all_role_and_disabled_definitions():
    defs = _defs(roles=["all"])
    assert RTK.applies(defs[0], {"all"})
    off = _defs(enabled=False)
    assert not RTK.applies(off[0], {"all", "member"})


def test_deleted_credential_sends_task_back_to_setup():
    defs = _defs()
    tasks: dict = {}
    RTK.sync(tasks, defs, {"all", "member"}, CREDS, 1.0)
    RTK.set_creds(tasks["rt-weekly"], defs[0], ["c1"], CREDS)
    RTK.sync(tasks, defs, {"all", "member"}, {"c2": CREDS["c2"]}, 2.0)
    assert tasks["rt-weekly"]["enabled"] is False and tasks["rt-weekly"]["cred_allow"] == []


def test_budget_beyond_the_personal_quota():
    d0 = _defs()[0]
    task = {"id": "rt-weekly"}
    assert not RTK.budget_left(task, d0)                     # 0 = wie das Kontingent der Person
    d = _defs(budget_requests_day=2)[0]
    day = date(2026, 11, 30)
    assert RTK.budget_left(task, d, day)
    RTK.count(task, 1, 100, day)
    RTK.count(task, 1, 100, day)
    assert not RTK.budget_left(task, d, day)
    assert task["role_usage"]["2026-11-30"] == {"requests": 2, "tokens": 200}
    RTK.count(task, 1, 0, date(2026, 12, 20))                 # alte Tage fallen weg
    assert "2026-11-30" not in task["role_usage"]


def test_person_view_and_lock_message():
    d = _defs()[0]
    v = RTK.person_view(d, {"setup_missing": ["webdav"]}, {"member": "Teammitglied"})
    assert v["roles"] == ["Teammitglied"] and v["setup_missing"] == ["webdav"] and v["task_id"] == "rt-weekly"
    assert "nur der Admin" in RTK.locked_error({"name": "Weekly"})


def test_central_skills_by_role():
    cs = SK.clean_central([{"name": "Alle", "body": "A"}, {"name": "TL", "body": "T", "roles": ["team_lead"]},
                           {"name": "Hilfe", "mode": "on_demand", "body": "H", "roles": ["member", "all"]}],
                          role_ids=ROLES)
    assert "roles" not in cs[0] and cs[1]["roles"] == ["team_lead"] and "roles" not in cs[2]   # „all“ = für alle
    with pytest.raises(ValueError, match="gibt es nicht"):
        SK.clean_central([{"name": "X", "roles": ["nope"]}], role_ids=ROLES)
    cfg = {"central_skills": cs}
    assert "### TL" not in SK.always_text(cfg, {"all", "member"})
    assert "### TL" in SK.always_text(cfg, {"all", "team_lead"})
    assert "### TL" in SK.always_text(cfg, {"all"}, also=cs[1]["id"])   # Skill einer Pflichtaufgabe
    assert "### TL" in SK.always_text(cfg)                               # ohne Rollen: wie bisher (alle)
    assert SK.find_central(cfg, "TL", roles={"all"}) is None
    assert SK.find_central(cfg, "TL", roles={"all", "team_lead"})["name"] == "TL"
    vis = SK.visible_central(cfg, {}, {"all", "team_lead"}, {"team_lead": "Teamleitung"})
    assert [(s["name"], s.get("roles")) for s in vis] == [("TL", ["Teamleitung"])]
    assert SK.visible_central(cfg, {}, {"all", "member"}) == []

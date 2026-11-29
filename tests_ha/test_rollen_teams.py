"""Rollen & Teams in einem echten Home Assistant (Paket 17, ADR-0013): Organisation speichern, Pflichtaufgaben bei der
Person, Sperren, Zugänge zuordnen, rollenbasierte Skills – und dass eine Leitung dadurch keine Daten bekommt."""
from __future__ import annotations

DOMAIN = "llmitmir"


async def _ws(client, typ: str, **kw) -> dict:
    await client.send_json_auto_id({"type": f"{DOMAIN}/{typ}", **kw})
    return await client.receive_json()


async def _ok(client, typ: str, **kw):
    msg = await _ws(client, typ, **kw)
    assert msg["success"], msg
    return msg["result"]


def _org(lead: str, member: str) -> dict:
    return {"enabled": True, "units": {
        "g": {"name": "Gruppe Technik", "level": "group", "leads": [{"user_id": lead}]},
        "a": {"name": "Team Netz", "level": "team", "parent": "g", "members": [member]}}}


WEEKLY = {"id": "weekly", "name": "Weekly", "prompt": "Fasse meine Woche zusammen.", "roles": ["member"],
          "schedule": {"type": "weekly", "time": "15:00", "days": [4]}, "needs_creds": ["webdav"],
          "allow_write": ["dav_write"]}


async def test_org_role_tasks_and_locks(hass, llmitmir, hass_ws_client, hass_admin_user, hass_read_only_user,
                                        hass_read_only_access_token):
    m = llmitmir["manager"]
    admin = await hass_ws_client(hass)
    await _ok(admin, "admin/save", config={"allowed_users": [hass_admin_user.id, hass_read_only_user.id]})
    lead, member = hass_admin_user.id, hass_read_only_user.id

    view = await _ok(admin, "admin/org")
    assert view["org"]["enabled"] is False and view["rev"] == 0   # Vorgabe: aus

    # Einschalten und Schreibrechte einer Pflichtaufgabe sind heikel: erst Rückfrage, nichts gespeichert
    ask = await _ok(admin, "admin/org_save", org=_org(lead, member), role_tasks=[WEEKLY], base=0)
    assert any("einschalten" in x for x in ask["confirm"]) and any("dav_write" in x for x in ask["confirm"])
    assert m.org()["enabled"] is False
    view = await _ok(admin, "admin/org_save", org=_org(lead, member), role_tasks=[WEEKLY], base=0, confirmed=True)
    assert view["rev"] == 1 and view["org"]["units"]["a"]["slug"] == "team-netz"
    stale = await _ws(admin, "admin/org_save", org=_org(lead, member), base=0)
    assert not stale["success"] and "inzwischen geändert" in stale["error"]["message"]

    # Die Person sieht ihre Einheit, ihre Leitung und die Vorgabe – die Aufgabe wartet auf einen eigenen Zugang
    other = await hass_ws_client(hass, hass_read_only_access_token)
    boot = await _ok(other, "bootstrap")
    assert boot["org"]["home"]["name"] == "Team Netz"
    assert [u["name"] for u in boot["org"]["report_to"]] == ["Gruppe Technik"]
    assert [t["name"] for t in boot["org"]["role_tasks"]] == ["Weekly"]
    task = next(t for t in boot["tasks"] if t["id"] == "rt-weekly")
    assert task["locked"] is True and task["can_edit"] is False and task["setup_missing"] == ["webdav"]

    # Nicht änderbar: speichern, löschen, teilen; ohne Zugang auch nicht starten
    for typ, kw in [("task/save", {"task": dict(task, prompt="Mach nichts.")}), ("task/delete", {"task_id": "rt-weekly"}),
                    ("task/share", {"task_id": "rt-weekly", "users": []})]:
        res = await _ws(other, typ, **kw)
        assert not res["success"] and "nur der Admin" in res["error"]["message"], (typ, res)
    res = await _ws(other, "task/run_now", task_id="rt-weekly")
    assert not res["success"] and "Zugang" in res["error"]["message"]

    # Das Einzige, was die Person ändert: ihren eigenen Zugang zuordnen
    st = await m.user_store(member)
    st.meta["credentials"]["c1"] = {"id": "c1", "type": "webdav", "name": "Meine Nextcloud", "fields": {}}
    res = await _ok(other, "task/role_credentials", task_id="rt-weekly", credentials=["Meine Nextcloud"])
    assert res["enabled"] is True and res["setup_missing"] == [] and res["cred_allow"] == ["c1"]

    # Grundsatz: Die Leitung bekommt durch die Rolle nichts von den Daten der Person
    runs = await _ws(admin, "task/runs", task_id="rt-weekly")
    assert not runs["success"]
    lboot = await _ok(admin, "bootstrap")
    assert not any(t["id"] == "rt-weekly" for t in lboot["tasks"])
    assert lboot["org"]["leads"][0]["name"] == "Gruppe Technik"

    # Admin ändert den Auftrag: gilt sofort, der Zugang der Person bleibt
    defs = (await _ok(admin, "admin/org"))["role_tasks"]
    await _ok(admin, "admin/org_save", role_tasks=[dict(defs[0], prompt="Neu: Woche und Risiken.")], base=1)
    t = st.meta["tasks"]["rt-weekly"]
    assert t["prompt"] == "Neu: Woche und Risiken." and t["role_version"] == 2 and t["cred_allow"] == ["c1"]

    # Person verlässt das Team: die Pflichtaufgabe entfällt
    org = (await _ok(admin, "admin/org"))["org"]
    org["units"]["a"]["members"] = []
    await _ok(admin, "admin/org_save", org=org, base=2)
    assert "rt-weekly" not in st.meta["tasks"]


async def test_role_skills_only_for_their_role(hass, llmitmir, hass_ws_client, hass_admin_user, hass_read_only_user,
                                               hass_read_only_access_token):
    from custom_components.llmitmir.agent import Run, ToolContext

    m = llmitmir["manager"]
    admin = await hass_ws_client(hass)
    lead, member = hass_admin_user.id, hass_read_only_user.id
    await _ok(admin, "admin/save", config={"allowed_users": [lead, member]})
    await _ok(admin, "admin/org_save", org=_org(lead, member), base=0, confirmed=True)
    bad = await _ws(admin, "admin/save", config={"central_skills": [{"name": "X", "body": "x", "roles": ["gibtsnicht"]}]})
    assert not bad["success"]
    await _ok(admin, "admin/save", config={"central_skills": [
        {"name": "Weekly-Schema", "body": "Gliedere nach Fortschritt, Problemen, Risiken.", "roles": ["member"]}]})

    def prompt(user, st):
        chat = {"id": "c-" + user.id[:6], "kind": "chat", "model": "glm-5.3", "messages": []}
        return ToolContext(m, user, st, chat, Run(id="r1", user_id=user.id, chat_id=chat["id"], kind="chat"), None).system_prompt()

    assert "Gliedere nach Fortschritt" in prompt(hass_read_only_user, await m.user_store(member))
    assert "Gliedere nach Fortschritt" not in prompt(hass_admin_user, await m.user_store(lead))
    other = await hass_ws_client(hass, hass_read_only_access_token)
    boot = await _ok(other, "bootstrap")
    assert [(s["name"], s["roles"]) for s in boot["used_central_skills"]] == [("Weekly-Schema", ["Teammitglied"])]
    # eine Rolle, die ein zentraler Skill nutzt, lässt sich nicht einfach löschen
    org = (await _ok(admin, "admin/org"))["org"]
    org["roles"]["r1"] = {"name": "Einkauf"}
    await _ok(admin, "admin/org_save", org=org, base=1)
    await _ok(admin, "admin/save", config={"central_skills": [{"name": "E", "body": "e", "roles": ["r1"]}]})
    org["roles"].pop("r1")
    gone = await _ws(admin, "admin/org_save", org=org, base=2)
    assert not gone["success"] and "erst dort entfernen" in gone["error"]["message"]

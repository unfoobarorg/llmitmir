"""Auto-Save im Admin gegen ein echtes Home Assistant: Versionen je Bereich, Konflikte, Bestätigung heikler Änderungen,
Rückgängig und Zusammenfassen im Zugriffsprotokoll (configrev.py, ws.py)."""
from __future__ import annotations

import json
from unittest.mock import patch

import pytest

DOMAIN = "llmitmir"
SECRET = "geheimer-schluessel-4711"  # secret-scan:ignore


async def _ws(client, typ: str, **kw) -> dict:
    await client.send_json_auto_id({"type": f"{DOMAIN}/{typ}", **kw})
    return await client.receive_json()


async def _ok(client, typ: str, **kw):
    msg = await _ws(client, typ, **kw)
    assert msg["success"], msg
    return msg["result"]


async def test_only_the_saved_section_changes_and_gets_a_new_version(hass, llmitmir, hass_ws_client):
    admin = await hass_ws_client(hass)
    view = await _ok(admin, "admin/get")
    assert view["revisions"].get("billing", 0) == 0
    view = await _ok(admin, "admin/save", config={"billing": {"limit_default": 20}}, base={"billing": 0})
    assert view["revisions"]["billing"] == 1 and "models" not in view["revisions"]
    # unverändert gespeichert: keine neue Version
    view = await _ok(admin, "admin/save", config={"billing": {"limit_default": 20}}, base={"billing": 1})
    assert view["revisions"]["billing"] == 1


async def test_a_stale_version_is_a_conflict_and_changes_nothing(hass, llmitmir, hass_ws_client):
    m = llmitmir["manager"]
    one, two = await hass_ws_client(hass), await hass_ws_client(hass)
    await _ok(one, "admin/save", config={"billing": {"limit_default": 20}}, base={"billing": 0})
    msg = await _ws(two, "admin/save", config={"billing": {"limit_default": 5}}, base={"billing": 0})
    assert not msg["success"] and msg["error"]["code"] == "conflict" and "neu geladen" in msg["error"]["message"]
    assert m.config.data["billing"]["limit_default"] == 20
    # ein anderer Bereich ist davon nicht betroffen
    await _ok(two, "admin/save", config={"search": {"provider": "duckduckgo"}}, base={"search": 0})


async def test_sensitive_changes_need_confirmation(hass, llmitmir, hass_ws_client):
    m = llmitmir["manager"]
    admin = await hass_ws_client(hass)
    msg = await _ws(admin, "admin/save", config={"shared_key": SECRET}, base={"shared_key": 0})
    assert not msg["success"] and msg["error"]["code"] == "confirm" and "Schlüssel" in msg["error"]["message"]
    assert m.config.data.get("shared_key") != SECRET
    assert SECRET not in json.dumps(msg)
    await _ok(admin, "admin/save", config={"shared_key": SECRET}, base={"shared_key": 0}, confirmed=True)
    assert m.config.data["shared_key"] == SECRET
    # „Chats mit internen Daten sperren“ ausschalten senkt den Schutz
    msg = await _ws(admin, "admin/save", config={"credentials_policy": {"lock_chats": False}})
    assert msg["error"]["code"] == "confirm"


async def test_undo_is_logged_on_its_own_without_values(hass, llmitmir, hass_ws_client):
    admin = await hass_ws_client(hass)
    await _ok(admin, "admin/save", config={"billing": {"limit_default": 20}}, base={"billing": 0})
    await _ok(admin, "admin/save", config={"billing": {"limit_default": 0}}, base={"billing": 1}, undo=True)
    ev = (await _ok(admin, "admin/audit", filters={"kind": "admin_action"}))["events"]
    tools = sorted(e["tool"] for e in ev if e.get("tool") in ("admin_save", "admin_undo"))
    assert tools == ["admin_save", "admin_undo"]
    assert all(e["target"]["object"] == "billing" for e in ev if e.get("tool") in ("admin_save", "admin_undo"))


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_many_autosaves_become_one_entry_with_a_count(hass, llmitmir, hass_ws_client, expected_lingering_timers):
    from custom_components.llmitmir import ws as WS

    admin = await hass_ws_client(hass)
    with patch.object(WS, "ADMIN_AUDIT_WINDOW", 60):
        for i in range(4):
            await _ok(admin, "admin/save", config={"billing": {"limit_default": 10 + i}}, base={"billing": i})
        ev = (await _ok(admin, "admin/audit", filters={"kind": "admin_action"}))["events"]
        assert len([e for e in ev if e.get("tool") == "admin_save"]) == 1
        # Fenster abgelaufen: ein Eintrag mit Zähler für die übrigen drei
        m = llmitmir["manager"]
        co = m.__dict__["_admin_audit"]
        for cur in co._open.values():
            cur["start"] -= 61
        WS._audit_flush(m, "admin_save")
        ev = (await _ok(admin, "admin/audit", filters={"kind": "admin_action"}))["events"]
        counted = [e for e in ev if e.get("tool") == "admin_save" and e.get("count")]
        assert len(counted) == 1 and counted[0]["count"] == 3


# ----------------------------------------------------------------- Paket 7b: Seiten der Personen

async def test_project_versions_conflicts_and_confirmations(hass, llmitmir, hass_ws_client):
    one, two = await hass_ws_client(hass), await hass_ws_client(hass)
    p = await _ok(one, "project/save", project={"name": "P", "no_external": True})
    assert p["rev"] == 1
    p = await _ok(one, "project/save", project=dict(p, name="P2"), base=1)
    assert p["rev"] == 2
    msg = await _ws(two, "project/save", project=dict(p, name="P3"), base=1)
    assert msg["error"]["code"] == "conflict" and "anderen Fenster" in msg["error"]["message"]
    msg = await _ws(one, "project/save", project=dict(p, no_external=False), base=2)
    assert msg["error"]["code"] == "confirm" and "externe Modelle" in msg["error"]["message"]
    p = await _ok(one, "project/save", project=dict(p, no_external=False), base=2, confirmed=True)
    assert p["no_external"] is False and p["rev"] == 3


async def test_settings_version_ignores_the_panel_language(hass, llmitmir, hass_ws_client):
    admin = await hass_ws_client(hass)
    r = await _ok(admin, "settings/save", settings={"show_reasoning": True})
    rev = r["rev"]
    assert (await _ok(admin, "settings/save", settings={"ui_lang": "de"}))["rev"] == rev
    msg = await _ws(admin, "settings/save", settings={"retention_days": 3}, base=rev)
    assert msg["error"]["code"] == "confirm"
    msg = await _ws(admin, "settings/save", settings={"show_reasoning": False}, base=rev - 1)
    assert msg["error"]["code"] == "conflict"


async def test_credential_secret_needs_confirmation(hass, llmitmir, hass_ws_client):
    admin = await hass_ws_client(hass)
    cred = await _ok(admin, "credential/save", credential={"name": "Konto", "type": "other", "fields": {"token": SECRET},
                                                           "secret_fields": ["token"]})
    msg = await _ws(admin, "credential/save", credential={"id": cred["id"], "fields": {"token": "anders"}}, base=cred["rev"])
    assert msg["error"]["code"] == "confirm" and SECRET not in json.dumps(msg)
    cred = await _ok(admin, "credential/save", credential={"id": cred["id"], "name": "Konto neu"}, base=cred["rev"])
    assert cred["name"] == "Konto neu" and cred["rev"] == 2


async def test_task_versions_conflicts_and_confirmations(hass, llmitmir, hass_ws_client):
    """task/save: Version und Konflikt (aus dem Integrationstest, 561e537), dazu Rückfragen und Rückgängig."""
    one, two = await hass_ws_client(hass), await hass_ws_client(hass)
    task = await _ok(one, "task/save", task={"name": "Wetter", "prompt": "Wie wird das Wetter?", "enabled": False,
                                             "schedule": {"type": "daily", "time": "08:00"}})
    rev = task.get("rev") or 0
    task = await _ok(one, "task/save", task={**task, "name": "Wetter früh"}, base=rev)
    assert task["rev"] == rev + 1
    msg = await _ws(two, "task/save", task={**task, "name": "Wetter spät"}, base=rev)
    assert not msg["success"] and msg["error"]["code"] == "conflict"
    # Schutz lockern: Schreibrechte nur mit Bestätigung (Notfall extern prüft test_configrev, hier fehlt der externe Anbieter)
    msg = await _ws(one, "task/save", task={**task, "allow_write": ["notify"]}, base=task["rev"])
    assert not msg["success"] and msg["error"]["code"] == "confirm"
    task = await _ok(one, "task/save", task={**task, "allow_write": ["notify"]}, base=task["rev"], confirmed=True)
    assert task["allow_write"] == ["notify"]
    # Rückgängig ist ein gewöhnliches Speichern des vorigen Stands – Rechte zurücknehmen fragt nicht nach
    task = await _ok(one, "task/save", task={**task, "allow_write": []}, base=task["rev"])
    assert task["allow_write"] == [] and task["name"] == "Wetter früh"


async def test_search_index_and_subchats_save_on_their_own(hass, llmitmir, hass_ws_client):
    """Chatsuche und Teilaufgaben: je ein eigener Bereich mit Version; Rückgängig speichert den alten Stand."""
    m = llmitmir["manager"]
    admin = await hass_ws_client(hass)
    view = await _ok(admin, "admin/get")
    sc = view["subchats"]
    old = {k: sc.get(k) for k in ("defaults", "users", "neigung", "small_auto", "small_below")}  # wie adminSection()
    view = await _ok(admin, "admin/save", config={"search_index": {"limit": 4000}}, base={"search_index": 0})
    assert view["revisions"]["search_index"] == 1 and "subchats" not in view["revisions"]
    assert m.config.data["search_index"] == {"limit": 4000}
    new = {**old, "neigung": 4 if old["neigung"] != 4 else 0}
    view = await _ok(admin, "admin/save", config={"subchats": new}, base={"subchats": 0})
    assert view["revisions"]["subchats"] == 1 and view["revisions"]["search_index"] == 1
    assert view["subchats"]["neigung"] == new["neigung"]
    view = await _ok(admin, "admin/save", config={"subchats": old}, base={"subchats": 1}, undo=True)
    assert view["subchats"]["neigung"] == old["neigung"] and view["revisions"]["subchats"] == 2
    trimmed = await _ok(admin, "admin/search_index_trim")
    assert trimmed["removed"] == 0

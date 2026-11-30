"""Menü ⋯ der Zugangsliste in einem echten Home Assistant: credential/rename und credential/duplicate (ws.py, manage.py)."""
from __future__ import annotations

import json

DOMAIN = "llmitmir"
SECRET = "geheim-fuer-den-test-0815"  # secret-scan:ignore
WETTER = {"name": "Wetter", "type": "bearer", "audience": "all", "fixed": {"url": "https://api.wetter.example"}}


async def _ws(client, typ: str, **kw) -> dict:
    await client.send_json_auto_id({"type": f"{DOMAIN}/{typ}", **kw})
    return await client.receive_json()


async def _ok(client, typ: str, **kw):
    msg = await _ws(client, typ, **kw)
    assert msg["success"], msg
    return msg["result"]


async def _bearer(client, name="Konto", **extra):
    return await _ok(client, "credential/save", credential={
        "name": name, "type": "bearer", "scope": "dedicated", "external": True, "hosts": ["api2.example.org"],
        "notes": "Teamkonto", "fields": {"url": "https://api.example.org", "token": SECRET}, **extra})


async def test_rename_a_credential(hass, llmitmir, hass_ws_client, hass_admin_user):
    client = await hass_ws_client(hass)
    cred = await _bearer(client)
    renamed = await _ok(client, "credential/rename", credential_id=cred["id"], name="  Konto neu ")
    assert renamed["name"] == "Konto neu" and renamed["rev"] == (cred.get("rev") or 0) + 1
    assert SECRET not in json.dumps(renamed)  # die Antwort ist maskiert
    st = await llmitmir["manager"].user_store(hass_admin_user.id)
    stored = st.meta["credentials"][cred["id"]]
    assert stored["name"] == "Konto neu" and stored["fields"]["token"] == SECRET  # Geheimnis unverändert
    boot = await _ok(client, "bootstrap")
    assert [c["name"] for c in boot["credentials"]] == ["Konto neu"]


async def test_rename_is_refused_for_empty_taken_or_unknown_names(hass, llmitmir, hass_ws_client):
    client = await hass_ws_client(hass)
    a = await _bearer(client, "Eins")
    await _bearer(client, "Zwei")
    for name, text in (("   ", "Name fehlt"), ("zwei", "schon einen Zugang")):
        msg = await _ws(client, "credential/rename", credential_id=a["id"], name=name)
        assert not msg["success"] and text in msg["error"]["message"], msg
    msg = await _ws(client, "credential/rename", credential_id="gibt-es-nicht", name="x")
    assert not msg["success"]


async def test_duplicate_has_the_settings_but_no_secrets(hass, llmitmir, hass_ws_client, hass_admin_user):
    client = await hass_ws_client(hass)
    cred = await _bearer(client)
    copy = await _ok(client, "credential/duplicate", credential_id=cred["id"])
    assert copy["id"] != cred["id"] and copy["name"] == "Konto (Kopie)"
    again = await _ok(client, "credential/duplicate", credential_id=cred["id"])
    assert again["name"] == "Konto (Kopie 2)"
    st = await llmitmir["manager"].user_store(hass_admin_user.id)
    stored = st.meta["credentials"][copy["id"]]
    # Einstellungen inklusive Freigabe für externe Modelle; kein Geheimnis, weder in der Antwort noch gespeichert
    assert stored["fields"] == {"url": "https://api.example.org"}
    assert stored["external"] is True and stored["scope"] == "dedicated" and stored["hosts"] == ["api2.example.org"]
    assert stored["notes"] == "Teamkonto" and "check" not in stored and not stored.get("uses")
    assert SECRET not in json.dumps(copy) and SECRET not in json.dumps(stored)
    # das Original behält sein Geheimnis, die Kopie ist ein eigener Eintrag
    assert st.meta["credentials"][cred["id"]]["fields"]["token"] == SECRET
    assert len(st.meta["credentials"]) == 3


async def test_duplicate_and_rename_are_refused_for_connector_credentials(hass, llmitmir, hass_ws_client):
    client = await hass_ws_client(hass)
    view = await _ok(client, "admin/save", confirmed=True, config={"connectors": [WETTER]})
    conn = await _ok(client, "connector/connect", connector_id=view["connectors"][0]["id"], fields={"token": "t" * 24})
    for typ, kw in (("credential/duplicate", {}), ("credential/rename", {"name": "Anders"})):
        msg = await _ws(client, typ, credential_id=conn["id"], **kw)
        assert not msg["success"] and "Konnektor" in msg["error"]["message"], msg
    boot = await _ok(client, "bootstrap")
    assert [c["name"] for c in boot["credentials"]] == [conn["name"]]


async def test_duplicate_needs_free_credentials_to_be_allowed(hass, llmitmir, hass_ws_client):
    client = await hass_ws_client(hass)
    cred = await _bearer(client)
    await _ok(client, "admin/save", config={"credentials_policy": {"free_credentials": False}})
    msg = await _ws(client, "credential/duplicate", credential_id=cred["id"])
    assert not msg["success"] and "ohne Konnektor" in msg["error"]["message"], msg
    boot = await _ok(client, "bootstrap")
    assert len(boot["credentials"]) == 1

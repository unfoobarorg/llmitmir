"""Zugangsprobleme im Chat in einem echten Home Assistant: der Schritt trägt das Feld ``problem`` (credproblem.py)."""
from __future__ import annotations

import json

DOMAIN = "llmitmir"
FIELDS = {"username": "niko", "password": "app-pw-123456"}  # Testwert, kein echtes Passwort  secret-scan:ignore


async def _ok(client, typ: str, **kw):
    await client.send_json_auto_id({"type": f"{DOMAIN}/{typ}", **kw})
    msg = await client.receive_json()
    assert msg["success"], msg
    return msg["result"]


def _call(name: str, args: dict, cid: str = "t1") -> dict:
    return {"id": cid, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


def _ctx(m, user, st, cid: str):
    from custom_components.llmitmir.agent import Run, ToolContext

    chat = {"id": cid, "kind": "cowork", "model": "glm-5.3", "messages": [], "project_id": "pz"}
    return ToolContext(m, user, st, chat, Run(id="r-" + cid, user_id=user.id, chat_id=cid, kind="cowork"), None)


async def test_locked_matrix_and_admin_block_reach_the_step(hass, llmitmir, hass_ws_client, hass_admin_user):
    m = llmitmir["manager"]
    st = await m.user_store(hass_admin_user.id)
    # Matrix-Zugang nach einem Neustart: eingerichtet, aber gesperrt (kein Tresor offen)
    st.meta["credentials"]["kmx"] = {"id": "kmx", "name": "GWDG Matrix", "type": "matrix", "scope": "personal", "rooms": [],
                                     "fields": {"url": "https://matrix.example.org", "user_id": "@t:example.org",
                                                "device_id": "LLMITMIRAB", "vault": "x"}}
    st.meta["projects"]["pz"] = {"id": "pz", "name": "Zugänge", "credentials": ["kmx"]}  # Zugang vorab erlaubt
    res = await _ctx(m, hass_admin_user, st, "kp1").execute(_call("matrix_rooms", {"zugang": "GWDG Matrix"}))
    assert res["status"] == "error" and "gesperrt" in res["content"], res
    p = res["problem"]
    assert p["kind"] == "locked" and p["cred_id"] == "kmx" and p["cred"] == "GWDG Matrix" and p["cred_type"] == "matrix"

    # Konnektor vom Admin ausgeschaltet: der Zugang ist gesperrt
    admin = await hass_ws_client(hass)
    view = await _ok(admin, "admin/save", confirmed=True, config={"connectors": [{
        "name": "Nextcloud", "type": "webdav", "audience": "all", "fixed": {"url": "https://cloud.example.org"}}]})
    k = view["connectors"][0]
    cred = await _ok(admin, "connector/connect", connector_id=k["id"], fields=FIELDS)
    st.meta["projects"]["pz"]["credentials"].append(cred["id"])
    await _ok(admin, "admin/save", config={"connectors": [dict(k, enabled=False)]})
    res = await _ctx(m, hass_admin_user, st, "kp2").execute(_call("dav_list", {"zugang": "Nextcloud", "pfad": "/"}))
    assert res["status"] == "error", res
    assert res["problem"]["kind"] == "blocked" and res["problem"]["cred_id"] == cred["id"]

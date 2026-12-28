"""Befunde aus dem Test der Gruppen-Policy: Freigabe nach wirksamer Einstufung (B1), Ablehnung ohne Rolle im Protokoll (B3)."""
from __future__ import annotations

import json
import time

import pytest

DOMAIN = "llmitmir"


async def _ok(client, typ: str, **kw):
    await client.send_json_auto_id({"type": f"{DOMAIN}/{typ}", **kw})
    msg = await client.receive_json()
    assert msg["success"], msg
    return msg["result"]


async def test_admin_sieht_die_klasse_nach_der_der_server_freigibt(hass, llmitmir, hass_ws_client, hass_admin_user):
    m, uid = llmitmir["manager"], hass_admin_user.id
    known = [{"id": x, "name": x, "status": "ready"} for x in ("haus", "fern", "offen")] + [
        {"id": "saia", "name": "saia", "status": "ready", "external": True}]
    m.config.data["models"] = {"known": known, "enabled": [x["id"] for x in known]}
    m._models_at = time.time()
    m.sync_groups(save=False)
    gruppen = json.dumps(m.config.data["model_groups"]["assign"], sort_keys=True)
    admin = await hass_ws_client(hass)
    for modell, klasse in (("fern", "extern"), ("offen", "unklar"), ("saia", "lokal")):
        await _ok(admin, "governance/modellzulassung/modell", modell=modell, klasse=klasse)
    view = await _ok(admin, "admin/get")
    assert view["model_klassen"] == {"haus": "lokal", "fern": "extern", "offen": "unklar", "saia": "extern"}
    # Die Anzeige rechnet damit (modelgroups.ts allowed): extern ohne Liste = aus. Das muss zum Server passen
    for key, klasse in view["model_klassen"].items():
        assert m.may_use_model(uid, key) is (klasse == "lokal")
    # Angabe des Anbieters und Gruppen bleiben
    assert [bool(x.get("external")) for x in view["models"]["known"]] == [False, False, False, True]
    m.sync_groups(save=False)
    assert json.dumps(m.config.data["model_groups"]["assign"], sort_keys=True) == gruppen
    view = await _ok(admin, "admin/save", config={"model_access": {"fern": [uid]}})
    assert view["model_klassen"]["fern"] == "extern" and m.may_use_model(uid, "fern")


@pytest.mark.parametrize("art", ["code", "task"])
async def test_ablehnung_ohne_rolle_steht_im_protokoll(hass, llmitmir, hass_admin_user, art):
    from custom_components.llmitmir.agent import Run

    m, uid = llmitmir["manager"], hass_admin_user.id
    m.config.data["governance"] = {"gruppenpolicy": {"aktiv": True}}
    st = await m.user_store(uid)
    task = {"id": "t1", "name": "Bericht", "prompt": "GEHEIMER AUFTRAG"} if art == "task" else None
    chat = await m.create_chat(uid, "task_run" if task else "code", None)
    chat["messages"].append({"id": "m1", "role": "user", "content": "GEHEIMER AUFTRAG"})

    async def lauf():
        m.audit._buffer.clear()
        run = Run(id="r1", user_id=uid, chat_id=chat["id"], kind=chat["kind"])
        m.runs[run.id] = run
        await m._run(hass_admin_user, chat, run, task)
        return [e for e in m.audit._buffer if (e.get("target") or {}).get("object") == "lauf_start: rechte"]

    eintraege = await lauf()
    assert [(e["kind"], e["outcome"], e["decision"], e["run"]) for e in eintraege] == [("data_rule", "denied", "rule", "r1")]
    assert "GEHEIMER" not in json.dumps(eintraege)
    assert "Erweitert" in (await st.async_get_chat(chat["id"]))["messages"][-1]["error"]
    m.config.data["governance"]["rechte"] = {"personen": {uid: ["erweitert"]}}
    assert await lauf() == []

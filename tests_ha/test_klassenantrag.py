"""Datenklasse lockern auf Antrag in einem echten Home Assistant: Projekt und Zugang, Liste, Entscheidung, Umwege."""
from __future__ import annotations

import json

DOMAIN = "llmitmir"


async def _ws(client, typ: str, **kw) -> dict:
    await client.send_json_auto_id({"type": f"{DOMAIN}/{typ}", **kw})
    return await client.receive_json()


async def _ok(client, typ: str, **kw):
    msg = await _ws(client, typ, **kw)
    assert msg["success"], msg
    return msg["result"]


def _chatmodell(m) -> None:
    """Ohne freigegebenes Chatmodell lässt sich die Gruppen-Policy nicht einschalten (ADR-0030)."""
    m.config.data["models"] = {"known": [{"id": "haus", "name": "Haus"}]}
    m.config.data["governance"] = {"modellzulassung": {"modelle": {
        "haus": {"klasse": "lokal", "zugelassen": True, "herkunft": "H", "hosting": "O"}}}}


async def test_antrag_vom_projekt_bis_zur_genehmigung(hass, llmitmir, hass_ws_client, hass_admin_user, hass_read_only_user,
                                                      hass_read_only_access_token):
    m = llmitmir["manager"]
    _chatmodell(m)
    m.config.data["allowed_users"] = [hass_admin_user.id, hass_read_only_user.id]
    admin, person = await hass_ws_client(hass), await hass_ws_client(hass, hass_read_only_access_token)

    # Ohne Policy: wie bisher frei wählbar
    frei = await _ok(person, "project/save", project={"name": "Frei", "datenklasse": "oeffentlich"})
    assert frei["datenklasse"] == "oeffentlich"
    await _ok(admin, "governance/gruppenpolicy/schalten", aktiv=True, confirmed=True)

    # Neu direkt öffentlich und lockern: abgelehnt, die Klasse bleibt
    neu = await _ws(person, "project/save", project={"name": "Neu", "datenklasse": "oeffentlich"})
    assert neu["error"]["code"] == "conflict" and "nur ein Admin" in neu["error"]["message"]
    p = await _ok(person, "project/save", project={"name": "Webseite"})
    assert p["datenklasse"] == "intern"
    assert not (await _ws(person, "project/save", project={"id": p["id"], "datenklasse": "oeffentlich"}))["success"]

    antrag = {"art": "projekt", "objekt": p["id"], "klasse": "oeffentlich", "grund": "Nur Texte der Webseite"}
    a = await _ok(person, "governance/klasse/beantragen", **antrag)
    assert a["stand"] == "offen"
    for typ, kw in (("antraege", {}), ("entscheiden", {"person": "x", "art": "projekt", "objekt": "x", "antrag": "x", "genehmigt": True})):
        assert (await _ws(person, f"governance/klasse/{typ}", **kw))["error"]["code"] == "unauthorized"
    liste = await _ok(admin, "governance/klasse/antraege")
    assert [(x["name"], x["person"], x["nach"], x["grund"]) for x in liste] == [
        ("Webseite", hass_read_only_user.id, "oeffentlich", "Nur Texte der Webseite")]

    rest = await _ok(admin, "governance/klasse/entscheiden", person=hass_read_only_user.id, art="projekt", objekt=p["id"], antrag=a["id"], genehmigt=True)
    assert rest == []
    st = await m.user_store(hass_read_only_user.id)
    assert st.meta["projects"][p["id"]]["datenklasse"] == "oeffentlich"
    # eine noch offene Seite überschreibt die Genehmigung nicht
    alt = await _ws(person, "project/save", project={**p, "name": "Alt"}, base=p["rev"])
    assert alt["error"]["code"] == "conflict"

    eintraege = [e for e in m.audit._buffer if str(e.get("tool")).startswith("klasse_")]
    assert [(e["tool"], e["kind"], e["outcome"]) for e in eintraege] == [
        ("klasse_geaendert", "data_rule", "denied"), ("klasse_geaendert", "data_rule", "denied"),
        ("klasse_beantragt", "data_rule", "ok"), ("klasse_genehmigt", "admin_action", "ok")]
    assert "Nur Texte" not in json.dumps(eintraege)


async def test_zugang_und_chat_umwege(hass, llmitmir, hass_ws_client, hass_admin_user, hass_read_only_user, hass_read_only_access_token):
    m = llmitmir["manager"]
    _chatmodell(m)
    m.config.data["allowed_users"] = [hass_admin_user.id, hass_read_only_user.id]
    admin, person = await hass_ws_client(hass), await hass_ws_client(hass, hass_read_only_access_token)
    await _ok(admin, "governance/gruppenpolicy/schalten", aktiv=True, confirmed=True)
    roh = {"name": "Ablage", "type": "other", "scope": "dedicated", "fields": {"url": "https://a.example.org"}}
    assert (await _ws(person, "credential/save", credential={**roh, "datenklasse": "oeffentlich"}))["error"]["code"] == "conflict"
    c = await _ok(person, "credential/save", credential=roh)
    a = await _ok(person, "governance/klasse/beantragen", art="zugang", objekt=c["id"], klasse="oeffentlich", grund="Öffentliche Daten")
    await _ok(admin, "governance/klasse/entscheiden", person=hass_read_only_user.id, art="zugang", objekt=c["id"], antrag=a["id"], genehmigt=True)
    assert (await _ok(person, "credential/duplicate", credential_id=c["id"]))["datenklasse"] == "intern"
    um = await _ok(person, "credential/save", credential={"id": c["id"], "fields": {"url": "https://b.example.org"}})
    assert um["datenklasse_wirksam"] == "intern"

    # Chat aus dem Projekt nehmen, Projekt löschen: Die Klasse bleibt am Chat
    st = await m.user_store(hass_read_only_user.id)
    for weg in ("verschieben", "loeschen"):
        p = await _ok(person, "project/save", project={"name": weg, "datenklasse": "vertraulich"})
        chat = await m.create_chat(hass_read_only_user.id, "chat", p["id"])
        chat["messages"].append({"id": "m1", "role": "user", "content": "x"})
        await st.async_save_chat(chat)
        if weg == "verschieben":
            await _ok(person, "chat/update", chat_id=chat["id"], project_id=None)
        else:
            await _ok(person, "project/delete", project_id=p["id"])
        chat = await st.async_get_chat(chat["id"])
        assert chat["project_id"] is None and chat["klassenmarke"]["klasse"] == "vertraulich"

"""Neue Modelle erst nach Freigabe (KI-Strategie E3) in einem echten Home Assistant: Einschalten mit Liste, Sperre im
Lauf, Meldung, Freigabe ohne Neuladen, Update bei schon eingeschalteter Policy."""
from __future__ import annotations

import time

import pytest

DOMAIN = "llmitmir"


async def _ws(client, typ: str, **kw) -> dict:
    await client.send_json_auto_id({"type": f"{DOMAIN}/{typ}", **kw})
    return await client.receive_json()


async def _ok(client, typ: str, **kw):
    msg = await _ws(client, typ, **kw)
    assert msg["success"], msg
    return msg["result"]


def _x(mid, **kw):
    return {"id": mid, "name": mid, "status": "ready", "input": ["text"], "output": ["text"], **kw}


def _e(modell, klasse="lokal", frei=True):
    return {"modell": modell, "klasse": klasse, "zugelassen": frei, "herkunft": "H", "hosting": "O"}


@pytest.fixture
def welt(llmitmir, hass_admin_user):
    m = llmitmir["manager"]
    known = [_x("haus"), _x("zwei"), _x("fern", external=True)]
    m.config.data["models"] = {"known": known, "enabled": [x["id"] for x in known]}
    m.config.data["allowed_users"] = [hass_admin_user.id]
    m.config.data["shared_key"] = "k"
    m.config.data["views"] = {"default": "expert", "users": {}}       # einfache Ansicht: niemand wählt Modelle selbst
    m._models_at = time.time()
    return m


def _liste(m, monkeypatch, *ids):
    async def list_models(self, key):
        return [_x(i, external=i == "fern") for i in ids]

    monkeypatch.setattr(type(m.provider), "list_models", list_models)


async def _an(admin, *modelle):
    return await _ok(admin, "governance/gruppenpolicy/schalten", aktiv=True, confirmed=True, modelle=list(modelle))


async def _lauf(m, user, chat, task=None):
    from custom_components.llmitmir.agent import Run

    chat["messages"].append({"id": "m1", "role": "user", "content": "Hallo"})
    run = Run(id="r1", user_id=user.id, chat_id=chat["id"], kind=chat["kind"])
    m.runs[run.id] = run
    m.audit._buffer.clear()
    await m._run(user, chat, run, task)
    st = await m.user_store(user.id)
    fehler = (await st.async_get_chat(chat["id"]))["messages"][-1].get("error") or ""
    return fehler, [(e["model"], e["outcome"]) for e in m.audit._buffer
                    if (e.get("target") or {}).get("object") == "vor_modell: modellzulassung"]


async def test_einschalten_mit_gemeinsamer_liste(hass, welt, hass_ws_client):
    m = welt
    admin = await hass_ws_client(hass)

    async def frage(*modelle):
        e = (await _ws(admin, "governance/gruppenpolicy/schalten", aktiv=True, modelle=list(modelle)))["error"]
        assert e["code"] == "confirm"
        return e["message"]

    text = await frage()
    assert "Kein Modell ist freigegeben" in text and "Nicht freigegeben sind 3 von 3 Modellen" in text
    text = await frage(_e("fern", "extern"))
    assert "Nicht freigegeben sind 2 von 3" in text and "kein freigegebenes lokales Modell" in text
    text = await frage(_e("haus"), _e("fern", "extern", False))
    assert "Nicht freigegeben sind 2 von 3" in text and "Achtung" not in text
    # abgebrochen: nichts ist gespeichert, nichts hat sich geändert
    assert not (await _ok(admin, "governance/modellzulassung/get"))["modelle"][0]["eingetragen"]
    assert "modellzulassung" not in (m.config.data.get("governance") or {})

    assert (await _an(admin, _e("haus"), _e("fern", "extern", False)))["aktiv"] is True
    v = await _ok(admin, "governance/modellzulassung/get")
    assert v["policy"] and not v["aktiv"]                              # der eigene Schalter bleibt, wie er war
    assert {z["key"]: z["zugelassen"] for z in v["modelle"]} == {"haus": True, "zwei": False, "fern": False}
    assert (await _ws(admin, "governance/modellzulassung/schalten", aktiv=False))["error"]["code"] == "invalid"
    assert m.meldestelle.offene() == []                                # der Admin hat die Liste gerade gesehen
    # ausschalten: wieder alles wählbar
    await _ok(admin, "governance/gruppenpolicy/schalten", aktiv=False, confirmed=True)
    assert all(z["zugelassen"] for z in (await _ok(admin, "governance/modellzulassung/get"))["modelle"])


async def test_fehlerhafte_liste_schaltet_nicht_ein(hass, welt, hass_ws_client):
    admin = await hass_ws_client(hass)
    msg = await _ws(admin, "governance/gruppenpolicy/schalten", aktiv=True, confirmed=True,
                    modelle=[_e("haus"), {**_e("zwei"), "hosting": ""}])
    assert not msg["success"] and msg["error"]["message"].startswith("zwei: ")
    assert (await _ok(admin, "governance/gruppenpolicy/get"))["aktiv"] is False


async def test_neues_modell_gesperrt_gemeldet_und_nach_freigabe_sofort_nutzbar(hass, welt, hass_ws_client, hass_admin_user,
                                                                             monkeypatch):
    m, uid = welt, hass_admin_user.id
    admin = await hass_ws_client(hass)
    await _an(admin, _e("haus"), _e("zwei"), _e("fern", "extern", False))
    _liste(m, monkeypatch, "haus", "zwei", "fern", "neu")
    assert await m.refresh_models(max_age=0)
    assert "neu" in m.config.data["models"]["enabled"] and not m.may_use_model(uid, "neu")
    v = await _ok(admin, "meldestelle/get")
    assert [(x["art"], x["angaben"], x["ziel"]) for x in v["meldungen"]] == [("neues_modell", ["neu"], "zulassung")]
    await m.refresh_models(max_age=0)                                  # noch einmal abgefragt: keine zweite Meldung
    assert m.meldestelle.offene()[0]["anzahl"] == 1

    with pytest.raises(ValueError, match="nicht zugelassen"):
        await m.create_chat(uid, "chat", model="neu")
    gesehen: list[dict] = []
    m.subscribers.setdefault(uid, set()).add(gesehen.append)
    try:
        await _ok(admin, "governance/modellzulassung/modell", modell="neu", klasse="lokal", zugelassen=True, herkunft="H", hosting="O")
    finally:
        m.subscribers[uid].discard(gesehen.append)
    neu = [e for e in gesehen if e["type"] == "models"][-1]
    assert "neu" in {x["id"] for x in neu["models"]}                   # offene Fenster bekommen es ohne Neuladen
    assert (await m.create_chat(uid, "chat", model="neu"))["model"] == "neu"
    assert m.meldestelle.offene()[0]["behoben"]


async def test_neues_modell_eines_externen_anbieters(hass, welt, hass_ws_client, hass_admin_user, monkeypatch):
    m = welt
    admin = await hass_ws_client(hass)
    await _an(admin, _e("haus"))
    antwort: list[dict] = [{"id": "claude-a", "name": "Claude A"}]

    class Client:
        async def list_models(self, cand):
            return list(antwort)

    monkeypatch.setattr(m, "ext_client", lambda pid: Client())
    provs = m.providers()
    for p in provs:
        p["enabled"] = p.get("enabled") or p["id"] == "anthropic"
    m.config.data["providers"] = provs
    m.config.data["model_access"] = {"anthropic:claude-a": [hass_admin_user.id]}
    for liste in (antwort[:], [], antwort[:]):                         # da, Störung, wieder da
        antwort[:] = liste
        await m.refresh_ext_models("anthropic")
    offen = m.meldestelle.offene()
    assert [(x["art"], x["schluessel"], x["anzahl"]) for x in offen] == [("neues_modell", "anthropic", 1)]
    assert not m.may_use_model(hass_admin_user.id, "anthropic:claude-a")


async def test_lauf_lehnt_ab_statt_still_zu_wechseln(hass, welt, hass_ws_client, hass_admin_user):
    m, uid = welt, hass_admin_user.id
    admin = await hass_ws_client(hass)
    await _an(admin, _e("haus"))
    m.config.data["governance"]["rechte"] = {"personen": {uid: ["erweitert"]}}
    st = await m.user_store(uid)
    for kind in ("chat", "code"):
        chat = await m.create_chat(uid, kind, model="haus")
        chat["model"], chat["model_auto"] = "zwei", False              # vor der Sperre gewählt
        fehler, eintraege = await _lauf(m, hass_admin_user, chat)
        assert "nicht zugelassen" in fehler and eintraege == [("zwei", "denied")] and chat["model"] == "zwei"
    for origin in (None, "dashboard"):                                 # geplante Aufgabe und Kachel
        task = {"id": "t1", "name": "Bericht", "prompt": "x", "origin": origin, "model": "zwei"}
        chat = await m.create_chat(uid, "task_run", model="zwei", task_id="t1")
        assert chat["model"] == "zwei"
        fehler, eintraege = await _lauf(m, hass_admin_user, chat, task)
        assert "nicht zugelassen" in fehler and eintraege == [("zwei", "denied")] and chat["model"] == "zwei"
    # Modell des Projekts: Eine Aufgabe weicht nicht still aus
    st.meta["projects"]["p"] = {"id": "p", "name": "P", "model_agent": "zwei"}
    assert (await m.create_chat(uid, "task_run", "p"))["model"] == "zwei"


async def test_automatik_waehlt_nur_unter_freigegebenen(hass, welt, hass_ws_client, hass_admin_user):
    m, uid = welt, hass_admin_user.id
    admin = await hass_ws_client(hass)
    await _an(admin, _e("zwei"))
    chat = await m.create_chat(uid, "chat")
    assert chat["model"] == "zwei" and chat["model_auto"]
    # nichts freigegeben: Ablehnung mit Grund statt eines Modells aus der Voreinstellung
    m.config.data["governance"]["modellzulassung"]["modelle"]["zwei"]["zugelassen"] = False
    fehler, eintraege = await _lauf(m, hass_admin_user, chat)
    assert "kein Modell freigegeben" in fehler and len(eintraege) == 1


async def test_aufgabe_mit_gesperrtem_modell(hass, welt, hass_ws_client):
    admin = await hass_ws_client(hass)
    auftrag = {"name": "A", "prompt": "x", "schedule": {"type": "daily", "time": "08:00"}, "enabled": False}
    t = await _ok(admin, "task/save", task={**auftrag, "model": "zwei"})
    await _an(admin, _e("haus"))
    neu = await _ws(admin, "task/save", task={**auftrag, "model": "fern"})
    assert not neu["success"] and "nicht zugelassen" in neu["error"]["message"]
    # die vorhandene Aufgabe bleibt bearbeitbar, ihr Modell bleibt eingestellt
    t = await _ok(admin, "task/save", task={**auftrag, "id": t["id"], "name": "B", "model": "zwei"})
    assert t["name"] == "B" and t["model"] == "zwei"


async def test_entfernte_einstufung_gibt_nichts_frei(hass, welt, hass_ws_client, hass_admin_user):
    m, uid = welt, hass_admin_user.id
    admin = await hass_ws_client(hass)
    await _an(admin, _e("haus"), _e("zwei", "extern"))
    v = await _ok(admin, "admin/save", config={"model_access": {"zwei": [uid]}})
    assert m.may_use_model(uid, "zwei")
    await _ok(admin, "governance/modellzulassung/entfernen", modell="zwei")
    assert not m.may_use_model(uid, "zwei") and "zwei" not in m.config.data["model_access"]
    await _ok(admin, "governance/modellzulassung/sammeln", modelle=[_e("zwei", "extern")])
    assert not m.may_use_model(uid, "zwei")                            # erst nach neuer Freigabe je Person
    # ein offenes Admin-Fenster mit der alten Liste bekommt einen Konflikt
    alt = await _ws(admin, "admin/save", config={"model_access": {"zwei": [uid]}},
                    base={"model_access": v["revisions"]["model_access"]})
    assert alt["error"]["code"] == "conflict"


async def test_nur_admins(hass, welt, hass_ws_client, hass_read_only_access_token, hass_read_only_user):
    welt.config.data["allowed_users"].append(hass_read_only_user.id)
    person = await hass_ws_client(hass, hass_read_only_access_token)
    assert (await _ws(person, "governance/modellzulassung/sammeln", modelle=[_e("haus")]))["error"]["code"] == "unauthorized"


async def test_update_bei_eingeschalteter_policy(hass, welt, hass_admin_user):
    """Policy schon an, Sperre neu: Nach dem Neuladen läuft alles weiter, und die Admins erfahren, was zu tun ist."""
    m, uid = welt, hass_admin_user.id
    m.config.data["governance"] = {"gruppenpolicy": {"aktiv": True}}
    await m.config.async_save()
    await m.async_setup()
    assert m.may_use_model(uid, "haus") and not m.is_external("haus")
    assert [(x["art"], x["angaben"]) for x in m.meldestelle.offene()] == [("modelle_einstufen", ["haus", "zwei", "fern"])]
    await m.async_setup()
    assert m.meldestelle.offene()[0]["anzahl"] == 1

"""Neue Modelle erst nach Freigabe (KI-Strategie E3) in einem echten Home Assistant: Einschalten mit Liste, Sperre im
Lauf, Meldung, Freigabe ohne Neuladen, Update bei schon eingeschalteter Policy."""
from __future__ import annotations

import asyncio
import time

import aiohttp
import pytest

DOMAIN = "llmitmir"
SPRACHE = "whisper-large-v3"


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
    m.config.data["provider"] = {**(m.config.data.get("provider") or {}), "transcription_model": SPRACHE}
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

    # ohne freigegebenes Chatmodell geht es nicht, auch nicht bestätigt; die Spracherkennung zählt nicht mit
    for kw in ({}, {"confirmed": True}, {"confirmed": True, "modelle": [_e(SPRACHE)]}):
        e = (await _ws(admin, "governance/gruppenpolicy/schalten", aktiv=True, **kw))["error"]
        assert e["code"] == "invalid" and "mindestens ein Chatmodell" in e["message"]
    assert (await _ok(admin, "governance/gruppenpolicy/get"))["aktiv"] is False
    assert "Spracherkennung ist nicht freigegeben" in await frage(_e("haus"))
    assert "Spracherkennung läuft extern" in await frage(_e("haus"), _e(SPRACHE, "extern"))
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
    assert {z["key"]: z["zugelassen"] for z in v["modelle"]} == {
        "haus": True, "zwei": False, "fern": False, SPRACHE: False}
    # das letzte freigegebene Chatmodell bleibt freigegeben
    for typ, kw in (("modell", {"modell": "haus", "zugelassen": False}), ("sammeln", {"modelle": [_e("haus", frei=False)]}),
                    ("entfernen", {"modell": "haus"})):
        assert "letzte freigegebene Chatmodell" in (await _ws(admin, f"governance/modellzulassung/{typ}", **kw))["error"]["message"]
    unklar = await _ws(admin, "governance/modellzulassung/modell", modell="zwei", klasse="unklar", zugelassen=True, herkunft="H", hosting="O")
    assert "„lokal“ oder „extern“" in unklar["error"]["message"]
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
    await _an(admin, _e("haus"), _e("zwei"), _e("fern", "extern", False), _e(SPRACHE))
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
    assert [(x["art"], x["angaben"]) for x in m.meldestelle.offene()] == [("modelle_einstufen", ["haus", "zwei", "fern", SPRACHE])]
    await m.async_setup()
    assert m.meldestelle.offene()[0]["anzahl"] == 1


# ----------------------------------------------------------------- Spracherkennung (E3.4)

@pytest.fixture
def gesendet(welt, monkeypatch):
    """Was an den Anbieter der Spracherkennung ginge – hier geht nichts hinaus."""
    out: list[tuple] = []

    async def transcribe(self, key, audio, filename, model, language, **kw):
        out.append((model, audio))
        return "Hallo"

    monkeypatch.setattr(type(welt.provider), "transcribe", transcribe)
    return out


async def test_diktat_nach_freigabe_und_datenklasse(hass, welt, gesendet, hass_ws_client, hass_client, hass_admin_user):
    m, uid = welt, hass_admin_user.id
    admin, http = await hass_ws_client(hass), await hass_client()
    st = await m.user_store(uid)
    st.meta["projects"] |= {"offen": {"id": "offen", "name": "Offen", "datenklasse": "oeffentlich"},
                            "intern": {"id": "intern", "name": "Intern", "datenklasse": "intern"}}
    frei, geheim = await m.create_chat(uid, "chat", model="haus"), await m.create_chat(uid, "chat", "intern", model="haus")

    async def diktat(**q) -> tuple[int, str]:
        r = await http.post("/api/llmitmir/transcribe", params={"kind": "final", **q}, data=b"x" * 100)
        j = await r.json()
        # die Frage vor der Aufnahme bekommt dieselbe Antwort
        vorher = await _ok(admin, "transcribe/check", **{k: (v == "1" if k in ("neu", "gespraech") else v) for k, v in q.items() if k != "kind"})
        assert vorher["grund"] == (j["message"] if r.status == 403 else "")
        return r.status, j.get("message") or j["text"]

    assert (await diktat())[0] == 200 and (await diktat(chat="fremd"))[0] == 200     # ohne Policy unverändert
    await _an(admin, _e("haus"), _e(SPRACHE, frei=False))
    gesendet.clear()
    for q in ({"chat": frei["id"]}, {"neu": "1"}, {"chat": frei["id"], "kind": "interim"}):
        status, text = await diktat(**q)
        assert status == 403 and "nicht freigegeben" in text
    assert gesendet == [] and (await _ok(admin, "bootstrap"))["stt"]["gesperrt"]

    await _ok(admin, "governance/modellzulassung/sammeln", modelle=[_e(SPRACHE, "extern")])
    assert (await _ok(admin, "bootstrap"))["stt"] == {"gesperrt": "", "extern": True}
    for q in ({"chat": geheim["id"]}, {"neu": "1", "gespraech": "1"}, {"neu": "1", "projekt": "intern"}, {}, {"chat": "fremd"}, {"neu": "1", "projekt": "fremd"}):
        status, text = await diktat(**q)
        assert status == 403 and "läuft extern" in text
    assert gesendet == []
    for q in ({"chat": frei["id"]}, {"neu": "1"}, {"neu": "1", "projekt": "offen"}):
        assert await diktat(**q) == (200, "Hallo")
    assert len(gesendet) == 3
    await _ok(admin, "governance/modellzulassung/sammeln", modelle=[_e(SPRACHE)])
    assert await diktat(chat=geheim["id"]) == (200, "Hallo")


async def test_chat_einer_anderen_person_zaehlt_nicht(hass, welt, gesendet, hass_ws_client, hass_client, hass_read_only_user):
    m = welt
    m.config.data["allowed_users"].append(hass_read_only_user.id)
    fremd = await m.create_chat(hass_read_only_user.id, "chat", model="haus")
    await _an(await hass_ws_client(hass), _e("haus"), _e(SPRACHE, "extern"))
    r = await (await hass_client()).post("/api/llmitmir/transcribe", params={"chat": fremd["id"]}, data=b"x" * 100)
    assert r.status == 403 and gesendet == []


async def test_tonaufnahme_als_anhang(hass, welt, gesendet, hass_ws_client, hass_admin_user):
    from types import SimpleNamespace

    from custom_components.llmitmir.tools.files import transcribe_audio

    m, uid = welt, hass_admin_user.id
    st = await m.user_store(uid)
    st.meta["projects"]["intern"] = {"id": "intern", "name": "Intern", "datenklasse": "intern"}
    frei, geheim = await m.create_chat(uid, "chat", model="haus"), await m.create_chat(uid, "chat", "intern", model="haus")

    async def lesen(chat) -> str:
        return await transcribe_audio(SimpleNamespace(manager=m, user_id=uid, store=st, chat=chat, hass=hass), "notiz.mp3", b"x")

    assert "Hallo" in await lesen(geheim)                              # ohne Policy unverändert
    admin = await hass_ws_client(hass)
    await _an(admin, _e("haus"), _e(SPRACHE, frei=False))
    gesendet.clear()
    assert "nicht freigegeben" in await lesen(frei) and gesendet == []
    await _ok(admin, "governance/modellzulassung/sammeln", modelle=[_e(SPRACHE, "extern")])
    assert "läuft extern" in await lesen(geheim) and gesendet == []
    assert "Hallo" in await lesen(frei) and len(gesendet) == 1


async def test_hochgeladene_tondatei_fragt_vor_externer_spracherkennung(hass, welt, gesendet, hass_ws_client, hass_client, hass_admin_user):
    """Hochladen, ``file_read`` und Antwort auf den echten Wegen; das Chatmodell ist lokal."""
    from custom_components.llmitmir.agent import Run, ToolContext
    from custom_components.llmitmir.tools.files import file_read

    m, user = welt, hass_admin_user
    admin, http = await hass_ws_client(hass), await hass_client()
    await _an(admin, _e("haus"), _e(SPRACHE, "extern"))
    st = await m.user_store(user.id)
    karten: list[dict] = []

    async def lesen(antwort: str) -> tuple[str, dict]:
        chat = await m.create_chat(user.id, "chat", model="haus")
        form = aiohttp.FormData()
        form.add_field("scope", "chat")
        form.add_field("owner", chat["id"])
        form.add_field("file", b"x" * 50, filename="notiz.mp3", content_type="audio/mpeg")
        assert (await http.post("/api/llmitmir/upload", data=form)).status == 200
        run = Run(id="r-" + antwort, user_id=user.id, chat_id=chat["id"], kind="chat")
        m.runs[run.id] = run
        ctx = ToolContext(m, user, st, chat, run, None)
        aufgabe = hass.async_create_task(file_read(ctx, {"name": "notiz.mp3"}))
        for _ in range(200):
            if m.permissions or aufgabe.done():
                break
            await asyncio.sleep(0.01)
        pid, (_u, _f, info) = next(iter(m.permissions.items()))
        karten.append(info)
        await _ok(admin, "permission/answer", permission_id=pid, decision=antwort)
        text = await aufgabe
        m.runs.pop(run.id)
        return text, st.chat_summary(chat)

    text, chat = await lesen("datei_ja")
    assert "nicht übertragen" in text and gesendet == [] and chat["klassenmarke"]["klasse"] == "intern"
    text, chat = await lesen("datei_nein")
    assert "Hallo" in text and len(gesendet) == 1 and "klassenmarke" not in chat
    assert [(k["dateien"], k["ton"]) for k in karten] == [(["notiz.mp3"], True)] * 2


async def test_anderes_sprachmodell_ist_gesperrt_und_wird_gemeldet(hass, welt, hass_ws_client):
    m = welt
    admin = await hass_ws_client(hass)
    await _an(admin, *(_e(x) for x in ("haus", "zwei", SPRACHE)), _e("fern", "extern", False))
    provider = {**m.config.data["provider"], "base_url": "https://llm.example.org/v1", "transcription_model": "whisper-neu"}
    await _ok(admin, "admin/save", config={"provider": provider}, confirmed=True)
    assert [(x["art"], x["angaben"]) for x in m.meldestelle.offene()] == [("neues_modell", ["whisper-neu"])]
    assert "whisper-neu" in (await _ok(admin, "bootstrap"))["stt"]["gesperrt"]
    await _ok(admin, "governance/modellzulassung/sammeln", modelle=[_e("whisper-neu")])
    assert (await _ok(admin, "bootstrap"))["stt"]["gesperrt"] == "" and m.meldestelle.offene()[0]["behoben"]


async def test_update_mit_freigegebener_erster_stufe(hass, welt, hass_ws_client, hass_admin_user):
    """Die Sperre für Chatmodelle gab es schon, neu sind Spracherkennung und die Regel zu „unklar“."""
    m, uid = welt, hass_admin_user.id
    frei = {"klasse": "lokal", "zugelassen": True, "herkunft": "H", "hosting": "O"}
    m.config.data["governance"] = {"gruppenpolicy": {"aktiv": True}, "modellzulassung": {
        "modelle": {"haus": frei, "zwei": {**frei, "klasse": "unklar"}}, "gemeldet": ["haus", "zwei", "fern"], "uebergang": []}}
    m.config.data["model_access"] = {"zwei": [uid]}
    await m.config.async_save()
    await m.async_setup()
    assert [(x["art"], x["angaben"]) for x in m.meldestelle.offene()] == [("modelle_einstufen", ["zwei", SPRACHE])]
    assert m.may_use_model(uid, "zwei") and not m.may_use_model(uid, "fern")
    admin = await hass_ws_client(hass)
    assert (await _ok(admin, "bootstrap"))["stt"] == {"gesperrt": "", "extern": False}
    v = {z["key"]: z for z in (await _ok(admin, "governance/modellzulassung/get"))["modelle"]}
    assert v["zwei"]["uebergang"] and v[SPRACHE]["uebergang"] and not v["zwei"]["freigegeben"]


# ----------------------------------------------------------------- Vorlesen (E5, ADR-0031)

async def test_vorlesen_nur_ausserhalb_interner_chats(hass, welt, hass_ws_client, hass_client, hass_admin_user, hass_read_only_user, monkeypatch):
    from custom_components.llmitmir import speech as SP

    m, uid = welt, hass_admin_user.id
    m.config.data["allowed_users"].append(hass_read_only_user.id)
    admin, http = await hass_ws_client(hass), await hass_client()
    raus: list[str] = []

    async def _speak(text, vid):                                       # hier geht nichts an den Dienst
        raus.append(text)
        return b"mp3"

    monkeypatch.setattr(SP, "_speak", _speak)
    SP.clear_cache()
    st = await m.user_store(uid)
    st.meta["projects"] |= {"offen": {"id": "offen", "name": "Offen", "datenklasse": "oeffentlich"},
                            "intern": {"id": "intern", "name": "Intern", "datenklasse": "intern"}}
    frei, geheim = await m.create_chat(uid, "chat", model="haus"), await m.create_chat(uid, "chat", "intern", model="haus")
    offen = await m.create_chat(uid, "chat", "offen", model="haus")
    fremd = await m.create_chat(hass_read_only_user.id, "chat", model="haus")

    async def vor(text: str, **kw) -> int:
        r = await http.post("/api/llmitmir/speak", json={"text": text, "lang": "de", **kw})
        if r.status == 403:
            assert (await r.json())["gesperrt"] is True
        return r.status

    gesperrt = ({"chat": geheim["id"]}, {}, {"chat": "gibtsnicht"}, {"chat": fremd["id"]}, {"neu": True, "projekt": "intern"},
                {"neu": True, "gespraech": True}, {"neu": "1"}, {"chat": geheim["id"], "probe": "ja"})
    for i, q in enumerate(gesperrt):                                   # ohne Policy unverändert
        assert await vor(f"vorher {i}", **q) == 200
    assert len(raus) == len(gesperrt)
    await _an(admin, _e("haus"), _e(SPRACHE))
    raus.clear()
    for i, q in enumerate(gesperrt):
        assert await vor(f"nachher {i}", **q) == 403, q
        assert await vor(f"vorher {i}", **q) == 403, q                 # auch nicht aus dem Zwischenspeicher
    assert raus == []
    for i, q in enumerate(({"chat": frei["id"]}, {"chat": offen["id"]}, {"neu": True}, {"neu": True, "projekt": "offen"})):
        assert await vor(f"offen {i}", **q) == 200
    assert len(raus) == 4
    # Stimmprobe: Gesprochen wird nur der feste Text des Servers
    raus.clear()
    assert await vor("Geheim aus dem Chat", chat=geheim["id"], probe=True) == 200
    assert raus == [SP.PROBE]

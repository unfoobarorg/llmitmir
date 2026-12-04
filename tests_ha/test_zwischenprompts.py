"""Zwischenprompts und Unterchats im Hintergrund (Expertenansicht) gegen ein echtes Home Assistant.

- Eine Nachricht, die während eines Laufs kommt, sieht das Modell an der nächsten Schrittgrenze und ordnet sie ein.
- Ordnet es nicht ein, gilt „danach“ – am Ende der Aufgabe kommt sie dran.
- Ein Hauptchat ist nach dem Start einer Teilaufgabe sofort frei; ihr Ergebnis startet ihn von selbst.
- Zwei Ebenen: Die Teilaufgabe startet selbst eine, deren Ergebnis geht nur an sie, ihr Ergebnis an den Hauptchat.
- „Stopp“ hält nur den eigenen Lauf an, „Alle anhalten“ den ganzen Baum.
- Die einfache Ansicht bleibt, wie sie war.
"""
from __future__ import annotations

import asyncio
import json
import time

DOMAIN = "llmitmir"
MODEL = "glm-5.3"


def _setup(m, view: str = "expert") -> None:
    from custom_components.llmitmir import models as MS

    fresh = [{"id": MODEL, "name": "GLM 5.3", "status": "ready", "demand": 0, "input": ["text"], "output": ["text"]}]
    known, _ = MS.merge_known([], fresh, time.time())
    m.config.data["models"] = {"known": known, "enabled": [MODEL]}
    m.config.data["shared_key"] = "sk-test"
    m.config.data["views"] = {"default": view}
    m._models_at = time.time()


def _calls(*calls: tuple[str, dict]) -> dict:
    return {"choices": [{"delta": {"tool_calls": [
        {"index": i, "id": f"t{i}_{name}", "function": {"name": name, "arguments": json.dumps(args)}}
        for i, (name, args) in enumerate(calls)]}, "finish_reason": "tool_calls"}]}


def _text(t: str) -> dict:
    return {"choices": [{"delta": {"content": t}, "finish_reason": "stop"}]}


def _all_text(body: dict) -> str:
    return "\n".join(str(x.get("content") or "") for x in body["messages"])


def _tool_names(body: dict) -> set[str]:
    return {t["function"]["name"] for t in body.get("tools") or []}


def _is_sub(body: dict) -> bool:
    return "## Teilaufgabe\nDieser Chat ist eine Teilaufgabe" in str(body["messages"][0].get("content") or "")


def _no_titles(fake):
    """Titel aus dem Inhalt (chattitle) fragen nach dem Lauf im Hintergrund ein Modell – das beantwortet hier ein
    fester Titel, damit die Tests nur die Aufrufe des Laufs zählen."""
    async def stream(key, body, **kw):
        first = body["messages"][0]
        if first.get("role") == "system" and "Chats für eine Seitenleiste" in str(first.get("content") or ""):
            yield _text("Testtitel")
            return
        async for chunk in fake(key, body, **kw):
            yield chunk
    return stream


async def _until(cond, timeout: float = 10.0) -> None:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if await cond():
            return
        await asyncio.sleep(0.02)
    raise AssertionError("Bedingung nicht erreicht")


async def test_zwischenprompt_comes_in_between_two_steps_and_shows_the_decision(hass, llmitmir, hass_admin_user):
    m = llmitmir["manager"]
    _setup(m)
    user, uid = hass_admin_user, hass_admin_user.id
    chat = await m.create_chat(uid, "chat", model=MODEL)
    st = await m.user_store(uid)
    bodies: list[dict] = []

    async def fake(key, body, **kw):
        bodies.append(body)
        if len(bodies) == 1:
            await m.send(user, chat["id"], "Bitte Berlin statt Hamburg")  # die Person schreibt weiter
            yield _calls(("llmitmir_info", {}))
        elif len(bodies) == 2:
            saved = await st.async_get_chat(chat["id"])
            qid = next(x["id"] for x in saved["messages"] if x.get("content") == "Bitte Berlin statt Hamburg")
            yield _calls(("zwischenprompt_einordnen", {"id": qid, "art": "eingebaut", "satz": "Ich nehme Berlin."}))
        else:
            yield _text("Reise nach Berlin geplant.")

    m.provider.chat_stream = _no_titles(fake)
    run_id = await m.send(user, chat["id"], "Plane eine Reise nach Hamburg", tools=[])
    await m.runs[run_id].task

    assert len(bodies) == 3
    # im zweiten Schritt: die Nachricht steht im Verlauf, dazu der Hinweis, und das Werkzeug ist da
    assert "Bitte Berlin statt Hamburg" in _all_text(bodies[1]) and "zwischenprompt_einordnen" in _all_text(bodies[1])
    assert "zwischenprompt_einordnen" in _tool_names(bodies[1])
    assert "zwischenprompt_einordnen" not in _tool_names(bodies[0])
    saved = await st.async_get_chat(chat["id"])
    q = next(x for x in saved["messages"] if x.get("content") == "Bitte Berlin statt Hamburg")
    assert q["zwischen"]["art"] == "eingebaut" and q["zwischen"]["satz"] == "Ich nehme Berlin."
    assert not saved.get("queued") and saved["messages"][-1]["content"] == "Reise nach Berlin geplant."


async def test_not_sorted_in_means_later_and_it_comes_up_at_the_end(hass, llmitmir, hass_admin_user):
    m = llmitmir["manager"]
    _setup(m)
    user, uid = hass_admin_user, hass_admin_user.id
    chat = await m.create_chat(uid, "chat", model=MODEL)
    st = await m.user_store(uid)
    bodies: list[dict] = []

    async def fake(key, body, **kw):
        bodies.append(body)
        if len(bodies) == 1:
            await m.send(user, chat["id"], "Wie wird das Wetter?")
            yield _calls(("llmitmir_info", {}))
        elif len(bodies) == 2:
            yield _text("Reise geplant.")  # ordnet nicht ein
        else:
            yield _text("Zum Wetter: sonnig.")

    m.provider.chat_stream = _no_titles(fake)
    run_id = await m.send(user, chat["id"], "Plane eine Reise", tools=[])
    await m.runs[run_id].task

    assert len(bodies) == 3
    assert "zurückgestellten" in _all_text(bodies[2])  # Erinnerung, als die Aufgabe fertig war
    saved = await st.async_get_chat(chat["id"])
    q = next(x for x in saved["messages"] if x.get("content") == "Wie wird das Wetter?")
    assert q["zwischen"]["art"] == "danach" and q["zwischen"]["auto"] and q["zwischen"]["offen"] is False
    assert saved["messages"][-1]["content"] == "Zum Wetter: sonnig."


async def test_simple_view_keeps_the_old_way(hass, llmitmir, hass_admin_user):
    m = llmitmir["manager"]
    _setup(m, view="simple")
    user, uid = hass_admin_user, hass_admin_user.id
    chat = await m.create_chat(uid, "chat", model=MODEL)
    st = await m.user_store(uid)
    bodies: list[dict] = []

    async def fake(key, body, **kw):
        bodies.append(body)
        if len(bodies) == 1:
            await m.send(user, chat["id"], "Noch etwas")
            yield _calls(("llmitmir_info", {}))
        else:
            yield _text(f"Antwort {len(bodies)}")

    m.provider.chat_stream = _no_titles(fake)
    run_id = await m.send(user, chat["id"], "Erst das", tools=[])
    await m.runs[run_id].task
    assert "Noch etwas" not in _all_text(bodies[1])  # nicht mitten im Lauf
    await _until(lambda: _done(st, chat["id"], "Antwort 3"))
    saved = await st.async_get_chat(chat["id"])
    assert not any(x.get("zwischen") for x in saved["messages"])


async def _done(st, chat_id: str, text: str) -> bool:
    c = await st.async_get_chat(chat_id)
    return bool(c) and c["status"] == "idle" and any(x.get("content") == text for x in c["messages"])


async def test_main_chat_is_free_at_once_and_the_result_starts_it_again(hass, llmitmir, hass_admin_user):
    m = llmitmir["manager"]
    _setup(m)
    user, uid = hass_admin_user, hass_admin_user.id
    chat = await m.create_chat(uid, "chat", model=MODEL)
    st = await m.user_store(uid)
    release = asyncio.Event()
    main_bodies: list[dict] = []

    async def fake(key, body, **kw):
        if _is_sub(body):
            if not any(x.get("role") == "tool" for x in body["messages"]):
                await release.wait()  # die Teilaufgabe arbeitet noch, während der Hauptchat schon frei ist
                yield _calls(("ergebnis_melden", {"zusammenfassung": "Drei Hotels: A, B, C"}))
            else:
                yield _text("Fertig.")
            return
        main_bodies.append(body)
        if len(main_bodies) == 1:
            yield _calls(("unterchat_starten", {"titel": "Hotels", "auftrag": "Finde drei Hotels in Berlin"}))
        elif "Ergebnis aus Unterchat ›Hotels‹" in _all_text(body):
            yield _text("Vergleich fertig.")
        else:
            yield _text("Die Recherche läuft im Hintergrund.")

    m.provider.chat_stream = _no_titles(fake)
    run_id = await m.send(user, chat["id"], "Vergleiche Hotels", tools=[])
    await m.runs[run_id].task  # endet, obwohl die Teilaufgabe noch arbeitet

    saved = await st.async_get_chat(chat["id"])
    tool = next(x for x in saved["messages"] if x.get("role") == "tool")
    assert "Läuft im Hintergrund" in tool["content"]
    assert saved["messages"][-1]["content"] == "Die Recherche läuft im Hintergrund."
    sub_id = saved["subs"][0]
    assert m.active_run(sub_id) is not None or sub_id in m.sub_bg_tasks
    assert m.active_run(chat["id"]) is None  # frei für die Person

    release.set()
    await _until(lambda: _done(st, chat["id"], "Vergleich fertig."))
    saved = await st.async_get_chat(chat["id"])
    res = [x for x in saved["messages"] if x.get("role") == "sub_result"]
    assert len(res) == 1 and res[0]["summary"] == "Drei Hotels: A, B, C" and not res[0]["nachtrag"]
    await _until(lambda: _idle(m, sub_id))
    assert m.sub_slots.busy(uid) == 0


async def _idle(m, cid: str) -> bool:
    return m.active_run(cid) is None and cid not in m.sub_bg_tasks


async def test_second_level_reports_only_to_its_parent(hass, llmitmir, hass_admin_user, hass_ws_client):
    m = llmitmir["manager"]
    _setup(m)
    user, uid = hass_admin_user, hass_admin_user.id
    chat = await m.create_chat(uid, "chat", model=MODEL)
    st = await m.user_store(uid)
    seen: dict[str, list[dict]] = {"A": [], "B": [], "C": []}

    def who(body: dict) -> str:
        if not _is_sub(body):
            return "A"
        return "B" if "## Eigene Teilaufgaben" in str(body["messages"][0].get("content") or "") else "C"

    async def fake(key, body, **kw):
        w = who(body)
        seen[w].append(body)
        text = _all_text(body)
        if w == "A":
            if len(seen["A"]) == 1:
                yield _calls(("unterchat_starten", {"titel": "Reise", "auftrag": "Plane die Reise"}))
            elif "Ergebnis aus Unterchat ›Reise‹" in text:
                yield _text("Alles geplant.")
            else:
                yield _text("Läuft.")
        elif w == "B":
            if len(seen["B"]) == 1:
                assert "unterchat_starten" in _tool_names(body)  # erste Ebene darf aufteilen
                yield _calls(("unterchat_starten", {"titel": "Preise", "auftrag": "Prüfe die Preise"}))
            elif "Ergebnis aus Unterchat ›Preise‹" in text and "ergebnis_melden" not in json.dumps(body["messages"][-3:]):
                yield _calls(("ergebnis_melden", {"zusammenfassung": "Reise mit Preisen"}))
            elif "Ergebnis aus Unterchat ›Preise‹" in text:
                yield _text("B fertig.")
            else:
                yield _text("Warte auf Preise.")
        else:
            assert "unterchat_starten" not in _tool_names(body)  # zweite Ebene nicht
            if not any(x.get("role") == "tool" for x in body["messages"]):
                yield _calls(("ergebnis_melden", {"zusammenfassung": "Preise: 100 €"}))
            else:
                yield _text("C fertig.")

    m.provider.chat_stream = _no_titles(fake)
    run_id = await m.send(user, chat["id"], "Plane eine Reise", tools=[])
    await m.runs[run_id].task
    await _until(lambda: _done(st, chat["id"], "Alles geplant."), timeout=20)

    a = await st.async_get_chat(chat["id"])
    b = await st.async_get_chat(a["subs"][0])
    c = await st.async_get_chat(b["subs"][0])
    assert b["sub"]["ebene"] == 1 and c["sub"]["ebene"] == 2 and c["root_id"] == a["id"] and c["parent_id"] == b["id"]
    # A sieht nur das Ergebnis von B, nie eines von C
    a_res = [x for x in a["messages"] if x.get("role") == "sub_result"]
    assert [x["sub_id"] for x in a_res] == [b["id"]] and a_res[0]["summary"] == "Reise mit Preisen"
    assert [x["sub_id"] for x in b["messages"] if x.get("role") == "sub_result"] == [c["id"]]
    # die Summe am Hauptchat umfasst beide Ebenen
    from custom_components.llmitmir import subchats as SC
    assert SC.tree(st.meta["chats"], a["id"]) == [c["id"], b["id"], a["id"]]
    for cid in (b["id"], c["id"]):
        await _until(lambda cid=cid: _idle(m, cid))
    assert m.sub_slots.busy(uid) == 0
    # die globale Suche findet auch Teilaufgaben beider Ebenen, mit ihrem Elternchat
    client = await hass_ws_client(hass)
    found = await _ok(client, "search", text="Preise")
    hits = {x["id"]: x for x in found["items"] if x["type"] == "chat"}
    assert c["id"] in hits and hits[c["id"]]["parent_id"] == b["id"]
    assert b["id"] in hits and hits[b["id"]]["parent_id"] == a["id"]


async def test_stop_holds_only_the_own_run_and_stop_all_the_tree(hass, llmitmir, hass_admin_user):
    m = llmitmir["manager"]
    _setup(m)
    user, uid = hass_admin_user, hass_admin_user.id
    chat = await m.create_chat(uid, "chat", model=MODEL)
    st = await m.user_store(uid)
    started = asyncio.Event()

    async def fake(key, body, **kw):
        if _is_sub(body):
            started.set()
            await asyncio.sleep(30)  # arbeitet lange
            yield _text("nie")
            return
        if not any(x.get("role") == "tool" for x in body["messages"]):
            yield _calls(("unterchat_starten", {"titel": "Lang", "auftrag": "Etwas Langes"}))
        else:
            yield _text("Gestartet.")

    m.provider.chat_stream = _no_titles(fake)
    run_id = await m.send(user, chat["id"], "Los", tools=[])
    await m.runs[run_id].task
    await asyncio.wait_for(started.wait(), 5)
    a = await st.async_get_chat(chat["id"])
    sub_id = a["subs"][0]
    assert m.stop(uid, chat["id"]) is False  # der Hauptchat läuft nicht – Stopp dort hält die Teilaufgabe nicht an
    assert m.active_run(sub_id) is not None
    assert await m.stop_tree(uid, chat["id"]) >= 1
    await _until(lambda: _idle(m, sub_id))
    sub = await st.async_get_chat(sub_id)
    assert sub["sub"]["status"] == "abgebrochen"
    # angehalten: als Nachtrag gemeldet, ohne den Hauptchat neu zu starten
    await _until(lambda: _has_nachtrag(st, chat["id"]))
    assert m.active_run(chat["id"]) is None


async def _has_nachtrag(st, chat_id: str) -> bool:
    c = await st.async_get_chat(chat_id)
    return any(x.get("role") == "sub_result" and x.get("nachtrag") for x in c["messages"])


async def test_waiting_for_subtasks_ends_as_soon_as_all_are_done(hass, llmitmir, hass_admin_user):
    """unterchat_warten kehrt zurück, sobald alle Teilaufgaben fertig sind – nicht erst nach der Wartezeit."""
    m = llmitmir["manager"]
    _setup(m)
    user, uid = hass_admin_user, hass_admin_user.id
    chat = await m.create_chat(uid, "chat", model=MODEL)
    st = await m.user_store(uid)
    main_bodies: list[dict] = []

    async def fake(key, body, **kw):
        if _is_sub(body):
            if not any(x.get("role") == "tool" for x in body["messages"]):
                await asyncio.sleep(0.2)
                yield _calls(("ergebnis_melden", {"zusammenfassung": "1, 2, 3"}))
            else:
                yield _text("Fertig.")
            return
        main_bodies.append(body)
        if len(main_bodies) == 1:
            yield _calls(("unterchat_starten", {"titel": "Zahlen", "auftrag": "Schreib 1 bis 3"}))
        elif len(main_bodies) == 2:
            yield _calls(("unterchat_warten", {}))
        else:
            yield _text("Zusammengefasst.")

    m.provider.chat_stream = _no_titles(fake)
    run_id = await m.send(user, chat["id"], "Zahlen bitte", tools=[])
    await asyncio.wait_for(m.runs[run_id].task, 10)  # früher hing das Warten bis zum Ablauf (30 Minuten)

    saved = await st.async_get_chat(chat["id"])
    assert saved["messages"][-1]["content"] == "Zusammengefasst."
    waited = [x for x in saved["messages"] if x.get("role") == "tool"][-1]
    assert "1, 2, 3" in waited["content"]
    # das Ergebnis kam über das Warten, nicht noch einmal als Meldung
    assert not [x for x in saved["messages"] if x.get("role") == "sub_result"]
    await _until(lambda: _idle(m, saved["subs"][0]))
    assert m.sub_slots.busy(uid) == 0


async def _ws(client, typ: str, **kw) -> dict:
    await client.send_json_auto_id({"type": f"{DOMAIN}/{typ}", **kw})
    return await client.receive_json()


async def _ok(client, typ: str, **kw):
    msg = await _ws(client, typ, **kw)
    assert msg["success"], msg
    return msg["result"]


async def test_stop_all_over_websocket_only_for_the_own_tree(hass, llmitmir, hass_ws_client, hass_admin_user,
                                                             hass_read_only_user, hass_read_only_access_token):
    """chat/stop_tree über WS: eine andere Person kann weder den Baum noch eine einzelne Teilaufgabe anhalten."""
    m = llmitmir["manager"]
    _setup(m)
    admin = await hass_ws_client(hass)
    await _ok(admin, "admin/save", config={"allowed_users": [hass_admin_user.id, hass_read_only_user.id]})
    uid = hass_admin_user.id
    chat = await m.create_chat(uid, "chat", model=MODEL)
    st = await m.user_store(uid)
    never = asyncio.Event()

    async def fake(key, body, **kw):
        if _is_sub(body):
            await never.wait()  # die Teilaufgabe arbeitet, bis sie angehalten wird
            yield _text("nie")
            return
        if not any(x.get("role") == "tool" for x in body["messages"]):
            yield _calls(("unterchat_starten", {"titel": "Lang", "auftrag": "Arbeite lange"}))
        else:
            yield _text("Läuft im Hintergrund.")

    m.provider.chat_stream = _no_titles(fake)
    run_id = await m.send(hass_admin_user, chat["id"], "Los", tools=[])
    await m.runs[run_id].task
    sub_id = (await st.async_get_chat(chat["id"]))["subs"][0]
    await _until(lambda: _running(m, sub_id))

    other = await hass_ws_client(hass, hass_read_only_access_token)
    for cid in (chat["id"], sub_id):
        msg = await _ws(other, "chat/stop_tree", chat_id=cid)
        assert not msg["success"], msg
        assert not (await _ok(other, "chat/stop", chat_id=cid))["stopped"]
    await asyncio.sleep(0.1)
    assert m.active_run(sub_id) is not None  # nichts angehalten

    res = await _ok(admin, "chat/stop_tree", chat_id=chat["id"])
    assert res["stopped"] >= 1
    await _until(lambda: _idle(m, sub_id))
    assert m.sub_slots.busy(uid) == 0


async def _running(m, cid: str) -> bool:
    return m.active_run(cid) is not None


async def test_subtask_settings_via_admin_save(hass, llmitmir, hass_ws_client, hass_admin_user, hass_read_only_user,
                                               hass_read_only_access_token):
    """Admin → Modelle → Teilaufgaben über admin/save: geprüft gespeichert, ohne Anzeige-Felder, wirkt je Person."""
    m = llmitmir["manager"]
    admin = await hass_ws_client(hass)
    await _ok(admin, "admin/save", config={"allowed_users": [hass_admin_user.id, hass_read_only_user.id]})
    view = await _ok(admin, "admin/get")
    ro = hass_read_only_user.id
    # wie die Oberfläche: der ganze Bereich samt Anzeige-Feldern (code_defaults, ranges, neigung_names)
    sub = {**view["subchats"], "neigung": 3, "small_auto": False,
           "users": {ro: {"parallel": 5, "steps": 9999, "per_run_sub": ""}}}
    view = await _ok(admin, "admin/save", config={"subchats": sub})
    assert view["subchats"]["neigung"] == 3 and view["subchats"]["small_auto"] is False
    stored = m.config.data["subchats"]
    assert "ranges" not in stored and "code_defaults" not in stored and "neigung_names" not in stored
    assert stored["users"][ro] == {"parallel": 5, "steps": 400}  # außerhalb des Bereichs gekappt, leer = Standard
    assert m.sub_limits(ro)["parallel"] == 5 and m.sub_limits(ro)["steps"] == 400
    assert m.sub_limits(hass_admin_user.id) == stored["defaults"]
    # nur Admins dürfen das ändern
    other = await hass_ws_client(hass, hass_read_only_access_token)
    msg = await _ws(other, "admin/save", config={"subchats": {**sub, "neigung": 0}})
    assert not msg["success"]
    assert m.config.data["subchats"]["neigung"] == 3


async def test_a_zwischenprompt_resets_the_subtask_limit_of_the_run(hass, llmitmir, hass_admin_user):
    """Grenze „Teilaufgaben je Lauf“ gilt je Nachricht der Person: Ein Zwischenprompt mitten im Lauf zählt neu
    (Rückmeldung 04.12.2026: „höchstens 8 Teile je Antwort“ kam, obwohl die Person längst Neues verlangt hatte)."""
    m = llmitmir["manager"]
    _setup(m)
    user, uid = hass_admin_user, hass_admin_user.id
    chat = await m.create_chat(uid, "chat", model=MODEL)
    seen: list[int] = []
    bodies: list[dict] = []

    async def fake(key, body, **kw):
        bodies.append(body)
        run = m.active_run(chat["id"])
        seen.append(run.subs_started)
        if len(bodies) == 1:
            run.subs_started = 8                                       # Grenze schon erreicht
            await m.send(user, chat["id"], "Und jetzt noch die Preise")
            yield _calls(("llmitmir_info", {}))
        else:
            yield _text("Fertig.")

    m.provider.chat_stream = _no_titles(fake)
    run_id = await m.send(user, chat["id"], "Recherchiere Anbieter", tools=[])
    await m.runs[run_id].task
    assert seen[:2] == [0, 0]                                          # im zweiten Schritt wieder frei

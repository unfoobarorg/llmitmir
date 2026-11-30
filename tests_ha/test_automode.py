"""Auto-Modus (ADR 0012) in einem echten Home Assistant: Freigabe durch den Admin, Schalter je Chat, Wächter,
Sperrliste, Notbremse und Protokoll."""
from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

DOMAIN = "llmitmir"
ALLOW = '{"urteil": "erlauben", "grund": "Passt zum Auftrag."}'
ASK = '{"urteil": "fragen", "grund": "Nicht Teil des Auftrags."}'


async def _ws(client, typ: str, **kw) -> dict:
    await client.send_json_auto_id({"type": f"{DOMAIN}/{typ}", **kw})
    return await client.receive_json()


async def _ok(client, typ: str, **kw):
    msg = await _ws(client, typ, **kw)
    assert msg["success"], msg
    return msg["result"]


def _call(name: str, args: dict, cid: str = "t1") -> dict:
    return {"id": cid, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


async def _setup(hass, hass_ws_client, uid: str, allowed: bool = True):
    admin = await hass_ws_client(hass)
    await _ok(admin, "admin/save", config={"views": {"default": "expert", "users": {}},
                                           "automode": {"default": False, "users": {uid: allowed}}}, confirmed=True)
    return admin


def _ctx(m, user, st, chat_id: str = "am1", auto: bool = True):
    from custom_components.llmitmir.agent import Run, ToolContext

    chat = {"id": chat_id, "kind": "chat", "model": "glm-5.3", "title": "Auto",
            "messages": [{"role": "user", "content": "Schalte bitte das Licht in der Küche ein."}]}
    if auto:
        chat["automode"] = {"on": True}
    run = Run(id="r1", user_id=user.id, chat_id=chat_id, kind="chat")
    return ToolContext(m, user, st, chat, run, None), chat


async def test_switch_needs_admin_permission_and_confirmation(hass, llmitmir, hass_ws_client, hass_admin_user):
    m = llmitmir["manager"]
    client = await hass_ws_client(hass)
    chat = await _ok(client, "chat/create", kind="cowork")
    # ohne Freigabe des Admins: nicht einschaltbar, das Panel zeigt keine Moduswahl
    assert (await _ws(client, "chat/automode", chat_id=chat["id"], on=True, confirmed=True))["success"] is False
    await _setup(hass, hass_ws_client, hass_admin_user.id)
    assert m.automode_allowed(hass_admin_user.id)
    assert (await _ws(client, "chat/automode", chat_id=chat["id"], on=True))["success"] is False  # ohne Bestätigung
    res = await _ok(client, "chat/automode", chat_id=chat["id"], on=True, confirmed=True)
    assert res == {"mode": "auto", "paused": False, "asks": 0}
    res = await _ok(client, "chat/automode", chat_id=chat["id"], on=False)
    assert res["mode"] == "ask"


async def test_guard_allows_without_card_and_audit_says_automode(hass, llmitmir, hass_ws_client, hass_admin_user):
    m = llmitmir["manager"]
    admin = await _setup(hass, hass_ws_client, hass_admin_user.id)
    st = await m.user_store(hass_admin_user.id)
    ctx, chat = _ctx(m, hass_admin_user, st)
    guard = AsyncMock(return_value=ALLOW)
    with patch.object(m, "complete", guard), patch.object(m, "ask_permission", AsyncMock(side_effect=AssertionError("keine Karte"))):
        msg = await ctx.execute(_call("ha_service", {"domain": "light", "service": "turn_on", "ziel": {"entity_id": "light.kueche"}}))
    assert msg["automode"]["grund"] == "Passt zum Auftrag." and msg["automode"]["rv"] == "kein_verlust"
    # der Wächter sieht die Nachricht der Person und den Aufruf
    sent = json.dumps(guard.call_args.args[2], ensure_ascii=False)
    assert "Licht in der Küche" in sent and "ha_service" in sent
    ev = (await _ok(admin, "admin/audit", filters={"agent": "agt-am1", "kind": "tool"}))["events"][0]
    assert ev["decision"] == "automode" and ev["auto"] == "allow" and ev["rv"] == "kein_verlust"


async def test_guard_says_ask_shows_reason_on_card_and_brake_pauses(hass, llmitmir, hass_ws_client, hass_admin_user):
    from custom_components.llmitmir import automode as AM

    m = llmitmir["manager"]
    await _setup(hass, hass_ws_client, hass_admin_user.id)
    st = await m.user_store(hass_admin_user.id)
    ctx, chat = _ctx(m, hass_admin_user, st)
    ask = AsyncMock(return_value="deny")
    with patch.object(m, "complete", AsyncMock(return_value=ASK)), patch.object(m, "ask_permission", ask):
        for i in range(AM.STOP_ROW):
            out = await ctx.execute(_call("ha_service", {"domain": "light", "service": "turn_on", "daten": {"n": i}}, f"t{i}"))
            assert out["status"] == "denied"
    infos = [c.args[1] for c in ask.call_args_list]
    assert infos[0]["automode"] == "Nicht Teil des Auftrags."
    assert infos[-1].get("automode_paused") is True
    assert chat["automode"]["paused"] is True
    # pausiert: der Auto-Modus prüft nicht mehr, die normale Karte kommt ohne Grund
    with patch.object(m, "complete", AsyncMock(side_effect=AssertionError("kein Wächter"))), patch.object(m, "ask_permission", ask):
        await ctx.execute(_call("ha_service", {"domain": "light", "service": "turn_off"}, "t9"))
    assert "automode" not in ask.call_args.args[1]


async def test_unrecoverable_delete_asks_without_guard(hass, llmitmir, hass_ws_client, hass_admin_user):
    m = llmitmir["manager"]
    await _setup(hass, hass_ws_client, hass_admin_user.id)
    st = await m.user_store(hass_admin_user.id)
    ctx, _chat = _ctx(m, hass_admin_user, st)
    ask = AsyncMock(return_value="deny")
    with patch.object(m, "complete", AsyncMock(side_effect=AssertionError("kein Wächter"))), patch.object(m, "ask_permission", ask):
        out = await ctx.execute(_call("ha_service", {"domain": "todo", "service": "remove_item", "daten": {"item": "Milch"}}))
    assert out["status"] == "denied"
    assert "zurückholen" in ask.call_args.args[1]["automode"]


async def test_guard_error_means_ask(hass, llmitmir, hass_ws_client, hass_admin_user):
    m = llmitmir["manager"]
    await _setup(hass, hass_ws_client, hass_admin_user.id)
    st = await m.user_store(hass_admin_user.id)
    ctx, _chat = _ctx(m, hass_admin_user, st)
    ask = AsyncMock(return_value="deny")
    with patch.object(m, "complete", AsyncMock(side_effect=RuntimeError("weg"))), patch.object(m, "ask_permission", ask):
        await ctx.execute(_call("ha_service", {"domain": "light", "service": "turn_on"}))
    assert ask.call_args.args[1]["automode"] == "Der Wächter des Auto-Modus hat nicht geantwortet."


async def test_not_allowed_or_simple_view_means_normal_cards(hass, llmitmir, hass_ws_client, hass_admin_user):
    m = llmitmir["manager"]
    admin = await _setup(hass, hass_ws_client, hass_admin_user.id, allowed=False)
    st = await m.user_store(hass_admin_user.id)
    ctx, _chat = _ctx(m, hass_admin_user, st)
    ask = AsyncMock(return_value="deny")
    with patch.object(m, "complete", AsyncMock(side_effect=AssertionError("kein Wächter"))), patch.object(m, "ask_permission", ask):
        await ctx.execute(_call("ha_service", {"domain": "light", "service": "turn_on"}))
    assert "automode" not in ask.call_args.args[1]
    await _ok(admin, "admin/save", config={"views": {"default": "simple", "users": {}},
                                           "automode": {"default": True, "users": {}}}, confirmed=True)
    ctx, _chat = _ctx(m, hass_admin_user, st, "am2")
    with patch.object(m, "complete", AsyncMock(side_effect=AssertionError("kein Wächter"))), patch.object(m, "ask_permission", ask):
        await ctx.execute(_call("ha_service", {"domain": "light", "service": "turn_on"}))
    assert "automode" not in ask.call_args.args[1]


# ------------------------------------------------------------------ Teilaufgaben auf zwei Ebenen (A → B → C)
async def _tree(st):
    """A (Hauptchat, Auto an) → B (Ebene 1) → C (Ebene 2), alle gespeichert wie von delegate angelegt."""
    a = {"id": "amA", "kind": "cowork", "model": "glm-5.3", "title": "A", "automode": {"on": True},
         "messages": [{"role": "user", "content": "Räum den Ordner Berichte auf."}]}
    b = {"id": "amB", "kind": "cowork", "model": "glm-5.3", "title": "B", "parent_id": "amA", "root_id": "amA",
         "sub": {"auftrag": "Teil 1: alte Entwürfe", "von": "agent", "ebene": 1},
         "messages": [{"role": "user", "content": "Teil 1: alte Entwürfe", "from_parent": True}]}
    c = {"id": "amC", "kind": "cowork", "model": "glm-5.3", "title": "C", "parent_id": "amB", "root_id": "amA",
         "sub": {"auftrag": "Teil 1a: nur 2025", "von": "agent", "ebene": 2},
         "messages": [{"role": "user", "content": "Teil 1a: nur 2025", "from_parent": True},
                      {"role": "user", "content": "Bitte nur PDFs."}]}
    for ch in (a, b, c):
        await st.async_save_chat(ch)
    return a, b, c


def _sub_ctx(m, user, st, chat):
    from custom_components.llmitmir.agent import Run, ToolContext

    run = Run(id=f"r-{chat['id']}", user_id=user.id, chat_id=chat["id"], kind="cowork")
    return ToolContext(m, user, st, chat, run, None)


async def test_level_two_subtask_follows_main_chat_with_person_texts(hass, llmitmir, hass_ws_client, hass_admin_user):
    m = llmitmir["manager"]
    await _setup(hass, hass_ws_client, hass_admin_user.id)
    st = await m.user_store(hass_admin_user.id)
    a, _b, c = await _tree(st)
    ctx = _sub_ctx(m, hass_admin_user, st, c)
    guard = AsyncMock(return_value=ALLOW)
    with patch.object(m, "complete", guard), patch.object(m, "ask_permission", AsyncMock(side_effect=AssertionError("keine Karte"))):
        msg = await ctx.execute(_call("ha_service", {"domain": "light", "service": "turn_on"}))
    assert msg["automode"]["grund"] == "Passt zum Auftrag."  # Begründung auch am Schritt der Teilaufgabe
    prompt = guard.call_args.args[2][1]["content"]
    person = prompt.split("</nachrichten_der_person>")[0]
    assert "Räum den Ordner Berichte auf." in person and "Bitte nur PDFs." in person  # A und was die Person in C schrieb
    assert "Teil 1a" not in person and "Teil 1:" not in person                        # Aufträge der Modelle nicht
    assert "<teilaufgabe>" in prompt and "Teil 1a: nur 2025" in prompt


async def test_brake_counts_for_the_whole_tree_and_cards_carry_reason(hass, llmitmir, hass_ws_client, hass_admin_user):
    from custom_components.llmitmir import automode as AM

    m = llmitmir["manager"]
    await _setup(hass, hass_ws_client, hass_admin_user.id)
    st = await m.user_store(hass_admin_user.id)
    a, b, c = await _tree(st)
    ask = AsyncMock(return_value="deny")
    with patch.object(m, "complete", AsyncMock(return_value=ASK)), patch.object(m, "ask_permission", ask):
        for i, ch in enumerate([b, c, c][:AM.STOP_ROW]):
            await _sub_ctx(m, hass_admin_user, st, ch).execute(_call("ha_service", {"domain": "light", "service": "turn_on",
                                                                                    "daten": {"n": i}}, f"s{i}"))
    infos = [x.args[1] for x in ask.call_args_list]
    assert all(i["automode"] == "Nicht Teil des Auftrags." for i in infos)
    assert infos[-1]["automode_paused"] is True
    assert a["automode"]["paused"] is True and "paused" not in (b.get("automode") or {})  # Zähler am Hauptchat
    saved = await st.async_get_chat("amA")
    assert saved["automode"]["paused"] is True
    # pausiert: auch B fragt ohne Wächter
    with patch.object(m, "complete", AsyncMock(side_effect=AssertionError("kein Wächter"))), patch.object(m, "ask_permission", ask):
        await _sub_ctx(m, hass_admin_user, st, b).execute(_call("ha_service", {"domain": "light", "service": "turn_off"}, "s9"))
    assert "automode" not in ask.call_args.args[1]


async def test_switching_off_reaches_running_background_subtask(hass, llmitmir, hass_ws_client, hass_admin_user):
    m = llmitmir["manager"]
    await _setup(hass, hass_ws_client, hass_admin_user.id)
    client = await hass_ws_client(hass)
    st = await m.user_store(hass_admin_user.id)
    _a, _b, c = await _tree(st)
    ctx = _sub_ctx(m, hass_admin_user, st, c)  # Lauf von C hat schon begonnen
    st._chat_cache.pop("amA", None)             # A fiel aus dem Speicher; ws lädt ihn neu
    await _ok(client, "chat/automode", chat_id="amA", on=False)
    ask = AsyncMock(return_value="deny")
    with patch.object(m, "complete", AsyncMock(side_effect=AssertionError("kein Wächter"))), patch.object(m, "ask_permission", ask):
        await ctx.execute(_call("ha_service", {"domain": "light", "service": "turn_on"}))
    assert "automode" not in ask.call_args.args[1]


async def test_subtask_cannot_switch_auto_on_itself(hass, llmitmir, hass_ws_client, hass_admin_user):
    m = llmitmir["manager"]
    await _setup(hass, hass_ws_client, hass_admin_user.id)
    client = await hass_ws_client(hass)
    st = await m.user_store(hass_admin_user.id)
    await _tree(st)
    res = await _ws(client, "chat/automode", chat_id="amB", on=True, confirmed=True)
    assert res["success"] is False


# ------------------------------------------------------------------ Admin und Einstellungen (Auto-Save)
async def test_allowing_auto_mode_asks_for_confirmation(hass, llmitmir, hass_ws_client, hass_admin_user):
    m = llmitmir["manager"]
    admin = await hass_ws_client(hass)
    res = await _ws(admin, "admin/save", config={"automode": {"users": {hass_admin_user.id: True}}})
    assert res["success"] is False and not m.automode_allowed(hass_admin_user.id)  # heikel: erst nach Bestätigung
    await _ok(admin, "admin/save", config={"automode": {"users": {hass_admin_user.id: True}}}, confirmed=True)
    assert m.automode_allowed(hass_admin_user.id)
    view = await _ok(admin, "admin/get")
    assert view["automode"]["users"] == {hass_admin_user.id: True}
    await _ok(admin, "admin/save", config={"automode": {"users": {}}})  # wegnehmen ohne Rückfrage
    assert not m.automode_allowed(hass_admin_user.id)


async def test_new_coworks_start_in_auto_mode_when_the_person_wants(hass, llmitmir, hass_ws_client, hass_admin_user):
    m = llmitmir["manager"]
    await _setup(hass, hass_ws_client, hass_admin_user.id)
    client = await hass_ws_client(hass)
    st = await m.user_store(hass_admin_user.id)
    res = await _ws(client, "settings/save", settings={"automode_new": True}, base=st.meta["settings"].get("rev") or 0)
    assert res["success"] is False  # Schutz lockern: Rückfrage
    await _ok(client, "settings/save", settings={"automode_new": True}, base=st.meta["settings"].get("rev") or 0,
              confirmed=True)
    cowork = await _ok(client, "chat/create", kind="cowork")
    chat = await _ok(client, "chat/create", kind="chat")
    assert cowork["automode"]["mode"] == "auto" and chat["automode"]["mode"] == "ask"


# ------------------------------------------------------------------ Zugänge einmal je Kategorie, keine Gruppenkarte
async def test_credential_asks_once_per_kind_in_auto_mode(hass, llmitmir, hass_ws_client, hass_admin_user):
    m = llmitmir["manager"]
    admin = await _setup(hass, hass_ws_client, hass_admin_user.id)
    cred = await _ok(admin, "credential/save", credential={"name": "Wetter-API", "type": "bearer",
                                                           "fields": {"url": "https://api.wetter.example", "token": "t" * 24},
                                                           "secret_fields": ["token"]})
    st = await m.user_store(hass_admin_user.id)
    ctx, chat = _ctx(m, hass_admin_user, st)
    hdr = {"Authorization": "Bearer {{cred:Wetter-API:token}}"}
    ask = AsyncMock(return_value="category")
    with patch.object(m, "complete", AsyncMock(return_value=ALLOW)), patch.object(m, "ask_permission", ask):
        for i, meth in enumerate(["GET", "GET", "POST", "POST"]):
            await ctx.execute(_call("http_request", {"methode": meth, "url": f"https://api.wetter.example/v2?n={i}",
                                                     "header": hdr}, f"h{i}"))
    infos = [c.args[1] for c in ask.call_args_list]
    # HTTP ist im Chat nicht eingeschaltet: im Auto-Modus keine Gruppenkarte, je Art genau eine Zugangskarte
    assert [i.get("cred_cat") for i in infos] == ["abrufen", "senden"]
    assert not any(i.get("group") for i in infos)
    cid = (cred.get("credential") or cred).get("id") or next(iter(chat["cred_cats"]))
    assert chat["cred_cats"][cid] == ["abrufen", "senden"]

    # ohne Auto-Modus (Nutzer, 30.11.2026): Zugang auch einmal je Art; die Gruppenkarte kommt wie bisher
    ctx2, chat2 = _ctx(m, hass_admin_user, st, "am-ohne", auto=False)
    ask2 = AsyncMock(side_effect=lambda run, info: "category" if info.get("cred_cat") else "once")
    with patch.object(m, "ask_permission", ask2):
        for i, meth in enumerate(["GET", "GET", "POST"]):
            await ctx2.execute(_call("http_request", {"methode": meth, "url": f"https://api.wetter.example/v2?m={i}",
                                                      "header": hdr}, f"o{i}"))
    infos2 = [c.args[1] for c in ask2.call_args_list]
    assert [i["cred_cat"] for i in infos2 if i.get("cred")] == ["abrufen", "senden"]
    assert any(i.get("group") for i in infos2)
    assert chat2["cred_cats"][cid] == ["abrufen", "senden"]

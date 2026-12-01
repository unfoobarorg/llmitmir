"""„Nachricht schreiben“ gegen ein echtes Home Assistant: Optionen, Entwurf ohne Werkzeuge, Senden mit Prüfungen.

Gesendet wird nicht wirklich: ``tools.mail.deliver`` ist ersetzt. Geprüft wird, was davor und danach passiert –
Recht des Zugangs, Empfänger, Zugriffsprotokoll, gemerkte Empfänger, Lernen aus Korrekturen.
"""
from __future__ import annotations

import asyncio
import json
import time

DOMAIN = "llmitmir"
MODEL = "glm-5.3"


async def _ws(client, typ: str, **kw) -> dict:
    await client.send_json_auto_id({"type": f"{DOMAIN}/{typ}", **kw})
    return await client.receive_json()


def _with_models(m) -> None:
    from custom_components.llmitmir import models as MS

    fresh = [{"id": MODEL, "name": "GLM 5.3", "status": "ready", "demand": 0, "input": ["text"], "output": ["text"]}]
    known, _ = MS.merge_known([], fresh, time.time())
    m.config.data["models"] = {"known": known, "enabled": [MODEL]}
    m.config.data["shared_key"] = "sk-test"
    m._models_at = time.time()


async def _creds(m, uid: str) -> None:
    st = await m.user_store(uid)
    st.meta["credentials"].update({
        "k1": {"id": "k1", "name": "Testpostfach", "type": "imap", "scope": "dedicated",
               "fields": {"imap_host": "imap.example.org", "smtp_host": "smtp.example.org", "username": "jo@example.org",
                          "password": "pw-test"}},  # secret-scan:ignore – Testwert
        "k2": {"id": "k2", "name": "Nextcloud", "type": "webdav", "scope": "dedicated",
               "fields": {"url": "https://cloud.example.org", "username": "jo", "password": "pw-test"}},  # secret-scan:ignore
    })
    await st.async_save_meta()


async def test_options_list_only_credentials_that_may_send(hass, llmitmir, hass_ws_client, hass_admin_user):
    m = llmitmir["manager"]
    await _creds(m, hass_admin_user.id)
    client = await hass_ws_client(hass)
    msg = await _ws(client, "message/options", context={"art": "mail", "an": "Kim <kim@example.org>"})
    assert msg["success"], msg
    r = msg["result"]
    assert r["enabled"] and [c["id"] for c in r["channels"]] == ["mail"]
    assert [z["name"] for z in r["zugaenge"]] == ["Testpostfach"]
    assert r["empfaenger"] == ["kim@example.org"] and r["lernen"] is True and r["stil"]["vorhanden"] is False


async def test_generate_uses_an_internal_model_without_tools(hass, llmitmir, hass_ws_client, hass_admin_user):
    m = llmitmir["manager"]
    _with_models(m)
    bodies: list[dict] = []

    async def fake_stream(key, body, **kw):
        bodies.append(body)
        yield {"choices": [{"delta": {"content": json.dumps({"betreff": "", "text": "Hi Kim, passt!"})},
                            "finish_reason": "stop"}]}

    m.provider.chat_stream = fake_stream
    client = await hass_ws_client(hass)
    msg = await _ws(client, "message/generate", channel="mail", prompt="kurz zusagen",
                    context={"art": "mail", "betreff": "Workshop", "text": "Passt Montag?"})
    assert msg["success"], msg
    assert msg["result"]["text"] == "Hi Kim, passt!" and msg["result"]["betreff"] == "Re: Workshop"
    assert bodies and "tools" not in bodies[0] and bodies[0]["model"] == MODEL
    assert "Passt Montag?" in bodies[0]["messages"][1]["content"]


async def test_send_checks_rights_and_writes_the_audit_log(hass, llmitmir, hass_ws_client, hass_admin_user, monkeypatch):
    from custom_components.llmitmir.tools import mail as ML

    m = llmitmir["manager"]
    uid = hass_admin_user.id
    await _creds(m, uid)
    sent: list[dict] = []

    async def fake_deliver(ctx, acc, a, files):
        sent.append(a)
        return {"ok": True, "an": a["an"], "betreff": a["betreff"], "kopie": "in „Sent“ abgelegt"}

    monkeypatch.setattr(ML, "deliver", fake_deliver)
    client = await hass_ws_client(hass)

    bad = await _ws(client, "message/send", channel="mail", zugang="Testpostfach", an="kaputt", text="Hallo")
    assert not bad["success"] and "kaputt" in bad["error"]["message"]
    nomail = await _ws(client, "message/send", channel="mail", zugang="Nextcloud", an="kim@example.org", text="Hallo")
    assert not nomail["success"] and not sent

    ok = await _ws(client, "message/send", channel="mail", zugang="Testpostfach", an="kim@example.org", betreff="Re: X",
                   text="Hallo Kim", context={"art": "mail", "antwort_auf": {"uid": "42", "zugang": "Testpostfach"}})
    assert ok["success"], ok
    assert sent[-1]["antwort_auf"] == {"uid": "42", "ordner": "INBOX"} and sent[-1]["zugang"] == "Testpostfach"
    st = await m.user_store(uid)
    assert st.meta["messages"]["recent"] == ["kim@example.org"]
    evs = [e for e in m.audit._buffer if e.get("tool") == "mail_send"]
    assert [e["outcome"] for e in evs] == ["ok"] and evs[0]["user"] == uid and evs[0]["write"] is True
    assert evs[0]["creds"][0]["name"] == "Testpostfach"
    assert not any("Hallo Kim" in json.dumps(e, ensure_ascii=False) for e in m.audit._buffer)  # nie der Inhalt


async def test_strong_correction_leaves_an_observation_on_the_profile(hass, llmitmir, hass_ws_client, hass_admin_user,
                                                                      monkeypatch):
    from custom_components.llmitmir import styleprofile as SP
    from custom_components.llmitmir.tools import mail as ML

    m = llmitmir["manager"]
    _with_models(m)
    uid = hass_admin_user.id
    await _creds(m, uid)
    st = await m.user_store(uid)
    st.meta["skills"]["s1"] = {"id": "s1", "name": SP.PROFILE_NAME, "body": "# Mein Schreibstil", "enabled": True,
                               "internal_only": True, SP.MARK: True}

    async def fake_deliver(ctx, acc, a, files):
        return {"ok": True, "an": a["an"], "betreff": a["betreff"]}

    async def fake_stream(key, body, **kw):
        yield {"choices": [{"delta": {"content": "Kürzt die Grußformel"}, "finish_reason": "stop"}]}

    monkeypatch.setattr(ML, "deliver", fake_deliver)
    m.provider.chat_stream = fake_stream
    client = await hass_ws_client(hass)
    draft = "Sehr geehrte Frau Muster, vielen Dank für Ihre Nachricht. Gerne komme ich am Montag um zehn Uhr vorbei."
    ok = await _ws(client, "message/send", channel="mail", zugang="Testpostfach", an="kim@example.org",
                   text="Hi Kim, Montag 10 passt.", draft=draft)
    assert ok["success"], ok
    for _ in range(50):
        await asyncio.sleep(0.02)
        if SP.observations(st.meta["skills"]["s1"]):
            break
    obs = SP.observations(st.meta["skills"]["s1"])
    assert [o["text"] for o in obs] == ["Kürzt die Grußformel"]
    got = await _ws(client, "style/get")
    assert got["result"]["beobachtungen"][0]["text"] == "Kürzt die Grußformel" and got["result"]["lernen"] is True
    off = await _ws(client, "style/learn", on=False)
    assert off["success"] and st.meta["settings"]["style_learn"] is False
    deleted = await _ws(client, "style/observation_delete", observation_id=obs[0]["id"])
    assert deleted["success"] and deleted["result"]["beobachtungen"] == []


async def _matrix_cred(m, uid: str) -> None:
    st = await m.user_store(uid)
    st.meta["credentials"]["k9"] = {"id": "k9", "name": "GWDG Matrix", "type": "matrix", "scope": "personal",
                                    "fields": {"user_id": "@jo:example.org"},
                                    "rooms": [{"id": "!team:example.org", "name": "Team"},
                                              {"id": "!alt:example.org", "name": "Alt", "left": True}]}
    await st.async_save_meta()


async def test_matrix_channel_locked_then_sent(hass, llmitmir, hass_ws_client, hass_admin_user, monkeypatch):
    from custom_components.llmitmir.tools import matrix as MT

    m = llmitmir["manager"]
    uid = hass_admin_user.id
    await _matrix_cred(m, uid)
    client = await hass_ws_client(hass)

    opts = (await _ws(client, "message/options"))["result"]
    assert "matrix" in [c["id"] for c in opts["channels"]]
    acc = opts["matrix"][0]
    assert acc["name"] == "GWDG Matrix" and acc["gesperrt"] is True and acc["raeume"] == [{"id": "!team:example.org", "name": "Team"}]

    sent: list[dict] = []

    async def fake_send(ctx, a):
        sent.append(a)
        return {"ok": True, "raum": "Team", "verschluesselt": True}

    monkeypatch.setattr(MT, "matrix_send", fake_send)
    locked = await _ws(client, "message/send", channel="matrix", zugang="GWDG Matrix", raum="!team:example.org", text="Hi")
    assert locked["success"] and locked["result"] == {"ok": False, "gesperrt": True, "zugang_id": "k9"} and not sent

    monkeypatch.setattr(m.matrix, "unlocked", lambda user_id, cid: True)
    left = await _ws(client, "message/send", channel="matrix", zugang="GWDG Matrix", raum="!alt:example.org", text="Hi")
    assert not left["success"] and "nicht freigegeben" in left["error"]["message"]
    ok = await _ws(client, "message/send", channel="matrix", zugang="GWDG Matrix", raum="!team:example.org", text="Hi Team")
    assert ok["success"] and ok["result"]["raum"] == "Team", ok
    assert sent == [{"zugang": "GWDG Matrix", "raum": "!team:example.org", "text": "Hi Team"}]
    evs = [e for e in m.audit._buffer if e.get("tool") == "matrix_send"]
    assert [e["outcome"] for e in evs] == ["ok"] and evs[0]["group"] == "matrix"
    st = await m.user_store(uid)
    assert st.meta["messages"]["rooms"] == {"k9": "!team:example.org"}
    again = (await _ws(client, "message/options"))["result"]["matrix"][0]
    assert again["zuletzt"] == "!team:example.org" and again["gesperrt"] is False


async def _card(m, uid: str) -> tuple[str, dict]:
    """Nächste offene Karte; die Frage „Zugang in diesem Chat verwenden?“ wird vorher einmal erlaubt."""
    for _ in range(300):
        await asyncio.sleep(0.02)
        for pid, (_u, _f, info) in list(m.permissions.items()):
            if info.get("cred") and not info.get("editable"):
                m.answer_permission(uid, pid, "once")
            else:
                return pid, info
    raise AssertionError("keine Karte")


def _call(name: str, args: dict, cid: str = "t1") -> dict:
    return {"id": cid, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


async def test_edit_on_the_permission_card_sends_once_with_the_changed_text(hass, llmitmir, hass_ws_client,
                                                                            hass_admin_user, monkeypatch):
    """Karte „LLMitMir möchte: Mail senden“ → „Bearbeiten“ → Popup sendet: Antwort „edit“, das Werkzeug sendet einmal."""
    from custom_components.llmitmir.agent import Run, ToolContext
    from custom_components.llmitmir.tools import mail as ML

    m = llmitmir["manager"]
    uid = hass_admin_user.id
    await _creds(m, uid)
    sent: list[dict] = []

    async def fake_deliver(ctx, acc, a, files):
        sent.append(a)
        return {"ok": True, "an": a["an"], "betreff": a["betreff"]}

    monkeypatch.setattr(ML, "deliver", fake_deliver)
    st = await m.user_store(uid)
    client = await hass_ws_client(hass)
    for tools, cid in ((["web", "files", "skills", "ha", "mail"], "w1"), (["web", "files"], "g1")):  # Schreib- und Gruppenkarte
        chat = {"id": f"ec-{cid}", "kind": "chat", "model": MODEL, "title": "Planung", "messages": [], "tools": tools}
        ctx = ToolContext(m, hass_admin_user, st, chat, Run(id=f"r-{cid}", user_id=uid, chat_id=chat["id"], kind="chat"), None)
        draft = "Sehr geehrte Frau Muster, gerne bestätige ich den Termin am Montag um zehn Uhr. Mit freundlichen Grüßen"
        job = asyncio.create_task(ctx.execute(_call("mail_send", {"zugang": "Testpostfach", "an": "kim@example.org",
                                                                   "betreff": "Termin", "text": draft}, cid)))
        pid, info = await _card(m, uid)
        assert info["editable"] == {"channel": "mail", "zugang": "Testpostfach", "an": "kim@example.org", "cc": "",
                                    "bcc": "", "betreff": "Termin", "text": draft}
        ans = await _ws(client, "permission/answer", permission_id=pid, decision="edit", draft=draft,
                        edit={"an": "kim@example.org", "betreff": "Termin Montag", "text": "Hi Kim, Montag 10 passt!",
                              "zugang": "Nextcloud"})
        assert ans["success"] and ans["result"]["ok"], ans
        res = await job
        assert res["status"] == "ok" and res["args"]["text"] == "Hi Kim, Montag 10 passt!"
        assert "Gesendet wurde genau das" in res["content"] and "Hi Kim, Montag 10 passt!" in res["content"]
    assert [s["text"] for s in sent] == ["Hi Kim, Montag 10 passt!"] * 2      # genau einmal je Karte
    assert all(s["zugang"] == "Testpostfach" and s["betreff"] == "Termin Montag" for s in sent)  # Zugang bleibt


async def test_edit_is_refused_on_other_cards(hass, llmitmir, hass_ws_client, hass_admin_user):
    from custom_components.llmitmir.agent import Run, ToolContext

    m = llmitmir["manager"]
    uid = hass_admin_user.id
    st = await m.user_store(uid)
    chat = {"id": "ec-h", "kind": "chat", "model": MODEL, "title": "x", "messages": [], "tools": ["web", "files"]}
    ctx = ToolContext(m, hass_admin_user, st, chat, Run(id="r-h", user_id=uid, chat_id="ec-h", kind="chat"), None)
    job = asyncio.create_task(ctx.execute(_call("http_request", {"methode": "POST", "url": "https://api.example.org/x"})))
    for _ in range(100):
        await asyncio.sleep(0.02)
        if m.permissions:
            break
    (pid, (_u, _f, info)), = m.permissions.items()
    assert "editable" not in info
    client = await hass_ws_client(hass)
    ans = await _ws(client, "permission/answer", permission_id=pid, decision="edit", edit={"text": "x"})
    assert ans["success"] and ans["result"]["ok"] is False and pid in m.permissions   # Karte bleibt offen
    assert m.answer_permission(uid, pid, "deny")
    assert (await job)["status"] == "denied"

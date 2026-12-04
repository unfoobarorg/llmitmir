"""Nachrichten generieren (messages.py) – ohne Home Assistant."""
from __future__ import annotations

import pytest
from _lm import load

MS = load("messages")


def test_channels_only_where_available():
    assert [c["id"] for c in MS.channels({"mail"})] == ["mail"]
    assert MS.channels(set()) == []


def test_clean_context_limits_and_reply():
    ctx = MS.clean_context({"art": "mail", "titel": "Frage", "text": "x" * 20000, "an": "kim@example.org",
                            "antwort_auf": {"uid": "42", "zugang": "Mail"}, "chat_id": "c1"})
    assert ctx["art"] == "mail" and len(ctx["text"]) == MS.MAX_CONTEXT and ctx["bezug"] == "Frage"
    assert ctx["antwort_auf"] == {"uid": "42", "ordner": "INBOX", "zugang": "Mail"} and ctx["chat_id"] == "c1"
    assert MS.clean_context({"art": "boese"})["art"] == "frei" and "antwort_auf" not in MS.clean_context(None)


def test_reply_subject_and_reference():
    assert MS.reply_subject("Termin") == "Re: Termin" and MS.reply_subject("AW: Termin") == "AW: Termin"
    assert MS.reply_subject("") == ""
    assert MS.reference_line({"bezug": "Projekt X"}) == "Betrifft: Projekt X" and MS.reference_line({}) == ""


def test_generate_messages_puts_style_context_and_task():
    msgs = MS.generate_messages("mail", {"art": "chat", "text": "Ergebnis", "titel": "Chat", "bezug": "Chat"},
                                "Kurz zusammenfassen", profile="# Mein Schreibstil\n- Duzt", hinweise=["Kürzt Grüße"])
    system, user = msgs[0]["content"], msgs[1]["content"]
    assert "betreff" in system and "Mein Schreibstil" in system and "Kürzt Grüße" in system
    assert "Ergebnis" in user and "Betrifft: Chat" in user and user.endswith("Kurz zusammenfassen")
    no_ref = MS.generate_messages("mail", {"art": "chat", "bezug": "Chat"}, "x", with_reference=False)[1]["content"]
    assert "Betrifft" not in no_ref
    plain = MS.generate_messages("mail", {}, "", previous="Alter Entwurf")
    assert "Stil der Person" not in plain[0]["content"] and "Alter Entwurf" in plain[1]["content"]


def test_chat_history_only_text_newest_first_and_limited():
    msgs = [{"role": "user", "content": "Erste Frage"}, {"role": "tool", "content": "geheimes Werkzeugergebnis"},
            {"role": "assistant", "content": "<think>intern</think>Antwort eins"},
            {"role": "user", "content": [{"type": "text", "text": "Mit Bild"}, {"type": "image_url", "image_url": {}}]},
            {"role": "assistant", "content": ""}, "kaputt"]
    h = MS.chat_history(msgs)
    assert h == "Person: Erste Frage\n\nAntwort: Antwort eins\n\nPerson: Mit Bild"
    assert "Werkzeug" not in h and "intern" not in h
    long = [{"role": "user", "content": "alt " * 1000}, {"role": "assistant", "content": "neu " * 100}]
    cut = MS.chat_history(long, limit=1000)
    assert len(cut) <= 1000 and cut.endswith("neu") and "…" in cut
    assert MS.chat_history(None) == "" and MS.chat_history([]) == ""


def test_generate_messages_uses_history_as_background():
    user = MS.generate_messages("mail", {"art": "chat"}, "kürzer", previous="Entwurf", history="Person: Termin Montag")[1]["content"]
    assert "Verlauf des Chats" in user and "Termin Montag" in user and user.endswith("kürzer")
    assert "Verlauf" not in MS.generate_messages("mail", {}, "x")[1]["content"]


def test_generate_messages_with_signature_writes_no_greeting():
    # Rückmeldung 04.12.2026: Gruß des Modells und Signatur standen doppelt untereinander.
    sig = MS.generate_messages("mail", {}, "x", signature=True)
    system = sig[0]["content"]
    assert "Signatur der Person ist vorhanden" in system and "keine Grußformel" in system
    assert "keinen Namen und keine Unterschrift" in system
    assert "Jo Beispiel" not in system + sig[1]["content"]          # der Text der Signatur geht nie ans Modell
    plain = MS.generate_messages("mail", {}, "x")[0]["content"]
    assert "Signatur" not in plain and "keine Grußformel" not in plain
    chat = MS.generate_messages("matrix", {}, "x", signature=True)[0]["content"]
    assert "Signatur" not in chat                                  # Signaturen nur bei E-Mail
    for msgs in (sig, MS.generate_messages("mail", {}, "x"), MS.generate_messages("matrix", {}, "x")):
        rule = msgs[0]["content"]
        assert "Nie Platzhalter für Namen wie [Name] oder [Vorname]" in rule and "neutral" in rule


def test_parse_draft_json_and_fallback():
    assert MS.parse_draft('{"betreff": "Hallo", "text": "Text"}') == {"betreff": "Hallo", "text": "Text"}
    assert MS.parse_draft("Betreff: Termin\nHallo Kim,\nja.") == {"betreff": "Termin", "text": "Hallo Kim,\nja."}
    assert MS.parse_draft("Nur Text") == {"betreff": "", "text": "Nur Text"}


def test_addresses():
    assert MS.split_addrs("a@x.de, Kim <b@y.de>; c@z.de\n") == ["a@x.de", "b@y.de", "c@z.de"]
    assert MS.check_addrs("a@x.de", required=True) == ["a@x.de"]
    assert MS.check_addrs("") == []
    with pytest.raises(ValueError):
        MS.check_addrs("", required=True)
    with pytest.raises(ValueError, match="kaputt"):
        MS.check_addrs("a@x.de, kaputt")


def test_recent_recipients_and_suggestions():
    recent = MS.remember_recipients(["b@y.de", "a@x.de"], ["A@x.de", "c@z.de"])
    assert recent == ["A@x.de", "c@z.de", "b@y.de"]
    assert len(MS.remember_recipients([f"{i}@x.de" for i in range(30)], ["n@x.de"])) == MS.MAX_RECENT
    assert MS.suggestions({"an": "Kim <kim@example.org>"}, ["b@y.de"]) == ["kim@example.org", "b@y.de"]


def test_admin_switches_default_on():
    assert MS.clean_config(None) == {"enabled": True, "style": True}
    assert MS.clean_config({"enabled": False, "style": "x"}) == {"enabled": False, "style": True}


def test_matrix_accounts_only_released_rooms_and_lock_state():
    creds = [{"id": "k9", "name": "GWDG Matrix", "type": "matrix",
              "rooms": [{"id": "!b:x", "name": "Team"}, {"id": "!a:x", "name": "alt", "left": True}, "kaputt"]},
             {"id": "k8", "name": "Nur lesen", "type": "matrix", "readonly": True, "rooms": [{"id": "!c:x"}]},
             {"id": "k1", "name": "Mail", "type": "imap"}]
    accs = MS.matrix_accounts(creds, lambda cid: cid == "k9", {"k9": "!b:x"})
    assert [a["name"] for a in accs] == ["GWDG Matrix"]
    assert accs[0]["raeume"] == [{"id": "!b:x", "name": "Team"}] and accs[0]["zuletzt"] == "!b:x" and not accs[0]["gesperrt"]
    assert MS.matrix_accounts(creds, lambda cid: False)[0]["gesperrt"] is True
    assert MS.check_room(accs[0], "!b:x")["name"] == "Team"
    with pytest.raises(ValueError, match="nicht freigegeben"):
        MS.check_room(accs[0], "!a:x")   # verlassen
    with pytest.raises(ValueError):
        MS.check_room(None, "!b:x")
    assert MS.remember_room({"k1": "!z"}, "k9", "!b:x") == {"k1": "!z", "k9": "!b:x"}
    assert [c["id"] for c in MS.channels({"mail", "matrix"})] == ["mail", "matrix"]
    assert MS.CHANNELS["matrix"]["betreff"] is False


def test_edit_form_and_apply_edit_for_permission_cards():
    args = {"zugang": "Mail", "an": "kim@example.org", "betreff": "Termin", "text": "Hallo", "antwort_auf": {"uid": "4"}}
    form = MS.edit_form("mail_send", args)
    assert form == {"channel": "mail", "zugang": "Mail", "an": "kim@example.org", "cc": "", "bcc": "", "betreff": "Termin",
                    "text": "Hallo", "antwort_auf": True}
    # Anhänge (ADR 0020): fest im Popup, gehen unverändert mit; ohne Text reicht ein Anhang
    with_files = {**args, "anhaenge": ["a.pdf", "", "b.png"]}
    assert MS.edit_form("mail_send", with_files)["anhaenge"] == ["a.pdf", "b.png"]
    sent = MS.apply_edit("mail_send", with_files, {"text": "", "anhaenge": []})
    assert sent["anhaenge"] == ["a.pdf", "", "b.png"] and sent["text"] == ""
    assert MS.edit_form("http_request", args) is None
    assert MS.edit_form("matrix_send", {"zugang": "GWDG Matrix", "raum": "Team", "text": "Hi"}) == {
        "channel": "matrix", "zugang": "GWDG Matrix", "raum": "Team", "text": "Hi"}
    new = MS.apply_edit("mail_send", args, {"text": "Hallo Kim!", "betreff": "Re: Termin", "zugang": "Anderer"})
    assert new["text"] == "Hallo Kim!" and new["zugang"] == "Mail" and new["antwort_auf"] == {"uid": "4"}  # Zugang bleibt
    with pytest.raises(ValueError):
        MS.apply_edit("mail_send", args, {"an": "kaputt"})
    with pytest.raises(ValueError):
        MS.apply_edit("mail_send", args, {"text": " "})
    with pytest.raises(ValueError):
        MS.apply_edit("http_request", args, {"text": "x"})
    with pytest.raises(ValueError):
        MS.apply_edit("matrix_send", {"zugang": "M", "raum": "!a", "text": "x"}, {"raum": ""})
    note = MS.edit_note("mail_send", args, new)
    assert "bearbeitet (Betreff, Text)" in note and "Text: Hallo Kim!" in note
    assert "unverändert" in MS.edit_note("mail_send", args, dict(args))


def test_send_tools_go_only_through_the_popup():
    """ADR 0020: Sendewerkzeuge nur über das Popup – an ihrer Karte gibt es kein Erlauben/Immer erlauben."""
    assert MS.SEND_TOOLS == {"mail_send", "matrix_send"}
    assert MS.popup_only("mail_send") and MS.popup_only("matrix_send") and not MS.popup_only("mail_change")
    assert set(MS.POPUP_ANSWERS) == {"edit", "deny", "skip"}
    assert "mail_send" in MS.SEND_PROMPT and "nicht in den Chat" in MS.SEND_PROMPT
    assert MS.attachments({"anhaenge": "a.pdf"}) == [] and MS.attachments({"anhaenge": ["x"] * 30}) == ["x"] * 20


def test_signatures_clean_defaults_and_append():
    ids = iter(["n1", "n2"])
    sigs = MS.clean_signatures([{"id": "a", "name": "  Dienst ", "text": "Jo Beispiel\r\nTel. 0000\n\n"},
                                {"id": "a", "name": "Doppelt", "text": "x"}, {"name": "", "text": "ohne Namen"},
                                {"id": "../böse", "name": "Privat", "text": "Jo"}, {"name": "Leer", "text": "  "}, "kaputt"],
                               lambda: next(ids))
    assert sigs == [{"id": "a", "name": "Dienst", "text": "Jo Beispiel\nTel. 0000"}, {"id": "n1", "name": "Doppelt", "text": "x"},
                    {"id": "n2", "name": "Privat", "text": "Jo"}]
    assert MS.clean_signatures([{"name": "x", "text": "y"}]) == []          # ohne ID-Vergabe nur mit gültiger ID
    many = MS.clean_signatures([{"id": f"s{i}", "name": "n", "text": "t"} for i in range(30)])
    assert len(many) == MS.MAX_SIGNATURES
    d = MS.clean_signature_defaults({"Dienstpostfach": "a", "Alt": "weg", "X": 3}, sigs)
    assert d == {"Dienstpostfach": "a"}
    assert MS.signature_for(sigs, d, "dienstpostfach") == "a" and MS.signature_for(sigs, d, "Privat") == ""
    assert MS.with_signature("Hallo Kim,\n\nja.\n", "Jo\nTel") == "Hallo Kim,\n\nja.\n\nJo\nTel"
    assert MS.with_signature("Hallo\n\nJo\nTel", "Jo\nTel") == "Hallo\n\nJo\nTel"
    assert MS.with_signature("Hallo", "") == "Hallo" and MS.with_signature("", "Jo") == "Jo"

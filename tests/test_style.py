"""Schreibstil lernen (styleprofile.py) – ohne Home Assistant."""
from __future__ import annotations

from _lm import load

SP = load("styleprofile")

MAIL = """Hallo Kim,

danke dir für die schnelle Rückmeldung! Ich schau mir das morgen an und melde mich.

Viele Grüße
Jo

--
Jo Beispiel | Musterfirma | Tel. +49 551 123456

Am 20.11.2026 um 10:12 schrieb Kim Muster <kim@example.org>:
> Kannst du bitte die Tabelle prüfen?
"""


def test_strip_mail_keeps_only_own_text():
    out = SP.strip_mail(MAIL)
    assert "schau mir das morgen an" in out and "Viele Grüße" in out
    assert "Tabelle" not in out and "Musterfirma" not in out and "schrieb" not in out
    assert SP.strip_mail("Kurz und gut.\n\nGesendet von meinem iPhone") == "Kurz und gut."
    outlook = "Passt so.\n\nVon: Kim Muster\nGesendet: Montag, 23. November 2026 09:00\nAn: Jo\nBetreff: X\n\nAlter Text"
    assert SP.strip_mail(outlook) == "Passt so."
    assert SP.strip_mail("Danke!\n-----Ursprüngliche Nachricht-----\nVon: x") == "Danke!"


def test_scrub_replaces_contact_data():
    t = SP.scrub("Schreib an kim@example.org oder ruf +49 (551) 12 34 56 an, Infos unter https://example.org/x, "
                 "IBAN DE89 3704 0044 0532 0130 00.")
    assert "kim@" not in t and "12 34 56" not in t and "example.org/x" not in t and "3704" not in t
    assert "[E-Mail]" in t and "[Telefon]" in t and "[Link]" in t and "[IBAN]" in t
    assert SP.scrub("Am 23.11.2026 um 10 Uhr") == "Am 23.11.2026 um 10 Uhr"  # Datum bleibt


def test_classify_by_source_and_tone():
    assert SP.classify("Sehr geehrte Frau Muster, anbei die Unterlagen. Mit freundlichen Grüßen", "mail") == SP.FORMAL
    assert SP.classify("Hi Kim, danke dir, passt so! LG", "mail") == SP.COLLEAGUE
    assert SP.classify("irgendwas", "chat") == SP.CHAT
    assert SP.classify("egal", "nextcloud") == SP.DOC
    assert SP.classify("ok, mach ich gleich", "text") == SP.CHAT
    assert SP.classify("Dieses Kapitel beschreibt den Aufbau. " * 60, "text") == SP.DOC


def test_prepare_drops_short_and_duplicate_texts():
    items = [{"text": MAIL, "quelle": "mail"}, {"text": MAIL, "quelle": "mail"}, {"text": "ok", "quelle": "text"},
             {"text": "x" * 9000, "quelle": "datei"}]
    out = SP.prepare(items)
    assert len(out) == 2
    assert out[0]["art"] == SP.COLLEAGUE and "kim@" not in out[0]["text"]
    assert out[1]["art"] == SP.DOC and len(out[1]["text"]) == SP.MAX_ITEM_CHARS


def test_batches_split_by_kind_and_respect_the_limit():
    samples = [{"art": SP.FORMAL, "text": "a" * 100} for _ in range(5)] + [{"art": SP.CHAT, "text": "b" * 100}]
    plan = SP.batches(samples, limit=250)
    assert [k for k, _ in plan] == [SP.FORMAL, SP.CHAT, SP.FORMAL, SP.FORMAL]
    assert all(sum(len(t) for t in texts) <= 250 for _k, texts in plan)
    st = SP.stats(samples)
    assert st["texte"] == 6 and st["modellaufrufe"] >= 3 and st["token_geschaetzt"] > 0
    assert SP.stats([])["modellaufrufe"] == 0


def test_batches_cap_keeps_every_kind():
    samples = [{"art": k, "text": "x" * 1000} for k in SP.KINDS for _ in range(200)]
    plan = SP.batches(samples, limit=1000)
    assert len(plan) == SP.MAX_BATCHES and {k for k, _ in plan} == set(SP.KINDS)
    big = [{"art": k, "text": "x" * 4000} for k in SP.KINDS for _ in range(200)]
    st = SP.stats(big)
    assert 0 < st["genutzt"] < len(big) and st["genutzt"] + st["ausgelassen"] == len(big)


def test_parse_json_tolerates_fences_and_text():
    assert SP.parse_json('Hier: ```json\n{"a": [1, "}"]}\n```') == {"a": [1, "}"]}
    assert SP.parse_json('Klar! {"regeln": ["x"]} Fertig.') == {"regeln": ["x"]}
    assert SP.parse_json("kein json") == {} and SP.parse_json("{kaputt") == {}


def test_clean_profile_limits_and_scrubs():
    raw = {"allgemein": ["Duzt im Team", "Duzt im Team", ""],
           "abschnitte": {"foermlich": {"regeln": ["Siezt"], "beispiele": [f"Bsp {i} an kim@example.org" for i in range(9)]},
                          "unbekannt": {"regeln": ["weg"]}, "chat": {"regeln": [], "beispiele": []}}}
    p = SP.clean_profile(raw)
    assert p["allgemein"] == ["Duzt im Team"]
    assert list(p["abschnitte"]) == ["foermlich"]
    ex = p["abschnitte"]["foermlich"]["beispiele"]
    assert len(ex) == SP.MAX_EXAMPLES and all("kim@" not in e for e in ex)
    assert SP.empty(SP.clean_profile({})) and SP.clean_profile("Unsinn") == {"allgemein": [], "abschnitte": {}}


def test_render_and_skill_record_are_internal_only():
    p = SP.clean_profile({"allgemein": ["Kurze Sätze"], "abschnitte": {"chat": {"regeln": ["Ohne Gruß"], "beispiele": ["Passt, danke!"]}}})
    body = SP.render(p)
    assert body.startswith("# Mein Schreibstil") and "## Allgemein\n- Kurze Sätze" in body
    assert "## Kurz (Chat)" in body and "> Passt, danke!" in body
    rec = SP.skill_record(p, None)
    assert rec["internal_only"] is True and rec[SP.MARK] is True and rec["name"] == SP.PROFILE_NAME and rec["id"] is None
    old = {"id": "s1", "name": "Stil (alt)", "credentials": ["c1"]}
    assert SP.skill_record(p, old)["id"] == "s1" and SP.skill_record(p, old)["name"] == "Stil (alt)"
    assert SP.find_profile({"a": {"id": "a"}, "b": {"id": "b", SP.MARK: True}})["id"] == "b"
    assert SP.find_profile({}) is None


def test_prompts_forbid_content_and_include_hints():
    msgs = SP.batch_messages(SP.FORMAL, ["Text eins", "Text zwei"], hinweise="Ich sieze Kunden")
    assert "nie das WAS" in msgs[0]["content"] and "### Text 2" in msgs[1]["content"] and "sieze" in msgs[1]["content"]
    merged = SP.merge_messages([(SP.FORMAL, {"regeln": ["Siezt"]})], beobachtungen=["Kürzt Grüße"])
    assert "Kürzt Grüße" in merged[1]["content"]
    assert "Aufgaben" in SP.samples_messages({"allgemein": ["x"], "abschnitte": {}})[1]["content"]
    assert SP.clean_samples({"probetexte": [{"aufgabe": "A", "text": "Mail an kim@example.org"}, {"text": ""}]}) == [
        {"aufgabe": "A", "text": "Mail an [E-Mail]"}]


def test_strong_change_and_observations():
    draft = "Sehr geehrte Frau Muster, vielen Dank für Ihre Nachricht. Gerne komme ich am Montag vorbei."
    assert not SP.strong_change(draft, draft) and not SP.strong_change(draft, draft.replace("Gerne", "Gern"))
    assert SP.strong_change(draft, "Hi, passt, bin Montag da.")
    assert not SP.strong_change("kurz", "ganz anders")
    assert SP.clean_observation("-") is None and SP.clean_observation(" „Kürzt die Grußformel“ ") == "Kürzt die Grußformel"
    obs = SP.add_observation([], "Kürzt die Grußformel", ts=1.0)
    obs = SP.add_observation(obs, "kürzt die grußformel", ts=2.0)
    assert len(obs) == 1 and obs[0]["anzahl"] == 2 and obs[0]["ts"] == 2.0
    for i in range(8):
        obs = SP.add_observation(obs, f"Regel {i}")
    assert SP.suggest_due(obs) and not SP.suggest_due(obs[:3])
    assert SP.remove_observation(obs, obs[0]["id"])[0]["id"] != obs[0]["id"]
    assert SP.observations({SP.OBS_KEY: [{"text": "a"}, {"x": 1}, "y"]}) == [{"text": "a"}]


def test_learning_is_on_by_default():
    assert SP.learn_enabled({}) and SP.learn_enabled({"style_learn": True}) and not SP.learn_enabled({"style_learn": False})


def test_own_matrix_texts_and_short_chat_messages():
    me, other = "@jo:example.org", "@kim:example.org"
    evs = [{"type": "m.room.message", "sender": me, "content": {"msgtype": "m.text", "body": "Passt, bin dabei!"}},
           {"type": "m.room.message", "sender": other, "content": {"msgtype": "m.text", "body": "Fremder Text"}},
           {"type": "m.room.message", "sender": me, "content": {"msgtype": "m.text", "body": "> <@kim> Frage?\n\nJa, mach ich."}},
           {"type": "m.room.message", "sender": me, "content": {"msgtype": "m.text", "body": "* korrigiert",
                                                                 "m.relates_to": {"rel_type": "m.replace"}}},
           {"type": "m.room.message", "sender": me, "content": {"msgtype": "m.image", "body": "bild.png"}},
           {"type": "m.room.encrypted", "sender": me, "content": {}}]
    assert SP.own_matrix_texts(evs, me) == ["Passt, bin dabei!", "Ja, mach ich."]
    out = SP.prepare([{"text": "Passt, bin dabei!", "quelle": "matrix"}, {"text": "ok", "quelle": "matrix"}])
    assert [s["art"] for s in out] == [SP.CHAT]  # kurze Chatnachricht zählt, „ok“ nicht

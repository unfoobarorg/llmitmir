"""Chat-Titel vom Modell (chattitle.py): Wer schreibt den Titel, und woran orientiert er sich (Rückmeldung 04.12.2026)."""
from __future__ import annotations

from _lm import load

CT = load("chattitle")


def _ext(m: str) -> bool:
    return m.startswith("deepseek/") or m.startswith("gemini/")


def test_external_chats_get_a_model_title_too():
    """Vorher: Standardmodell extern (z. B. nur DeepSeek) → nie ein Titel, nur der abgeschnittene Textanfang."""
    assert CT.pick_models("saia/klein", "deepseek/v4", _ext, external_ok=True) == ["saia/klein", "deepseek/v4"]
    assert CT.pick_models("deepseek/flash", "deepseek/v4", _ext, external_ok=True) == ["deepseek/flash", "deepseek/v4"]
    assert CT.pick_models("", "gemini/flash", _ext, external_ok=True) == ["gemini/flash"]
    # gesperrter oder rein interner Chat: nie extern
    assert CT.pick_models("deepseek/flash", "saia/gross", _ext, external_ok=False) == ["saia/gross"]
    assert CT.pick_models("deepseek/flash", "deepseek/v4", _ext, external_ok=False) == []
    assert CT.pick_models("saia/klein", "saia/klein", _ext, external_ok=False) == ["saia/klein"]


def test_similar_titles_prefer_the_project_then_the_newest():
    chats = {
        "c1": {"id": "c1", "title": "Neu", "kind": "chat", "updated": "2026-12-04T10:00"},
        "c2": {"id": "c2", "title": "Umzug Berlin – Kisten", "kind": "chat", "project_id": "p", "updated": "2026-11-01"},
        "c3": {"id": "c3", "title": "Heizung Wohnzimmer", "kind": "chat", "updated": "2026-12-03"},
        "c4": {"id": "c4", "title": "Teil", "kind": "chat", "parent_id": "c3", "updated": "2026-12-04"},
        "c5": {"id": "c5", "title": "Lauf", "kind": "chat", "task_id": "t", "updated": "2026-12-04"},
        "c6": {"id": "c6", "title": "Repo aufräumen", "kind": "code", "updated": "2026-12-04"},
        "c7": {"id": "c7", "title": CT.FALLBACK, "kind": "chat", "updated": "2026-12-04"},
        "c8": {"id": "c8", "title": "Steuer 2025", "kind": "chat", "updated": "2026-12-02"},
    }
    for c in chats.values():  # wie im Index (storage.chat_summary): Anzahl statt Nachrichten, selbst benannt
        c.update(title_auto=False, messages=3)
    me = {"id": "c1", "kind": "chat", "project_id": "p"}
    assert CT.similar_titles(chats, me) == ["Umzug Berlin – Kisten", "Heizung Wohnzimmer", "Steuer 2025"]
    assert CT.similar_titles(chats, {"id": "c1"}, limit=2) == ["Heizung Wohnzimmer", "Steuer 2025"]
    assert CT.similar_titles(chats, {"id": "x", "kind": "code"}) == ["Repo aufräumen"]


def test_request_shows_other_titles_only_when_given():
    chat = {"messages": [{"role": "user", "content": "Wie packe ich Bücher für den Umzug?"},
                         {"role": "assistant", "content": "In kleine Kisten."}]}
    with_others = CT.request(chat, None, ["Umzug Berlin – Kisten", "Heizung Wohnzimmer"])
    assert "Titel anderer Chats:\n- Umzug Berlin – Kisten\n- Heizung Wohnzimmer" in with_others[1]["content"]
    assert "denselben Anfang" in with_others[0]["content"] and "nie genau" in with_others[0]["content"]
    plain = CT.request(chat)
    assert "anderer Chats" not in plain[1]["content"] and "denselben Anfang" not in plain[0]["content"]
    assert plain[1]["content"].startswith("Verlauf:\nPerson: Wie packe ich")


def test_clean_skips_preamble_and_meta():
    """Rückmeldung 21.12.2026 („immer noch nicht gut“): Vorspann, Aufzählung, Emojis und Beschreibungen des Gesprächs
    wurden bisher als Titel übernommen."""
    assert CT.clean("Hier ist ein passender Titel:\n\nHeizungsautomation Wohnzimmer") == "Heizungsautomation Wohnzimmer"
    assert CT.clean("Hier ist ein Titel: „Kündigung Fitnessstudio“.") == "Kündigung Fitnessstudio"
    assert CT.clean("Klar!\nPython: CSV nach Excel") == "Python: CSV nach Excel"
    assert CT.clean("1. **Garzeit Truthahn 5 kg** 🦃") == "Garzeit Truthahn 5 kg"
    assert CT.clean("Titel auf Deutsch: Südtirol mit Kindern") == "Südtirol mit Kindern"
    assert CT.clean("Title in English: Brandenburg Gate history") == "Brandenburg Gate history"
    assert CT.clean("Steuererklärung 2025 (3 Wörter)") == "Steuererklärung 2025"
    assert CT.clean("<think>hm, worum geht es</think>\nZigbee-Stick einrichten") == "Zigbee-Stick einrichten"
    assert CT.clean("worum geht es</think>Zigbee-Stick einrichten") == "Zigbee-Stick einrichten"
    assert CT.clean("<think>abgebrochen mitten im Denken") == ""
    assert CT.clean("Frage zu Zigbee") == "Zigbee"
    assert CT.clean("wohnzimmerlicht geht abends nicht an") == "Wohnzimmerlicht geht abends nicht an"
    assert CT.clean("iPhone Backup") == "iPhone Backup"
    # kein Titel: Beschreibung, Satz, Gattung, leer
    for bad in ("Die Person möchte ihr Fitnessstudio kündigen", "Der Nutzer fragt nach Zigbee", "Neuer Chat",
                "Allgemeine Frage", "Hilfe", "Ich habe eine Frage zu meiner Heizung im Wohnzimmer und dem Thermostat",
                "", "   ", None, "Klar!"):
        assert CT.clean(bad) == "", bad


def test_clean_cuts_at_word_boundary_without_dangling_words():
    t = CT.clean("Automatisierung Rollläden Schlafzimmer nach Sonnenstand und")
    assert len(t) <= CT.MAX_CHARS and not t.endswith(("…", " und", " nach")), t
    assert t == "Automatisierung Rollläden Schlafzimmer nach Sonnenstand"[: len(t)]


def test_provisional_drops_dictation_fillers():
    """Der vorläufige Titel bleibt stehen, wenn kein Modell antwortet – er darf nicht mit „Ja also ähm“ anfangen."""
    assert CT.provisional("ja also ähm kannst du mir mal sagen wie ich den zigbee stick einrichte") == \
        "Wie ich den zigbee stick einrichte"
    assert CT.provisional("Hallo! Kannst du mir bitte helfen, eine Kündigung zu schreiben?") == \
        "Eine Kündigung zu schreiben"
    assert CT.provisional("Hilf mir mal bei der Steuererklärung") == "Steuererklärung"
    assert CT.provisional("Hallo!") == "Hallo"
    assert CT.provisional("") == CT.FALLBACK
    long = CT.provisional("ich möchte im juli mit den kindern nach südtirol fahren und suche ideen für ausflüge "
                          "bei regen und sonne")
    assert long.endswith("…") and len(long) <= 49 and long.startswith("Im juli mit den kindern")
    assert not long[:-1].endswith((" und", " bei", " für"))


def test_legacy_chats_still_count_as_auto():
    """Ältere Chats ohne ``title_auto`` mit dem Titel nach alter Regel werden weiter erkannt."""
    text = "kannst du mir sagen, wie spät es in Tokio ist und ob da gerade Nacht ist, ich will anrufen"
    old = CT._legacy_provisional(text)
    assert old != CT.provisional(text)
    chat = {"title": old, "messages": [{"role": "user", "content": text}]}
    assert CT.is_auto(chat)
    assert not CT.is_auto(dict(chat, title="Anruf Tokio"))


def test_settle_retries_then_gives_up_and_never_touches_renamed():
    chat = {"title": "Ja also", "title_auto": True,
            "messages": [{"role": "user", "content": "x"}, {"role": "assistant", "content": "y"}]}
    assert CT.wanted(chat, "done")
    assert not CT.settle(chat, 1, "")  # unbrauchbar: Stufe bleibt offen
    assert chat["title"] == "Ja also" and CT.wanted(chat, "done")
    assert not CT.settle(chat, 1, "")  # zweiter Fehlschlag: aufgeben bis zur nächsten Stufe
    assert not CT.wanted(chat, "done") and "title_miss" not in chat
    chat2 = {"title": "x", "title_auto": True, "title_miss": 1}
    assert CT.settle(chat2, 1, "Zigbee-Stick einrichten")
    assert chat2["title"] == "Zigbee-Stick einrichten" and chat2["title_gen"] == 1 and "title_miss" not in chat2
    # umbenannt: kein neuer Titel, auch nicht beim Nachschärfen
    renamed = dict(chat, title="Mein Name", title_auto=False, title_gen=0,
                   messages=[{"role": "user", "content": "a"}] * 4 + [{"role": "assistant", "content": "b"}])
    assert not CT.wanted(renamed, "done")


def test_similar_titles_skip_provisional_ones():
    """Vorläufige Titel (Textanfang) sind kein Vorbild – sonst ahmt das Modell sie nach."""
    chats = {
        "a": {"id": "a", "title": "Ja also kannst du mal schauen", "title_auto": True, "updated": "3"},
        "b": {"id": "b", "title": "Zigbee-Stick einrichten", "title_auto": True, "title_gen": 1, "updated": "2"},
        "c": {"id": "c", "title": "Mein Projekt", "title_auto": False, "updated": "1"},
        "d": {"id": "d", "title": "wie spät ist es", "updated": "0",
              "messages": [{"role": "user", "content": "wie spät ist es"}]},
    }
    assert CT.similar_titles(chats, {"id": "x"}) == ["Zigbee-Stick einrichten", "Mein Projekt"]


def test_request_has_examples_and_no_preamble_rule():
    sys_prompt = CT.request({"messages": [{"role": "user", "content": "hi"}]})[0]["content"]
    assert "Beispiele" in sys_prompt and "Schlecht:" in sys_prompt and "ohne Vorspann" in sys_prompt
    assert "diktierte" in sys_prompt


def test_similar_titles_read_the_index_not_full_chats():
    """Befund 21.12.2026 im lokalen HA: ``meta["chats"]`` hat ``messages`` als Anzahl – ``is_auto`` brach mit
    TypeError ab, und kein Chat bekam einen Modell-Titel."""
    index = {
        "a": {"id": "a", "title": "Zigbee-Stick einrichten", "title_auto": True, "title_gen": 1, "messages": 4, "updated": "5"},
        "b": {"id": "b", "title": "Mein Projekt", "title_auto": False, "title_gen": None, "messages": 2, "updated": "4"},
        "c": {"id": "c", "title": "Wie ich den zigbee stick…", "title_auto": True, "title_gen": None, "messages": 2,
              "updated": "3"},
        "d": {"id": "d", "title": "Alter Eintrag", "messages": 7, "updated": "2"},  # vor dieser Version gespeichert
        "e": {"id": "e", "title": "Unbekannt", "title_auto": None, "title_gen": None, "messages": 1, "updated": "1"},
    }
    assert CT.similar_titles(index, {"id": "x", "messages": []}) == ["Zigbee-Stick einrichten", "Mein Projekt"]


def test_index_entries_do_not_crash_the_title_logic():
    meta = {"id": "a", "title": "Heizung", "messages": 5}
    assert CT.is_auto(meta) is False and CT.stage(meta) == 0 and not CT.wanted(meta, "done")
    assert CT.is_auto({"id": "b", "title": "", "messages": 0}) is True
    assert "Verlauf:\n" in CT.request({"messages": 3})[1]["content"]

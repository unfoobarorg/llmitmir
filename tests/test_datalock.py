"""Chats mit internen Daten für externe Modelle sperren (datalock.py) – ohne Home Assistant."""
from __future__ import annotations

from _lm import load

DL = load("datalock")
SD = load("selfdoc")

CREDS = {"c1": {"id": "c1", "name": "Nextcloud"}, "c2": {"id": "c2", "name": "Wetter", "external": True}}
SKILLS = {"s1": {"id": "s1", "name": "Personalakte", "internal_only": True}, "s2": {"id": "s2", "name": "Stil"}}


def _tool(name: str, args: dict, status: str = "ok", **kw) -> dict:
    return {"role": "tool", "name": name, "args": args, "status": status, "content": "x", **kw}


def test_mark_is_permanent_and_deduplicated():
    chat: dict = {}
    assert not DL.locked(chat) and DL.summary(chat) is None
    assert DL.mark(chat, DL.KIND_CRED, "Nextcloud", 10.0)
    assert DL.locked(chat) and chat[DL.KEY]["since"] == 10.0
    assert not DL.mark(chat, DL.KIND_CRED, "Nextcloud", 20.0)  # derselbe Grund: keine Änderung
    assert DL.mark(chat, DL.KIND_SKILL, "Personalakte", 30.0)
    assert chat[DL.KEY]["since"] == 10.0 and [r["kind"] for r in DL.reasons(chat)] == ["cred", "skill"]
    assert DL.summary(chat) == {"since": 10.0, "reasons": DL.reasons(chat)}


def test_reasons_are_capped_but_the_mark_stays():
    chat: dict = {}
    for i in range(DL.MAX_REASONS + 5):
        DL.mark(chat, DL.KIND_CRED, f"Z{i}", float(i))
    assert len(DL.reasons(chat)) == DL.MAX_REASONS and DL.locked(chat)
    assert not DL.mark(chat, DL.KIND_CRED, "noch einer", 99.0)


def test_unknown_kind_is_rejected():
    try:
        DL.mark({}, "irgendwas", "x", 1.0)
    except ValueError:
        return
    raise AssertionError("ValueError erwartet")


def test_a_fresh_chat_is_free():
    chat = {DL.KEY: DL.fresh()}
    assert not DL.locked(chat) and DL.summary(chat) is None and DL.reasons(chat) == []


def test_subtask_marks_flow_to_the_main_chat():
    sub, root = {"title": "Teil 1"}, {}
    DL.mark(sub, DL.KIND_RULE, "Finanzen", 5.0)
    assert DL.merge(root, sub, 6.0) and DL.locked(root)
    assert DL.reasons(root)[0]["name"] == "Finanzen"
    assert not DL.merge(root, sub, 7.0)  # schon drin
    assert not DL.merge({}, {"title": "frei"}, 1.0)  # freie Teilaufgabe: nichts zu übernehmen


def test_a_subtask_is_locked_while_its_main_chat_is():
    root = {"title": "Haupt"}
    DL.mark(root, DL.KIND_CRED, "Nextcloud", 1.0)
    sub = {"parent_id": "r", DL.KEY: DL.fresh()}
    assert DL.effective(sub, root)[0]["name"] == "Nextcloud"
    assert DL.effective(sub, {"title": "frei"}) == []
    # auch die Zusammenfassung im Index genügt (chat_summary)
    assert DL.effective(sub, {DL.KEY: DL.summary(root)})


def test_policy_defaults_to_on():
    assert DL.enabled({}) and DL.enabled({"credentials_policy": {"allow_central": True}})
    assert not DL.enabled({"credentials_policy": {"lock_chats": False}})


def test_closed_credentials_by_recorded_id_survive_renaming_and_deleting():
    creds = {"c1": {"id": "c1", "name": "Cloud (umbenannt)"}, "c2": CREDS["c2"]}
    msg = _tool("dav_read", {"zugang": "Nextcloud"}, cred_ids=["c1"])
    assert [c["id"] for c in DL.closed_creds(msg, creds)] == ["c1"]
    # gelöscht: unbekannt, also gesperrt
    assert [c["id"] for c in DL.closed_creds(_tool("dav_read", {}, cred_ids=["weg"]), creds)] == ["weg"]
    # freigegebener Zugang zählt nicht
    assert DL.closed_creds(_tool("dav_read", {"zugang": "Wetter"}, cred_ids=["c2"]), creds) == []


def test_closed_credentials_from_names_and_placeholders_in_older_calls():
    assert [c["id"] for c in DL.closed_creds(_tool("dav_read", {"zugang": "nextcloud"}), CREDS)] == ["c1"]
    msg = _tool("http_request", {"url": "https://x", "headers": {"A": "{{cred:Nextcloud:password}}"}})
    assert [c["id"] for c in DL.closed_creds(msg, CREDS)] == ["c1"]
    assert DL.closed_creds(_tool("web_search", {"q": "x"}), CREDS) == []


def test_hits_only_for_successful_calls():
    assert DL.hits(_tool("dav_read", {"zugang": "Nextcloud"}, status="error"), CREDS, SKILLS) == []
    assert DL.hits(_tool("dav_read", {"zugang": "Nextcloud"}, status="denied"), CREDS, SKILLS) == []
    assert DL.hits({"role": "assistant", "content": "zugang Nextcloud"}, CREDS, SKILLS) == []
    assert DL.hits(_tool("dav_read", {"zugang": "Nextcloud"}), CREDS, SKILLS) == [("cred", "Nextcloud")]
    assert DL.hits(_tool("dav_read", {"zugang": "Wetter"}), CREDS, SKILLS) == []


def test_hits_for_data_rules_and_internal_skills():
    assert DL.hits(_tool("dav_read", {"zugang": "Wetter"}, ext_block="Finanzen"), CREDS, SKILLS) == [("rule", "Finanzen")]
    assert DL.hits(_tool("skill_load", {"name": "personalakte"}), CREDS, SKILLS) == [("skill", "Personalakte")]
    assert DL.hits(_tool("skill_file", {"name": "s1", "datei": "a.txt"}), CREDS, SKILLS) == [("skill", "Personalakte")]
    assert DL.hits(_tool("llmitmir_info", {"teil": "skill", "name": "Personalakte"}), CREDS, SKILLS) == [("skill", "Personalakte")]
    assert DL.hits(_tool("llmitmir_info", {"teil": "projekt", "name": "Personalakte"}), CREDS, SKILLS) == []
    assert DL.hits(_tool("skill_load", {"name": "Stil"}), CREDS, SKILLS) == []


def test_reading_a_skill_over_llmitmir_info_locks_like_it_is_found():
    """``llmitmir_info`` findet Skills auch über „skills“ und einen Teil des Namens – dann muss auch die Sperre greifen."""
    want = [("skill", "Personalakte")]
    for args in ({"teil": "skills", "name": "Personalakte"}, {"teil": " Skill ", "name": " personalakte "},
                 {"teil": "skill", "name": "akte"}, {"teil": "SKILLS", "name": "PERSONAL"}, {"teil": "skill", "name": "s1"}):
        assert SD.find({"skills": SKILLS}, args["teil"], args["name"])[1]["id"] == "s1", args
        assert DL.hits(_tool("llmitmir_info", args), CREDS, SKILLS) == want, args
    for args in ({}, {"teil": "skills"}, {"teil": "skills", "name": "Stil"}, {"teil": "projekte", "name": "akte"}):
        assert DL.hits(_tool("llmitmir_info", args), CREDS, SKILLS) == [], args
    assert DL.hits(_tool("skill_load", {"name": "akte"}), CREDS, SKILLS) == []  # skill_load kennt keine Teilnamen


def test_the_recorded_skill_id_decides():
    """Beim Aufruf festgehalten (``skill_ids``): übersteht Umbenennen und gleiche Namen, und rät nicht über Teilnamen."""
    skills = {"s1": {"id": "s1", "name": "Umbenannt", "internal_only": True}, "s2": SKILLS["s2"]}
    assert DL.hits(_tool("skill_load", {"name": "Personalakte"}, skill_ids=["s1"]), CREDS, skills) == [("skill", "Umbenannt")]
    assert DL.hits(_tool("llmitmir_info", {"teil": "skill", "name": "Umbenannt"}, skill_ids=["s2"]), CREDS, skills) == []


def test_ambiguous_old_calls_go_by_the_heading_of_the_result():
    skills = {"a": {"id": "a", "name": "Stil Presse"}, "b": {"id": "b", "name": "Stil Personal", "internal_only": True}}
    msg = _tool("llmitmir_info", {"teil": "skill", "name": "stil"})
    assert DL.hits(msg, CREDS, skills) == [("skill", "Stil Personal")]  # nicht zu erkennen: im Zweifel gesperrt
    assert DL.hits(dict(msg, content="# Skill: Stil Presse (aktiv)\n…"), CREDS, skills) == []
    assert DL.hits(dict(msg, content="# Skill: Stil Personal (aktiv)\n…"), CREDS, skills) == [("skill", "Stil Personal")]
    # zwei eigene Skills mit gleichem Namen, nur einer intern
    twins = {"a": {"id": "a", "name": "Plan"}, "b": {"id": "b", "name": "Plan", "internal_only": True}}
    assert DL.hits(_tool("skill_load", {"name": "Plan"}), CREDS, twins) == [("skill", "Plan")]


def test_chats_scanned_by_an_older_version_are_scanned_again_for_skills_only():
    info = _tool("llmitmir_info", {"teil": "skills", "name": "akte"})
    chat = {DL.KEY: {"scanned": 1}, "messages": [info]}
    assert not DL.scanned(chat)
    assert DL.scan(chat, CREDS, SKILLS, 3.0) and DL.reasons(chat) == [{"kind": "skill", "name": "Personalakte", "ts": 3.0}]
    assert DL.scanned(chat) and DL.scanned({DL.KEY: DL.fresh()}) and not DL.scanned({})
    # Zugänge wurden schon beim Aufruf bewertet: ein später gelöschter oder geschlossener sperrt nicht nachträglich
    chat = {DL.KEY: {"scanned": 1}, "messages": [_tool("dav_read", {"zugang": "Weg"}, cred_ids=["weg"])]}
    assert DL.scan(chat, CREDS, SKILLS, 3.0) and not DL.locked(chat) and chat[DL.KEY] == DL.fresh()


def test_old_histories_are_scanned_once():
    chat = {"messages": [{"role": "user", "content": "hallo"}, _tool("dav_read", {"zugang": "Nextcloud"})]}
    assert DL.scan(chat, CREDS, SKILLS, 3.0) and DL.locked(chat)
    assert not DL.scan(chat, CREDS, SKILLS, 4.0)  # markiert: nichts mehr zu tun
    free = {"messages": [_tool("dav_read", {"zugang": "Wetter"})]}
    assert DL.scan(free, CREDS, SKILLS, 3.0) and not DL.locked(free) and free[DL.KEY] == DL.fresh()
    assert not DL.scan(free, CREDS, SKILLS, 4.0)  # schon durchsucht
    # eine spätere Freigabe des Zugangs hebt die Markierung nicht auf
    DL.scan(chat, {"c1": dict(CREDS["c1"], external=True)}, SKILLS, 5.0)
    assert DL.locked(chat)


def test_plain_language_reason():
    rs = [{"kind": "cred", "name": "Nextcloud"}, {"kind": "skill", "name": "Personalakte"},
          {"kind": "rule", "name": "Finanzen"}, {"kind": "cred", "name": "Mail"}]
    text = DL.why(rs)
    assert "Zugang „Nextcloud“" in text and "Skill „Personalakte“" in text and "1 weitere" in text
    assert "neuen Chat" in text
    assert "Teilaufgabe" in DL.why([{"kind": "sub", "name": ""}])


def test_placeholder_names_are_found_as_they_are_resolved():
    """Platzhalter werden in den Texten selbst gesucht (wie beim Einsetzen), nicht in ihrer JSON-Form."""
    for value in ("{{cred:Nextcloud\t:password}}", "{{cred: nextcloud\n:password}}"):
        msg = _tool("http_request", {"url": "https://x.example/", "header": {"A": value}})
        assert DL.creds_in_args(msg["args"]) and [c["id"] for c in DL.closed_creds(msg, CREDS)] == ["c1"]
        assert DL.hits(msg, CREDS, SKILLS) == [(DL.KIND_CRED, "Nextcloud")]


def test_assigning_a_skill_to_a_connection_changes_nothing_about_the_lock():
    """ADR-0021: Die Zuordnung (Verbindung in der Zugangsliste des Skills) gibt keine Rechte und sperrt keinen Chat. Gesperrt wird
    weiter nur durch „Nur für interne Modelle“ am Skill und durch Aufrufe mit einem für externe Modelle geschlossenen Zugang."""
    skills = {"s1": {"id": "s1", "name": "Kontext", "credentials": ["c1"]},                       # an eine geschlossene Verbindung geordnet
              "s2": {"id": "s2", "name": "Intern", "credentials": ["c1"], "internal_only": True}}
    load_ctx = _tool("skill_load", {"name": "Kontext"})
    assert DL.hits(load_ctx, CREDS, skills) == []                                                  # Skill laden sperrt nicht
    assert DL.hits(_tool("skill_load", {"name": "Intern"}), CREDS, skills) == [(DL.KIND_SKILL, "Intern")]
    # ein Aufruf mit dem geschlossenen Zugang sperrt wie vorher, mit oder ohne Skill dazu
    assert DL.hits(_tool("dav_list", {"zugang": "Nextcloud"}), CREDS, skills) == [(DL.KIND_CRED, "Nextcloud")]
    plain = {"s1": {"id": "s1", "name": "Kontext"}}
    assert DL.hits(_tool("dav_list", {"zugang": "Nextcloud"}), CREDS, plain) == [(DL.KIND_CRED, "Nextcloud")]


def test_old_chats_with_a_pinned_internal_skill_are_marked_only_with_proof():
    """Fest geladene Skills (ADR-0022): Den Beleg liefert der gespeicherte Kontext der letzten Anfrage (ctxparts.snapshot)."""
    def chat(*skills, **kw):
        return {DL.KEY: {"scanned": 1}, "messages": [], "ctx": {"skills": list(skills)}, **kw}

    pinned = {"name": "Personalakte", "id": "s1", "source": "pinned"}
    c = chat(pinned)
    assert DL.scan(c, CREDS, SKILLS, 3.0) and DL.reasons(c) == [{"kind": "skill", "name": "Personalakte", "ts": 3.0}]
    never = chat(pinned)
    never.pop(DL.KEY)
    assert DL.scan(never, CREDS, SKILLS, 3.0) and DL.locked(never)  # auch beim ersten Durchsuchen
    # ausgewählt, aber kein Beleg, dass er im Prompt stand; nicht intern; aus dem Verlauf geladen (zählt über den Aufruf);
    # gelöscht; unlesbar
    for free in (chat(skills_loaded=["s1"]), chat({"name": "Stil", "id": "s2", "source": "pinned"}),
                 chat({"name": "Personalakte", "id": "s1", "source": "loaded"}),
                 chat({"name": "Weg", "id": None, "source": "pinned"}), chat("kaputt"), dict(chat(), ctx=None)):
        assert DL.scan(free, CREDS, SKILLS, 3.0) and not DL.locked(free), free

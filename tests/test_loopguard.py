"""Schleifenschutz (loopguard.py): gleiche Werkzeugaufrufe immer wieder – erst Hinweis, dann Abbruch."""
import json
import re

from _lm import BASE, load

LG = load("loopguard")
EN = json.loads((BASE / "locales" / "en.json").read_text(encoding="utf-8"))


def _call(name: str, **args) -> dict:
    return {"id": "x", "function": {"name": name, "arguments": json.dumps(args)}}


def test_same_call_in_a_row_warns_then_stops():
    g = LG.LoopGuard()
    call = _call("mail_list", ordner="GWDG-RFC", suche="Rechnung")
    verdicts = [g.check([call])[0] for _ in range(LG.STOP_AT)]
    assert verdicts == [LG.OK, LG.OK, LG.WARN, LG.WARN, LG.STOP]
    assert g.check([call])[1:] == ("mail_list", LG.STOP_AT + 1)


def test_order_of_keys_and_whitespace_do_not_matter():
    a = {"function": {"name": "mail_list", "arguments": '{"ordner": "A", "suche": "B"}'}}
    b = {"function": {"name": "mail_list", "arguments": '{"suche":"B","ordner":"A"}'}}
    assert LG.call_key(a) == LG.call_key(b)
    assert LG.call_key({"function": {"name": "x", "arguments": "kein json"}}) == ("x", "kein json")


def test_different_arguments_or_other_steps_reset_the_streak():
    g = LG.LoopGuard()
    for i in range(10):
        assert g.check([_call("mail_read", id=str(i))])[0] == LG.OK  # jede Mail einmal lesen ist normal
    g = LG.LoopGuard()
    same = _call("web_search", anfrage="Wetter")
    assert [g.check([same])[0], g.check([same])[0]] == [LG.OK, LG.OK]
    assert g.check([])[0] == LG.OK  # eine Antwort ohne Werkzeuge unterbricht die Folge
    assert g.check([same])[0] == LG.OK


def test_alternating_or_many_in_one_step_count_over_the_whole_run():
    g = LG.LoopGuard()
    a, b = _call("file_read", pfad="a.txt"), _call("file_read", pfad="b.txt")
    out = [g.check([x])[0] for x in [a, b] * LG.TOTAL_STOP]
    assert LG.WARN in out and out[-1] == LG.STOP and out.index(LG.STOP) == 2 * LG.TOTAL_STOP - 2
    g = LG.LoopGuard()
    assert g.check([a] * LG.TOTAL_STOP)[0] == LG.STOP  # zehnmal dasselbe in einem Schritt


def test_waiting_tools_have_more_room_and_side_notes_do_not_count():
    g = LG.LoopGuard()
    poll = _call("ha_states", filter="sensor.waschmaschine")
    assert [g.check([poll])[0] for _ in range(LG.POLL_WARN_AT - 1)] == [LG.OK] * (LG.POLL_WARN_AT - 1)
    assert g.check([poll])[0] == LG.WARN
    g = LG.LoopGuard()
    note = _call("progress_update", aktuell=2)
    assert all(g.check([note])[0] == LG.OK for _ in range(20))


def test_messages_name_the_tool_and_have_an_english_version():
    assert "Du wiederholst dich" in LG.hint("mail_list", 3) and "`mail_list`" in LG.hint("mail_list", 3)
    msg = LG.stop_message("mail_list", 5)
    assert "5-mal" in msg and "(mail_list)" in msg
    shape = re.sub(r"\{\w+\}", "{}", "Abgebrochen: Das Modell hat {n}-mal denselben Werkzeugaufruf ({name}) gemacht")
    assert any(re.sub(r"\{\w+\}", "{}", k).startswith(shape) for k in EN)

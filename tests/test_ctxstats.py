"""Monitoring der Kontextauslastung (ctxstats.py): zählen, auswerten, aufräumen – nur Zahlen, keine Personen."""
from __future__ import annotations

import json

from _lm import load

CS = load("ctxstats")


def test_fill_und_stufen():
    assert CS.fill(500, 1000) == 50
    assert CS.fill(10, 0) == 0  # unbekannte Größe
    assert CS.fill(None, "x") == 0
    assert CS.bucket(0) == 0
    assert CS.bucket(9.9) == 0
    assert CS.bucket(60) == 6
    assert CS.bucket(99.9) == 9
    assert CS.bucket(100) == 10
    assert CS.bucket(250) == 10


def test_art_des_laufs():
    assert CS.kind_of("chat", False, False) == "chat"
    assert CS.kind_of("code", False, False) == "code"
    assert CS.kind_of("chat", False, True) == "task"
    assert CS.kind_of("code", True, True) == "sub"  # Teilaufgabe geht vor


def _data():
    d: dict = {}
    for pct in (10, 35, 55, 62, 71, 85, 105):
        CS.record_call(d, "2026-11-30", "saia/llama", CS.LOCAL, "chat", pct, dropped=1 if pct > 100 else 0,
                       shortened=1 if pct == 85 else 0)
    CS.record_call(d, "2026-11-29", "saia/llama", CS.LOCAL, "sub", 20, summary_used=True)
    CS.record_call(d, "2026-11-30", "claude/sonnet", CS.EXTERNAL, "chat", 5, retried=True)
    CS.record_run(d, "2026-11-30", "saia/llama", CS.LOCAL, "chat", 105, True)
    CS.record_run(d, "2026-11-30", "saia/llama", CS.LOCAL, "chat", 40, False)
    CS.record_summary(d, "2026-11-30", "saia/llama", CS.LOCAL, "chat", "switch")
    CS.record_summary(d, "2026-11-30", "saia/llama", CS.LOCAL, "chat", "auto")
    CS.record_summary(d, "2026-11-30", "saia/llama", CS.LOCAL, "chat", "quatsch")  # zählt als auto
    CS.record_summary(d, "2026-11-30", "saia/llama", CS.LOCAL, "chat", "manual")   # „Session zusammenfassen“: eigene Zahl
    return d


def test_zaehlen_nur_zahlen():
    d = _data()
    e = d["days"]["2026-11-30"]["saia/llama"]["chat"]
    assert e["n"] == 7 and sum(e["b"]) == 7 and e["b"][10] == 1
    assert e["cut"] == 2 and e["drop"] == 1
    assert e["runs"] == 2 and e["rcut"] == 1 and e["rb"][10] == 1 and e["rb"][4] == 1
    assert e["summ"] == {"switch": 1, "auto": 2, "manual": 1}
    # Keine Inhalte, keine Personen: nur Tag, Modell, Art und Zahlen
    flat = json.dumps(d)
    for k in ("user", "chat_id", "content", "name"):
        assert f'"{k}"' not in flat


def test_auswertung_je_modell():
    r = CS.report(_data(), "2026-11-01")
    assert r["warn"] == 60 and r["high"] == 80
    assert [m["model"] for m in r["models"]] == ["saia/llama", "claude/sonnet"]  # lokal zuerst
    m = r["models"][0]
    assert m["cls"] == CS.LOCAL
    assert m["calls"] == 8
    # über 60 %: 62, 71, 85, 105 → 4 von 8
    assert m["over_warn"] == 50.0 and m["counts"]["over_warn"] == 4
    assert m["over_high"] == 25.0 and m["over_full"] == 12.5
    assert m["cut"] == 25.0 and m["drop"] == 12.5 and m["sumu"] == 12.5
    assert m["runs"] == 2 and m["runs_over_high"] == 50.0 and m["runs_cut"] == 50.0
    assert m["summaries"] == {"switch": 1, "auto": 2, "manual": 1}
    assert set(m["kinds"]) == {"chat", "sub"} and m["kinds"]["sub"]["calls"] == 1
    assert [x["day"] for x in m["days"]] == ["2026-11-29", "2026-11-30"]
    assert m["median"] == 50 and m["max"] == 105
    ext = r["models"][1]
    assert ext["cls"] == CS.EXTERNAL and ext["retry"] == 1
    assert r["totals"][CS.LOCAL]["calls"] == 8 and r["totals"][CS.EXTERNAL]["calls"] == 1


def test_schwelle_und_zeitraum():
    d = _data()
    r = CS.report(d, "2026-11-01", warn=70)
    assert r["models"][0]["counts"]["over_warn"] == 3  # 71, 85, 105
    assert CS.report(d, "2026-11-01", warn=65)["warn"] == 60  # nur 50/60/70
    only_today = CS.report(d, "2026-11-30")
    assert only_today["models"][0]["calls"] == 7
    assert CS.report(d, "2026-12-01")["models"] == []
    assert CS.report({}, "2026-11-01")["totals"][CS.LOCAL]["mean"] is None


def test_quantile():
    assert CS.quantile([0] * 11, 0.5) is None
    dist = [0] * 11
    dist[2], dist[7] = 3, 1
    assert CS.quantile(dist, 0.5) == 20
    assert CS.quantile(dist, 0.9) == 70


def test_aufraeumen():
    d = _data()
    assert CS.prune(d, "2026-11-30") is True
    assert list(d["days"]) == ["2026-11-30"]
    assert CS.prune(d, "2026-11-30") is False


def test_einstellung():
    assert CS.clean_config(None) == {"enabled": True, "warn": 60, "compact": True, "compact_at": None, "v": 2}
    assert CS.compact_at(CS.clean_config(None)) == 80  # Standard seit 01.12.2026
    assert CS.clean_config({"enabled": False, "warn": "70", "compact": False, "compact_at": 65}) == {
        "enabled": False, "warn": 70, "compact": False, "compact_at": 65, "v": 2}
    assert CS.clean_config({"compact_at": 90})["compact_at"] is None  # nicht wählbar: Standard
    assert CS.clean_config({"compact_at": ""})["compact_at"] is None
    # Bis 01.12.2026 wurde immer eine Zahl gespeichert: die alte Vorgabe 70 % gilt als Standard, alles andere bleibt
    assert CS.clean_config({"compact_at": 70})["compact_at"] is None
    assert CS.clean_config({"compact_at": 75})["compact_at"] == 75
    assert CS.clean_config({"compact_at": 70, "v": 2})["compact_at"] == 70  # jetzt bewusst gewählt
    assert CS.compact_at({"compact_at": 70, "v": 2}) == 70
    assert CS.clean_config({"warn": 90})["warn"] == 60
    assert CS.clean_days(30) == 30 and CS.clean_days(12) == 7 and CS.clean_days("x") == 7

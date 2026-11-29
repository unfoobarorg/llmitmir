"""Kontext aufgeschlüsselt für die Session Rail (ctxparts.py): messen, hochrechnen, Skills, Kürzungen."""
from __future__ import annotations

from _lm import load

CP = load("ctxparts")


def _sent():
    return [
        {"role": "system", "content": "S" * 1000},
        {"role": "user", "content": "Hallo" + "\n\n[Anhänge im Arbeitsbereich: a.pdf – mit file_read lesen]"},
        {"role": "assistant", "content": "", "tool_calls": [{"id": "c1", "function": {"name": "skill_load", "arguments": "{}"}}]},
        {"role": "tool", "tool_call_id": "c1", "content": "# Skill: Rechnungen\nBeschreibung\n\n" + "x" * 400},
        {"role": "tool", "tool_call_id": "c2", "content": "Ergebnis " * 50},
        {"role": "user", "content": [{"type": "text", "text": "Bild?"}, {"type": "image_url", "image_url": {"url": "data:"}}]},
    ]


def _chat():
    return [
        {"role": "tool", "tool_call_id": "c0", "name": "skill_load", "args": {"name": "Alt"}, "content": "# Skill: Alt\n..."},
        {"role": "tool", "tool_call_id": "c1", "name": "skill_load", "args": {"name": "rechnungen"},
         "content": "# Skill: Rechnungen\nBeschreibung\n\n" + "x" * 400},
        {"role": "tool", "tool_call_id": "c2", "name": "web_fetch", "args": {}, "content": "Ergebnis " * 50},
        {"role": "tool", "tool_call_id": "c9", "name": "skill_load", "args": {"name": "Gibtsnicht"},
         "content": "Fehler: Skill nicht gefunden"},
    ]


def test_prompt_sizes_rest_are_basic_rules():
    assert CP.prompt_sizes(1000, {"admin": 300, "memory": 0, "project": 100, "fremd": 50}) == {
        "system": 600, "admin": 300, "project": 100}
    assert CP.prompt_sizes(10, {"admin": 30}) == {"system": 0, "admin": 30}


def test_tool_chars_per_group():
    spec = {"type": "function", "function": {"name": "web_search", "description": "Sucht", "parameters": {}}}
    out = CP.tool_chars({"web": [spec, spec], "files": [], "ha": [spec]})
    assert out["web"] == 2 * out["ha"] and "files" not in out


def test_measure_sorts_messages_into_kinds():
    m = CP.measure(_sent(), {"system": 900, "admin": 100}, {"web": 500}, _chat())
    c = m["chars"]
    assert c["system"] == 900 and c["admin"] == 100 and c["tools"] == 500
    assert c["skills"] == len(_sent()[3]["content"])          # Ergebnis von skill_load
    assert c["tool_results"] == len(_sent()[4]["content"])    # anderes Werkzeug
    assert c["files"] == len("\n\n[Anhänge im Arbeitsbereich: a.pdf – mit file_read lesen]") + CP.IMAGE_CHARS
    assert c["history"] >= len("Hallo") + len("Bild?")       # Text und Werkzeugaufruf
    assert c["summary"] == 0
    names = {(s["name"], s["state"]) for s in m["skills"]}
    assert ("Rechnungen", "ok") in names          # Name aus der Überschrift, nicht aus der Eingabe
    assert ("Alt", "weg") in names                # beim Kürzen ganz herausgefallen
    assert not any(s["name"] == "Gibtsnicht" for s in m["skills"])  # Fehler zählt nicht als geladen


def test_measure_marks_shortened_skill_and_counts_trimming():
    sent = _sent()
    sent[3] = dict(sent[3], content=sent[3]["content"][:100] + "\n… (älteres Ergebnis gekürzt)")
    m = CP.measure(sent, {"system": 10}, {}, _chat(), stats={"shortened": 2, "dropped": 5})
    assert next(s for s in m["skills"] if s["name"] == "Rechnungen")["state"] == "gekuerzt"
    assert m["trimmed"] == {"shortened": 2, "dropped": 5}


def test_measure_always_skills_first():
    m = CP.measure(_sent(), {"system": 10, "admin": 40}, {}, [], always=[{"name": "Stil", "id": "z1", "chars": 40}])
    assert m["skills"][0] == {"name": "Stil", "id": "z1", "central": True, "source": "always", "chars": 40}


def test_summary_role_counts_on_its_own():
    m = CP.measure([{"role": "system", "content": ""}, {"role": "summary", "content": "kurz" * 10}], {}, {}, [])
    assert m["chars"]["summary"] == 40 and m["chars"]["history"] == 0


def test_snapshot_scales_to_real_tokens_and_sorts():
    m = CP.measure(_sent(), {"system": 900, "admin": 100}, {"web": 300, "ha": 200}, _chat(),
                   always=[{"name": "Stil", "id": "z1", "chars": 100}])
    snap = CP.snapshot(m, 2000, 150, "modell-a", 123.0, resolve=lambda n: ("s1", False) if n == "Rechnungen" else (None, False))
    total = sum(p["tokens"] for p in snap["parts"])
    assert total == 2000 + 150                      # Summe = echte Tokens, Antwort zählt zum Verlauf
    toks = [p["tokens"] for p in snap["parts"]]
    assert toks == sorted(toks, reverse=True) and all(t > 0 for t in toks)
    tools = next(p["tokens"] for p in snap["parts"] if p["kind"] == "tools")
    assert sum(g["tokens"] for g in snap["tools"]) == tools and snap["tools"][0]["group"] == "web"
    sk = {s["name"]: s for s in snap["skills"]}
    assert sk["Rechnungen"]["id"] == "s1" and sk["Rechnungen"]["central"] is False and sk["Rechnungen"]["tokens"] > 0
    assert sk["Stil"]["central"] is True and sk["Stil"]["source"] == "always"
    assert sk["Alt"]["state"] == "weg" and sk["Alt"]["tokens"] == 0
    assert snap["model"] == "modell-a" and snap["estimated"] is False and snap["prompt"] == 2000


def test_snapshot_without_usage_is_an_estimate():
    m = CP.measure([{"role": "system", "content": "a" * 320}], {"system": 320}, {}, [])
    snap = CP.snapshot(m, 0, 0, "x", 0.0)
    assert snap["estimated"] is True and snap["prompt"] == 100 and snap["parts"] == [{"kind": "system", "tokens": 100}]


def test_apportion_keeps_the_total():
    out = CP._apportion({"a": 1, "b": 1, "c": 1}, 10)
    assert sum(out.values()) == 10 and sorted(out.values()) == [3, 3, 4]
    assert CP._apportion({"a": 0}, 10) == {"a": 0}

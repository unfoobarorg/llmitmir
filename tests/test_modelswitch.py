"""Modell mitten im Chat wechseln: Passt-Prüfung, Vorschläge, Schnitt und Zusammenfassung (modelswitch.py, ADR 0010)."""
from __future__ import annotations

from _lm import load

MW = load("modelswitch")
CL = load("ctxlimit")


def user(text: str, i: int, **kw) -> dict:
    return {"id": f"u{i}", "role": "user", "content": text, **kw}


def asst(text: str, i: int, **kw) -> dict:
    return {"id": f"a{i}", "role": "assistant", "content": text, **kw}


def chat(rounds: int, size: int = 3_200) -> list[dict]:
    """``rounds`` Runden, jede Nachricht rund ``size / 3,2`` Tokens."""
    out = []
    for i in range(rounds):
        out += [user("x" * size, i), asst("y" * size, i)]
    return out


# ------------------------------------------------------------------ Passt-Prüfung
def test_schaetzung_mit_abstand_fuer_den_tokenizer():
    assert MW.estimate([{"content": "x" * 3200}]) == 1000
    assert MW.needed(1000) == 1150
    assert MW.needed(1000, reported=2000) == 2300  # die gemeldete Zahl des letzten Aufrufs zählt, wenn sie größer ist


def test_bilder_zaehlen_auch_im_gespeicherten_verlauf():
    assert MW.estimate([{"content": "", "attachments": ["a.png", "b.txt"]}]) == int(MW.IMAGE_CHARS / 3.2)


def test_passt_bis_zur_kuerzungsgrenze():
    # 128k: frei bleiben 16.384 Tokens für Antwort und Werkzeugergebnis (87 %), 8k: ein Viertel (75 % wie bisher)
    assert MW.fits(128_000 - 16_384, 128_000)
    assert not MW.fits(128_000 - 16_383, 128_000)
    assert MW.fits(6_144, 8_192) and not MW.fits(6_145, 8_192)


def test_kuerzungsgrenze_und_schwelle_je_modellgroesse():
    # Platz für Antwort und Werkzeugergebnis in Tokens: klein ein Viertel, groß höchstens 16k, nie über 90 %
    assert MW.budget_share(8_192) == 0.75 and MW.budget_share(0) == 0.75
    assert round(MW.budget_share(32_768), 6) == 0.85 and round(MW.budget_share(65_536), 6) == 0.85
    assert round(MW.budget_share(131_072), 3) == 0.875
    assert MW.budget_share(1_000_000) == 0.90
    assert [MW.trim_pct(n) for n in (8_192, 32_768, 131_072, 1_000_000)] == [75, 85, 88, 90]
    # Zusammenfassen mindestens 5 Punkte vor dem Kürzen: 80 % gilt ab 16k, ein 8k-Modell fasst ab 70 % zusammen
    assert [MW.compact_pct(n, 80) for n in (8_192, 16_384, 32_768, 131_072)] == [70, 80, 80, 80]
    assert MW.compact_pct(1_000_000, 85) == 85 and MW.compact_pct(131_072, 85) == 82
    assert MW.compact_pct(8_192, 60) == 60
    assert MW.budget(131_072, 0.5) == int(131_072 * 0.875 * 0.5)
    # Ein 8k-Modell kürzt erst ab 75 % – zusammengefasst wird vorher (ab 70 %), auch wenn der Admin 80 % wählt
    assert MW.should_compact(5_800, 8_192, 80) and not MW.should_compact(5_700, 8_192, 80)
    assert not MW.should_compact(100_000, 131_072, 80) and MW.should_compact(105_000, 131_072, 80)


def test_was_das_neue_modell_nicht_kann():
    msgs = [user("Bild", 1, attachments=["foto.jpg"]), {"role": "tool", "content": "ok"}]
    assert MW.lacks({"input": ["text"], "tools": False}, msgs) == ["images", "tools"]
    assert MW.lacks({"input": ["text", "image"]}, msgs) == []
    assert MW.lacks({"input": ["text"]}, [user("nur Text", 1)]) == []


# ------------------------------------------------------------------ Vorschläge
MODELS = [
    {"id": "klein", "context": 32_000, "status": "ready", "blended": 0, "quality": {"chat": 9}},
    {"id": "gross", "context": 256_000, "status": "ready", "blended": 0, "quality": {"chat": 5}},
    {"id": "riesig", "context": 1_000_000, "status": "ready", "blended": 0, "quality": {"chat": 7}},
    {"id": "bild", "context": 256_000, "status": "ready", "blended": 0, "quality": {"chat": 1}, "input": ["text", "image"]},
    {"id": "extern", "context": 1_000_000, "status": "ready", "blended": 0, "external": True, "quality": {"chat": 9}},
    {"id": "teuer", "context": 1_000_000, "status": "ready", "billed": True, "usable": True, "blended": 3.0, "quality": {"chat": 0}},
    {"id": "notfall", "context": 1_000_000, "status": "ready", "billed": True, "locked": True, "blended": 1.0},
    {"id": "voll", "context": 1_000_000, "status": "ready", "busy": True, "blended": 0},
]


def ids(ms):
    return [m["id"] for m in ms]


def test_vorschlaege_fassen_den_verlauf_kostenlose_und_starke_zuerst():
    got = MW.suggest(MODELS, 100_000, {"aktuell"}, False, False, True, "chat", limit=10)
    assert ids(got) == ["extern", "riesig", "gross", "bild", "teuer"]  # nie zu klein, gesperrt oder überlastet


def test_vorschlaege_ohne_externe_bei_internen_daten_und_mit_bildern():
    assert ids(MW.suggest(MODELS, 100_000, set(), False, False, False, "chat")) == ["riesig", "gross", "bild"]
    assert ids(MW.suggest(MODELS, 100_000, set(), True, False, False, "chat")) == ["bild"]


def test_vorschlaege_ohne_das_gewaehlte_und_das_aktuelle_modell():
    assert "riesig" not in ids(MW.suggest(MODELS, 100_000, {"riesig"}, False, False, True, "chat", limit=10))


# ------------------------------------------------------------------ Schnitt und Zusammenfassung
def test_die_letzte_runde_bleibt_immer_woertlich():
    msgs = chat(10, size=320_000)  # jede Nachricht ~100 000 Tokens: mehr als der Rest-Anteil
    assert MW.tail_start(msgs, 128_000) == 18  # letzte Nachricht der Person


def test_so_viel_wie_in_den_rest_anteil_passt_bleibt_woertlich():
    msgs = chat(20)  # je Nachricht 1 000 Tokens
    start = MW.tail_start(msgs, 100_000)  # Rest höchstens 25 000 Tokens (mit Abstand)
    assert msgs[start]["role"] == "user"
    assert MW.needed(MW.estimate(msgs[start:])) <= 25_000
    assert MW.needed(MW.estimate(msgs[start - 2:])) > 25_000


def test_meldungen_von_teilaufgaben_vor_der_letzten_nachricht_bleiben_woertlich():
    msgs = chat(4, size=320_000) + [{"id": "r1", "role": "sub_result", "content": "Rückfrage: welche Datei?"},
                                     user("Die zweite", 9)]
    assert MW.tail_start(msgs, 128_000) == 8  # ab der Rückfrage, nicht erst ab der Antwort der Person


def test_der_auftrag_einer_teilaufgabe_bleibt_woertlich():
    msgs = chat(6)
    assert MW.head(msgs, is_sub=True) == 1 and MW.head(msgs, is_sub=False) == 0
    s = MW.summary_message("kurz", "a3", "gross", "klein", False, "s1", "t")
    found = (7, s)
    assert [m["id"] for m in MW.after_summary(msgs + [s], found, keep=1)] == ["u0", "u4", "a4", "u5", "a5"]
    assert [m["id"] for m in MW.after_summary(msgs + [s], found)] == ["u4", "a4", "u5", "a5"]
    assert MW.with_summary(msgs + [s], found, keep=1) > MW.with_summary(msgs + [s], found)


def test_nichts_zum_zusammenfassen():
    assert MW.tail_start([user("nur eine Frage", 1), asst("Antwort", 1)], 128_000) is None
    assert MW.tail_start([], 128_000) is None


def test_zusammenfassung_ersetzt_nur_die_aelteren_nachrichten():
    msgs = chat(6)
    s = MW.summary_message("Kurz gesagt …", "a3", "gross", "klein", False, "s1", "2026-11-29T10:00:00")
    msgs.append(s)
    found = MW.active_summary(msgs, external=False)
    assert found == (7, s)
    assert MW.with_summary(msgs, found) == MW.estimate([{"content": "Kurz gesagt …"}]) + MW.estimate(msgs[8:12])


def test_interne_zusammenfassung_geht_nie_an_ein_externes_modell():
    msgs = chat(3) + [MW.summary_message("intern", "a0", "lokal", "klein", False, "s1", "t")]
    assert MW.active_summary(msgs, external=True) is None
    msgs.append(MW.summary_message("gefiltert", "a1", "lokal", "extern", True, "s2", "t"))
    assert MW.active_summary(msgs, external=True)[1]["content"] == "gefiltert"
    assert MW.active_summary(msgs, external=False)[1]["content"] == "gefiltert"  # die jüngste, beide Sichten erlaubt


def test_zusammenfassung_ohne_gueltige_marke_zaehlt_nicht():
    msgs = chat(2) + [MW.summary_message("x", "weg", "a", "b", False, "s1", "t")]
    assert MW.active_summary(msgs, external=False) is None


def test_laenge_der_zusammenfassung():
    assert MW.summary_tokens(8_000) == 2_000
    assert MW.summary_tokens(1_000_000) == MW.SUMMARY_MAX_TOKENS
    assert 300 <= MW.summary_words(8_000) <= 2_000


def test_bitte_zum_zusammenfassen_mit_werkzeugen_und_bildern():
    view = [{"role": "system", "content": "geheim"},
            {"role": "user", "content": [{"type": "text", "text": "Was ist auf dem Foto?"},
                                         {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,AAA"}}]},
            {"role": "assistant", "content": "", "tool_calls": [{"id": "c1", "function": {"name": "file_read"}}]},
            {"role": "tool", "tool_call_id": "c1", "content": "z" * 10_000}]
    req = MW.summary_request(view, "frühere", 800, "Kleines Modell")
    assert req[0]["role"] == "system" and "800 Wörter" in req[0]["content"] and "Kleines Modell" in req[0]["content"]
    parts = req[1]["content"]
    text = " ".join(p.get("text", "") for p in parts)
    assert "geheim" not in text  # der Systemprompt des Chats gehört nicht hinein
    assert "frühere" in text and "ruft auf: file_read" in text and "(gekürzt)" in text
    assert any(p["type"] == "image_url" for p in parts)
    assert len(text) < 10_000


def test_bitte_ohne_bilder_ist_reiner_text():
    req = MW.summary_request([{"role": "user", "content": "Hallo"}], "", 500, "M")
    assert isinstance(req[1]["content"], str) and "### Person\nHallo" in req[1]["content"]
    assert req[1]["content"].endswith(MW.END_MARK)  # klares Ende, damit kleine Modelle nicht weiterschreiben


def test_automatisch_nur_direkt_nach_einem_wechsel_auf_ein_kleineres_modell():
    assert MW.should_summarize("gross", "klein", 256_000, 32_000, 50_000, None)
    assert not MW.should_summarize("", "klein", 256_000, 32_000, 50_000, None)        # unbekannt: wie bisher kürzen
    assert not MW.should_summarize("klein", "klein", 32_000, 32_000, 50_000, None)   # kein Wechsel (Q13)
    assert not MW.should_summarize("a", "b", 32_000, 256_000, 50_000, None)           # größer
    assert not MW.should_summarize("gross", "klein", 256_000, 32_000, 20_000, None)  # passt
    assert not MW.should_summarize("gross", "klein", 256_000, 32_000, 50_000, 10_000)  # Zusammenfassung reicht
    assert MW.should_summarize("gross", "klein", 256_000, 32_000, 50_000, 30_000)       # reicht nicht mehr


# ------------------------------------------------------------------ Herkunft der Kontextgröße
def test_herkunft_der_kontextgroesse():
    now = 1_000_000.0
    assert CL.source(0, None, 0, 128_000, now) == "default"
    assert CL.source(0, None, 256_000, 128_000, now) == "known"
    assert CL.source(64_000, None, 256_000, 128_000, now) == "admin"
    assert CL.source(0, {"n": 32_000, "at": now}, 256_000, 128_000, now) == "learned"
    assert CL.source(0, {"n": 512_000, "at": now}, 256_000, 128_000, now) == "known"  # nur kleinere Grenzen zählen


# ------------------------------------------------------------------ lange Chats (ADR 0017)
def test_langer_chat_schwelle():
    assert MW.should_compact(7001, 10_000, 70) is True
    assert MW.should_compact(7000, 10_000, 70) is False
    assert MW.should_compact(9000, 0, 70) is False  # Kontextgröße unbekannt: nie
    # Systemprompt und Werkzeuge füllen das Modell fast allein: Zusammenfassen brächte nichts (sonst jeder Lauf erneut)
    assert MW.should_compact(7001, 10_000, 70, verbatim=2000) is False
    assert MW.should_compact(7001, 10_000, 70, verbatim=2600) is True


def test_woertlicher_verlauf_nach_der_zusammenfassung():
    msgs = [user("a" * 3200, 0), {"id": "a0", "role": "assistant", "content": "b" * 3200},
            MW.summary_message("kurz", "a0", "m", "m", False, "s1", "t", why=MW.WHY_AUTO), user("c" * 320, 1)]
    assert MW.verbatim_tokens(msgs, None) == 2100           # ohne Zusammenfassung: alles außer ihr selbst
    assert MW.verbatim_tokens(msgs, MW.active_summary(msgs, False)) == 100


def test_langer_chat_rechnet_systemprompt_und_werkzeuge_mit():
    snap = {"model": "m", "parts": [{"kind": "history", "tokens": 900}, {"kind": "system", "tokens": 300},
                                     {"kind": "tools", "tokens": 200}, {"kind": "summary", "tokens": 50}]}
    assert MW.overhead(snap) == 500
    assert MW.overhead(None) == 0
    msgs = [user("x" * 320, 0)]
    assert MW.compact_tokens(msgs, None, 0, snap) == MW.estimate(msgs) + 500


def test_zusammenfassung_wegen_laenge_gilt_fuer_gleich_grosse_und_kleinere_modelle():
    auto = MW.summary_message("kurz", "a3", "m", "m", False, "s1", "t", why=MW.WHY_AUTO, ctx_size=32_000)
    assert auto["why"] == "auto" and auto["ctx"] == 32_000
    # passt der volle Verlauf ins Budget, gilt sie trotzdem für dasselbe oder ein kleineres Modell …
    assert MW.use_summary(auto, 32_000, 100, 24_000) is True
    assert MW.use_summary(auto, 16_000, 100, 12_000) is True
    # … ein größeres Modell bekommt wieder den vollen Verlauf, solange er passt
    assert MW.use_summary(auto, 128_000, 100, 96_000) is False
    assert MW.use_summary(auto, 128_000, 100_000, 96_000) is True
    # beim Modellwechsel wie bisher: nur wenn der volle Verlauf nicht passt
    sw = MW.summary_message("kurz", "a3", "gross", "klein", False, "s2", "t")
    assert sw["why"] == "switch"
    assert MW.use_summary(sw, 8_000, 100, 6_000) is False
    assert MW.use_summary(sw, 8_000, 7_000, 6_000) is True


def test_bitte_bei_langem_chat_nennt_kein_neues_modell():
    req = MW.summary_request([{"role": "user", "content": "Hallo"}], "", 500, "Qwen", MW.WHY_AUTO)
    assert "zu lang für den Kontext des Modells (Qwen)" in req[0]["content"]
    assert "anderes Modell" not in req[0]["content"]
    assert "anderes Modell (Qwen)" in MW.summary_request([{"role": "user", "content": "Hallo"}], "", 500, "Qwen")[0]["content"]


def test_manual_summary_counts_like_a_long_chat():
    """„Session verdichten“ (Session Rail): why „manual“ bleibt erhalten und gilt immer – auch bei einem größeren
    Kontext (vorher nur bis zur Größe, für die sie entstand: Rückmeldung 04.12.2026, Compact sparte nichts)."""
    msg = MW.summary_message("Kurz.", "m9", "a", "a", False, "s1", "2026-11-30", covered=4, why=MW.WHY_MANUAL, ctx_size=32768)
    assert msg["why"] == "manual" and msg["ctx"] == 32768
    assert MW.use_summary(msg, 32768, 10, 99999) and MW.use_summary(msg, 1_000_000, 10, 999_999)
    auto = dict(msg, why=MW.WHY_AUTO)
    assert not MW.use_summary(auto, 65536, 10, 99999)  # automatisch: nur bis zur Größe, für die sie entstand
    assert MW.summary_message("x", "m", "a", "b", False, "s", "t", why="egal")["why"] == MW.WHY_SWITCH
    req = MW.summary_request([{"role": "user", "content": "Hallo"}], "", 200, "Modell A", why=MW.WHY_MANUAL)
    assert "Die Person möchte" in req[0]["content"]


def test_overhead_prefers_the_sum_from_the_snapshot():
    assert MW.overhead({"overhead": 1234, "parts": [{"kind": "system", "tokens": 5}]}) == 1234
    assert MW.overhead({"parts": [{"kind": "system", "tokens": 5}, {"kind": "history", "tokens": 9}]}) == 5


def test_compacted_parts_count_only_what_is_still_sent():
    """Nach dem Verdichten: nur Zusammenfassung und die Nachrichten danach zählen, Werkzeugergebnisse getrennt."""
    msgs = [{"id": "u0", "role": "user", "content": "a" * 32_000}, {"id": "a0", "role": "assistant", "content": "b" * 32_000},
            {"id": "u1", "role": "user", "content": "c" * 320},
            {"id": "a1", "role": "assistant", "content": "", "tool_calls": [{"id": "t"}]},
            {"id": "t1", "role": "tool", "content": "d" * 640}]
    msgs.append(MW.summary_message("s" * 320, "a0", "m", "m", False, "s1", "t", covered=2, why=MW.WHY_MANUAL, ctx_size=1_000_000))
    found = MW.active_summary(msgs, False)
    m, t, s = MW.compacted_parts(msgs, found)
    assert s == 100 and t == 200 and 100 <= m < 120       # vorher rund 20.000 Tokens Verlauf
    assert m + t + s < MW.estimate(msgs[:5]) / 20

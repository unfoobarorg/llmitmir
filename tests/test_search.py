"""Globale Suche (search.py) und Farbmarken (colors.py) – ohne Home Assistant."""
from __future__ import annotations

from _lm import load

SE = load("search")
CO = load("colors")

DAY = 86400.0
NOW = 1_800_000_000.0


def _chat(cid, title, *texts, updated=NOW, **kw):
    msgs = [{"role": "user" if i % 2 == 0 else "assistant", "content": t, "created": i, "id": f"m{i}"}
            for i, t in enumerate(texts)]
    return {"id": cid, "title": title, "updated": updated, "messages": msgs, "kind": "chat", **kw}


def _rank(query, chats, now=NOW):
    q = SE.parse(query)
    return [d.id for _s, _t, d in SE.rank(q, [SE.make_doc(c) for c in chats], now)]


# ---------------------------------------------------------------- Falten
def test_fold_umlauts_case_and_accents():
    assert SE.fold("Müller") == SE.fold("MUELLER") == "mueller"
    assert SE.fold("Straße") == SE.fold("STRASSE") == "strasse"
    assert SE.fold("Café  Crème\n\tNoël") == "cafe creme noel"
    # zerlegte Umlaute (a + Trema) wie ä
    assert SE.fold("März") == SE.fold("März") == "maerz"


def test_fold_map_matches_fold_and_points_into_original():
    for text in ["  Grüße aus Köln!\n\nÄrger  über Straßen ", "März", "€ 412,80 – Rechnung", "ﬁnal ²"]:
        folded, pos, src = SE.fold_map(text)
        assert folded == SE.fold(text)
        assert len(pos) == len(folded)
        assert all(0 <= p < len(src) for p in pos)
    folded, pos, src = SE.fold_map("Grüße")
    assert folded == "gruesse" and src[pos[2]] == "ü" and src[pos[3]] == "ü"


# ---------------------------------------------------------------- Abfrage
def test_parse_words_phrases_or_exclude_title_wildcards():
    q = SE.parse('rechnung "412,80 euro" strom OR gas -entwurf titel:nebenkosten rech*')
    clauses = [[(t.text, t.mode, t.title_only) for t in c] for c in q.clauses]
    assert clauses == [[("rechnung", "word", False)], [("412,80 euro", "phrase", False)],
                       [("strom", "word", False), ("gas", "word", False)], [("nebenkosten", "word", True)],
                       [("rech*", "wild", False)]]
    assert [t.text for t in q.exclude] == ["entwurf"]
    assert [[t.text for t in c] for c in SE.parse("a ODER b | c").clauses] == [["a", "b", "c"]]


def test_parse_broken_syntax_is_plain_text():
    # offenes Anführungszeichen, einzelnes Minus, OR am Rand, nur Platzhalter, Fragezeichen am Ende
    assert [t.text for t in SE.parse('"rechnung strom').positive()] == ["rechnung", "strom"]
    assert [t.text for t in SE.parse("- OR rechnung OR").positive()] == ["rechnung"]
    assert SE.parse("* ?").empty and SE.parse("   ").empty and SE.parse('""').empty
    assert [(t.text, t.mode) for t in SE.parse("Wo ist die Rechnung?").positive()][-1] == ("rechnung", "word")
    # „oder“ klein geschrieben ist ein normales Wort
    assert len(SE.parse("strom oder gas").clauses) == 3
    assert len(SE.parse(" ".join(f"w{i}" for i in range(30))).clauses) == SE.MAX_TERMS


# ---------------------------------------------------------------- Treffer
def test_all_words_anywhere_in_the_chat():
    chats = [_chat("a", "Strom", "Die Rechnung kam heute", "Betrag 412,80 €"),
             _chat("b", "Gas", "Rechnung folgt")]
    assert _rank("rechnung 412,80", chats) == ["a"]
    assert _rank("RECHNUNG", chats) == ["a", "b"] or set(_rank("RECHNUNG", chats)) == {"a", "b"}
    assert _rank("rechnung -gas", chats) == ["a"]
    assert _rank("strom OR gas", chats) and set(_rank("strom OR gas", chats)) == {"a", "b"}
    assert _rank("titel:rechnung", chats) == []
    assert _rank("xyz", chats) == []


def test_phrase_wildcard_and_umlaut_equivalence():
    chats = [_chat("a", "x", "Grüße an Frau Müller in Köln"), _chat("b", "y", "Köln liegt am Rhein, Müller nicht")]
    assert _rank('"frau mueller"', chats) == ["a"]
    assert _rank('"frau mue"', chats) == []            # Wortfolge = ganze Wörter
    assert set(_rank("mül*", chats)) == {"a", "b"}
    assert _rank("rh?in koeln", chats) == ["b"]
    assert _rank("k*ln -rh*", chats) == ["a"]           # ö ist gefaltet „oe“, ? steht für genau ein Zeichen
    assert _rank("koeln gruesse", chats) == ["a"]


def test_title_beats_content_and_word_start_beats_middle():
    chats = [_chat("inhalt", "Allerlei", "es geht um die Heizung", "Heizung", "Heizung"),
             _chat("titel", "Heizung im Keller", "nichts weiter")]
    assert _rank("heizung", chats)[0] == "titel"
    mid = [_chat("mitte", "a", "Fernheizung"), _chat("anfang", "b", "Heizungsbau")]
    assert _rank("heizung", mid)[0] == "anfang"


def test_recency_is_a_small_bonus_only():
    old_strong = _chat("alt", "Nebenkosten 2024", "Nebenkosten", updated=NOW - 400 * DAY)
    new_weak = _chat("neu", "Allerlei", "irgendwo stehen nebenkosten", updated=NOW)
    assert _rank("nebenkosten", [new_weak, old_strong])[0] == "alt"
    same_old = _chat("alt2", "Allerlei", "irgendwo stehen nebenkosten", updated=NOW - 400 * DAY)
    assert _rank("nebenkosten", [same_old, new_weak])[0] == "neu"
    assert SE.recency(NOW, NOW) == 1.5 and 1.0 < SE.recency(NOW - 30 * DAY, NOW) < 1.26


def test_more_hits_count_more_but_damped():
    one = _chat("eins", "a", "Pumpe")
    many = _chat("viele", "b", *(["Pumpe"] * 50))
    assert _rank("pumpe", [one, many])[0] == "viele"
    s1, _ = SE.term_score(SE.parse("pumpe").clauses[0][0], "", "pumpe")
    s50, _ = SE.term_score(SE.parse("pumpe").clauses[0][0], "", " ".join(["pumpe"] * 50))
    assert s50 < 3 * s1


def test_tool_arguments_and_errors_are_searchable():
    chat = {"id": "a", "title": "Belege", "updated": NOW, "messages": [
        {"role": "tool", "name": "read_file", "args": {"path": "belege/2026/rechnung.pdf"}, "content": ""},
        {"role": "assistant", "error": "Zeitüberschreitung beim Anbieter"}]}
    assert _rank("belege/2026", [chat]) == ["a"]
    assert _rank("zeitueberschreitung", [chat]) == ["a"]


# ---------------------------------------------------------------- Ausschnitte
def test_snippet_marks_hits_in_original_text():
    q = SE.parse("mueller 412")
    sn = SE.snippet("x" * 200 + " Frau Müller zahlt 412,80 € " + "y" * 200, q, width=20)
    assert sn["text"].startswith("… ") and sn["text"].endswith(" …")
    marked = [sn["text"][a:b] for a, b in sn["marks"]]
    assert marked == ["Müller", "412"]
    assert SE.snippet("nichts", q) is None


def test_chat_hits_prefer_messages_with_most_terms():
    chat = _chat("a", "t", "Strom allein", "Strom und Gas zusammen", "Gas allein", *(["Strom"] * 5))
    hits = SE.chat_hits(chat, SE.parse("strom gas"), limit=1)
    assert len(hits) == 1 and "zusammen" in hits[0]["text"] and hits[0]["message_id"] == "m1"
    assert len(SE.chat_hits(chat, SE.parse("strom"))) == SE.PER_CHAT
    assert SE.chat_hits(chat, SE.parse("titel:strom")) == []


def test_tool_results_read_as_text_not_json():
    import json
    res = json.dumps({"anfrage": "Home Assistant 2026.11", "ergebnisse": [
        {"titel": "Release Notes", "url": "https://example.org/r", "rang": 1, "neu": True}]}, ensure_ascii=False)
    assert SE.readable(res) == "Home Assistant 2026.11 · Release Notes · https://example.org/r · 1"
    assert SE.readable("Kein JSON {oder doch}") == "Kein JSON {oder doch}"
    cut = res[:60]                       # gekürzt, kein gültiges JSON mehr
    assert "{" not in SE.readable(cut) and '"' not in SE.readable(cut) and "anfrage" not in SE.readable(cut)
    tool = {"id": "m9", "role": "tool", "name": "web_search", "content": res, "args": {"query": "neu in HA"}}
    chat = {"id": "c", "title": "t", "messages": [tool]}
    hit = SE.chat_hits(chat, SE.parse("release"))[0]
    assert hit["role"] == "tool" and "{" not in hit["text"] and hit["text"][slice(*hit["marks"][0])] == "Release"
    # Schlüssel sind kein Inhalt mehr; Antworttexte des Modells bleiben unangetastet
    assert SE.chat_hits(chat, SE.parse("ergebnisse")) == []
    assert SE.message_text({"role": "assistant", "content": '{"a": 1}'}) == '{"a": 1}'


# ---------------------------------------------------------------- Filter und Reiter
def test_tabs_and_filters():
    chat = {"id": "a", "kind": "chat", "project_id": "p1", "model": "m1", "color": "blue", "updated": NOW}
    cowork = {"id": "b", "kind": "cowork", "updated": NOW}
    run = {"id": "c", "kind": "task_run", "updated": NOW}
    tile = {"id": "d", "kind": "task_run", "tile_id": "t1", "updated": NOW}
    assert [SE.chat_tab(x) for x in (chat, cowork, run, tile)] == ["sessions", "code", "scheduled", "scheduled"]
    assert SE.chat_passes(chat, "all", {}) and not SE.chat_passes(tile, "all", {})   # Kachel-Läufe nur unter Scheduled
    assert SE.chat_passes(tile, "scheduled", {}) and not SE.chat_passes(cowork, "sessions", {})
    f = SE.clean_filters({"project": "p1", "since": NOW - DAY, "model": "m1", "color": "BLUE", "junk": 1})
    assert f == {"project": "p1", "since": NOW - DAY, "model": "m1", "color": "blue"}
    assert SE.chat_passes(chat, "all", f)
    assert not SE.chat_passes(chat, "all", {"project": "none"}) and SE.chat_passes(cowork, "all", {"project": "none"})
    assert not SE.chat_passes(chat, "all", {"since": NOW + 1})
    assert not SE.chat_passes(cowork, "all", {"color": "blue"})
    assert SE.clean_filters({"color": "#4f9cf9", "since": "x"}) == {}


def test_projects_and_tasks_are_searched_and_filtered():
    p = {"id": "p1", "name": "Haus", "description": "Umbau der Küche", "color": "green", "updated": NOW}
    t = {"id": "t1", "name": "Morgenbericht", "prompt": "Wetter und Termine", "schedule_text": "täglich um 07:00",
         "model": "m1", "updated": NOW}
    q = SE.parse("kueche")
    assert [d.id for *_x, d in SE.rank(q, [SE.project_doc(p)], NOW)] == ["p1"]
    assert [d.id for *_x, d in SE.rank(SE.parse("taeglich"), [SE.task_doc(t)], NOW)] == ["t1"]
    assert SE.item_passes(p, "project", "projects", {"color": "green"}) and not SE.item_passes(p, "project", "scheduled", {})
    assert SE.item_passes(t, "task", "scheduled", {"model": "m1"}) and not SE.item_passes(t, "task", "all", {"color": "green"})


def test_sort_items():
    items = [{"id": "a", "score": 5, "updated": 1, "color": "blue"}, {"id": "b", "score": 9, "updated": 0},
             {"id": "c", "score": 1, "updated": 3, "color": "red"}]
    assert [x["id"] for x in SE.sort_items(items, "relevance")] == ["b", "a", "c"]
    assert [x["id"] for x in SE.sort_items(items, "newest")] == ["c", "a", "b"]
    assert [x["id"] for x in SE.sort_items(items, "color")] == ["c", "a", "b"]   # Farbkreis, ohne Farbe hinten


# ---------------------------------------------------------------- Index
def _metas(n, start=0, updated=NOW):
    return [{"id": f"c{i}", "title": f"Chat {i}", "updated": updated - i, "messages": 1} for i in range(start, start + n)]


def _fill(idx, uid, metas):
    todo, covered = idx.plan(uid, metas)
    by_id = {m["id"]: m for m in metas}
    for cid in todo:
        idx.put(uid, _chat(cid, by_id[cid]["title"], "Text", updated=by_id[cid]["updated"]), by_id[cid])
    return todo, covered


def test_index_reads_only_new_or_changed_chats():
    idx = SE.ChatIndex(limit=100)
    metas = _metas(5)
    todo, covered = _fill(idx, "u1", metas)
    assert len(todo) == 5 and covered == 5
    assert _fill(idx, "u1", metas)[0] == []
    metas[0] = dict(metas[0], title="Umbenannt")                 # Umbenennen ändert die Zeit nicht
    metas[1] = dict(metas[1], updated=NOW + 10, messages=2)
    assert sorted(_fill(idx, "u1", metas)[0]) == ["c0", "c1"]
    metas = metas[1:]                                             # gelöscht
    _fill(idx, "u1", metas)
    assert sorted(d.id for d in idx.docs("u1")) == ["c1", "c2", "c3", "c4"]
    # ein ganzer Chat (Nachrichten als Liste) ergibt dieselbe Kennung wie seine Kurzfassung
    full = _chat("c9", "T", "a", "b")
    assert SE.make_doc(full).sig == SE.signature({"updated": NOW, "title": "T", "messages": 2})


def test_index_limit_evicts_least_recent_people_and_keeps_newest_chats():
    t = [0.0]
    idx = SE.ChatIndex(limit=10, clock=lambda: t[0])
    _fill(idx, "a", _metas(4))
    t[0] = 1
    _fill(idx, "b", _metas(4))
    t[0] = 2
    _fill(idx, "c", _metas(5))        # 4 + 4 + 5 > 10: a fällt heraus (am längsten nicht gesucht)
    assert idx.stats()["people"] == 2 and idx.docs("a") == [] and len(idx.docs("b")) == 4
    todo, covered = _fill(idx, "d", _metas(25))   # mehr als die Höchstzahl: nur die jüngsten 10
    assert covered == 10 and sorted(d.id for d in idx.docs("d")) == sorted(f"c{i}" for i in range(10))
    assert idx.stats()["chats"] == 10


def test_index_idle_trim_clear_and_off():
    t = [0.0]
    idx = SE.ChatIndex(limit=100, clock=lambda: t[0])
    _fill(idx, "a", _metas(30))
    t[0] = 10
    _fill(idx, "b", _metas(30))
    st = idx.stats()
    assert st["chats"] == 60 and st["people"] == 2 and st["bytes"] > 0 and st["limit"] == 100
    idx.limit = 40                     # Admin stellt kleiner: aufräumen kürzt sofort
    assert idx.trim() == 30 and idx.docs("a") == [] and len(idx.docs("b")) == 30
    idx.limit = 10
    assert idx.trim() == 20 and len(idx.docs("b")) == 10
    t[0] = 10 + SE.IDLE_SECONDS + 1    # 30 Minuten ohne Suche
    assert idx.expire() == 10 and idx.stats()["chats"] == 0
    _fill(idx, "a", _metas(3))
    assert idx.clear() == 3
    idx.limit = SE.clean_limit(0)      # 0 = kein Index
    assert not idx.enabled and _fill(idx, "a", _metas(3)) == ([], 0) and idx.docs("a") == []
    assert SE.clean_limit("x") == SE.DEFAULT_LIMIT and SE.clean_limit(-5) == 0 and SE.clean_limit(10**9) == SE.MAX_LIMIT


def test_doc_caps_long_chats():
    big = _chat("a", "t", *(["x" * SE.MSG_CHARS * 2] * 40))
    d = SE.make_doc(big)
    assert len(d.body) <= SE.CHAT_CHARS + 40


# ---------------------------------------------------------------- Farben
def test_colors():
    assert len(CO.COLORS) == 12 and set(CO.NAMES_DE) == set(CO.COLORS)
    assert CO.clean(" Blue ") == "blue" and CO.clean("#4f9cf9") == "" and CO.clean(None) == ""
    assert CO.order("red") == 0 and CO.order("") == 12

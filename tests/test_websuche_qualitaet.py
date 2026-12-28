"""Suchqualität der Websuche (websearch.py, tools/web.py): Bereinigung ganzer Fragen, Relevanzfilter, Fachbereiche,
Zustand der Engines und der Testsatz mit Messskript (tests/websuche_messen.py) – ohne Netz und ohne Home Assistant.
Die Suchtexte sind erfundene Beispiele."""
from __future__ import annotations

import asyncio
import importlib.util
import json
import pathlib
import types

import pytest
from _lm import load

WS = load("websearch")
W = load("tools.web")
HERE = pathlib.Path(__file__).resolve().parent


@pytest.fixture(autouse=True)
def _frisch():
    W.PAUSES.clear()
    W.CACHE._d.clear()
    WS.HEALTH.clear()
    yield
    W.PAUSES.clear()
    W.CACHE._d.clear()
    WS.HEALTH.clear()


# ------------------------------------------------------------------------------------------- Bereinigung
@pytest.mark.parametrize("frage,erwartet", [
    ("Wie sind die Öffnungszeiten der Stadtbibliothek Göttingen?", "Öffnungszeiten Stadtbibliothek Göttingen"),
    ("Wie lange muss man ein Ei kochen, damit es weich ist?", "lange Ei kochen weich"),
    ("How do I undo the last git commit but keep the changes?", "undo last git commit keep changes"),
    ("What is the half-life of carbon-14?", "half-life carbon-14"),
    ("Wer ist eigentlich Die Zeit?", "Die Zeit"),  # groß mitten im Satz: Eigenname bleibt
])
def test_questions_become_keywords(frage, erwartet):
    assert WS.clean_query(frage) == (erwartet, True)


@pytest.mark.parametrize("text", [
    "Stadtbibliothek Göttingen Öffnungszeiten",  # schon Stichwörter
    "Home Assistant",  # zu kurz
    "Was ist das?",  # es bliebe nichts übrig
    'Wie heißt der Song "Wie es ist"?',  # Anführungszeichen: unverändert
    "die ärzte konzert",  # kein Fragezeichen
    # Titel und Namen mit Fragewort vorn: ohne Fragezeichen nie kürzen
    "Will Smith Filme 2026",
    "How I Met Your Mother Besetzung",
    "Wer wird Millionär Kandidaten",
    "Can Dündar Interview aktuell",
    "Wie sind die Öffnungszeiten der Stadtbibliothek Göttingen",  # auch eine Frage ohne Fragezeichen bleibt
])
def test_cleaning_leaves_other_texts_alone(text):
    assert WS.clean_query(text) == (" ".join(text.split()), False)


def test_query_terms_keep_short_capitals_and_numbers():
    assert WS.query_terms("Was kostet KI für die EU in 2025 und 5G?") == ["kostet", "ki", "eu", "2025", "5g"]
    assert WS.query_terms("Wie ist das?") == []


def test_term_matches_handles_umlauts_stems_and_short_words():
    text = WS.normalize("Stadtbibliothek Goettingen – Öffnungszeit heute / gdl-streik")
    assert WS.term_matches(WS.query_terms("Öffnungszeiten Stadtbibliothek Göttingen"), text) == 3
    assert WS.term_matches(["gdl"], text) == 1 and WS.term_matches(["ei"], WS.normalize("eine Seite")) == 0


# ------------------------------------------------------------------------------------------- Relevanzfilter
def _r(titel, auszug="", url="https://x.example/"):
    return {"titel": titel, "url": url, "auszug": auszug}


DUDEN = [_r("wie – Schreibung, Definition", "Konjunktion", "https://duden.example/wie"),
         _r("WIE Synonyme", "", "https://syn.example/wie")]


def test_hits_without_any_word_drop_when_enough_relevant_remain():
    good = [_r(f"Stadtbibliothek Göttingen {i}") for i in range(3)]
    res, n = WS.rank_relevant(DUDEN[:1] + good + DUDEN[1:], "Wie sind die Öffnungszeiten der Stadtbibliothek Göttingen?")
    assert res == good and n == 2


def test_few_relevant_hits_move_the_rest_to_the_back():
    good = [_r("x", "", "https://stadt.example/stadtbibliothek-goettingen")]
    res, n = WS.rank_relevant(DUDEN + good, "Stadtbibliothek Göttingen")
    assert res == good + DUDEN and n == 0


def test_never_all_hits_are_dropped():
    assert WS.rank_relevant(DUDEN, "Stadtbibliothek Göttingen") == (DUDEN, 0)
    assert WS.rank_relevant(DUDEN, "wie was?") == (DUDEN, 0)  # keine tragenden Wörter: nichts filtern
    assert WS.rank_relevant([], "x y z") == ([], 0)


# ------------------------------------------------------------------------------------------- Einstellung, Bereiche
def test_new_settings_default_and_clean():
    c = WS.clean({})
    # Bereinigung Standard aus (Messung 23.12.2026), Relevanzfilter an
    assert c["query_clean"] is False and c["relevance"] is True and c["areas"] == {}
    c = WS.clean({"query_clean": False, "relevance": 0, "areas": {"it": "stackoverflow, SuperUser,,", "quatsch": "x",
                                                                  "wissen": ""}})
    assert c["query_clean"] is False and c["relevance"] is False and c["areas"] == {"it": ["stackoverflow", "superuser"]}
    v = WS.view({"areas": {"it": ["stackoverflow"]}})
    assert v["area_list"] == list(WS.AREAS) and v["area_suggest"]["it"] and v["engine_health"] == []


def test_area_engines_count_as_widening():
    old = {"provider": "searxng", "searxng_url": "http://s"}
    new = {**old, "areas": {"wissen": ["wikipedia"]}}
    assert "wikipedia" in WS.reachable(new) and "wikipedia" not in WS.reachable(old)
    assert any("wikipedia" in x for x in WS.widened(old, new))


@pytest.mark.parametrize("v,erwartet", [("it", "it"), ("Science", "wissenschaft"), ("Wissen", "wissen"),
                                        ("allgemein", ""), (None, ""), ("quatsch", "")])
def test_area_of(v, erwartet):
    assert WS.area_of(v) == erwartet


def test_add_area_appends_without_paused_or_doubles():
    cfg = {"areas": {"it": ["stackoverflow", "bing", "superuser"]}}
    plan = {"engines": ["bing", "yahoo"], "paused": [], "spare": []}
    p, note = WS.add_area(cfg, plan, "it", {"superuser"})
    assert p["engines"] == ["bing", "yahoo", "stackoverflow"] and p["area"] == ["stackoverflow"] and not note
    p, note = WS.add_area(cfg, plan, "wissen", set())
    assert p is plan and "nicht eingerichtet" in note
    assert WS.add_area(cfg, plan, "", set()) == (plan, "")


# ------------------------------------------------------------------------------------------- Zustand der Engines
def test_engine_health_report():
    h = WS.EngineHealth()
    h.ok("bing", wall=1000.0)
    h.fail("bing", "CAPTCHA", wall=1600.0)
    h.record(["yahoo", "brave"], {"brave": "timeout", "qwant": "access denied"}, wall=1700.0)
    rows = {r["engine"]: r for r in h.report(wall=1720.0)}
    assert rows["bing"]["status"] == "gesperrt" and rows["bing"]["grund"] == "CAPTCHA" and rows["bing"]["pause_min"] == 28
    assert rows["bing"]["ok_min"] == 12 and rows["bing"]["err_min"] == 2 and rows["bing"]["fehler_24h"] == 1
    assert rows["yahoo"]["status"] == "ok" and rows["yahoo"]["grund"] == "" and rows["yahoo"]["err_min"] is None
    assert rows["brave"]["status"] == "gesperrt" and rows["qwant"]["status"] == "gesperrt"
    later = {r["engine"]: r for r in h.report(wall=1720.0 + 25 * 3600)}
    assert later["bing"]["status"] == "fehler" and later["bing"]["fehler_24h"] == 0 and later["bing"]["pause_min"] == 0


def test_engine_health_is_bounded():
    h = WS.EngineHealth()
    for i in range(WS.HEALTH_MAX + 10):
        h.fail(f"e{i}", "x", wall=1.0)
    assert len(h.report(wall=2.0)) == WS.HEALTH_MAX


# ------------------------------------------------------------------------------------------- Werkzeug
class _Resp:
    def __init__(self, body):
        self.status, self._body = 200, body

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def json(self, content_type=None):
        return self._body


class _Session:
    def __init__(self, *bodies):
        self.bodies, self.calls = list(bodies), []

    def get(self, url, **kw):
        self.calls.append({"url": url, **kw})
        return _Resp(self.bodies.pop(0))


def _ctx(session, **search):
    cfg = {"provider": "searxng", "searxng_url": "http://searxng:8080/", **search}
    return types.SimpleNamespace(manager=types.SimpleNamespace(config=types.SimpleNamespace(data={"search": cfg})),
                                 session=session, run=types.SimpleNamespace())


def _hit(title, url, content=""):
    return {"title": title, "url": url, "content": content, "engine": "bing", "engines": ["bing"]}


BODY = {"results": [_hit("wie – Duden", "https://duden.example/wie")]
        + [_hit(f"Stadtbibliothek Göttingen {i}", f"https://stadt.example/{i}") for i in range(3)],
        "unresponsive_engines": [["startpage", "CAPTCHA"]]}
FRAGE = "Wie sind die Öffnungszeiten der Stadtbibliothek Göttingen?"


def test_search_sends_keywords_and_filters_hits():
    s = _Session(BODY)
    res = asyncio.run(W.web_search(_ctx(s, query_clean=True), {"anfrage": FRAGE}))
    assert s.calls[0]["params"]["q"] == "Öffnungszeiten Stadtbibliothek Göttingen"
    assert res["anfrage"] == FRAGE and res["suchtext"] == "Öffnungszeiten Stadtbibliothek Göttingen"
    assert [r["url"] for r in res["ergebnisse"]] == [f"https://stadt.example/{i}" for i in range(3)]
    assert res["ohne_bezug_ausgelassen"] == 1
    rows = {r["engine"]: r["status"] for r in WS.HEALTH.report()}
    assert rows == {"bing": "ok", "startpage": "gesperrt", "yahoo": "ok"}


def test_cleaning_is_off_by_default_filter_on():
    s = _Session(BODY)
    res = asyncio.run(W.web_search(_ctx(s), {"anfrage": FRAGE}))
    assert s.calls[0]["params"]["q"] == FRAGE and "suchtext" not in res
    assert res["ohne_bezug_ausgelassen"] == 1


def test_both_helpers_can_be_switched_off():
    s = _Session(BODY)
    res = asyncio.run(W.web_search(_ctx(s, query_clean=False, relevance=False), {"anfrage": FRAGE}))
    assert s.calls[0]["params"]["q"] == FRAGE and "suchtext" not in res and "ohne_bezug_ausgelassen" not in res
    assert len(res["ergebnisse"]) == 4


def test_area_adds_its_engines_only_when_configured():
    s = _Session(BODY, BODY)
    res = asyncio.run(W.web_search(_ctx(s, areas={"it": ["stackoverflow"]}), {"anfrage": "git reset soft", "bereich": "it"}))
    assert s.calls[0]["params"]["engines"].split(",") == ["bing", "startpage", "yahoo", "stackoverflow"]
    assert res["bereich"] == "it"
    W.PAUSES.clear()
    res = asyncio.run(W.web_search(_ctx(s), {"anfrage": "git reset hard", "bereich": "it"}))
    assert "stackoverflow" not in s.calls[1]["params"]["engines"] and "nicht eingerichtet" in res["hinweis"]
    assert "bereich" not in res


def test_tool_asks_for_keywords_and_offers_areas():
    t = load("tools").REGISTRY["web_search"]
    props = t.parameters["properties"]
    assert "Stichwörter" in t.description and "Stichwörter" in props["anfrage"]["description"]
    assert props["bereich"]["enum"] == ["allgemein", *WS.AREAS] and t.parameters["required"] == ["anfrage"]


# ------------------------------------------------------------------------------------------- Testsatz und Messskript
def _messen():
    spec = importlib.util.spec_from_file_location("websuche_messen", HERE / "websuche_messen.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SATZ = json.loads((HERE / "fixtures" / "websuche_testsatz.json").read_text(encoding="utf-8"))


def test_testsatz_is_complete():
    fragen = SATZ["fragen"]
    assert len(fragen) >= 20 and len({f["id"] for f in fragen}) == len(fragen)
    assert {f["sprache"] for f in fragen} == {"de", "en"}
    assert {"Alltag/lokal", "Nachrichten", "IT", "Wissenschaft", "Verwaltung/Recht", "Produktvergleich"} <= \
        {f["kategorie"] for f in fragen}
    for f in fragen:
        assert f["frage"] and f["stichworte"] and f["passt"] and all(f["passt"])
        assert f.get("bereich", "it") in WS.AREAS
        assert WS.clean_query(f["frage"])[1], f["id"]  # jede Frage ist als Frage erkennbar


def test_measurement_scores_offline():
    m = _messen()
    f = SATZ["fragen"][0]
    gut = {"titel": "Stadtbibliothek Göttingen", "url": "https://stadt.example/", "auszug": ""}
    lauf = {"engines": ["bing"], "bereiche": {}, "anfragen": 3, "fragen": {f["id"]: {
        "formen": {"frage": f["frage"], "bereinigt": WS.clean_query(f["frage"])[0], "stichworte": f["stichworte"]},
        "roh": {"frage|bing": {"treffer": DUDEN}, "bereinigt|bing": {"treffer": DUDEN + [gut]},
                "stichworte|bing": {"treffer": [gut]}}}}}
    a = m.auswerten(WS, {"fragen": [f]}, lauf)["bing"]
    assert a["A vorher: ganze Frage"]["p5"] == 0 and a["A vorher: ganze Frage"]["bezugslos"] == 2
    assert a["B Frage bereinigt"]["p5"] == pytest.approx(0.2) and a["B Frage bereinigt"]["treffer5"] == 1
    # nur ein passender Treffer: die anderen rutschen nach hinten, bleiben aber in den Top 5
    assert a["C bereinigt + Relevanzfilter"]["bezugslos"] == 2 and a["C bereinigt + Relevanzfilter"]["p5"] == pytest.approx(0.2)
    assert "F bereinigt + Filter + Bereich" not in a
    assert "Variante" in m.bericht({"bing": a}, lauf)


def test_measurement_respects_the_minimum_pause():
    m = _messen()
    assert m.Abfrager("http://x", 0.5).pause == m.MIN_PAUSE == 3.0

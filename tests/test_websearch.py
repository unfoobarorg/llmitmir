"""Recherchestufen der Websuche (websearch.py, tools/web.py, ADR-0009) – ohne Netz und ohne Home Assistant.

Die Antworten sind verkürzte Beispiele aus dem Heimtest vom 27.11.2026 (SearXNG 2026.11.26): CAPTCHA, „too many requests“,
„access denied“, Infobox, leere Antwort. Suchtexte darin sind erfundene Beispiele.
"""
from __future__ import annotations

import asyncio
import types

import pytest
from _lm import load

WS = load("websearch")
W = load("tools.web")


def _hit(url, engines, title="Titel", content="Auszug", date=None):
    h = {"title": title, "url": url, "content": content, "engine": engines[0], "engines": engines}
    if date:
        h["publishedDate"] = date
    return h


OK = {"results": [_hit("https://a.example/1", ["bing", "yahoo"], "Eins"), _hit("https://b.example/2", ["startpage"], "Zwei"),
                  _hit("https://c.example/3", ["bing"], "Drei", date="2026-11-04T10:00:00")],
      "unresponsive_engines": []}
CAPTCHA = {"results": [_hit("https://a.example/1", ["bing"])], "unresponsive_engines": [["duckduckgo", "CAPTCHA"]]}
BLOCKED = {"results": [_hit("https://a.example/1", ["bing"])],
           "unresponsive_engines": [["brave", "too many requests"], ["google", "access denied"]]}
ALL_DOWN = {"results": [], "unresponsive_engines": [["bing", "CAPTCHA"], ["startpage", "access denied"],
                                                     ["yahoo", "too many requests"]]}
EMPTY = {"results": [], "unresponsive_engines": []}
INFOBOX = {"results": [], "answers": ["42", {"answer": "3 km = 3000 m"}],
           "infoboxes": [{"infobox": "Zugspitze", "content": "Höchster Berg Deutschlands.",
                          "urls": [{"title": "Wikipedia", "url": "https://de.wikipedia.org/wiki/Zugspitze"}]}],
           "unresponsive_engines": []}


async def _nop(_s):
    return None


@pytest.fixture(autouse=True)
def _frisch(monkeypatch):
    W.PAUSES.clear()
    WS.DDG.clear()
    monkeypatch.setattr(W, "_pause", _nop)
    W.CACHE._d.clear()
    W._SEM = None
    yield


# ------------------------------------------------------------------------------------------- Einstellung
def test_clean_defaults_and_garbage():
    c = WS.clean(None)
    assert c == {"provider": "duckduckgo", "searxng_url": "", "depth_default": "normal", "depth_max": "gruendlich",
                 "ddg_fallback": True, "engines": {}, "query_clean": False, "relevance": True, "areas": {}}
    # halbe oder kaputte Eingaben (Auto-Save beim Tippen) lehnen nie ab, sie fallen auf die Vorgabe zurück
    c = WS.clean({"provider": "x", "searxng_url": "  http://sear ", "depth_default": 7, "depth_max": "tief",
                  "engines": {"schnell": 5, "normal": "bing;;,  Y a h o o!!", "bogus": ["x"]}})
    assert c["provider"] == "duckduckgo" and c["searxng_url"] == "http://sear"
    assert c["depth_max"] == "gruendlich" and c["depth_default"] == "normal"
    assert "bogus" not in c["engines"] and "schnell" not in c["engines"]
    assert c["engines"]["normal"] == ["bing"]  # „Y a h o o!!“ ist kein gültiger Name (Ausrufezeichen)


def test_clean_caps_the_default_at_the_maximum_and_drops_default_lists():
    c = WS.clean({"depth_default": "gruendlich", "depth_max": "schnell",
                  "engines": {"schnell": ["bing", "startpage"], "normal": ["bing", "mojeek"]}})
    assert c["depth_default"] == "schnell"
    assert c["engines"] == {"normal": ["bing", "mojeek"]}  # „schnell“ entspricht der Vorgabe und wird nicht gespeichert


def test_ddg_fallback_flag_is_kept():
    assert WS.clean({"ddg_fallback": False})["ddg_fallback"] is False
    assert WS.clean({})["ddg_fallback"] is True


def test_parse_engines_text_dedupe_and_limit():
    assert WS.parse_engines("Bing, startpage\nbing;semantic scholar") == ["bing", "startpage", "semantic scholar"]
    assert len(WS.parse_engines([f"e{i}" for i in range(40)])) == WS.MAX_ENGINES
    assert WS.parse_engines(None) == [] and WS.parse_engines(5) == []


def test_view_fills_lists_and_offers_defaults_for_reset():
    v = WS.view({"engines": {"schnell": ["mojeek"]}})
    assert v["engines"]["schnell"] == ["mojeek"] and v["engines"]["normal"] == WS.DEFAULT_ENGINES["normal"]
    assert v["engine_defaults"]["schnell"] == ["bing", "startpage"]
    # was die Oberfläche zurückschickt, ergibt dieselbe Einstellung
    assert WS.clean(v) == WS.clean({"engines": {"schnell": ["mojeek"]}})


def test_default_stages_grow_and_match_the_documented_sizes():
    n = [len(WS.DEFAULT_ENGINES[s]) for s in WS.STAGES]
    assert n[0] <= 2 and 2 <= n[1] <= 3 and n[2] >= 4
    for lo, hi in zip(WS.STAGES, WS.STAGES[1:]):
        assert set(WS.DEFAULT_ENGINES[lo]) <= set(WS.DEFAULT_ENGINES[hi])


# ------------------------------------------------------------------------------------------- Stufe wählen
@pytest.mark.parametrize("raw,want", [("schnell", "schnell"), ("Gründlich", "gruendlich"), ("tief", "gruendlich"),
                                      ("2", "normal"), (3, "gruendlich"), (" NORMAL ", "normal")])
def test_stage_of_understands_what_models_send(raw, want):
    assert WS.stage_of(raw) == want


def test_stage_of_unknown_is_none():
    assert WS.stage_of("mega") is None and WS.stage_of(None) is None and WS.stage_of("") is None


def test_resolve_stage_default_request_and_cap():
    assert WS.resolve_stage({}, None) == ("normal", "")
    assert WS.resolve_stage({}, "schnell") == ("schnell", "")
    assert WS.resolve_stage({}, "gruendlich") == ("gruendlich", "")
    cap = {"depth_max": "normal"}
    stage, note = WS.resolve_stage(cap, "gruendlich")
    assert stage == "normal" and "begrenzt" in note
    stage, note = WS.resolve_stage({"depth_default": "schnell", "depth_max": "schnell"}, None)
    assert stage == "schnell" and note == ""
    stage, note = WS.resolve_stage({}, "mega")
    assert stage == "normal" and "Unbekannte Tiefe" in note


def test_deep_limit_after_three_deep_searches():
    assert WS.apply_deep_limit("gruendlich", 2) == ("gruendlich", "")
    stage, note = WS.apply_deep_limit("gruendlich", 3)
    assert stage == "normal" and "gründliche Suchen" in note
    assert WS.apply_deep_limit("normal", 9) == ("normal", "")


# ------------------------------------------------------------------------------------------- Sperr-Pausen
def test_pause_lengths():
    assert WS.pause_seconds("CAPTCHA") == WS.PAUSE_CAPTCHA
    assert WS.pause_seconds("too many requests") == WS.PAUSE_BLOCKED
    assert WS.pause_seconds("access denied") == WS.PAUSE_BLOCKED
    assert WS.pause_seconds("timeout") == WS.PAUSE_OTHER and WS.pause_seconds("") == WS.PAUSE_OTHER


def test_pauses_expire():
    p = WS.Pauses()
    p.mark("brave", "too many requests", now=100.0)
    p.mark("duckduckgo", "CAPTCHA", now=100.0)
    assert p.active(now=101.0) == {"brave", "duckduckgo"}
    assert p.active(now=100.0 + WS.PAUSE_BLOCKED + 1) == {"duckduckgo"}
    assert p.active(now=100.0 + WS.PAUSE_CAPTCHA + 1) == set()


def test_pause_never_gets_shorter():
    p = WS.Pauses()
    p.mark("x", "CAPTCHA", now=0.0)
    p.mark("x", "timeout", now=1.0)
    assert p.active(now=WS.PAUSE_OTHER + 5) == {"x"}


def test_plan_without_pauses_is_the_stage_list():
    assert WS.plan_engines({}, "normal", set()) == {"engines": ["bing", "startpage", "yahoo"], "paused": [], "spare": []}


def test_plan_replaces_a_paused_engine_from_a_higher_stage():
    plan = WS.plan_engines({}, "normal", {"yahoo"})
    assert plan["paused"] == ["yahoo"] and plan["spare"] == ["mojeek"]
    assert plan["engines"] == ["bing", "startpage", "mojeek"]


def test_plan_takes_no_spare_above_the_admins_maximum():
    plan = WS.plan_engines({"depth_max": "normal"}, "normal", {"yahoo"})
    assert plan["engines"] == ["bing", "startpage"] and plan["spare"] == []


def test_plan_uses_only_listed_engines_never_a_foreign_one():
    cfg = {"engines": {"schnell": ["bing"], "normal": ["bing", "startpage"], "gruendlich": ["bing", "startpage", "mojeek"]}}
    plan = WS.plan_engines(cfg, "schnell", {"bing"})
    assert plan["engines"] == ["startpage"]
    assert set(plan["engines"]) <= {"bing", "startpage", "mojeek"}
    assert "google" not in WS.plan_engines(cfg, "gruendlich", set())["engines"]


def test_plan_can_end_up_empty():
    plan = WS.plan_engines({"depth_max": "schnell"}, "schnell", {"bing", "startpage"})
    assert plan["engines"] == []


# ------------------------------------------------------------------------------------------- Antwort lesen
def test_parse_ok_response():
    p = WS.parse_response(OK, 2)
    assert [r["titel"] for r in p["results"]] == ["Eins", "Zwei"]
    assert p["results"][0]["engines"] == ["bing", "yahoo"]
    assert p["seen"] == ["bing", "yahoo", "startpage"]  # auch Engines der abgeschnittenen Treffer zählen als antwortend
    assert p["failed"] == {}
    full = WS.parse_response(OK, 20)["results"]
    assert full[2]["datum"] == "2026-11-04" and "datum" not in full[0]


def test_parse_failed_engines():
    assert WS.parse_response(CAPTCHA)["failed"] == {"duckduckgo": "CAPTCHA"}
    assert WS.parse_response(BLOCKED)["failed"] == {"brave": "too many requests", "google": "access denied"}
    assert WS.parse_response({"unresponsive_engines": [["x"]]})["failed"] == {"x": "ausgefallen"}


def test_parse_answers_and_infoboxes():
    p = WS.parse_response(INFOBOX)
    assert p["answers"] == ["42", "3 km = 3000 m"]
    assert p["infoboxes"] == [{"titel": "Zugspitze", "text": "Höchster Berg Deutschlands.",
                               "url": "https://de.wikipedia.org/wiki/Zugspitze"}]


def test_parse_survives_garbage():
    for bad in (None, [], "x", {"results": "x"}, {"results": [None, 1, {"title": "ohne URL"}]},
                {"answers": [None, {}], "infoboxes": ["x", {}], "unresponsive_engines": ["x", None, []]}):
        p = WS.parse_response(bad)
        assert p["results"] == [] and p["answers"] == [] and p["infoboxes"] == []


def test_excerpt_is_cut():
    p = WS.parse_response({"results": [_hit("https://a.example", ["bing"], content="x" * 900)]})
    assert len(p["results"][0]["auszug"]) == WS.EXCERPT


def test_build_result_names_ok_and_failed_engines():
    p = WS.parse_response(CAPTCHA)
    r = WS.build_result("frage", "gruendlich", p, ["bing", "duckduckgo"], ["Hinweis eins.", ""])
    assert r["tiefe"] == "gruendlich" and r["engines_ok"] == ["bing"]
    assert r["engines_ausgefallen"] == {"duckduckgo": "CAPTCHA"} and r["hinweis"] == "Hinweis eins."
    assert "antworten" not in r and "infoboxen" not in r
    quiet = WS.build_result("frage", "normal", WS.parse_response(OK), ["bing"], ["", ""])
    assert "engines_ausgefallen" not in quiet and "hinweis" not in quiet


def test_summary_line():
    r = WS.build_result("f", "gruendlich", WS.parse_response(CAPTCHA), ["bing", "duckduckgo"], [])
    assert WS.summary(r) == "Gründlich · 1 Engine, 1 ausgefallen"
    assert WS.summary({"tiefe": "normal", "engines_ok": ["a", "b"]}) == "Normal · 2 Engines"
    assert WS.summary({"rueckfall": "duckduckgo"}) == "Rückfall DuckDuckGo"
    assert WS.summary("Keine Ergebnisse") == "" and WS.summary({"ergebnisse": []}) == ""


def test_probe_report():
    rows = WS.probe_report(["bing", "duckduckgo", "mojeek"], {"failed": {"duckduckgo": "CAPTCHA"}, "seen": ["bing"]})
    assert rows == [{"engine": "bing", "status": "ok"}, {"engine": "duckduckgo", "status": "CAPTCHA"},
                    {"engine": "mojeek", "status": "keine Treffer"}]


# ------------------------------------------------------------------------------------------- Zwischenspeicher, Zeitraum
def test_cache_ttl_and_size():
    c = WS.Cache(seconds=10, size=2)
    c.put(("a",), {"x": 1}, now=0.0)
    assert c.get(("a",), now=5.0) == {"x": 1} and c.get(("a",), now=11.0) is None
    c.put(("a",), {}, now=20.0)
    c.put(("b",), {}, now=21.0)
    c.put(("c",), {}, now=22.0)
    assert c.get(("a",), now=22.5) is None and c.get(("c",), now=22.5) == {}


def test_cache_key_ignores_case_and_spaces_but_not_stage_or_engines():
    k = lambda q, st="normal", en=("bing",): WS.cache_key("u", q, st, "de", "", list(en))  # noqa: E731
    assert k("Wie  hoch ist") == k("wie hoch ist")
    assert k("x") != k("x", "schnell") and k("x") != k("x", en=("bing", "yahoo"))


def test_time_range():
    assert [WS.time_range_of(v) for v in ("Woche", "month", "jahr", "gestern", None)] == ["week", "month", "year", "", ""]


# ------------------------------------------------------------------------------------------- Werkzeug
class _Resp:
    def __init__(self, status=200, body=None, text=""):
        self.status, self._body, self._text = status, body, text

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def json(self, content_type=None):
        if isinstance(self._body, Exception):
            raise self._body
        return self._body

    async def text(self):
        return self._text


class _Session:
    """Antwortet der Reihe nach; eine Ausnahme als Antwort wird beim Aufruf geworfen."""

    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []

    def _next(self, kind, url, **kw):
        self.calls.append({"kind": kind, "url": url, **kw})
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    def get(self, url, **kw):
        return self._next("get", url, **kw)

    def post(self, url, **kw):
        return self._next("post", url, **kw)


def _ctx(session, **search):
    cfg = {"provider": "searxng", "searxng_url": "http://searxng:8080/", **search}
    return types.SimpleNamespace(manager=types.SimpleNamespace(config=types.SimpleNamespace(data={"search": cfg})),
                                 session=session, run=types.SimpleNamespace())


def _go(ctx, **args):
    return asyncio.run(W.web_search(ctx, {"anfrage": "beispiel", **args}))


def _engines(call):
    return call["params"]["engines"].split(",")


DDG_HTML = ('<a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fd.example%2F1">DDG Eins</a>'
            '<a class="result__snippet">Auszug</a>')


def test_default_search_asks_the_normal_stage():
    s = _Session(_Resp(body=OK))
    res = _go(_ctx(s))
    assert res["tiefe"] == "normal" and [r["titel"] for r in res["ergebnisse"]][:2] == ["Eins", "Zwei"]
    call = s.calls[0]
    assert call["url"] == "http://searxng:8080/search" and _engines(call) == ["bing", "startpage", "yahoo"]
    assert call["params"]["format"] == "json" and call["params"]["language"] == "de" and "time_range" not in call["params"]
    assert call["timeout"].total == WS.TIMEOUT
    assert res["engines_ok"] == ["bing", "startpage", "yahoo"]


@pytest.mark.parametrize("stage,n", [("schnell", 2), ("normal", 3), ("gruendlich", 6)])
def test_each_stage_asks_its_engines(stage, n):
    s = _Session(_Resp(body=OK))
    res = _go(_ctx(s), tiefe=stage)
    assert res["tiefe"] == stage and len(_engines(s.calls[0])) == n


def test_depth_is_capped_by_the_admin():
    s = _Session(_Resp(body=OK))
    res = _go(_ctx(s, depth_max="normal"), tiefe="gruendlich")
    assert res["tiefe"] == "normal" and "begrenzt" in res["hinweis"] and len(_engines(s.calls[0])) == 3


def test_admin_engine_lists_are_used():
    s = _Session(_Resp(body=OK))
    _go(_ctx(s, engines={"normal": ["mojeek", "bing"]}))
    assert _engines(s.calls[0]) == ["mojeek", "bing"]


def test_stage_hits_and_infobox_reach_the_model():
    many = {"results": [_hit(f"https://x.example/{i}", ["bing"]) for i in range(30)], "unresponsive_engines": []}
    res = _go(_ctx(_Session(_Resp(body=many))), tiefe="schnell")
    assert len(res["ergebnisse"]) == WS.HITS["schnell"]
    res = _go(_ctx(_Session(_Resp(body=many))), tiefe="gruendlich", anfrage="andere")
    assert len(res["ergebnisse"]) == WS.HITS["gruendlich"]
    res = _go(_ctx(_Session(_Resp(body=INFOBOX))), anfrage="Zugspitze")
    assert res["infoboxen"][0]["titel"] == "Zugspitze" and res["antworten"] and res["ergebnisse"] == []


def test_time_range_and_language_are_passed():
    s = _Session(_Resp(body=OK))
    res = _go(_ctx(s), zeitraum="woche", sprache="en")
    assert s.calls[0]["params"]["time_range"] == "week" and s.calls[0]["params"]["language"] == "en"
    assert "Zeitraum" in res["hinweis"]
    s = _Session(_Resp(body=OK))
    res = _go(_ctx(s), zeitraum="vorgestern", anfrage="x")
    assert "time_range" not in s.calls[0]["params"] and "unbekannt" in res["hinweis"]


def test_failed_engine_is_reported_and_paused_for_the_next_search():
    s = _Session(_Resp(body=CAPTCHA), _Resp(body=OK))
    first = _go(_ctx(s), tiefe="gruendlich")
    assert first["engines_ausgefallen"] == {"duckduckgo": "CAPTCHA"} and "duckduckgo" not in first["engines_ok"]
    assert "duckduckgo" in W.PAUSES.active()
    second = _go(_ctx(s), tiefe="gruendlich", anfrage="andere Frage")
    assert "duckduckgo" not in _engines(s.calls[1])
    assert "ausgelassen" in second["hinweis"] and "duckduckgo" in second["hinweis"]


def test_blocked_engine_gets_a_spare_from_a_higher_stage():
    bad = {"results": [_hit("https://a.example", ["bing"])], "unresponsive_engines": [["yahoo", "too many requests"]]}
    s = _Session(_Resp(body=bad), _Resp(body=OK))
    _go(_ctx(s), tiefe="normal")
    _go(_ctx(s), tiefe="normal", anfrage="zweite")
    assert _engines(s.calls[1]) == ["bing", "startpage", "mojeek"]


def test_retry_with_spare_when_the_first_attempt_gave_nothing():
    first = {"results": [], "unresponsive_engines": [["bing", "CAPTCHA"], ["startpage", "access denied"]]}
    s = _Session(_Resp(body=first), _Resp(body=OK))
    res = _go(_ctx(s), tiefe="schnell")
    assert len(s.calls) == 2 and res["ergebnisse"]
    assert _engines(s.calls[1]) == ["yahoo", "mojeek"]  # Ersatz je ausgefallener Engine, aus der nächsthöheren Stufe


def test_all_engines_down_falls_back_to_duckduckgo():
    spare_down = {"results": [], "unresponsive_engines": [["mojeek", "CAPTCHA"], ["brave", "too many requests"]]}
    s = _Session(_Resp(body=ALL_DOWN), _Resp(body=spare_down), _Resp(text=DDG_HTML))
    res = _go(_ctx(s), tiefe="schnell")
    assert res["rueckfall"] == "duckduckgo" and res["ergebnisse"][0]["url"] == "https://d.example/1"
    assert "alle befragten Suchmaschinen sind ausgefallen" in res["hinweis"]
    assert s.calls[-1]["kind"] == "post" and "duckduckgo" in s.calls[-1]["url"]


def test_unreachable_searxng_falls_back_to_duckduckgo():
    import aiohttp

    s = _Session(aiohttp.ClientConnectionError("down"), _Resp(text=DDG_HTML))
    res = _go(_ctx(s))
    assert res["rueckfall"] == "duckduckgo" and "Nicht erreichbar" in res["hinweis"]
    assert "searxng:8080" not in res["hinweis"]  # keine Adresse im Text


@pytest.mark.parametrize("reply,needle", [(_Resp(status=403), "403"), (_Resp(status=500), "HTTP 500"),
                                          (_Resp(body=ValueError("kaputt")), "kein JSON"), (_Resp(body=["x"]), "kein JSON")])
def test_searxng_errors_without_fallback_give_a_clear_error(reply, needle):
    res = _go(_ctx(_Session(reply), ddg_fallback=False))
    assert isinstance(res, str) and res.startswith("Fehler: Suche nicht möglich") and needle in res
    assert "searxng:8080" not in res


def test_timeout_is_a_clear_error():
    res = _go(_ctx(_Session(asyncio.TimeoutError()), ddg_fallback=False))
    assert "Zeitüberschreitung" in res


def test_fallback_that_fails_too_names_both():
    s = _Session(_Resp(status=500), _Resp(status=202), _Resp(status=202))
    res = _go(_ctx(s))
    assert res.startswith("Fehler:") and "SearXNG: HTTP 500" in res and "DuckDuckGo: DuckDuckGo hat die automatische Suche gerade gesperrt" in res


def test_everything_paused_means_fallback_without_asking_searxng():
    for e in WS.DEFAULT_ENGINES["schnell"]:
        W.PAUSES.mark(e, "CAPTCHA")
    s = _Session(_Resp(text=DDG_HTML))
    res = _go(_ctx(s, depth_max="schnell"), tiefe="schnell")
    assert res["rueckfall"] == "duckduckgo" and [c["kind"] for c in s.calls] == ["post"]


def test_empty_answer_is_no_error_and_no_fallback():
    s = _Session(_Resp(body=EMPTY))
    assert _go(_ctx(s)) == "Keine Ergebnisse für „beispiel“."
    assert len(s.calls) == 1


def test_duckduckgo_provider_ignores_the_depth_with_a_note():
    s = _Session(_Resp(text=DDG_HTML))
    ctx = _ctx(s, provider="duckduckgo")
    res = _go(ctx, tiefe="gruendlich")
    assert res["ergebnisse"][0]["titel"] == "DDG Eins" and "Tiefe" in res["hinweis"] and "rueckfall" not in res
    s = _Session(_Resp(text=DDG_HTML))
    assert "hinweis" not in _go(_ctx(s, provider="duckduckgo"))


def test_same_search_is_served_from_the_cache():
    s = _Session(_Resp(body=OK))
    ctx = _ctx(s)
    a = _go(ctx, anfrage="Wie hoch ist die Zugspitze")
    b = _go(ctx, anfrage="  wie hoch  ist die zugspitze ")
    assert a == b and len(s.calls) == 1
    _go(_ctx(_Session(_Resp(body=OK))), anfrage="wie hoch ist die zugspitze", tiefe="schnell")  # andere Stufe: neue Anfrage


def test_only_three_deep_searches_per_answer():
    s = _Session(*[_Resp(body=OK) for _ in range(5)])
    ctx = _ctx(s)
    stages = [_go(ctx, tiefe="gruendlich", anfrage=f"frage {i}")["tiefe"] for i in range(5)]
    assert stages == ["gruendlich"] * 3 + ["normal"] * 2
    assert len(_engines(s.calls[3])) == 3
    # eine andere Antwort (anderer Lauf) fängt wieder bei null an
    ctx2 = _ctx(_Session(_Resp(body=OK)))
    assert _go(ctx2, tiefe="gruendlich", anfrage="neu")["tiefe"] == "gruendlich"


def test_cache_hits_do_not_count_as_deep_searches():
    s = _Session(_Resp(body=OK))
    ctx = _ctx(s)
    for _ in range(5):
        assert _go(ctx, tiefe="gruendlich")["tiefe"] == "gruendlich"
    assert len(s.calls) == 1


def test_empty_query():
    assert _go(_ctx(_Session()), anfrage="  ") == "Fehler: leere Suchanfrage"


def test_tool_description_and_schema():
    from lmsec.tools import REGISTRY

    spec = REGISTRY["web_search"].parameters["properties"]
    assert spec["tiefe"]["enum"] == ["schnell", "normal", "gruendlich"]
    assert spec["zeitraum"]["enum"] == ["tag", "woche", "monat", "jahr"]
    assert "gruendlich" in REGISTRY["web_search"].description


# ------------------------------------------------------------------------------------------- Test im Admin-Bereich
def test_probe_reports_each_engine_and_pauses_the_blocked_ones():
    body = {"results": [_hit("https://a.example", ["bing"]), _hit("https://b.example", ["startpage"])],
            "unresponsive_engines": [["duckduckgo", "CAPTCHA"], ["brave", "too many requests"]]}
    s = _Session(_Resp(body=body))
    cfg = {"provider": "searxng", "searxng_url": "http://searxng:8080"}
    res = asyncio.run(W.search_probe(s, cfg))
    status = {r["engine"]: r["status"] for r in res["engines"]}
    assert res["ok"] and status["bing"] == "ok" and status["duckduckgo"] == "CAPTCHA" and status["brave"] == "too many requests"
    assert status["yahoo"] == "keine Treffer"
    assert W.PAUSES.active() == {"duckduckgo", "brave"}
    assert _engines(s.calls[0]) == WS.DEFAULT_ENGINES["gruendlich"]


def test_probe_stops_at_the_admins_maximum_and_needs_searxng():
    s = _Session(_Resp(body=OK))
    asyncio.run(W.search_probe(s, {"provider": "searxng", "searxng_url": "http://x", "depth_max": "schnell"}))
    assert _engines(s.calls[0]) == ["bing", "startpage"]
    res = asyncio.run(W.search_probe(_Session(), {"provider": "duckduckgo"}))
    assert not res["ok"] and "SearXNG" in res["error"]
    res = asyncio.run(W.search_probe(_Session(_Resp(status=403)), {"provider": "searxng", "searxng_url": "http://x"}))
    assert not res["ok"] and "403" in res["error"]


# ------------------------------------------------------------------------------------------- Rückfrage im Admin-Bereich
CR = load("configrev")
SX = {"provider": "searxng", "searxng_url": "http://searxng:8080"}


def test_reachable_follows_the_maximum():
    assert WS.reachable({"depth_max": "schnell"}) == ["bing", "startpage"]
    assert WS.reachable({"depth_max": "normal"}) == ["bing", "startpage", "yahoo"]
    assert WS.reachable({}) == WS.DEFAULT_ENGINES["gruendlich"]


def test_widened_asks_for_more_engines_and_for_the_fallback():
    narrow = {**SX, "depth_max": "normal", "ddg_fallback": False}
    assert WS.widened(narrow, {**narrow, "depth_max": "gruendlich"}) == [
        "die Websuche auf weitere Suchmaschinen ausdehnen: mojeek, brave, duckduckgo"]
    assert WS.widened(narrow, {**narrow, "engines": {"normal": ["bing", "google"]}}) == [
        "die Websuche auf weitere Suchmaschinen ausdehnen: google"]
    assert WS.widened(narrow, {**narrow, "ddg_fallback": True}) == ["bei Ausfall von SearXNG den Suchtext an DuckDuckGo schicken"]


def test_widened_stays_quiet_for_everything_else():
    wide = {**SX}
    assert WS.widened(wide, {**wide, "depth_max": "schnell"}) == []                          # weniger Anbieter
    assert WS.widened(wide, {**wide, "ddg_fallback": False}) == []                          # Rückfall aus
    assert WS.widened(wide, {**wide, "depth_default": "schnell"}) == []                     # nur der Standard
    assert WS.widened(wide, {**wide, "engines": {"gruendlich": ["bing"]}}) == []            # kürzere Liste
    # erste Einrichtung (vorher DuckDuckGo): bewusste Wahl des Dienstes, keine Rückfrage für Listen und Standard-Rückfall
    assert WS.widened({"provider": "duckduckgo"}, {**SX, "ddg_fallback": True}) == []
    assert WS.widened(None, None) == []


def test_admin_save_asks_before_widening_the_web_search():
    cfg = {"search": {**SX, "depth_max": "normal", "ddg_fallback": False}}
    assert CR.admin_sensitive(cfg, {"search": {**SX, "depth_max": "normal", "ddg_fallback": False}}, "u") == []
    what = CR.admin_sensitive(cfg, {"search": {**SX, "depth_max": "gruendlich", "ddg_fallback": True}}, "u")
    assert len(what) == 2 and what[0].startswith("bei Ausfall von SearXNG") and "mojeek" in what[1]

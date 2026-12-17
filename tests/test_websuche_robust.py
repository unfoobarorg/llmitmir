"""Websuche bei Bot-Schutz (websearch.py, tools/web.py) – ohne Netz, nur Attrappen.

Das Lite-HTML ist ein verkürztes, selbst geschriebenes Beispiel im Aufbau der Seite lite.duckduckgo.com/lite/
(Links mit class result-link, Auszug in result-snippet); es wurde nicht gegen eine Live-Antwort geprüft, weil DuckDuckGo
von der Entwicklungsmaschine aus nur die Anomalie-Seite (HTTP 202) lieferte.
"""
from __future__ import annotations

import asyncio
import types

import pytest
from _lm import load

WS = load("websearch")
W = load("tools.web")

LITE = """<html><body><table>
<tr><td valign="top">1.&nbsp;</td><td><a rel="nofollow" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fa.example%2Fdoc%3Fx%3D1&amp;rut=abc" class='result-link'>Erste &amp; <b>Seite</b></a></td></tr>
<tr><td>&nbsp;&nbsp;&nbsp;</td><td class='result-snippet'>Ein <b>Auszug</b> mit &quot;Text&quot;.</td></tr>
<tr><td valign="top">2.&nbsp;</td><td><a class="result-link" rel="nofollow" href="https://b.example/2">Zweite</a></td></tr>
<tr><td>&nbsp;&nbsp;&nbsp;</td><td class="result-snippet">Auszug zwei</td></tr>
<tr><td valign="top">3.&nbsp;</td><td><a class='result-link' href="https://duckduckgo.com/y.js?ad_provider=x">Werbung</a></td></tr>
<tr><td><a href="/lite/?next">Weiter</a></td></tr>
</table></body></html>"""

HTML = ('<a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fd.example%2F1">DDG Eins</a>'
        '<a class="result__snippet">Auszug</a>')
ANOMALY = '<form action="//duckduckgo.com/anomaly.js?sv=lite"><div>Unfortunately, bots use DuckDuckGo too.</div></form>'


@pytest.fixture(autouse=True)
def _frisch():
    WS.DDG.clear()
    yield
    WS.DDG.clear()


async def _nopause(_s):
    return None


# ------------------------------------------------------------------------------------------- Lite-Parser
def test_lite_parser_reads_title_url_and_snippet():
    res = WS.parse_ddg_lite(LITE)
    assert res == [{"titel": "Erste & Seite", "url": "https://a.example/doc?x=1", "auszug": 'Ein Auszug mit "Text".'},
                   {"titel": "Zweite", "url": "https://b.example/2", "auszug": "Auszug zwei"}]  # Werbung und „Weiter“ fehlen


def test_lite_parser_limit_and_empty():
    assert len(WS.parse_ddg_lite(LITE, limit=1)) == 1
    assert WS.parse_ddg_lite(ANOMALY) == [] and WS.parse_ddg_lite("") == []


def test_block_detection():
    assert all(WS.is_ddg_block(s) for s in (202, 403, 429))
    assert not WS.is_ddg_block(200, "<html>Treffer</html>") and not WS.is_ddg_block(500)
    assert WS.is_ddg_block(200, ANOMALY)


# ------------------------------------------------------------------------------------------- Sperrzeit
def test_guard_cools_down_and_reports():
    g = WS.DdgGuard()
    assert g.cooling(now=100) == 0 and g.report() is None
    g.mark(now=100, wall=1000)
    assert 0 < g.cooling(now=130) <= 30 and g.cooling(now=100 + WS.DDG_COOLDOWN + 1) == 0
    assert g.report(wall=1000 + 5 * 60) == {"minuten": 5, "anzahl": 1, "stunden": WS.DDG_REPORT_HOURS}
    assert g.report(wall=1000 + 7 * 3600) is None  # älter als sechs Stunden: kein Hinweis mehr


def test_view_carries_the_admin_hint():
    assert WS.view({})["ddg_block"] is None
    WS.DDG.mark()
    v = WS.view({})["ddg_block"]
    assert v["anzahl"] == 1 and v["minuten"] == 0


# ------------------------------------------------------------------------------------------- _ddg: Wege und Sperre
def _fake_post(monkeypatch, replies):
    calls = []

    async def post(session, url, q):
        calls.append(url)
        return replies.pop(0)

    monkeypatch.setattr(W, "_ddg_post", post)
    return calls


def test_html_ok_needs_no_second_request(monkeypatch):
    calls = _fake_post(monkeypatch, [(HTML, 200, "")])
    res, err = asyncio.run(W._ddg(None, "q", pause=_nopause))
    assert err == "" and res[0]["url"] == "https://d.example/1" and calls == [W.DDG_HTML]


def test_202_falls_back_to_lite(monkeypatch):
    calls = _fake_post(monkeypatch, [(None, 202, ""), (LITE, 200, "")])
    res, err = asyncio.run(W._ddg(None, "q", pause=_nopause))
    assert err == "" and len(res) == 2 and calls == [W.DDG_HTML, W.DDG_LITE]
    assert WS.DDG.cooling() == 0  # Lite hat geholfen: keine Sperrzeit


def test_pause_between_the_two_ways_is_one_to_three_seconds(monkeypatch):
    _fake_post(monkeypatch, [(None, 202, ""), (LITE, 200, "")])
    waits = []

    async def pause(s):
        waits.append(s)

    asyncio.run(W._ddg(None, "q", pause=pause))
    assert len(waits) == 1 and 1 <= waits[0] <= 3


def test_both_blocked_sets_cooldown_and_next_call_sends_nothing(monkeypatch):
    calls = _fake_post(monkeypatch, [(None, 202, ""), (ANOMALY, 200, "")])
    res, err = asyncio.run(W._ddg(None, "q", pause=_nopause))
    assert res is None and "nicht erneut suchen" in err.lower() and "raten" in err
    assert WS.DDG.cooling() > 0 and len(calls) == 2
    for _ in range(10):
        res, err = asyncio.run(W._ddg(None, "q", pause=_nopause))
        assert res is None and "Sperrzeit" in err
    assert len(calls) == 2  # zehn weitere Suchen, keine einzige Anfrage mehr


def test_other_http_error_is_not_a_block(monkeypatch):
    _fake_post(monkeypatch, [(None, 500, "")])
    res, err = asyncio.run(W._ddg(None, "q", pause=_nopause))
    assert res is None and err == "HTTP 500" and WS.DDG.cooling() == 0


def test_unreachable_is_reported_without_second_try(monkeypatch):
    calls = _fake_post(monkeypatch, [(None, 0, "nicht erreichbar")])
    assert asyncio.run(W._ddg(None, "q", pause=_nopause)) == (None, "nicht erreichbar") and len(calls) == 1


def test_web_search_tells_the_model_what_to_do(monkeypatch):
    _fake_post(monkeypatch, [(None, 202, ""), (None, 202, "")])

    async def nopause(_s):
        return None

    monkeypatch.setattr(W, "_pause", nopause)
    ctx = types.SimpleNamespace(manager=types.SimpleNamespace(config=types.SimpleNamespace(data={})), session=None)
    out = asyncio.run(W.web_search(ctx, {"anfrage": "x"}))
    assert out.startswith("Fehler: Suche nicht möglich") and "gesperrt" in out and "raten" in out and "Person" in out



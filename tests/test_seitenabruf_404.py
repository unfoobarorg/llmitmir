"""Seitenabruf bei 404: Vorschläge aus der Website (websearch.py, tools/web.py) – ohne Netz, nur Attrappen."""
from __future__ import annotations

import asyncio

from _lm import load

WS = load("websearch")
W = load("tools.web")


# ------------------------------------------------------------------------------------------- Linkauswahl
LINKS = [("Start", "/"), ("NRPE einrichten", "/de/monitoring/nrpe/"), ("Preise", "/preise"),
         ("Timeout erhöhen", "/de/howto/timeout"), ("Fremd NRPE", "https://other.example/nrpe"),
         ("Mail", "mailto:a@b.example"), ("Anker", "#nrpe"), ("NRPE Timeout", "/de/howto/timeout#x"),
         ("Dieselbe Seite", "/en/monitoring/nrpe/")]


def test_question_words_drop_noise():
    w = WS.question_words("NRPE check timeout, -t Parameter, wie Timeout erhöhen", "https://docs.example/en/monitoring/nrpe/")
    assert "nrpe" in w and "timeout" in w and "monitoring" in w and "wie" not in w and "https" not in w
    assert len(w) == len(set(w))


def test_suggest_links_same_host_scored_deduped():
    got = WS.suggest_links(LINKS, "https://docs.example/", ["nrpe", "timeout"], skip="https://docs.example/en/monitoring/nrpe/")
    urls = [u for _t, u in got]
    assert urls[0] == "https://docs.example/de/howto/timeout"  # zwei Treffer (Text und Pfad) vor einem
    assert "https://docs.example/de/monitoring/nrpe/" in urls
    assert not any("other.example" in u or u.startswith("mailto") for u in urls)
    assert "https://docs.example/en/monitoring/nrpe/" not in urls and "https://docs.example/preise" not in urls
    assert len(urls) == len(set(urls))


def test_suggest_links_limit_and_no_match():
    many = [(f"nrpe {i}", f"/p{i}") for i in range(30)]
    assert len(WS.suggest_links(many, "https://x.example/", ["nrpe"])) == 10
    assert WS.suggest_links(LINKS, "https://docs.example/", ["gibtsnicht"]) == []
    assert WS.suggest_links([], "https://docs.example/", ["nrpe"]) == []


def test_parent_urls():
    assert WS.parent_urls("https://d.example/en/monitoring/nrpe/") == ["https://d.example/en/monitoring/", "https://d.example/"]
    assert WS.parent_urls("https://d.example/seite") == ["https://d.example/"]
    assert WS.parent_urls("https://d.example/") == []


def test_not_found_text():
    t = WS.not_found_text(404, "https://d.example/x", [("Eins", "https://d.example/1")])
    assert "HTTP 404" in t and "nicht raten" in t and "- Eins: https://d.example/1" in t
    assert "kein Link" in WS.not_found_text(410, "https://d.example/x", [])


# ------------------------------------------------------------------------------------------- web_fetch bei 404
def _page(links, status=200, url=None, ctype="text/html"):
    body = "<html><body>" + "".join(f'<a href="{h}">{t}</a>' for t, h in links) + "</body></html>"
    return {"status": status, "data": body.encode(), "cut": False, "ctype": ctype, "charset": "utf-8", "url": url}


def _run_fetch(monkeypatch, pages, url="https://docs.example/en/monitoring/nrpe/"):
    calls = []

    async def fake(ctx, method, u, **kw):
        calls.append((method, u, kw))
        r = pages.get(u, {"status": 404, "data": b"", "cut": False, "ctype": "text/html", "charset": None})
        return {**r, "url": r.get("url") or u}

    monkeypatch.setattr(W, "fetch", fake)
    out = asyncio.run(W.web_fetch(None, {"url": url, "frage": "NRPE check timeout erhöhen"}))
    return out, calls


def test_404_lists_matching_links_from_the_parent(monkeypatch):
    out, calls = _run_fetch(monkeypatch, {"https://docs.example/en/monitoring/": _page(LINKS)})
    assert out.startswith("Fehler: HTTP 404") and "nicht raten" in out
    assert "https://docs.example/de/howto/timeout" in out and "other.example" not in out
    assert len(calls) == 2  # die Seite selbst plus der nächsthöhere Pfad


def test_404_tries_the_home_page_second_and_never_a_third_request(monkeypatch):
    pages = {"https://docs.example/": _page([("Timeout", "/t")])}
    out, calls = _run_fetch(monkeypatch, pages)
    assert [c[1] for c in calls] == ["https://docs.example/en/monitoring/nrpe/", "https://docs.example/en/monitoring/",
                                     "https://docs.example/"]
    assert "https://docs.example/t" in out
    assert all(c[2]["timeout"].total <= 8 for c in calls[1:])  # Zusatzanfragen mit kurzer Zeitgrenze


def test_404_without_matches_still_helps(monkeypatch):
    out, calls = _run_fetch(monkeypatch, {})
    assert "HTTP 404" in out and "nicht raten" in out and "kein Link" in out and len(calls) == 3


def test_404_extra_requests_survive_errors(monkeypatch):
    calls = []

    async def fake(ctx, method, u, **kw):
        calls.append(u)
        if len(calls) == 1:
            return {"status": 404, "data": b"", "cut": False, "ctype": "text/html", "charset": None, "url": u}
        if len(calls) == 2:
            raise asyncio.TimeoutError
        return {"error": "Fehler: Diese Home-Assistant-Instanz nicht per HTTP ansprechen"}

    monkeypatch.setattr(W, "fetch", fake)
    out = asyncio.run(W.web_fetch(None, {"url": "https://docs.example/a/b"}))
    assert "HTTP 404" in out and len(calls) == 3


def test_404_after_redirect_to_another_host_asks_nothing_more(monkeypatch):
    calls = []

    async def fake(ctx, method, u, **kw):
        calls.append(u)
        return {"status": 404, "data": b"", "cut": False, "ctype": "text/html", "charset": None, "url": "https://anders.example/x/y"}

    monkeypatch.setattr(W, "fetch", fake)
    out = asyncio.run(W.web_fetch(None, {"url": "https://docs.example/a/b"}))
    assert "HTTP 404" in out and len(calls) == 1


def test_other_errors_keep_the_short_message(monkeypatch):
    async def fake(ctx, method, u, **kw):
        return {"status": 500, "data": b"", "cut": False, "ctype": "text/html", "charset": None, "url": u}

    monkeypatch.setattr(W, "fetch", fake)
    assert asyncio.run(W.web_fetch(None, {"url": "https://docs.example/a"})) == "Fehler: HTTP 500"

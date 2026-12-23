"""Ursachen einer fehlgeschlagenen SearXNG-Anfrage (Anlass 23.12.2026: nur „nicht erreichbar oder ungültige Antwort“)."""
import asyncio
import errno
import json
import socket

import aiohttp
import pytest

import _lm

WEB = _lm.load("tools.web")
WS = _lm.load("websearch")
I18N = _lm.load("i18n")

CFG = {"provider": "searxng", "searxng_url": "http://suche.example:8080", "ddg_fallback": False}


class Antwort:
    def __init__(self, status=200, body='{"results": []}'):
        self.status, self.body = status, body

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def json(self, content_type=None):
        return json.loads(self.body)


class Sitzung:
    def __init__(self, antwort=None, fehler=None):
        self.antwort, self.fehler = antwort, fehler

    def get(self, url, **kw):
        if self.fehler:
            raise self.fehler
        return self.antwort


def _connector_error(os_error):
    key = type("K", (), {"host": "suche.example", "port": 8080, "ssl": True})()
    return aiohttp.ClientConnectorError(key, os_error)


def probe(session):
    return asyncio.run(WEB.search_probe(session, CFG))["error"]


@pytest.mark.parametrize("session, text", [
    (Sitzung(fehler=_connector_error(socket.gaierror(-2, "Name or service not known"))),
     "DNS-Auflösung fehlgeschlagen: Der Hostname „suche.example“ ist nicht bekannt"),
    (Sitzung(fehler=asyncio.TimeoutError()), "Zeitüberschreitung – SearXNG hat nicht innerhalb von 10 s geantwortet"),
    (Sitzung(fehler=_connector_error(ConnectionRefusedError(errno.ECONNREFUSED, "refused"))), "Verbindung abgelehnt"),
    (Sitzung(fehler=_connector_error(OSError(f"Multiple exceptions: [Errno {errno.ECONNREFUSED}] Connect call failed"))),
     "Verbindung abgelehnt"),
    (Sitzung(fehler=aiohttp.ServerDisconnectedError()), "Nicht erreichbar (ServerDisconnectedError)"),
    (Sitzung(fehler=aiohttp.InvalidURL("x")), "Ungültige Adresse"),
    (Sitzung(Antwort(status=502)), "HTTP 502"),
    (Sitzung(Antwort(status=403)), "HTTP 403: SearXNG lehnt die Anfrage ab"),
    (Sitzung(Antwort(body="<html>")), "Antwort ist kein JSON"),
    (Sitzung(Antwort(body="[1]")), "Antwort ist kein JSON"),
])
def test_probe_names_the_reason(session, text):
    assert probe(session).startswith(text)


def test_403_and_non_json_point_to_search_formats():
    for a in (Antwort(status=403), Antwort(body="<html>")):
        assert "search.formats" in probe(Sitzung(a))


def test_web_search_uses_the_same_reasons_but_never_names_the_host():
    class Ctx:
        session = Sitzung(fehler=_connector_error(socket.gaierror(-2, "unknown")))
        manager = type("M", (), {"config": type("C", (), {"data": {"search": CFG}})()})()
        run = None

    WEB.PAUSES.clear()
    res = asyncio.run(WEB.web_search(Ctx(), {"anfrage": "dns test"}))
    assert res == "Fehler: Suche nicht möglich – SearXNG: DNS-Auflösung des SearXNG-Hostnamens fehlgeschlagen."
    assert "suche.example" not in res


@pytest.mark.parametrize("session", [
    Sitzung(fehler=_connector_error(socket.gaierror(-2, "x"))), Sitzung(fehler=asyncio.TimeoutError()),
    Sitzung(fehler=_connector_error(ConnectionRefusedError())), Sitzung(fehler=aiohttp.InvalidURL("x")),
    Sitzung(fehler=aiohttp.ServerDisconnectedError()), Sitzung(Antwort(status=403)), Sitzung(Antwort(body="x")),
])
def test_every_reason_has_an_english_translation(session):
    de = probe(session)
    en = I18N.tr(de, "en")
    assert en != de and "fehlgeschlagen" not in en and "SearXNG hat" not in en

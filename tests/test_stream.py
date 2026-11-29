"""Antworten, die nach der Denkphase stehen bleiben oder leer enden (provider.py).

Vorher: Lieferte ein Modell nur Gedanken und keinen Text, endete der Lauf still als „fertig“ – im Chat stand nur
„Gedanken“. Blieb ein begonnener Stream stehen, lief der Lauf bis zum Lese-Timeout von 15 Minuten weiter (oder ewig,
wenn der Server die Verbindung mit leeren Stücken offen hielt). Brach die Verbindung mitten in der Antwort ab, fragte
provider.py still noch einmal von vorn, und Text und Gedanken standen doppelt da.
"""
from __future__ import annotations

import asyncio
import json

import aiohttp
import pytest
from _lm import load

prov = load("provider")

THOUGHT = {"choices": [{"delta": {"reasoning_content": "Ich überlege …"}}]}
EMPTY = {"choices": [{"delta": {}}]}  # Stück ohne Inhalt (hält die Verbindung offen, zählt nicht als Ausgabe)


async def _noop(*_a):
    return False


def _guard(agen, stall=None, first=5.0):
    stop, switch = asyncio.Event(), asyncio.Event()
    return prov.guard_stream(agen, stop, switch, first_timeout=first, on_slow=_noop, on_first=_noop, stall_timeout=stall)


def test_a_stream_that_stops_after_its_thoughts_ends_with_an_error():
    async def model():
        yield THOUGHT
        while True:  # danach nur noch leere Stücke: der Server hält die Verbindung offen
            await asyncio.sleep(0.02)
            yield EMPTY

    async def run():
        got = []
        with pytest.raises(prov.ProviderError, match="sendet seit"):
            async for ch in _guard(model(), stall=0.3):
                got.append(ch)
        return got

    got = asyncio.run(asyncio.wait_for(run(), 5))
    assert got[0] == THOUGHT


def test_steady_output_is_not_a_stall():
    async def model():
        for _ in range(10):
            await asyncio.sleep(0.05)
            yield THOUGHT
        yield {"choices": [{"delta": {"content": "Fertig"}, "finish_reason": "stop"}]}

    async def run():
        return [ch async for ch in _guard(model(), stall=0.3)]

    assert len(asyncio.run(run())) == 11  # 0,5 s insgesamt, aber nie 0,3 s Pause


def test_without_stall_timeout_nothing_changes():
    async def model():
        yield THOUGHT
        await asyncio.sleep(0.4)
        yield {"choices": [{"delta": {"content": "Fertig"}}]}

    async def run():
        return [ch async for ch in _guard(model(), stall=None)]

    assert len(asyncio.run(run())) == 2


def test_the_wait_for_the_first_token_is_not_cut_by_the_stall_timeout():
    async def model():
        await asyncio.sleep(0.4)  # länger als stall, aber vor dem ersten Token gilt first_timeout
        yield {"choices": [{"delta": {"content": "Hallo"}}]}

    async def run():
        return [ch async for ch in _guard(model(), stall=0.1, first=5.0)]

    assert len(asyncio.run(run())) == 1


@pytest.mark.parametrize("reasoning,finish,expected", [
    ("Ich überlege …", "stop", prov.EMPTY_THOUGHT), ("", "stop", prov.EMPTY_NOTHING), ("  ", None, prov.EMPTY_NOTHING),
    ("Ich überlege …", "length", prov.EMPTY_LENGTH), ("", "length", prov.EMPTY_LENGTH),
])
def test_empty_answers_say_why(reasoning, finish, expected):
    assert prov.empty_answer(reasoning, finish) == expected


# ---------------------------------------------------------------- Abbruch mitten im Stream
class _Broken:
    """Liefert ein Stück Antwort, dann reißt die Verbindung ab."""

    async def iter_any(self):
        yield b"data: " + json.dumps(THOUGHT).encode() + b"\n"
        raise aiohttp.ClientPayloadError("Verbindung getrennt")


class _Resp:
    status, headers = 200, {}
    content = _Broken()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False


class _Server:
    def __init__(self):
        self.posts = 0

    def post(self, url, json=None, **kw):
        self.posts += 1
        return _Resp()


@pytest.fixture(autouse=True)
def _no_throttle(monkeypatch):
    async def none(self, key, interactive):
        return None
    monkeypatch.setattr(prov.Provider, "_throttle", none)


def test_a_connection_lost_mid_answer_is_not_silently_asked_again():
    srv = _Server()
    p = prov.Provider(srv, "https://x/v1")

    async def run():
        got = []
        with pytest.raises(prov.ProviderError, match="mitten in der Antwort"):
            async for ch in p.chat_stream("k", {"model": "m", "messages": []}, interactive=True, max_wait=600):
                got.append(ch)
        return got

    got = asyncio.run(asyncio.wait_for(run(), 5))
    assert got == [THOUGHT] and srv.posts == 1  # kein zweiter Versuch, also nichts doppelt

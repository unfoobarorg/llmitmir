"""Spracherkennung: Limits des Anbieters erkennen, kurz warten und neu versuchen, Schlüssel nicht sperren (provider.py)."""
from __future__ import annotations

import asyncio

import pytest
from _lm import load

prov = load("provider")

SAIA_429 = '{"detail":"Rate limit exceeded: user 10s request limit reached (10 of 10). Retry after 3 seconds."}'


class _Resp:
    def __init__(self, status, text="", headers=None, body=None):
        self.status, self._text, self.headers, self._body = status, text, headers or {}, body

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def text(self):
        return self._text

    async def json(self, content_type=None):
        return self._body


class _Session:
    """Spielt die Antworten der Reihe nach ab und merkt sich, was geschickt wurde."""

    def __init__(self, answers):
        self.answers, self.calls = list(answers), []

    def post(self, url, data=None, headers=None, timeout=None, json=None):
        self.calls.append(url)
        return self.answers.pop(0)


def _provider(answers):
    p = prov.Provider(_Session(answers), "https://chat-ai.example/v1")
    return p


@pytest.fixture(autouse=True)
def _fast(monkeypatch):
    # nicht wirklich warten: Drosselung und Pausen laufen sofort durch
    async def no_throttle(self, key, interactive):
        return None
    real_sleep = asyncio.sleep
    monkeypatch.setattr(prov.Provider, "_throttle", no_throttle)
    monkeypatch.setattr(prov.asyncio, "sleep", lambda s: real_sleep(0))


def test_limit_wait_reads_saia_text_and_403_with_limit_words():
    assert prov.limit_wait(429, {}, SAIA_429) == 3.0
    assert prov.limit_wait(429, {"Retry-After": "7"}, "") == 7.0
    # manche Gateways melden ein Limit als 403 – am Text erkennbar
    assert prov.limit_wait(403, {}, "Forbidden: hourly request limit reached") is not None
    # eine echte Ablehnung bleibt eine Ablehnung
    assert prov.limit_wait(403, {}, '{"detail":"Invalid API key"}') is None
    assert prov.limit_wait(400, {}, "bad audio") is None


def test_transcribe_waits_out_a_short_limit_and_succeeds():
    p = _provider([_Resp(429, SAIA_429), _Resp(200, body={"text": " Hallo Welt "})])
    assert asyncio.run(p.transcribe("k", b"RIFF", "a.wav", "whisper-large-v3", "de")) == "Hallo Welt"
    assert len(p.session.calls) == 2


def test_transcribe_interim_does_not_wait():
    p = _provider([_Resp(429, SAIA_429)])
    with pytest.raises(prov.TranscribeLimit) as e:
        asyncio.run(p.transcribe("k", b"RIFF", "a.wav", "m", "de", max_wait=0))
    assert e.value.retry_after == 3.0 and len(p.session.calls) == 1


def test_transcribe_gives_up_after_max_wait():
    p = _provider([_Resp(429, SAIA_429)] * 10)
    with pytest.raises(prov.TranscribeLimit):
        asyncio.run(p.transcribe("k", b"RIFF", "a.wav", "m", "de", max_wait=7))
    assert 2 <= len(p.session.calls) <= 3


def test_transcribe_retries_server_errors_twice_then_reports():
    p = _provider([_Resp(503, "busy"), _Resp(502, "gateway"), _Resp(502, "gateway")])
    with pytest.raises(prov.ProviderError) as e:
        asyncio.run(p.transcribe("k", b"RIFF", "a.wav", "m", "de"))
    assert "502" in str(e.value) and not isinstance(e.value, prov.TranscribeLimit) and len(p.session.calls) == 3


def test_transcribe_stops_when_hour_or_day_is_used_up():
    p = _provider([])
    st = p.key_state("k")
    st.limits.update({"remaining_requests_day": 0, "reset_requests_day": 3600})
    st.updated = __import__("time").time()
    with pytest.raises(prov.QuotaExhausted):
        asyncio.run(p.transcribe("k", b"RIFF", "a.wav", "m", "de"))
    assert p.session.calls == []


I18N = load("i18n")


def test_speech_language_is_independent_of_the_interface_language():
    # englische Oberfläche, nichts für die Spracherkennung gewählt: Whisper erkennt selbst (kein „en“ mehr)
    assert I18N.speech_lang({"language": "en", "ui_lang": "en"}) is None
    assert I18N.resolve({"language": "en"}, "de") == "en"
    # eigene Wahl gilt, egal was die Oberfläche zeigt
    assert I18N.speech_lang({"language": "en", "speech_lang": "de"}) == "de"
    assert I18N.speech_lang({"language": "de", "speech_lang": "en"}) == "en"
    assert I18N.speech_lang({"speech_lang": "auto"}) is None
    assert I18N.speech_lang(None) is None


def test_speech_language_choice_is_checked():
    assert I18N.clean_speech("DE") == "de"
    assert I18N.clean_speech("") == "auto"
    with pytest.raises(ValueError):
        I18N.clean_speech("xx")


def test_busy_when_the_ten_second_window_is_nearly_full():
    import time
    p = _provider([])
    st = p.key_state("k")
    assert not p.busy("k")
    st.window = [time.time()] * 7
    assert p.busy("k")

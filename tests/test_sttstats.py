"""Zeitmessung der Spracherkennung (sttstats.py) und was provider.transcribe dafür einträgt."""
from __future__ import annotations

import asyncio
import struct

import pytest
from _lm import load

STT = load("sttstats")
prov = load("provider")


def _wav(seconds: float, rate: int = 16000) -> bytes:
    n = int(seconds * rate)
    data = b"\0\0" * n
    fmt = struct.pack("<HHIIHH", 1, 1, rate, rate * 2, 2, 16)
    return b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVE" + b"fmt " + struct.pack("<I", 16) + fmt \
        + b"data" + struct.pack("<I", len(data)) + data


def test_wav_seconds_reads_header():
    assert STT.wav_seconds(_wav(2.5)) == 2.5
    assert STT.wav_seconds(_wav(1, rate=48000)) == 1.0
    assert STT.wav_seconds(b"OggS....") is None
    assert STT.wav_seconds(b"") is None


def test_clean_values_from_browser():
    assert STT.clean_kind("interim") == "interim"
    assert STT.clean_kind("<script>") == "final"
    assert STT.clean_ms("12.345") == 12.3
    assert STT.clean_ms("-1") is None and STT.clean_ms("x") is None and STT.clean_ms(None) is None


def test_quantile_nearest_rank():
    vals = list(range(1, 101))
    assert STT.quantile(vals, 0.5) == 50
    assert STT.quantile(vals, 0.95) == 95
    assert STT.quantile([7], 0.95) == 7
    assert STT.quantile([], 0.5) is None


def test_report_median_p95_and_share_only_numbers():
    s = STT.SttStats(keep=50)
    for i in range(10):
        s.add({"kind": "final", "outcome": "ok", "total_ms": 1000 + i * 100, "provider_ms": 800 + i * 100,
               "throttle_ms": 0, "limit_ms": 0, "recv_ms": 20, "audio_s": 4.0, "bytes": 128044, "attempts": 1,
               "text": "darf nicht gespeichert werden"})
    s.add({"kind": "interim", "outcome": "skipped", "total_ms": 3})
    r = s.report()
    assert r["count"] == 11 and r["kinds"]["interim"] == 1 and r["outcomes"]["skipped"] == 1
    assert r["stats"]["total_ms"]["median"] == 1400 and r["stats"]["total_ms"]["p95"] == 1900
    assert 0.7 < r["provider_share"] < 0.95
    assert r["provider_per_audio_s"] == pytest.approx(0.3)
    assert all("text" not in x for x in r["recent"])
    assert r["by_lang"]["auto"]["n"] == 0 and r["by_lang"]["fixed"]["n"] == 0
    assert s.report("interim")["count"] == 1
    s.clear()
    assert s.report()["count"] == 0


def test_by_lang_splits_auto_and_fixed():
    s = STT.SttStats()
    s.add({"kind": "final", "outcome": "ok", "total_ms": 2000, "provider_ms": 2000, "audio_s": 4.0, "lang": "auto"})
    s.add({"kind": "final", "outcome": "ok", "total_ms": 1000, "provider_ms": 1000, "audio_s": 4.0, "lang": "fixed"})
    r = s.report()["by_lang"]
    assert r["auto"] == {"n": 1, "provider_per_audio_s": 0.5}
    assert r["fixed"] == {"n": 1, "provider_per_audio_s": 0.25}


def test_keeps_only_last_n():
    s = STT.SttStats(keep=3)
    for i in range(5):
        s.add({"kind": "final", "outcome": "ok", "total_ms": i})
    assert [x["total_ms"] for x in s.report()["recent"]] == [4, 3, 2]


def test_log_line_has_no_content():
    t = STT.Timer("final")
    t.set(recv_ms=12.0, bytes=1000, audio_s=1.5, enc_ms=None)
    line = STT.log_line(t.finish("ok"))
    assert "Anbieter" in line and "Drossel" in line and "1000 Byte" in line


# ------------------------------------------------------------------ provider.transcribe füllt die Messung
class _Resp:
    def __init__(self, status, text="", body=None):
        self.status, self._text, self.headers, self._body = status, text, {}, body

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def text(self):
        return self._text

    async def json(self, content_type=None):
        return self._body


class _Session:
    def __init__(self, answers):
        self.answers = list(answers)

    def post(self, url, data=None, headers=None, timeout=None, json=None):
        return self.answers.pop(0)


def test_transcribe_records_attempts_and_limit_wait(monkeypatch):
    async def no_throttle(self, key, interactive):
        return None
    real_sleep = asyncio.sleep
    monkeypatch.setattr(prov.Provider, "_throttle", no_throttle)
    monkeypatch.setattr(prov.asyncio, "sleep", lambda s: real_sleep(0))
    saia = '{"detail":"Rate limit exceeded. Retry after 2 seconds."}'
    p = prov.Provider(_Session([_Resp(429, saia), _Resp(200, body={"text": "hallo"})]), "https://x.example/v1")
    t = STT.Timer("final")
    assert asyncio.run(p.transcribe("k", b"RIFF", "a.wav", "whisper", "de", timer=t)) == "hallo"
    rec = t.finish("ok")
    assert rec["attempts"] == 2
    assert rec["limit_ms"] == pytest.approx(2300, abs=1)
    assert rec["provider_ms"] >= 0 and rec["throttle_ms"] >= 0


def test_transcribe_without_timer_still_works(monkeypatch):
    async def no_throttle(self, key, interactive):
        return None
    monkeypatch.setattr(prov.Provider, "_throttle", no_throttle)
    p = prov.Provider(_Session([_Resp(200, body={"text": " ok "})]), "https://x.example/v1")
    assert asyncio.run(p.transcribe("k", b"RIFF", "a.wav", "whisper", None)) == "ok"

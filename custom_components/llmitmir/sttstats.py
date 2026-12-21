"""Zeitmessung der Spracherkennung: wo bei einer Abschrift die Zeit bleibt – bei LLMitMir oder beim Anbieter.

Je Abschrift (``/api/llmitmir/transcribe``) hält LLMitMir fest:

- ``audio_s``/``bytes``: wie lang und wie groß die Aufnahme war,
- ``enc_ms``: wie lange der Browser zum Aufbereiten brauchte (schickt er mit),
- ``recv_ms``: wie lange Home Assistant die Aufnahme empfangen hat (Upload Browser → Home Assistant),
- ``throttle_ms``: Wartezeit in der eigenen Drossel (Abstand zu anderen Anfragen mit demselben Schlüssel),
- ``limit_ms``: Wartezeit, weil der Anbieter ein Limit gemeldet hat (429 „Retry after …“) oder neu versucht wurde,
- ``provider_ms``: Zeit beim Anbieter (Upload Home Assistant → Anbieter, Erkennung, Antwort; alle Versuche),
- ``attempts``, ``total_ms`` (Eingang bis Antwort in Home Assistant) und das Ergebnis,
- ``lang``: ob der Spracherkennung eine Sprache vorgegeben wurde (``fixed``) oder sie selbst erkennt (``auto``).

Gespeichert wird nur im Arbeitsspeicher (die letzten ``KEEP`` Abschriften) und nur Zahlen: keine Texte, keine Personen,
keine Schlüssel. Nach einem Neustart beginnt die Statistik von vorn. Das Modul kennt Home Assistant nicht, damit
``tests/`` es prüfen kann.
"""
from __future__ import annotations

import struct
import time
from collections import deque
from typing import Any

KEEP = 200            # so viele Abschriften bleiben für die Statistik
FIELDS = ("total_ms", "provider_ms", "throttle_ms", "limit_ms", "recv_ms", "enc_ms", "audio_s", "bytes")
KINDS = ("final", "interim", "check", "part")   # Diktat/Äußerung, Zwischenabschrift, Lauschen, Teil eines langen Diktats
OUTCOMES = ("ok", "limit", "error", "skipped")


def wav_seconds(data: bytes) -> float | None:
    """Länge einer WAV-Aufnahme in Sekunden aus dem Kopf (None, wenn es kein lesbares WAV ist)."""
    if len(data) < 44 or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        return None
    pos, rate, block = 12, 0, 0
    while pos + 8 <= len(data):
        cid, size = data[pos:pos + 4], struct.unpack_from("<I", data, pos + 4)[0]
        if cid == b"fmt " and pos + 24 <= len(data):
            rate = struct.unpack_from("<I", data, pos + 12)[0]
            block = struct.unpack_from("<H", data, pos + 20)[0]
        elif cid == b"data":
            if not rate or not block:
                return None
            return round(min(size, len(data) - pos - 8) / block / rate, 2)
        pos += 8 + size + (size & 1)
    return None


def clean_kind(value: Any) -> str:
    return value if value in KINDS else "final"


def clean_ms(value: Any) -> float | None:
    """Zahl aus dem Browser (Millisekunden) – nur plausible Werte, sonst None."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return round(v, 1) if 0 <= v < 600_000 else None


def quantile(values: list[float], q: float) -> float | None:
    """Wert, unter dem ``q`` (0–1) der Messungen liegen (nächster Rang, ohne Interpolation)."""
    vals = sorted(v for v in values if v is not None)
    if not vals:
        return None
    idx = max(0, min(len(vals) - 1, int(round(q * len(vals) + 0.4999)) - 1))
    return vals[idx]


class Timer:
    """Sammelt die Zeiten einer Abschrift; ``provider.transcribe`` trägt Drossel, Anbieter und Limit ein."""

    def __init__(self, kind: str = "final") -> None:
        self.start = time.monotonic()
        self.rec: dict[str, Any] = {"kind": clean_kind(kind), "throttle_ms": 0.0, "limit_ms": 0.0,
                                    "provider_ms": 0.0, "attempts": 0}

    def add(self, name: str, seconds: float) -> None:
        self.rec[name] = round(float(self.rec.get(name) or 0) + seconds * 1000, 1)

    def set(self, **values: Any) -> None:
        self.rec.update(values)

    def finish(self, outcome: str) -> dict:
        self.rec["outcome"] = outcome if outcome in OUTCOMES else "error"
        self.rec["total_ms"] = round((time.monotonic() - self.start) * 1000, 1)
        self.rec["at"] = time.time()
        return self.rec


def log_line(rec: dict) -> str:
    """Eine Zeile fürs Log – nur Zahlen."""
    def f(name: str, unit: str = "ms") -> str:
        v = rec.get(name)
        return "-" if v is None else (f"{v:.0f} {unit}" if unit == "ms" else f"{v} {unit}")
    return (f"Spracherkennung {rec.get('kind')} {rec.get('outcome')}: gesamt {f('total_ms')}, Anbieter {f('provider_ms')}"
            f" ({rec.get('attempts', 0)} Versuch(e)), Drossel {f('throttle_ms')}, Limit {f('limit_ms')},"
            f" Empfang {f('recv_ms')}, Browser {f('enc_ms')}, Audio {f('audio_s', 's')}, {rec.get('bytes', 0)} Byte,"
            f" Sprache {rec.get('lang') or '-'}")


class SttStats:
    """Die letzten Abschriften im Arbeitsspeicher und eine Übersicht daraus (Median, 95-%-Wert)."""

    def __init__(self, keep: int = KEEP) -> None:
        self.items: deque[dict] = deque(maxlen=keep)

    def add(self, rec: dict) -> None:
        self.items.append({k: rec.get(k) for k in (*FIELDS, "kind", "outcome", "attempts", "at", "lang")})

    def clear(self) -> None:
        self.items.clear()

    def report(self, kind: str | None = None) -> dict:
        rows = [r for r in self.items if not kind or r.get("kind") == kind]
        ok = [r for r in rows if r.get("outcome") == "ok"]
        stats = {}
        for name in FIELDS:
            vals = [float(r[name]) for r in ok if r.get(name) is not None]
            stats[name] = {"median": quantile(vals, 0.5), "p95": quantile(vals, 0.95), "n": len(vals)}
        # Anteil des Anbieters an der Zeit in Home Assistant (Median der einzelnen Anteile)
        shares = [float(r["provider_ms"]) / float(r["total_ms"]) for r in ok
                  if r.get("total_ms") and r.get("provider_ms") is not None]
        # Wie schnell der Anbieter je Sekunde Audio ist: trennt „lange Aufnahme“ von „langsamer Anbieter“
        rtf = [float(r["provider_ms"]) / 1000 / float(r["audio_s"]) for r in ok
               if r.get("audio_s") and r.get("provider_ms") is not None]
        return {
            "count": len(rows),
            "kinds": {k: sum(1 for r in rows if r.get("kind") == k) for k in KINDS},
            "outcomes": {o: sum(1 for r in rows if r.get("outcome") == o) for o in OUTCOMES},
            "retried": sum(1 for r in ok if (r.get("attempts") or 0) > 1),
            "stats": stats,
            "provider_share": quantile(shares, 0.5),
            "provider_per_audio_s": quantile(rtf, 0.5),
            # Sprache vorgegeben oder selbst erkannt: Anbieterzeit je Sekunde Audio getrennt (Median)
            "by_lang": {g: {"n": len(v), "provider_per_audio_s": quantile(v, 0.5)} for g in ("auto", "fixed")
                        for v in [[float(r["provider_ms"]) / 1000 / float(r["audio_s"]) for r in ok if r.get("lang") == g
                                   and r.get("audio_s") and r.get("provider_ms") is not None]]},
            "recent": list(self.items)[-20:][::-1],
            "keep": self.items.maxlen,
        }

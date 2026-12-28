"""OpenAI-compatible provider client with throttling, retries and rate-limit tracking."""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Awaitable, Callable

import aiohttp

try:
    from . import params as PM
except ImportError:  # einzeln geladen wie in tests/test_pure.py: params.py liegt daneben
    import importlib.util as _ilu
    import os as _os

    _spec = _ilu.spec_from_file_location("lm_params", _os.path.join(_os.path.dirname(__file__), "params.py"))
    PM = _ilu.module_from_spec(_spec)
    _spec.loader.exec_module(PM)

_LOGGER = logging.getLogger(__name__)

RETRY_STATUS = {408, 409, 425, 429, 500, 502, 503, 504}
BLOCK_AUTH = 15 * 60  # a refused key counts as unusable for this long
BLOCK_RATE = 15 * 60  # … and one that kept answering 429


AUDIO_TYPES = {"mp3": "audio/mpeg", "m4a": "audio/mp4", "mp4": "audio/mp4", "aac": "audio/aac",
               "ogg": "audio/ogg", "oga": "audio/ogg", "opus": "audio/opus", "flac": "audio/flac",
               "webm": "audio/webm", "amr": "audio/amr", "3gp": "audio/3gpp", "wav": "audio/wav"}


def audio_type(filename: str) -> str:
    """Der Typ, den die Spracherkennung erwartet – aus der Endung, nicht pauschal WAV."""
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    return AUDIO_TYPES.get(ext, "audio/wav")


# „Anfrage zu lang“: Zahl nach den Formulierungen der gängigen Server (vLLM, SGLang, OpenAI, llama.cpp, TGI).
# Was LLMitMir mit der Grenze macht, steht in ctxlimit.py.
MIN_CONTEXT = 2_048  # kleinere Zahlen in einer Fehlermeldung sind keine Kontextgröße
_NUM = r"(\d[\d,._]*\d|\d)"
_LIMIT_PATTERNS = [
    re.compile(r"maximum context length (?:is|of)\s*" + _NUM, re.I),
    re.compile(r"max(?:imum)?[_ ]model[_ ]len(?:gth)?\D{0,20}?" + _NUM, re.I),
    re.compile(r"context (?:window|length|size) (?:is|of)\s*" + _NUM, re.I),
    re.compile(r"n_ctx(?:_slot)?\s*[=:]?\s*" + _NUM, re.I),
    re.compile(r"must have less than\s*" + _NUM + r"\s*(?:input\s*)?tokens", re.I),
]
_CONTEXT_WORDS = re.compile(
    r"context[_ ]length[_ ]exceeded|maximum context length|max_model_len|context window|context length|"
    r"exceeds? the (?:available )?context|prompt is too long|input is too long|too many (?:input )?tokens|"
    r"input tokens exceed|reduce the length of the (?:messages|prompt)", re.I)


def _to_int(s: str) -> int:
    return int(re.sub(r"[,._]", "", s))


def context_limit(text: Any) -> int | None:
    """Sagt die Fehlermeldung des Servers, dass die Anfrage zu lang war? None: nein; 0: ja, aber ohne Zahl; sonst die Grenze."""
    t = str(text or "")
    if not _CONTEXT_WORDS.search(t):
        return None
    for p in _LIMIT_PATTERNS:
        for m in p.finditer(t):
            n = _to_int(m.group(1))
            if n >= MIN_CONTEXT:
                return n
    return 0


class ProviderError(Exception):
    """Non-retryable provider error. ``status``: HTTP-Status, soweit bekannt (0 = keine Antwort), für anbieterwacht.py."""

    def __init__(self, message: str = "", status: int = 0) -> None:
        super().__init__(message)
        self.status = status


class QuotaExhausted(Exception):
    """Daily/hourly key limit reached; contains seconds until reset."""

    def __init__(self, message: str, reset_in: float) -> None:
        super().__init__(message)
        self.reset_in = reset_in


class TranscribeLimit(ProviderError):
    """Die Spracherkennung ist gerade am Limit des Anbieters: nach ``retry_after`` Sekunden geht es wieder."""

    def __init__(self, message: str, retry_after: float) -> None:
        super().__init__(message)
        self.retry_after = retry_after


# Woran man ein Limit erkennt, auch wenn der Anbieter es nicht mit 429 meldet (manche Gateways antworten mit 403).
_LIMIT_WORDS = re.compile(r"rate.?limit|too many requests|request limit|limit (?:reached|exceeded)|quota", re.I)
_RETRY_SECS = re.compile(r"retry (?:after|in) (\d+(?:\.\d+)?)\s*s", re.I)
TRANSCRIBE_RETRY = {500, 502, 503, 504}


def limit_wait(status: int, headers: Any, text: str) -> float | None:
    """Ist die Antwort ein Limit? Dann die Sekunden bis zum nächsten Versuch, sonst None.

    SAIA meldet das 10-Sekunden-Limit als 429 mit „Retry after 3 seconds.“ im Text – das Limit gilt für das
    Konto der Person, nicht für den Schlüssel, deshalb kann es trotz eigener Drosselung kommen.
    """
    if status != 429 and not (status in (403, 503) and _LIMIT_WORDS.search(text or "")):
        return None
    m = _RETRY_SECS.search(text or "")
    if m:
        return float(m.group(1))
    return _retry_after(headers, 429)


@dataclass
class KeyState:
    """Throttle and limit state of one API key (shared by all users of that key)."""

    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    last: float = 0.0
    window: list[float] = field(default_factory=list)
    limits: dict[str, Any] = field(default_factory=dict)  # parsed x-ratelimit-* headers
    updated: float = 0.0
    waiting_interactive: int = 0
    blocked_until: float = 0.0  # the key hit a limit or was refused: providers after this one may step in
    blocked_reason: str = ""
    refused: int = 0  # so oft hintereinander als ungültig abgelehnt (401/402); eine gelungene Antwort setzt es zurück

    def block(self, seconds: float, reason: str) -> None:
        self.blocked_until = max(self.blocked_until, time.time() + seconds)
        self.blocked_reason = reason

    def blocked(self) -> bool:
        if self.blocked_until > time.time():
            return True
        snap = self.snapshot()
        for per in ("day", "hour"):
            rem = snap.get(f"remaining_requests_{per}")
            if isinstance(rem, int) and rem <= 0 and float(snap.get(f"reset_requests_{per}") or 0) > 0:
                return True
        return False

    def snapshot(self) -> dict:
        lim = dict(self.limits)
        # Re-base reset times to "now" so the UI can count down.
        age = time.time() - self.updated if self.updated else 0
        for k, v in list(lim.items()):
            if k.startswith("reset_") and isinstance(v, (int, float)):
                lim[k] = max(0, round(v - age))
        lim["updated"] = self.updated
        return lim


def parse_rate_headers(headers: Any) -> dict:
    out: dict[str, Any] = {}
    for k, v in headers.items():
        kl = k.lower()
        if not kl.startswith("x-ratelimit-"):
            continue
        name = kl[len("x-ratelimit-"):]  # e.g. remaining-requests-day
        try:
            val: Any = float(v)
            val = int(val) if float(val).is_integer() else val
        except ValueError:
            # OpenAI style "6m0s" reset values
            val = _parse_duration(v)
        parts = name.split("-")
        if parts[0] in ("limit", "remaining", "reset"):
            out[f"{parts[0]}_{'_'.join(parts[1:])}"] = val
    return out


def _parse_duration(text: str) -> float | str:
    import re

    m = re.fullmatch(r"(?:(\d+)h)?(?:(\d+)m(?!s))?(?:([\d.]+)s)?(?:(\d+)ms)?", text.strip())
    if not m or not any(m.groups()):
        return text
    h, mi, s, ms = m.groups()
    return int(h or 0) * 3600 + int(mi or 0) * 60 + float(s or 0) + int(ms or 0) / 1000


class Provider:
    """Thin async client. One instance per base URL; key passed per call."""

    def __init__(self, session: aiohttp.ClientSession, base_url: str) -> None:
        self.session = session
        self.base_url = base_url.rstrip("/")
        self.keys: dict[str, KeyState] = {}
        # Sprachgespräch: Modelle mit Denkphase sollen sofort antworten (chat_template_kwargs.enable_thinking).
        # Lehnt der Anbieter den Schalter ab, wird er für den Rest der Laufzeit nicht mehr gesendet.
        self.template_kwargs_ok = True
        # Parameter, die ein Modell abgelehnt hat (params.py): {Modell: {Parameter: Zeitpunkt}}. Der Manager hängt
        # hier den gespeicherten Stand ein und speichert über on_params_learned.
        self.params_store: Callable[[], dict] = lambda: self._params
        self._params: dict = {}
        self.on_params_learned: Callable[[], Awaitable[None]] | None = None

    def key_state(self, key: str) -> KeyState:
        return self.keys.setdefault(key, KeyState())

    async def _throttle(self, key: str, interactive: bool) -> None:
        """Respect 10 req / 10 s (and a small spacing); interactive calls overtake queued tasks."""
        st = self.key_state(key)
        if not interactive:
            # let waiting interactive calls go first
            for _ in range(600):
                if st.waiting_interactive == 0:
                    break
                await asyncio.sleep(0.5)
        else:
            st.waiting_interactive += 1
        try:
            async with st.lock:
                limit10 = int(st.limits.get("limit_requests_10s") or 10)
                while True:
                    t = time.time()
                    st.window = [x for x in st.window if t - x < 10.5]
                    if len(st.window) < max(1, limit10 - 1) and t - st.last >= 0.8:
                        break
                    await asyncio.sleep(0.4)
                st.last = time.time()
                st.window.append(st.last)
        finally:
            if interactive:
                st.waiting_interactive -= 1

    def _check_daily(self, key: str) -> None:
        st = self.key_state(key)
        snap = st.snapshot()
        for per in ("day", "hour"):
            rem = snap.get(f"remaining_requests_{per}")
            if isinstance(rem, int) and rem <= 0:
                reset = float(snap.get(f"reset_requests_{per}") or 60)
                if reset > 0:
                    raise QuotaExhausted(f"Limit des API-Schlüssels erreicht ({per})", reset)

    async def _learn_param(self, model: str, param: str) -> None:
        """Ein Modell hat einen Parameter abgelehnt: für dieses Modell merken (params.py) und speichern lassen."""
        _LOGGER.info("Model %s rejects the parameter %s: sending it no longer", model or "?", param)
        if PM.learn(self.params_store(), model, param, time.time()) and self.on_params_learned:
            try:
                await self.on_params_learned()
            except Exception:  # noqa: BLE001 - nur das Merken; die Anfrage geht ohne den Parameter trotzdem weiter
                _LOGGER.warning("LLMitMir: abgelehnten Parameter nicht gespeichert", exc_info=True)

    def _quota_hit(self, key: str) -> bool:
        try:
            self._check_daily(key)
        except QuotaExhausted:
            return True
        return False

    async def list_models(self, key: str) -> list[dict]:
        async with self.session.get(f"{self.base_url}/models", headers={"Authorization": f"Bearer {key}"},
                                    timeout=aiohttp.ClientTimeout(total=30)) as r:
            if r.status != 200:
                text = await r.text()
                limit = limit_wait(r.status, r.headers, text) is not None  # manche Gateways melden ein Limit als 403
                raise ProviderError(f"HTTP {r.status}: {text[:200]}", status=429 if limit else r.status)
            data = await r.json(content_type=None)
        return data.get("data") or []

    def busy(self, key: str) -> bool:
        """Ist das 10-Sekunden-Fenster des Schlüssels schon fast voll? Dann lohnt eine Zwischenabschrift nicht –
        sie würde sich nur hinter den anderen Anfragen anstellen und die eigentliche Abschrift aufhalten."""
        st = self.key_state(key)
        limit10 = int(st.limits.get("limit_requests_10s") or 10)
        t = time.time()
        recent = [x for x in st.window if t - x < 10.5]
        return st.lock.locked() or len(recent) >= max(1, limit10 - 3)

    async def transcribe(self, key: str, audio: bytes, filename: str, model: str, language: str | None,
                         max_wait: float = 15.0, timer: Any = None) -> str:
        """Audio abschreiben. Meldet der Anbieter ein Limit, wird bis zu ``max_wait`` Sekunden gewartet und neu
        versucht; danach kommt ``TranscribeLimit`` (bzw. ``QuotaExhausted``, wenn Stunde oder Tag verbraucht sind).

        ``timer`` (``sttstats.Timer``) bekommt die Wartezeit in der eigenen Drossel, die Zeit beim Anbieter und das
        Warten auf ein Limit eingetragen – so sieht man, ob LLMitMir oder der Anbieter langsam ist."""
        waited = 0.0
        attempt = 0
        while True:
            attempt += 1
            self._check_daily(key)
            t0 = time.monotonic()
            await self._throttle(key, True)
            t1 = time.monotonic()
            if timer is not None:
                timer.add("throttle_ms", t1 - t0)
                timer.set(attempts=attempt)
            form = aiohttp.FormData()
            form.add_field("file", audio, filename=filename, content_type=audio_type(filename))
            form.add_field("model", model)
            if language:
                form.add_field("language", language[:2])
            async with self.session.post(f"{self.base_url}/audio/transcriptions", data=form,
                                         headers={"Authorization": f"Bearer {key}"},
                                         timeout=aiohttp.ClientTimeout(total=180)) as r:
                st = self.key_state(key)
                lim = parse_rate_headers(r.headers)
                if lim:
                    st.limits.update(lim)
                    st.updated = time.time()
                if r.status == 200:
                    data = await r.json(content_type=None)
                    if timer is not None:
                        timer.add("provider_ms", time.monotonic() - t1)
                    return (data.get("text") or "").strip()
                text = (await r.text())[:400]
                status, headers = r.status, r.headers
            if timer is not None:
                timer.add("provider_ms", time.monotonic() - t1)
            wait = limit_wait(status, headers, text)
            is_limit = wait is not None
            if wait is None and status in TRANSCRIBE_RETRY and attempt < 3:
                wait = 2.0
            if wait is None or (not is_limit and waited + wait > max_wait):
                _LOGGER.warning("LLMitMir: Spracherkennung abgelehnt (HTTP %s): %s", status, text[:200])
                raise ProviderError(f"HTTP {status}: {text[:200]}")
            if waited + wait > max_wait:
                _LOGGER.info("LLMitMir: Spracherkennung am Limit (HTTP %s, %s. Versuch): %s", status, attempt, text[:200])
                raise TranscribeLimit(f"HTTP {status}: {text[:200]}", max(1.0, wait))
            waited += wait + 0.3
            if timer is not None:
                timer.add("limit_ms", wait + 0.3)
            await asyncio.sleep(wait + 0.3)

    async def chat_stream(
        self,
        key: str,
        body: dict,
        *,
        interactive: bool,
        max_wait: float,
        on_status: Callable[[str, dict], Awaitable[None]] | None = None,
        cancel: asyncio.Event | None = None,
    ) -> AsyncIterator[dict]:
        """Yield parsed SSE chunks. Retries with backoff until max_wait is used up."""
        body = dict(body, stream=True, stream_options={"include_usage": True})
        if not self.template_kwargs_ok:
            body.pop("chat_template_kwargs", None)
        model = str(body.get("model") or "")
        body = PM.apply(body, PM.learned(self.params_store(), model, time.time()))
        drops = 0
        started = time.time()
        attempt = 0
        while True:
            attempt += 1
            got_any = False  # schon etwas weitergegeben: dann kein stiller Neuversuch (sonst stünde alles doppelt da)
            try:
                self._check_daily(key)
                await self._throttle(key, interactive)
                timeout = aiohttp.ClientTimeout(total=None, sock_connect=30, sock_read=900)
                async with self.session.post(f"{self.base_url}/chat/completions", json=body, timeout=timeout,
                                             headers={"Authorization": f"Bearer {key}"}) as r:
                    st = self.key_state(key)
                    lim = parse_rate_headers(r.headers)
                    if lim:
                        st.limits.update(lim)
                        st.updated = time.time()
                    if r.status != 200:
                        text = (await r.text())[:400]
                        if (r.status in (400, 422) and drops < PM.MAX_DROPS and context_limit(text) is None
                                and (bad := PM.parse(text, body))):
                            # das Modell lehnt einen Parameter ab (z. B. temperature bei GPT mit Denkphase):
                            # ohne ihn noch einmal und für dieses Modell merken
                            drops += 1
                            await self._learn_param(model, bad)
                            body = PM.apply(body, {bad})
                            continue
                        if (r.status in (400, 422) and "chat_template_kwargs" in body
                                and context_limit(text) is None):  # „zu lang“ liegt nicht am Schalter
                            # der Anbieter kennt den Schalter „ohne Denkphase“ nicht: ohne ihn weiter, nicht mehr senden
                            self.template_kwargs_ok = False
                            body.pop("chat_template_kwargs", None)
                            continue
                        if r.status in RETRY_STATUS:
                            raise _Retry(f"HTTP {r.status}: {text}", _retry_after(r.headers, r.status))
                        lw = limit_wait(r.status, r.headers, text)
                        if lw is not None:  # ein Limit, als 403 gemeldet: warten statt den Schlüssel zu sperren
                            raise _Retry(f"HTTP 429 (als {r.status} gemeldet): {text}", lw)
                        if r.status in (401, 402, 403):
                            st.block(BLOCK_AUTH, f"Schlüssel abgelehnt (HTTP {r.status})")
                            if r.status != 403:  # 403 kann auch nur dieses eine Modell meinen
                                st.refused += 1
                        raise ProviderError(f"HTTP {r.status}: {text}")
                    st.blocked_until, st.blocked_reason, st.refused = 0.0, "", 0
                    got_any = False
                    buf = b""
                    async for raw in r.content.iter_any():
                        if cancel is not None and cancel.is_set():
                            return
                        buf += raw
                        while b"\n" in buf:
                            line, buf = buf.split(b"\n", 1)
                            line = line.strip()
                            if not line.startswith(b"data:"):
                                continue
                            payload = line[5:].strip()
                            if payload == b"[DONE]":
                                return
                            try:
                                chunk = json.loads(payload)
                            except json.JSONDecodeError:
                                continue
                            if "error" in chunk and not chunk.get("choices"):
                                err = f"Stream-Fehler: {str(chunk['error'])[:300]}"
                                if not got_any and stream_refused(chunk["error"]):
                                    # eine Ablehnung (400, 422 …), nur eben im Stream statt als HTTP-Status:
                                    # Wiederholen ändert nichts, sonst hinge der Lauf bis max_wait
                                    bad = PM.parse(json.dumps(chunk["error"]), body) if drops < PM.MAX_DROPS else None
                                    if bad:
                                        drops += 1
                                        await self._learn_param(model, bad)
                                        body = PM.apply(body, {bad})
                                        raise _Again
                                    raise ProviderError(err)
                                raise _Retry(err, 10)
                            got_any = True
                            yield chunk
                    if not got_any:
                        raise _Retry("Leere Antwort", 10)
                    return
            except _Again:
                continue
            except QuotaExhausted as e:
                waited = time.time() - started
                if waited + e.reset_in > max_wait:
                    self.key_state(key).block(min(e.reset_in, 24 * 3600), str(e))
                    raise
                if on_status:
                    await on_status("quota_wait", {"seconds": round(e.reset_in), "reason": str(e)})
                await _sleep(min(e.reset_in + 5, 3600), cancel)
            except (_Retry, aiohttp.ClientError, asyncio.TimeoutError) as e:
                if got_any:
                    # mitten in der Antwort abgebrochen: Ein neuer Versuch finge von vorn an, und Text und Gedanken
                    # kämen ein zweites Mal hinter den ersten an. Lieber als Fehler melden.
                    raise ProviderError(f"Die Verbindung zum Modell ist mitten in der Antwort abgebrochen: {e}") from e
                if isinstance(e, _Retry) and self._quota_hit(key):
                    continue  # a 429 because the key's day/hour limit is used up: the quota branch handles it at once
                wait = e.wait if isinstance(e, _Retry) else min(15 * attempt, 120)
                wait = min(max(wait, 5), 600 if not interactive else 60)
                waited = time.time() - started
                if waited + wait > max_wait:
                    if "429" in str(e):
                        self.key_state(key).block(BLOCK_RATE, "Limit erreicht (HTTP 429)")
                    raise ProviderError(f"Modell nicht erreichbar nach {attempt} Versuchen: {e}") from e
                if on_status:
                    await on_status("retry", {"attempt": attempt, "seconds": round(wait), "reason": str(e)[:200]})
                await _sleep(wait, cancel)
            if cancel is not None and cancel.is_set():
                return


class ModelSwitch(Exception):
    """The run moves to another model (asked for in the chat, or chosen by LLMitMir in a scheduled task)."""


def real_output(chunk: dict) -> bool:
    """True once the model really produces something (text, thoughts, a tool call or the end), not just a header."""
    if chunk.get("usage"):
        return True
    for ch in chunk.get("choices") or []:
        d = ch.get("delta") or {}
        if d.get("content") or d.get("reasoning") or d.get("reasoning_content") or d.get("tool_calls") or ch.get("finish_reason"):
            return True
    return False


EMPTY_THOUGHT = "Das Modell hat nur nachgedacht und keine Antwort geschrieben. Bitte noch einmal versuchen."
EMPTY_LENGTH = ("Das Modell hat sein Token-Limit schon beim Nachdenken aufgebraucht und keine Antwort geschrieben. "
                "Bitte noch einmal versuchen oder ein anderes Modell wählen.")
EMPTY_NOTHING = "Das Modell hat keine Antwort geschrieben. Bitte noch einmal versuchen."


def empty_answer(reasoning: str, finish_reason: str | None) -> str:
    """Meldung, wenn ein Modellaufruf weder Text noch Werkzeugaufruf geliefert hat (deutsch, i18n übersetzt)."""
    if finish_reason == "length":
        return EMPTY_LENGTH
    return EMPTY_THOUGHT if (reasoning or "").strip() else EMPTY_NOTHING


def stall_message(seconds: float) -> str:
    return f"Das Modell sendet seit {round(seconds)} Sekunden nichts mehr – die Antwort wurde abgebrochen."


async def guard_stream(agen: AsyncIterator[dict], stop: asyncio.Event, switch: asyncio.Event, *, first_timeout: float,
                       on_slow: Callable[[float], Awaitable[bool]],
                       on_first: Callable[[float], Awaitable[None]],
                       stall_timeout: float | None = None) -> AsyncIterator[dict]:
    """Pass the chunks of a model stream through, but

    - stop waiting at once when ``stop`` is set (before, a hanging model kept the run alive until the provider's
      15-minute read timeout, the stop button did nothing),
    - raise ModelSwitch as soon as ``switch`` is set,
    - call ``on_slow(waited)`` once if no real output came within ``first_timeout``; if it returns True the attempt is
      abandoned with ModelSwitch. ``on_first(waited)`` reports when the first real output arrived.
    - raise ProviderError if a started answer brings no real output for ``stall_timeout`` seconds (before, a model that
      stopped after its thoughts kept the run alive until the 15-minute read timeout – or for ever, if the server kept
      the connection busy with empty chunks).
    """
    stop_w = asyncio.ensure_future(stop.wait())
    switch_w = asyncio.ensure_future(switch.wait())
    started = last = time.monotonic()
    seen = warned = False
    nxt: asyncio.Future | None = None
    try:
        while True:
            nxt = asyncio.ensure_future(agen.__anext__())
            while True:
                if seen:
                    timeout = max(0.01, stall_timeout - (time.monotonic() - last)) if stall_timeout else None
                else:
                    timeout = None if warned else max(0.01, first_timeout - (time.monotonic() - started))
                done, _ = await asyncio.wait({nxt, stop_w, switch_w}, timeout=timeout, return_when=asyncio.FIRST_COMPLETED)
                if nxt in done:
                    break
                if not done and seen:
                    nxt.cancel()
                    try:
                        await nxt
                    except (asyncio.CancelledError, StopAsyncIteration, Exception):  # noqa: BLE001
                        pass
                    raise ProviderError(stall_message(stall_timeout or 0))
                if done or (not warned and await on_slow(time.monotonic() - started)):
                    nxt.cancel()
                    try:
                        await nxt
                    except (asyncio.CancelledError, StopAsyncIteration, Exception):  # noqa: BLE001
                        pass
                    if stop_w in done:
                        return
                    raise ModelSwitch
                warned = True
            try:
                chunk = nxt.result()
            except StopAsyncIteration:
                return
            if real_output(chunk):
                last = time.monotonic()
                if not seen:
                    seen = True
                    await on_first(last - started)
            yield chunk
    finally:
        stop_w.cancel()
        switch_w.cancel()
        if nxt is not None and not nxt.done():  # we were cancelled ourselves while waiting
            nxt.cancel()
            try:
                await nxt
            except BaseException:  # noqa: BLE001
                pass
        try:
            await agen.aclose()
        except Exception:  # noqa: BLE001
            pass


class _Retry(Exception):
    def __init__(self, message: str, wait: float) -> None:
        super().__init__(message)
        self.wait = wait


class _Again(Exception):
    """Sofort noch einmal fragen (ein abgelehnter Parameter wurde weggelassen), ohne Wartezeit und ohne Versuchszähler."""


def stream_refused(err: Any) -> bool:
    """Meldet ein Fehler mitten im Stream, dass der Server die Anfrage ablehnt (400, 422 …)? Dann bringt Wiederholen
    nichts. Vorübergehende Fehler (429, 5xx, ohne Angabe) bleiben ein Fall für den nächsten Versuch."""
    kind, text = "", str(err or "")
    if isinstance(err, dict):
        for k in ("code", "status", "status_code"):
            try:
                n = int(err.get(k))
            except (TypeError, ValueError):
                continue
            return 400 <= n < 500 and n not in RETRY_STATUS
        kind, text = str(err.get("type") or err.get("code") or ""), str(err.get("message") or "")
    if re.search(r"invalid_request|bad_?request|unsupported|unprocessable", kind, re.I):
        return True
    return context_limit(text) is not None or bool(re.search(r"\bHTTP (?:400|422)\b|\bunsupported (?:value|parameter)", text, re.I))


def _retry_after(headers: Any, status: int) -> float:
    ra = headers.get("Retry-After")
    if ra:
        try:
            return float(ra)
        except ValueError:
            pass
    if status == 429:
        try:
            return float(headers.get("x-ratelimit-reset-requests-10s") or 12)
        except ValueError:
            return 12
    return 20


async def _sleep(seconds: float, cancel: asyncio.Event | None) -> None:
    if cancel is None:
        await asyncio.sleep(seconds)
        return
    try:
        await asyncio.wait_for(cancel.wait(), timeout=seconds)
    except asyncio.TimeoutError:
        pass


class StreamAccumulator:
    """Collect content, reasoning, tool calls and usage from chunks."""

    def __init__(self) -> None:
        self.content = ""
        self.reasoning = ""
        self.tool_calls: dict[int, dict] = {}
        self.usage: dict = {}
        self.finish_reason: str | None = None
        self.model: str | None = None
        self.claude: dict | None = None  # Claude: the answer's content blocks (replayed unchanged) and stop reason

    def feed(self, chunk: dict) -> tuple[str, str]:
        """Returns (content_delta, reasoning_delta)."""
        if chunk.get("usage"):
            self.usage = chunk["usage"]
        if chunk.get("_claude"):
            self.claude = chunk["_claude"]
        self.model = chunk.get("model") or self.model
        c_d = r_d = ""
        for ch in chunk.get("choices") or []:
            d = ch.get("delta") or {}
            if d.get("content"):
                c_d += d["content"]
            r = d.get("reasoning") or d.get("reasoning_content")
            if r:
                r_d += r
            for tc in d.get("tool_calls") or []:
                i = tc.get("index", 0)
                slot = self.tool_calls.setdefault(i, {"id": "", "type": "function", "function": {"name": "", "arguments": ""}})
                if tc.get("id"):
                    slot["id"] = tc["id"]
                fn = tc.get("function") or {}
                if fn.get("name"):
                    slot["function"]["name"] += fn["name"]
                if fn.get("arguments"):
                    slot["function"]["arguments"] += fn["arguments"]
            if ch.get("finish_reason"):
                self.finish_reason = ch["finish_reason"]
        self.content += c_d
        self.reasoning += r_d
        return c_d, r_d

    def calls(self) -> list[dict]:
        out = []
        for i in sorted(self.tool_calls):
            tc = self.tool_calls[i]
            if not tc["id"]:
                tc["id"] = f"call_{i}_{int(time.time() * 1000)}"
            if tc["function"]["name"]:
                out.append(tc)
        return out

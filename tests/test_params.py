"""Abgelehnte Parameter (params.py), Ablehnungen im Stream (provider.py) und offene Freigaben bei neuer Nachricht."""
from __future__ import annotations

import asyncio
import json
import time

import pytest
from _lm import load

PM = load("params")
prov = load("provider")
SC = load("subchats")

DAY = 86400.0

# Fehlermeldungen, wie sie Server tatsächlich schicken (OpenAI, Azure, LiteLLM, vLLM)
OPENAI_TEMP = ('HTTP 400: {"error": {"message": "Unsupported value: \'temperature\' does not support 0.3 with this model. '
               'Only the default (1) value is supported.", "type": "invalid_request_error", "param": "temperature", '
               '"code": "unsupported_value"}}')
OPENAI_MAXTOK = ('HTTP 400: {"error": {"message": "Unsupported parameter: \'max_tokens\' is not supported with this model. '
                 'Use \'max_completion_tokens\' instead.", "type": "invalid_request_error", "param": "max_tokens", '
                 '"code": "unsupported_parameter"}}')
LITELLM = ("HTTP 400: litellm.UnsupportedParamsError: openai does not support parameters: ['temperature'], for "
           "model=o3. To drop these, set `litellm.drop_params=True`")
GPT5 = "HTTP 400: gpt-5 models don't support temperature=0.3. Only temperature=1 is supported."
TRUNCATED = 'HTTP 400: {"error": {"message": "Unsupported value: \'temperature\' does not support 0.3 with this mo'
VLLM_EXTRA = ('HTTP 400: {"object":"error","message":"[{\'type\': \'extra_forbidden\', \'loc\': (\'body\', \'top_p\'), '
              '\'msg\': \'Extra inputs are not permitted\'}]","code":400}')
BODY = {"model": "gpt-5", "messages": [{"role": "user", "content": "Hallo"}], "temperature": 0.3, "top_p": 0.9,
        "max_tokens": 100, "tools": [{"type": "function"}], "tool_choice": "none"}


@pytest.mark.parametrize("text,param", [
    (OPENAI_TEMP, "temperature"), (OPENAI_MAXTOK, "max_tokens"), (LITELLM, "temperature"), (GPT5, "temperature"),
    (TRUNCATED, "temperature"), (VLLM_EXTRA, "top_p"),
    ("temperature is not supported for this model", "temperature"),
    ("Unrecognized request argument supplied: seed", None),  # nicht gesendet: nichts wegzulassen
])
def test_the_rejected_parameter_is_read_from_the_error(text, param):
    assert PM.parse(text, BODY) == param


@pytest.mark.parametrize("text", [
    "", None, "HTTP 400: model not found", "HTTP 422: temperature must be <= 2", "HTTP 400: max_tokens must be at least 1",
    "HTTP 400: This model's maximum context length is 8192 tokens. Please reduce the length of the messages.",
    "'max_tokens' or 'max_completion_tokens' is too large: 1000.",
    "HTTP 400: unsupported content type in messages",  # betrifft messages, die nie weggelassen werden
])
def test_other_errors_name_no_parameter(text):
    assert PM.parse(text, BODY) is None


def test_messages_tools_and_model_are_never_dropped():
    for p in ("messages", "tools", "model", "stream"):
        assert p not in PM.DROPPABLE
    assert PM.parse("Unsupported parameter: 'tools' is not supported", BODY) is None
    assert not PM.learn({}, "m", "messages", 1.0)


def test_apply_drops_and_renames():
    assert PM.apply(BODY, set()) is BODY
    out = PM.apply(BODY, {"temperature"})
    assert "temperature" not in out and out["top_p"] == 0.9 and "temperature" in BODY  # Original bleibt
    out = PM.apply(BODY, {"max_tokens"})
    assert "max_tokens" not in out and out["max_completion_tokens"] == 100
    out = PM.apply(BODY, {"max_tokens", "max_completion_tokens"})
    assert "max_tokens" not in out and "max_completion_tokens" not in out


def test_learned_per_model_and_expires():
    store: dict = {}
    assert PM.learn(store, "gpt-5", "temperature", 10 * DAY)
    assert not PM.learn(store, "", "temperature", 10 * DAY)
    assert PM.learned(store, "gpt-5", 11 * DAY) == {"temperature"}
    assert PM.learned(store, "glm-5.3", 11 * DAY) == set()             # gilt nur für dieses Modell
    assert PM.learned(store, "gpt-5", 10 * DAY + (PM.LEARN_DAYS + 1) * DAY) == set()  # danach wieder versuchen
    store["kaputt"] = "x"
    store["alt"] = {"temperature": "nie", "unbekannt": 11 * DAY}
    assert PM.view(store, 11 * DAY) == {"gpt-5": ["temperature"]}


# ---------------------------------------------------------------- Provider mit nachgebautem Server
class _Content:
    def __init__(self, lines: list[bytes]):
        self.lines = lines

    async def iter_any(self):
        for line in self.lines:
            yield line


class _Resp:
    def __init__(self, status: int, text: str = "", lines: list[bytes] | None = None):
        self.status, self._text, self.headers = status, text, {}
        self.content = _Content(lines or [])

    async def text(self):
        return self._text

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False


def _ok(text: str = "Hallo") -> _Resp:
    chunk = {"choices": [{"delta": {"content": text}, "finish_reason": "stop"}]}
    return _Resp(200, lines=[b"data: " + json.dumps(chunk).encode() + b"\n", b"data: [DONE]\n"])


def _stream_error(err: dict) -> _Resp:
    return _Resp(200, lines=[b"data: " + json.dumps({"error": err}).encode() + b"\n"])


class _Server:
    """Antwortet der Reihe nach mit den vorbereiteten Antworten und merkt sich, was gesendet wurde."""

    def __init__(self, *answers: _Resp):
        self.answers, self.bodies = list(answers), []

    def post(self, url, json=None, **kw):
        self.bodies.append(json)
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


def _collect(p, body, max_wait=1.0) -> str:
    async def run():
        out = ""
        async for ch in p.chat_stream("k", body, interactive=True, max_wait=max_wait):
            out += "".join((c.get("delta") or {}).get("content") or "" for c in ch.get("choices") or [])
        return out
    return asyncio.run(run())


@pytest.fixture(autouse=True)
def _no_throttle(monkeypatch):
    async def none(self, key, interactive):
        return None
    monkeypatch.setattr(prov.Provider, "_throttle", none)


def test_a_rejected_temperature_is_dropped_and_remembered_for_the_model():
    srv = _Server(_Resp(400, OPENAI_TEMP), _ok("Antwort"))
    p = prov.Provider(srv, "https://x/v1")
    saved = []

    async def save():
        saved.append(True)
    p.on_params_learned = save
    assert _collect(p, {"model": "gpt-5", "messages": [], "temperature": 0.3}) == "Antwort"
    assert "temperature" in srv.bodies[0] and "temperature" not in srv.bodies[1]
    assert PM.learned(p.params_store(), "gpt-5", time.time()) == {"temperature"} and saved
    # nächste Anfrage an dasselbe Modell: gleich ohne, kein zweiter Fehlversuch
    srv.answers, srv.bodies = [_ok()], []
    _collect(p, {"model": "gpt-5", "messages": [], "temperature": 0.3})
    assert len(srv.bodies) == 1 and "temperature" not in srv.bodies[0]
    # ein anderes Modell bekommt die Temperatur weiter
    srv.bodies = []
    _collect(p, {"model": "glm-5.3", "messages": [], "temperature": 0.3})
    assert srv.bodies[0]["temperature"] == 0.3


def test_a_rejected_temperature_does_not_switch_off_the_thinking_switch():
    srv = _Server(_Resp(400, OPENAI_TEMP), _ok())
    p = prov.Provider(srv, "https://x/v1")
    _collect(p, {"model": "gpt-5", "messages": [], "temperature": 0.3, "chat_template_kwargs": {"enable_thinking": False}})
    assert p.template_kwargs_ok and "chat_template_kwargs" in srv.bodies[1] and "temperature" not in srv.bodies[1]


def test_max_tokens_moves_to_max_completion_tokens():
    srv = _Server(_Resp(400, OPENAI_MAXTOK), _ok())
    p = prov.Provider(srv, "https://x/v1")
    _collect(p, {"model": "o3", "messages": [], "max_tokens": 8000})
    assert srv.bodies[1].get("max_completion_tokens") == 8000 and "max_tokens" not in srv.bodies[1]


def test_a_400_without_known_parameter_ends_at_once():
    srv = _Server(_Resp(400, "HTTP 400: model not found"))
    p = prov.Provider(srv, "https://x/v1")
    with pytest.raises(prov.ProviderError, match="model not found"):
        _collect(p, {"model": "m", "messages": [], "temperature": 0.3})
    assert len(srv.bodies) == 1


def test_a_server_that_keeps_refusing_ends_after_a_few_drops():
    srv = _Server(_Resp(400, OPENAI_TEMP))
    p = prov.Provider(srv, "https://x/v1")
    with pytest.raises(prov.ProviderError):
        _collect(p, {"model": "gpt-5", "messages": [], "temperature": 0.3})
    assert len(srv.bodies) <= PM.MAX_DROPS + 2


def test_a_refusal_inside_the_stream_is_not_retried_until_the_wait_is_over():
    # vorher: „Stream-Fehler“ galt immer als vorübergehend, der Chat hing bis zu 4 Minuten (Aufgaben 6 Stunden)
    srv = _Server(_stream_error({"message": "model not found", "type": "invalid_request_error", "code": 400}))
    p = prov.Provider(srv, "https://x/v1")
    with pytest.raises(prov.ProviderError, match="Stream-Fehler"):
        _collect(p, {"model": "m", "messages": []}, max_wait=3600)
    assert len(srv.bodies) == 1


def test_a_rejected_parameter_inside_the_stream_is_dropped():
    srv = _Server(_stream_error({"message": "Unsupported value: 'temperature' does not support 0.3 with this model.",
                                 "type": "invalid_request_error", "param": "temperature", "code": "unsupported_value"}),
                  _ok("Antwort"))
    p = prov.Provider(srv, "https://x/v1")
    assert _collect(p, {"model": "gpt-5", "messages": [], "temperature": 0.3}, max_wait=3600) == "Antwort"
    assert "temperature" not in srv.bodies[1]


@pytest.mark.parametrize("err,refused", [
    ({"code": 400, "message": "x"}, True), ({"code": "422"}, True), ({"status": 404}, True),
    ({"code": 429, "message": "rate limit"}, False), ({"code": 503}, False), ({"code": 500}, False),
    ({"type": "invalid_request_error"}, True), ({"message": "overloaded"}, False), ("upstream timeout", False),
    ({"message": "This model's maximum context length is 8192 tokens."}, True), ("HTTP 400: bad", True),
])
def test_refusals_in_the_stream_are_told_apart_from_passing_trouble(err, refused):
    assert prov.stream_refused(err) is refused


# ---------------------------------------------------------------- offene Freigaben bei neuer Nachricht
class _Fut:
    def __init__(self, done=False):
        self._done = done

    def done(self):
        return self._done


def test_a_new_message_answers_the_open_cards_of_its_chat():
    perms = {
        "p1": ("u1", _Fut(), {"chat_id": "c1"}),                                # in diesem Chat
        "p2": ("u1", _Fut(), {"chat_id": "s1", "root_chat_id": "c1"}),          # aus einer Teilaufgabe, im Hauptchat gezeigt
        "p3": ("u1", _Fut(), {"chat_id": "c2"}),                                # anderer Chat
        "p4": ("u2", _Fut(), {"chat_id": "c1"}),                                # andere Person
        "p5": ("u1", _Fut(done=True), {"chat_id": "c1"}),                       # schon beantwortet
    }
    assert SC.open_for_message(perms, "u1", "c1") == ["p1", "p2"]
    # in der Teilaufgabe selbst geschrieben: nur deren Karten
    assert SC.open_for_message(perms, "u1", "s1") == ["p2"]
    assert SC.open_for_message({}, "u1", "c1") == []
    assert SC.NEW_MESSAGE_ANSWER == "skip"

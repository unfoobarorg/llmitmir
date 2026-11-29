"""Matrix (matrix_auth.py): Geräte-Anmeldung über OAuth 2.0 – mit Attrappen-Sitzung, ohne Netz und ohne echtes Konto."""
from __future__ import annotations

import asyncio

import pytest
from _lm import load

A = load("matrix_auth")

BASE = "https://matrix.example.org"
META = {"issuer": "https://auth.example.org/", "account_management_uri": "https://auth.example.org/account",
        "device_authorization_endpoint": "https://auth.example.org/oauth2/device",
        "token_endpoint": "https://auth.example.org/oauth2/token",
        "registration_endpoint": "https://auth.example.org/oauth2/registration",
        "revocation_endpoint": "https://auth.example.org/oauth2/revoke",
        "grant_types_supported": ["authorization_code", "refresh_token", A.DEVICE_GRANT]}


class _Resp:
    def __init__(self, status, data=None):
        self.status, self._data = status, data

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def json(self, content_type=None):
        if isinstance(self._data, Exception):
            raise self._data
        return self._data


class _Session:
    def __init__(self, answers):
        self.answers, self.calls = list(answers), []

    def request(self, method, url, **kw):
        self.calls.append((method, url, kw))
        return self.answers.pop(0)


def run(coro):
    return asyncio.run(coro)


def test_homeserver_base():
    assert A.homeserver_base("matrix.example.org") == BASE
    assert A.homeserver_base("https://matrix.example.org/_matrix/client/v3/") == BASE
    with pytest.raises(A.AuthError, match="https"):
        A.homeserver_base("http://matrix.example.org")
    with pytest.raises(A.AuthError, match="fehlt"):
        A.homeserver_base(" ")
    assert len(A.new_device_id()) == 10 and A.new_device_id().isupper()


def test_discover_checks_endpoints():
    s = _Session([_Resp(200, META)])
    meta = run(A.discover(s, BASE))
    assert meta["token_endpoint"] == META["token_endpoint"] and s.calls[0][1] == BASE + "/_matrix/client/v1/auth_metadata"
    assert s.calls[0][2]["allow_redirects"] is False
    # ältere Server: Rückfall auf die MSC2965-Adresse
    s = _Session([_Resp(404, {"errcode": "M_UNRECOGNIZED"}), _Resp(200, META)])
    assert run(A.discover(s, BASE))["issuer"] == META["issuer"] and "msc2965" in s.calls[1][1]
    evil = dict(META, token_endpoint="https://evil.example/token")
    with pytest.raises(A.AuthError, match="fremden Server"):
        run(A.discover(_Session([_Resp(200, evil)]), BASE))
    plain = dict(META, token_endpoint="http://auth.example.org/token")
    with pytest.raises(A.AuthError, match="https"):
        run(A.discover(_Session([_Resp(200, plain)]), BASE))
    nodevice = {k: v for k, v in META.items() if k != "device_authorization_endpoint"}
    with pytest.raises(A.AuthError, match="Geräte-Anmeldung"):
        run(A.discover(_Session([_Resp(200, nodevice)]), BASE))
    with pytest.raises(A.AuthError, match="MAS"):
        run(A.discover(_Session([_Resp(404, {}), _Resp(404, {})]), BASE))
    with pytest.raises(A.AuthError, match="leitet weiter"):
        run(A.discover(_Session([_Resp(302, {})]), BASE))


def test_register_and_device_flow():
    s = _Session([_Resp(201, {"client_id": "C123"})])
    assert run(A.register(s, META, "https://docs.example.org/llmitmir")) == "C123"
    body = s.calls[0][2]["json"]
    assert body["token_endpoint_auth_method"] == "none" and A.DEVICE_GRANT in body["grant_types"]
    with pytest.raises(A.AuthError, match="nimmt LLMitMir nicht"):
        run(A.register(_Session([_Resp(400, {"error": "invalid_client_metadata"})]), META, "https://x.example"))

    start = {"device_code": "DC", "user_code": "ABCD-EFGH", "verification_uri": "https://auth.example.org/link",
             "verification_uri_complete": "https://auth.example.org/link?code=ABCD-EFGH", "expires_in": 600, "interval": 5}
    s = _Session([_Resp(200, start)])
    info = run(A.device_start(s, META, "C123", "DEVICEABCD"))
    assert info["user_code"] == "ABCD-EFGH" and info["interval"] == 5
    assert s.calls[0][2]["data"]["scope"] == "urn:matrix:client:api:* urn:matrix:client:device:DEVICEABCD"
    # Anmeldedienst kennt nur die alte Form der Rechte
    s = _Session([_Resp(400, {"error": "invalid_scope"}), _Resp(200, start)])
    run(A.device_start(s, META, "C123", "DEVICEABCD"))
    assert "msc2967" in s.calls[1][2]["data"]["scope"]
    evil = dict(start, verification_uri="https://evil.example/link")
    with pytest.raises(A.AuthError, match="fremden Server"):
        run(A.device_start(_Session([_Resp(200, evil)]), META, "C123", "DEVICEABCD"))


def test_poll_refresh_revoke():
    with pytest.raises(A.Pending):
        run(A.device_poll(_Session([_Resp(400, {"error": "authorization_pending"})]), META, "C", "DC"))
    with pytest.raises(A.Pending) as e:
        run(A.device_poll(_Session([_Resp(400, {"error": "slow_down"})]), META, "C", "DC"))
    assert e.value.slow_down
    with pytest.raises(A.AuthError, match="abgelehnt"):
        run(A.device_poll(_Session([_Resp(400, {"error": "access_denied"})]), META, "C", "DC"))
    with pytest.raises(A.AuthError, match="abgelaufen"):
        run(A.device_poll(_Session([_Resp(400, {"error": "expired_token"})]), META, "C", "DC"))
    tok = run(A.device_poll(_Session([_Resp(200, {"access_token": "AT", "refresh_token": "RT", "expires_in": 300})]),
                            META, "C", "DC"))
    assert tok["access_token"] == "AT" and tok["refresh_token"] == "RT"
    assert not A.needs_refresh(tok) and A.needs_refresh(tok, now=tok["expires_at"] - 30)

    s = _Session([_Resp(200, {"access_token": "AT2", "expires_in": 300})])
    new = run(A.refresh(s, META, "C", tok))
    assert new["access_token"] == "AT2" and new["refresh_token"] == "RT"  # ohne neuen Refresh-Token bleibt der alte
    assert s.calls[0][2]["data"]["grant_type"] == "refresh_token"
    with pytest.raises(A.AuthError, match="neu verbinden"):
        run(A.refresh(_Session([_Resp(400, {"error": "invalid_grant"})]), META, "C", tok))

    s = _Session([_Resp(200, {}), _Resp(200, {})])
    assert run(A.revoke(s, META, "C", tok)) and [c[2]["data"]["token_type_hint"] for c in s.calls] == \
        ["refresh_token", "access_token"]

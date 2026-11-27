"""GitLab-Zugänge prüfen (credcheck.py): Gültigkeit, Ablaufdatum und Rechte – ohne echten Server.

Wie bei der Nextcloud-Anmeldung (test_connectors.py) steht eine Attrappe an der Stelle der aiohttp-Sitzung: Sie
liefert vorbereitete Antworten und merkt sich, was angefragt wurde.
"""
from __future__ import annotations

import asyncio
import json
from datetime import date

import pytest
from _lm import load

CK = load("credcheck")
C = load("credentials")

TODAY = date(2026, 11, 27)
BASE = "https://git.example.org"
TOKEN = "glpat-" + "x" * 20  # secret-scan:ignore – Platzhalter


class _Resp:
    def __init__(self, status, data=None, raw=None):
        self.status = status
        self.headers = {}
        self._raw = raw if raw is not None else (json.dumps(data).encode() if data is not None else b"")

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def read(self):
        return self._raw


class _Session:
    """Antwortet je Adresse; eine unbekannte Adresse ist ein Fehler im Test, kein stilles 404."""

    def __init__(self, answers):
        self.answers, self.calls = answers, []

    def request(self, method, url, **kw):
        self.calls.append((method, url, kw))
        answer = self.answers[url]
        if isinstance(answer, Exception):
            raise answer
        return answer


def _cred(url=BASE, token=TOKEN, **extra):
    return {"type": "bearer", "fields": {"url": url, "token": token}, **extra}


def _self(**over):
    data = {"id": 7, "name": "LLMitMir", "revoked": False, "active": True, "scopes": ["read_api"],
            "expires_at": "2027-03-01", "created_at": "2026-11-01T10:00:00.000Z", "last_used_at": None}
    return {**data, **over}


def _check(cred, session):
    return asyncio.run(CK.check_credential(session, cred))


def test_is_gitlab_by_prefix_or_flag():
    assert C.is_gitlab(_cred())
    assert not C.is_gitlab(_cred(token="abc"))
    assert C.is_gitlab(_cred(token="abc", gitlab=True))
    # Instanzen mit eigenem Vorsatz: der Servername verrät GitLab
    assert C.is_gitlab(_cred(url="https://gitlab-ce.example.org", token="abc"))
    assert C.is_gitlab(_cred(url="https://git.example.org/gitlab", token="abc")) is False  # nur der Servername zählt
    assert not C.is_gitlab({"type": "header", "fields": {"key": TOKEN}, "gitlab": True})  # nur Bearer-Tokens
    assert not C.is_gitlab({"type": "bearer", "fields": {}})


@pytest.mark.parametrize("url,base", [(BASE, BASE), (BASE + "/", BASE), (BASE + "/api/v4", BASE),
                                      (BASE + "/api/v4/user?x=1", BASE), ("https://x.example.org/gitlab/", "https://x.example.org/gitlab"),
                                      ("https://x.example.org/gitlab/-/user_settings/personal_access_tokens", "https://x.example.org/gitlab/-/user_settings/personal_access_tokens")])
def test_gitlab_base_keeps_subpath(url, base):
    assert C.gitlab_base(url) == base


def test_valid_token_reads_expiry_and_scopes(monkeypatch):
    s = _Session({BASE + "/api/v4/personal_access_tokens/self": _Resp(200, _self())})
    r = _check(_cred(), s)
    assert r["ok"] and r["expires"] == "2027-03-01" and r["scopes"] == ["read_api"]
    assert "Rechte: read_api" in r["message"] and "gültig bis 01.03.2027" in r["message"]
    method, url, kw = s.calls[0]
    # Token nur im Header, keine Weiterleitung, Zeitgrenze gesetzt
    assert method == "GET" and TOKEN not in url and kw["headers"]["Authorization"] == f"Bearer {TOKEN}"
    assert kw["allow_redirects"] is False and kw["timeout"].total == CK.CHECK_TIMEOUT


def test_address_is_free_even_with_subpath():
    url = "https://intern.example.org:8443/gitlab"
    s = _Session({url + "/api/v4/personal_access_tokens/self": _Resp(200, _self(expires_at=None))})
    r = _check(_cred(url=url + "/"), s)
    assert r["ok"] and r["expires"] == "" and "ohne Ablaufdatum" in r["message"]
    assert [c[1] for c in s.calls] == [url + "/api/v4/personal_access_tokens/self"]  # nichts anderes angefragt


@pytest.mark.parametrize("expires,text", [("2026-11-27", "läuft heute ab (27.11.2026)"),
                                           ("2026-11-28", "läuft morgen ab (28.11.2026)"),
                                           ("2026-12-11", "läuft in 14 Tagen ab (11.12.2026)"),
                                           ("2026-12-12", "gültig bis 12.12.2026")])
def test_warning_two_weeks_before_expiry(expires, text):
    r = CK.gitlab_verdict(200, _self(expires_at=expires), today=TODAY)
    assert r["ok"] and text in r["message"]
    assert ("bitte rechtzeitig erneuern" in r["message"]) == (not text.startswith("gültig"))


def test_expired_or_revoked_token_fails():
    r = CK.gitlab_verdict(200, _self(expires_at="2026-11-26", active=False), today=TODAY)
    assert not r["ok"] and "ist am 26.11.2026 abgelaufen" in r["message"]
    r = CK.gitlab_verdict(200, _self(revoked=True, active=False), today=TODAY)
    assert not r["ok"] and "zurückgezogen" in r["message"]
    r = CK.gitlab_verdict(200, _self(active=False), today=TODAY)
    assert not r["ok"] and "nicht mehr aktiv" in r["message"]


@pytest.mark.parametrize("body,text", [({"error": "invalid_token", "error_description": "Token was revoked. You have to re-authorize"}, "zurückgezogen"),
                                        ({"error": "invalid_token", "error_description": "Token is expired."}, "abgelaufen"),
                                        ({"message": "401 Unauthorized"}, "abgelehnt")])
def test_401_says_why(body, text):
    s = _Session({BASE + "/api/v4/personal_access_tokens/self": _Resp(401, body)})
    r = _check(_cred(), s)
    assert not r["ok"] and r["status"] == 401 and text in r["message"]
    assert CK.looks_like_auth_error(r["message"]) or "HTTP 401" in r["message"]


def test_missing_scope_is_explained():
    r = CK.gitlab_verdict(200, _self(scopes=["read_repository", "write_repository"]), today=TODAY)
    assert not r["ok"] and r["scopes"] == ["read_repository", "write_repository"]
    assert "fehlt das Recht read_api (oder api)" in r["message"] and "read_repository, write_repository" in r["message"]
    # api oder read_api genügt; weitere Rechte stören nicht
    assert CK.gitlab_verdict(200, _self(scopes=["api"]), today=TODAY)["ok"]
    assert CK.gitlab_verdict(200, _self(scopes=["read_api", "read_repository"]), today=TODAY)["ok"]
    # eine Antwort ganz ohne Rechte-Angabe ist nicht „falsch“, nur unbekannt
    r = CK.gitlab_verdict(200, _self(scopes=[]), today=TODAY)
    assert r["ok"] and "Rechte: unbekannt" in r["message"]


def test_old_gitlab_falls_back_to_user():
    s = _Session({BASE + "/api/v4/personal_access_tokens/self": _Resp(404, {"message": "404 Not Found"}),
                  BASE + "/api/v4/user": _Resp(200, {"username": "llmitmir-bot"})})
    r = _check(_cred(), s)
    assert r["ok"] and "@llmitmir-bot" in r["message"] and "expires" not in r  # Ablauf und Rechte sind dort unbekannt
    assert len(s.calls) == 2
    # beide 404: hier ist kein GitLab
    s = _Session({BASE + "/api/v4/personal_access_tokens/self": _Resp(404), BASE + "/api/v4/user": _Resp(404)})
    r = _check(_cred(), s)
    assert not r["ok"] and r["status"] == 404 and "Hier antwortet kein GitLab" in r["message"]
    # alte Instanz, Token ungültig: die Ablehnung von /user zählt
    s = _Session({BASE + "/api/v4/personal_access_tokens/self": _Resp(404), BASE + "/api/v4/user": _Resp(401, {"message": "401 Unauthorized"})})
    assert _check(_cred(), s)["status"] == 401


def test_odd_answers_are_not_a_working_token():
    path = BASE + "/api/v4/personal_access_tokens/self"
    r = _check(_cred(), _Session({path: _Resp(200, raw=b"<html>Anmeldung</html>")}))
    assert not r["ok"] and "nicht von der GitLab-API" in r["message"]
    r = _check(_cred(), _Session({path: _Resp(302)}))
    assert not r["ok"] and "leitet weiter" in r["message"]
    r = _check(_cred(), _Session({path: _Resp(403, {"message": "403 Forbidden"})}))
    assert not r["ok"] and "verweigert" in r["message"]
    r = _check(_cred(), _Session({path: _Resp(500)}))
    assert not r["ok"] and "HTTP 500" in r["message"]
    assert _check(_cred(), _Session({path: _Resp(429)}))["ok"]  # erreichbar, nur gerade zu viele Anfragen


def test_timeout_and_connection_errors_are_reported_not_raised():
    import aiohttp

    path = BASE + "/api/v4/personal_access_tokens/self"
    r = _check(_cred(), _Session({path: asyncio.TimeoutError()}))
    assert not r["ok"] and "Zeitüberschreitung" in r["message"]
    r = _check(_cred(), _Session({path: aiohttp.ClientConnectionError()}))
    assert not r["ok"] and "Keine Verbindung" in r["message"]


def test_url_and_fields_are_checked_first():
    s = _Session({})
    r = _check(_cred(url="git.example.org"), s)
    assert not r["ok"] and "http://" in r["message"] and s.calls == []
    r = _check(_cred(url=""), s)
    assert not r["ok"] and "Adresse (URL) fehlt" in r["message"] and s.calls == []


def test_other_bearer_tokens_keep_the_plain_check():
    s = _Session({"https://api.example.org/": _Resp(200)})
    r = _check({"type": "bearer", "fields": {"url": "https://api.example.org/", "token": "abc"}}, s)
    assert r["ok"] and "erreichbar" in r["message"] and "expires" not in r


def test_apply_result_takes_over_expiry():
    cred = _cred()
    res = CK.gitlab_verdict(200, _self(), today=TODAY)
    assert CK.apply_result(cred, res) and cred["valid_until"] == "2027-03-01" and cred["check"] is res
    assert not CK.apply_result(cred, res)  # gleiches Datum: nichts zu melden
    # die Liste warnt anhand dieses Datums
    assert C.expiry(cred, today=date(2027, 2, 20))["soon"] and not C.expiry(cred, today=TODAY)["soon"]
    # ohne Ablaufdatum bei GitLab bleibt, was die Person selbst eingetragen hat
    mine = _cred(valid_until="2027-05-05")
    assert not CK.apply_result(mine, CK.gitlab_verdict(200, _self(expires_at=None), today=TODAY))
    assert mine["valid_until"] == "2027-05-05"
    # ein fehlgeschlagener Lauf ohne Datum ändert nichts
    assert not CK.apply_result(mine, CK._result(False, "x"))


def test_gitlab_type_needs_no_hook_prefix_or_server_name():
    """Der Typ „GitLab“ (nur Adresse und Token) gilt immer als GitLab – ohne Haken, Vorsatz oder Servername."""
    c = {"type": "gitlab", "fields": {"url": "https://git.example.org", "token": "abc"}}
    assert C.is_gitlab(c)
    t = C.TYPES["gitlab"]
    assert t["fields"] == ["url", "token"] and t["secret"] == {"token"} and t["label"] == "GitLab"
    assert C.auth_for(c) == ({"Authorization": "Bearer abc"}, None)


def test_gitlab_type_is_checked_like_gitlab():
    s = _Session({BASE + "/api/v4/personal_access_tokens/self": _Resp(200, _self())})
    r = _check({"type": "gitlab", "fields": {"url": BASE, "token": "abc"}}, s)
    assert r["ok"] and r["scopes"] == ["read_api"] and "Rechte: read_api" in r["message"]
    # ohne Token oder Adresse geht die Prüfung gar nicht erst los
    assert not _check({"type": "gitlab", "fields": {"url": BASE}}, _Session({}))["ok"]


class _St:
    def __init__(self, creds):
        self.meta = {"credentials": creds}


def _saved(old, **new):
    """Zugang so, wie manage.build_credential ihn nach einer Änderung speichert (ohne Home Assistant)."""
    M = load("manage")
    c = {"id": "k1", "name": "Test", "type": "bearer", "scope": "eigener", "fields": {"url": BASE, "token": TOKEN}, **new}
    return M.build_credential(_St({"k1": old}), c)


def test_toggling_the_gitlab_flag_drops_the_old_check():
    """Wechselt der GitLab-Haken, sagt das alte Prüfergebnis nichts mehr aus (gitlab-Prüfung statt reiner Erreichbarkeit)."""
    old = {"id": "k1", "name": "Test", "type": "bearer", "scope": "eigener", "created": 1, "fields": {"url": BASE, "token": TOKEN},
           "gitlab": False, "check": {"ok": True, "message": "HTTP 200: erreichbar", "at": 1}}
    assert "check" in _saved(old, gitlab=False)          # unverändert: Ergebnis bleibt (nur Notiz o. ä.)
    assert "check" not in _saved(old, gitlab=True)       # Haken an: alt verworfen
    old["gitlab"] = True
    assert "check" in _saved(old, gitlab=True)
    assert "check" not in _saved(old, gitlab=False)      # Haken aus: ebenfalls

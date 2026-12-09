"""Zugangsprobleme im Chat (credproblem.py): gemeldete Ursachen, Admin-Sperre, Anmeldung – ohne Home Assistant."""
from __future__ import annotations

import asyncio

import pytest
from _lm import load

CP = load("credproblem")
V = load("matrix_vault")
MX = load("matrix_client")
MA = load("matrix_auth")
E = load("ews")

CREDS = {
    "kmx": {"id": "kmx", "name": "GWDG Matrix", "type": "matrix", "connector_id": "kn1"},
    "kw": {"id": "kw", "name": "Wetter", "type": "bearer"},
    "kx": {"id": "kx", "name": "Exchange", "type": "ews"},
}


def _classify(reported=None, status="error", names=(), blocked=(), auth=False):
    return CP.classify(reported, status=status, names=names, all_creds=CREDS, blocked_ids=blocked, auth_error=auth, at=100.0)


def test_report_only_inside_a_tool_call():
    CP.report(CP.LOCKED, "kmx")  # kein Meldeplatz offen: nichts passiert
    tok = CP.start()
    CP.report("unsinn", "kmx")
    CP.report(CP.AUTH, "kw")
    CP.report(CP.LOCKED, "kmx")  # die letzte Meldung gilt
    assert CP.finish(tok) == {"kind": CP.LOCKED, "cred_id": "kmx", "wait": None}
    tok = CP.start()
    assert CP.finish(tok) is None


def test_classify_reported_cause_wins_and_names_the_credential():
    p = _classify({"kind": CP.LOCKED, "cred_id": "kmx"}, names=["Wetter"], blocked=["kw"])
    assert p == {"kind": "locked", "cred_id": "kmx", "cred": "GWDG Matrix", "cred_type": "matrix", "connector_id": "kn1",
                 "at": 100.0}
    # Exchange kennt seinen Zugang nicht: dann der aus den Argumenten, mit Wartezeit
    p = _classify({"kind": CP.THROTTLED, "cred_id": None, "wait": 42.4}, names=["exchange"])
    assert p["kind"] == "throttled" and p["cred_id"] == "kx" and p["wait"] == 42 and p["until"] == pytest.approx(142.4)


def test_classify_admin_block_auth_and_nothing():
    assert _classify(names=["Wetter"], blocked=["kw"])["kind"] == CP.BLOCKED
    assert _classify(names=["Wetter"], auth=True)["kind"] == CP.AUTH
    assert _classify(names=["Wetter"]) is None                      # anderer Fehler: kein Hinweis
    assert _classify(names=["Unbekannt"], auth=True) is None         # ohne Zugang kein Hinweis
    assert _classify({"kind": CP.LOCKED, "cred_id": "weg"}) is None
    assert _classify({"kind": CP.LOCKED, "cred_id": "kmx"}, status="ok") is None  # nur fehlgeschlagene Schritte


def test_locked_matrix_vault_reports_its_credential():
    tok = CP.start()
    with pytest.raises(V.Locked, match="gesperrt"):
        V.Vaults().get("u1", "kmx", "GWDG Matrix")
    assert CP.finish(tok) == {"kind": CP.LOCKED, "cred_id": "kmx", "wait": None}


def test_exchange_throttling_reports_the_wait():
    tok = CP.start()
    err = E.EwsBusy("ErrorServerBusy", wait=90)
    assert str(err) == "ErrorServerBusy"  # der Text für das Modell bleibt
    assert CP.finish(tok) == {"kind": CP.THROTTLED, "cred_id": None, "wait": 90}


def test_rejected_matrix_refresh_reports_auth(monkeypatch):
    monkeypatch.setattr(V, "SCRYPT", {"n": 2 ** 10, "r": 8, "p": 1})
    hub = MX.Hub()
    salt, pk = V.new_secrets()
    key = V.derive("richtig-und-lang", salt, V.SCRYPT)
    cred = {"id": "kmx", "name": "GWDG Matrix", "type": "matrix",
            "fields": {"url": "https://matrix.example.org", "client_id": "C1",
                       "vault": V.seal(key, salt, {"access_token": "a", "refresh_token": "r", "expires_at": 0,
                                                    "pickle_key": pk}, MX.bind("u1", "kmx"), V.SCRYPT)}}
    asyncio.run(hub.unlock("u1", cred, "richtig-und-lang"))

    async def meta(session, base):
        return {}

    async def refresh(*a, **kw):
        raise MA.AuthError("Die Anmeldung ist abgelaufen.")

    async def save():
        pass

    monkeypatch.setattr(hub, "auth_meta", meta)
    monkeypatch.setattr(MA, "refresh", refresh)

    async def run():
        tok = CP.start()
        with pytest.raises(MA.AuthError):
            await hub._tokens("u1", cred, None, save)
        return CP.finish(tok)

    assert asyncio.run(run()) == {"kind": CP.AUTH, "cred_id": "kmx", "wait": None}

"""Auto-Save: Versionen, Konflikte, Zusammenfassen und heikle Änderungen (configrev.py) – ohne Home Assistant."""
from __future__ import annotations

import pytest
from _lm import load

CR = load("configrev")
MASK = CR.MASK


def test_versions_are_per_section_and_only_checked_with_base():
    revs = CR.bump({}, ["billing"], "u1", now=10)
    assert CR.rev(revs, "billing") == 1 and CR.rev(revs, "models") == 0
    assert revs["billing"] == {"rev": 1, "by": "u1", "at": 10}
    revs = CR.bump(revs, ["billing", "models"], "u2", now=11)
    assert CR.rev(revs, "billing") == 2 and CR.rev(revs, "models") == 1
    # ohne base (Skripte, alte Oberfläche) kein Konflikt
    assert CR.stale(revs, None, ["billing"]) == []
    assert CR.stale(revs, {"billing": 2, "models": 1}, ["billing", "models"]) == []
    assert CR.stale(revs, {"billing": 1}, ["billing", "models"]) == ["billing"]
    # ein Bereich, den der Browser nicht kennt, aber mitschickt: base 0 gegen rev 1 → Konflikt
    assert CR.stale(revs, {"models": 0}, ["models"]) == ["models"]
    assert CR.stale(revs, {"billing": "kaputt"}, ["billing"]) == ["billing"]


def test_object_versions():
    old = {"id": "p1", "rev": 3}
    assert not CR.obj_stale(old, None) and not CR.obj_stale(None, 0) and not CR.obj_stale(old, 3)
    assert CR.obj_stale(old, 2) and CR.obj_stale({"id": "p1"}, 1) and CR.obj_stale(old, "x")
    new = CR.obj_bump({"id": "p1"}, old, "u1")
    assert new["rev"] == 4 and new["changed_by"] == "u1"
    assert CR.obj_bump({}, None, "u1")["rev"] == 1


def test_conflict_and_confirm_are_value_errors_with_a_clear_message():
    e = CR.Conflict("billing", "Anna")
    assert isinstance(e, ValueError) and "Anna" in str(e) and "neu geladen" in str(e) and e.section == "billing"
    assert str(CR.Conflict("billing")).startswith("Jemand")
    n = CR.NeedsConfirm(["Werkbank entfernen", "Konnektor entfernen"])
    assert isinstance(n, ValueError) and "Werkbank entfernen; Konnektor entfernen" in str(n)


def test_coalescer_logs_the_first_and_counts_the_rest():
    co = CR.Coalescer(60)
    assert co.hit("a", 0) is True
    assert co.hit("a", 10) is False and co.hit("a", 59) is False
    assert co.hit("b", 20) is True  # anderer Bereich: eigener Eintrag
    assert co.due(30) == []
    assert co.due(60) == [("a", 2)]  # „b“ läuft noch
    assert co.due(80) == []  # „b“ ohne weitere Speichervorgänge: kein zweiter Eintrag
    assert co.hit("a", 70) is True  # neues Fenster


CFG = {"shared_key": "alt", "shared_task_key": "", "user_keys": {"u2": "k2"}, "key_mode": "shared",
       "task_key_mode": "same", "provider": {"base_url": "https://a.example/v1"},
       "providers": [{"id": "main"}, {"id": "anthropic", "key": "sk-alt"}],  # secret-scan:ignore
       "werkbank": {"url": "http://wb:8787", "token": "t"}, "idm": {"bind_password": "pw"},
       "connectors": [{"id": "k1", "name": "Nextcloud"}], "credentials_policy": {"lock_chats": True},
       "allowed_users": ["admin", "u2"]}


@pytest.mark.parametrize("c", [
    {"shared_key": MASK}, {"user_keys": {"u2": MASK}}, {"key_mode": "shared"}, {"provider": {"base_url": "https://a.example/v1/"}},
    {"providers": [{"id": "anthropic", "key": MASK, "enabled": True}]}, {"werkbank": {"url": "http://wb:8787", "token": MASK}},
    {"idm": {"bind_password": MASK, "server": "ldaps://x"}}, {"connectors": [{"id": "k1", "name": "Neu"}, {"name": "Zweiter"}]},
    {"credentials_policy": {"lock_chats": True, "allow_central": False, "free_credentials": False}},
    {"allowed_users": ["admin"]}, {"allowed_users": []}, {"billing": {"limit_default": 100}}, {"models": {"enabled": []}},
    {"task_key_mode": "shared"},
])
def test_ordinary_changes_need_no_confirmation(c):
    assert CR.admin_sensitive(CFG, c, "admin") == []


@pytest.mark.parametrize(("c", "text"), [
    ({"shared_key": "neu"}, "gemeinsamen Schlüssel ersetzen"),
    ({"shared_key": ""}, "gemeinsamen Schlüssel entfernen"),
    ({"shared_task_key": "neu"}, "zentralen Aufgaben-Schlüssel ändern"),
    ({"user_keys": {"u2": ""}}, "Schlüssel einer Person ändern"),
    ({"user_keys": {"u3": "neu"}}, "Schlüssel einer Person ändern"),
    ({"key_mode": "per_user_admin"}, "Art der API-Schlüssel wechseln"),
    ({"provider": {"base_url": "https://b.example/v1"}}, "Basis-URL des Hauptanbieters ändern"),
    ({"providers": [{"id": "anthropic", "key": "sk-neu"}]}, "Schlüssel eines Notfall-Anbieters ändern"),  # secret-scan:ignore
    ({"werkbank": {"url": "", "token": ""}}, "die Werkbank entfernen"),
    ({"werkbank": {"url": "http://wb:8787", "token": "neu"}}, "Token der Werkbank ändern"),
    ({"idm": {"bind_password": "neu"}}, "Passwort des Verzeichnis-Kontos ändern"),
    ({"connectors": []}, "Konnektor entfernen"),
    ({"credentials_policy": {"lock_chats": False}}, "nicht mehr für externe Modelle sperren"),
    ({"credentials_policy": {"allow_central": True}}, "zentrale Systemzugänge erlauben"),
    ({"allowed_users": ["u2"]}, "dir selbst den Zugriff"),
])
def test_sensitive_changes_need_confirmation(c, text):
    what = CR.admin_sensitive(CFG, c, "admin")
    assert len(what) == 1 and text in what[0]


def test_task_key_mode_own_removes_the_central_key():
    cfg = dict(CFG, shared_task_key="zentral")
    assert CR.admin_sensitive(cfg, {"task_key_mode": "own"}, "admin") == ["zentralen Aufgaben-Schlüssel entfernen"]
    assert CR.admin_sensitive(CFG, {"task_key_mode": "own"}, "admin") == []


def test_self_lockout_only_counts_when_access_is_actually_lost():
    # vorher leer: Admins hatten Zugriff – mit einer Liste ohne sich selbst nicht mehr
    assert CR.admin_sensitive(dict(CFG, allowed_users=[]), {"allowed_users": ["u2"]}, "admin")
    # schon vorher nicht in der Liste: nichts Neues
    assert CR.admin_sensitive(dict(CFG, allowed_users=["u2"]), {"allowed_users": ["u3"]}, "admin") == []

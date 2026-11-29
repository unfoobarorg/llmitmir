"""Menü ⋯ der Zugangsliste: Name prüfen, Namen für Kopien, Kopie ohne Geheimnisse (credentials.py)."""
from __future__ import annotations

import pytest
from _lm import load

C = load("credentials")

NC = {"id": "k1", "name": "Hof Nextcloud", "type": "webdav", "scope": "dedicated", "external": True,
      "fields": {"url": "https://cloud.example.org", "username": "anna", "password": "geheim", "extra_token": "t0p"},
      "secret_fields": ["extra_token"], "notes": "Teamordner", "valid_until": "2027-01-31", "hosts": ["office.example.org"],
      "readonly": True, "check": {"ok": True, "at": 1}, "uses": 7, "last_used": 5, "ext_uses": 2, "secret_changed": 3,
      "rev": 9, "changed_by": "u1", "created": 1, "updated": 2, "connector_id": None}


def test_clean_name_trims_and_rejects_empty_or_taken():
    creds = {"k1": NC, "k2": {"id": "k2", "name": "Wetter"}}
    assert C.clean_name(creds, "k1", "  Neuer Name  ") == "Neuer Name"
    assert C.clean_name(creds, "k1", "hof nextcloud") == "hof nextcloud"  # der eigene Name zählt nicht als belegt
    with pytest.raises(ValueError, match="Name fehlt"):
        C.clean_name(creds, "k1", "   ")
    with pytest.raises(ValueError, match="schon einen Zugang"):
        C.clean_name(creds, "k1", "WETTER")
    assert len(C.clean_name(creds, "k1", "x" * 200)) == 80


def test_copy_name_counts_up():
    creds = {"k1": NC}
    assert C.copy_name(creds, "Hof Nextcloud") == "Hof Nextcloud (Kopie)"
    creds["k2"] = {"id": "k2", "name": "Hof Nextcloud (Kopie)"}
    assert C.copy_name(creds, "Hof Nextcloud") == "Hof Nextcloud (Kopie 2)"
    creds["k3"] = {"id": "k3", "name": "HOF NEXTCLOUD (KOPIE 2)"}
    assert C.copy_name(creds, "Hof Nextcloud") == "Hof Nextcloud (Kopie 3)"
    assert len(C.copy_name({}, "x" * 80)) <= 80


def test_duplicate_keeps_settings_but_no_secrets_or_history():
    cp = C.duplicate(NC, "k9", "Hof Nextcloud (Kopie)", 100)
    assert cp["id"] == "k9" and cp["name"] == "Hof Nextcloud (Kopie)" and cp["created"] == cp["updated"] == 100
    # Geheimnisse (auch das zusätzlich als geheim markierte Feld) fehlen, Adresse und Benutzer bleiben
    assert cp["fields"] == {"url": "https://cloud.example.org", "username": "anna"}
    # Einstellungen inklusive Freigabe für externe Modelle
    assert cp["external"] is True and cp["scope"] == "dedicated" and cp["readonly"] is True
    assert cp["hosts"] == ["office.example.org"] and cp["notes"] == "Teamordner" and cp["valid_until"] == "2027-01-31"
    assert cp["secret_fields"] == ["extra_token"]
    # keine Geschichte des Originals
    for k in ("check", "uses", "last_used", "ext_uses", "secret_changed", "rev", "changed_by", "connector_id"):
        assert k not in cp
    # echte Kopie: Änderungen an der Kopie ändern das Original nicht
    cp["hosts"].append("x.example.org")
    assert NC["hosts"] == ["office.example.org"]


def test_duplicate_of_a_connection_is_refused():
    with pytest.raises(ValueError, match="Konnektor"):
        C.duplicate(dict(NC, connector_id="nc"), "k9", "X", 1)


def test_duplicate_of_a_gitlab_token_keeps_the_marker_but_not_the_expiry_read_from_gitlab():
    marked = {"id": "k5", "name": "Repo", "type": "bearer", "gitlab": True, "scope": "dedicated", "valid_until": "2027-03-01",
              "fields": {"url": "https://git.example.org", "token": "t" * 24}}
    typed = dict(marked, id="k6", type="gitlab", gitlab=False)
    own = dict(marked, id="k7", gitlab=False, fields={"url": "https://api.example.org", "token": "t" * 24})  # kein GitLab
    cm, ct, co = (C.duplicate(x, "n", "Kopie", 1) for x in (marked, typed, own))
    assert cm["gitlab"] is True and ct["type"] == "gitlab"
    assert "valid_until" not in cm and "valid_until" not in ct
    assert "token" not in cm["fields"] and cm["fields"] == {"url": "https://git.example.org"}
    assert co["valid_until"] == "2027-03-01"  # selbst eingetragenes Datum bleibt

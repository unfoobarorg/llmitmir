"""Konnektoren (connectors.py): Katalog des Admins, Verbindung je Person, Sperre, Login Flow v2."""
from __future__ import annotations

import asyncio

import pytest
from _lm import load

CN = load("connectors")
C = load("credentials")

NC = {"name": "Nextcloud", "type": "webdav", "fixed": {"url": "https://cloud.example.org"}, "login": "nextcloud_flow",
      "hosts": ["office.example.org"], "instructions": "Teamordner liegen unter /Gruppen."}


def test_catalog_is_validated():
    out = CN.clean([NC, {"name": "Wetter", "type": "bearer", "fixed": {"url": "https://api.wetter.example"}}])
    assert [k["login"] for k in out] == ["nextcloud_flow", "form"] and out[0]["hosts"] == ["office.example.org"]
    assert CN.user_fields("webdav", out[0]["fixed"]) == ["username", "password", "share_token"]
    assert CN.user_fields("bearer", out[1]["fixed"]) == ["token"]
    for bad, msg in [({"name": "X", "type": "webdav", "fixed": {"password": "geheim"}}, "geheime Feld"),
                     ({"name": "X", "type": "nix"}, "unbekannter Typ"), ({"type": "webdav"}, "Namen"),
                     ({"name": "X", "type": "bearer", "login": "nextcloud_flow"}, "Login Flow"),
                     ({"name": "X", "type": "bearer", "fixed": {"quatsch": "1"}}, "gibt es beim Typ")]:
        with pytest.raises(ValueError, match=msg):
            CN.clean([bad])
    with pytest.raises(ValueError, match="doppelt"):
        CN.clean([NC, dict(NC)])
    gw = CN.clean([{"name": "Uni", "type": "gwdg", "services": ["calendar", "nix"]}])[0]
    assert gw["services"] == ["calendar"]


def test_admin_order_is_kept_and_ids_survive_reordering():
    """Der Admin sortiert die Konnektoren um: Reihenfolge der Liste = Anzeige für alle, die Kennungen bleiben."""
    first = CN.clean([NC, {"name": "Wetter", "type": "bearer", "fixed": {"url": "https://api.wetter.example"}},
                      {"name": "GitLab", "type": "bearer", "fixed": {"url": "https://git.example.org"}, "enabled": False}])
    ids = {k["name"]: k["id"] for k in first}
    again = CN.clean([first[2], first[0], first[1]])
    assert [k["name"] for k in again] == ["GitLab", "Nextcloud", "Wetter"]
    assert {k["name"]: k["id"] for k in again} == ids          # Zugänge der Personen hängen an der Kennung
    assert [k["name"] for k in CN.enabled({"connectors": again})] == ["Nextcloud", "Wetter"]


def test_connection_uses_fixed_fields_and_own_fields_only():
    k = CN.clean([NC])[0]
    raw = CN.connection_raw(k, {"username": "niko", "password": "app-pw", "url": "https://evil.example"})
    assert raw["fields"] == {"username": "niko", "password": "app-pw", "url": "https://cloud.example.org"}
    assert raw["scope"] == "dedicated" and raw["hosts"] == ["office.example.org"] and raw["name"] == "Nextcloud"


def test_enforce_and_sync_follow_the_admin():
    cfg = {"connectors": CN.clean([NC])}
    k = cfg["connectors"][0]
    meta = {"credentials": {"k1": {"id": "k1", "name": "Nextcloud", "connector_id": k["id"], "scope": "personal",
                                   "fields": {"url": "https://alt.example", "username": "niko"}, "hosts": [], "check": {"ok": True}},
                            "k2": {"id": "k2", "name": "Frei", "fields": {"url": "https://x"}}}}
    assert CN.sync(meta, cfg) == 1
    c = meta["credentials"]["k1"]
    assert c["fields"]["url"] == "https://cloud.example.org" and c["scope"] == "dedicated" and "check" not in c
    assert c["hosts"] == ["office.example.org"] and CN.sync(meta, cfg) == 0
    assert meta["credentials"]["k2"]["fields"] == {"url": "https://x"}


def test_locked_free_and_names():
    cfg = {"connectors": CN.clean([NC, dict(NC, name="Aus", enabled=False)])}
    on, off = cfg["connectors"]
    assert not CN.locked({"connector_id": on["id"]}, cfg)
    assert CN.locked({"connector_id": off["id"]}, cfg) and CN.locked({"connector_id": "weg"}, cfg)
    assert not CN.locked({}, cfg)
    assert CN.free_allowed({}) and not CN.free_allowed({"credentials_policy": {"free_credentials": False}})
    assert [k["name"] for k in CN.enabled(cfg)] == ["Nextcloud"]
    creds = {"a": {"id": "a", "name": "Nextcloud"}}
    assert CN.unique_name(creds, "Nextcloud") == "Nextcloud (2)" and CN.unique_name(creds, "Nextcloud", "a") == "Nextcloud"


def test_unique_name_counts_on_instead_of_doubling_and_has_no_limit():
    """Befund 21.12.2026: vorgeschlagener Name schon vergeben → „GitLab (2) (2)“; ab „(99)“ war Schluss."""
    creds = {str(i): {"id": str(i), "name": n} for i, n in enumerate(["GitLab", "GitLab (2)", "gitlab (4)"])}
    assert CN.unique_name(creds, "GitLab (2)") == "GitLab (3)"
    assert CN.unique_name(creds, "GitLab") == "GitLab (3)"
    assert CN.unique_name(creds, "GitLab (3)") == "GitLab (3)"
    assert CN.unique_name(creds, "GitLab (2)", "1") == "GitLab (2)"  # eigener Name bleibt
    assert CN.unique_name({"a": {"id": "a", "name": "(2)"}}, "(2)") == "(2) (2)"  # nur eine Nummer, kein Stamm
    many = {str(i): {"id": str(i), "name": "Wetter" if i == 1 else f"Wetter ({i})"} for i in range(1, 150)}
    assert CN.unique_name(many, "Wetter") == "Wetter (150)"


def test_prompt_section_and_public_view():
    cfg = {"connectors": CN.clean([NC])}
    k = cfg["connectors"][0]
    text = CN.prompt_section({"k1": {"id": "k1", "name": "Meine Cloud", "connector_id": k["id"]}}, cfg)
    assert "### Nextcloud (Zugang „Meine Cloud“)" in text and "/Gruppen" in text
    assert CN.prompt_section({"k2": {"id": "k2", "name": "Frei"}}, cfg) == ""
    view = CN.public_view(k)
    assert "instructions" not in view and view["user_fields"] == ["username", "password", "share_token"]


def test_several_connections_skill_and_owner_hint():
    k = CN.clean([NC])[0]
    creds = {"a": {"id": "a", "name": "Cloud B", "connector_id": k["id"], "created": 2},
             "b": {"id": "b", "name": "Cloud A", "connector_id": k["id"], "created": 1}, "c": {"id": "c", "name": "Frei"}}
    assert [c["id"] for c in CN.connections_of(creds, k["id"])] == ["b", "a"]
    skills = {"s1": {"id": "s1", "name": "Cloud A nutzen", "credentials": ["b"]}, "s2": {"id": "s2", "name": "frei"}}
    assert [s["id"] for s in CN.skills_of(skills, "b")] == ["s1"] and CN.skills_of(skills, "a") == []
    hint = CN.owner_hint(dict(creds["a"]), {"connectors": [k]}, "Der Zugang")
    assert "„Cloud B“" in hint and "„Nextcloud“" in hint and "Konnektoren" in hint


def test_options_after_connecting():
    nc = CN.clean([NC])[0]
    cred = {"type": "webdav", "connector_id": nc["id"]}
    assert CN.clean_options(nc, cred, {"readonly": 1, "external": 0, "valid_until": "2027-03-01", "access": {"mail": "write"}}) == \
        {"readonly": True, "external": False, "valid_until": "2027-03-01"}
    with pytest.raises(ValueError, match="JJJJ"):
        CN.clean_options(nc, cred, {"valid_until": "1.3.2027"})
    gw = CN.clean([{"name": "Uni", "type": "gwdg", "services": ["mail", "calendar"]}])[0]
    gcred = {"type": "gwdg", "services": ["mail", "calendar"]}
    out = CN.clean_options(gw, gcred, {"access": {"mail": "write", "contacts": "write"}, "readonly": True})
    assert out == {"access": {"mail": "write", "calendar": "read"}}  # Exchange: je Dienst, kein „readonly“
    assert CN.options_text({**gcred, **out}) .startswith("Rechte: E-Mail-Postfach: lesen und schreiben, Kalender: nur lesen")
    assert "nur lesen" in CN.options_text({"type": "webdav", "readonly": True})
    assert C.read_only({"type": "webdav", "readonly": True}) and not C.read_only({"type": "gwdg", "readonly": True})


def test_setup_prompt_uses_the_admin_guide_and_type_labels():
    gw = CN.clean([{"name": "Uni-Mail", "type": "gwdg", "services": ["mail"], "setup": "Kennung steht im Uni-Portal."}])[0]
    text = CN.setup_prompt(gw, None, None, "Niko")
    assert "Uni-Portal" in text and "E-Mail-Adresse, Benutzerkennung, Passwort" in text
    assert "konnektor_verbinden" in text and "konnektor_skill" in text and "nur eine Frage" in text
    nc = CN.clean([NC])[0]
    cred = {"id": "k1", "name": "Meine Cloud", "type": "webdav", "readonly": True}
    text = CN.setup_prompt(nc, cred, [{"name": "Cloud-Regeln"}], "Niko")
    assert "Login Flow" in text and "„Meine Cloud“" in text and "Cloud-Regeln" in text and "Keine eigene Anleitung" in text


def test_nextcloud_base():
    assert CN.nextcloud_base("https://cloud.example.org/remote.php/dav/") == "https://cloud.example.org"
    assert CN.nextcloud_base("https://example.org/nc/") == "https://example.org/nc"
    with pytest.raises(ValueError, match="https"):
        CN.nextcloud_base("http://cloud.example.org")


class _Resp:
    def __init__(self, status, data=None):
        self.status, self._data = status, data

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def json(self, content_type=None):
        return self._data


class _Session:
    def __init__(self, answers):
        self.answers, self.calls = list(answers), []

    def post(self, url, **kw):
        self.calls.append((url, kw))
        return self.answers.pop(0)


def test_login_flow_start_and_poll():
    async def go():
        start = _Session([_Resp(200, {"poll": {"token": "tok", "endpoint": "https://cloud.example.org/login/v2/poll"},
                                      "login": "https://cloud.example.org/login/v2/flow/abc"})])
        info = await CN.flow_start(start, "https://cloud.example.org")
        assert info == {"login": "https://cloud.example.org/login/v2/flow/abc",
                        "endpoint": "https://cloud.example.org/login/v2/poll", "token": "tok"}
        assert start.calls[0][0] == "https://cloud.example.org/index.php/login/v2"
        evil = _Session([_Resp(200, {"poll": {"token": "t", "endpoint": "https://evil.example/poll"},
                                     "login": "https://cloud.example.org/x"})])
        with pytest.raises(ValueError, match="anderen Server"):
            await CN.flow_start(evil, "https://cloud.example.org")
        for login, endpoint in (("javascript://cloud.example.org/%0Aalert(1)", "https://cloud.example.org/poll"),
                                ("https://cloud.example.org/x", "http://cloud.example.org/poll")):
            odd = _Session([_Resp(200, {"poll": {"token": "t", "endpoint": endpoint}, "login": login})])
            with pytest.raises(ValueError, match="anderen Server"):
                await CN.flow_start(odd, "https://cloud.example.org")
        poll = _Session([_Resp(404), _Resp(200, {"server": "https://cloud.example.org", "loginName": "niko",
                                                 "appPassword": "app-123"})])
        assert await CN.flow_poll(poll, info["endpoint"], "tok") is None
        assert await CN.flow_poll(poll, info["endpoint"], "tok") == {"username": "niko", "password": "app-123"}
        assert poll.calls[0][1]["data"] == {"token": "tok"}
        with pytest.raises(ValueError):
            await CN.flow_poll(_Session([_Resp(500)]), info["endpoint"], "tok")

    asyncio.run(go())
    assert CN.flow_expired(0, now_ts=CN.FLOW_TIMEOUT + 1) and not CN.flow_expired(0, now_ts=10)


def test_admin_switches_off_fields_the_connector_does_not_need():
    """Nicht gebrauchte Felder: die Person sieht sie nicht, der Zugang behält sie nicht, die Prüfung verlangt sie nicht."""
    k = CN.clean([{"name": "Ablage", "type": "webdav", "fixed": {"url": "https://cloud.example.org", "share_token": "x"},
                   "disabled": ["share_token", "nix"]}])[0]
    assert k["disabled"] == ["share_token"] and k["fixed"] == {"url": "https://cloud.example.org"}  # fest + aus: aus gilt
    assert CN.user_fields(k) == ["username", "password"] and CN.public_view(k)["disabled"] == ["share_token"]
    raw = CN.connection_raw(k, {"username": "niko", "password": "pw", "share_token": "t"},
                            existing={"id": "k1", "name": "Ablage", "fields": {"share_token": "alt"}})
    assert "share_token" not in raw["fields"] and raw["remove_fields"] == ["share_token"]
    cred = {"id": "k1", "connector_id": k["id"], "type": "webdav", "fields": {"username": "niko", "share_token": "alt"}}
    assert CN.enforce(cred, k) and "share_token" not in cred["fields"] and cred["unused_fields"] == ["share_token"]
    assert not CN.enforce(cred, k)
    # Bearer ohne Adresse: keine „Feld url fehlt“-Meldung, sondern keine automatische Prüfung
    CK = load("credcheck")
    b = CN.clean([{"name": "API", "type": "bearer", "disabled": ["url"], "hosts": ["api.example.org"]}])[0]
    assert CN.user_fields(b) == ["token"]
    bc = {"type": "bearer", "fields": {"token": "t"}}
    CN.enforce(bc, b)
    res = asyncio.run(CK.check_credential(None, bc))
    assert res["ok"] and res.get("skipped")
    for bad, msg in [({"name": "X", "type": "bearer", "disabled": ["url", "token"]}, "Mindestens ein Feld"),
                     (dict(NC, disabled=["password"]), "Login Flow"),
                     ({"name": "X", "type": "bearer", "fixed": {"url": "https://mcp.example.org"}, "disabled": ["token"],
                       "mcp": {"tools": []}}, "MCP")]:
        with pytest.raises(ValueError, match=msg):
            CN.clean([bad])
    # Admin schaltet das Feld wieder ein: der Zugang verliert die Markierung
    on = CN.clean([dict(b, disabled=[])])[0]
    assert CN.enforce(bc, on) and "unused_fields" not in bc


def test_type_other_has_admin_defined_fields():
    """Typ Sonstiges: der Admin legt die Felder an – sonst hätte die Person nichts einzutragen."""
    with pytest.raises(ValueError, match="mindestens ein Feld"):
        CN.clean([{"name": "Wetter", "type": "other"}])
    for fields, msg in [([{"name": "api key"}], "Feldname"), ([{"name": "a"}, {"name": "A"}], "doppelt")]:
        with pytest.raises(ValueError, match=msg):
            CN.clean([{"name": "Wetter", "type": "other", "custom_fields": fields}])
    k = CN.clean([{"name": "Wetter", "type": "other", "fixed": {"base": "https://api.wetter.example", "quatsch": ""},
                   "custom_fields": [{"name": "base", "label": "Adresse"}, {"name": "api_key", "label": "API-Schlüssel", "secret": 1},
                                     {"name": "", "label": "leere Zeile"}]}])[0]
    assert [f["name"] for f in k["custom_fields"]] == ["base", "api_key"] and CN.user_fields(k) == ["api_key"]
    view = CN.public_view(k)
    assert view["secret"] == ["api_key"] and view["labels"] == {"base": "Adresse", "api_key": "API-Schlüssel"}
    with pytest.raises(ValueError, match="geheime Feld"):
        CN.clean([{"name": "W", "type": "other", "custom_fields": [{"name": "k", "secret": True}], "fixed": {"k": "x"}}])
    with pytest.raises(ValueError, match="gibt es beim Typ"):
        CN.clean([{"name": "W", "type": "other", "custom_fields": [{"name": "k"}], "fixed": {"anders": "x"}}])
    raw = CN.connection_raw(k, {"api_key": "geheim", "fremd": "x"})
    assert raw["fields"] == {"api_key": "geheim", "base": "https://api.wetter.example"} and raw["secret_fields"] == ["api_key"]
    cred = {"type": "other", "connector_id": k["id"], "fields": {**raw["fields"], "alt": "weg"}}
    CN.enforce(cred, k)
    assert cred["secret_fields"] == ["api_key"] and "alt" not in cred["fields"]
    assert C.secret_fields(cred) == {"api_key"}
    text = CN.setup_prompt(k, None, None, "Niko")
    assert "API-Schlüssel (Feld `api_key`) – geheim" in text and "Adresse = https://api.wetter.example" in text
    # ältere Konnektoren ohne Feldliste: die festen Felder werden zu Feldern
    old = CN.clean([{"name": "Alt", "type": "other", "fixed": {"base": "https://x.example"}}])[0]
    assert old["custom_fields"] == [{"name": "base", "label": "", "secret": False}]
    assert CN.fields_of({"type": "other", "fixed": {"base": "x"}}) == ["base"]


def test_every_lock_check_knows_the_person():
    """„Nur diese Personen“ gilt überall, wo Zugänge gefiltert werden – auch für Code und „Nachricht schreiben“."""
    import re
    from pathlib import Path

    base = Path(__file__).resolve().parent.parent / "custom_components" / "llmitmir"
    missing = [f"{p.name}:{n}" for p in base.rglob("*.py") for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
               if re.search(r"\bCN\.locked\(\s*\w+\s*,\s*\w+\s*\)", line)]
    assert not missing, missing
    k = CN.clean([dict(NC, id="k1", audience="list", users=["anna"])])[0]
    cred = {"id": "c1", "connector_id": "k1"}
    assert not CN.locked(cred, {"connectors": [k]}, "anna")
    assert CN.locked(cred, {"connectors": [k]}, "bert")


# ---------------------------------------------------------------- Skills und Verbindungen n:n (ADR-0021)
CREDS = {"a": {"id": "a", "name": "Cloud A", "connector_id": "k1"}, "b": {"id": "b", "name": "Cloud B", "connector_id": "k1"},
         "c": {"id": "c", "name": "Frei"}}


def _skills():
    return {"s1": {"id": "s1", "name": "Kontext", "credentials": ["a", "b"]},   # an zwei Verbindungen
            "s2": {"id": "s2", "name": "Schreiben", "credentials": ["a", "c"]},  # Verbindung und freier Zugang
            "s3": {"id": "s3", "name": "Frei", "credentials": ["c"]},            # nur ein freier Zugang
            "s4": {"id": "s4", "name": "Leer"}}


def test_skills_and_connections_are_many_to_many():
    skills = _skills()
    assert CN.connection_ids(skills["s1"], CREDS) == ["a", "b"] and CN.connection_ids(skills["s2"], CREDS) == ["a"]
    assert CN.connection_ids(skills["s3"], CREDS) == [] and CN.connection_ids(skills["s4"], CREDS) == []
    assert [s["name"] for s in CN.skills_of(skills, "a")] == ["Kontext", "Schreiben"]   # sortiert nach Name
    assert [s["name"] for s in CN.skills_of(skills, "b")] == ["Kontext"]


def test_a_skill_is_hidden_only_if_none_of_its_connections_is_usable():
    skills = _skills()
    usable = {"a": CREDS["a"], "c": CREDS["c"]}                       # Verbindung b gesperrt
    assert CN.hidden_skills(skills, CREDS, usable) == set()          # s1 hat noch a, s2 hat a
    assert CN.hidden_skills(skills, CREDS, {"c": CREDS["c"]}) == {"s1", "s2"}   # keine Verbindung nutzbar
    assert CN.hidden_skills(skills, CREDS, {}) == {"s1", "s2"}       # s3/s4 ohne Verbindung sind nie betroffen


def test_set_links_adds_and_removes_without_touching_other_credentials():
    skills = _skills()
    assert CN.set_links(skills, "b", add=["s2", "s3", "s1"], remove=["s4"]) == ["s2", "s3"]   # s1 ist schon dran, s4 war es nie
    assert skills["s2"]["credentials"] == ["a", "c", "b"] and skills["s3"]["credentials"] == ["c", "b"]
    assert CN.set_links(skills, "a", remove=["s1", "s2"]) == ["s1", "s2"]
    assert skills["s1"]["credentials"] == ["b"] and skills["s2"]["credentials"] == ["c", "b"]   # freier Zugang bleibt
    assert CN.set_links(skills, "b", add=["gibt-es-nicht"]) == []


def test_migration_drops_the_old_single_owner_fields():
    meta = {"credentials": {"a": {"id": "a", "connector_id": "k1"}},
            "skills": {"s1": {"id": "s1", "connection_id": "a", "connector_id": "k1", "credentials": ["a"]},
                       "s2": {"id": "s2", "connection_id": "a", "credentials": []},      # Id fehlte in der Liste: wird ergänzt
                       "s3": {"id": "s3", "connection_id": "weg"},                       # Verbindung gibt es nicht mehr
                       "s4": {"id": "s4", "credentials": ["a"]}}}
    assert CN.migrate_skills(meta) == 3
    sk = meta["skills"]
    assert sk["s1"] == {"id": "s1", "credentials": ["a"]} and sk["s2"] == {"id": "s2", "credentials": ["a"]}
    assert sk["s3"] == {"id": "s3"} and sk["s4"] == {"id": "s4", "credentials": ["a"]}
    assert CN.migrate_skills(meta) == 0   # zweiter Lauf ändert nichts


def test_migrated_skills_are_visible_exactly_as_before():
    """Alter Stand: connection_id am Skill, versteckt, wenn die Verbindung im Lauf nicht nutzbar war. Nach der Migration muss
    dieselbe Auswahl herauskommen (ADR-0021)."""
    meta = {"credentials": {"a": {"id": "a", "connector_id": "k1"}, "b": {"id": "b", "connector_id": "k1"}, "c": {"id": "c"}},
            "skills": {"s1": {"id": "s1", "name": "Zu a", "connection_id": "a", "connector_id": "k1", "credentials": ["a"]},
                       "s2": {"id": "s2", "name": "Zu b", "connection_id": "b", "connector_id": "k1", "credentials": ["b"]},
                       "s3": {"id": "s3", "name": "Frei", "credentials": ["c"]}}}
    usable = {"a": meta["credentials"]["a"], "c": meta["credentials"]["c"]}   # Verbindung b gesperrt (Konnektor aus, extern …)
    old_hidden = {sid for sid, s in meta["skills"].items() if s.get("connection_id") and s["connection_id"] not in usable}
    CN.migrate_skills(meta)
    assert CN.hidden_skills(meta["skills"], meta["credentials"], usable) == old_hidden == {"s2"}
    assert all("connection_id" not in s and "connector_id" not in s for s in meta["skills"].values())
    assert [s["id"] for s in CN.skills_of(meta["skills"], "a")] == ["s1"]       # die Zuordnung bleibt erhalten

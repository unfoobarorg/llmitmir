"""Rechte-Rollen (rechte.py, KI-Strategie P0.23) – ohne Home Assistant."""
from __future__ import annotations

import asyncio
import re
import types

import pytest
from _lm import BASE, load

RE = load("rechte")
GV = load("governance")
ORG = load("org")
AU = load("audit")

PEOPLE = {"tm1", "tm2", "tm3", "tla", "gl1", "solo", "admin1", "admin2"}


def _org(enabled=True):
    """Gruppe G mit Team A und Team B; ``tla`` leitet Team A, ``gl1`` die Gruppe, ``solo`` ist in keiner Einheit."""
    return ORG.clean({"enabled": enabled, "units": {
        "g": {"name": "Gruppe Technik", "level": "group", "leads": [{"user_id": "gl1"}]},
        "a": {"name": "Team Netz", "level": "team", "parent": "g", "leads": [{"user_id": "tla"}],
              "members": ["tm1", "tm2"]},
        "b": {"name": "Team Server", "level": "team", "parent": "g", "members": ["tm3"]},
    }}, PEOPLE)


def _cfg(rechte: dict | None = None, aktiv=True, org=None):
    return {"org": org if org is not None else _org(),
            "governance": {"gruppenpolicy": {"aktiv": aktiv}, "rechte": rechte or {}}}


def _run(coro):
    return asyncio.run(coro)


# --- Rollen und Zuordnung ----------------------------------------------------------------------------------------------

def test_ohne_zuordnung_nur_nutzung_admin_aus_home_assistant():
    assert RE.rollen({}, "tm1") == ["nutzung"]
    assert RE.rollen(None, "tm1", ist_admin=True) == ["nutzung", "admin"]


def test_rollen_addieren_sich_aus_standard_person_und_einheit():
    cfg = _cfg({"standard": ["freigabe"], "personen": {"tm1": ["datenschutz"]}, "gruppen": {"g": ["erweitert"]}})
    assert RE.rollen(cfg, "tm1") == ["nutzung", "erweitert", "freigabe", "datenschutz"]
    assert RE.rollen(cfg, "tm3") == ["nutzung", "erweitert", "freigabe"]      # Team B liegt unter G
    assert RE.rollen(cfg, "solo") == ["nutzung", "freigabe"]
    assert RE.herkunft(cfg, "tm1") == {"freigabe": ["standard"], "datenschutz": ["person"],
                                       "erweitert": ["einheit:g"]}


def test_leitung_bekommt_keine_rollen_der_einheit():
    # ADR-0013: Leitung gibt keine Rechte – auch nicht über die Rechte-Rollen der geleiteten Einheit
    cfg = _cfg({"gruppen": {"a": ["erweitert", "freigabe"], "g": ["freigabe"]}})
    assert RE.einheiten_der_person(_org(), "tla") == []
    assert RE.einheiten_der_person(_org(), "gl1") == []
    assert RE.rollen(cfg, "tla") == ["nutzung"] and RE.rollen(cfg, "gl1") == ["nutzung"]
    assert RE.einheiten_der_person(_org(), "tm1") == ["a", "g"]


def test_organisation_aus_keine_rollen_ueber_einheiten():
    cfg = _cfg({"gruppen": {"a": ["erweitert"]}}, org=_org(enabled=False))
    assert RE.rollen(cfg, "tm1") == ["nutzung"]


def test_clean_prueft_rollen_und_einheiten():
    out = RE.clean({"standard": ["Erweitert", "erweitert", ""], "personen": {"tm1": ["freigabe"], "tm2": []},
                    "gruppen": {"a": ["datenschutz", "erweitert"]}}, _org())
    assert out == {"standard": ["erweitert"], "personen": {"tm1": ["freigabe"]},
                   "gruppen": {"a": ["erweitert", "datenschutz"]}}       # feste Reihenfolge, leere fallen weg
    for bad in ({"standard": ["admin"]}, {"standard": ["nutzung"]}, {"standard": ["chef"]}, {"standard": "erweitert"},
                {"personen": {"tm1": "erweitert"}}, {"personen": {"a b": ["erweitert"]}},
                {"gruppen": {"x": ["erweitert"]}}, {"personen": ["tm1"]}):
        with pytest.raises(ValueError):
            RE.clean(bad, _org())
    with pytest.raises(ValueError, match="nicht vergeben"):
        RE.clean({"personen": {"tm1": ["admin"]}})


def test_beschaedigt_heisst_keine_vergebenen_rollen():
    cfg = _cfg({"standard": ["erweitert"], "personen": {"tm1": ["unbekannt"]}})
    assert RE.einstellungen(cfg)["beschaedigt"] is True
    assert RE.rollen(cfg, "tm1") == ["nutzung"]


# --- Sperre ohne „Erweitert“ -------------------------------------------------------------------------------------------

def test_ohne_aktive_policy_keine_sperre():
    # ADR-0023: ohne aktive Gruppen-Policy ändert sich nichts – auch wenn Rollen gespeichert sind
    for cfg in ({}, None, _cfg(aktiv=False), _cfg({"personen": {"tm2": ["erweitert"]}}, aktiv=False)):
        assert not RE.aktiv(cfg)
        for art in ("code", "task", "werkbank"):
            assert RE.sperre(cfg, "tm1", art) is None


def test_aktive_policy_sperrt_ohne_erweitert_mit_hinweis():
    cfg = _cfg({"personen": {"tm2": ["erweitert"]}})
    for art in ("code", "task", "werkbank"):
        why = RE.sperre(cfg, "tm1", art)
        assert why and "„Erweitert“" in why and "Admin" in why
        assert RE.sperre(cfg, "tm2", art) is None
    for art in ("chat", "voice", "sub", "tile", ""):
        assert RE.sperre(cfg, "tm1", art) is None


def test_admin_von_home_assistant_hat_nicht_automatisch_erweitert():
    cfg = _cfg()
    assert "erweitert" not in RE.rollen(cfg, "admin1", ist_admin=True)
    assert RE.sperre(cfg, "admin1", "code")


def test_beschaedigte_policy_sperrt_ohne_erweitert():
    cfg = _cfg()
    cfg["governance"]["gruppenpolicy"] = {"aktiv": True, "gruppen": "kaputt"}
    assert RE.aktiv(cfg) and RE.sperre(cfg, "tm1", "code")


def test_arten_passen_zu_audit_agent_kind():
    # sperre() bekommt die Art aus audit.agent_kind (ToolContext.agent["kind"])
    assert RE.CODE == AU.KIND_CODE and RE.AUFGABE == AU.KIND_TASK
    assert AU.agent_kind({"kind": "code"}) == RE.CODE and AU.agent_kind({"kind": "cowork"}) == RE.CODE
    assert AU.agent_kind({"kind": "task_run"}, {"id": "t"}) == RE.AUFGABE
    assert AU.agent_kind({"kind": "task_run"}, {"id": "t", "origin": "dashboard"}) != RE.AUFGABE   # Kachel


def test_agent_prueft_beim_laufstart():
    src = (BASE / "agent.py").read_text(encoding="utf-8")
    body = src[src.index("    async def _run(self, user, chat: dict, run: Run"):]
    body = body[:body.index("\n    async def ", 10)]
    assert 'RE.sperre(self.config.data, user.id, ctx.agent.get("kind")' in body
    assert body.index("RE.sperre(") < body.index("self.is_external(chat.get(")      # vor jedem Modellaufruf


def test_werkbank_werkzeuge_vollstaendig():
    src = (BASE / "tools" / "werkbank.py").read_text(encoding="utf-8")
    namen = set(re.findall(r'register\(Tool\("([a-z_]+)", "werkbank"', src))
    assert namen and namen == RE.WERKBANK_WERKZEUGE


# --- Prüfpunkt vor_werkzeug --------------------------------------------------------------------------------------------

def _lauf(cfg, user="tm1"):
    kontext = types.SimpleNamespace(manager=types.SimpleNamespace(config=types.SimpleNamespace(data=cfg)))
    return GV.Lauf(art="chat", user_id=user, chat_id="c1", run_id="r1", kontext=kontext)


@pytest.fixture
def _nur_rechte(monkeypatch):
    monkeypatch.setattr(GV, "PAKETE", ("rechte",))
    GV.zuruecksetzen()
    yield
    GV.zuruecksetzen()


def test_rechte_ist_als_paket_angemeldet(_nur_rechte):
    assert GV.pruefungen(GV.VOR_WERKZEUG) == ["rechte"]
    assert GV.pruefungen(GV.VOR_MODELL) == []      # kein Aufwand vor jedem Modellaufruf


def test_vor_werkzeug_sperrt_werkbank_ohne_erweitert(_nur_rechte):
    cfg = _cfg({"personen": {"tm2": ["erweitert"]}})
    e = _run(GV.vor_werkzeug(_lauf(cfg), "shell", {"command": "ls"}))
    assert e.gesperrt and e.pruefung == "rechte" and "„Erweitert“" in e.grund and not e.grund.endswith(".")
    assert _run(GV.vor_werkzeug(_lauf(cfg, "tm2"), "werkbank_fetch", {})).erlaubt
    assert _run(GV.vor_werkzeug(_lauf(cfg), "web_fetch", {})).erlaubt                # andere Werkzeuge: nichts
    assert _run(GV.vor_werkzeug(_lauf(_cfg(aktiv=False)), "shell", {})).erlaubt     # Policy aus: wie bisher


def test_vor_werkzeug_ohne_konfiguration_sperrt_werkbank(_nur_rechte):
    lauf = GV.Lauf(art="chat", user_id="tm1", chat_id="c1", run_id="r1")
    assert _run(GV.vor_werkzeug(lauf, "shell", {})).gesperrt                         # fail closed
    assert _run(GV.vor_werkzeug(lauf, "web_fetch", {})).erlaubt


def test_paket_steht_in_governance():
    assert "rechte" in GV.PAKETE


# --- Zuordnung durch Admins --------------------------------------------------------------------------------------------

def test_admin_kann_sich_datenschutz_nicht_selbst_geben():
    org = ORG.clean({"enabled": True, "units": {"x": {"name": "X", "level": "team", "members": ["admin1"]}}}, PEOPLE)
    alt = _cfg(org=org)
    for neu in ({"personen": {"admin1": ["datenschutz"]}}, {"standard": ["datenschutz"]},
                {"gruppen": {"x": ["datenschutz"]}}):
        assert RE.selbst_vergeben(alt, RE.mit_einstellungen(alt, neu), "admin1")
    assert not RE.selbst_vergeben(alt, RE.mit_einstellungen(alt, {"personen": {"admin2": ["datenschutz"]}}), "admin1")
    # Wer die Rolle schon hat, darf weiter speichern (z. B. andere Personen ändern)
    hat = _cfg({"personen": {"admin1": ["datenschutz"]}}, org=org)
    assert not RE.selbst_vergeben(hat, RE.mit_einstellungen(hat, {"personen": {"admin1": ["datenschutz"],
                                                                               "tm1": ["erweitert"]}}), "admin1")


def test_aenderungen_fuer_das_protokoll():
    alt = {"standard": [], "personen": {"tm1": ["erweitert"], "tm2": ["freigabe"]}, "gruppen": {}}
    neu = {"standard": ["freigabe"], "personen": {"tm1": ["erweitert", "datenschutz"]}, "gruppen": {"a": ["erweitert"]}}
    objs = [e["target"]["object"] for e in RE.aenderungen(alt, neu)]
    assert objs == ["Rechte-Rollen: Standard: +freigabe", "Rechte-Rollen: Person tm1: +datenschutz",
                    "Rechte-Rollen: Person tm2: -freigabe", "Rechte-Rollen: Einheit a: +erweitert"]
    assert all(e["outcome"] == "ok" for e in RE.aenderungen(alt, neu))
    assert RE.aenderungen(neu, neu) == []


def test_mit_einstellungen_laesst_andere_pakete_unberuehrt():
    cfg = _cfg()
    neu = RE.mit_einstellungen(cfg, {"standard": ["erweitert"]})
    assert neu["governance"]["gruppenpolicy"] == {"aktiv": True}
    assert cfg["governance"]["rechte"] == {}                  # das Original bleibt
    assert RE.rollen(neu, "solo") == ["nutzung", "erweitert"]


# --- ADR-0013: Rechte-Rollen geben keine Sicht auf fremde Daten ----------------------------------------------------------

def test_rechte_rollen_wirken_nur_an_den_vorgesehenen_stellen():
    # Wer rechte.py benutzt, darf nur sperren – Zugriffsprüfungen (access.py, org.py, sharing.py) kennen es nicht
    nutzer = sorted(p.relative_to(BASE).as_posix() for p in BASE.rglob("*.py")
                    if p.name != "rechte.py" and re.search(r"\brechte\b", p.read_text(encoding="utf-8"))
                    and "import rechte" in p.read_text(encoding="utf-8"))
    # policyadmin.py zählt nur, wen das Einschalten der Policy sperrt (Rückfrage)
    assert nutzer == ["agent.py", "policyadmin.py", "ws_governance.py"]

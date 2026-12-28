"""Datenklasse lockern nur über einen Admin (klassenantrag.py, ADR-0023) – ohne Home Assistant."""
from __future__ import annotations

import asyncio
import json
import types

import pytest
from _lm import BASE, load
from test_modellgate import DL, _chat, _Store
from test_security import _ImportStore, http_views

KA = load("klassenantrag")
CR = load("configrev")
I18N = load("i18n")
M = load("manage")

AN = {"governance": {"gruppenpolicy": {"aktiv": True}}, "connectors": [{"id": "kn", "datenklasse": "vertraulich"}]}
AUS = {"governance": {"gruppenpolicy": {"aktiv": False}}}


def _p(klasse=None, **kw):
    return {"id": "p1", "name": "Planung", "datenklasse": klasse, **kw}


def _z(klasse=None, host="a.example.org", **kw):
    return {"id": "z1", "name": "Ablage", "type": "webdav", "fields": {"url": f"https://{host}/dav"}, "datenklasse": klasse, **kw}


def _m(cfg=AN):
    ev: list[dict] = []
    m = types.SimpleNamespace(config=types.SimpleNamespace(data=cfg), events=ev, emit=lambda uid, e: None)
    m.audit = types.SimpleNamespace(record=lambda kind, agent, run, **f: ev.append({"kind": kind, "agent": agent, **f}))
    return m


# --- Lockern und strenger stellen --------------------------------------------------------------------------------------

@pytest.mark.parametrize("alt, neu", [(None, "oeffentlich"), ("intern", "oeffentlich"), ("vertraulich", "intern"),
                                      ("vertraulich", None), ("quatsch", "intern")])
def test_lockern_ist_gesperrt_ausgangspunkt_ist_die_wirksame_klasse(alt, neu):
    for art, bau in ((KA.PROJEKT, _p), (KA.ZUGANG, _z)):
        with pytest.raises(KA.NurAdmin):
            KA.anwenden(AN, art, bau(alt), bau(neu), False)
        assert KA.anwenden(AN, art, bau(alt), bau(neu), True) is not None     # Admin darf
        KA.anwenden(AUS, art, bau(alt), bau(neu), False)                      # ohne Policy wie bisher


@pytest.mark.parametrize("alt, neu", [(None, "vertraulich"), ("oeffentlich", "intern"), ("oeffentlich", None), (None, "intern"),
                                      ("oeffentlich", "oeffentlich")])
def test_strenger_oder_gleich_geht_selbst(alt, neu):
    KA.anwenden(AN, KA.PROJEKT, _p(alt), _p(neu), False)
    KA.anwenden(AN, KA.ZUGANG, _z(alt), _z(neu), False)


def test_neues_nicht_direkt_oeffentlich():
    # so ruft project/save für ein neues Projekt auf: alter Stand ohne Kennung
    for alt in (None, {}, {"created": 1}):
        with pytest.raises(KA.NurAdmin):
            KA.anwenden(AN, KA.PROJEKT, alt, _p("oeffentlich"), False)
        assert KA.anwenden(AN, KA.PROJEKT, alt, _p("intern"), False) is None


def test_ablehnung_laedt_im_auto_save_neu():
    assert issubclass(KA.NurAdmin, CR.Conflict)
    assert I18N.tr(str(KA.NurAdmin()), "en") != str(KA.NurAdmin())


def test_anderer_server_am_oeffentlichen_zugang_beginnt_wieder_intern():
    neu = _z("oeffentlich", "b.example.org", klassenantrag={"stand": "genehmigt"})
    assert KA.anwenden(AN, KA.ZUGANG, _z("oeffentlich"), neu, False) == ("oeffentlich", "intern")
    assert neu["datenklasse"] == "intern" and "klassenantrag" not in neu
    zusatz = _z("oeffentlich", hosts=["b.example.org"])
    KA.anwenden(AN, KA.ZUGANG, _z("oeffentlich"), zusatz, False)
    assert zusatz["datenklasse"] == "intern"
    # vertraulich bleibt vertraulich, der Admin behält die Klasse, ohne Policy bleibt alles
    for cfg, klasse, admin in ((AN, "vertraulich", False), (AN, "oeffentlich", True), (AUS, "oeffentlich", False)):
        z = _z(klasse, "b.example.org")
        KA.anwenden(cfg, KA.ZUGANG, _z(klasse), z, admin)
        assert z["datenklasse"] == klasse


def test_zugang_eines_konnektors_bleibt_aussen_vor():
    z = _z(connector_id="kn")
    assert KA.anwenden(AN, KA.ZUGANG, None, z, False) is None
    with pytest.raises(ValueError, match="Konnektor"):
        KA.stellen(AN, KA.ZUGANG, z, "intern", "gute Gründe", "a1", 1.0)


# --- Antrag ------------------------------------------------------------------------------------------------------------

def test_antrag_genehmigen_und_ablehnen():
    p = _p()
    KA.stellen(AN, KA.PROJEKT, p, "oeffentlich", "  Nur Texte\nder Webseite ", "a1", 1.0)
    assert p["datenklasse"] is None and p["klassenantrag"]["stand"] == "offen"          # bis dahin gilt die alte Klasse
    assert p["klassenantrag"]["von"] == "intern" and p["klassenantrag"]["grund"] == "Nur Texte der Webseite"
    KA.entscheiden(AN, KA.PROJEKT, p, "a1", False, "adm", 2.0)
    assert p["datenklasse"] is None and p["klassenantrag"]["stand"] == "abgelehnt"
    KA.stellen(AN, KA.PROJEKT, p, "oeffentlich", "Neuer Versuch", "a2", 3.0)
    with pytest.raises(CR.Conflict):
        KA.entscheiden(AN, KA.PROJEKT, p, "a1", True, "adm", 4.0)                       # ersetzter Antrag
    KA.entscheiden(AN, KA.PROJEKT, p, "a2", True, "adm", 4.0)
    assert p["datenklasse"] == "oeffentlich" and p["klassenantrag"]["entschieden_von"] == "adm"
    with pytest.raises(CR.Conflict):
        KA.entscheiden(AN, KA.PROJEKT, p, "a2", False, "adm", 5.0)                      # schon entschieden
    with pytest.raises(CR.Conflict):
        KA.entscheiden(AN, KA.PROJEKT, None, "a2", True, "adm", 5.0)                    # inzwischen gelöscht


def test_antrag_braucht_policy_lockerung_und_begruendung():
    with pytest.raises(ValueError, match="Policy ist aus"):
        KA.stellen(AUS, KA.PROJEKT, _p(), "oeffentlich", "gute Gründe", "a", 1.0)
    with pytest.raises(ValueError, match="keinen Antrag"):
        KA.stellen(AN, KA.PROJEKT, _p(), "vertraulich", "gute Gründe", "a", 1.0)
    for grund in ("", "  a  ", "x" * (KA.GRUND_MAX + 1)):
        with pytest.raises(ValueError):
            KA.stellen(AN, KA.PROJEKT, _p(), "oeffentlich", grund, "a", 1.0)


def test_antrag_verfaellt_wenn_sich_die_grundlage_aendert():
    z = _z()
    KA.stellen(AN, KA.ZUGANG, z, "oeffentlich", "gute Gründe", "a", 1.0)
    gleich = dict(z, name="Neuer Name")
    KA.anwenden(AN, KA.ZUGANG, z, gleich, False)
    assert gleich["klassenantrag"]["stand"] == "offen"
    for neu in (dict(z, datenklasse="vertraulich"), dict(z, fields={"url": "https://b.example.org"})):
        KA.anwenden(AN, KA.ZUGANG, z, neu, False)
        assert "klassenantrag" not in neu


def test_admin_liste_ohne_inhalte_und_ohne_policy_leer():
    p, z = _p(instructions="geheim", description="geheim"), _z(notes="geheim")
    KA.stellen(AN, KA.PROJEKT, p, "oeffentlich", "Grund eins", "a1", 2.0)
    KA.stellen(AN, KA.ZUGANG, z, "oeffentlich", "Grund zwei", "a2", 1.0)
    personen = [("u1", {"projects": {"p1": p, "p2": _p()}, "credentials": {"z1": z}}), ("u2", {})]
    liste = KA.offene(AN, personen)
    assert [x["id"] for x in liste] == ["a2", "a1"]
    assert set(liste[0]) == {"person", "art", "objekt", "name", "id", "von", "nach", "grund", "am"}
    assert "geheim" not in json.dumps(liste) and "example.org" not in json.dumps(liste)
    assert KA.offene(AUS, personen) == []


# --- Wege: Zugang speichern, kopieren, importieren ---------------------------------------------------------------------

def _st(**creds):
    st = _ImportStore()
    st.meta["credentials"] = creds
    return st


def test_zugang_speichern_erzwingt_und_protokolliert_ohne_begruendung():
    st, m = _st(z1=_z("intern")), _m()
    m.config.data = {**AN, "credentials_policy": {}}
    roh = {"id": "z1", "datenklasse": "oeffentlich", "klassenantrag": {"stand": "genehmigt"}}
    with pytest.raises(KA.NurAdmin):
        asyncio.run(M.save_credential(m, "u1", st, roh))
    assert st.meta["credentials"]["z1"]["datenklasse"] == "intern" and "klassenantrag" not in st.meta["credentials"]["z1"]
    assert (m.events[-1]["tool"], m.events[-1]["outcome"], m.events[-1]["kind"]) == ("klasse_geaendert", "denied", "data_rule")
    assert m.events[-1]["target"] == {"object": "Zugang Ablage: intern → öffentlich"}
    asyncio.run(M.save_credential(m, "u1", st, {"id": "z1", "datenklasse": "vertraulich"}))
    assert (m.events[-1]["outcome"], m.events[-1]["agent"]["kind"]) == ("ok", "person")
    asyncio.run(M.save_credential(m, "adm", st, {"id": "z1", "datenklasse": "oeffentlich"}, admin=True))
    assert st.meta["credentials"]["z1"]["datenklasse"] == "oeffentlich" and m.events[-1]["kind"] == "admin_action"
    n = len(m.events)
    asyncio.run(M.save_credential(m, "u1", st, {"id": "z1", "name": "Umbenannt"}))
    assert len(m.events) == n


def test_kopie_uebernimmt_keine_genehmigung():
    for cfg, admin, soll in ((AN, False, "intern"), (AN, True, "oeffentlich"), (AUS, False, "oeffentlich")):
        st = _st(z1=_z("oeffentlich", klassenantrag={"stand": "genehmigt"}))
        kopie = asyncio.run(M.duplicate_credential(_m(cfg), "u1", st, "z1", admin=admin))
        assert kopie["datenklasse"] == soll and "klassenantrag" not in kopie


def test_import_lockert_nie():
    bundle = {"credentials": [{"name": "Ablage", "type": "webdav", "datenklasse": "oeffentlich", "fields": {"url": "https://b.example.org"}},
                              {"name": "Neu", "datenklasse": "oeffentlich"}],
              "projects": [{"name": "Planung", "datenklasse": "oeffentlich"}, {"name": "Neues", "datenklasse": "oeffentlich"}]}
    for alt, soll in ((_z("vertraulich"), "vertraulich"), (_z("oeffentlich"), "intern"), (_z(connector_id="kn"), "vertraulich")):
        st = _st(z1=alt)
        st.meta["projects"] = {"p1": _p("vertraulich")}
        m = _m()
        m.scheduler = None
        asyncio.run(http_views.import_bundle(None, m, types.SimpleNamespace(id="u1"), st, bundle))
        creds = {c["name"]: KA.klasse(KA.ZUGANG, c, AN) for c in st.meta["credentials"].values()}
        assert creds == {"Ablage": soll, "Neu": "intern"}
        assert {p["name"]: KA.klasse(KA.PROJEKT, p, AN) for p in st.meta["projects"].values()} == {"Planung": "vertraulich", "Neues": "intern"}


# --- Umweg über das Projekt eines Chats --------------------------------------------------------------------------------

def test_chat_behaelt_beim_umzug_die_klasse_seines_projekts():
    text = [{"id": "m1", "role": "user", "content": "x"}]
    chat = _chat(project_id="geheim")
    chat["messages"] = text
    assert asyncio.run(M.klasse_vor_umzug(_m(), _Store(chat), chat)) is True
    chat["project_id"] = None
    assert DL.klasse_von(chat) == "vertraulich"
    # leerer Chat, Chat ohne Projekt, Policy aus: keine Marke
    for cfg, projekt, inhalt in ((AN, "geheim", []), (AN, None, text), (AUS, "geheim", text)):
        c = _chat(project_id=projekt)
        c["messages"] = inhalt
        assert asyncio.run(M.klasse_vor_umzug(_m(cfg), _Store(c), c)) is False
        assert DL.klasse_von(c) is None


def test_alle_speicherwege_sind_angebunden():
    """Wer Projekte oder Zugänge ablegt, muss die Prüfung aufrufen. Ein neuer Weg fällt hier auf."""
    ablagen = {f.relative_to(BASE).as_posix(): sum(f.read_text(encoding="utf-8").count(x) for x in (
        'st.meta["projects"][pid] = ', 'st.meta["credentials"][cred["id"]] = ', 'meta["projects"][pid] = dict(', 'meta["credentials"][cid] = {'))
        for f in BASE.rglob("*.py")}
    assert {k: v for k, v in ablagen.items() if v} == {"agent.py": 1, "http.py": 2, "manage.py": 2, "ws.py": 1}
    ws = (BASE / "ws.py").read_text(encoding="utf-8")
    assert "M.klasse_pruefen(m, user.id, KA.PROJEKT, old, proj, user.is_admin)" in ws and ws.count("M.klasse_vor_umzug(") == 2

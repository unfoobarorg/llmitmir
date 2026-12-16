"""Modellklasse von Hand und Zulassungsliste (modellzulassung.py, KI-Strategie P0.2) – ohne Home Assistant."""
from __future__ import annotations

import ast
import types

import pytest

from _lm import BASE, load
from test_governance import _load_agent

MZ = load("modellzulassung")
CONST = load("const")

T = 1765720000.0


def _cfg(aktiv=False, **modelle) -> dict:
    return {CONST.GOVERNANCE_KEY: {MZ.PAKET: {"aktiv": aktiv, "modelle": modelle}}}


def _frei(klasse="lokal", **kw) -> dict:
    return {"klasse": klasse, "zugelassen": True, "herkunft": "Mistral AI", "lizenz": "Apache-2.0",
            "hosting": "Rechenzentrum des Hauptanbieters", "modellkarte": "https://example.org/karte", **kw}


# ----------------------------------------------------------------- Standard: Verhalten wie bisher

def test_ohne_einstellungen_alles_wie_bisher():
    for cfg in ({}, None, {CONST.GOVERNANCE_KEY: "kaputt"}, {CONST.GOVERNANCE_KEY: {MZ.PAKET: []}}):
        assert not MZ.aktiv(cfg)
        assert MZ.zugelassen(cfg, "irgendein-modell")
        assert MZ.klasse(cfg, "irgendein-modell", False) == MZ.LOKAL
        assert MZ.klasse(cfg, "foundry:claude", True) == MZ.EXTERN
    assert MZ.einstellungen({}) == {"aktiv": False, "modelle": {}}


def test_klasse_vom_admin_auch_bei_ausgeschalteter_liste():
    cfg = _cfg(False, a={"klasse": "extern"}, b={"klasse": "unklar"}, c={"klasse": "lokal"})
    assert MZ.klasse(cfg, "a", False) == MZ.EXTERN
    assert MZ.klasse(cfg, "b", False) == MZ.UNKLAR
    assert MZ.klasse(cfg, "c", False) == MZ.LOKAL
    assert all(MZ.zugelassen(cfg, k) for k in "abc")  # Liste aus: alles zugelassen


def test_unklar_gilt_wie_extern():
    assert MZ.gilt_extern(MZ.UNKLAR) and MZ.gilt_extern(MZ.EXTERN) and not MZ.gilt_extern(MZ.LOKAL)


def test_nicht_aus_dem_namen_geraten():
    # Bei eingeschalteter Liste zählt nur der Eintrag des Admins: ohne Eintrag unklar, egal wie das Modell heißt
    cfg = _cfg(True)
    for key in ("lokal-llama", "local-model", "qwen3.8-27b", "my-onprem-model"):
        assert MZ.klasse(cfg, key, False) == MZ.UNKLAR


def test_anbieter_extern_bleibt_extern():
    cfg = _cfg(True, x=_frei("lokal"), y=_frei("unklar"))
    assert MZ.klasse(cfg, "x", True) == MZ.EXTERN   # strengere Angabe gewinnt
    assert MZ.klasse(cfg, "y", True) == MZ.UNKLAR
    assert MZ.klasse(cfg, "x", False) == MZ.LOKAL


# ----------------------------------------------------------------- Zulassung

def test_liste_an_nur_zugelassene_modelle():
    cfg = _cfg(True, frei=_frei(), gesperrt=dict(_frei(), zugelassen=False))
    assert MZ.zugelassen(cfg, "frei")
    assert not MZ.zugelassen(cfg, "gesperrt")
    assert not MZ.zugelassen(cfg, "neu-aufgetaucht")      # neue Modelle: nicht zugelassen
    assert not MZ.zugelassen(cfg, "")
    assert "nicht zugelassen" in MZ.grund("neu-aufgetaucht")


def test_gespeicherte_zulassung_ohne_klasse_gilt_nicht():
    cfg = _cfg(True, x={"zugelassen": True, "herkunft": "a", "hosting": "b"})
    assert not MZ.zugelassen(cfg, "x")
    assert MZ.einstellungen(cfg)["modelle"]["x"]["zugelassen"] is False


def test_clean_entfernt_unbekanntes_und_kuerzt():
    s = MZ.clean({"aktiv": "ja", "fremd": 1, "modelle": {
        "m": {"klasse": "irgendwas", "zugelassen": "true", "herkunft": "x" * 999, "geheim": "nein",
              "modellkarte": "javascript:alert(1)"},
        "": {"klasse": "lokal"}, "n": "kaputt"}})
    assert s["aktiv"] is False and set(s) == {"aktiv", "modelle"}
    assert list(s["modelle"]) == ["m"]
    e = s["modelle"]["m"]
    assert e["klasse"] is None and e["zugelassen"] is False and "geheim" not in e
    assert len(e["herkunft"]) == MZ.TEXT_MAX and e["modellkarte"] == ""


def test_setzen_freigabe_braucht_klasse_und_pflichtfelder():
    with pytest.raises(ValueError, match="Modellklasse"):
        MZ.setzen({}, "m", {"zugelassen": True, "herkunft": "a", "hosting": "b"}, False, "u", T)
    with pytest.raises(ValueError, match="Hosting-Ort"):
        MZ.setzen({}, "m", {"klasse": "lokal", "zugelassen": True, "herkunft": "a"}, False, "u", T)
    neu = MZ.setzen({}, "m", {"klasse": "lokal", "zugelassen": True, "herkunft": "a", "hosting": "b"}, False, "u", T)
    e = neu["modelle"]["m"]
    assert e["zugelassen"] and e["klasse"] == "lokal" and e["von"] == "u" and e["geaendert"] == T
    assert e["lizenz"] == "" and e["modellkarte"] == ""   # Lizenz und Modellkarte sind keine Pflicht


def test_setzen_aendert_nur_genannte_felder():
    alt = MZ.setzen({}, "m", _frei(), False, "u", T)
    neu = MZ.setzen(alt, "m", {"zugelassen": False}, False, "v", T + 5)
    e = neu["modelle"]["m"]
    assert not e["zugelassen"] and e["klasse"] == "lokal" and e["herkunft"] == "Mistral AI" and e["von"] == "v"
    assert alt["modelle"]["m"]["zugelassen"]  # das Original bleibt unverändert


def test_setzen_prueft_werte():
    with pytest.raises(ValueError, match="Modellklasse"):
        MZ.setzen({}, "m", {"klasse": "intern"}, False, "u", T)
    with pytest.raises(ValueError, match="Modellkarte"):
        MZ.setzen({}, "m", {"modellkarte": "ftp://x"}, False, "u", T)
    with pytest.raises(ValueError, match="nie lokal"):
        MZ.setzen({}, "foundry:claude", {"klasse": "lokal"}, True, "u", T)
    with pytest.raises(ValueError, match="Unbekanntes"):
        MZ.setzen({}, "  ", {"klasse": "lokal"}, False, "u", T)
    assert MZ.setzen({}, "foundry:claude", {"klasse": "extern"}, True, "u", T)["modelle"]["foundry:claude"]["klasse"] == "extern"


def test_schalten_nur_mit_zugelassenem_angebotenem_modell():
    kat = [{"key": "a"}, {"key": "b"}]
    with pytest.raises(ValueError, match="mindestens ein"):
        MZ.schalten({}, True, kat)
    nur_alt = MZ.setzen({}, "weg", _frei(), False, "u", T)  # zugelassen, aber nicht mehr angeboten
    with pytest.raises(ValueError):
        MZ.schalten(nur_alt, True, kat)
    s = MZ.schalten(MZ.setzen({}, "a", _frei(), False, "u", T), True, kat)
    assert s["aktiv"] is True
    assert MZ.schalten(s, False, [])["aktiv"] is False  # ausschalten geht immer


def test_ansicht_zeigt_neue_modelle_als_nicht_zugelassen():
    cfg = _cfg(True, a=_frei(), b=_frei("lokal"), weg=_frei("extern"))
    kat = [{"key": "a", "name": "A", "external": False, "billed": False},
           {"key": "b", "name": "B", "external": True, "billed": False},
           {"key": "neu", "name": "Neu", "external": False, "billed": False},
           {"key": "foundry:c", "name": "C", "external": True, "billed": True}]
    v = MZ.ansicht(cfg, kat)
    assert v["aktiv"] and v["klassen"] == ["lokal", "extern", "unklar"]
    z = {x["key"]: x for x in v["modelle"]}
    assert list(z) == ["a", "b", "neu", "foundry:c", "weg"]
    assert z["a"]["zugelassen"] and z["a"]["wirksam"] == "lokal" and not z["a"]["extern"]
    assert z["b"]["wirksam"] == "extern" and z["b"]["hinweis"]        # Admin sagt lokal, Anbieter extern
    assert not z["neu"]["zugelassen"] and not z["neu"]["eingetragen"] and z["neu"]["wirksam"] == "unklar"
    assert z["foundry:c"]["billed"] and z["foundry:c"]["wirksam"] == "extern"
    assert not z["weg"]["angeboten"] and z["weg"]["eingetragen"]


def test_ansicht_liste_aus_alles_zugelassen():
    v = MZ.ansicht({}, [{"key": "a", "name": "A", "external": False, "billed": False}])
    assert not v["aktiv"] and v["modelle"][0]["zugelassen"] and not v["modelle"][0]["freigegeben"]


def test_entfernen_setzt_auf_nicht_festgelegt():
    kat = [{"key": "a"}, {"key": "b"}]
    s = MZ.setzen(MZ.setzen({}, "a", _frei(), False, "u", T), "b", _frei("extern"), False, "u", T)
    neu = MZ.entfernen(s, "b", kat)
    assert "b" not in neu["modelle"] and "a" in neu["modelle"]
    cfg = {CONST.GOVERNANCE_KEY: {MZ.PAKET: neu}}
    assert MZ.gesetzte_klasse(cfg, "b") is None and MZ.klasse(cfg, "b", False) == MZ.LOKAL  # Liste aus: wie bisher
    with pytest.raises(ValueError, match="keinen Eintrag"):
        MZ.entfernen(neu, "b", kat)


def test_entfernen_laesst_bei_liste_an_ein_modell_uebrig():
    kat = [{"key": "a"}, {"key": "b"}]
    s = MZ.schalten(MZ.setzen({}, "a", _frei(), False, "u", T), True, kat)
    with pytest.raises(ValueError, match="letzte zugelassene"):
        MZ.entfernen(s, "a", kat)
    s = MZ.setzen(s, "b", {"klasse": "unklar"}, False, "u", T)  # nur Klasse, nicht zugelassen
    assert "b" not in MZ.entfernen(s, "b", kat)["modelle"]
    assert MZ.entfernen(MZ.schalten(s, False, kat), "a", kat)["aktiv"] is False


# ----------------------------------------------------------------- agent.py liest die Zulassung

A = _load_agent()
PV = load("providers")


def _manager(cfg: dict, known: list[dict], access: dict | None = None):
    """Nur die Methoden des Managers, die die Modellklasse und Zulassung betreffen."""
    data = dict(cfg, models={"known": known, "enabled": [m["id"] for m in known]}, model_access=access or {})
    M = A.Manager
    fake = types.SimpleNamespace(config=types.SimpleNamespace(data=data), observed={},
                                 ext_model=lambda key: None, ext_models=lambda: [])
    for name in ("is_external", "modellklasse", "model_class", "model_info", "may_use_model", "model_usable",
                 "live_models", "model_selectable"):
        setattr(fake, name, types.MethodType(getattr(M, name), fake))
    return fake


KNOWN = [{"id": "lokal-a", "status": "ready"}, {"id": "lokal-b", "status": "ready"},
         {"id": "fwd", "status": "ready", "external": True}]


def test_agent_ohne_liste_wie_bisher():
    m = _manager({}, KNOWN)
    assert not m.is_external("lokal-a") and m.is_external("fwd") and m.is_external("foundry:claude")
    assert m.modellklasse("lokal-a") == "lokal" and m.modellklasse("fwd") == "extern"
    assert m.model_class("lokal-a") == "main" and m.model_class("fwd") == "external"
    assert m.model_class("foundry:claude") == "billed"
    assert m.may_use_model("u", "lokal-a") and not m.may_use_model("u", "fwd")  # extern: nur nach Freigabe je Person
    assert [x["id"] for x in m.live_models()] == ["lokal-a", "lokal-b", "fwd"]
    assert m.model_usable("lokal-b")


def test_agent_liste_an_nur_zugelassene():
    cfg = _cfg(True, **{"lokal-a": _frei("lokal"), "fwd": _frei("extern")})
    m = _manager(cfg, KNOWN, access={"fwd": ["u"]})
    assert [x["id"] for x in m.live_models()] == ["lokal-a", "fwd"]   # automatische Wahl nur unter Zugelassenen
    assert [x["id"] for x in m.live_models(False)] == ["lokal-a", "lokal-b", "fwd"]
    assert m.may_use_model("u", "lokal-a") and not m.may_use_model("u", "lokal-b")
    assert m.may_use_model("u", "fwd")
    assert not m.model_usable("lokal-b") and m.model_usable("lokal-a")
    ok, why = m.model_selectable("u", "lokal-b")
    assert not ok and "nicht zugelassen" in why
    # nicht eingetragen = unklar = extern (fürs Protokoll: extern beim Hauptanbieter)
    assert m.is_external("lokal-b") and m.modellklasse("lokal-b") == "unklar" and m.model_class("lokal-b") == "external"


def test_agent_klasse_extern_macht_hauptmodell_extern():
    m = _manager(_cfg(False, **{"lokal-b": {"klasse": "extern"}}), KNOWN)
    assert m.is_external("lokal-b") and m.model_class("lokal-b") == "external"
    assert not m.may_use_model("u", "lokal-b")  # gilt jetzt wie ein externes Modell: Freigabe je Person nötig
    assert not m.is_external("lokal-a")


def test_agent_lauf_bricht_bei_nicht_zugelassenem_modell_ab():
    # Manager._run: nach dem Ersatz für ein nicht nutzbares Modell prüft der Lauf die Zulassung und bricht mit Grund ab
    src = (BASE / "agent.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    run = next(n for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef) and n.name == "_run")
    seg = ast.get_source_segment(src, run)
    i_ersatz = seg.index("is not available, run %s uses %s")
    i_pruef = seg.index("if not MZ.zugelassen(self.config.data, chat.get(\"model\") or \"\"):")
    i_audit = seg.index("self.audit.record(AU.EV_RUN")
    assert i_ersatz < i_pruef < i_audit
    assert "raise QuotaError(MZ.grund(" in seg[i_pruef:i_audit]


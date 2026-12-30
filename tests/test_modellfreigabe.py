"""Neue Modelle erst nach Freigabe (modellfreigabe.py, KI-Strategie E3, ADR-0030) – ohne Home Assistant."""
from __future__ import annotations

import asyncio
import copy
import types

import pytest

from test_modellgate import A, EXT, GV, LOKAL, UNKLAR, _ctx, _known, _welt

MF, MZ, PV = A.MF, A.MZ, A.PV
NEU, FOUNDRY = "ganz-neu", "foundry:claude-neu"
SPRACHE = "whisper-large-v3"
T = 1766500000.0


@pytest.fixture(autouse=True)
def _pruefungen():
    GV.zuruecksetzen()
    GV._laden()
    yield
    GV.zuruecksetzen()


def _run(coro):
    return asyncio.run(coro)


def _cfg(policy=True, aktiv=False, access=None, **mz) -> dict:
    return {"governance": {"gruppenpolicy": {"aktiv": policy}, "modellzulassung": {"aktiv": aktiv, "modelle": {}, **mz}},
            "model_access": access or {}}


def _frei(klasse="lokal", **kw) -> dict:
    return {"klasse": klasse, "zugelassen": True, "herkunft": "a", "hosting": "b", **kw}


def _kat(*keys, extern=()) -> list[dict]:
    return [{"key": k, "name": k, "external": k in extern or PV.is_external(k), "billed": PV.is_external(k)} for k in keys]


class _Stelle:
    """Meldestelle, die nur mitschreibt."""

    def __init__(self):
        self.gemeldet, self.gut = [], []

    async def melden(self, art, schluessel="", angaben=()):
        self.gemeldet.append((art, schluessel, list(angaben)))

    async def behoben(self, arten, schluessel=""):
        self.gut.append((*arten, schluessel))


def _neue_welt(policy=True, **kw):
    """Wie in test_modellgate, dazu ein neues Modell ohne Einstufung beim Hauptanbieter und eines bei Foundry."""
    m, st, c, ctx = _welt(policy=policy, **kw)
    m.config.data["models"]["known"].append(_known(NEU))
    m.ext_models = lambda: [{"key": FOUNDRY, "id": "claude-neu", "name": "Claude", "provider": "foundry", "price": {"in": 1, "out": 1},
                             "input": ["text"], "output": ["text"], "context": 1000}]
    m.config.data["model_access"][FOUNDRY] = ["u1"]
    if m.config.data["governance"]["modellzulassung"].get("uebergang") and not policy:
        for f in ("uebergang", "gemeldet", "sprache"):
            del m.config.data["governance"]["modellzulassung"][f]
    m.meldestelle = _Stelle()
    return m, st, c, ctx


# ----------------------------------------------------------------- Sperre auf dem Server

@pytest.mark.parametrize("modell", [NEU, FOUNDRY])
def test_neues_modell_ist_ueberall_gesperrt(modell):
    m, *_ = _neue_welt()
    assert not m.may_use_model("u1", modell) and not m.model_usable(modell)
    ok, warum = m.model_selectable("u1", modell)
    assert not ok and "nicht zugelassen" in warum
    assert modell not in {x["id"] for x in m.live_models()}            # Automatik, Sprachgespräch, Ausweichen bei Last
    assert modell not in {x["key"] for x in m.user_ext_models("u1")}   # Notfallmodell
    assert m.may_use_model("u1", LOKAL) and m.model_usable(LOKAL)


@pytest.mark.parametrize("task", [None, {"id": "t1", "name": "Bericht"}, {"id": "t2", "name": "Kachel", "origin": "dashboard"}])
def test_pruefpunkt_lehnt_in_chat_aufgabe_und_kachel_ab(task):
    m, st, c, _ = _neue_welt(model=NEU, kind=A.KIND_TASK_RUN if task else "chat")
    ctx = _ctx(m, st, c, task)
    with pytest.raises(A.QuotaError, match="nicht zugelassen"):
        _run(ctx.gv_vor_modell([]))
    assert c["model"] == NEU and ctx.run.switch_to is None                # nichts still gewechselt
    assert [(e["kind"], e["outcome"], e["model"], e["target"]) for e in m.audit.events] == [
        (A.AU.EV_RULE, "denied", NEU, {"object": "vor_modell: modellzulassung"})]


def test_wegfall_der_freigabe_mitten_im_lauf_greift_beim_naechsten_schritt():
    m, _st, _c, ctx = _neue_welt(model=LOKAL)
    assert _run(ctx.gv_vor_modell([])) is False
    m.config.data["governance"]["modellzulassung"]["modelle"][LOKAL]["zugelassen"] = False
    with pytest.raises(A.QuotaError, match="nicht zugelassen"):
        _run(ctx.gv_vor_modell([]))


def test_auswahl_von_hand_wird_abgelehnt_und_protokolliert():
    m, st, c, _ = _neue_welt(model=LOKAL)
    with pytest.raises(A.QuotaError, match="nicht zugelassen"):
        _run(m.switch_model("u1", "c1", NEU))
    with pytest.raises(A.QuotaError, match="nicht zugelassen"):
        m._check_chat_external("u1", st, c, NEU)                       # Weg über das Senden einer Nachricht
    assert c["model"] == LOKAL and [e["model"] for e in m.audit.events] == [NEU, NEU]


def test_wechsel_im_lauf_landet_nie_auf_einem_gesperrten_modell():
    async def ablauf():
        m, st, c, ctx = _neue_welt(model=LOKAL)

        async def status(*a):
            pass

        m._status = status
        ctx.run.switch_to = NEU
        await m._apply_switch(ctx.run, c, st, None)
        assert c["model"] == LOKAL and [e["model"] for e in m.audit.events] == [NEU]
    _run(ablauf())


def test_teilaufgabe_mit_gesperrtem_modell_wird_abgelehnt_statt_sparsam_zu_laufen():
    m, _st, _c, ctx = _neue_welt(model=LOKAL)
    with pytest.raises(A.QuotaError, match="nicht zugelassen"):
        m._sub_model(ctx, NEU)
    assert len(m.audit.events) == 1
    model, _auto, note = m._sub_model(ctx, "gibt-es-nicht")           # ein Tippfehler ist keine Sperre: wie bisher
    assert model == LOKAL and "nicht verfügbar" in note and len(m.audit.events) == 1


def test_festgelegtes_notfallmodell_wird_nicht_durch_ein_anderes_ersetzt():
    m, st, c, _ = _neue_welt(model=LOKAL, kind=A.KIND_TASK_RUN, project_id="offen")
    m.config.data["billing"] = {"fallback_model": FOUNDRY}
    m.fallback_model = lambda uid, task=False: "foundry:anderes"
    for _ in range(3):
        assert m._fallback_for("u1", {}, st, c) is None
    assert [e["model"] for e in m.audit.events] == [FOUNDRY]           # ein Eintrag je Lauf
    m.config.data["governance"]["modellzulassung"]["modelle"][FOUNDRY] = _frei("extern")
    assert m._fallback_for("u1", {}, st, c) == "foundry:anderes"


def test_einzelne_modellaufrufe_sind_auch_gesperrt():
    """Bild lesen, Titel, Zusammenfassung, Skill-Prüfung und Schreibstil gehen alle durch ``Manager.complete``."""
    m, *_ = _neue_welt()
    with pytest.raises(A.QuotaError, match="nicht zugelassen"):
        _run(m.complete("u1", NEU, []))
    with pytest.raises(A.QuotaError, match="kein Modell freigegeben"):
        _run(m.complete("u1", "", []))
    assert len(m.audit.events) == 2


def test_wechselangebot_nach_der_ablehnung():
    m, st, c, _ = _neue_welt(model=NEU)
    assert m._lokales_angebot("u1", st, c)["recommended"] == LOKAL
    m, st, c, _ = _neue_welt(policy=False, model=NEU)
    assert m._lokales_angebot("u1", st, c) is None


def test_freigabe_wirkt_sofort_und_extern_braucht_weiter_die_person():
    m, *_ = _neue_welt()
    cfg = m.config.data
    mz = MF.sammeln(MZ.einstellungen(cfg), [
        {"modell": NEU, "klasse": "lokal", "zugelassen": True, "herkunft": "a", "hosting": "b"},
        {"modell": FOUNDRY, "klasse": "extern", "zugelassen": True, "herkunft": "a", "hosting": "b"}], "adm", T)
    cfg["governance"]["modellzulassung"] = mz
    assert m.may_use_model("u1", NEU) and not m.is_external(NEU) and NEU in {x["id"] for x in m.live_models()}
    assert m.may_use_model("u1", FOUNDRY) and not m.may_use_model("u2", FOUNDRY)


# ----------------------------------------------------------------- Meldung

def test_meldung_einmal_je_modell_auch_wenn_ein_anbieter_hakt():
    async def ablauf():
        m, *_ = _neue_welt()
        alle = m.ext_models
        assert await m.modelle_melden() is True
        assert m.meldestelle.gemeldet == [("neues_modell", "main", [NEU]), ("neues_modell", "foundry", [FOUNDRY])]
        for ext in (lambda: [], alle, lambda: [], alle):                # Störung: weg und wieder da
            m.ext_models = ext
            assert await m.modelle_melden() is False
        assert len(m.meldestelle.gemeldet) == 2
        assert not m.may_use_model("u1", FOUNDRY)                       # gesperrt bleibt es trotzdem
    _run(ablauf())


def test_freigegebenes_und_bewusst_gesperrtes_wird_nicht_gemeldet():
    cfg = _cfg(modelle={"a": _frei(), "b": {"klasse": "extern", "zugelassen": False}})
    assert MF.neue(cfg, _kat("a", "b", "c")) == ["c"]
    assert MF.zu_pruefen(cfg, _kat("a", "b", "c")) == ["c"]


def test_nach_der_entscheidung_geht_die_meldung_nicht_mehr_hinaus():
    async def ablauf():
        m, *_ = _neue_welt()
        await m.modelle_entschieden()
        assert m.meldestelle.gut == [("neues_modell", "anthropic")]     # eines läuft noch übergangsweise
        m.config.data["governance"]["modellzulassung"]["uebergang"] = []
        m.meldestelle.gut.clear()
        await m.modelle_entschieden()
        assert m.meldestelle.gut == [("neues_modell", "anthropic"), ("modelle_einstufen", "")]
        m.config.data["governance"]["modellzulassung"]["modelle"][NEU] = {"klasse": "extern", "zugelassen": False}
        await m.modelle_entschieden()
        assert ("neues_modell", "main") in m.meldestelle.gut and ("neues_modell", "foundry") not in m.meldestelle.gut
    _run(ablauf())


# ----------------------------------------------------------------- Update bei schon eingeschalteter Policy

def test_update_sperrt_niemanden_ohne_hinweis():
    cfg = _cfg(modelle={"frei": _frei(), "ext": {"klasse": "extern", "zugelassen": False}}, access={"ext": ["u1"]})
    mz = MF.koppeln(cfg, _kat("frei", "ext", "alt", FOUNDRY))
    assert mz["uebergang"] == ["ext", "alt", FOUNDRY] and mz["gemeldet"] == ["frei", "ext", "alt", FOUNDRY]
    neu = MF.mit_zulassung(cfg, mz)
    assert all(MZ.zugelassen(neu, k) for k in ("frei", "ext", "alt", FOUNDRY))
    # die Klasse gilt weiter wie vorher: ohne Eintrag die Angabe des Anbieters
    assert MZ.klasse(neu, "alt", False) == "lokal" and MZ.klasse(neu, "ext", False) == "extern"
    assert not MZ.zugelassen(neu, "neu") and MZ.klasse(neu, "neu", False) == "unklar"
    assert MF.koppeln(neu, _kat("alt", "neu")) is None                  # nur einmal
    # sobald ein Admin entscheidet, ist der Übergang für dieses Modell vorbei
    e = MF.mit_zulassung(neu, MZ.setzen(mz, "alt", {"klasse": "lokal"}, False, "adm", T))
    assert not MZ.zugelassen(e, "alt") and MZ.zugelassen(e, "ext")
    nur_text = MF.mit_zulassung(neu, MZ.setzen(mz, "alt", {"herkunft": "x"}, False, "adm", T))
    assert MZ.zugelassen(nur_text, "alt")


def test_update_meldet_den_admins_was_einzustufen_ist():
    async def ablauf(policy):
        m, *_ = _neue_welt(policy=policy)
        for f in ("uebergang", "gemeldet", "sprache"):      # Stand vor der Sperre
            m.config.data["governance"]["modellzulassung"].pop(f, None)
        m.config.data["provider"] = {"transcription_model": SPRACHE}
        gespeichert = []

        async def save():
            gespeichert.append(1)

        m.config.async_save = save
        vorher = copy.deepcopy(m.config.data)
        await m.modelle_koppeln()
        await m.modelle_koppeln()
        return m, gespeichert, vorher

    m, gespeichert, _ = _run(ablauf(True))
    assert m.meldestelle.gemeldet == [("modelle_einstufen", "", [NEU, FOUNDRY, UNKLAR, SPRACHE])] and gespeichert == [1]
    assert m.may_use_model("u1", NEU) and _run(m.modelle_melden()) is False
    m, gespeichert, vorher = _run(ablauf(False))
    assert m.meldestelle.gemeldet == [] and gespeichert == [] and m.config.data == vorher


def test_eigener_schalter_kennt_keinen_uebergang():
    cfg = _cfg(aktiv=True, modelle={"frei": _frei()})
    mz = MF.koppeln(cfg, _kat("frei", "alt"))
    assert mz["uebergang"] == []                                       # war vorher schon gesperrt
    assert not MZ.zugelassen(_cfg(aktiv=True, uebergang=["alt"]), "alt")


# ----------------------------------------------------------------- Einschalten

def test_einschalten_ohne_uebergang_und_ohne_alte_meldungen():
    mz = MF.einschalten({"modelle": {"a": _frei()}, "uebergang": ["alt"], "gemeldet": ["x"]}, _kat("a", "alt"))
    cfg = MF.mit_zulassung(_cfg(), mz)
    assert mz["uebergang"] == [] and not MZ.zugelassen(cfg, "alt") and MZ.zugelassen(cfg, "a")
    assert MF.neue(cfg, _kat("a", "alt", "spaeter")) == ["spaeter"]


def test_zahlen_der_rueckfrage():
    cfg = _cfg(policy=False, modelle={"a": _frei(), "x": _frei("extern"), "b": {"klasse": "lokal", "zugelassen": False}},
               access={"a": ["u1"]})
    assert MF.nicht_freigegeben(cfg, _kat("a", "b", "c", "x")) == 2
    lok = [{"id": k} for k in ("a", "b", "c", "x")]
    assert MF.ohne_lokales(cfg, lok, ["u1", "u2"]) == 1
    assert MF.ohne_lokales(cfg, [{"id": "a", "external": True}], ["u1", "u2"]) == 2


def test_sammeln_alles_oder_nichts_und_nennt_das_modell():
    gut = {"modell": "a", "klasse": "lokal", "zugelassen": True, "herkunft": "x", "hosting": "y"}
    with pytest.raises(ValueError, match="^b: .*Hosting-Ort"):
        MF.sammeln({}, [gut, {**gut, "modell": "b", "hosting": ""}], "adm", T)
    with pytest.raises(ValueError, match="^foundry:x: .*nie lokal"):
        MF.sammeln({}, [{**gut, "modell": "foundry:x"}], "adm", T)
    with pytest.raises(ValueError, match="lokal.*extern"):
        MF.sammeln({}, [{**gut, "klasse": "unklar"}], "adm", T)
    neu = MF.sammeln({}, [gut, {"modell": "b", "klasse": "extern", "zugelassen": False}], "adm", T)["modelle"]
    assert neu["a"]["zugelassen"] and neu["b"]["klasse"] == "extern" and not neu["b"]["zugelassen"]


def test_vorschlaege():
    m = types.SimpleNamespace(
        config=types.SimpleNamespace(data=_cfg(modelle={"alt": {"klasse": "lokal", "zugelassen": False}}) | {
            "provider": {"name": "Rechenzentrum"}, "models": {"enabled": ["qwen3.5-397b", "alt", "raetsel-7b", "claude-fwd"]}}),
        group_catalog=lambda: _kat("qwen3.5-397b", "raetsel-7b", "glm-aus", "alt", "claude-fwd", "foundry:claude-x", extern=("claude-fwd",)),
        external_operator=lambda key: "Betreiber", model_info=lambda key: {"id": key})
    v = {z["key"]: z for z in MF.ansicht(m)["modelle"]}
    assert v["qwen3.5-397b"]["vorschlag"] == {"klasse": "lokal", "herkunft": "Alibaba (Qwen)", "hosting": "Rechenzentrum", "zugelassen": True}
    # unbekannte Familie: nichts erfunden und deshalb nicht vorausgewählt
    assert v["raetsel-7b"]["vorschlag"] == {"klasse": "lokal", "herkunft": "", "hosting": "Rechenzentrum", "zugelassen": False}
    assert v["glm-aus"]["ausgeschaltet"] and not v["glm-aus"]["vorschlag"]["zugelassen"]
    assert not v["alt"]["vorschlag"]["zugelassen"]                     # ein Admin hat es bewusst nicht freigegeben
    for k, ort in (("claude-fwd", "via Rechenzentrum"), ("foundry:claude-x", "Betreiber")):
        assert v[k]["vorschlag"] == {"klasse": "extern", "herkunft": "Anthropic", "hosting": ort, "zugelassen": False}


# ----------------------------------------------------------------- Personenlisten

@pytest.mark.parametrize("alt,neu,anbieter_extern,weg", [
    ("extern", None, False, True),      # externe Einstufung entfernt: Die Freigaben nach außen fallen mit
    ("unklar", None, False, True),
    (None, "extern", False, True),      # stehengebliebene Liste wird nicht zur Freigabe
    ("lokal", "extern", False, True),   # „nur diese Personen“ heißt nicht „diese dürfen nach außen“
    ("lokal", None, False, False),      # beschränkt nur; das Modell ist ohnehin gesperrt
    (None, "lokal", False, False),
    ("extern", "extern", False, False),
    ("extern", "lokal", False, False),
    (None, "extern", True, False),      # meldete schon der Anbieter als extern: Liste war eine echte Freigabe
])
def test_personenliste_wird_nie_zur_ungewollten_freigabe(alt, neu, anbieter_extern, weg):
    def cfg(k, policy=True):
        return _cfg(policy, access={"m": ["u1"], "anderes": ["u2"]}, modelle={"m": _frei(k)} if k else {})
    kat = _kat("m", "anderes", extern=("m",) if anbieter_extern else ())
    assert MF.personen_zuruecksetzen(cfg(alt), cfg(neu), kat) == (["m"] if weg else [])
    assert MF.personen_zuruecksetzen(cfg(alt, False), cfg(neu, False), kat) == []   # ohne Policy wie bisher


# ----------------------------------------------------------------- Ohne Gruppen-Policy unverändert

@pytest.mark.parametrize("policy", [None, False])
def test_ohne_policy_bleibt_alles_wie_bisher(policy):
    async def ablauf():
        m, st, c, ctx = _neue_welt(policy=policy, model=NEU)
        vorher = copy.deepcopy(m.config.data)
        assert m.may_use_model("u1", NEU) and m.model_usable(NEU) and not m.is_external(NEU)
        assert m.may_use_model("u1", FOUNDRY) and NEU in {x["id"] for x in m.live_models()}
        assert await ctx.gv_vor_modell([]) is False
        assert m._sub_model(ctx, NEU)[0] == NEU
        assert await m.modelle_melden() is False
        await m.modelle_koppeln()
        assert MF.sperre(m, "u1", NEU, st, c) is None
        m.config.data["billing"] = {"fallback_model": FOUNDRY}
        m.fallback_model = lambda uid, task=False: FOUNDRY
        assert m._fallback_for("u1", {}, st, c) == FOUNDRY
        del m.config.data["billing"]
        assert m.config.data == vorher and m.audit.events == [] and m.meldestelle.gemeldet == []
    _run(ablauf())


def test_stand_der_policy_wirkt_nach_dem_ausschalten_nicht_weiter():
    cfg = _cfg(False, uebergang=["a"], gemeldet=["a", "b"])
    for k in ("a", "b", "c"):
        assert MZ.zugelassen(cfg, k) and MZ.klasse(cfg, k, False) == "lokal"
    an = _cfg(False, aktiv=True, uebergang=["a"], modelle={"b": _frei()})
    assert not MZ.zugelassen(an, "a") and MZ.zugelassen(an, "b")       # eigener Schalter gilt für sich


def test_entfernen_unter_der_policy():
    kat = _kat("a", "b")
    mz = {"modelle": {"a": _frei(), "b": {"klasse": "extern", "zugelassen": False}}, "gemeldet": []}
    with pytest.raises(ValueError, match="letzte freigegebene Chatmodell"):
        MZ.entfernen(mz, "a", kat, True)
    neu = MZ.entfernen(mz, "b", kat, True)
    assert set(neu["modelle"]) == {"a"} and neu["gemeldet"] == ["b"]   # der Admin war gerade dort: keine Meldung
    nichts_frei = {"modelle": {"b": {"klasse": "extern", "zugelassen": False}}}
    assert MZ.entfernen(nichts_frei, "b", kat, True)["modelle"] == {}


def test_anbieter_loeschen_vergisst_seine_modelle():
    cfg = _cfg(gemeldet=[FOUNDRY, "a"], uebergang=[FOUNDRY])
    mz = PV.remove(cfg, "foundry")["governance"]["modellzulassung"]
    assert mz["gemeldet"] == ["a"] and mz["uebergang"] == []


def test_ein_externes_modell_ohne_freigabe_bleibt_auch_mit_personenliste_gesperrt():
    m, *_ = _neue_welt(klassen={EXT: {"klasse": "extern", "zugelassen": False}})
    assert m.config.data["model_access"][EXT] == ["u1"] and not m.may_use_model("u1", EXT)


# ----------------------------------------------------------------- E3.2: ohne freigegebenes Chatmodell geht es nicht

def test_als_chatmodell_zaehlt_nur_was_antworten_kann_und_eingeschaltet_ist():
    m, *_ = _neue_welt()
    m.config.data["models"]["known"] += [_known(SPRACHE) | {"input": ["audio"]}, _known("aus"), _known("weg") | {"gone": True}]
    m.config.data["models"]["enabled"] = [LOKAL, NEU, SPRACHE]
    assert MF.chatmodelle(m) == [LOKAL, NEU, FOUNDRY]
    assert MZ.hat_chatmodell({"modelle": {LOKAL: _frei()}}, MF.chatmodelle(m))
    for modelle in ({}, {SPRACHE: _frei()}, {"aus": _frei()}, {LOKAL: _frei("unklar")}, {LOKAL: {"klasse": "lokal", "zugelassen": False}}):
        assert not MZ.hat_chatmodell({"modelle": modelle}, MF.chatmodelle(m))


def test_das_letzte_freigegebene_chatmodell_laesst_sich_nicht_sperren():
    mz, chat = {"modelle": {"a": _frei(), SPRACHE: _frei()}}, ["a", "b"]

    def setzen(key, werte, policy=True):
        return MZ.setzen(mz, key, werte, False, "adm", T, policy, chat)

    for werte in ({"zugelassen": False}, {"klasse": "unklar", "zugelassen": False}):
        with pytest.raises(ValueError, match="letzte freigegebene Chatmodell"):
            setzen("a", werte)
        assert not setzen("a", werte, policy=False)["modelle"]["a"]["zugelassen"]   # ohne Policy wie bisher
    assert setzen("a", {"klasse": "extern"})["modelle"]["a"]["zugelassen"]
    assert not setzen(SPRACHE, {"zugelassen": False})["modelle"][SPRACHE]["zugelassen"]
    # Tausch in einem Schritt geht, ersatzlos nicht
    zu = {"modell": "a", "klasse": "lokal", "zugelassen": False}
    auf = {"modell": "b", "klasse": "lokal", "zugelassen": True, "herkunft": "x", "hosting": "y"}
    assert MF.sammeln(mz, [zu, auf], "adm", T, chat)["modelle"]["b"]["zugelassen"]
    with pytest.raises(ValueError, match="letzte freigegebene Chatmodell"):
        MF.sammeln(mz, [zu], "adm", T, chat)
    # war schon vorher keins frei, lässt sich trotzdem einstufen
    assert MZ.setzen({}, "a", {"klasse": "extern"}, False, "adm", T, True, chat)["modelle"]["a"]["klasse"] == "extern"


# ----------------------------------------------------------------- E3.3: „unklar“ lässt sich nicht freigeben

def test_unklar_mit_freigabe_wird_unter_der_policy_abgelehnt():
    voll = {"klasse": "unklar", "zugelassen": True, "herkunft": "x", "hosting": "y"}
    with pytest.raises(ValueError, match="„lokal“ oder „extern“"):
        MZ.setzen({}, "a", voll, False, "adm", T, True)
    with pytest.raises(ValueError, match="„lokal“ oder „extern“"):
        MZ.setzen({"modelle": {"a": _frei()}}, "a", {"klasse": "unklar"}, False, "adm", T, True)
    assert MZ.setzen({}, "a", voll | {"zugelassen": False}, False, "adm", T, True)["modelle"]["a"]["klasse"] == "unklar"
    assert MZ.setzen({}, "a", voll, False, "adm", T)["modelle"]["a"]["zugelassen"]   # ohne Policy wie bisher


@pytest.mark.parametrize("aktiv", [False, True])
def test_alte_freigabe_mit_unklar_laeuft_weiter_bis_ein_admin_entscheidet(aktiv):
    # Stand nach der ersten Ausbaustufe: schon gekoppelt, aber noch ohne den zweiten Schritt
    cfg = _cfg(aktiv=aktiv, modelle={"a": _frei("unklar"), "b": _frei()}, gemeldet=["a", "b"], uebergang=[])
    assert not MZ.zugelassen(cfg, "a")
    mz = MF.koppeln(cfg, _kat("a", "b"))
    neu = MF.mit_zulassung(cfg, mz)
    assert mz["uebergang"] == ["a"] and MZ.zugelassen(neu, "a") and MZ.klasse(neu, "a", False) == "unklar"
    assert MF.zu_pruefen(neu, _kat("a", "b")) == ["a"] and MF.koppeln(neu, _kat("a")) is None
    # nur ein Text geändert: noch keine Entscheidung. Eine neue Klasse allein übernimmt die alte Freigabe nicht
    assert MZ.zugelassen(MF.mit_zulassung(neu, MZ.setzen(mz, "a", {"herkunft": "z"}, False, "adm", T, True)), "a")
    e = MZ.setzen(mz, "a", {"klasse": "extern"}, False, "adm", T, True)
    assert not e["modelle"]["a"]["zugelassen"] and not MZ.zugelassen(MF.mit_zulassung(neu, e), "a")
    e = MZ.setzen(mz, "a", {"klasse": "extern", "zugelassen": True}, False, "adm", T, True)
    assert MZ.zugelassen(MF.mit_zulassung(neu, e), "a") and e["uebergang"] == []


def test_unklar_gilt_ohne_policy_weiter_als_freigabe():
    cfg = _cfg(False, aktiv=True, modelle={"a": _frei("unklar")})
    assert MZ.zugelassen(cfg, "a") and MF.koppeln(cfg, _kat("a")) is None
    assert MF.nicht_freigegeben(cfg, _kat("a")) == 1                   # nach dem Einschalten wäre es gesperrt


# ----------------------------------------------------------------- E3.4: Spracherkennung

def _sprachwelt(eintrag=None, policy=True, extern=False, **chat):
    m, st, c, ctx = _neue_welt(policy=policy, model=LOKAL, **chat)
    m.config.data["provider"] = {"transcription_model": SPRACHE, "name": "RZ"}
    if extern:
        m.config.data["models"]["known"].append(_known(SPRACHE, True) | {"input": ["audio"]})
    if eintrag:
        m.config.data["governance"]["modellzulassung"]["modelle"][SPRACHE] = eintrag
    return m, st, c, ctx


def test_spracherkennung_erscheint_in_der_zulassung():
    m, *_ = _sprachwelt()
    z = {x["key"]: x for x in MF.ansicht(m)["modelle"]}
    assert z[SPRACHE]["sprache"] and not z[SPRACHE]["chatmodell"] and not z[SPRACHE]["ausgeschaltet"] and not z[SPRACHE]["zugelassen"]
    assert z[SPRACHE]["vorschlag"] == {"klasse": "lokal", "herkunft": "OpenAI", "hosting": "RZ", "zugelassen": True}
    assert z[LOKAL]["chatmodell"] and not z[LOKAL]["sprache"]
    assert SPRACHE not in {x["key"] for x in m.group_catalog()}        # Gruppen und Modellmenü bleiben, wie sie sind
    # ohne Policy unsichtbar, außer in der Liste vor dem Einschalten
    m, *_ = _sprachwelt(policy=False)
    assert SPRACHE not in {x["key"] for x in MF.ansicht(m)["modelle"]}
    assert SPRACHE in {x["key"] for x in MF.ansicht(m, einschalten=True)["modelle"]}


def test_spracherkennung_gesperrt_bis_zur_freigabe():
    m, st, c, _ = _sprachwelt()
    assert "nicht freigegeben" in MF.sprache_grund(m, "u1", st, c)
    assert [(e["kind"], e["outcome"], e["model"]) for e in m.audit.events] == [(A.AU.EV_RULE, "denied", SPRACHE)]
    assert MF.sprache_stand(m)["gesperrt"] and len(m.audit.events) == 1
    m, st, c, _ = _sprachwelt(_frei())
    assert MF.sprache_grund(m, "u1", st, c) is None and MF.sprache_stand(m) == {"gesperrt": "", "extern": False}
    m.config.data["provider"]["transcription_model"] = ""
    assert "kein Modell eingetragen" in MF.sprache_grund(m, "u1", st, c)


@pytest.mark.parametrize("projekt,gesperrt", [(None, False), ("offen", False), ("intern", True), ("geheim", True), ("alt", True)])
def test_externe_spracherkennung_nur_unter_intern(projekt, gesperrt):
    m, st, c, _ = _sprachwelt(_frei("extern"), project_id=projekt)
    grund = MF.sprache_grund(m, "u1", st, c)
    assert bool(grund) == gesperrt and MF.sprache_stand(m) == {"gesperrt": "", "extern": True}
    # noch nicht gespeicherter Chat: Die Klasse des Projekts zählt
    ort = _run(MF.ort(m, st, "", projekt or "", True))
    assert bool(MF.sprache_grund(m, "u1", st, *ort)) == gesperrt
    if gesperrt:
        assert "läuft extern" in grund and m.audit.events[0]["target"] == {"object": "vor_modell: datenklasse"}
        m.config.data["governance"]["modellzulassung"]["modelle"][SPRACHE] = _frei()
        assert MF.sprache_grund(m, "u1", st, c) is None               # lokal geht es auch hier


def test_gemerkte_quellen_zaehlen_auch_ohne_projekt():
    m, st, c, _ = _sprachwelt(_frei("extern"))
    A.DL.klasse_merken(c, "intern", A.DL.Q_ZUGANG, "Ablage", 1.0)
    assert MF.sprache_grund(m, "u1", st, *_run(MF.ort(m, st, "c1")))
    m, st, c, _ = _sprachwelt(_frei("extern"))
    assert MF.sprache_grund(m, "u1", st, c, A.KG.aus_zugaengen(m.config.data, st.meta, ["z1"]))    # laufender Aufruf, Ordner
    assert not MF.sprache_grund(m, "u1", st, c, A.KG.aus_zugaengen(m.config.data, st.meta, ["z2"]))
    st.meta["projects"]["offen"]["no_external"] = True
    assert MF.sprache_grund(m, "u1", st, {"project_id": "offen"})


def test_neues_gespraech_zaehlt_wie_sein_projekt():
    """Es landet im Projekt „Gespräche“, das ohne Angabe als intern gilt, auch bevor es angelegt ist."""
    m, st, *_ = _sprachwelt(_frei("extern"))

    def grund():
        return MF.sprache_grund(m, "u1", st, *_run(MF.ort(m, st, neu=True, gespraech=True)))
    assert "läuft extern" in grund()
    st.meta["projects"]["g"] = {"id": "g", "name": "Gespräche", "auto": "voice"}
    assert "läuft extern" in grund()
    st.meta["projects"]["g"]["datenklasse"] = "oeffentlich"
    assert grund() is None
    assert MF.sprache_grund(m, "u1", st, *_run(MF.ort(m, st, neu=True))) is None      # Diktat ohne Projekt


@pytest.mark.parametrize("angabe", [{}, {"chat_id": "fremd"}, {"projekt": "fremd", "neu": True}, {"projekt": "offen"}])
def test_unbekannter_ort_zaehlt_als_intern(angabe):
    m, st, _c, _ = _sprachwelt(_frei("extern"))
    assert "nicht zuordnen" in MF.sprache_grund(m, "u1", st, *_run(MF.ort(m, st, **angabe)))
    m.config.data["governance"]["modellzulassung"]["modelle"][SPRACHE] = _frei()
    assert MF.sprache_grund(m, "u1", st, *_run(MF.ort(m, st, **angabe))) is None


@pytest.mark.parametrize("aktiv", [False, True])
@pytest.mark.parametrize("gekoppelt", [False, True])
def test_eingetragene_spracherkennung_laeuft_nach_dem_update_weiter(aktiv, gekoppelt):
    stand = {"gemeldet": ["a"], "uebergang": []} if gekoppelt else {}
    cfg = _cfg(aktiv=aktiv, modelle={"a": _frei()}, **stand)
    mz = MF.koppeln(cfg, _kat("a"), SPRACHE)
    neu = MF.mit_zulassung(cfg, mz)
    assert mz["sprache"] == SPRACHE and MF.im_uebergang(mz) == [SPRACHE]
    assert MZ.zugelassen(neu, SPRACHE) and MZ.klasse(neu, SPRACHE, False) == "lokal" and MZ.klasse(neu, SPRACHE, True) == "extern"
    assert not MZ.zugelassen(neu, "whisper-neu") and MF.neue(neu, _kat("a", SPRACHE, "whisper-neu")) == ["whisper-neu"]
    e = MZ.setzen(mz, SPRACHE, {"klasse": "extern"}, False, "adm", T, True)
    assert e["sprache"] == "" and not MZ.zugelassen(MF.mit_zulassung(neu, e), SPRACHE)


def test_schon_entschiedene_spracherkennung_bekommt_keinen_uebergang():
    zu = {"klasse": "extern", "zugelassen": False}
    assert MF.koppeln(_cfg(modelle={SPRACHE: zu}, gemeldet=[], uebergang=[]), [], SPRACHE)["sprache"] == ""
    assert MF.koppeln(_cfg(modelle={SPRACHE: _frei()}), [], SPRACHE)["sprache"] == ""
    assert MF.einschalten({}, _kat("a"))["sprache"] == ""


def test_anderes_sprachmodell_wird_gemeldet():
    async def ablauf():
        m, *_ = _sprachwelt(_frei())
        m.config.data["models"]["known"] = [_known(LOKAL)]
        m.ext_models = lambda: []
        assert await m.modelle_melden() is False
        m.config.data["provider"]["transcription_model"] = "whisper-neu"
        assert await m.modelle_melden() is True and await m.modelle_melden() is False
        assert m.meldestelle.gemeldet == [("neues_modell", "main", ["whisper-neu"])]
    _run(ablauf())


@pytest.mark.parametrize("policy", [None, False])
def test_spracherkennung_ohne_policy_wie_bisher(policy):
    m, st, _c, _ = _sprachwelt({"klasse": "extern", "zugelassen": False}, policy=policy, extern=True, project_id="geheim")
    assert MF.sprache_grund(m, "u1", st, {}, bekannt=False) is None and MF.sprache_stand(m) is None
    m.config.data["provider"] = {}
    assert MF.sprache_grund(m, "u1", st, {}, bekannt=False) is None and m.audit.events == []


# ----------------------------------------------------------------- E5: Vorlesen mit der eingebauten Stimme (ADR-0031)

@pytest.mark.parametrize("projekt,gesperrt", [(None, False), ("offen", False), ("intern", True), ("geheim", True), ("alt", True)])
def test_vorlesen_nur_unter_intern(projekt, gesperrt):
    m, st, c, _ = _sprachwelt(project_id=projekt)
    grund = MF.vorlesen_grund(m, "u1", st, c)
    assert bool(grund) == gesperrt
    assert bool(MF.vorlesen_grund(m, "u1", st, *_run(MF.ort(m, st, "", projekt or "", True)))) == gesperrt
    if gesperrt:
        e = m.audit.events[0]
        assert (e["kind"], e["outcome"], e["model"], e["model_class"]) == (A.AU.EV_RULE, "denied", MF.VORLESEN, A.AU.MC_EXTERNAL)
    else:
        assert m.audit.events == []


def test_vorlesen_gemerkte_quellen_projektschalter_und_unbekannter_ort():
    m, st, c, _ = _sprachwelt()
    assert MF.vorlesen_grund(m, "u1", st, c) is None
    A.DL.klasse_merken(c, "intern", A.DL.Q_ZUGANG, "Ablage", 1.0)      # mitten im Gespräch
    assert MF.vorlesen_grund(m, "u1", st, c)
    st.meta["projects"]["offen"]["no_external"] = True
    assert MF.vorlesen_grund(m, "u1", st, {"project_id": "offen"})
    for angabe in ({}, {"chat_id": "fremd"}, {"projekt": "fremd", "neu": True}, {"neu": True, "gespraech": True}):
        assert MF.vorlesen_grund(m, "u1", st, *_run(MF.ort(m, st, **angabe)))


@pytest.mark.parametrize("policy", [None, False])
def test_vorlesen_ohne_policy_wie_bisher(policy):
    m, st, c, _ = _sprachwelt(policy=policy, project_id="geheim")
    assert MF.vorlesen_grund(m, "u1", st, c) is None
    assert MF.vorlesen_grund(m, "u1", st, {}, bekannt=False) is None and m.audit.events == []

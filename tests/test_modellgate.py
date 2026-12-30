"""Modellwahl nach Datenklasse (modellgate.py, KI-Strategie P0.4) – ohne Home Assistant.

``agent.py`` läuft mit dem echten ``Manager`` (ohne ``__init__``), damit die Wege neben dem Prüfpunkt mitgeprüft werden:
Wechsel von Hand, Notfallmodell, Teilaufgaben, Zusammenfassung und das Wechselangebot.
"""
from __future__ import annotations

import ast
import asyncio
import copy
import json
import types

import pytest

from _lm import BASE
from test_governance import _load_agent

A = _load_agent()
KG, DL, GV = A.KG, A.DL, A.GV
EXT, LOKAL, UNKLAR = "claude-weitergeleitet", "lokal-gross", "lokal-unklar"

PROJEKTE = {"offen": {"id": "offen", "name": "Webseite", "datenklasse": "oeffentlich"},
            "intern": {"id": "intern", "name": "Planung", "datenklasse": "intern"},
            "geheim": {"id": "geheim", "name": "Personal", "datenklasse": "vertraulich"},
            "alt": {"id": "alt", "name": "Altbestand"}}
CREDS = {"z1": {"id": "z1", "name": "Ablage", "external": True, "datenklasse": "intern", "personenbezogen": True},
         "z2": {"id": "z2", "name": "Wetter", "external": True, "datenklasse": "oeffentlich"},
         "z3": {"id": "z3", "name": "Ohne Klasse", "external": True}}


@pytest.fixture(autouse=True)
def _pruefungen():
    """Nur die Prüfungen dieses Pakets, unabhängig von dem, was andere Tests an- oder abgemeldet haben."""
    GV.zuruecksetzen()
    GV._laden()
    yield
    GV.zuruecksetzen()


def _run(coro):
    return asyncio.run(coro)


def _known(mid, external=False):
    return {"id": mid, "name": mid.upper(), "status": "ready", "input": ["text"], "output": ["text"], "external": external}


class _Audit:
    def __init__(self):
        self.events = []

    def record(self, kind, agent, run_id, **f):
        self.events.append({"kind": kind, "agent": agent, "run": run_id, **f})


class _Store:
    """Gerade genug ``UserStore``: Chats im Speicher, Index wie ``chat_summary``."""

    user_id = "u1"

    def __init__(self, *chats):
        self.chats = {c["id"]: c for c in chats}
        self.saved = []
        self.meta = {"projects": copy.deepcopy(PROJEKTE), "credentials": copy.deepcopy(CREDS), "skills": {}, "tasks": {},
                     "settings": {"external_consent": True}, "chats": {}}
        for c in chats:
            self.meta["chats"][c["id"]] = self.chat_summary(c)

    def chat_summary(self, c):
        return {"id": c["id"], "parent_id": c.get("parent_id"), "root_id": c.get("root_id")} | DL.klasse_summary(c)

    def cached_chat(self, cid):
        return self.chats.get(cid or "")

    async def async_get_chat(self, cid):
        return self.chats.get(cid)

    async def async_save_chat(self, c, **_):
        self.saved.append(c["id"])
        self.meta["chats"][c["id"]] = self.chat_summary(c)


def _manager(store, policy=True, lock=True, klassen=None):
    m = object.__new__(A.Manager)
    frei = {UNKLAR: "unklar", LOKAL: "lokal", EXT: "extern"}   # freigegeben: Hier geht es um die Datenklasse, nicht um E3
    gov = {"modellzulassung": {"modelle": {**{k: {"klasse": v, "zugelassen": True} for k, v in frei.items()}, **(klassen or {})},
                               # „unklar“ lässt sich unter der Policy nicht mehr freigeben, läuft aus der Zeit davor aber weiter
                               "uebergang": [UNKLAR], "gemeldet": [], "sprache": ""}}
    if policy is not None:
        gov["gruppenpolicy"] = {"aktiv": policy}
    m.config = types.SimpleNamespace(data={
        "governance": gov, "credentials_policy": {"lock_chats": lock}, "model_access": {EXT: ["u1"], UNKLAR: ["u1"]},
        "models": {"known": [_known(EXT, True), _known(LOKAL), _known(UNKLAR)], "defaults": {"chat": LOKAL, "sub": LOKAL}}})
    m.audit, m.runs, m.users, m.observed, m.events = _Audit(), {}, {"u1": store}, {}, []
    m.emit = lambda uid, ev: m.events.append(ev)
    m.simple = lambda uid: False

    async def user_store(uid):
        return store

    m.user_store = user_store
    return m


def _chat(cid="c1", model=EXT, **kw):
    return {"id": cid, "kind": "chat", "title": "T", "model": model, "messages": [], DL.KEY: DL.fresh(), **kw}


def _ctx(m, store, chat, task=None):
    ctx = object.__new__(A.ToolContext)
    ctx.manager, ctx.store, ctx.chat, ctx.task = m, store, chat, task
    ctx.agent = A.AU.agent_info("u1", chat, task)
    ctx.user_id, ctx.chat_id, ctx.project_id = "u1", chat["id"], chat.get("project_id")
    ctx.run = A.Run(id="r1", user_id="u1", chat_id=chat["id"], kind=chat["kind"])
    ctx._secrets, ctx._decision, ctx._gv_umleitungen = [], "auto", 0
    ctx.api_messages = lambda: pytest.fail("die Prüfung liest keine Nachrichten")
    m.runs["r1"] = ctx.run
    return ctx


def _welt(policy=True, lock=True, task=None, klassen=None, **chat):
    c = _chat(**chat)
    st = _Store(c)
    m = _manager(st, policy, lock, klassen)
    return m, st, c, _ctx(m, st, c, task)


async def _werkzeug(ctx, args, name="dav_read"):
    """Ein erfolgreicher Werkzeugaufruf, wie ihn ``_execute`` durch die beiden Prüfpunkte schickt."""
    tool = types.SimpleNamespace(name=name, group="dav", icon="")
    msg = {"label": "Lesen", "args": args}
    assert await ctx._gv_vor_werkzeug(msg, tool, args) is None
    return await ctx._gv_nach_werkzeug(msg, tool, "Inhalt")


# ----------------------------------------------------------------- datalock: dauerhafte Klasse am Chat

def test_klasse_steigt_nur():
    c: dict = {}
    assert DL.klasse_von(c) is None and DL.klasse_summary(c) == {}
    assert DL.klasse_merken(c, "vertraulich", DL.Q_PROJEKT, "A", 1.0, True)
    assert DL.klasse_merken(c, "oeffentlich", DL.Q_ZUGANG, "B", 2.0)
    assert DL.klasse_von(c) == "vertraulich" and DL.klasse_personenbezogen(c)
    assert c[DL.KLASSE_KEY]["seit"] == 1.0 and len(DL.klasse_quellen(c)) == 2
    assert not DL.klasse_merken(c, "oeffentlich", DL.Q_ZUGANG, "B", 3.0)


def test_klasse_steigt_auch_bei_voller_quellenliste():
    c: dict = {}
    for i in range(DL.MAX_REASONS + 3):
        DL.klasse_merken(c, "oeffentlich", DL.Q_ZUGANG, f"Z{i}", 1.0)
    assert DL.klasse_merken(c, "intern", DL.Q_ZUGANG, "neu", 2.0)
    assert DL.klasse_von(c) == "intern" and len(DL.klasse_quellen(c)) == DL.MAX_REASONS
    oben: dict = {}
    assert DL.klasse_uebernehmen(oben, c, 3.0) and DL.klasse_von(oben) == "intern"


def test_unlesbare_marke_gilt_als_hoechste_klasse():
    assert DL.klasse_von({DL.KLASSE_KEY: {"klasse": "streng"}}) == "vertraulich"
    assert DL.klasse_von({DL.KLASSE_KEY: "kaputt"}) == "vertraulich"


def test_klasse_und_markierung_stoeren_sich_nicht():
    c: dict = {DL.KEY: DL.fresh()}
    DL.klasse_merken(c, "intern", DL.Q_PROJEKT, "A", 1.0)
    assert not DL.locked(c) and DL.summary(c) is None
    DL.mark(c, DL.KIND_CRED, "Nextcloud", 2.0)
    assert DL.klasse_von(c) == "intern" and [r["kind"] for r in DL.reasons(c)] == ["cred"]


# ----------------------------------------------------------------- Gate

@pytest.mark.parametrize("projekt,klasse", [("intern", "intern"), ("geheim", "vertraulich+"), ("alt", "intern")])
@pytest.mark.parametrize("modell", [EXT, UNKLAR])
def test_externes_und_unklares_modell_ab_intern_abgelehnt(projekt, klasse, modell):
    m, _st, c, ctx = _welt(model=modell, project_id=projekt)
    with pytest.raises(A.QuotaError) as e:
        _run(ctx.gv_vor_modell([]))
    assert str(e.value).startswith(f"Datenklasse {klasse} erfordert ein lokales Modell (Projekt „")
    assert c["model"] == modell and ctx.run.switch_to is None  # nichts still gewechselt


def test_lokales_modell_und_oeffentliches_projekt_laufen():
    _m, _st, c, ctx = _welt(model=LOKAL, project_id="geheim")
    assert _run(ctx.gv_vor_modell([])) is False
    assert DL.klasse_von(c) == "vertraulich"  # auch mit lokalem Modell gemerkt
    m, _st, c, ctx = _welt(project_id="offen")
    assert _run(ctx.gv_vor_modell([])) is False
    assert DL.klasse_von(c) == "oeffentlich" and not m.audit.events


def test_chat_ohne_projekt_und_ohne_daten_ist_frei():
    _m, _st, c, ctx = _welt()
    assert _run(ctx.gv_vor_modell([])) is False
    assert DL.klasse_von(c) is None


def test_klasse_bleibt_beim_verlassen_des_projekts():
    _m, _st, c, ctx = _welt(model=LOKAL, project_id="intern")
    _run(ctx.gv_vor_modell([]))
    c["project_id"], c["model"] = None, EXT
    with pytest.raises(A.QuotaError, match="Datenklasse intern"):
        _run(ctx.gv_vor_modell([]))


@pytest.mark.parametrize("args", [{"zugang": "Ablage"}, {"zugang": "z1"}, {"kopf": "{{cred:Ablage:password}}"},
                                  {"zugang": "Ohne Klasse"}])
def test_werkzeug_mit_internem_zugang_sperrt_den_naechsten_aufruf(args):
    async def ablauf():
        _m, _st, c, ctx = _welt()
        assert await ctx.gv_vor_modell([]) is False
        assert await _werkzeug(ctx, args) == ("Inhalt", "ok")
        assert DL.klasse_von(c) == "intern"
        with pytest.raises(A.QuotaError, match="Datenklasse intern"):
            await ctx.gv_vor_modell([])
    _run(ablauf())


def test_oeffentlicher_zugang_sperrt_nicht():
    async def ablauf():
        _m, _st, c, ctx = _welt()
        await _werkzeug(ctx, {"zugang": "Wetter"})
        assert DL.klasse_von(c) == "oeffentlich"
        assert await ctx.gv_vor_modell([]) is False
    _run(ablauf())


def test_parallele_werkzeuge_verwechseln_ihre_argumente_nicht():
    async def ablauf():
        m, st, a, ca = _welt()
        b = _chat("c2")
        st.chats["c2"] = b
        cb = _ctx(m, st, b)
        await asyncio.gather(_werkzeug(ca, {"zugang": "Ablage"}), _werkzeug(cb, {"zugang": "Wetter"}))
        assert (DL.klasse_von(a), DL.klasse_von(b)) == ("intern", "oeffentlich")
    _run(ablauf())


def test_ordner_einer_code_session_zaehlt_vor_dem_ersten_schritt():
    env = {"art": "nextcloud", "zugang": "z1", "pfad": "/x"}
    _m, _st, _c, ctx = _welt(kind="code", env=env)
    with pytest.raises(A.QuotaError, match="Zugang „Ablage“"):
        _run(ctx.gv_vor_modell([]))


@pytest.mark.parametrize("origin", [None, "dashboard"])
def test_geplante_aufgabe_und_kachel_werden_abgelehnt(origin):
    task = {"id": "t1", "name": "Bericht", "origin": origin}
    for projekt in ("intern", None):  # ohne Projekt gilt OHNE_KLASSE
        m, st, c, _ = _welt(kind=A.KIND_TASK_RUN, project_id=projekt)
        ctx = _ctx(m, st, c, task)
        with pytest.raises(A.QuotaError, match="Datenklasse intern"):
            _run(ctx.gv_vor_modell([]))
        assert c["model"] == EXT


# ----------------------------------------------------------------- Teilaufgaben

def _familie():
    a, b = _chat("a"), _chat("b", parent_id="a")
    c = _chat("c", parent_id="b", root_id="a")
    st = _Store(a, b, c)
    return _manager(st), st, a, b, c


def test_teilaufgabe_gibt_die_klasse_nach_oben():
    async def ablauf():
        m, st, a, b, c = _familie()
        await _werkzeug(_ctx(m, st, c), {"zugang": "Ablage"})
        assert [DL.klasse_von(x) for x in (a, b, c)] == ["intern"] * 3
        assert set(st.saved) == {"a", "b"} and DL.klasse_personenbezogen(a)
        with pytest.raises(A.QuotaError, match="Datenklasse intern"):
            await _ctx(m, st, a).gv_vor_modell([])
    _run(ablauf())


def test_hauptchat_sperrt_seine_teilaufgaben_auch_nur_aus_dem_index():
    m, st, a, _b, c = _familie()
    DL.klasse_merken(a, "intern", DL.Q_PROJEKT, "Planung", 1.0)
    with pytest.raises(A.QuotaError, match="Datenklasse intern"):
        _run(_ctx(m, st, c).gv_vor_modell([]))
    st.meta["chats"]["a"] = st.chat_summary(a)
    del st.chats["a"]  # nicht mehr im Zwischenspeicher
    assert KG.gruende(m.config.data, st, c)


def test_teilaufgabe_mit_externem_modell_wird_abgelehnt_statt_sparsam_zu_laufen(monkeypatch):
    m, st, c, ctx = _welt(model=LOKAL, project_id="intern")
    monkeypatch.setattr(A.SC, "pick_model", lambda *a, **k: (EXT, False, ""))
    with pytest.raises(A.QuotaError, match="Datenklasse intern"):
        m._sub_model(ctx, EXT)
    assert len(m.audit.events) == 1


# ----------------------------------------------------------------- Wege neben dem Prüfpunkt

def test_wechsel_von_hand_wird_abgelehnt_und_protokolliert():
    m, _st, c, _ctx_ = _welt(model=LOKAL, project_id="intern")
    with pytest.raises(A.QuotaError, match="Datenklasse intern erfordert ein lokales Modell"):
        _run(m.switch_model("u1", "c1", EXT))
    assert c["model"] == LOKAL and len(m.audit.events) == 1


def test_kein_notfallmodell_und_ein_eintrag_je_lauf():
    m, st, c, ctx = _welt(model=LOKAL, project_id="intern", kind=A.KIND_TASK_RUN)
    m.fallback_model = lambda uid, task=False: "foundry:claude"
    for _ in range(3):
        assert m._fallback_for("u1", st.meta["projects"]["intern"], st, c) is None
    assert len(m.audit.events) == 1 and m.audit.events[0]["model"] == "foundry:claude"
    m, st, c, ctx = _welt(policy=False, model=LOKAL, project_id="intern", kind=A.KIND_TASK_RUN)
    m.fallback_model = lambda uid, task=False: "foundry:claude"
    assert m._fallback_for("u1", st.meta["projects"]["intern"], st, c) == "foundry:claude"


def test_klasse_gilt_auch_bei_abgeschalteter_sperre_fuer_interne_daten():
    m, st, c, _ = _welt(lock=False, project_id="intern")
    assert [r["kind"] for r in m.chat_lock(st, c)] == [DL.KIND_KLASSE]
    m, st, c, _ = _welt(lock=False)
    DL.mark(c, DL.KIND_CRED, "Nextcloud", 1.0)
    assert m.chat_lock(st, c) == []


def test_wechselangebot_nennt_ein_lokales_modell():
    m, st, c, _ = _welt(project_id="intern")
    offer = m._lokales_angebot("u1", st, c)
    assert offer == {"lokal": True, "klasse": "intern", "recommended": LOKAL,
                     "models": [{"id": LOKAL, "name": LOKAL.upper()}]}
    assert c["model"] == EXT  # nur ein Angebot
    m.config.data["models"]["known"] = [_known(EXT, True), _known(UNKLAR)]
    assert m._lokales_angebot("u1", st, c) is None  # kein lokales Modell: es bleibt bei der Ablehnung


def test_automatische_wahl_nimmt_kein_als_extern_eingestuftes_modell():
    m, *_ = _welt()
    assert {x["id"] for x in m.live_models() if x["external"]} == {EXT, UNKLAR}
    m, *_ = _welt(policy=False)
    assert {x["id"] for x in m.live_models() if x["external"]} == {EXT}  # wie bisher: nur die Angabe des Anbieters


def test_bild_lesen_mitten_im_werkzeug_geht_nicht_nach_aussen():
    async def ablauf(policy, args):
        m, _st, c, ctx = _welt(policy=policy)
        c["model"] = "foundry:claude"
        gesendet = []

        async def complete(uid, model, messages, **kw):
            gesendet.append(model)
            return "ok"

        async def status(*a):
            pass

        m.complete, m._status = complete, status
        KG._vor_werkzeug(None, "dav_read", args)
        try:
            await ctx.complete(LOKAL, [])
        except A.QuotaError as e:
            assert "Datenklasse intern" in str(e)
        return gesendet

    assert _run(ablauf(True, {"zugang": "Ablage"})) == []
    assert _run(ablauf(True, {"zugang": "Wetter"})) == ["foundry:claude"]
    assert _run(ablauf(False, {"zugang": "Ablage"})) == ["foundry:claude"]


def test_lauf_lehnt_ab_bevor_er_still_auf_den_hauptanbieter_wechselt():
    # Manager._run: die Klassensperre steht vor dem Block, der ein nicht nutzbares externes Modell ersetzt
    src = (BASE / "agent.py").read_text(encoding="utf-8")
    run = next(n for n in ast.walk(ast.parse(src)) if isinstance(n, ast.AsyncFunctionDef) and n.name == "_run")
    text = ast.get_source_segment(src, run)
    assert 0 < text.index("self.klassen_sperre(") < text.index("self.is_external(chat.get(\"model\")")


# ----------------------------------------------------------------- Protokoll

def test_jeder_versuch_im_protokoll_ohne_inhalte():
    m, _st, _c, ctx = _welt(project_id="geheim")
    for _ in range(2):
        with pytest.raises(A.QuotaError):
            _run(ctx.gv_vor_modell([]))
    assert len(m.audit.events) == 2
    ev = m.audit.events[0]
    assert (ev["kind"], ev["outcome"], ev["decision"]) == (A.AU.EV_RULE, "denied", "rule")
    assert ev["target"] == {"object": "vor_modell: datenklasse"} and ev["model"] == EXT
    assert "Personal" not in json.dumps({k: v for k, v in ev.items() if k != "agent"}, ensure_ascii=False)


# ----------------------------------------------------------------- Geltungsbereich: ohne Gruppen-Policy unverändert

@pytest.mark.parametrize("policy", [None, False])
def test_ohne_policy_aendert_sich_nichts(policy):
    async def ablauf():
        m, st, c, ctx = _welt(policy=policy, project_id="geheim")
        vorher = copy.deepcopy(c)
        assert await ctx.gv_vor_modell([]) is False
        assert await _werkzeug(ctx, {"zugang": "Ablage"}) == ("Inhalt", "ok")
        assert await ctx.gv_vor_modell([]) is False
        assert c == vorher and st.saved == [] and m.events == [] and m.audit.events == []
        assert m.chat_lock(st, c) == [] and m._lokales_angebot("u1", st, c) is None
        assert (await m.switch_model("u1", "c1", EXT)) == {"switched": "running"}
        assert "klassenmarke" not in st.chat_summary(c)
    _run(ablauf())


def test_ohne_policy_bleibt_eine_gemerkte_klasse_erhalten_aber_wirkungslos():
    m, st, c, ctx = _welt(policy=False)
    DL.klasse_merken(c, "vertraulich", DL.Q_PROJEKT, "Personal", 1.0)
    assert _run(ctx.gv_vor_modell([])) is False and m.chat_lock(st, c) == []
    assert DL.klasse_von(c) == "vertraulich"
    m.config.data["governance"]["gruppenpolicy"]["aktiv"] = True
    assert m.chat_lock(st, c)


def test_fehlende_konfiguration_sperrt():
    m, _st, _c, ctx = _welt()
    m.config = types.SimpleNamespace(data=None)
    e = _run(GV.vor_modell(types.SimpleNamespace(kontext=ctx), EXT, []))
    assert e.gesperrt


# ----------------------------------------------------------------- Anzeige im Panel (P0.5)
def _ansicht(policy):
    store = _Store(_chat())
    m = _manager(store, policy=policy)
    m.provider_state = lambda uid: {"order": [], "usable": {}, "why": {}, "state": {}, "emergency": False}
    m.user_ext_models = m.user_main_ext_models = lambda uid: []
    m.ext_limit = m.ext_month = lambda uid: 0.0
    m.has_consent = lambda uid: True
    m.effort_levels = lambda mid: []
    return m.external_view("u1"), {x["id"]: x.get("modellklasse") for x in m.models_for_user("u1")}


def test_panel_erfaehrt_grenze_und_ort_der_modelle():
    ext, modelle = _ansicht(True)
    assert ext["nur_lokal_ab"] == "intern"
    assert modelle == {EXT: "extern", LOKAL: "lokal", UNKLAR: "unklar"}


@pytest.mark.parametrize("policy", [False, None])
def test_ohne_policy_bekommt_das_panel_nichts_neues(policy):
    ext, modelle = _ansicht(policy)
    assert "nur_lokal_ab" not in ext
    assert set(modelle.values()) == {None}

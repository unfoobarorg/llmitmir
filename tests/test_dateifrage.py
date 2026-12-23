"""Nachfrage, bevor eine hochgeladene Datei an ein externes Modell geht (dateifrage.py) – ohne Home Assistant.

Wie in ``test_modellgate.py`` läuft der echte ``Manager`` mit Attrappen; die Karte beantwortet der Test über
``answer_permission``, also auf demselben Weg wie das Panel.
"""
from __future__ import annotations

import ast
import asyncio
import types

import pytest

import test_modellgate as TM
from _lm import BASE
from test_modellgate import A, DL, EXT, KG, LOKAL, UNKLAR

FR = A.FR
BILLED = "foundry:claude"


@pytest.fixture(autouse=True)
def _pruefungen():
    A.GV.zuruecksetzen()
    A.GV._laden()
    yield
    A.GV.zuruecksetzen()


def _msg(*att):
    return {"id": "m1", "role": "user", "content": "Bitte lesen", "attachments": list(att)}


def _bereit(m, antworten=(), store=None):
    """``ask_permission`` nutzbar machen. ``antworten`` der Reihe nach; ein Callable läuft vor der Antwort."""
    m.permissions, m.datei_locks, m.karten, m.status = {}, {}, [], []
    m.hass = types.SimpleNamespace(loop=asyncio.get_running_loop())
    rest = list(antworten)

    async def status(run, s, detail=None):
        run.status, run.detail = s, detail or {}
        m.status.append(s)

    async def push(run, info):
        pass

    async def kontext(run, info):
        return info, None, None

    def emit(uid, ev):
        m.events.append(ev)
        if ev["type"] == "permission":
            m.karten.append(ev["permission"])
            if rest:
                a = rest.pop(0)
                a = a(ev["permission"]) if callable(a) else a
                if a:
                    asyncio.get_running_loop().call_soon(m.answer_permission, uid, ev["permission"]["id"], a)

    m._status, m._permission_push, m._sub_permission_context, m.emit = status, push, kontext, emit

    async def fertig(run, main, sub):
        pass

    m._sub_permission_done = fertig
    for st in m.users.values():
        st.meta["settings"]["permission_timeout_min"] = 0


def _welt(*att, antworten=(), **kw):
    m, st, c, ctx = TM._welt(**kw)
    c["messages"] = [_msg(*att)] if att else []
    _bereit(m, antworten)
    return m, st, c, ctx


def _frei(ctx):
    """Letzte Schranke vor der Anfrage: wirft, wenn nichts hinaus darf."""
    p = type(ctx).external
    assert isinstance(p, property)
    ctx._guard_external()


async def _tor(ctx):
    await ctx.datei_frage()
    await ctx.gv_vor_modell([])
    _frei(ctx)


def _antworten(m):
    return [e["target"]["object"] for e in m.audit.events if e.get("tool") == FR.WERKZEUG]


# ----------------------------------------------------------------- Regeln

@pytest.mark.parametrize("modell", [EXT, UNKLAR])
def test_nein_gibt_frei_und_fragt_nicht_noch_einmal(modell):
    async def ablauf():
        m, st, c, ctx = _welt("plan.pdf", model=modell, antworten=[FR.NEIN])
        with pytest.raises(A.QuotaError):
            _frei(ctx)  # ohne Frage geht nichts hinaus
        await _tor(ctx)
        await _tor(ctx)
        assert len(m.karten) == 1 and m.karten[0]["dateien"] == ["plan.pdf"] and m.karten[0]["label"] == FR.FRAGE
        assert DL.klasse_von(c) is None and "c1" in st.saved
        assert _antworten(m) == ["Interne Daten in der Datei: nein"]
        assert m.audit.events[0]["outcome"] == "ok" and "plan" not in str(m.audit.events)
    asyncio.run(ablauf())


@pytest.mark.parametrize("antwort", [FR.JA, FR.UNSICHER])
def test_ja_und_unsicher_sperren_dauerhaft_mit_angebot(antwort):
    async def ablauf():
        m, st, c, ctx = _welt("plan.pdf", antworten=[antwort])
        with pytest.raises(A.QuotaError, match=r"Datenklasse intern erfordert ein lokales Modell \(hochgeladene Datei\)"):
            await ctx.datei_frage()
        assert DL.klasse_von(c) == "intern" and c["model"] == EXT  # kein stiller Wechsel
        assert m._lokales_angebot("u1", st, c)["recommended"] == LOKAL
        assert m.audit.events[0]["outcome"] == "denied" and "plan" not in str(m.audit.events)
        with pytest.raises(A.QuotaError):
            await _tor(ctx)
        assert len(m.karten) == 1  # gesperrt, keine neue Frage
        with pytest.raises(A.QuotaError):
            await m.switch_model("u1", "c1", EXT)
    asyncio.run(ablauf())


def test_lokales_modell_projekt_und_chat_ohne_datei_fragen_nicht():
    async def ablauf():
        for kw, att in (({"model": LOKAL}, ["a.pdf"]), ({"project_id": "offen"}, ["a.pdf"]), ({}, [])):
            m, _st, _c, ctx = _welt(*att, **kw)
            await _tor(ctx)
            assert m.karten == [] and m.audit.events == []
        m, _st, _c, ctx = _welt("a.pdf", project_id="intern")
        with pytest.raises(A.QuotaError, match="Projekt „Planung“"):
            await _tor(ctx)
        assert m.karten == []  # die Klasse des Projekts sperrt, gefragt wird nicht
    asyncio.run(ablauf())


@pytest.mark.parametrize("policy", [False, None])
def test_ohne_policy_aendert_sich_nichts(policy):
    async def ablauf():
        m, st, c, ctx = _welt("a.pdf", policy=policy)
        await _tor(ctx)
        await m.datei_hochgeladen(st, "c1", "b.pdf")
        assert m.karten == [] and st.saved == [] and FR.KEY not in c and m.audit.events == []
    asyncio.run(ablauf())


def test_datei_kam_mit_lokalem_modell_und_die_person_wechselt():
    async def ablauf():
        m, st, c, ctx = _welt("a.pdf", model=LOKAL, antworten=[FR.JA])
        await _tor(ctx)
        c["model"] = EXT
        with pytest.raises(A.QuotaError, match="Datenklasse intern"):
            await _tor(ctx)
        assert len(m.karten) == 1
    asyncio.run(ablauf())


def test_mehrere_dateien_eine_frage_und_neue_datei_neue_frage():
    async def ablauf():
        m, st, c, ctx = _welt("a.pdf", "b.png", antworten=[FR.NEIN, FR.NEIN, FR.NEIN])
        await _tor(ctx)
        assert m.karten[0]["dateien"] == ["a.pdf", "b.png"] and m.karten[0]["label"] == FR.FRAGE_MEHRERE
        await m.datei_hochgeladen(st, "c1", "c.pdf")  # noch an keiner Nachricht: liegt aber schon im Arbeitsbereich
        await _tor(ctx)
        assert m.karten[1]["dateien"] == ["c.pdf"]
        await m.datei_hochgeladen(st, "c1", "a.pdf")  # gelöscht und unter gleichem Namen neu hochgeladen
        await _tor(ctx)
        assert m.karten[2]["dateien"] == ["a.pdf"] and len(m.karten) == 3
    asyncio.run(ablauf())


def test_neue_datei_waehrend_die_frage_offen_ist():
    async def ablauf():
        m, st, c, ctx = _welt("a.pdf")

        def dazu(_info):
            c["queued"] = [_msg("b.pdf")]
            return FR.NEIN

        _bereit(m, [dazu, FR.NEIN])
        await _tor(ctx)
        assert [k["dateien"] for k in m.karten] == [["a.pdf"], ["b.pdf"]]
    asyncio.run(ablauf())


# ----------------------------------------------------------------- Keine Antwort

@pytest.mark.parametrize("antwort", ["once", "always", "deny", "skip", "lots", "stop", "category"])
def test_alles_andere_ist_keine_antwort(antwort):
    async def ablauf():
        m, st, c, ctx = _welt("a.pdf", antworten=[antwort])
        with pytest.raises(A.QuotaError, match="Ohne Antwort"):
            await ctx.datei_frage()
        with pytest.raises(A.QuotaError):
            _frei(ctx)
        assert DL.klasse_von(c) is None and await m.datei_offen(st, c) == ["a.pdf"]
        assert _antworten(m) == ["Interne Daten in der Datei: keine Antwort"]
        assert m._lokales_angebot("u1", st, c)["models"][0]["id"] == LOKAL
    asyncio.run(ablauf())


def test_weiterschreiben_statt_antworten_stellt_die_frage_erneut():
    async def ablauf():
        m, _st, _c, ctx = _welt("a.pdf")

        def uebergangen(info):
            asyncio.get_running_loop().call_soon(m.skip_open_permissions, "u1", "c1")

        _bereit(m, [uebergangen, FR.NEIN])
        await _tor(ctx)
        assert len(m.karten) == 2
    asyncio.run(ablauf())


def test_stopp_waehrend_der_frage_beendet_den_lauf():
    async def ablauf():
        m, st, c, ctx = _welt("a.pdf")

        def stopp(_info):
            ctx.run.cancel.set()
            return "deny"

        _bereit(m, [stopp])
        with pytest.raises(asyncio.CancelledError):
            await ctx.datei_frage()
        assert DL.klasse_von(c) is None and await m.datei_offen(st, c)
    asyncio.run(ablauf())


def test_antworten_gelten_nur_fuer_diese_karte():
    async def ablauf():
        m, _st, _c, ctx = _welt(antworten=[FR.NEIN])
        assert await m.ask_permission(ctx.run, {"tool": "shell", "label": "x"}) == "deny"
    asyncio.run(ablauf())
    ws = (BASE / "ws.py").read_text(encoding="utf-8")
    assert "*FR.ANTWORTEN" in ws


def test_unbeaufsichtigter_lauf_fragt_nicht_und_sendet_nicht():
    async def ablauf():
        m, _st, _c, ctx = _welt("a.pdf", task={"id": "t1", "name": "Bericht"})
        with pytest.raises(A.QuotaError, match="Ohne Antwort"):
            await ctx.datei_frage()
        assert m.karten == []
    asyncio.run(ablauf())


# ----------------------------------------------------------------- Teilaufgaben

def _familie(antworten=()):
    a = TM._chat("a", LOKAL, messages=[_msg("a.pdf")])
    b = TM._chat("b", EXT, parent_id="a", root_id="a")
    c = TM._chat("c", EXT, parent_id="a", root_id="a")
    st = TM._Store(a, b, c)
    m = TM._manager(st)
    _bereit(m, antworten)
    cb, cc = TM._ctx(m, st, b), TM._ctx(m, st, c)
    cc.run = A.Run(id="r2", user_id="u1", chat_id="c", kind="chat")
    m.runs["r2"] = cc.run
    return m, st, a, b, c, cb, cc


def test_teilaufgabe_fragt_nach_den_dateien_des_hauptchats():
    async def ablauf():
        m, st, a, b, c, cb, cc = _familie([FR.UNSICHER])
        with pytest.raises(A.QuotaError, match="Datenklasse intern"):
            await cb.datei_frage()
        assert DL.klasse_von(a) == DL.klasse_von(b) == "intern" and {"a", "b"} <= set(st.saved)
        with pytest.raises(A.QuotaError, match="Datenklasse intern"):
            await _tor(cc)  # Geschwister: über den Hauptchat gesperrt
        assert len(m.karten) == 1
    asyncio.run(ablauf())


def test_parallele_teilaufgaben_stellen_eine_frage():
    async def ablauf():
        m, _st, a, _b, _c, cb, cc = _familie([FR.NEIN])
        await asyncio.wait_for(asyncio.gather(_tor(cb), _tor(cc)), 10)
        assert len(m.karten) == 1 and FR.offen(a) == []
    asyncio.run(ablauf())


def test_letzte_schranke_ohne_geladenen_hauptchat_sperrt():
    async def ablauf():
        *_, cb, _cc = _familie()
        with pytest.raises(A.QuotaError, match="Ohne Antwort"):
            _frei(cb)
    asyncio.run(ablauf())


def test_upload_in_einer_teilaufgabe_zaehlt_am_hauptchat():
    async def ablauf():
        m, st, a, *_ = _familie()
        await m.datei_hochgeladen(st, "b", "neu.pdf")
        assert FR.offen(a) == ["neu.pdf", "a.pdf"]
    asyncio.run(ablauf())


# ----------------------------------------------------------------- Wege neben der Hauptschleife

@pytest.mark.parametrize("antwort,gesendet", [(FR.NEIN, 1), (FR.JA, 0), ("deny", 0)])
def test_bild_lesen_ueber_ein_externes_modell_fragt_auch(antwort, gesendet):
    async def ablauf():
        m, _st, c, ctx = _welt("scan.png", model=LOKAL, antworten=[antwort])
        raus = []

        async def complete(uid, model, messages, **kw):
            raus.append(model)
            return "Text"

        m.complete = complete
        KG._vor_werkzeug(None, "file_read", {})
        try:
            await ctx.complete(EXT, [])
        except A.QuotaError:
            pass
        assert len(raus) == gesendet and len(m.karten) == 1
    asyncio.run(ablauf())


def test_zusammenfassung_und_vorherige_externe_modelle_bekommen_die_datei_nicht():
    async def ablauf():
        m, st, c, _ctx = _welt("a.pdf", model=EXT)
        c["messages"].append({"id": "m2", "role": "assistant", "content": "lang " * 5000})
        genutzt = []

        async def complete(uid, model, messages, **kw):
            genutzt.append(model)
            return "kurz"

        m.complete = complete
        await m._sub_summary("u1", c)
        assert genutzt == [LOKAL]
    asyncio.run(ablauf())
    src = (BASE / "agent.py").read_text(encoding="utf-8")
    fn = {n.name: ast.get_source_segment(src, n) for n in ast.walk(ast.parse(src)) if isinstance(n, ast.AsyncFunctionDef)}
    for name in ("summarize", "switch_check", "_auto_title", "_sub_summary"):
        assert "self.datei_offen(st, chat)" in fn[name], name
    lauf = fn["_run"]
    assert lauf.count("await ctx.datei_frage()") == 2
    assert lauf.index("await ctx.datei_frage()") < lauf.index("self.maybe_summarize(")
    assert lauf.rindex("await ctx.datei_frage()") < lauf.index("ctx.gv_vor_modell(extra)") < lauf.index("ctx.claude_request(")


def test_push_nennt_keine_dateinamen():
    text = " ".join(A.PN.message(dict(FR.karte(["geheim.pdf"]), root_chat_id="a"), "Mein Chat"))
    assert FR.FRAGE in text and "geheim" not in text


def test_beschaedigter_vermerk_gilt_als_unbeantwortet():
    for kaputt in ("x", {"beantwortet": "a.pdf"}, {"beantwortet": None}, []):
        assert FR.offen({"messages": [_msg("a.pdf")], FR.KEY: kaputt}) == ["a.pdf"]
    assert FR.offen({"messages": 3}) == []  # Zusammenfassung aus dem Index

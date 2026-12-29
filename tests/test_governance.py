"""Prüfpunkte im Agentenlauf (governance.py, KI-Strategie P0.1) – ohne Home Assistant."""
from __future__ import annotations

import ast
import asyncio
import logging
import types

import pytest

from _lm import BASE, load

GV = load("governance")
CONST = load("const")

LAUF = GV.Lauf(art="chat", user_id="u1", chat_id="c1", run_id="r1")
PAKETE = GV.PAKETE  # die eingetragenen Pakete (die Tests hier laufen ohne sie)


@pytest.fixture(autouse=True)
def _leer(monkeypatch):
    monkeypatch.setattr(GV, "PAKETE", ())  # die eingetragenen Pakete prüft test_pakete_sind_ladbar bzw. ihr eigener Test
    GV.zuruecksetzen()
    yield
    GV.zuruecksetzen()


def _run(coro):
    return asyncio.run(coro)


# ----------------------------------------------------------------- Registry

def test_ohne_pruefung_erlaubt_und_nichts_aktiv():
    for p in GV.PUNKTE:
        assert not GV.aktiv(p) and GV.pruefungen(p) == []
    e = _run(GV.vor_werkzeug(LAUF, "mail_send", {}))
    assert e.erlaubt and e.grund == "" and e is GV.ERLAUBT_OHNE_PRUEFUNG
    assert _run(GV.vor_modell(LAUF, "m", [])).erlaubt
    assert _run(GV.nach_werkzeug(LAUF, "web_fetch", "x")).inhalt is None
    assert _run(GV.vor_ausgang(LAUF, {"host": "example.org"}, {})).erlaubt


def test_anmelden_abmelden_und_eindeutige_namen():
    GV.anmelden(GV.VOR_WERKZEUG, "a", lambda *_: None)
    assert GV.aktiv(GV.VOR_WERKZEUG) and not GV.aktiv(GV.VOR_MODELL)
    with pytest.raises(ValueError):
        GV.anmelden(GV.VOR_WERKZEUG, "a", lambda *_: None)
    with pytest.raises(ValueError):
        GV.anmelden("irgendwo", "b", lambda *_: None)
    with pytest.raises(ValueError):
        GV.anmelden(GV.VOR_WERKZEUG, "c", "keine Funktion")
    GV.anmelden(GV.VOR_MODELL, "a", lambda *_: None)  # derselbe Name an einem anderen Punkt ist erlaubt
    assert GV.abmelden(GV.VOR_WERKZEUG, "a") and not GV.abmelden(GV.VOR_WERKZEUG, "a")
    assert not GV.aktiv(GV.VOR_WERKZEUG)


def test_reihenfolge_nach_wert_dann_anmeldung():
    seen = []
    for name, r in (("spaet", 200), ("frueh", 10), ("mitte1", 100), ("mitte2", 100)):
        GV.anmelden(GV.VOR_WERKZEUG, name, lambda *_a, n=name: seen.append(n), reihenfolge=r)
    assert GV.pruefungen(GV.VOR_WERKZEUG) == ["frueh", "mitte1", "mitte2", "spaet"]
    _run(GV.vor_werkzeug(LAUF, "t", {}))
    assert seen == ["frueh", "mitte1", "mitte2", "spaet"]


def test_argumente_der_pruefpunkte():
    got = {}
    for p in GV.PUNKTE:
        GV.anmelden(p, "x", lambda *a, p=p: got.__setitem__(p, a))
    _run(GV.vor_modell(LAUF, "m1", [{"role": "user", "content": "hi"}]))
    _run(GV.vor_werkzeug(LAUF, "mail_send", {"an": "a"}))
    _run(GV.nach_werkzeug(LAUF, "web_fetch", "Ergebnis"))
    _run(GV.vor_ausgang(LAUF, {"host": "example.org"}, {"url": "https://example.org"}))
    assert got[GV.VOR_MODELL] == (LAUF, "m1", [{"role": "user", "content": "hi"}])
    assert got[GV.VOR_WERKZEUG] == (LAUF, "mail_send", {"an": "a"})
    assert got[GV.NACH_WERKZEUG] == (LAUF, "web_fetch", "Ergebnis")
    assert got[GV.VOR_AUSGANG] == (LAUF, {"host": "example.org"}, {"url": "https://example.org"})


def test_async_pruefung_wird_abgewartet():
    async def pruef(*_a):
        await asyncio.sleep(0)
        return GV.gesperrt("async")

    GV.anmelden(GV.VOR_WERKZEUG, "async", pruef)
    e = _run(GV.vor_werkzeug(LAUF, "t", {}))
    assert e.gesperrt and e.grund == "async" and e.pruefung == "async"


# ----------------------------------------------------------------- strengste Entscheidung gewinnt

def test_strengste_entscheidung_gewinnt():
    GV.anmelden(GV.VOR_WERKZEUG, "ok", lambda *_: GV.erlaubt())
    GV.anmelden(GV.VOR_WERKZEUG, "frag", lambda *_: GV.fragen("Mengengrenze"))
    e = _run(GV.vor_werkzeug(LAUF, "t", {}))
    assert e.art == GV.FRAGEN and e.grund == "Mengengrenze" and e.pruefung == "frag"
    GV.anmelden(GV.VOR_WERKZEUG, "sperr", lambda *_: GV.gesperrt("Not-Aus"))
    e = _run(GV.vor_werkzeug(LAUF, "t", {}))
    assert e.gesperrt and e.grund == "Not-Aus" and e.pruefung == "sperr"


def test_sperre_bricht_ab_und_bei_gleichstand_gilt_die_erste():
    seen = []
    GV.anmelden(GV.VOR_WERKZEUG, "f1", lambda *_: seen.append(1) or GV.fragen("eins"), reihenfolge=1)
    GV.anmelden(GV.VOR_WERKZEUG, "f2", lambda *_: seen.append(2) or GV.fragen("zwei"), reihenfolge=2)
    assert _run(GV.vor_werkzeug(LAUF, "t", {})).grund == "eins"
    GV.anmelden(GV.VOR_WERKZEUG, "s", lambda *_: seen.append(0) or GV.gesperrt("halt"), reihenfolge=0)
    seen.clear()
    assert _run(GV.vor_werkzeug(LAUF, "t", {})).grund == "halt" and seen == [0]


def test_rangfolge_der_entscheidungen():
    e = {a: GV.Entscheidung(a) for a in GV.ARTEN}
    assert GV.strenger(e[GV.ERLAUBT], e[GV.FRAGEN]).art == GV.FRAGEN
    assert GV.strenger(e[GV.UMLEITEN], e[GV.FRAGEN]).art == GV.UMLEITEN
    assert GV.strenger(e[GV.UMLEITEN], e[GV.GESPERRT]).art == GV.GESPERRT


def test_umleiten_vor_modell_mit_ziel():
    GV.anmelden(GV.VOR_MODELL, "lokal", lambda *_: GV.umleiten("lokales-modell", "Datenklasse intern"))
    e = _run(GV.vor_modell(LAUF, "extern", []))
    assert e.art == GV.UMLEITEN and e.ziel == "lokales-modell" and e.pruefung == "lokal"


# ----------------------------------------------------------------- fail closed

def test_fehler_in_pruefung_sperrt_und_wird_geloggt(caplog):
    def kaputt(*_a):
        raise RuntimeError("kaputt")

    GV.anmelden(GV.VOR_WERKZEUG, "ok", lambda *_: GV.erlaubt())
    GV.anmelden(GV.VOR_WERKZEUG, "kaputt", kaputt)
    with caplog.at_level(logging.ERROR):
        e = _run(GV.vor_werkzeug(LAUF, "t", {}))
    assert e.gesperrt and e.pruefung == "kaputt" and "RuntimeError" in e.grund
    assert any("kaputt" in r.getMessage() and r.levelno >= logging.ERROR for r in caplog.records)


@pytest.mark.parametrize("antwort", ["erlaubt", 42, GV.Entscheidung("vielleicht")])
def test_falsche_rueckgabe_sperrt(antwort):
    GV.anmelden(GV.VOR_MODELL, "falsch", lambda *_: antwort)
    assert _run(GV.vor_modell(LAUF, "m", [])).gesperrt


@pytest.mark.parametrize("punkt,entscheidung", [
    (GV.VOR_MODELL, GV.fragen("?")),            # niemand fragt vor dem Modell
    (GV.VOR_WERKZEUG, GV.umleiten("x", "?")),   # umleiten gibt es nur vor dem Modell
    (GV.NACH_WERKZEUG, GV.fragen("?")),
    (GV.VOR_AUSGANG, GV.umleiten("x", "?")),
    (GV.VOR_MODELL, GV.Entscheidung(GV.UMLEITEN, "ohne Ziel")),
])
def test_nicht_vorgesehene_entscheidung_sperrt(punkt, entscheidung):
    GV.anmelden(punkt, "p", lambda *_: entscheidung)
    args = {GV.VOR_MODELL: ("m", []), GV.VOR_WERKZEUG: ("t", {}), GV.NACH_WERKZEUG: ("t", "x"),
            GV.VOR_AUSGANG: ({"host": "h"}, {})}[punkt]
    assert _run(getattr(GV, punkt)(LAUF, *args)).gesperrt


def test_paket_laesst_sich_nicht_laden_sperrt_alles(monkeypatch, caplog):
    monkeypatch.setattr(GV, "PAKETE", ("gibt_es_nicht_governance",))
    GV.zuruecksetzen()
    with caplog.at_level(logging.ERROR):
        assert all(GV.aktiv(p) for p in GV.PUNKTE)
        e = _run(GV.vor_werkzeug(LAUF, "t", {}))
    assert e.gesperrt and "gibt_es_nicht_governance" in e.pruefung
    assert any("gibt_es_nicht_governance" in r.getMessage() for r in caplog.records)


def test_pakete_sind_ladbar():
    assert PAKETE  # rechte (P0.23)
    for mod in PAKETE:  # jedes eingetragene Paket muss sich ohne Home Assistant laden lassen
        assert callable(load(mod).governance_anmelden)


def test_pakete_werden_beim_import_geladen_nicht_im_event_loop():
    # HA importiert die Integration im Executor; ein Import erst beim ersten Prüfpunkt wäre ein blockierender Aufruf
    # im Event-Loop („Detected blocking call to import_module“, gefunden im lokalen HA). Darum lädt der Import selbst.
    tree = ast.parse((BASE / "governance.py").read_text(encoding="utf-8"))
    top = [n for n in tree.body if isinstance(n, ast.Expr) and isinstance(n.value, ast.Call)
           and getattr(n.value.func, "id", "") == "_laden"]
    assert len(top) == 1


def test_paket_meldet_sich_an_auch_nach_zuruecksetzen(monkeypatch):
    import sys
    import types

    paket = types.ModuleType(f"{GV.__package__}.gv_testpaket")
    paket.governance_anmelden = lambda: GV.anmelden(GV.VOR_WERKZEUG, "testpaket", lambda *_: GV.fragen("?"))
    ohne = types.ModuleType(f"{GV.__package__}.gv_ohne_anmelden")
    monkeypatch.setitem(sys.modules, paket.__name__, paket)
    monkeypatch.setitem(sys.modules, ohne.__name__, ohne)
    monkeypatch.setattr(GV, "PAKETE", ("gv_testpaket",))
    for _ in range(2):  # nach zuruecksetzen() meldet sich das Paket erneut an (das Modul ist schon importiert)
        GV.zuruecksetzen()
        assert GV.pruefungen(GV.VOR_WERKZEUG) == ["testpaket"]
        assert _run(GV.vor_werkzeug(LAUF, "t", {})).art == GV.FRAGEN
    monkeypatch.setattr(GV, "PAKETE", ("gv_testpaket", "gv_ohne_anmelden"))
    GV.zuruecksetzen()
    assert _run(GV.vor_werkzeug(LAUF, "t", {})).gesperrt  # ohne governance_anmelden: fail closed


# ----------------------------------------------------------------- nach_werkzeug: ersetzen und Merkmale

def test_nach_werkzeug_ersetzt_in_kette_und_sammelt_felder():
    seen = []
    GV.anmelden(GV.NACH_WERKZEUG, "schwaerzen", lambda _l, _w, t: GV.erlaubt(inhalt=t.replace("geheim", "[geschwärzt]"),
                                                                              felder={"quelle": "web"}))
    GV.anmelden(GV.NACH_WERKZEUG, "herkunft", lambda _l, _w, t: seen.append(t) or GV.erlaubt(felder={"vertrauen": "fremd"}))
    e = _run(GV.nach_werkzeug(LAUF, "web_fetch", "ein geheim Text"))
    assert e.erlaubt and e.inhalt == "ein [geschwärzt] Text" and seen == ["ein [geschwärzt] Text"]
    assert e.felder == {"quelle": "web", "vertrauen": "fremd"}


# ----------------------------------------------------------------- Ablage und Protokoll

def test_store_schluessel_und_einstellungen():
    assert GV.STORE_KEY == CONST.GOVERNANCE_KEY == "governance"
    cfg = {"governance": {"mengen": {"mail_send": 20}, "kaputt": "x"}}
    assert GV.einstellungen(cfg, "mengen") == {"mail_send": 20}
    assert GV.einstellungen(cfg, "kaputt") == {} and GV.einstellungen(cfg, "fehlt") == {}
    assert GV.einstellungen(None, "mengen") == {} and GV.einstellungen({"governance": []}, "mengen") == {}


def test_protokoll_nennt_pruefung_aber_keinen_grund():
    e = GV.Entscheidung(GV.GESPERRT, "Kundennummer 4711 gefunden", pruefung="scanner")
    f = GV.protokoll(GV.NACH_WERKZEUG, e)
    assert f == {"target": {"object": "nach_werkzeug: scanner"}, "outcome": "denied", "decision": "rule"}
    assert "4711" not in str(f)


# ----------------------------------------------------------------- agent.py ruft die Prüfpunkte auf

def _funcs(tree: ast.AST) -> dict[str, ast.AST]:
    out = {}
    for cls in [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]:
        for f in cls.body:
            if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)):
                out[f"{cls.name}.{f.name}"] = f
    return out


def _calls(node: ast.AST, attr: str) -> int:
    return sum(1 for n in ast.walk(node) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
               and n.func.attr == attr)


AGENT = ast.parse((BASE / "agent.py").read_text(encoding="utf-8"))
FUNCS = _funcs(AGENT)


@pytest.mark.parametrize("punkt,wo,helfer", [
    ("vor_modell", "Manager._run", "gv_vor_modell"),
    ("vor_werkzeug", "ToolContext._execute", "_gv_vor_werkzeug"),
    ("nach_werkzeug", "ToolContext._execute", "_gv_nach_werkzeug"),
    ("vor_ausgang", "ToolContext._execute", "_gv_vor_ausgang"),
])
def test_agent_ruft_jeden_pruefpunkt_an_genau_einer_stelle(punkt, wo, helfer):
    # agent.py ruft GV.<punkt> genau einmal auf – in seinem Helfer – und den Helfer genau einmal, an der Stelle im Lauf
    assert _calls(AGENT, punkt) == 1, f"GV.{punkt} wird nicht genau einmal aufgerufen"
    assert _calls(FUNCS[f"ToolContext.{helfer}"], punkt) == 1
    assert _calls(AGENT, helfer) == 1 and _calls(FUNCS[wo], helfer) == 1


def test_agent_reihenfolge_im_werkzeuglauf():
    # vor_werkzeug nach den Freigaben, dann vor_ausgang, dann Host-Freigabe und Datenregeln, dann das Werkzeug;
    # nach_werkzeug vor dem Kürzen des Ergebnisses
    src = ast.get_source_segment((BASE / "agent.py").read_text(encoding="utf-8"), FUNCS["ToolContext._execute"])
    order = [src.index(s) for s in ("self.manager.ask_permission", "self._gv_vor_werkzeug", "self._gv_vor_ausgang",
                                    "self._approve_host", "self._data_guard", "tool.handler(self, args)",
                                    "self._gv_nach_werkzeug", "TOOL_RESULT_MAX_CHARS")]
    assert order == sorted(order)


def test_alle_laufarten_gehen_durch_run_und_execute():
    # Chat, Code/Cowork, Gespräch, geplante Aufgaben, Kacheln und Teilaufgaben starten über start_run → _run;
    # Werkzeuge laufen über ToolContext.execute → _execute. Kein anderer Weg ruft den Anbieter mit Werkzeugen auf.
    assert _calls(FUNCS["Manager.start_run"], "_run") == 1
    assert _calls(AGENT, "chat_stream") == 4  # _run (Hauptanbieter, extern) und complete (Hilfsaufrufe, ohne Prüfpunkt)
    assert _calls(FUNCS["Manager._run"], "chat_stream") == 2
    assert _calls(FUNCS["Manager.complete"], "chat_stream") == 2
    assert _calls(FUNCS["ToolContext.execute"], "_execute") == 1


# ----------------------------------------------------------------- agent.py: Helfer mit Attrappen (ohne Home Assistant)

def _load_agent():
    """agent.py mit Attrappen für alles aus ``homeassistant`` laden; danach verschwinden die neu geladenen Module wieder
    aus ``sys.modules``, damit andere Tests unverändert den Weg ohne Home Assistant gehen."""
    import importlib.abc
    import importlib.machinery
    import sys
    import types

    class _Any:
        def __init__(self, *a, **k):
            pass

        def __call__(self, *a, **k):
            return _Any()

        def __getattr__(self, n):
            return _Any()

    class _Finder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
        def find_spec(self, name, path, target=None):
            if name.split(".")[0] == "homeassistant" and name not in sys.modules:
                return importlib.machinery.ModuleSpec(name, self, is_package=True)
            return None

        def create_module(self, spec):
            m = types.ModuleType(spec.name)
            m.__path__ = []
            m.__getattr__ = lambda n: _Any
            return m

        def exec_module(self, m):
            pass

    before = set(sys.modules)
    finder = _Finder()
    sys.meta_path.insert(0, finder)
    try:
        return load("agent")
    finally:
        sys.meta_path.remove(finder)
        for k in set(sys.modules) - before:
            sys.modules.pop(k, None)


A = _load_agent()


class _Audit:
    def __init__(self):
        self.events = []

    def record(self, kind, agent, run_id, **fields):
        self.events.append({"kind": kind, "run": run_id, **{k: v for k, v in fields.items() if v is not None}})


class _Manager:
    def __init__(self, answer="once"):
        self.audit, self.answer, self.asked = _Audit(), answer, []

    def is_external(self, model):
        return model.startswith("ext")

    def model_class(self, model):
        return "external" if model.startswith("ext") else "main"

    async def ask_permission(self, run, info):
        self.asked.append(info)
        return self.answer


class _Untouchable:
    def __getattr__(self, n):
        raise AssertionError(f"ohne Prüfung darf nichts angefasst werden ({n})")


class _Tool:
    name, group, icon = "http_request", "web", "mdi:api"


class _TC(A.ToolContext):
    creds = {}  # sonst aus dem Speicher der Person


def _ctx(manager=None, task=None, model="saia-model"):
    ctx = object.__new__(_TC)
    ctx.manager = manager or _Manager()
    ctx.chat = {"id": "c1", "model": model, "messages": []}
    ctx.agent = {"id": "a1", "kind": "task" if task else "chat"}
    ctx.user_id, ctx.chat_id, ctx.project_id, ctx.task = "u1", "c1", None, task
    ctx.run = A.Run(id="r1", user_id="u1", chat_id="c1", kind="chat")
    ctx._secrets, ctx._decision, ctx._gv_umleitungen = [], "auto", 0
    return ctx


def _msg():
    return {"name": "http_request", "label": "HTTP-Anfrage", "args": {"url": "https://example.org/x"}}


def test_agent_ohne_pruefung_kein_mehraufwand():
    ctx = _ctx(manager=_Untouchable())
    msg = _msg()
    assert _run(ctx._gv_vor_werkzeug(msg, _Tool, {})) is None
    assert _run(ctx._gv_vor_ausgang(msg, _Tool, {"url": "https://example.org"})) is None
    assert "status" not in msg and ctx._decision == "auto"


def test_agent_gesperrt_wird_denied_mit_grund_und_protokoll():
    GV.anmelden(GV.VOR_WERKZEUG, "notaus", lambda *_: GV.gesperrt("Agenten sind angehalten"))
    ctx = _ctx()
    out = _run(ctx._gv_vor_werkzeug(_msg(), _Tool, {}))
    assert out["status"] == "denied" and "Agenten sind angehalten" in out["content"] and "notaus" in out["content"]
    assert ctx._decision == "rule"
    ev = ctx.manager.audit.events[-1]
    assert ev["kind"] == "data_rule" and ev["outcome"] == "denied" and ev["decision"] == "rule"
    assert ev["target"] == {"object": "vor_werkzeug: notaus"} and ev["tool"] == "http_request"
    assert "angehalten" not in str(ev)  # der Grund bleibt im Chat, nicht im Protokoll


def test_agent_werkbank_ohne_rolle_steht_im_protokoll():
    RE = load("rechte")
    RE.governance_anmelden()
    m = _Manager()
    m.config = types.SimpleNamespace(data={"governance": {"gruppenpolicy": {"aktiv": True}}})
    tool = types.SimpleNamespace(name="shell", group="werkbank", icon="")
    out = _run(_ctx(manager=m)._gv_vor_werkzeug({"label": "Befehl", "args": {}}, tool, {"command": "cat GEHEIM"}))
    assert out["status"] == "denied" and "Erweitert" in out["content"]
    ev = m.audit.events[-1]
    assert (ev["kind"], ev["outcome"], ev["tool"]) == ("data_rule", "denied", "shell")
    assert ev["target"] == {"object": "vor_werkzeug: rechte"} and "GEHEIM" not in str(ev)


def test_agent_fragen_nutzt_die_freigabekarte():
    GV.anmelden(GV.VOR_WERKZEUG, "mengen", lambda *_: GV.fragen("20 Mails heute erreicht"))
    m = _Manager(answer="always")
    ctx = _ctx(manager=m)
    assert _run(ctx._gv_vor_werkzeug(_msg(), _Tool, {})) is None
    assert m.asked[0]["governance"] == {"pruefung": "mengen", "grund": "20 Mails heute erreicht"}
    assert ctx._decision == "once"  # „Immer erlauben“ wird über eine Prüfung keine Dauerfreigabe
    assert m.audit.events[-1]["outcome"] == "ok" and m.audit.events[-1]["decision"] == "once"
    m.answer = "deny"
    out = _run(ctx._gv_vor_werkzeug(_msg(), _Tool, {}))
    assert out["status"] == "denied" and m.audit.events[-1]["outcome"] == "denied"


def test_agent_fragen_unbeaufsichtigt_lehnt_ab():
    GV.anmelden(GV.VOR_WERKZEUG, "mengen", lambda *_: GV.fragen("Grenze erreicht"))
    m = _Manager()
    out = _run(_ctx(manager=m, task={"id": "t1"})._gv_vor_werkzeug(_msg(), _Tool, {}))
    assert out["status"] == "denied" and "Bericht" in out["content"] and not m.asked


def test_agent_vor_ausgang_nur_mit_ziel_im_netz():
    seen = []
    GV.anmelden(GV.VOR_AUSGANG, "egress", lambda _l, ziel, _i: seen.append(ziel) or GV.gesperrt("nicht erlaubt"))
    ctx = _ctx()
    assert _run(ctx._gv_vor_ausgang(_msg(), _Tool, {"methode": "GET"})) is None and not seen
    out = _run(ctx._gv_vor_ausgang(_msg(), _Tool, {"url": "https://Example.org:8443/pfad?x=1"}))
    assert out["status"] == "denied" and seen[0]["host"] == "example.org" and seen[0]["werkzeug"] == "http_request"


def test_agent_nach_werkzeug_ersetzt_oder_haelt_zurueck():
    GV.anmelden(GV.NACH_WERKZEUG, "scanner", lambda _l, _w, t: GV.erlaubt(inhalt=t.replace("4711", "[geschwärzt]"),
                                                                           felder={"quelle": "web"}))
    ctx, msg = _ctx(), _msg()
    assert _run(ctx._gv_nach_werkzeug(msg, _Tool, "Kunde 4711")) == ("Kunde [geschwärzt]", "ok")
    assert msg["governance"] == {"quelle": "web"}
    GV.anmelden(GV.NACH_WERKZEUG, "sperre", lambda *_: GV.gesperrt("vertraulich"))
    text, status = _run(ctx._gv_nach_werkzeug(_msg(), _Tool, "Kunde 4711"))
    assert status == "denied" and "vertraulich" in text and "4711" not in text


def test_agent_vor_modell_umleiten_und_sperren():
    ctx = _ctx(model="ext-claude")
    ctx.api_messages = lambda: [{"role": "system", "content": "s"}]
    seen = []
    GV.anmelden(GV.VOR_MODELL, "datenklasse", lambda lauf, modell, n: seen.append((lauf.extern, modell, len(n)))
                or (GV.umleiten("saia-model", "intern") if lauf.extern else None))
    assert _run(ctx.gv_vor_modell([{"role": "user", "content": "x"}])) is True
    assert ctx.run.switch_to == "saia-model" and ctx.run.switch_auto and seen == [(True, "ext-claude", 2)]
    ctx.chat["model"] = "saia-model"  # so setzt es _apply_switch
    assert _run(ctx.gv_vor_modell([])) is False and ctx._gv_umleitungen == 0
    GV.anmelden(GV.VOR_MODELL, "notaus", lambda *_: GV.gesperrt("Instanz gesperrt"))
    with pytest.raises(A.QuotaError, match="Instanz gesperrt"):
        _run(ctx.gv_vor_modell([]))
    assert ctx.manager.audit.events[-1]["target"] == {"object": "vor_modell: notaus"}


def test_agent_vor_modell_kein_pingpong():
    ctx = _ctx(model="a")
    ctx.api_messages = list
    GV.anmelden(GV.VOR_MODELL, "pingpong", lambda _l, modell, _n: GV.umleiten("b" if modell == "a" else "a", "hin und her"))
    for nxt in ("b", "a"):
        assert _run(ctx.gv_vor_modell([])) is True
        ctx.chat["model"] = nxt
    with pytest.raises(A.QuotaError):
        _run(ctx.gv_vor_modell([]))


class _SwitchStore:
    def __init__(self):
        self.saved = []

    async def async_save_chat(self, chat, **_):
        self.saved.append(chat["model"])

    def chat_summary(self, chat):
        return {"id": chat["id"]}


class _SwitchManager:
    """Gerade genug Manager für ``_apply_switch`` und ``switch_model``: Zulassungsliste an, „lokal-neu“ ist vom Admin als
    lokal eingestuft, aber nicht zugelassen."""

    def __init__(self):
        self.config = type("Cfg", (), {})()
        self.config.data = {"governance": {"modellzulassung": {"aktiv": True, "modelle": {
            "saia-model": {"klasse": "lokal", "zugelassen": True},
            "lokal-frei": {"klasse": "lokal", "zugelassen": True},
            "lokal-neu": {"klasse": "lokal", "zugelassen": False}}}}}
        self.events = []

    def is_external(self, model):
        return False

    def chat_lock(self, st, chat):
        return []

    def emit(self, uid, ev):
        self.events.append(ev)

    async def _status(self, run, status, detail):
        pass


def test_modellwechsel_im_lauf_nur_auf_zugelassene_modelle():
    """Zulassungsliste (modellzulassung.py): Ein Wechsel mitten im Lauf – von Hand, bei Last oder durch einen Prüfpunkt –
    landet nie auf einem Modell, das der Admin nicht zugelassen hat; ``switch_model`` lehnt es gleich ab."""
    m, st = _SwitchManager(), _SwitchStore()
    run = A.Run(id="r1", user_id="u1", chat_id="c1", kind="chat")
    chat = {"id": "c1", "model": "saia-model", "model_auto": False}
    run.switch_to = "lokal-neu"
    _run(A.Manager._apply_switch(m, run, chat, st, None))
    assert chat["model"] == "saia-model" and run.switch_to is None
    run.switch_to = "lokal-frei"
    _run(A.Manager._apply_switch(m, run, chat, st, None))
    assert chat["model"] == "lokal-frei"
    with pytest.raises(A.QuotaError, match="nicht zugelassen"):
        _run(A.Manager.switch_model(m, "u1", "c1", "lokal-neu"))


# ----------------------------------------------------------------- Merkmale für zusammengefasste Werkzeugzeilen (toolgroups.ts)

def test_schritt_merkmale_schreibend_und_freigabe():
    """Das Panel fasst gleiche Aufrufe zusammen, aber nie Schreibendes oder Aufrufe mit Freigabe."""
    tool = A.REGISTRY["http_request"]
    ctx = _ctx()
    ctx._asks0 = ctx.run.asks
    msg = {}
    ctx._mark_step(msg, tool, {"url": "https://example.org/x"})
    assert msg == {"schreibend": False}
    msg = {}
    ctx._mark_step(msg, tool, {"url": "https://example.org/x", "methode": "post"})
    assert msg == {"schreibend": True}
    ctx.run.asks += 1  # in diesem Aufruf wurde gefragt (manager.ask_permission zählt)
    msg = {}
    ctx._mark_step(msg, tool, {"url": "https://example.org/x"})
    assert msg == {"schreibend": False, "freigabe": True}
    ctx2 = _ctx()
    ctx2._asks0, ctx2._decision = 0, "always"
    msg = {}
    ctx2._mark_step(msg, tool, {"url": "https://example.org/x"})
    assert msg["freigabe"] is True

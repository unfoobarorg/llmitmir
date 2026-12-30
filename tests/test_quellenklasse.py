"""Datenklasse eingebauter Quellen (quellenklasse.py, netzlage.py, KI-Strategie E6) – ohne Home Assistant.

Die Werkzeuge laufen mit der echten Prüfung aus ``modellgate.py``: Sie muss den Chat einstufen, bevor das nächste Modell
gefragt wird. Alle Adressen stammen aus Dokumentationsbereichen oder sind allgemein übliche private Adressen.
"""
from __future__ import annotations

import subprocess
import sys
import types

import pytest

import test_modellgate as MG
from _lm import BASE, ROOT, load, load_all_tools
from test_modellgate import A, DL, KG, _chat, _manager, _pruefungen, _run, _Store  # noqa: F401

QK, NL = KG.QK, load("netzlage")
W, H, D, MISC = load("tools.web"), load("tools.http"), load("tools.dashboards"), load("tools.misc")

# Wohin die Namen zeigen. „Öffentlich“ braucht echte globale Adressen; Dokumentationsadressen gelten zu Recht nicht als solche.
OEFFENTLICH, OEFFENTLICH6 = "1.1.1.1", "2606:4700:4700::1111"
DNS = {"open.example.org": [OEFFENTLICH, OEFFENTLICH6], "wiki.example.org": ["10.0.0.5"], "halb.example.org": [OEFFENTLICH, "10.0.0.5"],
       "leer.example.org": [], "cloud.example.org": ["10.0.0.6"]}


async def _aufloesen(host):
    if host not in DNS:
        raise OSError("unbekannt")
    return DNS[host]


@pytest.fixture(autouse=True)
def _verbunden(monkeypatch):
    """Dieselbe Prüfung wie im geladenen Agenten, und keine echte Namensauflösung."""
    for mod in (W, D, MISC):
        monkeypatch.setattr(mod, "KG", KG)
    monkeypatch.setattr(W, "_aufloesen", _aufloesen)

    async def frei(ctx, url):
        return None

    monkeypatch.setattr(W, "blocked", frei)


class _Kontext(A.ToolContext):
    """Echter Kontext, nur Zugänge, Auswahl und Netz kommen vom Test."""

    creds, allowed_creds, allowed_skills = {}, None, None
    session = hass = None
    tile_record = None


def _ctx(m, st, chat, task=None):
    ctx = MG._ctx(m, st, chat, task)
    ctx.__class__ = _Kontext
    m.config.data["governance"]["rechte"] = {"standard": ["erweitert"]}  # Werkbank und Code-Session, hier nicht das Thema
    return ctx


def _welt(task=None, policy=True, **chat):
    m, st, c, _alt = MG._welt(policy=policy, **chat)
    return m, st, c, _ctx(m, st, c, task)


def _locker(m, *quellen):
    m.config.data["governance"]["quellen"] = {"gelockert": list(quellen)}


def _quellen(chat):
    return [(q["art"], q["name"], q["klasse"]) for q in DL.klasse_quellen(chat)]


async def _lauf(ctx, name, args, fn=None):
    """Ein Aufruf wie in ``_execute``: Prüfpunkt davor, Werkzeug, Prüfpunkt danach nur bei Erfolg."""
    tool = types.SimpleNamespace(name=name, group="web", icon="")
    msg = {"label": "x", "args": args}
    assert await ctx._gv_vor_werkzeug(msg, tool, args) is None
    out = await fn(ctx, args) if fn else "Inhalt"
    if not str(out).startswith("Fehler"):
        await ctx._gv_nach_werkzeug(msg, tool, str(out))
    return out


async def _gesperrt(ctx):
    """Lehnt der nächste Aufruf des externen Modells ab? Dasselbe Verhalten wie nach einem internen Zugang."""
    try:
        await ctx.gv_vor_modell([])
    except A.QuotaError as e:
        assert "erfordert ein lokales Modell" in str(e)
        return True
    return False


# ------------------------------------------------------------------------------------------------------- Regeltabelle

def test_jedes_vorhandene_werkzeug_hat_einen_eintrag():
    registry = load_all_tools().REGISTRY
    for datei in sorted((BASE / "tools").glob("*.py")):  # auch ein ganz neues Modul, das noch in keiner Liste steht
        if datei.stem != "__init__":
            load(f"tools.{datei.stem}")
    assert registry
    fehlt = sorted(n for n in registry if n not in QK.REGELN and not n.startswith("mcp_"))
    assert not fehlt, f"In quellenklasse.REGELN eintragen (ohne Eintrag gelten sie als intern): {fehlt}"
    assert not sorted(set(QK.REGELN) - set(registry)), "quellenklasse.REGELN nennt unbekannte Werkzeuge"


def test_werkzeug_ohne_eintrag_gilt_als_intern():
    async def ablauf():
        m, _st, c, ctx = _welt()
        _locker(m, *QK.LOCKERBAR)
        await _lauf(ctx, "neues_werkzeug", {})
        return _quellen(c), await _gesperrt(ctx)

    assert _run(ablauf()) == ([(DL.Q_WERKZEUG, "neues_werkzeug", "intern")], True)


@pytest.mark.parametrize("name", ["web_search", "shell", "werkbank_files", "werkbank_fetch", "werkbank_push", "notify", "file_read",
                                  "tile_save", "unterchat_warten"])
def test_websuche_und_werkbank_heben_nichts_an(name):
    async def ablauf():
        _m, _st, c, ctx = _welt()
        await _lauf(ctx, name, {})
        return DL.klasse_von(c), await _gesperrt(ctx)

    assert _run(ablauf()) == (None, False)


@pytest.mark.parametrize("name", ["dav_read", "mail_list", "mcp_wetter_abfrage"])
def test_dienst_ohne_erkennbaren_zugang_gilt_als_intern(name):
    async def ablauf(args):
        _m, _st, c, ctx = _welt()
        await _lauf(ctx, name, args)
        return DL.klasse_von(c)

    assert _run(ablauf({})) == "intern"
    assert _run(ablauf({"zugang": "Ablage"})) == "intern"
    assert _run(ablauf({"zugang": "Wetter"})) == "oeffentlich"


def test_werkzeuge_mit_zugang_verlangen_ihn_immer():
    """Sonst griffe der Rückfall „intern“ auch bei einem öffentlichen Zugang. MCP-Werkzeuge ergänzt ``_execute``."""
    registry = load_all_tools().REGISTRY
    ohne = [n for n, r in QK.REGELN.items() if r.art == QK.ZUGANG and "zugang" not in registry[n].parameters.get("required", [])]
    assert not ohne
    assert all(QK.regel(n).art == QK.ORDNER for n in registry if n.startswith("code_") and n != "code_ordner_anfragen")


CODE = ["code_list", "code_read", "code_write", "code_status"]


def _ordner(zid, name="extra"):
    return {"art": "nextcloud", "zugang": zid, "ordner": name, "name": name, "quelle": "freigabe"}


@pytest.mark.parametrize("name", CODE)
@pytest.mark.parametrize(("haupt", "weitere", "klasse"), [
    ("z2", (), "oeffentlich"), ("z1", (), "intern"), ("z3", (), "intern"), ("z2", ("z1",), "intern"),
    ("weg", (), "intern"), ("", (), "intern"), ("weg", ("z2",), "oeffentlich")])
def test_code_werkzeug_zaehlt_die_ordner_der_session(name, haupt, weitere, klasse):
    """``weg``: Zugang gelöscht. Aus so einem Ordner kommt nichts, der Aufruf scheitert."""
    async def ablauf(policy):
        _m, _st, c, ctx = _welt(policy=policy, kind="code", env=_ordner(haupt), env_extra=[_ordner(z) for z in weitere])
        await _lauf(ctx, name, {"pfad": "a.md"})
        return DL.klasse_von(c), await _gesperrt(ctx)

    assert _run(ablauf(True)) == (klasse, klasse != "oeffentlich")
    assert _run(ablauf(False)) == (None, False)


def test_code_werkzeug_ohne_session_gilt_als_intern():
    async def ablauf():
        _m, _st, c, ctx = _welt()
        await _lauf(ctx, "code_read", {})
        return _quellen(c)

    assert _run(ablauf()) == [(DL.Q_WERKZEUG, "code_read", "intern")]


@pytest.mark.parametrize(("zid", "klasse"), [("z2", "oeffentlich"), ("z1", "intern")])
@pytest.mark.parametrize("geladen", [True, False])
def test_teilaufgabe_erbt_den_ordner_des_hauptchats(zid, klasse, geladen):
    async def ablauf():
        haupt, sub = _chat("c1", kind="code", env=_ordner(zid)), _chat("c2", kind="sub", parent_id="c1", root_id="c1")
        st = _Store(haupt, sub)
        if not geladen:  # nur die Zusammenfassung aus dem Index, dort steht der Ordner auch (storage.chat_summary)
            st.meta["chats"]["c1"]["env"] = haupt["env"]
            st.cached_chat = lambda cid: sub if cid == "c2" else None
        ctx = _ctx(_manager(st), st, sub)
        await _lauf(ctx, "code_read", {"pfad": "a.md"})
        return DL.klasse_von(sub), DL.klasse_von(haupt), await _gesperrt(ctx)

    assert _run(ablauf()) == (klasse, klasse, klasse == "intern")


@pytest.mark.parametrize(("vorher", "klasse"), [("code_read", "intern"), (None, "intern")])
def test_zurueckgegebener_ordner_zaehlt_weiter(vorher, klasse):
    """Gelesen und zurückgegeben im selben Schritt, also ohne Modellaufruf dazwischen, der die Ordner festhält."""
    async def ablauf():
        _m, _st, c, ctx = _welt(kind="code", env=_ordner("z2"), env_extra=[_ordner("z1")])
        if vorher:
            await _lauf(ctx, vorher, {"ordner": "extra", "pfad": "a.md"})

        async def zurueck(ctx, _a):
            ctx.chat["env_extra"] = []
            return "ok"

        await _lauf(ctx, "code_ordner_zurueckgeben", {"ordner": "extra"}, zurueck)
        return DL.klasse_von(c), await _gesperrt(ctx)

    assert _run(ablauf()) == (klasse, True)


def test_home_assistant_ist_intern_und_lockerbar():
    async def ablauf(*locker):
        m, _st, c, ctx = _welt()
        _locker(m, *locker)
        await _lauf(ctx, "ha_states", {})
        return _quellen(c), await _gesperrt(ctx)

    assert _run(ablauf()) == ([(DL.Q_HA, "", "intern")], True)
    assert _run(ablauf("home_assistant")) == ([], False)
    assert _run(ablauf("kacheln", "eigenes_netz"))[1]


def test_werkzeug_das_nichts_meldet_gilt_als_intern():
    async def ablauf():
        _m, _st, c, ctx = _welt()
        await _lauf(ctx, "web_fetch", {})
        return DL.klasse_von(c)

    assert _run(ablauf()) == "intern"


def test_grund_nennt_die_quelle():
    text = DL.klasse_grund("intern", [{"art": DL.Q_NETZ, "name": "wiki.example.org", "klasse": "intern"},
                                      {"art": DL.Q_HA, "name": "", "klasse": "intern"}])["name"]
    assert text == "Seite im eigenen Netz „wiki.example.org“, Home Assistant"


@pytest.mark.parametrize("zuerst", ["governance", "modellgate", "quellenklasse", "policyadmin", "tools.web"])
def test_pruefungen_laden_in_jeder_reihenfolge(zuerst):
    """Ein Ringimport ließe sich nicht laden, und dann sperrt jeder Prüfpunkt, auch ohne Gruppen-Policy."""
    code = f"from _lm import load; load({zuerst!r}); print(load('governance')._ladefehler)"
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT / "tests", capture_output=True, text=True, timeout=60)
    assert r.stdout.strip() == "[]", r.stdout + r.stderr


# ------------------------------------------------------------------------------------------------------------- Lockern

def test_lockern_speichert_nur_bekannte_quellen_und_laesst_den_rest_stehen():
    cfg = {"governance": {"gruppenpolicy": {"aktiv": True}}}
    cfg["governance"] = QK.setzen(cfg, "kacheln", True)
    assert QK.gelockert(cfg) == {"kacheln"} and cfg["governance"]["gruppenpolicy"] == {"aktiv": True}
    assert [q for q in QK.ansicht(cfg) if q["gelockert"]] == [{"id": "kacheln", "gelockert": True}]
    cfg["governance"] = QK.setzen(cfg, "kacheln", False)
    assert not QK.gelockert(cfg)
    with pytest.raises(ValueError):
        QK.setzen(cfg, "werkbank", True)


@pytest.mark.parametrize("wert", [None, "kacheln", {"gelockert": "kacheln"}, {"gelockert": {"kacheln": True}}, {"gelockert": [1, "x", None]}, []])
def test_unlesbare_einstellung_lockert_nichts(wert):
    assert QK.gelockert({"governance": {"quellen": wert}}) == frozenset()
    assert QK.gelockert({"governance": "kaputt"}) == QK.gelockert(None) == frozenset()


def test_lockern_wirkt_nicht_rueckwirkend():
    async def ablauf():
        m, _st, _c, ctx = _welt()
        await _lauf(ctx, "ha_states", {})
        _locker(m, "home_assistant")
        return await _gesperrt(ctx)

    assert _run(ablauf())


# ---------------------------------------------------------------------------------------------------------- Adressen

@pytest.mark.parametrize("host", [
    "10.0.0.5", "172.16.0.1", "192.168.1.10", "127.0.0.1", "0.0.0.0", "169.254.1.1", "100.64.0.1", "224.0.0.1", "240.0.0.1",
    "192.0.2.1", "198.51.100.7", "203.0.113.9",                                     # Dokumentation: nicht im Internet
    "::1", "::", "fe80::1", "fe80::1%eth0", "fd00::1", "fec0::1", "ff02::1", "2001:db8::1", "[fd00::1]",
    "::ffff:10.0.0.5", "::ffff:192.168.1.10", "64:ff9b::a00:5", "2002:a00:5::1", "2001:0:a00:5::1",
    "nas", "drucker.local", "nas.lan", "wiki.internal", "x.intranet", "x.corp", "x.home", "x.home.arpa", "NAS.LAN.", "localhost",
    "wiki.example.org", "halb.example.org", "leer.example.org", "unbekannt.example.org", "", None])
def test_eigenes_netz_oder_unklar(host):
    assert _run(NL.eigenes_netz([host], _aufloesen))


@pytest.mark.parametrize("host", ["open.example.org", OEFFENTLICH, OEFFENTLICH6, f"::ffff:{OEFFENTLICH}", "64:ff9b::101:101"])
def test_oeffentliche_adresse(host):
    assert not _run(NL.eigenes_netz([host], _aufloesen))


def test_ein_interner_name_genuegt_und_ohne_namen_ist_es_unklar():
    assert _run(NL.eigenes_netz(["open.example.org", "10.0.0.5"], _aufloesen))
    assert _run(NL.eigenes_netz([], _aufloesen))


# -------------------------------------------------------------------------------------------------------- Seitenabruf

class _Antwort:
    def __init__(self, status=200, ziel=None, peer=None, text="<p>Hallo Welt</p>", beim_lesen=None):
        self.status, self.headers, self.charset, self.url = status, {"content-type": "text/html"}, "utf-8", ""
        if ziel:
            self.headers["Location"] = ziel
        if peer:
            self.connection = types.SimpleNamespace(transport=types.SimpleNamespace(get_extra_info=lambda k: (peer, 443)))
        self.content = types.SimpleNamespace(iter_chunked=self._teile)
        self._text, self._beim_lesen = text, beim_lesen

    async def _teile(self, _n):
        if self._beim_lesen:
            self._beim_lesen()
        yield self._text.encode()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_x):
        return False


def _netz(ctx, seiten):
    ctx.session = types.SimpleNamespace(rufe=[])

    def request(_methode, url, **_kw):
        ctx.session.rufe.append(url)
        return seiten[url]

    ctx.session.request = request
    ctx.hass = types.SimpleNamespace(config=types.SimpleNamespace(internal_url=None, external_url=None))
    ctx.approved_hosts = set()


def _abruf(seiten, url, *, policy=True, locker=(), fn=None, args=None, creds=None):
    async def ablauf():
        m, _st, c, ctx = _welt(policy=policy)
        if locker:
            _locker(m, *locker)
        _netz(ctx, seiten)
        ctx.creds = creds or {}
        ctx.chat = c

        async def fetch(ctx, _a):
            return await W.fetch(ctx, "GET", url, limit=1000)

        await _lauf(ctx, "http_request" if fn else "web_fetch", args or {"url": url}, fn or fetch)
        return _quellen(c), await _gesperrt(ctx)

    return _run(ablauf())


AUSSEN, INNEN = "https://open.example.org/", "https://wiki.example.org/seite"


def test_oeffentliche_seite_bleibt_frei():
    assert _abruf({AUSSEN: _Antwort()}, AUSSEN) == ([], False)


def test_seite_im_eigenen_netz_macht_den_chat_intern():
    assert _abruf({INNEN: _Antwort()}, INNEN) == ([(DL.Q_NETZ, "wiki.example.org", "intern")], True)


@pytest.mark.parametrize("weg", [(AUSSEN, INNEN), (INNEN, AUSSEN)])
def test_weiterleitung_ueber_das_eigene_netz_zaehlt(weg):
    von, nach = weg
    assert _abruf({von: _Antwort(302, nach), nach: _Antwort()}, von) == ([(DL.Q_NETZ, "wiki.example.org", "intern")], True)


def test_verbindung_ins_eigene_netz_trotz_oeffentlicher_aufloesung():
    assert _abruf({AUSSEN: _Antwort(peer="10.0.0.9")}, AUSSEN)[1]
    assert not _abruf({AUSSEN: _Antwort(peer=OEFFENTLICH)}, AUSSEN)[1]


def test_gelockertes_netz_hebt_nichts_an():
    assert _abruf({INNEN: _Antwort()}, INNEN, locker=("eigenes_netz",)) == ([], False)
    assert _abruf({INNEN: _Antwort()}, INNEN, locker=("kacheln",))[1]


def test_ohne_policy_wird_nichts_aufgeloest_und_nichts_gemerkt(monkeypatch):
    async def nie(_host):
        pytest.fail("ohne Policy keine Namensauflösung")

    monkeypatch.setattr(W, "_aufloesen", nie)
    assert _abruf({INNEN: _Antwort()}, INNEN, policy=False) == ([], False)
    assert _abruf({INNEN: _Antwort()}, INNEN, policy=None) == ([], False)


def test_chat_ist_eingestuft_bevor_der_inhalt_gelesen_wird():
    """Damit zählen auch Fehlerseiten und die Bildauswertung mitten im Werkzeug."""
    async def ablauf():
        _m, _st, c, ctx = _welt()
        gelesen = []
        _netz(ctx, {INNEN: _Antwort(500, beim_lesen=lambda: gelesen.append(DL.klasse_von(c)))})

        async def fetch(ctx, _a):
            await W.fetch(ctx, "GET", INNEN, limit=1000)
            return "Fehler: Server antwortet mit 500"

        await _lauf(ctx, "web_fetch", {"url": INNEN}, fetch)
        return gelesen, await _gesperrt(ctx)

    assert _run(ablauf()) == (["intern"], True)


@pytest.mark.parametrize(("klasse", "erwartet"), [("oeffentlich", "oeffentlich"), ("intern", "intern")])
def test_http_request_am_server_des_zugangs_nimmt_dessen_klasse(klasse, erwartet):
    zugang = {"id": "z9", "name": "Cloud", "type": "password", "datenklasse": klasse, "external": True,
              "fields": {"username": "u", "password": "pw", "url": "https://cloud.example.org"}}

    async def ablauf():
        _m, st, c, ctx = _welt()
        url = "https://cloud.example.org/api"
        _netz(ctx, {url: _Antwort()})
        ctx.creds = st.meta["credentials"] = {"z9": zugang}
        await _lauf(ctx, "http_request", {"url": url, "zugang": "Cloud"}, H.http_request)
        return _quellen(c)

    assert _run(ablauf()) == [(DL.Q_ZUGANG, "Cloud", erwartet)]


def test_http_request_ohne_zugang_zaehlt_die_adresse():
    assert _abruf({INNEN: _Antwort()}, INNEN, fn=H.http_request)[1]
    assert not _abruf({AUSSEN: _Antwort()}, AUSSEN, fn=H.http_request)[1]


# ------------------------------------------------------------------------------------------------------------ Kacheln

def _k(typ="model", task="t"):
    return {"id": "k", "name": "Zahlen", "source": {"type": typ, **({"task_id": task} if typ == "model" else {})}}


@pytest.mark.parametrize(("kachel", "projekt", "satz", "locker", "erwartet"), [
    (_k(), "offen", None, (), "oeffentlich"),
    (_k(), "intern", None, (), "intern"),
    (_k(), "geheim", None, ("kacheln",), "vertraulich"),        # Lockern ändert nichts an einem Projekt
    (_k(), "alt", None, (), "intern"),
    (_k(), "geloescht", None, ("kacheln",), "intern"),
    (_k(), None, None, (), "intern"),
    (_k(), None, None, ("kacheln",), None),
    (_k(), "offen", {"klasse": "intern"}, (), "intern"),        # von einem internen Chat geschrieben
    (_k(), None, {"klasse": "intern"}, ("kacheln",), "intern"),
    (_k("ha"), None, None, ("kacheln",), "intern"),
    (_k("ha"), None, None, ("home_assistant",), "intern"),
    (_k("ha"), None, None, ("kacheln", "home_assistant"), None)])
def test_klasse_einer_kachel(kachel, projekt, satz, locker, erwartet):
    cfg = {"governance": {"quellen": {"gelockert": list(locker)}}}
    assert QK.kachel_klasse(cfg, kachel, {"project_id": projekt}, MG.PROJEKTE, satz) == erwartet


class _Boards:
    def __init__(self, st, kachel, satz):
        self.st, self.kachel, self.satz, self.geschrieben = st, kachel, satz, {}

    async def stores(self):
        return {"u1": self.st}

    async def visible_tiles(self, _uid):
        return [("u1", self.kachel, {"owner": True, "edit": True, "view": True})]

    async def visible_dashboards(self, _uid):
        return []

    async def record(self, _o, _t):
        return self.satz

    async def write_data(self, _o, _t, _p, **kw):
        self.geschrieben = kw
        return {"headline": "ok", "status": "ok"}


@pytest.mark.parametrize(("projekt", "gesperrt"), [("offen", False), ("intern", True), (None, True)])
def test_dashboards_lesen_nimmt_die_klasse_des_projekts(monkeypatch, projekt, gesperrt):
    async def ablauf(policy):
        _m, st, _c, ctx = _welt(policy=policy)
        st.meta["tasks"]["t"] = {"id": "t", "project_id": projekt}
        b = _Boards(st, _k(), {"headline": "42"})
        monkeypatch.setattr(D, "_b", lambda _ctx: b)

        async def namen(*_a, **_k):
            return {}

        monkeypatch.setattr(D, "_names", namen, raising=False)
        await _lauf(ctx, "dashboard_list", {}, D.dashboard_list)
        return await _gesperrt(ctx)

    assert _run(ablauf(True)) is gesperrt
    assert _run(ablauf(False)) is False


def test_interner_chat_vererbt_seine_klasse_an_den_datensatz():
    async def ablauf(policy, projekt):
        m, st, c, _ctx_ = _welt(policy=policy, project_id=projekt)
        return KG.klasse_zum_merken(m.config.data, st, c)

    assert _run(ablauf(True, "intern")) == "intern" and _run(ablauf(True, "geheim")) == "vertraulich"
    assert _run(ablauf(True, "offen")) is None and _run(ablauf(False, "intern")) is None


# ------------------------------------------------------------------------------- Läufe, Teilaufgaben, Code-Sessions

@pytest.mark.parametrize("kachel", [True, False])
def test_lauf_uebernimmt_die_klasse_des_letzten_ergebnisses(kachel):
    async def ablauf(policy, klasse):
        vorher = {"text": "alt", **({"klasse": klasse} if klasse else {})}
        task = {"id": "t", "name": "Bericht", "project_id": "offen", "origin": "dashboard" if kachel else "user", "_prev_result": vorher}
        _m, _st, c, ctx = _welt(policy=policy, task=task, kind="task_run", project_id="offen")
        ctx.tile_record = vorher if kachel else None
        await KG.aus_frueheren_laeufen(ctx)
        return DL.klasse_von(c), await _gesperrt(ctx)

    assert _run(ablauf(True, "intern")) == ("intern", True)
    assert _run(ablauf(True, None)) == (None, False)
    assert _run(ablauf(False, "intern")) == (None, False)


def test_teilaufgabe_gibt_eine_eingebaute_quelle_nach_oben():
    async def ablauf():
        haupt, sub = _chat("c1"), _chat("c2", kind="sub", parent_id="c1", root_id="c1")
        st = _Store(haupt, sub)
        await _lauf(_ctx(_manager(st), st, sub), "ha_states", {})
        return DL.klasse_von(sub), DL.klasse_von(haupt)

    assert _run(ablauf()) == ("intern", "intern")


def test_code_session_ohne_projekt_zaehlt_den_abruf():
    async def ablauf():
        _m, _st, _c, ctx = _welt(kind="code", env={"art": "nextcloud", "zugang": "z2"})
        vorher = await _gesperrt(ctx)
        _netz(ctx, {INNEN: _Antwort()})

        async def fetch(ctx, _a):
            return await W.fetch(ctx, "GET", INNEN, limit=1000)

        await _lauf(ctx, "web_fetch", {"url": INNEN}, fetch)
        return vorher, await _gesperrt(ctx)

    assert _run(ablauf()) == (False, True)


# ------------------------------------------------------------------------------------------------------- Nachschlagen

BESTAND = {
    "projects": {k: {**p, "description": f"Beschreibung-{k}", "instructions": f"Anweisung-{k}", "credentials": ["z2", "z8"]}
                 for k, p in MG.PROJEKTE.items()},
    "tasks": {f"t-{k}": {"id": f"t-{k}", "name": f"Aufgabe-{k}", "prompt": f"Auftrag-{k}", "project_id": pid,
                         "schedule": {"type": "daily", "time": "07:30"}, "last_run": {"status": "done", "started": 1_700_000_000}}
              for k, pid in (("offen", "offen"), ("intern", "intern"), ("geheim", "geheim"), ("ohne", None))},
    "tiles": {f"k-{k}": {"id": f"k-{k}", "name": f"Kachel-{k}", "kind": "stat", "source": {"type": "model", "task_id": f"t-{k}"}}
              for k in ("offen", "intern", "geheim")},
    "dashboards": {f"d-{k}": {"id": f"d-{k}", "name": f"Tafel-{k}", "placements": [
        {"tile_owner": "u1", "tile_id": f"k-{x}"} for x in teile]}
        for k, teile in (("offen", ["offen"]), ("gemischt", ["offen", "intern"]), ("geheim", ["intern", "geheim"]), ("leer", []))},
    "skills": {"s1": {"id": "s1", "name": "Skill-frei", "description": "Text-frei", "credentials": ["z2", "z8"]},
               "s2": {"id": "s2", "name": "Skill-intern", "description": "Text-intern", "internal_only": True}},
    "credentials": {**MG.CREDS, "z8": {"id": "z8", "name": "Personalakte", "type": "webdav", "datenklasse": "vertraulich"}},
}
GEHEIM = ("Personal", "geheim")   # Projekt „Personal“, Zugang „Personalakte“ und alles mit „geheim“ im Namen
EINZELHEITEN = ("Beschreibung-intern", "Beschreibung-alt", "Auftrag-intern", "Auftrag-ohne", "Text-intern", "Projekt Planung")
NAMEN = ("Planung", "Altbestand", "Aufgabe-intern", "Aufgabe-ohne", "Kachel-intern", "Tafel-gemischt", "Tafel-leer", "Skill-intern",
         "Ablage")
OFFEN = ("- Webseite (Chats und Code-Sessions: aus): Beschreibung-offen", "Projekt Webseite", "Auftrag-offen",
         "Kachel-offen (stat, Modell)", "Tafel-offen: 1 Kacheln", "Text-frei", "Wetter")


def _info(args, *, policy=True, satz=None, locker=(), **chat):
    async def ablauf():
        m, st, c, ctx = _welt(policy=policy, **chat)
        if locker:
            _locker(m, *locker)
        st.meta.update({k: {i: dict(x) for i, x in v.items()} for k, v in BESTAND.items()})
        m.boards = _Boards(st, None, satz)

        async def dateien(*_a):
            return []

        st.async_list_files = dateien
        text = await _lauf(ctx, "llmitmir_info", args, MISC.llmitmir_info)
        gesperrt = await _gesperrt(ctx)  # hält auch die Klasse des Projekts am Chat fest
        return str(text).replace(MISC.selfdoc.MANUAL, ""), DL.klasse_von(c), gesperrt

    return _run(ablauf())


LISTE = [{}, {"teil": "projekt", "name": "gibt es nicht"}, {"teil": "unsinn", "name": "Personal"}]


@pytest.mark.parametrize("args", LISTE)
@pytest.mark.parametrize("projekt", [None, "offen"])
def test_liste_im_freien_chat_zeigt_internes_nur_mit_namen(args, projekt):
    text, klasse, gesperrt = _info(args, project_id=projekt)
    liste = text.split("# Bestand", 1)[1]
    assert not gesperrt and klasse == ("oeffentlich" if projekt else None)
    assert all(x in liste for x in (*OFFEN, *NAMEN)) and not any(x in liste for x in (*EINZELHEITEN, *GEHEIM))
    assert "- Planung\n" in liste and "- Aufgabe-intern\n" in liste and "- Kachel Kachel-intern\n" in liste
    assert liste.count("- Vertraulich, ohne Namen: 1") == 5 and "Wetter, 1 vertraulich]" in liste
    assert "interne Einträge nur mit Namen und vertrauliche nur als Anzahl" in liste


@pytest.mark.parametrize("args", LISTE)
def test_liste_im_internen_chat_ist_voll_bis_auf_vertrauliches(args):
    text, klasse, gesperrt = _info(args, project_id="intern")
    liste = text.split("# Bestand", 1)[1]
    assert gesperrt and klasse == "intern"   # nicht vertraulich: Die Liste hebt die Klasse nie
    assert all(x in liste for x in (*OFFEN, *NAMEN, *EINZELHEITEN)) and not any(x in liste for x in GEHEIM)
    assert "nur als Anzahl" in liste and "nur mit Namen" not in liste


def test_liste_im_vertraulichen_chat_ist_vollstaendig():
    text, klasse, _gesperrt_ = _info({}, project_id="geheim")
    assert klasse == "vertraulich" and "Beschreibung-geheim" in text and "Personalakte" in text and "Hier fehlen" not in text


@pytest.mark.parametrize("policy", [False, None])
@pytest.mark.parametrize("args", LISTE[:2])
def test_liste_ohne_policy_unveraendert(policy, args):
    text, klasse, gesperrt = _info(args, policy=policy)
    meta = {**BESTAND, "chats": {}}
    assert text.endswith(MISC.selfdoc.overview(meta)) and (klasse, gesperrt) == (None, False)
    assert "Beschreibung-geheim" in text and "Hier fehlen" not in text and "Vertraulich, ohne" not in text


def test_kachel_mit_vertraulichen_daten_oder_gelockert():
    text = _info({}, satz={"klasse": "vertraulich"})[0]   # Daten aus einem vertraulichen Chat: Der Name kann von dort stammen
    assert "Kachel-offen" not in text and "Vertraulich, ohne Namen: 3 (Kacheln)" in text
    sicht = QK.Sicht({}, BESTAND, None, "u1", {("u1", "k"): None})
    assert sicht.kachel({"id": "k"}) == "voll" and sicht.kachel({"id": "unbekannt"}) == "name"


@pytest.mark.parametrize(("name", "klasse"), [("Webseite", "oeffentlich"), ("Planung", "intern"), ("Personal", "vertraulich"),
                                              ("Pers", "vertraulich")])
def test_einzelheiten_nehmen_die_klasse_des_eintrags(name, klasse):
    text, danach, gesperrt = _info({"teil": "projekt", "name": name})
    assert "Anweisung-" in text and danach == klasse and gesperrt == (klasse != "oeffentlich")
    # auch ein öffentlicher Eintrag nennt einen vertraulichen Zugang nicht beim Namen
    assert ("Personalakte" in text) == (klasse == "vertraulich") and "Wetter" in text


def test_einzelheiten_einer_aufgabe_und_eines_skills():
    assert _info({"teil": "aufgabe", "name": "Aufgabe-geheim"})[1:] == ("vertraulich", True)
    text, klasse, gesperrt = _info({"teil": "skill", "name": "Skill-frei"})
    assert "Personalakte" not in text and (klasse, gesperrt) == (None, False)


def test_teilaufgabe_sieht_die_liste_mit_der_klasse_des_hauptchats():
    haupt, sub = _chat("c1"), _chat("c2", kind="sub", parent_id="c1", root_id="c1")
    DL.klasse_merken(haupt, "intern", DL.Q_HA, "", 1.0)
    st = _Store(haupt, sub)
    ctx = _ctx(_manager(st), st, sub)
    assert _run(KG.sicht(ctx)).chat_klasse == "intern"

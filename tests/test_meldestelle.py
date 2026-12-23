"""Meldestelle (ADR-0029): Was nach außen geht, wann, und dass nichts doppelt kommt oder verloren geht – ohne Home Assistant."""
from __future__ import annotations

import ast
import asyncio
import json
import pathlib
import re
import smtplib
import ssl
from datetime import datetime, timedelta, timezone

import pytest

from _lm import load

MS = load("meldestelle")
MK = load("meldekanaele")
AW = load("anbieterwacht")
MB = load("mailbox")
I18N = load("i18n")

BASE = pathlib.Path(__file__).resolve().parents[1] / "custom_components" / "llmitmir"
BASIS = "https://ha.example.org/llmitmir"
LINK = BASIS + "/admin/meldungen"
GIFT = ["Petra Beispiel", "Projekt Falke", "geheim-modell-7b", "HTTP 401: invalid key sk-xyz", "petra@example.org"]
ZEIT = timezone(timedelta(hours=1))


class Kanal:
    name = "attrappe"

    def __init__(self, personen=("a", "b")):
        self.an, self.personen, self.post, self.fehler, self.versuche = True, set(personen), [], None, 0

    def aktiv(self):
        return self.an

    async def ziele(self, personen):
        return {p.id: f"ziel-{p.id}" for p in personen if p.id in self.personen}

    async def senden(self, ziel, nachricht):
        self.versuche += 1
        if self.fehler:
            f = self.fehler(ziel) if callable(self.fehler) else self.fehler
            if f:
                raise f
        self.post.append((ziel, nachricht))


class Welt:
    """Meldestelle mit Uhr und „Platte“; ``neustart()`` lädt den zuletzt geschriebenen Stand in eine neue Meldestelle."""

    def __init__(self, kanal=None, uhr=datetime(2026, 12, 23, 10, 0, tzinfo=ZEIT)):
        self.uhr, self.kanal, self.platte = uhr, kanal or Kanal(), None
        self.cfg = {"meldestelle": {"basis": BASIS, "uhrzeit": "08:00"}}
        self.admins = [MS.Person("a", "de"), MS.Person("b", "en")]
        self.neustart()

    def neustart(self):
        async def speichern():
            self.platte = json.dumps(self.s.stand)

        async def admins():
            return self.admins

        self.s = MS.Meldestelle(speichern=speichern, einstellungen=lambda: MS.einstellungen(self.cfg), admins=admins,
                                jetzt=lambda: self.uhr, kanaele=[self.kanal])
        self.s.laden(json.loads(self.platte) if self.platte else None)

    def melden(self, art, schluessel="main", angaben=()):
        asyncio.run(self.s.melden(art, schluessel, angaben))

    def lauf(self, **vor):
        self.uhr += timedelta(**vor)
        asyncio.run(self.s.versenden())
        post, self.kanal.post = self.kanal.post, []
        return post


# --- Nach außen geht nur fester Text und Link ---------------------------------------------------------------------------

@pytest.mark.parametrize("sprache", ["de", "en"])
@pytest.mark.parametrize("art", list(MS.ARTEN))
def test_nach_aussen_nur_fester_text_und_link(art, sprache):
    """Für jede Meldungsart, durch den ganzen Weg bis zur fertigen E-Mail – mit heiklen Angaben in der Meldung."""
    post = []
    cfg = {"meldestelle": {"basis": BASIS, "uhrzeit": "08:00", "empfaenger": {"a": "admin@example.org"},
                           "email": {"an": True, "host": "mail.example.org", "absender": "bot@example.org"}}}

    async def direkt(f, *args):
        return f(*args)

    w = Welt()
    w.cfg, w.admins = cfg, [MS.Person("a", sprache)]
    w.kanal = MK.EmailKanal(lambda: MS.einstellungen(w.cfg), direkt, lambda *a: post.append(a[3]) or {})
    w.neustart()
    for schluessel in GIFT:
        w.melden(art, schluessel, GIFT)
    asyncio.run(w.s.versenden())
    w.uhr += timedelta(days=1)
    asyncio.run(w.s.versenden())
    assert len(post) == 1
    msg = post[0]
    a = MS.ARTEN[art]
    assert msg["Subject"] == I18N.t(MS.BETREFF_EILIG if a.eilig else MS.BETREFF, sprache)
    assert msg.get_content().split("\n") == [I18N.t(a.aussen, sprache), "", I18N.t(MS.FUSS, sprache), LINK, ""]
    assert set(msg.keys()) == {"From", "To", "Subject", "Date", "Message-ID", "Content-Type", "Content-Transfer-Encoding",
                               "MIME-Version", "Auto-Submitted"}
    assert (msg["From"], msg["To"]) == ("LLMitMir <bot@example.org>", "admin@example.org")
    alles = "\n".join([*(str(v) for v in msg.values()), msg.get_content()])
    assert not [g for g in [*GIFT, *w.s.stand["meldungen"][0]["id"].split()] if g in alles]


def test_texte_sind_fest_uebersetzt_und_ohne_platzhalter():
    for text in [MS.BETREFF, MS.BETREFF_EILIG, MS.FUSS, MS.TEST_BETREFF, MS.TEST_TEXT,
                 *(t for a in MS.ARTEN.values() for t in (a.aussen, a.titel))]:
        en = I18N.t(text, "en")
        assert en != text and not re.search(r"[{}äöüß]", en) and not re.search(r"[{}]", text), text
    for k, a in MS.ARTEN.items():
        assert k == a.kennung


def test_ein_kanal_bekommt_nie_eine_meldung_zu_sehen():
    """Die Nachricht entsteht nur aus Kennungen: ``nachricht`` hat keinen Parameter für Angaben, und ``senden`` wird nur
    mit ihrem Ergebnis aufgerufen."""
    baum = ast.parse((BASE / "meldestelle.py").read_text(encoding="utf-8"))
    f = next(n for n in baum.body if isinstance(n, ast.FunctionDef) and n.name == "nachricht")
    assert [a.arg for a in f.args.args] == ["arten", "eilig", "sprache", "basis", "kennung"]
    aufrufe = [n for n in ast.walk(baum) if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "senden"]
    assert [[ast.unparse(a) for a in n.args] for n in aufrufe] == [["ziel", "n"]]
    felder = {x.target.id for n in baum.body if isinstance(n, ast.ClassDef) and n.name == "Nachricht" for x in n.body
              if isinstance(x, ast.AnnAssign)}
    assert felder == {"betreff", "text", "fuss", "link", "kennung"}


def test_kern_braucht_kein_home_assistant():
    for datei in ("meldestelle.py", "anbieterwacht.py", "mailbox.py"):
        assert "homeassistant" not in (BASE / datei).read_text(encoding="utf-8"), datei


def test_kennung_der_nachricht_verraet_nichts():
    w = Welt()
    w.melden("anbieter_abgelehnt")
    (_, n), (_, m) = w.lauf()
    assert re.fullmatch(r"[0-9a-f]{32}", n.kennung) and n.kennung != m.kennung


# --- Zeitpunkt ----------------------------------------------------------------------------------------------------------

def test_eiliges_sofort_der_rest_gesammelt_zur_uhrzeit():
    w = Welt()
    w.melden("neues_modell", angaben=["m1"])
    assert w.lauf() == []
    w.melden("anbieter_abgelehnt")
    post = w.lauf()
    assert [z for z, _ in post] == ["ziel-a", "ziel-b"]
    assert all("Modell" not in n.text and "model" not in n.text for _, n in post)
    assert w.lauf(hours=21, minutes=59) == []            # 07:59
    post = w.lauf(minutes=1)
    assert [n.text for _, n in post] == ["Ein neues Modell ist verfügbar. Bitte prüfen.", I18N.t(MS.ARTEN["neues_modell"].aussen, "en")]
    assert w.lauf(minutes=1) == w.lauf(days=1) == []     # danach nichts mehr


def test_eilige_nachrichten_hoechstens_alle_viertelstunde():
    w = Welt()
    w.melden("anbieter_abgelehnt", "p0")
    assert len(w.lauf()) == 2
    for i in range(1, 30):
        w.melden("anbieter_abgelehnt", f"p{i}")
        assert w.lauf(seconds=20) == []
    assert len(w.lauf(minutes=6)) == 2                   # eine Nachricht je Person für alle 29


def test_gleiches_wird_zusammengefasst():
    w = Welt()
    for i in range(3):
        w.melden("neues_modell", angaben=[f"m{i}", "m0"])
    m, = w.s.ansicht()
    assert (m["anzahl"], m["angaben"]) == (3, ["m0", "m1", "m2"])
    w.melden("neues_modell", angaben=[f"n{i}" for i in range(200)])
    m, = w.s.ansicht()
    assert len(m["angaben"]) == MS.ANGABEN_MAX and m["mehr"] == 203 - MS.ANGABEN_MAX


def test_viele_verschiedene_laufen_in_eine_gemeinsame():
    w = Welt()
    for i in range(MS.OFFEN_JE_ART + 20):
        w.melden("neues_modell", f"s{i}", [f"m{i}"])
    assert len(w.s.offene()) == MS.OFFEN_JE_ART + 1
    letzte = next(m for m in w.s.offene() if m["schluessel"] == MS.WEITERE)
    assert letzte["angaben"][-1] == f"m{MS.OFFEN_JE_ART + 19}"


def test_offene_sammelmeldung_kommt_nur_mit_neuem_inhalt_wieder():
    w = Welt()
    w.melden("neues_modell", angaben=["m1"])
    w.lauf()                                             # beide Personen bekannt, heutige Sammelzeit vorbei
    assert len(w.lauf(days=1)) == 2
    w.melden("neues_modell", angaben=["m1"])
    assert w.lauf(days=1) == []
    w.melden("neues_modell", angaben=["m2"])
    assert len(w.lauf(days=1)) == 2


def test_behoben_und_wieder_da_ohne_flut():
    w = Welt()
    w.melden("anbieter_nicht_erreichbar")
    assert len(w.lauf()) == 2
    asyncio.run(w.s.behoben(AW.ARTEN, "main"))
    assert w.s.kurz()["offen"] == 1                      # bleibt, bis ein Admin sie abhakt
    w.melden("anbieter_nicht_erreichbar")
    assert w.lauf(hours=1) == []                         # flattert: keine zweite Nachricht
    asyncio.run(w.s.behoben(AW.ARTEN, "main"))
    w.uhr += timedelta(hours=6)
    w.melden("anbieter_nicht_erreichbar")
    assert len(w.lauf()) == 2


def test_behobenes_und_erledigtes_geht_nicht_mehr_hinaus():
    w = Welt()
    w.melden("neues_modell", angaben=["m1"])
    w.lauf()
    asyncio.run(w.s.erledigen(w.s.offene()[0]["id"], "a"))
    w.melden("anbieter_nicht_erreichbar")
    asyncio.run(w.s.behoben(AW.ARTEN, "main"))
    assert w.lauf() == w.lauf(days=1) == []


# --- Neustart -----------------------------------------------------------------------------------------------------------

def test_neustart_verschickt_nichts_doppelt_und_verliert_nichts():
    w = Welt()
    w.melden("neues_modell", angaben=["m1"])
    w.melden("anbieter_abgelehnt")
    w.neustart()                                         # vor dem Versand
    assert len(w.lauf()) == 2
    w.neustart()
    assert w.lauf(minutes=30) == []
    w.uhr += timedelta(hours=30)                         # zur Sammelzeit war LLMitMir aus
    w.neustart()
    assert len(w.lauf()) == 2
    w.neustart()
    assert w.lauf(minutes=1) == []


def test_abbruch_zwischen_zwei_personen():
    w = Welt()
    w.melden("anbieter_abgelehnt")

    async def abbruch(ziel, n, orig=w.kanal.senden):
        if ziel == "ziel-b":
            raise asyncio.CancelledError
        await orig(ziel, n)

    w.kanal.senden, orig = abbruch, w.kanal.senden
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(w.s.versenden())
    w.kanal.senden = orig
    assert [z for z, _ in w.kanal.post] == ["ziel-a"]
    w.kanal.post = []
    w.neustart()
    assert [z for z, _ in w.lauf()] == ["ziel-b"]


def test_abbruch_vor_dem_speichern_behaelt_die_kennung():
    """Bricht LLMitMir genau zwischen Versand und Speichern ab, kommt dieselbe Nachricht mit derselben Kennung."""
    w = Welt(Kanal(["a"]))
    w.melden("anbieter_abgelehnt")
    w.lauf(minutes=0)
    w.neustart()
    alt = json.loads(w.platte)
    alt["meldungen"][0]["raus"], alt["versand"] = {}, {}
    w.platte = json.dumps(alt)
    w.neustart()
    eins, = w.lauf()
    w.platte = json.dumps(alt)
    w.neustart()
    zwei, = w.lauf(minutes=5)
    assert eins == zwei


def test_neuer_inhalt_waehrend_des_versands_geht_nicht_verloren():
    w = Welt(Kanal(["a"]))
    w.melden("neues_modell", angaben=["m1"])
    w.lauf()

    async def langsam(ziel, n, orig=w.kanal.senden):
        await orig(ziel, n)
        await w.s.melden("neues_modell", "main", ["m2"])

    w.kanal.senden, orig = langsam, w.kanal.senden
    assert len(w.lauf(days=1)) == 1
    w.kanal.senden = orig
    assert w.lauf(minutes=1) == []
    assert len(w.lauf(days=1)) == 1


def test_gleichzeitige_laeufe_verschicken_einmal():
    w = Welt(Kanal(["a"]))
    w.melden("anbieter_abgelehnt")

    async def beide():
        await asyncio.gather(w.s.versenden(), w.s.versenden())

    asyncio.run(beide())
    assert len(w.kanal.post) == 1


def test_beschaedigter_stand_und_unbekannte_art():
    for roh in (None, [], "x", {"meldungen": [None, {}, {"id": "1"}], "versand": {"email": 3}}):
        assert MS.stand_laden(roh)["meldungen"] == []
    w = Welt()
    w.s.laden({"meldungen": [{"id": "1", "art": "aus_der_zukunft", "angaben": GIFT}]})
    assert w.s.kurz()["offen"] == 0 and w.lauf() == w.lauf(days=1) == []
    assert w.s.stand["meldungen"]                        # bleibt für die neuere Version liegen


# --- Fehler des Versands ------------------------------------------------------------------------------------------------

def test_fehler_begrenzt_wiederholt_dann_ruhe_bis_zur_sammelzeit():
    w = Welt()
    w.kanal.fehler = MS.VersandFehler("verbindung")
    w.melden("anbieter_abgelehnt")
    ende = w.uhr + timedelta(hours=21, minutes=30)       # bis 07:30
    while w.uhr < ende:
        assert w.lauf(minutes=1) == []
    assert w.kanal.versuche == len(MS.WARTEN) + 1        # Kanalfehler: nur die erste Person wird versucht
    s, = w.s.stoerungen()
    assert (s["code"], s["personen"], s["ruht"]) == ("verbindung", 2, True) and w.s.kurz()["stoerung"]
    assert len(w.s.offene()) == 1                        # der Fehler selbst ist keine Meldung: keine Schleife
    w.melden("anbieter_nicht_erreichbar")
    w.neustart()                                         # Neustart setzt die Ruhe nicht zurück
    assert w.lauf() == [] and w.kanal.versuche == len(MS.WARTEN) + 1
    w.kanal.fehler = None
    post = w.lauf(minutes=30)
    assert len(post) == 2 and post[0][1].text.count("\n") == 1   # beide Meldungen in einer Nachricht
    assert w.s.stoerungen() == []


def test_dauerausfall_bleibt_begrenzt():
    w = Welt(Kanal(["a"]))
    w.kanal.fehler = MS.VersandFehler("anmeldung")
    w.melden("anbieter_abgelehnt")
    for _ in range(3 * 24 * 60):
        w.lauf(minutes=1)
    assert w.kanal.versuche <= 4 * (len(MS.WARTEN) + 1)


def test_falsche_adresse_haelt_die_anderen_nicht_auf():
    w = Welt()
    w.kanal.fehler = lambda ziel: MS.VersandFehler("empfaenger", alle=False) if ziel == "ziel-a" else None
    w.melden("anbieter_abgelehnt")
    assert [z for z, _ in w.lauf()] == ["ziel-b"]
    w.kanal.fehler = None
    assert [z for z, _ in w.lauf(minutes=1)] == ["ziel-a"]


def test_stoerung_verschwindet_wenn_nichts_mehr_zu_senden_ist():
    w = Welt()
    w.kanal.fehler = MS.VersandFehler("verbindung")
    w.melden("anbieter_abgelehnt")
    w.lauf()
    asyncio.run(w.s.erledigen(w.s.offene()[0]["id"], "a"))
    w.lauf(minutes=2)
    assert w.s.kurz() == {"offen": 0, "stoerung": False}


def test_ein_kaputter_kanal_haelt_den_anderen_nicht_auf():
    w = Welt()
    kaputt = Kanal()
    kaputt.name = "kaputt"

    async def ziele(_p):
        raise RuntimeError("weg")

    kaputt.ziele = ziele
    w.s.kanaele.insert(0, kaputt)
    w.melden("anbieter_abgelehnt")
    assert len(w.lauf()) == 2


def test_log_nennt_weder_adresse_noch_fehlertext(caplog):
    w = Welt()
    w.kanal.fehler = RuntimeError("petra@example.org Servertext")
    w.melden("anbieter_abgelehnt", angaben=GIFT)
    w.lauf()
    assert caplog.text and not [g for g in [*GIFT, "Servertext"] if g in caplog.text]
    assert "Servertext" not in w.platte and w.s.stoerungen()[0]["code"] == "unbekannt"


# --- Personen -----------------------------------------------------------------------------------------------------------

def test_kein_admin_mehr_bekommt_nichts():
    w = Welt()
    w.melden("anbieter_abgelehnt")
    w.admins = w.admins[1:]
    assert [z for z, _ in w.lauf()] == ["ziel-b"]


def test_ausgeschaltet_bleibt_die_meldung_im_panel_und_geht_spaeter_hinaus():
    w = Welt()
    w.kanal.an = False
    w.melden("anbieter_abgelehnt")
    assert w.lauf(days=2) == [] and w.s.kurz()["offen"] == 1
    w.kanal.an = True
    assert len(w.lauf()) == 2


def test_erledigen_gilt_fuer_alle_und_laesst_sich_zuruecknehmen():
    w = Welt()
    w.melden("neues_modell")
    mid = w.s.offene()[0]["id"]
    asyncio.run(w.s.erledigen(mid, "a"))
    assert w.s.kurz()["offen"] == 0 and w.s.ansicht()[0]["erledigt_von"] == "a"
    asyncio.run(w.s.erledigen(mid, "b", False))
    assert w.s.kurz()["offen"] == 1
    asyncio.run(w.s.erledigen(mid, "a"))
    w.melden("neues_modell")                             # wieder etwas Neues: eine neue Meldung
    assert w.s.kurz()["offen"] == 1 and len(w.s.ansicht()) == 2
    with pytest.raises(ValueError, match="neuere"):
        asyncio.run(w.s.erledigen(mid, "a", False))
    with pytest.raises(ValueError):
        asyncio.run(w.s.erledigen("gibt-es-nicht", "a"))
    w.uhr += timedelta(days=MS.ERLEDIGT_TAGE + 1)
    w.melden("neues_modell")
    assert mid not in [m["id"] for m in w.s.ansicht()]


def test_unbekannte_art_ist_ein_programmierfehler():
    with pytest.raises(ValueError):
        Welt().melden("gibt_es_nicht")


def test_alle_aufrufe_im_code_nennen_bekannte_arten():
    for p in BASE.rglob("*.py"):
        for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "melden" and isinstance(n.args[0], ast.Constant):
                assert n.args[0].value in MS.ARTEN, (p.name, n.lineno)
    assert set(AW.ARTEN) <= set(MS.ARTEN)


def test_testnachricht_hebt_die_stoerung_auf():
    w = Welt()
    w.kanal.fehler = MS.VersandFehler("anmeldung")
    w.melden("anbieter_abgelehnt")
    w.lauf()
    assert asyncio.run(w.s.testen("attrappe", w.admins[0])) == {"ok": False, "code": "anmeldung"}
    w.kanal.fehler = None
    assert asyncio.run(w.s.testen("attrappe", w.admins[0])) == {"ok": True, "code": ""}
    (_, n), = w.kanal.post
    assert (n.betreff, n.text, n.link) == (MS.TEST_BETREFF, MS.TEST_TEXT, LINK)
    w.kanal.post = []
    assert len(w.lauf()) == 2                            # die wartende Meldung geht jetzt gleich hinaus
    with pytest.raises(ValueError):
        asyncio.run(w.s.testen("attrappe", MS.Person("fremd")))


# --- Einstellungen ------------------------------------------------------------------------------------------------------

def _neu(email=None, **mehr):
    return {"email": {"an": True, "host": "mail.example.org", "port": 587, "verschluesselung": "starttls",
                      "absender": "bot@example.org", "benutzer": "bot", "passwort": "pw", **(email or {})},
            "push": False, "basis": BASIS, "uhrzeit": "08:00", "empfaenger": {"a": "admin@example.org"}, **mehr}


def _pruefen(neu, alt=None):
    return MS.einstellungen_pruefen(neu, alt or MS.standard(), ["a", "b"])


def test_standard_ist_aus():
    e = MS.einstellungen({})
    assert not e["email"]["an"] and not e["push"]
    assert MS.einstellungen({"meldestelle": "kaputt"}) == MS.standard()


def test_passwort_nie_in_ansicht_und_protokoll():
    alt = _pruefen(_neu())
    assert "pw" not in json.dumps(MS.einstellungen_ansicht({"meldestelle": alt})) and alt["email"]["passwort"] == "pw"
    neu = _pruefen(_neu({"passwort": "anderes"}, uhrzeit="09:30"), alt)
    assert MS.geaenderte_felder(alt, neu) == ["email.passwort", "uhrzeit"]
    assert _pruefen(_neu({"passwort": MS.MASK}), alt) == alt


@pytest.mark.parametrize("feld", [{"host": "boese.example.net"}, {"port": 25}, {"benutzer": "x"}, {"verschluesselung": "tls"}])
def test_gespeichertes_passwort_geht_nie_an_einen_anderen_server(feld):
    alt = _pruefen(_neu())
    with pytest.raises(ValueError, match="Passwort neu"):
        _pruefen(_neu({"passwort": MS.MASK, **feld}), alt)
    assert _pruefen(_neu({"passwort": "neu", **feld}), alt)["email"]["passwort"] == "neu"


@pytest.mark.parametrize("neu", [
    _neu({"host": "https://mail.example.org"}), _neu({"host": "mail.example.org:25"}), _neu({"host": "a\r\nb"}),
    _neu({"port": 0}), _neu({"port": "x"}), _neu({"port": 70000}), _neu({"verschluesselung": "egal"}),
    _neu({"verschluesselung": "keine"}), _neu({"absender": "kein-at"}), _neu({"absender": "a@b.de\nBcc: x@y.de"}),
    _neu({"absender": "admin@example.org"}), _neu({"host": ""}), _neu({"absender": ""}), _neu({"passwort": ""}),
    _neu(basis=""), _neu(basis="javascript:alert(1)"), _neu(basis="https://u:p@x.de"), _neu(basis="https://x.de/?a=1"),
    _neu(basis="https://x.de/#a"), _neu(uhrzeit="24:00"), _neu(uhrzeit="8"), _neu(empfaenger={}),
    _neu(empfaenger={"a": "x@y.de, z@y.de"}), _neu(empfaenger={"fremd": "x@y.de"}), None, {"email": 1}])
def test_unbrauchbares_wird_abgelehnt(neu):
    with pytest.raises(ValueError):
        _pruefen(neu)


def test_unvollstaendig_geht_nur_ausgeschaltet():
    e = _pruefen(_neu({"an": False, "host": "", "absender": "", "benutzer": "", "passwort": ""}, basis="", empfaenger={}))
    assert e["email"]["an"] is False
    ohne = _pruefen(_neu({"verschluesselung": "keine", "benutzer": "", "passwort": "rest"}))
    assert ohne["email"]["passwort"] == ""


# --- E-Mail -------------------------------------------------------------------------------------------------------------

class Smtp:
    def __init__(self):
        self.ablauf = []

    def starttls(self, context=None):
        assert context.verify_mode == ssl.CERT_REQUIRED
        self.ablauf.append("starttls")

    def login(self, user, password):
        self.ablauf.append("login")

    def send_message(self, msg):
        self.ablauf.append("senden")
        return {}

    def quit(self):
        self.ablauf.append("quit")


@pytest.mark.parametrize("modus,benutzer,ablauf", [
    ("starttls", "bot", ["starttls", "login", "senden", "quit"]), ("starttls", "", ["starttls", "senden", "quit"]),
    ("tls", "bot", ["login", "senden", "quit"]), ("keine", "", ["senden", "quit"]), ("", "bot", ["login", "senden", "quit"])])
def test_verschluesselung_vor_der_anmeldung(modus, benutzer, ablauf):
    s = Smtp()
    MB.smtp_send("mail.example.org:2525", benutzer, "pw", MB.build_message("a@b.de", "c@d.de", "x", "y"),
                 lambda h, p: s if (h, p) == ("mail.example.org", 2525) else None, modus)
    assert s.ablauf == ablauf


@pytest.mark.parametrize("fehler,code,alle", [
    (smtplib.SMTPRecipientsRefused({"x@y.de": (550, b"weg")}), "empfaenger", False),
    (smtplib.SMTPSenderRefused(550, b"nein", "x@y.de"), "absender", True),
    (smtplib.SMTPAuthenticationError(535, b"nein"), "anmeldung", True),
    (smtplib.SMTPNotSupportedError("kein STARTTLS"), "verschluesselung", True),
    (ssl.SSLCertVerificationError("abgelaufen"), "zertifikat", True), (ssl.SSLError("tls"), "verschluesselung", True),
    (smtplib.SMTPServerDisconnected("weg"), "verbindung", True), (smtplib.SMTPDataError(554, b"voll"), "server", True),
    (TimeoutError("zu langsam"), "verbindung", True), (KeyError("x"), "unbekannt", True)])
def test_fehler_werden_zu_festen_woertern(fehler, code, alle):
    f = MK.fehler_code(fehler)
    assert (f.code, f.alle, str(f)) == (code, alle, code)


# --- Schwelle für Anbieter ----------------------------------------------------------------------------------------------

def test_anbieter_erst_nach_schwelle_und_nur_einmal():
    w = AW.Wacht()
    was = [w.beobachten("main", AW.ABGELEHNT, t * 180) for t in range(10)]
    assert was == [None] * 4 + [AW.ABGELEHNT] + [None] * 5
    assert w.abstand("main") == AW.NACHSEHEN_GEMELDET
    assert w.beobachten("main", AW.OK, 2000) == AW.OK and w.abstand("main") is None


def test_kurze_stoerung_viele_versuche_und_limits_melden_nichts():
    w = AW.Wacht()
    assert not any(w.beobachten("main", AW.NICHT_ERREICHBAR, t) for t in range(300))      # viele Versuche, kurze Zeit
    w.beobachten("main", AW.OK, 301)
    assert w.beobachten("main", AW.NICHT_ERREICHBAR, 900) is None                         # beginnt von vorn
    assert w.beobachten("main", AW.ABGELEHNT, 5000) is None                               # anderer Befund: neue Serie
    assert [AW.befund(s) for s in (0, 401, 402, 403, 404, 429, 500)] == [
        AW.NICHT_ERREICHBAR, *[AW.ABGELEHNT] * 3, AW.NICHT_ERREICHBAR, None, AW.NICHT_ERREICHBAR]
    assert w.beobachten("main", None, 9000) is None

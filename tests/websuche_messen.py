#!/usr/bin/env python3
"""Suchqualität der Websuche messen: Testsatz gegen eine SearXNG-Instanz, Vorher/Nachher der Hilfen aus websearch.py.

Selbst nur Standardbibliothek; dazu kommt, was websearch.py importiert (im Container von Home Assistant vorhanden). Läuft
im Repo und auf einem Server (etwa im Container von Home Assistant, der SearXNG im Docker-Netz erreicht). Ändert nichts, schickt nur Suchanfragen – schonend: jede Suchtext-Variante höchstens einmal je
Engine, keine Wiederholung bei Fehlern, mindestens 3 Sekunden Pause zwischen zwei Anfragen.

Ablauf:
  1. Abfragen: je Frage des Testsatzes (tests/fixtures/websuche_testsatz.json) die ganze Frage, die von
     websearch.clean_query bereinigte Frage und die Stichwörter, je Engine einzeln. Mit --bereiche zusätzlich die
     Fach-Engines für Fragen mit „bereich“. Die Rohtreffer gehen in eine JSON-Datei.
  2. Auswerten (auch später ohne Netz, --auswerten DATEI): Anteil passender Treffer in den Top 5, ob überhaupt einer
     passt, Treffer ohne jeden Bezug zur Frage und leere Antworten – je Variante und Engine.

Aufruf:
  python3 tests/websuche_messen.py --url http://127.0.0.1:8890 --engines bing,yahoo --bereiche
  python3 tests/websuche_messen.py --url http://searxng:8080 --engines yahoo \\
      --websearch /config/custom_components/llmitmir/websearch.py --testsatz /config/websuche_testsatz.json
  python3 tests/websuche_messen.py --auswerten websuche-messung-20261223-1200.json
  python3 tests/websuche_messen.py ... --nur 3          # nur die ersten 3 Fragen (Probelauf)

Die Bewertung ist grob, aber nachprüfbar: Ein Treffer „passt“, wenn aus jeder Gruppe von „passt“ ein Begriff in
Titel, Auszug oder Adresse steht. Mehrere Engines werden für die Auswertung reißverschlussartig zusammengelegt
(Position für Position, gleiche Adressen nur einmal) – SearXNG gewichtet beim echten Zusammenführen etwas anders.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HIER = os.path.dirname(os.path.abspath(__file__))
STANDARD_WS = os.path.join(HIER, "..", "custom_components", "llmitmir", "websearch.py")
STANDARD_SATZ = os.path.join(HIER, "fixtures", "websuche_testsatz.json")
MIN_PAUSE = 3.0
TOP = 5
UA = "LLMitMir-Suchmessung"


def lade_websearch(pfad: str):
    spec = importlib.util.spec_from_file_location("websearch_messung", pfad)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ------------------------------------------------------------------------------------------- Abfragen
class Abfrager:
    def __init__(self, url: str, pause: float, timeout: float = 20.0):
        self.url, self.pause, self.timeout = url.rstrip("/"), max(MIN_PAUSE, pause), timeout
        self._letzte = 0.0
        self.anzahl = 0

    def suche(self, q: str, engines: list[str], sprache: str) -> dict:
        warten = self._letzte + self.pause - time.monotonic()
        if warten > 0:
            time.sleep(warten)
        params = {"q": q, "format": "json", "language": sprache, "engines": ",".join(engines)}
        req = urllib.request.Request(self.url + "/search?" + urllib.parse.urlencode(params), headers={"User-Agent": UA})
        t0 = time.monotonic()
        self.anzahl += 1
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                d = json.loads(r.read().decode("utf-8", "replace"))
        except (urllib.error.URLError, OSError, ValueError) as e:
            return {"fehler": str(e)[:200], "dauer": round(time.monotonic() - t0, 2), "treffer": []}
        finally:
            self._letzte = time.monotonic()
        treffer = [{"titel": str(x.get("title") or ""), "url": str(x.get("url") or ""),
                    "auszug": str(x.get("content") or "")[:400]} for x in (d.get("results") or [])[:20] if x.get("url")]
        aus = {str(u[0]): str(u[1]) if len(u) > 1 else "" for u in (d.get("unresponsive_engines") or []) if u}
        return {"treffer": treffer, "ausgefallen": aus, "dauer": round(time.monotonic() - t0, 2)}


def abfragen(ws, satz: dict, url: str, engines: list[str], bereiche: dict[str, list[str]], pause: float,
             nur: int = 0) -> dict:
    ab = Abfrager(url, pause)
    fragen = satz["fragen"][:nur] if nur else satz["fragen"]
    lauf = {"zeit": time.strftime("%Y-%m-%d %H:%M"), "engines": engines, "bereiche": bereiche, "fragen": {}}
    gesamt = sum(len(engines) * 3 + (2 * len(bereiche.get(f.get("bereich"), [])) if f.get("bereich") else 0)
                 for f in fragen)
    print(f"Etwa {gesamt} Anfragen, mindestens {ab.pause:.0f} s Pause: rund {gesamt * (ab.pause + 0.7) / 60:.0f} Minuten.",
          file=sys.stderr)
    for f in fragen:
        bereinigt, _geaendert = ws.clean_query(f["frage"])
        formen = {"frage": f["frage"], "bereinigt": bereinigt, "stichworte": f["stichworte"]}
        roh: dict = {}
        schon: dict = {}
        for e in engines:
            for form, text in formen.items():
                key = (e, text)
                if key in schon:  # gleicher Suchtext → nicht noch einmal fragen
                    roh[f"{form}|{e}"] = schon[key]
                    continue
                schon[key] = roh[f"{form}|{e}"] = ab.suche(text, [e], f["sprache"])
                n = len(roh[f"{form}|{e}"]["treffer"])
                print(f"  {f['id']:<22} {form:<10} {e:<16} {n:>2} Treffer {roh[f'{form}|{e}'].get('fehler', '')}",
                      file=sys.stderr)
        for e in bereiche.get(f.get("bereich") or "", []):
            for form in ("bereinigt", "stichworte"):
                text = formen[form]
                key = (e, text)
                if key not in schon:
                    schon[key] = ab.suche(text, [e], f["sprache"])
                roh[f"{form}|{e}"] = schon[key]
        lauf["fragen"][f["id"]] = {"formen": formen, "roh": roh}
    lauf["anfragen"] = ab.anzahl
    return lauf


# ------------------------------------------------------------------------------------------- Auswerten
def _passt_begriff(begriff: str, text: str, ws) -> bool:
    b = ws.normalize(begriff)
    if len(b) < 4:
        return bool(re.search(rf"(?<![a-z0-9]){re.escape(b)}(?![a-z0-9])", text))
    return b in text


def passt(treffer: dict, gruppen: list[list[str]], ws) -> bool:
    text = ws._hit_text(treffer)
    return all(any(_passt_begriff(b, text, ws) for b in g) for g in gruppen)


def ohne_bezug(treffer: dict, begriffe: list[str], ws) -> bool:
    return not ws.term_matches(begriffe, ws._hit_text(treffer))


def zusammenlegen(listen: list[list[dict]]) -> list[dict]:
    out, seen = [], set()
    for i in range(max((len(x) for x in listen), default=0)):
        for x in listen:
            if i < len(x) and x[i]["url"] not in seen:
                seen.add(x[i]["url"])
                out.append(x[i])
    return out


VARIANTEN = [  # (Name, Suchtext-Form, Relevanzfilter, Fach-Engines)
    ("A vorher: ganze Frage", "frage", False, False),
    ("B Frage bereinigt", "bereinigt", False, False),
    ("C bereinigt + Relevanzfilter", "bereinigt", True, False),
    ("D Stichwörter", "stichworte", False, False),
    ("E Stichwörter + Relevanzfilter", "stichworte", True, False),
    ("F bereinigt + Filter + Bereich", "bereinigt", True, True),
    ("G Stichwörter + Filter + Bereich", "stichworte", True, True),
]


def auswerten(ws, satz: dict, lauf: dict) -> dict:
    """Kennzahlen je Engine-Auswahl und Variante: p5 (Anteil passender in den Top 5), treffer5 (Anteil Fragen mit
    mindestens einem passenden in den Top 5), bezugslos (Treffer ohne jedes Wort der Frage in den Top 5, Summe),
    leer (Antworten ohne Treffer), fehler (Engine ausgefallen oder Anfrage gescheitert)."""
    engines = lauf["engines"]
    auswahl = [[e] for e in engines] + ([engines] if len(engines) > 1 else [])
    fragen = {f["id"]: f for f in satz["fragen"]}
    out: dict = {}
    for sel in auswahl:
        name = "+".join(sel)
        out[name] = {}
        for vname, form, filt, bereich in VARIANTEN:
            if bereich and not lauf.get("bereiche"):
                continue
            werte = {"p5": 0.0, "treffer5": 0, "bezugslos": 0, "leer": 0, "fehler": 0, "n": 0}
            je_frage = {}
            for fid, d in lauf["fragen"].items():
                f = fragen.get(fid)
                if not f:
                    continue
                listen, fehler = [], 0
                extra = lauf["bereiche"].get(f.get("bereich") or "", []) if bereich else []
                for e in sel + [x for x in extra if x not in sel]:
                    r = d["roh"].get(f"{form}|{e}")
                    if r is None:
                        continue
                    fehler += bool(r.get("fehler") or r.get("ausgefallen"))
                    listen.append(r["treffer"])
                hits = zusammenlegen(listen)
                if filt:
                    hits, _n = ws.rank_relevant(hits, d["formen"][form])
                top = hits[:TOP]
                begriffe = ws.query_terms(f["frage"] + " " + f["stichworte"])
                gut = sum(passt(h, f["passt"], ws) for h in top)
                werte["p5"] += gut / TOP
                werte["treffer5"] += gut > 0
                werte["bezugslos"] += sum(ohne_bezug(h, begriffe, ws) for h in top)
                werte["leer"] += not hits
                werte["fehler"] += fehler > 0
                werte["n"] += 1
                je_frage[fid] = gut
            n = werte["n"] or 1
            werte["p5"] = round(werte["p5"] / n, 3)
            werte["treffer5"] = round(werte["treffer5"] / n, 3)
            werte["je_frage"] = je_frage
            out[name][vname] = werte
    return out


def bericht(auswertung: dict, lauf: dict) -> str:
    zeilen = [f"Messung {lauf.get('zeit', '')}, {len(lauf['fragen'])} Fragen, {lauf.get('anfragen', '?')} Anfragen. "
              f"Top {TOP} je Antwort.", ""]
    for sel, varianten in auswertung.items():
        zeilen.append(f"Engines: {sel}")
        zeilen.append(f"  {'Variante':<34} {'P@5':>6} {'≥1 passt':>9} {'ohne Bezug':>11} {'leer':>5} {'Fehler':>7}")
        for vname, w in varianten.items():
            zeilen.append(f"  {vname:<34} {w['p5']:>6.2f} {w['treffer5']:>9.0%} {w['bezugslos']:>11} {w['leer']:>5} "
                          f"{w['fehler']:>7}")
        zeilen.append("")
    return "\n".join(zeilen)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--url", help="SearXNG, z. B. http://127.0.0.1:8890 oder http://searxng:8080")
    ap.add_argument("--engines", default="bing,yahoo", help="einzeln gemessene Engines, mit Komma")
    ap.add_argument("--bereiche", action="store_true", help="Fach-Engines für Fragen mit „bereich“ dazunehmen")
    ap.add_argument("--bereich-engines", default="",
                    help='eigene Fach-Engines als JSON, z. B. {"it": ["stackoverflow"]} (Standard: Vorschläge aus websearch.py)')
    ap.add_argument("--pause", type=float, default=MIN_PAUSE, help="Sekunden zwischen zwei Anfragen (mindestens 3)")
    ap.add_argument("--nur", type=int, default=0, help="nur die ersten N Fragen")
    ap.add_argument("--testsatz", default=STANDARD_SATZ)
    ap.add_argument("--websearch", default=STANDARD_WS, help="Pfad zu websearch.py (Bereinigung, Relevanzfilter)")
    ap.add_argument("--aus", default="", help="Datei für Rohtreffer und Auswertung (Standard: websuche-messung-<Zeit>.json)")
    ap.add_argument("--auswerten", default="", help="eine frühere Messung nur neu auswerten (ohne Netz)")
    a = ap.parse_args(argv)
    ws = lade_websearch(a.websearch)
    with open(a.testsatz, encoding="utf-8") as fh:
        satz = json.load(fh)
    if a.auswerten:
        with open(a.auswerten, encoding="utf-8") as fh:
            lauf = json.load(fh)["lauf"]
    else:
        if not a.url:
            ap.error("--url oder --auswerten angeben")
        bereiche = json.loads(a.bereich_engines) if a.bereich_engines else (ws.AREA_SUGGEST if a.bereiche else {})
        engines = [e.strip() for e in a.engines.split(",") if e.strip()]
        lauf = abfragen(ws, satz, a.url, engines, bereiche if a.bereiche else {}, a.pause, a.nur)
    ausw = auswerten(ws, satz, lauf)
    print(bericht(ausw, lauf))
    if not a.auswerten:
        ziel = a.aus or f"websuche-messung-{time.strftime('%Y%m%d-%H%M')}.json"
        with open(ziel, "w", encoding="utf-8") as fh:
            json.dump({"lauf": lauf, "auswertung": ausw}, fh, ensure_ascii=False, indent=1)
        print(f"Gespeichert: {ziel}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())

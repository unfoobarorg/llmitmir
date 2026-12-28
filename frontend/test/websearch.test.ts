// Websuche mit Recherchestufen: Engine-Listen lesen, Einstellung für admin/save, Zeile an der Werkzeugkarte, Test-Anzeige.
import { test } from "node:test";
import assert from "node:assert/strict";
import { enginesText, healthText, healthTitle, parseEngines, probeStatus, sameEngines, searchSection, stepSummary, stepTitle, withArea, withDefault, withEngines, withMax } from "../src/websearch";

const view = {
  provider: "searxng", searxng_url: "http://searxng:8080", depth_default: "normal", depth_max: "gruendlich", ddg_fallback: true,
  engines: { schnell: ["bing", "startpage"], normal: ["bing", "startpage", "yahoo"], gruendlich: ["bing", "startpage", "yahoo", "mojeek", "brave", "duckduckgo"] },
  engine_defaults: { schnell: ["bing", "startpage"], normal: ["bing", "startpage", "yahoo"], gruendlich: ["bing", "startpage", "yahoo", "mojeek", "brave", "duckduckgo"] },
  stages: ["schnell", "normal", "gruendlich"],
};

test("Engine-Namen aus dem Textfeld: klein, ohne Doppelte, ungültige entfallen", () => {
  assert.deepEqual(parseEngines("Bing, startpage\nbing; semantic scholar"), ["bing", "startpage", "semantic scholar"]);
  assert.deepEqual(parseEngines("  ,, !! , x".replace("!!", "a!b")), ["x"]);
  assert.deepEqual(parseEngines(""), []);
  assert.equal(parseEngines(Array.from({ length: 30 }, (_, i) => "e" + i).join(",")).length, 12);
});

test("Liste als Text und Vergleich", () => {
  assert.equal(enginesText(["bing", "yahoo"]), "bing, yahoo");
  assert.equal(enginesText(undefined), "");
  assert.ok(sameEngines(["a", "b"], ["a", "b"]) && !sameEngines(["a"], ["a", "b"]));
});

test("admin/save bekommt nur die speicherbaren Felder, nicht Vorgaben und Stufenliste", () => {
  const val = searchSection(view);
  assert.deepEqual(Object.keys(val).sort(), ["areas", "ddg_fallback", "depth_default", "depth_max", "engines", "provider", "query_clean", "relevance", "searxng_url"]);
  assert.equal(JSON.stringify(searchSection({ provider: "duckduckgo" })),
    JSON.stringify({ provider: "duckduckgo", ddg_fallback: true, engines: {}, query_clean: false, relevance: true, areas: {} }));
  assert.equal(searchSection({ query_clean: false, relevance: false }).relevance, false);
});

test("Fachbereich: Liste setzen, leer schaltet ihn aus", () => {
  const s = withArea({ areas: { wissen: ["wikipedia"] } }, "it", "StackOverflow, superuser");
  assert.deepEqual(s.areas, { wissen: ["wikipedia"], it: ["stackoverflow", "superuser"] });
  assert.deepEqual(withArea(s, "wissen", " , ").areas, { it: ["stackoverflow", "superuser"] });
});

test("Zustand der Engines: Text, Farbe und Tooltip", () => {
  assert.equal(healthText({ status: "gesperrt", pause_min: 28 }).kind, "err");
  assert.ok(healthText({ status: "gesperrt", pause_min: 28 }).text.includes("28"));
  assert.equal(healthText({ status: "fehler" }).kind, "warn");
  assert.equal(healthText({ status: "ok" }).kind, "ok");
  const tip = healthTitle({ ok_min: 3, err_min: 10, grund: "CAPTCHA", fehler_24h: 2 });
  assert.ok(tip.includes("3") && tip.includes("CAPTCHA") && tip.includes("2"));
  assert.ok(!healthTitle({ ok_min: null, err_min: null }).includes("?"));
});

test("Höchststufe und Standard halten zusammen", () => {
  const low = withMax(view, "schnell");
  assert.equal(low.depth_max, "schnell");
  assert.equal(low.depth_default, "schnell");              // Standard „normal“ wird mit gekappt
  assert.equal(withMax(view, "gruendlich").depth_default, "normal");
  assert.equal(withDefault(withMax(view, "normal"), "gruendlich").depth_default, "normal");
  assert.equal(withDefault(view, "schnell").depth_default, "schnell");
});

test("Engine-Liste ändern; leer heißt Vorgabe", () => {
  const s = withEngines(view, "normal", "mojeek, Bing");
  assert.deepEqual(s.engines.normal, ["mojeek", "bing"]);
  assert.deepEqual(s.engines.schnell, ["bing", "startpage"]);
  assert.deepEqual(withEngines(s, "normal", "  ").engines.normal, view.engine_defaults.normal);
  assert.notEqual(withEngines(view, "normal", "").engines.normal, view.engine_defaults.normal);  // eine Kopie, nicht dieselbe Liste
});

test("Werkzeugkarte: Stufe, Engines, Ausfälle", () => {
  const ok = JSON.stringify({ anfrage: "x", tiefe: "gruendlich", ergebnisse: [], engines_ok: ["bing", "yahoo", "startpage", "mojeek"],
    engines_ausgefallen: { duckduckgo: "CAPTCHA" } });
  assert.equal(stepSummary("web_search", ok), "Gründlich · 4 Engines, 1 ausgefallen");
  assert.equal(stepTitle(ok), "Geantwortet: bing, yahoo, startpage, mojeek\nAusgefallen: duckduckgo (CAPTCHA)");
  assert.equal(stepSummary("web_search", JSON.stringify({ tiefe: "schnell", engines_ok: ["bing"] })), "Schnell · 1 Engine");
  assert.equal(stepSummary("web_search", JSON.stringify({ rueckfall: "duckduckgo", ergebnisse: [] })), "Rückfall DuckDuckGo");
});

test("Werkzeugkarte: nichts bei Fehlern, anderen Werkzeugen und DuckDuckGo ohne Rückfall", () => {
  assert.equal(stepSummary("web_search", "Fehler: Suche nicht möglich"), "");
  assert.equal(stepSummary("web_search", "Keine Ergebnisse für „x“."), "");
  assert.equal(stepSummary("web_search", "{kaputt"), "");
  assert.equal(stepSummary("web_search", JSON.stringify({ anfrage: "x", ergebnisse: [] })), "");
  assert.equal(stepSummary("web_fetch", JSON.stringify({ tiefe: "normal" })), "");
  assert.equal(stepSummary("web_search", undefined), "");
  assert.equal(stepTitle("kein json"), "");
});

test("Test im Admin-Bereich: Meldungen von SearXNG lesbar und farbig", () => {
  assert.deepEqual(probeStatus("ok"), { text: "läuft", kind: "ok" });
  assert.deepEqual(probeStatus("keine Treffer"), { text: "keine Treffer", kind: "warn" });
  assert.equal(probeStatus("CAPTCHA").kind, "err");
  assert.equal(probeStatus("too many requests").kind, "err");
  assert.equal(probeStatus("access denied").text, "Zugriff verweigert");
  assert.deepEqual(probeStatus("HTTP error"), { text: "HTTP error", kind: "err" });
});

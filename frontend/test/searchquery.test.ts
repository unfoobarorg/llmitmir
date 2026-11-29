// Globale Suche: Filter hinter „/“, Reiter, Pfeiltasten und Markierungen (frontend/src/searchquery.ts).
import { test } from "node:test";
import assert from "node:assert/strict";
import { arrowSwitches, extractFilters, fold, isSearchShortcut, markParts, resolve, serverFilters, sinceFor, stepTab,
  suggest, tokenAt, visibleTabs, type FilterValues } from "../src/searchquery";

const VALUES: FilterValues = {
  project: [{ kind: "project", value: "p1", label: "Haus" }, { kind: "project", value: "p2", label: "Hausaufgaben" },
    { kind: "project", value: "p3", label: "Küche" }],
  time: [{ kind: "time", value: "today", label: "Heute" }, { kind: "time", value: "7d", label: "7 Tage" }],
  model: [{ kind: "model", value: "qwen3", label: "qwen3" }],
  color: [{ kind: "color", value: "green", label: "Grün" }, { kind: "color", value: "gray", label: "Grau" }],
};

test("fold wie search.py: Umlaute, Groß/Klein, Akzente", () => {
  assert.equal(fold("Müller"), "mueller");
  assert.equal(fold("STRASSE"), fold("Straße"));
  assert.equal(fold(" Café  Noël "), "cafe noel");
});

test("Wort unter dem Cursor", () => {
  assert.deepEqual(tokenAt("rechnung /pro", 13), { start: 9, end: 13, token: "/pro" });
  assert.equal(tokenAt("belege/2026", 11).token, "belege/2026");   // „/“ mitten im Wort ist kein Filter
  assert.equal(tokenAt("", 0).token, "");
});

test("Vorschläge: erst der Filter, dann der Wert – deutsch und englisch", () => {
  assert.equal(suggest("rechnung", VALUES).stage, 0);
  assert.deepEqual(suggest("/", VALUES).kinds, ["project", "time", "model", "color"]);
  assert.deepEqual(suggest("/pr", VALUES).kinds, ["project"]);
  assert.deepEqual(suggest("/col", VALUES).kinds, ["color"]);
  assert.deepEqual(suggest("/xy", VALUES).kinds, []);
  const s = suggest("/projekt:ha", VALUES);
  assert.equal(s.stage, 2);
  assert.deepEqual(s.values.map(v => v.value), ["p1", "p2"]);
  assert.deepEqual(suggest("/farbe:gr", VALUES).values.map(v => v.value), ["green", "gray"]);
  assert.deepEqual(suggest("/project:kue", VALUES).values.map(v => v.value), ["p3"]);   // ü = ue
});

test("Ausgeschriebene Filter werden aufgelöst, Unbekanntes bleibt Suchtext", () => {
  assert.equal(resolve("/projekt:haus", VALUES)?.value, "p1");        // genau, obwohl „Hausaufgaben“ auch passt
  assert.equal(resolve("/projekt:ha", VALUES), null);                 // mehrdeutig
  assert.equal(resolve("/farbe:grün", VALUES)?.value, "green");
  const r = extractFilters("strom /farbe:grau /zeit:heute belege/2026 /quatsch", VALUES);
  assert.equal(r.text, "strom belege/2026 /quatsch");
  assert.deepEqual(r.filters.map(f => f.value), ["gray", "today"]);
});

test("Zeiträume und Form für den Server", () => {
  const now = new Date(2026, 10, 27, 15, 30);
  assert.equal(sinceFor("today", now), new Date(2026, 10, 27).getTime() / 1000);
  assert.equal(sinceFor("year", now), new Date(2026, 0, 1).getTime() / 1000);
  assert.equal(Math.round(now.getTime() / 1000 - sinceFor("7d", now)), 7 * 86400);
  assert.deepEqual(serverFilters([VALUES.project[0], VALUES.color[0], VALUES.time[0]], now),
    { project: "p1", color: "green", since: new Date(2026, 10, 27).getTime() / 1000 });
});

test("Reiter: Code nur mit Inhalten und wenn erlaubt, Artifacts erst, wenn es sie gibt", () => {
  assert.deepEqual(visibleTabs({ code: true, hasCode: true, hasArtifacts: false }), ["all", "sessions", "code", "scheduled", "projects"]);
  assert.deepEqual(visibleTabs({ code: false, hasCode: true, hasArtifacts: false }), ["all", "sessions", "scheduled", "projects"]);
  assert.deepEqual(visibleTabs({ code: true, hasCode: false, hasArtifacts: true }), ["all", "sessions", "scheduled", "projects", "artifacts"]);
  const tabs = visibleTabs({ code: true, hasCode: true, hasArtifacts: false });
  assert.equal(stepTab(tabs, "all", -1), "projects");
  assert.equal(stepTab(tabs, "projects", 1), "all");
  assert.equal(stepTab(tabs, "code", 1), "scheduled");
});

test("Pfeil links/rechts wechselt nur am Rand des Suchtexts", () => {
  assert.equal(arrowSwitches("ArrowLeft", "", 0, 0), -1);
  assert.equal(arrowSwitches("ArrowRight", "abc", 3, 3), 1);
  assert.equal(arrowSwitches("ArrowLeft", "abc", 3, 3), 0);
  assert.equal(arrowSwitches("ArrowRight", "abc", 1, 1), 0);
  assert.equal(arrowSwitches("ArrowRight", "abc", 0, 3), 0);       // Text markiert: Cursor bewegen
  assert.equal(arrowSwitches("ArrowUp", "", 0, 0), 0);
});

test("Markierte Treffer im Ausschnitt", () => {
  assert.deepEqual(markParts("Frau Müller zahlt", [[5, 11]]), [["Frau ", false], ["Müller", true], [" zahlt", false]]);
  assert.deepEqual(markParts("abc", [[0, 3], [1, 2]]), [["abc", true]]);
  assert.deepEqual(markParts("abc", [[2, 9]]), [["abc", false]]);
  assert.deepEqual(markParts("abc"), [["abc", false]]);
});

test("Tastenkürzel Strg+K / ⌘K", () => {
  const k = (o: any) => ({ key: "k", ctrlKey: false, metaKey: false, altKey: false, shiftKey: false, ...o });
  assert.ok(isSearchShortcut(k({ ctrlKey: true })) && isSearchShortcut(k({ metaKey: true, key: "K" })));
  assert.ok(!isSearchShortcut(k({})) && !isSearchShortcut(k({ ctrlKey: true, shiftKey: true })));
});

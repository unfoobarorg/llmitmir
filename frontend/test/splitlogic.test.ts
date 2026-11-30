// Split-Screen: Breite, Modus, Tasten, gespeicherter Zustand und Aufbereitung des Kontexts (splitlogic.ts).
import { test } from "node:test";
import assert from "node:assert/strict";
import { CHAT_MIN, MIN_WIDTH, START_WIDTH, clampWidth, ctxView, isSideShortcut, keyWidth, layoutMode, parseState,
  sideKind, skillGroups, skillRoute } from "../src/splitlogic";

test("clampWidth: zwischen 280 px und der Hälfte, der Chat bleibt mindestens 420 px breit", () => {
  assert.equal(clampWidth(360, 1400), 360);
  assert.equal(clampWidth(100, 1400), MIN_WIDTH);
  assert.equal(clampWidth(2000, 1400), 700);            // höchstens die Hälfte
  assert.equal(clampWidth(500, 760), 760 - CHAT_MIN);   // Chat behält 420 px
  assert.equal(clampWidth(NaN, 1400), START_WIDTH);
  assert.equal(clampWidth(500, 600), MIN_WIDTH);        // zu eng: nie unter die Mindestbreite
});

test("layoutMode: schmal oder zu wenig Platz → Vollbild über dem Chat", () => {
  assert.equal(layoutMode(1400, false), "split");
  assert.equal(layoutMode(1400, true), "overlay");
  assert.equal(layoutMode(MIN_WIDTH + CHAT_MIN - 1, false), "overlay");
  assert.equal(layoutMode(MIN_WIDTH + CHAT_MIN, false), "split");
});

test("keyWidth: Pfeiltasten am Griff, Home/End, Enter = Startbreite", () => {
  assert.equal(keyWidth("ArrowLeft", 360, 1400), 384);
  assert.equal(keyWidth("ArrowRight", 360, 1400), 336);
  assert.equal(keyWidth("Home", 360, 1400), 700);
  assert.equal(keyWidth("End", 500, 1400), MIN_WIDTH);
  assert.equal(keyWidth("Enter", 500, 1400), START_WIDTH);
  assert.equal(keyWidth("a", 360, 1400), null);
});

test("isSideShortcut: Strg+. und ⌘., nicht mit Umschalt oder Alt", () => {
  const k = (o: any) => ({ key: ".", ctrlKey: false, metaKey: false, altKey: false, shiftKey: false, ...o });
  assert.equal(isSideShortcut(k({ ctrlKey: true })), true);
  assert.equal(isSideShortcut(k({ metaKey: true })), true);
  assert.equal(isSideShortcut(k({ ctrlKey: true, shiftKey: true })), false);
  assert.equal(isSideShortcut(k({})), false);
  assert.equal(isSideShortcut(k({ ctrlKey: true, key: "k" })), false);
});

test("parseState: Vorgabe Chat zu, Cowork offen; Kaputtes fällt auf die Vorgabe zurück", () => {
  const d = parseState(null);
  assert.deepEqual(d.open, { chat: false, work: true });
  assert.equal(d.width, START_WIDTH);
  assert.deepEqual(d.sections, ["rail:progress"]);
  assert.deepEqual(parseState("{kaputt"), d);
  const s = parseState(JSON.stringify({ width: 420, open: { chat: true }, tab: "dateien", sections: ["rail:context", 3] }));
  assert.deepEqual(s, { width: 420, open: { chat: true, work: true }, tab: "dateien", sections: ["rail:context"] });
  assert.equal(sideKind({ kind: "chat" }), "chat");
  assert.equal(sideKind({ kind: "cowork" }), "work");
  assert.equal(sideKind({ kind: "task_run" }), "work");
});

const CTX = {
  model: "a", prompt: 900, completion: 100, estimated: false,
  parts: [{ kind: "history", tokens: 300 }, { kind: "system", tokens: 600 }, { kind: "tools", tokens: 100 }],
  skills: [{ name: "Weg", source: "loaded", tokens: 0, state: "weg" }, { name: "Stil", source: "always", id: "z", central: true, tokens: 40 },
    { name: "Klein", source: "loaded", id: "s1", central: false, tokens: 10 }, { name: "Groß", source: "loaded", tokens: 90 }],
};

test("ctxView: absteigend, frei, Kürzungsgrenze, gegen das gewählte Modell", () => {
  const v = ctxView(CTX, "a", 4000)!;
  assert.deepEqual(v.rows.map(r => r.kind), ["system", "history", "tools"]);
  assert.equal(v.used, 1000); assert.equal(v.free, 3000); assert.equal(v.trimAt, 3000);
  assert.equal(v.frac, 0.25); assert.equal(v.willTrim, false); assert.equal(v.otherModel, false);
  // Wechsel auf ein kleineres Modell: neue Größe, nächste Antwort wird gekürzt
  const w = ctxView(CTX, "b", 1200)!;
  assert.equal(w.max, 1200); assert.equal(w.otherModel, true); assert.equal(w.willTrim, true);
  assert.equal(ctxView(null, "a", 4000), null);
  assert.equal(ctxView(CTX, "a", 0)!.max, 1000);   // Größe unbekannt: Belegung = 100 %
});

test("skillGroups und skillRoute: immer aktiv getrennt, herausgefallene zuletzt", () => {
  const g = skillGroups(CTX);
  assert.deepEqual(g.always.map(s => s.name), ["Stil"]);
  assert.deepEqual(g.loaded.map(s => s.name), ["Groß", "Klein", "Weg"]);
  assert.equal(skillRoute(g.always[0]), "/skill/z/central");
  assert.equal(skillRoute(g.loaded[1]), "/skill/s1");
  assert.equal(skillRoute(g.loaded[0]), "");
  assert.deepEqual(skillGroups(undefined), { always: [], loaded: [] });
});

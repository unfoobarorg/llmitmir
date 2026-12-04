// Split-Screen: Breite, Modus, Tasten, gespeicherter Zustand und Aufbereitung des Kontexts (splitlogic.ts).
import { test } from "node:test";
import assert from "node:assert/strict";
import { CHAT_MIN, MIN_WIDTH, START_WIDTH, clampWidth, ctxRows, ctxView, isSideShortcut, keyWidth, layoutMode, parseState,
  pinnedSkills, sideKind, skillGroups, skillRoute } from "../src/splitlogic";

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

test("ctxView: absteigend, frei, Kürzungsgrenze, gegen das gewählte Modell (ältere Messung)", () => {
  const v = ctxView(CTX, "a", 4000)!;
  assert.deepEqual(v.rows.map(r => r.kind), ["system", "messages", "tools"]);   // „history“ heißt jetzt „Nachrichten“
  assert.equal(v.used, 1000); assert.equal(v.free, 2000); assert.equal(v.trimAt, 3000);
  assert.equal(v.buffer, 1000); assert.equal(v.compactAt, 0); assert.equal(v.limitAt, 3000);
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
  assert.deepEqual(skillGroups(undefined), { always: [], pinned: [], loaded: [] });
});

test("ctxView: Gruppen mit Einzelheiten, Puffer bis zum Zusammenfassen", () => {
  const ctx = { model: "a", prompt: 2900, completion: 100, compact_at: 70,
    parts: [{ kind: "messages", tokens: 2000 }, { kind: "mcp", tokens: 600, items: [{ name: "issues", connector: "GitLab", tokens: 600 }] },
      { kind: "system", tokens: 400 }] };
  const v = ctxView(ctx, "a", 4000)!;
  assert.equal(v.compactAt, 70); assert.equal(v.limitAt, 2800);
  assert.equal(v.free, 0); assert.equal(v.buffer, 1000);       // über der Schwelle: kein freier Platz mehr
  assert.equal(v.willCompact, true); assert.equal(v.willTrim, false);
  assert.deepEqual(v.rows.find(r => r.kind === "mcp")!.items, [{ name: "issues", connector: "GitLab", tokens: 600 }]);
  // alte Messung: Werkzeuggruppen aus ctx.tools werden Einzelheiten, admin/memory/project werden „Anweisungen“
  const old = ctxRows({ parts: [{ kind: "tools", tokens: 50 }, { kind: "admin", tokens: 10 }, { kind: "memory", tokens: 5 }],
    tools: [{ group: "web", tokens: 50 }] }, 100);
  assert.deepEqual(old.map(r => [r.kind, r.tokens]), [["tools", 50], ["instructions", 15]]);
  assert.deepEqual(old[0].items, [{ group: "web", tokens: 50 }]);
});

test("skillGroups: fest geladene Skills (ADR-0022) mit gemessenen Tokens, nicht unter „geladen“", () => {
  const ctx = { skills: [{ name: "Alpha", id: "a", source: "pinned", tokens: 120 }, { name: "Beta", source: "loaded", tokens: 5 }] };
  const pin = pinnedSkills({ skills_loaded: ["a", "x", "c"] }, [{ id: "a", name: "Alpha" }, { id: "c", name: "Gamma" }]);
  assert.deepEqual(pin, [{ id: "a", name: "Alpha" }, { id: "c", name: "Gamma" }]);
  const g = skillGroups(ctx, pin);
  assert.deepEqual(g.pinned.map(s => [s.name, s.tokens]), [["Alpha", 120], ["Gamma", 0]]);
  assert.deepEqual(g.loaded.map(s => s.name), ["Beta"]);
  assert.deepEqual(pinnedSkills(null, []), []);
});

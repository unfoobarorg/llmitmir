// Modellwechsel: Welches Popup zeigt das Panel nach der Prüfung (frontend/src/modelswitch.ts, Q2–Q4, Q7)?
import { test } from "node:test";
import assert from "node:assert/strict";
import { firstCallCost, roundTokens, switchPlan, tooSmall, type SwitchCheck } from "../src/modelswitch";

const check = (over: Partial<SwitchCheck> = {}): SwitchCheck => ({
  model: "b", tokens: 5_000, context: 128_000, source: "known", fits: true, fits_full: true, summarized: false,
  lacks: [], warn: false, running: false, suggestions: [], summarizer: null, ...over });

test("kleiner Verlauf, kostenloses Modell: ohne Popup wechseln", () => {
  assert.equal(switchPlan(check(), { billed: false, quiet: false }), "go");
});

test("zu klein: immer fragen, auch mit „Nicht mehr nachfragen“", () => {
  assert.equal(switchPlan(check({ fits: false }), { billed: false, quiet: true }), "small");
});

test("viele Tokens: Hinweis, außer die Person will nicht mehr gefragt werden", () => {
  assert.equal(switchPlan(check({ warn: true }), { billed: false, quiet: false }), "warn");
  assert.equal(switchPlan(check({ warn: true }), { billed: false, quiet: true }), "go");
});

test("kostenpflichtig oder fehlende Fähigkeiten: immer ein Hinweis", () => {
  assert.equal(switchPlan(check(), { billed: true, quiet: true }), "warn");
  assert.equal(switchPlan(check({ lacks: ["images"] }), { billed: false, quiet: true }), "warn");
});

test("Kosten des ersten Aufrufs und gerundete Tokens", () => {
  assert.equal(firstCallCost(100_000, { in: 3 }), 0.3);
  assert.equal(firstCallCost(100_000, null), 0);
  assert.equal(roundTokens(45_678), 46_000);
  assert.equal(roundTokens(4_567), 4_600);
});

test("Modellmenü markiert Modelle, in die der bisherige Verlauf nicht passt (Q10)", () => {
  assert.equal(tooSmall(60_000, 128_000), false);  // 69 000 ≤ 96 000
  assert.equal(tooSmall(90_000, 128_000), true);   // 103 500 > 96 000
  assert.equal(tooSmall(0, 8_000), false);         // neuer Chat oder noch keine Zahl
  assert.equal(tooSmall(90_000, 0), false);        // Größe unbekannt: kein Hinweis
});

// Modellwechsel: Welches Popup zeigt das Panel nach der Prüfung (frontend/src/modelswitch.ts, Q2–Q4, Q7)?
import { test } from "node:test";
import assert from "node:assert/strict";
import { budgetShare, compactPct, firstCallCost, roundTokens, switchPlan, tooSmall, trimPct, type SwitchCheck } from "../src/modelswitch";

test("Kürzungsgrenze und Schwelle je Modellgröße wie modelswitch.py", () => {
  assert.equal(budgetShare(8_192), 0.75);
  assert.ok(Math.abs(budgetShare(32_768) - 0.85) < 1e-9);
  assert.equal(budgetShare(1_000_000), 0.9);
  assert.deepEqual([8_192, 32_768, 131_072, 1_000_000].map(trimPct), [75, 85, 88, 90]);
  assert.deepEqual([8_192, 16_384, 32_768, 131_072].map(n => compactPct(n, 80)), [70, 80, 80, 80]);
  assert.equal(compactPct(131_072, 85), 82);
});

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
  assert.equal(tooSmall(90_000, 128_000), false);  // 103 500 ≤ 111 616 (128k − 16.384 frei)
  assert.equal(tooSmall(100_000, 128_000), true);  // 115 000 > 111 616
  assert.equal(tooSmall(5_000, 8_192), false);     // 5 750 ≤ 6 144 (8k: ein Viertel bleibt frei)
  assert.equal(tooSmall(5_400, 8_192), true);      // 6 210 > 6 144
  assert.equal(tooSmall(0, 8_000), false);         // neuer Chat oder noch keine Zahl
  assert.equal(tooSmall(90_000, 0), false);        // Größe unbekannt: kein Hinweis
});

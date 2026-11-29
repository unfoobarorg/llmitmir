// Kontextanzeige: Nach einem Modellwechsel zählt sofort die Größe des neuen Modells (frontend/src/ctxsize.ts).
import { test } from "node:test";
import assert from "node:assert/strict";
import { contextMax } from "../src/ctxsize";

const usageA = { context: 90_000, context_max: 1_000_000, context_model: "a" };

test("nach dem Wechsel gilt die Größe des neuen Modells, nicht die des alten", () => {
  assert.equal(contextMax(usageA, "b", 128_000), 128_000);
});

test("beim selben Modell gilt die Größe, die der Server zuletzt gemeldet hat (z. B. gelernte Grenze)", () => {
  assert.equal(contextMax({ ...usageA, context_max: 64_000 }, "a", 1_000_000), 64_000);
});

test("ältere Chats ohne context_model: Größe des gewählten Modells, sonst die gemeldete", () => {
  assert.equal(contextMax({ context_max: 200_000 }, "b", 128_000), 128_000);
  assert.equal(contextMax({ context_max: 200_000 }, "b", 0), 200_000);
});

test("ohne Angaben: 0 (dann zeigt das Eingabefeld keine Kontextanzeige)", () => {
  assert.equal(contextMax(null, "a"), 0);
  assert.equal(contextMax({}, "a", 0), 0);
});

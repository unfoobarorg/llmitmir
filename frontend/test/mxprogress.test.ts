// Fortschritt der Matrix-Einrichtung: Schritte erledigt/laufend/offen, Zähler nur beim laufenden Schritt.
import { test } from "node:test";
import assert from "node:assert/strict";
import { SETUP_STEPS, count, setupRows } from "../src/mxprogress";

test("ohne Stand läuft der erste Schritt", () => {
  const rows = setupRows(null);
  assert.deepEqual(rows.map(r => r.state), ["on", "todo", "todo", "todo"]);
  assert.deepEqual(rows.map(r => r.step), [...SETUP_STEPS]);
});

test("Schlüssel übernehmen: frühere Schritte erledigt, Zähler am laufenden", () => {
  const rows = setupRows({ step: "keys", done: 1200, total: 3000 });
  assert.deepEqual(rows.map(r => r.state), ["done", "done", "done", "on"]);
  assert.equal(rows[3].done, 1200);
  assert.equal(rows[3].total, 3000);
  assert.equal(rows[0].total, 0);
});

test("unbekannter Schritt oder Unsinn bricht nichts", () => {
  assert.equal(setupRows({ step: "irgendwas" })[0].state, "on");
  const r = setupRows({ step: "backup", done: -5, total: Number.NaN })[2];
  assert.equal(r.state, "on");
  assert.equal(r.done, 0);
  assert.equal(r.total, 0);
});

test("Zahlen mit Tausenderpunkt", () => {
  assert.equal(count(3000), "3.000");
  assert.equal(count(3000, "en"), "3,000");
});

// Admin → Kontextauslastung: Einordnen und Beschriften (frontend/src/ctxstatsview.ts).
import { test } from "node:test";
import assert from "node:assert/strict";
import { band, bucketLabel, dayMax, level, pct, segments, splitRows } from "../src/ctxstatsview";

test("Bereiche: unter der Schwelle ok, ab Schwelle wird dümmer, ab 80 % voll, ab 100 % über der Grenze", () => {
  assert.deepEqual([0, 5, 6, 7, 8, 9, 10].map(i => band(i, 60)), ["ok", "ok", "warn", "warn", "high", "high", "over"]);
  assert.equal(band(5, 50), "warn");
  assert.equal(band(6, 70), "ok");
});

test("Beschriftung der Stufen", () => {
  assert.equal(bucketLabel(0), "0–10 %");
  assert.equal(bucketLabel(6), "60–70 %");
  assert.equal(bucketLabel(10), "ab 100 %");
  assert.equal(bucketLabel(10, "from"), "from 100 %");
});

test("Balken: Anteile je Stufe, leere fallen weg", () => {
  const dist = [0, 0, 2, 0, 0, 0, 1, 0, 1, 0, 0];
  const s = segments(dist, 60);
  assert.deepEqual(s.map(x => [x.i, x.share, x.band]), [[2, 50, "ok"], [6, 25, "warn"], [8, 25, "high"]]);
  assert.deepEqual(segments([0, 0], 60), []);
});

test("lokal und extern getrennt", () => {
  const r = splitRows([{ cls: "local", m: 1 }, { cls: "external", m: 2 }, { cls: "local", m: 3 }]);
  assert.deepEqual(r.local.map(x => x.m), [1, 3]);
  assert.deepEqual(r.external.map(x => x.m), [2]);
});

test("Ampel, Prozent und Tagesmaximum", () => {
  assert.equal(level(5), "ok");
  assert.equal(level(10), "warn");
  assert.equal(level(30), "high");
  assert.equal(level(null), "ok");
  assert.equal(pct(12.345), "12,3 %");
  assert.equal(pct(null), "–");
  assert.equal(pct(5, "en-GB"), "5 %");
  assert.equal(dayMax([{ calls: 3 }, { calls: 9 }, { calls: 1 }]), 9);
  assert.equal(dayMax([]), 0);
});

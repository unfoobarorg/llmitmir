// Limit des Anbieters (frontend/src/keylimit.ts): nur was der Anbieter wirklich gemeldet hat, gilt als bekannt.
import { test } from "node:test";
import assert from "node:assert/strict";
import { keyLimitInfo } from "../src/keylimit";

test("ohne Kopfzeilen des Anbieters ist das Limit unbekannt", () => {
  assert.deepEqual(keyLimitInfo({ key_limits: {} }), { known: false, hour: false, day: false });
  assert.equal(keyLimitInfo(undefined).known, false);
});

test("Stunden- und Tageslimit werden einzeln erkannt", () => {
  assert.deepEqual(keyLimitInfo({ key_limits: { limit_requests_hour: 1000 } }), { known: true, hour: true, day: false });
  assert.deepEqual(keyLimitInfo({ key_limits: { limit_requests_day: 5000, limit_requests_hour: 0 } }), { known: true, hour: false, day: true });
});

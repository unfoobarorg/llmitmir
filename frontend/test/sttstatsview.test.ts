// Admin → Monitoring → Tempo der Spracherkennung: Werte lesbar machen und sagen, wo die Zeit bleibt.
import { test } from "node:test";
import assert from "node:assert/strict";
import { fmtValue, sttVerdict } from "../src/sttstatsview";

test("Werte lesbar", () => {
  assert.equal(fmtValue(850, "ms", "de"), "850 ms");
  assert.equal(fmtValue(2400, "ms", "de"), "2,4 s");
  assert.equal(fmtValue(3.5, "s", "de"), "3,5 s");
  assert.equal(fmtValue(320044, "B", "de"), "320 KB");
  assert.equal(fmtValue(7_700_000, "B", "de"), "7,7 MB");
  assert.equal(fmtValue(null, "ms"), "–");
});

const rep = (o: Record<string, number>, share?: number) => ({
  provider_share: share ?? null,
  stats: Object.fromEntries(Object.entries(o).map(([k, v]) => [k, { median: v, p95: v, n: 1 }])),
});

test("wo die Zeit bleibt", () => {
  assert.equal(sttVerdict(null), "none");
  assert.equal(sttVerdict(rep({ total_ms: 0 })), "none");
  assert.equal(sttVerdict(rep({ total_ms: 2000, provider_ms: 1800 }, 0.9)), "provider");
  assert.equal(sttVerdict(rep({ total_ms: 4000, provider_ms: 1500, throttle_ms: 600, limit_ms: 1500 }, 0.4)), "waiting");
  assert.equal(sttVerdict(rep({ total_ms: 3000, provider_ms: 1500, recv_ms: 1200 }, 0.5)), "upload");
  assert.equal(sttVerdict(rep({ total_ms: 3000, provider_ms: 1800, recv_ms: 300, throttle_ms: 300 }, 0.6)), "mixed");
});

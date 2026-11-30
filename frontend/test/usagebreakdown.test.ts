// Einstellungen → Nutzung: Aufschlüsselung je Modell und Modellgruppe (frontend/src/usagebreakdown.ts).
import { test } from "node:test";
import assert from "node:assert/strict";
import { breakdown, quotaShare } from "../src/usagebreakdown";

const models = [
  { id: "llama", name: "Llama 3.3", context: 128000, group: "g1" },
  { id: "qwen", name: "Qwen", context: 32000, group: "g1" },
  { id: "foundry:opus", name: "Claude Opus", context: 200000, group: "g2", external: true, billed: true },
];
const groups = [{ id: "g2", name: "Extern" }, { id: "g1", name: "Lokal" }];
const uses = [
  { model: "qwen", requests: 2, prompt: 100, completion: 0 },
  { model: "llama", requests: 1, prompt: 250, completion: 50 },
  { model: "foundry:opus", requests: 1, prompt: 80, completion: 20, eur: 0.5 },
  { model: "alt", requests: 1, prompt: 0, completion: 0 },
  { model: "leer", requests: 0, prompt: 0, completion: 0 },
];

test("Gruppen in der Reihenfolge des Admins, darin nach Tokens; Unbekanntes unter „Weitere“", () => {
  const s = breakdown(uses, { models, groups, other: "Weitere" });
  assert.deepEqual(s.map(x => x.name), ["Extern", "Lokal", "Weitere"]);
  assert.deepEqual(s[1].rows.map(r => r.name), ["Llama 3.3", "Qwen"]);
  assert.equal(s[1].tokens, 400);
  assert.equal(s[1].requests, 3);
  assert.equal(s[1].share, 0.8);
  assert.equal(s[0].eur, 0.5);
  assert.equal(s[0].rows[0].billed, true);
  assert.equal(s[1].rows[0].context, 128000);
  assert.deepEqual(s[2].rows.map(r => r.model), ["alt"]);  // nicht mehr angeboten, „leer“ fällt weg
});

test("Ohne Gruppen eine Liste; Namen externer Modelle aus der Abrechnung", () => {
  const s = breakdown([{ model: "anthropic:haiku", requests: 1, prompt: 10, completion: 0, eur: 0.01 }, { model: "?", requests: 1, prompt: 10, completion: 0 }],
    { names: { "anthropic:haiku": "Haiku" }, other: "Anderes Modell", all: "Alle", byGroup: false });
  assert.equal(s.length, 1);
  assert.equal(s[0].name, "Alle");
  assert.deepEqual(s[0].rows.map(r => [r.name, r.billed, r.share]), [["Anderes Modell", false, 0.5], ["Haiku", true, 0.5]]);  // gleich viel: nach Namen
  assert.deepEqual(breakdown([], { other: "x" }), []);
});

test("Nur Anfragen ohne Tokens (Spracherkennung): Anteil nach Anfragen", () => {
  const s = breakdown([{ model: "whisper", requests: 3, prompt: 0, completion: 0 }, { model: "x", requests: 1, prompt: 0, completion: 0 }], { other: "W", byGroup: false });
  assert.deepEqual(s[0].rows.map(r => r.share), [0.75, 0.25]);
});

test("Anteil am Tageskontingent: was zuerst ausgeht", () => {
  assert.equal(quotaShare({ requests: 10, tokens: 5000 }, { requests_day: 100, tokens_day: 10000 }), 0.5);
  assert.equal(quotaShare({ requests: 300, tokens: 0 }, { requests_day: 100 }), 1);
  assert.equal(quotaShare({ requests: 1, tokens: 1 }, {}), null);
  assert.equal(quotaShare({ requests: 1, tokens: 1 }, undefined), null);
});

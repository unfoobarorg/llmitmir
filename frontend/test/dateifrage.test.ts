// Gesprochene Antwort auf „Enthält diese Datei interne Daten?“ (voiceflow.ts): Nur ein klares Nein gibt die Datei frei.
import { test } from "node:test";
import assert from "node:assert/strict";
import { dateiAntwort } from "../src/voiceflow";

test("klare Antworten", () => {
  assert.equal(dateiAntwort("Ja."), "datei_ja");
  assert.equal(dateiAntwort("Nein, da ist nichts Internes drin"), "datei_nein");
  assert.equal(dateiAntwort("No"), "datei_nein");
  assert.equal(dateiAntwort("unsicher"), "datei_unsicher");
});

test("„weiß nicht“ ist kein Nein", () => {
  for (const s of ["Weiß nicht", "Das weiß ich nicht", "Nein, ich weiß es nicht", "Da bin ich nicht sicher", "I don't know", "Keine Ahnung"])
    assert.equal(dateiAntwort(s), "datei_unsicher", s);
});

test("im Zweifel nie frei", () => {
  assert.equal(dateiAntwort("Nein, doch, ja"), "datei_ja");
  for (const s of ["Stopp", "Lass es", "Mach das", "Immer", "", "Wie wird das Wetter?"]) assert.equal(dateiAntwort(s), null, s);
});

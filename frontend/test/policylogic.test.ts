// Gruppen-Policy (KI-Strategie P0.22): Regeln der Admin-Ansicht ohne Browser.
import { test } from "node:test";
import assert from "node:assert/strict";
import { baum, domainsAus, feldName, gesetzt, leer, ohneVerwaiste, punkte, rolleUmschalten, umschalten, ungueltig, verwaisteRollen, zahlAus,
  FELDER, type Einheit, type Zuordnung } from "../src/policylogic";

const e = (id: string, ueber: string | null = null): Einheit => ({ id, name: id, ebene: "team", ueber, mitglieder: 0, policy: null });
const GRENZEN: Record<string, [number, number]> = { lebensdauer_tage: [1, 3650], max_freigabe_stunden: [1, 8760], max_modellaufrufe: [1, 100000] };

test("gesetzt: leere erlaubte Liste ist eine Vorgabe, leeres „nur lesen“ nicht", () => {
  assert.deepEqual(gesetzt(leer()), []);
  assert.deepEqual(gesetzt({ ...leer(), modelle: [], nur_lesen: ["mail"], lebensdauer_tage: 7 }), ["modelle", "nur_lesen", "lebensdauer_tage"]);
});

test("jedes Feld hat einen Namen", () => {
  assert.equal(new Set(FELDER.map(feldName)).size, FELDER.length);
  assert.deepEqual([...FELDER].sort(), Object.keys(leer()).sort());
});

test("Domains: mehrere auf einmal, klein, ohne Doppelte; Adressen und Pfade fallen auf", () => {
  assert.deepEqual(domainsAus(" API.Example.org, *.example.org;api.example.org. "), { ok: ["api.example.org", "*.example.org"], falsch: [] });
  assert.deepEqual(domainsAus("https://x.de a.de/pfad *. b.de").falsch, ["https://x.de", "a.de/pfad", "*."]);
  assert.deepEqual(domainsAus("  "), { ok: [], falsch: [] });
});

test("Zahlen: leer ist keine Vorgabe, außerhalb der Grenzen wird nicht gespeichert", () => {
  assert.equal(zahlAus(" "), null);
  assert.equal(zahlAus("30"), 30);
  assert.equal(ungueltig(null, GRENZEN), null);
  assert.equal(ungueltig({ ...leer(), lebensdauer_tage: 30 }, GRENZEN), null);
  for (const n of [0, 3651, 1.5, NaN]) assert.match(ungueltig({ ...leer(), lebensdauer_tage: n }, GRENZEN) || "", /Lebensdauer von Chats/);
});

test("Baum: Teams stehen unter ihrer Gruppe, ein Kreis hängt nicht", () => {
  assert.deepEqual(baum([e("a", "g"), e("g"), e("solo"), e("b", "g")]).map(x => [x.e.id, x.tiefe]), [["g", 0], ["a", 1], ["b", 1], ["solo", 0]]);
  assert.deepEqual(baum([e("x", "y"), e("y", "x")]), []);
});

test("Rechte-Rollen: an- und abwählen ohne leere Einträge, Eingabe bleibt unverändert", () => {
  const z: Zuordnung = { standard: [], personen: { p1: ["erweitert"] }, gruppen: {} };
  assert.deepEqual(rolleUmschalten(z, "standard", "freigabe").standard, ["freigabe"]);
  assert.deepEqual(rolleUmschalten(z, "person:p1", "erweitert").personen, {});
  assert.deepEqual(rolleUmschalten(z, "einheit:a", "erweitert").gruppen, { a: ["erweitert"] });
  assert.deepEqual(rolleUmschalten(z, "person:a:b", "erweitert").personen["a:b"], ["erweitert"]);
  assert.deepEqual(z, { standard: [], personen: { p1: ["erweitert"] }, gruppen: {} });
  assert.deepEqual(umschalten(["a", "b", "c"], "b"), ["a", "c"]);
});

test("Rollen gelöschter Einheiten werden gemeldet und fallen beim Speichern weg", () => {
  const z: Zuordnung = { standard: [], personen: {}, gruppen: { a: ["erweitert"], weg: ["freigabe"] } };
  assert.deepEqual(verwaisteRollen(z, [e("a")]), ["weg"]);
  assert.deepEqual(ohneVerwaiste(z, [e("a")]).gruppen, { a: ["erweitert"] });
});

test("Punkte einer Rückfrage einzeln", () => {
  assert.deepEqual(punkte("Bitte bestätigen: Eins; Zwei, drei"), ["Eins", "Zwei, drei"]);
  assert.deepEqual(punkte(""), []);
});

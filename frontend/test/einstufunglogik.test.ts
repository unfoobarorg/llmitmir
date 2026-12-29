// Gemeinsame Liste zum Einstufen mehrerer Modelle (KI-Strategie E3).
import { test } from "node:test";
import assert from "node:assert/strict";
import { anwenden, fehlt, nutzlast, ohneChatmodell, vorbelegen, zaehlen, zuEntscheiden, type Quelle } from "../src/einstufunglogik";

const z = (key: string, mehr: Partial<Quelle> = {}): Quelle => ({ key, name: key.toUpperCase(), angeboten: true, anbieter_extern: false,
  eingetragen: false, freigegeben: false, klasse: null, herkunft: "", hosting: "", sprache: false, chatmodell: true,
  vorschlag: { klasse: "lokal", herkunft: "Hersteller", hosting: "Haus", zugelassen: true }, ...mehr });
const EXT: Partial<Quelle> = { anbieter_extern: true, vorschlag: { klasse: "extern", herkunft: "", hosting: "Cloud", zugelassen: false } };

test("Vorbelegen: Vorschläge des Servers, nur angebotene Modelle", () => {
  assert.deepEqual(vorbelegen([z("a"), z("weg", { angeboten: false })]),
    [{ key: "a", name: "A", anbieter_extern: false, sprache: false, chatmodell: true, klasse: "lokal", herkunft: "Hersteller", hosting: "Haus", zugelassen: true }]);
});

test("zu entscheiden ist, was angeboten und nicht freigegeben ist", () => {
  const l = [z("a"), z("b", { freigegeben: true }), z("c", { angeboten: false })];
  assert.deepEqual(zuEntscheiden(l).map(x => x.key), ["a"]);
});

test("Sammelauswahl ändert nur Markierte und macht Externes nie lokal", () => {
  const l = vorbelegen([z("a"), z("b", EXT), z("c")]);
  const neu = anwenden(l, new Set(["a", "b"]), { klasse: "extern" });
  assert.deepEqual(neu.map(x => x.klasse), ["extern", "extern", "lokal"]);
  assert.deepEqual(anwenden(neu, new Set(["a", "b"]), { klasse: "lokal" }).map(x => x.klasse), ["lokal", "extern", "lokal"]);
  assert.deepEqual(anwenden(l, new Set(["b"]), { zugelassen: true }).map(x => x.zugelassen), [true, true, true]);
  assert.equal(l[1].zugelassen, false);   // die alte Liste bleibt unverändert
});

test("Pflichtangaben zählen nur, wenn freigegeben wird", () => {
  const [a, b] = vorbelegen([z("a"), z("b", EXT)]);
  assert.deepEqual(fehlt(a), []);
  assert.deepEqual(fehlt(b), []);
  assert.deepEqual(fehlt({ ...b, zugelassen: true }), ["herkunft"]);
  assert.deepEqual(fehlt({ ...a, herkunft: " ", hosting: "" }), ["herkunft", "hosting"]);
});

test("Nutzlast: nur was vom gespeicherten Stand abweicht", () => {
  const gleich = z("a", { eingetragen: true, freigegeben: true, klasse: "lokal", herkunft: "Hersteller", hosting: "Haus" });
  const quellen = [gleich, z("b", EXT)];
  assert.deepEqual(nutzlast(vorbelegen(quellen), quellen),
    [{ modell: "b", klasse: "extern", zugelassen: false, herkunft: "", hosting: "Cloud" }]);
  const geaendert = anwenden(vorbelegen(quellen), new Set(["a"]), { zugelassen: false });
  assert.deepEqual(nutzlast(geaendert, quellen).map(x => x.modell), ["a", "b"]);
});

test("Einschalten geht nur mit freigegebenem Chatmodell, die Spracherkennung zählt nicht", () => {
  const l = vorbelegen([z("a"), z("stt", { sprache: true, chatmodell: false })]);
  assert.equal(ohneChatmodell(l), false);
  assert.equal(ohneChatmodell(anwenden(l, new Set(["a"]), { zugelassen: false })), true);
  assert.equal(ohneChatmodell([]), true);
});

test("Fußzeile zählt alle angebotenen Modelle, nicht nur die gezeigten", () => {
  const alle = [z("a"), z("b", { freigegeben: true }), z("c"), z("weg", { angeboten: false, freigegeben: true })];
  assert.deepEqual(zaehlen(vorbelegen([alle[0]]), alle), { frei: 2, gesamt: 3 });
  assert.deepEqual(zaehlen(vorbelegen(alle), []), { frei: 3, gesamt: 3 });
});

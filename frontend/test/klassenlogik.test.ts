// Datenklasse im Chat (frontend/src/klassenlogik.ts): dieselben Regeln wie modellgate.py.
import { test } from "node:test";
import assert from "node:assert/strict";
import { antragGenehmigt, ausloeser, chatStand, lockert, modellOrt, normal, nurLokal } from "../src/klassenlogik";

const d = {
  projects: [{ id: "offen", name: "Webseite", datenklasse: "oeffentlich" }, { id: "alt", name: "Altbestand" },
    { id: "geheim", name: "Personal", datenklasse: "vertraulich" }],
  credentials: [{ id: "z1", name: "Ablage", datenklasse_wirksam: "intern", personenbezogen_wirksam: true }],
  chats: [{ id: "a", klassenmarke: { klasse: "intern", personenbezogen: false, quellen: [{ art: "zugang", name: "Ablage", klasse: "intern" }] } }],
};

test("Chat ohne Projekt und ohne Daten: keine Klasse, frei", () => {
  const s = chatStand({ id: "x" }, d);
  assert.equal(s.klasse, null);
  assert.equal(nurLokal(s, "intern"), false);
});

test("Projekt bestimmt die Klasse, ohne Angabe gilt intern", () => {
  assert.equal(chatStand({ project_id: "offen" }, d).klasse, "oeffentlich");
  assert.equal(chatStand({ project_id: "alt" }, d).klasse, "intern");
  assert.equal(chatStand({ kind: "task_run", title: "Bericht" }, d).klasse, "intern");
});

test("höchste Klasse gewinnt, nur ihre Quellen lösen aus", () => {
  const s = chatStand({ id: "a", project_id: "geheim" }, d);
  assert.equal(s.klasse, "vertraulich");
  assert.deepEqual(ausloeser(s).map(q => q.name), ["Personal"]);
  assert.equal(s.quellen.length, 2);
});

test("Teilaufgabe übernimmt Klasse und Ordner des Hauptchats", () => {
  assert.equal(chatStand({ id: "c", parent_id: "b", root_id: "a" }, d).klasse, "intern");
  const env = { chats: [{ id: "r", env: { art: "nextcloud", zugang: "z1" } }], credentials: d.credentials };
  const s = chatStand({ id: "k", parent_id: "r" }, env);
  assert.deepEqual([s.klasse, s.personenbezogen], ["intern", true]);
});

test("eingebaute Quellen stehen als Auslöser in der Marke", () => {
  const quellen = [{ art: "netz", name: "wiki.example.org", klasse: "intern" }, { art: "homeassistant", name: "", klasse: "intern" }];
  const s = chatStand({ klassenmarke: { klasse: "intern", quellen } }, d);
  assert.deepEqual(ausloeser(s).map(q => [q.art, q.name]), [["netz", "wiki.example.org"], ["homeassistant", ""]]);
  assert.equal(nurLokal(s, "intern"), true);
});

test("Sperre erst ab der Grenze und nur mit Gruppen-Policy", () => {
  assert.equal(nurLokal(chatStand({ project_id: "geheim" }, d), "intern"), true);
  assert.equal(nurLokal(chatStand({ project_id: "offen" }, d), "intern"), false);
  assert.equal(nurLokal(chatStand({ project_id: "geheim" }, d), undefined), false);
});

test("unlesbare Klasse gilt als höchste, unbekanntes Modell nie als lokal", () => {
  assert.equal(normal("streng"), "vertraulich");
  assert.equal(chatStand({ klassenmarke: { quellen: [] } }, d).klasse, "vertraulich");
  assert.equal(modellOrt(undefined), "");
  assert.equal(modellOrt({ external: false }), "");
  assert.equal(modellOrt({ modellklasse: "unklar" }), "unklar");
});

test("Lockern: verglichen wird die wirksame Klasse, ohne Angabe intern", () => {
  assert.ok(lockert("", "oeffentlich") && lockert("intern", "oeffentlich") && lockert("vertraulich", ""));
  assert.ok(!lockert("", "intern") && !lockert("oeffentlich", "intern") && !lockert("intern", "vertraulich"));
});

test("Genehmigung ersetzt den Stand einer offenen Seite, eigene Änderungen nicht", () => {
  const offen = { rev: 2, datenklasse: "intern" }, ja = { stand: "genehmigt" };
  assert.ok(antragGenehmigt(offen, { rev: 3, datenklasse: "oeffentlich", klassenantrag: ja }));
  assert.ok(!antragGenehmigt(offen, { rev: 2, datenklasse: "oeffentlich", klassenantrag: ja }));
  assert.ok(!antragGenehmigt(offen, { rev: 3, datenklasse: "intern", klassenantrag: ja }));
  assert.ok(!antragGenehmigt(offen, { rev: 3, datenklasse: "oeffentlich", klassenantrag: { stand: "offen" } }));
  assert.ok(!antragGenehmigt(offen, undefined));
});

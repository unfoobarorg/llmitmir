// Slash-Befehle im Eingabefeld (frontend/src/slash.ts, ADR-0022).
import { test } from "node:test";
import assert from "node:assert/strict";
import { COMMANDS, command, isIncomplete, parse, split, suggest, type SlashCtx } from "../src/slash";

const CTX: SlashCtx = {
  mode: "chat", hasChat: true, canFolder: false, loaded: ["s2"],
  skills: [{ id: "s1", name: "Rechnungen" }, { id: "s2", name: "Rezepte" }, { id: "s3", name: "Mail-Stil" }],
  models: [{ id: "m1", name: "Qwen3 Coder" }, { id: "m2", name: "Gemma" }],
};

test("split: nur einzeiliger Text mit „/“ am Anfang, Pfade sind keine Befehle", () => {
  assert.deepEqual(split("/skill Rez"), { name: "skill", arg: "Rez", space: true });
  assert.deepEqual(split("/"), { name: "", arg: "", space: false });
  assert.equal(split("hallo /skill"), null);
  assert.equal(split("/etc/hosts lesen"), null);
  assert.equal(split("/skill\nmehr"), null);
});

test("Befehle: Aliase deutsch und englisch, nur wo sie gehen", () => {
  assert.equal(command("Zusammenfassen", CTX)?.id, "compact");
  assert.equal(command("model", CTX)?.id, "model");
  assert.equal(command("ordner", CTX), undefined);                                     // nur Code mit Ordnerwahl
  assert.equal(command("folder", { ...CTX, mode: "code", canFolder: true })?.id, "folder");
  assert.equal(command("compact", { ...CTX, hasChat: false }), undefined);            // Startseite: kein Chat
  assert.equal(command("modell", { ...CTX, models: [] }), undefined);                 // einfache Ansicht: keine Modellwahl
  for (const c of COMMANDS) assert.ok(c.names.length >= 1);
});

test("Vorschläge: erst Befehle, dann Werte; geladene Skills zum Entfernen", () => {
  assert.deepEqual(suggest("/", CTX).map(s => s.label), ["/skill", "/compact", "/modell", "/neu", "/usage", "/hilfe"]);
  assert.deepEqual(suggest("/m", CTX).map(s => s.label), ["/modell"]);
  const sk = suggest("/s", CTX)[0];
  assert.equal(sk.insert, "/skill "); assert.equal(sk.ready, false);
  assert.deepEqual(suggest("/skill re", CTX).map(s => [s.label, !!s.remove]), [["Rechnungen", false], ["Rezepte", true]]);
  assert.deepEqual(suggest("/skill stil", CTX).map(s => s.value), ["s3"]);           // auch mitten im Namen
  assert.deepEqual(suggest("/xyz hallo", CTX), []);
  assert.deepEqual(suggest("normaler Text", CTX), []);
});

test("parse: Enter führt nur Eindeutiges aus", () => {
  assert.equal(parse("/compact", CTX)?.cmd.id, "compact");
  assert.equal(parse("/skill Rechnungen", CTX)?.value, "s1");
  assert.equal(parse("/skill rezepte", CTX)?.remove, true);
  assert.equal(parse("/skill re", CTX), null);                                         // zwei Treffer
  assert.equal(parse("/modell gem", CTX)?.value, "m2");
  assert.equal(parse("/neu bitte", CTX), null);
  assert.equal(parse("/etc/hosts", CTX), null);
  assert.equal(isIncomplete("/skill", CTX), true);                                     // nicht als Nachricht senden
  assert.equal(isIncomplete("/irgendwas", CTX), false);                                // unbekannt: normale Nachricht
});

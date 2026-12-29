// Spracherkennung mit Gruppen-Policy (ADR-0030): Ort der Aufnahme, Frage vor der Aufnahme, Browser-Erkennung.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { browserErlaubt, gespraechOrt, ortAnhaengen, sttGrund, sttOrt } from "../src/sttort";

const nie = async (): Promise<{ grund: string }> => { throw new Error("darf nicht fragen"); };

test("Ort: gespeicherter Chat, sonst Projekt und Zugänge der Ordner", () => {
  assert.deepEqual(sttOrt("c1", "p1", [{ zugang: "z1" }]), { chat: "c1" });
  assert.deepEqual(sttOrt("", null, [null, {}]), { neu: true });
  assert.deepEqual(sttOrt("", "p1", [{ zugang: "z1" }, { zugang: "z1" }, { zugang: "z2" }]), { neu: true, projekt: "p1", zugaenge: ["z1", "z2"] });
  assert.equal(ortAnhaengen(new URLSearchParams({ kind: "final" }), sttOrt("", "p1", [{ zugang: "z1" }, { zugang: "z2" }])).toString(),
    "kind=final&projekt=p1&neu=1&zugang=z1&zugang=z2");
  assert.equal(ortAnhaengen(new URLSearchParams(), undefined).toString(), "");
});

test("Ein neues Gespräch sagt, dass es eins ist: Es landet im Projekt „Gespräche“", () => {
  assert.deepEqual(gespraechOrt("c1"), { chat: "c1" });
  assert.equal(ortAnhaengen(new URLSearchParams(), gespraechOrt()).toString(), "neu=1&gespraech=1");
});

test("Ohne Gruppen-Policy fragt niemand, und die Browser-Erkennung bleibt möglich", async () => {
  assert.equal(await sttGrund(null, { neu: true }, nie), "");
  assert.ok(browserErlaubt(null) && browserErlaubt(undefined));
});

test("Mit Gruppen-Policy: gesperrt sofort, lokal ohne Frage, extern fragt den Server", async () => {
  assert.equal(await sttGrund({ gesperrt: "zu", extern: false }, {}, nie), "zu");
  assert.equal(await sttGrund({ gesperrt: "", extern: false }, {}, nie), "");
  assert.equal(await sttGrund({ gesperrt: "", extern: true }, { chat: "c1" }, async o => ({ grund: `nein ${o.chat}` })), "nein c1");
  assert.equal(await sttGrund({ gesperrt: "", extern: true }, {}, nie), "darf nicht fragen");   // Frage gescheitert: nicht aufnehmen
  assert.equal(browserErlaubt({ gesperrt: "", extern: false }), false);
});

test("Eingabefeld und Gespräch prüfen vor der Aufnahme und vor der Browser-Erkennung", () => {
  const c = readFileSync("frontend/src/composer.ts", "utf8"), v = readFileSync("frontend/src/voice.ts", "utf8");
  assert.ok(c.indexOf("sttGrund(this.sttOrt())") < c.indexOf("new VoiceRecorder()"));
  const web = c.slice(c.indexOf("private webSpeech()"));
  assert.ok(web.indexOf("browserErlaubt(") < web.indexOf("new SR()"));
  assert.ok(v.indexOf("sttGrund(this.sttOrt())") < v.indexOf("new Mic()"));
  assert.ok(v.indexOf("!browserErlaubt(") < v.indexOf("new BrowserListener()"));
});

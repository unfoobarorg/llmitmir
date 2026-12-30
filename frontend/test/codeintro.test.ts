// Einführung in Code und Ortszeile (codeintro.ts) ohne Browser.
import { test } from "node:test";
import assert from "node:assert/strict";
import { gitlabState, introSeen, introSteps, needsIntro, placeOf, setIntroSeen } from "../src/codeintro";

const mem = () => { const m = new Map<string, string>(); return {
  getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => { m.set(k, v); }, removeItem: (k: string) => { m.delete(k); } }; };

test("„Gesehen“ gilt je Person und lässt sich zurücksetzen", () => {
  const s = mem();
  assert.equal(introSeen("u1", s), false);
  setIntroSeen("u1", true, s);
  assert.equal(introSeen("u1", s), true);
  assert.equal(introSeen("u2", s), false);
  setIntroSeen("u1", false, s);
  assert.equal(introSeen("u1", s), false);
  assert.equal(introSeen("u1", null), false);   // kein Speicher (privates Fenster): nie „gesehen“, kein Fehler
});

test("Von selbst nur für Neue in Code", () => {
  assert.equal(needsIntro(false, 0), true);
  assert.equal(needsIntro(true, 0), false);
  assert.equal(needsIntro(false, 3), false);
});

test("GitLab-Schritt entfällt, wenn der Admin GitLab sperrt", () => {
  const ws = { art: "arbeitsbereich", ok: true, zugaenge: [] };
  assert.equal(gitlabState([ws, { art: "gitlab", ok: true, zugaenge: [{ id: "g" }] }]), "da");
  assert.equal(gitlabState([ws, { art: "gitlab", ok: false, zugaenge: [], grund: "Noch kein GitLab-Zugang" }]), "fehlt");
  assert.equal(gitlabState([ws, { art: "gitlab", ok: false, zugaenge: [{ id: "g" }], gesperrt: true }]), "gesperrt");
  assert.deepEqual(introSteps([ws, { art: "gitlab", ok: false, zugaenge: [] }]), ["was", "ort", "gitlab"]);
  assert.deepEqual(introSteps([ws, { art: "gitlab", ok: false, zugaenge: [], gesperrt: true }]), ["was", "ort"]);
  assert.deepEqual(introSteps(undefined), ["was", "ort"]);
});

test("Ortszeile: Projekt, Ordner und Branch", () => {
  assert.deepEqual(placeOf(null), { art: "arbeitsbereich", name: "", path: "", branch: "" });
  assert.deepEqual(placeOf({ art: "gitlab", projekt: "ich/notizen", ordner: "llmm", branch: "main" }),
    { art: "gitlab", name: "ich/notizen", path: "/llmm", branch: "main" });
  assert.deepEqual(placeOf({ art: "nextcloud", ordner: "/Projekte/A" }, "Cloud"), { art: "nextcloud", name: "Cloud", path: "/Projekte/A", branch: "" });
});

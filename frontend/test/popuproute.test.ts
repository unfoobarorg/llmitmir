// Einstellungen und Admin als Popup: Adressen, Zurück-Taste und Schließen (frontend/src/popuproute.ts).
import { test } from "node:test";
import assert from "node:assert/strict";
import { INITIAL, closeAction, isPopupPath, nextPopupState, replaceInPopup, splitPath } from "../src/popuproute";

test("Popup-Adressen erkennen", () => {
  assert.ok(isPopupPath("/settings"));
  assert.ok(isPopupPath("/settings/plugins/skills"));
  assert.ok(isPopupPath("/admin/providers"));
  assert.ok(!isPopupPath("/"));
  assert.ok(!isPopupPath("/chat/abc"));
  assert.ok(!isPopupPath("/settingsx"));
  assert.deepEqual(splitPath("/dashboards?tile=a"), ["dashboards"]);
});

test("Reiterwechsel im Popup ersetzt den Verlaufseintrag, Öffnen nicht", () => {
  assert.ok(replaceInPopup("/settings/general", "/settings/usage"));
  assert.ok(replaceInPopup("/settings/general", "/admin/people"));
  assert.ok(!replaceInPopup("/chat/a", "/settings"));
  assert.ok(!replaceInPopup("/settings", "/skill/x"));
});

test("Aus einem Chat geöffnet: Chat bleibt dahinter, Schließen geht zurück", () => {
  let s = nextPopupState(INITIAL, "/chat/a", true);
  assert.deepEqual(s, { bg: "/chat/a", popup: null, back: false });
  s = nextPopupState(s, "/settings", false);
  assert.deepEqual(s, { bg: "/chat/a", popup: "/settings", back: true });
  s = nextPopupState(s, "/settings/usage", false);   // Reiter
  assert.deepEqual(s, { bg: "/chat/a", popup: "/settings/usage", back: true });
  assert.deepEqual(closeAction(s), { kind: "back" });
  s = nextPopupState(s, "/chat/a", false);           // Zurück-Taste
  assert.deepEqual(s, { bg: "/chat/a", popup: null, back: false });
});

test("Direkter Link: neuer Chat dahinter, Schließen ersetzt die Adresse", () => {
  const s = nextPopupState(INITIAL, "/admin/models", true);
  assert.deepEqual(s, { bg: "/", popup: "/admin/models", back: false });
  assert.deepEqual(closeAction(s), { kind: "go", path: "/", replace: true });
});

test("Link aus dem Popup auf eine andere Seite: dorthin, nicht zurück", () => {
  const s = { bg: "/chat/a", popup: "/settings/plugins", back: true };
  assert.deepEqual(closeAction(s, "/skill/x"), { kind: "go", path: "/skill/x", replace: false });
  assert.deepEqual(closeAction(s, "/chat/a"), { kind: "back" });   // Zurück-Taste nach Rückfrage
});

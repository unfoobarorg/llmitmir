// Zugangskarte „Darf ich mit ‚Zugang‘: {Art}?“: die Knöpfe sagen, was sie erlauben (nur diese Art / alles mit dem
// Zugang), nicht wo – beides gilt für Chat bzw. Code-Session samt Unterchats.
import { test } from "node:test";
import assert from "node:assert/strict";
import { credCardTexts } from "../src/credcard";

test("Knöpfe nennen die Art und den Zugang, der Hinweis Chat und Unterchats", () => {
  const c = credCardTexts({ cred: "Exchange GWDG", what: "Kontakte suchen", code: false });
  assert.equal(c.title, "Darf ich mit „Exchange GWDG“: Kontakte suchen?");
  assert.equal(c.onlyThis, "Nur „Kontakte suchen“ erlauben");
  assert.equal(c.all, "Alles mit „Exchange GWDG“ erlauben");
  assert.equal(c.hint, "Gilt für diesen Chat und seine Unterchats. Schreibende Aktionen fragen weiter einzeln.");
  assert.ok(!/Für diesen Chat erlauben|ganz erlauben/.test(c.onlyThis + c.all));
});

test("Code-Session: Hinweis nennt die Code-Session", () => {
  const c = credCardTexts({ cred: "GitLab", what: "Daten abrufen", code: true });
  assert.equal(c.hint, "Gilt für diese Code-Session und ihre Unterchats. Schreibende Aktionen fragen weiter einzeln.");
  assert.equal(c.onlyThis, "Nur „Daten abrufen“ erlauben");
});

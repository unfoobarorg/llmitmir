// Popup zur Zugangsprüfung: Stufe, Überschrift und nächster Schritt – ohne Browser.
import { test } from "node:test";
import assert from "node:assert/strict";
import { fmtDay, nextStep, outcome } from "../src/credresult";

test("Ohne Ergebnis läuft die Prüfung noch", () => {
  const o = outcome(null, null);
  assert.equal(o.level, "wait");
  assert.match(o.title, /Prüfe/);
});

test("Erfolg ist kurz: grün, ohne nächsten Schritt", () => {
  const o = outcome({ ok: true, message: "HTTP 200: erreichbar", status: 200 }, { date: "", expired: false, soon: false });
  assert.deepEqual([o.level, o.next], ["ok", ""]);
  assert.equal(o.reason, "HTTP 200: erreichbar");
});

test("Läuft der Zugang bald ab, ist es eine Warnung mit nächstem Schritt und Datum", () => {
  const o = outcome({ ok: true, message: "GitLab-Token gültig" }, { date: "2026-12-05", expired: false, soon: true });
  assert.equal(o.level, "warn");
  assert.match(o.title, /läuft bald ab/);
  assert.match(o.next, /neuen Token/);
  assert.match(o.next, /2026|05/);
  assert.equal(outcome({ ok: true, message: "x" }, { date: "2026-11-01", expired: true, soon: false }).title, "Der Zugang ist abgelaufen");
});

test("Ein Fehler nennt den Grund und den passenden nächsten Schritt", () => {
  const rights = outcome({ ok: false, message: "Dem GitLab-Token fehlt das Recht read_api (oder api): …", status: 200 }, null);
  assert.equal(rights.level, "err");
  assert.match(rights.next, /fehlenden Rechten/);
  assert.match(nextStep({ status: 401, message: "HTTP 401: abgelehnt" }), /Benutzername, Passwort bzw. Token/);
  assert.match(nextStep({ status: 403, message: "HTTP 403" }), /Rechte im Zielsystem/);
  assert.match(nextStep({ status: 503, message: "HTTP 503" }), /später noch einmal/);
  assert.match(nextStep({ status: null, message: "Keine Verbindung: ClientConnectorError" }), /Adresse/);
  assert.match(nextStep({ status: 404, message: "HTTP 404: Adresse nicht gefunden" }), /Adresse/);
  assert.match(nextStep({ status: 400, message: "HTTP 400" }), /Jetzt prüfen/);
});

test("Ablaufdatum steht als TT.MM.JJJJ", () => {
  assert.equal(fmtDay("2026-12-02"), "02.12.2026");
  assert.equal(fmtDay("2027-04-18T00:00:00"), "18.04.2027");
  assert.equal(fmtDay(""), "");
});

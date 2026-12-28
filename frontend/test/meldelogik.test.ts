// Meldestelle (ADR-0029): Zahl in der Navigation, Entwurf der Einstellungen und Fehlertexte ohne Browser.
import { test } from "node:test";
import assert from "node:assert/strict";
import { basisVorschlag, fehlerText, geaendert, kopie, meldeBadge, portFuer, type Einstellungen } from "../src/meldelogik";

const e = (): Einstellungen => ({ email: { an: false, host: "", port: 587, verschluesselung: "starttls", absender: "", benutzer: "", passwort: "•••" },
  push: false, basis: "", uhrzeit: "08:00", empfaenger: { a: "a@example.org" } });

test("Zahl in der Navigation: offene Meldungen, sonst „!“ bei gestörtem Versand", () => {
  assert.equal(meldeBadge(null), null);
  assert.equal(meldeBadge({ offen: 0, stoerung: false }), null);
  assert.equal(meldeBadge({ offen: 3, stoerung: true }), "3");
  assert.equal(meldeBadge({ offen: 120, stoerung: false }), "99+");
  assert.equal(meldeBadge({ offen: 0, stoerung: true }), "!");
});

test("Entwurf: leere Empfänger zählen nicht als Änderung, die Vorlage bleibt unberührt", () => {
  const a = e(), b = kopie(a);
  b.empfaenger.b = " ";
  assert.equal(geaendert(a, b), false);
  b.email.host = "mail.example.org";
  assert.equal(geaendert(a, b), true);
  assert.equal(a.email.host, "");
});

test("Port folgt der Verschlüsselung nur, wenn er der übliche war", () => {
  assert.equal(portFuer("tls", "starttls", 587), 465);
  assert.equal(portFuer("starttls", "tls", 465), 587);
  assert.equal(portFuer("tls", "starttls", 2525), 2525);
});

test("Basisadresse aus der geöffneten Seite", () => {
  assert.equal(basisVorschlag("https://ha.example.org", "/llmitmir/admin/meldungen"), "https://ha.example.org/llmitmir");
  assert.equal(basisVorschlag("http://localhost:8123", "/"), "http://localhost:8123");
});

test("jeder Fehlercode hat einen eigenen Text", () => {
  const codes = ["anmeldung", "verbindung", "zertifikat", "verschluesselung", "absender", "empfaenger", "server", "geraet", "unbekannt"];
  assert.equal(new Set(codes.map(fehlerText)).size, codes.length);
});

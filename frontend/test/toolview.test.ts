// Werkzeugkarten (Entwurf D): Befundzeile, Zerlegen der Befehlsausgabe, fehlende Pflichtfelder und Regeln des Lesers.
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  argProblems, befund, clipLines, columns, exitWarn, foldedText, isHits, isTable, linkable, missingFields, parseResult, preview, rawText,
  shellParts, shown,
} from "../src/toolview";

const step = (name: string, content: any, extra: any = {}) => ({ role: "tool", name, status: "ok", args: {},
  content: typeof content === "string" ? content : JSON.stringify(content), ...extra });

// Format aus tools/werkbank.py (shell)
const SHELL_FAIL = "Exit-Code: 1 · 14.2 s\n--- stdout ---\n✓ a.test.ts (3)\n✗ b.test.ts (1)\n Test Files  1 failed | 38 passed (39)\n      Tests  1 failed | 345 passed (346)\n   Duration  13.87s\n--- stderr ---\nnpm ERR! Test failed.\n";
const SHELL_OK = "Exit-Code: 0 · 0.3 s\n--- stdout ---\nhallo\n";

test("Befehlsausgabe wird in Exit-Code, Dauer, stdout und stderr zerlegt", () => {
  const p = shellParts(SHELL_FAIL)!;
  assert.equal(p.code, 1);
  assert.equal(p.sec, "14.2");
  assert.equal(p.timedOut, false);
  assert.match(p.stdout, /^✓ a\.test\.ts/);
  assert.match(p.stdout, /Duration  13\.87s$/);
  assert.equal(p.stderr, "npm ERR! Test failed.");
  assert.equal(p.cut, false);
  const q = shellParts("Exit-Code: 124 (Zeitlimit erreicht) · 300.0 s\n--- stdout ---\nx\n(Ausgabe gekürzt)\n")!;
  assert.equal(q.code, 124);
  assert.equal(q.timedOut, true);
  assert.equal(q.cut, true);
  assert.equal(q.stdout, "x");
  assert.equal(shellParts("Exit-Code: 0 · 0.1 s\n")!.stdout, "");
  assert.equal(shellParts("Fehler: leerer Befehl"), null);
});

test("gelber Haken nur bei einem gelaufenen Befehl mit Exit-Code ≠ 0", () => {
  assert.equal(exitWarn(step("shell", SHELL_FAIL)), true);
  assert.equal(exitWarn(step("shell", SHELL_OK)), false);
  assert.equal(exitWarn(step("shell", "Fehler: leerer Befehl", { status: "error" })), false);
  assert.equal(exitWarn(step("http_request", SHELL_FAIL)), false);
});

test("Befund Befehl: Exit-Badge und Testsumme bzw. letzte Zeile", () => {
  assert.deepEqual(befund(step("shell", SHELL_FAIL)), { badge: "Exit 1", tone: "err", text: "1 failed | 345 passed (346)" });
  assert.deepEqual(befund(step("shell", SHELL_OK)), { badge: "Exit 0", tone: "ok", text: "hallo" });
});

test("Befund HTTP: Status als Badge, Liste mit Status-Zählung, Objekt, Text", () => {
  const list = [{ id: 1, status: "success" }, { id: 2, status: "failed" }, { id: 3, status: "success" }];
  assert.deepEqual(befund(step("http_request", { status: 200, json: list })), { badge: "200", tone: "ok", text: "3 Einträge: 2 success, 1 failed" });
  assert.deepEqual(befund(step("http_request", { status: 200, json: { a: 1, status: "failed" } })), { badge: "200", tone: "ok", text: "Objekt mit 2 Feldern · status failed" });
  assert.deepEqual(befund(step("http_request", { status: 404, content_type: "text/plain", antwort: "a\nb" })), { badge: "404", tone: "err", text: "Text, 2 Zeilen" });
});

test("Befund Websuche: Treffer, Stufe, Engines und Ausfälle", () => {
  const r = { anfrage: "x", tiefe: "gruendlich", ergebnisse: [1, 2, 3, 4, 5, 6].map(i => ({ titel: `T${i}`, url: `https://a.example/${i}` })),
    engines_ok: ["bing", "duckduckgo", "brave"], engines_ausgefallen: { google: "CAPTCHA" } };
  assert.equal(befund(step("web_search", r))!.text, "6 Treffer · Gründlich · 3 Engines, google ausgefallen (CAPTCHA)");
  assert.equal(befund(step("web_search", "Keine Ergebnisse für „x“."))!.text, "Keine Ergebnisse für „x“.");
});

test("Befund Seite abrufen, Datei lesen, Datei schreiben, HA", () => {
  assert.equal(befund(step("web_fetch", "# SearXNG – Engines\nURL: https://x.example\n\nText"))!.text, "SearXNG – Engines · 4 Zeilen");
  assert.equal(befund(step("file_read", "a\nb\nc"))!.text, "3 Zeilen · 5 B");
  const diff = { dateien: [{ pfad: "n.md", ordner: "", status: "geaendert", plus: 2, minus: 1 }], plus: 2, minus: 1 };
  assert.equal(befund(step("file_write", { ok: true, datei: "n.md", groesse: 1834, aktion: "geändert" }, { diff }))!.text, "geändert · +2 −1 Zeilen");
  assert.equal(befund(step("ha_ws", { stand: "x", voelker: [{ name: "Volk 1" }, { name: "Volk 3" }] }))!.text, "2 voelker: Volk 1, Volk 3");
  assert.equal(befund(step("ha_service", { ok: true }))!.text, "ausgeführt");
  assert.equal(befund(step("code_read", "x")), null);   // ohne Regel keine Zeile
  assert.equal(befund(step("shell", "", { status: "running" })), null);
});

test("Befund Fehler: Meldung ohne „Fehler:“, bei Pflichtfeldern nur der erste Satz", () => {
  const c = "Fehler: Pflichtfeld „pfad“ fehlt. Gesendet: datei. Bitte die Feldnamen aus der Werkzeugbeschreibung verwenden.";
  assert.deepEqual(befund(step("file_read", c, { status: "error" })), { err: true, text: "Pflichtfeld „pfad“ fehlt" });
  assert.deepEqual(befund(step("web_fetch", "Fehler: Zeitüberschreitung", { status: "error" })), { err: true, text: "Zeitüberschreitung" });
});

test("fehlende Pflichtfelder aus der Meldung von toolargs.py", () => {
  assert.deepEqual(missingFields("Fehler: Pflichtfeld „pfad“ fehlt. Gesendet: datei."), ["pfad"]);
  assert.deepEqual(missingFields("Fehler: Pflichtfelder „url“, „methode“ fehlen. Gesendet: nichts."), ["url", "methode"]);
  assert.deepEqual(missingFields("Fehler: HTTP 500"), []);
});

test("Leser: Trefferliste, Tabelle, Spalten eine Ebene tief", () => {
  assert.equal(isHits([{ titel: "A", url: "https://a.example" }, { title: "B", url: "https://b.example" }]), true);
  assert.equal(isHits([{ titel: "A" }]), false);
  assert.equal(isTable([{ a: 1 }, { a: 2 }]), true);
  assert.equal(isTable([{ a: 1 }, 2]), false);
  const rows = [{ id: "v1", koenigin: { jahrgang: 2025, farbe: "blau" }, waben: 10 }, { id: "v4", koenigin: { jahrgang: 2026 }, extra: true }];
  assert.deepEqual(columns(rows).map(p => p.join(".")), ["id", "koenigin.jahrgang", "koenigin.farbe", "waben", "extra"]);
  const pl = [{ id: 1, project_id: 42, web_url: "https://gitlab.example/p/1", status: "success" }];
  assert.deepEqual(columns(pl).map(p => p.join(".")), ["id", "status", "project_id", "web_url"]);
});

test("Leser: einfache Werte lesbar, voller Wert im Tooltip", () => {
  assert.equal(shown(true).text, "ja");
  assert.equal(shown(1.5).text, "1,5");
  assert.equal(shown(null).kind, "faint");
  assert.equal(shown("2026-12-19").text, "19.12.2026");
  assert.equal(shown("2026-12-23T08:41:00Z").text, "23.12.2026, 09:41");
  assert.deepEqual(shown("9f3c2a1b4e5d6f708192a3b4c5d6e7f8091a2b3c"), { text: "9f3c2a1b", title: "9f3c2a1b4e5d6f708192a3b4c5d6e7f8091a2b3c" });
  assert.deepEqual(shown("https://gitlab.example/api/v4/x?ref=dev"), { text: "gitlab.example/api/v4/x?ref=dev", title: "https://gitlab.example/api/v4/x?ref=dev", kind: "link" });
  assert.deepEqual(shown("failed", "status"), { text: "failed", kind: "badge", tone: "err" });
  assert.equal(shown("failed", "name").kind, undefined);
});

test("Leser: Vorschau, gekürzter Text, eingeklappter Inhalt, Rohdaten", () => {
  assert.equal(preview({ standort: "garten", mit: true, liste: [1, 2] }), "{ standort garten, mit ja, liste [2] }");
  assert.equal(preview([1, 2, 3]), "3 Einträge");
  const s = Array.from({ length: 12 }, (_, i) => `z${i}`).join("\n");
  assert.deepEqual(clipLines(s, false), { text: "z0\nz1\nz2\nz3\nz4\nz5\nz6\nz7", hidden: 4 });
  assert.equal(clipLines(s, true).hidden, 0);
  assert.equal(foldedText("a\nb\n"), "2 Zeilen, 4 B");
  assert.equal(rawText({ args: { a: 1 }, content: "{\"b\":2}" }), 'Eingabe\n{\n  "a": 1\n}\n\nErgebnis\n{\n  "b": 2\n}');
  assert.equal(rawText({ args: {}, content: "Zeile 1\nZeile 2" }), "Eingabe\n{}\n\nErgebnis\nZeile 1\nZeile 2");
  assert.equal(parseResult("[kein json"), "[kein json");
});

// Echte Meldungen aus toolargs.normalize (fix/http-werkzeug-searchtest, erzeugt am 28.12.2026)
const TA = {
  vorschlagPflicht: "Fehler: „name“ ist kein Feld von code_write – meintest du „pfad“ (Pfad im Repo, relativ)? Felder von code_write: pfad (Pflicht, Text): Pfad im Repo, relativ.; inhalt (Pflicht, Text): Neuer Inhalt der Datei. Nichts ausgeführt – bitte mit den richtigen Namen erneut aufrufen.",
  vorschlagOptional: "Fehler: „speicher_als“ ist kein Feld von http_request – meintest du „speichern_als“ (Dateiname im Arbeitsbereich (Antwort nicht in den Kontext))? Felder von http_request: url (Pflicht, Text): Adresse; methode (eines von GET|POST); speichern_als (Text): Dateiname im Arbeitsbereich (Antwort nicht in den Kontext). Nichts ausgeführt – bitte mit den richtigen Namen erneut aufrufen.",
  gemischt: "Fehler: „foo“ ist kein Feld von code_write. „bar“ ist kein Feld von code_write. Pflichtfelder „pfad“, „inhalt“ fehlen. Felder von code_write: pfad (Pflicht, Text): Pfad im Repo, relativ.; inhalt (Pflicht, Text): Neuer Inhalt der Datei. Nichts ausgeführt – bitte mit den richtigen Namen erneut aufrufen.",
  ohneVorschlag: "Fehler: „zzz“ ist kein Feld von file_read. Felder von file_read: pfad (Pflicht, Text): Dateiname. Nichts ausgeführt – bitte mit den richtigen Namen erneut aufrufen.",
  nurFehlt: "Fehler: Pflichtfeld „pfad“ fehlt. Gesendet: datei. Felder von file_read: pfad (Pflicht, Text): Dateiname. Nichts ausgeführt – bitte mit den richtigen Namen erneut aufrufen.",
  alt: "Fehler: Pflichtfeld „pfad“ fehlt. Gesendet: datei. Bitte die Feldnamen aus der Werkzeugbeschreibung verwenden.",
};

test("neue Meldung: falsch benanntes Feld mit Vorschlag, Vorschlag fehlt nur als Pflichtfeld", () => {
  assert.deepEqual(argProblems(TA.vorschlagPflicht, { name: "a.md", inhalt: "x" }), {
    unknown: { name: "pfad" }, missing: ["pfad"],
    summary: "„name“ ist kein Feld von code_write – meintest du „pfad“ (Pfad im Repo, relativ)?" });
  const o = argProblems(TA.vorschlagOptional, { url: "https://x.example", speicher_als: "log.txt" })!;
  assert.deepEqual(o.unknown, { speicher_als: "speichern_als" });
  assert.deepEqual(o.missing, []);   // speichern_als ist kein Pflichtfeld
  assert.equal(o.summary, "„speicher_als“ ist kein Feld von http_request – meintest du „speichern_als“ (Dateiname im Arbeitsbereich (Antwort nicht in den Kontext))?");
  // schon gesendet: dann nicht „fehlt“
  assert.deepEqual(argProblems(TA.vorschlagPflicht, { name: "a.md", pfad: "b.md" })!.missing, []);
});

test("Mischform, ohne Vorschlag und alte Meldung", () => {
  assert.deepEqual(argProblems(TA.gemischt, { foo: "1", bar: "2" }), { unknown: { foo: "", bar: "" }, missing: ["pfad", "inhalt"],
    summary: "„foo“ ist kein Feld von code_write. „bar“ ist kein Feld von code_write. Pflichtfelder „pfad“, „inhalt“ fehlen" });
  assert.deepEqual(argProblems(TA.ohneVorschlag, { pfad: "a", zzz: "1" }), { unknown: { zzz: "" }, missing: [], summary: "„zzz“ ist kein Feld von file_read" });
  assert.deepEqual(argProblems(TA.nurFehlt, { datei: "" }), { unknown: {}, missing: ["pfad"], summary: "Pflichtfeld „pfad“ fehlt" });
  assert.deepEqual(argProblems(TA.alt), { unknown: {}, missing: ["pfad"], summary: "Pflichtfeld „pfad“ fehlt" });
  assert.equal(argProblems("Fehler: HTTP 500"), null);
  assert.deepEqual(missingFields(TA.vorschlagPflicht, { name: "a" }), ["pfad"]);
});

test("Befundzeile zeigt bei der neuen Meldung nur den ersten Teil", () => {
  const m = step("code_write", TA.vorschlagPflicht, { status: "error", args: { name: "a.md", inhalt: "x" } });
  assert.deepEqual(befund(m), { err: true, text: "„name“ ist kein Feld von code_write – meintest du „pfad“ (Pfad im Repo, relativ)?" });
  assert.deepEqual(befund(step("file_read", TA.ohneVorschlag, { status: "error" })), { err: true, text: "„zzz“ ist kein Feld von file_read" });
});

test("nur http(s) wird ein Link", () => {
  assert.equal(linkable("https://a.example/x"), true);
  assert.equal(linkable("http://a.example"), true);
  assert.equal(linkable("javascript:alert(1)"), false);
  assert.equal(linkable(" JavaScript:alert(1)"), false);
  assert.equal(linkable("data:text/html,<b>x</b>"), false);
  // eine Liste mit fremder Adresse bleibt eine Trefferliste, der Titel wird aber kein Link (toolcard.ts)
  assert.equal(isHits([{ title: "x", url: "javascript:alert(1)" }]), true);
});

// Werkzeugaufrufe zwischen zwei Texten zu einer Zeile zusammenfassen: was hineinkommt, was einzeln bleibt, was da steht.
import { test } from "node:test";
import assert from "node:assert/strict";
import { findBlocks, groupable, isWrite, sectionText, silentAssistant, stepTarget, summarize } from "../src/toolgroups";
import { setLang } from "../src/i18n";

let n = 0;
const tool = (name: string, extra: any = {}) => ({ id: `t${++n}`, role: "tool", name, args: {}, status: "ok", ms: 50, schreibend: false, ...extra });
const read = (pfad: string, extra: any = {}) => tool("code_read", { args: { pfad }, icon: "mdi:file-eye-outline", ...extra });
const web = (anfrage: string, extra: any = {}) => tool("web_search", { args: { anfrage }, ...extra });
const call = (reasoning = "") => ({ role: "assistant", content: "", tool_calls: [{}], ...(reasoning ? { reasoning } : {}) });
const say = (content: string) => ({ role: "assistant", content });
const user = { role: "user", content: "schau mal" };

/** Je Block die Zeilen: Zahl = Abschnitt mit so vielen Aufrufen, Name = einzelne Karte, „~“ = Gedanken. */
const shape = (msgs: any[]) => [...findBlocks(msgs).values()].map(b => b.rows.map(r =>
  r.kind === "section" ? r.calls.length : r.kind === "single" ? r.m.name : "~"));

test("verschiedene Aufrufe zwischen zwei Texten werden eine Zeile, auch über mehrere Modellrunden", () => {
  const msgs = [user, call(), read("a"), web("x"), call(), read("b"), say("Gefunden."), call(), web("y"), say("Fertig.")];
  assert.deepEqual(shape(msgs), [[3], [1]]);
  const b = findBlocks(msgs);
  assert.deepEqual([...b.keys()], [1, 7]);
  assert.equal(b.get(1)!.end, 6);   // dort steht der Text
  assert.equal(b.get(7)!.end, 9);
});

test("Schreibendes, Freigaben, Abgelehntes und Fehler bleiben einzeln, an ihrer Stelle", () => {
  assert.deepEqual(shape([read("a"), read("b"), tool("code_edit", { schreibend: true }), read("a")]), [[2, "code_edit", 1]]);
  assert.deepEqual(shape([web("a"), web("b", { status: "error" }), web("c")]), [[1, "web_search", 1]]);
  assert.deepEqual(shape([web("a"), tool("http_request", { freigabe: true })]), [[1, "http_request"]]);
  assert.equal(groupable(tool("x", { status: "denied" })), false);
  assert.equal(groupable(tool("mail_list", { change: { x: 1 } })), false);
  for (const x of ["unterchat_starten", "rueckfrage_stellen", "code_ordner_anfragen", "connect_form", "file_write"]) {
    assert.equal(groupable(tool(x)), false, x);
  }
});

test("neu entstandene Dateien bleiben sichtbar", () => {
  assert.equal(groupable(tool("werkbank_fetch", { files: [{ name: "bericht.pdf", aktion: "erstellt" }] })), false);
  assert.equal(groupable(tool("werkbank_fetch", { files: [] })), true);
});

test("Befehle kommen mit in die Zeile, außer mit Exit-Code ≠ 0, Freigabe oder Fehler", () => {
  const sh = (code: number, x: any = {}) => tool("shell", { schreibend: true, args: { befehl: "ls -la\npwd" }, content: `Exit-Code: ${code} · 0.2 s\n--- stdout ---\nok\n`, ...x });
  assert.deepEqual(shape([read("a"), sh(0), sh(0), sh(1), sh(0)]), [[3, "shell", 1]]);
  assert.equal(groupable(sh(0, { freigabe: true })), false);
  assert.equal(groupable(sh(0, { status: "error" })), false);
  assert.equal(groupable(sh(0, { automode: { grund: "ok" } })), true);
  assert.equal(groupable(sh(0, { status: "running", content: "" })), true);
  assert.equal(sectionText([sh(0), sh(0)]), "2 Befehle ausgeführt");
  assert.equal(summarize([sh(0)]).target, "ls -la");
});

test("laufender Aufruf steht im Abschnitt; scheitert er, wird er eine eigene Karte", () => {
  const w = web("b", { status: "running", ms: 0 });
  assert.deepEqual(shape([web("a"), w]), [[2]]);
  assert.deepEqual(shape([web("a"), { ...w, status: "error" }]), [[1, "web_search"]]);
});

test("Gedanken trennen nicht und stehen aufgeklappt an ihrer Stelle", () => {
  const rows = findBlocks([call("erst"), read("a"), call("dann"), read("b"), call("noch")]).get(0)!.rows;
  assert.equal(rows.length, 1);
  const items = rows[0].kind === "section" ? rows[0].items.map(x => "call" in x ? x.call.args.pfad : `~${x.thought}`) : [];
  assert.deepEqual(items, ["~erst", "a", "~dann", "b", "~noch"]);
  assert.deepEqual(shape([call("vor dem Schreiben"), tool("code_write")]), [["~", "code_write"]]);
});

test("eine laufende Nachricht, ein Fehler oder ein Commit ist nicht still", () => {
  assert.equal(silentAssistant(call()), true);
  assert.equal(silentAssistant({ ...call(), streaming: true }), false);
  assert.equal(silentAssistant({ role: "assistant", content: "", error: "kaputt" }), false);
  assert.equal(silentAssistant({ role: "assistant", content: "", code_commit: {} }), false);
  assert.deepEqual(shape([read("a"), { role: "assistant", content: "", error: "kaputt" }, read("b")]), [[1], [1]]);
});

test("Schrittliste macht keine eigene Zeile, geht aber nicht verloren", () => {
  const p = () => tool("progress_update");
  assert.deepEqual(shape([p(), tool("code_write"), p(), tool("code_write")]), [["code_write", "code_write"]]);
  assert.deepEqual(shape([p(), read("a")]), [[2]]);
  assert.deepEqual(shape([p()]), [[1]]);
  assert.equal(sectionText([p(), read("a")]), "1 Datei gelesen");
  assert.equal(sectionText([p()]), "Schrittliste aktualisiert");
});

test("Zwischenprompt-Einordnen ist unsichtbar; ein Block nur daraus ist leer", () => {
  assert.deepEqual(shape([read("a"), tool("zwischenprompt_einordnen"), read("b")]), [[2]]);
  assert.deepEqual(shape([call(), tool("zwischenprompt_einordnen"), say("x")]), [[]]);
});

test("ältere Schritte ohne Merkmal: Schreibendes am Namen oder an der Methode erkannt", () => {
  assert.equal(isWrite({ role: "tool", name: "http_request", args: { url: "http://x", methode: "post" } }), true);
  assert.equal(isWrite({ role: "tool", name: "http_request", args: { url: "http://x" } }), false);
  assert.equal(isWrite({ role: "tool", name: "x", automode: { grund: "ok" } }), true);
  assert.equal(isWrite({ role: "tool", name: "shell", args: {} }), true);
});

test("Text: Arten in Reihenfolge, gleiche Datei zählt einmal, unbekannte Werkzeuge mit Namen", () => {
  assert.equal(sectionText([read("a"), web("x"), read("b"), read("a"), web("y"), read("c")]), "3 Dateien gelesen, 2-mal im Web gesucht");
  assert.equal(sectionText([web("x")]), "Im Web gesucht");
  const wiki = () => tool("mcp_wiki", { label: "Wiki: suche" });
  assert.equal(sectionText([wiki(), wiki()]), "Wiki: suche (2-mal)");
  assert.equal(sectionText([read("a"), web("x"), tool("ha_states"), wiki(), wiki()]),
    "1 Datei gelesen, im Web gesucht, Home Assistant abgefragt und 2 weitere Schritte");
});

test("Text auf Englisch", () => {
  setLang("en");
  try { assert.equal(sectionText([read("a"), read("b"), web("x"), web("y")]), "Read 2 files, searched the web 2 times"); }
  finally { setLang("de"); }
});

test("Zusammenfassung: fertige Aufrufe, Ziel nur bei einem, laufender Aufruf, Dauer", () => {
  const run = web("c", { status: "running", ms: 0 });
  const s = summarize([read("a", { ms: 100 }), web("b", { ms: 300 }), run]);
  assert.equal(s.text, "1 Datei gelesen, im Web gesucht");
  assert.equal(s.running, run);
  assert.equal(s.ms, 400);
  assert.equal(s.target, "");
  assert.equal(summarize([read("src/a.ts")]).target, "src/a.ts");
  assert.equal(summarize([run]).text, "");
});

test("stepTarget: Host bei URLs, sonst der Argumenttext", () => {
  assert.equal(stepTarget(tool("x", { args: { url: "http://searx.example:8080/search?q=x" } })), "searx.example:8080");
  assert.equal(stepTarget(tool("ha_state", { args: { entity_id: "light.flur" } })), "light.flur");
  assert.equal(stepTarget(tool("x", { args: { url: "http://[kaputt" } })), "http://[kaputt");
});

// Gleiche Werkzeugaufrufe hintereinander zusammenfassen: wann eine Gruppe entsteht, wann sie endet, was die Zeile zeigt.
import { test } from "node:test";
import assert from "node:assert/strict";
import { findGroups, groupable, isWrite, stepTarget, summarize } from "../src/toolgroups";

let n = 0;
const http = (q: string, extra: any = {}) => ({ id: `t${++n}`, role: "tool", name: "http_request", label: "HTTP-Anfrage", icon: "mdi:api",
  args: { url: `http://searx.local:8080/search?q=${q}` }, status: "ok", ms: 100, schreibend: false, ...extra });
const tool = (name: string, extra: any = {}) => ({ id: `t${++n}`, role: "tool", name, args: {}, status: "ok", ms: 50, schreibend: false, ...extra });
const call = (reasoning = "") => ({ role: "assistant", content: "", tool_calls: [{}], ...(reasoning ? { reasoning } : {}) });
const say = (content: string) => ({ role: "assistant", content });
const user = { role: "user", content: "such mal" };

/** Startindex → Anzahl Aufrufe, kompakt zum Vergleichen. */
const shape = (msgs: any[]) => [...findGroups(msgs).values()].map(g => [g.start, g.calls.length]);

test("16 gleiche Anfragen über mehrere Modellrunden werden eine Gruppe", () => {
  const msgs: any[] = [user];
  for (let i = 0; i < 16; i++) msgs.push(call(), http(`q${i}`));
  msgs.push(say("Fertig."));
  const g = [...findGroups(msgs).values()];
  assert.equal(g.length, 1);
  assert.equal(g[0].calls.length, 16);
  assert.equal(g[0].start, 2);
  assert.equal(g[0].end, 33);   // danach kommt die Antwort
});

test("erst ab drei Aufrufen, zwei bleiben einzeln", () => {
  assert.deepEqual(shape([user, call(), http("a"), http("b"), say("x")]), []);
  assert.deepEqual(shape([user, call(), http("a"), http("b"), http("c")]), [[2, 3]]);
});

test("anderes Werkzeug trennt: HTTP → Matrix → HTTP sind drei Zeilen", () => {
  const msgs = [user, call(), http("a"), http("b"), http("c"), call(), tool("matrix_lesen"), tool("matrix_lesen"), tool("matrix_lesen"),
    call(), http("d"), http("e"), http("f")];
  assert.deepEqual(shape(msgs), [[2, 3], [6, 3], [10, 3]]);
});

test("anderer Zugang oder Konnektor beim selben Werkzeug trennt", () => {
  const a = (q: string) => http(q, { args: { url: `https://a.example/${q}`, zugang: "A" } });
  const b = (q: string) => http(q, { args: { url: `https://a.example/${q}`, zugang: "B" } });
  assert.deepEqual(shape([a("1"), a("2"), a("3"), b("4"), b("5"), b("6")]), [[0, 3], [3, 3]]);
  const k = (c: string) => tool("mcp_x_suche", { connector: c });
  assert.deepEqual(shape([k("Wiki"), k("Wiki"), k("Wiki"), k("Jira")]), [[0, 3]]);
});

test("sichtbarer Modelltext trennt, Gedanken allein nicht (sie landen in der Gruppe)", () => {
  assert.deepEqual(shape([http("a"), http("b"), say("Zwischenstand"), http("c"), http("d")]), []);
  const msgs = [http("a"), call("erst a"), http("b"), call("dann b"), http("c")];
  const g = [...findGroups(msgs).values()][0];
  assert.equal(g.calls.length, 3);
  assert.deepEqual(g.thoughts, ["erst a", "dann b"]);
  assert.deepEqual(shape([http("a"), http("b"), { role: "assistant", content: "", error: "kaputt" }, http("c")]), []);
});

test("nicht nach URL/Ziel trennen", () => {
  const msgs = [http("a"), http("b", { args: { url: "https://other.example/x" } }), http("c")];
  const g = [...findGroups(msgs).values()][0];
  assert.equal(g.calls.length, 3);
  assert.deepEqual(summarize(g.calls).targets, ["searx.local:8080", "other.example"]);
});

test("Schreibendes und Freigaben bleiben einzeln und unterbrechen die Gruppe", () => {
  const post = http("p", { args: { url: "http://x/y", methode: "POST" }, schreibend: true });
  assert.deepEqual(shape([http("a"), http("b"), post, http("c"), http("d")]), []);
  const asked = http("q", { freigabe: true });
  assert.deepEqual(shape([http("a"), http("b"), http("c"), asked, http("d")]), [[0, 3]]);
  assert.equal(groupable(tool("mail_senden", { change: { x: 1 } })), false);
  assert.equal(groupable(tool("x", { status: "denied" })), false);
  assert.equal(groupable(tool("unterchat_starten")), false);
});

test("ältere Schritte ohne Merkmal: HTTP mit POST gilt als schreibend", () => {
  const old = { role: "tool", name: "http_request", args: { url: "http://x", methode: "post" } };
  assert.equal(isWrite(old), true);
  assert.equal(isWrite({ role: "tool", name: "http_request", args: { url: "http://x" } }), false);
  assert.equal(isWrite({ role: "tool", name: "x", automode: { grund: "ok" } }), true);
});

test("Zwischenprompt-Einordnen ist unsichtbar und trennt nichts", () => {
  assert.deepEqual(shape([http("a"), tool("zwischenprompt_einordnen"), http("b"), http("c")]), [[0, 3]]);
});

test("Zusammenfassung: Status, Dauer, Ziele, verschiedene Anfragen, laufender Aufruf", () => {
  const calls = [http("a"), http("a"), http("b", { status: "error", ms: 300 }), http("c", { status: "running", ms: 0 })];
  const s = summarize(calls);
  assert.equal(s.count, 4);
  assert.equal(s.ok, 2);
  assert.equal(s.errors, 1);
  assert.equal(s.running, calls[3]);
  assert.equal(s.ms, 500);
  assert.equal(s.distinct, 3);
  assert.deepEqual(s.targets, ["searx.local:8080"]);
  assert.equal(s.label, "HTTP-Anfrage");
});

test("stepTarget: Host bei URLs, sonst der Argumenttext", () => {
  assert.equal(stepTarget(http("x")), "searx.local:8080");
  assert.equal(stepTarget(tool("ha_state", { args: { entity_id: "light.flur" } })), "light.flur");
  assert.equal(stepTarget(tool("x", { args: { url: "http://[kaputt" } })), "http://[kaputt");
});

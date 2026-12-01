// Zugangsprobleme im Chat: offene Hinweise aus dem Feld `problem`, behoben, geschlossen, neuester je Zugang.
import { test } from "node:test";
import assert from "node:assert/strict";
import { clock, hintKey, lastTurn, openProblems, solved, type Problem } from "../src/credhint";

const locked: Problem = { kind: "locked", cred_id: "kmx", cred: "GWDG Matrix", cred_type: "matrix", at: 100 };
const tool = (id: string, status: string, problem?: any, args: any = {}) => ({ id, role: "tool", status, problem, args });

test("nur der letzte Durchgang zählt", () => {
  const msgs = [{ role: "user" }, tool("t1", "error", locked), { role: "user" }, tool("t2", "ok")];
  assert.equal(lastTurn(msgs).length, 1);
  assert.deepEqual(openProblems(msgs, { now: 200 }), []);
  const p = openProblems([{ role: "user" }, tool("t1", "error", locked)], { now: 200 });
  assert.equal(p.length, 1);
  assert.equal(p[0].step_id, "t1");
});

test("je Zugang ein Hinweis, der neueste; ohne Feld kein Hinweis", () => {
  const later = { ...locked, at: 150 };
  const p = openProblems([{ role: "user" }, tool("t1", "error", locked), tool("t2", "error"), tool("t3", "error", later)], { now: 200 });
  assert.deepEqual(p.map(x => [x.step_id, x.at]), [["t3", 150]]);
  assert.deepEqual(openProblems([{ role: "user" }, tool("t1", "error", { ...locked, kind: "anders" })], { now: 1 }), []);
});

test("behoben: entsperrt, Prüfung danach ok, Wartezeit vorbei", () => {
  assert.equal(solved(locked, { now: 0, unlocked: { kmx: true } }), true);
  assert.equal(solved(locked, { now: 0, unlocked: { kmx: false } }), false);
  const auth: Problem = { ...locked, kind: "auth" };
  assert.equal(solved(auth, { now: 0, checks: { kmx: { ok: true, at: 90 } } }), false);  // Prüfung vor dem Fehler
  assert.equal(solved(auth, { now: 0, checks: { kmx: { ok: true, at: 120 } } }), true);
  const busy: Problem = { ...locked, kind: "throttled", until: 160 };
  assert.equal(solved(busy, { now: 159 }), false);
  assert.equal(solved(busy, { now: 160 }), true);
  assert.equal(solved({ ...locked, kind: "blocked" }, { now: 1e12 }), false);
});

test("geschlossen bleibt geschlossen – bis zum nächsten Fehler", () => {
  const msgs = [{ role: "user" }, tool("t1", "error", locked)];
  assert.deepEqual(openProblems(msgs, { now: 0, dismissed: new Set([hintKey(locked)]) }), []);
  const again = [...msgs, tool("t2", "error", { ...locked, at: 300 })];
  assert.equal(openProblems(again, { now: 0, dismissed: new Set([hintKey(locked)]) }).length, 1);
});

test("späterer Erfolg mit demselben Zugang hebt den Hinweis auf", () => {
  const msgs = [{ role: "user" }, tool("t1", "error", { ...locked, kind: "throttled", until: 9e9 }), tool("t2", "ok", undefined, { zugang: "gwdg matrix" })];
  assert.deepEqual(openProblems(msgs, { now: 0 }), []);
});

test("Uhrzeit in Berlin", () => {
  assert.equal(clock(Date.UTC(2026, 11, 1, 13, 5) / 1000), "14:05");
});

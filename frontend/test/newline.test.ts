// „Neu“-Linie: vor welchem Eintrag sie steht, und wann es keine gibt.
import { test } from "node:test";
import assert from "node:assert/strict";
import { firstNew } from "../src/newline";

const u = (id: string, created: number) => ({ id, role: "user", content: "x", created });
const a = (id: string, created: number, extra: any = {}) => ({ id, role: "assistant", content: "x", created, ...extra });
const s = (id: string, created: number, extra: any = {}) => ({ id, role: "tool", name: "web_search", status: "ok", created, ...extra });

test("vor dem ersten Eintrag nach dem letzten Blick", () => {
  assert.equal(firstNew([u("1", 10), a("2", 11), s("3", 30), a("4", 31)], 20), "3");
});

test("keine Linie: nichts Neues, nie geöffnet, alles neu", () => {
  const msgs = [u("1", 10), a("2", 11)];
  assert.equal(firstNew(msgs, 20), "");
  assert.equal(firstNew(msgs, 0), "");
  assert.equal(firstNew(msgs, undefined), "");
  assert.equal(firstNew(msgs, 5), "");
  assert.equal(firstNew([], 5), "");
});

test("Antwort, die vor dem letzten Blick begann und danach fertig wurde, ist neu", () => {
  assert.equal(firstNew([u("1", 10), a("2", 11, { ended: 40 })], 20), "2");
  assert.equal(firstNew([u("1", 10), a("2", 11, { streaming: true })], 20), "2");
  assert.equal(firstNew([u("1", 10), s("2", 19, { ms: 5000 })], 20), "2");
  assert.equal(firstNew([u("1", 10), a("2", 11, { ended: 15 })], 20), "");
});

test("eigene Nachrichten und stille Einträge zählen nicht", () => {
  const still = { id: "3", role: "assistant", content: "", tool_calls: [{}], created: 31 };
  assert.equal(firstNew([u("1", 10), u("2", 30), still, s("4", 32)], 20), "4");
  assert.equal(firstNew([u("1", 10), u("2", 30)], 20), "");
});

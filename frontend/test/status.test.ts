// Status-Punkte der Seitenleiste (status.ts) ohne Browser.
import { test } from "node:test";
import assert from "node:assert/strict";
import { chatStatus, rollup } from "../src/status";

test("ein Chat: Eingabe nötig vor Fehler vor arbeitet vor ungelesen", () => {
  assert.equal(chatStatus({}), "");
  assert.equal(chatStatus({ unread: true }), "unread");
  assert.equal(chatStatus({ unread: true, working: true }), "working");
  assert.equal(chatStatus({ working: true, error: true }), "error");
  assert.equal(chatStatus({ error: true, action: true, unread: true, working: true }), "action");
});

test("eine Gruppe zeigt das Dringendste, eine leere nichts", () => {
  assert.equal(rollup([]), "");
  assert.equal(rollup(["", ""]), "");
  assert.equal(rollup(["working", "unread"]), "unread");
  assert.equal(rollup(["working", ""]), "working");
  assert.equal(rollup(["unread", "action", "error"]), "action");
  assert.equal(rollup(["working", "error"]), "error");
});

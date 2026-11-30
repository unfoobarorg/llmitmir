// Herkunft einer Karte aus einer Teilaufgabe: Namen mit Rücklink auf die richtige Teilaufgabe (Rückmeldung K1).
import { test } from "node:test";
import assert from "node:assert/strict";
import { subPath } from "../src/subpath";

const twoLevels = { chat_id: "C", chain: ["A", "B"], sub_path: ["Reise", "Preise"] };

test("im Hauptchat: beide Ebenen, jeder Name führt zu seiner Teilaufgabe", () => {
  assert.deepEqual(subPath(twoLevels, "A", "Teilaufgabe"), [["Reise", "B"], ["Preise", "C"]]);
});

test("in der Teilaufgabe dazwischen: nur die eigene Teilaufgabe darunter", () => {
  assert.deepEqual(subPath(twoLevels, "B", "Teilaufgabe"), [["Preise", "C"]]);
});

test("eine Ebene und ältere Freigaben ohne sub_path: Name der Teilaufgabe, sonst Ersatztext", () => {
  assert.deepEqual(subPath({ chat_id: "B", chain: ["A"], sub_title: "Hotels" }, "A", "Teilaufgabe"), [["Hotels", "B"]]);
  assert.deepEqual(subPath({ chat_id: "B", chain: ["A"] }, "A", "Teilaufgabe"), [["Teilaufgabe", "B"]]);
});

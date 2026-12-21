// Code-Änderungen als Diff: Eingabe prüfen, Zeilennummern, Ordner, Pfade, Größen.
import { test } from "node:test";
import assert from "node:assert/strict";
import { diffSet, numberRows, opensItself, showFolder, sizeText, splitPath } from "../src/difflogic";

test("diffSet: nur brauchbare Dateien und Felder", () => {
  assert.equal(diffSet(null), null);
  assert.equal(diffSet({ dateien: [] }), null);
  assert.equal(diffSet({ dateien: "x" }), null);
  const s = diffSet({ dateien: [{ ordner: "r", pfad: "a.py", status: "neu", plus: 3, minus: -1, rows: [["+", "x"], ["?", "y"], "z"], extra: 1 },
    { pfad: "" }, { ordner: "r", pfad: "b.png", status: "komisch", grund: "bin", groesse: [5, "x"] }], plus: 3, minus: 0, commit_fehler: 1 });
  assert.deepEqual(s, { dateien: [
    { ordner: "r", pfad: "a.py", status: "neu", plus: 3, minus: 0, rows: [["+", "x"]] },
    { ordner: "r", pfad: "b.png", status: "geaendert", plus: 0, minus: 0, grund: "bin", groesse: [5, null] }],
  plus: 3, minus: 0, commit_fehler: true });
  assert.deepEqual(diffSet({ dateien: [], mehr: 4, plus: 4 }), { dateien: [], plus: 4, minus: 0, mehr: 4 });
});

test("Zeilennummern: gleich, entfernt, neu und ausgelassene Zeilen", () => {
  const rows = numberRows([["…", 7], [" ", "z7"], ["-", "alt"], ["+", "neu"], ["+", "neu2"], [" ", "z9"], ["…", 3]]);
  assert.deepEqual(rows, [
    { op: "…", text: "", skip: 7 }, { op: " ", text: "z7", a: 8, b: 8 }, { op: "-", text: "alt", a: 9 },
    { op: "+", text: "neu", b: 9 }, { op: "+", text: "neu2", b: 10 }, { op: " ", text: "z9", a: 10, b: 11 },
    { op: "…", text: "", skip: 3 }]);
  assert.deepEqual(numberRows(undefined), []);
});

test("Ordner nur bei mehreren Ordnern, Pfad in Ordner und Name", () => {
  const one = diffSet({ dateien: [{ ordner: "r", pfad: "a" }, { ordner: "r", pfad: "b" }] })!;
  const two = diffSet({ dateien: [{ ordner: "r", pfad: "a" }, { ordner: "s", pfad: "a" }] })!;
  assert.equal(showFolder(one), false);
  assert.equal(showFolder(two), true);
  assert.deepEqual(splitPath("src/lib/a.ts"), { dir: "src/lib/", name: "a.ts" });
  assert.deepEqual(splitPath("README.md"), { dir: "", name: "README.md" });
});

test("kleiner Schritt öffnet sich selbst, großer und mehrere Dateien nicht", () => {
  const rows = (n: number) => Array.from({ length: n }, (_, i) => ["+", `z${i}`]);
  assert.equal(opensItself(diffSet({ dateien: [{ pfad: "a", rows: rows(3) }] })!), true);
  assert.equal(opensItself(diffSet({ dateien: [{ pfad: "a", rows: rows(40) }] })!), false);
  assert.equal(opensItself(diffSet({ dateien: [{ pfad: "a", rows: rows(2) }, { pfad: "b", rows: rows(2) }] })!), false);
  assert.equal(opensItself(diffSet({ dateien: [{ pfad: "a", grund: "bin" }] })!), false);
});

test("Größen", () => {
  assert.equal(sizeText(812), "812 B");
  assert.equal(sizeText(1434), "1,4 KB");
  assert.equal(sizeText(1434, false), "1.4 KB");
  assert.equal(sizeText(2.1 * 1048576), "2,1 MB");
  assert.equal(sizeText(null), "");
});

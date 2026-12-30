// Allgemeiner Auswahl-Dialog und GitLab-Projektauswahl: Logik ohne Browser.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { appendUnique, changed, loadView, outsideList, searchTerm, toSelection, toggled } from "../src/picklogic";
import { hasProjectPick, itemToProject, projectNames, projectToItem, projectsSummary } from "../src/gitlablogic";

const it = (k: string) => ({ key: k, name: k.toUpperCase() });
const src = (f: string) => readFileSync(join(process.cwd(), "frontend", "src", f), "utf8");

test("toggled ändert die alte Auswahl nicht", () => {
  const a = toSelection([it("a")]); const b = toggled(a, it("b")); const c = toggled(b, it("a"));
  assert.deepEqual([...a.keys()], ["a"]); assert.deepEqual([...b.keys()], ["a", "b"]); assert.deepEqual([...c.keys()], ["b"]);
});

test("appendUnique lässt Doppelte weg, auch innerhalb der neuen Seite", () => {
  assert.deepEqual(appendUnique([it("a")], [it("a"), it("b"), it("b")]).map(i => i.key), ["a", "b"]);
});

test("outsideList: gewählt, aber nicht in der Liste", () => {
  assert.deepEqual(outsideList(toSelection([it("a"), it("z")]), [it("a"), it("b")]).map(i => i.key), ["z"]);
});

test("changed ignoriert die Reihenfolge", () => {
  assert.equal(changed(toSelection([it("a"), it("b")]), toSelection([it("b"), it("a")])), false);
  assert.equal(changed(toSelection([it("a")]), toSelection([it("a"), it("b")])), true);
  assert.equal(changed(toSelection([it("a")]), toSelection([it("c")])), true);
  assert.equal(changed(toSelection([]), toSelection([])), false);
});

test("searchTerm trimmt und kürzt", () => {
  assert.equal(searchTerm("  abc "), "abc"); assert.equal(searchTerm("x".repeat(150)).length, 100); assert.equal(searchTerm(undefined as any), "");
});

test("loadView: Laden, Fehler, leer, Liste", () => {
  assert.equal(loadView({ busy: true, error: "", count: 0 }), "loading");
  assert.equal(loadView({ busy: false, error: "x", count: 0 }), "error");
  assert.equal(loadView({ busy: false, error: "", count: 0 }), "empty");
  assert.equal(loadView({ busy: true, error: "", count: 3 }), "list");
  assert.equal(loadView({ busy: false, error: "x", count: 3 }), "list");   // Fehler beim Nachladen: Liste bleibt
});

test("GitLab: Umwandlung hin und zurück, Karte", () => {
  const p = { id: 7, path: "ich/notizen", name: "Ich / Notizen" };
  const i = projectToItem(p);
  assert.equal(i.key, "ich/notizen"); assert.deepEqual(itemToProject(i), p);
  assert.equal(hasProjectPick({ type: "gitlab" }), true); assert.equal(hasProjectPick({ type: "bearer", gitlab: true }), true);
  assert.equal(hasProjectPick({ type: "bearer" }), false); assert.equal(hasProjectPick({ type: "matrix", gitlab: true }), false);
  assert.match(projectsSummary({ projects: [p] }), /1/); assert.match(projectsSummary({}), /Alle|All/);
  assert.deepEqual(projectNames({ projects: [1, 2, 3, 4, 5, 6].map(n => ({ path: `g/p${n}` })) }, 4), { shown: ["g/p1", "g/p2", "g/p3", "g/p4"], more: 2 });
});

test("Dialog: angemeldet, einmalig, mit Besitzer und Schließen-Wegen", () => {
  const d = src("pickdialog.ts");
  assert.match(d, /addOverlay\(\(\) => this\.close\(false\), this\.owner\)/);
  assert.match(d, /if \(open\?\.el\.isConnected\) return open\.done/);
  assert.match(d, /@cancel=.*@close=\$\{\(\) => this\.close\(false\)\}/s);
  assert.match(d, /if \(ticket !== this\.ticket\) return/);   // veraltete Antworten verwerfen
  assert.doesNotMatch(d.split("\n").filter(l => !l.startsWith("//")).join("\n"), /gitlab/i);   // keine GitLab-Sonderwege im allgemeinen Dialog
});

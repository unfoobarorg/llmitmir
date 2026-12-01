// Sektionen in der Seitenleiste: Einteilung und Ziehen-Regeln (reine Logik).
import { test } from "node:test";
import assert from "node:assert/strict";
import { group, dropRule, moveTo, byActivity, secTarget, secOf, isSecTarget, type Section } from "../src/sections";

const S: Section[] = [{ id: "s2", name: "Privat", order: 2 }, { id: "s1", name: "Arbeit", order: 1 }];
const chats = [
  { id: "c1", updated: 90, project_id: "p1" },
  { id: "c2", updated: 80, section_id: "s1" },
  { id: "c3", updated: 70 },
  { id: "c4", updated: 60, pinned: true, section_id: "s1" },
  { id: "c5", updated: 50, parent_id: "c2" },                  // Teilaufgabe: nie in der Liste
  { id: "c6", updated: 40, kind: "task_run" },                 // Lauf einer Aufgabe: nie in der Liste
  { id: "c7", updated: 30, section_id: "gibtsnicht" },         // Sektion gelöscht: wieder lose
  { id: "c8", updated: 20, project_id: "p1", section_id: "s1" }, // Chat im Projekt: Sektion zählt nicht
];
const projects = [{ id: "p1", updated: 1, section_id: "s1" }, { id: "p2", updated: 5 }, { id: "p3", updated: 2, section_id: "s2" }];

test("Sektionen stehen nach ihrer Reihenfolge, Projekte und Chats gehören je einer", () => {
  const g = group(chats, projects, S, true);
  assert.deepEqual(g.sections.map(x => x.section.id), ["s1", "s2"]);
  assert.deepEqual(g.sections[0].projects.map(p => p.id), ["p1"]);
  assert.deepEqual(g.sections[0].chats.map(c => c.id), ["c2"]);   // c4 ist angeheftet, c8 liegt im Projekt
  assert.deepEqual(g.sections[1].projects.map(p => p.id), ["p3"]);
  assert.deepEqual(g.projects.map(p => p.id), ["p2"]);
});

test("angeheftete Chats bleiben oben, Teilaufgaben und Läufe stehen nie in der Liste", () => {
  const g = group(chats, projects, S, true);
  assert.deepEqual(g.pinned.map(c => c.id), ["c4"]);
  assert.deepEqual(g.recent.map(c => c.id), ["c3", "c7"]);        // c7 hat eine unbekannte Sektion
});

test("einfache Ansicht: alle Sektionen aus, nichts geht verloren", () => {
  const g = group(chats, projects, S, false);
  assert.equal(g.sections.length, 0);
  assert.deepEqual(g.projects.map(p => p.id).sort(), ["p1", "p2", "p3"]);
  assert.deepEqual(g.recent.map(c => c.id), ["c2", "c3", "c7"]);  // c4 angeheftet, c8 im Projekt
});

test("Zuletzt ist begrenzt", () => {
  const many = Array.from({ length: 60 }, (_, i) => ({ id: `x${i}`, updated: 1000 - i }));
  assert.equal(group(many, [], [], true).recent.length, 40);
  assert.equal(group(many, [], [], true, 5).recent.length, 5);
});

test("Projekte: zuletzt aktive zuerst", () => {
  const g = group([{ id: "a", updated: 100, project_id: "p3" }], projects, [], true);
  assert.deepEqual(g.projects.map(p => p.id), ["p3", "p2", "p1"]);
});

test("Ziehen: Projekte in Sektionen oder auf den Platz eines anderen Projekts", () => {
  assert.equal(dropRule("project", null, secTarget("s1")), "ok");
  assert.equal(dropRule("project", null, "sec:none"), "ok");
  assert.equal(dropRule("project", null, "p2"), "ok");
  assert.equal(dropRule("project", null, "none"), "no");
  assert.equal(dropRule("project", null, null), "no");
});

test("Ziehen: Sektionen tauschen nur den Platz mit anderen Sektionen", () => {
  assert.equal(dropRule("section", null, secTarget("s2")), "ok");
  assert.equal(dropRule("section", null, "sec:none"), "no");
  for (const t of ["p1", "none", null]) assert.equal(dropRule("section", null, t), "no");
});

test("Reihenfolge von Hand: moveTo nimmt den Platz des Ziels, Unbekanntes ändert nichts", () => {
  assert.deepEqual(moveTo(["a", "b", "c", "d"], "a", "c"), ["b", "c", "a", "d"]);
  assert.deepEqual(moveTo(["a", "b", "c", "d"], "d", "b"), ["a", "d", "b", "c"]);
  assert.deepEqual(moveTo(["a", "b"], "a", "a"), ["a", "b"]);
  assert.deepEqual(moveTo(["a", "b"], "x", "a"), ["a", "b"]);
  assert.deepEqual(moveTo(["a", "b"], "a", "x"), ["a", "b"]);
});

test("Projekte: erst die von Hand geordneten, dahinter nach Aktivität", () => {
  const ps = [{ id: "p1", updated: 1 }, { id: "p2", updated: 9 }, { id: "p3", updated: 5, order: 2 }, { id: "p4", updated: 0, order: 1 }];
  assert.deepEqual(byActivity(ps, []).map(p => p.id), ["p4", "p3", "p2", "p1"]);
  assert.deepEqual(byActivity(ps.map(p => ({ ...p, order: undefined })), []).map(p => p.id), ["p2", "p3", "p1", "p4"]);
});

test("Ziehen: Chats ohne Projekt überall, Chats im Projekt nicht in Sektionen", () => {
  assert.equal(dropRule("chat", { id: "a" }, secTarget("s1")), "ok");
  assert.equal(dropRule("chat", { id: "a" }, "p1"), "ok");
  assert.equal(dropRule("chat", { id: "a", project_id: "p9" }, "p1"), "ok");
  assert.equal(dropRule("chat", { id: "a", project_id: "p9" }, "none"), "ok");
  assert.equal(dropRule("chat", { id: "a", project_id: "p9" }, secTarget("s1")), "blocked");
  assert.equal(dropRule("chat", { id: "a", project_id: "p9" }, "sec:none"), "blocked");
});

test("Ziele lassen sich erkennen und zerlegen", () => {
  assert.equal(isSecTarget("sec:abc"), true);
  assert.equal(isSecTarget("p1"), false);
  assert.equal(isSecTarget(null), false);
  assert.equal(secOf("sec:abc"), "abc");
  assert.equal(secOf("sec:none"), "");
});

test("ein Chat, dessen Projekt in diesem Modus fehlt, steht lose da (nichts geht verloren)", () => {
  const chats = [{ id: "a", updated: 9, project_id: "anderer-modus" }, { id: "b", updated: 8, project_id: "p1" }];
  const g = group(chats, [{ id: "p1", updated: 1 }], [], true);
  assert.deepEqual(g.recent.map(c => c.id), ["a"]);   // b liegt in seinem Projekt p1
});

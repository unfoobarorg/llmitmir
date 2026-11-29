// Projekte in der Seitenleiste: auch das Projekt des aktuellen Chats lässt sich zuklappen.
import { test } from "node:test";
import assert from "node:assert/strict";
import { projectOpen, toggleProject, type Fold } from "../src/fold";

const empty = (): Fold => ({ opened: new Set(), closed: new Set() });

test("das Projekt des aktuellen Chats ist von selbst offen, andere nicht", () => {
  assert.equal(projectOpen("gespraeche", empty(), "gespraeche"), true);
  assert.equal(projectOpen("arbeit", empty(), "gespraeche"), false);
});

test("das Projekt des aktuellen Chats lässt sich zu- und wieder aufklappen", () => {
  let f = toggleProject("gespraeche", empty(), "gespraeche");
  assert.equal(projectOpen("gespraeche", f, "gespraeche"), false);
  f = toggleProject("gespraeche", f, "gespraeche");
  assert.equal(projectOpen("gespraeche", f, "gespraeche"), true);
  assert.equal(f.closed.has("gespraeche"), false);
});

test("andere Projekte klappen wie bisher auf und zu", () => {
  let f = toggleProject("arbeit", empty(), "gespraeche");
  assert.equal(projectOpen("arbeit", f, "gespraeche"), true);
  f = toggleProject("arbeit", f, "gespraeche");
  assert.equal(projectOpen("arbeit", f, "gespraeche"), false);
});

test("selbst aufgeklappt bleibt offen, auch wenn man den Chat wechselt", () => {
  const f = toggleProject("arbeit", empty(), "");
  assert.equal(projectOpen("arbeit", f, "gespraeche"), true);
  assert.equal(projectOpen("arbeit", f, "arbeit"), true);
});

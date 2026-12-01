// Skills und Konnektor-Verbindungen n:n (ADR-0021): welche Skills zu einer Verbindung gehören, was noch zuzuordnen ist,
// wann ein Skill gesperrt ist; die Oberfläche ruft nur die Befehle auf.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { blockedSkill, connectionsOf, flipped, linkable, newSkillPath, skillsOf } from "../src/skillconn";

const creds = [{ id: "a", connector_id: "k1" }, { id: "b", connector_id: "k1" }, { id: "c" }];
const skills = [{ id: "s1", name: "Kontext", credentials: ["a", "b"] }, { id: "s2", name: "schreiben", credentials: ["a", "c"] },
  { id: "s3", name: "Frei", credentials: ["c"] }, { id: "s4", name: "Leer" }];

test("skillsOf: alle Skills der Verbindung, ohne Beachtung von Groß/Klein nach Name sortiert", () => {
  assert.deepEqual(skillsOf(skills, "a").map(s => s.id), ["s1", "s2"]);
  assert.deepEqual(skillsOf(skills, "b").map(s => s.id), ["s1"]);
  assert.deepEqual(skillsOf(skills, "zzz"), []);
});

test("linkable: was der Verbindung noch fehlt", () => {
  assert.deepEqual(linkable(skills, "b").map(s => s.id), ["s3", "s4", "s2"].sort((x, y) => (skills.find(s => s.id === x)!.name!).localeCompare(skills.find(s => s.id === y)!.name!, undefined, { sensitivity: "base" })));
  assert.deepEqual(linkable(skills, "a").map(s => s.id), ["s3", "s4"].sort());
});

test("connectionsOf: nur Zugänge mit Konnektor zählen als Verbindung", () => {
  assert.deepEqual(connectionsOf(skills[1], creds).map(c => c.id), ["a"]);
  assert.deepEqual(connectionsOf(skills[2], creds), []);
  assert.deepEqual(connectionsOf(skills[3], creds), []);
});

test("blockedSkill: gesperrt nur, wenn Verbindungen da sind und keine nutzbar ist", () => {
  assert.equal(blockedSkill(skills[0], creds, ["k1"]), false);
  assert.equal(blockedSkill(skills[0], creds, []), true);            // Konnektor aus oder gelöscht
  assert.equal(blockedSkill(skills[0], creds, ["k2"]), true);
  assert.equal(blockedSkill(skills[2], creds, []), false);           // ohne Verbindung nie gesperrt
  assert.equal(blockedSkill(skills[3], creds, []), false);
  const two = [{ id: "a", connector_id: "k1" }, { id: "b", connector_id: "k2" }];
  assert.equal(blockedSkill({ id: "x", credentials: ["a", "b"] }, two, ["k2"]), false);   // eine nutzbare reicht
});

test("flipped und newSkillPath", () => {
  const a = new Set<string>(); const b = flipped(a, "x");
  assert.deepEqual([...b], ["x"]); assert.equal(a.size, 0); assert.deepEqual([...flipped(b, "x")], []);
  assert.equal(newSkillPath("c1"), "/skill/new/connector/c1");
});

test("Oberfläche: Zuordnen und Lösen über connector/skills, Skills sind nicht mehr gesperrt", () => {
  const dir = join(process.cwd(), "frontend", "src");
  const links = readFileSync(join(dir, "skilllinks.ts"), "utf8");
  assert.match(links, /"connector\/skills", \{ credential_id: this\.credential\.id, add, remove \}/);
  const page = readFileSync(join(dir, "pages2.ts"), "utf8");
  const list = page.slice(page.indexOf('@safeElement("lm-skills")'), page.indexOf("function ownedPage"));
  assert.ok(!list.includes("ownedItem"), "Skills stehen nicht mehr ausgegraut unter „Skills von Konnektoren“");
  assert.ok(!/connection_id/.test(page), "connection_id am Skill gibt es nicht mehr");
  const conn = readFileSync(join(dir, "connectors.ts"), "utf8");
  assert.ok(!/connection_id/.test(conn) && conn.includes("<lm-skill-links"), "Verbindungskarte nutzt lm-skill-links");
});

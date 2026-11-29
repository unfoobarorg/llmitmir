// Menü ⋯ der Zugangsliste: Nutzer eines Zugangs, Zeile für die Löschen-Rückfrage, Umbenennen.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { credUsers, nextName, userCount, userLine } from "../src/credmenu";

const skills = [{ name: "Termine", credentials: ["k1", "k2"] }, { name: "Wetter", credentials: ["k2"] }, { name: "Leer" }];
const projects = [{ name: "Hof", credentials: ["k1"] }];
const tasks = [{ name: "Morgenbericht", cred_allow: ["k1"] }, { name: "Andere", cred_allow: ["k2"] }, { name: "Ohne" }];
const L = { skills: "Skills", projects: "Projekte", tasks: "Aufgaben" };

test("credUsers: findet Skills, Projekte und Aufgaben nach der Id", () => {
  assert.deepEqual(credUsers("k1", skills, projects, tasks), { skills: ["Termine"], projects: ["Hof"], tasks: ["Morgenbericht"] });
  assert.deepEqual(credUsers("k2", skills, projects, tasks), { skills: ["Termine", "Wetter"], projects: [], tasks: ["Andere"] });
  assert.deepEqual(credUsers("k9", skills, projects, tasks), { skills: [], projects: [], tasks: [] });
  assert.deepEqual(credUsers("k1"), { skills: [], projects: [], tasks: [] });
});

test("userLine und userCount: nur vorhandene Gruppen", () => {
  const u = credUsers("k1", skills, projects, tasks);
  assert.equal(userLine(u, L), "Skills: Termine · Projekte: Hof · Aufgaben: Morgenbericht");
  assert.equal(userCount(u), 3);
  const only = credUsers("k2", skills, projects, tasks);
  assert.equal(userLine(only, L), "Skills: Termine, Wetter · Aufgaben: Andere");
  assert.equal(userLine(credUsers("k9", skills), L), "");
});

test("nextName: leer oder unverändert ändert nichts, sonst getrimmt", () => {
  assert.equal(nextName("Hof", "  "), null);
  assert.equal(nextName("Hof", "Hof "), null);
  assert.equal(nextName("Hof", "  Neu "), "Neu");
});

test("Zugangsliste: Menü an jeder eigenen Kachel, nicht an Konnektor-Zugängen", () => {
  const src = readFileSync(join(process.cwd(), "frontend", "src", "pages2.ts"), "utf8");
  const list = src.slice(src.indexOf('@safeElement("lm-credentials")'), src.indexOf('@safeElement("lm-credential")'));
  assert.match(list, /<lm-menu class="credmenu"/);
  assert.equal((list.match(/<lm-menu/g) || []).length, 1, "ein Menü je Kachel, nicht bei „Zugänge von Konnektoren“");
  for (const k of ["credential/rename", "credential/duplicate", "credential/delete"]) assert.ok(list.includes(k), k);
  assert.ok(!/deaktiv/i.test(list), "Deaktivieren ist (noch) nicht Teil des Menüs");
});

test("Plugins-Reiterleiste: waagerecht scrollbar, senkrecht nie (kein Reiter ragt per negativem Außenabstand heraus)", () => {
  const src = readFileSync(join(process.cwd(), "frontend", "src", "plugins.ts"), "utf8");
  const css = src.slice(src.indexOf(".ptabs {"), src.indexOf(".ptabs button:hover"));
  assert.match(css, /overflow-x:\s*auto/);
  assert.match(css, /overflow-y:\s*hidden/);
  assert.ok(!/margin-bottom:\s*-1px/.test(css), "kein negativer Außenabstand an den Reitern");
});

test("Zugangskachel: ⋯ ist fest oben rechts (absolut), unabhängig vom Umbruch der Chips", () => {
  const src = readFileSync(join(process.cwd(), "frontend", "src", "pages2.ts"), "utf8");
  assert.match(src, /\.item\.cred > \.credmenu \{ position: absolute; top: \d+px; right: \d+px; \}/);
  assert.match(src, /\.item\.cred \{ position: relative; padding-right: \d+px; \}/);
  assert.ok(!/\.credmenu \{ order:/.test(src), "keine order-Regel mehr: sie ließ ⋯ mit den Chips nach unten umbrechen");
});

test("Escape im ⋯-Menü und im Umbenennen-Feld schließt nicht das ganze Popup (preventDefault)", () => {
  const dir = join(process.cwd(), "frontend", "src");
  const ui = readFileSync(join(dir, "ui.ts"), "utf8");
  const esc = ui.slice(ui.indexOf("private _esc ="), ui.indexOf("private _key ="));
  assert.match(esc, /e\.preventDefault\(\)/);
  const list = readFileSync(join(dir, "pages2.ts"), "utf8");
  assert.match(list, /e\.key === "Escape"\) \{ e\.preventDefault\(\); this\.finishRename/);
});

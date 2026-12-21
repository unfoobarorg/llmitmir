// Projektansicht: Reihenfolge der Chats, gekürzte Listen, Vorschau der Anweisungen, Dateien und die Karte „Einstellungen“.
import { test } from "node:test";
import assert from "node:assert/strict";
import { PROJECT_TABS, cut, instructionsPreview, projectChats, recentFiles, settingsSummary, toMs } from "../src/projectview";

test("toMs: Sekunden, ISO-Text und Unbrauchbares", () => {
  assert.equal(toMs(10), 10000);
  assert.equal(toMs("2026-12-21T10:00:00Z"), Date.UTC(2026, 11, 21, 10));
  assert.equal(toMs("kaputt"), 0);
  assert.equal(toMs(undefined), 0);
});

test("projectChats: nur dieses Projekt, ohne Teilaufgaben, Angeheftete zuerst, dann neueste", () => {
  const chats = [
    { id: "a", project_id: "p", updated: 100 },
    { id: "b", project_id: "p", updated: 300 },
    { id: "c", project_id: "p", updated: 50, pinned: true },
    { id: "d", project_id: "q", updated: 999 },
    { id: "e", project_id: "p", parent_id: "b", updated: 999 },
    { id: "f", project_id: "p", updated: "1970-01-01T00:03:20Z" },   // 200 s
  ];
  assert.deepEqual(projectChats(chats, "p").map(c => c.id), ["c", "b", "f", "a"]);
  assert.deepEqual(projectChats(null, "p"), []);
});

test("cut: kürzt erst ab zwei übrigen Einträgen", () => {
  const l = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10];
  assert.deepEqual(cut(l, 8, false), { shown: [1, 2, 3, 4, 5, 6, 7, 8], hidden: 2 });
  assert.deepEqual(cut(l.slice(0, 9), 8, false), { shown: l.slice(0, 9), hidden: 0 });
  assert.deepEqual(cut(l, 8, true), { shown: l, hidden: 0 });
  assert.deepEqual(cut([], 8, false), { shown: [], hidden: 0 });
});

test("instructionsPreview: Leerzeilen zusammengezogen, am Wortende gekürzt", () => {
  assert.equal(instructionsPreview(null), "");
  assert.equal(instructionsPreview("  Rolle: Berater \r\n\r\n\r\n\r\nZiel: kurz  "), "Rolle: Berater\n\nZiel: kurz");
  const long = "Wort ".repeat(100);
  const p = instructionsPreview(long, 52);
  assert.ok(p.endsWith(" …"));
  assert.ok(p.length <= 54);
  assert.ok(!p.includes("Wor …"), "nicht mitten im Wort");
  // ohne Leerzeichen hart gekürzt
  assert.equal(instructionsPreview("x".repeat(30), 10), `${"x".repeat(10)} …`);
});

test("recentFiles: zuletzt geändert zuerst, sonst nach Name; Eingabe bleibt unverändert", () => {
  const f = [{ name: "b.md", modified: 5 }, { name: "a.md", modified: 5 }, { name: "z.pdf", modified: 9 }, { name: "ohne.txt" }];
  assert.deepEqual(recentFiles(f).map(x => x.name), ["z.pdf", "a.md", "b.md", "ohne.txt"]);
  assert.equal(f[0].name, "b.md");
  assert.deepEqual(recentFiles(undefined), []);
});

const fmt = (s: string, v?: Record<string, any>) => s.replace(/\{(\w+)\}/g, (_, k) => String(v?.[k]));
const opts = (o: Partial<Parameters<typeof settingsSummary>[1]> = {}) => ({
  simple: false, code: true, t: fmt, model: (id: string) => `M-${id}`, days: (n: number) => `${n} Tagen`,
  klasse: (k: unknown) => String(k), env: () => "Ordner X", groups: ["web", "mail", "dav"], ...o,
});

test("settingsSummary: ein Projekt im Standard zeigt nichts", () => {
  assert.deepEqual(settingsSummary({ id: "p", name: "Leer", credentials: [], skills: [], retention_days: 0 }, opts()), []);
  assert.deepEqual(settingsSummary(null, opts()), []);
});

test("settingsSummary: Abweichungen mit Bereich, Einzahl und Mehrzahl", () => {
  const p = {
    model_chat: "k2", model_agent: "q3", code_env: { art: "zugang" }, retention_days: 30,
    credentials: ["c1"], skills: ["s1", "s2"], skills_auto: ["s1"],
    tool_groups: ["web", "files"], grant_groups: ["web", "mail"], permissions: { a: "allow", b: "ask", c: "deny" },
    datenklasse: "vertraulich", no_external: true,
  };
  const s = settingsSummary(p, opts());
  assert.deepEqual(s.map(x => [x.tab, x.text]), [
    ["allgemein", "Chat: M-k2"], ["allgemein", "Code: M-q3"], ["allgemein", "Ordner X"], ["allgemein", "Löscht nach 30 Tagen"],
    ["zugriff", "1 Zugang vorab erlaubt"], ["zugriff", "2 Skills ausgewählt"], ["zugriff", "1 Skill immer geladen"],
    ["werkzeuge", "1 von 3 Werkzeuggruppen"], ["werkzeuge", "2 Werkzeuggruppen ohne Rückfrage"], ["werkzeuge", "2 Aktionen eigens geregelt"],
    ["schutz", "Datenklasse vertraulich"], ["schutz", "Nie an externe Modelle"],
  ]);
  for (const x of s) assert.ok(PROJECT_TABS.includes(x.tab));
});

test("settingsSummary: „nur diese“ ohne Auswahl wird als Warnung gezeigt", () => {
  const s = settingsSummary({ credentials_only: true, skills_only: true, credentials: [], skills: [] }, opts());
  assert.deepEqual(s.map(x => [x.text, !!x.warn]), [["Keine Zugänge erlaubt", true], ["Keine Skills angeboten", true]]);
  const s2 = settingsSummary({ credentials_only: true, credentials: ["a", "b"], skills_only: true, skills: ["s"] }, opts());
  assert.deepEqual(s2.map(x => x.text), ["2 Zugänge, nur diese", "1 Skill, nur dieser"]);
});

test("settingsSummary: einfache Ansicht ohne Modelle und Ordner, ohne Code-Modus kein Ordner", () => {
  const p = { model_chat: "k2", code_env: { art: "x" }, tool_groups: ["web", "mail", "dav", "files"] };
  assert.deepEqual(settingsSummary(p, opts({ simple: true })), []);
  assert.deepEqual(settingsSummary(p, opts({ code: false })).map(x => x.text), ["Chat: M-k2"]);
});

// Modellgruppen (modelgroups.ts): Menü-Abschnitte im Chat, Admin-Sicht, Verschieben, Gruppen-Freigabe.
import { test } from "node:test";
import assert from "node:assert/strict";
import { accessState, addGroup, adminView, allowed, catalog, favorites, groupAccess, menuSections, moveGroup, moveModel, patchGroup, placeModel,
  removeGroup, setAccess, type Groups } from "../src/modelgroups";

const groups = [{ id: "a", name: "GWDG lokal" }, { id: "b", name: "Extern", hint: "Keine sensiblen Daten.", collapsed: true }, { id: "c", name: "Leer" }];
const models = [
  { id: "llama", group: "a", blended: 0, quality: { chat: 70 } },
  { id: "qwen", group: "a", blended: 0, quality: { chat: 90 } },
  { id: "sonnet", group: "b", blended: 9, billed: true },
  { id: "haiku", group: "b", blended: 2, billed: true },
  { id: "neu", group: null, blended: 0 },
  { id: "verwaist", group: "weg", blended: 0 },
];

test("Menü: aktives Modell oben, nicht doppelt; Gruppen in Admin-Reihenfolge; leere Gruppen weg", () => {
  const { active, sections } = menuSections(models, groups, "qwen", "chat", "Weitere");
  assert.equal(active.id, "qwen");
  assert.deepEqual(sections.map(s => s.name), ["GWDG lokal", "Extern", "Weitere"]);
  assert.deepEqual(sections[0].models.map(m => m.id), ["llama"]);
  assert.equal(sections[1].hint, "Keine sensiblen Daten.");
  assert.equal(sections[1].collapsed, true);
});

test("Menü: in der Gruppe günstigste zuerst, dann Eignung", () => {
  const { sections } = menuSections(models, groups, "", "chat", "Weitere");
  assert.deepEqual(sections[0].models.map(m => m.id), ["qwen", "llama"]);
  assert.deepEqual(sections[1].models.map(m => m.id), ["haiku", "sonnet"]);
});

test("Menü: „Weitere“ nur, wenn es Modelle ohne (bekannte) Gruppe gibt", () => {
  const { sections } = menuSections(models.filter(m => m.group === "a"), groups, "", "chat", "Weitere");
  assert.deepEqual(sections.map(s => s.name), ["GWDG lokal"]);
  const loose = menuSections(models, groups, "", "chat", "Weitere").sections.at(-1)!;
  assert.deepEqual(loose.models.map(m => m.id), ["neu", "verwaist"]);
});

test("Menü ohne Gruppen: alles in einem Abschnitt", () => {
  const { sections } = menuSections(models, undefined, "llama", "chat", "Modelle");
  assert.equal(sections.length, 1);
  assert.equal(sections[0].models.length, models.length - 1);
});

const mg: Groups = { groups: [{ id: "a", name: "A" }, { id: "b", name: "B" }], assign: { llama: "a", "foundry:sonnet": "b", alt: "weg" } };
const cat = catalog([{ id: "llama" }, { id: "qwen" }, { id: "gone", gone: true }], [{ key: "foundry:sonnet", name: "Sonnet", blended: 5 }]);

test("Admin: Katalog ohne nicht mehr angebotene, Schlüssel wie in model_access", () => {
  assert.deepEqual(cat.map(m => m.key), ["llama", "qwen", "foundry:sonnet"]);
  assert.equal(cat[2].billed, true);
});

test("Admin: „Nicht zugeordnet“ und Gruppen", () => {
  const v = adminView(mg, cat);
  assert.deepEqual(v.unassigned.map(m => m.key), ["qwen"]);
  assert.deepEqual(v.groups.map(g => g.models.map(m => m.key)), [["llama"], ["foundry:sonnet"]]);
});

test("Gruppen anlegen, ändern, verschieben, löschen", () => {
  let x = addGroup(mg, "Neu", "n");
  assert.deepEqual(x.groups.map(g => g.id), ["a", "b", "n"]);
  x = patchGroup(x, "n", { hint: "h", collapsed: true });
  assert.deepEqual(x.groups[2], { id: "n", name: "Neu", hint: "h", collapsed: true });
  x = moveGroup(x, 2, 0);
  assert.deepEqual(x.groups.map(g => g.id), ["n", "a", "b"]);
  assert.equal(moveGroup(x, 0, 9), x);
  x = moveModel(x, "qwen", "n");
  assert.equal(x.assign.qwen, "n");
  x = removeGroup(x, "n");  // Modelle wandern nach „Nicht zugeordnet“
  assert.equal(x.assign.qwen, undefined);
  assert.equal(moveModel(mg, "llama", null).assign.llama, undefined);
});

test("Freigabe: extern nur Gelistete, Hauptanbieter alle außer bei Liste", () => {
  assert.equal(allowed({}, "llama", "u1", false), true);
  assert.equal(allowed({}, "foundry:sonnet", "u1", true), false);
  assert.equal(allowed({ llama: ["u2"] }, "llama", "u1", false), false);
});

test("Freigabe entziehen beim Hauptanbieter: Liste mit allen anderen", () => {
  const acc = setAccess({}, "llama", "u1", false, false, ["u1", "u2", "u3"]);
  assert.deepEqual(acc, { llama: ["u2", "u3"] });
  assert.equal(setAccess(acc, "llama", "u2", true, false, ["u1", "u2", "u3"]), acc);  // keine Änderung
});

test("Gruppen-Freigabe schreibt nur model_access je Modell", () => {
  const ms = [{ key: "llama", external: false }, { key: "foundry:sonnet", external: true }];
  const everyone = ["u1", "u2"];
  let acc = groupAccess({}, ms, "u1", true, everyone);
  assert.deepEqual(acc, { "foundry:sonnet": ["u1"] });
  assert.equal(accessState(acc, ms, "u1"), "all");
  assert.equal(accessState(acc, ms, "u2"), "some");
  acc = groupAccess(acc, ms, "u2", false, everyone);
  assert.deepEqual(acc, { "foundry:sonnet": ["u1"], llama: ["u1"] });
  assert.equal(accessState(acc, ms, "u2"), "none");
});

test("Ziehen innerhalb einer Gruppe: Reihenfolge des Admins vor Preis und Eignung (D1)", () => {
  const c = catalog([{ id: "llama" }, { id: "qwen" }, { id: "mistral" }], []);
  const g: Groups = { groups: [{ id: "a", name: "A" }], assign: { llama: "a", qwen: "a", mistral: "a" } };
  const before = adminView(g, c).groups[0].models.map(m => m.key);
  let x = placeModel(g, c, before[2], "a", before[0]);  // das letzte nach vorn
  assert.deepEqual(adminView(x, c).groups[0].models.map(m => m.key), [before[2], before[0], before[1]]);
  x = placeModel(x, c, before[2], "a", null);           // wieder ans Ende
  assert.deepEqual(adminView(x, c).groups[0].models.map(m => m.key), [before[0], before[1], before[2]]);
  x = placeModel(x, c, "qwen", null, null);              // nach „Nicht zugeordnet“
  assert.equal(x.assign.qwen, undefined);
  assert.deepEqual(adminView(x, c).unassigned.map(m => m.key), ["qwen"]);
  assert.deepEqual(removeGroup(x, "a").order, x.order, "Löschen einer Gruppe behält die Reihenfolge");
});

test("Modellmenü folgt der Reihenfolge des Admins (rank), Rest nach Preis", () => {
  const ms = [{ id: "a", group: "g", blended: 0, rank: 1 }, { id: "b", group: "g", blended: 0, rank: 0 }, { id: "c", group: "g", blended: 0 }];
  const { sections } = menuSections(ms, [{ id: "g", name: "G" }], "", "chat", "Weitere");
  assert.deepEqual(sections[0].models.map(m => m.id), ["b", "a", "c"]);
});

test("Modellmenü oben: meistgenutzte zuerst, nur wählbare, höchstens vier, sonst aufgefüllt (D4)", () => {
  const ms = ["a", "b", "c", "d", "e", "x"].map(id => ({ id, locked: id === "x", billed: id === "x" }));
  const ok = (m: any) => !(m.billed && m.locked);
  assert.deepEqual(favorites(ms, ["e", "x", "a", "b", "c", "d"], ["a"], 4, ok).map(m => m.id), ["e", "a", "b", "c"]);
  assert.deepEqual(favorites(ms, [], ["b", undefined, "b", "zz", "c"], 4, ok).map(m => m.id), ["b", "c"]);
  assert.deepEqual(favorites(ms, undefined, []), []);
});

test("Freigabe folgt der Einstufung des Admins, die Gruppe bleibt", () => {
  const known = [{ id: "a" }, { id: "b" }, { id: "c" }, { id: "d", external: true }];
  const mg: Groups = { groups: [{ id: "g", name: "Lokal" } as any], assign: { a: "g", b: "g", c: "g", d: "g" }, order: [] };
  const cat = catalog(known, [], {}, { a: "lokal", b: "extern", c: "unklar", d: "extern" });
  assert.deepEqual(cat.map(m => [m.key, m.external, m.forwarded]), [["a", false, false], ["b", true, false], ["c", true, false], ["d", true, true]]);
  // wie may_use_model: extern nur für gelistete Personen – der Schalter steht ohne Liste auf „aus“
  assert.deepEqual(cat.map(m => allowed({}, m.key, "u1", m.external)), [true, false, false, false]);
  assert.equal(adminView(mg, cat).groups[0].models.length, 4);
  // „Wer darf?“: erst teilweise, nach dem Einschalten steht die Person bei jedem externen Modell in der Liste
  assert.equal(accessState({}, cat, "u1"), "some");
  const acc = groupAccess({}, cat, "u1", true, ["u1", "u2"]);
  assert.deepEqual(acc, { b: ["u1"], c: ["u1"], d: ["u1"] });
  assert.equal(accessState(acc, cat, "u1"), "all");
  // ohne Angabe vom Server gilt wie bisher nur die Angabe des Anbieters
  assert.deepEqual(catalog(known, []).map(m => m.external), [false, false, false, true]);
});

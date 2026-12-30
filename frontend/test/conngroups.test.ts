// Verbindungen eines Konnektors gruppieren: Reihenfolge, Sortierung, wie viele sichtbar, gemerkter Zustand.
import { test } from "node:test";
import assert from "node:assert/strict";
import { LS_MAX, PREVIEW, freeName, groupConnections, listedConnections, needsAttention, parseShown, serializeShown, visibleItems } from "../src/conngroups";

const K = [{ id: "k1", name: "GitLab" }, { id: "k2", name: "Nextcloud" }, { id: "k3", name: "Mail" }];
const c = (id: string, connector_id: string | null, name = id, more: any = {}) => ({ id, connector_id, name, ...more });

test("groupConnections: Reihenfolge des Admins, leere Konnektoren fallen weg, freie Zugänge zählen nicht", () => {
  const g = groupConnections([c("a", "k2"), c("b", "k1"), c("frei", null), c("d", "k2")], K);
  assert.deepEqual(g.map(x => x.id), ["k1", "k2"]);
  assert.deepEqual(g[1].items.map(x => x.id), ["a", "d"]);
  assert.equal(g[0].connector.name, "GitLab");
});

test("groupConnections: Verbindungen zu einem Konnektor, den die Person nicht mehr sieht, kommen ans Ende", () => {
  const g = groupConnections([c("x", "weg"), c("a", "k3")], K);
  assert.deepEqual(g.map(x => [x.id, x.connector?.name ?? null]), [["k3", "Mail"], ["weg", null]]);
});

test("groupConnections: nach Name, Zahlen der Größe nach, ohne Groß-/Kleinschreibung", () => {
  const names = ["GitLab (10)", "GitLab (2)", "gitlab alt", "GitLab"];
  const g = groupConnections(names.map((n, i) => c(String(i), "k1", n)), K);
  assert.deepEqual(g[0].items.map(x => x.name), ["GitLab", "GitLab (2)", "GitLab (10)", "gitlab alt"]);
});

test("visibleItems: bis PREVIEW + 1 alles, darüber die ersten PREVIEW und der Rest ausgeblendet", () => {
  const xs = (n: number) => Array.from({ length: n }, (_, i) => i);
  assert.equal(PREVIEW, 3);
  assert.deepEqual(visibleItems(xs(0), false), { shown: [], hidden: 0, foldable: false });
  assert.deepEqual(visibleItems(xs(4), false), { shown: [0, 1, 2, 3], hidden: 0, foldable: false });
  assert.deepEqual(visibleItems(xs(5), false), { shown: [0, 1, 2], hidden: 2, foldable: true });
  assert.deepEqual(visibleItems(xs(5), true), { shown: [0, 1, 2, 3, 4], hidden: 0, foldable: true });
  assert.deepEqual(visibleItems(xs(250), false).shown, [0, 1, 2]);
});

test("visibleItems: Warnungen und offene Formulare bleiben sichtbar, an ihrer Stelle", () => {
  const xs = [1, 2, 3, 4, 5, 6, 7];
  const r = visibleItems(xs, false, x => x === 6);
  assert.deepEqual(r.shown, [1, 2, 3, 6]);
  assert.equal(r.hidden, 3);
  assert.equal(visibleItems(xs, false, x => x === 6, 1).shown.join(), "1,6");
});

test("needsAttention: fehlgeschlagene Prüfung oder offene Einrichtung", () => {
  assert.equal(needsAttention({}), false);
  assert.equal(needsAttention({ check: { ok: true } }), false);
  assert.equal(needsAttention({ check: { ok: false } }), true);
  assert.equal(needsAttention({ setup_pending: true }), true);
  assert.equal(needsAttention(null), false);
});

test("gemerkter Zustand: lesen verträgt Unsinn, schreiben kürzt auf die letzten LS_MAX", () => {
  assert.deepEqual([...parseShown(null)], []);
  assert.deepEqual([...parseShown("kaputt")], []);
  assert.deepEqual([...parseShown('{"k1":true}')], []);
  assert.deepEqual([...parseShown('["k1", 2, "k2"]')], ["k1", "k2"]);
  const many = new Set(Array.from({ length: LS_MAX + 5 }, (_, i) => `k${i}`));
  const back = JSON.parse(serializeShown(many));
  assert.equal(back.length, LS_MAX);
  assert.equal(back[0], "k5");
  assert.deepEqual([...parseShown(serializeShown(new Set(["a", "b"])))], ["a", "b"]);
});

test("freeName: frei bleibt, vergeben zählt weiter statt zu verdoppeln, ohne Obergrenze", () => {
  assert.equal(freeName("GitLab", []), "GitLab");
  assert.equal(freeName("GitLab", ["GitLab"]), "GitLab (2)");
  assert.equal(freeName("GitLab", ["gitlab", "GitLab (2)", "GitLab (4)"]), "GitLab (3)");
  assert.equal(freeName("GitLab (2)", ["GitLab", "GitLab (2)"]), "GitLab (3)");
  assert.equal(freeName("(2)", ["(2)"]), "(2) (2)");
  const many = ["Wetter", ...Array.from({ length: 148 }, (_, i) => `Wetter (${i + 2})`)];
  assert.equal(freeName("Wetter", many), "Wetter (150)");
});

test("listedConnections: die Verbindung im offenen Formular steht nicht zusätzlich in der Liste", () => {
  const conns = [{ id: "a" }, { id: "b" }, { id: "neu" }, { id: "mx", setup_pending: true }];
  assert.deepEqual(listedConnections(conns, false, "neu").map(c => c.id), ["a", "b", "neu", "mx"]);
  assert.deepEqual(listedConnections(conns, true, "neu").map(c => c.id), ["a", "b"]);
  assert.deepEqual(listedConnections(conns, true, "").map(c => c.id), ["a", "b", "neu"]);
});

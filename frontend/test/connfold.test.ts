// Konnektor-Karten einklappen: wann aufgeklappt, welcher Konnektor zu einem offenen Formular gehört, Umschalten.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { FOLD_IGNORE, isExpanded, openConnector, toggled } from "../src/connfold";

const none = new Set<string>();

test("isExpanded: ohne Verbindung immer auf, mit Verbindung erst nach Klick", () => {
  assert.equal(isExpanded("k1", [], "", none), true);
  assert.equal(isExpanded("k1", ["c1"], "", none), false);
  assert.equal(isExpanded("k1", ["c1"], "", new Set(["k1"])), true);
  assert.equal(isExpanded("k1", ["c1"], "", new Set(["k2"])), false);
});

test("isExpanded: ein offenes Formular des Konnektors klappt ihn auf, das eines anderen nicht", () => {
  assert.equal(isExpanded("k1", ["c1", "c2"], "k1:new", none), true);
  assert.equal(isExpanded("k1", ["c1", "c2"], "c2", none), true);
  assert.equal(isExpanded("k1", ["c1", "c2"], "c2:opts", none), true);
  assert.equal(isExpanded("k1", ["c1"], "k2:new", none), false);
  assert.equal(isExpanded("k1", ["c1"], "c9:opts", none), false);
});

test("openConnector: Konnektor zum offenen Formular", () => {
  const of = (id: string) => ({ c1: "k1", c2: "k2" } as Record<string, string>)[id];
  assert.equal(openConnector("", of), "");
  assert.equal(openConnector("k1:new", of), "k1");
  assert.equal(openConnector("c2", of), "k2");
  assert.equal(openConnector("c1:opts", of), "k1");
  assert.equal(openConnector("c9", of), "");
});

test("toggled: schaltet um und lässt den alten Satz unverändert", () => {
  const a = new Set<string>();
  const b = toggled(a, "k1");
  assert.deepEqual([...b], ["k1"]); assert.equal(a.size, 0);
  assert.deepEqual([...toggled(b, "k1")], []);
});

test("Konnektor-Karte: Kopfzeile ist ein bedienbarer Schalter (aria-expanded, Tastatur), Knöpfe klappen nicht um", () => {
  assert.match(FOLD_IGNORE, /button/); assert.match(FOLD_IGNORE, /lm-menu/);
  const src = readFileSync(join(process.cwd(), "frontend", "src", "connectors.ts"), "utf8");
  const card = src.slice(src.indexOf("  private card(k: any)"), src.indexOf("  render() {", src.indexOf("  private card(k: any)")));
  assert.match(card, /aria-expanded=/);
  assert.ok(card.includes('role=${foldable ? "button"') && card.includes('tabindex=${foldable ? "0"'), "role=button und tabindex nur bei klappbarer Karte");
  assert.match(card, /e\.key === "Enter"/); assert.match(card, /e\.key === " "/);
  assert.match(card, /FOLD_IGNORE/);
});

// Modale Fenster (frontend/src/modal.ts): Umhängen im DOM wirft einen Dialog aus dem Top-Layer, `open` bleibt stehen.
// Der nachgebaute Dialog verhält sich darin wie der Browser: showModal() wirft bei gesetztem `open` oder ohne Verbindung zur Seite.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { StayModal, restoreModal, showModal } from "../src/modal";

let top: Fake[] = [];
class Fake {
  open = false; isConnected = true; nextSibling = null; closes = 0;
  parentNode = { insertBefore: (d: Fake) => d.detach() };
  constructor(public name: string) {}
  matches(sel: string) { assert.equal(sel, ":modal"); return top.includes(this); }
  detach() { top = top.filter(x => x !== this); }
  removeAttribute(a: string) { assert.equal(a, "open"); this.open = false; }
  setAttribute(a: string) { assert.equal(a, "open"); this.open = true; }
  showModal() {
    if (this.open || !this.isConnected) throw new Error("InvalidStateError");
    this.open = true; top.push(this);
  }
  close() { this.closes++; this.open = false; this.detach(); }
}
const fake = (n: string) => new Fake(n) as Fake & HTMLDialogElement;
const names = () => top.map(d => d.name);
const reset = () => { top = []; };

test("umgehängter Dialog kommt ins Top-Layer zurück, ohne „close“ zu melden", () => {
  reset(); const d = fake("a");
  showModal(d); d.detach();
  assert.equal(d.open, true); assert.deepEqual(names(), []);
  restoreModal(d);
  assert.deepEqual(names(), ["a"]); assert.equal(d.open, true); assert.equal(d.closes, 0);
});

test("showModal heilt einen Dialog, der nur noch das Attribut open hat", () => {
  reset(); const d = fake("a"); d.open = true;
  showModal(d);
  assert.deepEqual(names(), ["a"]);
});

test("geschlossene und modal offene Dialoge bleiben, wie sie sind", () => {
  reset(); const zu = fake("zu"), auf = fake("auf");
  restoreModal(zu); assert.equal(zu.open, false);
  showModal(auf); showModal(auf); restoreModal(auf);
  assert.deepEqual(names(), ["auf"]);
  showModal(null); restoreModal(undefined);
});

test("ein zurückgeholtes Popup liegt nicht über seiner Rückfrage", () => {
  reset(); const popup = fake("popup"), frage = fake("frage");
  showModal(popup); showModal(frage); popup.detach();
  restoreModal(popup);
  assert.deepEqual(names(), ["popup", "frage"]); assert.equal(frage.closes, 0);
});

test("lässt sich der Dialog nicht modal öffnen, ist er wenigstens sichtbar", () => {
  reset(); const d = fake("a"); d.isConnected = false;
  showModal(d); assert.equal(d.open, true); assert.deepEqual(names(), []);
  d.isConnected = true; restoreModal(d);
  assert.deepEqual(names(), ["a"]);
});

test("StayModal meldet sich beim Element an und heilt beim Einhängen", () => {
  reset(); const d = fake("a"); let c: any;
  const host: any = { addController: (x: any) => { c = x; }, renderRoot: null };
  new StayModal(host);
  c.hostConnected();  // vor dem ersten Zeichnen gibt es noch keinen Dialog
  host.renderRoot = { querySelector: () => d };
  showModal(d); d.detach(); c.hostConnected();
  assert.deepEqual(names(), ["a"]);
});

test("jedes <dialog> nutzt die gemeinsame Stelle", () => {
  const dir = join(process.cwd(), "frontend", "src");
  const mit: string[] = [];
  for (const f of readdirSync(dir).filter(x => x.endsWith(".ts") && x !== "modal.ts")) {
    const src = readFileSync(join(dir, f), "utf8");
    assert.doesNotMatch(src, /\.showModal\(|setAttribute\("open"/, `${f}: Dialoge über showModal() aus modal.ts öffnen`);
    if (!/html`<dialog\b/.test(src)) continue;
    mit.push(f);
    assert.match(src, /new StayModal\(this\)/, `${f}: <dialog> ohne StayModal`);
    assert.match(src, /static styles = \[[^`]*\bbase\b|\$\{dialogCss\}/, `${f}: <dialog> ohne dialogCss`);
  }
  assert.ok(mit.length >= 7, mit.join(", "));
});

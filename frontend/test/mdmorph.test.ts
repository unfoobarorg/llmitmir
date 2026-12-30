// DOM-Abgleich für laufende Antworten (mdmorph.ts) – mit einem winzigen Ersatz-DOM, weil die Tests ohne Browser laufen.
import { test } from "node:test";
import assert from "node:assert/strict";
import { morphChildren } from "../src/mdmorph";

class N {
  parentNode: N | null = null;
  childNodes: N[] = [];
  attrs = new Map<string, string>();
  constructor(public nodeType: number, public nodeName: string, public nodeValue: string | null = null) {}
  get lastChild() { return this.childNodes[this.childNodes.length - 1] || null; }
  private detach(n: N) { if (n.parentNode) n.parentNode.childNodes.splice(n.parentNode.childNodes.indexOf(n), 1); n.parentNode = null; }
  appendChild(n: N) { this.detach(n); n.parentNode = this; this.childNodes.push(n); return n; }
  removeChild(n: N) { this.detach(n); return n; }
  replaceChild(n: N, old: N) { this.detach(n); this.childNodes.splice(this.childNodes.indexOf(old), 1, n); n.parentNode = this; old.parentNode = null; return old; }
  getAttributeNames() { return [...this.attrs.keys()]; }
  getAttribute(k: string) { return this.attrs.has(k) ? this.attrs.get(k)! : null; }
  hasAttribute(k: string) { return this.attrs.has(k); }
  setAttribute(k: string, v: string) { this.attrs.set(k, v); }
  removeAttribute(k: string) { this.attrs.delete(k); }
}
const el = (name: string, attrs: Record<string, string> = {}, ...kids: (N | string)[]) => {
  const n = new N(1, name.toUpperCase());
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  for (const k of kids) n.appendChild(typeof k === "string" ? new N(3, "#text", k) : k);
  return n;
};
const ser = (n: N): string => n.nodeType === 3 ? n.nodeValue! : `<${n.nodeName.toLowerCase()}${[...n.attrs].map(([k, v]) => ` ${k}="${v}"`).join("")}>${n.childNodes.map(ser).join("")}</${n.nodeName.toLowerCase()}>`;
const root = (...kids: (N | string)[]) => el("div", {}, ...kids);
const code = (body: string, extra = "") => el("div", { class: "md-code" + extra },
  el("div", { class: "md-code-h" }, el("span", { class: "md-code-lang" }, "js"), el("span", { class: "md-code-n", hidden: "" }),
    el("button", { class: "md-code-btn", "data-lm-copy": "" }, "Kopieren")),
  el("div", { class: "md-code-b" }, el("pre", {}, el("code", { class: "language-js" }, body))),
);

test("Ergebnis entspricht dem Ziel, auch bei Wachstum, Umbau und Kürzung", () => {
  const states = [
    [el("p", {}, "Hallo")],
    [el("p", {}, "Hallo Welt"), el("ul", {}, el("li", {}, "a"))],
    [el("p", {}, "Hallo Welt"), el("ul", {}, el("li", {}, "a"), el("li", {}, "b"))],
    [el("h2", {}, "Neu")],
    [],
  ];
  const live = root();
  for (const s of states) {
    const target = root(...s);
    const want = ser(target);
    morphChildren(live, target);
    assert.equal(ser(live), want);
  }
});

test("unveränderte Knoten bleiben dieselben, auch ein fertiger Codeblock", () => {
  const live = root();
  morphChildren(live, root(el("p", {}, "Text"), code("a")));
  const [p, block] = live.childNodes;
  const btn = block.childNodes[0].childNodes[2];
  morphChildren(live, root(el("p", {}, "Text"), code("a"), el("p", {}, "weiter")));
  assert.equal(live.childNodes[0], p);
  assert.equal(live.childNodes[1], block);
  assert.equal(block.childNodes[0].childNodes[2], btn);
  assert.equal(live.childNodes.length, 3);
});

test("wachsender Codeblock: Kopfzeile und Knopf bleiben, nur der Code wächst", () => {
  const live = root();
  morphChildren(live, root(code("a")));
  const block = live.childNodes[0];
  const head = block.childNodes[0], btn = head.childNodes[2];
  const text = block.childNodes[1].childNodes[0].childNodes[0].childNodes[0];
  morphChildren(live, root(code("a\nb")));
  assert.equal(live.childNodes[0], block);
  assert.equal(block.childNodes[0], head);
  assert.equal(head.childNodes[2], btn);
  assert.equal(block.childNodes[1].childNodes[0].childNodes[0].childNodes[0], text);   // derselbe Textknoten, neuer Inhalt
  assert.equal(text.nodeValue, "a\nb");
});

test("Bedienzustand bleibt: aufgeklappt, „Kopiert“, Höhe und aria-expanded", () => {
  const live = root();
  morphChildren(live, root(code("a")));
  const block = live.childNodes[0], btn = block.childNodes[0].childNodes[2], body = block.childNodes[1];
  block.setAttribute("class", "md-code open");
  btn.setAttribute("class", "md-code-btn done");
  btn.setAttribute("aria-expanded", "true");
  body.setAttribute("style", "max-height: 120px");
  morphChildren(live, root(code("a\nb")));
  assert.deepEqual(block.getAttribute("class")!.split(" ").sort(), ["md-code", "open"]);
  assert.deepEqual(btn.getAttribute("class")!.split(" ").sort(), ["done", "md-code-btn"]);
  assert.equal(btn.getAttribute("aria-expanded"), "true");
  assert.equal(body.getAttribute("style"), "max-height: 120px");
});

test("Klassen außerhalb der Codeblöcke werden normal abgeglichen (auch open entfällt)", () => {
  const live = root(el("p", { class: "x open", title: "t" }, "a"));
  morphChildren(live, root(el("p", { class: "y" }, "a")));
  assert.equal(ser(live), '<div><p class="y">a</p></div>');
});

test("anderer Elementtyp an derselben Stelle wird ersetzt, ohne Reste", () => {
  const live = root(el("p", {}, "a"), el("p", {}, "b"));
  morphChildren(live, root(el("ol", {}, el("li", {}, "a")), el("p", {}, "b")));
  assert.equal(ser(live), "<div><ol><li>a</li></ol><p>b</p></div>");
});

// ---- liveUpdate: Kennung der Nachricht
// Ersatz für HTML-Parser: "<code>"-Marken im Test sind fertige Knoten, deshalb wird der Text direkt als Knotenbaum übergeben.
import { liveUpdate, type LiveState } from "../src/mdmorph";
const run = (st: LiveState, el: N, tree: N, caret: boolean, id?: string) =>
  liveUpdate(st, el as any, ser(tree), caret, id, () => tree as any, () => el_("span", { class: "caret" }) as any);
const el_ = el;

test("gleiche Kennung: Knopf-Knoten bleibt, Zustand bleibt, Schreibmarke zieht mit", () => {
  const st: LiveState = {}, box = root();
  run(st, box, root(code("a")), true, "chat1:m1");
  const block = box.childNodes[0], btn = block.childNodes[0].childNodes[2];
  block.setAttribute("class", "md-code open");
  run(st, box, root(code("a\nb")), true, "chat1:m1");
  assert.equal(box.childNodes[0], block);
  assert.equal(block.childNodes[0].childNodes[2], btn);
  assert.match(block.getAttribute("class")!, /open/);
  assert.equal(box.lastChild!.nodeName, "SPAN");
  run(st, box, root(code("a\nb")), false, "chat1:m1");   // Ende der Ausgabe: nur die Marke verschwindet
  assert.equal(box.childNodes.length, 1);
  assert.equal(box.childNodes[0], block);
});

test("andere Kennung (anderer Chat oder andere Nachricht): Knoten und Zustand werden verworfen", () => {
  const st: LiveState = {}, box = root();
  run(st, box, root(code("a")), false, "chatA:m1");
  const old = box.childNodes[0];
  old.setAttribute("class", "md-code open");
  run(st, box, root(code("a")), false, "chatB:m9");
  assert.notEqual(box.childNodes[0], old);
  assert.equal(box.childNodes[0].getAttribute("class"), "md-code");   // kein „open“ aus dem anderen Chat
  assert.equal(box.childNodes.length, 1);
});

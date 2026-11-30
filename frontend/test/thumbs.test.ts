// Miniaturen verarbeiteter Bilder (thumbs.ts): nur Bilder, nur data:-Vorschauen, Dateien nur aus Arbeitsbereich/Projekt.
import { test } from "node:test";
import assert from "node:assert/strict";
import { attachmentThumbs, safeThumbSrc, toolThumbs } from "../src/thumblogic";

const JPG = "data:image/jpeg;base64,/9j/AAAA";

test("safeThumbSrc: nur Bilder, die im Chat stecken", () => {
  assert.equal(safeThumbSrc(JPG), true);
  assert.equal(safeThumbSrc("https://example.org/a.jpg"), false);
  assert.equal(safeThumbSrc("/local/a.jpg"), false);          // auch eigene Adressen nicht: nur data:
  assert.equal(safeThumbSrc("data:text/html;base64,PGI+"), false);
  assert.equal(safeThumbSrc("javascript:alert(1)"), false);
  assert.equal(safeThumbSrc(undefined), false);
});

test("attachmentThumbs: nur Bilder aus den Anhängen, Datei im Arbeitsbereich", () => {
  const m = { attachments: ["foto.JPG", "bericht.pdf", "screen.png", 3] };
  const out = attachmentThumbs(m, "c1", "Mit deiner Nachricht");
  assert.deepEqual(out.map(x => x.name), ["foto.JPG", "screen.png"]);
  assert.deepEqual(out[0].file, { scope: "chat", owner: "c1", name: "foto.JPG" });
  assert.equal(out[0].src, undefined);
  assert.deepEqual(attachmentThumbs({}, "c1", ""), []);
});

test("toolThumbs: Vorschauen aus Werkzeugschritten, fremde Adressen und Bereiche fallen weg", () => {
  const steps = [
    { role: "tool", label: "Datei lesen", images: [{ name: "a.png", src: JPG, file: { scope: "chat", owner: "c1", name: "a.png" } }] },
    { role: "tool", label: "Webseite", images: [{ name: "b.png", src: "https://evil.example/b.png" }, { name: "c.png", src: JPG, file: { scope: "skill", owner: "s", name: "c.png" } }] },
    { role: "assistant", images: [{ name: "x.png", src: JPG }] },
  ];
  const out = toolThumbs(steps, s => `bei ${s.label}`);
  assert.deepEqual(out.map(x => [x.name, x.caption]), [["a.png", "bei Datei lesen"], ["c.png", "bei Webseite"]]);
  assert.deepEqual(out[0].file, { scope: "chat", owner: "c1", name: "a.png" });
  assert.equal(out[1].file, undefined);   // Skill-Dateien öffnet die Miniatur nicht direkt
});

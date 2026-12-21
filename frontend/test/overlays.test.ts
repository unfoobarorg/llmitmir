// Fenster an document.body (Raumauswahl, Prüf-Ergebnis, Rückfrage): schließen mit Adresswechsel und mit ihrem Besitzer.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { addOverlay, bindRouteClose, closeOverlays, overlayCount } from "../src/overlays";

const src = (f: string) => readFileSync(join(process.cwd(), "frontend", "src", f), "utf8");

test("closeOverlays ohne Besitzer schließt alle, einmal je Fenster", () => {
  let a = 0, b = 0;
  addOverlay(() => { a++; }); addOverlay(() => { b++; }, {});
  assert.equal(closeOverlays(), 2);
  assert.deepEqual([a, b], [1, 1]);
  assert.equal(closeOverlays(), 0);
});

test("mit Besitzer schließt nur dessen Fenster", () => {
  const o1 = {}, o2 = {}; let a = 0, b = 0;
  addOverlay(() => { a++; }, o1); addOverlay(() => { b++; }, o2);
  assert.equal(closeOverlays(o1), 1);
  assert.deepEqual([a, b], [1, 0]);
  assert.equal(overlayCount(o2), 1);
  closeOverlays();
});

test("abgemeldete Fenster werden nicht mehr geschlossen", () => {
  let n = 0; const h = addOverlay(() => { n++; });
  h.remove();
  assert.equal(closeOverlays(), 0); assert.equal(n, 0);
});

test("ein Fenster, das sich beim Schließen selbst abmeldet oder wirft, hält die übrigen nicht auf", () => {
  let n = 0; let h: { remove(): void };
  h = addOverlay(() => { h.remove(); throw new Error("kaputt"); });
  addOverlay(() => { n++; });
  assert.equal(closeOverlays(), 2); assert.equal(n, 1); assert.equal(overlayCount(), 0);
});

test("location-changed und popstate schließen alle Fenster", () => {
  const t = new EventTarget(); const off = bindRouteClose(t); let n = 0;
  addOverlay(() => { n++; }); t.dispatchEvent(new Event("location-changed")); assert.equal(n, 1);
  addOverlay(() => { n++; }); t.dispatchEvent(new Event("popstate")); assert.equal(n, 2);
  off(); addOverlay(() => { n++; }); t.dispatchEvent(new Event("popstate")); assert.equal(n, 2);
  closeOverlays();
});

test("Raumauswahl: angemeldet, einmalig, mit Besitzer und mit @close", () => {
  const m = src("matrix.ts");
  assert.match(m, /addOverlay\(\(\) => this\.close\(\), this\.owner\)/);
  assert.match(m, /if \(roomsOpen\?\.el\.isConnected\) return roomsOpen\.done/);
  assert.match(m, /openRoomsDialog\(c, this\)/);
  assert.match(m, /disconnectedCallback\(\) \{ super\.disconnectedCallback\(\); closeOverlays\(this\); \}/);
  assert.match(m, /aria-label=\$\{t\("Räume wählen"\)\}[^\n]*@close=\$\{\(\) => this\.close\(\)\}/);
});

test("Prüf-Ergebnis und Rückfrage melden sich an", () => {
  assert.match(src("checkdialog.ts"), /addOverlay\(\(\) => this\.close\(true\)\)/);
  assert.match(src("ui.ts"), /addOverlay\(\(\) => this\.done\(false\)\)/);
});

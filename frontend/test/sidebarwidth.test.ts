// Breite der Seitenleiste (sidebarwidth.ts) ohne Browser.
import { test } from "node:test";
import assert from "node:assert/strict";
import { NAV_DEFAULT, NAV_MAX, NAV_MIN, clampNavWidth } from "../src/sidebarwidth";

test("Breite bleibt im erlaubten Bereich, Ungültiges ergibt die Standardbreite", () => {
  assert.equal(clampNavWidth(300), 300);
  assert.equal(clampNavWidth(10), NAV_MIN);
  assert.equal(clampNavWidth(9999), NAV_MAX);
  assert.equal(clampNavWidth("350"), 350);
  assert.equal(clampNavWidth(300.6), 301);
  for (const bad of [NaN, Infinity, "abc", "", null, undefined, {}]) assert.equal(clampNavWidth(bad), NAV_DEFAULT);
  assert.ok(NAV_MIN < NAV_DEFAULT && NAV_DEFAULT < NAV_MAX);
});

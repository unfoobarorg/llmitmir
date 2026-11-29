// Schalter: Bedienung nach dem WAI-ARIA-Muster „Switch“, und im Admin-Portal bleibt kein Häkchen übrig.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { nextState, switchEl } from "../src/switch";

const SRC = join(process.cwd(), "frontend", "src");

test("nextState: kippt den Zustand, auch ohne Attribut", () => {
  assert.equal(nextState("true"), false);
  assert.equal(nextState("false"), true);
  assert.equal(nextState(null), true);
});

test("switchEl: Button mit role=switch und aria-checked, nicht als Häkchen", () => {
  const tpl = switchEl(true, () => {}, { label: "Test" });
  const html = tpl.strings.join("|");
  assert.match(html, /<button type="button" class="tgl" role="switch"/);
  assert.match(html, /aria-checked=/);
  assert.doesNotMatch(html, /type="checkbox"/);
});

test("Admin-Portal: keine Häkchen mehr, nur Schalter", () => {
  // Mehrfachauswahlen (z. B. Ereignisarten im Protokoll-Filter) bleiben bewusst Häkchen – siehe docs/FUNKTIONEN.md.
  for (const f of ["admin.ts", "setui.ts", "settings.ts"]) {
    assert.doesNotMatch(readFileSync(join(SRC, f), "utf8"), /type="checkbox"/, `${f} nutzt noch ein Häkchen`);
  }
});

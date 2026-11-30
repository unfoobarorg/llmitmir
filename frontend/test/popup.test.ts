// Popup-Hülle lm-popup (frontend/src/popup.ts): verschachtelte Popups schließen sich nicht gegenseitig.
// Ohne Browser: geprüft wird der Quelltext – das „close“ eines inneren Popups (z. B. Modell-Popup im Admin-Popup)
// darf nicht bis zum @close des äußeren steigen, und wer ein Popup öffnet, hört direkt am lm-popup zu.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";

const SRC = join(process.cwd(), "frontend", "src");
const read = (f: string) => readFileSync(join(SRC, f), "utf8");

test("lm-popup: close steigt nicht auf (kein bubbles, kein composed)", () => {
  const src = read("popup.ts");
  const m = /\n\s*close\(\)\s*\{([^}]*)\}/.exec(src);
  assert.ok(m, "close() nicht gefunden");
  assert.match(m[1], /new CustomEvent\("close"\)/);
  assert.doesNotMatch(m[1], /bubbles|composed/);
});

test("@close hängt immer direkt an einem <lm-popup>", () => {
  for (const f of readdirSync(SRC).filter(x => x.endsWith(".ts"))) {
    const src = read(f);
    if (!src.includes("<lm-popup")) continue;
    // Jedes öffnende <lm-popup …> bis zum Ende des Tags; Ausdrücke ${…} können „>“ enthalten (=>), daher grob über die Klammerung.
    const tags: string[] = [];
    for (let i = src.indexOf("<lm-popup"); i >= 0; i = src.indexOf("<lm-popup", i + 1)) {
      let depth = 0, j = i;
      for (; j < src.length; j++) {
        if (src.startsWith("${", j)) { depth++; j++; continue; }
        if (src[j] === "}" && depth) { depth--; continue; }
        if (src[j] === ">" && !depth) break;
      }
      tags.push(src.slice(i, j));
    }
    const onPopup = tags.filter(t => t.includes("@close=")).length;
    const all = (src.match(/@close=/g) || []).length;
    // lm-confirm/lm-extinfo hören am eigenen <dialog> auf das native close – die zählen hier nicht
    const native = (src.match(/<dialog[^>]*@close=/g) || []).length;
    assert.equal(onPopup, all - native, `${f}: @close außerhalb eines <lm-popup>`);
    assert.equal(onPopup, tags.length, `${f}: <lm-popup> ohne @close`);
  }
});

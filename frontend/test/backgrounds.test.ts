// Hintergründe: Beschreibung → Klasse/Stil, und vor allem: Der Text bleibt lesbar (Kontrast ≥ 4,5 : 1) – hell und dunkel.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { ALPHA, EMOJIS, MIN_CONTRAST, MUTED_MIX, PATTERNS, SCRIM, bgAttrs, contrast, emojiTile, hex, mix } from "../src/backgrounds";
import { COLORS } from "../src/colors";

// Farbwerte direkt aus den Quellen lesen, damit der Test mit ihnen mitgeht (kein zweites Exemplar der Zahlen)
const src = (f: string) => readFileSync(join(process.cwd(), "frontend", "src", f), "utf8");
const block = (text: string, start: string) => {
  const i = text.indexOf(start); const j = text.indexOf("}", i);
  return text.slice(i, j);
};
const colorsTs = src("colors.ts"), uiTs = src("ui.ts");
const light = block(colorsTs, ":host {"), dark = block(colorsTs, ":host([dark]) {");
const tok = (blk: string, name: string) => hex((blk.match(new RegExp(`--${name}:\\s*(#[0-9a-fA-F]{6})`)) || [])[1]);
const uiLight = block(uiTs, "export const tokens = css`\n  :host {"), uiDark = block(uiTs, ":host([dark]) {");
const MODES = {
  light: { colors: light, ui: uiLight, a: ALPHA.light, scrim: SCRIM.light },
  dark: { colors: dark, ui: uiDark, a: ALPHA.dark, scrim: SCRIM.dark },
} as const;

test("die Farbwerte der Quellen lassen sich lesen (sonst prüft der Kontrasttest nichts)", () => {
  for (const m of Object.values(MODES)) {
    assert.equal(tok(m.ui, "lm-side").length, 3);
    assert.equal(tok(m.ui, "lm-text").length, 3);
    for (const c of COLORS) assert.equal(tok(m.colors, `lm-c-${c}`).length, 3, c);
  }
});

for (const mode of ["light", "dark"] as const) {
  test(`Muster: Text bleibt in allen zwölf Farben lesbar (${mode}), auch bei voller Deckung`, () => {
    const m = MODES[mode], side = tok(m.ui, "lm-side"), text = tok(m.ui, "lm-text");
    for (const c of COLORS) {
      const worst = mix(tok(m.colors, `lm-c-${c}`), side, m.a);
      const ratio = contrast(text, worst);
      assert.ok(ratio >= MIN_CONTRAST, `${c} (${mode}): ${ratio.toFixed(2)} : 1`);
    }
  });

  test(`Emoji und Bilder: Text bleibt auch bei reinem Schwarz und Weiß darunter lesbar (${mode})`, () => {
    const m = MODES[mode], text = tok(m.ui, "lm-text");
    for (const px of [[0, 0, 0], [255, 255, 255], [255, 0, 0], [0, 255, 0], [0, 0, 255], [255, 255, 0], [128, 128, 128]]) {
      const worst = mix([...m.scrim.rgb], px, m.scrim.a);
      const ratio = contrast(text, worst);
      assert.ok(ratio >= MIN_CONTRAST, `Pixel ${px} (${mode}): ${ratio.toFixed(2)} : 1`);
    }
  });
}

test("ein Muster nutzt die Farbmarke, ohne Farbe grau", () => {
  const a = bgAttrs({ bg: { kind: "pattern", pattern: "dots" }, color: "blue" });
  assert.equal(a.cls, "bg bg-dots");
  assert.match(a.style, /--lm-c-blue/);
  assert.match(bgAttrs({ bg: { kind: "pattern", pattern: "grid" } }).style, /--lm-c-gray/);
  assert.match(bgAttrs({ bg: { kind: "pattern", pattern: "grid" }, color: "#ff0000" }).style, /--lm-c-gray/);   // nur die zwölf Farben
});

test("ein Muster hat seine eigene Farbe, unabhängig von der Farbmarke des Eintrags", () => {
  assert.match(bgAttrs({ bg: { kind: "pattern", pattern: "dots", color: "green" }, color: "blue" }).style, /--lm-c-green/);
  assert.match(bgAttrs({ bg: { kind: "pattern", pattern: "dots", color: "green" } }).style, /--lm-c-green/);
  assert.match(bgAttrs({ bg: { kind: "pattern", pattern: "dots", color: "nope" }, color: "blue" }).style, /--lm-c-blue/);
});

test("alle Muster haben eine Klasse; Unbekanntes und kaputte Werte ergeben keinen Hintergrund", () => {
  for (const p of PATTERNS) assert.equal(bgAttrs({ bg: { kind: "pattern", pattern: p }, color: "red" }).cls, `bg bg-${p}`);
  for (const bad of [undefined, null, {}, { bg: null }, { bg: "dots" }, { bg: { kind: "pattern", pattern: "x\" onload=\"y" } },
    { bg: { kind: "emoji", emoji: "" } }, { bg: { kind: "emoji" } }, { bg: { kind: "url", url: "http://x" } }, { bg: { kind: "image" } }])
    assert.deepEqual(bgAttrs(bad), { cls: "", style: "" }, JSON.stringify(bad));
});

test("Emoji wird zur Kachel; Zeichen, die das SVG stören würden, fallen weg", () => {
  const url = decodeURIComponent(emojiTile("🌿"));
  assert.ok(url.startsWith("data:image/svg+xml,<svg") && url.includes("🌿"));
  assert.ok(!decodeURIComponent(emojiTile("<script>")).includes("<script>"));
  const a = bgAttrs({ bg: { kind: "emoji", emoji: "🌿" } });
  assert.equal(a.cls, "bg bgm");
  assert.match(a.style, /^--bgi:url\("data:image\/svg\+xml,[^"]+"\);--bgs:44px 44px$/);
  assert.equal(EMOJIS.length, 24);
});

test("Bild: erst wenn es geladen ist, sonst kein Hintergrund", () => {
  const item = { bg: { kind: "image", image: "0123456789ab" } };
  assert.deepEqual(bgAttrs(item), { cls: "", style: "" });
  assert.deepEqual(bgAttrs(item, () => ""), { cls: "", style: "" });
  const a = bgAttrs(item, id => (id === "0123456789ab" ? "blob:x/1" : ""));
  assert.equal(a.cls, "bg bgm");
  assert.equal(a.style, '--bgi:url("blob:x/1");--bgs:cover');
});

test("der Hintergrund-Wähler erbt Farb- und Deckschicht-Token vom Panel (kein dark-Attribut, würde sonst hell setzen)", () => {
  const picker = src("bgpicker.ts");
  const start = picker.indexOf("static styles");
  const styles = picker.slice(start, picker.indexOf("`", start));
  assert.ok(!/colorTokens|bgTokens/.test(styles), "bgpicker.ts darf colorTokens/bgTokens nicht einbinden");
});

for (const mode of ["light", "dark"] as const) {
  test(`Nebentext bleibt auf Mustern lesbar, auf Seitenleiste, Karte und Hebung, in allen zwölf Farben (${mode})`, () => {
    const m = MODES[mode], text = tok(m.ui, "lm-text");
    const muted = mix(text, tok(m.ui, "lm-panel"), MUTED_MIX);   // wie --lm-muted in bgstyle.ts (.bg)
    for (const ground of ["lm-side", "lm-panel", "lm-raise"]) for (const c of COLORS) {
      const worst = mix(tok(m.colors, `lm-c-${c}`), tok(m.ui, ground), m.a);
      const ratio = contrast(muted, worst);
      assert.ok(ratio >= MIN_CONTRAST, `${c} auf ${ground} (${mode}): ${ratio.toFixed(2)} : 1`);
    }
  });
}

test("Nebentext auf Emoji und Bildern ist die Textfarbe selbst (bgstyle.ts)", () => {
  const css = src("bgstyle.ts");
  assert.match(css, /\.bgm \{ --lm-muted: var\(--lm-text\); --lm-faint: var\(--lm-text\); \}/);
});

test("eine Zeile mit offenem Menü liegt über den Nachbarzeilen (isolation macht jede Zeile zur eigenen Stapelebene)", () => {
  assert.match(src("bgstyle.ts"), /\.bg:focus-within, \.bg:has\(\[open\]\) \{ z-index: \d+; \}/);
});

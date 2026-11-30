// Getrennte Scrollbereiche: In Einstellungen, Admin und den Popups scrollt nur der Inhalt, Leiste, Kopf und Fuß stehen.
// Ohne Browser: geprüft wird der Quelltext (CSS in den Komponenten). Hintergrund: Scrollte die ganze Seite und klebte die
// Leiste nur per „position: sticky“, wanderte sie mit dem Inhalt mit (Fehler im Einstellungs-Popup, 30.11.2026).
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";

const SRC = join(process.cwd(), "frontend", "src");
const read = (f: string) => readFileSync(join(SRC, f), "utf8");

/** Alle CSS-Regeln einer Datei als [Selektor, Inhalt] (grob: Blöcke ohne innere Klammern). */
function rules(src: string): [string, string][] {
  const out: [string, string][] = [];
  const re = /([^{}\n]+)\{([^{}]*)\}/g;
  let m: RegExpExecArray | null;
  while ((m = re.exec(src))) out.push([m[1].trim(), m[2]]);
  return out;
}
const rule = (src: string, sel: string) => rules(src).find(([s]) => s === sel)?.[1] ?? "";
const scrolls = (body: string) => /overflow(-y)?:\s*(auto|scroll)/.test(body);

test("settingsLayout: Seite scrollt nicht, Leiste und Inhalt scrollen getrennt", () => {
  const src = read("setui.ts");
  const host = rule(src, ":host");
  assert.match(host, /overflow:\s*hidden/, ":host darf nicht selbst scrollen");
  const nav = rule(src, ".snav");
  assert.ok(scrolls(nav), ".snav braucht einen eigenen Scrollbereich");
  assert.doesNotMatch(nav, /position:\s*sticky/, ".snav nicht per sticky an einer scrollenden Seite festhalten");
  const sc = rule(src, ".sc");
  assert.ok(scrolls(sc), ".sc braucht einen eigenen Scrollbereich");
  assert.match(sc, /min-height:\s*0/);
  assert.match(rule(src, ".sl"), /min-height:\s*0/, ".sl muss schrumpfen dürfen, sonst scrollt nichts");
  assert.match(src, /keyed\(o\.active,/, "neuer Bereich beginnt oben");
  assert.match(rule(src, ".sc > [embedded]"), /overflow:\s*visible/, "eingebettete Seiten scrollen nicht selbst");
});

test("eingebettete Seiten scrollen nicht selbst", () => {
  for (const f of ["plugins.ts", "monitoring.ts"]) {
    assert.match(rule(read(f), ":host([embedded])"), /overflow:\s*visible/, f);
  }
});

test("Scrollbereich in einer Flex-Spalte (flex: 1) kann schrumpfen", () => {
  // Ein Inhalt mit flex: 1 und eigenem Scrollen braucht min-height: 0 – sonst wächst er über Kopf und Fuß hinaus.
  const bad: string[] = [];
  for (const f of readdirSync(SRC).filter(x => x.endsWith(".ts"))) {
    for (const [sel, body] of rules(read(f))) {
      if (scrolls(body) && /(^|[;\s])flex:\s*1\b/.test(body) && !/min-height:/.test(body)) bad.push(`${f}: ${sel}`);
    }
  }
  assert.deepEqual(bad, []);
});

test("Popups mit Kopf und Fuß: nur der Inhalt scrollt", () => {
  // Kopf und Fuß stehen in diesen Popups als eigene Blöcke, dazwischen scrollt .body/.res
  const cases: [string, string][] = [["message.ts", ".body"], ["bgpicker.ts", ".body"], ["envpick.ts", ".body"], ["search.ts", ".res"]];
  for (const [f, sel] of cases) assert.ok(scrolls(rule(read(f), sel)), `${f} ${sel}`);
  // Modell-Popup im Admin: der Kopf bleibt beim Scrollen stehen
  assert.match(rule(read("admin.ts"), ".mpop .mph"), /position:\s*sticky/);
});

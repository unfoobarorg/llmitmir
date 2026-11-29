// Globale Suche: Filter hinter „/“, Reiter und Tastenlogik – reine Funktionen ohne Lit und ohne Store
// (frontend/test/searchquery.test.ts). Gesucht wird auf dem Server (search.py); hier wird nur zerlegt,
// was im Suchfeld steht, und welche Vorschläge das Popup zeigt.

export type FilterKind = "project" | "time" | "model" | "color";
export type TabKey = "all" | "sessions" | "code" | "scheduled" | "projects" | "artifacts";

/** Ein auswählbarer Wert eines Filters, z. B. ein Projekt oder „7 Tage“. */
export interface FilterValue { kind: FilterKind; value: string; label: string }

/** Die Werte je Filter, die das Popup gerade anbieten kann (aus den geladenen Daten). */
export type FilterValues = Record<FilterKind, FilterValue[]>;

/** Namen hinter „/“: der erste ist der deutsche, der zweite der englische; beide gelten immer. */
export const FILTER_NAMES: Record<FilterKind, string[]> = {
  project: ["projekt", "project"],   // i18n-ok
  time: ["zeit", "time"],            // i18n-ok
  model: ["modell", "model"],        // i18n-ok
  color: ["farbe", "color"],         // i18n-ok
};
export const FILTER_ORDER: FilterKind[] = ["project", "time", "model", "color"];

/** Wie search.py: klein, Umlaute ausgeschrieben, ohne Akzente. Für Vorschläge, nicht für die Suche selbst. */
export function fold(text: string): string {
  return String(text || "").normalize("NFC").toLowerCase()
    .replace(/ä/g, "ae").replace(/ö/g, "oe").replace(/ü/g, "ue").replace(/ß/g, "ss")
    .normalize("NFKD").replace(/[̀-ͯ]/g, "").replace(/\s+/g, " ").trim();
}

/** Das Wort, in dem der Cursor steht (von der letzten Lücke davor bis zum Cursor). */
export function tokenAt(text: string, caret: number): { start: number; end: number; token: string } {
  const c = Math.max(0, Math.min(caret, text.length));
  let start = c;
  while (start > 0 && !/\s/.test(text[start - 1])) start--;
  let end = c;
  while (end < text.length && !/\s/.test(text[end])) end++;
  return { start, end, token: text.slice(start, c) };
}

export function kindOf(name: string): FilterKind | null {
  const n = fold(name);
  for (const k of FILTER_ORDER) if (FILTER_NAMES[k].includes(n)) return k;
  return null;
}

export interface Suggestions {
  /** Stufe 1: welche Filter passen („/pr“ → Projekt); Stufe 2: welche Werte („/projekt:ha“ → Haus). */
  stage: 0 | 1 | 2;
  kind?: FilterKind;
  kinds: FilterKind[];
  values: FilterValue[];
}

/** Vorschläge zum Wort unter dem Cursor. Stufe 0 = kein Filter-Wort (beginnt nicht mit „/“). */
export function suggest(token: string, values: FilterValues, names: (k: FilterKind) => string = k => FILTER_NAMES[k][0]): Suggestions {
  if (!token.startsWith("/")) return { stage: 0, kinds: [], values: [] };
  const body = token.slice(1);
  const colon = body.indexOf(":");
  if (colon < 0) {
    const f = fold(body);
    const kinds = FILTER_ORDER.filter(k => [...FILTER_NAMES[k], fold(names(k))].some(n => n.startsWith(f)));
    return { stage: 1, kinds, values: [] };
  }
  const head = fold(body.slice(0, colon));
  const kind = kindOf(head) || FILTER_ORDER.find(k => fold(names(k)) === head) || null;
  if (!kind) return { stage: 1, kinds: [], values: [] };
  const f = fold(body.slice(colon + 1));
  const list = values[kind] || [];
  const starts = list.filter(v => fold(v.label).startsWith(f) || fold(v.value).startsWith(f));
  const rest = list.filter(v => !starts.includes(v) && fold(v.label).includes(f));
  return { stage: 2, kind, kinds: [kind], values: [...starts, ...rest] };
}

/** Ein ausgeschriebenes „/kind:wert“ eindeutig auflösen (z. B. beim Abschicken ohne Auswahl). */
export function resolve(token: string, values: FilterValues, names?: (k: FilterKind) => string): FilterValue | null {
  const s = suggest(token, values, names);
  if (s.stage !== 2 || !s.kind) return null;
  const want = fold(token.slice(token.indexOf(":") + 1));
  if (!want) return null;
  const exact = s.values.filter(v => fold(v.label) === want || fold(v.value) === want);
  if (exact.length === 1) return exact[0];
  return s.values.length === 1 ? s.values[0] : null;
}

/** Suchtext ohne aufgelöste Filter-Wörter; die Filter kommen getrennt zurück (spätere ersetzen frühere gleicher Art). */
export function extractFilters(text: string, values: FilterValues, names?: (k: FilterKind) => string):
  { text: string; filters: FilterValue[] } {
  const filters: FilterValue[] = [];
  const kept: string[] = [];
  for (const word of String(text || "").split(/\s+/).filter(Boolean)) {
    const v = word.startsWith("/") ? resolve(word, values, names) : null;
    if (v) { const i = filters.findIndex(f => f.kind === v.kind); if (i >= 0) filters.splice(i, 1); filters.push(v); }
    else kept.push(word);
  }
  return { text: kept.join(" "), filters };
}

/** Zeiträume für „/zeit“: Beginn als Zeitstempel in Sekunden (lokale Mitternacht bzw. Jahresanfang). */
export const TIME_KEYS = ["today", "7d", "30d", "year"] as const;
export function sinceFor(key: string, now: Date = new Date()): number {
  const d = new Date(now.getTime());
  if (key === "today") { d.setHours(0, 0, 0, 0); return d.getTime() / 1000; }
  if (key === "7d") return now.getTime() / 1000 - 7 * 86400;
  if (key === "30d") return now.getTime() / 1000 - 30 * 86400;
  if (key === "year") return new Date(now.getFullYear(), 0, 1).getTime() / 1000;
  return 0;
}

/** Filter-Chips in die Form, die der Server erwartet (search.clean_filters). */
export function serverFilters(chips: FilterValue[], now: Date = new Date()): Record<string, any> {
  const out: Record<string, any> = {};
  for (const c of chips) {
    if (c.kind === "time") out.since = sinceFor(c.value, now);
    else out[c.kind] = c.value;
  }
  return out;
}

/** Welche Reiter das Popup zeigt. Code nur, wenn er sichtbar sein darf und es Inhalte gibt; Artifacts erst, wenn es sie gibt. */
export function visibleTabs(o: { code: boolean; hasCode: boolean; hasArtifacts: boolean }): TabKey[] {
  const tabs: TabKey[] = ["all", "sessions"];
  if (o.code && o.hasCode) tabs.push("code");
  tabs.push("scheduled", "projects");
  if (o.hasArtifacts) tabs.push("artifacts");
  return tabs;
}

/** Pfeil links/rechts: Reiter wechseln, wenn der Cursor am Rand des Suchtexts steht (sonst bewegt er den Cursor). */
export function arrowSwitches(key: string, value: string, selStart: number, selEnd: number): -1 | 0 | 1 {
  if (selStart !== selEnd) return 0;
  if (key === "ArrowLeft" && selStart === 0) return -1;
  if (key === "ArrowRight" && selEnd >= value.length) return 1;
  return 0;
}

export function stepTab(tabs: TabKey[], cur: TabKey, dir: number): TabKey {
  const i = Math.max(0, tabs.indexOf(cur));
  return tabs[(i + dir + tabs.length) % tabs.length];
}

/** Treffer-Ausschnitt in Stücke zerlegen: [Text, markiert?] – für fett gesetzte Treffer. */
export function markParts(text: string, marks: number[][] = []): [string, boolean][] {
  const out: [string, boolean][] = [];
  let at = 0;
  for (const [a, b] of [...marks].sort((x, y) => x[0] - y[0])) {
    if (a < at || b <= a || b > text.length) continue;
    if (a > at) out.push([text.slice(at, a), false]);
    out.push([text.slice(a, b), true]);
    at = b;
  }
  if (at < text.length) out.push([text.slice(at), false]);
  return out;
}

/** Tastenkürzel zum Öffnen: Strg+K (Windows, Linux) bzw. ⌘K (Mac, iPad). */
export function isSearchShortcut(e: { key: string; ctrlKey: boolean; metaKey: boolean; altKey: boolean; shiftKey: boolean }): boolean {
  return (e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey && (e.key === "k" || e.key === "K");
}
export function isMac(platform: string = (globalThis as any).navigator?.platform || ""): boolean {
  return /mac|iphone|ipad|ipod/i.test(platform);
}

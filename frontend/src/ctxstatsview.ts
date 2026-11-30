// Admin → Kontextauslastung: Logik ohne DOM (getestet in frontend/test/ctxstatsview.test.ts). Die Zahlen kommen fertig
// vom Server (ctxstats.py, admin/ctx_stats); hier nur Einordnen und Beschriften.

export type Band = "ok" | "warn" | "high" | "over";
export const STEP = 10;
export const BUCKETS = 11;   // 0–10 %, …, 90–100 %, ab 100 %

/** Bereich einer Stufe: unter der Schwelle „ok“, ab der Schwelle „wird dümmer“, ab 80 % „voll“, ab 100 % „über der Grenze“. */
export function band(i: number, warn: number, high = 80): Band {
  const lo = i * STEP;
  if (lo >= 100) return "over";
  if (lo >= high) return "high";
  if (lo >= warn) return "warn";
  return "ok";
}

/** Beschriftung einer Stufe: „40–50 %“, die letzte „ab 100 %“. */
export function bucketLabel(i: number, from = "ab"): string {
  const lo = i * STEP;
  return lo >= 100 ? `${from} 100 %` : `${lo}–${lo + STEP} %`;
}

/** Breiten der Stufen in Prozent für einen Balken (leere Stufen fallen weg). */
export function segments(dist: number[], warn: number, high = 80): { i: number; share: number; band: Band; n: number }[] {
  const total = dist.reduce((a, b) => a + (b || 0), 0);
  if (!total) return [];
  return dist.map((n, i) => ({ i, n: n || 0, share: ((n || 0) * 100) / total, band: band(i, warn, high) })).filter(s => s.n > 0);
}

/** Zeilen getrennt nach lokal (Hauptanbieter) und extern; lokal ist das Thema, extern nur zum Vergleich. */
export function splitRows<T extends { cls: string }>(rows: T[]): { local: T[]; external: T[] } {
  return { local: rows.filter(r => r.cls !== "external"), external: rows.filter(r => r.cls === "external") };
}

/** Ampel für einen Anteil über der Schwelle: ab 10 % „warn“, ab 25 % „high“ (Annahme, keine Messung). */
export function level(share: number | null | undefined): Band {
  const s = Number(share) || 0;
  return s >= 25 ? "high" : s >= 10 ? "warn" : "ok";
}

/** Prozent mit höchstens einer Nachkommastelle, „–“ ohne Wert. */
export function pct(v: number | null | undefined, locale = "de-DE"): string {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return "–";
  return `${Number(v).toLocaleString(locale, { maximumFractionDigits: 1 })} %`;
}

/** Höchster Wert der Tagesreihe (für die Balken je Tag). */
export function dayMax(days: { calls: number }[]): number {
  return days.reduce((a, d) => Math.max(a, d.calls || 0), 0);
}

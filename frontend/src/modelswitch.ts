// Modell mitten im Chat wechseln: Was zeigt das Panel nach der Prüfung (chat/switch_check)? Ohne Browser (getestet).
// Server-Seite und Begründung: custom_components/llmitmir/modelswitch.py, ADR 0010.

export interface SwitchCheck {
  model: string;
  tokens: number;
  context: number;
  /** admin | known | learned | provider | default (= nur geschätzt) */
  source: string;
  fits: boolean;
  fits_full: boolean;
  summarized: boolean;
  lacks: string[];
  warn: boolean;
  running: boolean;
  suggestions: string[];
  summarizer: { id: string; name: string; billed: boolean } | null;
}

/** go: ohne Popup wechseln · warn: Hinweis mit Bestätigung · small: zu klein, Vorschläge oder zusammenfassen. */
export type SwitchPlan = "go" | "warn" | "small";

/** Q2–Q4, Q7: zu klein → immer fragen; kostenpflichtig oder fehlende Fähigkeiten → immer Hinweis; viele Tokens bei
 * einem kostenlosen Modell → Hinweis, außer die Person hat „Nicht mehr nachfragen“ gewählt. */
export function switchPlan(c: SwitchCheck, o: { billed: boolean; quiet: boolean }): SwitchPlan {
  if (!c.fits) return "small";
  if (o.billed || c.lacks.length) return "warn";
  return c.warn && !o.quiet ? "warn" : "go";
}

/** Wie modelswitch.py: Der Verlauf darf 75–90 % des Kontexts füllen (frei bleibt Platz für Antwort und
 *  Werkzeugergebnis, in Tokens), gerechnet mit 15 % Abstand für andere Tokenizer. */
export const BUDGET = 0.75, BUDGET_MAX = 0.9, RESERVE_SHARE = 0.15, RESERVE_MIN = 2048, RESERVE_MAX = 16384, COMPACT_GAP = 5, MARGIN = 1.15;

/** Kürzungsgrenze als Anteil des Kontexts (modelswitch.budget_share). */
export function budgetShare(size: number): number {
  if (!(size > 0)) return BUDGET;
  const reserve = Math.min(RESERVE_MAX, Math.max(RESERVE_MIN, size * RESERVE_SHARE));
  return Math.max(BUDGET, Math.min(BUDGET_MAX, 1 - reserve / size));
}

/** Kürzungsgrenze in ganzen Prozent (modelswitch.trim_pct). */
export const trimPct = (size: number) => Math.round(budgetShare(size) * 100);

/** Schwelle für lange Chats bei einem Modell: höchstens `pct`, mindestens 5 Punkte vor der Kürzungsgrenze (modelswitch.compact_pct). */
export const compactPct = (size: number, pct: number) => Math.max(1, Math.min(pct, Math.floor(budgetShare(size) * 100 + 1e-6) - COMPACT_GAP));

/** Modellmenü (Q10): Ist dieses Modell für den Chat zu klein? ``used``: Tokens des letzten Aufrufs (usage.context).
 *  Nur ein Hinweis – gewählt werden darf es trotzdem, dann fragt das Popup. */
export function tooSmall(used: number, context: number): boolean {
  return !!used && !!context && used * MARGIN > context * budgetShare(context);
}

/** Grobe Kosten des ersten Aufrufs mit dem ganzen Verlauf (Preis in Euro je Million Eingabe-Tokens). */
export function firstCallCost(tokens: number, price: { in?: number } | null | undefined): number {
  return price?.in ? (Math.max(0, tokens || 0) * price.in) / 1_000_000 : 0;
}

/** Tokens rund für den Text („~45 000“): auf Tausender, darunter auf Hunderter. */
export function roundTokens(n: number): number {
  const x = Math.max(0, Math.round(n || 0));
  return x >= 10_000 ? Math.round(x / 1000) * 1000 : Math.round(x / 100) * 100;
}

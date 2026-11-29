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

/** Grobe Kosten des ersten Aufrufs mit dem ganzen Verlauf (Preis in Euro je Million Eingabe-Tokens). */
export function firstCallCost(tokens: number, price: { in?: number } | null | undefined): number {
  return price?.in ? (Math.max(0, tokens || 0) * price.in) / 1_000_000 : 0;
}

/** Tokens rund für den Text („~45 000“): auf Tausender, darunter auf Hunderter. */
export function roundTokens(n: number): number {
  const x = Math.max(0, Math.round(n || 0));
  return x >= 10_000 ? Math.round(x / 1000) * 1000 : Math.round(x / 100) * 100;
}

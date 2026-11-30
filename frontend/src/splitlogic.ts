// Split-Screen: reine Logik ohne Browser (Breite begrenzen, Modus wählen, Zustand lesen, Kontext aufbereiten).
// Getestet in frontend/test/splitlogic.test.ts; die Oberfläche steht in splitview.ts und sessionrail.ts.

export const START_WIDTH = 360;     // Startbreite des Seitenbereichs
export const MIN_WIDTH = 280;       // schmaler geht nicht
export const MAX_FRAC = 0.5;        // höchstens die Hälfte der Fläche von Chat + Seitenbereich
export const CHAT_MIN = 420;        // so breit bleibt der Chat mindestens; sonst liegt der Bereich über dem Chat
export const NARROW_MAX = 870;      // bis zu dieser Fensterbreite (iPhone, schmales Fenster) wird nie geteilt
export const KEY_STEP = 24;         // Pfeiltaste am Griff
export const TRIM_AT = 0.75;        // ab hier kürzt LLMitMir den Verlauf (agent._fit_context)

/** Breite des Seitenbereichs innerhalb der Grenzen; `total` ist die Breite von Chat + Seitenbereich. */
export function clampWidth(w: number, total: number): number {
  const max = Math.max(MIN_WIDTH, Math.min(total * MAX_FRAC, total - CHAT_MIN));
  const v = Number.isFinite(w) ? w : START_WIDTH;
  return Math.round(Math.min(max, Math.max(MIN_WIDTH, v)));
}

/** „split“: neben dem Chat. „overlay“: Vollbild über dem Chat (iPhone, schmales Fenster, zu wenig Platz). */
export function layoutMode(total: number, narrow: boolean): "split" | "overlay" {
  return narrow || total < MIN_WIDTH + CHAT_MIN ? "overlay" : "split";
}

/** Neue Breite nach einer Taste am Griff (Griff links vom Bereich: Pfeil links macht ihn breiter); null = keine Taste dafür. */
export function keyWidth(key: string, w: number, total: number): number | null {
  switch (key) {
    case "ArrowLeft": return clampWidth(w + KEY_STEP, total);
    case "ArrowRight": return clampWidth(w - KEY_STEP, total);
    case "Home": return clampWidth(Number.MAX_SAFE_INTEGER, total);
    case "End": return MIN_WIDTH;
    case "Enter": return clampWidth(START_WIDTH, total);
    default: return null;
  }
}

/** Ist das Kürzel zum Öffnen/Schließen gedrückt? Strg+. bzw. ⌘. */
export function isSideShortcut(e: { key: string; ctrlKey: boolean; metaKey: boolean; altKey: boolean; shiftKey: boolean }): boolean {
  return (e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey && e.key === ".";
}

/** Chat-Art für den Startzustand: Cowork und Aufgabenläufe starten offen, normale Chats zu. */
export const sideKind = (chat: any): "chat" | "work" => (chat?.kind && chat.kind !== "chat" ? "work" : "chat");

export interface SideState {
  width: number;
  open: { chat: boolean; work: boolean };
  tab: string;
  sections: string[];       // aufgeklappte Abschnitte (Schlüssel „reiter:abschnitt“)
}

export const DEFAULT_STATE: SideState = { width: START_WIDTH, open: { chat: false, work: true }, tab: "rail", sections: ["rail:progress"] };

/** Gespeicherten Zustand lesen; Unbrauchbares fällt auf die Vorgabe zurück. */
export function parseState(raw: string | null | undefined): SideState {
  let v: any = null;
  try { v = raw ? JSON.parse(raw) : null; } catch { v = null; }
  if (!v || typeof v !== "object") return { ...DEFAULT_STATE, open: { ...DEFAULT_STATE.open }, sections: [...DEFAULT_STATE.sections] };
  const open = v.open && typeof v.open === "object" ? v.open : {};
  return {
    width: typeof v.width === "number" && Number.isFinite(v.width) ? v.width : START_WIDTH,
    open: { chat: typeof open.chat === "boolean" ? open.chat : DEFAULT_STATE.open.chat,
            work: typeof open.work === "boolean" ? open.work : DEFAULT_STATE.open.work },
    tab: typeof v.tab === "string" && v.tab ? v.tab : "rail",
    sections: Array.isArray(v.sections) ? v.sections.filter((s: any) => typeof s === "string").slice(0, 50) : [...DEFAULT_STATE.sections],
  };
}

// ---------------------------------------------------------------- Kontext

export interface CtxRow { kind: string; tokens: number; frac: number }
export interface CtxView {
  max: number;          // Kontextgröße des gewählten Modells
  used: number;         // belegt (letzte Anfrage + Antwort)
  frac: number;         // belegt / max (0 … 1)
  rows: CtxRow[];       // je Art, absteigend
  free: number;         // frei bis zur vollen Größe
  trimAt: number;       // ab hier wird gekürzt (Tokens)
  willTrim: boolean;    // die nächste Anfrage wird gekürzt (z. B. nach einem Wechsel auf ein kleineres Modell)
  otherModel: boolean;  // gemessen mit einem anderen Modell als dem gewählten
  estimated: boolean;   // der Anbieter hat keine Tokens gemeldet: geschätzt
}

/** Aufbereitung für den Abschnitt „Kontext“. `max` ist die Größe des gewählten Modells (0 = unbekannt). */
export function ctxView(ctx: any, model: string, max: number): CtxView | null {
  if (!ctx || !Array.isArray(ctx.parts)) return null;
  const used = (ctx.prompt || 0) + (ctx.completion || 0);
  const size = max > 0 ? max : used;
  const rows = ctx.parts.filter((p: any) => p && p.tokens > 0)
    .map((p: any) => ({ kind: String(p.kind), tokens: p.tokens, frac: size ? p.tokens / size : 0 }))
    .sort((a: CtxRow, b: CtxRow) => b.tokens - a.tokens);
  const trimAt = Math.floor(size * TRIM_AT);
  return {
    max: size, used, frac: size ? Math.min(1, used / size) : 0, rows, free: Math.max(0, size - used), trimAt,
    willTrim: size > 0 && used > trimAt, otherModel: !!ctx.model && !!model && ctx.model !== model, estimated: !!ctx.estimated,
  };
}

/** Geladene Skills, aufgeteilt: „immer aktiv“ (vom Admin) und „in diesem Chat geladen“. */
export function skillGroups(ctx: any): { always: any[]; loaded: any[] } {
  const all = Array.isArray(ctx?.skills) ? ctx.skills : [];
  const rank = (s: any) => (s.state === "weg" ? 1 : 0);
  return {
    always: all.filter((s: any) => s.source === "always"),
    loaded: all.filter((s: any) => s.source !== "always").sort((a: any, b: any) => rank(a) - rank(b) || (b.tokens || 0) - (a.tokens || 0)),
  };
}

/** Adresse der Skill-Seite (zentral oder eigen), leer ohne ID. */
export const skillRoute = (s: any): string => (s?.id ? (s.central ? `/skill/${s.id}/central` : `/skill/${s.id}`) : "");

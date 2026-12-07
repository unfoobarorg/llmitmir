// Split-Screen: reine Logik ohne Browser (Breite begrenzen, Modus wählen, Zustand lesen, Kontext aufbereiten).
// Getestet in frontend/test/splitlogic.test.ts; die Oberfläche steht in splitview.ts und sessionrail.ts.
import { compactPct, trimPct } from "./modelswitch";

export const START_WIDTH = 360;     // Startbreite des Seitenbereichs
export const MIN_WIDTH = 280;       // schmaler geht nicht
export const MAX_FRAC = 0.5;        // höchstens die Hälfte der Fläche von Chat + Seitenbereich
export const CHAT_MIN = 420;        // so breit bleibt der Chat mindestens; sonst liegt der Bereich über dem Chat
export const NARROW_MAX = 870;      // bis zu dieser Fensterbreite (iPhone, schmales Fenster) wird nie geteilt
export const KEY_STEP = 24;         // Pfeiltaste am Griff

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

export interface CtxRow { kind: string; tokens: number; frac: number; items: any[] }
export interface CtxView {
  max: number;          // Kontextgröße des gewählten Modells
  used: number;         // belegt (letzte Anfrage + Antwort)
  frac: number;         // belegt / max (0 … 1)
  rows: CtxRow[];       // je Gruppe, absteigend (mit Einzelheiten)
  free: number;         // frei bis zur Grenze (Zusammenfassen bzw. Kürzen)
  buffer: number;       // Puffer oberhalb der Grenze (Antwort, Werkzeugergebnisse)
  limitAt: number;      // ab hier wird zusammengefasst bzw. gekürzt (Tokens)
  compactAt: number;    // Schwelle für dieses Modell in Prozent (0 = Zusammenfassen aus, dann gilt das Kürzen)
  trimAt: number;       // ab hier wird gekürzt (Tokens)
  trimPct: number;      // … in Prozent (75–90, je nach Größe des Modells)
  willTrim: boolean;    // die nächste Anfrage wird gekürzt (z. B. nach einem Wechsel auf ein kleineres Modell)
  willCompact: boolean; // die nächste Anfrage fasst zusammen (über der Schwelle des Admins)
  otherModel: boolean;  // gemessen mit einem anderen Modell als dem gewählten
  estimated: boolean;   // der Anbieter hat keine Tokens gemeldet: geschätzt
}

// Ältere Messungen (vor der Gliederung vom 30.11.2026): feine Arten auf die Gruppen abbilden
const LEGACY: Record<string, string> = { history: "messages", admin: "instructions", memory: "instructions",
  project: "instructions", skills_index: "skills", connectors: "creds" };

/** Gruppen einer Messung, ältere zusammengeführt; Werkzeuge alter Messungen bekommen ihre Gruppen als Einzelheiten. */
export function ctxRows(ctx: any, size: number): CtxRow[] {
  const by = new Map<string, CtxRow>();
  for (const p of Array.isArray(ctx?.parts) ? ctx.parts : []) {
    if (!p || !(p.tokens > 0)) continue;
    const kind = LEGACY[p.kind] || String(p.kind);
    const r = by.get(kind) || { kind, tokens: 0, frac: 0, items: [] };
    r.tokens += p.tokens;
    if (Array.isArray(p.items)) r.items.push(...p.items);
    by.set(kind, r);
  }
  const tools = by.get("tools");
  if (tools && !tools.items.length && Array.isArray(ctx?.tools)) tools.items = ctx.tools.map((g: any) => ({ group: g.group, tokens: g.tokens }));
  return [...by.values()].map(r => ({ ...r, frac: size ? r.tokens / size : 0 })).sort((a, b) => b.tokens - a.tokens);
}

/** Aufbereitung für den Abschnitt „Kontext“. `max` ist die Größe des gewählten Modells (0 = unbekannt). */
export function ctxView(ctx: any, model: string, max: number): CtxView | null {
  if (!ctx || !Array.isArray(ctx.parts)) return null;
  const used = (ctx.prompt || 0) + (ctx.completion || 0);
  const size = max > 0 ? max : used;
  // Grenzen wie im Server (modelswitch.budget_share/compact_pct), für das gewählte Modell neu gerechnet
  const tp = trimPct(size);
  const trimAt = Math.floor(size * tp / 100);
  const compactAt = Number(ctx.compact_at) > 0 ? compactPct(size, Number(ctx.compact_at)) : 0;
  const limitAt = compactAt ? Math.floor(size * compactAt / 100) : trimAt;
  return {
    max: size, used, frac: size ? Math.min(1, used / size) : 0, rows: ctxRows(ctx, size),
    free: Math.max(0, limitAt - used), buffer: Math.max(0, size - Math.max(used, limitAt)), limitAt, compactAt, trimAt, trimPct: tp,
    willTrim: size > 0 && used > trimAt, willCompact: compactAt > 0 && size > 0 && used > limitAt,
    otherModel: !!ctx.model && !!model && ctx.model !== model, estimated: !!ctx.estimated,
  };
}

/** Geladene Skills, aufgeteilt: „immer aktiv“ (vom Admin) und „in diesem Chat geladen“. */
export function skillGroups(ctx: any, pinned: { id: string; name: string }[] = []): { always: any[]; pinned: any[]; loaded: any[] } {
  const all = Array.isArray(ctx?.skills) ? ctx.skills : [];
  const rank = (s: any) => (s.state === "weg" ? 1 : 0);
  // fest geladen (ADR-0022): was der Chat jetzt geladen hat, mit den Tokens der letzten Anfrage, soweit gemessen
  const measured = new Map(all.filter((s: any) => s.source === "pinned" && s.id).map((s: any) => [s.id, s]));
  return {
    always: all.filter((s: any) => s.source === "always"),
    pinned: pinned.map(p => ({ ...p, source: "pinned", tokens: (measured.get(p.id) as any)?.tokens || 0 })),
    loaded: all.filter((s: any) => s.source !== "always" && s.source !== "pinned")
      .sort((a: any, b: any) => rank(a) - rank(b) || (b.tokens || 0) - (a.tokens || 0)),
  };
}

/** Fest geladene Skills eines Chats (`skills_loaded`) mit Namen, unbekannte Ids fallen weg. */
export function pinnedSkills(chat: any, skills: any[]): { id: string; name: string }[] {
  const by = new Map((skills || []).map((s: any) => [s.id, s]));
  return (chat?.skills_loaded || []).filter((id: string) => by.has(id)).map((id: string) => ({ id, name: (by.get(id) as any).name }));
}

/** Adresse der Skill-Seite (zentral oder eigen), leer ohne ID. */
export const skillRoute = (s: any): string => (s?.id ? (s.central ? `/skill/${s.id}/central` : `/skill/${s.id}`) : "");

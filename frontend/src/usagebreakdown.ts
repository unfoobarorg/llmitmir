// Einstellungen → Nutzung: Aufschlüsselung je Modell und Modellgruppe (Server: usagemodels.py).
// Reine Logik ohne Browser, damit frontend/test/usagebreakdown.test.ts sie prüfen kann.

/** Ein Modell, wie es der Server je Zeitraum liefert (usagemodels.report). */
export type ModelUse = { model: string; requests: number; prompt: number; completion: number; task_requests?: number; eur?: number };

export type Row = ModelUse & { name: string; tokens: number; share: number; context: number; external: boolean; billed: boolean };
export type Section = { id: string | null; name: string; requests: number; tokens: number; eur: number; share: number; rows: Row[] };

/** Zeiträume der Seite in Tagen (wie usagemodels.RANGES). */
export const RANGES = [1, 7, 30, 90];

const tokensOf = (m: ModelUse) => (m.prompt || 0) + (m.completion || 0);
/** Externe Modelle mit Abrechnung heißen „anbieter:modell“ (providers.py). */
const isBilled = (id: string) => /^(foundry|anthropic):/.test(id);

/** Je Modell mit Namen, Anteil an den Tokens des Zeitraums und Kontextgröße; gruppiert nach den Modellgruppen des
 *  Admins (Reihenfolge des Admins). Modelle ohne bekannte Gruppe (z. B. nicht mehr angeboten) stehen unter `other`.
 *  `byGroup` false: eine einzige Liste ohne Gruppen. */
export function breakdown(uses: ModelUse[], o: {
  models?: any[]; groups?: { id: string; name: string }[]; names?: Record<string, string>; other: string; all?: string; byGroup?: boolean;
}): Section[] {
  const info = new Map((o.models || []).map((m: any) => [m.id, m]));
  const list = (uses || []).filter(u => u && (u.requests || tokensOf(u) || u.eur));
  const total = list.reduce((s, u) => s + tokensOf(u), 0);
  const reqTotal = list.reduce((s, u) => s + (u.requests || 0), 0);
  // Anteil nach Tokens; ohne Tokens (nur Spracherkennung) nach Anfragen
  const shareOf = (tok: number, req: number) => (total ? tok / total : reqTotal ? req / reqTotal : 0);
  const rows: Row[] = list.map(u => {
    const m: any = info.get(u.model) || {};
    const tokens = tokensOf(u);
    return { ...u, eur: u.eur || 0, name: m.name || o.names?.[u.model] || (u.model === "?" ? o.other : u.model), tokens,
      share: shareOf(tokens, u.requests || 0), context: m.context || 0, external: !!m.external || isBilled(u.model),
      billed: !!m.billed || isBilled(u.model) };
  }).sort((a, b) => b.tokens - a.tokens || b.requests - a.requests || a.name.localeCompare(b.name));
  const section = (id: string | null, name: string, rs: Row[]): Section => {
    const tokens = rs.reduce((s, r) => s + r.tokens, 0), requests = rs.reduce((s, r) => s + (r.requests || 0), 0);
    return { id, name, rows: rs, tokens, requests, eur: rs.reduce((s, r) => s + (r.eur || 0), 0), share: shareOf(tokens, requests) };
  };
  if (o.byGroup === false) return rows.length ? [section(null, o.all || "", rows)] : [];
  const known = new Set((o.groups || []).map(g => g.id));
  const groupOf = (r: Row) => { const g = (info.get(r.model) as any)?.group; return g && known.has(g) ? g : null; };
  const out = (o.groups || []).map(g => section(g.id, g.name, rows.filter(r => groupOf(r) === g.id))).filter(s => s.rows.length);
  const loose = rows.filter(r => !groupOf(r));
  if (loose.length) out.push(section(null, o.other, loose));
  return out;
}

/** Anteil am persönlichen Tageskontingent (nur „Heute“): das, was zuerst ausgeht – Anfragen oder Tokens. */
export function quotaShare(r: { requests: number; tokens: number }, quota: { requests_day?: number; tokens_day?: number } | undefined): number | null {
  const parts: number[] = [];
  if (quota?.requests_day) parts.push((r.requests || 0) / quota.requests_day);
  if (quota?.tokens_day) parts.push((r.tokens || 0) / quota.tokens_day);
  return parts.length ? Math.min(1, Math.max(...parts)) : null;
}

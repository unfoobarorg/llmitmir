// Zugangsprobleme im Chat: welche Hinweise über dem Eingabefeld offen sind. Grundlage ist das Feld `problem` an
// fehlgeschlagenen Werkzeugschritten (credproblem.py) – nie der Fehlertext. Ohne Browser testbar (test/credhint.test.ts).

export const KINDS = ["locked", "auth", "throttled", "blocked"] as const;
export type Kind = typeof KINDS[number];

export interface Problem {
  kind: Kind; cred_id: string; cred: string; cred_type?: string; connector_id?: string | null;
  at: number; wait?: number; until?: number; step_id?: string;
}

export interface HintState {
  now: number;                                            // Sekunden (wie `at` vom Server)
  unlocked?: Record<string, boolean>;                     // Matrix: zuletzt gemeldeter Stand je Zugang
  checks?: Record<string, { ok?: boolean; at?: number }>; // Prüfungen der Zugänge (Zugangsliste)
  dismissed?: Set<string>;                                // geschlossene Hinweise (hintKey)
}

/** Schlüssel eines Hinweises: schließt man ihn, kommt er für denselben Fehler nicht wieder – für einen neuen schon. */
export function hintKey(p: Problem): string { return `${p.cred_id}:${p.kind}:${p.at}`; }

/** Nachrichten seit der letzten Nachricht der Person: der laufende bzw. letzte Durchgang. */
export function lastTurn(messages: any[]): any[] {
  let i = messages.length - 1;
  while (i >= 0 && messages[i]?.role !== "user") i--;
  return messages.slice(i + 1);
}

/** Ist das Problem inzwischen behoben? Entsperrt, Prüfung nach dem Fehler erfolgreich, Wartezeit vorbei. */
export function solved(p: Problem, st: HintState): boolean {
  if (p.kind === "locked") return st.unlocked?.[p.cred_id] === true;
  if (p.kind === "auth") { const c = st.checks?.[p.cred_id]; return !!(c?.ok && (c.at || 0) > p.at); }
  if (p.kind === "throttled") return !!p.until && st.now >= p.until;
  return false;
}

/** Offene Hinweise des letzten Durchgangs, je Zugang einer (der neueste). Ein späterer erfolgreicher Schritt mit
 *  demselben Zugang hebt ihn auf. */
export function openProblems(messages: any[], st: HintState): Problem[] {
  const out = new Map<string, Problem>();
  for (const m of lastTurn(messages || [])) {
    if (m?.role !== "tool") continue;
    const p = m.problem;
    if (m.status === "error" && p?.cred_id && (KINDS as readonly string[]).includes(p.kind)) {
      out.set(p.cred_id, { ...p, step_id: m.id });
    } else if (m.status === "ok" && typeof m.args?.zugang === "string") {
      const name = m.args.zugang.trim().toLowerCase();
      for (const [id, q] of out) if (q.cred.toLowerCase() === name) out.delete(id);
    }
  }
  return [...out.values()].filter(p => !solved(p, st) && !st.dismissed?.has(hintKey(p)));
}

/** Uhrzeit „HH:MM“ (Europe/Berlin wie die Oberfläche) für „wieder ab …“. */
export function clock(seconds: number): string {
  return new Date(seconds * 1000).toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit", timeZone: "Europe/Berlin" });
}

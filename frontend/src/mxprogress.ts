// Fortschritt der Matrix-Einrichtung (matrix/setup): welche Schritte erledigt sind, welcher läuft. Der Server meldet
// den Stand über matrix/login_status ({step, done, total}); die Reihenfolge ist matrix_client.SETUP_STEPS.
// Ohne Browser testbar (frontend/test/mxprogress.test.ts).

export const SETUP_STEPS = ["vault", "device", "backup", "keys"] as const;
export type SetupStep = typeof SETUP_STEPS[number];
export interface SetupProgress { step?: string; done?: number; total?: number }
export interface StepRow { step: SetupStep; state: "done" | "on" | "todo"; done: number; total: number }

/** Zeilen für die Anzeige. Ohne Stand (Antwort noch nicht da): der erste Schritt läuft. */
export function setupRows(p: SetupProgress | null | undefined): StepRow[] {
  const cur = Math.max(0, SETUP_STEPS.indexOf((p?.step || "vault") as SetupStep));
  return SETUP_STEPS.map((step, i) => ({
    step, state: i < cur ? "done" : i === cur ? "on" : "todo",
    done: i === cur ? Math.max(0, Number(p?.done) || 0) : 0, total: i === cur ? Math.max(0, Number(p?.total) || 0) : 0,
  }));
}

/** Zahl mit Tausenderpunkt wie in der Oberfläche (de-DE) – „1.200 von 3.000“. */
export function count(n: number, lang = "de"): string {
  return n.toLocaleString(lang === "de" ? "de-DE" : "en-US");
}

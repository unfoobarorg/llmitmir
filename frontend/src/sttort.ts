// Spracherkennung bei eingeschalteter Gruppen-Policy (ADR-0030): wohin gesprochen wird und ob das hier geht.
// Entschieden wird auf dem Server (modellfreigabe.sprache_grund), beim Abschreiben immer noch einmal. Ohne Browser
// getestet in frontend/test/sttort.test.ts.

/** Stand aus store.data.stt: ganz gesperrt (mit Grund) oder extern. Fehlt er, gilt keine Gruppen-Policy. */
export type SttStand = { gesperrt: string; extern: boolean } | null | undefined;
/** Der Chat, in den gesprochen wird. `neu`: noch nicht gespeichert, dann zählen Projekt und Zugänge seiner Ordner.
 *  `gespraech`: neues Sprachgespräch, der Server legt es ins Projekt „Gespräche“. */
export type SttOrt = { chat?: string; projekt?: string; neu?: boolean; zugaenge?: string[]; gespraech?: boolean };

export function sttOrt(chat: string, projekt?: string | null, ordner: any[] = []): SttOrt {
  if (chat) return { chat };
  const z = [...new Set(ordner.map(o => String(o?.zugang || "")).filter(Boolean))];
  return { neu: true, ...(projekt ? { projekt } : {}), ...(z.length ? { zugaenge: z } : {}) };
}

export const gespraechOrt = (chat?: string | null): SttOrt => chat ? { chat } : { neu: true, gespraech: true };

/** Der Ort als Teil der Adresse von /api/llmitmir/transcribe. Nur Kennungen. */
export function ortAnhaengen(q: URLSearchParams, o?: SttOrt): URLSearchParams {
  if (o?.chat) q.set("chat", o.chat);
  if (o?.projekt) q.set("projekt", o.projekt);
  if (o?.neu) q.set("neu", "1");
  if (o?.gespraech) q.set("gespraech", "1");
  for (const z of o?.zugaenge || []) q.append("zugang", z);
  return q;
}

/** Die Spracherkennung des Browsers schickt den Ton an dessen Hersteller. Mit Gruppen-Policy bleibt sie aus. */
export const browserErlaubt = (s: SttStand): boolean => !s;

/** Vor der Aufnahme: Grund, aus dem hier nicht gesprochen werden kann, sonst leer. `fragen` fragt den Server und wird nur
 *  gebraucht, wenn das Modell extern läuft. Klappt die Frage nicht, wird nicht aufgenommen. */
export async function sttGrund(s: SttStand, o: SttOrt, fragen: (o: SttOrt) => Promise<{ grund: string }>): Promise<string> {
  if (!s) return "";
  if (s.gesperrt) return s.gesperrt;
  if (!s.extern) return "";
  try { return (await fragen(o)).grund || ""; } catch (e: any) { return String(e?.message || e); }
}

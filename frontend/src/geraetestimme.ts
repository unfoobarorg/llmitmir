// Vorlesen in Chats mit internen Daten (nur bei eingeschalteter Gruppen-Policy, ADR-0031): Dort liest nur eine Stimme vor,
// die auf dem Gerät selbst läuft. Ohne Browser getestet in frontend/test/geraetestimme.test.ts.

/** Darf dieser Chat nur mit einer Stimme des Geräts vorgelesen werden? Ohne Gruppen-Policy nie. `d`: store.data, `sperre`:
 *  Grund, aus dem ein Chat kein externes Modell annimmt (external.chatLock). Ein unbekannter Chat zählt als intern. Ein
 *  neues Gespräch (`chatId` leer) zählt wie das Projekt „Gespräche“; gibt es das noch nicht, als intern. */
export function nurGeraet(d: any, chatId: string, chat: any, sperre: (chat: any) => string): boolean {
  if (!d?.external?.nur_lokal_ab) return !!d?.stt;   // sagt der Server nur eins von beidem, gilt die Policy trotzdem
  const projekte: any[] = d.projects || [];
  const c = chatId ? chat : { project_id: projekte.find(p => p.auto === "voice")?.id };
  if (!c || (!chatId && !c.project_id)) return true;
  return !!sperre(c) || !!projekte.find(p => p.id === c.project_id)?.no_external;
}

type Stimme = Pick<SpeechSynthesisVoice, "lang" | "localService" | "default" | "name">;
const norm = (l: string) => String(l || "").toLowerCase().replace("_", "-");   // Android schreibt de_DE

/** Eine Stimme, die laut Browser auf dem Gerät läuft und zur Sprache passt, sonst null. Andere Stimmen des Browsers
 *  schicken den Text an einen Server. */
export function waehleGeraetestimme<T extends Stimme>(stimmen: T[], lang: string): T | null {
  const l = norm(lang) || "de";
  const da = stimmen.filter(v => v.localService === true && norm(v.lang).split("-")[0] === l.split("-")[0]);
  const genau = da.filter(v => norm(v.lang) === l);
  return genau.find(v => v.default) || genau[0] || da.find(v => v.default) || da[0] || null;
}

type Synth = Pick<SpeechSynthesis, "getVoices">;
const gewartet = new WeakSet<object>();

/** Gerätestimme suchen. Die Liste der Stimmen ist anfangs oft leer: darauf einmal kurz warten, danach nicht mehr. */
export async function geraetestimme(synth: Synth | undefined, lang: string, warteMs = 2000): Promise<SpeechSynthesisVoice | null> {
  if (!synth) return null;
  const ende = Date.now() + warteMs;
  while (!synth.getVoices().length && !gewartet.has(synth) && Date.now() < ende) await new Promise(r => setTimeout(r, 100));
  gewartet.add(synth);
  return waehleGeraetestimme(synth.getVoices(), lang);
}

// Spracherkennung: Aufnahmen aufbereiten und Anfragen sparsam planen – reine Logik, ohne Browser testbar.
//
// Der Anbieter zählt jede Abschrift als Anfrage (SAIA: 10 je 10 Sekunden und ein Stunden- bzw. Tageslimit, beide
// für das Konto der Person). Im Sprachgespräch kamen sonst leicht 20 bis 40 Anfragen auf eine lange Äußerung,
// weil jede Zwischenabschrift die ganze bisherige Aufnahme noch einmal schickte.

/** Sprache beim Sprechen: eigene Einstellung, unabhängig von der Oberfläche (wie SPEECH_LANGS in i18n.py).
 *  Namen in der jeweiligen Sprache, damit man die eigene auch bei fremder Oberfläche findet. */
export const SPEECH_LANGS: { code: string; name: string }[] = [
  { code: "de", name: "Deutsch" }, { code: "en", name: "English" }, { code: "fr", name: "Français" },
  { code: "es", name: "Español" }, { code: "it", name: "Italiano" }, { code: "nl", name: "Nederlands" },
  { code: "pl", name: "Polski" }, { code: "tr", name: "Türkçe" },
];

/** Sprache für die Spracherkennung des Browsers (Ersatz ohne Modell beim Anbieter): die eigene Wahl, bei
 *  „Automatisch“ die Sprache der Oberfläche – der Browser kann die Sprache nicht selbst erkennen. */
export function speechLocale(choice: string | undefined, uiLocale: string): string {
  const c = (choice || "auto").toLowerCase();
  return SPEECH_LANGS.some(l => l.code === c) ? c : uiLocale;
}

/** Art einer Abschrift für die Zeitmessung (sttstats.py): Diktat bzw. fertige Äußerung, Zwischenabschrift im Gespräch,
 *  Lauschen auf Stopp/Rufnamen, Teil eines langen Diktats. */
export type SttKind = "final" | "interim" | "check" | "part";

/** Wie lange der Browser für das Aufbereiten einer Aufnahme gebraucht hat (ms) – geht mit der Abschrift an den Server. */
export const encodeMs = new WeakMap<Blob, number>();

/** Abtastrate, die die Spracherkennung bekommt. */
export const STT_RATE = 16000;
/** Höchstens so lang ist ein Stück einer langen Aufnahme (4 Minuten ≈ 7,7 MB; Home Assistant nimmt bis 16 MB an). */
export const PART_SECONDS = 240;

/** Float-Blöcke in der Abtastrate des Geräts → 16 kHz mono, 16 Bit. */
export function toPcm16k(chunks: Float32Array[], rate: number): Int16Array {
  const len = chunks.reduce((a, c) => a + c.length, 0);
  const all = new Float32Array(len); let o = 0;
  for (const c of chunks) { all.set(c, o); o += c.length; }
  const ratio = rate / STT_RATE, n = Math.floor(all.length / ratio);
  const pcm = new Int16Array(n);
  for (let i = 0; i < n; i++) {
    const a = Math.floor(i * ratio), b = Math.min(all.length, Math.floor((i + 1) * ratio));
    let s = 0; for (let j = a; j < b; j++) s += all[j];
    const v = Math.max(-1, Math.min(1, s / Math.max(1, b - a)));
    pcm[i] = v < 0 ? v * 0x8000 : v * 0x7fff;
  }
  return pcm;
}

/** 16-kHz-PCM als WAV-Datei. */
export function wavBlob(pcm: Int16Array): Blob {
  const buf = new ArrayBuffer(44 + pcm.length * 2), dv = new DataView(buf);
  const w = (p: number, s: string) => { for (let i = 0; i < s.length; i++) dv.setUint8(p + i, s.charCodeAt(i)); };
  w(0, "RIFF"); dv.setUint32(4, 36 + pcm.length * 2, true); w(8, "WAVE"); w(12, "fmt ");
  dv.setUint32(16, 16, true); dv.setUint16(20, 1, true); dv.setUint16(22, 1, true); dv.setUint32(24, STT_RATE, true);
  dv.setUint32(28, STT_RATE * 2, true); dv.setUint16(32, 2, true); dv.setUint16(34, 16, true); w(36, "data");
  dv.setUint32(40, pcm.length * 2, true);
  new Int16Array(buf, 44).set(pcm);
  return new Blob([buf], { type: "audio/wav" });
}

/** Stille am Anfang und Ende eines Diktats abschneiden (zwischen Klick und erstem Wort, nach dem letzten Wort bis
 *  zum Klick auf Stopp). Spart Upload und Rechenzeit beim Anbieter und nimmt Whisper die Gelegenheit, in Stille Text zu
 *  erfinden. Vorsichtig: Schwelle aus dem Grundrauschen der Aufnahme selbst, `marginMs` Rand bleibt stehen; ist nichts
 *  deutlich lauter als das Rauschen, bleibt die Aufnahme, wie sie ist. */
export function trimSilence(pcm: Int16Array, marginMs = 400, frameMs = 20): Int16Array {
  const fl = Math.max(1, Math.round(STT_RATE * frameMs / 1000)), n = Math.floor(pcm.length / fl);
  if (n < 10) return pcm;
  const e = new Float64Array(n);
  for (let f = 0; f < n; f++) { let s = 0; for (let i = f * fl; i < (f + 1) * fl; i += 2) s += Math.abs(pcm[i]); e[f] = s / (fl / 2); }
  // Schwelle: deutlich über dem Rauschen (leisestes Zehntel), aber höchstens ein Viertel der lauten Sprache – sonst
  // fiele bei einer Aufnahme ganz ohne Pausen leise Sprache unter die Schwelle.
  const sorted = Array.from(e).sort((x, y) => x - y);
  const thr = Math.max(200, Math.min(sorted[Math.floor(n * 0.1)] * 3, sorted[Math.floor(n * 0.9)] * 0.25));
  let first = -1, last = -1;
  for (let f = 0; f < n; f++) if (e[f] > thr) { if (first < 0) first = f; last = f; }
  if (first < 0) return pcm;
  const margin = Math.round(STT_RATE * marginMs / 1000), min = Math.round(STT_RATE * 0.3);  // unter 0,3 s lohnt es nicht
  let a = Math.max(0, first * fl - margin), b = Math.min(pcm.length, (last + 1) * fl + margin);
  if (a < min) a = 0;
  if (pcm.length - b < min) b = pcm.length;
  return a === 0 && b === pcm.length ? pcm : pcm.subarray(a, b);
}

/** Aufgaben mit höchstens `limit` gleichzeitig ausführen; Ergebnisse in der Reihenfolge der Aufgaben. */
export async function inParallel<T>(jobs: (() => Promise<T>)[], limit: number): Promise<T[]> {
  const out: T[] = new Array(jobs.length);
  let next = 0;
  const worker = async () => { while (next < jobs.length) { const i = next++; out[i] = await jobs[i](); } };
  await Promise.all(Array.from({ length: Math.max(1, Math.min(limit, jobs.length)) }, worker));
  return out;
}

/** Mikrofon im Gespräch: Soll der abgelehnte Zwischenstand dieser Pause jetzt noch einmal angeboten werden?
 *  Nur, wenn seither nichts gesagt wurde, `lateMs` Stille erreicht sind und die Pause (`endMs`) noch läuft. */
export function latePeekDue(o: { retry: boolean; fresh: number; silence: number; lateMs: number; endMs: number }): boolean {
  return o.retry && o.fresh === 0 && o.silence >= o.lateMs && o.silence < o.endMs;
}

/** So viele Teile eines langen Diktats gehen gleichzeitig zum Anbieter (SAIA: 10 Anfragen je 10 s – zwei lassen dem
 *  Gespräch und dem Chat genug Luft). */
export const PART_PARALLEL = 2;

/** Lange Aufnahmen in Stücke von höchstens `maxSamples` teilen – jeweils an der leisesten Stelle (200 ms) in den
 *  letzten `searchSamples` vor der Grenze, damit kein Wort zerschnitten wird. Kurze Aufnahmen bleiben ein Stück. */
export function splitPcm(pcm: Int16Array, maxSamples = PART_SECONDS * STT_RATE, searchSamples = 20 * STT_RATE): Int16Array[] {
  const parts: Int16Array[] = [];
  const win = Math.max(1, Math.floor(STT_RATE / 5));
  let start = 0;
  while (pcm.length - start > maxSamples) {
    const hi = start + maxSamples, lo = Math.max(start + win, hi - searchSamples);
    let best = hi, bestE = Infinity;
    for (let p = lo; p + win <= hi; p += win / 2) {
      let e = 0; for (let i = p; i < p + win; i += 4) e += Math.abs(pcm[i]);
      if (e < bestE) { bestE = e; best = p + Math.floor(win / 2); }
    }
    parts.push(pcm.subarray(start, best));
    start = best;
  }
  parts.push(pcm.subarray(start));
  return parts;
}

/** Abstand zwischen zwei Zwischenabschriften (ms) für eine Äußerung, die schon `spokenMs` dauert: anfangs oft
 *  (damit früh klar ist, ob der Satz fertig ist), bei langen Äußerungen seltener – jede schickt alles noch einmal. */
export function peekGap(spokenMs: number, base = 1200): number {
  return Math.max(base, Math.min(15000, spokenMs * 0.35));
}

/** Abstand zwischen zwei Prüfungen in Bereitschaft (ms), nachdem `misses` Prüfungen hintereinander nicht den
 *  Rufnamen enthielten (Fernseher, Gespräche im Raum): 2,5 s, dann länger, höchstens 8 s. */
export function standbyGap(misses: number, base = 2500): number {
  return Math.min(8000, base * Math.pow(1.5, Math.max(0, Math.min(misses, 6))));
}

/** Aufnahme (Float-Blöcke in der Abtastrate des Geräts) als WAV mit 16 kHz mono – so erwartet es die Spracherkennung. */
export function encodeWav(chunks: Float32Array[], rate: number): Blob {
  const t0 = performance.now();
  const wav = wavBlob(toPcm16k(chunks, rate));
  encodeMs.set(wav, performance.now() - t0);
  return wav;
}

// Hochladen: Grenze, Reihenfolge der Teile, Fortschritt und Zustand – ohne Browser testbar (test/uploadtask.test.ts).
import { t, isDe } from "./i18n";

/** Größte Datei, die der Server zusammensetzt (uploadparts.MAX_TOTAL). */
export const MAX_FILE_MB = 400;
export const MAX_FILE = MAX_FILE_MB * 1024 * 1024;
/** Teile von 768 KB: Reverse-Proxys begrenzen Anfragen oft auf 1 MB, Home Assistant selbst auf 16 MB. */
export const CHUNK = 768 * 1024;
/** So viele Teile gehen gleichzeitig auf die Reise – genug, um die Wartezeit je Anfrage zu überbrücken. */
export const PARALLEL = 4;

const MB = 1024 * 1024;

/** Megabyte für die Anzeige: unter 10 MB mit einer Nachkommastelle, im Deutschen mit Komma. */
export function fmtMB(bytes: number): string {
  const v = Math.max(0, bytes) / MB;
  const s = v >= 10 ? String(Math.round(v)) : String(Math.round(v * 10) / 10);
  return isDe() ? s.replace(".", ",") : s;
}

/** Dateien über der Grenze – die Oberfläche sagt es vor dem Hochladen. */
export function tooLarge(files: Iterable<{ name: string; size: number }>, max = MAX_FILE): { name: string; size: number }[] {
  return Array.from(files).filter(f => f.size > max);
}

export function tooLargeText(f: { name: string; size: number }): string {
  return t("„{name}“ ist zu groß ({size} MB). Erlaubt sind höchstens {max} MB je Datei.", { name: f.name, size: fmtMB(f.size), max: MAX_FILE_MB });
}

/** „Lädt hoch … 42 % (78 von 187 MB)“ */
export function progressText(done: number, total: number): string {
  const pct = total > 0 ? Math.min(100, Math.floor((100 * done) / total)) : 100;
  return t("Lädt hoch … {pct} % ({done} von {total} MB)", { pct, done: fmtMB(done), total: fmtMB(total) });
}

export function partCount(size: number, chunk = CHUNK): number {
  return Math.max(1, Math.ceil(size / chunk));
}

/** Teile senden: Teil 0 zuerst und allein (der Server räumt dabei auf), dann bis zu `parallel` gleichzeitig,
 *  das letzte Teil erst, wenn alle anderen angekommen sind – es setzt die Datei zusammen. Liefert die Antwort des
 *  letzten Teils. Ein Fehler hält die übrigen an. */
export async function sendParts<T>(parts: number, send: (i: number) => Promise<T>, parallel = PARALLEL, signal?: AbortSignal): Promise<T> {
  const check = () => { if (signal?.aborted) throw abortError(); };
  check();
  let last = await send(0);
  if (parts === 1) return last;
  let next = 1, failed: unknown = null;
  const worker = async () => {
    while (next < parts - 1 && !failed) {
      const i = next++;
      try { check(); await send(i); } catch (e) { failed ??= e; }
    }
  };
  await Promise.all(Array.from({ length: Math.max(1, Math.min(parallel, parts - 2)) }, worker));
  if (failed) throw failed;
  check();
  last = await send(parts - 1);
  return last;
}

export function abortError(): Error {
  const e = new Error(t("Hochladen abgebrochen"));
  e.name = "AbortError";
  return e;
}

export const isAbort = (e: any) => e?.name === "AbortError";

export interface UploadOptions {
  /** Fortschritt über alle Dateien: Bytes fertig, Bytes gesamt, Datei gerade dran. */
  onProgress?: (done: number, total: number, name: string) => void;
  signal?: AbortSignal;
}

export type UploadState = "running" | "ok" | "error" | "aborted";

/** Ein Upload aus dem Eingabefeld: Fortschritt, Abbrechen, Fehler – die Anzeige hört über `listen` zu. */
export class UploadTask implements UploadOptions {
  state: UploadState = "running";
  done = 0;
  total: number;
  name: string;
  error = "";
  /** Text und Anhänge sind nach einem Fehler schon zurück im Eingabefeld. */
  restored = false;
  private ctl = new AbortController();
  private subs = new Set<() => void>();

  /** `key`: wohin der Upload gehört (Entwurfsschlüssel), `text`: mitgeschickter Text – kommt bei Fehlern zurück. */
  constructor(public files: File[], public text = "", public key = "") {
    this.total = files.reduce((s, f) => s + f.size, 0);
    this.name = files[0]?.name || "";
  }
  get signal() { return this.ctl.signal; }
  get running() { return this.state === "running"; }
  /** Fehler oder Abbruch steht schon am Eingabefeld – kein zusätzlicher kurzer Hinweis nötig. */
  get shown() { return this.state === "error" || this.state === "aborted"; }
  get label(): string { return this.running ? progressText(this.done, this.total) : this.error; }
  get frac() { return this.total > 0 ? Math.min(1, this.done / this.total) : 1; }

  listen(fn: () => void): () => void { this.subs.add(fn); return () => this.subs.delete(fn); }
  private emit() { for (const fn of this.subs) fn(); }

  onProgress = (done: number, total: number, name: string) => {
    if (!this.running) return;
    this.done = done; this.total = total; this.name = name;
    this.emit();
  };
  abort() { if (this.running) { this.ctl.abort(); this.finish(abortError()); } }
  /** Ende melden: ohne Fehler „ok“, sonst Fehler oder Abbruch mit Meldung. */
  finish(err?: any) {
    if (!this.running) return;
    if (!err) { this.state = "ok"; this.done = this.total; }
    else if (isAbort(err)) { this.state = "aborted"; this.error = t("Hochladen abgebrochen"); }
    else { this.state = "error"; this.error = String(err?.message || err); }
    this.emit();
  }
}

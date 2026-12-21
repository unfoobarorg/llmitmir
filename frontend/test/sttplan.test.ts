// Spracherkennung: lange Aufnahmen teilen, Zwischenabschriften und Bereitschaft sparsam planen.
import { test } from "node:test";
import assert from "node:assert/strict";
import { PART_SECONDS, STT_RATE, inParallel, latePeekDue, peekGap, speechLocale, splitPcm, standbyGap, toPcm16k, trimSilence, wavBlob } from "../src/sttplan";

test("Sprache beim Sprechen ist unabhängig von der Oberfläche", () => {
  assert.equal(speechLocale("de", "en-GB"), "de");
  assert.equal(speechLocale("auto", "en-GB"), "en-GB");   // der Browser kann nicht selbst erkennen
  assert.equal(speechLocale(undefined, "de-DE"), "de-DE");
  assert.equal(speechLocale("xx", "de-DE"), "de-DE");
});

test("kurze Aufnahmen bleiben ein Stück", () => {
  const pcm = new Int16Array(STT_RATE * 30).fill(1000);
  const parts = splitPcm(pcm);
  assert.equal(parts.length, 1);
  assert.equal(parts[0].length, pcm.length);
});

test("lange Aufnahmen werden an einer leisen Stelle geteilt, nichts geht verloren", () => {
  const pcm = new Int16Array(STT_RATE * 600).fill(3000);          // 10 Minuten „Sprache“
  const quiet = STT_RATE * 230;                                    // Pause bei 3:50
  pcm.fill(0, quiet, quiet + STT_RATE / 2);
  const parts = splitPcm(pcm);
  assert.ok(parts.length >= 3, `Stücke: ${parts.length}`);
  assert.ok(parts.every(p => p.length <= PART_SECONDS * STT_RATE));
  assert.equal(parts.reduce((a, p) => a + p.length, 0), pcm.length);
  const cut = parts[0].length;
  assert.ok(cut >= quiet && cut <= quiet + STT_RATE / 2, `Schnitt bei ${cut / STT_RATE} s`);
});

test("jedes Stück bleibt unter der Grenze von Home Assistant (16 MB)", () => {
  const parts = splitPcm(new Int16Array(STT_RATE * 540).fill(2000)).map(wavBlob);
  assert.ok(parts.every(b => b.size < 16 * 1024 * 1024));
});

test("WAV mit 16 kHz aus 48 kHz", () => {
  const pcm = toPcm16k([new Float32Array(48000).fill(0.5)], 48000);
  assert.equal(pcm.length, 16000);
  assert.ok(Math.abs(pcm[100] - 0.5 * 0x7fff) < 2);
});

test("Zwischenabschriften werden bei langen Äußerungen seltener", () => {
  assert.equal(peekGap(1000), 1200);
  assert.ok(peekGap(20000) > peekGap(5000));
  assert.equal(peekGap(120000), 15000);
  // Anzahl über eine Äußerung von 60 s, wenn es dauernd Pausen gäbe: früher bis zu 50, jetzt höchstens etwa 15
  let n = 0, last = -Infinity;
  for (let t = 0; t <= 60000; t += 100) if (t - last >= peekGap(t)) { n++; last = t; }
  assert.ok(n <= 16, `Zwischenabschriften: ${n}`);
});

test("Bereitschaft prüft seltener, solange niemand den Rufnamen sagt", () => {
  assert.equal(standbyGap(0), 2500);
  assert.ok(standbyGap(2) > standbyGap(1));
  assert.equal(standbyGap(50), 8000);
});

// ------------------------------------------------------------------ Tempo (fix/stt-tempo)
/** Rauschen der Stärke `noise`, dazwischen „Sprache“ (Sinus mit `amp`) von `from` bis `to` Sekunden. */
function rec(seconds: number, from: number, to: number, amp = 6000, noise = 40): Int16Array {
  const pcm = new Int16Array(Math.round(seconds * STT_RATE));
  for (let i = 0; i < pcm.length; i++) {
    const s = i / STT_RATE;
    pcm[i] = Math.round((s >= from && s < to ? amp * Math.sin(i / 7) : 0) + noise * Math.sin(i * 1.3));
  }
  return pcm;
}

test("Stille am Anfang und Ende wird abgeschnitten, ein Rand von 0,4 s bleibt", () => {
  const out = trimSilence(rec(10, 3, 6));
  const secs = out.length / STT_RATE;
  assert.ok(secs > 3.7 && secs < 3.9, `Länge ${secs}`);
  assert.ok(out.length < rec(10, 3, 6).length);
});

test("ohne Pausen, ganz leise oder kurz: Aufnahme bleibt, wie sie ist", () => {
  const talk = rec(5, 0, 5);
  assert.equal(trimSilence(talk).length, talk.length);
  const quiet = rec(5, 0, 0);
  assert.equal(trimSilence(quiet).length, quiet.length);
  const edge = rec(4, 0.2, 3.8);                         // weniger als 0,3 s zu holen: nichts ändern
  assert.equal(trimSilence(edge).length, edge.length);
});

test("leiser Anfang einer sonst lauten Aufnahme bleibt erhalten", () => {
  // 2 s Stille, 0,3 s leise (800), dann laut (8000) bis 6 s, danach Stille
  const pcm = rec(8, 2.3, 6, 8000);
  for (let i = Math.round(2 * STT_RATE); i < Math.round(2.3 * STT_RATE); i++) pcm[i] = Math.round(800 * Math.sin(i / 5));
  const out = trimSilence(pcm);
  const start = (pcm.length - out.length) / STT_RATE;   // grob: abgeschnitten vorne + hinten
  assert.ok(out.length / STT_RATE >= 4.0 + 0.3, `zu viel abgeschnitten (${start} s)`);
});

test("inParallel: höchstens n gleichzeitig, Reihenfolge bleibt", async () => {
  let running = 0, peak = 0;
  const jobs = [30, 5, 20, 1, 10].map((ms, i) => async () => {
    running++; peak = Math.max(peak, running);
    await new Promise(r => setTimeout(r, ms));
    running--; return i;
  });
  assert.deepEqual(await inParallel(jobs, 2), [0, 1, 2, 3, 4]);
  assert.equal(peak, 2);
  assert.deepEqual(await inParallel([], 2), []);
});

test("später Zwischenstand: nur nach Ablehnung, in Stille, vor dem Ende der Pause", () => {
  const o = { retry: true, fresh: 0, silence: 750, lateMs: 700, endMs: 1200 };
  assert.equal(latePeekDue(o), true);
  assert.equal(latePeekDue({ ...o, retry: false }), false);
  assert.equal(latePeekDue({ ...o, fresh: 100 }), false);     // inzwischen wieder gesprochen
  assert.equal(latePeekDue({ ...o, silence: 600 }), false);   // noch zu früh
  assert.equal(latePeekDue({ ...o, silence: 1200 }), false);  // Pause schon vorbei: dann zählt die Abschrift am Ende
});

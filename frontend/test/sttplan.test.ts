// Spracherkennung: lange Aufnahmen teilen, Zwischenabschriften und Bereitschaft sparsam planen.
import { test } from "node:test";
import assert from "node:assert/strict";
import { PART_SECONDS, STT_RATE, peekGap, speechLocale, splitPcm, standbyGap, toPcm16k, wavBlob } from "../src/sttplan";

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

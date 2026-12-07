// Hochladen: Grenze vor dem ersten Byte, Reihenfolge und Gleichzeitigkeit der Teile, Fortschrittstext, Zustände.
import { test } from "node:test";
import assert from "node:assert/strict";
import { setLang } from "../src/i18n";
import { MAX_FILE, UploadTask, fmtMB, partCount, progressText, sendParts, tooLarge, tooLargeText } from "../src/uploadtask";

const MB = 1024 * 1024;

test("Grenze: 400 MB je Datei, Meldung nennt Datei, Größe und Grenze", () => {
  setLang("de");
  assert.equal(MAX_FILE, 400 * MB);
  const files = [{ name: "klein.pdf", size: 3 * MB }, { name: "export.zip", size: 401 * MB }, { name: "genau.bin", size: 400 * MB }];
  assert.deepEqual(tooLarge(files).map(f => f.name), ["export.zip"]);
  assert.equal(tooLargeText(files[1]), "„export.zip“ ist zu groß (401 MB). Erlaubt sind höchstens 400 MB je Datei.");
});

test("Fortschrittstext wie gewünscht, auch auf Englisch", () => {
  setLang("de");
  assert.equal(progressText(78 * MB, 187 * MB), "Lädt hoch … 41 % (78 von 187 MB)");
  assert.equal(progressText(0, 0), "Lädt hoch … 100 % (0 von 0 MB)");
  assert.equal(fmtMB(1.5 * MB), "1,5");
  setLang("en");
  assert.equal(progressText(MB / 2, 4 * MB), "Uploading … 12 % (0.5 of 4 MB)");
  setLang("de");
});

test("Teile: 768 KB, mindestens eins", () => {
  assert.equal(partCount(0), 1);
  assert.equal(partCount(768 * 1024), 1);
  assert.equal(partCount(768 * 1024 + 1), 2);
  assert.equal(partCount(187 * MB), 250);
});

const tick = () => new Promise(r => setTimeout(r, 1));

test("Teil 0 zuerst allein, dann parallel, das letzte erst zum Schluss", async () => {
  const log: string[] = [];
  let open = 0, most = 0;
  const res = await sendParts(10, async i => {
    open++; most = Math.max(most, open); log.push(`+${i}`);
    await tick();
    open--; log.push(`-${i}`);
    return i;
  }, 4);
  assert.equal(res, 9);
  assert.deepEqual(log.slice(0, 2), ["+0", "-0"]);           // Teil 0 allein
  assert.deepEqual(log.slice(-2), ["+9", "-9"]);             // letztes allein, nach allen anderen
  assert.equal(most, 4);                                     // nie mehr als 4 gleichzeitig
  assert.equal(log.filter(x => x.startsWith("+")).length, 10);
});

test("eine Datei aus einem Teil: genau eine Anfrage; zwei Teile: nacheinander", async () => {
  const seen: number[] = [];
  await sendParts(1, async i => { seen.push(i); });
  assert.deepEqual(seen, [0]);
  seen.length = 0;
  await sendParts(2, async i => { seen.push(i); });
  assert.deepEqual(seen, [0, 1]);
});

test("ein Fehler hält die übrigen an, das letzte Teil geht nicht mehr raus", async () => {
  const sent: number[] = [];
  await assert.rejects(sendParts(20, async i => { sent.push(i); await tick(); if (i === 3) throw new Error("HTTP 500"); }, 4), /HTTP 500/);
  assert.ok(!sent.includes(19));
  assert.ok(sent.length < 20);
});

test("Abbrechen: keine weiteren Teile", async () => {
  const ctl = new AbortController();
  const sent: number[] = [];
  await assert.rejects(sendParts(20, async i => { sent.push(i); if (i === 2) ctl.abort(); await tick(); }, 2, ctl.signal),
    (e: any) => e.name === "AbortError");
  assert.ok(!sent.includes(19));
});

test("UploadTask: Fortschritt, Abbruch, Fehler, Meldung an Zuhörer", () => {
  setLang("de");
  const f = (name: string, size: number) => ({ name, size }) as File;
  const task = new UploadTask([f("a.zip", 100 * MB), f("b.zip", 87 * MB)], "Hallo", "chat1");
  assert.equal(task.total, 187 * MB);
  let calls = 0;
  task.listen(() => calls++);
  task.onProgress(78 * MB, 187 * MB, "a.zip");
  assert.equal(task.label, "Lädt hoch … 41 % (78 von 187 MB)");
  assert.equal(task.running, true);
  task.abort();
  assert.equal(task.state, "aborted");
  assert.equal(task.signal.aborted, true);
  assert.equal(task.shown, true);
  task.onProgress(100 * MB, 187 * MB, "b.zip");   // nach dem Abbruch zählt nichts mehr
  assert.equal(task.done, 78 * MB);
  assert.equal(calls, 2);

  const err = new UploadTask([f("c.pdf", 1)]);
  err.finish(new Error("Datei zu groß für den Webserver"));
  assert.equal(err.state, "error");
  assert.equal(err.label, "Datei zu groß für den Webserver");
  const ok = new UploadTask([f("d.pdf", 1)]);
  ok.finish();
  assert.equal(ok.state, "ok");
  assert.equal(ok.shown, false);
});

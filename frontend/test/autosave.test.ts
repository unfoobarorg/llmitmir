// Auto-Save (autosave.ts): Pause beim Tippen, sofort bei Schaltern, Rückgängig-Stapel, Rückfrage, Konflikt, Gültigkeit.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { AutoSave, confirmText, same, type Clock } from "../src/autosave";

/** Uhr zum Vorspulen. */
function fakeClock() {
  let now = 0; let id = 0;
  const timers = new Map<number, { at: number; fn: () => void }>();
  const clock: Clock = { now: () => now, set: (fn, ms) => { timers.set(++id, { at: now + ms, fn }); return id; }, clear: (h) => { timers.delete(h); } };
  const tick = async (ms: number) => {
    now += ms;
    for (const [k, v] of [...timers].sort((a, b) => a[1].at - b[1].at)) if (v.at <= now) { timers.delete(k); v.fn(); }
    for (let i = 0; i < 5; i++) await Promise.resolve();
    await new Promise(r => setImmediate(r));
  };
  return { clock, tick };
}

function setup(over: Partial<ConstructorParameters<typeof AutoSave>[0]> = {}) {
  const { clock, tick } = fakeClock();
  const saved: { k: string; v: any; o: any }[] = []; const applied: [string, any][] = []; const states: string[] = [];
  const s = new AutoSave({
    save: async (k, v, o) => { saved.push({ k, v, o }); },
    apply: (k, v) => applied.push([k, v]),
    confirm: async () => true,
    conflict: () => {},
    onState: (st) => states.push(st.phase),
    clock, ...over,
  });
  return { s, saved, applied, states, tick };
}

test("Schalter speichern sofort, Tippen erst nach einer Sekunde Pause", async () => {
  const { s, saved, tick } = setup();
  s.change("speech", { enabled: false }, { enabled: true });
  await tick(0);
  assert.equal(saved.length, 1);
  s.change("billing", { l: "1" }, { l: "" }, { typing: true, field: "f1" });
  s.change("billing", { l: "12" }, { l: "" }, { typing: true, field: "f1" });
  await tick(900);
  assert.equal(saved.length, 1, "noch in der Pause");
  await tick(200);
  assert.equal(saved.length, 2);
  assert.deepEqual(saved[1].v, { l: "12" });
});

test("Verlassen des Feldes speichert sofort", async () => {
  const { s, saved, tick } = setup();
  s.change("billing", { l: "5" }, { l: "" }, { typing: true, field: "f1" });
  await s.flush();
  assert.equal(saved.length, 1);
  await tick(2000);
  assert.equal(saved.length, 1, "nicht doppelt");
});

test("unverändert zurückgetippt: nichts speichern", async () => {
  const { s, saved } = setup();
  s.change("billing", { l: "5" }, { l: "" }, { typing: true, field: "f1" });
  s.change("billing", { l: "" }, { l: "" }, { typing: true, field: "f1" });
  await s.flush();
  assert.equal(saved.length, 0);
});

test("Rückgängig: Zähler, letzte Änderung zuerst, Tippen im selben Feld ist eine Änderung", async () => {
  const { s, saved, applied, tick } = setup();
  s.change("a", 1, 0); await tick(0);
  s.change("b", "x", "", { typing: true, field: "f2" }); await tick(1000);
  s.change("b", "xy", "x", { typing: true, field: "f2" }); await tick(1000);  // dasselbe Feld: kein zweiter Eintrag
  assert.equal(s.undoCount, 2);
  assert.equal(s.state.count, 2);
  await s.undo();
  assert.deepEqual(applied.at(-1), ["b", ""]);
  assert.deepEqual(saved.at(-1), { k: "b", v: "", o: { undo: true } });
  await s.undo();
  assert.deepEqual(applied.at(-1), ["a", 0]);
  assert.equal(s.undoCount, 0);
});

test("nach acht Sekunden ist Rückgängig weg", async () => {
  const { s, tick } = setup();
  s.change("a", 1, 0); await tick(0);
  assert.equal(s.undoCount, 1);
  await tick(8000);
  assert.equal(s.undoCount, 0);
  assert.equal(s.state.phase, "idle");
});

test("heikel: der Server fragt nach, bestätigt wird ohne Rückgängig gespeichert", async () => {
  let asked = "";
  const { s, saved, tick } = setup({
    save: async (k, v, o) => { if (!o.confirmed) throw Object.assign(new Error("Bitte bestätigen: Konnektor entfernen"), { code: "confirm" }); saved.push({ k, v, o }); },
    confirm: async (text) => { asked = text; return true; },
  });
  s.change("connectors", [], [{ id: "k1" }]); await tick(0);
  assert.match(asked, /Konnektor entfernen/);
  assert.deepEqual(saved[0].o, { confirmed: true });
  assert.equal(s.undoCount, 0);
});

test("heikel abgelehnt: der alte Wert kommt zurück", async () => {
  const { s, applied, tick } = setup({
    save: async () => { throw Object.assign(new Error("Bitte bestätigen: x"), { code: "confirm" }); },
    confirm: async () => false,
  });
  s.change("credentials_policy", { lock_chats: false }, { lock_chats: true }); await tick(0);
  assert.deepEqual(applied.at(-1), ["credentials_policy", { lock_chats: true }]);
});

test("schon in der Oberfläche bestätigt (Löschen): gleich mit confirmed, ohne Rückgängig", async () => {
  const { s, saved, tick } = setup();
  s.change("connectors", [], [{ id: "k1" }], { confirmed: true }); await tick(0);
  assert.deepEqual(saved[0].o, { confirmed: true });
  assert.equal(s.undoCount, 0);
});

test("Konflikt: Rückgängig für den Bereich verworfen, Seite lädt neu", async () => {
  let conflict = "";
  const { s, tick } = setup({
    save: async (k) => { if (k === "billing") throw Object.assign(new Error("Anna hat das gerade geändert"), { code: "conflict" }); },
    conflict: (k) => { conflict = k; },
  });
  s.change("a", 1, 0); await tick(0);
  s.change("billing", 2, 1); await tick(0);
  assert.equal(conflict, "billing");
  assert.equal(s.undoCount, 1);
  assert.equal(s.state.phase, "error");
});

test("Fehler vom Server: nicht gespeichert, beim nächsten Verlassen neuer Versuch", async () => {
  let fail = true; const saved: any[] = [];
  const { s, tick } = setup({ save: async (_k, v) => { if (fail) throw new Error("Bitte einen gültigen Umrechnungskurs eintragen"); saved.push(v); } });
  s.change("billing", { usd_eur: "0," }, { usd_eur: "0.86" }, { typing: true, field: "f1" });
  await s.flush();
  assert.equal(s.state.phase, "error");
  assert.deepEqual(s.dirtyKeys, ["billing"]);
  fail = false;
  await s.flush(); await tick(0);
  assert.deepEqual(saved, [{ usd_eur: "0," }]);
  assert.equal(s.state.phase, "saved");
});

test("erst zusammen gültig: Ungültiges wird nicht gespeichert", async () => {
  const { s, saved } = setup({ validate: (_k, v) => (v.cron ? null : "Zeitplan fehlt") });
  s.change("task", { cron: "" }, { cron: "0 7 * * *" });
  await s.flush();
  assert.equal(saved.length, 0);
  assert.equal(s.state.phase, "invalid");
  s.change("task", { cron: "0 8 * * *" }, { cron: "" });
  await s.flush();
  assert.equal(saved.length, 1);
});

test("Rückfragetext: jeder Punkt einzeln, ohne Fachjargon des Servers", () => {
  assert.equal(confirmText("Bitte bestätigen: Konnektor entfernen; die Werkbank entfernen"), "Wirklich Konnektor entfernen, die Werkbank entfernen?");
  assert.equal(confirmText("Etwas anderes"), "Etwas anderes");
  const ganz = "Home Assistant lockern? Danach dürfen auch externe Modelle diese Daten verarbeiten.";
  assert.equal(confirmText("Bitte bestätigen: " + ganz), ganz);
  assert.ok(same({ a: 1 }, { a: 1 }) && !same({ a: 1 }, { a: 2 }));
});

test("Admin: keine Speicherleiste mehr, Geheimnisse nur mit „Übernehmen“", () => {
  const src = readFileSync(join(process.cwd(), "frontend", "src", "admin.ts"), "utf8");
  assert.doesNotMatch(src, /dirty: this\.dirty/);
  assert.doesNotMatch(src, /type="password"[^>]*@input=\$\{\(e: any\) => change/);
  assert.match(src, /<lm-secret/);
});

test("überall Auto-Save: keine Speicherleiste mehr für Vorhandenes, „Anlegen“ bleibt für Neues", () => {
  const src = (f: string) => readFileSync(join(process.cwd(), "frontend", "src", f), "utf8");
  assert.doesNotMatch(src("settings.ts"), /dirty: this\.dirty/);
  assert.doesNotMatch(src("settings.ts"), /type="password"/, "Schlüssel nur über lm-secret");
  for (const f of ["pages.ts", "pages2.ts", "pages3.ts"]) assert.match(src(f), /new ObjectSaver\(this/, f);
  // Speicherleisten nur noch für neue Objekte
  assert.doesNotMatch(src("pages.ts"), /this\.dirty && p\.id/);
  assert.match(src("pages2.ts"), /this\.dirty && !x\.id/);
  assert.match(src("pages2.ts"), /this\.dirty && !s\.id/);
  assert.match(src("pages2.ts"), /this\.dirty && !c\.id/);
  // Dateien löschen fragt nach
  for (const f of ["pages.ts", "pages2.ts"]) assert.match(src(f), /Datei „\{name\}“ löschen\?/, f);
});

test("Seite während des Speicherns verlassen: die Leiste blendet trotzdem aus (H1)", async () => {
  let release: () => void = () => {};
  const { s, states, tick } = setup({ save: () => new Promise<void>(r => { release = r; }) });
  s.change("cred", { token: "neu" }, { token: "•••" });
  await tick(0);
  assert.equal(states.at(-1), "saving");
  const done = s.flush().then(() => s.dispose());  // wie objsave.dispose() beim Schließen des Popups
  release(); await done; await tick(0);
  assert.equal(states.at(-1), "saved");
  await tick(8000);
  assert.equal(states.at(-1), "idle", "„Gespeichert“ darf nicht stehen bleiben");
});

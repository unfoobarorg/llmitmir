// Auto-Save für ganze Objekte (objsavecore.ts, Kern von objsave.ts): Version mitschicken, nur „rev“ vom Server übernehmen, Konflikt lädt neu,
// heikle Änderung fragt nach und schickt „confirmed“, Ungültiges wird nicht gespeichert.
import { test } from "node:test";
import assert from "node:assert/strict";
import type { Clock } from "../src/autosave";

import { ObjectSaverCore } from "../src/objsavecore";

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

function setup(server: (d: any, o: any) => Promise<any>, over: any = {}) {
  const { clock, tick } = fakeClock();
  let obj: any = { id: "p1", name: "Alt", rev: 3 };
  const calls: { d: any; o: any }[] = []; const asked: string[] = []; let reloaded = 0; let loads = 0;
  const host: any = new EventTarget(); host.renderRoot = { activeElement: null };
  const saver = new ObjectSaverCore(host, {
    get: () => obj, put: (d) => { obj = d; },
    save: async (d, o) => { calls.push({ d: JSON.parse(JSON.stringify(d)), o }); return server(d, o); },
    reload: () => { reloaded++; }, label: () => obj.name, ...(over.validate ? { validate: over.validate } : {}),
  }, { confirm: async (x: string) => { asked.push(x); return over.answer ?? true; }, notify: () => {}, onState: () => {},
    afterSave: () => { loads++; }, isSecret: () => false, clock });
  return { saver, calls, asked, tick, get obj() { return obj; }, get reloaded() { return reloaded; }, get loads() { return loads; } };
}

test("schickt die bekannte Version und übernimmt vom Server nur die neue", async () => {
  const s = setup(async (d) => ({ ...d, name: "vom Server", rev: d.rev + 1 }));
  s.saver.set("name", "Neu", true);
  await s.tick(0);
  assert.equal(s.calls.length, 1);
  assert.equal(s.calls[0].o.base, 3);
  assert.equal(s.calls[0].d.name, "Neu");
  assert.equal(s.obj.rev, 4);
  assert.equal(s.obj.name, "Neu", "was die Seite zeigt, bleibt stehen");
  assert.equal(s.loads, 1);
});

test("Konflikt: nichts übernehmen, neu laden", async () => {
  const s = setup(async () => { throw Object.assign(new Error("in einem anderen Fenster geändert"), { code: "conflict" }); });
  s.saver.set("name", "Neu", true);
  await s.tick(0);
  assert.equal(s.reloaded, 1);
});

test("heikle Änderung: Rückfrage, dann mit confirmed", async () => {
  const s = setup(async (d, o) => {
    if (!o.confirmed) throw Object.assign(new Error("Bitte bestätigen: x"), { code: "confirm" });
    return { ...d, rev: d.rev + 1 };
  });
  s.saver.set("no_external", false, true);
  await s.tick(0); await s.tick(0);
  assert.equal(s.asked.length, 1);
  assert.equal(s.calls.length, 2);
  assert.equal(s.calls[1].o.confirmed, true);
  assert.equal(s.obj.rev, 4);
});

test("Rückfrage abgelehnt: alter Stand zurück", async () => {
  const s = setup(async () => { throw Object.assign(new Error("Bitte bestätigen: x"), { code: "confirm" }); }, { answer: false });
  s.saver.set("no_external", false, true);
  await s.tick(0); await s.tick(0);
  assert.equal(s.obj.no_external, undefined);
  assert.equal(s.obj.name, "Alt");
});

test("ungültig (z. B. Zeitplan): nicht speichern", async () => {
  const s = setup(async (d) => ({ ...d, rev: d.rev + 1 }), { validate: (d: any) => (d.name ? null : "Name fehlt") });
  s.saver.set("name", "", true);
  await s.tick(2000);
  assert.equal(s.calls.length, 0);
});

test("Tippen: erst nach der Pause speichern, beim Wechsel sofort", async () => {
  const s = setup(async (d) => ({ ...d, rev: d.rev + 1 }));
  s.saver.change({ ...s.obj, name: "A" });
  await s.tick(10);
  assert.equal(s.calls.length, 1, "ohne Fokus kein Tippen: sofort");
  s.saver.set("name", "B");
  await s.saver.switching();
  assert.equal(s.calls.length, 2);
  assert.equal(s.calls[1].d.name, "B");
});

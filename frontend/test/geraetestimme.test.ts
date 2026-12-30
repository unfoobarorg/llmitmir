// Vorlesen in Chats mit internen Daten (ADR-0031): Wann gilt es, welche Stimme liest, und dass sonst nichts hinausgeht.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { geraetestimme, nurGeraet, waehleGeraetestimme } from "../src/geraetestimme";
import { Speaker } from "../src/voiceio";

const v = (name: string, lang: string, localService: boolean, def = false): any => ({ name, lang, localService, default: def });
const policy = { external: { nur_lokal_ab: "intern" }, stt: { gesperrt: "", extern: false }, projects: [] as any[] };
const nie = () => "", immer = () => "gesperrt";

test("Ohne Gruppen-Policy gilt nichts davon", () => {
  assert.equal(nurGeraet({ external: {}, stt: null, projects: [] }, "c1", undefined, immer), false);
  assert.equal(nurGeraet(null, "", undefined, immer), false);
});

test("Mit Gruppen-Policy: nach Chat und Projekt, Unbekanntes zählt als intern", () => {
  assert.equal(nurGeraet(policy, "c1", { id: "c1" }, nie), false);
  assert.equal(nurGeraet(policy, "c1", { id: "c1" }, immer), true);
  assert.equal(nurGeraet(policy, "c1", undefined, nie), true);
  assert.equal(nurGeraet({ ...policy, projects: [{ id: "p", no_external: true }] }, "c1", { id: "c1", project_id: "p" }, nie), true);
  assert.equal(nurGeraet({ external: {}, stt: policy.stt }, "c1", { id: "c1" }, nie), true);
});

test("Neues Gespräch: zählt wie das Projekt „Gespräche“, ohne das Projekt als intern", () => {
  assert.equal(nurGeraet(policy, "", undefined, nie), true);
  const d = { ...policy, projects: [{ id: "g", auto: "voice" }] };
  assert.equal(nurGeraet(d, "", undefined, c => c.project_id === "g" ? "gesperrt" : ""), true);
  assert.equal(nurGeraet(d, "", undefined, nie), false);
});

test("Nur Stimmen, die auf dem Gerät laufen, passend zur Sprache", () => {
  const netz = v("Netz", "de-DE", false, true), at = v("AT", "de-AT", true, true), de = v("DE", "de_DE", true), en = v("EN", "en-US", true);
  assert.equal(waehleGeraetestimme([netz, en], "de-DE"), null);
  assert.equal(waehleGeraetestimme([netz, en, at, de], "de-DE"), de);
  assert.equal(waehleGeraetestimme([netz, en, at], "de-DE"), at);
  assert.equal(waehleGeraetestimme([{ ...de, localService: undefined }], "de"), null);
  assert.equal(waehleGeraetestimme([v("Fil", "fil-PH", true)], "fi-FI"), null);
});

test("Anfangs leere Liste: einmal kurz warten, danach nicht mehr", async () => {
  let n = 0; const de = v("DE", "de-DE", true);
  assert.equal(await geraetestimme({ getVoices: () => (++n > 3 ? [de] : []) }, "de-DE"), de);
  const leer = { getVoices: () => [] };
  assert.equal(await geraetestimme(leer, "de-DE", 150), null);
  const t0 = Date.now();
  assert.equal(await geraetestimme(leer, "de-DE", 5000), null);
  assert.ok(Date.now() - t0 < 1000);
  assert.equal(await geraetestimme(undefined, "de-DE"), null);
});

test("Das Sprachgespräch sagt der Stimme, zu welchem Chat der Text gehört und ob nur das Gerät lesen darf", () => {
  const s = readFileSync("frontend/src/voice.ts", "utf8");
  const ab = s.slice(s.indexOf("this.speaker = new Speaker("));
  assert.ok(ab.indexOf("sp.ort = () => this.sttOrt(); sp.nurGeraet = () => this.nurGeraet();") < ab.indexOf("sp.prefetch("));
  assert.ok(ab.includes("sp.ort = () =>"));
});

// ---------------------------------------------------------------- Vorlesen (Speaker) mit nachgestelltem Browser und Server
async function sprecher(o: { stimmen?: any[]; status?: number; gesperrt?: boolean; choice?: any; fallback?: any }) {
  const g = globalThis as any, raus: any[] = [], ha: any[] = [], gesagt: any[] = [];
  const synth = { getVoices: () => o.stimmen || [], cancel() {}, speak(u: any) { gesagt.push([u.text, u.voice?.name]); setTimeout(() => u.onend?.(), 0); } };
  g.SpeechSynthesisUtterance = class { voice: any; lang = ""; onend: any; constructor(public text: string) {} };
  g.speechSynthesis = synth;
  g.window ??= g;
  g.window.speechSynthesis = synth; g.window.SpeechSynthesisUtterance = g.SpeechSynthesisUtterance;
  const node = () => ({ connect() {}, stop() {}, gain: {}, set onended(f: any) { (this as any).f = f; }, start() { setTimeout(() => (this as any).f?.(), 0); } });
  const ctx: any = { createAnalyser: () => ({ ...node(), fftSize: 0 }), createBufferSource: node, decodeAudioData: async () => ({}) };
  const hass = {
    fetchWithAuth: async (_u: string, i: any) => { raus.push(JSON.parse(i.body)); return new Response(JSON.stringify(o.gesperrt ? { gesperrt: true } : {}), { status: o.status || 200 }); },
    callApi: async (...a: any[]) => { ha.push(a); throw new Error("kein HA"); },
  };
  const sp = new Speaker(hass, ctx);
  sp.lang = "de-DE"; sp.choice = o.choice || { kind: "robot", voice: "robot", effect: false };
  sp.fallback = o.fallback || { kind: "ha", engine: "tts.cloud" };
  const fertig = async () => { for (let i = 0; i < 400 && sp.busy; i++) await new Promise(r => setTimeout(r, 10)); assert.equal(sp.busy, false); };
  return { sp, raus, ha, gesagt, fertig };
}
const LOKAL = v("Lokal", "de-DE", true), NETZ = v("Netz", "de-DE", false, true);

test("Sonst bleibt alles wie bisher: eingebaute Stimme mit Angabe des Chats, dann die Ersatzstimme", async () => {
  const a = await sprecher({ stimmen: [LOKAL, NETZ] });
  a.sp.ort = () => ({ chat: "c1" });
  a.sp.say("Hallo"); await a.fertig();
  assert.deepEqual(a.raus, [{ text: "Hallo", lang: "de-DE", voice: "robot", chat: "c1" }]);
  assert.deepEqual([a.ha.length, a.gesagt.length], [0, 0]);
  const b = await sprecher({ stimmen: [LOKAL, NETZ], status: 502 });
  b.sp.say("Hallo"); await b.fertig();
  assert.equal(b.ha.length, 1);
  assert.deepEqual(b.gesagt, [["Hallo", "Netz"]]);
});

for (const choice of [{ kind: "robot", voice: "robot", effect: false }, { kind: "ha", engine: "tts.cloud" }, { kind: "browser" }]) {
  test(`Interner Chat, eingestellt ${choice.kind}: nur die Gerätestimme liest`, async () => {
    const a = await sprecher({ stimmen: [NETZ, LOKAL], choice });
    a.sp.nurGeraet = () => true;
    await a.sp.prefetch(["Einen Moment."]);
    a.sp.say("Geheim"); await a.fertig();
    assert.deepEqual([a.raus, a.ha, a.gesagt], [[], [], [["Geheim", "Lokal"]]]);
  });
}

test("Keine Gerätestimme: still, der Text erscheint, und es geht weiter", async () => {
  const a = await sprecher({ stimmen: [NETZ] }), bild: any[] = []; let hinweis = 0;
  a.sp.nurGeraet = () => true; a.sp.onSpeak = x => bild.push(x); a.sp.onStumm = () => hinweis++;
  a.sp.say("Eins"); a.sp.say("Zwei"); await a.fertig();
  assert.deepEqual([a.raus, a.ha, a.gesagt], [[], [], []]);
  assert.deepEqual(bild.filter(Boolean), ["Eins", "Zwei"]);
  assert.ok(hinweis > 0 && a.sp.stumm);
  // „Ohne Stimme“ ist eine Einstellung, dazu braucht es keinen Hinweis
  const b = await sprecher({ stimmen: [NETZ], choice: { kind: "none" } });
  b.sp.nurGeraet = () => true; b.sp.onStumm = () => assert.fail("kein Hinweis");
  b.sp.say("Eins"); await b.fertig();
});

test("Wird der Chat mittendrin intern, gilt es ab dem nächsten Stück, auch für die Ersatzstimme", async () => {
  const a = await sprecher({ stimmen: [LOKAL] }); let intern = false;
  a.sp.nurGeraet = () => intern;
  a.sp.say("Offen"); intern = true; a.sp.say("Geheim"); await a.fertig();
  assert.deepEqual(a.raus.map(x => x.text), ["Offen"]);
  assert.deepEqual(a.gesagt, [["Geheim", "Lokal"]]);
  const b = await sprecher({ stimmen: [LOKAL], status: 502 }); intern = false;
  b.sp.nurGeraet = () => intern;
  b.sp.say("Offen"); intern = true; await b.fertig();     // eingebaute Stimme gestört, inzwischen intern
  assert.deepEqual([b.ha, b.gesagt], [[], [["Offen", "Lokal"]]]);
});

test("Lehnt der Server ab, liest die Gerätestimme und nicht die Ersatzstimme", async () => {
  const a = await sprecher({ stimmen: [NETZ, LOKAL], status: 403, gesperrt: true });
  a.sp.say("Geheim"); await a.fertig();
  assert.deepEqual([a.ha, a.gesagt], [[], [["Geheim", "Lokal"]]]);
  assert.equal(a.sp.choice.kind, "robot");               // für andere Stücke bleibt die eingestellte Stimme
});

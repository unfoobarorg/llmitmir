// Neuladen ohne Doppelaufrufe (api.ts, Store.load / Store.loadChat).
import { test } from "node:test";
import assert from "node:assert/strict";
import { Api, DELTA, Store } from "../src/api";

function storeCounting() {
  const calls: string[] = [];
  const hass: any = { language: "de", themes: { darkMode: false },
    connection: { sendMessagePromise: async (m: any) => {
      calls.push(m.type);
      await new Promise(r => setTimeout(r, 5));
      if (m.type === "llmitmir/bootstrap") return { settings: { language: "de", ui_lang: "de" }, runs: {}, permissions: [], inbox: [], version: "1", chats: [] };
      if (m.type === "llmitmir/chat/get") return { chat: { id: m.chat_id, messages: [] }, files: [] };
      return {};
    } } };
  const s = new Store();
  s.api = new Api(hass);
  return { s, calls };
}

test("viele meta-Ereignisse kurz hintereinander: höchstens zwei Bootstraps", async () => {
  const { s, calls } = storeCounting();
  await Promise.all([s.load(), s.load(), s.load(), s.load()]);
  assert.equal(calls.filter(c => c === "llmitmir/bootstrap").length, 2);   // der laufende + einmal danach
  await s.load();
  assert.equal(calls.filter(c => c === "llmitmir/bootstrap").length, 3);   // später wieder ganz normal
});

test("derselbe Chat wird nicht doppelt gleichzeitig geholt", async () => {
  const { s, calls } = storeCounting();
  const [a, b] = await Promise.all([s.loadChat("c1", true), s.loadChat("c1", true)]);
  assert.equal(a, b);
  assert.equal(calls.filter(c => c === "llmitmir/chat/get").length, 1);
  await s.loadChat("c1", true);
  assert.equal(calls.filter(c => c === "llmitmir/chat/get").length, 2);
});

test("Textstücke wecken nur DELTA-Hörer, nicht die ganze Oberfläche", async () => {
  const { s } = storeCounting();
  await s.load();
  s.chats.set("c1", { id: "c1", messages: [{ id: "m1", role: "assistant", content: "" }] });
  let change = 0, delta = 0;
  s.addEventListener("change", () => change++);
  s.addEventListener(DELTA, () => delta++);
  s.handle({ type: "delta", chat_id: "c1", message_id: "m1", seq: 1, content: "Hal" });
  s.handle({ type: "delta", chat_id: "c1", message_id: "m1", seq: 2, content: "lo" });
  assert.equal(s.chats.get("c1").messages[0].content, "Hallo");
  assert.equal(delta, 2);
  assert.equal(change, 0);
  s.handle({ type: "run", chat_id: "c1", status: "done" });
  assert.equal(change, 1);   // alles andere wie bisher
});

test("Ereignisse vor dem ersten Bootstrap gehen nicht verloren", async () => {
  const { s } = storeCounting();
  const loading = s.load();   // Abo läuft schon, Bootstrap noch unterwegs
  s.handle({ type: "chat", chat: { id: "neu", title: "Frisch", updated: 5 } });
  await loading;
  assert.equal(s.data.chats[0]?.id, "neu");
});

test("unveränderter Chat: der Server schickt ihn nicht noch einmal, der Stand bleibt", async () => {
  const sent: any[] = [];
  const hass: any = { language: "de", themes: { darkMode: false }, connection: { sendMessagePromise: async (m: any) => {
    sent.push(m);
    if (m.rev === "b:1") return { unchanged: true, rev: "b:1", files: ["neu.txt"] };
    return { chat: { id: m.chat_id, messages: [{ id: "x" }] }, files: [], rev: "b:1" };
  } } };
  const s = new Store();
  s.api = new Api(hass);
  const first = await s.loadChat("c1", true);
  const again = await s.loadChat("c1", true);
  assert.equal(sent[0].rev, undefined);
  assert.equal(sent[1].rev, "b:1");
  assert.equal(again, first);
  assert.deepEqual(s.chatFiles.get("c1"), ["neu.txt"]);
});

test("gelesen markieren zählt den Stand hoch – das Fenster zieht mit, das nächste Öffnen bleibt unverändert", async () => {
  const sent: any[] = [];
  let n = 1, rev = "b:1";
  const hass: any = { language: "de", themes: { darkMode: false }, connection: { sendMessagePromise: async (m: any) => {
    sent.push(m);
    if (m.type.endsWith("chat/seen")) { const before = rev; rev = `b:${++n}`; return { ok: true, last_seen: 9, rev_before: before, rev }; }
    if (m.rev === rev) return { unchanged: true, rev, files: [] };
    return { chat: { id: m.chat_id, messages: [], last_seen: 1 }, files: [], rev };
  } } };
  const s = new Store();
  s.api = new Api(hass);
  await s.loadChat("c1", true);
  await s.markSeen("c1");
  assert.equal(s.chats.get("c1").last_seen, 9);
  await s.loadChat("c1", true);
  assert.equal(sent.at(-1).rev, "b:2");
  // Stand davor unbekannt (z. B. inzwischen gespeichert): nichts übernehmen, beim Öffnen kommt der ganze Chat
  n = 5; rev = "b:5";   // jemand anderes hat gespeichert
  await s.markSeen("c1");
  const r = await s.loadChat("c1", true);
  assert.equal(r.last_seen, 1);
});

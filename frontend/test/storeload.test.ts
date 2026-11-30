// Neuladen ohne Doppelaufrufe (api.ts, Store.load / Store.loadChat).
import { test } from "node:test";
import assert from "node:assert/strict";
import { Api, Store } from "../src/api";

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

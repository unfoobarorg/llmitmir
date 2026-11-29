// Dialoge lesen den Dunkelmodus aus store.data.__dark: er darf ein Neuladen (store.load) nicht verlieren.
import { test } from "node:test";
import assert from "node:assert/strict";
import { Api, Store } from "../src/api";

function storeWith(dark: boolean) {
  const hass: any = { language: "de", themes: { darkMode: dark },
    connection: { sendMessagePromise: async (m: any) => (m.type === "llmitmir/bootstrap" ? { settings: { language: "de", ui_lang: "de" }, runs: {}, permissions: [], inbox: [], version: "1" } : {}) } };
  const s = new Store();
  s.api = new Api(hass);
  return s;
}

test("load behält den Dunkelmodus (Bestätigungsdialoge bleiben dunkel)", async () => {
  const s = storeWith(true);
  await s.load();
  assert.equal(s.data.__dark, true);
  await s.load();   // zweites Neuladen (z. B. nach dem Umbenennen eines Zugangs)
  assert.equal(s.data.__dark, true);
});

test("load: heller Modus bleibt hell", async () => {
  const s = storeWith(false);
  await s.load();
  assert.equal(s.data.__dark, false);
});

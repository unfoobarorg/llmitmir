// Schalter Chat | Code und Anzeige der Umgebung (LLMitMir Code) ohne Browser.
import { test } from "node:test";
import assert from "node:assert/strict";
import { branchGone, envLabel, folderDetails, folderLabel, hasFolder, inMode, inModeItems, isCodeKind, itemMode, modeWaiting, parentPath, toggleCode } from "../src/codemode";

test("Chats stehen unter Chat, Code-Sessions (auch frühere Coworks) unter Code, Aufgabenläufe in keinem", () => {
  assert.ok(isCodeKind("code") && isCodeKind("cowork") && !isCodeKind("chat"));
  assert.ok(inMode({ kind: "chat" }, "chat") && !inMode({ kind: "chat" }, "code"));
  assert.ok(inMode({ kind: "code" }, "code") && inMode({ kind: "cowork" }, "code") && !inMode({ kind: "code" }, "chat"));
  assert.ok(!inMode({ kind: "task_run" }, "chat") && !inMode({ kind: "task_run" }, "code") && !inMode(null, "chat"));
});

test("Chip zeigt Repo und Ordner, im Arbeitsbereich nichts Eigenes", () => {
  assert.equal(envLabel(null), "");
  assert.equal(envLabel({ art: "arbeitsbereich" }), "");
  assert.equal(envLabel({ art: "gitlab", projekt: "ich/notizen", ordner: "llmm" }), "notizen/llmm");
  assert.equal(envLabel({ art: "gitlab", projekt: "ich/notizen", ordner: "" }), "notizen");
  assert.equal(envLabel({ art: "nextcloud", ordner: "Projekte/A" }, "Cloud"), "Cloud /Projekte/A");
});

test("Admin → Code: nur Abweichungen bleiben gespeichert", () => {
  let c = { max_file_mb: 50, users: {} as Record<string, any> };
  c = toggleCode(c, "u1", "code", false);
  assert.deepEqual(c.users, { u1: { off: true } });
  c = toggleCode(c, "u1", "gitlab", false);
  assert.deepEqual(c.users.u1, { off: true, arts_off: ["gitlab"] });
  c = toggleCode(toggleCode(c, "u1", "code", true), "u1", "gitlab", true);
  assert.deepEqual(c.users, {});
});

test("Seitenbereich: Ordner erkennen und eine Ebene höher", () => {
  assert.ok(hasFolder({ art: "gitlab", zugang: "g1" }) && hasFolder({ art: "nextcloud", zugang: "n1" }));
  assert.ok(!hasFolder({ art: "arbeitsbereich" }) && !hasFolder({ art: "gitlab" }) && !hasFolder(null));
  assert.equal(parentPath("a/b/c"), "a/b");
  assert.equal(parentPath("a"), "");
  assert.equal(parentPath(""), "");
});

test("Punkt am Schalter: wartet im Chat- oder im Code-Modus eine Freigabe?", () => {
  const chats = [{ id: "c1", kind: "chat" }, { id: "k1", kind: "code" }, { id: "k2", kind: "cowork" }, { id: "t1", kind: "task_run" }];
  assert.deepEqual(modeWaiting(chats, []), { chat: false, code: false });
  assert.deepEqual(modeWaiting(chats, [{ chat_id: "c1" }]), { chat: true, code: false });
  assert.deepEqual(modeWaiting(chats, [{ chat_id: "k1" }]), { chat: false, code: true });
  assert.deepEqual(modeWaiting(chats, [{ chat_id: "k2" }, { chat_id: "c1" }]), { chat: true, code: true });
  // Teilaufgabe, die es nicht mehr gibt: es zählt der Hauptchat in der Kette
  assert.deepEqual(modeWaiting(chats, [{ chat_id: "weg", chain: ["k1"], root_chat_id: "k1" }]), { chat: false, code: true });
  // Läufe geplanter Aufgaben und unbekannte Chats gehören zu keinem Modus
  assert.deepEqual(modeWaiting(chats, [{ chat_id: "t1" }, { chat_id: "unbekannt" }]), { chat: false, code: false });
});

test("Projekte und Sektionen gehören genau einem Modus, ohne Angabe Chat", () => {
  assert.equal(itemMode({ mode: "code" }), "code");
  for (const x of [{}, { mode: "chat" }, { mode: "irgendwas" }, null, undefined]) assert.equal(itemMode(x), "chat");
  const items = [{ id: "a" }, { id: "b", mode: "code" }, { id: "c", mode: "chat" }];
  assert.deepEqual(inModeItems(items, "chat").map(x => x.id), ["a", "c"]);
  assert.deepEqual(inModeItems(items, "code").map(x => x.id), ["b"]);
  assert.deepEqual(inModeItems(undefined, "code"), []);
});

test("Weitere Ordner zeigen den Branch (name@branch) und ob er gelöscht ist", () => {
  assert.equal(folderLabel({ art: "gitlab", name: "homeassistant", branch: "feature/searxng" }), "homeassistant@feature/searxng");
  assert.equal(folderLabel({ art: "gitlab", name: "homeassistant", branch: "" }), "homeassistant");
  assert.equal(folderLabel({ art: "nextcloud", name: "Doku", branch: "x" }), "Doku");
  assert.ok(branchGone({ art: "gitlab", branch: "f", branch_fehlt: true }));
  assert.ok(!branchGone({ art: "gitlab", branch: "f" }) && !branchGone({ art: "nextcloud", branch_fehlt: true }) && !branchGone(null));
});

test("Tooltip eines Ordners nennt Projekt, Pfad, Branch, Recht und ob der Branch gelöscht ist", () => {
  const x = { art: "gitlab", zugang: "z", name: "homeassistant", projekt: "infra/ansible", ordner: "roles/homeassistant",
    branch: "feature/searxng", quelle: "freigabe", recht: "lesen", branch_fehlt: true };
  assert.equal(folderDetails(x, "Arbeit"), "homeassistant@feature/searxng\nProjekt: infra/ansible\nPfad: /roles/homeassistant\n"
    + "Branch: feature/searxng – Branch gelöscht\nRecht: nur lesen\nZugang: Arbeit");
  assert.equal(folderDetails({ art: "gitlab", zugang: "z", projekt: "p", ordner: "", branch: "" }),
    "Hauptordner\nProjekt: p\nPfad: /\nBranch: Standard-Branch\nRecht: lesen und schreiben");
  assert.equal(folderDetails({ art: "nextcloud", zugang: "n", name: "Doku", ordner: "A" }), "Doku\nPfad: /A\nRecht: lesen und schreiben");
  assert.equal(folderDetails({ art: "arbeitsbereich" }), "");
});

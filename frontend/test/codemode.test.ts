// Schalter Chat | Code und Anzeige der Umgebung (LLMitMir Code) ohne Browser.
import { test } from "node:test";
import assert from "node:assert/strict";
import { envLabel, hasFolder, inMode, isCodeKind, parentPath, toggleCode } from "../src/codemode";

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

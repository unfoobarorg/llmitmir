// Schalter Chat | Code und Anzeige der Umgebung (LLMitMir Code) ohne Browser.
import { test } from "node:test";
import assert from "node:assert/strict";
import { envLabel, inMode, isCodeKind } from "../src/codemode";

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

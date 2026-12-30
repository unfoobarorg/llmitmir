// Dateien des Chats: Liste aus Verlauf und Arbeitsbereich, Links im Antworttext.
import { test } from "node:test";
import assert from "node:assert/strict";
import { chatFileList, fileFromHref, linkFileNames, stepFiles } from "../src/chatfiles";

const tool = (name: string, files: any, created = 100, status = "ok") => ({ role: "tool", name, status, files, created });

test("Schritt: Feld files, sonst das Ergebnis älterer Schritte", () => {
  assert.deepEqual(stepFiles(tool("file_write", [{ name: "a.md", aktion: "geändert", size: 3 }])), [{ name: "a.md", aktion: "geändert", size: 3 }]);
  assert.deepEqual(stepFiles({ role: "tool", name: "file_write", status: "ok", content: JSON.stringify({ ok: true, datei: "b.md", groesse: 2 }) }), [{ name: "b.md", aktion: "erstellt" }]);
  assert.deepEqual(stepFiles({ role: "tool", name: "werkbank_fetch", status: "ok", content: JSON.stringify({ im_arbeitsbereich: "o/c.csv" }) }), [{ name: "o/c.csv", aktion: "erstellt" }]);
  assert.deepEqual(stepFiles({ role: "tool", name: "http_request", status: "ok", content: JSON.stringify({ gespeichert: { name: "d.xml" } }) }), [{ name: "d.xml", aktion: "erstellt" }]);
  assert.deepEqual(stepFiles({ role: "tool", name: "mail_read", status: "ok", content: JSON.stringify({ gespeichert: [{ name: "x.pdf" }, { fehler: "zu groß" }] }) }), [{ name: "x.pdf", aktion: "erstellt" }]);
  assert.deepEqual(stepFiles(tool("file_write", [{ name: "a.md", aktion: "erstellt" }], 1, "error")), []);   // fehlgeschlagen: keine Datei
  assert.deepEqual(stepFiles({ role: "tool", status: "ok", content: "Text, kein JSON" }), []);
});

test("Liste: hochgeladen, erstellt, geändert – neueste oben", () => {
  const msgs = [
    { role: "user", created: 10, attachments: ["foto.png", "brief.docx"] },
    tool("file_write", [{ name: "bericht.md", aktion: "erstellt" }], 20),
    tool("file_write", [{ name: "brief.docx", aktion: "geändert" }], 30),
    tool("file_write", [{ name: "bericht.md", aktion: "geändert" }], 40),
  ];
  const stored = [{ name: "foto.png", size: 5, modified: 10 }, { name: "brief.docx", size: 9, modified: 30 }, { name: "bericht.md", size: 7, modified: 40 }];
  const l = chatFileList(msgs, stored);
  assert.deepEqual(l.map(f => [f.name, f.kind, f.time]), [["bericht.md", "geändert", 40], ["brief.docx", "geändert", 30], ["foto.png", "hochgeladen", 10]]);
  assert.equal(l[0].size, 7);
});

test("Liste: Datei ohne Ereignis gilt als erstellt, gelöschte fällt weg, ohne Dateiliste bleibt alles", () => {
  const msgs = [tool("file_write", [{ name: "weg.md", aktion: "erstellt" }], 5)];
  assert.deepEqual(chatFileList(msgs, [{ name: "shell.txt", size: 1, modified: 50 }]).map(f => [f.name, f.kind]), [["shell.txt", "erstellt"]]);
  assert.deepEqual(chatFileList(msgs).map(f => f.name), ["weg.md"]);
  assert.deepEqual(chatFileList([], undefined), []);
});

test("Text: genannte Dateien werden Links, Code und vorhandene Links bleiben", () => {
  const n = ["bericht.md", "daten/zahlen.csv"];
  const h = (x: string) => `#lmfile/${encodeURIComponent(x)}`;
  assert.equal(linkFileNames("Siehe bericht.md.", n), `Siehe [bericht.md](${h("bericht.md")}).`);
  assert.equal(linkFileNames("Datei: /workspace/daten/zahlen.csv fertig", n), `Datei: [/workspace/daten/zahlen.csv](${h("daten/zahlen.csv")}) fertig`);
  assert.equal(linkFileNames("Ich habe `bericht.md` angelegt", n), `Ich habe [\`bericht.md\`](${h("bericht.md")}) angelegt`);
  assert.equal(linkFileNames("Lauf `cat bericht.md` aus", n), "Lauf `cat bericht.md` aus");
  assert.equal(linkFileNames("```\ncat bericht.md\n```", n), "```\ncat bericht.md\n```");
  assert.equal(linkFileNames("Text\n```sh\ncat bericht.md", n), "Text\n```sh\ncat bericht.md");   // Codeblock noch offen (Streaming)
  assert.equal(linkFileNames("[hier bericht.md](https://x.example/a)", n), "[hier bericht.md](https://x.example/a)");
  assert.equal(linkFileNames("https://x.example/bericht.md", n), "https://x.example/bericht.md");
  assert.equal(linkFileNames("mein_bericht.md und bericht.mdx", n), "mein_bericht.md und bericht.mdx");   // nur ganze Namen
  assert.equal(linkFileNames("nichts", []), "nichts");
});

test("Link: Name aus der Adresse, nur eigene Form", () => {
  assert.equal(fileFromHref("#lmfile/daten%2Fzahlen.csv"), "daten/zahlen.csv");
  assert.equal(fileFromHref("https://x.example/"), null);
  assert.equal(fileFromHref(null), null);
});

// Popup „Nachricht schreiben“: Kontext, Prüfung vor dem Senden, Entwurf im Browser (messagelogic.ts).
import { test } from "node:test";
import assert from "node:assert/strict";
import { autoOpen, chatContext, draftKey, editAnswer, isEmpty, mailContext, permissionContext, vorlageContext, pickMatrix, prefillTo, problems, readDraft, replySubject, splitAddrs,
  writeDraft, UNDO_SECONDS, historyStart, historyPush, historyUndo, historyRedo, canUndo, canRedo, HISTORY_MAX, textMaxHeight, useWide, signatureFor, withSignature, setDefault, newSignatureId } from "../src/messagelogic";

const READ = { name: "mail_read", status: "ok", args: { zugang: "Mail", ordner: "INBOX" },
  content: JSON.stringify({ uid: "42", von: "Kim <kim@example.org>", betreff: "Termin", text: "Passt Montag?", ordner: "INBOX" }) };

test("Kontext aus einer Chat-Antwort", () => {
  const c = chatContext({ id: "c1", title: "Planung" }, "x".repeat(9000));
  assert.equal(c.art, "chat");
  assert.equal(c.bezug, "Planung");
  assert.equal(c.text?.length, 8000);
  assert.equal(c.chat_id, "c1");
});

test("Kontext aus einer gelesenen Mail", () => {
  const c = mailContext(READ, "c1")!;
  assert.equal(c.art, "mail");
  assert.equal(c.an, "Kim <kim@example.org>");
  assert.deepEqual(c.antwort_auf, { uid: "42", ordner: "INBOX", zugang: "Mail" });
  assert.equal(mailContext({ ...READ, status: "error" }), null);
  assert.equal(mailContext({ ...READ, name: "mail_list" }), null);
  assert.equal(mailContext({ ...READ, content: "Fehler: x" }), null);
});

test("Betreff und Adressen", () => {
  assert.equal(replySubject("Termin"), "Re: Termin");
  assert.equal(replySubject("AW: Termin"), "AW: Termin");
  assert.deepEqual(splitAddrs("a@x.de; Kim <b@y.de>,"), ["a@x.de", "b@y.de"]);
});

test("Prüfung vor dem Senden", () => {
  const ok = { channel: "mail", zugang: "Mail", an: "a@x.de", cc: "", betreff: "", text: "Hallo" };
  assert.deepEqual(problems(ok), []);
  assert.deepEqual(problems({ ...ok, zugang: "", an: "", text: " " }), ["zugang", "an", "text"]);
  assert.deepEqual(problems({ ...ok, cc: "kaputt" }), ["adresse"]);
  assert.equal(UNDO_SECONDS, 5);
});

test("Empfänger vorschlagen nur bei einer Antwort und leerem Feld", () => {
  const mail = mailContext(READ)!;
  assert.equal(prefillTo("", ["kim@example.org"], mail), "kim@example.org");
  assert.equal(prefillTo("x@y.de", ["kim@example.org"], mail), "x@y.de");
  assert.equal(prefillTo("", ["kim@example.org"], chatContext({ id: "c" }, "t")), "");
});

test("Entwurf im Browser je Stelle", () => {
  assert.equal(draftKey(mailContext(READ)), "lm-message:mail:42");
  assert.equal(draftKey(chatContext({ id: "c1" }, "t")), "lm-message:chat:c1");
  assert.equal(draftKey(null), "lm-message:frei");
  const f = { channel: "mail", zugang: "Mail", raum: "", an: "a@x.de", cc: "", betreff: "B", text: "T", prompt: "P", draft: "D" };
  assert.deepEqual(readDraft(writeDraft(f, 1000), 2000), f);
  assert.equal(readDraft(writeDraft(f, 0), 90_000_000), null);
  assert.equal(readDraft("{kaputt"), null);
  assert.ok(isEmpty({ text: " ", prompt: "" }) && !isEmpty({ text: "", prompt: "x" }));
});

test("Matrix: Raum statt Empfänger, Raum vorbelegen", () => {
  const f = { channel: "matrix", zugang: "GWDG Matrix", raum: "", an: "", cc: "", betreff: "", text: "Hi" };
  assert.deepEqual(problems(f), ["raum"]);
  assert.deepEqual(problems({ ...f, raum: "!a:x", text: " " }), ["text"]);
  assert.deepEqual(problems({ ...f, raum: "!a:x" }), []);
  const accs = [{ name: "GWDG Matrix", raeume: [{ id: "!a:x", name: "Team" }, { id: "!b:x", name: "Kim" }], zuletzt: "!b:x" },
    { name: "Zweit", raeume: [{ id: "!c:x", name: "Einzig" }], zuletzt: "" }];
  assert.deepEqual(pickMatrix(accs, "", ""), { zugang: "GWDG Matrix", raum: "!b:x" });
  assert.deepEqual(pickMatrix(accs, "GWDG Matrix", "!a:x"), { zugang: "GWDG Matrix", raum: "!a:x" });
  assert.deepEqual(pickMatrix(accs, "Zweit", "!weg"), { zugang: "Zweit", raum: "!c:x" });
  assert.deepEqual(pickMatrix([], "x", "y"), { zugang: "", raum: "" });
});

test("Freigabe-Karte: Kontext, Entwurf je Karte, Antwort nur mit bearbeitbaren Feldern", () => {
  const p = { id: "p1", tool: "mail_send", chat_id: "c1", editable: { channel: "mail", zugang: "Mail", an: "kim@example.org", text: "Hallo" } };
  const ctx = permissionContext(p, "Planung")!;
  assert.equal(ctx.freigabe?.id, "p1");
  assert.equal(ctx.freigabe?.form.text, "Hallo");
  assert.equal(draftKey(ctx), "lm-message:perm:p1");
  assert.equal(permissionContext({ id: "p2", tool: "http_request" }), null);
  assert.equal(permissionContext({ id: "p3", editable: { channel: "fax" } }), null);
  assert.deepEqual(editAnswer("mail", { an: "a@x.de", text: "T", raum: "!x" }), { an: "a@x.de", cc: "", bcc: "", betreff: "", text: "T" });
  assert.deepEqual(editAnswer("matrix", { an: "a@x.de", text: "T", raum: "!x" }), { raum: "!x", text: "T" });
});

test("Senden nur über das Popup (ADR 0020): Karte öffnet das Popup einmal je Gerät", () => {
  const p = { id: "p9", tool: "mail_send", popup: true, editable: { channel: "mail", zugang: "Mail", an: "kim@example.org", text: "Hi" } };
  const seen = new Set<string>();
  assert.equal(autoOpen(p, seen), true);
  seen.add("p9");
  assert.equal(autoOpen(p, seen), false);                     // mit ✕ geschlossen: nicht wieder von selbst
  assert.equal(autoOpen({ ...p, id: "p10", popup: false }, seen), false);
  assert.equal(autoOpen({ id: "p11", popup: true }, seen), false);   // ohne Vorbelegung kein Popup
});

test("Anhänge: Text darf an der Karte fehlen, Entwurf einer Aufgabe öffnet vorbelegt", () => {
  const f = { channel: "matrix", zugang: "M", raum: "!r", an: "", cc: "", betreff: "", text: "" };
  assert.deepEqual(problems(f), ["text"]);
  assert.deepEqual(problems(f, true), []);
  const step = { id: "m5", name: "mail_send", status: "denied", vorlage: { channel: "mail", zugang: "Mail", an: "kim@example.org", text: "Hi" } };
  const ctx = vorlageContext(step, { id: "c2", title: "Wochenbericht" })!;
  assert.equal(ctx.vorlage!.form.an, "kim@example.org");
  assert.equal(ctx.freigabe, undefined);                       // sendet selbst über message/send, keine Karte
  assert.equal(draftKey(ctx), "lm-message:vorlage:m5");
  assert.equal(vorlageContext({ id: "m6", name: "mail_send" }, null), null);
});

test("Überarbeitungsstände: mehrstufig zurück und vor, Handänderungen gehen nicht verloren", () => {
  let h = historyStart("");
  h = historyPush(h, "Entwurf 1");
  h = historyPush(h, "Entwurf 2");
  assert.equal(canUndo(h, "Entwurf 2"), true);
  assert.equal(canRedo(h, "Entwurf 2"), false);
  // von Hand geändert, dann zurück: die Handfassung wird ein Stand und lässt sich wiederholen
  const u1 = historyUndo(h, "Entwurf 2 geändert")!;
  assert.equal(u1.text, "Entwurf 2");
  const u2 = historyUndo(u1.h, u1.text)!;
  assert.equal(u2.text, "Entwurf 1");
  const r1 = historyRedo(u2.h, u2.text)!;
  assert.equal(r1.text, "Entwurf 2");
  const r2 = historyRedo(r1.h, r1.text)!;
  assert.equal(r2.text, "Entwurf 2 geändert");
  assert.equal(historyRedo(r2.h, r2.text), null);
  // nach dem Zurückgehen ein neuer Entwurf: die Stände dahinter fallen weg
  const n = historyPush(u2.h, "Entwurf 3");
  assert.deepEqual(n.stack, ["", "Entwurf 1", "Entwurf 3"]);
  assert.equal(canRedo(n, "Entwurf 3"), false);
  // nach einer Handänderung gibt es kein Vor mehr (sie wäre sonst überschrieben)
  assert.equal(canRedo(u2.h, "anders"), false);
  assert.equal(historyUndo(historyStart("x"), "x"), null);
  assert.equal(historyPush(h, "Entwurf 2"), h);
  let big = historyStart("0");
  for (let i = 1; i <= 40; i++) big = historyPush(big, String(i));
  assert.equal(big.stack.length, HISTORY_MAX);
  assert.equal(big.stack[big.pos], "40");
});

test("Textfeld nie höher als Popup bzw. Fenster, breite Ansicht nur mit Platz", () => {
  assert.equal(textMaxHeight(900, 400), 452);
  assert.equal(textMaxHeight(500, 400), 120);
  assert.equal(useWide(true, 1200), true);
  assert.equal(useWide(true, 800), false);
  assert.equal(useWide(false, 1600), false);
});

test("Signaturen: Standard je Zugang, unter den Text, nicht doppelt", () => {
  const sigs = [{ id: "a", name: "Dienst", text: "Jo Beispiel\nTel. 0000" }, { id: "b", name: "Privat", text: "Jo" }];
  assert.equal(signatureFor(sigs, { Dienstpostfach: "a" }, "dienstpostfach"), "a");
  assert.equal(signatureFor(sigs, { Dienstpostfach: "weg" }, "Dienstpostfach"), "");
  assert.equal(signatureFor(sigs, {}, "x"), "");
  assert.equal(withSignature("Hallo Kim,\n\nja.\n", "Jo Beispiel\nTel. 0000"), "Hallo Kim,\n\nja.\n\nJo Beispiel\nTel. 0000");
  assert.equal(withSignature("Hallo\n\nJo", "Jo"), "Hallo\n\nJo");
  assert.equal(withSignature("Hallo", ""), "Hallo");
  assert.equal(withSignature("", "Jo"), "Jo");
  assert.deepEqual(setDefault({ Dienst: "b", Privat: "b" }, "Dienst", "a", true), { Privat: "b", Dienst: "a" });
  assert.deepEqual(setDefault({ Dienst: "a" }, "dienst", "a", false), {});
  assert.deepEqual(setDefault({ Dienst: "b" }, "Dienst", "a", false), { Dienst: "b" });
  assert.match(newSignatureId(), /^sig[0-9a-f]{12}$/);
});

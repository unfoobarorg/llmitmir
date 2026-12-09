// Logik zum Popup „Nachricht schreiben“ (message.ts) ohne Browser – getestet in frontend/test/message.test.ts.
// Kontext aus einer Chat-Antwort oder einer gelesenen Mail, Prüfung vor dem Senden, Entwurf im Browser merken.

export interface MsgContext {
  art: "chat" | "mail" | "frei";
  titel?: string;
  text?: string;
  bezug?: string;
  an?: string;
  betreff?: string;
  chat_id?: string;
  antwort_auf?: { uid: string; ordner: string; zugang?: string };
  /** Das Modell will senden (ADR 0020): Senden beantwortet die Karte, das Werkzeug sendet. */
  freigabe?: Freigabe;
  /** Entwurf einer geplanten Aufgabe (ADR 0020): vorbelegt, die Person sendet selbst wie im freien Popup. */
  vorlage?: { id: string; form: Freigabe["form"] };
}

/** Vorbelegung einer Freigabe-Karte (Backend: messages.edit_form). */
export interface Freigabe {
  id: string;
  tool: string;
  form: { channel: string; zugang: string; an?: string; cc?: string; bcc?: string; betreff?: string; text?: string; raum?: string;
    /** Anhänge des Modells: fest, gehen beim Senden mit */
    anhaenge?: string[] };
}

export interface MsgForm {
  channel: string;
  zugang: string;
  /** Matrix: Raum-ID (nur freigegebene Räume) */
  raum?: string;
  an: string;
  cc: string;
  betreff: string;
  text: string;
}

/** So lange kann die Person das Senden noch zurücknehmen (Q3: Klick = Freigabe, davor kurz Rückgängig; Rückmeldung 04.12.2026: 5 s statt 10 s). */
export const UNDO_SECONDS = 5;
const MAX_CONTEXT = 8000;
const ADDR = /^[^@\s<>,;]+@[^@\s<>,;]+\.[^@\s<>,;]+$/;

/** Kontext aus einer Antwort im Chat. */
export function chatContext(chat: { id?: string; title?: string } | null | undefined, content: string): MsgContext {
  const titel = String(chat?.title || "").slice(0, 200);
  return { art: "chat", titel, bezug: titel, text: String(content || "").slice(0, MAX_CONTEXT), chat_id: chat?.id || undefined };
}

/** Kontext aus einem erfolgreichen „Mail lesen“ (Werkzeug mail_read) – sonst null. */
export function mailContext(step: any, chatId?: string): MsgContext | null {
  if (!step || step.name !== "mail_read" || step.status !== "ok" || !step.content) return null;
  let r: any;
  try { r = JSON.parse(step.content); } catch { return null; }
  if (!r || typeof r !== "object" || !r.uid) return null;
  const betreff = String(r.betreff || "");
  return {
    art: "mail", titel: betreff.slice(0, 200), bezug: betreff.slice(0, 200), betreff, an: String(r.von || ""),
    text: String(r.text || "").slice(0, MAX_CONTEXT), chat_id: chatId,
    antwort_auf: { uid: String(r.uid), ordner: String(r.ordner || step.args?.ordner || "INBOX"), zugang: String(step.args?.zugang || "") },
  };
}

/** Betreff einer Antwort („Re: …“), wie im Backend (messages.reply_subject). */
export function replySubject(s: string): string {
  const v = String(s || "").trim();
  return /^(re|aw|antw)\s*:/i.test(v) ? v : v ? `Re: ${v}` : "";
}

export function splitAddrs(v: string): string[] {
  return String(v || "").split(/[,;\n]+/).map(p => p.trim()).filter(Boolean).map(p => (p.match(/<([^<>]+)>/)?.[1] || p).trim());
}

/** Was vor dem Senden fehlt – als Schlüssel für die Meldung im Popup (leer = alles in Ordnung). */
export function problems(f: MsgForm, withFiles = false): string[] {
  const out: string[] = [];
  if (!f.zugang) out.push("zugang");
  if (f.channel === "matrix") {
    if (!f.raum) out.push("raum");
    if (!f.text.trim() && !withFiles) out.push("text");
    return out;
  }
  const to = splitAddrs(f.an);
  if (!to.length) out.push("an");
  if ([...to, ...splitAddrs(f.cc)].some(a => !ADDR.test(a))) out.push("adresse");
  if (!f.text.trim() && !withFiles) out.push("text");
  return out;
}

/** Erster Empfänger-Vorschlag, wenn das Feld leer ist (bei einer Antwort: der Absender). */
export function prefillTo(current: string, suggestions: string[], ctx: MsgContext | null): string {
  if (current.trim()) return current;
  return ctx?.art === "mail" && suggestions.length ? suggestions[0] : current;
}

/** Schlüssel, unter dem der Entwurf im Browser liegt – je Stelle, damit sich Entwürfe nicht mischen. */
export function draftKey(ctx: MsgContext | null): string {
  if (!ctx) return "lm-message:frei";
  if (ctx.freigabe) return `lm-message:perm:${ctx.freigabe.id}`;
  if (ctx.vorlage) return `lm-message:vorlage:${ctx.vorlage.id}`;
  const id = ctx.antwort_auf?.uid ? `mail:${ctx.antwort_auf.uid}` : ctx.chat_id ? `chat:${ctx.chat_id}` : "frei";
  return `lm-message:${id}`;
}

/** Entwurf aus dem Browser lesen (kaputt oder älter als ein Tag = nichts). */
export function readDraft(raw: string | null, now = Date.now()): (MsgForm & { prompt: string; draft: string }) | null {
  if (!raw) return null;
  try {
    const d = JSON.parse(raw);
    if (!d || typeof d !== "object" || typeof d.text !== "string" || now - Number(d.ts || 0) > 86_400_000) return null;
    return { channel: String(d.channel || "mail"), zugang: String(d.zugang || ""), raum: String(d.raum || ""), an: String(d.an || ""), cc: String(d.cc || ""),
      betreff: String(d.betreff || ""), text: d.text, prompt: String(d.prompt || ""), draft: String(d.draft || "") };
  } catch { return null; }
}

export function writeDraft(f: MsgForm & { prompt: string; draft: string }, now = Date.now()): string {
  return JSON.stringify({ ...f, ts: now });
}

/** Matrix-Konto zum Namen (oder das erste) und sein Raum: gemerkter, zuletzt genutzter oder der einzige. */
export function pickMatrix(accounts: any[], zugang: string, raum: string): { zugang: string; raum: string } {
  const acc = accounts.find(a => a.name === zugang) || accounts[0];
  if (!acc) return { zugang: "", raum: "" };
  const rooms: any[] = acc.raeume || [];
  const keep = rooms.find(r => r.id === raum)?.id || acc.zuletzt || (rooms.length === 1 ? rooms[0].id : "");
  return { zugang: acc.name, raum: keep };
}

/** Hat die Person noch nichts eingegeben, was beim Schließen verloren ginge? */
export function isEmpty(f: Partial<MsgForm> & { prompt?: string }): boolean {
  return !String(f.text || "").trim() && !String(f.prompt || "").trim();
}

/** Kontext für „Bearbeiten“ an einer Freigabe-Karte – nur bei Nachrichtenwerkzeugen mit Vorbelegung, sonst null. */
export function permissionContext(p: any, chatTitle = ""): MsgContext | null {
  const f = p?.editable;
  if (!p?.id || !f || !["mail", "matrix"].includes(f.channel)) return null;
  const titel = String(chatTitle || "").slice(0, 200);
  return { art: "chat", titel, bezug: "", chat_id: p.chat_id || undefined,
    freigabe: { id: String(p.id), tool: String(p.tool || ""), form: { ...f } } };
}

/** Was „Annehmen + Versenden“ im Freigabe-Modus an die Karte schickt: nur die Felder, die sich bearbeiten lassen. */
export function editAnswer(channel: string, f: { an?: string; cc?: string; betreff?: string; text: string; raum?: string; bcc?: string }) {
  return channel === "matrix" ? { raum: f.raum || "", text: f.text }
    : { an: f.an || "", cc: f.cc || "", bcc: f.bcc || "", betreff: f.betreff || "", text: f.text };
}

/** Öffnet sich das Popup für diese Karte von selbst? Nur Karten eines Sendewerkzeugs (ADR 0020), je Karte einmal je Gerät
 *  – wer es mit ✕ schließt, holt es über „Nachricht öffnen“ an der Karte zurück. */
export function autoOpen(p: any, seen: Set<string>): boolean {
  return !!(p?.popup && p.id && p.editable && !seen.has(String(p.id)));
}

/** Entwurf einer geplanten Aufgabe (Werkzeugschritt mit „vorlage“) → Kontext fürs Popup, sonst null. */
export function vorlageContext(step: any, chat: { id?: string; title?: string } | null | undefined): MsgContext | null {
  const f = step?.vorlage;
  if (!step?.id || !f || !["mail", "matrix"].includes(f.channel)) return null;
  const titel = String(chat?.title || "").slice(0, 200);
  return { art: "chat", titel, bezug: "", chat_id: chat?.id || undefined, vorlage: { id: String(step.id), form: { ...f } } };
}

/** Überarbeitungsstände des Textes (Rückmeldung 04.12.2026): Undo/Redo über mehrere Stufen. Ein Stand entsteht bei
 *  jedem Entwurf des Modells; was die Person dazwischen von Hand ändert, wird beim nächsten Entwurf oder beim Zurückgehen
 *  selbst zu einem Stand – so geht keine eigene Änderung verloren. Nur im Speicher des Popups. */
export interface TextHistory { stack: string[]; pos: number }
export const HISTORY_MAX = 30;

export function historyStart(text = ""): TextHistory { return { stack: [text], pos: 0 }; }

/** Neuen Stand anhängen (Redo-Stände dahinter fallen weg); gleicher Text wie der aktuelle Stand zählt nicht doppelt. */
export function historyPush(h: TextHistory, text: string, max = HISTORY_MAX): TextHistory {
  if (h.stack[h.pos] === text) return h;
  const stack = [...h.stack.slice(0, h.pos + 1), text].slice(-max);
  return { stack, pos: stack.length - 1 };
}

/** Von Hand geändert seit dem aktuellen Stand? Dann wird das erst ein eigener Stand. */
function settle(h: TextHistory, current: string): TextHistory { return historyPush(h, current); }

export function canUndo(h: TextHistory, current: string): boolean { return settle(h, current).pos > 0; }
export function canRedo(h: TextHistory, current: string): boolean { return h.stack[h.pos] === current && h.pos < h.stack.length - 1; }

export function historyUndo(h: TextHistory, current: string): { h: TextHistory; text: string } | null {
  const s = settle(h, current);
  if (s.pos <= 0) return null;
  const n = { stack: s.stack, pos: s.pos - 1 };
  return { h: n, text: n.stack[n.pos] };
}

export function historyRedo(h: TextHistory, current: string): { h: TextHistory; text: string } | null {
  if (!canRedo(h, current)) return null;
  const n = { stack: h.stack, pos: h.pos + 1 };
  return { h: n, text: n.stack[n.pos] };
}

/** Größte Höhe des Textfelds, damit es nie über das Popup bzw. Fenster hinausragt: Fensterhöhe minus Rand des Popups
 *  minus alles andere im Popup (Kopf, Felder, Fuß). Mindestens `min`, damit man auf kleinen Bildschirmen noch schreiben kann. */
export function textMaxHeight(viewport: number, popupChrome: number, margin = 48, min = 120): number {
  return Math.max(min, Math.floor(viewport - margin - popupChrome));
}

/** Breite Ansicht nebeneinander (links überarbeiten, rechts der Text): nur, wenn gewünscht und genug Platz ist. */
export const WIDE_MIN = 1000;
export function useWide(wanted: boolean, viewportWidth: number): boolean { return wanted && viewportWidth >= WIDE_MIN; }

/** Signatur (nur E-Mail, Rückmeldung 04.12.2026) – wie messages.py: je Person gespeichert, Standard je Mail-Zugang. */
export interface Signature { id: string; name: string; text: string }

/** ID der Standard-Signatur für diesen Zugang (Groß-/Kleinschreibung egal) oder "". */
export function signatureFor(sigs: Signature[], defaults: Record<string, string>, zugang: string): string {
  const ids = new Set(sigs.map(s => s.id));
  const z = String(zugang || "").toLowerCase();
  for (const [k, v] of Object.entries(defaults || {})) if (k.toLowerCase() === z && ids.has(v)) return v;
  return "";
}

/** Text mit Signatur darunter (eine Leerzeile dazwischen); steht sie schon am Ende, nicht noch einmal. */
export function withSignature(text: string, signature: string): string {
  const body = String(text || "").replace(/\s+$/, "");
  const sig = String(signature || "").replace(/^\n+/, "").replace(/\s+$/, "");
  if (!sig.trim()) return body;
  if (body.endsWith(sig)) return body;
  return body ? `${body}\n\n${sig}` : sig;
}

/** Standard je Zugang nach dem Speichern einer Signatur: setzen, wegnehmen (nur wenn sie es war) oder lassen. */
export function setDefault(defaults: Record<string, string>, zugang: string, id: string, on: boolean): Record<string, string> {
  const out: Record<string, string> = {};
  for (const [k, v] of Object.entries(defaults || {})) if (k.toLowerCase() !== String(zugang).toLowerCase()) out[k] = v;
  const cur = Object.entries(defaults || {}).find(([k]) => k.toLowerCase() === String(zugang).toLowerCase());
  if (on && zugang) out[zugang] = id;
  else if (cur && cur[1] !== id) out[cur[0]] = cur[1];
  return out;
}

/** Höchstens so viele Signaturen je Person (wie messages.MAX_SIGNATURES). */
export const MAX_SIGNATURES = 20;

/** ID für eine neue Signatur (das Backend nimmt sie, wenn sie nur aus Buchstaben, Ziffern, _ und - besteht). */
export function newSignatureId(rand: () => number = Math.random): string {
  return "sig" + Array.from({ length: 12 }, () => Math.floor(rand() * 16).toString(16)).join("");
}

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
  /** Geöffnet über „Bearbeiten“ an einer Freigabe-Karte: Senden beantwortet die Karte, das Werkzeug sendet. */
  freigabe?: Freigabe;
}

/** Vorbelegung einer Freigabe-Karte (Backend: messages.edit_form). */
export interface Freigabe {
  id: string;
  tool: string;
  form: { channel: string; zugang: string; an?: string; cc?: string; bcc?: string; betreff?: string; text?: string; raum?: string };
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

/** So lange kann die Person das Senden noch zurücknehmen (Q3: Klick = Freigabe, davor 10 s Rückgängig). */
export const UNDO_SECONDS = 10;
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
export function problems(f: MsgForm): string[] {
  const out: string[] = [];
  if (!f.zugang) out.push("zugang");
  if (f.channel === "matrix") {
    if (!f.raum) out.push("raum");
    if (!f.text.trim()) out.push("text");
    return out;
  }
  const to = splitAddrs(f.an);
  if (!to.length) out.push("an");
  if ([...to, ...splitAddrs(f.cc)].some(a => !ADDR.test(a))) out.push("adresse");
  if (!f.text.trim()) out.push("text");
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

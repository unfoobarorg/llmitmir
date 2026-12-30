// Werkzeugaufrufe zwischen zwei sichtbaren Texten zu einer Zeile zusammenfassen (Chat, Expertenansicht).
// Ohne DOM und ohne Home Assistant, damit frontend/test/toolgroups.test.ts es prüfen kann.
//
// Regeln (vom Nutzer beschlossen, 29.12.2026, „Eine Zeile für alles“; ersetzt „nur gleiche Aufrufe, ab 3“ vom 23.12.2026):
// - alle Aufrufe zwischen zwei sichtbaren Texten bilden einen Abschnitt und stehen als eine Zeile da, auch verschiedene;
// - einzeln sichtbar bleiben Schreibendes, Freigaben, Rückfragen, Abgelehntes und Fehler. Sie stehen an ihrer Stelle im
//   Ablauf, danach beginnt eine neue Zeile;
// - Befehle der Werkbank (Sandbox) kommen mit in die Zeile, solange sie ohne Freigabe liefen und mit Exit-Code 0 endeten
//   (30.12.2026) – technisch gelten sie als schreibend, in Code-Sessions wären sonst fast alle Schritte einzeln;
// - Gedanken trennen nicht, sie stehen im aufgeklappten Abschnitt an ihrer Stelle.
import { stepFiles } from "./chatfiles";
import { t, tb } from "./i18n";
import { exitWarn } from "./toolview";

/** Teilaufgaben haben eine eigene Karte; Rückfragen, Anträge und Meldungen gehen die Person direkt an. */
const SINGLE = new Set(["unterchat_starten", "unterchat_nachricht", "rueckfrage_stellen", "code_ordner_anfragen",
  "connect_form", "task_result", "ergebnis_melden"]);
const HIDDEN = new Set(["zwischenprompt_einordnen"]);
/** Die Schrittliste steht in der Session Rail: Der Aufruf allein ist keine Zeile wert. */
const QUIET = new Set(["progress_update"]);
/** Schreiben, auch wenn das Merkmal vom Server fehlt (ältere Chats) oder „nein“ sagt (Datei im Arbeitsbereich). */
const WRITES = new Set(["file_write", "shell", "code_write", "code_edit", "code_move", "code_delete", "code_branch",
  "dav_write", "ews_save", "mail_send", "mail_change", "matrix_send", "notify"]);

/** Kurzer Text zum Aufruf, wie er in der Schrittzeile hinter dem Namen steht. */
export function stepArg(m: any): string {
  const a = m?.args || {};
  return String(a.anfrage || a.url || a.pfad || a.name || a.entity_id || a.filter || a.typ || (a.domain ? `${a.domain}.${a.service}` : "") || "");
}

/** Ziel eines Aufrufs für die zugeklappte Zeile: bei URLs nur der Host, bei Befehlen ihre erste Zeile, sonst stepArg. */
export function stepTarget(m: any): string {
  const arg = stepArg(m);
  if (/^https?:\/\//i.test(arg)) {
    try { return new URL(arg).host; } catch { /* kaputte URL: wie sie ist */ }
  }
  return arg || String(m?.args?.befehl || "").trim().split("\n")[0];
}

/** Schreibend? Neuere Schritte tragen das Merkmal vom Server (agent.py _mark_step); für ältere Chats eine Schätzung. */
export function isWrite(m: any): boolean {
  if (WRITES.has(m?.name)) return true;
  if (typeof m?.schreibend === "boolean") return m.schreibend;
  if (m?.change || m?.vorlage || m?.diff || m?.automode) return true;
  if (m?.name === "http_request") return !["GET", "HEAD"].includes(String(m.args?.methode || "GET").toUpperCase());
  return false;
}

/** Darf in den Abschnitt? Was die Person sehen soll, ohne aufzuklappen, bleibt einzeln – auch neu entstandene Dateien. */
export function groupable(m: any): boolean {
  if (!m || m.role !== "tool" || SINGLE.has(m.name) || HIDDEN.has(m.name)) return false;
  if (m.status && m.status !== "ok" && m.status !== "running") return false;   // Fehler, abgelehnt
  if (m.freigabe || m.change || m.vorlage || m.diff?.length || stepFiles(m).length) return false;
  if (m.name === "shell") return !exitWarn(m);
  return !isWrite(m);
}

/** Assistentennachricht ohne sichtbaren Text (nur Werkzeugaufrufe, ggf. Gedanken): trennt keinen Abschnitt. Eine
 *  laufende Nachricht zählt nicht dazu – aus ihr kann noch Text werden. */
export function silentAssistant(m: any): boolean {
  return m?.role === "assistant" && !m.streaming && !(m.content || "").trim() && !m.error && !m.code_commit && !m.changes;
}

export type SectionItem = { call: any } | { thought: string };
export type ToolRow =
  | { kind: "section"; key: string; items: SectionItem[]; calls: any[] }   // eine Zeile, aufklappbar
  | { kind: "single"; m: any }                                             // eigene Karte
  | { kind: "thought"; text: string };                                     // Gedanken zwischen zwei Karten

export interface ToolBlock {
  end: number;       // Index nach der letzten Nachricht (dort geht die normale Darstellung weiter)
  rows: ToolRow[];   // kann leer sein (nur stille Nachrichten)
  steps: any[];      // alle sichtbaren Werkzeugschritte, in Reihenfolge
}

/** Alles zwischen zwei sichtbaren Nachrichten: Startindex → Zeilen. */
export function findBlocks(msgs: any[]): Map<number, ToolBlock> {
  const out = new Map<number, ToolBlock>();
  let i = 0;
  while (i < msgs.length) {
    if (msgs[i]?.role !== "tool" && !silentAssistant(msgs[i])) { i++; continue; }
    const start = i;
    while (i < msgs.length && (msgs[i]?.role === "tool" || silentAssistant(msgs[i]))) i++;
    out.set(start, block(msgs.slice(start, i), i));
  }
  return out;
}

const section = (items: SectionItem[]): ToolRow => {
  const calls = items.flatMap(x => ("call" in x ? [x.call] : []));
  return { kind: "section", key: String(calls[0]?.id ?? ""), items, calls };
};

function block(msgs: any[], end: number): ToolBlock {
  const rows: ToolRow[] = [];
  const steps = msgs.filter(m => m.role === "tool" && !HIDDEN.has(m.name));
  let cur: SectionItem[] | null = null;
  let pend: SectionItem[] = [];   // Gedanken und stille Aufrufe, die noch keiner Zeile gehören
  const close = () => {
    if (cur) rows.push(section([...cur, ...pend]));
    else for (const p of pend) if ("thought" in p) rows.push({ kind: "thought", text: p.thought });
    cur = null; pend = [];
  };
  for (const m of msgs) {
    if (m.role === "assistant") { if (m.reasoning) pend.push({ thought: m.reasoning }); continue; }
    if (HIDDEN.has(m.name)) continue;
    if (!groupable(m)) { close(); rows.push({ kind: "single", m }); continue; }
    if (QUIET.has(m.name)) { pend.push({ call: m }); continue; }
    cur = [...(cur || []), ...pend, { call: m }]; pend = [];
  }
  // nur stille Aufrufe, sonst nichts: dann stehen sie doch da, damit kein Schritt verloren geht
  if (!cur && !rows.length && pend.some(p => "call" in p)) { cur = pend; pend = []; }
  close();
  return { end, rows, steps };
}

// ------------------------------------------------------------------------------------------ Text der Zeile

type Phrase = (n: number, calls: any[]) => string;
/** Verschiedene Ziele: dieselbe Datei in drei Teilen gelesen ist eine Datei. */
const distinct = (calls: any[]) => new Set(calls.map(c => stepArg(c) || c.id)).size;
const files: Phrase = (_n, c) => { const n = distinct(c); return n === 1 ? t("1 Datei gelesen") : t("{n} Dateien gelesen", { n }); };
const folders: Phrase = (_n, c) => { const n = distinct(c); return n === 1 ? t("1 Ordner angesehen") : t("{n} Ordner angesehen", { n }); };
const pages: Phrase = (_n, c) => { const n = distinct(c); return n === 1 ? t("1 Seite abgerufen") : t("{n} Seiten abgerufen", { n }); };
const search: Phrase = n => n === 1 ? t("im Web gesucht") : t("{n}-mal im Web gesucht", { n });
const requests: Phrase = n => n === 1 ? t("1 Anfrage gestellt") : t("{n} Anfragen gestellt", { n });
const events: Phrase = () => t("Termine gelesen");
const ha: Phrase = n => n === 1 ? t("Home Assistant abgefragt") : t("{n}-mal Home Assistant abgefragt", { n });
const mails: Phrase = n => n === 1 ? t("1 Mail gelesen") : t("{n} Mails gelesen", { n });
const skills: Phrase = (_n, c) => { const n = distinct(c); return n === 1 ? t("1 Skill geladen") : t("{n} Skills geladen", { n }); };
const commands: Phrase = n => n === 1 ? t("1 Befehl ausgeführt") : t("{n} Befehle ausgeführt", { n });
const plan: Phrase = () => t("Schrittliste aktualisiert");
const PHRASES: Record<string, Phrase> = {
  code_read: files, file_read: files, dav_read: files, skill_file: files,
  code_list: folders, file_list: folders, dav_list: folders, werkbank_files: folders,
  shell: commands, web_search: search, web_fetch: pages, http_request: requests, dav_request: requests,
  caldav_events: events, ews_events: events, ha_states: ha, ha_history: ha, ha_ws: ha, ha_service: ha,
  mail_list: () => t("Mails gesucht"), mail_read: mails, mail_folders: () => t("Mail-Ordner angesehen"),
  matrix_read: () => t("Matrix gelesen"), matrix_search: n => n === 1 ? t("Matrix durchsucht") : t("{n}-mal Matrix durchsucht", { n }),
  matrix_rooms: () => t("Matrix-Räume angesehen"), ews_contacts: () => t("Kontakte gelesen"),
  llmitmir_info: () => t("in LLMitMir nachgeschlagen"), credentials_list: () => t("Zugänge angesehen"), skill_load: skills,
  code_status: () => t("Umgebung geprüft"), progress_update: plan,
};
export const MAX_PHRASES = 3;

/** Was im Abschnitt passiert ist: „3 Dateien gelesen, 2-mal im Web gesucht“. Reihenfolge nach dem ersten Auftreten;
 *  Werkzeuge ohne eigenen Satz (Konnektoren, MCP) mit ihrem Namen. */
export function sectionText(calls: any[]): string {
  const kinds = new Map<Phrase | string, any[]>();
  const loud = calls.filter(c => !QUIET.has(c.name));
  for (const c of loud.length ? loud : calls) {
    const k = PHRASES[c.name] || `${tb(c.label) || c.name || ""}`;
    kinds.set(k, [...(kinds.get(k) || []), c]);
  }
  const parts = [...kinds].map(([k, cs]) => typeof k !== "string" ? k(cs.length, cs)
    : cs.length === 1 ? k : t("{name} ({n}-mal)", { name: k, n: cs.length }));
  const rest = [...kinds.values()].slice(MAX_PHRASES).reduce((n, cs) => n + cs.length, 0);
  const text = parts.slice(0, MAX_PHRASES).join(", ") + (rest ? ` ${rest === 1 ? t("und 1 weiterer Schritt") : t("und {n} weitere Schritte", { n: rest })}` : "");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export interface SectionSummary {
  text: string;          // was fertig ist (leer, solange nur der erste Aufruf läuft)
  target: string;        // Ziel, wenn es nur einen fertigen Aufruf gibt
  icon: string;          // Symbol des ersten Aufrufs
  running: any | null;   // der Aufruf, der gerade läuft
  ms: number;            // Gesamtdauer der fertigen Aufrufe
}

/** Was die zugeklappte Zeile braucht. */
export function summarize(calls: any[]): SectionSummary {
  const done = calls.filter(c => c.status !== "running");
  return { text: done.length ? sectionText(done) : "", target: done.length === 1 ? stepTarget(done[0]) : "",
    icon: calls.find(c => !QUIET.has(c.name))?.icon || calls[0]?.icon || "tools",
    running: [...calls].reverse().find(c => c.status === "running") || null,
    ms: done.reduce((n, c) => n + (Number(c.ms) || 0), 0) };
}

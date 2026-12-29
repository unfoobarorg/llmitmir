// Gleiche Werkzeugaufrufe hintereinander zu einer Zeile zusammenfassen (Chat, Expertenansicht zuerst).
// Ohne DOM und ohne Home Assistant, damit frontend/test/toolgroups.test.ts es prüfen kann.
//
// Regeln (vom Nutzer beschlossen, 23.12.2026):
// - gruppiert werden nur Aufrufe desselben Werkzeugs über denselben Zugang/Konnektor, direkt hintereinander;
// - sichtbarer Modelltext (Antwort oder Fehler) dazwischen beginnt eine neue Gruppe, Gedanken allein nicht;
// - Schreibendes und Aufrufe mit Freigabe/Rückfrage bleiben einzeln und unterbrechen die Gruppe;
// - erst ab MIN_GROUP Aufrufen, zwei bleiben einzeln; nach URL/Ziel wird nicht getrennt.

export const MIN_GROUP = 3;

/** Werkzeuge, die der Chat ohnehin als eigene Karte zeigt (Teilaufgaben) oder gar nicht (Zwischenprompt). */
const OWN_CARD = new Set(["unterchat_starten", "unterchat_nachricht"]);
const HIDDEN = new Set(["zwischenprompt_einordnen"]);

/** Kurzer Text zum Aufruf, wie er in der Schrittzeile hinter dem Namen steht. */
export function stepArg(m: any): string {
  const a = m?.args || {};
  return String(a.anfrage || a.url || a.pfad || a.name || a.entity_id || a.filter || a.typ || (a.domain ? `${a.domain}.${a.service}` : "") || "");
}

/** Ziel eines Aufrufs für die zugeklappte Zeile: bei URLs nur der Host, sonst der Text aus stepArg. */
export function stepTarget(m: any): string {
  const arg = stepArg(m);
  if (/^https?:\/\//i.test(arg)) {
    try { return new URL(arg).host; } catch { /* kaputte URL: wie sie ist */ }
  }
  return arg;
}

/** Schreibend? Neuere Schritte tragen das Merkmal vom Server (agent.py _mark_step); für ältere Chats eine Schätzung. */
export function isWrite(m: any): boolean {
  if (typeof m?.schreibend === "boolean") return m.schreibend;
  if (m?.change || m?.vorlage || m?.diff || m?.automode) return true;
  if (m?.name === "http_request") return !["GET", "HEAD"].includes(String(m.args?.methode || "GET").toUpperCase());
  return false;
}

/** Darf in eine Gruppe? Freigaben, Schreibendes, Abgelehntes und eigene Karten nie. */
export function groupable(m: any): boolean {
  if (!m || m.role !== "tool" || OWN_CARD.has(m.name) || HIDDEN.has(m.name)) return false;
  if (m.freigabe || m.status === "denied" || m.change || m.vorlage) return false;
  return !isWrite(m);
}

/** Gleiches Werkzeug über denselben Zugang/Konnektor. */
export function groupKey(m: any): string {
  return `${m?.name || ""}\u0000${m?.args?.zugang || m?.connector || ""}`;
}

/** Assistentennachricht ohne sichtbaren Text (nur Werkzeugaufrufe, ggf. Gedanken): trennt keine Gruppe. */
export function silentAssistant(m: any): boolean {
  return m?.role === "assistant" && !(m.content || "").trim() && !m.error;
}

export interface ToolGroup {
  start: number;     // Index des ersten Aufrufs in der Nachrichtenliste
  end: number;       // Index nach dem letzten Aufruf (dort geht die normale Darstellung weiter)
  calls: any[];      // die Werkzeugschritte der Gruppe, in Reihenfolge
  thoughts: string[]; // Gedanken der stillen Assistentennachrichten dazwischen (aufgeklappt sichtbar)
}

/** Alle Gruppen eines Verlaufs, nach Startindex. */
export function findGroups(msgs: any[], min = MIN_GROUP): Map<number, ToolGroup> {
  const out = new Map<number, ToolGroup>();
  let cur: ToolGroup | null = null;
  let key = "";
  let pend: string[] = [];   // Gedanken seit dem letzten Aufruf der laufenden Gruppe
  const close = () => {
    if (cur && cur.calls.length >= min) out.set(cur.start, cur);
    cur = null; key = ""; pend = [];
  };
  for (let i = 0; i < msgs.length; i++) {
    const m = msgs[i];
    if (m?.role === "tool" && HIDDEN.has(m.name)) continue;            // unsichtbar, trennt nichts
    if (silentAssistant(m)) { if (cur && m.reasoning) pend.push(m.reasoning); continue; }
    if (m?.role === "tool" && groupable(m)) {
      const k = groupKey(m);
      if (cur && k === key) { cur.thoughts.push(...pend); pend = []; cur.calls.push(m); cur.end = i + 1; continue; }
      close();
      cur = { start: i, end: i + 1, calls: [m], thoughts: [] }; key = k;
      continue;
    }
    close();
  }
  close();
  return out;
}

export interface GroupSummary {
  name: string;
  label: string;
  icon: string;
  via: string;           // Zugang oder Konnektor (leer, wenn keiner)
  count: number;
  ok: number;
  errors: number;
  running: any | null;   // der Aufruf, der gerade läuft
  ms: number;            // Gesamtdauer der fertigen Aufrufe
  targets: string[];     // verschiedene Ziele in Reihenfolge des ersten Auftretens
  distinct: number;      // verschiedene Anfragen (gleiche Eingabe = Wiederholung)
}

/** Was die zugeklappte Zeile braucht. */
export function summarize(calls: any[]): GroupSummary {
  const first = calls[0] || {};
  const targets: string[] = [];
  const seen = new Set<string>();
  let ok = 0, errors = 0, ms = 0, running: any = null;
  for (const c of calls) {
    if (c.status === "running") running = c;
    else if (c.status === "ok") ok++;
    else errors++;
    ms += Number(c.ms) || 0;
    const tg = stepTarget(c);
    if (tg && !targets.includes(tg)) targets.push(tg);
    seen.add(JSON.stringify(c.args || {}));
  }
  return { name: first.name || "", label: first.label || first.name || "", icon: first.icon || "tools",
    via: first.args?.zugang || first.connector || "", count: calls.length, ok, errors, running, ms, targets, distinct: seen.size };
}

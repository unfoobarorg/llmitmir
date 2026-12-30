// Dateien eines Chats (Arbeitsbereich): was hochgeladen, erstellt oder geändert wurde – für Dateikarten im Verlauf,
// Links im Antworttext und den Abschnitt „Dateien“ der Session Rail. Reine Logik ohne Browser (Tests: chatfiles.test.ts).
// Die Werkzeugschritte tragen das Feld `files` ([{name, aktion, size}], custom_components/llmitmir/chatfiles.py);
// ältere Chats haben es nicht – dort liest `stepFiles` die Namen aus dem Ergebnis des Schritts.

export type FileKind = "hochgeladen" | "erstellt" | "geändert";
export interface ChatFile { name: string; kind: FileKind; time: number; size?: number }
export interface StepFile { name: string; aktion: "erstellt" | "geändert"; size?: number }

import { t } from "./i18n";

const LINK = "#lmfile/";

/** Beschriftung der Art einer Datei. */
export const kindLabel = (k: FileKind) => (k === "hochgeladen" ? t("hochgeladen") : k === "geändert" ? t("geändert") : t("erstellt"));

/** Dateien, die ein Werkzeugschritt angelegt oder überschrieben hat. */
export function stepFiles(m: any): StepFile[] {
  if (m?.role !== "tool" || m.status !== "ok") return [];
  if (Array.isArray(m.files)) {
    return m.files.filter((f: any) => f && typeof f.name === "string" && f.name)
      .map((f: any) => ({ name: f.name, aktion: f.aktion === "geändert" ? "geändert" : "erstellt", ...(typeof f.size === "number" ? { size: f.size } : {}) }));
  }
  // Schritte aus der Zeit vor dem Feld: Ergebnis ist JSON mit „datei“, „im_arbeitsbereich“ oder „gespeichert“
  let r: any;
  try { r = JSON.parse(m.content || ""); } catch { return []; }
  if (!r || typeof r !== "object") return [];
  const names: string[] = [];
  for (const v of [r.datei, r.im_arbeitsbereich]) if (typeof v === "string" && v) names.push(v);
  const g = r.gespeichert;
  for (const x of Array.isArray(g) ? g : g ? [g] : []) if (x && typeof x.name === "string" && x.name) names.push(x.name);
  const aktion = r.aktion === "geändert" ? "geändert" : "erstellt";
  return names.map(name => ({ name, aktion }));
}

/** Alle Dateien des Chats, neueste zuerst. `stored`: Dateiliste des Arbeitsbereichs (`store.chatFiles`), `undefined` = noch nicht geladen. */
export function chatFileList(messages: any[], stored?: any[]): ChatFile[] {
  const seen = new Map<string, { first: FileKind; kind: FileKind; time: number; size?: number }>();
  const add = (name: string, kind: FileKind, time: number, size?: number) => {
    const old = seen.get(name);
    if (!old) { seen.set(name, { first: kind, kind, time, size }); return; }
    // schon bekannt und jetzt wieder beschrieben: geändert (ein erneutes Hochladen heißt „name (2)“ und ist eine andere Datei)
    seen.set(name, { first: old.first, kind: "geändert", time: Math.max(old.time, time), size: size ?? old.size });
  };
  for (const m of messages || []) {
    const time = Number(m?.created) || 0;
    if (m?.role === "user") {
      for (const a of Array.isArray(m.attachments) ? m.attachments : []) if (typeof a === "string" && a) add(a, "hochgeladen", time);
      continue;
    }
    for (const f of stepFiles(m)) add(f.name, f.aktion, time, f.size);
  }
  const out: ChatFile[] = [];
  const have = stored ? new Map(stored.map((f: any) => [f.name, f])) : null;
  for (const [name, e] of seen) {
    const s = have?.get(name);
    if (have && !s) continue;   // inzwischen gelöscht
    out.push({ name, kind: e.kind, time: e.time || Number(s?.modified) || 0, size: typeof s?.size === "number" ? s.size : e.size });
  }
  for (const s of stored || []) if (!seen.has(s.name)) out.push({ name: s.name, kind: "erstellt", time: Number(s.modified) || 0, size: s.size });
  return out.sort((a, b) => b.time - a.time || a.name.localeCompare(b.name));
}

const esc = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const PREFIX = "(?:/workspace/|arbeitsbereich/|\\./)?";

/** Adresse eines Dateilinks im Text („#lmfile/…“) → Dateiname, sonst null. */
export function fileFromHref(href: string | null | undefined): string | null {
  if (!href || !href.startsWith(LINK)) return null;
  try { return decodeURIComponent(href.slice(LINK.length)) || null; } catch { return null; }
}

/** Nennt der Text eine Datei dieses Chats (Name, auch mit /workspace/ davor), wird daraus ein Link. Code und vorhandene Links bleiben unberührt. */
export function linkFileNames(text: string, names: string[]): string {
  const list = [...new Set(names)].filter(n => n && n.length >= 3).sort((a, b) => b.length - a.length);
  if (!text || !list.length) return text;
  const alt = list.map(esc).join("|");
  const bare = new RegExp(`(^|[^\\w/.\\-\\[(<@])(${PREFIX})(${alt})(?![\\w\\-/])`, "g");
  const exact = new RegExp(`^(${PREFIX})(${alt})$`);
  const href = (n: string) => `${LINK}${encodeURIComponent(n)}`;
  const open = text.indexOf("```");
  const head = open < 0 ? text : text.slice(0, open), tail = open < 0 ? "" : text.slice(open);   // ein noch offener Codeblock bleibt ganz
  const parts = head.split(/(\[[^\]\n]*\]\([^)\n]*\)|```[\s\S]*?```|`[^`\n]+`)/);
  return parts.map((p, i) => {
    if (i % 2 === 0) return p.replace(bare, (_m, pre, pfx, n) => `${pre}[${pfx}${n}](${href(n)})`);
    if (p.startsWith("`") && !p.startsWith("```")) {
      const inner = p.slice(1, -1), m = exact.exec(inner);
      if (m) return `[${p}](${href(m[2])})`;
    }
    return p;
  }).join("") + tail;
}

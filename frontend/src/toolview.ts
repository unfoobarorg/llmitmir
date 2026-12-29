// Werkzeugkarten lesbar machen (Entwurf D „Mischung“, beschlossen am 23.12.2026). Logik ohne DOM, damit
// frontend/test/toolview.test.ts sie ohne Browser prüfen kann; die Darstellung steht in toolcard.ts.
//
// - Befundzeile: ein Satz, was herauskam – nur für die häufigsten Werkzeuge (HTTP, Websuche, Seite abrufen, Befehl,
//   Datei lesen/schreiben, Home Assistant). Ohne Regel gibt es keine Zeile.
// - Allgemeiner Leser: macht aus jedem JSON eine Schlüssel-Wert-Liste, eine Tabelle, eine Trefferliste oder einen
//   gekürzten Text. Keine Werkzeug-Sonderfälle; die Regeln hängen nur an der Form der Daten.
// - Sonderansichten (Befehl, Fehler) brauchen nur shellParts() und argProblems().
import { t } from "./i18n";
import { diffSet } from "./difflogic";
import { stageName } from "./websearch";

export const MAX_LINES = 8;   // Textblock: so viele Zeilen, dann „Noch n Zeilen“
export const MAX_ROWS = 5;    // Tabelle: so viele Zeilen, dann „Alle n Einträge“
export const MAX_HITS = 4;    // Trefferliste: so viele Treffer, dann „Alle n Treffer“
export const MAX_COLS = 8;    // Tabelle: höchstens so viele Spalten

export const isScalar = (v: any) => v === null || typeof v !== "object";
export const isObj = (v: any) => !!v && typeof v === "object" && !Array.isArray(v);

/** Ergebnis eines Schritts: JSON, wenn es eines ist, sonst der Text. */
export function parseResult(content: any): any {
  const s = String(content ?? "");
  if (!/^\s*[[{]/.test(s)) return s;
  try { return JSON.parse(s); } catch { return s; }
}

/** Bytes eines Textes (UTF-8). */
export const byteLen = (s: string) => new TextEncoder().encode(s).length;
export const lineCount = (s: string) => (s ? s.replace(/\n$/, "").split("\n").length : 0);

export function fmtBytes(n: number): string {
  if (n >= 1024 * 1024) return `${(n / 1024 / 1024).toFixed(1)} MB`;
  return n >= 1024 ? `${(n / 1024).toFixed(1)} KB` : `${n} B`;
}

// ---------------------------------------------------------------------------------------------- Befehl (Werkbank)

export interface ShellParts {
  code: number | null;   // Exit-Code (null: nicht lesbar)
  sec: string;           // Laufzeit in Sekunden, wie die Werkbank sie meldet
  timedOut: boolean;
  stdout: string;
  stderr: string;
  cut: boolean;          // „(Ausgabe gekürzt)“
}

/** Ausgabe der Werkbank zerlegen. Das Format schreibt tools/werkbank.py selbst (shell):
 *  „Exit-Code: N[ (Zeitlimit erreicht)] · S s“, danach „--- stdout ---“ und „--- stderr ---“. */
export function shellParts(content: any): ShellParts | null {
  const c = String(content ?? "");
  const m = c.match(/^Exit-Code: (-?\d+|None)( \(Zeitlimit erreicht\))? · ([\d.]+) s\n/);
  if (!m) return null;
  let rest = c.slice(m[0].length);
  const cut = /\n?\(Ausgabe gekürzt\)\n?$/.test(rest);
  if (cut) rest = rest.replace(/\n?\(Ausgabe gekürzt\)\n?$/, "\n");
  let stdout = "", stderr = "";
  const ie = rest.lastIndexOf("--- stderr ---\n");
  if (ie >= 0) { stderr = rest.slice(ie + 15); rest = rest.slice(0, ie); }
  if (rest.startsWith("--- stdout ---\n")) stdout = rest.slice(15);
  const trim = (s: string) => s.replace(/\n$/, "");
  return { code: m[1] === "None" ? null : Number(m[1]), sec: m[3], timedOut: !!m[2], stdout: trim(stdout), stderr: trim(stderr), cut };
}

/** Befehl lief, endete aber mit Exit-Code ≠ 0: gelber Haken statt grünem (rot bleibt für echte Werkzeugfehler). */
export function exitWarn(m: any): boolean {
  if (m?.status !== "ok" || m?.name !== "shell") return false;
  const p = shellParts(m.content);
  return !!p && (p.timedOut || (p.code !== null && p.code !== 0));
}

/** Zeile einer Befehlsausgabe, die nach Fehler aussieht (rot im Terminal). */
export const errorLine = (line: string) => /(✗|✘|\berror\b|\bfehler\b|\bfailed\b|\bfail\b|traceback|exception|assertionerror|npm err!)/i.test(line);

// ---------------------------------------------------------------------------------------------- Fehler

export interface ArgProblems {
  unknown: Record<string, string>;   // falsch benanntes Feld → vorgeschlagener Name („“: kein Vorschlag)
  missing: string[];                 // Pflichtfelder, die fehlen (ausdrücklich gemeldet oder als Vorschlag)
  summary: string;                   // erster Teil der Meldung, für die Befundzeile
}

const QUOTED = /„([^“]+)“/g;
/** Wo in der Meldung von toolargs.py die Erklärung beginnt (Gesendetes, Feldliste, Bitte um neuen Aufruf). */
const TAIL = / (?:Gesendet: |Felder von |Bitte die Feldnamen|Dieses Werkzeug hat keine Parameter|Nichts ausgeführt –)/;

/** Falsch benannte und fehlende Felder aus der Meldung von toolargs.normalize. Kennt die alte Form
 *  („Pflichtfeld „pfad“ fehlt. Gesendet: …“), die neue („„name“ ist kein Feld von code_write – meintest du „pfad“ (…)?
 *  Felder von code_write: pfad (Pflicht, Text): …“) und Mischformen. Ein Vorschlag zählt nur dann als „fehlt“, wenn er
 *  laut Feldliste ein Pflichtfeld ist und nicht gesendet wurde. null: keine solche Meldung. */
export function argProblems(content: any, args: any = {}): ArgProblems | null {
  const c = errorText(content);
  const unknown: Record<string, string> = {};
  for (const m of c.matchAll(/„([^“]+)“ ist kein Feld von [^–.?]+?(?: – meintest du „([^“]+)“(?: \((.*?)\))?\?|\.)/g)) unknown[m[1]] = m[2] || "";
  const missing: string[] = [];
  const req = c.match(/Pflichtfeld(?:er)? ((?:„[^“]+“(?:, )?)+) (?:fehlt|fehlen)\b/);
  if (req) for (const m of req[1].matchAll(QUOTED)) missing.push(m[1]);
  if (!req && !Object.keys(unknown).length) return null;
  const at = c.indexOf("Felder von ");   // i18n-ok: Wortlaut der Servermeldung (toolargs.py), keine Oberfläche
  const list = at >= 0 ? c.slice(at) : "";
  const pflicht = new Set([...list.matchAll(/(?:: |; )([\w.-]+) \(Pflicht\b/g)].map(m => m[1]));
  const sent = (k: string) => isObj(args) && args[k] != null && args[k] !== "";
  for (const g of Object.values(unknown)) if (g && pflicht.has(g) && !sent(g) && !missing.includes(g)) missing.push(g);
  const cut = c.search(TAIL);
  return { unknown, missing, summary: (cut >= 0 ? c.slice(0, cut) : c).trim().replace(/\.$/, "") };
}

/** Nur die fehlenden Pflichtfelder (für ältere Aufrufer). */
export const missingFields = (content: any, args: any = {}): string[] => argProblems(content, args)?.missing || [];

/** Meldung ohne „Fehler:“ vorn. */
export const errorText = (content: any) => String(content ?? "").replace(/^Fehler:\s*/, "").trim();

// ---------------------------------------------------------------------------------------------- Befundzeile

export interface Befund {
  text: string;
  badge?: string;               // kurzer Wert vorn, z. B. „200“ oder „Exit 1“
  tone?: "ok" | "err" | "";     // Farbe des Badges
  err?: boolean;                // die ganze Zeile ist eine Fehlermeldung
}

const countBy = (rows: any[], k: string) => rows.reduce((m: Record<string, number>, r) => (m[r[k]] = (m[r[k]] || 0) + 1, m), {});
const firstLine = (s: string) => s.split("\n").find(l => l.trim())?.trim() || "";
const lastLine = (s: string) => s.split("\n").reverse().find(l => l.trim())?.trim() || "";

function listText(list: any[]): string {
  const n = list.length;
  const st = list.every(x => isObj(x) && typeof x.status === "string") ? countBy(list, "status") : null;
  const base = n === 1 ? t("1 Eintrag") : t("{n} Einträge", { n });
  return st ? `${base}: ${Object.entries(st).map(([k, c]) => `${c} ${k}`).join(", ")}` : base;
}

/** Erstes Listenfeld eines Objekts als „3 voelker: Volk 1, Volk 3, Ableger 4“. */
function arrayField(r: any): string {
  if (Array.isArray(r)) {
    const names = r.map(x => isObj(x) ? x.name || x.friendly_name || x.entity_id : "").filter(Boolean);
    return names.length === r.length && r.length ? `${listText(r)} · ${names.slice(0, 4).join(", ")}${r.length > 4 ? " …" : ""}` : listText(r);
  }
  if (!isObj(r)) return "";
  const hit = Object.entries(r).find(([, v]) => Array.isArray(v)) as [string, any[]] | undefined;
  if (!hit) return "";
  const [k, list] = hit;
  const names = list.map(x => isObj(x) ? x.name || x.friendly_name || x.entity_id : "").filter(Boolean);
  return `${list.length} ${k}${names.length === list.length && list.length ? ": " + names.slice(0, 4).join(", ") + (list.length > 4 ? " …" : "") : ""}`;
}

/** Ein Satz, was beim Aufruf herauskam. null: keine Regel für dieses Werkzeug (dann keine Zeile). */
export function befund(m: any): Befund | null {
  if (!m || m.status === "running" || m.status === "denied") return null;
  const c = String(m.content ?? "");
  if (m.status === "error") {
    const txt = errorText(c);
    return txt ? { err: true, text: argProblems(c, m.args)?.summary || firstLine(txt) } : null;
  }
  const r = parseResult(c);
  switch (m.name) {
    case "http_request": {
      if (!isObj(r)) return c ? { text: firstLine(c) } : null;
      const st = r.status != null ? String(r.status) : "";
      const tone = /^2/.test(st) ? "ok" : /^[45]/.test(st) ? "err" : "";
      let text = "";
      if (Array.isArray(r.json)) text = listText(r.json);
      else if (isObj(r.json)) text = t("Objekt mit {n} Feldern", { n: Object.keys(r.json).length }) + (typeof r.json.status === "string" ? ` · status ${r.json.status}` : "");
      else if (r.json !== undefined) text = String(r.json);
      else if (typeof r.antwort === "string") text = t("Text, {n} Zeilen", { n: lineCount(r.antwort) });
      else if (typeof r.inhalt === "string") text = t("Dokument, {n} Zeilen", { n: lineCount(r.inhalt) });
      else if (r.gespeichert) text = t("gespeichert: {name}", { name: r.gespeichert.name || r.gespeichert.datei || "" });
      return { badge: st || undefined, tone, text };
    }
    case "web_search": {
      if (!isObj(r) || !Array.isArray(r.ergebnisse)) return c ? { text: firstLine(c) } : null;
      const ok = (r.engines_ok || []).length;
      const bad = Object.entries(r.engines_ausgefallen || {});
      const parts = [r.ergebnisse.length === 1 ? t("1 Treffer") : t("{n} Treffer", { n: r.ergebnisse.length })];
      if (r.tiefe) parts.push(stageName(r.tiefe));
      if (r.tiefe || ok || bad.length) {
        parts.push((ok === 1 ? t("1 Engine") : t("{n} Engines", { n: ok }))
          + (bad.length ? ", " + bad.map(([e, w]) => t("{e} ausgefallen ({w})", { e, w: String(w) })).join(", ") : ""));
      }
      if (r.rueckfall) parts.push(t("Rückfall DuckDuckGo"));
      return { text: parts.join(" · ") };
    }
    case "web_fetch": {
      const title = (c.match(/^# (.+)/) || [])[1];
      return { text: (title ? `${title.trim()} · ` : "") + t("{n} Zeilen", { n: lineCount(c) }) };
    }
    case "shell": {
      const p = shellParts(c);
      if (!p) return c ? { text: firstLine(c) } : null;
      const out = p.stdout || p.stderr;
      const sum = (out.match(/^\s*Tests\s+(\d.*)$/m) || [])[1];   // Testsumme (vitest, jest): „Tests  1 failed | 345 passed“
      const text = p.timedOut ? t("Zeitlimit erreicht") : (sum || lastLine(out) || t("keine Ausgabe"));
      return { badge: p.code === null ? "Exit ?" : `Exit ${p.code}`, tone: p.code === 0 && !p.timedOut ? "ok" : "err", text };
    }
    case "file_read":
      return typeof r === "string" ? { text: `${t("{n} Zeilen", { n: lineCount(r) })} · ${fmtBytes(byteLen(r))}` } : { text: arrayField(r) || "" };
    case "file_write": {
      const d = diffSet(m.diff);
      const aktion = isObj(r) && r.aktion ? String(r.aktion) : "";
      const lines = d ? t("+{p} −{m} Zeilen", { p: d.plus, m: d.minus }) : isObj(r) && r.groesse != null ? fmtBytes(Number(r.groesse)) : "";
      return aktion || lines ? { text: [aktion, lines].filter(Boolean).join(" · ") } : null;
    }
    case "ha_states": case "ha_history": case "ha_ws": case "ha_service": {
      if (typeof r === "string") return c ? { text: firstLine(c) } : null;
      if (isObj(r) && r.ok === true && Object.keys(r).length === 1) return { text: t("ausgeführt") };
      const a = arrayField(r);
      return a ? { text: a } : isObj(r) ? { text: t("Objekt mit {n} Feldern", { n: Object.keys(r).length }) } : null;
    }
  }
  return null;
}

// ---------------------------------------------------------------------------------------------- Leser

/** Liste von Treffern: Objekte mit Titel und Adresse (Websuche, Link-Listen anderer Werkzeuge). */
export const hitTitle = (x: any) => String(x?.titel ?? x?.title ?? "");
export const isHits = (v: any) => Array.isArray(v) && v.length > 0 && v.every(x => isObj(x) && hitTitle(x) && typeof x.url === "string");
/** Ob eine Adresse anklickbar wird: nur http(s). Eine fremde Antwort mit „javascript:“ o. ä. bleibt reiner Text. */
export { linkable } from "./safeurl";

/** Liste gleichartiger Objekte → Tabelle. */
export const isTable = (v: any) => Array.isArray(v) && v.length > 0 && v.every(isObj);

/** Spalten einer Tabelle als Pfade: einfache Werte, Unterobjekte eine Ebene tief aufgefaltet (koenigin.jahrgang).
 *  Alle Zeilen zählen, nicht nur die erste; Reihenfolge des ersten Auftretens. Fremdschlüssel (…_id) und Adressen
 *  rücken nach hinten – sie sind selten das, was man sucht, und stehen vollständig in „Roh“. */
export function columns(rows: any[], max = MAX_COLS): string[][] {
  const out: string[][] = [];
  const seen = new Set<string>();
  const add = (p: string[]) => { const k = p.join("."); if (!seen.has(k)) { seen.add(k); out.push(p); } };
  for (const r of rows.slice(0, 50)) {
    for (const [k, v] of Object.entries(r)) {
      if (isObj(v)) {
        const inner = Object.entries(v as object).filter(([, x]) => isScalar(x));
        if (inner.length && inner.length <= 6) inner.forEach(([k2]) => add([k, k2]));
        else add([k]);
      } else add([k]);
    }
  }
  const rank = (p: string[]) => {
    const vals = rows.map(r => getPath(r, p));
    if (vals.some(v => typeof v === "string" && /^https?:\/\//i.test(v))) return 2;
    return p.length === 1 && /.+_id$/i.test(p[0]) ? 1 : 0;
  };
  return out.map((p, i) => ({ p, i, r: rank(p) })).sort((a, b) => a.r - b.r || a.i - b.i).map(x => x.p).slice(0, max);
}

export const getPath = (o: any, p: string[]) => p.reduce((a, k) => (a == null ? a : a[k]), o);

const ISO = /^\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?)?$/;
const HEX = /^[0-9a-f]{20,}$/i;
const STATUS_TONE: Record<string, "ok" | "err" | "warn" | ""> = {
  success: "ok", ok: "ok", passed: "ok", done: "ok", on: "ok", erledigt: "ok",
  failed: "err", error: "err", fehler: "err", unavailable: "err",
  canceled: "warn", cancelled: "warn", running: "warn", pending: "", skipped: "", off: "",
};

export interface Shown {
  text: string;
  title?: string;                       // voller Wert als Tooltip, wenn gekürzt
  kind?: "faint" | "badge" | "link";
  tone?: "ok" | "err" | "warn" | "";
}

/** Datum in der Sprache der Oberfläche; Zeitzone Europe/Berlin wie überall. */
function fmtIso(s: string, locale: string): string {
  if (s.length === 10) {
    const d = new Date(s + "T00:00:00Z");
    return isNaN(d.getTime()) ? s : d.toLocaleDateString(locale, { day: "2-digit", month: "2-digit", year: "numeric", timeZone: "UTC" });
  }
  const d = new Date(s.replace(" ", "T"));
  if (isNaN(d.getTime())) return s;
  return d.toLocaleString(locale, { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit", timeZone: "Europe/Berlin" });
}

/** Einfacher Wert für die Anzeige: ja/nein, Zahlen mit Komma, Datum, gekürzte Hashes und Adressen. */
export function shown(v: any, key = "", locale = "de-DE"): Shown {
  if (v === null || v === undefined || v === "") return { text: "–", kind: "faint" };
  if (typeof v === "boolean") return { text: v ? t("ja") : t("nein") };
  if (typeof v === "number") return { text: locale.startsWith("de") ? String(v).replace(".", ",") : String(v) };
  const s = String(v);
  if (/^(status|state|zustand|ergebnis)$/i.test(key) && s.toLowerCase() in STATUS_TONE) return { text: s, kind: "badge", tone: STATUS_TONE[s.toLowerCase()] };
  if (ISO.test(s)) return { text: fmtIso(s, locale), title: s };
  if (HEX.test(s)) return { text: s.slice(0, 8), title: s };
  if (/^https?:\/\/\S+$/i.test(s)) {
    try { const u = new URL(s); return { text: u.host + (u.pathname === "/" ? "" : u.pathname) + u.search, title: s, kind: "link" }; } catch { /* wie er ist */ }
  }
  return { text: s };
}

/** Einzeilige Vorschau eines zugeklappten Objekts oder einer Liste. */
export function preview(v: any, max = 120): string {
  if (Array.isArray(v)) return v.length === 1 ? t("1 Eintrag") : t("{n} Einträge", { n: v.length });
  const s = "{ " + Object.entries(v || {}).map(([k, x]) => `${k} ${isScalar(x) ? shown(x).text : Array.isArray(x) ? `[${x.length}]` : "…"}`).join(", ") + " }";
  return s.length > max ? s.slice(0, max - 2) + "… }" : s;
}

/** Text in Zeilen, gekürzt auf max Zeilen. */
export function clipLines(s: string, all: boolean, max = MAX_LINES): { text: string; hidden: number } {
  const lines = s.replace(/\n$/, "").split("\n");
  return all || lines.length <= max ? { text: lines.join("\n"), hidden: 0 } : { text: lines.slice(0, max).join("\n"), hidden: lines.length - max };
}

/** Langer Wert in der Eingabe, den der Diff schon zeigt (file_write, code_write …): nur „10 Zeilen, 245 B“. */
export const foldedText = (s: string) => t("{n} Zeilen, {b}", { n: lineCount(s), b: fmtBytes(byteLen(s)) });

/** Was „Kopieren“ und „Roh“ zeigen: die Eingabe als JSON, das Ergebnis unverändert (JSON eingerückt, Text wie er ist). */
export function rawText(m: any): string {
  const r = parseResult(m?.content);
  return `${t("Eingabe")}\n${JSON.stringify(m?.args || {}, null, 2)}\n\n${t("Ergebnis")}\n${typeof r === "string" ? r : JSON.stringify(r, null, 2)}`;
}

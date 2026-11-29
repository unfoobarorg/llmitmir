// Websuche mit Recherchestufen (ADR-0009): Logik ohne DOM, damit sie ohne Browser getestet werden kann.
// Die Oberfläche steht in websearchui.ts, die Rechenregeln des Servers in websearch.py (clean, view, widened).
import { t } from "./i18n";

export const STAGES = ["schnell", "normal", "gruendlich"] as const;
export type Stage = typeof STAGES[number];

export const stageName = (s: string): string =>
  s === "schnell" ? t("Schnell") : s === "normal" ? t("Normal") : s === "gruendlich" ? t("Gründlich") : s;

export const stageHint = (s: string): string =>
  s === "schnell" ? t("1–2 Suchmaschinen, am schnellsten")
    : s === "normal" ? t("2–3 Suchmaschinen, der Standard")
    : s === "gruendlich" ? t("4 und mehr Suchmaschinen, langsamer, sperrt eher") : "";

/** Engine-Namen aus einem Textfeld (Komma, Semikolon oder Zeilenumbruch): klein, ohne Doppelte und ungültige. */
export function parseEngines(text: string): string[] {
  const out: string[] = [];
  for (const raw of String(text || "").split(/[,;\n]/)) {
    const n = raw.trim().toLowerCase();
    if (n && /^[\w .+-]{1,40}$/.test(n) && !out.includes(n)) out.push(n);
  }
  return out.slice(0, 12);
}

export const enginesText = (list: string[] | undefined): string => (list || []).join(", ");
export const sameEngines = (a: string[] | undefined, b: string[] | undefined): boolean => enginesText(a) === enginesText(b);

/** Was admin/save für den Bereich „search“ bekommt: nur die speicherbaren Felder, nicht die Anzeige (Vorgaben, Stufenliste). */
export function searchSection(v: any) {
  return { provider: v?.provider, searxng_url: v?.searxng_url, depth_default: v?.depth_default, depth_max: v?.depth_max,
    ddg_fallback: v?.ddg_fallback !== false, engines: v?.engines || {} };
}

/** Neue Höchststufe setzen; der Standard darf sie nicht übersteigen (der Server kappt ebenso). */
export function withMax(s: any, max: string) {
  const rank = (x: string) => STAGES.indexOf(x as Stage);
  return { ...s, depth_max: max, depth_default: rank(s.depth_default) > rank(max) ? max : s.depth_default };
}

/** Neuer Standard; er darf die Höchststufe nicht übersteigen. */
export function withDefault(s: any, stage: string) {
  const rank = (x: string) => STAGES.indexOf(x as Stage);
  return { ...s, depth_default: rank(stage) > rank(s.depth_max) ? s.depth_max : stage };
}

/** Eine Liste ändern; leer heißt „Vorgabe“. */
export function withEngines(s: any, stage: string, text: string) {
  const list = parseEngines(text);
  return { ...s, engines: { ...(s.engines || {}), [stage]: list.length ? list : [...(s.engine_defaults?.[stage] || [])] } };
}

const enginesN = (n: number) => (n === 1 ? t("1 Engine") : t("{n} Engines", { n }));

/** Zeile an der Werkzeugkarte der Websuche (Expertenansicht): „Gründlich · 4 Engines, 1 ausgefallen“. Leer, wenn das
 *  Ergebnis keine Stufe nennt (Fehler, „Keine Ergebnisse“, DuckDuckGo ohne Rückfall). */
export function stepSummary(name: string, content: string | undefined): string {
  if (name !== "web_search" || !content || content[0] !== "{") return "";
  let r: any;
  try { r = JSON.parse(content); } catch { return ""; }
  if (!r || typeof r !== "object") return "";
  if (!r.tiefe) return r.rueckfall ? t("Rückfall DuckDuckGo") : "";
  const bad = Object.keys(r.engines_ausgefallen || {}).length;
  const ok = (r.engines_ok || []).length;
  let s = `${stageName(r.tiefe)} · ${enginesN(ok)}`;
  if (bad) s += `, ${t("{n} ausgefallen", { n: bad })}`;
  return s;
}

/** Tooltip: welche Engines geantwortet haben und welche ausfielen (mit Grund). */
export function stepTitle(content: string | undefined): string {
  try {
    const r = JSON.parse(content || "");
    const ok = (r.engines_ok || []).join(", ");
    const bad = Object.entries(r.engines_ausgefallen || {}).map(([e, why]) => `${e} (${why})`).join(", ");
    return [ok && `${t("Geantwortet")}: ${ok}`, bad && `${t("Ausgefallen")}: ${bad}`].filter(Boolean).join("\n");
  } catch { return ""; }
}

export type Kind = "ok" | "warn" | "err";
/** Ergebnis einer Engine im Test: Text und Farbe. */
export function probeStatus(status: string): { text: string; kind: Kind } {
  const s = String(status || "").toLowerCase();
  if (s === "ok") return { text: t("läuft"), kind: "ok" };
  if (s === "keine treffer") /* i18n-ok: Kennung des Servers */ return { text: t("keine Treffer"), kind: "warn" };
  if (s.includes("captcha")) return { text: t("CAPTCHA – gesperrt"), kind: "err" };
  if (s.includes("too many") || s.includes("429")) return { text: t("zu viele Anfragen – kurz gesperrt"), kind: "err" };
  if (s.includes("denied")) return { text: t("Zugriff verweigert"), kind: "err" };
  return { text: status, kind: "err" };
}

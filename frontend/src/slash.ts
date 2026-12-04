// Slash-Befehle im Eingabefeld (ADR-0022): erkennen, Vorschläge beim Tippen von „/“, Ausführen entscheidet composer.ts.
// Ohne Browser getestet (frontend/test/slash.test.ts). Befehle führt nur die Oberfläche aus – nichts geht ans Modell. Text,
// der zu keinem Befehl passt (etwa ein Pfad wie „/etc/hosts“), bleibt eine normale Nachricht.

export type SlashId = "skill" | "compact" | "folder" | "model" | "new" | "usage" | "help";

export interface SlashCmd {
  id: SlashId;
  /** Namen nach dem „/“: der erste ist der deutsche, `en` der englische Anzeigename; alle gelten in jeder Sprache. */
  names: string[];
  en: string;
  /** Braucht einen Wert (Skill, Modell). */
  arg?: "skill" | "model";
  /** Nur in einem bestehenden Chat (nicht auf der Startseite). */
  needsChat?: boolean;
  /** Nur in Code-Sessions (mit Ordnerwahl). */
  codeOnly?: boolean;
}

export const COMMANDS: SlashCmd[] = [
  { id: "skill", names: ["skill"], en: "skill", arg: "skill" },
  { id: "compact", names: ["compact", "verdichten", "zusammenfassen", "kuerzen"], en: "compact", needsChat: true },
  { id: "folder", names: ["ordner", "folder", "add-dir"], en: "folder", codeOnly: true },
  { id: "model", names: ["modell", "model"], en: "model", arg: "model" },
  { id: "new", names: ["neu", "new", "clear"], en: "new" },
  { id: "usage", names: ["usage", "nutzung"], en: "usage" },
  { id: "help", names: ["hilfe", "help"], en: "help" },
];

export interface SlashCtx {
  mode: "chat" | "code";
  hasChat: boolean;
  /** Ordner wählbar (Code, nicht festgelegt, nicht einfache Ansicht). */
  canFolder: boolean;
  skills: { id: string; name: string }[];
  models: { id: string; name: string }[];
  /** Ids der Skills, die schon geladen sind (Chat oder Vormerkung für den neuen Chat). */
  loaded: string[];
  /** Sprache der Oberfläche: bestimmt den angezeigten Befehlsnamen (Standard deutsch). */
  lang?: string;
}

/** Angezeigter Name eines Befehls in der Sprache der Oberfläche. */
export const shown = (c: SlashCmd, lang?: string): string => (String(lang || "").startsWith("en") ? c.en : c.names[0]);

export interface Suggestion {
  cmd: SlashCmd;
  /** Gewählter Wert (Skill- oder Modell-Id), leer bei Befehlen ohne Wert. */
  value: string;
  /** Anzeige: Befehl oder Name des Werts. */
  label: string;
  /** Text, den Tab ins Feld schreibt. */
  insert: string;
  /** Enter führt aus (sonst nur ergänzen). */
  ready: boolean;
  /** Skill schon geladen: ausführen nimmt ihn heraus. */
  remove?: boolean;
}

/** Wie in der Suche: Groß/Klein, Umlaute und Akzente egal. */
export const fold = (s: string): string => String(s || "").toLocaleLowerCase("de").replace(/ä/g, "ae").replace(/ö/g, "oe")
  .replace(/ü/g, "ue").replace(/ß/g, "ss").normalize("NFD").replace(/[̀-ͯ]/g, "").trim();

/** Befehlsname und Rest, wenn der Text mit „/“ beginnt und einzeilig ist; sonst null. */
export function split(text: string): { name: string; arg: string; space: boolean } | null {
  const s = String(text || "");
  if (!s.startsWith("/") || s.includes("\n")) return null;
  const m = /^\/(\S*)(\s+)?([\s\S]*)$/.exec(s);
  if (!m || m[1].includes("/")) return null;  // „/etc/hosts“ ist kein Befehl
  return { name: m[1], arg: m[3] || "", space: !!m[2] };
}

/** Steht der Befehl hier zur Verfügung? */
export const available = (c: SlashCmd, ctx: SlashCtx): boolean =>
  (!c.needsChat || ctx.hasChat) && (!c.codeOnly || (ctx.mode === "code" && ctx.canFolder)) && (!c.arg || values(c, ctx).length > 0);

/** Befehl zu einem getippten Namen (genau, auch Alias). */
export function command(name: string, ctx: SlashCtx): SlashCmd | undefined {
  const n = fold(name);
  return COMMANDS.find(c => available(c, ctx) && c.names.some(x => x === n));
}

function values(c: SlashCmd, ctx: SlashCtx): { id: string; name: string }[] {
  return c.arg === "skill" ? ctx.skills : c.arg === "model" ? ctx.models : [];
}

/** Werte, die zum getippten Rest passen: erst Anfang, dann irgendwo im Namen. */
function matchValues(list: { id: string; name: string }[], q: string) {
  const f = fold(q);
  if (!f) return list;
  const starts = list.filter(v => fold(v.name).startsWith(f));
  return [...starts, ...list.filter(v => !starts.includes(v) && fold(v.name).includes(f))];
}

/** Vorschlagsliste für den aktuellen Text (leer = keine Liste zeigen). */
export function suggest(text: string, ctx: SlashCtx, max = 8): Suggestion[] {
  const sp = split(text);
  if (!sp) return [];
  const cmd = sp.space ? command(sp.name, ctx) : undefined;
  if (!cmd) {
    if (sp.space) return [];  // „/xyz etwas“ ohne Befehl: normale Nachricht
    const f = fold(sp.name);
    return COMMANDS.filter(c => available(c, ctx) && c.names.some(n => n.startsWith(f))).slice(0, max)
      .map(c => ({ cmd: c, value: "", label: "/" + shown(c, ctx.lang), insert: "/" + shown(c, ctx.lang) + (c.arg ? " " : ""), ready: !c.arg }));
  }
  const nm = shown(cmd, ctx.lang);
  if (!cmd.arg) return [{ cmd, value: "", label: "/" + nm, insert: "/" + nm, ready: true }];
  return matchValues(values(cmd, ctx), sp.arg).slice(0, max).map(v => ({
    cmd, value: v.id, label: v.name, insert: `/${nm} ${v.name}`, ready: true,
    ...(cmd.arg === "skill" && ctx.loaded.includes(v.id) ? { remove: true } : {}),
  }));
}

/** Enter ohne Liste: Text, der genau einen Befehl (und ggf. genau einen Wert) trifft, wird ausgeführt; sonst null. */
export function parse(text: string, ctx: SlashCtx): Suggestion | null {
  const sp = split(String(text || "").trim());
  if (!sp) return null;
  const cmd = command(sp.name, ctx);
  if (!cmd) return null;
  const nm = shown(cmd, ctx.lang);
  if (!cmd.arg) return sp.arg.trim() ? null : { cmd, value: "", label: "/" + nm, insert: "/" + nm, ready: true };
  const list = values(cmd, ctx);
  const exact = list.find(v => fold(v.name) === fold(sp.arg));
  const hits = exact ? [exact] : matchValues(list, sp.arg);
  if (!sp.arg.trim() || hits.length !== 1) return null;
  const v = hits[0];
  return { cmd, value: v.id, label: v.name, insert: `/${nm} ${v.name}`, ready: true,
    ...(cmd.arg === "skill" && ctx.loaded.includes(v.id) ? { remove: true } : {}) };
}

/** Ein getippter Befehl, der unvollständig ist (z. B. „/skill“ ohne passenden Skill): nicht als Nachricht senden. */
export function isIncomplete(text: string, ctx: SlashCtx): boolean {
  const sp = split(String(text || "").trim());
  return !!sp && !!command(sp.name, ctx) && !parse(text, ctx);
}

export type SkillSource = "project" | "settings" | "slash";

/** Skills eines neuen Chats, wie das Backend sie anlegt (skillsauto.initial): erst Projekt, dann Einstellungen, dann
 *  mit „/skill“ vorgemerkte – ohne die im Eingabefeld abgewählten und ohne unbekannte. */
export function newChatSkills(projectAuto: string[] | undefined, settingsAuto: string[] | undefined, extra: string[], off: string[],
  skills: { id: string; name: string }[]): { id: string; name: string; source: SkillSource }[] {
  const by = new Map(skills.map(s => [s.id, s]));
  const out: { id: string; name: string; source: SkillSource }[] = [];
  const add = (ids: string[] | undefined, source: SkillSource) => {
    for (const id of ids || []) {
      const s = by.get(id);
      if (s && !off.includes(id) && !out.some(x => x.id === id)) out.push({ id, name: s.name, source });
    }
  };
  add(projectAuto, "project"); add(settingsAuto, "settings"); add(extra, "slash");
  return out;
}

// Projektansicht (pages.ts, lm-project): was links und rechts erscheint, ohne Lit und ohne Browser testbar
// (frontend/test/projectview.test.ts). Texte formatiert der Aufrufer über die mitgegebenen Funktionen.

/** Bereiche des Dialogs „Projekt-Einstellungen“ (projectsettings.ts). */
export type ProjectTab = "allgemein" | "zugriff" | "werkzeuge" | "schutz";
export const PROJECT_TABS: ProjectTab[] = ["allgemein", "zugriff", "werkzeuge", "schutz"];

/** Zeitpunkt als Millisekunden: Zahlen sind Sekunden (wie im Store), Texte ISO-Zeiten. */
export function toMs(ts: unknown): number {
  if (typeof ts === "number") return ts * 1000;
  if (typeof ts === "string" && ts) { const n = Date.parse(ts); return Number.isNaN(n) ? 0 : n; }
  return 0;
}

/** Chats und Code-Sessions des Projekts (ohne Teilaufgaben): angeheftete zuerst, sonst die zuletzt benutzten oben. */
export function projectChats<T extends { project_id?: string | null; parent_id?: string | null; pinned?: boolean; updated?: unknown }>(
  chats: T[] | null | undefined, projectId: string): T[] {
  return (chats || []).filter(c => c.project_id === projectId && !c.parent_id)
    .sort((a, b) => Number(!!b.pinned) - Number(!!a.pinned) || toMs(b.updated) - toMs(a.updated));
}

/** Lange Listen gekürzt: die ersten `limit` Einträge, der Rest auf Klick. Ein einzelner Rest lohnt keinen Knopf. */
export function cut<T>(list: T[], limit: number, all: boolean): { shown: T[]; hidden: number } {
  if (all || list.length <= limit + 1) return { shown: list, hidden: 0 };
  return { shown: list.slice(0, limit), hidden: list.length - limit };
}

/** Vorschau der Anweisungen für die Karte: Leerzeilen zusammengezogen, am Wortende gekürzt. */
export function instructionsPreview(text: string | null | undefined, max = 240): string {
  const s = String(text || "").replace(/\r\n?/g, "\n").replace(/[ \t]+\n/g, "\n").replace(/\n{3,}/g, "\n\n").trim();
  if (s.length <= max) return s;
  const head = s.slice(0, max);
  const sp = Math.max(head.lastIndexOf(" "), head.lastIndexOf("\n"));
  return `${(sp > max * 0.6 ? head.slice(0, sp) : head).trimEnd()} …`;
}

/** Projektdateien für die Karte: die zuletzt geänderten zuerst, bei gleicher Zeit nach Name. */
export function recentFiles<T extends { name: string; modified?: number }>(files: T[] | null | undefined): T[] {
  return [...(files || [])].sort((a, b) => (b.modified || 0) - (a.modified || 0) || a.name.localeCompare(b.name));
}

export interface SummaryItem { tab: ProjectTab; icon: string; text: string; warn?: boolean }

/** Was an diesem Projekt vom Standard abweicht – eine Zeile je Punkt, für die Karte „Einstellungen“. Was dem Standard
 *  entspricht, fehlt: Die Karte bleibt kurz und zeigt nur, was man beim Blick auf das Projekt wissen sollte. */
export function settingsSummary(p: any, o: {
  simple: boolean; code: boolean;
  t: (s: string, v?: Record<string, any>) => string;
  model: (id: string) => string; days: (n: number) => string; klasse: (v: unknown) => string; env: (e: any) => string;
  groups: string[];   // wählbare Werkzeuggruppen
}): SummaryItem[] {
  const { t } = o;
  const out: SummaryItem[] = [];
  const n = (k: string) => (Array.isArray(p?.[k]) ? p[k].length : 0);
  if (!o.simple && p?.model_chat) out.push({ tab: "allgemein", icon: "sparkle", text: t("Chat: {m}", { m: o.model(p.model_chat) }) });
  if (!o.simple && p?.model_agent) out.push({ tab: "allgemein", icon: "sparkle", text: t("Code: {m}", { m: o.model(p.model_agent) }) });
  if (!o.simple && o.code && p?.code_env) out.push({ tab: "allgemein", icon: "folder", text: o.env(p.code_env) });
  if (Number(p?.retention_days) > 0) out.push({ tab: "allgemein", icon: "hourglass", text: t("Löscht nach {d}", { d: o.days(Number(p.retention_days)) }) });
  const nc = n("credentials"), ns = n("skills"), na = n("skills_auto");
  if (p?.credentials_only) out.push(nc ? { tab: "zugriff", icon: "key", text: nc === 1 ? t("1 Zugang, nur dieser") : t("{n} Zugänge, nur diese", { n: nc }) }
    : { tab: "zugriff", icon: "key", text: t("Keine Zugänge erlaubt"), warn: true });
  else if (nc) out.push({ tab: "zugriff", icon: "key", text: nc === 1 ? t("1 Zugang vorab erlaubt") : t("{n} Zugänge vorab erlaubt", { n: nc }) });
  if (p?.skills_only) out.push(ns ? { tab: "zugriff", icon: "skill", text: ns === 1 ? t("1 Skill, nur dieser") : t("{n} Skills, nur diese", { n: ns }) }
    : { tab: "zugriff", icon: "skill", text: t("Keine Skills angeboten"), warn: true });
  else if (ns) out.push({ tab: "zugriff", icon: "skill", text: ns === 1 ? t("1 Skill ausgewählt") : t("{n} Skills ausgewählt", { n: ns }) });
  if (na) out.push({ tab: "zugriff", icon: "skill", text: na === 1 ? t("1 Skill immer geladen") : t("{n} Skills immer geladen", { n: na }) });
  if (Array.isArray(p?.tool_groups)) {
    const on = o.groups.filter(g => p.tool_groups.includes(g)).length;
    if (on < o.groups.length) out.push({ tab: "werkzeuge", icon: "tools", text: t("{n} von {m} Werkzeuggruppen", { n: on, m: o.groups.length }) });
  }
  const ng = n("grant_groups");
  if (ng) out.push({ tab: "werkzeuge", icon: "tools", text: ng === 1 ? t("1 Werkzeuggruppe ohne Rückfrage") : t("{n} Werkzeuggruppen ohne Rückfrage", { n: ng }) });
  const perms = Object.values(p?.permissions || {}).filter(v => v && v !== "ask").length;
  if (perms) out.push({ tab: "werkzeuge", icon: "tools", text: perms === 1 ? t("1 Aktion eigens geregelt") : t("{n} Aktionen eigens geregelt", { n: perms }) });
  if (p?.datenklasse) out.push({ tab: "schutz", icon: "shield", text: t("Datenklasse {k}", { k: o.klasse(p.datenklasse) }) });
  if (p?.no_external) out.push({ tab: "schutz", icon: "lock", text: t("Nie an externe Modelle") });
  return out;
}

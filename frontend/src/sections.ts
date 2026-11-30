// Sektionen in der Seitenleiste: reine Logik (ohne Browser testbar) und Stile.
// Eine Sektion gruppiert Projekte und Chats ohne Projekt – sonst nichts (siehe custom_components/llmitmir/sections.py).
import { css } from "lit";

export interface Section { id: string; name: string; color?: string; open?: boolean; order?: number }

/** Ein Hauptchat, der in der Seitenleiste in der Liste steht (keine Teilaufgabe, kein Lauf einer Aufgabe). */
const listed = (c: any) => c.kind !== "task_run" && !c.parent_id;

export interface Grouping {
  /** Angeheftete Hauptchats (immer oben, auch wenn sie in einer Sektion liegen). */
  pinned: any[];
  /** Je Sektion: ihre Projekte und ihre Chats ohne Projekt (nicht angeheftet). */
  sections: { section: Section; projects: any[]; chats: any[] }[];
  /** Projekte ohne Sektion. */
  projects: any[];
  /** Chats ohne Projekt und ohne Sektion, nicht angeheftet (Liste „Zuletzt“). */
  recent: any[];
}

/**
 * Reihenfolge der Projekte: erst die von Hand geordneten (Feld `order`, per Ziehen gesetzt), dahinter alle ohne `order`
 * nach Aktivität (neuester Chat darin, sonst Änderung des Projekts).
 */
export function byActivity(projects: any[], chats: any[]): any[] {
  const last = (p: any) => chats.find(c => c.project_id === p.id && listed(c))?.updated || p.updated || 0;
  const ord = (p: any) => (Number.isFinite(p.order) && p.order > 0 ? p.order : Infinity);
  return [...projects].sort((a, b) => (ord(a) === ord(b) ? last(b) - last(a) : ord(a) < ord(b) ? -1 : 1));
}

/** Neue Reihenfolge einer Liste (IDs), wenn `id` auf den Platz von `target` gezogen wird (wie „verschieben“: der Platz zählt). */
export function moveTo(ids: string[], id: string, target: string): string[] {
  const from = ids.indexOf(id), to = ids.indexOf(target);
  if (from < 0 || to < 0 || from === to) return ids;
  const out = ids.filter(x => x !== id);
  out.splice(to, 0, id);
  return out;
}

/**
 * Sortiert Chats und Projekte in Angeheftet / Sektionen / lose Projekte / Zuletzt.
 * `chats` kommen wie vom Server: neueste zuerst. `enabled = false` (einfache Ansicht) ignoriert alle Sektionen:
 * Dann steht alles lose da wie vorher, ohne dass etwas verloren geht.
 */
export function group(chats: any[], projects: any[], sections: Section[], enabled: boolean, recentMax = 40): Grouping {
  const main = chats.filter(listed);
  const known = new Set(enabled ? sections.map(s => s.id) : []);
  const sec = (x: any): string => (known.has(x?.section_id) ? x.section_id : "");
  const ps = byActivity(projects, chats);
  const pinned = main.filter(c => c.pinned);
  // Ein Chat, dessen Projekt hier fehlt (anderer Modus oder gelöscht), steht lose da: Nichts geht verloren
  const projectIds = new Set(projects.map(p => p.id));
  const loose = main.filter(c => !c.pinned && (!c.project_id || !projectIds.has(c.project_id)));
  return {
    pinned,
    sections: enabled ? [...sections].sort((a, b) => (a.order || 0) - (b.order || 0)).map(s => ({
      section: s, projects: ps.filter(p => sec(p) === s.id), chats: loose.filter(c => sec(c) === s.id) })) : [],
    projects: ps.filter(p => !sec(p)),
    recent: loose.filter(c => !sec(c)).slice(0, recentMax),
  };
}

/** Ziehen: Was darf auf welches Ziel? Ziele sind `"none"` (ohne Projekt), eine Projekt-ID, `"sec:<id>"` oder `"sec:none"`. */
export type DragKind = "chat" | "project" | "section";

export const secTarget = (id: string) => `sec:${id}`;
export const isSecTarget = (t: string | null | undefined): t is string => !!t && t.startsWith("sec:");
export const secOf = (t: string) => (t === "sec:none" ? "" : t.slice(4));

/**
 * Gilt dieses Ziel für das gezogene Ding? `chat` ist der gezogene Chat (nur bei `kind = "chat"`).
 * - Projekte lassen sich nur in Sektionen legen.
 * - Chats ohne Projekt gehen in Projekte und Sektionen.
 * - Chats in einem Projekt gehen in andere Projekte oder „ohne Projekt“, **nicht** in eine Sektion: Sie stehen
 *   mit ihrem Projekt in dessen Sektion. Das Ziel bleibt dafür trotzdem erkennbar (`"blocked"`), damit ein Hinweis kommt.
 */
export function dropRule(kind: DragKind, chat: any, target: string | null): "ok" | "blocked" | "no" {
  if (!target) return "no";
  // Sektionen tauschen nur den Platz mit einer anderen Sektion
  if (kind === "section") return isSecTarget(target) && target !== "sec:none" ? "ok" : "no";
  // Projekte gehen in eine Sektion oder auf ein anderes Projekt (dessen Platz einnehmen)
  if (kind === "project") return isSecTarget(target) || target !== "none" ? "ok" : "no";
  if (isSecTarget(target)) return chat?.project_id ? "blocked" : "ok";
  return "ok";
}

export const sectionCss = css`
  /* Eine Sektion ist eine Gruppe: leicht hinterlegt, 16 px Abstand zur nächsten (auf- und zugeklappt) */
  .sg { background: color-mix(in srgb, var(--lm-text) 4%, transparent); border-radius: 12px; padding: 4px 0; margin: 4px 0 16px; }
  .sec { display: flex; align-items: center; gap: 2px; height: 40px; padding: 0 0 0 4px; border-radius: 9px; font-size: 14px; cursor: pointer; }
  .sec:hover { background: var(--lm-hover); }
  .sec { touch-action: pan-y; }
  .sec.drag { opacity: .45; }
  .sec .chev { width: 26px; height: 26px; flex: none; }
  .sec .nm { display: flex; align-items: center; gap: 6px; padding: 5px 0; font-weight: 550; min-width: 0; flex: 1; }
  .sec .cnt { font-size: 11px; color: var(--lm-faint); padding: 0 4px; flex: none; }
  .secc { padding-left: 12px; }
  .rh.sech { display: flex; align-items: center; gap: 4px; }
  .rh.sech .iconbtn { width: 24px; height: 24px; margin-left: auto; }
  .sec.drop, .secc.drop { background: var(--lm-accent-soft); outline: 1.5px dashed var(--lm-accent); outline-offset: -1.5px; border-radius: 9px; }
  nav.dragging .sec { outline: 1px dashed var(--lm-line); outline-offset: -1px; }
  .pj { touch-action: pan-y; -webkit-touch-callout: none; }
  .pj.drag { opacity: .45; }
@@@END

`;

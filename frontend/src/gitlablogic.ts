// GitLab-Projektauswahl: Umwandlung zwischen den Projekten des Servers und den Elementen des Auswahl-Dialogs, plus der
// Satz auf der Karte. Reine Logik, getestet in test/gitlablogic.test.ts. Backend: gitlabprojects.py (ws gitlab/projects*).
import { t } from "./i18n";
import type { PickItem } from "./picklogic";

/** Projekt aus dem Backend (`{id, path, name}`) als Listenelement; Schlüssel ist der Pfad. */
export const projectToItem = (p: any): PickItem => ({ key: String(p.path), name: String(p.name || p.path), sub: String(p.path), data: { id: p.id } });

/** Listenelement zurück ins Format, das `gitlab/projects_save` erwartet. */
export const itemToProject = (i: PickItem) => ({ id: i.data?.id, path: i.key, name: i.name });

/** Ist der Zugang ein GitLab-Zugang, für den es eine Projektauswahl gibt? (Typ „GitLab“ oder markierter Bearer-Token) */
export const hasProjectPick = (c: any) => !!c && c.type !== "matrix" && (c.type === "gitlab" || (c.type === "bearer" && !!c.gitlab));

/** Worte für die Karte: leer = alle Projekte des Tokens, sonst die Zahl. */
export function projectsSummary(c: any): string {
  const n = (c?.projects || []).length;
  return n ? t("{n} Projekte freigegeben", { n }) : t("Alle Projekte des Tokens");
}

/** Namen der gewählten Projekte (für die Chips auf der Karte), höchstens `max`, dazu die Zahl der übrigen. */
export function projectNames(c: any, max = 4): { shown: string[]; more: number } {
  const all: string[] = (c?.projects || []).map((p: any) => String(p.path || p.name));
  return { shown: all.slice(0, max), more: Math.max(0, all.length - max) };
}

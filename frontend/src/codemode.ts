// Schalter „Chat | Code“ oben in der Seitenleiste (LLMitMir Code, ADR-0016).
// Der Modus entscheidet, welche Chats und Bereiche die Seitenleiste zeigt: unter „Chat“ normale Chats, unter „Code“
// die Code-Sessions (früher Coworks). Er gilt je Person und Gerät (Browser-Speicher, Schlüssel mit der Person).

export type SideMode = "chat" | "code";

const KEY = "lm.seitenleiste.modus";
const EVENT = "lm-side-mode";

/** Code-Session (auch ein früheres Cowork, solange der Server es noch nicht umgeschrieben hat). */
export const isCodeKind = (kind: any) => kind === "code" || kind === "cowork";

/** Gehört ein Chat in den Modus? Läufe geplanter Aufgaben stehen in keinem (sie haben ihre eigene Seite). */
export function inMode(chat: any, mode: SideMode): boolean {
  if (!chat || chat.kind === "task_run") return false;
  return mode === "code" ? isCodeKind(chat.kind) : !isCodeKind(chat.kind);
}

function key(user: string) { return `${KEY}:${user || "-"}`; }

export function sideMode(user = ""): SideMode {
  try { return localStorage.getItem(key(user)) === "code" ? "code" : "chat"; } catch { return "chat"; }
}

export function setSideMode(mode: SideMode, user = ""): void {
  try { localStorage.setItem(key(user), mode); } catch { /* privates Fenster: gilt nur bis zum Neuladen */ }
  window.dispatchEvent(new CustomEvent(EVENT, { detail: mode }));
}

export function onSideMode(cb: (m: SideMode) => void): () => void {
  const h = (e: Event) => cb((e as CustomEvent).detail);
  window.addEventListener(EVENT, h);
  return () => window.removeEventListener(EVENT, h);
}

/** Kurzer Text für den Chip unten im Eingabefeld. */
export function envLabel(env: any, credName = ""): string {
  if (!env || !env.art || env.art === "arbeitsbereich") return "";
  const folder = env.ordner ? `/${env.ordner}` : "/";
  if (env.art === "gitlab") return `${(env.projekt || "").split("/").pop() || credName}${folder === "/" ? "" : folder}`;
  return `${credName || "Nextcloud"} ${folder}`.trim();
}

// Admin → Code (admincode.ts): Code bzw. einzelne Arten je Person – reine Logik, ohne Browser getestet.
export type CodeConfig = { max_file_mb: number; users: Record<string, { off?: boolean; arts_off?: string[] }> };

/** Eine Person umschalten: `what` = "code" (ganz) oder eine Art ("gitlab", "nextcloud"). Nur Abweichungen bleiben. */
export function toggleCode(cfg: CodeConfig, userId: string, what: string, on: boolean): CodeConfig {
  const users = { ...(cfg.users || {}) };
  const u = { ...(users[userId] || {}) };
  if (what === "code") {
    if (on) delete u.off; else u.off = true;
  } else {
    const arts = new Set(u.arts_off || []);
    if (on) arts.delete(what); else arts.add(what);
    if (arts.size) u.arts_off = [...arts].sort(); else delete u.arts_off;
  }
  if (Object.keys(u).length) users[userId] = u; else delete users[userId];
  return { ...cfg, users };
}

/** Arbeitet die Umgebung in einem Ordner (GitLab, Nextcloud) – nicht im Arbeitsbereich? */
export const hasFolder = (env: any) => !!env && (env.art === "gitlab" || env.art === "nextcloud") && !!env.zugang;

/** Übergeordneter Ordner eines Pfads relativ zum Session-Ordner („a/b“ → „a“, „a“ → „“). */
export function parentPath(p: string): string {
  const parts = String(p || "").split("/").filter(Boolean);
  parts.pop();
  return parts.join("/");
}

/**
 * Wartet in einem der beiden Modi etwas auf eine Eingabe von dir (eine Freigabe)? Daran hängt der farbige Punkt am
 * Symbol des Schalters. Eine Freigabe gehört zu einem Chat oder zu einer seiner Teilaufgaben (`chain`): Maßgeblich ist
 * der erste dieser Chats, den es noch gibt.
 */
export function modeWaiting(chats: any[], permissions: any[]): Record<SideMode, boolean> {
  const out: Record<SideMode, boolean> = { chat: false, code: false };
  const byId = new Map((chats || []).map((c: any) => [c.id, c]));
  for (const p of permissions || []) {
    const c = [p.chat_id, ...(p.chain || []), p.root_chat_id].map((id: string) => byId.get(id)).find(Boolean);
    if (!c || c.kind === "task_run") continue;
    out[isCodeKind(c.kind) ? "code" : "chat"] = true;
  }
  return out;
}

/** Modus eines Projekts oder einer Sektion (Feld `mode`): ohne Angabe Chat. */
export const itemMode = (item: any): SideMode => (item?.mode === "code" ? "code" : "chat");

/** Gehört ein Projekt oder eine Sektion in den Modus? */
export const itemInMode = (item: any, mode: SideMode): boolean => itemMode(item) === mode;

/** Projekte und Sektionen eines Modus. */
export const inModeItems = (items: any[] | undefined, mode: SideMode): any[] => (items || []).filter(x => itemInMode(x, mode));

/** Ordner mit Branch wie im Backend (codeenv.label): „homeassistant@feature/searxng“. Ohne festen Branch (Standard-Branch)
 *  oder bei Nextcloud nur der Kurzname. */
export function folderLabel(x: any): string {
  const name = String(x?.name || "");
  return x?.art === "gitlab" && x?.branch ? `${name}@${x.branch}` : name;
}

/** Hat code_status festgestellt, dass es den Branch des Ordners nicht mehr gibt (z. B. nach dem Merge gelöscht)? */
export const branchGone = (x: any) => !!x && x.art === "gitlab" && !!x.branch_fehlt;

/** Angaben zu einem Ordner für Tooltip (Maus) und Hinweis beim Tippen (Touch): Kurzname@Branch, Projekt, Pfad, Branch,
 *  Recht, Zugang, ggf. „Branch gelöscht“. `tr` übersetzt (t aus i18n), damit die Funktion ohne Browser testbar bleibt. */
export function folderDetails(x: any, credName = "", tr: (s: string) => string = s => s): string {
  if (!x || !hasFolder(x)) return "";
  const git = x.art === "gitlab";
  const right = x.quelle === "freigabe" && x.recht === "lesen" ? tr("nur lesen") : tr("lesen und schreiben");
  const lines = [x.name ? folderLabel(x) : `${tr("Hauptordner")}${git && x.branch ? `@${x.branch}` : ""}`];
  if (git) lines.push(`${tr("Projekt")}: ${x.projekt || ""}`);
  lines.push(`${tr("Pfad")}: /${x.ordner || ""}`);
  if (git) lines.push(`${tr("Branch")}: ${x.branch || tr("Standard-Branch")}${branchGone(x) ? ` – ${tr("Branch gelöscht")}` : ""}`);
  lines.push(`${tr("Recht")}: ${right}`);
  if (credName) lines.push(`${tr("Zugang")}: ${credName}`);
  return lines.join("\n");
}

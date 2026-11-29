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

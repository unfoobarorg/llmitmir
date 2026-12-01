// Status-Punkt einer Zeile in der Seitenleiste (Chat, Projekt, Sektion): reine Logik, ohne Browser getestet.
// Grau blinkend = arbeitet, blau = Antwort noch ungelesen, gelb = braucht deine Eingabe (Freigabe), rot = Fehler.

export type Status = "" | "working" | "unread" | "action" | "error";

/** Status eines einzelnen Chats. Was dringender ist, gewinnt: Eingabe nötig, dann Fehler, dann arbeitet, dann ungelesen. */
export function chatStatus(f: { action?: boolean; error?: boolean; working?: boolean; unread?: boolean }): Status {
  if (f.action) return "action";
  if (f.error) return "error";
  if (f.working) return "working";
  if (f.unread) return "unread";
  return "";
}

/** Der Status einer Gruppe (Projekt, Sektion, Chat samt Teilaufgaben): Eingabe nötig, Fehler, ungelesen, dann arbeitet. */
const RANK: Record<Status, number> = { "": 0, working: 1, unread: 2, error: 3, action: 4 };
export function rollup(list: Status[]): Status {
  let best: Status = "";
  for (const s of list) if (RANK[s] > RANK[best]) best = s;
  return best;
}

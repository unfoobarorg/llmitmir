// Auf- und Zuklappen der Projekte in der Seitenleiste – reine Logik, ohne Browser testbar.
//
// Ein Projekt ist offen, wenn man es selbst aufgeklappt hat oder wenn der aktuelle Chat darin liegt. Bisher
// ließ sich das Projekt des aktuellen Chats deshalb nicht zuklappen (vor allem „Gespräche“, wo jedes
// Sprachgespräch landet). Wer es zuklappt, steht jetzt in `closed`; das gilt bis zum Neuladen der Seite.

export interface Fold { opened: Set<string>; closed: Set<string> }

/** Ist das Projekt `id` in der Seitenleiste offen? `current` ist das Projekt des aktuellen Chats oder der Projektseite. */
export function projectOpen(id: string, f: Fold, current: string): boolean {
  return f.opened.has(id) || (id === current && !f.closed.has(id));
}

/** Klick auf den Pfeil: Offenes wird zugeklappt (auch das aktuelle Projekt), Zugeklapptes aufgeklappt. */
export function toggleProject(id: string, f: Fold, current: string): Fold {
  const opened = new Set(f.opened), closed = new Set(f.closed);
  if (projectOpen(id, f, current)) { opened.delete(id); closed.add(id); } else { opened.add(id); closed.delete(id); }
  return { opened, closed };
}

// Allgemeiner Auswahl-Dialog (pickdialog.ts): reine Logik ohne Browser, getestet in test/picklogic.test.ts.
// Die Elemente der Liste kennen nur Schlüssel, Namen und eine Zeile Zusatz – ob Projekt, Raum oder anderes, weiß der
// Aufrufer (GitLab-Projekte: gitlabpick.ts).

export interface PickItem {
  /** Eindeutiger Schlüssel (GitLab: Pfad gruppe/repo). */
  key: string;
  name: string;
  /** Zweite, leise Zeile (z. B. der Pfad). */
  sub?: string;
  /** Alles, was der Aufrufer beim Speichern wieder braucht (z. B. die Nummer des Projekts). */
  data?: any;
}

export interface PickPage { items: PickItem[]; next: number | null }

/** Auswahl nach Schlüssel in Einfüge-Reihenfolge. */
export type Selection = Map<string, PickItem>;

export const toSelection = (items: PickItem[]): Selection => new Map(items.map(i => [i.key, i]));

/** Ein Element an- bzw. abwählen (gibt eine neue Auswahl zurück, die alte bleibt unverändert). */
export function toggled(sel: Selection, item: PickItem): Selection {
  const next = new Map(sel);
  if (next.has(item.key)) next.delete(item.key); else next.set(item.key, item);
  return next;
}

/** Seiten zusammenfügen, ohne Doppelte (die Liste kann sich zwischen zwei Seiten verschieben). */
export function appendUnique(list: PickItem[], more: PickItem[]): PickItem[] {
  const seen = new Set(list.map(i => i.key));
  return [...list, ...more.filter(i => !seen.has(i.key) && seen.add(i.key))];
}

/** Gewählte Elemente, die in der gerade geladenen Liste nicht vorkommen (Suche, nicht geladene Seiten): sie bleiben oben sichtbar. */
export const outsideList = (sel: Selection, list: PickItem[]): PickItem[] => {
  const shown = new Set(list.map(i => i.key));
  return [...sel.values()].filter(i => !shown.has(i.key));
};

/** Hat sich die Auswahl gegenüber dem Stand beim Öffnen geändert? (Reihenfolge egal) */
export function changed(before: Selection, now: Selection): boolean {
  if (before.size !== now.size) return true;
  for (const k of now.keys()) if (!before.has(k)) return true;
  return false;
}

/** Zähler für die Fußzeile: Anzahl in der Landessprache der Oberfläche übernimmt der Aufrufer; hier nur die Regel „nichts gewählt“. */
export const isEmptySelection = (sel: Selection) => sel.size === 0;

/** Suchtext für die Anfrage: getrimmt, gekürzt; gleiche Suche (nach dem Trimmen) lädt nicht neu. */
export const searchTerm = (q: string, max = 100) => (q || "").trim().slice(0, max);

/** Zustand des Ladens, aus dem die Oberfläche ihre Anzeige wählt. */
export type LoadView = "loading" | "error" | "empty" | "list";
export function loadView(o: { busy: boolean; error: string; count: number }): LoadView {
  if (o.error && !o.count) return "error";
  if (o.busy && !o.count) return "loading";
  return o.count ? "list" : "empty";
}

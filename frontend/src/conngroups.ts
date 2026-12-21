// Verbindungen eines Konnektors als Gruppe: Kopf mit Name und Anzahl, darunter die ersten paar Verbindungen und
// „Alle N anzeigen“. Reine Logik ohne Browser (frontend/test/conngroups.test.ts); die Darstellung steht in
// conngroupview.ts. Gebraucht auf Plugins → Konnektoren und Plugins → Zugänge („Zugänge von Konnektoren“) – und so
// gebaut, dass sie bleibt, wenn Konnektoren und Zugänge später zusammengelegt werden: Sie kennt nur Zugänge mit
// `connector_id` und die Konnektorliste.

/** So viele Verbindungen zeigt eine zugeklappte Gruppe. */
export const PREVIEW = 3;

export interface ConnGroup {
  /** Id des Konnektors (auch eines, den die Person nicht mehr sieht). */
  id: string;
  /** Der Konnektor, oder null, wenn er aus ist oder die Person ihn nicht mehr nutzen darf. */
  connector: any | null;
  /** Verbindungen, nach Name sortiert (Zahlen der Größe nach: „GitLab (2)“ vor „GitLab (10)“). */
  items: any[];
}

const collator = new Intl.Collator("de", { numeric: true, sensitivity: "base" });

/** Zugänge nach Konnektor gruppieren – in der Reihenfolge des Admins, Konnektoren ohne Verbindung fallen weg;
 *  Verbindungen zu Konnektoren, die die Person nicht (mehr) sieht, kommen ans Ende. Zugänge ohne Konnektor zählen nicht. */
export function groupConnections(creds: any[], connectors: any[]): ConnGroup[] {
  const by = new Map<string, any[]>();
  for (const c of creds || []) {
    if (!c?.connector_id) continue;
    (by.get(c.connector_id) || by.set(c.connector_id, []).get(c.connector_id)!).push(c);
  }
  const sort = (xs: any[]) => [...xs].sort((a, b) => collator.compare(String(a.name || ""), String(b.name || "")));
  const out: ConnGroup[] = [];
  for (const k of connectors || []) {
    const xs = by.get(k.id);
    if (xs) { out.push({ id: k.id, connector: k, items: sort(xs) }); by.delete(k.id); }
  }
  for (const [id, xs] of by) out.push({ id, connector: null, items: sort(xs) });
  return out;
}

/** Braucht die Verbindung Aufmerksamkeit (Anmeldung fehlgeschlagen, Einrichtung nicht abgeschlossen)? */
export function needsAttention(c: any): boolean {
  return !!(c?.setup_pending || (c?.check && !c.check.ok));
}

/** Welche Verbindungen einer Gruppe sichtbar sind.
 *  - `all`: Die Person hat „Alle N anzeigen“ gewählt.
 *  - Sonst die ersten `n`; fehlt dann nur eine, steht sie auch da (ein „Alle 4 anzeigen“ für eine Zeile spart nichts).
 *  - `pinned` bleibt immer sichtbar, auch hinter den ersten `n`: eine Warnung oder ein offenes Formular soll nicht im
 *    zugeklappten Teil verschwinden. Solche Zeilen bleiben an ihrer Stelle in der Reihenfolge.
 *  `hidden` ist die Zahl der ausgeblendeten Verbindungen, `foldable`, ob es den Umschalter überhaupt braucht. */
export function visibleItems<T>(items: T[], all: boolean, pinned: (x: T) => boolean = () => false,
                                n = PREVIEW): { shown: T[]; hidden: number; foldable: boolean } {
  const foldable = items.length > n + 1;
  if (all || !foldable) return { shown: items, hidden: 0, foldable };
  const shown = items.filter((x, i) => i < n || pinned(x));
  return { shown, hidden: items.length - shown.length, foldable };
}

// ---- gemerkt: welche Gruppen ganz aufgeklappt sind (wie die offenen Projekte der Seitenleiste in main.ts) ----

export const LS_ALL = "llmitmir.connGroupsAll";
/** Höchstens so viele Einträge merken (gelöschte Konnektoren sollen den Speicher nicht füllen). */
export const LS_MAX = 100;

/** Gespeicherten Satz lesen; Unsinn im Speicher ergibt einen leeren Satz. */
export function parseShown(raw: string | null): Set<string> {
  try {
    const v = JSON.parse(raw || "[]");
    return new Set(Array.isArray(v) ? v.filter(x => typeof x === "string") : []);
  } catch { return new Set(); }
}

/** Satz zum Speichern (die zuletzt gewählten zuletzt, gekürzt auf LS_MAX). */
export function serializeShown(s: ReadonlySet<string>): string {
  return JSON.stringify([...s].slice(-LS_MAX));
}

export function loadShown(): Set<string> {
  try { return parseShown(localStorage.getItem(LS_ALL)); } catch { return new Set(); }
}

export function saveShown(s: ReadonlySet<string>): void {
  try { localStorage.setItem(LS_ALL, serializeShown(s)); } catch { /* privates Fenster: gilt bis zum Neuladen */ }
}

// ---- Name und Liste beim Anlegen einer Verbindung ----

const NUMBERED = /^(.*\S) \((\d+)\)$/;

/** Freier Name für eine neue Verbindung: `base`, oder – ist er vergeben – der erste freie „Stamm (n)“ ab 2. Eine Nummer
 *  am Ende zählt weiter statt sich zu verdoppeln. Groß-/Kleinschreibung zählt nicht. Gegenstück zu `unique_name` in
 *  connectors.py (der Server prüft beim Speichern noch einmal gegen alle Zugänge der Person). */
export function freeName(base: string, taken: Iterable<string>): string {
  const names = new Set([...taken].map(n => String(n || "").toLocaleLowerCase()));
  if (!names.has(base.toLocaleLowerCase())) return base;
  const stem = NUMBERED.exec(base)?.[1] ?? base;
  let n = 2;
  while (names.has(`${stem} (${n})`.toLocaleLowerCase())) n++;
  return `${stem} (${n})`;
}

/** Verbindungen, die die Liste eines Konnektors zeigt, solange unten das Formular „neue Verbindung“ offen ist:
 *  ohne die, die gerade darin entsteht. Der Server legt sie schon bei „Verbinden und prüfen“ an und meldet die
 *  Änderung; ohne diesen Filter stünde sie bis „Fertig“ doppelt da – als Karte und als Formular (Befund 21.12.2026).
 *  `creating` ist ihre Id (sobald das Formular sie kennt); Matrix meldet sie erst am Ende und ist bis dahin
 *  `setup_pending`. */
export function listedConnections(conns: any[], newFormOpen: boolean, creating: string): any[] {
  if (!newFormOpen) return conns;
  return conns.filter(c => !(c.setup_pending || (creating && c.id === creating)));
}

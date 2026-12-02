// Konnektor-Karten in Plugins → Konnektoren: standardmäßig eingeklappt, sobald es Verbindungen gibt.
// Ohne Browser testbar (frontend/test/connfold.test.ts).

/** Ist die Karte des Konnektors `kid` aufgeklappt?
 *  - ohne Verbindung immer (kurz, und „Verbinden“ muss sichtbar sein),
 *  - wenn die Person sie aufgeklappt hat (`expanded`),
 *  - solange ein Formular dieses Konnektors offen ist (`open`: „<konnektor>:new“, „<verbindung>“ oder „<verbindung>:opts“). */
export function isExpanded(kid: string, connIds: string[], open: string, expanded: ReadonlySet<string>): boolean {
  if (!connIds.length || expanded.has(kid)) return true;
  return open === `${kid}:new` || connIds.some(id => open === id || open === `${id}:opts`);
}

/** Der Konnektor, zu dem ein offenes Formular gehört (`open` wie oben), oder "" – damit er aufgeklappt bleibt, wenn das
 *  Formular schließt. `connectorOf` liefert zu einer Verbindung (Zugangs-Id) ihren Konnektor. */
export function openConnector(open: string, connectorOf: (credentialId: string) => string | undefined): string {
  if (!open) return "";
  if (open.endsWith(":new")) return open.slice(0, -4);
  return connectorOf(open.replace(/:opts$/, "")) || "";
}

/** Neuer Satz mit umgeschaltetem Konnektor (der alte bleibt unverändert, damit Lit die Änderung bemerkt). */
export function toggled(expanded: ReadonlySet<string>, kid: string): Set<string> {
  const next = new Set(expanded);
  if (!next.delete(kid)) next.add(kid);
  return next;
}

/** Klicks auf Knöpfe, Menüs, Links und Felder in der Kopfzeile klappen nicht um. */
export const FOLD_IGNORE = "button, lm-menu, a, input, select, textarea";

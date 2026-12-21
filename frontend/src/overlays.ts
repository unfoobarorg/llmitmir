// Fenster, die an `document.body` hängen (Raumauswahl, Prüf-Ergebnis, Rückfrage), gehören zu keinem Popup und keiner Seite:
// Verschwindet der Auslöser (Popup zu, Karte entfernt, Seitenwechsel, Zurück-Taste), würden sie sonst offen stehenbleiben.
// Hier melden sie sich an. Ein Wechsel der Adresse schließt alle; ein Besitzer (z. B. die Matrix-Karte) schließt seine.
// Reine Logik ohne Browser, damit frontend/test/overlays.test.ts sie prüfen kann.

export type OverlayHandle = { remove: () => void };
type Entry = { close: () => void; owner: unknown };

const entries = new Set<Entry>();

/** Ein offenes Fenster anmelden. `close` muss das Fenster ordentlich schließen (und sich abmelden dürfen). */
export function addOverlay(close: () => void, owner: unknown = null): OverlayHandle {
  const e: Entry = { close, owner };
  entries.add(e);
  return { remove: () => { entries.delete(e); } };
}

/** Schließt alle angemeldeten Fenster (ohne Besitzer: alle; mit Besitzer: nur dessen). Gibt die Zahl zurück. */
export function closeOverlays(owner?: unknown): number {
  const list = [...entries].filter(e => owner === undefined || e.owner === owner);
  for (const e of list) { entries.delete(e); try { e.close(); } catch { /* ein kaputtes Fenster hält die übrigen nicht auf */ } }
  return list.length;
}

export const overlayCount = (owner?: unknown): number => [...entries].filter(e => owner === undefined || e.owner === owner).length;

/** Auf Adresswechsel hören: „location-changed“ (navigate in api.ts) und „popstate“ (Zurück-Taste). */
export function bindRouteClose(target: EventTarget): () => void {
  const h = () => { closeOverlays(); };
  target.addEventListener("location-changed", h);
  target.addEventListener("popstate", h);
  return () => { target.removeEventListener("location-changed", h); target.removeEventListener("popstate", h); };
}

if (typeof window !== "undefined") bindRouteClose(window);

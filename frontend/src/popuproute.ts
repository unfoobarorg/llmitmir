// Einstellungen und Admin liegen als Popup über der übrigen Oberfläche (wie in der Claude-Desktop-App).
// Die Adressen /settings/… und /admin/… bleiben (Deep-Links); dahinter bleibt die zuletzt offene Seite stehen.
// Reine Logik ohne Browser, damit frontend/test/popuproute.test.ts sie prüfen kann.

/** Seiten, die als Popup erscheinen (erstes Stück der Adresse). */
export const POPUP_PAGES = ["settings", "admin"];

export const splitPath = (path: string): string[] => (path || "/").split(/[?#]/)[0].split("/").filter(Boolean);

export const isPopupPath = (path: string): boolean => POPUP_PAGES.includes(splitPath(path)[0] || "");

/** Ein Wechsel innerhalb der Popups (Reiter, Querverweis Einstellungen → Admin) ersetzt den Verlaufseintrag.
 *  So schließt die Zurück-Taste das Popup, statt durch die Reiter zu blättern. */
export const replaceInPopup = (from: string, to: string): boolean => isPopupPath(from) && isPopupPath(to);

/** bg: Seite hinter dem Popup. popup: Adresse des offenen Popups oder null.
 *  back: Das Popup kam in dieser Sitzung per neuem Verlaufseintrag – Schließen ist dann „Zurück“. */
export type PopupState = { bg: string; popup: string | null; back: boolean };

export const INITIAL: PopupState = { bg: "/", popup: null, back: false };

/** Zustand nach einem Wechsel der Adresse. `first`: erste Adresse nach dem Laden (direkter Link). */
export function nextPopupState(s: PopupState, path: string, first: boolean): PopupState {
  if (!isPopupPath(path)) return { bg: path || "/", popup: null, back: false };
  // Direkter Link auf ein Popup: dahinter ein neuer Chat, Schließen ersetzt die Adresse
  if (first) return { bg: "/", popup: path, back: false };
  return { bg: s.bg, popup: path, back: s.popup ? s.back : true };
}

/** Wohin das Schließen führt: zurück im Verlauf, wenn der Eintrag davor die Seite dahinter ist, sonst ersetzen. */
export function closeAction(s: PopupState, target = ""): { kind: "back" } | { kind: "go"; path: string; replace: boolean } {
  if (target && target !== s.bg) return { kind: "go", path: target, replace: false };
  return s.back ? { kind: "back" } : { kind: "go", path: s.bg, replace: true };
}

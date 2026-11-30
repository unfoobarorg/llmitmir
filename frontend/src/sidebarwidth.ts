// Breite der linken Seitenleiste: per Ziehen am rechten Rand einstellbar, gespeichert im Browser (je Gerät).
// Reine Logik (ohne Browser testbar); das Ziehen selbst steht in main.ts.

export const NAV_DEFAULT = 272;
export const NAV_MIN = 220;
export const NAV_MAX = 480;
export const NAV_STEP = 16;
const KEY = "llmitmir.sidebar.width";

/** Auf den erlaubten Bereich bringen; alles Ungültige ergibt die Standardbreite. */
export function clampNavWidth(w: unknown): number {
  const n = typeof w === "number" ? w : parseFloat(String(w));
  if (!Number.isFinite(n)) return NAV_DEFAULT;
  return Math.round(Math.min(NAV_MAX, Math.max(NAV_MIN, n)));
}

export function loadNavWidth(): number {
  try { const v = localStorage.getItem(KEY); return v === null ? NAV_DEFAULT : clampNavWidth(v); } catch { return NAV_DEFAULT; }
}

export function saveNavWidth(w: number): void {
  try { w === NAV_DEFAULT ? localStorage.removeItem(KEY) : localStorage.setItem(KEY, String(clampNavWidth(w))); } catch { /* privates Fenster */ }
}

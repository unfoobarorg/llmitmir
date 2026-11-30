// Miniaturen verarbeiteter Bilder: reine Logik ohne Browser (getestet in frontend/test/thumbs.test.ts).
import { loadsSafely } from "./safeurl";

export interface Thumb {
  name: string;
  /** Vorschau als data:-JPEG (aus dem Werkzeugschritt) – oder leer, dann wird die Datei geladen. */
  src?: string;
  /** Datei im Arbeitsbereich oder Projekt: Original in der Großansicht. */
  file?: { scope: string; owner: string; name: string };
  /** Wo das Bild verarbeitet wurde (steht in der Großansicht). */
  caption: string;
}

export const IMAGE_NAME = /\.(png|jpe?g|webp|gif|bmp|heic|heif|tiff?)$/i;
export const MAX_SHOWN = 3;   // so viele Miniaturen stehen untereinander, der Rest als „+n“

/** Nur Vorschauen, die im Chat selbst stecken (data:-Bild), dürfen ohne Klick laden. */
export const safeThumbSrc = (src: unknown): boolean =>
  typeof src === "string" && src.startsWith("data:image/") && loadsSafely(src, "https://panel.invalid");

/** Angehängte Bilder einer Nachricht der Person (Dateien im Arbeitsbereich). */
export function attachmentThumbs(m: any, owner: string, caption: string): Thumb[] {
  return (Array.isArray(m?.attachments) ? m.attachments : [])
    .filter((a: any) => typeof a === "string" && IMAGE_NAME.test(a))
    .map((a: string) => ({ name: a, file: { scope: "chat", owner, name: a }, caption }));
}

/** Bilder, die Werkzeugschritte gelesen haben (Feld „images“ aus imagethumbs.py), mit Herkunft je Schritt. */
export function toolThumbs(steps: any[], caption: (step: any) => string): Thumb[] {
  const out: Thumb[] = [];
  for (const s of steps || []) {
    if (s?.role !== "tool" || !Array.isArray(s.images)) continue;
    for (const x of s.images) {
      if (!x || !safeThumbSrc(x.src)) continue;
      const file = x.file && ["chat", "project"].includes(x.file.scope) && x.file.owner && x.file.name ? x.file : undefined;
      out.push({ name: String(x.name || ""), src: x.src, file, caption: caption(s) });
    }
  }
  return out;
}

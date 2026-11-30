// Hintergründe für Chats, Projekte und Sektionen: reine Logik (ohne Browser testbar), Server: custom_components/llmitmir/backgrounds.py.
// Gespeichert wird nur die Beschreibung (`bg`); wie sie hell und dunkel aussieht und dass der Text lesbar bleibt, steht hier.
import { isColor } from "./colors";

export const PATTERNS = ["solid", "dots", "stripes", "checks", "grid", "waves", "zigzag", "gradient"] as const;
export type Pattern = typeof PATTERNS[number];

export type Bg = { kind: "pattern"; pattern: Pattern; color?: string } | { kind: "emoji"; emoji: string } | { kind: "image"; image: string };

/** Vorschläge für Emoji-Hintergründe (frei wählbar ist jedes Emoji). */
export const EMOJIS = ["🌿", "🌸", "🌊", "☀️", "🌙", "⭐", "🔥", "❄️", "🍀", "🍂", "🐾", "🦋", "🏠", "🚗", "✈️", "🎵",
  "📚", "💡", "🔧", "🎨", "☕", "🍕", "💼", "❤️"];

/**
 * So viel von der Farbe liegt über dem Grund der Seitenleiste (Anteil, 0–1). Im Dunkeln deutlich weniger: Heller Text
 * auf hellem Grund verliert dort schnell an Kontrast. Der Test (test/backgrounds.test.ts) prüft für alle zwölf Farben,
 * dass der Text mindestens 4,5 : 1 behält, auch wenn das Muster eine Fläche ganz füllen würde.
 */
export const ALPHA = { light: 0.45, dark: 0.22 };

/**
 * Emoji und Bilder haben beliebige Farben. Darüber liegt deshalb eine Deckschicht („scrim“), die selbst im ungünstigsten
 * Fall (reines Schwarz im Hellen, reines Weiß im Dunkeln) den Kontrast des Textes hält. Der Test rechnet das nach.
 */
export const SCRIM = { light: { rgb: [255, 255, 255], a: 0.6 }, dark: { rgb: [0, 0, 0], a: 0.62 } };

export const MIN_CONTRAST = 4.5;

/**
 * Nebentext (`--lm-muted`, `--lm-faint`) ist auf Mustern zu blass (Kontrast bis unter 3 : 1). In Zeilen mit Muster
 * mischt er deshalb zu diesem Anteil Textfarbe und Kartengrund (1 = ganz Textfarbe); auf Emoji und Bildern nimmt er die
 * Textfarbe selbst. Der Test prüft beides gegen die ungünstigsten Gründe.
 */
export const MUTED_MIX = 0.88;

const rgba = (s: { rgb: number[]; a: number }) => `rgba(${s.rgb.join(",")},${s.a})`;
export const scrimCss = { light: rgba(SCRIM.light), dark: rgba(SCRIM.dark) };

export const isBgPattern = (p: any): p is Pattern => typeof p === "string" && (PATTERNS as readonly string[]).includes(p);

/** Kachel für einen Emoji-Hintergrund als SVG (zwei versetzte Emoji), als Daten-URL für `background-image`. */
export function emojiTile(emoji: string): string {
  const e = emoji.replace(/[<>&"']/g, "");
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="44" height="44"><text x="3" y="19" font-size="16">${e}</text>`
    + `<text x="25" y="40" font-size="16">${e}</text></svg>`;
  return `data:image/svg+xml,${encodeURIComponent(svg)}`;
}

/** Klasse und Stil, die eine Zeile für ihren Hintergrund braucht (leer: keiner). `imageUrl` liefert die geladene Bild-URL oder "". */
export function bgAttrs(item: any, imageUrl: (id: string) => string = () => ""): { cls: string; style: string } {
  const bg = item?.bg;
  const none = { cls: "", style: "" };
  if (!bg || typeof bg !== "object") return none;
  if (bg.kind === "pattern" && isBgPattern(bg.pattern)) {
    // Muster haben eine eigene Farbe; ältere ohne: die Farbmarke des Eintrags, sonst grau
    const c = isColor(bg.color) ? bg.color : isColor(item.color) ? item.color : "gray";
    return { cls: `bg bg-${bg.pattern}`, style: `--bgc:color-mix(in srgb, var(--lm-c-${c}) var(--lm-bg-a), transparent)` };
  }
  if (bg.kind === "emoji" && typeof bg.emoji === "string" && bg.emoji) {
    return { cls: "bg bgm", style: `--bgi:url("${emojiTile(bg.emoji)}");--bgs:44px 44px` };
  }
  if (bg.kind === "image" && typeof bg.image === "string") {
    const url = imageUrl(bg.image);
    return url ? { cls: "bg bgm", style: `--bgi:url("${url}");--bgs:cover` } : none;
  }
  return none;
}

// ------------------------------------------------------------------ Kontrast (für den Test und die Anzeige der Vorschau)
function lin(v: number): number { const s = v / 255; return s <= 0.04045 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4); }
export function luminance(rgb: number[]): number { return 0.2126 * lin(rgb[0]) + 0.7152 * lin(rgb[1]) + 0.0722 * lin(rgb[2]); }
export function contrast(a: number[], b: number[]): number {
  const la = luminance(a), lb = luminance(b), hi = Math.max(la, lb), lo = Math.min(la, lb);
  return (hi + 0.05) / (lo + 0.05);
}
export function mix(top: number[], bottom: number[], alpha: number): number[] { return top.map((v, i) => v * alpha + bottom[i] * (1 - alpha)); }
export function hex(s: string): number[] { return [1, 3, 5].map(i => parseInt(s.slice(i, i + 2), 16)); }

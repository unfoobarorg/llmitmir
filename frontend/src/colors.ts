// Farbmarken für Chats und Projekte: zwölf feste Grundfarben (wie custom_components/llmitmir/colors.py).
// Gespeichert wird nur der Schlüssel; wie die Farbe hell und dunkel aussieht, steht in colorTokens.
// Spätere Hintergründe (Muster, Bilder) hängen sich an diese Grundfarbe.
import { css, html, nothing } from "lit";
import { t } from "./i18n";

export const COLORS = ["red", "orange", "yellow", "green", "teal", "cyan", "blue", "indigo", "purple", "pink", "brown", "gray"] as const;
export type ColorKey = typeof COLORS[number];

export const isColor = (c: any): c is ColorKey => typeof c === "string" && (COLORS as readonly string[]).includes(c);

export function colorLabel(c: string): string {
  const names: Record<string, string> = { red: t("Rot"), orange: t("Orange"), yellow: t("Gelb"), green: t("Grün"),
    teal: t("Türkis"), cyan: t("Hellblau"), blue: t("Blau"), indigo: t("Indigo"), purple: t("Lila"), pink: t("Pink"),
    brown: t("Braun"), gray: t("Grau") };
  return names[c] || c;
}

/** Farbwerte für hell und dunkel – im dunklen Modus heller, damit der Punkt auf dunklem Grund erkennbar bleibt. */
export const colorTokens = css`
  :host {
    --lm-c-red: #d64541; --lm-c-orange: #e07b24; --lm-c-yellow: #c99a0e; --lm-c-green: #3f9a4f; --lm-c-teal: #1f9e8f;
    --lm-c-cyan: #2a9fd6; --lm-c-blue: #3a6fd8; --lm-c-indigo: #5b53c9; --lm-c-purple: #9147c7; --lm-c-pink: #d4478f;
    --lm-c-brown: #8a5a3c; --lm-c-gray: #7d8590;
  }
  :host([dark]) {
    --lm-c-red: #ef6b66; --lm-c-orange: #f29a4a; --lm-c-yellow: #e8c547; --lm-c-green: #63c174; --lm-c-teal: #3cc4b2;
    --lm-c-cyan: #5bbfee; --lm-c-blue: #6b97f0; --lm-c-indigo: #8b84ea; --lm-c-purple: #b57ae6; --lm-c-pink: #ec74b0;
    --lm-c-brown: #b98563; --lm-c-gray: #a3abb5;
  }`;

export const colorCss = css`
  .cdot { display: inline-block; width: 9px; height: 9px; border-radius: 50%; flex: none; vertical-align: middle; }
  .cdot.none { background: transparent; box-shadow: inset 0 0 0 1.5px var(--lm-faint); }`;

/** Kleiner Farbpunkt (nichts, wenn keine Farbe gesetzt ist). */
/** Farbmarke als dünner senkrechter Balken (Chatzeilen der Seitenleiste); die Zeile setzt Lage und Höhe (.cbar). */
export function colorBar(c: any) {
  if (!isColor(c)) return nothing;
  return html`<span class="cbar" style="background:var(--lm-c-${c})" title=${colorLabel(c)}></span>`;
}

export function colorDot(c: any, size = 9) {
  if (!isColor(c)) return nothing;
  return html`<span class="cdot" style="background:var(--lm-c-${c});width:${size}px;height:${size}px" title=${colorLabel(c)}></span>`;
}

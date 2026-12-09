// Stile für Hintergründe in der Seitenleiste und auf Karten (Logik und Zahlen: backgrounds.ts).
import { css, unsafeCSS } from "lit";
import { ALPHA, MUTED_MIX, scrimCss } from "./backgrounds";

/** Deckkraft der Musterfarbe und Deckschicht – hell und dunkel (Token wie colorTokens; die Werte stammen aus backgrounds.ts). */
export const bgTokens = css`
  :host { --lm-bg-a: ${unsafeCSS(`${Math.round(ALPHA.light * 100)}%`)}; --lm-scrim: ${unsafeCSS(scrimCss.light)}; }
  :host([dark]) { --lm-bg-a: ${unsafeCSS(`${Math.round(ALPHA.dark * 100)}%`)}; --lm-scrim: ${unsafeCSS(scrimCss.dark)}; }`;

/**
 * Eine Zeile mit Hintergrund (`.bg`): eigene Schicht hinter dem Inhalt, runde Ecken wie die Zeile. Der Text behält seine
 * Farbe; Muster liegen schwach darunter (`--bgc`), Emoji und Bilder (`.bgm`) unter einer Deckschicht (`--lm-scrim`).
 */
export const bgCss = css`
  .bg { position: relative; isolation: isolate; margin-block: 1px;
    --lm-muted: color-mix(in srgb, var(--lm-text) ${unsafeCSS(`${Math.round(MUTED_MIX * 100)}%`)}, var(--lm-panel)); --lm-faint: var(--lm-muted); }
  .bgm { --lm-muted: var(--lm-text); --lm-faint: var(--lm-text); }
  /* „isolation“ macht jede Zeile zur eigenen Stapelebene: Ein offenes Menü darin läge sonst unter der nächsten Zeile mit Hintergrund */
  .bg:focus-within, .bg:has([open]) { z-index: 3; }
  .bg::before { content: ""; position: absolute; inset: 0; z-index: -1; border-radius: inherit; pointer-events: none; }
  .bg-solid::before { background: var(--bgc); }
  .bg-dots::before { background: radial-gradient(var(--bgc) 1.6px, transparent 1.8px) 0 0 / 10px 10px; }
  .bg-stripes::before { background: repeating-linear-gradient(45deg, var(--bgc) 0 4px, transparent 4px 10px); }
  .bg-checks::before { background: conic-gradient(var(--bgc) 25%, transparent 0 50%, var(--bgc) 0 75%, transparent 0) 0 0 / 16px 16px; }
  .bg-grid::before { background: linear-gradient(var(--bgc) 1px, transparent 1px) 0 0 / 12px 12px,
    linear-gradient(90deg, var(--bgc) 1px, transparent 1px) 0 0 / 12px 12px; }
  .bg-waves::before { background: radial-gradient(circle at 50% 100%, transparent 0 4px, var(--bgc) 4.5px 6px, transparent 6.5px) 0 0 / 14px 9px; }
  .bg-zigzag::before { background: linear-gradient(135deg, var(--bgc) 25%, transparent 25%) -7px 0 / 14px 14px,
    linear-gradient(225deg, var(--bgc) 25%, transparent 25%) -7px 0 / 14px 14px; }
  .bg-gradient::before { background: linear-gradient(100deg, var(--bgc), transparent 85%); }
  .bgm::before { background: linear-gradient(var(--lm-scrim), var(--lm-scrim)), var(--bgi) center / var(--bgs); }
  /* die Auswahl/Zeigerstelle bleibt erkennbar, auch wenn die Schicht den Zeilengrund verdeckt */
  .bg.on, .bg:hover { box-shadow: inset 0 0 0 1.5px color-mix(in srgb, var(--lm-text) 28%, transparent); }
  .bg.drop { box-shadow: none; }
  @media (prefers-contrast: more) { .bg::before { display: none; } }
`;

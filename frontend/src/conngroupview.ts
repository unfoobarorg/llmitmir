// Darstellung einer Verbindungsgruppe (Logik in conngroups.ts): der Umschalter „Alle N anzeigen“ und der Gruppenkopf
// für Listen, in denen die Gruppe nicht schon eine eigene Karte ist (Plugins → Zugänge). Stil wie die Textknöpfe der
// Matrix-Karte („Wählen“, „Ändern“): leise, ohne Rahmen, erst beim Darüberfahren hinterlegt. Pfeil wie überall beim
// Auf- und Zuklappen (Seitenleiste, Konnektor-Karten): rechts = zu, unten = offen.
import { css, html, nothing } from "lit";
import { icon } from "./ui";
import { t } from "./i18n";

export const groupCss = css`
  .cg-more { justify-self: start; align-self: flex-start; display: inline-flex; align-items: center; gap: 4px; height: 32px; padding: 0 8px; margin-left: -8px;
    border: 0; border-radius: 8px; background: none; color: var(--lm-muted); font: inherit; font-size: 13px; font-weight: 500; cursor: pointer;
    transition: background-color .15s, color .15s; }
  .cg-more:hover { color: var(--lm-text); background: var(--lm-hover); }
  .cg-more:focus-visible { outline: 2px solid var(--lm-accent); outline-offset: 0; }
  .cg-more svg { color: var(--lm-faint); }
  .cg { display: grid; gap: 8px; grid-template-columns: minmax(0, 1fr); }
  .cg + .cg { margin-top: 16px; }
  .cg-head { display: flex; align-items: center; gap: 10px; min-height: 32px; }
  .cg-head .cg-ic { width: 28px; height: 28px; border-radius: 8px; display: grid; place-items: center; background: var(--lm-accent-soft);
    color: var(--lm-accent); flex: none; }
  .cg-head b { font-size: 14px; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .cg-head .cg-n { color: var(--lm-faint); font-size: 12.5px; white-space: nowrap; }`;

/** Anzahl als Text: „1 Verbindung“, „4 Verbindungen“. */
export function countText(n: number): string {
  return n === 1 ? t("1 Verbindung") : t("{n} Verbindungen", { n });
}

/** „Alle N anzeigen“ bzw. „Weniger anzeigen“ – nur, wenn die Gruppe überhaupt etwas ausblendet. */
export function moreToggle(foldable: boolean, total: number, all: boolean, onToggle: () => void) {
  if (!foldable) return nothing;
  return html`<button class="cg-more" aria-expanded=${String(all)} @click=${(e: Event) => { e.stopPropagation(); onToggle(); }}>
    ${icon(all ? "down" : "right", 16)}${all ? t("Weniger anzeigen") : t("Alle {n} anzeigen", { n: total })}</button>`;
}

/** Kopf einer Gruppe in einer Liste: Symbol, Name des Konnektors, Anzahl, rechts Aktionen. */
export function groupHead(ic: string, name: string, n: number, actions: unknown = nothing) {
  return html`<div class="cg-head"><span class="cg-ic">${icon(ic, 16)}</span><b>${name}</b><span class="cg-n">${countText(n)}</span>
    <span class="grow"></span>${actions}</div>`;
}

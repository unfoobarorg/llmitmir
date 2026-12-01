// Platzhalter (Skeletons), solange Daten laden: Die Seite zeigt schon ihre Form – Seitenleiste mit Zeilen, Chat mit
// Blasen – statt eines leeren Bildschirms mit Roboter. Nur Gestaltung, keine Logik.
import { css, html, nothing } from "lit";
import { t } from "./i18n";

export const skeletonStyles = css`
  .skel { display: block; border-radius: 8px; background: var(--lm-line);
    background-image: linear-gradient(90deg, transparent 0%, rgba(255,255,255,.35) 50%, transparent 100%);
    background-size: 200% 100%; background-repeat: no-repeat; animation: skel 1.6s ease-in-out infinite; }
  @keyframes skel { from { background-position: 150% 0; } to { background-position: -50% 0; } }
  @media (prefers-reduced-motion: reduce) { .skel { animation: none; background-image: none; } }
  .skel-nav { padding: 14px 12px; gap: 10px; }
  .skel-nav .skel { height: 14px; }
  .skel-nav .skel.head { height: 22px; width: 60%; margin-bottom: 14px; }
  .skel-main { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 18px; padding: 56px 24px; max-width: 760px;
    width: 100%; margin: 0 auto; box-sizing: border-box; }
  .skel-main .skel.bubble { height: 40px; width: 46%; align-self: flex-end; border-radius: 14px; }
  .skel-main .skel.line { height: 14px; }
  .sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }
`;

const widths = [78, 64, 86, 52, 70, 58, 82, 66];

/** Verlauf, der noch lädt: eine Frage rechts, darunter Zeilen einer Antwort. */
export function chatSkeleton() {
  return html`<div class="skel-main" aria-busy="true"><span class="sr" role="status">${t("Laden …")}</span>
    <span class="skel bubble"></span>
    ${[92, 84, 88, 60].map(w => html`<span class="skel line" style="width:${w}%"></span>`)}
    <span class="skel bubble" style="width:34%"></span>
    ${[90, 72].map(w => html`<span class="skel line" style="width:${w}%"></span>`)}</div>`;
}

/** Ganze Seite beim ersten Laden: Seitenleiste (nicht auf dem Handy, dort ist sie eingeklappt) und Chatbereich. */
export function pageSkeleton(small: boolean) {
  return html`${small ? nothing : html`<nav class="skel-nav" aria-hidden="true"><span class="skel head"></span>
      ${widths.map(w => html`<span class="skel" style="width:${w}%"></span>`)}</nav>`}
    ${chatSkeleton()}`;
}

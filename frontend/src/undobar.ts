// Leiste „Gespeichert · … [Rückgängig (n)]“ für Auto-Save (autosave.ts). Eine für die ganze Oberfläche.
// Sie muss auch über einem modalen <dialog> (Popup für Einstellungen und Admin, lm-popup) sichtbar UND bedienbar sein:
// Alles außerhalb eines modalen Dialogs ist inert. Deshalb hängt sie sich in den obersten offenen modalen Dialog
// (sonst in document.body) und öffnet sich dort als Popover im Top-Layer – über dem Dialog, ohne z-index-Kampf.
// Popup-Hüllen können sich mit registerModal()/unregisterModal() anmelden; sonst wird der Dialog über den Fokus gefunden.
import { LitElement, css, html, nothing } from "lit";
import { property } from "lit/decorators.js";
import { safeElement, tokens, base } from "./ui";
import { store, isSimple } from "./api";
import { t } from "./i18n";
import type { AutoSave, SaveState } from "./autosave";

const modals: Element[] = [];
/** Eine modale Popup-Hülle meldet ihren geöffneten <dialog> an (oberster zuletzt). */
export function registerModal(dialog: Element) { unregisterModal(dialog); modals.push(dialog); }
export function unregisterModal(dialog: Element) { const i = modals.indexOf(dialog); if (i >= 0) modals.splice(i, 1); }

/** Oberster offener modaler Dialog: angemeldet, sonst der Dialog, in dem der Fokus liegt (über Shadow-DOM hinweg). */
export function topModal(): Element | null {
  for (let i = modals.length - 1; i >= 0; i--) if ((modals[i] as any).open && modals[i].isConnected) return modals[i];
  let found: Element | null = null;
  let root: any = document;
  for (let n = 0; root && n < 30; n++) {
    const el: Element | null = root.activeElement || null;
    if (!el) break;
    const d = el.closest?.("dialog[open]");
    if (d && isModal(d)) found = d;
    root = (el as any).shadowRoot;
  }
  return found;
}
const isModal = (d: Element) => { try { return d.matches(":modal"); } catch { return true; } };

@safeElement("lm-undobar")
export class UndoBar extends LitElement {
  @property({ attribute: false }) st: SaveState = { phase: "idle", label: "", message: "", count: 0 };
  @property({ type: Boolean, reflect: true }) dark = false;
  @property({ type: Boolean }) simple = false;
  saver: AutoSave | null = null;
  static styles = [tokens, base, css`
    :host { position: fixed; inset: auto 0 calc(18px + var(--safe-area-inset-bottom, env(safe-area-inset-bottom, 0px))) 0;
      margin: 0 auto; width: max-content; max-width: calc(100vw - 32px); padding: 0; border: 0; background: transparent;
      overflow: visible; display: flex; justify-content: center; pointer-events: none; z-index: 10000; }
    :host(:not([popover])) { display: flex; }
    .bar { pointer-events: auto; display: flex; align-items: center; gap: 10px; background: var(--lm-text); color: var(--lm-bg);
      border-radius: 12px; padding: 6px 6px 6px 14px; min-height: 40px; box-shadow: 0 8px 30px rgba(0,0,0,.25); font-size: 13.5px;
      animation: up .16s ease-out; max-width: 100%; }
    .bar.err { background: var(--lm-err); color: #fff; }
    .txt { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
    .btn { min-height: 30px; padding: 4px 10px; background: transparent; color: inherit; border-color: color-mix(in srgb, currentColor 35%, transparent); }
    .btn:hover { background: color-mix(in srgb, currentColor 12%, transparent); }
    .sp { width: 8px; }
    @keyframes up { from { opacity: 0; transform: translateY(6px); } }
    @media (prefers-reduced-motion: reduce) { .bar { animation: none; } }`];

  render() {
    const s = this.st;
    if (s.phase === "idle") return nothing;
    const lbl = s.label ? ` · ${s.label}` : "";
    const text = s.phase === "saving" ? t("Speichert …") + lbl
      : s.phase === "saved" ? t("Gespeichert") + lbl
      : s.phase === "invalid" ? `${t("Noch nicht gespeichert")}${lbl}: ${s.message}`
      : s.message || t("Nicht gespeichert");
    const err = s.phase === "error" || s.phase === "invalid";
    const undo = s.count > 0 && !err;
    return html`<div class="bar ${err ? "err" : ""}" role="status" aria-live="polite"><span class="txt">${text}</span>
      ${undo ? html`<button class="btn" @click=${() => this.saver?.undo()}>${this.simple || s.count < 2 ? t("Rückgängig") : t("Rückgängig ({n})", { n: s.count })}</button>` : html`<span class="sp"></span>`}</div>`;
  }
}

let bar: UndoBar | null = null;

/** Zustand eines AutoSave anzeigen (onState von autosave.ts). */
export function showSaveState(s: SaveState, saver: AutoSave) {
  if (!bar) bar = document.createElement("lm-undobar") as UndoBar;
  // „Fertig“ eines anderen Bereichs blendet nicht aus, was gerade ein anderer speichert
  if (s.phase === "idle") { if (bar.saver === saver || !bar.saver) { bar.st = s; hide(); } return; }
  bar.saver = saver; bar.st = s; bar.dark = !!store.data?.__dark; bar.simple = isSimple();
  const host = topModal() || document.body;
  const canPop = typeof (bar as any).showPopover === "function";
  if (bar.parentNode !== host) {
    if (canPop && bar.matches(":popover-open")) (bar as any).hidePopover();
    host.appendChild(bar);
  }
  if (canPop) {
    if (!bar.hasAttribute("popover")) bar.setAttribute("popover", "manual");
    if (!bar.matches(":popover-open")) (bar as any).showPopover();
  }
}

function hide() {
  if (!bar) return;
  if (typeof (bar as any).hidePopover === "function" && bar.matches(":popover-open")) (bar as any).hidePopover();
  bar.remove();
}

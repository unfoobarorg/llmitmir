// Gemeinsame Popup-Hülle (zuerst für die globale Suche): natives <dialog> als Modal.
// Liegt über allem (Top-Layer, keine z-index-Kämpfe), hält den Fokus darin, Escape und Klick daneben schließen.
// Auf dem Handy füllt es den Bildschirm. Der Inhalt kommt in den Slot; geschlossen wird über das Ereignis „close“.
import { LitElement, css, html } from "lit";
import { property } from "lit/decorators.js";
import { safeElement } from "./ui";

@safeElement("lm-popup")
export class Popup extends LitElement {
  @property({ type: Boolean }) open = false;
  @property() label = "";
  /** Breite auf großen Bildschirmen. */
  @property() width = "680px";
  /** Feste Höhe (z. B. für die Suche, damit das Fenster beim Tippen nicht springt); ohne Angabe passt es sich an. */
  @property() height = "auto";
  private back: Element | null = null;

  static styles = css`
    dialog { padding: 0; border: 1px solid var(--lm-line); border-radius: 16px; background: var(--lm-raise); color: var(--lm-text);
      width: min(var(--w), calc(100vw - 32px)); height: var(--h); max-height: min(640px, calc(100dvh - 96px)); margin: 10vh auto auto;
      box-shadow: 0 24px 70px rgba(0,0,0,.28); overflow: hidden; }
    dialog[open] { display: flex; flex-direction: column; animation: pop .14s ease-out; }
    dialog::backdrop { background: rgba(0,0,0,.32); }
    @keyframes pop { from { opacity: 0; transform: translateY(-6px) scale(.99); } }
    @media (prefers-reduced-motion: reduce) { dialog[open] { animation: none; } }
    @media (max-width: 600px) {
      dialog { width: 100vw; max-width: 100vw; height: 100dvh; max-height: 100dvh; margin: 0; border-radius: 0; border: 0;
        padding-top: env(safe-area-inset-top, 0px); padding-bottom: env(safe-area-inset-bottom, 0px); }
    }`;

  render() {
    return html`<dialog aria-label=${this.label} style="--w:${this.width};--h:${this.height}"
      @cancel=${(e: Event) => { e.preventDefault(); this.close(); }}
      @click=${(e: MouseEvent) => { if (e.target === e.currentTarget) this.close(); }}><slot></slot></dialog>`;
  }

  updated(ch: Map<string, any>) {
    if (!ch.has("open")) return;
    const d = this.renderRoot.querySelector("dialog") as HTMLDialogElement | null;
    if (!d) return;
    if (this.open && !d.open) {
      this.back = deepActive();
      try { d.showModal(); } catch { d.setAttribute("open", ""); }
    } else if (!this.open && d.open) {
      d.close();
      (this.back as HTMLElement | null)?.focus?.();
      this.back = null;
    }
  }

  close() { this.dispatchEvent(new CustomEvent("close", { bubbles: true, composed: true })); }
}

/** Das wirklich fokussierte Element, auch in verschachtelten Shadow-DOMs. */
function deepActive(): Element | null {
  let a: Element | null = document.activeElement;
  while (a?.shadowRoot?.activeElement) a = a.shadowRoot.activeElement;
  return a;
}

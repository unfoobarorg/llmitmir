// Gemeinsame Popup-Hülle (globale Suche, Einstellungen, Admin): natives <dialog> als Modal.
// Liegt über allem (Top-Layer, keine z-index-Kämpfe), hält den Fokus darin, Escape und Klick daneben schließen.
// Mehrere Popups stapeln sich; Escape trifft nur das oberste. Auf dem Handy füllt es den Bildschirm.
// Der Inhalt kommt in den Slot. Das Popup schließt sich nicht selbst, sondern meldet „close“ – wer es öffnet,
// entscheidet (z. B. erst nach einer Rückfrage bei ungespeicherten Änderungen).
import { LitElement, css, html, nothing } from "lit";
import { property } from "lit/decorators.js";
import { dialogCss, icon, safeElement } from "./ui";
import { t } from "./i18n";
import { registerModal, unregisterModal } from "./undobar";
import { StayModal, showModal } from "./modal";

@safeElement("lm-popup")
export class Popup extends LitElement {
  @property({ type: Boolean }) open = false;
  @property() label = "";
  /** Breite auf großen Bildschirmen. */
  @property() width = "680px";
  /** Feste Höhe (z. B. für die Suche, damit das Fenster beim Tippen nicht springt); ohne Angabe passt es sich an. */
  @property() height = "auto";
  /** Größte Höhe auf großen Bildschirmen. */
  @property() maxHeight = "640px";
  /** „top“: oben mit Abstand (Suche), „center“: mittig (Einstellungen, Admin). */
  @property({ reflect: true }) place: "top" | "center" = "top";
  /** X-Knopf oben rechts. */
  @property({ type: Boolean }) closable = false;
  private back: Element | null = null;
  /** Klick daneben zählt nur, wenn er auch daneben begann (nicht: Text markieren und außerhalb loslassen). */
  private downOnBack = false;

  static styles = css`
    ${dialogCss}
    dialog { padding: 0; border: 1px solid var(--lm-line); border-radius: 16px; background: var(--popup-bg, var(--lm-raise)); color: var(--lm-text);
      width: min(var(--w), calc(100vw - 32px)); height: var(--h); max-height: min(var(--mh), calc(100dvh - 96px)); margin: 10vh auto auto;
      box-shadow: 0 24px 70px rgba(0,0,0,.28); overflow: hidden; }
    :host([place=center]) dialog { margin: auto; max-height: min(var(--mh), calc(100dvh - 48px)); }
    dialog[open] { display: flex; flex-direction: column; animation: pop .14s ease-out; }
    dialog::backdrop { background: rgba(0,0,0,.32); }
    .x { position: absolute; top: 12px; right: 12px; z-index: 6; width: 36px; height: 36px; border: 0; border-radius: 10px; padding: 0;
      display: grid; place-items: center; background: transparent; color: var(--lm-muted); cursor: pointer; }
    .x:hover { background: var(--lm-hover); color: var(--lm-text); }
    .x:focus-visible { outline: 2px solid var(--lm-accent); outline-offset: 1px; }
    @keyframes pop { from { opacity: 0; transform: translateY(-6px) scale(.99); } }
    @media (prefers-reduced-motion: reduce) { dialog[open] { animation: none; } }
    @media (max-width: 600px) {
      dialog, :host([place=center]) dialog { width: 100vw; max-width: 100vw; height: 100dvh; max-height: 100dvh; margin: 0; border-radius: 0; border: 0;
        padding-top: env(safe-area-inset-top, 0px); padding-bottom: env(safe-area-inset-bottom, 0px); }
      /* Vollbild: Die Reiterleiste klebt oben und läuft unter dem X durch – das X bekommt dafür einen eigenen Grund */
      .x { top: calc(8px + env(safe-area-inset-top, 0px)); right: 8px; background: var(--popup-bg, var(--lm-raise));
        box-shadow: -14px 0 12px -2px var(--popup-bg, var(--lm-raise)); }
    }`;

  render() {
    return html`<dialog aria-label=${this.label} style="--w:${this.width};--h:${this.height};--mh:${this.maxHeight}"
      @cancel=${(e: Event) => { if (!e.cancelable) return; e.preventDefault(); this.close(); }}
      @close=${this.nativeClose}
      @pointerdown=${(e: PointerEvent) => { this.downOnBack = e.target === e.currentTarget; }}
      @click=${(e: MouseEvent) => { if (e.target === e.currentTarget && this.downOnBack) this.close(); this.downOnBack = false; }}>
      ${this.closable ? html`<button class="x" title=${t("Schließen")} aria-label=${t("Schließen")} @click=${() => this.close()}>${icon("close", 20)}</button>` : nothing}
      <slot></slot></dialog>`;
  }

  private get dialog() { return this.renderRoot.querySelector("dialog") as HTMLDialogElement | null; }

  updated(ch: Map<string, any>) {
    if (!ch.has("open")) return;
    const d = this.dialog;
    if (!d) return;
    if (this.open && !d.open) {
      this.back = deepActive();
      showModal(d);
      registerModal(d);   // die Leiste „Gespeichert · Rückgängig“ (undobar.ts) erscheint dann im obersten Popup
    } else if (!this.open && d.open) {
      d.close();
      unregisterModal(d);
      this.restoreFocus();
    }
  }

  /** Wird das Popup samt Inhalt entfernt (z. B. Zurück-Taste), bekommt der Auslöser den Fokus zurück. Er bleibt gemerkt:
   *  Vielleicht wird das Popup nur umgehängt, dann holt StayModal es zurück und es schließt erst später. */
  disconnectedCallback() { super.disconnectedCallback(); const d = this.dialog; if (d) unregisterModal(d); const b = this.back; this.restoreFocus(); this.back = b; }
  private stay = new StayModal(this);
  connectedCallback() { super.connectedCallback(); const d = this.renderRoot?.querySelector("dialog"); if (this.open && d?.open) registerModal(d); }

  /** Ohne vorherige Bedienung (Klick, Taste) darf eine Seite Escape nicht abfangen: „cancel“ ist dann nicht abbrechbar und
   *  der Browser schließt das Modal sofort. Solange der Besitzer es offen hält, kommt es hier wieder hoch und er bekommt
   *  erst danach die Bitte zum Schließen – sonst läge es über seiner Rückfrage. */
  private nativeClose = () => {
    if (!this.open) return;
    const d = this.dialog;
    if (d && !d.open) showModal(d);
    this.close();
  };

  private restoreFocus() {
    const b = this.back as HTMLElement | null; this.back = null;
    if (b?.isConnected) b.focus?.();
  }

  // Ohne bubbles: Ein Popup im Popup (Modell-Popup im Admin) darf mit seinem „close“ nicht das äußere schließen.
  // Wer ein Popup öffnet, hängt @close direkt an das lm-popup (frontend/test/popup.test.ts prüft das).
  close() { this.dispatchEvent(new CustomEvent("close")); }
}

/** Das wirklich fokussierte Element, auch in verschachtelten Shadow-DOMs. */
function deepActive(): Element | null {
  let a: Element | null = document.activeElement;
  while (a?.shadowRoot?.activeElement) a = a.shadowRoot.activeElement;
  return a;
}

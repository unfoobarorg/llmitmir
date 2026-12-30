// Popup mit dem Ergebnis der Zugangsprüfung (nach dem Speichern und bei „Jetzt prüfen“).
import { css, html, nothing } from "lit";
import { property } from "lit/decorators.js";
import { StoreElement, base, icon, tokens, safeElement } from "./ui";
import { store } from "./api";
import { t } from "./i18n";
import { outcome, type Level } from "./credresult";
import { addOverlay, type OverlayHandle } from "./overlays";
import { StayModal, showModal } from "./modal";

/**
 * Öffnet das Popup zu einem Zugang. Ohne ``result`` zeigt es „Prüfe …“, bis das neue Ergebnis da ist (Ergebnis des Servers,
 * dessen Zeit nicht ``prevAt`` ist – so zählt ein altes Ergebnis nicht); mit ``result`` zeigt es dieses sofort.
 * Der Rückgabewert ist die Stufe (ok, warn, err, wait), die beim Schließen zu sehen war.
 * Je Zugang gibt es nur ein Fenster: Ist es noch offen, zeigt es das neue Ergebnis, statt dass ein zweites darüber aufgeht.
 */
let shown: { el: CheckResult; done: Promise<Level> }[] = [];
export function showCheckResult(credId: string, name: string, prevAt?: number | null, result?: any): Promise<Level> {
  const old = shown.find(x => x.el.credId === credId && x.el.isConnected);
  if (old) { old.el.prevAt = prevAt ?? null; old.el.result = result ?? null; old.el.requestUpdate(); return old.done; }
  const el = document.createElement("lm-check-result") as CheckResult;
  el.credId = credId; el.credName = name; el.prevAt = prevAt ?? null; el.result = result ?? null;
  el.dark = !!store.data?.__dark;
  document.body.appendChild(el);
  const done = new Promise<Level>(resolve => el.addEventListener("done", (e: any) => {  // Stufe beim Schließen
    shown = shown.filter(x => x.el !== el); resolve(e.detail); el.remove();
  }));
  shown.push({ el, done });
  return done;
}

@safeElement("lm-check-result")
export class CheckResult extends StoreElement {
  @property() credId = ""; @property() credName = ""; @property({ type: Boolean, reflect: true }) dark = false;
  prevAt: number | null = null; result: any = null; private level: Level = "wait";
  // Natives <dialog> im Top-Layer: liegt auch über Popups (Einstellungen, Admin), nicht nur über der Seite
  static styles = [tokens, base, css`
    dialog.mbox { padding: 0; border: 0; background: transparent; color: var(--lm-text); overflow: visible; max-width: calc(100vw - 32px); max-height: calc(100dvh - 32px); }
    dialog.mbox[open] { animation: fadeIn .15s; }
    dialog.mbox::backdrop { background: rgba(0,0,0,.35); }
    .box { max-height: calc(100dvh - 32px); overflow-y: auto; box-sizing: border-box; background: var(--lm-panel); color: var(--lm-text); border-radius: 16px; padding: 20px; width: min(440px, calc(100vw - 32px));
      box-shadow: 0 20px 60px rgba(0,0,0,.3); border-top: 5px solid var(--lm-line); }
    .box.ok { border-top-color: var(--lm-ok); } .box.warn { border-top-color: var(--lm-warn); } .box.err { border-top-color: var(--lm-err); }
    .head { display: flex; align-items: center; gap: 10px; margin-bottom: 4px; }
    .head h2 { margin: 0; font-size: 18px; }
    .ok .head .i { color: var(--lm-ok); } .warn .head .i { color: var(--lm-warn); } .err .head .i { color: var(--lm-err); }
    .name { font-size: 13px; opacity: .7; margin: 0 0 12px; }
    .reason { margin: 0 0 10px; line-height: 1.5; overflow-wrap: anywhere; }
    .next { margin: 0 0 14px; line-height: 1.5; padding: 10px 12px; border-radius: 10px; background: var(--lm-hover); }  /* neutral: weder grün noch rot */
    .err .reason { color: var(--lm-err); font-weight: 600; }  /* rot ist die Fehlermeldung, nicht der nächste Schritt */
    .warn .next { background: rgba(197,138,22,.12); }
  `];
  private finished = false; private openedAt = 0;
  private reg: OverlayHandle | null = null;
  connectedCallback() { super.connectedCallback(); this.reg = addOverlay(() => this.close(true)); }  // Adresswechsel schließt es
  disconnectedCallback() { super.disconnectedCallback(); this.reg?.remove(); this.reg = null; }
  private stay = new StayModal(this);
  private open() { showModal(this.renderRoot.querySelector("dialog")); }
  firstUpdated() {
    this.open(); this.openedAt = Date.now();
    (this.renderRoot.querySelector("button.primary") as HTMLElement | null)?.focus();
  }
  /** Das Fenster geht nur durch „Schließen“, Escape oder Klick daneben zu – nicht von selbst. Schließt es etwas anderes, öffnet es wieder. */
  private reopen() { if (!this.finished) this.open(); }
  private close(force = false) {
    if (this.finished) return;
    // Ein Rest von der vorigen Handlung (Enter im Feld, Klick auf „Bestätigen“) schließt das neue Fenster nicht gleich wieder
    if (!force && Date.now() - this.openedAt < 600) return;
    this.finished = true;
    this.reg?.remove(); this.reg = null;
    this.renderRoot.querySelector("dialog")?.close();
    this.dispatchEvent(new CustomEvent("done", { detail: this.level }));
  }
  willUpdate() { if (store.data?.__dark !== undefined) this.dark = !!store.data.__dark; }  // Hell/Dunkel folgt Home Assistant, auch nach einem Neuladen
  render() {
    const c = (store.data?.credentials || []).find((x: any) => x.id === this.credId);
    const fresh = this.result || (c?.check && c.check.at !== this.prevAt ? c.check : null);
    const o = outcome(fresh, c?.expiry);
    this.level = o.level;
    const name = c?.name || this.credName;
    return html`<dialog class="mbox" aria-label=${o.title} @cancel=${(e: Event) => { e.preventDefault(); this.close(); }} @close=${() => this.reopen()}
      @click=${(e: Event) => e.target === e.currentTarget && this.close()}>
      <div class="box ${o.level}">
        <div class="head"><span class="i">${o.level === "wait" ? html`<lm-spark size="22"></lm-spark>` : icon(o.level === "ok" ? "check" : "alert", 24)}</span><h2>${o.title}</h2></div>
        <p class="name">${name}</p>
        <p class="reason">${o.reason}</p>
        ${o.next ? html`<p class="next">${o.next}</p>` : nothing}
        <div class="row" style="justify-content:flex-end"><button class="btn primary" @click=${() => this.close()}>${t("Schließen")}</button></div>
      </div></dialog>`;
  }
}

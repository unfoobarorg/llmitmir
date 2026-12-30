// Allgemeiner Auswahl-Dialog: Liste mit Suche, Mehrfachauswahl, seitenweises Laden, Fehler- und Leer-Zustand, Speichern.
// Er kennt keine Anbieter: Der Aufrufer liefert `load` (eine Seite) und `save` (die Auswahl) – GitLab-Projekte machen es
// in gitlabpick.ts so, spätere Konnektor-Vorlagen können dasselbe tun. Die Matrix-Raumauswahl (matrix.ts) speichert dagegen
// bei jedem Antippen sofort und bleibt vorerst bei ihrem eigenen Dialog.
// Das Fenster hängt an `document.body`: Es schließt mit seinem Besitzer und bei jedem Adresswechsel (overlays.ts) und
// öffnet nur einmal gleichzeitig.
import { css, html, nothing } from "lit";
import { property, state } from "lit/decorators.js";
import { StoreElement, base, icon, safeElement, tokens } from "./ui";
import { store } from "./api";
import { t, tb } from "./i18n";
import { addOverlay, type OverlayHandle } from "./overlays";
import { StayModal, showModal } from "./modal";
import { appendUnique, changed, loadView, outsideList, searchTerm, toSelection, toggled, type PickItem, type PickPage, type Selection } from "./picklogic";

export interface PickConfig {
  title: string;
  /** Eine Seite laden (page ab 1, q = Suche). Wirft bei Fehlern; die Meldung steht im Dialog. */
  load: (page: number, q: string) => Promise<PickPage>;
  /** Schon gewählte Elemente. */
  selected: PickItem[];
  /** Speichert die neue Auswahl. Wirft bei Fehlern; der Dialog bleibt dann offen. */
  save: (items: PickItem[]) => Promise<void>;
  /** Wer den Dialog öffnet: Verschwindet er (Karte entfernt, Popup zu), schließt der Dialog mit. */
  owner?: unknown;
  /** Erklärung unter der Liste (z. B. was „nichts gewählt“ bedeutet). */
  hint?: string;
  /** Text bei leerer Liste ohne Suche bzw. mit Suche. */
  emptyText?: string;
  emptySearchText?: string;
  searchPlaceholder?: string;
}

let open: { el: PickDialog; done: Promise<boolean> } | null = null;

/** Öffnet den Dialog. Das Ergebnis ist true, wenn gespeichert wurde. Ein zweiter Aufruf liefert den offenen Dialog. */
export function openPickDialog(cfg: PickConfig): Promise<boolean> {
  if (open?.el.isConnected) return open.done;
  const el = document.createElement("lm-pick-dialog") as PickDialog;
  el.cfg = cfg; el.owner = cfg.owner ?? null; el.dark = !!store.data?.__dark;
  document.body.appendChild(el);
  const done = new Promise<boolean>(resolve => el.addEventListener("done", (e: Event) => {
    el.remove(); if (open?.el === el) open = null; resolve(!!(e as CustomEvent).detail);
  }));
  open = { el, done };
  return done;
}

@safeElement("lm-pick-dialog")
export class PickDialog extends StoreElement {
  cfg!: PickConfig;
  owner: unknown = null;
  @property({ type: Boolean, reflect: true }) dark = false;
  @state() private items: PickItem[] = [];
  @state() private next: number | null = null;
  @state() private sel: Selection = new Map();
  @state() private q = "";
  @state() private busy = false;
  @state() private error = "";
  @state() private saving = false;
  private start: Selection = new Map();
  private ticket = 0;
  private timer: ReturnType<typeof setTimeout> | undefined;
  private closed = false;
  private begun = false;
  private reg: OverlayHandle | null = null;
  static styles = [tokens, base, css`
    dialog { padding: 0; border: 0; background: transparent; color: var(--lm-text); max-width: calc(100vw - 24px); max-height: calc(100dvh - 24px); overflow: visible; }
    dialog::backdrop { background: rgba(0,0,0,.45); }
    .box { width: min(520px, calc(100vw - 24px)); height: min(640px, calc(100dvh - 48px)); display: grid; grid-template-rows: auto auto minmax(0, 1fr) auto;
      background: var(--lm-panel); border: 1px solid var(--lm-line); border-radius: 14px; box-shadow: var(--lm-shadow); overflow: hidden; }
    .head { display: flex; align-items: center; padding: 14px 8px 8px 16px; gap: 8px; }
    .head h2 { margin: 0; font-size: 15px; font-weight: 500; flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .find { padding: 4px 16px 8px; }
    .find input { width: 100%; box-sizing: border-box; }
    .scroll { overflow: auto; min-height: 0; padding: 0 8px 8px; }
    .row { display: grid; grid-template-columns: auto minmax(0, 1fr); align-items: center; gap: 12px; min-height: 48px; padding: 4px 8px; border-radius: 8px;
      cursor: pointer; color: var(--lm-text); }
    .row:hover { background: var(--lm-hover); }
    .row input { width: auto; margin: 0; }
    .row .n { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 13.5px; }
    .row .s { color: var(--lm-faint); font-size: 12px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .lab { color: var(--lm-faint); font-size: 12.5px; padding: 8px 8px 2px; }
    .state { display: flex; gap: 8px; align-items: center; padding: 16px 8px; color: var(--lm-muted); font-size: 13.5px; }
    .state.err { color: var(--lm-err); }
    .more { display: flex; justify-content: center; padding: 8px; }
    .foot { display: flex; align-items: center; gap: 8px; padding: 10px 16px; border-top: 1px solid var(--lm-line); }
    .foot .info { flex: 1; min-width: 0; color: var(--lm-muted); font-size: 12.5px; }`];

  connectedCallback() {
    super.connectedCallback();
    this.reg = addOverlay(() => this.close(false), this.owner);
    // nur beim ersten Mal: Wird das Fenster umgehängt (modal.ts), bleibt die getroffene Auswahl; die Liste lädt neu
    if (!this.begun) { this.begun = true; this.sel = toSelection(this.cfg.selected); this.start = toSelection(this.cfg.selected); }
    void this.fetch(1, true);
  }
  disconnectedCallback() { super.disconnectedCallback(); this.reg?.remove(); this.reg = null; clearTimeout(this.timer); this.ticket++; }
  private stay = new StayModal(this);
  firstUpdated() { showModal(this.renderRoot.querySelector("dialog")); }
  willUpdate() { if (store.data?.__dark !== undefined) this.dark = !!store.data.__dark; }

  private close(saved: boolean) {
    if (this.closed) return;
    this.closed = true;
    this.reg?.remove(); this.reg = null; this.ticket++;
    this.renderRoot.querySelector("dialog")?.close();
    this.dispatchEvent(new CustomEvent("done", { detail: saved }));
  }

  /** Eine Seite holen. Antworten veralteter Anfragen (schnelles Tippen, Schließen) werden verworfen. */
  private async fetch(page: number, fresh: boolean) {
    const ticket = ++this.ticket;
    this.busy = true; this.error = "";
    if (fresh) { this.items = []; this.next = null; }
    try {
      const r = await this.cfg.load(page, searchTerm(this.q));
      if (ticket !== this.ticket) return;
      this.items = fresh ? r.items : appendUnique(this.items, r.items); this.next = r.next;
    } catch (e: any) {
      if (ticket !== this.ticket) return;
      this.error = tb(String(e?.message || e));
    }
    if (ticket === this.ticket) this.busy = false;
  }
  private onSearch(v: string) {
    this.q = v; clearTimeout(this.timer);
    this.timer = setTimeout(() => void this.fetch(1, true), 350);
  }
  private async save() {
    this.saving = true; this.error = "";
    try { await this.cfg.save([...this.sel.values()]); this.close(true); }
    catch (e: any) { this.error = tb(String(e?.message || e)); }
    this.saving = false;
  }

  private row(i: PickItem) {
    return html`<label class="row"><input type="checkbox" .checked=${this.sel.has(i.key)} @change=${() => (this.sel = toggled(this.sel, i))}>
      <span style="min-width:0"><div class="n">${i.name}</div>${i.sub ? html`<div class="s">${i.sub}</div>` : nothing}</span></label>`;
  }

  private list() {
    const view = loadView({ busy: this.busy, error: this.error, count: this.items.length });
    const outside = outsideList(this.sel, this.items);
    const head = outside.length && !searchTerm(this.q) ? html`<div class="lab">${t("Gewählt, noch nicht geladen")}</div>${outside.map(i => this.row(i))}` : outside.length
      ? html`<div class="lab">${t("Gewählt, nicht in dieser Suche")}</div>${outside.map(i => this.row(i))}` : nothing;
    if (view === "loading") return html`${head}<div class="state"><lm-spark size="16"></lm-spark>${t("Lade …")}</div>`;
    if (view === "error") return html`${head}<div class="state err">${icon("alert", 16)}<span>${this.error}</span></div>
      <div class="more"><button class="btn" @click=${() => void this.fetch(1, true)}>${icon("retry", 14)} ${t("Erneut versuchen")}</button></div>`;
    if (view === "empty") return html`${head}<div class="state">${searchTerm(this.q) ? this.cfg.emptySearchText || t("Nichts gefunden.") : this.cfg.emptyText || t("Die Liste ist leer.")}</div>`;
    return html`${head}${outside.length ? html`<div class="lab">${t("Liste")}</div>` : nothing}${this.items.map(i => this.row(i))}
      ${this.error ? html`<div class="state err">${icon("alert", 16)}<span>${this.error}</span></div>` : nothing}
      ${this.next ? html`<div class="more"><button class="btn" ?disabled=${this.busy} @click=${() => void this.fetch(this.next!, false)}>
        ${this.busy ? html`<lm-spark size="14"></lm-spark>` : nothing} ${this.busy ? t("Lade …") : t("Mehr laden")}</button></div>` : nothing}`;
  }

  render() {
    const dirty = changed(this.start, this.sel);
    return html`<dialog aria-label=${this.cfg.title} @cancel=${(e: Event) => { e.preventDefault(); this.close(false); }} @close=${() => this.close(false)}
        @click=${(e: Event) => e.target === e.currentTarget && this.close(false)}>
      <div class="box">
        <div class="head"><h2>${this.cfg.title}</h2>
          <button class="iconbtn" title=${t("Schließen")} aria-label=${t("Schließen")} @click=${() => this.close(false)}>${icon("close", 18)}</button></div>
        <div class="find"><input type="search" autocomplete="off" placeholder=${this.cfg.searchPlaceholder || t("Suchen …")} aria-label=${t("Suchen")}
          .value=${this.q} @input=${(e: any) => this.onSearch(e.target.value)}></div>
        <div class="scroll">${this.list()}</div>
        <div class="foot"><span class="info">${this.sel.size ? t("{n} gewählt", { n: this.sel.size }) : this.cfg.hint || ""}</span>
          <button class="btn ghost" @click=${() => this.close(false)}>${t("Abbrechen")}</button>
          <button class="btn primary" ?disabled=${this.saving || !dirty} @click=${() => void this.save()}>${this.saving ? t("Speichere …") : t("Speichern")}</button></div>
      </div></dialog>`;
  }
}

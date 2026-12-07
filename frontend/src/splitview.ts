// Split-Screen am Chat: rechts ein Seitenbereich mit Reitern, links bleibt der Chat. Nur in der Expertenansicht.
//
// Erweiterungspunkt für weitere Pakete (Code: Umgebung, Dateien, Editor; Artifacts): einen Reiter mit
// registerSideTab() anmelden. Öffnen lässt sich ein Reiter von überall mit openSide(reiter, ziel) oder mit dem
// Ereignis „lm-open-side“ ({ tab, target }, bubbles + composed), z. B. eine Datei aus dem Chat im Editor.
// Breite, offen/zu und aufgeklappte Abschnitte gelten je Gerät für alle Chats (localStorage).
//
// Die Fläche ist bewusst kein Popup (lm-popup ist modal): Chat und Seitenbereich bleiben gleichzeitig bedienbar.
// Unter 870 px oder bei zu wenig Platz liegt der Bereich als Vollbild über dem Chat, mit ✕ und Escape.
import { LitElement, css, html, nothing } from "lit";
import { property, state } from "lit/decorators.js";
import { base, icon, safeElement } from "./ui";
import { t } from "./i18n";
import { isSimple } from "./api";
import { clampWidth, isSideShortcut, keyWidth, layoutMode, parseState, sideKind, START_WIDTH, MIN_WIDTH,
  type SideState } from "./splitlogic";

export interface SideTab {
  id: string;
  icon: string;
  label: () => string;
  /** Reihenfolge der Icons (kleiner = weiter links). */
  order: number;
  /** Für welche Chats es den Reiter gibt (z. B. nur Code-Chats). */
  when: (chat: any) => boolean;
  /** Inhalt; `target` ist das Ziel des letzten openSide() für diesen Reiter (oder null). */
  render: (chat: any, ctx: { target: any; overlay: boolean }) => unknown;
}

const TABS: SideTab[] = [];
const LS = "llmitmir.side";

/** Reiter anmelden (ein zweites Mal mit derselben ID ersetzt ihn). */
export function registerSideTab(tab: SideTab) {
  const i = TABS.findIndex(x => x.id === tab.id);
  if (i >= 0) TABS.splice(i, 1);
  TABS.push(tab);
  TABS.sort((a, b) => a.order - b.order);
  side.changed();
}

/** Reiter für diesen Chat – in der einfachen Ansicht keine. */
export function sideTabs(chat: any): SideTab[] {
  return !chat || isSimple() ? [] : TABS.filter(x => x.when(chat));
}

/** Gemeinsamer Zustand des Seitenbereichs (je Gerät). */
class SideStore extends EventTarget {
  st: SideState = (() => { try { return parseState(localStorage.getItem(LS)); } catch { return parseState(null); } })();
  /** Ziel je Reiter aus openSide(), mit Zähler, damit dasselbe Ziel zweimal hintereinander wirkt. */
  targets: Record<string, { value: any; seq: number }> = {};
  private seq = 0;

  changed() { this.dispatchEvent(new Event("change")); }
  private save() { try { localStorage.setItem(LS, JSON.stringify(this.st)); } catch { /* storage blocked */ } }

  /** Vollbild über dem Chat (iPhone, schmales Fenster): „offen“ gilt dann nur für diesen Chat und wird nicht
   *  gespeichert – sonst läge die Rail beim nächsten Öffnen eines Chats gleich über ihm. */
  overlay = false;
  private overlayChat = "";

  setOverlay(v: boolean) { if (v !== this.overlay) { this.overlay = v; this.overlayChat = ""; this.changed(); } }
  isOpen(chat: any): boolean {
    if (!chat || !sideTabs(chat).length) return false;
    return this.overlay ? this.overlayChat === chat.id : this.st.open[sideKind(chat)];
  }
  tab(chat: any): SideTab | null {
    const tabs = sideTabs(chat);
    return tabs.find(x => x.id === this.st.tab) || tabs[0] || null;
  }
  /** Icon in der Kopfzeile: offenen Reiter schließen, sonst diesen Reiter öffnen. */
  toggle(chat: any, id?: string) {
    const cur = this.tab(chat);
    if (this.isOpen(chat) && (!id || cur?.id === id)) this.close(chat);
    else this.open(chat, id || cur?.id || "rail");
  }
  open(chat: any, id: string, target?: any) {
    if (this.overlay) this.overlayChat = chat.id;
    else this.st.open[sideKind(chat)] = true;
    if (sideTabs(chat).some(x => x.id === id)) this.st.tab = id;
    if (target !== undefined) this.targets[id] = { value: target, seq: ++this.seq };
    this.save(); this.changed();
  }
  close(chat: any) {
    if (this.overlay) this.overlayChat = "";
    else this.st.open[sideKind(chat)] = false;
    this.save(); this.changed();
  }
  setWidth(w: number, persist = true) { this.st.width = w; if (persist) this.save(); this.changed(); }
  sectionOpen(key: string): boolean { return this.st.sections.includes(key); }
  setSection(key: string, open: boolean) {
    const s = new Set(this.st.sections);
    if (open) s.add(key); else s.delete(key);
    this.st.sections = [...s];
    this.save(); this.changed();
  }
}

export const side = new SideStore();

/** Einen Reiter öffnen, von überall (auch ohne Zugriff auf den Chat): über das Ereignis „lm-open-side“. */
export function openSide(tab: string, target?: any, from: EventTarget = window) {
  from.dispatchEvent(new CustomEvent("lm-open-side", { detail: { tab, target }, bubbles: true, composed: true }));
}

/** Icons oben rechts in der Chat-Kopfzeile: je Reiter eines (bei geschlossenem Bereich nur der erste); ein zweiter
 *  Klick schließt. */
@safeElement("lm-side-buttons")
export class SideButtons extends LitElement {
  @property({ attribute: false }) chat: any = null;
  private _on = () => this.requestUpdate();
  static styles = [base, css`:host { display: contents; }`];
  connectedCallback() { super.connectedCallback(); side.addEventListener("change", this._on); }
  disconnectedCallback() { super.disconnectedCallback(); side.removeEventListener("change", this._on); }
  render() {
    const tabs = sideTabs(this.chat);
    if (!tabs.length) return nothing;
    const open = side.isOpen(this.chat), cur = side.tab(this.chat)?.id;
    // Zu: nur der erste Reiter (Session) öffnet den Bereich; Umgebung, Dateien, Editor erst bei offenem Bereich
    return (open ? tabs : tabs.slice(0, 1)).map(x => html`<button class="iconbtn ${open && cur === x.id ? "on" : ""}" title=${`${x.label()} (${t("Strg+.")})`}
      aria-label=${x.label()} aria-pressed=${open && cur === x.id ? "true" : "false"}
      @click=${() => side.toggle(this.chat, x.id)}>${icon(x.icon)}</button>`);
  }
}

/** Der Seitenbereich selbst: Griff zum Ziehen und Inhalt des offenen Reiters. Gehört in den Flex-Host des Chats. */
@safeElement("lm-split-side")
export class SplitSide extends LitElement {
  @property({ attribute: false }) chat: any = null;
  @property({ type: Boolean }) narrow = false;
  @state() private total = 0;          // Breite von Chat + Seitenbereich
  @state() private dragging = false;
  private ro?: ResizeObserver;
  private host?: Element;
  private drag: { x: number; w: number } | null = null;
  private _on = () => this.requestUpdate();
  private _onOpen = (e: Event) => {
    const d = (e as CustomEvent).detail || {};
    if (this.chat && d.tab) side.open(this.chat, d.tab, d.target);
  };
  private _onKey = (e: KeyboardEvent) => {
    if (!this.chat || !sideTabs(this.chat).length) return;
    if (isSideShortcut(e)) { e.preventDefault(); side.toggle(this.chat); return; }
    // Escape nur, wenn der Fokus im Vollbild-Bereich liegt (sonst gehört es z. B. einem Popup darüber)
    if (e.key === "Escape" && this.overlay && side.isOpen(this.chat) && e.composedPath().includes(this)) {
      side.close(this.chat);
    }
  };

  static styles = [base, css`
    :host { display: none; }
    :host([shown]) { display: flex; flex: none; min-width: 0; height: 100%; }
    :host([shown][overlay]) { position: fixed; inset: 0; z-index: 20; background: var(--lm-bg);
      padding-top: var(--safe-area-inset-top, env(safe-area-inset-top, 0px));
      padding-bottom: var(--safe-area-inset-bottom, env(safe-area-inset-bottom, 0px)); animation: fadeIn .15s; }
    .grip { width: 9px; margin-right: -5px; position: relative; z-index: 2; cursor: col-resize; flex: none; touch-action: none; outline: none; }
    .grip::after { content: ""; position: absolute; top: 0; bottom: 0; left: 4px; width: 1px; background: var(--lm-line); transition: background .12s, width .12s; }
    .grip:hover::after, .grip:focus-visible::after, .grip.on::after { background: var(--lm-accent); width: 2px; left: 3px; }
    .panel { display: flex; flex-direction: column; min-width: 0; height: 100%; background: var(--lm-bg); }
    :host([overlay]) .panel { width: 100% !important; }
    .head { display: flex; align-items: center; gap: 4px; padding: 8px 8px 6px 14px; min-height: 52px; }
    .head b { font-size: 14px; font-weight: 600; }
    .body { flex: 1; min-height: 0; overflow-y: auto; overscroll-behavior: contain; }
    .dragging { user-select: none; }
  `];

  connectedCallback() {
    super.connectedCallback();
    side.addEventListener("change", this._on);
    window.addEventListener("lm-open-side", this._onOpen);
    window.addEventListener("keydown", this._onKey);
    const root = this.getRootNode() as ShadowRoot;
    this.host = root?.host || this.parentElement || undefined;
    if (this.host && "ResizeObserver" in window) {
      this.ro = new ResizeObserver(es => { this.total = Math.round(es[0]?.contentRect.width || 0); });
      this.ro.observe(this.host);
    }
  }
  disconnectedCallback() {
    super.disconnectedCallback();
    side.removeEventListener("change", this._on);
    window.removeEventListener("lm-open-side", this._onOpen);
    window.removeEventListener("keydown", this._onKey);
    this.ro?.disconnect(); this.ro = undefined;
    this.endDrag();
  }

  private get overlay(): boolean { return layoutMode(this.total || window.innerWidth, this.narrow) === "overlay"; }
  private get width(): number { return clampWidth(side.st.width, this.total || window.innerWidth); }

  willUpdate() { side.setOverlay(this.overlay); }

  updated() {
    const shown = !!this.chat && side.isOpen(this.chat);
    this.toggleAttribute("shown", shown);
    this.toggleAttribute("overlay", shown && this.overlay);
  }

  private startDrag(e: PointerEvent) {
    if (e.button !== 0) return;
    e.preventDefault();
    (e.currentTarget as HTMLElement).setPointerCapture?.(e.pointerId);
    this.drag = { x: e.clientX, w: this.width };
    this.dragging = true;
  }
  private moveDrag(e: PointerEvent) {
    if (!this.drag) return;
    side.setWidth(clampWidth(this.drag.w + (this.drag.x - e.clientX), this.total), false);
  }
  private endDrag() {
    if (!this.drag) return;
    this.drag = null; this.dragging = false;
    side.setWidth(this.width);
  }
  private gripKey(e: KeyboardEvent) {
    const w = keyWidth(e.key, this.width, this.total);
    if (w === null) return;
    e.preventDefault();
    side.setWidth(w);
  }

  render() {
    const chat = this.chat;
    if (!chat || !side.isOpen(chat)) return nothing;
    const tab = side.tab(chat);
    if (!tab) return nothing;
    const tabs = sideTabs(chat);
    const overlay = this.overlay, w = this.width;
    const target = side.targets[tab.id] || null;
    return html`
      ${overlay ? nothing : html`<div class="grip ${this.dragging ? "on" : ""}" role="separator" aria-orientation="vertical"
        tabindex="0" aria-label=${t("Breite des Seitenbereichs")} aria-valuemin=${MIN_WIDTH} aria-valuemax=${clampWidth(Number.MAX_SAFE_INTEGER, this.total)}
        aria-valuenow=${w} title=${t("Ziehen ändert die Breite, Doppelklick setzt sie zurück")}
        @pointerdown=${this.startDrag} @pointermove=${this.moveDrag} @pointerup=${this.endDrag} @pointercancel=${this.endDrag}
        @dblclick=${() => side.setWidth(clampWidth(START_WIDTH, this.total))} @keydown=${this.gripKey}></div>`}
      <section class="panel ${this.dragging ? "dragging" : ""}" style="width:${w}px" aria-label=${tab.label()}>
        <div class="head"><b class="grow ellipsis">${tab.label()}</b>
          ${tabs.length > 1 ? tabs.map(x => html`<button class="iconbtn ${x.id === tab.id ? "on" : ""}" title=${x.label()} aria-label=${x.label()}
            @click=${() => side.open(chat, x.id)}>${icon(x.icon, 18)}</button>`) : nothing}
          <button class="iconbtn" title=${t("Schließen")} aria-label=${t("Schließen")} @click=${() => side.close(chat)}>${icon("close", 18)}</button></div>
        <div class="body">${tab.render(chat, { target, overlay })}</div>
      </section>`;
  }
}

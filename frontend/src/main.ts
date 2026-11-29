// LLMitMir panel root: layout, sidebar, routing, event subscription.
import { LitElement, css, html, nothing } from "lit";
import { property, state } from "lit/decorators.js";
import { Api, store, navigate, isSimple, codeVisible, hassBus, permHere } from "./api";
import { tokens, base, icon, fmtTime, menuItemStyles, confirmDialog, safeElement } from "./ui";
import { setLang, t, tb } from "./i18n";
import "./composer";
import "./chat";
import "./pages";
import "./pages2";
import "./pages3";
import "./settings";
import "./admin";
import "./monitoring";
import "./connectors";
import "./plugins";
import "./voice";
import "./popup";
import { secretDraftIn } from "./secretfield";
import { INITIAL, closeAction, isPopupPath, nextPopupState, splitPath, type PopupState } from "./popuproute";
import { searchKeyLabel } from "./search";
import { isSearchShortcut } from "./searchquery";
import { COLORS, colorCss, colorDot, colorLabel, colorTokens } from "./colors";
import { projectOpen, toggleProject as foldProject } from "./fold";

const LS = "llmitmir.sidebar";

@safeElement("llmitmir-panel")
export class LLMitMirPanel extends LitElement {
  @property({ attribute: false }) hass: any;
  @property({ type: Boolean }) narrow = false;
  @property({ attribute: false }) route: any;
  @property({ attribute: false }) panel: any;
  @property({ type: Boolean, reflect: true }) dark = false;
  @state() private access: any = null;
  @state() private drawer = false;
  @state() private later = "";     // Hinweis auf diese neue Version wurde auf später verschoben
  @state() private collapsed = false;
  @state() private small = false;
  @state() private searchOpen = false;   // globale Suche (search.ts)
  /** Einstellungen und Admin als Popup (popuproute.ts): Seite dahinter und offenes Popup. */
  @state() private pop: PopupState = INITIAL;
  private routeSeen = false;
  private popAsking = false;     // Rückfrage „verwerfen?“ ist offen
  private popLeaving = false;    // Schließen ist entschieden: der nächste Adresswechsel fragt nicht noch einmal
  private popTarget = "";        // Ziel, das wegen ungespeicherter Änderungen erst nach der Rückfrage angesteuert wird
  private unsub?: () => Promise<void>;
  private subbing?: Promise<void>;
  private subGen = 0;
  private readyOn?: any;
  private inited = false;
  private initing = false;
  private _onChange = () => this.requestUpdate();
  private _mq = matchMedia("(max-width: 870px)");
  private _onMq = () => { this.small = this._mq.matches; };
  private _onLoc = () => { this.drawer = false; this.requestUpdate(); };
  /** Strg+K / ⌘K öffnet und schließt die Suche – auch aus dem Eingabefeld eines Chats heraus. */
  private _onKey = (e: KeyboardEvent) => {
    if (!isSearchShortcut(e) || !this.access?.allowed || !store.data || !this.getClientRects().length) return;
    e.preventDefault(); e.stopPropagation();
    this.openSearch(!this.searchOpen);
  };
  private openSearch(open = true) { this.searchOpen = open; if (open) this.drawer = false; }
  private _onAdmin = async () => { if (!this.access?.allowed) { this.inited = false; this.access = null; await this.init(); } };

  static styles = [tokens, colorTokens, base, colorCss, menuItemStyles, css`
    /* Der Bildschirmrand (Statusleiste, Notch, Home-Indikator) gehört dem Panel: Home Assistant
       polstert eigene Panels seit 2026.8 nicht mehr, wenn sie ihn selbst freihalten
       (handle_safe_area). Sonst wäre die Seite höher als der Bildschirm und die oberste Zeile
       würde beim Scrollen halb aus dem Bild rutschen. */
    :host { display: block; box-sizing: border-box; height: 100vh; height: 100dvh; background: var(--lm-bg); position: relative; overflow: hidden;
      padding-top: var(--safe-area-inset-top, env(safe-area-inset-top, 0px));
      padding-bottom: var(--safe-area-inset-bottom, env(safe-area-inset-bottom, 0px));
      padding-left: var(--safe-area-content-inset-left, var(--safe-area-inset-left, env(safe-area-inset-left, 0px)));
      padding-right: var(--safe-area-content-inset-right, var(--safe-area-inset-right, env(safe-area-inset-right, 0px))); }
    .app { display: flex; height: 100%; }
    nav { width: 272px; flex: none; background: var(--lm-side); border-right: 1px solid var(--lm-line); display: flex; flex-direction: column;
      height: 100%; transition: width .22s ease, transform .25s ease; overflow: hidden; }
    nav.col { width: 60px; }
    .brand { display: flex; align-items: center; gap: 8px; padding: 12px 10px 8px 14px; min-height: 56px; }
    .brand b { font-family: var(--lm-head); font-size: 18px; font-weight: 700; letter-spacing: -.02em; white-space: nowrap; }
    .nv { display: grid; gap: 2px; padding: 4px 8px; }
    .ni { display: flex; align-items: center; gap: 11px; padding: 8px 10px; border-radius: 10px; cursor: pointer; color: var(--lm-text);
      font-size: 14px; border: 0; background: none; width: 100%; text-align: left; white-space: nowrap; min-height: 38px; transition: background .12s; }
    .ni:hover { background: var(--lm-hover); }
    .ni.on { background: color-mix(in srgb, var(--lm-text) 9%, transparent); font-weight: 550; }
    .ni.new { color: var(--lm-accent); font-weight: 560; }
    .ni.new .plus { display: grid; place-items: center; width: 24px; height: 24px; border-radius: 50%; background: var(--lm-accent); color: var(--lm-on-accent); margin: -2px; }
    .ni .kbd { margin-left: auto; font-size: 11px; color: var(--lm-faint); border: 1px solid var(--lm-line); border-radius: 6px; padding: 0 5px; }
    .ni .badge { margin-left: auto; font-size: 11px; background: var(--lm-accent-soft); color: var(--lm-accent); border-radius: 999px; padding: 1px 7px; }
    .recents { flex: 1; overflow-y: auto; padding: 6px 8px; min-height: 0; }
    .rh { font-size: 11.5px; color: var(--lm-faint); padding: 12px 10px 4px; font-weight: 550; }
    .rc { display: flex; align-items: center; gap: 6px; padding: 6px 4px 6px 10px; border-radius: 9px; cursor: pointer; font-size: 13.5px; color: var(--lm-text); }
    .rc .unread { font-weight: 600; }
    .rc .dot { width: 7px; height: 7px; border-radius: 50%; background: var(--lm-accent); flex: none; margin-right: 2px; }
    .rc .dot.warn { background: var(--lm-warn); }
    /* Teilaufgaben: eingerückt unter ihrem Hauptchat, mit eigenem Symbol und Status-Punkt */
    .subs { display: grid; }
    .rc.sub { padding-left: 26px; font-size: 13px; }
    .subs.l2 .rc.sub { padding-left: 44px; }
    .rc .subt { width: 24px; height: 24px; flex: none; color: var(--lm-muted); }
    .rc .sdot { width: 7px; height: 7px; border-radius: 50%; flex: none; margin-right: 2px; background: var(--lm-faint); }
    .rc .sdot.laeuft { background: var(--lm-accent); animation: pulse 1.4s ease-in-out infinite; }
    .rc .sdot.wartet, .rc .sdot.grenze { background: var(--lm-warn); }
    .rc .sdot.fertig { background: var(--lm-ok); }
    .rc .sdot.fehler { background: var(--lm-err); }
    @keyframes pulse { 50% { opacity: .35; } }
    @media (prefers-reduced-motion: reduce) { .rc .sdot.laeuft { animation: none; } }
    .rc:hover { background: var(--lm-hover); }
    .rc.on { background: color-mix(in srgb, var(--lm-text) 9%, transparent); }
    .rc .more { opacity: 0; } .rc:hover .more, .rc.on .more { opacity: 1; }
    .rc .more .iconbtn { width: 28px; height: 28px; }
    .pj { display: flex; align-items: center; gap: 2px; padding: 2px 6px 2px 0; border-radius: 9px; font-size: 13.5px; cursor: pointer; }
    .pj:hover { background: var(--lm-hover); } .pj.on { background: color-mix(in srgb, var(--lm-text) 9%, transparent); }
    .pj .chev { width: 26px; height: 26px; flex: none; } .pj .grow { display: flex; align-items: center; gap: 6px; padding: 5px 0; }
    .pjc { margin-left: 13px; padding-left: 8px; border-left: 1px solid var(--lm-line); }
    .pjc .rc { padding-left: 8px; }
    .more-all { color: var(--lm-muted); font-size: 12.5px; }
    .selstart { padding: 2px 8px 4px; }
    .selstart .btn { width: 100%; justify-content: center; font-size: 12.5px; min-height: 32px; color: var(--lm-muted); }
    .selbar { position: sticky; top: -6px; z-index: 3; display: flex; align-items: center; gap: 4px; margin: -6px -8px 6px;
      padding: 6px 8px; background: var(--lm-side); border-bottom: 1px solid var(--lm-line); }
    .selbar .btn { min-height: 30px; padding: 4px 9px; font-size: 12.5px; }
    .rc.sel { padding-left: 8px; }
    .box { width: 18px; height: 18px; flex: none; border-radius: 5px; border: 1.5px solid var(--lm-line); display: grid;
      place-items: center; color: var(--lm-on-accent); }
    .box.on { background: var(--lm-accent); border-color: var(--lm-accent); }
    .foot { border-top: 1px solid var(--lm-line); padding: 8px; display: flex; align-items: center; gap: 6px; }
    .ver { position: absolute; left: 12px; bottom: 6px; z-index: 1; font-size: 11px; line-height: 1.2; color: var(--lm-faint);
      font-variant-numeric: tabular-nums; pointer-events: none; user-select: none; }
    .avatar { width: 32px; height: 32px; border-radius: 50%; background: var(--lm-text); color: var(--lm-bg); display: grid; place-items: center;
      font-weight: 600; font-size: 13px; flex: none; }
    main { flex: 1; min-width: 0; height: 100%; display: flex; flex-direction: column; position: relative; overflow: hidden; }
    .view { overflow-x: hidden; }
    .topbar { display: flex; align-items: center; gap: 4px; padding: 6px 8px; min-height: 52px; }
    .maint { display: flex; gap: 8px; align-items: center; padding: 8px 14px; font-size: 13.5px; background: color-mix(in srgb, var(--lm-warn, #c58a16) 16%, var(--lm-panel)); border-bottom: 1px solid var(--lm-line); }
    .view { flex: 1; min-height: 0; }
    .backdrop { position: absolute; inset: 0; background: rgba(0,0,0,.35); z-index: 15; animation: fadeIn .15s; }
    .small nav { position: absolute; z-index: 16; left: 0; top: 0; bottom: 0; transform: translateX(-100%); width: min(300px, 86vw); box-shadow: 10px 0 40px rgba(0,0,0,.18); }
    .small nav.open { transform: none; }
    .toast { position: absolute; left: 50%; bottom: 22px; transform: translateX(-50%); background: var(--lm-text); color: var(--lm-bg);
      padding: 10px 16px; border-radius: 12px; font-size: 14px; z-index: 50; box-shadow: 0 10px 30px rgba(0,0,0,.25); animation: fadeIn .2s; max-width: 90vw; }
    .update { position: absolute; left: 50%; top: 10px; transform: translateX(-50%); z-index: 60; width: min(560px, calc(100% - 20px));
      background: var(--lm-raise); color: var(--lm-text); border: 1px solid var(--lm-accent); border-radius: 14px; padding: 10px 12px;
      display: flex; gap: 8px; align-items: center; flex-wrap: wrap; font-size: 14px; box-shadow: 0 10px 30px rgba(0,0,0,.25); animation: fadeIn .2s; }
    .update span { flex: 1 1 100%; }
    .update .btn.primary { margin-left: auto; }
    /* Einstellungen und Admin im Popup: der Inhalt füllt das Fenster und scrollt selbst */
    lm-popup > .inpop { flex: 1; min-height: 0; height: auto; }
    .deny { display: grid; place-items: center; height: 100%; text-align: center; padding: 24px; }
    .deny .card { max-width: 440px; }
    /* Chats per Ziehen in ein Projekt verschieben */
    .rc { touch-action: pan-y; -webkit-touch-callout: none; }   /* langes Halten öffnet unsere Auswahl, nicht das System-Menü */
    .rc.drag { opacity: .45; }
    nav.dragging { user-select: none; -webkit-user-select: none; cursor: grabbing; }
    nav.dragging .rc, nav.dragging .pj { cursor: grabbing; }
    nav.dragging .pj { outline: 1px dashed var(--lm-line); outline-offset: -1px; }   /* mögliche Ziele sind sichtbar */
    .pj.drop, .rc.drop, .pjc.drop { background: var(--lm-accent-soft); outline: 1.5px dashed var(--lm-accent); outline-offset: -1.5px; }
    .pjc.drop { border-radius: 9px; }
    .rn { flex: 1; min-width: 0; font: inherit; color: var(--lm-text); background: var(--lm-bg); border: 1.5px solid var(--lm-accent);
      border-radius: 7px; padding: 3px 7px; margin: -3px 0; outline: none; }
    .rc.dropzone { color: var(--lm-muted); border: 1px dashed var(--lm-line); margin: 2px 0 6px; }
    .rc.dropzone.drop { color: var(--lm-accent); border-color: transparent; }
    .sheet { position: absolute; inset: 0; z-index: 40; background: rgba(0,0,0,.35); display: flex; align-items: flex-end;
      justify-content: center; animation: fadeIn .15s; }
    .sheetcard { width: min(420px, 100%); max-height: 70%; overflow-y: auto; background: var(--lm-raise); border: 1px solid var(--lm-line);
      border-radius: 16px 16px 0 0; padding: 12px; display: grid; gap: 2px; box-shadow: 0 -10px 40px rgba(0,0,0,.2); }
    .dragghost { position: fixed; z-index: 60; pointer-events: none; transform: translate(-50%, -150%); max-width: 240px;
      display: flex; align-items: center; gap: 6px; padding: 7px 12px; border-radius: 10px; font-size: 13px;
      background: var(--lm-raise); color: var(--lm-text); border: 1px solid var(--lm-line); box-shadow: var(--lm-shadow); }
    .col .lbl, .col .recents, .col .selstart, .col .foot .name, .col .brand b, .col .badge, .col .kbd { display: none; }
    @media (hover: none) { .ni .kbd { display: none; } }
    .col .ni { justify-content: center; padding: 8px; }
    .col .foot { flex-direction: column; }
  `];

  connectedCallback() {
    super.connectedCallback();
    store.addEventListener("change", this._onChange);
    window.addEventListener("location-changed", this._onLoc);
    window.addEventListener("llmitmir-admin-saved", this._onAdmin);
    window.addEventListener("keydown", this._onKey, true);
    this._mq.addEventListener("change", this._onMq); this.small = this._mq.matches;
    try { this.collapsed = localStorage.getItem(LS) === "1"; } catch { /* storage blocked */ }
  }
  disconnectedCallback() {
    super.disconnectedCallback();
    store.removeEventListener("change", this._onChange);
    window.removeEventListener("location-changed", this._onLoc);
    window.removeEventListener("llmitmir-admin-saved", this._onAdmin);
    window.removeEventListener("keydown", this._onKey, true);
    this._mq.removeEventListener("change", this._onMq);
    this.subGen++;  // ein noch laufendes Abo darf sich nicht mehr festsetzen
    const unsub = this.unsub; this.unsub = undefined; unsub?.();
    this.inited = false;
    this.readyOn?.removeEventListener("ready", this._onReady); this.readyOn = undefined;
    this.detachDrag(); this.drag = null; this.dragFrom = null;
  }

  updated(ch: Map<string, any>) {
    // the list shrank (deleted elsewhere): selection mode is no longer offered
    if (this.selecting && !this.canSelect) this.stopSelecting();
    // Die frühere Seite „Chats“ ist jetzt die Suche: alte Links und Lesezeichen öffnen das Popup über der Startseite
    if (this.path[0] === "chats" && store.data) { navigate("/", true); this.openSearch(); }
    if (ch.has("hass") && this.hass) {
      this.dark = !!this.hass.themes?.darkMode;
      if (store.data) store.data.__dark = this.dark;
      if (store.api) store.api.hass = this.hass;
      hassBus.dispatchEvent(new Event("hass"));
      if (!this.inited) this.init();
    }
  }

  private async init() {
    if (this.initing) return;
    this.initing = true;
    this.inited = true;
    setLang("auto", this.hass.language);  // bis die Einstellungen geladen sind (store.load)
    store.api = new Api(this.hass);
    try {
      this.access = await store.api.ws("access");
      if (!this.access.allowed) return;
      await store.load();
      await this.subscribe();
      this.listenReady();
    } catch (e: any) { store.error = String(e?.message || e); this.requestUpdate(); }
    finally { this.initing = false; }
  }

  /** Nach einem Verbindungsabbruch lädt das Panel den Zustand neu. Das Abo selbst erneuert
   *  `subscribeMessage` von allein – deshalb wird hier NICHT neu abonniert (siehe subscribe()). */
  private _onReady = async () => {
    try { await store.load(); } catch { /* connection gone */ }
  };

  /** Den Zuhörer genau einmal anmelden: ein zweiter würde bei jedem Verbindungsaufbau ein
   *  weiteres Abo anlegen, und jedes Ereignis käme dann mehrfach an. */
  private listenReady() {
    const conn = this.hass?.connection;
    if (!conn || conn === this.readyOn) return;
    this.readyOn?.removeEventListener("ready", this._onReady);
    conn.addEventListener("ready", this._onReady);
    this.readyOn = conn;
  }

  /** Genau ein Abo, nie zwei. Vorher konnte ein zweiter Aufruf (erneutes init nach dem Speichern
   *  der Einstellungen, Panel neu eingehängt) ein weiteres Abo anlegen, ohne das erste zu lösen:
   *  Jedes Delta kam dann doppelt an, die Antwort stand zwei-, drei- oder achtmal im Chat und
   *  schnurrte beim Eintreffen der fertigen Nachricht wieder auf eine Fassung zusammen. */
  private subscribe(): Promise<void> {
    if (this.unsub) return Promise.resolve();
    if (this.subbing) return this.subbing;
    const gen = this.subGen;
    this.subbing = (async () => {
      try {
        const unsub = await store.api.subscribe((e: any) => store.handle(e));
        if (gen !== this.subGen) { unsub?.(); return; }  // inzwischen abgehängt: gleich wieder lösen
        this.unsub = unsub;
      } finally { this.subbing = undefined; }
    })();
    return this.subbing;
  }

  /** Die Seite im Hauptbereich. Liegt ein Popup (Einstellungen, Admin) darüber, ist es die Seite dahinter. */
  private get path(): string[] { return splitPath(this.pop.bg); }

  willUpdate(ch: Map<string, any>) {
    if (!ch.has("route")) return;
    const path = this.route?.path || "/";
    const s = this.pop;
    if (s.popup && !isPopupPath(path) && !this.popLeaving && this.popupUnsaved()) {
      // Zurück-Taste oder Link aus dem Popup bei ungespeicherten Änderungen: Popup bleibt, erst nachfragen
      this.popTarget = path;
      this.pop = { ...s, back: true };
      navigate(s.popup);
      this.closePopup();
      return;
    }
    this.popLeaving = false;
    this.pop = nextPopupState(s, path, !this.routeSeen);
    this.routeSeen = true;
  }

  /** Auto-Save speichert alles selbst (auch beim Schließen). Übrig bleibt nur ein getippter Schlüssel ohne „Übernehmen“. */
  private popupUnsaved(): boolean { return secretDraftIn(this.renderRoot?.querySelector(".inpop")); }

  /** X, Escape, Klick daneben oder Zurück-Taste: steht noch ein nicht übernommener Schlüssel im Feld, erst fragen. */
  private async closePopup() {
    if (this.popAsking || !this.pop.popup) return;
    if (this.popupUnsaved()) {
      this.popAsking = true;
      const ok = await confirmDialog(t("Ungespeicherte Änderungen verwerfen?"), t("Verwerfen"), t("Weiter bearbeiten"));
      this.popAsking = false;
      if (!ok) { this.popTarget = ""; return; }
    }
    const a = closeAction(this.pop, this.popTarget);
    this.popTarget = ""; this.popLeaving = true;
    if (a.kind === "back") history.back(); else navigate(a.path, a.replace);
  }

  private popupView() {
    const pp = this.pop.popup;
    if (!pp) return nothing;
    const [p, tab, sub] = splitPath(pp);
    const admin = p === "admin";
    return html`<lm-popup .open=${true} closable place="center" label=${admin ? t("Admin") : t("Einstellungen")} width="1040px"
        height="min(780px, calc(100dvh - 48px))" maxHeight="780px" style="--popup-bg:var(--lm-bg)" @close=${() => this.closePopup()}>
      ${admin ? html`<lm-admin class="inpop" .tab=${tab || ""}></lm-admin>` : html`<lm-settings class="inpop" .tab=${tab || ""} .sub=${sub || ""}></lm-settings>`}
      ${this.searchOpen ? nothing : this.toastView()}</lm-popup>`;
  }

  /** Meldungen erscheinen im obersten offenen Popup – alles darunter ist bei einem Modal verdeckt und inert. */
  private toastView() { return store.toast ? html`<div class="toast" role="status">${store.toast}</div>` : nothing; }

  private toggleCollapse() {
    if (this.small) { this.drawer = !this.drawer; return; }
    this.collapsed = !this.collapsed;
    try { localStorage.setItem(LS, this.collapsed ? "1" : "0"); } catch { /* ignore */ }
  }

  private haMenu() { this.dispatchEvent(new CustomEvent("hass-toggle-menu", { bubbles: true, composed: true })); }

  private menuBtn() {
    return this.small || this.collapsed ? html`<button class="iconbtn" slot="menu" title=${t("Menü")} @click=${() => (this.small ? (this.drawer = true) : this.toggleCollapse())}>${icon(this.small ? "menu" : "sidebar")}</button>` : nothing;
  }

  @state() private openProjects: Set<string> = (() => { try { return new Set(JSON.parse(localStorage.getItem("llmitmir.openProjects") || "[]")); } catch { return new Set(); } })();
  /** Zugeklappt, obwohl der aktuelle Chat darin liegt (nur bis zum Neuladen). */
  @state() private closedProjects: Set<string> = new Set();
  /** Projekt des aktuellen Chats oder der offenen Projektseite. */
  private currentProject(): string {
    const d = store.data; const cur = this.path[0] === "chat" ? this.path[1] : "";
    return this.path[0] === "project" ? this.path[1] : (d?.chats?.find((c: any) => c.id === cur)?.project_id || "");
  }
  private toggleProject(id: string) {
    const f = foldProject(id, { opened: this.openProjects, closed: this.closedProjects }, this.currentProject());
    this.openProjects = f.opened; this.closedProjects = f.closed;
    try { localStorage.setItem("llmitmir.openProjects", JSON.stringify([...f.opened])); } catch { /* ignore */ }
  }

  // ---------------------------------------------------------------- Chats verschieben (Ziehen und langes Halten)
  @state() private drag: { chatId: string; title: string; x: number; y: number; over: string | null } | null = null;
  @state() private moveSheet: any = null;   // Handy: langes Halten öffnet die Projektauswahl
  private dragFrom: { x: number; y: number; chat: any } | null = null;
  private dragTimer: any = null;
  private clickTimer: any = null;
  private touchCancel: ((ev: PointerEvent) => void) | null = null;
  private suppressClick = false;

  /** Zeiger auf einer Chat-Zeile: mit der Maus ziehen, auf dem Handy lange halten. */
  private dragStart(e: PointerEvent, c: any) {
    if (e.button !== 0 || (e.target as HTMLElement).closest("lm-menu, button, input")) return;
    this.detachDrag();
    if (e.pointerType === "touch") {
      // Ziehen und Scrollen kommen sich auf dem Handy in die Quere: dort öffnet langes
      // Halten dieselbe Auswahl, ein Tippen darin verschiebt den Chat.
      const x = e.clientX, y = e.clientY;
      this.dragTimer = setTimeout(() => {
        this.skipClick();
        this.moveSheet = c;
      }, 420);
      const cancel = (ev: PointerEvent) => {
        if (ev.type === "pointermove" && Math.hypot(ev.clientX - x, ev.clientY - y) < 10) return;
        this.detachDrag();
      };
      this.touchCancel = cancel;
      window.addEventListener("pointermove", cancel);
      window.addEventListener("pointerup", cancel);
      window.addEventListener("pointercancel", cancel);
      return;
    }
    this.dragFrom = { x: e.clientX, y: e.clientY, chat: c };
    window.addEventListener("pointermove", this.onDragMove);
    window.addEventListener("pointerup", this.onDragEnd);
    window.addEventListener("pointercancel", this.onDragEnd);
  }

  /** Der Klick, der auf Loslassen oder langes Halten folgt, soll den Chat nicht öffnen. */
  private skipClick() {
    this.suppressClick = true;
    clearTimeout(this.clickTimer);
    this.clickTimer = setTimeout(() => (this.suppressClick = false), 800);
  }

  private detachDrag() {
    clearTimeout(this.dragTimer);
    window.removeEventListener("pointermove", this.onDragMove);
    window.removeEventListener("pointerup", this.onDragEnd);
    window.removeEventListener("pointercancel", this.onDragEnd);
    if (this.touchCancel) {
      window.removeEventListener("pointermove", this.touchCancel);
      window.removeEventListener("pointerup", this.touchCancel);
      window.removeEventListener("pointercancel", this.touchCancel);
      this.touchCancel = null;
    }
  }

  private beginDrag(chat: any, x: number, y: number) {
    this.drag = { chatId: chat.id, title: chat.title || t("Neuer Chat"), x, y, over: null };
  }

  private onDragMove = (e: PointerEvent) => {
    const f = this.dragFrom;
    if (!f) return;
    if (!this.drag) {
      if (Math.hypot(e.clientX - f.x, e.clientY - f.y) < 8) return;   // noch ein Tippen, kein Ziehen
      this.beginDrag(f.chat, e.clientX, e.clientY);
    }
    e.preventDefault();
    this.drag = { ...this.drag!, x: e.clientX, y: e.clientY, over: this.dropTargetAt(e.clientX, e.clientY) };
    this.edgeScroll(e.clientY);
  };

  /** Beim Ziehen nahe am oberen oder unteren Rand der Liste scrollt sie mit, damit auch Ziele außerhalb des Bildes erreichbar sind. */
  private edgeScroll(y: number) {
    const list = this.shadowRoot?.querySelector(".recents") as HTMLElement | null;
    if (!list) return;
    const r = list.getBoundingClientRect(), zone = 36;
    if (y < r.top + zone && y >= r.top - zone) list.scrollTop -= Math.ceil((r.top + zone - y) / 4);
    else if (y > r.bottom - zone && y <= r.bottom + zone) list.scrollTop += Math.ceil((y - (r.bottom - zone)) / 4);
  }

  /** Ziel unter dem Zeiger: Projekt-ID, "none" (ohne Projekt) oder null. */
  private dropTargetAt(x: number, y: number): string | null {
    // im Shadow-DOM des Panels suchen: document.elementFromPoint würde nur das Panel selbst liefern
    const el = (this.shadowRoot?.elementFromPoint(x, y) ?? null) as HTMLElement | null;
    const hit = el?.closest("[data-drop]") as HTMLElement | null;
    return hit?.dataset.drop ?? null;
  }

  private onDragEnd = async () => {
    this.detachDrag();
    const d = this.drag;
    this.dragFrom = null;
    if (!d) return;
    this.drag = null;
    this.skipClick();
    if (d.over) await this.moveChat(d.chatId, d.over === "none" ? null : d.over);
  };

  // ---------------------------------------------------------------- Umbenennen in der Seitenleiste
  @state() private renaming: string | null = null;
  private startRename(c: any) {
    this.renaming = c.id;
    this.updateComplete.then(() => {
      const i = this.shadowRoot?.querySelector("input.rn") as HTMLInputElement | null;
      i?.focus(); i?.select();
    });
  }
  /** Gleicher Aufruf wie das Umbenennen im Kopf des Chats (`chat/update` mit `title`). */
  private async finishRename(c: any, value: string, save: boolean) {
    if (this.renaming !== c.id) return;   // Enter und anschließender Fokusverlust speichern nur einmal
    this.renaming = null;
    const v = value.trim();
    if (!save || !v || v === (c.title || "")) return;
    try { await store.api.ws("chat/update", { chat_id: c.id, title: v }); }
    catch (e: any) { store.notify(String(e?.message || e)); }
  }

  private openChat(id: string) {
    if (this.suppressClick) { this.suppressClick = false; return; }
    navigate(`/chat/${id}`);
  }

  private async moveChat(chatId: string, pid: string | null) {
    const chat = (store.data?.chats || []).find((c: any) => c.id === chatId);
    if (!chat || (chat.project_id || null) === pid) return;
    try {
      await store.api.ws("chat/update", { chat_id: chatId, project_id: pid });
      const name = (store.data?.projects || []).find((p: any) => p.id === pid)?.name;
      store.notify(pid ? t("Nach „{p}“ verschoben", { p: name || "" }) : t("Aus dem Projekt entfernt"));
    } catch (e: any) { store.notify(String(e?.message || e)); }
  }

  /** Auswahl zum Verschieben (Handy und Menü der Chat-Zeile). */
  private moveSheetView() {
    const c = this.moveSheet;
    const projects = store.data?.projects || [];
    return html`<div class="sheet" @click=${(e: Event) => e.target === e.currentTarget && (this.moveSheet = null)}>
      <div class="sheetcard">
        <div class="row"><b class="grow ellipsis">${t("Chat verschieben")}</b>
          <button class="iconbtn" @click=${() => (this.moveSheet = null)}>${icon("close", 18)}</button></div>
        <div class="hint ellipsis" style="margin-bottom:6px">${c?.title || t("Neuer Chat")}</div>
        <button class="mi" @click=${() => { this.moveSheet = null; this.moveChat(c.id, null); }}>${icon("chat", 18)} ${t("Ohne Projekt")}</button>
        ${projects.map((p: any) => html`<button class="mi ${c?.project_id === p.id ? "sel" : ""}" @click=${() => { this.moveSheet = null; this.moveChat(c.id, p.id); }}>
          ${icon("project", 18)} <span class="grow ellipsis">${p.name}</span>${c?.project_id === p.id ? icon("check", 16) : nothing}</button>`)}
        ${!projects.length ? html`<div class="hint" style="padding:8px 10px">${t("Noch keine Projekte angelegt.")}</div>` : nothing}
      </div></div>`;
  }

  // ---------------------------------------------------------------- multi-select (only offered for long lists)
  private static readonly SELECT_FROM = 10;  // more than this many chats -> selection mode is offered
  @state() private selecting = false;
  @state() private selected: Set<string> = new Set();

  private get selectableChats(): any[] {
    // Teilaufgaben gehen mit ihrem Hauptchat (Löschen nimmt sie mit)
    return (store.data?.chats || []).filter((c: any) => c.kind !== "task_run" && !c.parent_id);
  }
  private get canSelect(): boolean { return this.selectableChats.length > LLMitMirPanel.SELECT_FROM; }

  private startSelecting() { this.selecting = true; this.selected = new Set(); }
  private stopSelecting() { this.selecting = false; this.selected = new Set(); }
  private toggleSelect(id: string) {
    const s = new Set(this.selected); s.has(id) ? s.delete(id) : s.add(id); this.selected = s;
  }
  private selectAll() {
    const all = this.selectableChats.map((c: any) => c.id);
    this.selected = this.selected.size === all.length ? new Set() : new Set(all);
  }
  private async deleteSelected() {
    const ids = [...this.selected];
    if (!ids.length) return;
    const n = ids.length;
    const ok = await confirmDialog(n === 1 ? t("Diesen Chat löschen?") : t("{n} Chats löschen?", { n }));
    if (!ok) return;
    try {
      await store.api.ws("chat/delete_many", { chat_ids: ids });
      if (this.path[0] === "chat" && ids.includes(this.path[1])) navigate("/");
      store.notify(n === 1 ? t("Chat gelöscht") : t("{n} Chats gelöscht", { n }));
    } catch (e: any) { store.notify(String(e?.message || e)); }
    this.stopSelecting();
  }

  private selectStart() {
    if (!this.canSelect) return nothing;
    return html`<div class="selstart"><button class="btn ghost" @click=${() => this.startSelecting()}>
      ${icon("list", 16)} ${t("Chats auswählen")}</button></div>`;
  }

  private selectionBar() {
    const total = this.selectableChats.length, n = this.selected.size;
    return html`<div class="selbar">
      <button class="iconbtn" title=${t("Abbrechen")} @click=${() => this.stopSelecting()}>${icon("close", 18)}</button>
      <span class="grow ellipsis" style="font-size:12.5px">${n ? t("{n} ausgewählt", { n }) : t("Chats auswählen")}</span>
      <button class="btn ghost" @click=${() => this.selectAll()}>${n === total ? t("Keine") : t("Alle")}</button>
      <button class="btn danger" ?disabled=${!n} @click=${() => this.deleteSelected()}>${icon("trash", 16)} ${t("Löschen")}</button>
    </div>`;
  }

  private selectRow(c: any) {
    const on = this.selected.has(c.id);
    return html`<div class="rc sel ${on ? "on" : ""}" @click=${() => this.toggleSelect(c.id)}>
      <span class="box ${on ? "on" : ""}">${on ? icon("check", 14) : nothing}</span>
      <span class="grow ellipsis">${c.title || t("Neuer Chat")}</span>
      ${c.project_id ? html`<span class="muted" title=${t("Projekte")}>${icon("project", 13)}</span>` : nothing}
    </div>`;
  }

  private projectTree() {
    const d = store.data; if (!d?.projects?.length) return nothing;
    const cur = this.path[0] === "chat" ? this.path[1] : "";
    const curProj = this.path[0] === "project" ? this.path[1] : (d.chats.find((c: any) => c.id === cur)?.project_id || "");
    const chatsOf = (pid: string) => d.chats.filter((c: any) => c.project_id === pid && c.kind !== "task_run" && !c.parent_id);
    const sorted = [...d.projects].sort((a: any, b: any) => {
      const la = chatsOf(a.id)[0]?.updated || a.updated || 0, lb = chatsOf(b.id)[0]?.updated || b.updated || 0; return lb - la; });
    return html`<div class="rh">${t("Projekte")}</div>
      ${sorted.map((p: any) => {
        const open = projectOpen(p.id, { opened: this.openProjects, closed: this.closedProjects }, curProj);
        const list = chatsOf(p.id);
        return html`<div class="pj ${p.id === curProj && this.path[0] === "project" ? "on" : ""} ${this.drag?.over === p.id ? "drop" : ""}"
            data-drop=${p.id} title=${t("Chat hierher ziehen")}>
            <button class="iconbtn chev" @click=${(e: Event) => { e.stopPropagation(); this.toggleProject(p.id); }} title=${open ? t("Zuklappen") : t("Aufklappen")}>${icon(open ? "down" : "right", 16)}</button>
            <span class="grow ellipsis" @click=${() => navigate(`/project/${p.id}`)}>${icon("project", 16)} ${p.name} ${colorDot(p.color, 8)}</span>
            ${list.some((c: any) => store.runs[c.id]) ? html`<lm-spark size="13"></lm-spark>` : nothing}</div>
          ${open ? html`<div class="pjc ${this.drag?.over === p.id ? "drop" : ""}" data-drop=${p.id}>${list.slice(0, 8).map((c: any) => this.treeRows(c, cur))}
            ${list.length > 8 ? html`<div class="rc more-all" @click=${() => navigate(`/project/${p.id}`)}>${t("Alle anzeigen")} (${list.length})</div>` : nothing}
            ${!list.length ? html`<div class="hint" style="padding:4px 10px 6px 30px">${t("Noch keine Chats")}</div>` : nothing}</div>` : nothing}`;
      })}`;
  }

  /** Neues Ergebnis, seit der Chat zuletzt offen war? (Punkt in der Liste) */
  private unread(c: any): boolean {
    if (!c?.updated || c.id === (this.path[0] === "chat" ? this.path[1] : "")) return false;
    return (c.updated || 0) > (c.last_seen || 0) + 1;
  }

  /** Teilaufgaben eines Hauptchats (älteste zuerst). In der einfachen Ansicht laufen sie still im Hintergrund. */
  private subsOf(id: string): any[] {
    if (isSimple()) return [];
    return (store.data?.chats || []).filter((c: any) => c.parent_id === id).sort((a: any, b: any) => (a.created || 0) - (b.created || 0));
  }

  /** Wartet in diesem Chat (oder einer seiner Teilaufgaben) eine Freigabe auf Antwort? */
  private waitsForMe(id: string): boolean {
    return store.permissions.some((p: any) => permHere(p, id));
  }

  @state() private openSubs: Set<string> = (() => { try { return new Set(JSON.parse(localStorage.getItem("llmitmir.openSubs") || "[]")); } catch { return new Set(); } })();
  private toggleSubs(id: string, open: boolean) {
    const s = new Set(this.openSubs); open ? s.add(id) : s.delete(id); this.openSubs = s;
    try { localStorage.setItem("llmitmir.openSubs", JSON.stringify([...s].slice(-200))); } catch { /* ignore */ }
  }

  /** Ein Hauptchat und darunter, eingerückt, seine Teilaufgaben. Ausgeklappt, solange eine läuft oder wartet,
   *  während man in einer davon ist oder wenn man sie selbst aufgeklappt hat. */
  private treeRows(c: any, cur: string) {
    const subs = this.subsOf(c.id);
    if (!subs.length) return this.chatRow(c, cur);
    // zweite Ebene: die Teilaufgaben der Teilaufgaben, noch einmal eingerückt
    const all = [...subs, ...subs.flatMap((s: any) => this.subsOf(s.id))];
    const active = all.some((s: any) => s.sub_status === "laeuft" || s.sub_status === "wartet" || store.runs[s.id]);
    const open = this.openSubs.has(c.id) || active || all.some((s: any) => s.id === cur);
    return html`${this.chatRow(c, cur, { open, toggle: () => this.toggleSubs(c.id, !open) })}
      ${open ? html`<div class="subs">${subs.map((s: any) => {
        const kids = this.subsOf(s.id);
        return html`${this.chatRow(s, cur)}${kids.length ? html`<div class="subs l2">${kids.map((k: any) => this.chatRow(k, cur))}</div>` : nothing}`;
      })}</div>` : nothing}`;
  }

  /** Status-Punkt einer Teilaufgabe: läuft, wartet, fertig oder Fehler. */
  private subDot(c: any) {
    // „läuft“ ohne Lauf: nach einem Neustart von Home Assistant unterbrochen
    const st = this.waitsForMe(c.id) ? "wartet" : store.runs[c.id] ? "laeuft"
      : c.sub_status === "laeuft" ? "abgebrochen" : c.sub_status || "neu";
    const label: Record<string, string> = { laeuft: t("Läuft"), wartet: t("Wartet"), fertig: t("Fertig"), grenze: t("Grenze erreicht"),
      fehler: t("Fehler"), abgebrochen: t("Abgebrochen"), neu: t("Neu") };
    return html`<span class="sdot ${st}" title=${label[st] || st}></span>`;
  }

  /** Untermenü „Farbe“: zwölf Grundfarben als Marke (colors.ts), zum Wiederfinden, Filtern und Sortieren in der Suche. */
  private colorMenu(c: any) {
    const set = (color: string) => store.api.ws("chat/update", { chat_id: c.id, color }).catch((e: any) => store.notify(e.message));
    return html`<lm-submenu>
      <button slot="trigger" class="mi">${icon("mdi:palette-outline", 18)} <span class="grow">${t("Farbe")}</span>${colorDot(c.color, 10)}${icon("right", 16)}</button>
      ${COLORS.map(k => html`<button class="mi" data-close @click=${() => set(k)}>${colorDot(k, 12)} <span class="grow">${colorLabel(k)}</span>${c.color === k ? icon("check", 16) : nothing}</button>`)}
      ${c.color ? html`<div class="msep"></div><button class="mi" data-close @click=${() => set("")}>${icon("close", 18)} ${t("Keine Farbe")}</button>` : nothing}
    </lm-submenu>`;
  }

  private chatRow(c: any, cur: string, tree?: { open: boolean; toggle: () => void }) {
    const unread = this.unread(c);
    const projects = store.data?.projects || [];
    const sub = !!c.parent_id;
    const waiting = this.waitsForMe(c.id);
    const renaming = this.renaming === c.id;
    return html`<div class="rc ${c.id === cur ? "on" : ""} ${sub ? "sub" : ""} ${this.drag?.chatId === c.id ? "drag" : ""}"
        @click=${() => !renaming && this.openChat(c.id)} @pointerdown=${(e: PointerEvent) => !sub && !renaming && this.dragStart(e, c)}>
      ${sub ? html`<span class="muted" title=${t("Teilaufgabe")}>${icon("subtask", 15)}</span>`
        : store.runs[c.id] ? html`<lm-spark size="14"></lm-spark>` : c.kind === "cowork" ? html`<span class="muted">${icon("cowork", 15)}</span>` : nothing}
      ${renaming ? html`<input class="rn" .value=${c.title || ""} maxlength="200" aria-label=${t("Umbenennen")}
          @click=${(e: Event) => e.stopPropagation()}
          @keydown=${(e: KeyboardEvent) => { e.stopPropagation();
            if (e.key === "Enter") this.finishRename(c, (e.target as HTMLInputElement).value, true);
            else if (e.key === "Escape") this.finishRename(c, "", false); }}
          @blur=${(e: Event) => this.finishRename(c, (e.target as HTMLInputElement).value, true)} />`
        : html`${colorDot(c.color, 8)}<span class="grow ellipsis ${unread ? "unread" : ""}">${c.title || t("Neuer Chat")}</span>`}
      ${sub ? this.subDot(c) : waiting ? html`<span class="dot warn" title=${t("Wartet auf deine Freigabe")}></span>`
        : unread ? html`<span class="dot" title=${t("Neu seit deinem letzten Blick")}></span>` : nothing}
      ${tree ? html`<button class="iconbtn subt" title=${tree.open ? t("Teilaufgaben zuklappen") : t("Teilaufgaben aufklappen")}
        @click=${(e: Event) => { e.stopPropagation(); tree.toggle(); }}>${icon(tree.open ? "down" : "right", 15)}</button>` : nothing}
      <lm-menu class="more" direction="down" align="right" @click=${(e: Event) => e.stopPropagation()}><button slot="trigger" class="iconbtn">${icon("dots", 16)}</button>
        ${sub ? nothing : html`<button class="mi" data-close @click=${() => store.api.ws("chat/update", { chat_id: c.id, pinned: !c.pinned })}>${icon(c.pinned ? "pinOff" : "pin", 18)} ${c.pinned ? t("Lösen") : t("Anheften")}</button>`}
        ${c.kind !== "task_run" ? html`<button class="mi" data-close @click=${() => navigate(`/voice/${c.id}`)}>${icon("voice", 18)} ${t("Im Gespräch sprechen")}</button>` : nothing}
        <button class="mi" data-close @click=${() => this.startRename(c)}>${icon("edit", 18)} ${t("Umbenennen")}</button>
        ${this.colorMenu(c)}
        ${projects.length && !sub ? html`<lm-submenu>
          <button slot="trigger" class="mi">${icon("project", 18)} <span class="grow">${t("In Projekt verschieben")}</span>${icon("right", 16)}</button>
          ${c.project_id ? html`<button class="mi" data-close @click=${() => this.moveChat(c.id, null)}>${icon("close", 18)} ${t("Aus Projekt entfernen")}</button><div class="msep"></div>` : nothing}
          ${projects.map((p: any) => html`<button class="mi ${c.project_id === p.id ? "sel" : ""}" data-close @click=${() => this.moveChat(c.id, p.id)}>${icon("project", 18)} <span class="grow ellipsis">${p.name}</span>${c.project_id === p.id ? icon("check", 16) : nothing}</button>`)}
        </lm-submenu>` : nothing}
        <div class="msep"></div>
        <button class="mi" style="color:var(--lm-err)" data-close @click=${async () => { if (await confirmDialog(t("„{name}“ löschen?", { name: c.title || t("Neuer Chat") }))) { await store.api.ws("chat/delete", { chat_id: c.id }); if (c.id === cur) navigate("/"); } }}>${icon("trash", 18)} ${t("Löschen")}</button>
      </lm-menu></div>`;
  }

  private recents() {
    const d = store.data; if (!d) return nothing;
    if (this.selecting) {
      const all = [...this.selectableChats].sort((a: any, b: any) => (b.updated || 0) - (a.updated || 0));
      return html`${this.selectionBar()}${all.map((c: any) => this.selectRow(c))}`;
    }
    const cur = this.path[0] === "chat" ? this.path[1] : "";
    const items = d.chats.filter((c: any) => c.kind !== "task_run" && !c.parent_id);
    const pinned = items.filter((c: any) => c.pinned);
    // chats of projects appear under their project above; "Zuletzt" shows the rest
    const rest = items.filter((c: any) => !c.pinned && !c.project_id).slice(0, 40);
    const row = (c: any) => this.treeRows(c, cur);
    const zone = this.drag ? html`<div class="rc dropzone ${this.drag.over === "none" ? "drop" : ""}" data-drop="none">
      ${icon("chat", 15)}<span class="grow ellipsis">${t("Ohne Projekt")}</span></div>` : nothing;
    return html`${pinned.length ? html`<div class="rh">${t("Angeheftet")}</div>${pinned.map(row)}` : nothing}
      <div class="rh">${t("Zuletzt")}</div>${zone}${rest.length ? rest.map(row) : html`<div class="hint" style="padding:4px 10px">${t("Keine Chats")}</div>`}`;
  }

  private sidebar() {
    const d = store.data; const p = this.path[0] || "";
    const pop = this.pop.popup ? splitPath(this.pop.popup)[0] : "";
    const running = Object.keys(store.runs).length;
    const q = d?.queue || {};
    const taskBusy = (q.running ? 1 : 0) + Object.keys(q.position || {}).length;
    // eigene Modell-Kacheln, deren letzter Lauf fehlgeschlagen ist
    const boardErrors = (d?.boards?.tiles || []).filter((x: any) => x.rights?.owner && x.task?.last_run?.status === "error").length;
    const ni = (route: string, ic: string, label: string, active: boolean, badge?: any) =>
      html`<button class="ni ${active ? "on" : ""}" title=${label} @click=${() => navigate(route)}>${icon(ic)}<span class="lbl">${label}</span>${badge ? html`<span class="badge">${badge}</span>` : nothing}</button>`;
    return html`<nav class="${this.collapsed && !this.small ? "col" : ""} ${this.drawer ? "open" : ""} ${this.drag ? "dragging" : ""}">
      <div class="brand">${this.small ? html`<button class="iconbtn" title="Home Assistant" @click=${this.haMenu}>${icon("mdi:home-assistant")}</button>` : nothing}
        <lm-spark size="22" .active=${running > 0}></lm-spark><b class="grow">LLMitMir</b>
        <button class="iconbtn" title=${t("Seitenleiste")} @click=${this.toggleCollapse}>${icon(this.small ? "close" : "sidebar")}</button></div>
      <div class="nv">
        <button class="ni new" title=${t("Neuer Chat")} @click=${() => navigate("/")}><span class="plus">${icon("plus", 18)}</span><span class="lbl">${t("Neuer Chat")}</span></button>
        ${codeVisible() ? ni("/cowork", "cowork", t("Neues Cowork"), p === "cowork") : nothing}
        ${ni("/voice", "voice", t("Gespräch"), p === "voice")}
        <button class="ni ${this.searchOpen ? "on" : ""}" title=${t("Suchen ({key})", { key: searchKeyLabel() })} @click=${() => this.openSearch()}>
          ${icon("search")}<span class="lbl">${t("Suchen")}</span><span class="kbd">${searchKeyLabel()}</span></button>
        ${ni("/dashboards", "dashboard", t("Dashboards"), p === "dashboards", boardErrors || null)}
        ${ni("/projects", "project", t("Projekte"), p === "projects" || p === "project")}
        ${ni("/tasks", "task", isSimple() ? t("Geplante Aufgaben") : t("Geplant"), p === "tasks" || p === "task", taskBusy || null)}
        ${ni("/plugins", "plugins", t("Plugins"), ["plugins", "skills", "skill", "credentials", "credential", "connectors"].includes(p))}
      </div>
      ${this.selecting ? nothing : this.selectStart()}
      <div class="recents">${this.selecting ? nothing : this.projectTree()}${this.recents()}</div>
      <div class="foot"><span class="avatar">${(d?.user?.name || "?").slice(0, 1).toUpperCase()}</span>
        <span class="name grow ellipsis" style="font-size:13.5px">${d?.user?.name}</span>
        ${d?.user?.is_admin ? html`<button class="iconbtn ${pop === "admin" ? "on" : ""}" title=${t("Admin")} @click=${() => navigate("/admin")}>${icon("admin")}</button>` : nothing}
        <button class="iconbtn ${pop === "settings" ? "on" : ""}" title=${t("Einstellungen")} @click=${() => navigate("/settings")}>${icon("settings")}</button></div>
    </nav>`;
  }

  /** Das jüngste Gespräch (Sprachgespräch) – Ziel des Kurzwegs `/voice/last`, etwa aus einem Shortcut der App.
   *  Die Chatliste kommt bereits nach „zuletzt geändert“ sortiert; ohne Gespräch bleibt es beim leeren Start. */
  private lastVoice(): string {
    const c = (store.data?.chats || []).find((x: any) => x.voice && x.kind === "chat");
    return c?.id || "";
  }

  private view() {
    const [p, id] = this.path;
    switch (p) {
      case "chat": return html`${this.maintBanner()}<lm-chat .chatId=${id} .narrow=${this.small}>${this.menuBtn()}</lm-chat>`;
      case "voice": return html`<lm-voice .chatId=${id === "last" ? this.lastVoice() : id}>${this.menuBtn()}</lm-voice>`;
      case "cowork": return this.wrap(html`<lm-home initialMode=${isSimple() ? "chat" : "cowork"}></lm-home>`);
      case "projects": return this.wrap(html`<lm-projects></lm-projects>`);
      case "project": return this.wrap(html`<lm-project .projectId=${id}></lm-project>`);
      case "dashboards": return this.wrap(html`<lm-dashboards .boardKey=${id || ""}></lm-dashboards>`);
      case "tasks": return this.wrap(html`<lm-tasks></lm-tasks>`);
      case "task": return this.wrap(html`<lm-task .taskId=${id}></lm-task>`);
      // Plugins (plugins.ts): Konnektoren, Skills und Zugänge; die alten Wege führen auf den passenden Reiter
      case "plugins": return this.wrap(html`<lm-plugins .tab=${id || ""}></lm-plugins>`);
      case "skills": case "credentials": case "connectors": return this.wrap(html`<lm-plugins .tab=${p}></lm-plugins>`);
      case "skill": if (this.path[2] === "central") return this.wrap(html`<lm-central-skill .skillId=${id}></lm-central-skill>`);
        return this.wrap(html`<lm-skill .skillId=${id} ?viaConnector=${this.path[2] === "connector"}
        .connectionId=${this.path[2] === "connector" ? this.path[3] || "" : ""}></lm-skill>`);
      case "credential": return this.wrap(html`<lm-credential .credId=${id} ?viaConnector=${this.path[2] === "connector"}></lm-credential>`);
      default: return this.wrap(html`<lm-home initialMode="chat"></lm-home>`);
    }
  }
  private wrap(content: any) {
    return html`${this.small || this.collapsed ? html`<div class="topbar">${this.menuBtn()}</div>` : nothing}${this.maintBanner()}<div class="view">${content}</div>`;
  }
  /** Hinweis vor einem Neustart von Home Assistant (maintenance.py) – über jeder Seite, auch im Chat. */
  private maintBanner() {
    const mt = store.data?.maintenance;
    return mt && mt.state && mt.state !== "off" ? html`<div class="maint">${icon("alert", 16)}<span>${tb(mt.message)}</span></div>` : nothing;
  }

  render() {
    if (!this.access) return html`<div class="deny"><lm-spark size="32"></lm-spark></div>`;
    if (!this.access.allowed) {
      const admin = this.access.is_admin;
      return html`<div class="deny"><div class="card"><lm-spark size="30" .active=${false}></lm-spark><h2>${t("Kein Zugriff")}</h2>
        <p class="hint">${admin ? t("Du bist Admin, aber für LLMitMir noch nicht freigeschaltet. Lege fest, wer es nutzen darf – auch dich selbst.") : t("Bitte die Person, die Home Assistant verwaltet, dich für LLMitMir freizuschalten.")}</p>
        ${admin ? html`<lm-admin embedded tab="people"></lm-admin>` : nothing}</div></div>`;
    }
    if (store.error && !store.data) return html`<div class="deny"><div class="card">${icon("alert")} ${tb(store.error)}</div></div>`;
    if (!store.data) return html`<div class="deny"><lm-spark size="32"></lm-spark></div>`;
    return html`<div class="app ${this.small ? "small" : ""}">
      ${this.sidebar()}
      ${this.small && this.drawer ? html`<div class="backdrop" @click=${() => (this.drawer = false)}></div>` : nothing}
      <main>${this.view()}${store.data.version ? html`<div class="ver">v${store.data.version}</div>` : nothing}</main></div>
      ${this.moveSheet ? this.moveSheetView() : nothing}
      ${this.popupView()}
      <lm-popup .open=${this.searchOpen} label=${t("Suchen")} width="720px" height="560px" @close=${() => { this.searchOpen = false; }}>
        <lm-search .open=${this.searchOpen}></lm-search>${this.searchOpen ? this.toastView() : nothing}</lm-popup>
      ${this.drag ? html`<div class="dragghost" style="left:${this.drag.x}px;top:${this.drag.y}px">${icon("chat", 15)}
        <span class="ellipsis">${this.drag.title}</span></div>` : nothing}
      ${store.newVersion && store.newVersion !== this.later ? html`<div class="update" role="status">
        <span>${t("LLMitMir wurde aktualisiert (Version {v}). Lade neu, damit du die neue Oberfläche bekommst.", { v: store.newVersion })}</span>
        <button class="btn primary" @click=${() => location.reload()}>${icon("retry", 16)} ${t("Neu laden")}</button>
        <button class="btn ghost" @click=${() => (this.later = store.newVersion)}>${t("Später")}</button></div>` : nothing}
      ${this.searchOpen || this.pop.popup ? nothing : this.toastView()}`;
  }
}

export { fmtTime };

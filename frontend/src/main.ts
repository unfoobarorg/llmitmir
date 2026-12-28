// LLMitMir panel root: layout, sidebar, routing, event subscription.
import { LitElement, css, html, nothing } from "lit";
import { property, state } from "lit/decorators.js";
import { meldeBadge } from "./meldelogik";
import { Api, store, navigate, isSimple, codeVisible, hassBus, permHere } from "./api";
import { tokens, base, icon, fmtTime, menuItemStyles, confirmDialog, safeElement } from "./ui";
import { pageSkeleton, skeletonStyles } from "./skeleton";
import { setLang, t, tb } from "./i18n";
import { inMode, inModeItems, isCodeKind, itemMode, modeWaiting, setSideMode, sideMode, type SideMode } from "./codemode";
import { NAV_DEFAULT, NAV_MAX, NAV_MIN, NAV_STEP, clampNavWidth, loadNavWidth, saveNavWidth } from "./sidebarwidth";
import { chatStatus, rollup, type Status } from "./status";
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
import { MESSAGE_EVENT } from "./message";
import type { MsgContext } from "./messagelogic";
import { secretDraftIn } from "./secretfield";
import { INITIAL, closeAction, isPopupPath, nextPopupState, splitPath, type PopupState } from "./popuproute";
import { searchKeyLabel } from "./search";
import { isSearchShortcut } from "./searchquery";
import { COLORS, colorBar, colorCss, colorDot, colorLabel, colorTokens } from "./colors";
import { projectOpen, toggleProject as foldProject } from "./fold";
import { group, dropRule, moveTo, secTarget, isSecTarget, secOf, sectionCss, type DragKind } from "./sections";
import { bgAttrs } from "./backgrounds";
import { bgCss, bgTokens } from "./bgstyle";
import { imageUrl } from "./bgimages";
import "./bgpicker";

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
  @state() private msgOpen = false;      // „Nachricht schreiben“ (message.ts)
  @state() private msgCtx: MsgContext | null = null;
  @state() private msgWide = false;      // „Nachricht schreiben“ nebeneinander: breiter und fest hoch
  private _onMsg = (e: Event) => { this.msgCtx = (e as CustomEvent).detail || null; this.msgOpen = true; this.drawer = false; };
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

  static styles = [tokens, colorTokens, bgTokens, base, colorCss, sectionCss, bgCss, menuItemStyles, skeletonStyles, css`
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
    nav { width: var(--nav-w, 272px); position: relative; flex: none; background: var(--lm-side); border-right: 1px solid var(--lm-line); display: flex; flex-direction: column;
      height: 100%; transition: width .22s ease, transform .25s ease; overflow: hidden;
      /* eigene Stapelebene über dem Hauptbereich: Menüs und Untermenüs (Farbe, Hintergrund) aus der Leiste liegen sonst
         unter dem Chat, sobald eine Zeile mit Hintergrund (isolation) sie einschließt – so bei Sektionen in Safari */
      z-index: 4; }
    nav.col { width: 60px; }
    nav.sizing { transition: none; }
    /* Griff am rechten Rand: Ziehen ändert die Breite (sidebarwidth.ts); auf dem Handy und eingeklappt gibt es ihn nicht */
    .grip { position: absolute; top: 0; right: 0; bottom: 0; width: 7px; z-index: 5; cursor: col-resize; touch-action: none; }
    .grip::after { content: ""; position: absolute; top: 0; bottom: 0; right: 0; width: 2px; background: transparent; transition: background .12s; }
    .grip:hover::after, .grip:focus-visible::after, nav.sizing .grip::after { background: var(--lm-accent); }
    .grip:focus-visible { outline: none; }
    .small .grip, .col .grip { display: none; }
    /* Kopfzeile: Logo, Schriftzug, Schalter Chat | Code, Einklappen. Schmale Leiste: der Schalter rutscht in eine zweite
       Zeile unter den Schriftzug, statt darüber zu liegen (container query auf .brand, Safari ab 16) */
    .brand { container-type: inline-size; padding: 12px 10px 8px 14px; min-height: 56px; }
    .brandin { display: flex; align-items: center; gap: 8px; min-height: 36px; }
    .brand b { font-family: var(--lm-head); font-size: 18px; font-weight: 700; letter-spacing: -.02em; white-space: nowrap;
      overflow: hidden; text-overflow: ellipsis; }
    @container (max-width: 246px) {
      .brandin { flex-wrap: wrap; row-gap: 0; }
      .brand b { flex: 1 0 auto; }
      .brandin .tog { order: 2; }
      .brandin::after { content: ""; order: 2; flex-basis: 100%; height: 0; }   /* erzwingt den Umbruch vor dem Schalter */
      .brandin .modesw { order: 3; margin: 6px 0 0 30px; }
    }
    /* Navigation als Liste untereinander: Symbol links, Text rechts, Tastenkürzel und Badge rechtsbündig */
    .nv { display: grid; gap: 2px; padding: 4px 8px; }
    .ni { display: flex; align-items: center; gap: 11px; padding: 8px 10px; border-radius: 10px; cursor: pointer; color: var(--lm-text);
      font-size: 14px; border: 0; background: none; width: 100%; text-align: left; white-space: nowrap; min-height: 38px; transition: background .12s; }
    .ni:hover { background: var(--lm-hover); }
    .ni.on { background: color-mix(in srgb, var(--lm-text) 9%, transparent); font-weight: 550; }
    .ni.new { color: var(--lm-accent); font-weight: 560; }
    .ni.new .plus { display: grid; place-items: center; width: 24px; height: 24px; border-radius: 50%; background: var(--lm-accent); color: var(--lm-on-accent); margin: -2px; }
    .ni .kbd { margin-left: auto; font-size: 11px; color: var(--lm-faint); border: 1px solid var(--lm-line); border-radius: 6px; padding: 0 5px; }
    .foot .iconbtn { position: relative; }
    .abadge { position: absolute; top: 0; right: 0; min-width: 15px; box-sizing: border-box; padding: 0 4px; border-radius: 999px; font-size: 10px; line-height: 15px;
      text-align: center; background: var(--lm-accent); color: var(--lm-on-accent); }
    .ni .badge { margin-left: auto; font-size: 11px; background: var(--lm-accent-soft); color: var(--lm-accent); border-radius: 999px; padding: 1px 7px; }
    .recents { flex: 1; overflow-y: auto; padding: 6px 8px; min-height: 0; }
    .rh { font-size: 11.5px; color: var(--lm-faint); padding: 12px 10px 4px; font-weight: 550; }
    /* Höhen von groß nach klein: Sektion 40 > Projekt 36 > Chat 32 > Teilaufgabe 28 (alles auf dem 4-px-Raster) */
    .rc { display: flex; align-items: center; gap: 6px; height: 32px; padding: 0 0 0 10px; border-radius: 9px; cursor: pointer; font-size: 13px; color: var(--lm-text);
      position: relative; min-width: 0; }
    /* Farbmarke eines Chats: dünner senkrechter Balken am linken Rand der Zeile (statt Punkt vor dem Titel) */
    .rc .cbar { position: absolute; left: 2px; top: 8px; bottom: 8px; width: 3px; border-radius: 2px; pointer-events: none; }
    .rc .unread { font-weight: 600; }
    /* Status-Punkt ganz rechts, in jeder Zeile (Chat, Projekt, Sektion) in derselben senkrechten Linie; beim Überfahren wird er zum Menü */
    .st { position: relative; flex: 0 0 32px; min-width: 32px; align-self: stretch; display: grid; place-items: center; }
    .st .more { position: absolute; inset: 0; display: grid; place-items: center; opacity: 0; }
    .st .more .iconbtn { width: 28px; height: 28px; }
    .sd { width: 7px; height: 7px; border-radius: 50%; flex: none; background: var(--lm-faint); transition: opacity .1s; }
    .sd.working { animation: pulse 1.4s ease-in-out infinite; }
    .sd.unread { background: var(--lm-c-blue); }
    .sd.action { background: var(--lm-c-yellow); }
    .sd.error { background: var(--lm-err); }
    .rc:hover .st .sd, .pj:hover .st .sd, .sec:hover .st .sd, .st:focus-within .sd, .st:has(lm-menu[open]) .sd { opacity: 0; }
    .rc:hover .st .more, .pj:hover .st .more, .sec:hover .st .more, .st:focus-within .more, .st .more[open] { opacity: 1; }
    @media (hover: none) { .st { width: 56px; } .st .sd { position: absolute; left: 10px; } .st .more { left: auto; width: 32px; opacity: 1; } .st .sd, .rc:hover .st .sd { opacity: 1; } }
    /* Teilaufgaben: eingerückt unter ihrem Hauptchat, mit eigenem Symbol und Status-Punkt */
    .subs { display: grid; }
    .rc.sub { padding-left: 26px; height: 28px; font-size: 12.5px; }
    .subs.l2 .rc.sub { padding-left: 44px; }
    .rc .subt { width: 24px; height: 24px; flex: none; color: var(--lm-muted); }
    @keyframes pulse { 50% { opacity: .25; } }
    @media (prefers-reduced-motion: reduce) { .sd.working { animation: none; } }
    .rc:hover { background: var(--lm-hover); }
    .rc.on { background: color-mix(in srgb, var(--lm-text) 9%, transparent); }
    .pj { display: flex; align-items: center; gap: 2px; height: 36px; padding: 0; border-radius: 9px; font-size: 13.5px; cursor: pointer; }
    .pj:hover { background: var(--lm-hover); } .pj.on { background: color-mix(in srgb, var(--lm-text) 9%, transparent); }
    .pj .chev { width: 26px; height: 26px; flex: none; } .pj .grow { display: flex; align-items: center; gap: 6px; padding: 0; }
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
    .foot { border-top: 1px solid var(--lm-line); padding: 8px; display: flex; align-items: center; gap: 6px; margin-top: auto; }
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
      padding: 10px 16px; border-radius: 12px; font-size: 14px; z-index: 50; box-shadow: 0 10px 30px rgba(0,0,0,.25); animation: fadeIn .2s; max-width: 90vw; white-space: pre-line; }   /* mehrzeilig: Ordner-Angaben beim Tippen */
    .update { position: absolute; left: 50%; top: 10px; transform: translateX(-50%); z-index: 60; width: min(560px, calc(100% - 20px));
      background: var(--lm-raise); color: var(--lm-text); border: 1px solid var(--lm-accent); border-radius: 14px; padding: 10px 12px;
      display: flex; gap: 8px; align-items: center; flex-wrap: wrap; font-size: 14px; box-shadow: 0 10px 30px rgba(0,0,0,.25); animation: fadeIn .2s; }
    .update span { flex: 1 1 100%; }
    .update .btn.primary { margin-left: auto; }
    /* Einstellungen und Admin im Popup: der Inhalt füllt das Fenster und scrollt selbst */
    lm-popup > .inpop { flex: 1; min-height: 0; height: auto; }
    /* Seite „Kein Zugriff“: Der eingebettete Admin ist höher als der Bildschirm – die Seite muss dann scrollen */
    .deny { display: grid; place-items: center; height: 100%; text-align: center; padding: 24px; box-sizing: border-box; overflow-y: auto; }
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
    /* nur für Geräte ohne Maus: dort gibt es kein Ziehen zum Ordnen, also bleiben „nach oben/unten“ im Menü */
    @media (hover: hover) and (pointer: fine) { .touchonly { display: none; } }
    .col .lbl, .col .recents, .col .selstart, .col .foot .name, .col .brand b, .col .badge, .col .kbd { display: none; }
    @media (hover: none) { .ni .kbd { display: none; } }
    .col .ni { justify-content: center; padding: 8px; }
    .col .foot { flex-direction: column; }
    /* eingeklappt: Aufklappen geht über den Menü-Knopf im Hauptbereich – der Knopf in der Leiste wäre doppelt */
    .col .brand .tog { display: none; }
    .col .brandin { justify-content: center; }
    /* eingeklappt: ein Sammelpunkt zeigt, ob ein Chat läuft, wartet oder Neues hat (die Liste ist ja zu) */
    .colst { display: none; }
    .col .colst { display: grid; margin: 4px auto 0; }
    /* Schalter Chat | Code (codemode.ts) */
    .modesw { display: inline-flex; border: 1px solid var(--lm-line); border-radius: 999px; padding: 2px; gap: 2px; }
    .modesw button { border: 0; background: transparent; color: var(--lm-muted); font: inherit; padding: 4px 9px; position: relative;
      border-radius: 999px; cursor: pointer; display: inline-flex; align-items: center; }
    .modesw button.on { background: var(--lm-hover); color: var(--lm-text); }
    /* Punkt oben rechts am Symbol: In diesem Modus wartet etwas auf deine Eingabe (Freigabe) */
    .modesw .wdot { position: absolute; top: 1px; right: 3px; width: 8px; height: 8px; border-radius: 50%; background: var(--lm-warn);
      border: 1.5px solid var(--lm-side); box-sizing: content-box; }
    .col .modesw { display: none; }
    /* Code: Die Leiste nimmt einen Hauch des Code-Tons an, „Neue Code-Session“ und der Schalter tragen ihn ganz – man sieht,
       in welchem Raum man ist. Die Liste ist etwas dichter (Sessions sind Arbeitsstände, keine Gespräche). */
    nav.code { background: color-mix(in srgb, var(--lm-code) 6%, var(--lm-side)); }
    nav.code .ni.new { color: var(--lm-code); }
    nav.code .ni.new .plus { background: var(--lm-code); }
    nav.code .modesw button.on { background: var(--lm-code-soft); color: var(--lm-code); }
    nav.code .rc { height: 29px; }
  `];

  /** Chat oder Code: welche Chats und Bereiche die Seitenleiste zeigt. Ohne Code (einfache Ansicht) immer „Chat“. */
  /** Breite der Seitenleiste (sidebarwidth.ts); gezogen wird am Griff am rechten Rand. */
  @state() private navW = loadNavWidth();
  @state() private sizing = false;
  private gripDown = (e: PointerEvent) => {
    if (e.button !== 0) return;
    const grip = e.currentTarget as HTMLElement, nav = grip.parentElement as HTMLElement;
    grip.setPointerCapture(e.pointerId);
    this.sizing = true;
    const move = (ev: PointerEvent) => { this.navW = clampNavWidth(ev.clientX - nav.getBoundingClientRect().left); };
    const end = () => {
      grip.removeEventListener("pointermove", move); grip.removeEventListener("pointerup", end); grip.removeEventListener("pointercancel", end);
      this.sizing = false; saveNavWidth(this.navW);
    };
    grip.addEventListener("pointermove", move); grip.addEventListener("pointerup", end); grip.addEventListener("pointercancel", end);
    e.preventDefault();
  };
  private gripKey = (e: KeyboardEvent) => {
    const step = e.key === "ArrowLeft" ? -NAV_STEP : e.key === "ArrowRight" ? NAV_STEP : 0;
    if (e.key === "Home") this.navW = NAV_DEFAULT; else if (e.key === "End") this.navW = NAV_MAX; else if (step) this.navW = clampNavWidth(this.navW + step); else return;
    e.preventDefault(); saveNavWidth(this.navW);
  };
  private gripReset = () => { this.navW = NAV_DEFAULT; saveNavWidth(NAV_DEFAULT); };

  private get mode(): SideMode {
    return codeVisible() ? sideMode(store.data?.user?.id || "") : "chat";
  }
  private setMode(m: SideMode) {
    if (m === this.mode) return;
    setSideMode(m, store.data?.user?.id || "");
    // Startseite des anderen Modus öffnen – ein offener Chat gehört ja zum alten
    if (!["projects", "project", "tasks", "task", "plugins", "settings", "admin"].includes(this.path[0] || "")) navigate(m === "code" ? "/code" : "/");
    this.requestUpdate();
  }
  /** Ein Chat aus dem anderen Modus wird geöffnet (Suche, Link, Benachrichtigung): der Schalter zieht mit. */
  /*  Nur einmal je geöffnetem Chat: Sonst stellte der Schalter sich beim Klick auf „Chat“ in einer Code-Session sofort
   *  zurück (die Adresse wechselt erst danach) – man landete auf der Startseite und musste ein zweites Mal klicken. */
  private followed = "";
  private followChat() {
    if (this.path[0] !== "chat") { this.followed = ""; return; }
    if (!codeVisible() || this.path[1] === this.followed) return;
    const c = (store.data?.chats || []).find((x: any) => x.id === this.path[1]);
    if (!c) return;   // Liste noch nicht da: beim nächsten Durchlauf
    this.followed = c.id;
    if (c.kind !== "task_run" && !inMode(c, this.mode)) setSideMode(isCodeKind(c.kind) ? "code" : "chat", store.data?.user?.id || "");
  }

  connectedCallback() {
    super.connectedCallback();
    store.addEventListener("change", this._onChange);
    window.addEventListener("location-changed", this._onLoc);
    window.addEventListener("llmitmir-admin-saved", this._onAdmin);
    window.addEventListener("keydown", this._onKey, true);
    window.addEventListener(MESSAGE_EVENT, this._onMsg);
    this._mq.addEventListener("change", this._onMq); this.small = this._mq.matches;
    try { this.collapsed = localStorage.getItem(LS) === "1"; } catch { /* storage blocked */ }
  }
  disconnectedCallback() {
    super.disconnectedCallback();
    store.removeEventListener("change", this._onChange);
    window.removeEventListener("location-changed", this._onLoc);
    window.removeEventListener("llmitmir-admin-saved", this._onAdmin);
    window.removeEventListener("keydown", this._onKey, true);
    window.removeEventListener(MESSAGE_EVENT, this._onMsg);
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
    if (this.focusRename) {
      const i = this.shadowRoot?.querySelector("input.rns") as HTMLInputElement | null;
      if (i) { this.focusRename = false; i.focus(); i.select(); }
    }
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
      // Abo und Bootstrap gleichzeitig (ein Hin und Her weniger); Ereignisse vor dem Bootstrap hebt der Store auf
      await Promise.all([store.load(), this.subscribe()]);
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
    this.routeChanged(ch);
    this.followChat();  // nach dem Popup-Zustand: path ist die Seite dahinter
  }

  /** Adresse geändert: Popup (Einstellungen, Admin) auf- oder zumachen, Seite dahinter merken. */
  private routeChanged(ch: Map<string, any>) {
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
      ${this.searchOpen || this.msgOpen ? nothing : this.toastView()}</lm-popup>`;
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
  // `chatId` ist die ID des gezogenen Dings (Chat oder, bei kind "project", Projekt); `blocked`: Ziel, das nicht gilt (Hinweis beim Loslassen)
  @state() private drag: { chatId: string; kind: DragKind; title: string; x: number; y: number; over: string | null; blocked: boolean } | null = null;
  @state() private moveSheet: any = null;   // Handy: langes Halten öffnet die Projektauswahl
  @state() private secSheet: any = null;    // Handy: langes Halten auf einem Projekt öffnet die Sektionsauswahl
  private dragFrom: { x: number; y: number; chat: any; kind: DragKind } | null = null;
  private dragTimer: any = null;
  private clickTimer: any = null;
  private touchCancel: ((ev: PointerEvent) => void) | null = null;
  private suppressClick = false;

  /** Zeiger auf einer Chat-Zeile: mit der Maus ziehen, auf dem Handy lange halten. */
  private dragStart(e: PointerEvent, c: any, kind: DragKind = "chat") {
    if (e.button !== 0 || (e.target as HTMLElement).closest("lm-menu, button, input")) return;
    this.detachDrag();
    if (e.pointerType === "touch") {
      if (kind === "section") return;   // Sektionen ordnet man auf dem Handy über das Menü (nach oben/unten)
      // Ziehen und Scrollen kommen sich auf dem Handy in die Quere: dort öffnet langes
      // Halten dieselbe Auswahl, ein Tippen darin verschiebt den Chat (oder legt das Projekt in eine Sektion).
      const x = e.clientX, y = e.clientY;
      this.dragTimer = setTimeout(() => {
        this.skipClick();
        if (kind === "project") this.secSheet = { kind, item: c }; else this.moveSheet = c;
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
    this.dragFrom = { x: e.clientX, y: e.clientY, chat: c, kind };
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

  private beginDrag(item: any, kind: DragKind, x: number, y: number) {
    this.drag = { chatId: item.id, kind, title: kind === "chat" ? item.title || t("Neuer Chat") : item.name, x, y, over: null, blocked: false };
  }

  private onDragMove = (e: PointerEvent) => {
    const f = this.dragFrom;
    if (!f) return;
    if (!this.drag) {
      if (Math.hypot(e.clientX - f.x, e.clientY - f.y) < 8) return;   // noch ein Tippen, kein Ziehen
      this.beginDrag(f.chat, f.kind, e.clientX, e.clientY);
    }
    e.preventDefault();
    // nur Ziele, die für das Gezogene gelten, leuchten auf (sections.ts: dropRule)
    const raw = this.dropTargetAt(e.clientX, e.clientY), rule = dropRule(f.kind, f.chat, raw);
    this.drag = { ...this.drag!, x: e.clientX, y: e.clientY, over: rule === "ok" ? raw : null, blocked: rule === "blocked" };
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
    if (d.blocked) { store.notify(t("Chats in einem Projekt stehen in der Sektion ihres Projekts – lege das Projekt in die Sektion.")); return; }
    if (!d.over) return;
    if (d.kind === "section") this.dropSection(d.chatId, secOf(d.over));
    else if (d.kind === "project") { if (isSecTarget(d.over)) await this.assignSection("project", d.chatId, secOf(d.over)); else await this.dropProject(d.chatId, d.over); }
    else if (isSecTarget(d.over)) await this.assignSection("chat", d.chatId, secOf(d.over));
    else await this.moveChat(d.chatId, d.over === "none" ? null : d.over);
  };

  // ---------------------------------------------------------------- Sektionen (sections.ts, Server: sections.py)
  /** Sektionen gibt es zuerst nur in der Expertenansicht; in der einfachen Ansicht stehen alle Einträge lose da. */
  private get sectionsOn(): boolean { return !isSimple(); }
  /** Sektionen und Projekte des gewählten Modus (Chat | Code): jedes gehört genau einem. */
  private get sections(): any[] { return inModeItems(store.data?.sections, this.mode); }
  private get projects(): any[] { return inModeItems(store.data?.projects, this.mode); }
  /** Projekte, in die dieser Chat passt (Chats in Chat-Projekte, Code-Sessions in Code-Projekte). */
  private projectsFor(c: any): any[] { return inModeItems(store.data?.projects, isCodeKind(c?.kind) ? "code" : "chat"); }

  /** „In Code verschieben“ / „In Chat verschieben“ für ein Projekt oder eine Sektion (der Inhalt zieht mit, siehe mode/set). */
  private modeEntry(kind: "project" | "section", item: any) {
    if (!codeVisible()) return nothing;
    const to: SideMode = itemMode(item) === "code" ? "chat" : "code";
    return html`<button class="mi" data-close @click=${() => this.setItemMode(kind, item, to)}>${icon("swap", 18)}
      <span class="grow">${to === "code" ? t("In Code verschieben") : t("In Chat verschieben")}</span></button>`;
  }
  private async setItemMode(kind: "project" | "section", item: any, mode: SideMode) {
    try {
      await store.api.ws("mode/set", { kind, item_id: item.id, mode });
      store.notify(mode === "code" ? t("In Code verschoben") : t("In Chat verschoben"));
    } catch (e: any) { store.notify(String(e?.message || e)); }
  }
  /** Name der Sektion, in der gerade der Titel bearbeitet wird. */
  @state() private renamingSection: string | null = null;

  private async assignSection(kind: "project" | "chat", id: string, sid: string) {
    try {
      await store.api.ws("section/assign", { kind, item_id: id, section_id: sid || null });
      const name = this.sections.find((s: any) => s.id === sid)?.name;
      store.notify(sid ? t("Nach „{s}“ verschoben", { s: name || "" }) : t("Aus der Sektion entfernt"));
    } catch (e: any) { store.notify(String(e?.message || e)); }
  }

  /** „+“: legt eine Sektion an und öffnet gleich das Feld für den Namen. */
  /** Das Feld für den Namen erscheint erst, wenn die Sektion in den Daten ist; `updated()` setzt dann den Fokus (focusRename). */
  private focusRename = false;
  private startSectionRename(id: string) { this.renamingSection = id; this.focusRename = true; }

  private async newSection() {
    try {
      const s = await store.api.ws("section/save", { section: { name: t("Neue Sektion"), mode: this.mode } });
      this.startSectionRename(s.id);
    } catch (e: any) { store.notify(String(e?.message || e)); }
  }

  private async saveSection(s: any, patch: Record<string, any>) {
    try { await store.api.ws("section/save", { section: { id: s.id, ...patch } }); }
    catch (e: any) { store.notify(String(e?.message || e)); }
  }

  private toggleSection(s: any) {
    const open = s.open === false;
    s.open = open;   // sofort sichtbar; der Server speichert es für alle Geräte
    this.requestUpdate();
    this.saveSection(s, { open });
  }

  private async finishSectionRename(s: any, value: string, save: boolean) {
    if (this.renamingSection !== s.id) return;   // Enter und anschließender Fokusverlust speichern nur einmal
    this.renamingSection = null;
    const v = value.trim();
    if (save && v && v !== s.name) await this.saveSection(s, { name: v });
  }

  private async deleteSection(s: any) {
    if (!(await confirmDialog(t("Sektion „{name}“ löschen? Die Projekte und Chats darin bleiben erhalten.", { name: s.name })))) return;
    try { await store.api.ws("section/delete", { section_id: s.id }); }
    catch (e: any) { store.notify(String(e?.message || e)); }
  }

  private moveSection(s: any, step: number) {
    store.api.ws("section/move", { section_id: s.id, step }).catch((e: any) => store.notify(String(e?.message || e)));
  }

  /** Rechtsklick auf eine Zeile (Chat, Projekt, Sektion) öffnet ihr ⋯-Menü an der Mauszeigerstelle. Mit Umschalt+Rechtsklick,
   *  in Eingabefeldern und auf Geräten ohne Maus (dort gilt langes Halten) bleibt es beim Menü des Browsers. */
  private ctxMenu = (e: MouseEvent) => {
    if (e.shiftKey || (e.target as HTMLElement).closest("input, textarea, a, .more")) return;
    if (!matchMedia("(hover: hover) and (pointer: fine)").matches) return;
    const menu = (e.currentTarget as HTMLElement).querySelector(".st > .more") as any;
    if (!menu?.openAt) return;
    e.preventDefault(); e.stopPropagation();
    menu.openAt(e.clientX, e.clientY);
  };

  /** Eine Sektion auf den Platz einer anderen ziehen (die Reihenfolge ist von Hand, nicht nach Aktivität). */
  private dropSection(id: string, targetSec: string) {
    const ids = this.sections.map((s: any) => s.id);
    const from = ids.indexOf(id), to = ids.indexOf(targetSec);
    if (from < 0 || to < 0 || from === to) return;
    this.moveSection({ id }, to - from);
  }

  // ---------------------------------------------------------------- Projekte: Reihenfolge von Hand, Farbe
  /** Die Projekte einer Sektion (oder die losen) in der Reihenfolge der Seitenleiste. */
  private projectGroup(sectionId: string): any[] {
    const d = store.data; if (!d) return [];
    const g = group(this.modeChats(), this.projects, this.sections, this.sectionsOn);
    return sectionId ? g.sections.find(x => x.section.id === sectionId)?.projects || [] : g.projects;
  }

  private async saveProjectOrder(ids: string[]) {
    try { await store.api.ws("project/order", { ids }); } catch (e: any) { store.notify(String(e?.message || e)); }
  }

  /** Ein Projekt auf den Platz eines anderen ziehen; liegt es in einer anderen Sektion, wechselt es dorthin. */
  private async dropProject(id: string, targetId: string) {
    const target = (store.data?.projects || []).find((p: any) => p.id === targetId);
    const mine = (store.data?.projects || []).find((p: any) => p.id === id);
    if (!target || !mine || id === targetId) return;
    const sid = this.sectionsOn && this.sections.some((s: any) => s.id === target.section_id) ? target.section_id : "";
    const before = this.projectGroup(sid).map((p: any) => p.id);
    if ((mine.section_id || "") !== sid) await this.assignSection("project", id, sid);
    let ids: string[];
    if (before.includes(id)) ids = moveTo(before, id, targetId);
    else { ids = [...before]; ids.splice(Math.max(0, ids.indexOf(targetId)), 0, id); }
    await this.saveProjectOrder(ids);
  }

  /** Handy (kein Ziehen mit der Maus): ein Projekt einen Platz nach oben (-1) oder unten (1). */
  private stepProject(p: any, dir: number) {
    const sid = this.sections.some((s: any) => s.id === p.section_id) ? p.section_id : "";
    const ids = this.projectGroup(sid).map((x: any) => x.id), i = ids.indexOf(p.id), j = i + dir;
    if (i < 0 || j < 0 || j >= ids.length) return;
    this.saveProjectOrder(moveTo(ids, p.id, ids[j]));
  }

  private async saveProjectColor(p: any, color: string) {
    try { await store.api.ws("project/save", { project: { id: p.id, color } }); }
    catch (e: any) { store.notify(String(e?.message || e)); }
  }

  // ---------------------------------------------------------------- Hintergründe (backgrounds.ts, bgpicker.ts)
  /** Hintergründe gibt es zuerst nur in der Expertenansicht. */
  private get bgOn(): boolean { return !isSimple(); }
  @state() private bgPick: { kind: "chat" | "project" | "section"; id: string } | null = null;
  private bgOf(item: any): { cls: string; style: string } { return this.bgOn ? bgAttrs(item, imageUrl) : { cls: "", style: "" }; }
  /** Menüeintrag „Hintergrund …“: öffnet die Auswahl für Chat, Projekt oder Sektion. */
  private bgEntry(kind: "chat" | "project" | "section", item: any) {
    if (!this.bgOn) return nothing;
    return html`<button class="mi" data-close @click=${() => { this.bgPick = { kind, id: item.id }; }}>${icon("mdi:image-outline", 18)} <span class="grow">${t("Hintergrund")}</span></button>`;
  }
  /** Der Eintrag, dem die Auswahl gerade einen Hintergrund gibt – immer frisch aus dem Store (der Server meldet Änderungen zurück). */
  private bgItem(): any {
    const p = this.bgPick; const d = store.data; if (!p || !d) return null;
    return (p.kind === "chat" ? d.chats : p.kind === "project" ? d.projects : d.sections || []).find((x: any) => x.id === p.id) || null;
  }

  /** Untermenü „In Sektion verschieben“ für ein Projekt oder einen Chat ohne Projekt. */
  private sectionPicker(kind: "project" | "chat", item: any) {
    if (!this.sectionsOn || !this.sections.length) return nothing;
    return html`<lm-submenu>
      <button slot="trigger" class="mi">${icon("mdi:view-agenda-outline", 18)} <span class="grow">${t("In Sektion verschieben")}</span>${icon("right", 16)}</button>
      ${item.section_id ? html`<button class="mi" data-close @click=${() => this.assignSection(kind, item.id, "")}>${icon("close", 18)} ${t("Aus Sektion entfernen")}</button><div class="msep"></div>` : nothing}
      ${this.sections.map((s: any) => html`<button class="mi ${item.section_id === s.id ? "sel" : ""}" data-close @click=${() => this.assignSection(kind, item.id, s.id)}>
        ${colorDot(s.color, 10)}<span class="grow ellipsis">${s.name}</span>${item.section_id === s.id ? icon("check", 16) : nothing}</button>`)}
    </lm-submenu>`;
  }

  /**
   * Reihenfolge in allen ⋯-Menüs (Chat, Projekt, Sektion): Anheften (nur Chats) · Umbenennen · Farbe · Hintergrund ·
   * Verschieben (Projekt, Sektion) · Trennlinie · Löschen. Nicht jeder Eintrag passt zu jedem Ding, die Folge bleibt.
   */
  /** Menü einer Sektion: Umbenennen, Farbe, Hintergrund, Löschen. Die Reihenfolge ändert man durch Ziehen. */
  private sectionMenu(s: any, i: number, n: number) {
    return html`<lm-menu class="more" direction="down" align="right" @click=${(e: Event) => e.stopPropagation()}>
      <button slot="trigger" class="iconbtn" title=${t("Sektion")}>${icon("dots", 16)}</button>
      <button class="mi" data-close @click=${() => this.startSectionRename(s.id)}>${icon("edit", 18)} ${t("Umbenennen")}</button>
      ${this.colorMenu(s, (color) => this.saveSection(s, { color }))}
      ${this.bgEntry("section", s)}
      ${this.modeEntry("section", s)}
      ${i > 0 ? html`<button class="mi touchonly" data-close @click=${() => this.moveSection(s, -1)}>${icon("up", 18)} ${t("Sektion nach oben")}</button>` : nothing}
      ${i < n - 1 ? html`<button class="mi touchonly" data-close @click=${() => this.moveSection(s, 1)}>${icon("arrowDown", 18)} ${t("Sektion nach unten")}</button>` : nothing}
      <div class="msep"></div>
      <button class="mi" style="color:var(--lm-err)" data-close @click=${() => this.deleteSection(s)}>${icon("trash", 18)} ${t("Löschen")}</button>
    </lm-menu>`;
  }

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
    const projects = this.projectsFor(c);
    return html`<div class="sheet" @click=${(e: Event) => e.target === e.currentTarget && (this.moveSheet = null)}>
      <div class="sheetcard">
        <div class="row"><b class="grow ellipsis">${t("Chat verschieben")}</b>
          <button class="iconbtn" @click=${() => (this.moveSheet = null)}>${icon("close", 18)}</button></div>
        <div class="hint ellipsis" style="margin-bottom:6px">${c?.title || t("Neuer Chat")}</div>
        <button class="mi" @click=${() => { this.moveSheet = null; this.moveChat(c.id, null); }}>${icon("chat", 18)} ${t("Ohne Projekt")}</button>
        ${projects.map((p: any) => html`<button class="mi ${c?.project_id === p.id ? "sel" : ""}" @click=${() => { this.moveSheet = null; this.moveChat(c.id, p.id); }}>
          ${icon("project", 18)} <span class="grow ellipsis">${p.name}</span>${c?.project_id === p.id ? icon("check", 16) : nothing}</button>`)}
        ${!projects.length ? html`<div class="hint" style="padding:8px 10px">${t("Noch keine Projekte angelegt.")}</div>` : nothing}
        ${this.sheetSections(c && !c.project_id ? "chat" : null, c)}
      </div></div>`;
  }

  /** Sektionen in einem Auswahlblatt (Handy): für Projekte und Chats ohne Projekt; sonst nichts. */
  private sheetSections(kind: "project" | "chat" | null, item: any) {
    if (!kind || !this.sectionsOn || !this.sections.length) return nothing;
    const close = () => { this.moveSheet = null; this.secSheet = null; };
    return html`<div class="rh" style="padding:10px 10px 2px">${t("Sektionen")}</div>
      <button class="mi" @click=${() => { close(); this.assignSection(kind, item.id, ""); }}>${icon("close", 18)} ${t("Ohne Sektion")}${!item.section_id ? html`<span class="grow"></span>${icon("check", 16)}` : nothing}</button>
      ${this.sections.map((s: any) => html`<button class="mi ${item.section_id === s.id ? "sel" : ""}" @click=${() => { close(); this.assignSection(kind, item.id, s.id); }}>
        ${colorDot(s.color, 10)}<span class="grow ellipsis">${s.name}</span>${item.section_id === s.id ? icon("check", 16) : nothing}</button>`)}`;
  }

  /** Handy: langes Halten auf einem Projekt – in eine Sektion legen. */
  private secSheetView() {
    const p = this.secSheet?.item;
    return html`<div class="sheet" @click=${(e: Event) => e.target === e.currentTarget && (this.secSheet = null)}>
      <div class="sheetcard">
        <div class="row"><b class="grow ellipsis">${t("Projekt einer Sektion zuordnen")}</b>
          <button class="iconbtn" @click=${() => (this.secSheet = null)}>${icon("close", 18)}</button></div>
        <div class="hint ellipsis" style="margin-bottom:6px">${p?.name}</div>
        ${this.sheetSections("project", p)}
      </div></div>`;
  }

  // ---------------------------------------------------------------- multi-select (only offered for long lists)
  private static readonly SELECT_FROM = 10;  // more than this many chats -> selection mode is offered
  @state() private selecting = false;
  @state() private selected: Set<string> = new Set();

  private get selectableChats(): any[] {
    // Teilaufgaben gehen mit ihrem Hauptchat (Löschen nimmt sie mit)
    return (store.data?.chats || []).filter((c: any) => inMode(c, this.mode) && !c.parent_id);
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

  /** Eine Projektzeile mit ihren Chats (aufgeklappt). Projekte lassen sich in Sektionen ziehen und über das Menü einsortieren. */
  private projectBlock(p: any, cur: string, curProj: string) {
    const chatsOf = this.modeChats().filter((c: any) => c.project_id === p.id && !c.parent_id);
    const open = projectOpen(p.id, { opened: this.openProjects, closed: this.closedProjects }, curProj);
    const sortable = this.sectionsOn;   // Projekte lassen sich ziehen: in Sektionen und auf den Platz anderer Projekte
    const list = chatsOf;
    const bg = this.bgOf(p);
    return html`<div class="pj ${p.id === curProj && this.path[0] === "project" ? "on" : ""} ${this.drag?.over === p.id ? "drop" : ""} ${this.drag?.kind === "project" && this.drag.chatId === p.id ? "drag" : ""} ${bg.cls}" style=${bg.style}
        data-drop=${p.id} title=${t("Chat hierher ziehen")} @contextmenu=${this.ctxMenu}
        @pointerdown=${(e: PointerEvent) => sortable && this.dragStart(e, p, "project")}>
        <button class="iconbtn chev" @click=${(e: Event) => { e.stopPropagation(); this.toggleProject(p.id); }} title=${open ? t("Zuklappen") : t("Aufklappen")}>${icon(open ? "down" : "right", 16)}</button>
        <span class="grow ellipsis" @click=${() => this.openProject(p.id)}>${icon("project", 16)} ${p.name} ${colorDot(p.color, 8)}</span>
        <span class="st">${this.statusDot(this.statusOfAll(list))}${this.sectionsOn ? html`<lm-menu class="more" direction="down" align="right" @click=${(e: Event) => e.stopPropagation()}>
          <button slot="trigger" class="iconbtn" title=${t("Projekt")}>${icon("dots", 16)}</button>
          ${this.colorMenu(p, (color) => this.saveProjectColor(p, color))}
          ${this.bgEntry("project", p)}
          ${this.sectionPicker("project", p)}
          ${this.modeEntry("project", p)}
          <button class="mi touchonly" data-close @click=${() => this.stepProject(p, -1)}>${icon("up", 18)} ${t("Projekt nach oben")}</button>
          <button class="mi touchonly" data-close @click=${() => this.stepProject(p, 1)}>${icon("arrowDown", 18)} ${t("Projekt nach unten")}</button>
        </lm-menu>` : nothing}</span></div>
      ${open ? html`<div class="pjc ${this.drag?.over === p.id ? "drop" : ""}" data-drop=${p.id}>${list.slice(0, 8).map((c: any) => this.treeRows(c, cur))}
        ${list.length > 8 ? html`<div class="rc more-all" @click=${() => navigate(`/project/${p.id}`)}>${t("Alle anzeigen")} (${list.length})</div>` : nothing}
        ${!list.length ? html`<div class="hint" style="padding:4px 10px 6px 30px">${t("Noch keine Chats")}</div>` : nothing}</div>` : nothing}`;
  }

  /** Das Projekt öffnen – außer der Klick folgt auf Ziehen oder langes Halten. */
  private openProject(id: string) {
    if (this.suppressClick) { this.suppressClick = false; return; }
    navigate(`/project/${id}`);
  }

  private currentIds(): { cur: string; curProj: string } {
    const cur = this.path[0] === "chat" ? this.path[1] : "";
    return { cur, curProj: this.currentProject() };
  }

  /** Chats des gewählten Modus (Chat | Code, codemode.ts); Projekte, Sektionen und „Zuletzt“ zeigen nur diese. */
  private modeChats(): any[] {
    const mode = this.mode;
    return (store.data?.chats || []).filter((c: any) => inMode(c, mode));
  }

  /** Projekte ohne Sektion. */
  private projectTree() {
    const d = store.data; if (!this.projects.length) return nothing;
    const { cur, curProj } = this.currentIds();
    const g = group(this.modeChats(), this.projects, this.sections, this.sectionsOn);
    if (!g.projects.length) return nothing;
    return html`<div class="rh">${t("Projekte")}</div>${g.projects.map((p: any) => this.projectBlock(p, cur, curProj))}`;
  }

  /** Sektionen: je eine Kopfzeile (auf/zu, Name, Menü) mit ihren Projekten und Chats ohne Projekt. Nur in der Expertenansicht. */
  private sectionTree() {
    const d = store.data; if (!d || !this.sectionsOn) return nothing;
    const { cur, curProj } = this.currentIds();
    const g = group(this.modeChats(), this.projects, this.sections, true);
    const showNone = this.drag && this.drag.kind !== "section" && (this.drag.kind === "project" || !(d.chats.find((c: any) => c.id === this.drag!.chatId)?.project_id));
    const zone = showNone ? html`<div class="rc dropzone ${this.drag!.over === secTarget("none") ? "drop" : ""}" data-drop=${secTarget("none")}>
      ${icon("project", 15)}<span class="grow ellipsis">${t("Ohne Sektion")}</span></div>` : nothing;
    return html`<div class="rh sech">${t("Sektionen")}
        <button class="iconbtn" title=${t("Neue Sektion")} @click=${() => this.newSection()}>${icon("plus", 15)}</button></div>${zone}
      ${g.sections.map(({ section: s, projects, chats }, i) => {
        const open = s.open !== false, target = secTarget(s.id), drop = this.drag?.over === target;
        const renaming = this.renamingSection === s.id;
        const bg = this.bgOf(s);
        const secChats = [...projects.flatMap((p: any) => this.modeChats().filter((c: any) => c.project_id === p.id && !c.parent_id)), ...chats];
        return html`<div class="sg"><div class="sec ${drop ? "drop" : ""} ${this.drag?.kind === "section" && this.drag.chatId === s.id ? "drag" : ""} ${bg.cls}" style=${bg.style} data-drop=${target} @contextmenu=${this.ctxMenu}
            @click=${() => { if (this.suppressClick) { this.suppressClick = false; return; } if (!renaming) this.toggleSection(s); }}
            @pointerdown=${(e: PointerEvent) => !renaming && this.sections.length > 1 && this.dragStart(e, s, "section")}>
            <button class="iconbtn chev" @click=${(e: Event) => { e.stopPropagation(); this.toggleSection(s); }} title=${open ? t("Zuklappen") : t("Aufklappen")}>${icon(open ? "down" : "right", 16)}</button>
            ${renaming ? html`<input class="rn rns" .value=${s.name} maxlength="60" aria-label=${t("Umbenennen")}
                @click=${(e: Event) => e.stopPropagation()}
                @keydown=${(e: KeyboardEvent) => { e.stopPropagation();
                  if (e.key === "Enter") this.finishSectionRename(s, (e.target as HTMLInputElement).value, true);
                  else if (e.key === "Escape") this.finishSectionRename(s, "", false); }}
                @blur=${(e: Event) => this.finishSectionRename(s, (e.target as HTMLInputElement).value, true)} />`
              : html`<span class="nm ellipsis">${colorDot(s.color, 8)}<span class="ellipsis">${s.name}</span></span>`}
            <span class="cnt">${projects.length + chats.length || ""}</span>
            <span class="st">${this.statusDot(this.statusOfAll(secChats))}${this.sectionMenu(s, i, g.sections.length)}</span></div>
          ${open ? html`<div class="secc ${drop ? "drop" : ""}" data-drop=${target}>
            ${projects.map((p: any) => this.projectBlock(p, cur, curProj))}${chats.map((c: any) => this.treeRows(c, cur))}
            ${!projects.length && !chats.length ? html`<div class="hint" style="padding:4px 10px 6px">${t("Leer – Projekte oder Chats hierher ziehen.")}</div>` : nothing}</div>` : nothing}</div>`;
      })}`;
  }

  /** Angeheftete Chats (immer ganz oben, auch wenn sie in einer Sektion liegen). */
  private pinnedBlock() {
    const d = store.data; if (!d) return nothing;
    const g = group(this.modeChats(), this.projects, this.sections, this.sectionsOn);
    const cur = this.path[0] === "chat" ? this.path[1] : "";
    return g.pinned.length ? html`<div class="rh">${t("Angeheftet")}</div>${g.pinned.map((c: any) => this.treeRows(c, cur))}` : nothing;
  }

  // ---------------------------------------------------------------- Status-Punkte (status.ts)
  /** Status eines Chats: wartet auf deine Eingabe, Fehler, arbeitet oder ungelesen. */
  private statusOf(c: any): Status {
    const st = c.sub_status;
    return chatStatus({ action: this.waitsForMe(c.id) || st === "wartet" || st === "grenze", working: !!store.runs[c.id],
      error: st === "fehler" && !store.runs[c.id], unread: this.unread(c) });
  }
  /** Der Chat samt seinen Teilaufgaben (beide Ebenen). */
  private statusDeep(c: any): Status {
    return rollup([this.statusOf(c), ...this.subsOf(c.id).flatMap((s: any) => [this.statusOf(s), ...this.subsOf(s.id).map((k: any) => this.statusOf(k))])]);
  }
  private statusOfAll(chats: any[]): Status { return rollup(chats.map((c: any) => this.statusDeep(c))); }
  /** Der Punkt ganz rechts in der Zeile; beim Überfahren wird daraus das Menü (⋯). */
  private statusDot(s: Status) {
    const label: Record<string, string> = { working: t("Läuft"), unread: t("Neu seit deinem letzten Blick"), action: t("Wartet auf deine Freigabe"), error: t("Fehler") };
    return s ? html`<span class="sd ${s}" title=${label[s]}></span>` : nothing;
  }

  /** Eingeklappte Leiste: ein Punkt für alle Chats des Modus; Klick klappt die Leiste auf. */
  private collapsedStatus() {
    const s = this.statusOfAll(this.modeChats().filter((c: any) => !c.parent_id));
    return s ? html`<button class="iconbtn colst" title=${t("Seitenleiste")} @click=${this.toggleCollapse}>${this.statusDot(s)}</button>` : nothing;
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

  /** Untermenü „Farbe“: zwölf Grundfarben als Marke (colors.ts), zum Wiederfinden, Filtern und Sortieren in der Suche.
   *  Für Chat, Projekt und Sektion gleich; `set` speichert (leer = Farbe entfernen). */
  private colorMenu(c: any, set: (color: string) => any) {
    return html`<lm-submenu>
      <button slot="trigger" class="mi">${icon("mdi:palette-outline", 18)} <span class="grow">${t("Farbe")}</span>${colorDot(c.color, 10)}${icon("right", 16)}</button>
      ${COLORS.map(k => html`<button class="mi" data-close @click=${() => set(k)}>${colorDot(k, 12)} <span class="grow">${colorLabel(k)}</span>${c.color === k ? icon("check", 16) : nothing}</button>`)}
      ${c.color ? html`<div class="msep"></div><button class="mi" data-close @click=${() => set("")}>${icon("close", 18)} ${t("Keine Farbe")}</button>` : nothing}
    </lm-submenu>`;
  }

  private chatRow(c: any, cur: string, tree?: { open: boolean; toggle: () => void }) {
    const unread = this.unread(c);
    const projects = this.projectsFor(c);
    const sub = !!c.parent_id;
    const renaming = this.renaming === c.id;
    const bg = this.bgOf(c);
    return html`<div class="rc ${c.id === cur ? "on" : ""} ${sub ? "sub" : ""} ${this.drag?.chatId === c.id ? "drag" : ""} ${bg.cls}" style=${bg.style}
        @click=${() => !renaming && this.openChat(c.id)} @contextmenu=${this.ctxMenu} @pointerdown=${(e: PointerEvent) => !sub && !renaming && this.dragStart(e, c)}>
      ${sub ? html`<span class="muted" title=${t("Teilaufgabe")}>${icon("subtask", 15)}</span>` : nothing}
      ${renaming ? html`<input class="rn" .value=${c.title || ""} maxlength="200" aria-label=${t("Umbenennen")}
          @click=${(e: Event) => e.stopPropagation()}
          @keydown=${(e: KeyboardEvent) => { e.stopPropagation();
            if (e.key === "Enter") this.finishRename(c, (e.target as HTMLInputElement).value, true);
            else if (e.key === "Escape") this.finishRename(c, "", false); }}
          @blur=${(e: Event) => this.finishRename(c, (e.target as HTMLInputElement).value, true)} />`
        : html`${colorBar(c.color)}<span class="grow ellipsis ${unread ? "unread" : ""}">${c.title || t("Neuer Chat")}</span>`}

      ${tree ? html`<button class="iconbtn subt" title=${tree.open ? t("Teilaufgaben zuklappen") : t("Teilaufgaben aufklappen")}
        @click=${(e: Event) => { e.stopPropagation(); tree.toggle(); }}>${icon(tree.open ? "down" : "right", 15)}</button>` : nothing}
      <span class="st">${this.statusDot(this.statusDeep(c))}<lm-menu class="more" direction="down" align="right" @click=${(e: Event) => e.stopPropagation()}><button slot="trigger" class="iconbtn">${icon("dots", 16)}</button>
        ${sub ? nothing : html`<button class="mi" data-close @click=${() => store.api.ws("chat/update", { chat_id: c.id, pinned: !c.pinned })}>${icon(c.pinned ? "pinOff" : "pin", 18)} ${c.pinned ? t("Lösen") : t("Anheften")}</button>`}
        <button class="mi" data-close @click=${() => this.startRename(c)}>${icon("edit", 18)} ${t("Umbenennen")}</button>
        ${this.colorMenu(c, (color) => store.api.ws("chat/update", { chat_id: c.id, color }).catch((e: any) => store.notify(e.message)))}
        ${sub ? nothing : this.bgEntry("chat", c)}
        ${projects.length && !sub ? html`<lm-submenu>
          <button slot="trigger" class="mi">${icon("mdi:folder-move-outline", 18)} <span class="grow">${t("In Projekt verschieben")}</span>${icon("right", 16)}</button>
          ${c.project_id ? html`<button class="mi" data-close @click=${() => this.moveChat(c.id, null)}>${icon("close", 18)} ${t("Aus Projekt entfernen")}</button><div class="msep"></div>` : nothing}
          ${projects.map((p: any) => html`<button class="mi ${c.project_id === p.id ? "sel" : ""}" data-close @click=${() => this.moveChat(c.id, p.id)}>${icon("project", 18)} <span class="grow ellipsis">${p.name}</span>${c.project_id === p.id ? icon("check", 16) : nothing}</button>`)}
        </lm-submenu>` : nothing}
        ${sub || c.project_id ? nothing : this.sectionPicker("chat", c)}
        <div class="msep"></div>
        <button class="mi" style="color:var(--lm-err)" data-close @click=${async () => { if (await confirmDialog(t("„{name}“ löschen?", { name: c.title || t("Neuer Chat") }))) { await store.api.ws("chat/delete", { chat_id: c.id }); if (c.id === cur) navigate("/"); } }}>${icon("trash", 18)} ${t("Löschen")}</button>
      </lm-menu></span></div>`;
  }

  /** So viele Einträge zeigt „Zuletzt“, bis man „Alle anzeigen“ wählt. */
  private static readonly RECENT_MAX = 50;
  @state() private recentAll = false;

  private recents() {
    const d = store.data; if (!d) return nothing;
    if (this.selecting) {
      const all = [...this.selectableChats].sort((a: any, b: any) => (b.updated || 0) - (a.updated || 0));
      return html`${this.selectionBar()}${all.map((c: any) => this.selectRow(c))}`;
    }
    const cur = this.path[0] === "chat" ? this.path[1] : "";
    // „Angeheftet“ steht darüber (pinnedBlock), Chats von Projekten unter ihrem Projekt, Chats von Sektionen in ihrer
    // Sektion; „Zuletzt“ zeigt den Rest – alles nur aus dem gewählten Modus (Chat | Code)
    const rest = group(this.modeChats(), this.projects, this.sections, this.sectionsOn).recent;    const row = (c: any) => this.treeRows(c, cur);
    const zone = this.drag && this.drag.kind === "chat" ? html`<div class="rc dropzone ${this.drag.over === "none" ? "drop" : ""}" data-drop="none">
      ${icon("chat", 15)}<span class="grow ellipsis">${t("Ohne Projekt")}</span></div>` : nothing;
    // Lange Listen: erst die neuesten RECENT_MAX zeichnen (die Leiste zeichnet bei jeder Änderung neu), der offene Chat
    // bleibt immer sichtbar; „Alle anzeigen“ klappt den Rest auf
    const shown = this.recentAll || rest.length <= LLMitMirPanel.RECENT_MAX ? rest
      : rest.filter((c: any, i: number) => i < LLMitMirPanel.RECENT_MAX || c.id === cur);
    const more = rest.length - shown.length;
    return html`<div class="rh">${t("Zuletzt")}</div>${zone}${rest.length ? shown.map(row) : html`<div class="hint" style="padding:4px 10px">${this.mode === "code" ? t("Keine Code-Sessions") : t("Keine Chats")}</div>`}
      ${more > 0 ? html`<div class="rc more-all" @click=${() => { this.recentAll = true; }}>${t("Alle anzeigen")} (${rest.length})</div>` : nothing}`;
  }

  private sidebar() {
    const d = store.data; const p = this.path[0] || ""; const mode = this.mode;
    const pop = this.pop.popup ? splitPath(this.pop.popup)[0] : "";
    const running = Object.keys(store.runs).length;
    const q = d?.queue || {};
    const taskBusy = (q.running ? 1 : 0) + Object.keys(q.position || {}).length;
    // eigene Modell-Kacheln, deren letzter Lauf fehlgeschlagen ist
    const boardErrors = (d?.boards?.tiles || []).filter((x: any) => x.rights?.owner && x.task?.last_run?.status === "error").length;
    const ni = (route: string, ic: string, label: string, active: boolean, badge?: any) =>
      html`<button class="ni ${active ? "on" : ""}" title=${label} @click=${() => navigate(route)}>${icon(ic)}<span class="lbl">${label}</span>${badge ? html`<span class="badge">${badge}</span>` : nothing}</button>`;
    const waiting = modeWaiting(d?.chats || [], store.permissions);
    const melde = meldeBadge(d?.meldungen);   // offene Meldungen für Admins (meldestelle.ts)
    const modeBtn = (m: SideMode, ic: string, label: string) => html`<button class=${mode === m ? "on" : ""} aria-pressed=${mode === m} title=${label} aria-label=${waiting[m] ? `${label} – ${t("Wartet auf deine Freigabe")}` : label}
          @click=${() => this.setMode(m)}>${icon(ic, 18)}${waiting[m] ? html`<span class="wdot"></span>` : nothing}</button>`;
    return html`<nav class="${mode === "code" ? "code" : ""} ${this.collapsed && !this.small ? "col" : ""} ${this.drawer ? "open" : ""} ${this.drag ? "dragging" : ""} ${this.sizing ? "sizing" : ""}" style="--nav-w:${this.navW}px">
      <div class="grip" role="separator" aria-orientation="vertical" tabindex="0" aria-label=${t("Breite der Seitenleiste")} title=${t("Zum Ändern der Breite ziehen, Doppelklick setzt sie zurück")}
        aria-valuemin=${NAV_MIN} aria-valuemax=${NAV_MAX} aria-valuenow=${this.navW}
        @pointerdown=${this.gripDown} @keydown=${this.gripKey} @dblclick=${this.gripReset}></div>
      <div class="brand"><div class="brandin">${this.small ? html`<button class="iconbtn" title="Home Assistant" @click=${this.haMenu}>${icon("mdi:home-assistant")}</button>` : nothing}
        <lm-spark size="22" .active=${running > 0}></lm-spark><b class="grow">LLMitMir</b>
        ${codeVisible() ? html`<span class="modesw" role="group" aria-label=${t("Chat oder Code")}>
          ${modeBtn("chat", "chat", t("Chat"))}${modeBtn("code", "code", t("Code"))}</span>` : nothing}
        <button class="iconbtn tog" title=${t("Seitenleiste")} @click=${this.toggleCollapse}>${icon(this.small ? "close" : "sidebar")}</button></div></div>
      <div class="nv">
        ${mode === "code"
          ? html`<button class="ni new" title=${t("Neue Code-Session")} @click=${() => navigate("/code")}><span class="plus">${icon("plus", 18)}</span><span class="lbl">${t("Neue Code-Session")}</span></button>`
          : html`<button class="ni new" title=${t("Neuer Chat")} @click=${() => navigate("/")}><span class="plus">${icon("plus", 18)}</span><span class="lbl">${t("Neuer Chat")}</span></button>
        ${ni("/voice", "voice", t("Gespräch"), p === "voice")}`}
        <button class="ni ${this.searchOpen ? "on" : ""}" title=${t("Suchen ({key})", { key: searchKeyLabel() })} @click=${() => this.openSearch()}>
          ${icon("search")}<span class="lbl">${t("Suchen")}</span><span class="kbd">${searchKeyLabel()}</span></button>
        ${mode === "chat" ? ni("/dashboards", "dashboard", t("Dashboards"), p === "dashboards", boardErrors || null) : nothing}
        ${ni("/projects", "project", t("Projekte"), p === "projects" || p === "project")}
        ${ni("/tasks", "task", isSimple() ? t("Geplante Aufgaben") : t("Geplant"), p === "tasks" || p === "task", taskBusy || null)}
        ${ni("/plugins", "plugins", t("Plugins"), ["plugins", "skills", "skill", "credentials", "credential", "connectors"].includes(p))}
      </div>
      ${this.collapsed && !this.small ? this.collapsedStatus() : nothing}
      ${this.selecting ? nothing : this.selectStart()}
      <div class="recents">${this.selecting ? nothing : html`${this.pinnedBlock()}${this.sectionTree()}${this.projectTree()}`}${this.recents()}</div>
      <div class="foot"><span class="avatar">${(d?.user?.name || "?").slice(0, 1).toUpperCase()}</span>
        <span class="name grow ellipsis" style="font-size:13.5px">${d?.user?.name}</span>
        ${d?.user?.is_admin ? html`<button class="iconbtn ${pop === "admin" ? "on" : ""}" title=${melde ? t("Admin – Meldungen: {n}", { n: melde }) : t("Admin")}
          @click=${() => navigate("/admin")}>${icon("admin")}${melde ? html`<span class="abadge">${melde}</span>` : nothing}</button>` : nothing}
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
      // Code-Session beginnen; der frühere Weg /cowork führt hierher
      case "code": case "cowork": return this.wrap(html`<lm-home initialMode=${codeVisible() ? "code" : "chat"}></lm-home>`);
      case "projects": return this.wrap(html`<lm-projects></lm-projects>`);
      case "project": return this.wrap(html`<lm-project .projectId=${id}></lm-project>`);
      case "dashboards": return this.wrap(html`<lm-dashboards .boardKey=${id || ""}></lm-dashboards>`);
      case "tasks": return this.wrap(html`<lm-tasks></lm-tasks>`);
      case "task": return this.wrap(html`<lm-task .taskId=${id}></lm-task>`);
      // Plugins (plugins.ts): Konnektoren, Skills und Zugänge; die alten Wege führen auf den passenden Reiter
      case "plugins": return this.wrap(html`<lm-plugins .tab=${id || ""}></lm-plugins>`);
      case "skills": case "credentials": case "connectors": return this.wrap(html`<lm-plugins .tab=${p}></lm-plugins>`);
      case "skill": if (this.path[2] === "central") return this.wrap(html`<lm-central-skill .skillId=${id}></lm-central-skill>`);
        return this.wrap(html`<lm-skill .skillId=${id}
        .connectionId=${this.path[2] === "connector" ? this.path[3] || "" : ""}></lm-skill>`);
      case "credential": return this.wrap(html`<lm-credential .credId=${id} ?viaConnector=${this.path[2] === "connector"}></lm-credential>`);
      default: return this.wrap(html`<lm-home initialMode=${this.mode}></lm-home>`);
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
    // Startdaten unterwegs: schon die Form der Seite zeigen (skeleton.ts)
    if (!store.data) return html`<div class="app ${this.small ? "small" : ""}">${pageSkeleton(this.small)}</div>`;
    return html`<div class="app ${this.small ? "small" : ""}">
      ${this.sidebar()}
      ${this.small && this.drawer ? html`<div class="backdrop" @click=${() => (this.drawer = false)}></div>` : nothing}
      <main>${this.view()}${store.data.version ? html`<div class="ver">v${store.data.version}</div>` : nothing}</main></div>
      ${this.moveSheet ? this.moveSheetView() : nothing}${this.secSheet ? this.secSheetView() : nothing}
      ${this.bgPick && this.bgItem() ? html`<lm-popup open label=${t("Hintergrund")} width="520px" @close=${() => { this.bgPick = null; }}>
        <lm-bg-picker .kind=${this.bgPick.kind} .item=${this.bgItem()}></lm-bg-picker></lm-popup>` : nothing}
      ${this.popupView()}
      <lm-popup .open=${this.searchOpen} label=${t("Suchen")} width="720px" height="560px" @close=${() => { this.searchOpen = false; }}>
        <lm-search .open=${this.searchOpen}></lm-search>${this.searchOpen ? this.toastView() : nothing}</lm-popup>
      <!-- Höhe: untereinander passt sich das Popup dem Inhalt an (fit-content, bis zum Fensterrand; „auto“ würde das mittige
           Modal auf volle Höhe ziehen), damit es mit dem Textfeld wächst;
           nebeneinander ist es fest hoch, das Textfeld füllt die rechte Spalte (message.ts). -->
      <lm-popup .open=${this.msgOpen} label=${t("Nachricht schreiben")} width=${this.msgWide ? "1180px" : "760px"}
        place="center" height=${this.msgWide ? "860px" : "fit-content"} maxHeight="1600px" @close=${() => { this.msgOpen = false; }}>
        <lm-message .open=${this.msgOpen} .context=${this.msgCtx} @done=${() => { this.msgOpen = false; }}
          @layout=${(e: CustomEvent) => { this.msgWide = !!e.detail?.wide; }}></lm-message>${this.msgOpen && !this.searchOpen ? this.toastView() : nothing}</lm-popup>
      ${this.drag ? html`<div class="dragghost" style="left:${this.drag.x}px;top:${this.drag.y}px">${icon(this.drag.kind === "project" ? "project" : "chat", 15)}
        <span class="ellipsis">${this.drag.title}</span></div>` : nothing}
      ${store.newVersion && store.newVersion !== this.later ? html`<div class="update" role="status">
        <span>${t("LLMitMir wurde aktualisiert (Version {v}). Lade neu, damit du die neue Oberfläche bekommst.", { v: store.newVersion })}</span>
        <button class="btn primary" @click=${() => location.reload()}>${icon("retry", 16)} ${t("Neu laden")}</button>
        <button class="btn ghost" @click=${() => (this.later = store.newVersion)}>${t("Später")}</button></div>` : nothing}
      ${this.searchOpen || this.msgOpen || this.pop.popup ? nothing : this.toastView()}`;
  }
}

export { fmtTime };

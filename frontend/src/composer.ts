// The message composer: textarea, attachments, voice, mode, tools, model picker and usage meters.
import { inModeItems } from "./codemode";
import { LitElement, css, html, nothing } from "lit";
import { property, state, query } from "lit/decorators.js";
import { base, icon, menuItemStyles, fmtNum, fmtDuration, VoiceRecorder, safeElement, confirmDialog } from "./ui";
import { store, navigate } from "./api";
import { openSide } from "./splitview";
import { contextLimit, stepsLimit, fmtInt, fmtPct, limitRow, limitWarning, limitsCss, limitsTip, showAbsolute, usedFrac, userLimits } from "./limits";
import { t, tb, dateLocale, lang } from "./i18n";
import { speechLocale } from "./sttplan";
import { alternative, load, loadDot, type Role } from "./modelpick";
import { ortText } from "./chatklasse";
import { modellOrt } from "./klassenlogik";
import { confirmExternal, ext, fmtEur, isExternal, priceText, stepCost } from "./external";
import { confirmSwitch } from "./switchdialog";
import { tooSmall } from "./modelswitch";
import "./envpick";
import { favorites, menuSections, type Section } from "./modelgroups";
import { branchGone, folderDetails, folderLabel, hasFolder } from "./codemode";
import { MAX_FILE, UploadTask, tooLarge, tooLargeText } from "./uploadtask";
import "./uploadui";
import { isIncomplete, newChatSkills, parse as parseSlash, suggest as suggestSlash, type SlashCtx, type Suggestion } from "./slash";
import { browserErlaubt, sttOrt, type SttOrt } from "./sttort";

// Status lines while speech is transcribed, rotating every few seconds (English via i18n).
const TX_VERBS = ["Hört genau hin", "Sortiert Silben", "Fügt Wörter zusammen", "Entziffert Genuschel", "Setzt Satzzeichen",
  "Bringt es zu Papier"];

export interface SendDetail { text: string; files: File[]; model: string; mode: "chat" | "code"; tools: string[] | null; project_id: string | null; automode?: boolean; env?: any; env_extra?: any[];
  /** Upload der Anhänge: Fortschritt und Fehler zeigt das Eingabefeld (uploadui.ts). */
  upload?: UploadTask;
  /** Mit „/skill“ vor der ersten Nachricht vorgemerkte Skills (ADR-0022). */
  skills?: string[];
  /** Standard-Skills, die für diesen neuen Chat abgewählt sind. */
  skills_off?: string[]; }

const AUTO_OK = "llmitmir.automodeExplained";
/** Auto-Modus einschalten (ADR 0012): beim ersten Mal in diesem Browser mit Erklärung und Bestätigung. */
export async function confirmAutomode(): Promise<boolean> {
  try { if (localStorage.getItem(AUTO_OK) === "1") return true; } catch { /* storage blocked */ }
  const ok = await confirmDialog(t("Im Auto-Modus handelt LLMitMir, ohne zu fragen. Ein Wächter prüft jede schreibende Aktion, ob sie zu deinem Auftrag passt. Gefragt wird weiter bei Mails, Chatnachrichten und Einladungen, bei Änderungen an Skills, Aufgaben und Zugängen, beim Umschreiben der Git-Historie und bei allem, was sich nicht zurückholen lässt. Jede Entscheidung steht im Protokoll."), t("Auto-Modus einschalten"));
  if (ok) { try { localStorage.setItem(AUTO_OK, "1"); } catch { /* ignore */ } }
  return ok;
}

/** Entwürfe: halb getippter Text und Anhänge bleiben beim Wechseln erhalten – je Chat und
 *  je Startseite bzw. Projektseite (neuer Chat/neue Code-Session). Nur im Browser – nach einem Neuladen
 *  der Seite fängt alles leer an. */
const DRAFTS = new Map<string, { text: string; files: File[] }>();
/** Laufende oder gescheiterte Uploads je Entwurfsschlüssel – bleiben beim Wechseln des Chats erhalten. */
const UPLOADS = new Map<string, UploadTask>();

/** Schlüssel der Entwürfe für die Felder, in denen ein neuer Chat oder eine Code-Session beginnt. */
export const draftNew = "neu:startseite";
export const draftProject = (projectId: string) => `neu:projekt:${projectId}`;

@safeElement("lm-composer")
export class Composer extends LitElement {
  @property() placeholder = "";
  /** Chat oder Code – entscheidet der Schalter oben in der Seitenleiste (codemode.ts). */
  @property() mode: "chat" | "code" = "chat";
  /** Code: Umgebung (Ordner) der Session; mit `envChat` wechselt der Chip sie im laufenden Chat. */
  @property({ type: Object }) env: any = null;
  @property() envChat = "";
  /** Code: weitere Ordner der Session (ADR 0018) – neben dem Hauptordner, über „+“ hinzufügen. */
  @property({ type: Array }) envExtra: any[] = [];
  /** Ordner steht fest (Lauf einer Aufgabe, Teilaufgabe): der Chip zeigt ihn nur an. */
  @property({ type: Boolean }) envFixed = false;
  @property({ type: Boolean }) showProject = false;
  @property() projectId: string | null = null;
  @property() model = "";
  @property({ type: Boolean }) busy = false;
  @property({ type: Object }) chatUsage: any = null;
  /** Modellaufrufe der laufenden Antwort: {used, limit} */
  @property({ type: Object }) runSteps: { used: number; limit: number } | null = null;
  @property({ type: Array }) tools: string[] | null = null;
  @property({ type: Boolean }) big = false;
  /** Simple view: no model, tools or usage meters – the model is always chosen automatically. */
  @property({ type: Boolean }) simple = false;
  /** The chat already has messages (moving it to an external model sends the history along). */
  @property({ type: Boolean }) history = false;
  /** Kennung des Chats, wenn das Eingabefeld zu einem bestehenden Chat gehört (Prüfung vor dem Modellwechsel). */
  @property() chatId = "";
  /** Wo dieser Entwurf hingehört (Chat-Kennung, Startseite, Projektseite) – leer heißt: nichts merken. */
  @property() draftKey = "";
  /** „Schnell antworten“: ohne Denkphase – eine Eigenschaft des Chats, nicht der Installation. */
  @property({ type: Boolean }) noThinking = false;
  /** Effort dieses Chats ("" = Standard des Modells), nur bei Modellen mit `effort_levels` (effort.py). */
  @property() effort = "";
  /** Interne Daten im Verlauf: Grund, warum externe Modelle gesperrt sind (leer = frei, external.chatLock). */
  @property() lockText = "";
  /** Kurzer Grund an gesperrten Modellen im Menü, wenn die Datenklasse sperrt (chatklasse.klassenKurz). */
  @property() lockShort = "";
  /** Auto-Modus: "" = nicht verfügbar (keine Moduswahl), sonst "ask" oder "auto" (automode.py). */
  @property() automode: "" | "ask" | "auto" = "";
  @property({ type: Boolean }) autoPaused = false;
  @state() private text = "";
  /** Im Modellmenü aufgeklappte Gruppen, die der Admin eingeklappt starten lässt. */
  @state() private files: File[] = [];
  @state() private rec: VoiceRecorder | null = null;
  @state() private recStart = 0;
  @state() private recLevel = 0;
  @state() private transcribing = false;
  @state() private txStart = 0;
  @state() private txNow = 0;
  @state() private drag = false;
  @state() private dismissed = new Set<string>();
  /** Fehler vor dem Hochladen (Datei zu groß) – bleibt stehen, bis man ihn schließt. */
  @state() private uploadNote = "";
  private _uploadOff?: () => void;
  /** Slash-Befehle (ADR-0022): gewählter Vorschlag, Liste mit Escape geschlossen, vorgemerkte Skills für den neuen Chat. */
  @state() private slashSel = 0;
  @state() private slashOff = false;
  @state() private skillsNew: string[] = [];
  /** Standard-Skills (Einstellungen, Projekt), die für den neuen Chat abgewählt sind. */
  @state() private skillsOff: string[] = [];
  @query("textarea") private ta!: HTMLTextAreaElement;
  private _raf = 0;
  private _txTimer = 0;
  private _txRun = 0;
  private recCheck = false;   // fragt gerade nach, ob hier gesprochen werden darf

  static styles = [base, menuItemStyles, limitsCss, css`
    :host { display: block; container-type: inline-size; position: relative; }
    /* Slash-Befehle (ADR-0022): Liste über dem Eingabefeld */
    .slash { position: absolute; left: 8px; right: 8px; bottom: calc(100% + 6px); z-index: 20; max-height: 50vh; overflow-y: auto;
      background: var(--lm-raise); border: 1px solid var(--lm-line); border-radius: 14px; box-shadow: var(--lm-shadow); padding: 6px; }
    .slash .mi { width: 100%; } .slash .mi .hint { margin-left: 6px; }
    .slash .legend { padding: 6px 10px 2px; font-size: 12px; }
    .box { background: var(--lm-raise); border: 1px solid var(--lm-line); border-radius: 22px; box-shadow: var(--lm-shadow);
      padding: 12px 12px 8px 16px; transition: border-color .2s, box-shadow .2s; position: relative; }
    .box:focus-within { border-color: color-mix(in srgb, var(--lm-accent) 45%, var(--lm-line)); }
    .box.drag { border-color: var(--lm-accent); box-shadow: 0 0 0 4px var(--lm-accent-soft); }
    /* Safari: ein Textfeld mit Überlänge (Platzhalter, Zeilenhöhe) ließ sich leer seitlich und senkrecht schieben.
       Es scrollt nur, wenn der Text höher als 40 % des Fensters ist (autosize), und nie seitlich. */
    textarea { border: 0; background: transparent; padding: 4px 0; resize: none; min-height: 28px; max-height: 40vh; font-size: 16px;
      line-height: 1.5; box-shadow: none !important; overflow-x: hidden; overflow-y: hidden; overflow-wrap: anywhere; overscroll-behavior: contain; }
    .big textarea { min-height: 56px; }
    .bar { display: flex; align-items: center; gap: 4px; margin-top: 6px; flex-wrap: nowrap; }
    .send { width: 36px; height: 36px; border-radius: 11px; border: 0; background: var(--lm-accent); color: var(--lm-on-accent); display: grid;
      place-items: center; cursor: pointer; transition: transform .12s, background .15s, opacity .15s; flex: none; }
    .send:hover { background: var(--lm-accent-2); } .send:active { transform: scale(.94); }
    .send[disabled] { opacity: .35; cursor: default; }
    .send.stop { background: var(--lm-text); color: var(--lm-bg); }
    .send.mic { background: var(--lm-hover); color: var(--lm-text); }
    .envmain { flex: 0 1 auto; min-width: 44px; }   /* Ordner-Chip schrumpft zuerst, Modell und Mikrofon bleiben sichtbar */
    .xlist { display: contents; } .xmenu { display: none; } .xcount { cursor: pointer; padding: 2px 8px; background: transparent; }
    .xchip { display: inline-flex; align-items: center; gap: 4px; max-width: 220px; border: 1px dashed var(--lm-line); border-radius: 999px;
      padding: 2px 4px 2px 9px; font-size: 12.5px; color: var(--lm-muted); flex: none; }
    .xchip button { border: 0; background: none; color: inherit; cursor: pointer; display: grid; padding: 1px; border-radius: 50%; }
    .xchip button:hover { background: var(--lm-hover); color: var(--lm-text); }
    .xchip { cursor: default; } .hint.pre { white-space: pre-line; }
    .xchip.gone { border-style: solid; border-color: var(--lm-err); color: var(--lm-err); }   /* Branch gelöscht (code_status) */
    .send + .send { margin-left: 4px; }
    .seg { display: inline-flex; background: var(--lm-hover); border-radius: 10px; padding: 3px; gap: 2px; }
    .seg button { border: 0; background: none; padding: 5px 10px; border-radius: 8px; cursor: pointer; font-size: 13px; color: var(--lm-muted);
      display: inline-flex; gap: 5px; align-items: center; }
    .seg button.on { background: var(--lm-raise); color: var(--lm-text); box-shadow: 0 1px 3px rgba(0,0,0,.08); }
    .model { display: inline-flex; align-items: center; gap: 4px; border: 0; background: none; color: var(--lm-muted); font-size: 13px;
      padding: 6px 8px; border-radius: 9px; cursor: pointer; max-width: 210px; }
    .model:hover { background: var(--lm-hover); color: var(--lm-text); }
    .model.auto { color: var(--lm-accent); }
    /* Hinweis ueber dem Eingabefeld: Text bekommt mindestens 12em, der Knopf rutscht
       sonst in die naechste Zeile statt den Text auf ein Wort je Zeile zu quetschen */
    .bhint { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 10px; margin: 0 6px 8px; padding: 9px 10px 9px 12px;
      border-radius: 14px; font-size: 13.5px; background: color-mix(in srgb, var(--lm-warn) 12%, var(--lm-panel));
      border: 1px solid color-mix(in srgb, var(--lm-warn) 35%, var(--lm-line)); color: var(--lm-text); animation: fadeIn .2s; }
    .bhint > svg { color: var(--lm-warn); flex: none; }
    .bhint > .grow { flex: 1 1 12em; min-width: 0; }
    .bhint .btn { white-space: nowrap; flex: 0 0 auto; max-width: 100%; overflow: hidden; text-overflow: ellipsis; }
    .bhint .iconbtn { flex: none; }
    /* Schmal: Symbol, Text und Schliessen in der ersten Zeile, der Knopf darunter –
       sonst quetscht der Knopf den Text auf ein Wort je Zeile */
    @container (max-width: 520px) {
      .bhint { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; align-items: start; }
      .bhint > .grow { grid-column: 2; }
      .bhint .btn { grid-column: 2; justify-self: start; margin-top: 2px; }
      .bhint .iconbtn { grid-column: 3; grid-row: 1; }
    }
    .files { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 8px; }
    .file { display: inline-flex; align-items: center; gap: 6px; background: var(--lm-hover); border-radius: 10px; padding: 5px 6px 5px 10px;
      font-size: 12.5px; max-width: 240px; animation: fadeIn .2s; }
    .file button { border: 0; background: none; cursor: pointer; color: var(--lm-muted); display: grid; }
    .meter { display: inline-flex; align-items: center; gap: 2px; border: 0; background: none; padding: 6px; border-radius: 9px; cursor: pointer; }
    .meter:hover { background: var(--lm-hover); }
    .stats { padding: 4px 6px 2px; font-size: 13px; display: grid; gap: 8px; width: min(272px, calc(100vw - 40px)); box-sizing: border-box; text-align: left; }
    .stats .mh { padding: 6px 4px 0; }
    .stats .mh.top { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; }
    .stats .all { border: 0; background: none; padding: 0; cursor: pointer; font: inherit; font-size: 12.5px; text-transform: none;
      letter-spacing: 0; color: var(--lm-accent); white-space: nowrap; }
    .stats .all:hover { text-decoration: underline; }
    /* Modellmenü: schmal, scrollt nur ohne Platz; Zeilen kompakt; Trennlinien eingerückt */
    .mmenu { --menu-min-w: 220px; --menu-max-w: 272px; --menu-max-h: calc(100dvh - 24px); --sub-min-w: 220px; --sub-max-w: 272px; }
    .mi.mm { padding: 6px 8px; gap: 8px; font-size: 13.5px; border-radius: 8px; }
    .mi.mm .sub { font-size: 11.5px; line-height: 1.35; margin-top: 1px; }
    .mi.mm .badge { font-size: 10.5px; padding: 0 5px; }
    .msep.ind { margin: 4px 12px; }
    .stats .lims { padding: 0 4px; gap: 12px; }
    .stats .hint { padding: 0 4px; }
    .stats .more-nums { justify-self: start; border: 0; background: none; padding: 2px 4px 4px; cursor: pointer; font: inherit; font-size: 12.5px; color: var(--lm-muted); }
    .stats .more-nums:hover { color: var(--lm-text); text-decoration: underline; }
    /* genaue Zahlen: Zeitraum links, Anfragen und Tokens rechts untereinander statt wild umbrochen */
    .stats .nums { display: grid; grid-template-columns: max-content minmax(0, 1fr); gap: 6px 14px; padding: 0 4px; align-items: start; }
    .stats .nl { white-space: nowrap; }
    .stats .nv { display: grid; justify-items: end; color: var(--lm-muted); font-variant-numeric: tabular-nums; text-align: right; }
    .stats .nv span { white-space: nowrap; }
    .stats .mi.more { margin-top: 2px; border-top: 1px solid var(--lm-line); border-radius: 0 0 8px 8px; color: var(--lm-muted); font-size: 13px; }
    .bhint.lim { animation: lim-in .38s cubic-bezier(.2, .9, .25, 1.15) both; }
    .bhint.full { background: color-mix(in srgb, var(--lm-err) 10%, var(--lm-panel)); border-color: color-mix(in srgb, var(--lm-err) 40%, var(--lm-line)); }
    .bhint.full > svg { color: var(--lm-err); }
    @keyframes lim-in { from { opacity: 0; transform: translateY(10px) scale(.98); } }
    @media (prefers-reduced-motion: reduce) { .bhint.lim { animation: none; } }
    .rec { display: flex; align-items: center; gap: 12px; padding: 6px 2px; }
    .wave { display: flex; align-items: center; gap: 3px; height: 28px; flex: 1; }
    .wave i { width: 3px; border-radius: 2px; background: var(--lm-accent); transition: height .1s; }
    .dot { width: 9px; height: 9px; border-radius: 50%; background: var(--lm-err); animation: blink 1s infinite; }
    @keyframes blink { 50% { opacity: .3; } }
    .tx { display: flex; align-items: center; gap: 10px; padding: 2px 0; min-height: 36px; font-size: 15px; }
    .tx .txtime { font-size: 12.5px; flex: none; }
    .tx .iconbtn { width: 30px; height: 30px; }
    .txicon { flex: none; color: var(--lm-accent); overflow: visible; }
    .txicon .b { transform-box: fill-box; transform-origin: center; animation: txbar 1.1s ease-in-out infinite; }
    .txicon .b2 { animation-delay: -.35s; } .txicon .b3 { animation-delay: -.7s; }
    .txicon .p { opacity: 0; animation: txflow 1.1s ease-in infinite; } .txicon .p2 { animation-delay: -.55s; }
    .txicon .l { stroke-dasharray: 1; stroke-dashoffset: 1; animation: txwrite 2.6s ease-out infinite; }
    .txicon .l2 { animation-delay: .3s; } .txicon .l3 { animation-delay: .6s; }
    @keyframes txbar { 0%, 100% { transform: scaleY(.35); } 50% { transform: scaleY(1); } }
    @keyframes txflow { 0% { opacity: 0; transform: translateX(-1.5px); } 35% { opacity: .9; } 100% { opacity: 0; transform: translateX(2.5px); } }
    @keyframes txwrite { 0% { stroke-dashoffset: 1; opacity: 1; } 30%, 75% { stroke-dashoffset: 0; opacity: 1; } 92%, 100% { stroke-dashoffset: 0; opacity: 0; } }
    @media (prefers-reduced-motion: reduce) {
      .txicon .b, .txicon .p, .txicon .l, .tx .shimmer { animation: none; } .txicon .l { stroke-dashoffset: 0; }
      .tx .shimmer { color: var(--lm-muted); background: none; }
    }
    .badge { font-size: 10.5px; padding: 1px 6px; border-radius: 6px; background: var(--lm-hover); color: var(--lm-muted); margin-left: 4px; }
    .tool-on { color: var(--lm-accent); }
    @container (max-width: 560px) {
      .box { border-radius: 18px; padding: 10px 10px 6px 12px; }
      .model { max-width: 96px; padding: 6px 4px; } .hide-s { display: none; }
      .bar { gap: 1px; } .iconbtn { width: 32px; } .seg button { padding: 5px 7px; } .meter { padding: 4px; }
      .xlist { display: none; } .xmenu { display: inline-block; }   /* schmal: weitere Ordner als „+N“ mit Liste */
    }
    /* Handy: Platz für Senden und Mikrofon nebeneinander – der Modellname wird kürzer, sein Pfeil entfällt */
    @container (max-width: 400px) {
      .mmenu .model { max-width: 56px; } .mmenu .model > svg:last-child { display: none; }
      .send + .send { margin-left: 1px; }
      .bar.many { flex-wrap: wrap; row-gap: 4px; } .bar.many .mmenu { margin-left: auto; }   /* mit „+N“ zweizeilig */
    }
  `];

  private get models(): any[] { return store.data?.models || []; }
  private get modelInfo() { return this.models.find(m => m.id === this.model) || { id: this.model, name: this.model }; }

  focus() { this.ta?.focus(); }
  setText(v: string) { this.text = v; this.updateComplete.then(() => this.autosize()); }

  private autosize() {
    const ta = this.ta; if (!ta) return;
    const max = window.innerHeight * 0.4;
    ta.style.height = "auto";
    const h = ta.scrollHeight;
    ta.style.height = Math.min(h, max) + "px";
    // scrollen nur bei echtem Überlauf – sonst schiebt Safari das leere Feld hin und her
    ta.style.overflowY = h > max + 1 ? "auto" : "hidden";
  }

  /** Auch beim ersten Zeichnen und wenn das Feld nach Aufnahme oder Umschreiben wieder erscheint, passend hoch machen. */
  updated(ch: Map<string, any>) {
    super.updated?.(ch);
    if (ch.has("text") || ch.has("placeholder") || ch.has("rec") || ch.has("transcribing")) this.autosize();
  }

  /** Wie bei Claude: läuft eine Antwort, schickt derselbe Knopf die nächste Nachricht hinterher.
   *  Nur ohne Text ist er der Stopp-Knopf. */
  private get canQueue() { return this.busy && !!(this.text.trim() || this.files.length); }

  private stopRun() { this.dispatchEvent(new CustomEvent("stop")); }

  private get upload(): UploadTask | undefined { return UPLOADS.get(this.draftKey); }
  private get uploading() { return !!this.upload?.running; }

  /** Upload verfolgen: neu zeichnen; bei Fehler oder Abbruch kommen Text und Anhänge zurück ins Eingabefeld. */
  private watchUpload() {
    this._uploadOff?.(); this._uploadOff = undefined;
    const task = this.upload; if (!task) return;
    const seen = () => {
      if (task.state === "ok" && UPLOADS.get(task.key) === task) UPLOADS.delete(task.key);
      if (task.shown && !task.restored) {
        task.restored = true;
        if (this.isConnected && this.draftKey === task.key && !this.text && !this.files.length) {
          this.text = task.text; this.files = [...task.files];
          this.updateComplete.then(() => this.autosize());
        } else if (task.key && !DRAFTS.has(task.key)) DRAFTS.set(task.key, { text: task.text, files: [...task.files] });
      }
      this.requestUpdate();
    };
    this._uploadOff = task.listen(seen);
    if (!task.running) seen();   // während das Feld weg war, zu Ende gegangen
  }
  private closeUpload() {
    this.uploadNote = "";
    const u = this.upload; if (u && !u.running) UPLOADS.delete(this.draftKey);
    this.requestUpdate();
  }

  private send() {
    if (this.busy && !this.canQueue) { this.stopRun(); return; }
    if (this.uploading) return;
    if (!this.files.length && this.slashTry()) return;  // Slash-Befehl (ADR-0022): nie als Nachricht senden
    const text = this.text.trim();
    if (!text && !this.files.length) return;
    const big = tooLarge(this.files);
    if (big.length) { this.uploadNote = big.map(tooLargeText).join(" "); return; }
    this.uploadNote = "";
    let task: UploadTask | undefined;
    if (this.files.length) {
      task = new UploadTask([...this.files], this.text, this.draftKey);
      UPLOADS.set(this.draftKey, task);
      this.watchUpload();
    } else if (!this.upload?.running) UPLOADS.delete(this.draftKey);
    const d: SendDetail = { text, files: this.files, ...(task ? { upload: task } : {}), model: this.model, mode: this.mode, tools: this.tools, project_id: this.projectId,
      ...(this.automode === "auto" ? { automode: true } : {}),
      ...(!this.chatId && this.skillsNew.length ? { skills: this.skillsNew } : {}),
      ...(!this.chatId && this.skillsOff.length ? { skills_off: this.skillsOff } : {}),
      ...(this.mode === "code" ? { env: this.env, ...(this.envExtra.length && !this.envChat ? { env_extra: this.envExtra } : {}) } : {}) };
    this.dispatchEvent(new CustomEvent<SendDetail>("send", { detail: d }));
    this.text = ""; this.files = []; this.skillsNew = []; this.skillsOff = [];
    if (this.draftKey) DRAFTS.delete(this.draftKey);
    this.updateComplete.then(() => this.autosize());
  }

  private key(e: KeyboardEvent) {
    const enterSends = store.data?.settings?.send_on_enter !== false;
    const touch = matchMedia("(pointer: coarse)").matches;
    const sug = this.slashList();
    if (sug.length && !e.isComposing) {
      // Vorschlagsliste der Slash-Befehle: Pfeile wählen, Tab ergänzt, Enter führt aus (oder ergänzt), Escape schließt
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault(); this.slashSel = (this.slashSel + (e.key === "ArrowDown" ? 1 : sug.length - 1)) % sug.length; return;
      }
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); this.slashOff = true; return; }
      const cur = sug[Math.min(this.slashSel, sug.length - 1)];
      if (e.key === "Tab" && !e.shiftKey) { e.preventDefault(); this.slashFill(cur); return; }
      if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); if (cur.ready) this.slashRun(cur); else this.slashFill(cur); return; }
    }
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing && enterSends && !touch) {
      e.preventDefault();
      // Enter stoppt nie eine laufende Antwort – es schickt die nächste Nachricht hinterher
      if ((!this.busy || this.canQueue) && !this.uploading) this.send();
    }
  }

  /** Halb Getipptes unter dem aktuellen Schlüssel ablegen, damit ein Wechsel es nicht verliert. */
  private saveDraft() {
    if (!this.draftKey) return;
    if (this.text || this.files.length) DRAFTS.set(this.draftKey, { text: this.text, files: this.files });
    else DRAFTS.delete(this.draftKey);
  }

  protected willUpdate(ch: Map<string, any>) {
    if (!ch.has("draftKey")) return;
    const old = ch.get("draftKey");
    if (old !== undefined && old !== this.draftKey) {
      if (this.text || this.files.length) DRAFTS.set(old, { text: this.text, files: this.files });
      else DRAFTS.delete(old);
    }
    const d = this.draftKey ? DRAFTS.get(this.draftKey) : undefined;
    this.text = d?.text || "";
    this.files = d?.files ? [...d.files] : [];
    this.uploadNote = "";
    this.watchUpload();
    this.updateComplete.then(() => this.autosize());
  }

  /** Zu große Dateien kommen gar nicht erst dazu – die Meldung steht sofort am Eingabefeld. */
  private addFiles(list: FileList | File[] | null) {
    if (!list) return;
    const all = Array.from(list);
    const big = tooLarge(all);
    this.uploadNote = big.map(tooLargeText).join(" ");
    this.files = [...this.files, ...all.filter(f => f.size <= MAX_FILE)].slice(0, 10);
  }

  /** Wohin diktiert wird – danach richtet sich mit Gruppen-Policy, ob die Aufnahme zur Spracherkennung darf. */
  private sttOrt(): SttOrt { return sttOrt(this.chatId, this.projectId, [this.env, ...(this.envExtra || [])]); }

  private async toggleRec() {
    if (this.rec) return this.stopRec(true);
    if (this.recCheck) return;
    this.recCheck = true;
    const grund = await store.api.sttGrund(this.sttOrt()).finally(() => { this.recCheck = false; });
    if (grund) { store.notify(grund); return; }   // schon vor der Aufnahme sagen, nicht erst danach
    if (!VoiceRecorder.supported()) return this.webSpeech();
    try {
      const r = new VoiceRecorder(); await r.start();
      this.rec = r; this.recStart = Date.now();
      const tick = () => { if (!this.rec) return; this.recLevel = this.rec.level; this._raf = requestAnimationFrame(tick); };
      tick();
    } catch (e: any) {
      const blocked = e?.name === "NotAllowedError" || e?.name === "SecurityError";
      store.notify(blocked
        ? t("Mikrofon gesperrt. Ist die Berechtigung erteilt, blockiert vermutlich der Webserver (Header Permissions-Policy: microphone=()) – dort microphone=(self) erlauben.")
        : t("Mikrofon nicht verfügbar: {e}", { e: e?.message || e }));
    }
  }

  private async stopRec(use: boolean) {
    const r = this.rec; if (!r) return;
    this.rec = null; cancelAnimationFrame(this._raf);
    if (!use) { r.cancel(); return; }
    const run = ++this._txRun;
    this.transcribing = true; this.txStart = this.txNow = Date.now();
    clearInterval(this._txTimer);
    this._txTimer = window.setInterval(() => (this.txNow = Date.now()), 500);
    try {
      const parts = await r.stop();
      if (run !== this._txRun) return;
      if (parts.length === 1 && parts[0].size < 8000) { this.endTranscribing(); return; }
      const txt = await store.api.transcribeParts(parts, this.sttOrt());
      if (run !== this._txRun) return;  // cancelled meanwhile
      this.endTranscribing();
      if (txt) this.setText((this.text ? this.text.trimEnd() + " " : "") + txt);
      this.updateComplete.then(() => this.focus());
    } catch (e: any) {
      if (run !== this._txRun) return;
      this.endTranscribing();
      store.notify(String(e?.message || e));
    }
  }

  private endTranscribing() {
    this.transcribing = false; clearInterval(this._txTimer);
  }

  private cancelTranscribe() {
    this._txRun++; this.endTranscribing();
    this.updateComplete.then(() => this.focus());
  }

  disconnectedCallback() {
    super.disconnectedCallback();
    this.saveDraft();  // halb Getipptes bleibt beim Wechsel des Chats oder der Seite erhalten
    clearInterval(this._txTimer); cancelAnimationFrame(this._raf);
    this._uploadOff?.(); this._uploadOff = undefined;
  }
  connectedCallback() { super.connectedCallback(); if (this.hasUpdated) this.watchUpload(); }

  // Shown while the recording is transcribed: sound bars turn into lines of text, next to a rotating, shimmering status.
  private transcribingRow() {
    const secs = Math.floor((this.txNow - this.txStart) / 1000);
    const verb = t(TX_VERBS[Math.floor((this.txNow - this.txStart) / 2600) % TX_VERBS.length]);
    return html`<div class="tx" role="status" aria-live="polite">
      <svg class="txicon" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"
          stroke-linecap="round" aria-hidden="true">
        <line class="b b1" x1="2.5" y1="9" x2="2.5" y2="15"/><line class="b b2" x1="5.75" y1="5.5" x2="5.75" y2="18.5"/>
        <line class="b b3" x1="9" y1="8" x2="9" y2="16"/>
        <circle class="p p1" cx="11.4" cy="12" r=".9" fill="currentColor" stroke="none"/>
        <circle class="p p2" cx="11.4" cy="12" r=".9" fill="currentColor" stroke="none"/>
        <line class="l l1" x1="14.5" y1="7.5" x2="21.5" y2="7.5" pathLength="1"/>
        <line class="l l2" x1="14.5" y1="12" x2="20.5" y2="12" pathLength="1"/>
        <line class="l l3" x1="14.5" y1="16.5" x2="18.5" y2="16.5" pathLength="1"/>
      </svg>
      <span class="shimmer ellipsis">${verb} …</span>
      ${secs >= 2 ? html`<span class="muted txtime">${fmtDuration(secs)}</span>` : nothing}
      <span class="grow"></span>
      <button class="iconbtn" title=${t("Abbrechen")} @click=${this.cancelTranscribe}>${icon("close", 18)}</button></div>`;
  }

  private webSpeech() {
    if (!browserErlaubt(store.data?.stt)) { store.notify(t("Dieser Browser kann hier nicht aufnehmen. Seine eigene Spracherkennung ist bei eingeschalteter Gruppen-Policy nicht erlaubt.")); return; }
    const SR = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SR) { store.notify(t("Spracheingabe wird von diesem Browser nicht unterstützt.")); return; }
    const r = new SR(); r.lang = speechLocale(store.data?.settings?.speech_lang, dateLocale()); r.interimResults = false;
    r.onresult = (e: any) => this.setText((this.text ? this.text + " " : "") + e.results[0][0].transcript);
    r.start();
  }

  /** Genaue Zahlen an/aus – dieselbe Einstellung wie unter Einstellungen → Nutzung. */
  private async setAbsolute(on: boolean) {
    if (store.data?.settings) store.data.settings.usage_absolute = on;
    this.requestUpdate();
    try { await store.api.ws("settings/save", { settings: { usage_absolute: on } }); await store.load(); } catch { /* bleibt bis zum Neuladen lokal */ }
    this.requestUpdate();
  }

  private usageMenu() {
    const u = store.data?.usage || {};
    const abs = showAbsolute();
    const ls = userLimits();
    const ctx = contextLimit(this.chatUsage, this.model, this.modelInfo.context || 0);
    const calls = this.busy ? stepsLimit(this.runSteps) : null;
    const tok = (x: any) => (x?.prompt || 0) + (x?.completion || 0);
    const stat = (label: string, x: any) => html`<span class="nl">${label}</span>
      <span class="nv"><span>${fmtInt(x?.requests || 0)} ${t("Anfragen")}</span> <span>${fmtNum(tok(x))} ${t("Tokens")}</span></span>`;
    const hover = !this.simple;  // Expertenansicht: genaue Zahlen per Hover (Anfragen von wie vielen)
    // oben rechts der Link zu Einstellungen → Nutzung (in jedem Chat)
    const all = html`<button class="all" data-close @click=${() => navigate("/settings/usage")}>${t("Nutzung")} ›</button>`;
    const head = (label: string, first: boolean) => html`<div class="mh top"><span>${label}</span>${first ? all : nothing}</div>`;
    const cu = this.chatUsage;
    const first = !(ctx || calls || (abs && cu));
    return html`<div class="stats">
      ${ctx || calls ? html`${head(t("Dieser Chat"), true)}<div class="lims">
        ${ctx ? limitRow(ctx, { abs, hover, right: t("{p} belegt", { p: fmtPct(ctx.frac) }) }) : nothing}
        ${calls ? limitRow(calls, { abs, hover }) : nothing}</div>` : nothing}
      ${abs && cu ? html`${ctx || calls ? nothing : head(t("Dieser Chat"), true)}<div class="nums">${stat(t("Chat gesamt"), cu)}</div>` : nothing}
      ${ctx && !this.simple ? html`<button class="mi more" data-close @click=${() => openSide("rail", "context", this)}>${icon("panel", 16)}<span class="grow">${t("Kontext im Detail")}</span></button>` : nothing}
      ${head(t("Nutzungslimits"), first)}
      ${ls.length ? html`<div class="lims">${ls.map(l => limitRow(l, { abs, hover }))}</div>`
        : html`<div class="hint">${u.has_key === false ? t("Noch kein API-Schlüssel hinterlegt.") : t("Für dich gilt kein Tageskontingent. Die Limits des Schlüssels erscheinen nach der ersten Anfrage.")}</div>`}
      ${abs ? html`<div class="mh">${t("Genaue Zahlen")}</div><div class="nums">${stat(t("Heute"), u.today)}${u.week ? stat(t("Diese Woche"), u.week) : nothing}${u.month ? stat(t("Diesen Monat"), u.month) : nothing}</div>` : nothing}
      <button class="more-nums" @click=${() => this.setAbsolute(!abs)}>${abs ? t("Weniger Zahlen") : t("Mehr Zahlen")}</button>
    </div>`;
  }

  /** Hinweis ab 80 % eines Limits (auch in der einfachen Ansicht) – wie die Claude-App kurz vor dem Limit. */
  private limitHint() {
    if (this.busy) return nothing;
    const w = limitWarning(userLimits(), !!(this.modelInfo as any).billed);
    if (!w || this.dismissed.has(w.key)) return nothing;
    return html`<div class="bhint lim ${w.full ? "full" : ""}">${icon(w.full ? "alert" : "gauge", 18)}<div class="grow">${w.text}</div>
      ${this.simple ? nothing : html`<button class="btn" @click=${() => navigate("/settings/usage")}>${t("Details")}</button>`}
      <button class="iconbtn" title=${t("Schließen")} @click=${() => { this.dismissed = new Set([...this.dismissed, w.key]); }}>${icon("close", 16)}</button></div>`;
  }

  private get modelRole(): Role { return this.mode === "chat" ? "chat" : "agent"; }

  private async pickModel(id: string) {
    if (id === this.model) return;
    let reminded = false;
    if (this.history && this.chatId && !this.simple) {
      // Modellwechsel mitten im Chat: passt der Verlauf, viele Tokens, Kosten? (switchdialog.ts, ADR 0010)
      const r = await confirmSwitch(this.chatId, id);
      if (!r) return;
      ({ model: id, reminded } = r);
      if (id === this.model) return;
    }
    if (isExternal(id) && !(await confirmExternal(id, this.history, reminded))) return;
    this.model = id; this.dispatchEvent(new CustomEvent("model", { detail: id }));
  }

  private modelMenu() {
    const d = store.data;
    const role = this.modelRole;
    const def = d?.defaults?.[role];
    const rec = d?.defaults?.auto?.[role];
    // Oben die meistgenutzten Modelle der Person (modeluse.py), darunter die Gruppen des Admins als Zeilen mit Untermenü
    // (modelgroups.ts, lm-submenu); Modelle ohne Gruppe unter „Weitere“
    const groups = d?.model_groups || [];
    const { sections } = menuSections(this.models, groups, "", role, groups.length ? t("Weitere") : t("Modelle"));
    // interne Daten im Verlauf: kein externes Modell mehr (das aktuelle bleibt sichtbar, falls der Chat noch darauf steht)
    // lokal/extern/unklar nennt nur die Expertenansicht (P0.5); „extern“ steht wie bisher überall
    const ort = (m: any) => (this.simple ? "" : ortText(modellOrt(m))) || (m.external ? t("extern") : "");
    const sealed = (m: any) => !!this.lockText && m.external && m.id !== this.model;
    // Modellwechsel (modelswitch.ts, Q10): Modelle, in die der bisherige Verlauf nicht passt, nur markieren
    const used = this.history && !this.simple ? Number(this.chatUsage?.context) || 0 : 0;
    const small = (m: any) => m.id !== this.model && tooSmall(used, Number(m.context) || 0);
    const row = (m: any) => { const l = load(m); const off = sealed(m) || (m.billed && (m.locked || !m.usable));
      const why = sealed(m) ? this.lockShort || t("Gesperrt: interne Daten im Chat") : tb(m.why);
      return html`<button class="mi mm ${m.id === this.model ? "sel" : ""}" ?data-close=${!off} ?disabled=${off} style=${off ? "opacity:.55;cursor:default" : ""}
        title=${off ? why : ""} @click=${() => { if (!off) this.pickModel(m.id); }}>
        <div class="grow"><div class="row">${sealed(m) ? icon("lock", 14) : m.billed ? icon(off ? "lock" : "euro", 14) : m.external ? html`<span title=${t("Läuft bei einem kommerziellen Anbieter – keine sensiblen Daten eingeben")}>${icon("external", 14)}</span>` : html`<span title=${dotTip}>${loadDot(m)}</span>`}<span class="ellipsis">${m.name}</span>${m.id === def ? html`<span class="badge">${t("Standard")}</span>` : nothing}
          ${m.id === rec && m.id !== def ? html`<span class="badge" style="color:var(--lm-accent)">${t("Empfohlen")}</span>` : nothing}
          ${m.new ? html`<span class="badge" style="color:var(--lm-accent)">${t("neu")}</span>` : nothing}
          ${m.billed && m.locked ? html`<span class="badge" title=${t("Erst wählbar, wenn die Anbieter davor gerade nicht nutzbar sind")}>${t("nur im Notfall")}</span>` : nothing}
          ${m.status === "unavailable" ? html`<span class="badge" style="color:var(--lm-err)">${t("nicht verfügbar")}</span>` : nothing}
          ${small(m) ? html`<span class="badge" style="color:var(--lm-warn)" title=${t("Der bisherige Verlauf passt nicht ganz hinein – beim Wechsel schlägt LLMitMir passende Modelle vor oder fasst zusammen.")}>${t("zu klein für diesen Chat")}</span>` : nothing}</div>
          <div class="sub">${m.billed ? html`${m.provider_name} · ~${fmtEur(stepCost(m.price), 3)} ${t("je Modellaufruf")}${off && why ? html` · ${why}` : nothing}`
            : html`${sealed(m) && this.lockShort ? `${this.lockShort} · ` : ""}${ort(m) ? `${ort(m)} · ` : ""}${l && l.level ? html`<span style="color:${l.color}">${l.text}</span> · ` : nothing}${(m.input || []).includes("image") ? `${t("Bilder")} · ` : ""}${(m.output || []).includes("thought") ? `${t("denkt nach")} · ` : ""}${fmtNum(m.context)} ${t("Kontext")}`}</div></div>
        ${m.id === this.model ? icon("check", 18) : nothing}</button>`; };
    const anyExt = this.models.some(m => m.external);
    const lockNote = this.lockText && anyExt
      ? html`<div class="hint" style="padding:2px 10px 6px;display:flex;gap:6px">${icon("lock", 14)}<span>${this.lockText}</span></div>` : nothing;
    const note = (x: any) => html`<div class="hint" style="padding:2px 8px 6px;text-align:left">${x}</div>`;
    // Ein kurzer Sicherheitshinweis je Untermenü mit externen Modellen; Budget und Verbrauch stehen im Verbrauchsmenü
    const autoNotes = (ms: any[]) => ms.some(m => m.external) ? note(t("Extern: keine sensiblen Daten eingeben")) : nothing;
    const dotTip = t("Auslastung beim Anbieter: grün frei, gelb etwas, rot stark");
    const pickable = (m: any) => !sealed(m) && !(m.billed && (m.locked || !m.usable));
    const favs = favorites(this.models, d?.model_top, [this.model, def, rec], 4, pickable);
    // Eine Gruppe als Zeile: rechts ›, das Untermenü (rechts daneben, sonst links) zeigt ihre Modelle wie bisher
    const group = (sec: Section) => html`<lm-submenu>
        <button slot="trigger" class="mi mm">${sec.id ? icon("mdi:folder-outline", 16) : icon("dots", 16)}<span class="grow ellipsis">${sec.name}</span>
          ${sec.models.some(m => m.id === this.model) ? icon("check", 16) : nothing}<span class="hint">${sec.models.length}</span>${icon("right", 16)}</button>
        ${sec.hint ? note(sec.hint) : nothing}${sec.models.map(row)}${autoNotes(sec.models)}</lm-submenu>`;
    // Effort direkt unter den meistgenutzten: nur, wenn das gewählte Modell ihn kennt (effort.py); gilt für diesen Chat
    const lv: string[] = (this.modelInfo as any).effort_levels || [];
    const effName = (v: string) => (({ low: t("Niedrig"), medium: t("Mittel"), high: t("Hoch") } as Record<string, string>)[v] || t("Standard des Modells"));
    const effPick = (v: string) => { this.effort = v; this.dispatchEvent(new CustomEvent("effort", { detail: v })); };
    const effort = lv.length ? html`<lm-submenu>
        <button slot="trigger" class="mi mm" title=${t("Wie gründlich das Modell nachdenkt – gilt für diesen Chat")}>${icon("mdi:tune-variant", 16)}<span class="grow">${t("Effort")}</span>
          <span class="hint">${lv.includes(this.effort) ? effName(this.effort) : t("Standard")}</span>${icon("right", 16)}</button>
        ${["", ...lv].map(v => html`<button class="mi mm" data-close @click=${() => effPick(v)}><span class="grow">${effName(v)}</span>
          ${(lv.includes(this.effort) ? this.effort : "") === v ? icon("check", 16) : nothing}</button>`)}
        <div class="hint" style="padding:2px 8px 6px;text-align:left">${t("Höher: gründlicher, aber langsamer und teurer.")}</div></lm-submenu>` : nothing;
    return html`${favs.length ? html`${favs.map(row)}` : nothing}${effort}
      ${lockNote !== nothing ? html`<div class="msep ind"></div>${lockNote}` : nothing}
      ${sections.length ? html`<div class="msep ind"></div>${sections.map(group)}` : nothing}
      <div class="msep ind"></div>
      <button class="mi mm" title=${t("Ohne Denkphase – das erste Wort zählt. Gut für kurze Fragen, schwächer bei schwierigen.")} @click=${() => { this.noThinking = !this.noThinking;
        this.dispatchEvent(new CustomEvent("nothinking", { detail: this.noThinking })); this.requestUpdate(); }}>
        ${icon("gauge", 16)}<span class="grow">${t("Schnell antworten")}</span>${this.noThinking ? icon("check", 16) : nothing}</button>`;
  }

  /** The main provider is down: say so and point to the emergency models that are unlocked now (expert view). */
  private emergencyHint() {
    const e = ext();
    if (this.simple || this.busy || !e.emergency || isExternal(this.model) || this.lockText || this.dismissed.has("__emergency")) return nothing;
    const paid = this.models.filter(m => m.billed && !m.locked && m.usable);
    if (!paid.length) return nothing;
    const cheapest = paid.sort((a, b) => (a.blended || 0) - (b.blended || 0))[0];
    return html`<div class="bhint">${icon("euro", 18)}<div class="grow">${t("Der Hauptanbieter ist gerade nicht nutzbar")}${e.main_why ? ` (${tb(e.main_why)})` : ""}. ${t("Kostenpflichtige Ersatzmodelle sind im Modellmenü freigeschaltet – z. B. {m} ({p}).", { m: cheapest.name, p: priceText(cheapest.price) })}</div>
      <button class="btn" @click=${() => this.pickModel(cheapest.id)}>${t("{m} nehmen", { m: cheapest.name })}</button>
      <button class="iconbtn" title=${t("Schließen")} @click=${() => { this.dismissed = new Set([...this.dismissed, "__emergency"]); }}>${icon("close", 16)}</button></div>`;
  }

  /** Before sending to an overloaded model: say so and offer a free one that does the job about as well. */
  private busyHint() {
    const m = this.modelInfo as any;
    if (this.simple || this.busy || !m?.busy || m.billed || this.dismissed.has(m.id)) return nothing;
    const needImage = this.files.some(f => f.type.startsWith("image/")) && (m.input || []).includes("image");
    const alt = alternative(m.id, this.modelRole, needImage);
    return html`<div class="bhint">${icon("hourglass", 18)}<div class="grow">${t("{m} ist gerade {load} – Antworten können sich um Minuten verzögern.", { m: m.name, load: load(m)?.text || t("stark ausgelastet") })}${alt ? html` <b>${alt.name}</b> ${alt.better ? t("ist frei und mindestens genauso stark.") : alt.similar ? t("ist frei und löst die Aufgabe ähnlich gut.") : t("ist frei und etwas schwächer, aber deutlich schneller.")}` : " " + t("Gerade ist kein ähnlich gutes Modell frei.")}</div>
      ${alt ? html`<button class="btn" @click=${() => this.pickModel(alt.id)}>${t("{m} nehmen", { m: alt.name })}</button>` : nothing}
      <button class="iconbtn" title=${t("Schließen")} @click=${() => { this.dismissed = new Set([...this.dismissed, m.id]); }}>${icon("close", 16)}</button></div>`;
  }

  private chatTools() { return new Set<string>(this.tools ?? store.data?.settings?.chat_tools ?? ["web", "files", "skills"]); }

  private toolsMenu() {
    const groups = store.data?.tool_groups || {};
    const sel = this.chatTools();
    const avail = ["web", "files", "skills", "dav", "ews", "http", ...(store.data?.werkbank?.configured ? ["werkbank"] : [])];
    return html`<div class="mh">${t("Werkzeuge im Chat")}</div>
      ${avail.map(g => html`<button class="mi" @click=${() => {
        sel.has(g) ? sel.delete(g) : sel.add(g); this.tools = [...sel];
        this.dispatchEvent(new CustomEvent("tools", { detail: this.tools })); this.requestUpdate(); }}>
        ${icon(groups[g]?.icon || "tools", 18)}<span class="grow">${tb(groups[g]?.label) || g}</span>${sel.has(g) ? icon("check", 18) : nothing}</button>`)}
      <div class="hint" style="padding:4px 10px 6px">${t("{ha} ist immer dabei. In Code stehen alle Werkzeuge zur Verfügung; schreibende Aktionen fragen nach.", { ha: tb(groups.ha?.label) || "Home Assistant" })}</div>`;
  }

  private projectMenu() {
    const ps = inModeItems(store.data?.projects, this.mode);   // nur Projekte des Modus (Chat | Code)
    return html`<div class="mh">${t("Projekte")}</div>
      <button class="mi ${!this.projectId ? "sel" : ""}" data-close @click=${() => { this.projectId = null; this.dispatchEvent(new CustomEvent("project", { detail: null })); }}>
        ${icon("chat", 18)} ${t("Ohne Projekt")}</button>
      ${ps.map((p: any) => html`<button class="mi ${p.id === this.projectId ? "sel" : ""}" data-close
        @click=${() => { this.projectId = p.id; this.dispatchEvent(new CustomEvent("project", { detail: p.id })); }}>
        ${icon("project", 18)}<span class="grow ellipsis">${p.name}</span></button>`)}`;
  }

  render() {
    const busy = this.busy;
    const proj = (store.data?.projects || []).find((p: any) => p.id === this.projectId);
    const ulims = userLimits();
    const qf = usedFrac(ulims);
    const ctx = contextLimit(this.chatUsage, this.model, this.modelInfo.context || 0);
    const secs = this.rec ? Math.floor((Date.now() - this.recStart) / 1000) : 0;
    return html`${this.limitHint()}${this.busyHint()}${this.emergencyHint()}${this.uploadRow()}${this.slashMenu()}<div class="box ${this.big ? "big" : ""} ${this.drag ? "drag" : ""}"
        @dragover=${(e: DragEvent) => { e.preventDefault(); this.drag = true; }} @dragleave=${() => (this.drag = false)}
        @drop=${(e: DragEvent) => { e.preventDefault(); this.drag = false; this.addFiles(e.dataTransfer?.files || null); }}>
      ${this.newSkillChips()}
      ${this.files.length ? html`<div class="files">${this.files.map((f, i) => html`<span class="file">${icon(f.type.startsWith("image/") ? "image" : "file", 16)}
        <span class="ellipsis">${f.name}</span><button @click=${() => (this.files = this.files.filter((_, j) => j !== i))}>${icon("close", 16)}</button></span>`)}</div>` : nothing}
      ${this.rec ? html`<div class="rec"><span class="dot"></span><span class="muted">${fmtDuration(secs)}</span>
          <div class="wave">${Array.from({ length: 28 }, (_, i) => html`<i style="height:${4 + Math.abs(Math.sin(i * 1.7 + Date.now() / 160)) * this.recLevel * 24}px"></i>`)}</div>
          <button class="iconbtn" title=${t("Abbrechen")} @click=${() => this.stopRec(false)}>${icon("close")}</button>
          <button class="send" title=${t("Fertig")} @click=${() => this.stopRec(true)}>${icon("check")}</button></div>`
        : this.transcribing ? this.transcribingRow()
        : html`<textarea rows="1" .value=${this.text} placeholder=${this.placeholder}
          @input=${(e: any) => { this.text = e.target.value; this.slashSel = 0; if (!this.text.startsWith("/")) this.slashOff = false; this.autosize(); }} @keydown=${this.key}
          @paste=${(e: ClipboardEvent) => { const f = e.clipboardData?.files; if (f?.length) { e.preventDefault(); this.addFiles(f); } }}></textarea>`}
      <div class="bar ${this.mode === "code" && this.envExtra.length ? "many" : ""}">
        <input class="pick" type="file" multiple hidden @change=${(e: any) => { this.addFiles(e.target.files); e.target.value = ""; }}>
        ${this.plusMenu()}
        ${this.mode === "code" && !this.simple ? html`<lm-env-pick class="envmain" .env=${this.env} .chatId=${this.envChat} ?disabled=${this.envFixed}
          @env=${(e: CustomEvent) => { this.env = e.detail; this.dispatchEvent(new CustomEvent("env", { detail: e.detail })); }}></lm-env-pick>
          <span class="xlist">${this.envExtra.map(x => html`<span class="xchip ${branchGone(x) ? "gone" : ""}" title=${this.extraTitle(x)} @click=${(e: Event) => this.showExtra(e, x)}>
            ${icon(branchGone(x) ? "alert" : x.art === "gitlab" ? "gitlab" : "cloud", 13)}<span class="ellipsis">${folderLabel(x)}</span>
            ${this.envFixed ? nothing : html`<button title=${t("Ordner entfernen")} @click=${() => this.removeExtra(x.name)}>${icon("close", 13)}</button>`}</span>`)}</span>
          ${this.envExtra.length ? html`<lm-menu class="xmenu" direction="up"><button slot="trigger" class="xchip xcount" title=${this.envExtra.map(x => folderLabel(x)).join(", ")}>
              ${icon("folder", 13)}+${this.envExtra.length}</button>
            <div class="mh">${t("Weitere Ordner")}</div>
            ${this.envExtra.map(x => html`<div class="mi">${icon(branchGone(x) ? "alert" : x.art === "gitlab" ? "gitlab" : "cloud", 18)}<span class="grow ellipsis">${folderLabel(x)}
                <div class="hint pre">${this.extraTitle(x).split("\n").slice(1).join("\n")}</div></span>
              ${this.envFixed ? nothing : html`<button class="iconbtn" title=${t("Ordner entfernen")} @click=${() => this.removeExtra(x.name)}>${icon("close", 16)}</button>`}</div>`)}
          </lm-menu>` : nothing}
          <lm-env-pick addMode .chatId=${this.envChat} @extra=${(e: CustomEvent) => this.setExtra(e.detail)}
            @extra-add=${(e: CustomEvent) => this.setExtra([...this.envExtra, { ...e.detail, name: this.extraName(e.detail) }])}></lm-env-pick>` : nothing}
        ${this.showProject ? html`<lm-menu direction="up"><button slot="trigger" class="model" title=${t("Projekte")}>${icon("project", 16)}<span class="ellipsis hide-s">${proj?.name || t("Projekt")}</span></button>${this.projectMenu()}</lm-menu>` : nothing}
        <span class="grow"></span>
        ${this.simple ? nothing : html`<lm-menu direction="up" align="right"><button slot="trigger" class="meter" @click=${() => this.requestUpdate()} title=${[ctx ? t("Kontext: {p} belegt", { p: fmtPct(ctx.frac) }) : "", t("Nutzungslimits: {p} verbraucht", { p: fmtPct(qf) })].filter(Boolean).join(" · ") + (limitsTip(ulims) ? "\n" + limitsTip(ulims) : "")}>
          ${ctx ? html`<lm-ring .value=${ctx.frac} label=${t("Kontext")}></lm-ring>` : nothing}<lm-ring .value=${qf} label=${t("Nutzungslimits")}></lm-ring></button>
          ${this.usageMenu()}</lm-menu>
        ${this.automode ? this.autoMenu() : nothing}
        <lm-menu class="mmenu" direction="up" align="right"><button slot="trigger" class="model" title=${t("Modell")}>${(this.modelInfo as any).billed ? icon("euro", 14) : (this.modelInfo as any).external ? icon("external", 14) : loadDot(this.modelInfo, 7)}<span class="ellipsis">${this.modelInfo.name || t("Modell wählen")}</span>${icon("down", 16)}</button>${this.modelMenu()}</lm-menu>`}
        ${this.actionButtons()}
      </div></div>`;
  }

  private uploadRow() {
    const u = this.upload;
    if (!this.uploadNote && (!u || u.state === "ok")) return nothing;
    return html`<lm-upload-status .task=${u || null} note=${this.uploadNote} restored=${t("Text und Anhänge stehen wieder im Eingabefeld.")}
      @close=${this.closeUpload}></lm-upload-status>`;
  }

  /** Rechts unten: Senden, Stopp und Spracheingabe. Das Mikrofon steht immer ganz rechts, auch neben Stopp (die nächste
   *  Nachricht schon diktieren) und neben Senden (weitersprechen – der neue Text kommt hinten an den vorhandenen). */
  private actionButtons() {
    if (this.uploading) {
      return html`<button class="send" disabled title=${t("Lädt hoch – Senden geht danach wieder")}>${icon("upload")}</button>`;
    }
    const mic = html`<button class="send mic" title=${tb(store.data?.stt?.gesperrt) || t("Spracheingabe")} @click=${this.toggleRec}
      ?disabled=${this.transcribing}>${icon("mic")}</button>`;
    const sendBtn = html`<button class="send" title=${this.busy ? t("Senden – kommt nach der laufenden Antwort dran") : t("Senden")}
      @click=${this.send}>${icon("send")}</button>`;
    if (this.busy) {
      const first = this.canQueue && !this.rec ? sendBtn
        : html`<button class="send stop" title=${t("Stopp")} @click=${this.stopRun}>${icon("stop")}</button>`;
      return html`${first}${this.rec ? nothing : mic}`;
    }
    if (this.rec) return nothing;
    return this.transcribing || (!this.text.trim() && !this.files.length) ? mic : html`${sendBtn}${mic}`;
  }

  private pickFiles() { (this.renderRoot.querySelector("input.pick") as HTMLInputElement | null)?.click(); }

  /** „+“ links unten (wie in Claude): Dateien oder Fotos, in Code der Ordner der Session, im Chat die Werkzeuge.
   *  Einfache Ansicht: nur Dateien – das „+“ öffnet gleich die Dateiauswahl. */
  private plusMenu() {
    if (this.simple) {
      return html`<button class="iconbtn" title=${t("Dateien oder Fotos hinzufügen")} @click=${() => this.pickFiles()}>${icon("plus")}</button>`;
    }
    const envOk = this.mode === "code" && !this.envFixed;  // auch während einer Antwort (wirkt ab dem nächsten Schritt)
    const on = this.mode === "chat" ? this.chatTools().size : 0;
    return html`<lm-menu direction="up"><button slot="trigger" class="iconbtn" title=${t("Hinzufügen")}>${icon("plus")}</button>
      <button class="mi" data-close @click=${() => this.pickFiles()}>${icon("attach", 18)}<span class="grow">${t("Dateien oder Fotos hinzufügen")}</span></button>
      ${this.mode === "code" ? html`<button class="mi" data-close ?disabled=${!envOk} @click=${() => this.openEnv()}>${icon("folder", 18)}
        <span class="grow">${t("Ordner wählen oder anlegen")}<div class="hint">${t("Arbeitsbereich, GitLab oder Nextcloud")}</div></span></button>
        <button class="mi" data-close ?disabled=${!envOk || !hasFolder(this.env) || this.envExtra.length >= 5} @click=${() => this.openExtra()}>${icon("mdi:folder-plus-outline", 18)}
          <span class="grow">${t("Weiteren Ordner hinzufügen")}<div class="hint">${hasFolder(this.env) ? t("Die Session arbeitet dann in mehreren Ordnern") : t("Erst einen GitLab- oder Nextcloud-Ordner wählen")}</div></span></button>` : nothing}
      <div class="msep"></div>
      ${this.mode === "chat" ? html`<lm-submenu><button slot="trigger" class="mi">${icon("tools", 18)}<span class="grow">${t("Werkzeuge im Chat")}</span>
          <span class="hint">${on}</span>${icon("right", 16)}</button>${this.toolsMenu()}</lm-submenu>`
        : html`<div class="hint" style="padding:4px 10px 6px">${t("In Code stehen alle Werkzeuge zur Verfügung; schreibende Aktionen fragen nach.")}</div>`}
      <button class="mi" data-close @click=${() => navigate("/plugins/connectors")}>${icon("mdi:connection", 18)}<span class="grow">${t("Konnektoren und Zugänge")}</span>${icon("right", 16)}</button>
    </lm-menu>`;
  }

  // ---------------------------------------------------------------- Slash-Befehle (ADR-0022, slash.ts)
  private slashCtx(): SlashCtx {
    const d = store.data || {};
    const chat = this.chatId ? (store.chats.get(this.chatId) || (Array.isArray(d.chats) ? d.chats : []).find((c: any) => c.id === this.chatId)) : null;
    return {
      mode: this.mode, hasChat: !!this.chatId,
      canFolder: this.mode === "code" && !this.simple && !this.envFixed && hasFolder(this.env) && this.envExtra.length < 5,
      skills: (d.skills || []).filter((s: any) => s.enabled !== false).map((s: any) => ({ id: s.id, name: s.name })),
      models: this.simple ? [] : this.models.map((m: any) => ({ id: m.id, name: m.name || m.id })),
      loaded: this.chatId ? (chat?.skills_loaded || []) : this.newSkills().map(s => s.id),
      lang: lang(),
    };
  }

  private slashList(): Suggestion[] {
    return this.slashOff || this.rec || this.transcribing ? [] : suggestSlash(this.text, this.slashCtx());
  }

  /** Skills, die der neue Chat geladen haben wird (Projekt, Einstellungen, „/skill“) – wie im Backend (skillsauto.initial). */
  private newSkills() {
    const d = store.data || {};
    const proj = (d.projects || []).find((p: any) => p.id === this.projectId);
    const skills = (d.skills || []).filter((s: any) => s.enabled !== false).map((s: any) => ({ id: s.id, name: s.name }));
    return newChatSkills(proj?.skills_auto, d.settings?.skills_auto, this.skillsNew, this.skillsOff, skills);
  }

  /** Neuer Chat: Chips der Skills, die mit der ersten Nachricht geladen werden; × wählt sie für diesen Chat ab. */
  private newSkillChips() {
    if (this.chatId) return nothing;
    const list = this.newSkills();
    if (!list.length) return nothing;
    const why = (src: string) => src === "project" ? t("Aus dem Projekt – wird in jedem neuen Chat geladen")
      : src === "settings" ? t("Aus den Einstellungen – wird in jedem neuen Chat geladen") : t("Wird mit der ersten Nachricht geladen");
    return html`<div class="files">${list.map(s => html`<span class="file" title=${why(s.source)}>${icon("skill", 16)}
      <span class="ellipsis">${s.name}</span><button title=${t("Für diesen Chat nicht laden")} @click=${() => this.dropNewSkill(s.id)}>${icon("close", 16)}</button></span>`)}</div>`;
  }

  private dropNewSkill(id: string) {
    this.skillsNew = this.skillsNew.filter(x => x !== id);
    if (!this.skillsOff.includes(id)) this.skillsOff = [...this.skillsOff, id];
  }

  private slashFill(s: Suggestion) {
    this.text = s.insert; this.slashSel = 0;
    this.updateComplete.then(() => { const ta = this.ta; if (ta) { ta.focus(); ta.setSelectionRange(ta.value.length, ta.value.length); } this.autosize(); });
  }

  /** Enter ohne offene Liste: ein vollständiger Befehl wird ausgeführt, ein unvollständiger nicht gesendet. */
  private slashTry(): boolean {
    const ctx = this.slashCtx();
    const hit = parseSlash(this.text, ctx);
    if (hit) { this.slashRun(hit); return true; }
    if (isIncomplete(this.text, ctx)) { store.notify(t("Befehl unvollständig – wähle einen Eintrag aus der Liste.")); this.slashOff = false; return true; }
    return false;
  }

  private slashMenu() {
    const sug = this.slashList();
    if (!sug.length) return nothing;
    const sel = Math.min(this.slashSel, sug.length - 1);
    const desc: Record<string, string> = {
      skill: t("Skill in diesen Chat laden"), compact: t("Älteren Verlauf jetzt verdichten"), folder: t("Weiteren Ordner hinzufügen"),
      model: t("Modell wechseln"), new: t("Neuen Chat beginnen"), usage: t("Nutzung und Limits ansehen"), help: t("Alle Befehle zeigen"),
    };
    return html`<div class="slash" role="listbox" aria-label=${t("Befehle")}>${sug.map((s, i) => html`<button role="option" aria-selected=${i === sel}
        class="mi ${i === sel ? "sel" : ""}" @mousedown=${(e: Event) => e.preventDefault()} @mouseenter=${() => (this.slashSel = i)}
        @click=${() => (s.ready ? this.slashRun(s) : this.slashFill(s))}>
        ${icon(s.cmd.id === "skill" ? "skill" : s.cmd.id === "model" ? "sparkle" : s.cmd.id === "folder" ? "folder" : "mdi:console", 18)}
        <span class="grow ellipsis">${s.label}${s.value ? nothing : html` <span class="hint">${desc[s.cmd.id]}</span>`}</span>
        ${s.remove ? html`<span class="hint">${t("geladen – entfernen")}</span>` : nothing}</button>`)}
      <div class="hint legend">${t("↑↓ wählen · Tab ergänzen · Enter ausführen · Esc schließen")}</div></div>`;
  }

  private async slashRun(s: Suggestion) {
    const clear = () => { this.text = ""; this.slashSel = 0; if (this.draftKey) DRAFTS.delete(this.draftKey); this.updateComplete.then(() => this.autosize()); };
    const id = s.cmd.id;
    if (id === "help") { this.text = "/"; this.slashOff = false; this.slashSel = 0; return; }
    clear();
    try {
      if (id === "skill") {
        const on = !s.remove;
        if (!this.chatId) {
          if (on) { this.skillsOff = this.skillsOff.filter(x => x !== s.value); this.skillsNew = [...this.skillsNew.filter(x => x !== s.value), s.value]; }
          else this.dropNewSkill(s.value);
          store.notify(on ? t("„{name}“ wird mit der ersten Nachricht geladen.", { name: s.label }) : t("„{name}“ entfernt.", { name: s.label }));
          return;
        }
        const r = await store.api.ws("chat/skills", { chat_id: this.chatId, skill_id: s.value, on });
        const c = store.chats.get(this.chatId); if (c) c.skills_loaded = r?.skills_loaded || [];
        store.notify(on ? t("„{name}“ ist in diesem Chat geladen.", { name: s.label }) : t("„{name}“ entfernt.", { name: s.label }));
      } else if (id === "compact") {
        const r = await store.api.ws("chat/compact", { chat_id: this.chatId });
        store.notify(r?.summarized ? t("Verlauf verdichtet")
          : r?.reason === "short" ? t("Der Chat ist noch zu kurz zum Verdichten.") : t("Verdichten hat nicht geklappt."));
      } else if (id === "folder") this.openExtra();
      else if (id === "model") await this.pickModel(s.value);
      else if (id === "new") navigate(this.mode === "code" ? "/code" : "/");
      else if (id === "usage") navigate("/settings/usage");
    } catch (e: any) { store.notify(tb(String(e?.message || e))); }
  }

  private openEnv() { this.pickEnv(); }
  /** Ordnerwahl öffnen – auch von außen (Ortszeile und Einführung auf der Code-Startseite), mit `art` gleich bei dieser Art. */
  pickEnv(art = "") { (this.renderRoot.querySelector("lm-env-pick:not([addMode])") as any)?.show?.(art); }
  private openExtra() { (this.renderRoot.querySelector("lm-env-pick[addMode]") as any)?.show?.(); }

  /** Tooltip und Hinweis beim Tippen: Kurzname@Branch, Projekt, Pfad, Branch, Recht, Zugang (codemode.folderDetails). */
  private extraTitle(x: any): string {
    const cred = (store.data?.credentials || []).find((c: any) => c.id === x.zugang);
    return folderDetails(x, cred?.name || "", t);
  }

  /** Touch hat kein Hover: Tippen auf den Ordner-Chip zeigt dieselben Angaben als Hinweis. */
  private showExtra(e: Event, x: any) {
    if ((e.target as HTMLElement).closest("button")) return;   // Entfernen-Knopf
    store.notify(this.extraTitle(x));
  }

  private setExtra(list: any[]) {
    this.envExtra = list;
    this.dispatchEvent(new CustomEvent("envextra", { detail: list }));
  }

  /** Kurzname wie im Backend (codeenv.add_extra) – für eine neue Session, bevor es sie gibt. */
  private extraName(e: any): string {
    const base = String(e.ordner || "").split("/").pop() || String(e.projekt || "").split("/").pop() || e.art || "ordner";
    const taken = new Set(this.envExtra.map(x => x.name));
    let n = base, i = 2;
    while (taken.has(n)) n = `${base}-${i++}`;
    return n;
  }

  private async removeExtra(name: string) {
    if (!this.envChat) { this.setExtra(this.envExtra.filter(x => x.name !== name)); return; }
    try { const r = await store.api.ws("chat/env_extra", { chat_id: this.envChat, remove: name }); this.setExtra(r.env_extra || []); }
    catch (e: any) { store.notify(tb(String(e.message || e))); }
  }

  /** Moduswahl „Fragen / Auto“ neben dem Modell (nur Expertenansicht, nur wenn der Admin es erlaubt). */
  private autoMenu() {
    const on = this.automode === "auto";
    const pick = async (want: boolean) => {
      if (want === on && !(want && this.autoPaused)) return;  // pausiert: „Auto“ erneut wählen macht weiter
      if (want && !(await confirmAutomode())) return;
      this.dispatchEvent(new CustomEvent("automode", { detail: want }));
    };
    return html`<lm-menu direction="up" align="right"><button slot="trigger" class="model ${on ? "auto" : ""}"
        title=${on ? (this.autoPaused ? t("Auto-Modus pausiert – LLMitMir fragt wieder") : t("Auto-Modus: handelt ohne zu fragen")) : t("Fragt vor schreibenden Aktionen")}>
        ${icon(on ? (this.autoPaused ? "mdi:pause-circle-outline" : "mdi:lightning-bolt-outline") : "mdi:hand-back-right-outline", 14)}<span class="hide-s">${on ? t("Auto") : t("Fragen")}</span>${icon("down", 16)}</button>
      <div class="mh">${t("Schreibende Aktionen")}</div>
      <button class="mi ${on ? "" : "sel"}" data-close @click=${() => pick(false)}>${icon("mdi:hand-back-right-outline", 18)}<span class="grow">${t("Fragen")}<div class="hint">${t("Vor jeder schreibenden Aktion fragen")}</div></span></button>
      <button class="mi ${on ? "sel" : ""}" data-close @click=${() => pick(true)}>${icon("mdi:lightning-bolt-outline", 18)}<span class="grow">${t("Auto")}<div class="hint">${t("Ohne Fragen handeln, Heikles fragt weiter")}</div></span></button>
      ${on && this.autoPaused ? html`<div class="hint" style="padding:6px 12px">${t("Pausiert: LLMitMir hat mehrmals nachfragen müssen. Wähle „Auto“ erneut, um weiterzumachen.")}</div>` : nothing}
    </lm-menu>`;
  }
}

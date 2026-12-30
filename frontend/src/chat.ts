// Chat / code session / task-run view.
import { LitElement, css, html, nothing } from "lit";
import { property, state, query } from "lit/decorators.js";
import { base, icon, md, mdLive, fmtNum, fmtTime, fmtDuration, copyText, menuItemStyles, confirmDialog, safeElement } from "./ui";
import { chatSkeleton, skeletonStyles } from "./skeleton";
import { store, navigate, isSimple, permHere, DELTA } from "./api";
import { stepTitle } from "./websearch";
import { t, tb, lang, dateLocale } from "./i18n";
import { modelById, modelName } from "./modelpick";
import { subPath } from "./subpath";
import { offerCard, isBilled, isExternal, externalCss, chatLock, ext } from "./external";
import { klassenChips, klassenKurz, lokalCard, ortText } from "./chatklasse";
import { modellOrt } from "./klassenlogik";
import { dateiFrageCard, isDateiFrage } from "./dateifrage";
import { openFileViewer } from "./viewer";
import { fileFromHref, kindLabel, linkFileNames, stepFiles } from "./chatfiles";
import { diffSet } from "./difflogic";
import "./diffview";
import { IMAGE_NAME, attachmentThumbs, toolThumbs, type Thumb } from "./thumbs";  // Miniaturen verarbeiteter Bilder
import type { SendDetail } from "./composer";
import "./composer";
import "./connectors";
import { stepAsk, stepReached, stepBannerCss } from "./stepbanner";
import { reasonLabel } from "./credhintbar";
import "./splitview";    // Seitenbereich rechts (Split-Screen)
import "./sessionrail";  // erster Reiter: Session Rail
import "./codetabs";     // Code: Umgebung, Dateien, Editor (Paket 15d)
import { openMessage } from "./message";
import { branchGone, folderDetails, hasFolder, inModeItems, isCodeKind } from "./codemode";
import { placeOf } from "./codeintro";
import { credCardTexts, quoted, quotedList } from "./credcard";
import { autoOpen, chatContext, mailContext, permissionContext, vorlageContext } from "./messagelogic";
import { openSide } from "./splitview";
import { findBlocks, stepArg, stepTarget, summarize, type ToolBlock, type ToolRow } from "./toolgroups";  // Aufrufe zwischen zwei Texten als eine Zeile
import { firstNew } from "./newline";  // „Neu“-Linie
import { befund, exitWarn, type Befund } from "./toolview";  // Befundzeile und gelber Haken (Werkzeugkarten, Entwurf D)
import "./toolcard";

/** Grüner Haken, wenn das Werkzeug lief; gelb, wenn ein Befehl mit Exit-Code ≠ 0 endete (Nutzer, 23.12.2026). */
function okIcon(m: any, size: number) {
  return !isSimple() && exitWarn(m) ? html`<span class="den" title=${t("Lief, aber Exit-Code ≠ 0")}>${icon("check", size)}</span>` : html`<span class="ok">${icon("check", size)}</span>`;
}

/** Befundzeile unter der Schrittzeile (Expertenansicht): Badge (Status, Exit-Code) und ein Satz. */
function befLine(f: Befund, title = "") {
  return html`<div class="bef ${f.err ? "err" : ""}" title=${title || f.text}>${f.err ? icon("alert", 14)
    : f.badge ? html`<span class="badge ${f.tone || ""}">${f.badge}</span>` : nothing}<span class="ellipsis">${f.text}</span></div>`;
}

/** Datei eines Code-Werkzeugs (lesen, schreiben, ändern, verschieben), die sich im Editor öffnen lässt – sonst "". */
function codeFile(m: any, chat: any): string {
  if (!chat || !hasFolder(chat.env) || m.status !== "ok" || isSimple()) return "";
  const a = m.args || {};
  if (m.name === "code_move") return String(a.nach || "");
  return ["code_read", "code_write", "code_edit"].includes(m.name) ? String(a.pfad || "") : "";
}

/** Frage nach mehr Modellaufrufen (Werkzeug „more_steps“). */
const isStepAsk = (p: any) => p.tool === "more_steps" || !!p.steps;
/** Karten eines Sendewerkzeugs, deren Popup sich auf diesem Gerät schon einmal von selbst geöffnet hat (ADR 0020). */
const POPUP_SEEN = new Set<string>();

const STATUS_TEXT: Record<string, string> = {
  queued: "In der Warteschlange …", thinking: "Denkt nach …", streaming: "Schreibt …", tool: "Arbeitet …",
  waiting_permission: "Wartet auf Freigabe", waiting_sub_permission: "Eine Teilaufgabe wartet auf dich", retry: "Modell ausgelastet – neuer Versuch", quota_wait: "Limit erreicht – wartet",
  waiting_subs: "Wartet auf Teilaufgaben …",
};

// Proposed / applied changes to skills, scheduled tasks and credentials (change sets from changes.py).
const CHANGE_ART: Record<string, [string, string, string]> = {
  skill: ["Skill", "mdi:school-outline", "Skills"], aufgabe: ["Geplante Aufgabe", "mdi:calendar-clock-outline", "Geplant"],
  zugang: ["Zugang", "mdi:key-outline", "Zugänge"], dashboard: ["Dashboard", "mdi:view-dashboard-outline", "Dashboards"],
  kachel: ["Kachel", "mdi:view-grid-outline", "Dashboards"],
};
const CHANGE_VERB: Record<string, [string, string]> = { anlegen: ["neu", "add"], aendern: ["ändern", "upd"], loeschen: ["löschen", "del"] };
const CHANGE_ASK: Record<string, string> = { anlegen: "Soll ich {what} {name} anlegen?", aendern: "Soll ich {what} {name} ändern?",
  loeschen: "Soll ich {what} {name} löschen?" };
// Simple view: what the assistant is doing, in plain words (by tool group).
const DOING: Record<string, string> = {
  web: "Sucht im Internet …", ha: "Schaut im Zuhause nach …", dav: "Schaut in deiner Nextcloud nach …",
  ews: "Schaut in deinen Exchange-Kalender …", http: "Fragt einen Dienst ab …",
  files: "Liest Dateien …", skills: "Liest eine Anleitung …", werkbank: "Rechnet und erstellt Dateien …", notify: "Schickt eine Nachricht …",
  progress: "Plant die nächsten Schritte …", llmitmir: "Schaut in LLMitMir nach …", model: "Schaut sich den Anhang an …",
  unterchat: "Verteilt die Arbeit …", teilergebnis: "Fasst das Ergebnis zusammen …",
};
const GROUP_PLAIN: Record<string, string> = {
  web: "das Internet", dav: "deine Nextcloud", ews: "dein Exchange-Kalender", http: "Abfragen bei anderen Diensten",
  files: "Dateien", notify: "Benachrichtigungen",
  skills: "deine Anleitungen (Skills)", werkbank: "die Werkbank (Programme ausführen)", ha: "Home Assistant",
};
const CHANGE_WHAT: Record<string, string> = { skill: "den Skill", aufgabe: "die geplante Aufgabe", zugang: "den Zugang",
  dashboard: "das Dashboard", kachel: "die Kachel" };
const tsDate = (ts: any) => (typeof ts === "number" ? new Date(ts * 1000) : ts ? new Date(ts) : null);
const hm = (ts: any) => tsDate(ts)?.toLocaleTimeString(dateLocale(), { hour: "2-digit", minute: "2-digit" }) || "";
function dayLabel(ts: any): string {
  const d = tsDate(ts); if (!d) return "";
  const today = new Date(); const y = new Date(); y.setDate(today.getDate() - 1);
  if (d.toDateString() === today.toDateString()) return t("Heute");
  if (d.toDateString() === y.toDateString()) return t("Gestern");
  return d.toLocaleDateString(dateLocale(), { weekday: "long", day: "numeric", month: "long", year: d.getFullYear() !== today.getFullYear() ? "numeric" : undefined });
}
/** Errors people can act on are shown as they are; technical ones get a plain sentence (details stay available). */
const plainError = (e: string) => /Schlüssel|Kontingent|Limit|Admin|Einstellungen|Zustimmung|extern|Projekt|Datenklasse|interne Daten/.test(e) ? tb(e)
  : t("Die KI hat gerade nicht richtig geantwortet. Versuch es bitte gleich noch einmal.");

/** Simple view: text of an external model is only shown once its step is over. Claude announces nearly every tool call
 *  with a sentence ("Ich schaue kurz nach …"); streamed live, it flashed up and vanished again when the tool call came. */
const heldBack = (m: any) => !!m?.streaming && isBilled(m.model);

const isLong = (v: any) => typeof v === "string" && (v.includes("\n") || v.length > 120);
const fmtSec = (s: number) => { const x = s.toFixed(1); return (lang() === "de" ? x.replace(".", ",") : x) + " s"; };
/** „Läuft (kostenpflichtig) bei …“ – Hinweis für externe Modelle. */
const runsAt = (model: string) => {
  const op = tb(modelById(model)?.operator);
  if (isBilled(model)) return op ? t("Läuft kostenpflichtig bei {op}", { op }) : t("Läuft kostenpflichtig bei einem externen Anbieter");
  return op ? t("Läuft bei {op}", { op }) : t("Läuft bei einem externen Anbieter");
};

/** Bis zu zwei Zeilen aus einem Befehl – genug, um zu sehen, was gerade läuft. */
function cmdPreview(a: any): string[] {
  const raw = String(a?.befehl ?? "").trim();
  if (!raw) return [];
  const lines = raw.split("\n").map(l => l.trim()).filter(Boolean);
  const out = lines.slice(0, 2).map(l => (l.length > 110 ? l.slice(0, 109) + "…" : l));
  if (lines.length > 2) out[out.length - 1] += " …";
  return out;
}

function changeField(f: any, aktion: string) {
  let val: any;
  if (f.diff) {
    val = html`<div class="diff">${f.diff.map(([op, line]: [string, any]) => op === "…"
      ? html`<div class="s">⋯ ${t(line === 1 ? "{n} unveränderte Zeile" : "{n} unveränderte Zeilen", { n: line })}</div>`
      : html`<div class=${op === "+" ? "a" : op === "-" ? "d" : "c"}>${line || " "}</div>`)}</div>`;
  } else if (aktion === "aendern") {
    val = isLong(f.alt) || isLong(f.neu)
      ? html`${f.alt ? html`<div class="blk gone">${f.alt}</div>` : nothing}${f.neu ? html`<div class="blk add">${f.neu}</div>` : html`<span class="old">${t("leer")}</span>`}`
      : html`${f.alt ? html`<span class="old">${f.alt}</span>` : html`<span class="muted">${t("leer")}</span>`}<span class="arrow">→</span>${f.neu ? html`<span class="new">${f.neu}</span>` : html`<span class="muted">${t("leer")}</span>`}`;
  } else {
    const v = aktion === "loeschen" ? f.alt : f.neu;
    val = isLong(v) ? html`<div class="blk ${aktion === "loeschen" ? "gone" : ""}">${v}</div>` : html`<span class=${aktion === "loeschen" ? "gonetxt" : ""}>${v || "–"}</span>`;
  }
  return html`<div class="k">${tb(f.feld)}</div><div class="v">${val}</div>`;
}

export function changeView(ch: any, status?: string) {
  const [art, ic] = CHANGE_ART[ch.art] || [ch.art, "mdi:tools"];
  const [verb, cls] = CHANGE_VERB[ch.aktion] || [ch.aktion, "upd"];
  const st = status === "ok" ? html`<span class="chip ok">${icon("check", 14)} ${t("übernommen")}</span>`
    : status === "denied" ? html`<span class="chip warn">${t("abgelehnt")}</span>`
    : status === "error" ? html`<span class="chip err">${t("fehlgeschlagen")}</span>`
    : status === "running" ? html`<span class="spin"></span>` : nothing;
  return html`<div class="chg ${cls}">
    <div class="chg-h">${icon(ic, 18)}<span class="grow"><span class="muted">${t(art)}</span> <b>${ch.name}</b></span>
      <span class="badge ${cls}">${t(verb)}</span>${st}</div>
    ${ch.hinweis ? html`<div class="chg-note">${icon("alert", 16)} ${tb(ch.hinweis)}</div>` : nothing}
    ${ch.felder?.length ? html`<div class="chg-f">${ch.felder.map((f: any) => changeField(f, ch.aktion))}</div>` : nothing}
  </div>`;
}

@safeElement("lm-chat")
export class ChatView extends LitElement {
  @property() chatId = "";
  @property({ type: Boolean }) narrow = false;
  @state() private openSteps = new Set<string>();
  @state() private openSections = new Set<string>();  // aufgeklappte Abschnitte (Schlüssel: erster Aufruf)
  @state() private newFrom = "";                      // „Neu“-Linie steht vor diesem Eintrag ("" = keine)
  @state() private editTitle = false;
  @state() private now = Date.now();
  @state() private hideHint = "";
  @state() private stick = true;
  @state() private stepAnswer: { id: string; d: string } | null = null;   // gewählte Antwort auf die Limit-Frage
  @state() private stepClosed = new Set<string>();                       // weggeklickte „Limit erreicht“-Meldungen
  @query(".scroll") private scroller!: HTMLElement;
  private _selfScroll = false;
  private _jumping = false;
  private _tick: any;
  private _hidden: { at: number; seen: number } | null = null;   // Fenster verdeckt: seit wann (Gerät), gelesen bis (Server)
  private _pending = false;
  /** Beim Schreiben kommen viele kleine Ereignisse: hoechstens alle 16 ms neu zeichnen,
   *  sonst haengt das Scrollen hinterher. setTimeout statt requestAnimationFrame, damit
   *  auch im Hintergrund weiter gezeichnet wird. */
  private _onChange = () => {
    if (this._pending) return;
    this._pending = true;
    setTimeout(() => {
      this._pending = false;
      this.requestUpdate();
      this.updateComplete.then(() => this.autoscroll());
    }, 16);
  };

  static styles = [base, menuItemStyles, externalCss, stepBannerCss, skeletonStyles, css`
    :host { display: flex; height: 100%; min-height: 0; }
    .offer { display: grid; gap: 8px; font-size: 13.5px; margin-top: 4px; }
    .offer svg { vertical-align: -3px; color: var(--lm-warn); }
    .main { flex: 1; display: flex; flex-direction: column; min-width: 0; height: 100%; }
    /* Kein overflow: hidden in der Kopfzeile – sonst schneidet sie ihre eigenen
       Menüs ab, und die drei Punkte öffnen ein leeres Feld. Stattdessen schrumpfen
       Titel und Chips, damit nichts über die Fensterbreite hinausläuft. */
    header { display: flex; align-items: center; gap: 6px; padding: 8px 12px; min-height: 52px; }
    header > .chip { flex: 0 1 auto; min-width: 0; overflow: hidden; }
    /* Code-Session: Kopfzeile nennt den Ort wie eine Entwicklungsumgebung – Repo bzw. Zugang, Ordner, Branch */
    .chip.code { background: var(--lm-code-soft); color: var(--lm-code); }
    .chip.code .loc { font-family: var(--lm-mono); font-size: 11.5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; min-width: 0; }
    .chip.code .sep { opacity: .45; }
    header .title { flex: 0 1 auto; min-width: 0; font-weight: 560; font-size: 15px; padding: 6px 8px; border-radius: 8px; cursor: pointer; max-width: 60vw; }
    header .title:hover { background: var(--lm-hover); }
    header input { flex: 0 1 auto; min-width: 0; max-width: 420px; padding: 6px 8px; }
    /* Der Chat darf nie breiter als das Fenster werden: Raster mit minmax(0, 1fr) und
       min-width: 0 an den Kindern, damit breite Inhalte (Code, Tabellen) nur in ihrem
       eigenen Kasten scrollen und nicht den ganzen Verlauf auseinanderziehen. */
    .scroll { flex: 1; min-height: 0; overflow-y: auto; overflow-x: hidden; overscroll-behavior: contain; }
    .thread { max-width: 780px; margin: 0 auto; padding: 10px 22px 30px; display: grid; grid-template-columns: minmax(0, 1fr); gap: 22px; }
    .thread > * { min-width: 0; }
    .user { justify-self: end; max-width: min(85%, 640px); background: var(--lm-user); border-radius: 18px 18px 6px 18px;
      padding: 10px 15px; white-space: pre-wrap; overflow-wrap: anywhere; line-height: 1.55; font-size: 15.5px; animation: fadeIn .25s; }
    /* Nachrichten, die waehrend eines Laufs geschrieben wurden: sichtbar, aber noch nicht dran */
    .queued { display: grid; gap: 10px; }
    .qrow { display: grid; gap: 4px; justify-items: end; }
    .qrow .user, .qrow .bubble { opacity: .62; }
    .qmeta { display: flex; align-items: center; gap: 5px; font-size: 12px; color: var(--lm-faint); padding-right: 4px; }
    .qmeta .iconbtn { padding: 2px; }
    .qmeta .btn.tiny { padding: 2px 9px; font-size: 12px; border-radius: 8px; }
    .att { display: flex; flex-wrap: wrap; gap: 6px; justify-content: flex-end; margin-bottom: 6px; }
    .att button { border: 1px solid var(--lm-line); background: var(--lm-raise); border-radius: 10px; padding: 4px 9px; font-size: 12.5px;
      cursor: pointer; display: inline-flex; gap: 5px; align-items: center; }
    .asst { display: grid; grid-template-columns: minmax(0, 1fr); gap: 8px; animation: fadeIn .25s; }
    /* Miniaturen verarbeiteter Bilder (L1): rechts neben der Antwort bzw. dem Prompt */
    .asst.img { grid-template-columns: minmax(0, 1fr) auto; column-gap: 12px; }
    .asst.img > * { grid-column: 1; }
    .asst.img > lm-thumbs { grid-column: 2; grid-row: 1 / span 9; align-self: start; }
    .urow { justify-self: end; display: flex; gap: 8px; align-items: flex-start; max-width: min(92%, 700px); min-width: 0; }
    .urow > .user, .urow > .bubble { max-width: none; min-width: 0; }
    .arow { justify-self: start; display: flex; gap: 8px; align-items: flex-start; max-width: min(92%, 700px); min-width: 0; }
    .arow > .bubble { max-width: none; min-width: 0; }
    .tailimgs { justify-self: end; }
    .asst > * { min-width: 0; }
    .meta { display: flex; align-items: center; gap: 2px; color: var(--lm-faint); font-size: 12px; opacity: 0; transition: opacity .2s; }
    .asst:hover .meta, .asst.last .meta { opacity: 1; }
    .meta .iconbtn { width: 30px; height: 30px; }
    .think { border-left: 2px solid var(--lm-line); padding: 2px 0 2px 12px; }
    .think summary { cursor: pointer; color: var(--lm-muted); font-size: 13px; list-style: none; display: flex; gap: 6px; align-items: center; }
    .think summary::-webkit-details-marker { display: none; }
    .think .txt { white-space: pre-wrap; overflow-wrap: anywhere; color: var(--lm-muted); font-size: 13.5px; line-height: 1.55; margin-top: 6px; max-height: 320px; overflow-y: auto; }
    .steps { border: 1px solid var(--lm-line); border-radius: 14px; overflow: hidden; background: var(--lm-panel); }
    .step { display: grid; gap: 2px; padding: 9px 12px; cursor: pointer; font-size: 13.5px; }
    .step + .step, .step + .detail, .detail + .step { border-top: 1px solid var(--lm-line); }
    .step:hover { background: var(--lm-hover); }
    .step .srow { display: flex; align-items: center; gap: 10px; min-width: 0; }
    .step .srow .reply { width: 28px; height: 28px; margin: -4px -4px -4px 0; }
    .step .lbl { font-weight: 520; min-width: 0; flex: 0 0 auto; max-width: 55%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    /* Der Eingabetext gibt zuerst nach: sonst quetscht der Chip „Gründlich · 5 Engines“ (oder der Konnektor) den Namen auf einen Buchstaben. */
    .step .arg { color: var(--lm-muted); min-width: 0; flex: 1 1 0; }
    .step .via { flex: none; display: inline-flex; align-items: center; gap: 4px; font-size: 11.5px; padding: 2px 8px; border-radius: 999px;
      background: var(--lm-accent-soft); color: var(--lm-accent); max-width: 45%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    /* Grund eines Zugangsproblems (credproblem.py) – sichtbar auch im eingeklappten Schritt */
    .step .reason { flex: none; font-size: 11.5px; font-weight: 500; padding: 2px 8px; border-radius: 999px; white-space: nowrap;
      background: color-mix(in srgb, var(--lm-err) 12%, transparent); color: var(--lm-err); }
    .perm.kform { gap: 12px; }
    .step .st { margin-left: auto; display: flex; align-items: center; gap: 6px; color: var(--lm-faint); font-size: 12px; flex: none; }
    /* Kurze Vorschau auf den Befehl: höchstens zwei Zeilen, jede in einer Zeile gekürzt. */
    .step .prev { font-family: var(--lm-mono); font-size: 11.5px; line-height: 1.45; color: var(--lm-muted); padding-left: 28px; min-width: 0; }
    .step .prev div { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .ok { color: var(--lm-ok); } .err { color: var(--lm-err); } .den { color: var(--lm-warn); }
    /* Befundzeile (toolview.ts): was herauskam, schon zugeklappt; Fehler rot, Badge mit Status oder Exit-Code */
    .step .bef { padding-left: 28px; font-size: 12.5px; color: var(--lm-muted); display: flex; gap: 8px; align-items: center; min-width: 0; margin-top: 1px; }
    .step .bef.err { color: var(--lm-err); }
    .step .bef .badge { flex: none; font-family: var(--lm-mono); font-size: 11px; font-weight: 500; padding: 0 6px; border-radius: 5px; text-transform: none; letter-spacing: 0; background: var(--lm-hover); color: var(--lm-muted); }
    .step .bef .badge.ok { background: color-mix(in srgb, var(--lm-ok) 15%, transparent); color: var(--lm-ok); }
    .step .bef .badge.err { background: color-mix(in srgb, var(--lm-err) 15%, transparent); color: var(--lm-err); }
    /* Abschnitt: alle Aufrufe zwischen zwei Texten als eine ruhige Zeile (toolgroups.ts); aufgeklappt die bekannten Karten */
    .tools { display: grid; grid-template-columns: minmax(0, 1fr); gap: 8px; }
    .asst.mid { margin-bottom: -12px; }   /* Zwischenansage und ihre Schritte gehören zusammen */
    .sect { display: grid; grid-template-columns: minmax(0, 1fr); gap: 8px; }
    .sect > .sline { font: inherit; border: 0; background: none; text-align: left; color: var(--lm-muted); font-size: 13.5px; line-height: 1.4; cursor: pointer;
      display: grid; gap: 3px; padding: 5px 8px; margin: 0 -8px; border-radius: 8px; min-width: 0; }
    .sect > .sline:hover { background: var(--lm-hover); color: var(--lm-text); }
    .sect > .sline:focus-visible { outline: 2px solid var(--lm-accent); outline-offset: -2px; }
    .sline .sl { display: flex; align-items: center; gap: 8px; min-width: 0; }
    .sline svg { flex: none; }
    .sline .txt { min-width: 0; }
    .sline .tgt { color: var(--lm-faint); min-width: 0; flex: 0 1 auto; }
    .sline .ms { color: var(--lm-faint); font-size: 12px; flex: none; }
    .sline .spin { width: 13px; height: 13px; margin: 0 1px; }
    @media (max-width: 560px) { .sline .txt { white-space: normal; } }   /* Telefon: umbrechen statt abschneiden */
    .steps > .think { border-left: 0; padding: 8px 13px; }
    .steps > * + .think, .steps > .think + * { border-top: 1px solid var(--lm-line); }
    /* „Neu“: ab hier seit dem letzten Blick dazugekommen */
    .neu { display: flex; align-items: center; gap: 10px; color: var(--lm-accent); font-size: 12px; font-weight: 560; line-height: 1; }
    .neu::before, .neu::after { content: ""; height: 1px; background: color-mix(in srgb, var(--lm-accent) 40%, transparent); flex: 1; }
    .neu::after { flex: 0 0 14px; }
    .detail { padding: 10px 12px 12px 40px; font-size: 12.5px; background: var(--lm-side); }
    @media (max-width: 560px) { .detail { padding-left: 12px; } }   /* Telefon: Platz für Tabelle und Terminal */
    .detail pre { margin: 4px 0 8px; white-space: pre-wrap; word-break: break-word; font-family: var(--lm-mono); font-size: 12px;
      max-height: 280px; overflow-y: auto; background: var(--lm-panel); border: 1px solid var(--lm-line); padding: 8px; border-radius: 8px; }
    .perm.slow { border-color: color-mix(in srgb, var(--lm-warn) 45%, var(--lm-line)); }
    .perm.slow > .row:first-child svg { color: var(--lm-warn); }
    .running { display: flex; align-items: center; gap: 10px; color: var(--lm-muted); font-size: 14px; padding: 4px 0; }
    .runcmd { font-family: var(--lm-mono); font-size: 11.5px; color: var(--lm-faint); padding-left: 30px; margin-top: -4px;
      white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .caret { display: inline-block; width: 8px; height: 1.05em; background: var(--lm-accent); border-radius: 2px; vertical-align: text-bottom;
      margin-left: 2px; animation: caret 1s steps(2) infinite; }
    @keyframes caret { 50% { opacity: 0; } }
    .error { border: 1px solid color-mix(in srgb, var(--lm-err) 40%, var(--lm-line)); background: color-mix(in srgb, var(--lm-err) 7%, var(--lm-panel));
      border-radius: 12px; padding: 12px 14px; display: flex; gap: 10px; align-items: flex-start; font-size: 14px; }
    lm-diff.changes { margin: 8px 0 4px; }
    .commit { display: flex; align-items: center; gap: 6px; font-size: 12.5px; color: var(--lm-muted); margin: 6px 0 2px; min-width: 0; }
    .commit.err { color: var(--lm-err); }
    .commit a { color: var(--lm-accent); white-space: nowrap; }
    .perm { border: 1px solid color-mix(in srgb, var(--lm-accent) 45%, var(--lm-line)); background: var(--lm-panel); border-radius: 16px;
      padding: 14px 16px; box-shadow: var(--lm-shadow); animation: fadeIn .25s; display: grid; gap: 10px; }
    .perm pre { margin: 0; font-family: var(--lm-mono); font-size: 12px; white-space: pre-wrap; word-break: break-word; max-height: 180px;
      overflow-y: auto; background: var(--lm-side); padding: 8px 10px; border-radius: 8px; }
    .perm .row { flex-wrap: wrap; }
    .chg { border: 1px solid var(--lm-line); border-radius: 12px; background: var(--lm-panel); overflow: hidden; cursor: auto; }
    .chg-h { display: flex; align-items: center; gap: 8px; padding: 9px 12px; border-bottom: 1px solid var(--lm-line); font-size: 14px; }
    .chg-h .chip { display: inline-flex; align-items: center; gap: 3px; }
    .badge { font-size: 11.5px; font-weight: 600; padding: 2px 9px; border-radius: 999px; text-transform: uppercase; letter-spacing: .03em; }
    .badge.add { background: color-mix(in srgb, var(--lm-ok) 15%, transparent); color: var(--lm-ok); }
    .badge.upd { background: var(--lm-accent-soft); color: var(--lm-accent); }
    .badge.del { background: color-mix(in srgb, var(--lm-err) 13%, transparent); color: var(--lm-err); }
    .chg.add { border-left: 3px solid var(--lm-ok); } .chg.upd { border-left: 3px solid var(--lm-accent); } .chg.del { border-left: 3px solid var(--lm-err); }
    .chg-note { display: flex; gap: 6px; align-items: center; padding: 8px 12px; font-size: 13px; color: var(--lm-warn);
      background: color-mix(in srgb, var(--lm-warn) 8%, transparent); border-bottom: 1px solid var(--lm-line); }
    .chg-f { display: grid; grid-template-columns: minmax(0, max-content) minmax(0, 1fr); gap: 9px 14px; padding: 11px 12px; font-size: 13.5px; align-items: baseline; }
    .chg-f .k { color: var(--lm-muted); font-size: 12.5px; }
    .chg-f .v { min-width: 0; overflow-wrap: anywhere; display: flex; flex-wrap: wrap; gap: 4px 6px; align-items: baseline; }
    .chg-f .v > .diff, .chg-f .v > .blk { flex: 1 1 100%; }
    .old { text-decoration: line-through; color: var(--lm-err); background: color-mix(in srgb, var(--lm-err) 9%, transparent); border-radius: 4px; padding: 0 5px; }
    .new { color: var(--lm-ok); background: color-mix(in srgb, var(--lm-ok) 11%, transparent); border-radius: 4px; padding: 0 5px; font-weight: 520; }
    .arrow { color: var(--lm-faint); } .gonetxt { text-decoration: line-through; color: var(--lm-muted); }
    .blk { white-space: pre-wrap; overflow-wrap: anywhere; font-size: 13px; line-height: 1.5; max-height: 240px; overflow-y: auto; background: var(--lm-side);
      border-radius: 8px; padding: 7px 10px; }
    .blk.add { border-left: 3px solid var(--lm-ok); } .blk.gone { border-left: 3px solid var(--lm-err); color: var(--lm-muted); text-decoration: line-through; }
    .diff { font-family: var(--lm-mono); font-size: 12px; line-height: 1.55; border: 1px solid var(--lm-line); border-radius: 8px; overflow-y: auto; max-height: 340px; }
    .diff > div { white-space: pre-wrap; word-break: break-word; padding: 1px 10px 1px 24px; position: relative; }
    .diff .a { background: color-mix(in srgb, var(--lm-ok) 13%, transparent); }
    .diff .a::before { content: "+"; position: absolute; left: 9px; color: var(--lm-ok); font-weight: 700; }
    .diff .d { background: color-mix(in srgb, var(--lm-err) 11%, transparent); }
    .diff .d::before { content: "−"; position: absolute; left: 9px; color: var(--lm-err); font-weight: 700; }
    .diff .c { color: var(--lm-muted); }
    .diff .s { color: var(--lm-faint); font-style: italic; background: var(--lm-side); padding-left: 10px; font-family: inherit; }
    .chgd { padding: 0 12px 12px 12px; background: var(--lm-panel); cursor: auto; }
    @media (max-width: 560px) { .chg-f { grid-template-columns: minmax(0, 1fr); gap: 2px 0; } .chg-f .v { margin-bottom: 8px; } }
    .foot { padding: 0 16px 14px; max-width: 812px; margin: 0 auto; width: 100%; position: relative; }
    .jump { position: absolute; top: -46px; left: 50%; transform: translateX(-50%); }
    .jump .btn { border-radius: 999px; background: var(--lm-panel); box-shadow: var(--lm-shadow); font-size: 13px; padding: 6px 14px; min-height: 32px; }
    .note { text-align: center; font-size: 11.5px; color: var(--lm-faint); margin-top: 6px; }
    .spin { width: 16px; height: 16px; border: 2px solid var(--lm-accent-soft); border-top-color: var(--lm-accent); border-radius: 50%;
      animation: rot .8s linear infinite; flex: none; margin-top: 1px; }
    @keyframes rot { to { transform: rotate(360deg); } }
    .empty { text-align: center; color: var(--lm-muted); padding: 60px 20px; }
    /* simple view: messenger-style bubbles */
    :host { --lm-me: color-mix(in srgb, var(--lm-accent) 16%, var(--lm-panel)); }
    .thread.simple { gap: 8px; padding-top: 14px; }
    .day { justify-self: center; margin: 10px 0 4px; font-size: 12px; color: var(--lm-muted); background: var(--lm-panel);
      border: 1px solid var(--lm-line); padding: 3px 11px; border-radius: 999px; }
    .sys { justify-self: center; font-size: 12.5px; color: var(--lm-muted); background: var(--lm-hover); padding: 6px 12px; border-radius: 10px;
      text-align: center; max-width: 90%; display: flex; gap: 6px; align-items: center; }
    .bubble { max-width: min(84%, 640px); min-width: 0; padding: 8px 12px 5px; border-radius: 18px; line-height: 1.5; font-size: 15.5px;
      overflow-wrap: anywhere; animation: bin .22s ease both; }
    .bubble.me { justify-self: end; background: var(--lm-me); border-bottom-right-radius: 6px; }
    .bubble.ai { justify-self: start; background: var(--lm-panel); border: 1px solid var(--lm-line); border-bottom-left-radius: 6px;
      box-shadow: 0 1px 2px rgba(0,0,0,.04); }
    .bubble > * { min-width: 0; }
    .bubble .btxt { white-space: pre-wrap; overflow-wrap: anywhere; }
    .bubble .md { font-size: 15.5px; }
    .bubble .md > :last-child { margin-bottom: 0; }
    .bubble .md > :first-child { margin-top: 0; }
    .bfoot { display: flex; align-items: center; justify-content: flex-end; gap: 2px; margin-top: 2px; min-height: 18px; }
    .bt { font-size: 11px; color: var(--lm-faint); margin-left: 6px; white-space: nowrap; }
    .bubble.me .bt { display: block; text-align: right; margin-top: 1px; }
    .mini { border: 0; background: none; color: var(--lm-faint); width: 28px; height: 28px; border-radius: 8px; display: grid; place-items: center; cursor: pointer; }
    .mini:hover { background: var(--lm-hover); color: var(--lm-text); }
    .fcards { display: flex; flex-wrap: wrap; gap: 6px; padding: 6px 12px 8px; background: var(--lm-panel); border-top: 1px solid var(--lm-line); }
    .fcards button, .fcards-simple button { border: 1px solid var(--lm-line); background: var(--lm-raise); border-radius: 10px; padding: 5px 10px; font-size: 13px;
      cursor: pointer; display: inline-flex; gap: 7px; align-items: center; max-width: 100%; min-width: 0; }
    .fcards button:hover, .fcards-simple button:hover { background: var(--lm-hover); }
    .fk { color: var(--lm-muted); font-size: 11.5px; flex: none; }
    .batt { display: flex; flex-wrap: wrap; gap: 6px; margin: 2px 0 6px; }
    .batt button { border: 0; background: color-mix(in srgb, var(--lm-panel) 70%, transparent); border-radius: 10px; padding: 6px 10px; font-size: 13px;
      cursor: pointer; display: inline-flex; gap: 6px; align-items: center; max-width: 100%; }
    .bubble.fail { border-color: color-mix(in srgb, var(--lm-err) 40%, var(--lm-line)); display: grid; gap: 8px; padding: 10px 14px 6px; }
    .bubble.ask { border-color: color-mix(in srgb, var(--lm-accent) 55%, var(--lm-line)); display: grid; gap: 10px; padding: 12px 14px;
      max-width: min(94%, 640px); box-shadow: var(--lm-shadow); }
    .brow { display: flex; flex-wrap: wrap; gap: 8px; }
    details.why > summary { cursor: pointer; font-size: 13px; color: var(--lm-muted); list-style: none; display: inline-flex; gap: 4px; align-items: center; }
    details.why > summary::-webkit-details-marker { display: none; }
    details.why[open] > summary { margin-bottom: 8px; }
    details.why pre { margin: 0; font-family: var(--lm-mono); font-size: 12px; white-space: pre-wrap; word-break: break-word; max-height: 200px;
      overflow-y: auto; background: var(--lm-side); padding: 8px 10px; border-radius: 8px; }
    .typing { display: inline-flex; align-items: center; gap: 10px; padding: 10px 16px 10px 12px; }
    .dots { display: inline-flex; gap: 4px; align-items: center; height: 14px; }
    .dots i { width: 7px; height: 7px; border-radius: 50%; background: var(--lm-accent); opacity: .35; animation: dot 1.3s ease-in-out infinite; }
    .dots i:nth-child(2) { animation-delay: .16s; } .dots i:nth-child(3) { animation-delay: .32s; }
    .tstat { font-size: 14px; }
    .slowsys { justify-self: start; max-width: min(84%, 560px); font-size: 13px; color: var(--lm-muted); padding: 0 6px; line-height: 1.45; animation: fadeIn .3s; }
    @keyframes dot { 0%, 60%, 100% { transform: translateY(0); opacity: .35; } 30% { transform: translateY(-5px); opacity: 1; } }
    @keyframes bin { from { opacity: 0; transform: translateY(6px) scale(.98); } }
    @media (prefers-reduced-motion: reduce) { .dots i, .bubble { animation: none; } .dots i { opacity: .7; } }
    /* Teilaufgaben: Leiste oben mit dem Weg zurück, Rückmeldungen als kleine Karte im Hauptchat */
    .subbar { display: grid; gap: 4px; padding: 0 16px 6px; max-width: 812px; margin: 0 auto; width: 100%; box-sizing: border-box; }
    .subbar > .btn { justify-self: start; font-size: 13px; padding: 4px 10px; min-height: 30px; max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .auftrag { font-size: 13px; color: var(--lm-muted); background: var(--lm-side); border-radius: 10px; padding: 6px 10px; }
    .auftrag summary { cursor: pointer; display: flex; gap: 6px; align-items: center; list-style: none; }
    .auftrag summary::-webkit-details-marker { display: none; }
    .auftrag .md { max-height: 260px; overflow-y: auto; margin-top: 6px; color: var(--lm-text); }
    .subres { border: 1px solid var(--lm-line); border-left: 3px solid var(--lm-ok); border-radius: 12px; background: var(--lm-panel);
      padding: 8px 12px; display: grid; gap: 6px; font-size: 13.5px; }
    .subres.limit { border-left-color: var(--lm-warn); } .subres.bad { border-left-color: var(--lm-err); }
    /* Zwischenprompt: wie das Modell ihn eingeordnet hat (graue Zeile, Icon in der Farbe der Art) */
    .zw { display: flex; align-items: center; gap: 6px; justify-self: end; max-width: 85%; font-size: 12.5px; color: var(--lm-muted);
      margin-top: -16px; }
    .zw b { font-weight: 600; white-space: nowrap; } .zw span { min-width: 0; }
    .zw.eingebaut svg { color: var(--lm-accent); } .zw.geaendert svg { color: var(--lm-warn); } .zw.danach svg { color: var(--lm-faint); }
    .queued .zw { justify-self: end; margin: 0; }
    .subres details summary { cursor: pointer; color: var(--lm-muted); font-size: 13px; }
    .subres .md { margin-top: 6px; max-height: 360px; overflow-y: auto; }
    .sumrow { border: 1px dashed var(--lm-line); border-radius: 12px; padding: 6px 12px; font-size: 13px; color: var(--lm-muted); }
    .sumrow summary { cursor: pointer; display: flex; gap: 6px; align-items: center; list-style: none; }
    .sumrow summary::-webkit-details-marker { display: none; }
    .sumrow .md { margin-top: 6px; max-height: 360px; overflow-y: auto; color: var(--lm-text); }
    .sumrow .hint { margin-top: 6px; }
    .att.left { justify-content: flex-start; margin: 0; }
    .subctl { display: flex; align-items: center; flex-wrap: wrap; gap: 4px 12px; font-size: 12.5px; color: var(--lm-muted); padding: 0 4px; }
    .pfrom { font-size: 12.5px; color: var(--lm-muted); display: flex; align-items: center; flex-wrap: wrap; gap: 5px; }
    .sublink { color: var(--lm-accent); text-decoration: none; font-weight: inherit; }
    .sublink:hover, .sublink:focus-visible { text-decoration: underline; }
    .subcard { display: grid; gap: 6px; padding: 10px 12px; font-size: 13.5px; border-left: 3px solid var(--lm-accent); }
    .subcard + .step, .step + .subcard, .subcard + .subcard, .detail + .subcard { border-top: 1px solid var(--lm-line); }
    .subcard.fertig { border-left-color: var(--lm-ok); } .subcard.grenze, .subcard.platz, .subcard.dich { border-left-color: var(--lm-warn); }
    .subcard.fehler, .subcard.abgebrochen { border-left-color: var(--lm-err); }
    .subcard .srow { display: flex; align-items: center; gap: 10px; min-width: 0; }
    .subcard .lbl { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-weight: 560; }
    .subcard .st { margin-left: auto; display: flex; align-items: center; gap: 6px; color: var(--lm-muted); font-size: 12px; flex: none; }
    .subinfo { display: flex; align-items: center; flex-wrap: wrap; gap: 4px 12px; color: var(--lm-faint); font-size: 12px; padding-left: 28px; }
    .subsum { padding-left: 28px; max-height: 420px; overflow-y: auto; }
    .btn.tiny { padding: 2px 9px; font-size: 12px; border-radius: 8px; min-height: 26px; }
    .taskinfo { font-size: 13px; color: var(--lm-muted); background: var(--lm-side); border-radius: 12px; padding: 10px 12px; display: flex; gap: 8px; }
    @media (max-width: 640px) { .thread { padding: 8px 14px 24px; gap: 18px; } .foot { padding: 0 10px 10px; } header { padding: 6px 6px; } }
  `];

  connectedCallback() {
    super.connectedCallback();
    store.addEventListener("change", this._onChange);
    store.addEventListener(DELTA, this._onChange);   // laufender Text
    this.addEventListener("click", this._onLink);
    document.addEventListener("visibilitychange", this._onVisible);
    // Home Assistant hängt das Panel aus einem länger verborgenen Tab aus und erst beim Zurückkommen wieder ein: Das
    // Ereignis dazu ist dann schon vorbei
    if (this._hidden && !document.hidden) void this._onVisible();
    this._tick = setInterval(() => { if (store.runs[this.chatId]) this.now = Date.now(); }, 1000);
  }
  disconnectedCallback() { super.disconnectedCallback(); this.leaveChat(this.chatId); document.removeEventListener("visibilitychange", this._onVisible); this.removeEventListener("click", this._onLink); store.removeEventListener("change", this._onChange); store.removeEventListener(DELTA, this._onChange); clearInterval(this._tick); }

  updated(ch: Map<string, any>) {
    // Das Modell will senden (ADR 0020): Popup „Nachricht schreiben“ öffnet sich von selbst – nur dort wird gesendet
    for (const p of this.myPerms()) {
      if (!autoOpen(p, POPUP_SEEN)) continue;
      POPUP_SEEN.add(String(p.id));
      const ctx = permissionContext(p, this.chat?.title || "");
      if (ctx) openMessage(ctx);
    }
    if (ch.has("chatId") && this.chatId) {
      this.leaveChat(ch.get("chatId"));
      this.stick = true;
      this.newFrom = ""; this._hidden = null;
      const id = this.chatId;
      // bis wohin gelesen war: jetzt merken, markSeen überschreibt es gleich
      const seen = (store.data?.chats || []).find((c: any) => c.id === id)?.last_seen;
      store.loadChat(id, true).then(() => { this.markNew(id, seen); return this.updateComplete.then(() => this.showNew()); }).catch(e => store.notify(String(e.message || e)));
      // geöffnet heißt gelesen: der Punkt in der Seitenleiste verschwindet
      store.markSeen(this.chatId).catch(() => undefined);
    }
  }

  /** Chat verlassen: Was bis hierher zu sehen war, ist gelesen – auch was kam, während er offen war. */
  private leaveChat(id: string | undefined) {
    if (id && !document.hidden) store.markSeen(id).catch(() => undefined);
  }

  /** „Neu“-Linie setzen: nur nach dem, was beim Öffnen schon da ist; was danach live kommt, sieht man ja. */
  private markNew(id: string, seen: number | undefined) {
    if (id !== this.chatId || isSimple()) return;
    const from = firstNew(this.chat?.messages || [], seen);
    if (from) this.newFrom = from;
  }

  /** Fenster verdeckt (anderer Tab, Handy gesperrt): Der Chat bleibt offen, aber niemand liest mit. */
  private _onVisible = async () => {
    const id = this.chatId; if (!id) return;
    if (document.hidden) {
      const h = this._hidden = { at: Date.now(), seen: 0 };
      h.seen = await store.markSeen(id).catch(() => 0) || 0;
      return;
    }
    const h = this._hidden; this._hidden = null;
    if (!h?.seen || Date.now() - h.at < 10_000) return;   // kurz weg: keine Linie
    // nach langer Pause baut Home Assistant die Verbindung gerade erst wieder auf: ein paar Mal versuchen
    for (let i = 0; i < 6; i++) {
      if (await store.loadChat(id, true).then(() => true, () => false)) break;
      await new Promise(r => setTimeout(r, 1000));
      if (id !== this.chatId || document.hidden || !this.isConnected) return;
    }
    this.markNew(id, h.seen);
    if (id === this.chatId && this.stick) this.updateComplete.then(() => this.showNew());   // wer hochgescrollt las, bleibt an seiner Stelle
  };

  /** Beim Öffnen: passt alles Neue auf den Bildschirm, ganz nach unten – sonst an die „Neu“-Linie, um dort weiterzulesen. */
  private showNew() {
    const s = this.scroller, line = this.newFrom ? this.renderRoot.querySelector<HTMLElement>(".neu") : null;
    if (!s || !line) { this.autoscroll(true); return; }
    const top = line.getBoundingClientRect().top - s.getBoundingClientRect().top + s.scrollTop;
    if (s.scrollHeight - top <= s.clientHeight) { this.autoscroll(true); return; }
    this.stick = false;
    s.scrollTop = Math.max(0, top - 16);
  }

  /** Nachziehen nur, wenn die Person unten ist – und ohne Animation: bei schnell aufeinander
   *  folgenden Nachrichten bleibt eine weiche Animation hinterher und ruckelt. */
  private autoscroll(force = false) {
    const s = this.scroller; if (!s) return;
    if (!force && !this.stick) return;
    const top = s.scrollHeight - s.clientHeight;
    if (top - s.scrollTop < 2) return;
    this._selfScroll = true;
    s.scrollTop = top;
    setTimeout(() => { this._selfScroll = false; }, 150);
  }

  /** Eigenes Nachziehen zählt nicht als „hochgescrollt“; wer selbst nach oben scrollt, löst den Chat sofort. */
  private onScroll() {
    const s = this.scroller; if (!s || this._jumping) return;
    const near = s.scrollHeight - s.scrollTop - s.clientHeight < 24;
    if (this._selfScroll && near) return;
    this.stick = near;
  }

  private jumpDown() {
    const s = this.scroller; if (!s) return;
    this.stick = true;
    this._jumping = true;
    s.scrollTo({ top: s.scrollHeight, behavior: "smooth" });
    setTimeout(() => { this._jumping = false; }, 700);
  }

  private get chat() { return store.chats.get(this.chatId); }

  private async send(e: CustomEvent<SendDetail>) {
    const d = e.detail; const chat = this.chat;
    if (!chat) { d.upload?.finish(new Error(t("Chat nicht gefunden"))); return; }
    try {
      let names: string[] = [];
      if (d.files.length) names = (await store.api.upload("chat", this.fileOwner, d.files, d.upload)).files.map((f: any) => f.name);
      d.upload?.finish();
      this.stick = true;
      this.newFrom = "";   // wer antwortet, hat gelesen
      await store.api.ws("chat/send", { chat_id: chat.id, text: d.text || "(siehe Anhang)", attachments: names, model: d.model,
        ...(chat.kind === "chat" ? { tools: d.tools } : {}) });
    } catch (err: any) {
      d.upload?.finish(err);   // Fehler beim Hochladen stehen am Eingabefeld, der Rest als kurzer Hinweis
      if (!d.upload?.shown) store.notify(String(err.message || err));
    }
  }

  private stop() { store.api.ws("chat/stop", { chat_id: this.chatId }); }

  /** „Schnell antworten“ gilt ab der nächsten Nachricht und bleibt für diesen Chat gespeichert. */
  private async setNoThinking(e: CustomEvent<boolean>) {
    const chat = this.chat; if (!chat) return;
    const on = !!e.detail;
    chat.no_thinking = on;
    this.requestUpdate();
    try { await store.api.ws("chat/update", { chat_id: chat.id, no_thinking: on }); }
    catch (err: any) { store.notify(String(err.message || err)); }
  }
  /** Effort gilt ab der nächsten Nachricht und bleibt für diesen Chat gespeichert ("" = Standard des Modells). */
  private async setEffort(e: CustomEvent<string>) {
    const chat = this.chat; if (!chat) return;
    chat.effort = e.detail || "";
    this.requestUpdate();
    try { await store.api.ws("chat/update", { chat_id: chat.id, effort: chat.effort }); }
    catch (err: any) { store.notify(String(err.message || err)); }
  }
  private retry() { store.api.ws("chat/retry", { chat_id: this.chatId }).then(r => { store.chats.set(this.chatId, r.chat); store.changed(); }).catch(e => store.notify(e.message)); }

  /** Teilaufgaben teilen Dateien und Sandbox mit ihrem Hauptchat. */
  private get fileOwner(): string { return this.chat?.root_id || this.chat?.parent_id || this.chatId; }
  private openFile(name: string) { openFileViewer("chat", this.fileOwner, name); }
  /** Namen der Dateien dieses Chats: Nennt eine Antwort eine davon, wird sie zum Link (chatfiles.ts). */
  private get fileNames(): string[] { return (store.chatFiles.get(this.fileOwner) || []).map((f: any) => f.name); }
  /** Antworttext für `<div class="md" ${…}>`: gleicht den DOM ab, statt ihn bei jedem Textstück zu ersetzen (Kopierknopf bleibt klickbar). */
  private mdLiveText(m: any, caret: boolean) { return mdLive(linkFileNames(m.content, this.fileNames), caret, `${this.chatId}:${m.id ?? ""}`); }
  /** Klick auf einen Dateilink im Antworttext: im Betrachter öffnen statt in einem neuen Tab. */
  private _onLink = (e: Event) => {
    const a = e.composedPath().find((n: any) => n instanceof HTMLAnchorElement) as HTMLAnchorElement | undefined;
    const name = fileFromHref(a?.getAttribute("href"));
    if (name) { e.preventDefault(); this.openFile(name); }
  };
  /** Dateikarten unter einem Werkzeugschritt: was der Schritt angelegt oder geändert hat. */
  private stepFileCards(m: any) {
    const fs = stepFiles(m);
    return fs.length ? html`<div class="fcards">${fs.map(f => html`<button @click=${(e: Event) => { e.stopPropagation(); this.openFile(f.name); }}
      title=${t("Datei öffnen")}>${icon("file", 16)}<span class="ellipsis">${f.name}</span><span class="fk">${kindLabel(f.aktion)}</span>${icon("download", 15)}</button>`)}</div>` : nothing;
  }
  /** Laienansicht: die Dateien, die in dieser Runde (Schritte nach der Anfrage) entstanden sind. */
  private turnFileCards(steps: any[]) {
    const seen = new Set<string>(), list: any[] = [];
    for (const m of steps) for (const f of stepFiles(m)) if (!seen.has(f.name)) { seen.add(f.name); list.push(f); }
    return list.length ? html`<div class="batt fcards-simple">${list.map(f => html`<button @click=${() => this.openFile(f.name)} title=${t("Datei öffnen")}>
      ${icon("file", 15)}<span class="ellipsis">${f.name}</span><span class="fk">${kindLabel(f.aktion)}</span></button>`)}</div>` : nothing;
  }

  /** „Als Teilaufgabe weiterarbeiten“: aus dieser Nachricht eine eigene Teilaufgabe machen und sie öffnen. */
  private async branch(m: any) {
    try {
      const sub = await store.api.ws("chat/branch", { chat_id: this.chatId, message_id: m.id });
      navigate(`/chat/${sub.id}`);
    } catch (e: any) { store.notify(String(e?.message || e)); }
  }

  /** Kopfleiste einer Teilaufgabe: zurück zum Hauptchat, darunter (eingeklappt) der Auftrag. */
  private subBar(chat: any) {
    if (!chat.parent_id) return nothing;
    const parent = (store.data?.chats || []).find((c: any) => c.id === chat.parent_id);
    const sub = chat.sub || {};
    return html`<div class="subbar">
      <button class="btn ghost" @click=${() => navigate(`/chat/${chat.parent_id}`)}>${icon("back", 16)} ${t("Hauptchat")}: ›${parent?.title || t("Neuer Chat")}‹</button>
      <div class="subctl">
        <label class="row" style="gap:6px"><input type="checkbox" style="width:auto" .checked=${sub.melden !== false}
          @change=${(e: any) => this.setMelden(e.target.checked)}> ${t("Ergebnisse an den Hauptchat melden")}</label>
        <button class="btn ghost tiny" ?disabled=${!!store.runs[chat.id]} @click=${() => this.reportNow()}>${icon("send", 14)} ${t("Jetzt melden")}</button>
      </div>
      ${sub.auftrag ? html`<details class="auftrag"><summary>${icon("subtask", 15)} ${sub.von === "person" ? t("Ausgangspunkt") : t("Auftrag")}</summary>
        <div class="md">${md(sub.auftrag)}</div></details>` : nothing}
    </div>`;
  }

  private async setMelden(on: boolean) {
    const c = this.chat; if (!c?.sub) return;
    c.sub.melden = on; this.requestUpdate();
    try { await store.api.ws("chat/update", { chat_id: c.id, sub_melden: on }); } catch (e: any) { store.notify(String(e?.message || e)); }
  }

  private async reportNow() {
    try { await store.api.ws("chat/sub_report", { chat_id: this.chatId }); store.notify(t("An den Hauptchat gemeldet")); }
    catch (e: any) { store.notify(String(e?.message || e)); }
  }

  /** Teilaufgaben dieses Chats (für Summe und den Hinweis in der einfachen Ansicht). */
  private subsOf(chat: any): any[] { return (store.data?.chats || []).filter((c: any) => c.parent_id === chat.id); }

  /** Kopfzeile des Hauptchats: wie viele Teilaufgaben, und was sie zusammen mit ihm verbraucht haben. */
  /** Kopfzeile einer Code-Session: „Code“ und der Ort (Repo bzw. Zugang, Ordner, Branch); im Arbeitsbereich nur „Code“. */
  private codeChip(chat: any) {
    const cred = (store.data?.credentials || []).find((c: any) => c.id === chat.env?.zugang);
    const p = placeOf(chat.env, cred?.name || "");
    const loc = p.art === "arbeitsbereich" ? "" : `${p.name.split("/").pop()}${p.path === "/" ? "" : p.path}`;
    return html`<span class="chip code" title=${loc ? folderDetails(chat.env, cred?.name || "", t) : t("Code-Session im Arbeitsbereich")}>
      ${icon("code", 14)} ${t("Code")}${loc && !this.narrow ? html`<span class="sep">·</span><span class="loc">${loc}</span>
        ${p.branch ? html`${icon(branchGone(chat.env) ? "alert" : "branch", 12)}<span class="loc" title=${branchGone(chat.env) ? t("Branch gelöscht") : ""}>${p.branch}</span>` : nothing}` : nothing}</span>`;
  }

  private treeChip(chat: any) {
    const direct = this.subsOf(chat);
    if (!direct.length || chat.parent_id) return nothing;
    // beide Ebenen: Teilaufgaben und deren Teilaufgaben
    const subs = [...direct, ...direct.flatMap((c: any) => this.subsOf(c))];
    const tok = (u: any) => (u?.prompt || 0) + (u?.completion || 0);
    const total = tok(chat.usage) + subs.reduce((n: number, c: any) => n + tok(c.usage), 0);
    const active = subs.filter((c: any) => store.runs[c.id] || c.sub_status === "wartet" || c.sub_status === "laeuft").length;
    return html`<span class="chip" title=${t("Verbrauch mit Teilaufgaben: {n} Tokens", { n: fmtNum(total) })}>${icon("subtask", 14)}
      ${active ? t("{a} von {n} aktiv", { a: active, n: subs.length }) : subs.length}${this.narrow ? "" : ` · ${fmtNum(total)} ${t("Tokens")}`}</span>
      ${active && !isSimple() ? html`<button class="btn ghost tiny" title=${t("Hält diesen Chat und alle seine Teilaufgaben an")}
        @click=${() => this.stopTree()}>${icon("stopAll", 15)} ${this.narrow ? "" : t("Alle anhalten")}</button>` : nothing}`;
  }

  private stopTree() {
    store.api.ws("chat/stop_tree", { chat_id: this.chatId }).catch(e => store.notify(String(e.message || e)));
  }

  /** Zwischenprompt (oder Meldung einer Teilaufgabe) mitten im Lauf: wie das Modell ihn eingeordnet hat. */
  private zwischenLine(m: any) {
    const z = m.zwischen;
    if (!z?.art) return nothing;
    const kind: Record<string, [string, string]> = { eingebaut: ["merge", t("Eingebaut")], danach: ["later", t("Kommt danach dran")],
      geaendert: ["swap", t("Aufgabe geändert")] };
    const [ic, label] = kind[z.art] || kind.danach;
    return html`<div class="zw ${z.art}" title=${z.auto ? t("Nicht eingeordnet – zurückgestellt") : ""}>${icon(ic, 15)}
      <b>${label}</b>${z.satz ? html`<span>${tb(z.satz)}</span>` : nothing}</div>`;
  }

  /** Rücklink auf eine Teilaufgabe: ihr Name (aktueller Titel, sonst der gemeldete), ein Klick öffnet sie. */
  private subLink(id: string | undefined, title: string | undefined) {
    const name = (id && (store.data?.chats || []).find((c: any) => c.id === id)?.title) || title || t("Teilaufgabe");
    if (!id) return html`›${name}‹`;
    return html`<a class="sublink" href="#" title=${t("Teilaufgabe öffnen")}
      @click=${(e: Event) => { e.preventDefault(); e.stopPropagation(); navigate(`/chat/${id}`); }}>›${name}‹</a>`;
  }

  /** Rückmeldung einer Teilaufgabe im Hauptchat (Ergebnis, Rückfrage oder Nachtrag nach eigener Arbeit darin). */
  private subResult(m: any) {
    const bad = m.status === "fehler" || m.status === "abgebrochen", limit = m.status === "grenze";
    const head = m.rueckfrage ? t("Rückfrage aus Teilaufgabe") : m.nachtrag ? t("Nachtrag aus Teilaufgabe") : t("Ergebnis aus Teilaufgabe");
    return html`<div class="subres ${bad ? "bad" : limit ? "limit" : ""}">
      <div class="row">${icon("subtask", 16)}<b class="grow ellipsis">${head} ${this.subLink(m.sub_id, m.title)}</b>
        <button class="btn ghost tiny" @click=${() => navigate(`/chat/${m.sub_id}`)}>${t("Öffnen")}</button></div>
      <details><summary>${t("Zusammenfassung")}</summary><div class="md">${md(m.summary || "")}</div>
        ${m.reason ? html`<div class="hint">${t("Grund")}: ${tb(m.reason)}</div>` : nothing}</details>
      ${m.files?.length ? html`<div class="att left">${m.files.map((f: string) => html`<button @click=${() => this.openFile(f)}>${icon("file", 15)}${f}</button>`)}</div>` : nothing}
    </div>`;
  }

  /** Modellwechsel (ADR 0010) oder langer Chat (ADR 0017): Der ältere Verlauf wurde zusammengefasst (modelswitch.py).
   *  Die Originalnachrichten stehen weiter darüber; die Zusammenfassung lässt sich aufklappen. */
  private summaryRow(m: any) {
    if (m.why === "auto" || m.why === "manual") return html`<details class="sumrow"><summary>${icon("sparkle", 15)}
      <span class="grow">${m.why === "manual" ? t("Verlauf auf Wunsch verdichtet") : t("Älterer Verlauf verdichtet")}${m.covered ? ` · ${t("{n} Nachrichten", { n: m.covered })}` : ""} · ${t("von {a}", { a: modelName(m.by) })}</span></summary>
      <div class="md">${md(m.content || "")}</div>
      <div class="hint">${m.why === "manual" ? t("Statt der älteren Nachrichten bekommt das Modell diese Zusammenfassung; die Nachrichten oben bleiben sichtbar.")
        : t("Der Chat wurde zu lang für den Kontext des Modells. Statt der älteren Nachrichten bekommt es diese Zusammenfassung; die Nachrichten oben bleiben sichtbar.")}</div></details>`;
    return html`<details class="sumrow"><summary>${icon("sparkle", 15)}
      <span class="grow">${t("Verlauf für {b} zusammengefasst", { b: modelName(m.for) })}${m.covered ? ` · ${t("{n} Nachrichten", { n: m.covered })}` : ""} · ${t("von {a}", { a: modelName(m.by) })}</span></summary>
      <div class="md">${md(m.content || "")}</div>
      <div class="hint">${t("Diese Zusammenfassung bekommt {b} statt der älteren Nachrichten, solange der ganze Verlauf nicht passt.", { b: modelName(m.for) })}</div></details>`;
  }

  /** Karte für eine Teilaufgabe, die der Hauptchat gestartet hat (statt einer Werkzeugzeile). */
  private subCard(m: any) {
    const chat = this.chat;
    const chats = store.data?.chats || [];
    const sub = m.name === "unterchat_nachricht" ? chats.find((c: any) => c.id === m.args?.id)
      : chats.find((c: any) => c.parent_id === chat?.id && c.sub_call === m.tool_call_id);
    let res: any = null;
    if (m.status !== "running" && m.content) { try { res = JSON.parse(m.content); } catch { res = null; } }
    const live = sub ? store.runs[sub.id] : null;
    const asks = sub && store.permissions.some((p: any) => p.chat_id === sub.id || (p.chain || []).includes(sub.id));
    // im Hintergrund gestartet (Expertenansicht): das Werkzeug ist sofort fertig, der Stand kommt von der Teilaufgabe
    const bg = res && (res.stand === "laeuft" || res.stand === "wartet_platz");
    const subNow = () => asks ? "dich" : sub?.sub_wait === "platz" ? "platz" : sub?.sub_wait === "rueckfrage" ? "rueckfrage"
      : sub?.sub_wait === "unterchats" && !live ? "unterchats" : live || sub?.sub_status === "laeuft" ? "laeuft"
      : sub?.sub_status === "wartet" ? "platz" : sub?.sub_status || "laeuft";
    const st = m.status === "running" ? (asks ? "dich" : sub?.sub_wait === "platz" ? "platz" : live ? "laeuft" : sub?.sub_status === "wartet" ? "platz" : "laeuft")
      : bg ? subNow()
      : m.status === "error" && !res ? "fehler" : res?.stand || sub?.sub_status || "fertig";
    const label: Record<string, string> = { laeuft: t("Läuft"), platz: t("Wartet auf einen freien Platz"), dich: t("Wartet auf deine Freigabe"),
      fertig: t("Fertig"), grenze: t("Grenze erreicht"), fehler: t("Fehler"), abgebrochen: t("Abgebrochen"),
      rueckfrage: t("Hat eine Rückfrage"), unterchats: t("Wartet auf eigene Teilaufgaben"), neu: t("Neu") };
    const secs = live ? this.now / 1000 - (live.started || this.now / 1000) : (m.ms || 0) / 1000;
    // Verbrauch der Teilaufgabe samt ihrer eigenen Teilaufgaben (zweite Ebene)
    const kids = sub ? chats.filter((c: any) => c.parent_id === sub.id) : [];
    const tok = (x: any) => (x?.usage?.prompt || 0) + (x?.usage?.completion || 0);
    const tokens = tok(sub) + kids.reduce((n: number, c: any) => n + tok(c), 0);
    const calls = (sub?.usage?.requests || 0) + kids.reduce((n: number, c: any) => n + (c.usage?.requests || 0), 0);
    const open = this.openSteps.has(m.id);
    const toggle = () => { const s = new Set(this.openSteps); open ? s.delete(m.id) : s.add(m.id); this.openSteps = s; };
    return html`<div class="subcard ${st}">
      <div class="srow">${icon("subtask", 18)}<b class="lbl">${sub?.title || m.args?.titel || t("Teilaufgabe")}</b>
        ${m.name === "unterchat_nachricht" ? html`<span class="muted" style="font-size:12px">· ${t("Folgeauftrag")}</span>` : nothing}
        <span class="st">${st === "laeuft" ? html`<span class="spin"></span>` : st === "fertig" ? html`<span class="ok">${icon("check", 16)}</span>`
          : st === "fehler" || st === "abgebrochen" ? html`<span class="err">${icon("alert", 16)}</span>` : html`<span class="den">${icon("clock", 16)}</span>`}
          ${label[st] || st}</span></div>
      <div class="subinfo">
        ${sub ? html`<span>${modelName(sub.model)}</span>` : nothing}
        ${secs >= 1 && !bg ? html`<span>${fmtDuration(secs)}</span>` : nothing}
        ${calls && bg ? html`<span>${t("{n} Modellaufrufe", { n: calls })}</span>` : nothing}
        ${tokens ? html`<span>${fmtNum(tokens)} ${t("Tokens")}</span>` : nothing}
        ${kids.length ? html`<span>${kids.length === 1 ? t("hat 1 Teilaufgabe") : t("hat {n} Teilaufgaben", { n: kids.length })}</span>` : nothing}
        <span class="grow"></span>
        ${res?.zusammenfassung || (m.content && !res && m.status !== "running") ? html`<button class="btn ghost tiny" @click=${toggle}>${open ? t("Zusammenfassung ausblenden") : t("Zusammenfassung")}</button>` : nothing}
        ${sub ? html`<button class="btn tiny" @click=${() => navigate(`/chat/${sub.id}`)}>${t("Öffnen")}</button>` : nothing}
      </div>
      ${res?.grund && st !== "fertig" ? html`<div class="hint">${t("Grund")}: ${tb(res.grund)}</div>` : nothing}
      ${open ? html`<div class="md subsum">${res ? md(res.zusammenfassung || "") : m.content}</div>
        ${res?.dateien?.length ? html`<div class="att left">${res.dateien.map((f: string) => html`<button @click=${() => this.openFile(f)}>${icon("file", 15)}${f}</button>`)}</div>` : nothing}` : nothing}
    </div>`;
  }

  private stepRow(m: any) {
    if (m.name === "unterchat_starten" || m.name === "unterchat_nachricht") return this.subCard(m);
    const open = this.openSteps.has(m.id);
    const a = m.args || {};
    const argText = stepArg(m);
    // „Befehl ausführen“ allein sagt nichts: darunter die ersten Zeilen des Befehls (wie Claude Code es zeigt).
    const prev = !open && m.name === "shell" ? cmdPreview(a) : [];
    const st = m.status;
    const reply = store.data?.messages?.enabled === false ? null : mailContext(m, this.chatId);   // gelesene Mail: direkt antworten (Popup „Nachricht schreiben“)
    const bef = isSimple() ? null : befund(m);   // Befundzeile: was herauskam, schon zugeklappt (toolview.ts)
    return html`<div class="step" data-step=${m.id} @click=${() => { const s = new Set(this.openSteps); open ? s.delete(m.id) : s.add(m.id); this.openSteps = s; }}>
        <div class="srow">${icon(m.icon || "tools", 18)}<span class="lbl">${tb(m.label) || m.name}</span>
        ${m.connector ? html`<span class="via" title=${t("Läuft über den Konnektor {name}", { name: m.connector })}>${icon("share", 12)} ${m.connector}</span>` : nothing}
        ${m.automode ? html`<span class="via" title=${t("Automatisch erlaubt")}${m.automode.grund ? `: ${m.automode.grund}` : ""}>${icon("mdi:lightning-bolt-outline", 12)} ${t("Auto")}</span>` : nothing}
        ${st === "running" && m.note ? html`<span class="via">${icon("clock", 12)} ${tb(m.note)}</span>` : nothing}
        ${!isSimple() && m.ews ? html`<span class="via" title=${t("Exchange: {n} Anfragen, {s} s gewartet", { n: m.ews.aufrufe, s: m.ews.wartezeit || 0 })}>${icon("mdi:email-outline", 12)} ${m.ews.aufrufe}${m.ews.wartezeit ? html` · ${icon("clock", 12)} ${m.ews.wartezeit} s` : nothing}</span>` : nothing}
        <span class="arg ellipsis">${argText ? `· ${String(argText).slice(0, 80)}` : ""}</span>
        ${st === "error" && m.problem && reasonLabel(m.problem.kind) ? html`<span class="reason" title=${m.problem.cred || ""}>${reasonLabel(m.problem.kind)}</span>` : nothing}
        <span class="st">${st === "running" ? html`<span class="spin"></span>` : st === "ok" ? okIcon(m, 16)
          : st === "denied" ? html`<span class="den">${icon("lock", 16)}</span>` : html`<span class="err">${icon("alert", 16)}</span>`}
          ${m.ms ? (m.ms > 1000 ? fmtSec(m.ms / 1000) : m.ms + " ms") : ""}${icon(open ? "down" : "right", 16)}</span>
        ${codeFile(m, this.chat) ? html`<button class="iconbtn reply" title=${t("Im Editor öffnen")} aria-label=${t("Im Editor öffnen")}
          @click=${(e: Event) => { e.stopPropagation(); openSide("editor", { pfad: codeFile(m, this.chat) }, this); }}>${icon("edit", 16)}</button>` : nothing}
        ${reply ? html`<button class="iconbtn reply" title=${t("Antworten")} aria-label=${t("Antworten")}
          @click=${(e: Event) => { e.stopPropagation(); openMessage(reply); }}>${icon("compose", 16)}</button>` : nothing}</div>
        ${prev.length ? html`<div class="prev">${prev.map(l => html`<div>${l}</div>`)}</div>` : nothing}
        ${bef ? befLine(bef, m.name === "web_search" ? stepTitle(m.content) : "") : nothing}</div>
      ${this.stepFileCards(m)}
      ${diffSet(m.diff) && !isSimple() ? html`<div class="chgd"><lm-diff mode="step" .set=${diffSet(m.diff)}></lm-diff></div>` : nothing}
      ${m.change ? html`<div class="chgd">${changeView(m.change, st)}</div>` : nothing}
      ${vorlageContext(m, this.chat) ? html`<div class="chgd"><button class="btn" @click=${() => openMessage(vorlageContext(m, this.chat))}>
        ${icon("compose", 16)} ${t("Entwurf öffnen und selbst senden")}</button></div>` : nothing}
      ${open ? html`<div class="detail">${m.automode ? html`<div class="hint">${icon("mdi:lightning-bolt-outline", 14)} ${t("Automatisch erlaubt")}${m.automode.grund ? html`: ${m.automode.grund}` : nothing}</div>` : nothing}${!isSimple() ? html`<lm-toolcard .m=${m}></lm-toolcard>` : html`${m.change ? nothing : html`<b>${t("Eingabe")}</b><pre>${JSON.stringify(m.args || {}, null, 2)}</pre>`}
        ${m.content ? html`<b>${t("Ergebnis")}</b><pre>${m.content.slice(0, 6000)}${m.content.length > 6000 ? "\n…" : ""}</pre>` : nothing}`}</div>` : nothing}`;
  }

  /** Abschnitt: alle Werkzeugaufrufe zwischen zwei Texten als eine Zeile (toolgroups.ts). Zugeklappt steht da, was
   *  passiert ist, darunter live der laufende Aufruf; aufgeklappt die bekannten Schrittkarten samt Gedanken. */
  private sectionRow(r: ToolRow & { kind: "section" }, showThink: boolean) {
    const s = summarize(r.calls);
    const open = this.openSections.has(r.key);
    // Bei einem einzigen Aufruf gleich dessen Eingabe und Ergebnis zeigen: sonst wären es zwei Klicks bis zum Inhalt
    const toggle = () => {
      const x = new Set(this.openSections); open ? x.delete(r.key) : x.add(r.key); this.openSections = x;
      if (!open && r.calls.length === 1) this.openSteps = new Set([...this.openSteps, r.key]);
    };
    const run = s.running;
    return html`<div class="sect">
      <button class="sline" data-section=${r.key} aria-expanded=${open ? "true" : "false"} @click=${toggle}>
        ${s.text ? html`<span class="sl">${icon(s.icon, 16)}<span class="txt ellipsis">${s.text.replace(/(\d)-mal/g, "$1\u2011mal")}</span>
          ${s.target ? html`<span class="tgt ellipsis">${s.target}</span>` : nothing}
          ${s.ms > 1000 ? html`<span class="ms">${fmtSec(s.ms / 1000)}</span>` : nothing}${icon(open ? "down" : "right", 15)}</span>` : nothing}
        ${run ? html`<span class="sl"><span class="spin"></span><span class="txt shimmer">${tb(run.label) || run.name}</span>
          <span class="tgt ellipsis">${(stepArg(run) || stepTarget(run)).slice(0, 120)}</span>${s.text ? nothing : icon(open ? "down" : "right", 15)}</span>` : nothing}
      </button>
      ${open ? html`<div class="steps">${r.items.map(x => "call" in x ? this.stepRow(x.call) : showThink ? this.thoughtRow(x.thought) : nothing)}</div>` : nothing}
    </div>`;
  }

  private thoughtRow(text: string) {
    return html`<details class="think"><summary>${icon("brain", 16)} ${t("Gedanken")}</summary><div class="txt">${text}</div></details>`;
  }

  /** Alles zwischen zwei sichtbaren Nachrichten: Abschnitte, dazwischen einzeln, was man sehen soll, ohne aufzuklappen. */
  private toolBlock(b: ToolBlock, showThink: boolean) {
    const isNew = (r: ToolRow) => r.kind === "section" ? r.calls.some(c => c.id === this.newFrom) : r.kind === "single" && r.m.id === this.newFrom;
    const rows = b.rows.filter(r => r.kind !== "thought" || showThink);
    if (!rows.length) return nothing;
    return html`<div class="tools">${rows.map(r => html`${this.newFrom && isNew(r) ? this.newLine() : nothing}${
      r.kind === "section" ? this.sectionRow(r, showThink)
        : r.kind === "single" ? html`<div class="steps">${this.stepRow(r.m)}</div>` : this.thoughtRow(r.text)}`)}</div>`;
  }

  private newLine() {
    return html`<div class="neu" role="separator" title=${t("Neu seit deinem letzten Blick")}>${t("Neu")}</div>`;
  }

  /** Angehängte Bilder einer Nachricht der Person als Miniaturen (Arbeitsbereich des Chats). */
  private promptThumbs(m: any): Thumb[] {
    return attachmentThumbs(m, this.fileOwner, t("Mit deiner Nachricht geschickt · {z}", { z: hm(m.created) }));
  }

  /** Bilder, die Werkzeugschritte gelesen haben, mit Schritt und Uhrzeit. */
  private stepThumbs(steps: any[]): Thumb[] {
    return toolThumbs(steps, (st: any) => t("Gelesen bei „{s}“ · {z}", { s: tb(st.label) || st.name || "", z: hm(st.created) }));
  }

  /** Nicht-Bilder bleiben als Knöpfe; Bilder stehen als Miniatur neben dem Text. */
  private otherAttachments(m: any): string[] {
    return (m.attachments || []).filter((a: string) => !IMAGE_NAME.test(a));
  }

  private renderMessages(chat: any, run: any) {
    const out: any[] = [];
    const msgs = chat.messages || [];
    const showThink = store.data?.settings?.show_reasoning !== false;
    let i = 0;
    let imgs: Thumb[] = [];  // Bilder der Werkzeugschritte seit der letzten Antwort
    const blocks = findBlocks(msgs);  // Werkzeugaufrufe zwischen zwei Texten (toolgroups.ts)
    const lastAsst = [...msgs].reverse().find((m: any) => m.role === "assistant" && (m.content || m.error));
    while (i < msgs.length) {
      const m = msgs[i];
      const b = blocks.get(i);
      if (b) {
        out.push(this.toolBlock(b, showThink));
        imgs = [...imgs, ...this.stepThumbs(b.steps)];
        i = b.end; continue;
      }
      if (this.newFrom && m.id === this.newFrom) out.push(this.newLine());
      if (m.role === "user") {
        imgs = [];
        const other = this.otherAttachments(m), pics = this.promptThumbs(m);
        out.push(html`${other.length ? html`<div class="att">${other.map((a: string) => html`<button @click=${() => this.openFile(a)}>${icon("file", 15)}${a}</button>`)}</div>` : nothing}
          ${pics.length ? html`<div class="urow"><div class="user">${m.content}</div><lm-thumbs .items=${pics}></lm-thumbs></div>`
            : html`<div class="user">${m.content}</div>`}${this.zwischenLine(m)}`);
        i++; continue;
      }
      if (m.role === "sub_result") { out.push(html`${this.subResult(m)}${this.zwischenLine(m)}`); i++; continue; }
      if (m.role === "summary") { out.push(this.summaryRow(m)); i++; continue; }
      // assistant
      const streaming = m.streaming && run;
      const last = m === lastAsst;
      if (streaming && !m.content && !(m.reasoning && showThink)) { i++; continue; }   // noch nichts zu sehen: die Anzeige unten sagt, was läuft
      const mid = !!m.tool_calls?.length && !m.error;   // Zwischenansage: der Lauf geht mit Werkzeugen weiter
      // die Antwort des Schritts (kein weiterer Werkzeugaufruf) zeigt die Bilder, die bis hierher gelesen wurden
      const pics = !streaming && (m.content || m.error) && !m.tool_calls?.length ? imgs : [];
      if (pics.length) imgs = [];
      out.push(html`<div class="asst ${last ? "last" : ""} ${mid ? "mid" : ""} ${pics.length ? "img" : ""}">
        ${pics.length ? html`<lm-thumbs .items=${pics}></lm-thumbs>` : nothing}
        ${m.reasoning && showThink ? html`<details class="think"><summary>${icon("brain", 16)} ${streaming && !m.content ? html`<span class="shimmer">${t("Denkt nach …")}</span>` : t("Gedanken")}</summary>
          <div class="txt">${m.reasoning}</div></details>` : nothing}
        ${m.content ? html`<div class="md" ${this.mdLiveText(m, !!streaming)}></div>` : nothing}
        ${m.error ? html`<div class="error">${icon("alert")}<div class="grow"><b>${t("Das hat nicht geklappt.")}</b><div>${tb(m.error)}</div>
            ${m.offer?.lokal ? lokalCard(chat.id, m.offer, false, last && !run) : offerCard(chat.id, m.offer, false, last && !run)}</div>
          <button class="btn" @click=${() => this.retry()}>${icon("retry", 16)} ${t("Erneut versuchen")}</button></div>` : nothing}
        ${m.code_commit && !streaming ? this.commitLine(m.code_commit) : nothing}
        ${diffSet(m.changes) && !streaming && !isSimple() ? html`<lm-diff class="changes" mode="answer" .set=${diffSet(m.changes)}></lm-diff>` : nothing}
        ${(m.content || m.error) && !streaming && !(mid && (run || !last) && m.content.length < 400) ? html`<div class="meta">
          ${m.content ? html`<button class="iconbtn" title=${t("Kopieren")} @click=${() => copyText(m.content)}>${icon("copy", 16)}</button>` : nothing}
          ${m.content && chat.kind !== "task_run" && store.data?.messages?.enabled !== false ? html`<button class="iconbtn" title=${t("Nachricht schreiben")} @click=${() => openMessage(chatContext(chat, m.content))}>${icon("compose", 16)}</button>` : nothing}
          ${last && !run ? html`<button class="iconbtn" title=${t("Erneut versuchen")} @click=${() => this.retry()}>${icon("retry", 16)}</button>` : nothing}
          ${m.content && chat.kind !== "task_run" ? html`<button class="iconbtn" title=${t("Als Teilaufgabe weiterarbeiten")} @click=${() => this.branch(m)}>${icon("subtask", 16)}</button>` : nothing}
          <span>${(store.data?.models || []).find((x: any) => x.id === m.model)?.name || m.model || ""}${isExternal(m.model) ? ` · ${t("extern")}` : ""}${m.usage?.completion ? ` · ${fmtNum(m.usage.completion)} ${t("Tokens")}` : ""} · ${fmtTime(m.created)}</span></div>` : nothing}
      </div>`);
      i++;
    }
    // Bilder aus Schritten ohne Antwort danach (Lauf noch nicht fertig): unter den Schritten
    if (imgs.length) out.push(html`<lm-thumbs class="tailimgs" .items=${imgs}></lm-thumbs>`);
    return out;
  }

  /** Nachrichten, die während des Laufs geschrieben wurden: sichtbar, aber noch nicht dran. */
  private queuedBubbles(chat: any) {
    const items = chat.queued || [];
    if (!items.length) return nothing;
    const simple = isSimple();
    return html`<div class="queued">${items.map((q: any, i: number) => html`<div class="qrow">
      ${q.role === "sub_result" ? html`<div class="zw danach">${icon("subtask", 15)}<b>${q.rueckfrage ? t("Rückfrage aus Teilaufgabe") : t("Meldung aus Teilaufgabe")}</b><span>${this.subLink(q.sub_id, q.title)}</span></div>`
        : simple ? html`<div class="bubble me">${q.content && q.content !== "(siehe Anhang)" ? html`<div class="btxt">${q.content}</div>` : nothing}</div>`
        : html`<div class="user">${q.content}</div>`}
      <div class="qmeta">${icon("clock", 14)}<span>${i === 0 ? t("Kommt als Nächstes dran") : t("Wartet · {n}.", { n: i + 1 })}</span>
        ${i === 0 && !store.runs[chat.id] ? html`<button class="btn tiny" @click=${() => this.resume()}><span>${t("Jetzt senden")}</span></button>` : nothing}
        ${q.role === "sub_result" ? nothing : html`<button class="iconbtn" title=${t("Zurücknehmen")} @click=${() => this.unqueue(q.id)}>${icon("close", 15)}</button>`}</div>
    </div>`)}</div>`;
  }

  private resume() {
    store.api.ws("chat/resume", { chat_id: this.chatId }).catch(e => store.notify(String(e.message || e)));
  }

  private unqueue(messageId: string) {
    store.api.ws("chat/unqueue", { chat_id: this.chatId, message_id: messageId }).catch(e => store.notify(String(e.message || e)));
  }

  private runIndicator(run: any, chat: any) {
    if (!run) return nothing;
    const lastMsg = chat.messages[chat.messages.length - 1];
    if (run.status === "streaming" && lastMsg?.streaming && lastMsg?.content) return nothing;
    if (run.status === "waiting_permission") return nothing;
    if (run.status === "waiting_sub_permission") return html`<div class="running"><span class="den">${icon("clock", 18)}</span>
      <span>${t("Teilaufgabe")} ${this.subLink(run.detail?.sub_id, run.detail?.sub_title)} ${t("wartet auf dich")}</span></div>`;
    const d = run.detail || {};
    let text = t(STATUS_TEXT[run.status] || "Arbeitet …");
    // Der laufende Aufruf steht mit Ziel schon in seiner Zeile darüber – hier nur, dass (und wie lange) gearbeitet wird
    if (run.status === "tool" && lastMsg?.status !== "running") text = (tb(d.label) || t("Werkzeug")) + " …";
    if (run.status === "tool" && String(d.tool || "").startsWith("unterchat_")) text = t("Wartet auf Teilaufgaben …");
    if (run.status === "retry") text = t("Modell ausgelastet – neuer Versuch in {s} s (Versuch {n})", { s: d.seconds, n: d.attempt });
    if (run.status === "summarizing") text = d.why === "auto" || d.why === "manual" ? t("Verdichtet den älteren Verlauf …")
      : t("Fasst den bisherigen Verlauf für {b} zusammen …", { b: modelName(d.target) });
    if (run.status === "quota_wait") text =t("Limit des Schlüssels erreicht – geht in {d} weiter", { d: fmtDuration(d.seconds) });
    if (run.status === "thinking" && d.switched_from) text = isBilled(chat.model) && d.auto
      ? t("Hauptanbieter nicht nutzbar – weiter mit {m} (kostenpflichtig) – denkt nach …", { m: modelName(chat.model) })
      : t(d.auto ? "Automatisch gewechselt von {a} zu {b} – denkt nach …" : "Gewechselt von {a} zu {b} – denkt nach …",
        { a: modelName(d.switched_from), b: modelName(chat.model) });
    const el = (this.now / 1000) - (run.started || this.now / 1000);
    const cmd = run.status === "tool" && d.tool === "shell" ? cmdPreview(d.args)[0] || "" : "";
    return html`<div class="running"><lm-spark></lm-spark><span class="shimmer">${text}</span>
      ${el > 20 ? html`<span class="muted" style="font-size:12px">· ${fmtDuration(el)}</span>` : nothing}</div>
      ${cmd ? html`<div class="runcmd">${cmd}</div>` : nothing}
      ${this.slowCard(run, chat)}`;
  }

  /** The model gives no output: say why and offer a free model that does the job about as well. */
  private slowCard(run: any, chat: any) {
    const h = run.hint;
    if (!h || this.hideHint === run.run_id + h.model) return nothing;
    const waited = Math.max(h.waited || 0, Math.round(this.now / 1000 - (h.since || this.now / 1000)));
    const busy = (h.demand ?? 0) >= 4;
    const alt = h.alt && modelById(h.alt.id) ? { ...h.alt, name: modelName(h.alt.id) } : h.alt;
    return html`<div class="perm slow">
      <div class="row">${icon("hourglass")}<b class="grow">${t("{m} antwortet seit {d} nicht", { m: h.model_name, d: fmtDuration(waited) })}</b></div>
      <div class="hint">${busy ? t("Das Modell ist beim Anbieter gerade stark ausgelastet – so kann eine Antwort viele Minuten dauern.")
          : t("Das Modell kommt gerade nicht hinterher – so kann eine Antwort viele Minuten dauern.")}
        ${alt ? html`<b>${alt.name}</b> ${alt.demand >= 2
            ? (alt.better ? t("ist weniger ausgelastet und mindestens genauso stark.") : alt.similar ? t("ist weniger ausgelastet und löst die Aufgabe ähnlich gut.") : t("ist weniger ausgelastet und etwas schwächer, aber deutlich schneller."))
            : (alt.better ? t("ist frei und mindestens genauso stark.") : alt.similar ? t("ist frei und löst die Aufgabe ähnlich gut.") : t("ist frei und etwas schwächer, aber deutlich schneller."))}`
          : t("Gerade ist kein ähnlich gutes Modell frei – LLMitMir wartet weiter.")}
        ${chat.kind !== "chat" ? t("Bisherige Schritte bleiben erhalten, es geht beim aktuellen Schritt weiter.") : ""}</div>
      <div class="row">
        ${alt ? html`<button class="btn primary" @click=${() => this.switchModel(alt.id)}>${icon("retry", 16)} ${t("Mit {m} weitermachen", { m: alt.name })}</button>` : nothing}
        <button class="btn ghost" @click=${() => (this.hideHint = run.run_id + h.model)}>${t("Weiter warten")}</button>
      </div></div>`;
  }

  private switchModel(model: string) {
    store.api.ws("chat/switch_model", { chat_id: this.chatId, model }).catch(e => store.notify(String(e.message || e)));
  }

  /** Freigaben dieses Chats – im Hauptchat auch die seiner Teilaufgaben (zentral beantworten). */
  private myPerms(): any[] {
    return store.permissions.filter(p => permHere(p, this.chatId) && !isStepAsk(p));
  }
  /** Die Frage nach mehr Modellaufrufen (auch aus Teilaufgaben) – sie steht über dem Eingabefeld, nicht im Verlauf. */
  private stepPerm(): any {
    return store.permissions.find(p => permHere(p, this.chatId) && isStepAsk(p));
  }

  /** Über dem Eingabefeld: Limit der Modellaufrufe fast erreicht (Frage) oder erreicht (Weitermachen anbieten). */
  /** „Details“ aus der Hinweisleiste: den Schritt aufklappen und hinscrollen. */
  private showStep(id: string) {
    if (!id) return;
    this.openSteps = new Set([...this.openSteps, id]);
    // steckt der Schritt in einem Abschnitt, muss auch der aufgehen
    for (const b of findBlocks(this.chat?.messages || []).values()) for (const r of b.rows) {
      if (r.kind === "section" && r.calls.some(c => c.id === id)) this.openSections = new Set([...this.openSections, r.key]);
    }
    this.updateComplete.then(() => this.renderRoot.querySelector(`[data-step="${CSS.escape(id)}"]`)?.scrollIntoView({ block: "center", behavior: "smooth" }));
  }

  private stepBanner(chat: any, run: any) {
    const p = this.stepPerm();
    if (p) return stepAsk({ from: this.permFrom(p), busy: this.stepAnswer?.id === p.id ? this.stepAnswer?.d : "",
      answer: (d) => { this.stepAnswer = { id: p.id, d }; store.api.ws("permission/answer", { permission_id: p.id, decision: d })
        .catch((e: any) => { this.stepAnswer = null; store.notify(String(e.message || e)); }); } });
    if (run || chat.kind === "task_run") return nothing;
    const last = [...chat.messages].reverse().find((m: any) => m.role === "user" || m.role === "assistant");
    if (!last?.step_limit || this.stepClosed.has(last.id)) return nothing;
    return stepReached({ onClose: () => { this.stepClosed = new Set([...this.stepClosed, last.id]); },
      onContinue: () => { this.stepClosed = new Set([...this.stepClosed, last.id]);
        this.send(new CustomEvent("send", { detail: { text: t("Bitte mach dort weiter, wo du aufgehört hast."), files: [] } as any })); } });
  }

  /** Oben auf einer Karte aus einer Teilaufgabe: woher sie kommt, mit Link. */
  private permFrom(p: any) {
    if (!p.root_chat_id || p.chat_id === this.chatId) return nothing;
    // zweite Ebene: „aus ›B‹ › ›C‹“ (im Chat B nur noch ›C‹)
    // jeder Name führt zu seiner eigenen Teilaufgabe: B zu B, C zu C (subpath.ts)
    return html`<div class="pfrom">${icon("subtask", 15)} ${t("aus Teilaufgabe")} ${subPath(p, this.chatId, t("Teilaufgabe")).map(([name, id], i) =>
      html`${i ? " › " : ""}${this.subLink(id, name)}`)}</div>`;
  }

  /** Formular des Einrichtungs-Chats (Werkzeug konnektor_verbinden): Anmeldedaten gehen direkt an LLMitMir, nie ans Modell. */
  private connectorFormCard(p: any) {
    const f = p.connector_form || {};
    const k = (store.data?.connectors || []).find((x: any) => x.id === f.connector_id);
    const c = (store.data?.credentials || []).find((x: any) => x.id === f.credential_id);
    if (!k) return html`<div class="perm">${icon("alert")} ${t("Diesen Konnektor gibt es nicht mehr.")}
      <button class="btn ghost" @click=${() => store.api.ws("permission/answer", { permission_id: p.id, decision: "deny" })}>${t("Schließen")}</button></div>`;
    return html`<div class="perm kform">
      <div class="row">${icon("mdi:connection")}<b class="grow">${c ? t("Verbindung {name} ändern", { name: quoted(c.name) }) : t("{name} verbinden", { name: k.name })}</b></div>
      <div class="hint">${icon("lock", 13)} ${t("Was du hier einträgst, geht direkt an LLMitMir – die KI sieht dein Passwort oder deinen Token nie.")}</div>
      <lm-connector-form .connector=${k} .credential=${c || null} .permissionId=${p.id} .suggested=${f.name || ""} .hint=${f.hint || ""}></lm-connector-form></div>`;
  }

  /** Ergebnis des Commits am Ende einer Antwort (Code mit GitLab-Ordner). */
  private commitLine(c: any) {
    if (c.weitere?.length) return html`${this.commitLine({ ...c, weitere: undefined })}${c.weitere.map((w: any) => this.commitLine(w))}`;
    if (c.fehler) return html`<div class="commit err">${icon("alert", 15)}<span>${tb(c.fehler)}</span></div>`;
    return html`<div class="commit">${icon("commit", 15)}<span class="ellipsis">${t("Commit {id} auf {branch}: {text}", { id: c.id || "", branch: c.branch || "", text: c.text || "" })}</span>
      ${c.url ? html`<a href=${c.url} target="_blank" rel="noopener noreferrer">${t("Ansehen")}</a>` : nothing}
      ${(c.kopien || []).length ? html`<span class="chip warn">${t("{n} Konfliktkopie(n)", { n: c.kopien.length })}</span>` : nothing}</div>`;
  }

  /** Das Modell bittet um einen Ordner außerhalb der Session (ADR 0018): lesen, lesen und schreiben oder ablehnen. */
  private folderCard(p: any, answer: (p: any, d: string) => any) {
    const a = p.args || {};
    return html`<div class="perm">${this.permFrom(p)}
      <div class="row">${icon("mdi:folder-key-outline")}<b class="grow">${t("Zugriff auf einen weiteren Ordner?")}</b></div>
      <div class="hint">${t("LLMitMir möchte außerhalb der Ordner dieser Session arbeiten:")} <b>${tb(a.ordner || "")}</b></div>
      ${a.grund ? html`<div class="hint">${t("Grund: {why}", { why: a.grund })}</div>` : nothing}
      <div class="row">
        <button class="btn ${a.recht === "schreiben" ? "" : "primary"}" @click=${() => answer(p, "once")}>${t("Lesen erlauben")}</button>
        <button class="btn ${a.recht === "schreiben" ? "primary" : ""}" @click=${() => answer(p, "always")}>${t("Lesen und schreiben")}</button>
        <button class="btn ghost danger" @click=${() => answer(p, "deny")}>${t("Ablehnen")}</button>
      </div><div class="hint">${t("Gilt für diese Session. Der Ordner steht dann unten neben dem Hauptordner und lässt sich dort wieder entfernen. Schreiben fragt weiter wie eingestellt.")}</div></div>`;
  }

  /** Eine Datei im Ordner hat sich seit dem Lesen geändert (tools/code.py): die Person entscheidet. */
  private conflictCard(p: any, answer: (p: any, d: string) => any) {
    return html`<div class="perm">${this.permFrom(p)}
      <div class="row">${icon("fileAlert")}<b class="grow">${t("„{path}“ wurde zwischendurch geändert", { path: `/${p.args?.pfad || ""}` })}</b></div>
      <div class="hint">${t("Jemand hat die Datei geändert, seit LLMitMir sie gelesen hat (z. B. du selbst an einem anderen Gerät). Wie soll es weitergehen?")}</div>
      <div class="row">
        <button class="btn primary" @click=${() => answer(p, "reapply")}>${t("Neu lesen und Änderung neu anwenden")}</button>
        <button class="btn" @click=${() => answer(p, "copy")}>${t("Als Kopie speichern")}</button>
        <button class="btn ghost danger" @click=${() => answer(p, "overwrite")}>${t("Überschreiben")}</button>
      </div><div class="hint">${t("Überschreiben ersetzt die fremde Änderung – sie bleibt in der Git-Historie bzw. den Versionen der Nextcloud.")}</div></div>`;
  }

  /** Wohin die Nachricht einer Sendekarte geht – kurz, für Karte und einfache Ansicht. */
  private sendTarget(p: any): string {
    const f = p.editable || {};
    return f.channel === "matrix" ? t("Matrix-Raum {r}", { r: String(p.args?.raum || f.raum || "") })
      : String(f.an || "") || t("noch ohne Empfänger");
  }

  /** Das Modell will eine Nachricht senden (mail_send, matrix_send – ADR 0020): kein „Erlauben“. Die Nachricht öffnet sich
   *  im Popup „Nachricht schreiben“, nur dort wird gesendet. Auch für Karten aus Teilaufgaben im Hauptchat. */
  private sendCard(p: any, answer: (p: any, d: string) => any) {
    const f = p.editable || {};
    const ctx = permissionContext(p, this.chat?.title || "");
    return html`<div class="perm">${this.permFrom(p)}
      <div class="row">${icon(p.icon || "mdi:send-outline")}<b class="grow">${t("LLMitMir hat eine Nachricht vorbereitet")}</b></div>
      <div class="hint">${f.channel === "matrix" ? "Matrix" : t("E-Mail")} · ${f.zugang || ""} · ${this.sendTarget(p)}${f.betreff ? ` · ${f.betreff}` : ""}</div>
      <div class="row">
        <button class="btn primary" ?disabled=${!ctx} @click=${() => ctx && openMessage(ctx)}>${icon("compose", 16)} ${t("Nachricht öffnen")}</button>
        <button class="btn ghost danger" @click=${() => answer(p, "deny")}>${t("Verwerfen")}</button>
      </div><div class="hint">${t("Gesendet wird nur im Popup, wenn du dort „Annehmen + Versenden“ drückst.")}</div></div>`;
  }

  private permCards() {
    const answer = (p: any, decision: string) => store.api.ws("permission/answer", { permission_id: p.id, decision });
    return this.myPerms().map(p => p.connector_form ? this.connectorFormCard(p)
    : isDateiFrage(p) ? dateiFrageCard(p, false, this.permFrom(p), d => answer(p, d))
    : p.popup ? this.sendCard(p, answer)
    : p.tool === "code_conflict" ? this.conflictCard(p, answer)
    : p.tool === "code_ordner" ? this.folderCard(p, answer)
    : p.change ? html`<div class="perm">${this.permFrom(p)}
      <div class="row">${icon("edit")}<b class="grow">${t("LLMitMir schlägt diese Änderung vor")}</b></div>
      ${changeView(p.change)}
      <div class="row">
        <button class="btn primary ${p.change.aktion === "loeschen" ? "danger" : ""}" @click=${() => answer(p, "once")}>${icon("check", 16)} ${p.change.aktion === "loeschen" ? t("Löschen") : t("Übernehmen")}</button>
        <button class="btn ghost" @click=${() => answer(p, "deny")}>${t("Ablehnen")}</button>
        <button class="btn ghost" title=${t("Ohne diese Änderung weiterarbeiten")} @click=${() => answer(p, "skip")}>${t("Ohne sie weitermachen")}</button>
      </div><div class="hint">${t("Jede Änderung an Skills, Aufgaben und Zugängen fragt einzeln nach. Danach lässt sie sich jederzeit auf der Seite „{page}“ anpassen.", { page: t((CHANGE_ART[p.change.art] || [])[2] || "") })}</div></div>`
    : p.cred && p.cred_cat ? ((ct) => html`<div class="perm">${this.permFrom(p)}
      <div class="row">${icon("key")}<b class="grow">${ct.title}</b>
        ${p.connector ? html`<span class="chip accent">${icon("share", 12)} ${p.connector}</span>` : nothing}</div>
      <div class="hint">${ct.hint}</div>
      <pre>${JSON.stringify(p.args || {}, null, 2)}</pre>
      <div class="row">
        <button class="btn primary" @click=${() => answer(p, "category")}>${ct.onlyThis}</button>
        <button class="btn" @click=${() => answer(p, "always")}>${ct.all}</button>
        <button class="btn ghost danger" @click=${() => answer(p, "deny")}>${t("Nicht erlauben")}</button>
      </div></div>`)(credCardTexts({ cred: p.cred, what: tb(p.cred_cat_label), code: isCodeKind(this.chat?.kind) }))
    : p.cred ? html`<div class="perm">${this.permFrom(p)}
      <div class="row">${icon("key")}<b class="grow">${t("Zugang {name} verwenden?", { name: quoted(p.cred) })}</b>
        ${p.connector ? html`<span class="chip accent">${icon("share", 12)} ${p.connector}</span>` : nothing}</div>
      <div class="hint">${t("LLMitMir möchte für „{label}“ deinen Zugang nutzen. Ein Zugang braucht in jedem Chat und jeder Code-Session deine Freigabe.", { label: tb(p.label) })}</div>
      <pre>${JSON.stringify(p.args || {}, null, 2)}</pre>
      <div class="row">
        <button class="btn primary" @click=${() => answer(p, "once")}>${t("Einmal erlauben")}</button>
        <button class="btn" @click=${() => answer(p, "always")}>${isCodeKind(this.chat?.kind) ? t("Für diese Code-Session erlauben") : t("Für diesen Chat erlauben")}</button>
        <button class="btn ghost danger" @click=${() => answer(p, "deny")}>${t("Nicht erlauben")}</button>
      </div><div class="hint">${p.root_chat_id ? t("„Für diesen Chat erlauben“ gilt für den Hauptchat und alle seine Teilaufgaben.")
        : t("„Nicht erlauben“: LLMitMir macht ohne diesen Zugang weiter. Für alle Chats eines Projekts erlaubst du Zugänge vorab auf der Projektseite.")}</div></div>`
    : p.host ? html`<div class="perm">${this.permFrom(p)}
      <div class="row">${icon("shield")}<b class="grow">${t("Zugang {name} an {host} senden?", { name: quotedList(p.creds || []), host: p.host })}</b></div>
      <div class="hint">${t("Dieser Server gehört bisher nicht zu den erlaubten Servern des Zugangs. Erlaube das nur, wenn du ihm die Zugangsdaten anvertraust.")}</div>
      <pre>${JSON.stringify(p.args || {}, null, 2)}</pre>
      <div class="row">
        <button class="btn primary" @click=${() => answer(p, "once")}>${t("Einmal erlauben")}</button>
        <button class="btn" @click=${() => answer(p, "always")}>${t("Server immer erlauben")}</button>
        <button class="btn ghost danger" @click=${() => answer(p, "deny")}>${t("Ablehnen")}</button>
        <button class="btn ghost" title=${t("Ohne diese Aktion weiterarbeiten")} @click=${() => answer(p, "skip")}>${t("Ohne sie weitermachen")}</button>
      </div><div class="hint">${t("„Server immer erlauben“ trägt {host} beim Zugang ein (Seite „Zugänge“ → „Erlaubte Server“).", { host: p.host })}</div></div>`
    : p.group ? html`<div class="perm">${this.permFrom(p)}
      <div class="row">${icon(p.icon || "lock")}<b class="grow">${t("LLMitMir möchte „{group}“ nutzen: {label}", { group: tb(p.group_label), label: tb(p.label) })}</b></div>
      <div class="hint">${this.chat?.project_id ? t("Diese Werkzeuge sind in diesem Chat oder Projekt nicht eingeschaltet.") : t("Diese Werkzeuge sind in diesem Chat nicht eingeschaltet.")}</div>
      <pre>${JSON.stringify(p.args || {}, null, 2)}</pre>
      <div class="row">
        <button class="btn primary" @click=${() => answer(p, "once")}>${t("Einmal erlauben")}</button>
        <button class="btn" @click=${() => answer(p, "always")}>${t("Für diesen Chat einschalten")}</button>
        <button class="btn ghost danger" @click=${() => answer(p, "deny")}>${t("Ablehnen")}</button>
        <button class="btn ghost" title=${t("Ohne dieses Werkzeug weiterarbeiten")} @click=${() => answer(p, "skip")}>${t("Ohne es weitermachen")}</button>
      </div><div class="hint">${p.root_chat_id ? t("„Für diesen Chat einschalten“ gilt nur für diese Teilaufgabe.") : this.chat?.kind === "chat" ? t("„Für diesen Chat einschalten“ gilt nur hier und lässt sich im Werkzeug-Menü wieder abwählen; schreibende Aktionen fragen weiterhin nach.")
        : t("„Für diesen Chat einschalten“ gilt nur hier; schreibende Aktionen fragen weiterhin nach.")}</div></div>`
    : html`<div class="perm">${this.permFrom(p)}
      <div class="row">${icon(p.icon || "lock")}<b class="grow">${t("LLMitMir möchte: {label}", { label: tb(p.label) })}</b></div>
      ${p.automode ? html`<div class="hint">${icon("mdi:lightning-bolt-outline", 14)} ${t("Auto fragt, weil: {why}", { why: t(p.automode) })}</div>` : nothing}
      ${p.automode_paused ? html`<div class="hint">${t("Der Auto-Modus pausiert in diesem Chat, weil er mehrmals nachfragen musste. Unten bei „Auto“ lässt er sich wieder einschalten.")}</div>` : nothing}
      <pre>${JSON.stringify(p.args || {}, null, 2)}</pre>
      <div class="row">
        <button class="btn primary" @click=${() => store.api.ws("permission/answer", { permission_id: p.id, decision: "once" })}>${t("Einmal erlauben")}</button>
        <button class="btn" @click=${() => store.api.ws("permission/answer", { permission_id: p.id, decision: "always" })}>${t("Immer erlauben")}</button>
        <button class="btn ghost danger" @click=${() => store.api.ws("permission/answer", { permission_id: p.id, decision: "deny" })}>${t("Ablehnen")}</button>
        <button class="btn ghost" title=${t("Ohne diese Aktion weiterarbeiten")} @click=${() => store.api.ws("permission/answer", { permission_id: p.id, decision: "skip" })}>${t("Ohne sie weitermachen")}</button>
      </div><div class="hint">${p.root_chat_id ? t("„Immer erlauben“ gilt nur für diese Teilaufgabe – auch wenn du hier im Hauptchat antwortest.")
        : this.chat?.project_id ? t("„Immer erlauben“ gilt für dieses Projekt und lässt sich in den Einstellungen zurücknehmen.")
        : t("„Immer erlauben“ gilt für alle Chats ohne Projekt und lässt sich in den Einstellungen zurücknehmen.")}</div></div>`);
  }

  // ---------------------------------------------------------------- Auto-Modus (ADR 0012)
  /** Gilt für diesen Chat der Auto-Modus? Teilaufgaben folgen ihrem Hauptchat. */
  private autoOn(chat: any): boolean {
    const rid = chat.parent_id ? chat.root_id || chat.parent_id : "";  // zwei Ebenen: C folgt A, nicht B
    const root = rid ? store.chats.get(rid) || (store.data?.chats || []).find((c: any) => c.id === rid) : chat;
    const a = root?.automode;
    return !!(a && (a.on || a.mode === "auto"));
  }

  /** Moduswahl in der Eingabeleiste: nur Expertenansicht, nur wenn der Admin es erlaubt, nicht in Teilaufgaben. */
  private autoChoice(chat: any, simple: boolean): "" | "ask" | "auto" {
    if (simple || !store.data?.automode_allowed || chat.parent_id || !["chat", "code", "cowork"].includes(chat.kind)) return "";
    return chat.automode?.on ? "auto" : "ask";
  }

  private async setAutomode(chat: any, on: boolean) {
    try { await store.api.ws("chat/automode", { chat_id: chat.id, on, confirmed: true }); }
    catch (err: any) { store.notify(err.message); }
  }

  // ---------------------------------------------------------------- simple view (Laien-Ansicht)
  /** Only request and answer, like a messenger: tool steps, thoughts and intermediate texts stay hidden. */
  private simpleThread(chat: any, run: any) {
    const turns: { user: any; rest: any[] }[] = [];
    for (const m of chat.messages || []) {
      if (m.role === "user" || !turns.length) turns.push({ user: m.role === "user" ? m : null, rest: [] });
      if (m.role !== "user") turns[turns.length - 1].rest.push(m);
    }
    const out: any[] = [];
    let lastDay = "";
    turns.forEach((tn, i) => {
      const isLast = i === turns.length - 1;
      const live = !!run && isLast;
      const day = dayLabel((tn.user || tn.rest[0])?.created);
      if (day && day !== lastDay) { out.push(html`<div class="day">${day}</div>`); lastDay = day; }
      if (tn.user) {
        out.push(chat.kind === "task_run" && i === 0
          ? html`<div class="sys">${icon("task", 15)} ${t("Automatisch gestartet")} · ${hm(tn.user.created)}</div>`
          : this.meBubble(tn.user));
      }
      // newest first; an answer is an assistant message with text (or an error) that does not go on with tools
      const asst = [...tn.rest].reverse().filter((m: any) => m.role === "assistant");
      const isAnswer = (m: any) => m && (m.content || m.error) && !m.tool_calls?.length;
      const ans = live ? (isAnswer(asst[0]) && !heldBack(asst[0]) ? asst[0] : null) : asst.find(isAnswer) || asst.find((m: any) => m.content);
      // Modellwechsel (Q9): nur eine kurze Zeile, die Zusammenfassung selbst bleibt in der Expertenansicht
      if (tn.rest.some((m: any) => m.role === "summary")) out.push(html`<div class="sys">${icon("sparkle", 15)} ${t("Bisheriger Verlauf zusammengefasst")}</div>`);
      if (ans) {
        const pics = live ? [] : this.stepThumbs(tn.rest);
        out.push(pics.length ? html`<div class="arow">${this.aiBubble(ans, live, isLast && !run)}<lm-thumbs .items=${pics}></lm-thumbs></div>`
          : this.aiBubble(ans, live, isLast && !run));
      }
      const made = this.turnFileCards(tn.rest);
      if (made !== nothing) out.push(made);
    });
    return out;
  }

  private meBubble(m: any) {
    const text = m.content && m.content !== "(siehe Anhang)" ? m.content : "";
    const other = this.otherAttachments(m), pics = this.promptThumbs(m);
    const bubble = html`<div class="bubble me">
      ${other.length ? html`<div class="batt">${other.map((a: string) => html`<button @click=${() => this.openFile(a)}>${icon("file", 15)}<span class="ellipsis">${a}</span></button>`)}</div>` : nothing}
      ${text ? html`<div class="btxt">${text}</div>` : nothing}<span class="bt">${hm(m.created)}</span></div>`;
    return pics.length ? html`<div class="urow">${bubble}<lm-thumbs .items=${pics}></lm-thumbs></div>` : bubble;
  }

  private aiBubble(m: any, streaming: boolean, last: boolean) {
    if (m.error) return html`<div class="bubble ai fail">
      <div><b>${t("Das hat leider nicht geklappt.")}</b> ${plainError(m.error)}</div>
      ${plainError(m.error) !== tb(m.error) ? html`<details class="why"><summary>${icon("info", 15)} ${t("Was genau ist passiert?")}</summary><pre>${tb(m.error)}</pre></details>` : nothing}
      ${m.offer?.lokal ? lokalCard(this.chatId, m.offer, true, last) : offerCard(this.chatId, m.offer, true, last)}
      <div class="bfoot">${last ? html`<button class="btn" @click=${() => this.retry()}>${icon("retry", 16)} ${t("Noch einmal versuchen")}</button><span class="grow"></span>` : nothing}
        <span class="bt">${hm(m.created)}</span></div></div>`;
    return html`<div class="bubble ai">
      <div class="md" ${this.mdLiveText(m, !!streaming)}></div>
      ${streaming ? nothing : html`<div class="bfoot">
        <button class="mini" title=${t("Kopieren")} @click=${() => copyText(m.content)}>${icon("copy", 15)}</button>
        ${last ? html`<button class="mini" title=${t("Neue Antwort")} @click=${() => this.retry()}>${icon("retry", 15)}</button>` : nothing}
        <span class="bt">${hm(m.created)}</span></div>`}</div>`;
  }

  /** Waiting animation: typing dots and, in plain words, what is happening right now. */
  private typing(run: any, chat: any) {
    if (!run || run.status === "waiting_permission" || run.status === "waiting_sub_permission") return nothing;
    const last = chat.messages[chat.messages.length - 1];
    if (last?.role === "assistant" && (last.content || last.error) && !last.tool_calls?.length && !heldBack(last)) return nothing;  // the answer is there
    const el = this.now / 1000 - (run.started || this.now / 1000);
    const d = run.detail || {};
    let text: string;
    if (run.status === "queued") text = t("Gleich geht's los …");
    else if (run.status === "retry") text = t("Gerade ist viel los – gleich geht's weiter …");
    else if (run.status === "quota_wait") text = t("Tageslimit erreicht – weiter in {d}", { d: fmtDuration(d.seconds) });
    else if (run.status === "tool") text = t(DOING[d.tool ? store.data?.tools?.[d.tool]?.group : d.model ? "model" : ""] || "Arbeitet daran …");
    // Teilaufgaben laufen im Hintergrund: nur eine Zeile, wie viele es sind
    const busy = this.subsOf(chat).filter((c: any) => store.runs[c.id] || c.sub_status === "laeuft" || c.sub_status === "wartet").length;
    if (busy && (run.status === "tool" || run.status === "waiting_sub_permission")) text = busy === 1 ? t("Arbeitet an einer Teilaufgabe …") : t("Arbeitet an {n} Teilaufgaben …", { n: busy });
    else if (d.switched_from) text = t("Wechselt zu einer weniger ausgelasteten KI …");
    else {
      const verbs = (d.step || 1) > 1 ? ["Wertet aus …", "Denkt nach …", "Fasst zusammen …"] : ["Denkt nach …", "Überlegt …", "Formuliert eine Antwort …"];
      text = t(verbs[Math.floor(el / 5) % verbs.length]);
    }
    const slow = run.hint ? t("Die KI ist gerade sehr gefragt – das kann ein paar Minuten dauern.")
      : el > 45 || run.status === "retry" ? t("Das dauert gerade etwas länger.") : "";
    return html`<div class="bubble ai typing" role="status" aria-live="polite">
        <lm-spark size="20"></lm-spark><span class="dots"><i></i><i></i><i></i></span><span class="tstat shimmer">${text}</span></div>
      ${slow ? html`<div class="slowsys">${slow} ${t("Du kannst die Seite ruhig verlassen – die Antwort erscheint hier, sobald sie fertig ist.")}</div>` : nothing}`;
  }

  /** Questions from the assistant as plain yes/no messages; the details stay one tap away. */
  private simplePerms() {
    const answer = (p: any, decision: string) => store.api.ws("permission/answer", { permission_id: p.id, decision });
    return this.myPerms().map(p => {
      const from = this.permFrom(p);   // aus welcher Teilaufgabe (Name mit Rücklink)
      if (p.connector_form) return html`<div class="bubble ai ask">${from}${this.connectorFormCard(p)}</div>`;
      if (isDateiFrage(p)) return dateiFrageCard(p, true, from, d => answer(p, d));
      if (p.popup) {
        const ctx = permissionContext(p, this.chat?.title || "");
        return html`<div class="bubble ai ask">${from}
          <div>${t("Ich habe eine Nachricht an {to} vorbereitet. Schau sie dir an und sende sie selbst.", { to: this.sendTarget(p) })}</div>
          <div class="brow"><button class="btn primary" ?disabled=${!ctx} @click=${() => ctx && openMessage(ctx)}>${icon("compose", 16)} ${t("Ansehen und senden")}</button>
            <button class="btn ghost" @click=${() => answer(p, "deny")}>${t("Nicht senden")}</button></div></div>`;
      }
      if (p.change) {
        const del = p.change.aktion === "loeschen";
        const ask = CHANGE_ASK[p.change.aktion] || "Soll ich {what} {name} ändern?";
        return html`<div class="bubble ai ask">${from}
          <div>${t(ask, { what: t(CHANGE_WHAT[p.change.art] || p.change.art), name: quoted(p.change.name) })}</div>
          ${p.change.hinweis ? html`<div class="hint">${icon("alert", 15)} ${tb(p.change.hinweis)}</div>` : nothing}
          <details class="why"><summary>${icon("eye", 15)} ${t("Genau ansehen")}</summary>${changeView(p.change)}</details>
          <div class="brow"><button class="btn primary ${del ? "danger" : ""}" @click=${() => answer(p, "once")}>${icon("check", 16)} ${del ? t("Ja, löschen") : t("Ja, übernehmen")}</button>
            <button class="btn" @click=${() => answer(p, "deny")}>${t("Nein")}</button></div></div>`;
      }
      if (p.cred) return html`<div class="bubble ai ask">${from}
        <div>${t("Darf ich dafür deinen Zugang {name} verwenden?", { name: quoted(p.cred) })}</div>
        <details class="why"><summary>${icon("eye", 15)} ${t("Genau ansehen")}</summary><div class="hint" style="margin-bottom:6px">${tb(p.label)}</div><pre>${JSON.stringify(p.args || {}, null, 2)}</pre></details>
        <div class="brow"><button class="btn primary" @click=${() => answer(p, "once")}>${icon("check", 16)} ${t("Ja, diesmal")}</button>
          <button class="btn" @click=${() => answer(p, "always")}>${t("Ja, in diesem Chat immer")}</button>
          <button class="btn ghost" @click=${() => answer(p, "deny")}>${t("Nein")}</button></div></div>`;
      if (p.host) return html`<div class="bubble ai ask">${from}
        <div>${t("Darf ich deine Zugangsdaten {name} an {host} schicken?", { name: quotedList(p.creds || []), host: p.host })}</div>
        <details class="why"><summary>${icon("eye", 15)} ${t("Genau ansehen")}</summary><pre>${JSON.stringify(p.args || {}, null, 2)}</pre></details>
        <div class="brow"><button class="btn primary" @click=${() => answer(p, "once")}>${icon("check", 16)} ${t("Ja, diesmal")}</button>
          <button class="btn" @click=${() => answer(p, "always")}>${t("Diesem Server immer")}</button>
          <button class="btn ghost" @click=${() => answer(p, "deny")}>${t("Nein")}</button></div></div>`;
      if (p.group) return html`<div class="bubble ai ask">${from}
        <div>${t("Darf ich dafür {g} benutzen?", { g: GROUP_PLAIN[p.group] ? t(GROUP_PLAIN[p.group]) : tb(p.group_label) })}</div>
        <details class="why"><summary>${icon("eye", 15)} ${t("Was genau?")}</summary><div class="hint" style="margin-bottom:6px">${tb(p.label)}</div><pre>${JSON.stringify(p.args || {}, null, 2)}</pre></details>
        <div class="brow"><button class="btn primary" @click=${() => answer(p, "once")}>${icon("check", 16)} ${t("Ja")}</button>
          <button class="btn" @click=${() => answer(p, "always")}>${t("Ja, in diesem Chat immer")}</button>
          <button class="btn ghost" @click=${() => answer(p, "deny")}>${t("Nein")}</button></div></div>`;
      return html`<div class="bubble ai ask">${from}
        <div>${t("Darf ich das tun?")} <b>${tb(p.label)}</b></div>
        <details class="why"><summary>${icon("eye", 15)} ${t("Genau ansehen")}</summary><pre>${JSON.stringify(p.args || {}, null, 2)}</pre></details>
        <div class="brow"><button class="btn primary" @click=${() => answer(p, "once")}>${icon("check", 16)} ${t("Ja, diesmal")}</button>
          <button class="btn" @click=${() => answer(p, "always")}>${t("Immer erlauben")}</button>
          <button class="btn ghost" @click=${() => answer(p, "deny")}>${t("Nein")}</button></div>
        <div class="hint">${t("„Immer erlauben“ lässt sich in den Einstellungen zurücknehmen.")}</div></div>`;
    });
  }

  private async rename(v: string) {
    this.editTitle = false;
    if (v.trim() && v !== this.chat.title) await store.api.ws("chat/update", { chat_id: this.chatId, title: v.trim() });
  }

  render() {
    const chat = this.chat;
    if (!chat) return html`<div class="main">${chatSkeleton()}</div>`;   // Verlauf lädt: Platzhalter (skeleton.ts)
    const run = store.runs[chat.id];
    const isWork = chat.kind !== "chat";
    const task = chat.task_id ? (store.data?.tasks || []).find((x: any) => x.id === chat.task_id) : null;
    const proj = (store.data?.projects || []).find((p: any) => p.id === chat.project_id);
    const simple = isSimple();
    const files = simple ? store.chatFiles.get(chat.root_id || chat.parent_id || chat.id) || [] : [];
    return html`<div class="main">
      <header>
        <slot name="menu"></slot>
        ${this.editTitle ? html`<input .value=${chat.title || ""} @keydown=${(e: KeyboardEvent) => { if (e.key === "Enter") this.rename((e.target as HTMLInputElement).value); if (e.key === "Escape") this.editTitle = false; }}
            @blur=${(e: any) => this.rename(e.target.value)} autofocus>`
          : html`<span class="title ellipsis" @click=${() => (this.editTitle = true)}>${chat.title || t("Neuer Chat")}</span>`}
        ${chat.parent_id ? html`<span class="chip accent">${icon("subtask", 14)} ${t("Teilaufgabe")}</span>` : nothing}
        ${!simple && this.autoOn(chat) ? html`<span class="chip accent" title=${chat.automode?.paused ? t("Auto-Modus pausiert – LLMitMir fragt wieder") : t("Auto-Modus: handelt ohne zu fragen")}>${icon(chat.automode?.paused ? "mdi:pause-circle-outline" : "mdi:lightning-bolt-outline", 14)} ${t("Auto")}</span>` : nothing}
        ${isWork && !chat.parent_id && !simple && isCodeKind(chat.kind) ? this.codeChip(chat)
          : isWork && !chat.parent_id && !(simple && isCodeKind(chat.kind)) ? html`<span class="chip accent">${icon(chat.kind === "task_run" ? "task" : "code", 14)} ${chat.kind === "task_run" ? t("Aufgabe") : t("Code")}</span>` : nothing}
        ${simple ? nothing : this.treeChip(chat)}
        ${proj && !this.narrow ? html`<span class="chip" style="cursor:pointer" @click=${() => navigate(`/project/${proj.id}`)}>${icon("project", 14)} ${proj.name}</span>` : nothing}
        ${simple ? nothing : klassenChips(chat)}
        ${isExternal(chat.model) ? html`<span class="chip ext" title=${runsAt(chat.model)}>${icon(isBilled(chat.model) ? "euro" : "external", 14)} ${simple && isBilled(chat.model) ? t("Ersatz-KI") : (!simple && ortText(modellOrt(modelById(chat.model)))) || t("extern")}</span>` : nothing}
        <span class="grow"></span>
        ${files.length ? html`<lm-menu direction="down" align="right"><button slot="trigger" class="btn ghost" title=${t("Dateien")}>${icon("file", 18)}${this.narrow ? "" : ` ${t("Dateien")}`} <span class="chip">${files.length}</span></button>
          <div class="mh">${t("Dateien in diesem Chat")}</div>
          ${files.map((f: any) => html`<button class="mi" data-close @click=${() => this.openFile(f.name)}>${icon("file", 18)}<span class="grow ellipsis">${f.name}</span>${icon("download", 16)}</button>`)}</lm-menu>` : nothing}
        ${simple ? nothing : html`<lm-side-buttons .chat=${chat}></lm-side-buttons>`}
        <lm-menu direction="down" align="right"><button slot="trigger" class="iconbtn">${icon("dots")}</button>
          ${chat.kind !== "task_run" ? html`<button class="mi" data-close @click=${() => navigate(`/voice/${chat.id}`)}>${icon("voice", 18)} ${t("Gespräch")}</button>` : nothing}
          <button class="mi" data-close @click=${() => (this.editTitle = true)}>${icon("edit", 18)} ${t("Umbenennen")}</button>
          ${chat.parent_id ? nothing : html`<button class="mi" data-close @click=${() => store.api.ws("chat/update", { chat_id: chat.id, pinned: !chat.pinned })}>${icon(chat.pinned ? "pinOff" : "pin", 18)} ${chat.pinned ? t("Lösen") : t("Anheften")}</button>
          <div class="mh">${t("In Projekt verschieben")}</div>
          <button class="mi" data-close @click=${() => store.api.ws("chat/update", { chat_id: chat.id, project_id: null })}>${icon("chat", 18)} ${t("Ohne Projekt")}</button>
          ${inModeItems(store.data?.projects, isCodeKind(chat.kind) ? "code" : "chat").map((p: any) => html`<button class="mi" data-close @click=${() => store.api.ws("chat/update", { chat_id: chat.id, project_id: p.id })}>${icon("project", 18)} ${p.name}</button>`)}`}
          <div class="msep"></div>
          <button class="mi" style="color:var(--lm-err)" data-close @click=${async () => { if (await confirmDialog(t("Diesen Chat endgültig löschen?"))) { await store.api.ws("chat/delete", { chat_id: chat.id }); navigate(chat.parent_id ? `/chat/${chat.parent_id}` : "/"); } }}>${icon("trash", 18)} ${t("Löschen")}</button>
        </lm-menu>
      </header>
      ${this.subBar(chat)}
      <div class="scroll" @scroll=${this.onScroll}><div class="thread ${simple ? "simple" : ""}">
        ${task ? html`<div class="taskinfo">${icon("task", 18)}<span>${simple ? t("Ergebnis der geplanten Aufgabe") : t("Lauf der geplanten Aufgabe")} <a href="#" @click=${(e: Event) => { e.preventDefault(); navigate(`/task/${task.id}`); }}>${task.name}</a>.
          ${simple ? t("Sie läuft von selbst nach Zeitplan.") : t("Open-Weight-Modelle können verzögert starten und länger laufen.")}</span></div>` : nothing}
        ${chat.messages.length === 0 && !run ? html`<div class="empty">${simple ? t("Schreib einfach los – die Antwort erscheint hier.") : isWork ? t("Beschreibe die Aufgabe – LLMitMir plant und arbeitet sie selbstständig ab.") : t("Schreib einfach los.")}</div>` : nothing}
        ${simple ? this.simpleThread(chat, run) : this.renderMessages(chat, run)}
        ${this.queuedBubbles(chat)}
        ${simple ? this.simplePerms() : this.permCards()}
        ${simple ? this.typing(run, chat) : this.runIndicator(run, chat)}
      </div></div>
      <div class="foot">
        ${this.stick ? nothing : html`<div class="jump"><button class="btn" @click=${() => this.jumpDown()}>${icon("arrowDown", 16)} ${t("Nach unten")}</button></div>`}
        ${this.stepBanner(chat, run)}
        <lm-cred-hint .messages=${chat.messages} ?simple=${simple} @details=${(e: CustomEvent) => this.showStep(e.detail)}></lm-cred-hint>
        <lm-composer .simple=${simple} .history=${chat.messages.length > 0} .chatId=${chat.id} .runSteps=${run?.steps || null} .mode=${chat.kind === "chat" ? "chat" : "code"} .model=${chat.model}
          .env=${chat.env || null} .envExtra=${chat.env_extra || []} @envextra=${(e: CustomEvent) => { chat.env_extra = e.detail; }} .envChat=${isCodeKind(chat.kind) && !chat.parent_id ? chat.id : ""} ?envFixed=${chat.kind === "task_run" || !!chat.parent_id} .busy=${!!run} .chatUsage=${chat.usage}
          .draftKey=${chat.id}
          .tools=${chat.tools ?? null} .projectId=${chat.project_id} .noThinking=${!!chat.no_thinking} .effort=${chat.effort || ""} .lockText=${chatLock(chat)} .lockShort=${klassenKurz(chat)}
          .automode=${this.autoChoice(chat, simple)} .autoPaused=${!!chat.automode?.paused} @automode=${(e: CustomEvent) => this.setAutomode(chat, e.detail)}
          placeholder=${run ? t("Antwort läuft – du kannst schon weiterschreiben …") : t("Antworten …")}
          @send=${this.send} @stop=${this.stop} @nothinking=${this.setNoThinking} @effort=${this.setEffort}></lm-composer>
        <div class="note">${isExternal(chat.model) ? `${runsAt(chat.model)} – ${t("bitte keine sensiblen Daten eingeben.")}`
          : chat.kind === "task_run" ? t("Antworten in diesem Lauf laufen als normale Code-Session weiter.")
          : ext().any_access && klassenKurz(chat) ? `${klassenKurz(chat)}.`
          : ext().any_access && chatLock(chat) ? t("Interne Daten im Chat – externe Modelle sind hier gesperrt.") : t("KI kann Fehler machen. Wichtiges bitte prüfen.")}</div>
      </div>
    </div>
    ${simple ? nothing : html`<lm-split-side .chat=${chat} .narrow=${this.narrow}></lm-split-side>`}`;
  }
}

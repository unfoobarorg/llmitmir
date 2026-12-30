// Shared styles, icons, formatting, markdown and small reusable elements.
import { LitElement, css, html, svg, nothing, noChange } from "lit";
import { Directive, directive, PartType, type ElementPart, type PartInfo } from "lit/directive.js";
import { liveUpdate, type LiveState } from "./mdmorph";
import { property, state } from "lit/decorators.js";
import { unsafeHTML } from "lit/directives/unsafe-html.js";
import { marked } from "marked";
import DOMPurify from "dompurify";
import * as mdi from "./icons";
import { t, isDe, dateLocale } from "./i18n";
import { store } from "./api";
import { blockedImageLabel, linkable, loadsSafely } from "./safeurl";
import { encodeMs, splitPcm, toPcm16k, trimSilence, wavBlob } from "./sttplan";
import { addOverlay, type OverlayHandle } from "./overlays";
import { StayModal, showModal } from "./modal";

// ------------------------------------------------------------------ safe element registration
/** Like Lit's @customElement, but skips names that are already defined (HA may load a newer panel module
 *  into a page that still has the old one registered – redefining would throw). */
export const safeElement = (name: string) => (cls: CustomElementConstructor) => {
  if (!customElements.get(name)) customElements.define(name, cls);
};

// ------------------------------------------------------------------ icons
const MAP: Record<string, string> = {
  plus: mdi.mdiPlus, chat: mdi.mdiChatOutline, cowork: mdi.mdiCodeBraces, code: mdi.mdiCodeBraces, gitlab: mdi.mdiGitlab,
  branch: mdi.mdiSourceBranch, commit: mdi.mdiSourceCommit, folder: mdi.mdiFolderOutline, fileAlert: mdi.mdiFileAlertOutline, robot: mdi.mdiRobotOutline, project: mdi.mdiFolderOutline,
  task: mdi.mdiCalendarClockOutline, skill: mdi.mdiSchoolOutline, key: mdi.mdiKeyOutline, settings: mdi.mdiCogOutline,
  admin: mdi.mdiShieldAccountOutline, menu: mdi.mdiMenu, sidebar: mdi.mdiDockLeft, send: mdi.mdiArrowUp, stop: mdi.mdiStop,
  attach: mdi.mdiPaperclip, mic: mdi.mdiMicrophoneOutline, close: mdi.mdiClose, check: mdi.mdiCheck, copy: mdi.mdiContentCopy,
  retry: mdi.mdiRefresh, trash: mdi.mdiTrashCanOutline, pin: mdi.mdiPinOutline, pinOff: mdi.mdiPinOffOutline,
  edit: mdi.mdiPencilOutline, down: mdi.mdiChevronDown, right: mdi.mdiChevronRight, left: mdi.mdiChevronLeft,
  dots: mdi.mdiDotsHorizontal, eye: mdi.mdiEyeOutline, eyeOff: mdi.mdiEyeOffOutline, brain: mdi.mdiHeadLightbulbOutline,
  tools: mdi.mdiToolboxOutline, file: mdi.mdiFileDocumentOutline, download: mdi.mdiDownload, upload: mdi.mdiUpload,
  play: mdi.mdiPlay, pause: mdi.mdiPause, clock: mdi.mdiClockOutline, alert: mdi.mdiAlertCircleOutline,
  info: mdi.mdiInformationOutline, search: mdi.mdiMagnify, web: mdi.mdiWeb, home: mdi.mdiHomeOutline, image: mdi.mdiImageOutline,
  lock: mdi.mdiLockOutline, gauge: mdi.mdiGauge, bell: mdi.mdiBellOutline, bellOff: mdi.mdiBellOffOutline, list: mdi.mdiFormatListChecks, user: mdi.mdiAccountOutline,
  import: mdi.mdiDatabaseImportOutline, panel: mdi.mdiDockRight, sparkle: mdi.mdiCreationOutline, hourglass: mdi.mdiTimerSandComplete,
  cloud: mdi.mdiCloudOutline, wait: mdi.mdiProgressClock, external: mdi.mdiOpenInNew,
  subtask: mdi.mdiSubdirectoryArrowRight, back: mdi.mdiArrowLeft,
  merge: mdi.mdiCallMerge, later: mdi.mdiPlaylistPlus, swap: mdi.mdiSwapHorizontal, stopAll: mdi.mdiStopCircleOutline,
  calendarEdit: mdi.mdiCalendarEdit, calendarPlus: mdi.mdiCalendarPlus, contact: mdi.mdiAccountBoxOutline,
  up: mdi.mdiArrowUp, arrowDown: mdi.mdiArrowDown, euro: mdi.mdiCurrencyEur, shield: mdi.mdiShieldAlertOutline,
  share: mdi.mdiShareVariantOutline, plugins: mdi.mdiPuzzleOutline, dashboard: mdi.mdiViewDashboardOutline, voice: mdi.mdiAccountVoice, micOff: mdi.mdiMicrophoneOff, hangup: mdi.mdiPhoneHangup,
  compose: mdi.mdiFileDocumentEditOutline,   // „Nachricht schreiben“ (message.ts), überall dasselbe Icon
};

export function mdiPath(name: string): string {
  if (MAP[name]) return MAP[name];
  if (name?.startsWith("mdi:")) {
    const key = "mdi" + name.slice(4).split("-").map(s => s[0]?.toUpperCase() + s.slice(1)).join("");
    return (mdi as any)[key] || mdi.mdiTools;  // only icons listed in icons.ts are bundled
  }
  return mdi.mdiHelpCircleOutline;
}

export const icon = (name: string, size = 20) =>
  svg`<svg class="i" viewBox="0 0 24 24" width=${size} height=${size} aria-hidden="true"><path d=${mdiPath(name)} fill="currentColor"/></svg>`;

// ------------------------------------------------------------------ formatting
export const fmtNum = (n: number) => {
  n = Number(n || 0);
  const dec = (s: string) => (isDe() ? s.replace(".", ",") : s);
  if (n >= 1e9) return dec((n / 1e9).toFixed(n >= 1e10 ? 0 : 1)) + (isDe() ? " Mrd." : "B");
  if (n >= 1e6) return dec((n / 1e6).toFixed(n >= 1e7 ? 0 : 1)) + (isDe() ? " Mio." : "M");
  if (n >= 1e4) return Math.round(n / 1000) + "k";
  if (n >= 1000) return dec((n / 1000).toFixed(1)) + "k";
  return String(Math.round(n));
};
/** Zahl für ein Eingabefeld: im Deutschen mit Komma. */
export const decStr = (v: any) => (isDe() ? String(v).replace(".", ",") : String(v));
/** Lebensdauer in Tagen als Text: „30 Tage“, „1 Tag“, „aus“ (ohne Angabe ist das Löschen aus). */
export const daysText = (days?: number | null) => {
  const n = days === null || days === undefined || days === ("" as any) ? 0 : Number(days);
  if (!Number.isFinite(n) || n <= 0) return t("aus");
  return t(n === 1 ? "{n} Tag" : "{n} Tage", { n });
};
export const fmtTime = (ts?: number | string | null) => {
  if (!ts) return "–";
  const d = typeof ts === "number" ? new Date(ts * 1000) : new Date(ts);
  const now = new Date();
  const same = d.toDateString() === now.toDateString();
  const hm = d.toLocaleTimeString(dateLocale(), { hour: "2-digit", minute: "2-digit" });
  if (same) return hm;
  const y = new Date(now); y.setDate(now.getDate() - 1);
  if (d.toDateString() === y.toDateString()) return t("gestern {hm}", { hm });
  return d.toLocaleDateString(dateLocale(), { day: "2-digit", month: "2-digit", year: d.getFullYear() !== now.getFullYear() ? "2-digit" : undefined }) + " " + hm;
};
export const fmtDuration = (sec: number) => {
  sec = Math.max(0, Math.round(sec));
  if (sec < 60) return `${sec} s`;
  if (sec < 3600) return `${Math.floor(sec / 60)} min ${sec % 60 ? (sec % 60) + " s" : ""}`.trim();
  return `${Math.floor(sec / 3600)} h ${Math.round((sec % 3600) / 60)} min`;
};

// ------------------------------------------------------------------ markdown
marked.setOptions({ gfm: true, breaks: true });
DOMPurify.addHook("afterSanitizeAttributes", (node: any) => {
  if (node.tagName === "A") { node.setAttribute("target", "_blank"); node.setAttribute("rel", "noopener noreferrer"); }
});
// Markdown wird bei jedem Neuzeichnen erneut gebraucht (der Chat zeichnet bei jedem
// eingehenden Textstueck neu). Ergebnis merken: marked und DOMPurify sind sonst der
// teuerste Teil und liessen das Scrollen waehrend laufender Arbeit stocken.
const mdCache = new Map<string, string>();

// Nichts, was der Browser von selbst nachlädt: keine Medien-Tags, keine Bildquellen in Attributen, keine Formulare.
const SANITIZE = {
  FORBID_TAGS: ["style", "form", "input", "video", "audio", "source", "track", "picture", "image", "use", "object", "embed", "iframe"],
  FORBID_ATTR: ["style", "srcset", "background", "poster", "ping", "action", "formaction", "xlink:href"],
  RETURN_DOM_FRAGMENT: true,
};

/** Markdown-HTML säubern und Bilder, die nicht sicher von selbst laden dürfen (safeurl.ts), durch Links ersetzen. */
function sanitize(raw: string): string {
  const frag = DOMPurify.sanitize(raw, SANITIZE) as unknown as DocumentFragment;
  frag.querySelectorAll("img").forEach(img => {
    const src = img.getAttribute("src") || "";
    if (loadsSafely(src, location.origin)) return;
    const repl = linkable(src) ? document.createElement("a") : document.createElement("span");
    if (repl instanceof HTMLAnchorElement) {
      repl.href = src; repl.target = "_blank"; repl.rel = "noopener noreferrer";
      repl.title = t("Externes Bild – wird erst beim Klick geöffnet");
    }
    repl.textContent = blockedImageLabel(img.getAttribute("alt"), src);
    img.replaceWith(repl);
  });
  frag.querySelectorAll("pre").forEach(pre => codeBlock(pre));
  const box = document.createElement("div");
  box.appendChild(frag);
  return box.innerHTML;
}

// ------------------------------------------------------------------ Codeblöcke
// Jeder Codeblock bekommt eine Kopfzeile mit Sprache und Kopierknopf; lange Blöcke stehen eingeklappt da und lassen sich
// aufklappen. Die Knöpfe entstehen nach dem Säubern (sie kommen von uns, nicht aus dem Modelltext); geklickt wird über
// einen Listener am Dokument (onCodeClick), weil das HTML per unsafeHTML in vielen Shadow-Roots landet.
export const CODE_COLLAPSE_LINES = 15;   // ab so vielen Zeilen eingeklappt
const svgIcon = (name: string, cls = "") =>
  `<svg class="i ${cls}" viewBox="0 0 24 24" width="15" height="15" aria-hidden="true"><path d="${mdiPath(name)}" fill="currentColor"/></svg>`;
const escapeHtml = (v: string) => v.replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" } as any)[c]);

function codeBlock(pre: HTMLElement) {
  const code = pre.querySelector("code");
  const text = (code || pre).textContent || "";
  const lines = text.replace(/\n$/, "").split("\n").length;
  const lang = ((code?.className || "").match(/language-([\w#+.-]+)/) || [])[1] || "";
  const long = lines > CODE_COLLAPSE_LINES;
  const wrap = document.createElement("div");
  wrap.className = "md-code" + (long ? " long" : "");
  const head = document.createElement("div");
  head.className = "md-code-h";
  head.innerHTML = `<span class="md-code-lang">${escapeHtml(lang || t("Code"))}</span>`
    // immer vorhanden (nur versteckt), damit beim Wachsen eines Blocks keine Knoten verschoben werden (mdmorph.ts)
    + `<span class="md-code-n"${long ? "" : " hidden"}>${long ? escapeHtml(t("{n} Zeilen", { n: lines })) : ""}</span>`
    + `<button type="button" class="md-code-btn" data-lm-copy title="${escapeHtml(t("Kopieren"))}" aria-label="${escapeHtml(t("Code kopieren"))}">`
    + `${svgIcon("copy", "c")}${svgIcon("check", "k")}<span class="c">${escapeHtml(t("Kopieren"))}</span><span class="k">${escapeHtml(t("Kopiert"))}</span></button>`;
  pre.replaceWith(wrap);
  const body = document.createElement("div");
  body.className = "md-code-b";
  body.appendChild(pre);
  wrap.append(head, body);
  if (long) {
    const more = document.createElement("button");
    more.type = "button"; more.className = "md-code-more"; more.setAttribute("data-lm-expand", ""); more.setAttribute("aria-expanded", "false");
    more.innerHTML = `${svgIcon("down")}<span class="o">${escapeHtml(t("Alle {n} Zeilen anzeigen", { n: lines }))}</span>`
      + `<span class="x">${escapeHtml(t("Einklappen"))}</span>`;
    wrap.appendChild(more);
  }
}

/** Klicks auf Kopieren und Aufklappen – auch in Shadow-Roots (composedPath). */
function onCodeClick(e: Event) {
  const path = e.composedPath() as Element[];
  const btn = path.find(n => n instanceof HTMLElement && (n.hasAttribute("data-lm-copy") || n.hasAttribute("data-lm-expand"))) as HTMLElement | undefined;
  const box = btn?.closest(".md-code") as HTMLElement | null;
  if (!btn || !box) return;
  e.preventDefault();
  if (btn.hasAttribute("data-lm-copy")) {
    copyText(box.querySelector("pre")?.textContent || "");
    btn.classList.add("done");
    setTimeout(() => btn.classList.remove("done"), 1600);
    return;
  }
  const body = box.querySelector(".md-code-b") as HTMLElement | null;
  if (!body) return;
  const open = !box.classList.contains("open");
  btn.setAttribute("aria-expanded", String(open));
  // weich auf- und zuklappen: von der aktuellen auf die Zielhöhe, danach wieder ohne feste Höhe
  const from = body.getBoundingClientRect().height;
  box.classList.toggle("open", open);
  body.style.maxHeight = "none";
  const to = open ? body.scrollHeight : parseFloat(getComputedStyle(box).getPropertyValue("--md-code-max")) || 300;
  body.style.maxHeight = `${from}px`;
  requestAnimationFrame(() => { body.style.maxHeight = `${to}px`; });
  const done = () => { body.style.maxHeight = ""; body.removeEventListener("transitionend", done); };
  body.addEventListener("transitionend", done);
  if (!open) box.scrollIntoView({ block: "nearest", behavior: "smooth" });
}
if (typeof document !== "undefined") document.addEventListener("click", onCodeClick);
/** Markdown → gesäuberter HTML-Text (mit Zwischenspeicher). */
function mdHtml(text: string, opts: { breaks?: boolean } = {}): string {
  const key = (opts.breaks === false ? "d" : "c") + "\u0000" + (text || "");
  const hit = mdCache.get(key);
  if (hit !== undefined) return hit;
  // chat messages keep single line breaks; documents (breaks: false) reflow wrapped lines
  let raw = marked.parse(text || "", { async: false, gfm: true, breaks: opts.breaks ?? true }) as string;
  // Tabellen in einen eigenen Scrollkasten setzen: sonst zieht eine breite Tabelle den
  // ganzen Chat in die Breite, statt nur in ihrem Kasten zu scrollen.
  raw = raw.replace(/<table>/g, '<div class="md-tw"><table>').replace(/<\/table>/g, "</table></div>");
  const out = sanitize(raw);
  if (mdCache.size > 300) mdCache.clear();
  mdCache.set(key, out);
  return out;
}
export function md(text: string, opts: { breaks?: boolean } = {}) {
  return unsafeHTML(mdHtml(text, opts));
}

/** Markdown in ein vorhandenes Element zeichnen, das während der Ausgabe wächst (Chatantworten). Statt den Inhalt bei
 *  jedem Textstück zu ersetzen (wie unsafeHTML), wird der DOM-Baum abgeglichen (mdmorph.ts): fertige Teile und die
 *  Knöpfe eines wachsenden Codeblocks bleiben dieselben Knoten. Der Text läuft durch dieselbe Säuberung wie bei md().
 *  Als Element-Attribut: `<div class="md" ${mdLive(text, true)}></div>`; das Element bleibt sonst leer.
 *  `caret`: Schreibmarke am Ende; sie gehört nicht zum Abgleich, sondern wird jedes Mal ans Ende gesetzt.
 *  `id`: Kennung der Nachricht (Chat und Nachricht, bleibt bis zum Ende der Ausgabe gleich). Ändert sie sich, wird der Inhalt
 *  neu aufgebaut, statt abgeglichen: lit verwendet das Element bei einem anderen Chat oder einer anderen Nachricht weiter. */
class MdLive extends Directive {
  private st: LiveState = {};
  constructor(info: PartInfo) {
    super(info);
    if (info.type !== PartType.ELEMENT) throw new Error("mdLive: element binding only");
  }
  render(_text: string, _caret?: boolean, _id?: string) { return noChange; }
  update(part: ElementPart, [text, caret, id]: [string, boolean?, string?]) {
    liveUpdate(this.st, part.element, mdHtml(text), !!caret, id, out => {
      const tpl = document.createElement("template");
      tpl.innerHTML = out;          // schon gesäubert (sanitize), genau wie bei unsafeHTML
      return tpl.content;
    }, () => { const m = document.createElement("span"); m.className = "caret"; return m; });
    return noChange;
  }
}
export const mdLive = directive(MdLive);

export function copyText(text: string) {
  navigator.clipboard?.writeText(text).then(() => store.notify(t("Kopiert")), () => {
    const ta = document.createElement("textarea"); ta.value = text;
    ta.style.cssText = "position:fixed;top:0;left:0;opacity:0";  // sonst verlängert das Hilfsfeld die Seite und der Fokus scrollt dorthin
    document.body.appendChild(ta); ta.select();
    document.execCommand("copy"); ta.remove(); store.notify(t("Kopiert"));
  });
}

// ------------------------------------------------------------------ shared CSS
export const tokens = css`
  :host {
    --lm-bg: #f4f4f4; --lm-side: #e9e9e9; --lm-panel: #ffffff; --lm-raise: #ffffff; --lm-text: #222222; --lm-muted: #646464;
    --lm-faint: #9b9b9b; --lm-line: #dcdcdc; --lm-hover: rgba(0, 0, 0, 0.055); --lm-accent: #2d6a4f; --lm-accent-2: #3b8262;
    --lm-accent-soft: rgba(45, 106, 79, 0.12); --lm-on-accent: #ffffff; --lm-ok: #2f8a57; --lm-warn: #b98112; --lm-err: #c0433a;
    --lm-user: #e6e6e6; --lm-shadow: 0 1px 2px rgba(0,0,0,.05), 0 4px 18px rgba(0, 0, 0, .07); --lm-r: 14px;
    /* Code (LLMitMir Code): eigener, ruhiger Ton neben dem Grün – Arbeitsumgebung statt Gespräch */
    --lm-code: #3d5f86; --lm-code-soft: rgba(61, 95, 134, 0.10);
    --lm-head: "Inter", "Segoe UI Variable Display", "SF Pro Display", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
    --lm-sans: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
    --lm-mono: ui-monospace, "SF Mono", "JetBrains Mono", Menlo, Consolas, monospace;
    color: var(--lm-text); font-family: var(--lm-sans); -webkit-font-smoothing: antialiased;
  }
  :host([dark]) {
    --lm-bg: #1c1c1c; --lm-side: #151515; --lm-panel: #252525; --lm-raise: #2b2b2b; --lm-text: #e8e8e8; --lm-muted: #a2a2a2;
    --lm-faint: #6f6f6f; --lm-line: #343434; --lm-hover: rgba(255, 255, 255, 0.06); --lm-accent: #5fae86; --lm-accent-2: #78c29c;
    --lm-accent-soft: rgba(95, 174, 134, 0.16); --lm-on-accent: #0d1a14; --lm-user: #2f2f2f;
    --lm-code: #8db3dc; --lm-code-soft: rgba(141, 179, 220, 0.13);
    --lm-shadow: 0 1px 2px rgba(0,0,0,.35), 0 6px 22px rgba(0,0,0,.28);
  }

`;

/** Jedes <dialog> steht fest im Bild. Fällt eins aus dem Top-Layer (modal.ts), verlängert es so wenigstens nie die Seite. */
export const dialogCss = css`dialog { position: fixed; inset: 0; margin: auto; z-index: 9999; }`;

export const base = css`
  ${dialogCss}
  :host { color: var(--lm-text); font-family: var(--lm-sans); -webkit-font-smoothing: antialiased; }
  * { box-sizing: border-box; }
  .i { flex: none; display: inline-block; vertical-align: middle; }
  button { font: inherit; color: inherit; }
  .btn { display: inline-flex; align-items: center; gap: 6px; border: 1px solid var(--lm-line); background: var(--lm-raise);
    border-radius: 10px; padding: 7px 12px; min-height: 36px; cursor: pointer; transition: background .15s, border-color .15s, transform .1s; }
  .btn:hover { background: var(--lm-hover); }
  .btn:active { transform: scale(.98); }
  .btn.primary { background: var(--lm-accent); border-color: var(--lm-accent); color: var(--lm-on-accent); }
  .btn.primary:hover { background: var(--lm-accent-2); }
  .btn.ghost { border-color: transparent; background: transparent; }
  .btn.danger { color: var(--lm-err); }
  .btn[disabled] { opacity: .45; pointer-events: none; }
  .iconbtn { display: inline-grid; place-items: center; width: 36px; height: 36px; border-radius: 10px; border: 0; background: transparent;
    color: var(--lm-muted); cursor: pointer; transition: background .15s, color .15s; }
  .iconbtn:hover { background: var(--lm-hover); color: var(--lm-text); }
  .iconbtn.on { color: var(--lm-accent); }
  input, textarea, select { font: inherit; color: var(--lm-text); background: var(--lm-panel); border: 1px solid var(--lm-line);
    border-radius: 10px; padding: 9px 11px; width: 100%; outline: none; transition: border-color .15s, box-shadow .15s; }
  input:focus, textarea:focus, select:focus { border-color: var(--lm-accent); box-shadow: 0 0 0 3px var(--lm-accent-soft); }
  /* Auto-Save (autosave.ts): Wert ist (noch) nicht gespeichert */
  input[aria-invalid="true"], textarea[aria-invalid="true"], select[aria-invalid="true"] { border-color: var(--lm-err); box-shadow: 0 0 0 3px rgba(192, 67, 58, .15); }
  textarea { resize: vertical; line-height: 1.5; }
  textarea.code { font-family: var(--lm-mono); font-size: 13px; }
  label.f { display: grid; gap: 6px; font-size: 13px; color: var(--lm-muted); }
  label.f > span { font-weight: 550; color: var(--lm-text); }
  .hint { font-size: 12.5px; color: var(--lm-muted); line-height: 1.45; overflow-wrap: anywhere; }
  code { overflow-wrap: anywhere; }
  .shimmer { background: linear-gradient(90deg, var(--lm-muted) 0%, var(--lm-text) 45%, var(--lm-muted) 90%); background-size: 200% 100%;
    -webkit-background-clip: text; background-clip: text; color: transparent; animation: shimmer 2.2s linear infinite; }
  @keyframes shimmer { from { background-position: 200% 0; } to { background-position: -200% 0; } }
  .card { background: var(--lm-panel); border: 1px solid var(--lm-line); border-radius: var(--lm-r); padding: 16px; }
  .chip { display: inline-flex; align-items: center; gap: 5px; font-size: 12px; padding: 3px 9px; border-radius: 999px;
    background: var(--lm-hover); color: var(--lm-muted); white-space: nowrap; }
  .chip.accent { background: var(--lm-accent-soft); color: var(--lm-accent); }
  .chip.ok { background: rgba(63,143,91,.13); color: var(--lm-ok); }
  .chip.err { background: rgba(194,69,59,.12); color: var(--lm-err); }
  .chip.warn { background: rgba(197,138,22,.14); color: var(--lm-warn); }
  .row { display: flex; align-items: center; gap: 8px; }
  .grow { flex: 1; min-width: 0; }
  .muted { color: var(--lm-muted); }
  .ellipsis { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .page { max-width: 980px; margin: 0 auto; padding: 28px 24px 80px; min-width: 0; overflow-x: hidden; }
  .page .row:has(> h1) { margin-bottom: 18px; flex-wrap: wrap; row-gap: 10px; }
  .page .row > h1 { margin: 4px 0; }
  a { color: var(--lm-accent); }
  .page h1 { font-family: var(--lm-head); font-weight: 650; font-size: 28px; margin: 4px 0 18px; letter-spacing: -.02em; overflow-wrap: anywhere; }
  .page h2 { font-size: 15px; margin: 26px 0 10px; font-weight: 600; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(250px, 100%), 1fr)); gap: 12px; }
  .list { display: grid; gap: 8px; grid-template-columns: minmax(0, 1fr); }
  .list > *, .grid > * { min-width: 0; }
  .clamp2 { display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; overflow-wrap: anywhere; }
  .item { display: flex; align-items: center; gap: 12px; padding: 12px 14px; border: 1px solid var(--lm-line); border-radius: 12px;
    background: var(--lm-panel); cursor: pointer; transition: border-color .15s, box-shadow .15s, transform .15s; min-width: 0; }
  .item > * { min-width: 0; }
  /* Chips einer Zeile: duerfen umbrechen und draengen den Namen nicht weg */
  .tags { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; justify-content: flex-end; min-width: 0; }
  .tags .chip { flex: none; }
  /* Zugangsliste: der Name behaelt mindestens 8em, die Chips rutschen bei Platzmangel darunter */
  .item.cred { flex-wrap: wrap; row-gap: 8px; }
  .item.cred > .grow { flex: 1 1 8em; }
  .item:hover { border-color: color-mix(in srgb, var(--lm-accent) 35%, var(--lm-line)); box-shadow: var(--lm-shadow); }
  .md { line-height: 1.62; font-size: 15.5px; overflow-wrap: anywhere; min-width: 0; }
  .md p { margin: 0 0 .75em; } .md p:last-child { margin-bottom: 0; }
  .md h1, .md h2, .md h3 { font-family: var(--lm-head); font-weight: 600; line-height: 1.3; margin: 1.1em 0 .5em; }
  .md h1 { font-size: 1.45em; } .md h2 { font-size: 1.25em; } .md h3 { font-size: 1.08em; }
  .md code { font-family: var(--lm-mono); font-size: .86em; background: var(--lm-hover); padding: .1em .35em; border-radius: 5px; }
  .md pre { background: var(--lm-side); border: 1px solid var(--lm-line); padding: 12px 14px; border-radius: 10px; overflow-x: auto; max-width: 100%; }
  .md pre code { background: none; padding: 0; font-size: 13px; }
  /* Codeblock mit Kopfzeile (Sprache, Zeilen, Kopieren); lange Blöcke eingeklappt mit Verlauf nach unten */
  .md .md-code { --md-code-max: 300px; position: relative; margin: .7em 0; border: 1px solid var(--lm-line); border-radius: 12px;
    background: var(--lm-side); overflow: hidden; max-width: 100%; }
  .md .md-code pre { margin: 0; border: 0; border-radius: 0; background: none; }
  .md-code-h { display: flex; align-items: center; gap: 8px; padding: 4px 6px 4px 12px; font-size: 12px; color: var(--lm-muted);
    border-bottom: 1px solid var(--lm-line); background: color-mix(in srgb, var(--lm-hover) 60%, transparent); }
  .md-code-lang { font-family: var(--lm-mono); text-transform: lowercase; }
  .md-code-n { color: var(--lm-faint); }
  .md-code-btn { margin-left: auto; display: inline-flex; align-items: center; gap: 5px; border: 0; background: none; color: inherit; font: inherit;
    padding: 4px 8px; border-radius: 7px; cursor: pointer; transition: background .15s, color .15s; }
  .md-code-btn:hover { background: var(--lm-hover); color: var(--lm-text); }
  .md-code-btn .k { display: none; color: var(--lm-ok, var(--lm-accent)); }
  .md-code-btn.done .c { display: none; } .md-code-btn.done .k { display: inline; } .md-code-btn.done svg.k { animation: md-pop .3s ease; }
  .md .md-code pre { line-height: 1.5; }
  .md-code-b { position: relative; transition: max-height .35s cubic-bezier(.3, .7, .2, 1); }
  .md-code.long:not(.open) .md-code-b { max-height: var(--md-code-max); overflow: hidden; }
  .md-code.long:not(.open) .md-code-b::after { content: ""; position: absolute; inset: auto 0 0 0; height: 72px; pointer-events: none;
    background: linear-gradient(to bottom, transparent, var(--lm-side)); }
  .md-code.open .md-code-b { overflow: hidden; }
  .md-code-more { display: flex; align-items: center; justify-content: center; gap: 6px; width: 100%; border: 0; border-top: 1px solid var(--lm-line);
    background: none; color: var(--lm-muted); font: inherit; font-size: 13px; padding: 7px; cursor: pointer; transition: background .15s, color .15s; }
  .md-code-more:hover { background: var(--lm-hover); color: var(--lm-text); }
  .md-code-more svg { transition: transform .3s; }
  .md-code.open .md-code-more svg { transform: rotate(180deg); }
  .md-code-more .x, .md-code.open .md-code-more .o { display: none; } .md-code.open .md-code-more .x { display: inline; }
  @keyframes md-pop { from { transform: scale(.5); opacity: 0; } }
  @media (prefers-reduced-motion: reduce) { .md-code-b, .md-code-more svg { transition: none; } }
  .md-tw { max-width: 100%; overflow-x: auto; margin: .6em 0; }
  .md table { border-collapse: collapse; width: max-content; min-width: 100%; margin: 0; font-size: 14px; }
  .md th, .md td { border: 1px solid var(--lm-line); padding: 6px 10px; text-align: left; overflow-wrap: normal; word-break: normal; }
  .md td { min-width: 4.5em; }
  .md th { background: var(--lm-side); }
  .md blockquote { margin: .6em 0; padding-left: 12px; border-left: 3px solid var(--lm-line); color: var(--lm-muted); }
  .md a { color: var(--lm-accent); }
  .md ul, .md ol { padding-left: 1.4em; margin: .3em 0 .8em; }
  .md li { margin: .2em 0; }
  .md img { max-width: 100%; border-radius: 8px; }
  .fade-in { animation: fadeIn .28s ease both; }
  @keyframes fadeIn { from { opacity: 0; transform: translateY(6px); } to { opacity: 1; transform: none; } }
  @media (max-width: 640px) { .page { padding: 16px 14px 90px; } .page h1 { font-size: 25px; }
    /* Schmaler Bildschirm: Name und Chips untereinander statt Name auf Briefmarkengroesse */
    .item.cred > .tags { flex: 1 1 100%; justify-content: flex-start; } }
`;

// ------------------------------------------------------------------ base class for pages
/** Re-renders whenever the shared store changes (lists, settings, runs …). */
export class StoreElement extends LitElement {
  private __onStore = () => this.requestUpdate();
  connectedCallback() { super.connectedCallback(); store.addEventListener("change", this.__onStore); }
  disconnectedCallback() { super.disconnectedCallback(); store.removeEventListener("change", this.__onStore); }
}

// ------------------------------------------------------------------ thinking spark
@safeElement("lm-spark")
export class Spark extends LitElement {
  // Logo / activity indicator: a small schematic robot. Active = antenna glows, eyes blink, head bobs.
  @property({ type: Boolean }) active = true;
  @property({ type: Number }) size = 22;
  static styles = css`
    :host { display: inline-grid; place-items: center; color: var(--lm-accent, #2d6a4f); }
    svg { overflow: visible; }
    .on .bot { animation: bob 1.8s ease-in-out infinite; transform-origin: 12px 20px; }
    .on .lamp { animation: glow 1.2s ease-in-out infinite; }
    .on .eye { animation: blink 3.6s infinite; transform-box: fill-box; transform-origin: center; }
    .on .eye.r { animation-delay: .08s; }
    .on .mouth { animation: talk .9s ease-in-out infinite; transform-box: fill-box; transform-origin: center; }
    @keyframes bob { 0%, 100% { transform: translateY(0) rotate(0); } 30% { transform: translateY(-.8px) rotate(-3deg); } 70% { transform: translateY(-.4px) rotate(3deg); } }
    @keyframes glow { 0%, 100% { opacity: .35; } 50% { opacity: 1; } }
    @keyframes blink { 0%, 92%, 100% { transform: scaleY(1); } 95% { transform: scaleY(.1); } }
    @keyframes talk { 0%, 100% { transform: scaleX(1); } 50% { transform: scaleX(.55); } }
  `;
  render() {
    return html`<svg class=${this.active ? "on" : ""} width=${this.size} height=${this.size} viewBox="0 0 24 24" fill="none"
        stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
      <g class="bot">
        <line x1="12" y1="3.6" x2="12" y2="6.4"/>
        <circle class="lamp" cx="12" cy="2.6" r="1.25" fill="currentColor" stroke="none"/>
        <rect x="4.6" y="6.6" width="14.8" height="11.2" rx="3.6"/>
        <line x1="2.6" y1="11" x2="2.6" y2="13.6"/><line x1="21.4" y1="11" x2="21.4" y2="13.6"/>
        <circle class="eye" cx="9.3" cy="11.6" r="1.25" fill="currentColor" stroke="none"/>
        <circle class="eye r" cx="14.7" cy="11.6" r="1.25" fill="currentColor" stroke="none"/>
        <line class="mouth" x1="10.2" y1="14.9" x2="13.8" y2="14.9"/>
        <path d="M8.6 17.8 L8 20.6 M15.4 17.8 L16 20.6" opacity=".55"/>
      </g></svg>`;
  }
}

// ------------------------------------------------------------------ ring meter
@safeElement("lm-ring")
export class Ring extends LitElement {
  @property({ type: Number }) value = 0;   // 0..1
  @property({ type: Number }) size = 20;
  @property() label = "";
  static styles = css`
    :host { display: inline-grid; place-items: center; }
    circle { transition: stroke-dashoffset .6s ease, stroke .3s; }
  `;
  render() {
    const v = Math.max(0, Math.min(1, this.value || 0));
    const r = 8, c = 2 * Math.PI * r;
    const col = v >= 0.9 ? "var(--lm-err, #c0433a)" : v >= 0.7 ? "var(--lm-warn, #b98112)" : "var(--lm-accent, #2d6a4f)";
    return html`<svg width=${this.size} height=${this.size} viewBox="0 0 20 20" role="img" aria-label=${this.label}>
      <circle cx="10" cy="10" r=${r} fill="none" stroke="var(--lm-line, #ddd)" stroke-width="2.6"/>
      <circle cx="10" cy="10" r=${r} fill="none" stroke=${col} stroke-width="2.6" stroke-linecap="round"
        stroke-dasharray=${c} stroke-dashoffset=${c * (1 - v)} transform="rotate(-90 10 10)"/></svg>`;
  }
}

// ------------------------------------------------------------------ popover menu
@safeElement("lm-menu")
export class Menu extends LitElement {
  @property({ type: Boolean, reflect: true }) open = false;
  @property() align: "left" | "right" = "left";
  @property() direction: "up" | "down" = "up";
  /** Rechtsklick: das Menü steht an dieser Stelle (Fensterkoordinaten) statt unter dem Auslöser. */
  @property({ attribute: false }) anchor: { x: number; y: number } | null = null;
  openAt(x: number, y: number) { this.anchor = { x, y }; this.open = true; }
  static styles = [base, css`
    :host { position: relative; display: inline-block; }
    .pop { position: fixed; left: 0; top: 0; visibility: hidden; z-index: 30; min-width: min(var(--menu-min-w, 240px), calc(100vw - 16px)); max-width: min(var(--menu-max-w, 360px), calc(100vw - 16px)); max-height: var(--menu-max-h, min(60vh, 520px)); overflow-y: auto;
      background: var(--lm-raise); border: 1px solid var(--lm-line); border-radius: 14px; box-shadow: 0 10px 40px rgba(0,0,0,.16);
      padding: 6px; animation: pop .16s ease backwards; }   /* nicht "both": ein nachwirkendes transform finge position: fixed (Untermenüs) ein */
    @keyframes pop { from { opacity: 0; transform: translateY(4px) scale(.98); } }
  `];
  private _doc = (e: Event) => { if (!e.composedPath().includes(this)) this.open = false; };
  /** Escape schließt das Menü (und gibt den Fokus zurück); Pfeil hoch/runter geht durch die Einträge. */
  private _esc = (e: KeyboardEvent) => {
    if (e.key !== "Escape" || !this.open) return;
    e.preventDefault();   // in einem Popup (natives <dialog>) schließt Escape sonst gleich das ganze Popup mit
    this.open = false;
    (this.querySelector(":scope > [slot=trigger]") as HTMLElement | null)?.focus();
  };
  private _key = (e: KeyboardEvent) => {
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    e.preventDefault();
    if (!this.open) {
      if (e.key === "ArrowDown") { this.open = true; this.updateComplete.then(() => menuItems(this)[0]?.focus()); }
      return;
    }
    stepFocus(menuItems(this), this, e.key === "ArrowDown" ? 1 : -1);
  };
  private _away = (e: Event) => { if (this.open && !e.composedPath().includes(this)) this.open = false; };
  private scrollRoot?: Node;
  connectedCallback() {
    super.connectedCallback();
    document.addEventListener("pointerdown", this._doc);
    document.addEventListener("keydown", this._esc);
    this.addEventListener("keydown", this._key);
    // Das Menü steht fest im Fenster: scrollt die Liste darunter oder ändert sich die Fenstergröße, geht es zu.
    this.scrollRoot = this.getRootNode();
    this.scrollRoot.addEventListener("scroll", this._away, true);
    window.addEventListener("resize", this._away);
  }
  disconnectedCallback() {
    super.disconnectedCallback();
    document.removeEventListener("pointerdown", this._doc);
    document.removeEventListener("keydown", this._esc);
    this.removeEventListener("keydown", this._key);
    this.scrollRoot?.removeEventListener("scroll", this._away, true);
    window.removeEventListener("resize", this._away);
  }
  updated(ch: Map<string, any>) {
    // ein geschlossenes Menü öffnet beim nächsten Mal ohne offenes Untermenü
    if (ch.has("open") && !this.open) { this.anchor = null; this.querySelectorAll("lm-submenu").forEach((s: any) => { s.open = false; }); }
    if (this.open) this.place(0);
  }

  /** Das Menü steht auf position: fixed (die scrollende Liste beschneidet es nicht): unter oder über dem Auslöser, je
   *  nachdem wo Platz ist (die gewünschte Richtung gilt, wenn sie reicht), seitlich im Fenster, sonst scrollt es.
   *  Läuft noch die Einblend-Animation (transform), ist das Menü kurz sein eigener Bezugsrahmen; ein späterer Durchlauf
   *  prüft deshalb, ob es wirklich dort steht. */
  private place(tries: number) {
    const pop = this.renderRoot.querySelector(".pop") as HTMLElement | null;
    if (!pop || !this.open) return;
    pop.style.left = "0px"; pop.style.top = "0px"; pop.style.maxHeight = "";
    const o = pop.getBoundingClientRect();       // Ursprung des Bezugsrahmens
    const w = pop.offsetWidth, natural = pop.offsetHeight;
    const a = this.anchor;
    const h = a ? { left: a.x, right: a.x, top: a.y, bottom: a.y } : this.getBoundingClientRect(), m = 8, gap = a ? 2 : this.direction === "up" ? 8 : 6;
    const below = innerHeight - m - h.bottom - gap, above = h.top - m - gap;
    let up = this.direction === "up";
    if (up ? above < natural && below > above : below < natural && above > below) up = !up;
    const room = Math.max(160, up ? above : below);
    const height = Math.min(natural, room);
    if (natural > room) pop.style.maxHeight = `${room}px`;
    const x = Math.max(m, Math.min(this.align === "right" && !a ? h.right - w : h.left, innerWidth - m - w));
    const y = Math.max(m, Math.min(up ? h.top - gap - height : h.bottom + gap, innerHeight - m - height));
    pop.style.left = `${Math.round(x - o.left)}px`; pop.style.top = `${Math.round(y - o.top)}px`;
    pop.style.visibility = "visible";
    if (tries < 8) setTimeout(() => {
      const r = pop.getBoundingClientRect();
      if (this.open && (Math.abs(r.left - x) > 1.5 || Math.abs(r.top - y) > 1.5)) this.place(tries + 1);
    }, 60);
  }
  render() {
    return html`<span @click=${() => (this.open = !this.open)}><slot name="trigger"></slot></span>
      ${this.open ? html`<div class="pop ${this.direction} ${this.align}" @click=${(e: Event) => {
        if ((e.target as HTMLElement).closest("[data-close]")) this.open = false; }}><slot></slot></div>` : nothing}`;
  }
}

/** Die Einträge eines Menüs für die Pfeiltasten: Knöpfe mit Klasse „mi“ und die Auslöser von Untermenüs. */
export function menuItems(root: Element): HTMLElement[] {
  const out: HTMLElement[] = [];
  for (const c of Array.from(root.children) as HTMLElement[]) {
    if (c.tagName === "LM-SUBMENU") { const tr = c.querySelector(":scope > [slot=trigger]") as HTMLElement | null; if (tr) out.push(tr); }
    else if (c.matches("button.mi:not([disabled]):not([slot])")) out.push(c);
  }
  return out;
}
/** Fokus um einen Eintrag weiter (dir 1) oder zurück (dir -1), am Ende von vorn. */
export function stepFocus(items: HTMLElement[], scope: Element, dir: 1 | -1) {
  if (!items.length) return;
  const active = (scope.getRootNode() as Document | ShadowRoot).activeElement;
  const i = items.findIndex(el => el === active || el.contains(active));
  items[i < 0 ? (dir > 0 ? 0 : items.length - 1) : (i + dir + items.length) % items.length].focus();
}

// ------------------------------------------------------------------ Untermenü in einem lm-menu
/** Ein Eintrag im Menü, der rechts (oder, wenn dort kein Platz ist, links) ein Untermenü aufklappt.
 *  Auslöser: <button slot="trigger" class="mi">; alles andere sind die Einträge des Untermenüs.
 *  Maus: Überfahren öffnet, Verlassen schließt kurz danach. Touch und Tastatur: Tippen/Enter öffnet, Pfeil rechts
 *  öffnet, Pfeil links und Escape schließen. Das Untermenü steht auf `position: fixed` und wird nicht vom
 *  scrollenden Menü beschnitten. */
@safeElement("lm-submenu")
export class Submenu extends LitElement {
  @property({ type: Boolean, reflect: true }) open = false;
  static styles = [base, css`
    :host { display: block; }
    .fly { position: fixed; left: 0; top: 0; z-index: 40; visibility: hidden; box-sizing: border-box; min-width: min(var(--sub-min-w, 220px), calc(100vw - 16px));
      max-width: min(var(--sub-max-w, 340px), calc(100vw - 16px)); overflow-y: auto; background: var(--lm-raise); border: 1px solid var(--lm-line);
      border-radius: 14px; box-shadow: 0 10px 40px rgba(0,0,0,.16); padding: 6px; animation: fly .12s ease both; }
    @keyframes fly { from { opacity: 0; } }
    @media (prefers-reduced-motion: reduce) { .fly { animation: none; } }
  `];
  private timer: any = null;
  private pointer = "mouse";
  private get trigger(): HTMLElement | null { return this.querySelector(":scope > [slot=trigger]"); }

  /** Nur ein Untermenü ist offen: Öffnet eins, gehen die Geschwister im selben Menü sofort zu (sonst stünden beim Wechsel
   *  von „In Projekt“ zu „In Sektion verschieben“ kurz beide übereinander). */
  private openNow() {
    clearTimeout(this.timer);
    this.parentElement?.querySelectorAll(":scope > lm-submenu").forEach((s: any) => { if (s !== this) s.shut(); });
    this.open = true;
  }
  /** Sofort zu, ohne Wartezeit. */
  shut() { clearTimeout(this.timer); this.open = false; }
  private closeSoon() { clearTimeout(this.timer); this.timer = setTimeout(() => (this.open = false), 180); }

  connectedCallback() {
    super.connectedCallback();
    this.addEventListener("pointerenter", this._enter);
    this.addEventListener("pointerleave", this._leave);
    this.addEventListener("pointerdown", this._down);
    this.addEventListener("keydown", this._key);
  }
  disconnectedCallback() {
    super.disconnectedCallback();
    clearTimeout(this.timer);
    this.removeEventListener("pointerenter", this._enter);
    this.removeEventListener("pointerleave", this._leave);
    this.removeEventListener("pointerdown", this._down);
    this.removeEventListener("keydown", this._key);
  }
  private _enter = (e: PointerEvent) => { if (e.pointerType === "mouse") this.openNow(); };
  private _leave = (e: PointerEvent) => { if (e.pointerType === "mouse") this.closeSoon(); };
  private _down = (e: PointerEvent) => { this.pointer = e.pointerType; };
  private _key = (e: KeyboardEvent) => {
    const onTrigger = e.composedPath()[0] === this.trigger;
    if (onTrigger && e.key === "ArrowRight") {
      e.preventDefault(); e.stopPropagation(); this.pointer = "key"; this.open = true;
      this.updateComplete.then(() => menuItems(this)[0]?.focus());
    } else if (!onTrigger && this.open && (e.key === "ArrowLeft" || e.key === "Escape")) {
      e.preventDefault(); e.stopPropagation(); this.open = false; this.trigger?.focus();
    } else if (!onTrigger && this.open && (e.key === "ArrowDown" || e.key === "ArrowUp")) {
      e.preventDefault(); e.stopPropagation(); stepFocus(menuItems(this), this, e.key === "ArrowDown" ? 1 : -1);
    }
  };
  private _click = (e: MouseEvent) => {
    // Maus: das Überfahren hat schon geöffnet, ein Klick lässt es offen. Tippen und Tastatur schalten um.
    const wasOpen = this.open;
    if (!wasOpen) this.openNow();
    else if (this.pointer !== "mouse") this.open = false;
    if (!wasOpen && e.detail === 0) this.updateComplete.then(() => menuItems(this)[0]?.focus());
  };

  updated(ch: Map<string, any>) {
    const tr = this.trigger;
    if (tr) { tr.setAttribute("aria-haspopup", "menu"); tr.setAttribute("aria-expanded", String(this.open)); }
    if (this.open) this.place(0);
  }

  /** Platz suchen und das Untermenü dorthin setzen. Läuft noch die Einblend-Animation des Menüs (transform), ist das Menü
   *  kurz der Bezugsrahmen; deshalb prüft ein späterer Durchlauf, ob das Untermenü wirklich dort steht. */
  private place(tries: number) {
    const fly = this.renderRoot.querySelector(".fly") as HTMLElement | null;
    if (!fly || !this.open) return;
    // Platz suchen: rechts neben der Zeile, sonst links, sonst am Rand; zu hoch → scrollen
    fly.style.left = "0px"; fly.style.top = "0px"; fly.style.maxHeight = "";
    const o = fly.getBoundingClientRect();         // Ursprung des Bezugsrahmens (Fenster, außer ein Vorfahr verschiebt ihn)
    const h = this.getBoundingClientRect(), m = 8, vw = innerWidth, vh = innerHeight;
    const roomRight = vw - m - h.right, roomLeft = h.left - m;
    let x = o.width <= roomRight + 6 ? h.right - 4 : o.width <= roomLeft + 6 ? h.left - o.width + 4 : roomRight >= roomLeft ? vw - m - o.width : m;
    x = Math.max(m, Math.min(x, vw - m - o.width));
    const height = Math.min(o.height, vh - 2 * m);
    if (o.height > vh - 2 * m) fly.style.maxHeight = `${vh - 2 * m}px`;
    const y = Math.max(m, Math.min(h.top - 7, vh - m - height));
    fly.style.left = `${Math.round(x - o.left)}px`; fly.style.top = `${Math.round(y - o.top)}px`;
    fly.style.visibility = "visible";
    if (tries < 8) setTimeout(() => {
      const r = fly.getBoundingClientRect();
      // auch dann neu, wenn beim Messen ein Vorfahr noch verschoben war (Einblenden): danach stünde es sonst daneben
      if (Math.abs(r.left - x) > 1.5 || Math.abs(r.top - y) > 1.5 || o.left !== 0 || o.top !== 0) this.place(tries + 1);
    }, 60);
  }
  render() {
    return html`<div @click=${this._click}><slot name="trigger"></slot></div>
      ${this.open ? html`<div class="fly" role="menu"><slot></slot></div>` : nothing}`;
  }
}

export const menuItemStyles = css`
  .mi { display: flex; align-items: center; gap: 10px; width: 100%; padding: 9px 10px; border: 0; background: none; border-radius: 9px;
    cursor: pointer; text-align: left; color: var(--lm-text); font-size: 14px; }
  .mi:hover, .mi[aria-expanded=true] { background: var(--lm-hover); }
  .mi:focus-visible { outline: 2px solid var(--lm-accent); outline-offset: -2px; }
  .mi .sub { font-size: 12px; color: var(--lm-muted); }
  .mi.sel { background: var(--lm-accent-soft); }
  .mh { font-size: 11.5px; text-transform: uppercase; letter-spacing: .05em; color: var(--lm-faint); padding: 8px 10px 4px; }
  .msep { height: 1px; background: var(--lm-line); margin: 6px 4px; }
`;

// ------------------------------------------------------------------ voice recorder (16 kHz mono WAV)
/** Aufnahme (Float-Blöcke in der Abtastrate des Geräts) als WAV mit 16 kHz mono – so erwartet es die Spracherkennung. */
export function encodeWav(chunks: Float32Array[], rate: number): Blob {
  const t0 = performance.now();
  const wav = wavBlob(toPcm16k(chunks, rate));
  encodeMs.set(wav, performance.now() - t0);
  return wav;
}

/** Wie `encodeWav`, aber für ein Diktat: Stille am Anfang und Ende abgeschnitten und lange Aufnahmen in Stücken von
 *  höchstens 4 Minuten (Home Assistant nimmt höchstens 16 MB je Anfrage an – vorher endete ein Diktat ab etwa
 *  8,5 Minuten mit „HTTP 413“). */
export function encodeWavParts(chunks: Float32Array[], rate: number): Blob[] {
  const t0 = performance.now();
  const parts = splitPcm(trimSilence(toPcm16k(chunks, rate))).map(wavBlob);
  const ms = performance.now() - t0;
  for (const p of parts) encodeMs.set(p, ms);
  return parts;
}

export class VoiceRecorder {
  private ctx?: AudioContext; private src?: MediaStreamAudioSourceNode; private proc?: ScriptProcessorNode;
  private stream?: MediaStream; private chunks: Float32Array[] = []; private rate = 48000;
  level = 0;
  static supported() { return !!(typeof navigator.mediaDevices?.getUserMedia === "function" && (window.AudioContext || (window as any).webkitAudioContext)); }
  async start() {
    this.stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, channelCount: 1 } });
    const AC = window.AudioContext || (window as any).webkitAudioContext;
    this.ctx = new AC();
    this.rate = this.ctx.sampleRate;
    this.src = this.ctx.createMediaStreamSource(this.stream);
    this.proc = this.ctx.createScriptProcessor(4096, 1, 1);
    this.proc.onaudioprocess = (e) => {
      const d = e.inputBuffer.getChannelData(0);
      this.chunks.push(new Float32Array(d));
      let s = 0; for (let i = 0; i < d.length; i += 16) s += d[i] * d[i];
      this.level = Math.min(1, Math.sqrt(s / (d.length / 16)) * 4);
    };
    this.src.connect(this.proc); this.proc.connect(this.ctx.destination);
  }
  /** Aufnahme beenden: WAV-Stücke von höchstens 4 Minuten (meist genau eines). */
  async stop(): Promise<Blob[]> {
    this.proc?.disconnect(); this.src?.disconnect();
    this.stream?.getTracks().forEach(t => t.stop());
    await this.ctx?.close();
    const parts = encodeWavParts(this.chunks, this.rate);
    this.chunks = [];
    return parts;
  }
  cancel() { this.proc?.disconnect(); this.src?.disconnect(); this.stream?.getTracks().forEach(t => t.stop()); this.ctx?.close(); this.chunks = []; }
}

// ------------------------------------------------------------------ confirm dialog
// Kleine Rückfragen sind native <dialog>-Modals im Top-Layer: Sie liegen damit auch über einem offenen Popup
// (Einstellungen, Admin, Suche), sind dort klickbar und Escape schließt nur sie.

/** Hülle für kleine Rückfragen: das <dialog> ist so groß wie der Kasten darin, ein Klick daneben trifft den Hintergrund. */
export const modalBoxCss = css`
  dialog.mbox { padding: 0; border: 0; background: transparent; color: var(--lm-text); overflow: visible;
    max-width: calc(100vw - 32px); max-height: calc(100dvh - 32px); }
  dialog.mbox[open] { animation: fadeIn .15s; }
  dialog.mbox::backdrop { background: rgba(0,0,0,.35); }`;

export function confirmDialog(text: string, okLabel = t("Löschen"), cancelLabel = t("Abbrechen")): Promise<boolean> {
  return new Promise(resolve => {
    const el = document.createElement("lm-confirm") as Confirm;
    el.text = text; el.ok = okLabel; el.cancel = cancelLabel; el.dark = !!store.data?.__dark;
    el.addEventListener("done", (e: any) => { resolve(e.detail); el.remove(); });
    document.body.appendChild(el);
  });
}

@safeElement("lm-confirm")
export class Confirm extends LitElement {
  @property() text = ""; @property() ok = "OK"; @property() cancel = ""; @property({ type: Boolean, reflect: true }) dark = false;
  private finished = false;
  private reg: OverlayHandle | null = null;
  private stay = new StayModal(this);
  connectedCallback() { super.connectedCallback(); this.reg = addOverlay(() => this.done(false)); }  // Adresswechsel = Abbrechen
  disconnectedCallback() { super.disconnectedCallback(); this.reg?.remove(); this.reg = null; }
  static styles = [tokens, base, modalBoxCss, css`
    .box { max-height: calc(100dvh - 32px); overflow-y: auto; background: var(--lm-panel); color: var(--lm-text); border-radius: 16px; padding: 20px; width: min(420px, calc(100vw - 32px));
      box-sizing: border-box; box-shadow: 0 20px 60px rgba(0,0,0,.3); }
    .box p { margin: 0 0 18px; line-height: 1.5; white-space: pre-line; }  /* mehrere Folgen: je Zeile eine */
  `];
  private done(v: boolean) {
    if (this.finished) return;
    this.finished = true;
    this.reg?.remove(); this.reg = null;
    this.renderRoot.querySelector("dialog")?.close();
    this.dispatchEvent(new CustomEvent("done", { detail: v }));
  }
  firstUpdated() { showModal(this.renderRoot.querySelector("dialog")); }
  render() {
    // Escape (cancel) und ein Schließen durch den Browser zählen als „Abbrechen“; der Fokus startet auf „Abbrechen“.
    return html`<dialog class="mbox" aria-label=${this.text} @cancel=${(e: Event) => { e.preventDefault(); this.done(false); }}
      @close=${() => this.done(false)} @click=${(e: Event) => e.target === e.currentTarget && this.done(false)}>
      <div class="box"><p>${this.text}</p><div class="row" style="justify-content:flex-end;flex-wrap:wrap">
        <button class="btn" @click=${() => this.done(false)}>${this.cancel || t("Abbrechen")}</button>
        <button class="btn primary" @click=${() => this.done(true)}>${t(this.ok)}</button></div></div></dialog>`;
  }
}

export { state };

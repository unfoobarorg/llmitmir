// Home (new chat/code session), chat list, projects and project detail.
import { LitElement, css, html, nothing } from "lit";
import { property, state } from "lit/decorators.js";
import { StoreElement, base, icon, fmtTime, fmtNum, daysText, confirmDialog, safeElement } from "./ui";
import { store, navigate, isSimple, codeVisible } from "./api";
import "./envpick";
import { t } from "./i18n";
import { UploadTask } from "./uploadtask";
import "./uploadui";
import { draftNew, draftProject, type SendDetail } from "./composer";
import { explainer, explainerCss } from "./simple";
import "./inbox";
import { openFileViewer } from "./viewer";
import { ObjectSaver } from "./objsave";
import { colorDot, isColor } from "./colors";
import { bgAttrs } from "./backgrounds";
import { bgCss } from "./bgstyle";
import { imageUrl } from "./bgimages";
import { klasseLabel } from "./datenklasse";
import { klassenKurz, klassenSperre } from "./chatklasse";
import { genehmigtInzwischen } from "./klassenantrag";
import { envLabel, inModeItems, isCodeKind, sideMode } from "./codemode";
import { introSeen, needsIntro, placeOf } from "./codeintro";
import "./codeintroview";
import { cut, instructionsPreview, projectChats, recentFiles, settingsSummary, type ProjectTab } from "./projectview";
import { FIXED_GROUPS, instructionsDialog, settingsDialog, type ProjectCtl } from "./projectsettings";

export async function startChat(d: SendDetail) {
  const kind = d.mode === "code" ? "code" : "chat";
  let chat: any;
  try {
    chat = await store.api.ws("chat/create", { kind, project_id: d.project_id, model: d.model, ...(d.skills?.length ? { skills: d.skills } : {}), ...(d.skills_off?.length ? { skills_off: d.skills_off } : {}),
      ...(kind === "chat" ? { tools: d.tools } : d.env ? { env: d.env, ...(d.env_extra?.length ? { env_extra: d.env_extra } : {}) } : {}) });
    if (d.automode) await store.api.ws("chat/automode", { chat_id: chat.id, on: true, confirmed: true });  // vorher bestätigt (Moduswahl)
  } catch (err) {   // sonst bliebe das Eingabefeld beim Hochladen stehen; der Fehler steht dann dort
    d.upload?.finish(err);
    if (d.upload?.shown) return;
    throw err;
  }
  let names: string[] = [];
  try {
    if (d.files.length) names = (await store.api.upload("chat", chat.id, d.files, d.upload)).files.map((f: any) => f.name);
    d.upload?.finish();
  } catch (err) {
    // Fehler und Abbruch zeigt das Eingabefeld; den leeren Chat gibt es nicht weiter
    d.upload?.finish(err);
    store.api.ws("chat/delete", { chat_id: chat.id }).catch(() => undefined);
    if (d.upload?.shown) return;
    throw err;
  }
  store.chats.set(chat.id, { ...chat, messages: [], progress: [], usage: {} });
  navigate(`/chat/${chat.id}`);
  await store.api.ws("chat/send", { chat_id: chat.id, text: d.text || "(siehe Anhang)", attachments: names, model: d.model });  // i18n-ok: Kennung, wird nie angezeigt
}

function greeting() {
  const h = new Date().getHours();
  return h < 5 ? t("Gute Nacht") : h < 11 ? t("Guten Morgen") : h < 18 ? t("Guten Tag") : t("Guten Abend");
}

@safeElement("lm-home")
export class Home extends StoreElement {
  @property() initialMode: "chat" | "code" = "chat";
  @property() projectId: string | null = null;
  @state() private mode: "chat" | "code" = "chat";
  /** Code: gewählter Ordner der neuen Session (ohne Wahl der Standard-Ordner des Projekts, sonst der Arbeitsbereich). */
  @state() private env: any = null;
  @state() private model = "";
  @state() private busy = false;
  @state() private auto = false;  // Auto-Modus für den neuen Chat (Moduswahl in der Eingabeleiste)
  @state() private intro = false;  // Einführung in Code offen (codeintroview.ts)
  private introAsked = false;      // je Startseite nur einmal von selbst
  private manual = false;  // the person picked a model here; until then the default follows load and new releases
  static styles = [base, css`
    :host { display: block; height: 100%; overflow-y: auto; }
    .wrap { min-height: 100%; display: flex; flex-direction: column; justify-content: center; max-width: 760px; margin: 0 auto; padding: 24px 20px 12vh; }
    h1 { font-family: var(--lm-head); font-weight: 600; font-size: clamp(26px, 4vw, 38px); text-align: center; margin: 0 0 26px;
      display: flex; align-items: center; justify-content: center; gap: 14px; letter-spacing: -.015em; animation: fadeIn .5s; }
    .sugg { display: flex; flex-wrap: wrap; gap: 8px; justify-content: center; margin-top: 16px; }
    .sugg button { border: 1px solid var(--lm-line); background: transparent; border-radius: 999px; padding: 7px 13px; font-size: 13.5px;
      color: var(--lm-muted); cursor: pointer; display: inline-flex; gap: 6px; align-items: center; transition: all .15s; }
    .sugg button:hover { background: var(--lm-panel); color: var(--lm-text); border-color: color-mix(in srgb, var(--lm-accent) 40%, var(--lm-line)); }
    .sugg button.talk { color: var(--lm-accent); border-color: color-mix(in srgb, var(--lm-accent) 45%, var(--lm-line)); font-weight: 560; }
    .info { margin-top: 26px; font-size: 12.5px; color: var(--lm-faint); text-align: center; }
    .info .again { border: 0; background: none; padding: 0; font: inherit; color: var(--lm-muted); text-decoration: underline;
      text-underline-offset: 2px; cursor: pointer; }
    .info .again:hover { color: var(--lm-code); }
    /* Code: erst der Ort, dann die Aufgabe – die Ortszeile sitzt als Kopf direkt auf dem Eingabefeld */
    h1.code { font-size: clamp(24px, 3.4vw, 32px); }
    h1.code .ic { color: var(--lm-code); display: inline-flex; }
    .step { display: flex; align-items: center; gap: 8px; margin: 0 4px 8px; font-size: 13px; color: var(--lm-muted); }
    .step b { font-family: var(--lm-mono); font-weight: 500; font-size: 12px; color: var(--lm-code); }
    .place { display: flex; align-items: center; gap: 12px; width: 100%; box-sizing: border-box; margin: 0 0 20px; padding: 12px 16px;
      border: 1px solid var(--lm-line); border-radius: 12px; background: var(--lm-panel);
      color: var(--lm-text); font: inherit; text-align: left; cursor: pointer; transition: border-color .15s, background-color .15s; }
    .place:hover { border-color: color-mix(in srgb, var(--lm-code) 50%, var(--lm-line)); }
    .place:focus-visible { outline: 2px solid var(--lm-code); outline-offset: 2px; }
    .place .ic { color: var(--lm-muted); display: inline-flex; flex: none; }
    .place .where { flex: 1; min-width: 0; display: flex; align-items: baseline; gap: 8px; flex-wrap: wrap; }
    .place .nm { font-weight: 500; }
    .place .mono { font-family: var(--lm-mono); font-size: 13px; color: var(--lm-muted); overflow-wrap: anywhere; }
    .place .br { display: inline-flex; align-items: center; gap: 3px; font-family: var(--lm-mono); font-size: 12.5px; color: var(--lm-muted); }
    .place .chg { flex: none; font-size: 13px; color: var(--lm-muted); }
    .place:hover .chg { color: var(--lm-code); }
    .nokey { margin-bottom: 16px; }
  `];
  connectedCallback() { super.connectedCallback(); this.mode = this.initialMode; this.pickModel(); }
  updated(ch: Map<string, any>) { if (ch.has("initialMode")) { this.mode = this.initialMode; this.manual = false; this.pickModel(); } }
  willUpdate() {
    if (!this.manual) this.pickModel();
    // Einführung beim ersten Öffnen von Code – nur für Neue (codeintro.ts)
    if (!this.introAsked && store.data && this.mode === "code" && !isSimple()) {
      this.introAsked = true;
      const codeSessions = (store.data.chats || []).filter((c: any) => isCodeKind(c.kind)).length;
      if (needsIntro(introSeen(store.data.user?.id || ""), codeSessions)) this.intro = true;
    }
  }
  private composer(): any { return this.renderRoot.querySelector("lm-composer"); }
  /** Ortszeile über dem Eingabefeld (Code): Art, Ort und Branch der neuen Session; Klick öffnet die Ordnerwahl. */
  private placeRow(env: any) {
    const cred = (store.data?.credentials || []).find((c: any) => c.id === env?.zugang);
    const p = placeOf(env, cred?.name || "");
    const ic = p.art === "gitlab" ? "gitlab" : p.art === "nextcloud" ? "cloud" : "folder";
    return html`<div class="step"><b>1</b>${t("Ort")}</div>
      <button class="place" title=${t("Ort wählen")} @click=${() => this.composer()?.pickEnv()}>
        <span class="ic">${icon(ic, 20)}</span>
        <span class="where">${p.art === "arbeitsbereich"
          ? html`<span class="nm">${t("Arbeitsbereich")}</span><span class="mono">${t("Dateien bleiben in der Session")}</span>`
          : html`<span class="nm">${p.name}</span><span class="mono">${p.path}</span>
            ${p.branch ? html`<span class="br">${icon("branch", 14)}${p.branch}</span>` : nothing}`}</span>
        <span class="chg">${t("Ändern")}</span></button>
      <div class="step"><b>2</b>${t("Aufgabe")}</div>`;
  }
  private pickModel() {
    const d = store.data?.defaults || {};
    const p = (store.data?.projects || []).find((x: any) => x.id === this.projectId);
    this.model = (this.mode === "chat" ? p?.model_chat || d.chat : p?.model_agent || d.agent) || "";
  }
  private async send(e: CustomEvent<SendDetail>) {
    if (this.busy) return;
    this.busy = true;
    try { await startChat(e.detail); } catch (err: any) { store.notify(String(err.message || err)); }
    this.busy = false;
  }
  private fill(text: string, mode: "chat" | "code") {
    this.mode = mode; this.manual = false; this.pickModel();
    const c = this.renderRoot.querySelector("lm-composer") as any;
    c?.setText(text); c?.focus();
  }
  render() {
    const d = store.data;
    const name = (d?.user?.name || "").split(" ")[0];
    const u = d?.usage;
    const simple = isSimple();
    const mode = simple ? "chat" : this.mode;
    const env = this.env || (store.data?.projects || []).find((x: any) => x.id === this.projectId)?.code_env || null;
    return html`<div class="wrap">
      ${u && !u.has_key ? html`<div class="card nokey row">${icon("key")}<div class="grow">${d.key_mode === "per_user_own"
        ? t("Trag zuerst deinen API-Schlüssel ein.") : `${t("Es ist noch kein API-Schlüssel hinterlegt.")} ${d.user.is_admin ? t("Lege ihn unter Admin fest.") : t("Bitte den Admin, einen einzutragen.")}`}</div>
        <button class="btn" @click=${() => navigate(d.key_mode === "per_user_own" ? "/settings/keys" : "/admin/providers")}>${t("Öffnen")}</button></div>` : nothing}
      <lm-inbox></lm-inbox>
      ${mode === "code" ? html`<h1 class="code"><span class="ic">${icon("code", 30)}</span>${t("Woran arbeiten wir?")}</h1>${this.placeRow(env)}`
        : html`<h1><lm-spark size="34" .active=${false}></lm-spark>${greeting()}${name ? `, ${name}` : ""}</h1>`}
      <lm-composer big ?showProject=${!simple} .simple=${simple} .mode=${mode} .model=${this.model} .projectId=${this.projectId} .busy=${this.busy}
        .lockText=${klassenSperre({ project_id: this.projectId, env })} .lockShort=${klassenKurz({ project_id: this.projectId, env })}
        .automode=${!simple && store.data?.automode_allowed ? (this.auto ? "auto" : "ask") : ""} @automode=${(e: CustomEvent) => (this.auto = e.detail)}
        .env=${env}
        .draftKey=${this.projectId ? draftProject(this.projectId) : draftNew}
        placeholder=${mode === "code" ? t("Was soll ich erledigen?") : t("Wie kann ich helfen?")}
        @env=${(e: CustomEvent) => { this.env = e.detail; }} @model=${(e: CustomEvent) => { this.model = e.detail; this.manual = true; }}
        @project=${(e: CustomEvent) => { this.projectId = e.detail; this.manual = false; this.pickModel(); }} @send=${this.send}></lm-composer>
      <div class="sugg">
        ${mode === "chat" ? html`<button class="talk" @click=${() => navigate("/voice")}>${icon("voice", 16)} ${t("Gespräch beginnen")}</button>` : nothing}
        ${simple ? html`
          <button @click=${() => this.fill(t("Erkläre mir einfach und verständlich: "), "chat")}>${icon("sparkle", 16)} ${t("Etwas erklären lassen")}</button>
          <button @click=${() => this.fill(t("Verbessere diesen Text, freundlich und gut verständlich:\n\n"), "chat")}>${icon("edit", 16)} ${t("Text verbessern")}</button>
          <button @click=${() => this.fill(t("Suche im Internet nach "), "chat")}>${icon("web", 16)} ${t("Im Internet suchen")}</button>
          <button @click=${() => this.fill(t("Wie ist es gerade zu Hause? Ist alles in Ordnung?"), "chat")}>${icon("home", 16)} ${t("Alles ok zu Hause?")}</button>
          <button @click=${() => this.fill(t("Erinnere mich jeden Tag um 8 Uhr an "), "chat")}>${icon("task", 16)} ${t("Regelmäßig erinnern")}</button>
          <button @click=${() => this.fill(t("Was kannst du alles für mich tun? Erkläre es mir einfach, mit ein paar Beispielen."), "chat")}>${icon("info", 16)} ${t("Was kannst du?")}</button>`
        : this.mode === "chat" ? html`
          <button @click=${() => this.fill(t("Erkläre mir verständlich: "), "chat")}>${icon("sparkle", 16)} ${t("Erklären")}</button>
          <button @click=${() => this.fill(t("Formuliere diese E-Mail freundlich und knapp um:\n\n"), "chat")}>${icon("edit", 16)} ${t("Text überarbeiten")}</button>
          <button @click=${() => this.fill(t("Suche im Web nach "), "chat")}>${icon("web", 16)} ${t("Im Web suchen")}</button>`
        : html`
          <button @click=${() => this.fill(t("Lege in diesem Ordner eine sinnvolle Projektstruktur nach ADR-Schema an: Unterordner, Markdown-Dateien und eine CLAUDE.md als Index."), "code")}>${icon("folder", 16)} ${t("Struktur anlegen")}</button>
          <button @click=${() => this.fill(t("Lies die CLAUDE.md und die Notizen in diesem Ordner und fasse den Stand kurz zusammen: was erledigt ist, was offen ist."), "code")}>${icon("list", 16)} ${t("Stand zusammenfassen")}</button>
          <button @click=${() => this.fill(t("Recherchiere zu … und schreibe eine kurze Zusammenfassung mit Quellen in eine Datei."), "code")}>${icon("search", 16)} ${t("Recherche")}</button>`}
      </div>
      <div class="info">${simple ? t("KI kann Fehler machen – Wichtiges bitte prüfen. Antworten können je nach Auslastung etwas dauern.")
        : `${d?.provider?.name || ""} · ${t("Open-Weight-Modelle – Antworten können je nach Auslastung dauern.")}`}
        ${mode === "code" ? html` · <button class="again" @click=${() => { this.intro = true; }}>${t("Einführung in Code")}</button>` : nothing}</div>
      ${mode === "code" ? html`<lm-code-intro .open=${this.intro} @close=${() => { this.intro = false; }}
        @place=${(e: CustomEvent) => this.updateComplete.then(() => this.composer()?.pickEnv(e.detail))}></lm-code-intro>` : nothing}
    </div>`;
  }
}

// Die frühere Seite „Chats“ (Liste und Suche) ist jetzt die globale Suche: search.ts

// ---------------------------------------------------------------- projects
@safeElement("lm-projects")
export class Projects extends StoreElement {
  static styles = [base, explainerCss, bgCss, css`:host { display: block; height: 100%; overflow-y: auto; }
    .pc { padding: 16px; min-height: 120px; display: grid; align-content: start; gap: 6px; }
    .pc b { font-size: 15px; }
    .item.pc.new { display: flex; flex-direction: row; align-items: center; justify-content: center; gap: 8px; border-style: dashed; color: var(--lm-muted); }`];
  private create() { navigate("/project/new"); }
  render() {
    const ps = inModeItems(store.data?.projects, codeVisible() ? sideMode(store.data?.user?.id || "") : "chat");   // nur Projekte des Modus
    const count = (id: string) => (store.data?.chats || []).filter((c: any) => c.project_id === id && !c.parent_id).length;
    return html`<div class="page"><div class="row"><h1 class="grow">${t("Projekte")}</h1>
      <button class="btn primary" @click=${this.create}>${icon("plus", 18)} ${t("Neues Projekt")}</button></div>
      ${isSimple() ? explainer("projects", !ps.length)
        : html`<p class="hint">${t("Projekte bündeln Anweisungen, Dateien, Zugänge und Skills. Chats und Code-Sessions darin starten mit diesem Kontext.")}</p>`}
      <div class="grid">${ps.map((p: any) => { const bg = isSimple() ? { cls: "", style: "" } : bgAttrs(p, imageUrl);
        return html`<div class="item pc ${bg.cls}" style=${bg.style} @click=${() => navigate(`/project/${p.id}`)}>
        <div class="row">${icon("project")}<b class="grow ellipsis">${p.name}</b>${colorDot(p.color, 10)}</div>
        <div class="hint" style="display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden">${p.description || (p.instructions || "").slice(0, 160) || t("Noch keine Anweisungen.")}</div>
        <div class="row" style="margin-top:auto"><span class="chip">${t("{n} Chats", { n: count(p.id) })}</span>
          ${p.auto ? html`<span class="chip" title=${t("Von LLMitMir angelegt – neue Gespräche landen hier von selbst")}>${icon("sparkle", 13)} ${t("automatisch")}</span>` : nothing}
          ${Number(p.retention_days) > 0 ? html`<span class="chip" title=${t("Chats und Code-Sessions dieses Projekts werden danach gelöscht")}>${icon("hourglass", 13)} ${daysText(p.retention_days)}</span>` : nothing}${(p.credentials || []).length ? html`<span class="chip">${icon("key", 13)} ${(p.credentials || []).length}</span>` : nothing}
          ${(p.skills || []).length ? html`<span class="chip">${icon("skill", 13)} ${(p.skills || []).length}</span>` : nothing}</div></div>`; })}
        <div class="item pc new" @click=${this.create}>${icon("plus")} ${t("Neues Projekt")}</div></div></div>`;
  }
}

/** Projektansicht nach dem Vorbild der Claude-Projektseite: links das Eingabefeld und die Chats des Projekts, rechts
 *  drei kurze Karten – Anweisungen (Vorschau), Dateien (die letzten) und was an den Einstellungen besonders ist.
 *  Alles Seltene steht im Dialog „Projekt-Einstellungen“ (projectsettings.ts). */
@safeElement("lm-project")
export class ProjectPage extends StoreElement {
  @property() projectId = "";
  @state() private draft: any = null;
  @state() private files: any[] = [];
  /** Upload von Projektdateien: Fortschritt, Abbrechen und Fehler stehen in der Karte „Dateien“. */
  @state() private upTask: UploadTask | null = null;
  @state() private dirty = false;
  /** Offener Bereich des Dialogs „Projekt-Einstellungen“; null: zu. */
  @state() private setTab: ProjectTab | null = null;
  @state() private instrOpen = false;
  @state() private allChats = false;
  @state() private allFiles = false;
  static styles = [base, css`:host { display: block; height: 100%; overflow-y: auto; container-type: inline-size; }
    .page { max-width: 1120px; }
    /* Kopf: Name und Kurzbeschreibung sehen aus wie Text und werden erst beim Zeigen und Bearbeiten zum Feld */
    .ph { display: flex; align-items: flex-start; gap: 8px; margin-bottom: 24px; }
    .ph > .iconbtn { margin-top: 4px; }
    .names { flex: 1; min-width: 0; display: grid; gap: 2px; padding-left: 12px; border-left: 4px solid var(--pc, var(--lm-line)); }
    .names input { border-color: transparent; background: transparent; padding: 4px 8px; margin-left: -8px; width: calc(100% + 8px); }
    .names input:hover { border-color: var(--lm-line); }
    .names input:focus { border-color: var(--lm-accent); background: var(--lm-panel); }
    .names .title { font-family: var(--lm-head); font-weight: 650; font-size: 28px; letter-spacing: -.02em; line-height: 1.2; }
    .names .desc { font-size: 14px; color: var(--lm-muted); }
    .names .desc::placeholder { color: var(--lm-faint); }
    .note { display: flex; gap: 8px; align-items: flex-start; margin: -12px 0 24px; padding: 12px 16px; border-radius: 12px; background: var(--lm-hover);
      font-size: 13px; color: var(--lm-muted); line-height: 1.45; }
    .note .i { color: var(--lm-faint); margin-top: 1px; }
    /* Breit: links Eingabe und Chats, rechts die Karten. Schmal: Eingabe, Karten, Chats untereinander */
    .cols { display: grid; grid-template-columns: minmax(0, 1fr) 320px; grid-template-rows: auto 1fr;
      grid-template-areas: "comp side" "chats side"; column-gap: 32px; row-gap: 28px; align-items: start; }
    .comp { grid-area: comp; min-width: 0; } .chats { grid-area: chats; min-width: 0; } .side { grid-area: side; min-width: 0; display: grid; gap: 12px; }
    @container (max-width: 820px) {
      .cols { grid-template-columns: minmax(0, 1fr); grid-template-rows: none; grid-template-areas: "comp" "side" "chats"; row-gap: 24px; }
      .side { grid-template-columns: repeat(auto-fit, minmax(min(260px, 100%), 1fr)); align-items: start; }
      .names .title { font-size: 24px; }
    }
    @container (max-width: 520px) { .page { padding: 16px 12px 64px; } .ph { margin-bottom: 16px; } }
    .sh { display: flex; align-items: baseline; gap: 8px; margin: 0 4px 8px; }
    .sh h2 { margin: 0; font-size: 15px; font-weight: 600; }
    .n { font-size: 12.5px; color: var(--lm-faint); font-variant-numeric: tabular-nums; }
    .rows { display: grid; gap: 2px; }
    .crow { display: flex; align-items: center; gap: 10px; min-height: 44px; padding: 8px 12px; border: 0; border-radius: 10px; background: transparent;
      text-align: left; cursor: pointer; transition: background .15s; min-width: 0; }
    .crow:hover { background: var(--lm-hover); }
    .crow:focus-visible, .lnk:focus-visible, .prev:focus-visible, .srow:focus-visible { outline: 2px solid var(--lm-accent); outline-offset: -2px; }
    .crow .i { color: var(--lm-muted); }
    .crow .tm { flex: none; font-size: 12.5px; color: var(--lm-faint); font-variant-numeric: tabular-nums; }
    .crow .pin { color: var(--lm-faint); }
    .empty { padding: 24px 16px; border: 1px dashed var(--lm-line); border-radius: 12px; text-align: center; font-size: 13px; color: var(--lm-muted); }
    .lnk { display: inline-flex; align-items: center; gap: 4px; border: 0; background: none; padding: 4px 8px; margin: 4px 4px 0; border-radius: 8px;
      color: var(--lm-muted); font-size: 13px; cursor: pointer; transition: background .15s, color .15s; }
    .lnk:hover { background: var(--lm-hover); color: var(--lm-text); }
    /* Karten rechts */
    .pc { padding: 16px; border-radius: 14px; }
    .ch { display: flex; align-items: center; gap: 8px; margin: -4px -8px 8px 0; min-height: 32px; }
    .ch h3 { margin: 0; font-size: 14px; font-weight: 600; }
    .iconbtn.sm { width: 32px; height: 32px; border-radius: 8px; }
    .prev { width: 100%; border: 0; background: none; padding: 0; text-align: left; cursor: pointer; color: var(--lm-muted);
      font-size: 13px; line-height: 1.5; white-space: pre-line; overflow-wrap: anywhere; display: -webkit-box; -webkit-line-clamp: 6; -webkit-box-orient: vertical; overflow: hidden; }
    .prev:hover { color: var(--lm-text); }
    .ph0 { font-size: 13px; color: var(--lm-muted); line-height: 1.45; margin: 0 0 12px; }
    .frow { display: flex; align-items: center; gap: 8px; min-height: 36px; margin: 0 -8px; padding: 0 0 0 8px; border-radius: 8px; transition: background .15s; }
    .frow:hover, .frow:focus-within { background: var(--lm-hover); }
    .frow > .i { color: var(--lm-muted); }
    .frow .nm { flex: 1; min-width: 0; border: 0; background: none; padding: 8px 0; text-align: left; font-size: 13px; cursor: pointer; }
    .frow .sz { flex: none; font-size: 12px; color: var(--lm-faint); font-variant-numeric: tabular-nums; }
    .frow .act { display: flex; opacity: 0; transition: opacity .15s; }
    .frow:hover .act, .frow:focus-within .act { opacity: 1; }
    @media (hover: none) { .frow .act { opacity: 1; } }
    .frow .act .iconbtn { width: 32px; height: 32px; border-radius: 8px; }
    .srow { display: flex; align-items: center; gap: 8px; min-height: 32px; margin: 0 -8px; padding: 4px 8px; width: calc(100% + 16px);
      border: 0; border-radius: 8px; background: none; text-align: left; font-size: 13px; cursor: pointer; transition: background .15s; }
    .srow:hover { background: var(--lm-hover); }
    .srow .i { color: var(--lm-muted); }
    .srow.warn, .srow.warn .i { color: var(--lm-warn); }
    .card .lnk { margin: 8px 0 0 -8px; }
    /* Neues Projekt */
    .newp { display: grid; gap: 16px; max-width: 760px; }
    .newp .acts { display: flex; justify-content: flex-end; gap: 8px; }
    @media (prefers-reduced-motion: reduce) { * { transition: none !important; } }`];
  /** Auto-Save für ein vorhandenes Projekt (objsave.ts); ein neues legt erst „Projekt anlegen“ an. */
  private os = new ObjectSaver(this, {
    get: () => this.draft, put: (d) => { this.draft = d; },
    save: (d, o) => store.api.ws("project/save", { project: d, ...o }),
    reload: () => { void store.load().then(() => this.reload()); },
    label: () => this.draft?.name || t("Projekt"),
    validate: (d) => (String(d.name || "").trim() ? null : t("Bitte gib dem Projekt einen Namen.")),
  });
  /** Steuerung für den Einstellungs-Dialog; ändert denselben Entwurf wie die Seite. */
  private ctl: ProjectCtl = {
    set: (k, v) => this.set(k, v), toggle: (k, id) => this.toggle(k, id),
    remove: () => void this.deleteProject(), pick: (tab) => { this.setTab = tab; },
  };
  disconnectedCallback() { super.disconnectedCallback(); this.os.dispose(); }
  willUpdate(ch: Map<string, any>) {
    // anderes Projekt: Dialoge zu, Listen wieder gekürzt
    if (ch.has("projectId")) { this.setTab = null; this.instrOpen = false; this.allChats = false; this.allFiles = false; }
  }
  updated(ch: Map<string, any>) {
    if (ch.has("projectId")) void this.os.switching().then(() => this.reload());
    else if (!this.os.saver.dirtyKeys.length && genehmigtInzwischen("projekt", this.draft)) void this.reload();
  }
  private async reload() {
    if (this.projectId === "new") {
      this.draft = { name: "", description: "", instructions: "", credentials: [], skills: [],
        mode: codeVisible() ? sideMode(store.data?.user?.id || "") : "chat",   // neue Projekte gehören zum gewählten Modus
        retention_days: store.data?.retention?.default ?? 0 }; this.dirty = false; this.files = [];
      this.updateComplete.then(() => (this.renderRoot.querySelector("input.title") as HTMLInputElement | null)?.focus());
      return;
    }
    const p = (store.data?.projects || []).find((x: any) => x.id === this.projectId);
    this.draft = p ? JSON.parse(JSON.stringify(p)) : null; this.dirty = false;
    if (p) this.files = await store.api.ws("files", { scope: "project", owner: p.id });
  }
  private set(k: string, v: any) {
    if (this.draft?.id) { this.os.set(k, v); return; }
    this.draft = { ...this.draft, [k]: v }; this.dirty = true;
  }
  private toggle(k: string, id: string) {
    const s = new Set(this.draft[k] || []); s.has(id) ? s.delete(id) : s.add(id); this.set(k, [...s]);
  }
  private async save() {
    if (!String(this.draft.name || "").trim()) { store.notify(t("Bitte gib dem Projekt einen Namen.")); return; }
    try {
      const r = await store.api.ws("project/save", { project: this.draft }); this.dirty = false; store.notify(t("Gespeichert")); await store.load();
      if (this.projectId === "new") navigate(`/project/${r.id}`, true);
    } catch (e: any) { store.notify(e.message); }
  }
  private async deleteProject() {
    const p = this.draft;
    if (!(await confirmDialog(t("Projekt „{name}“ löschen? Chats bleiben erhalten (ohne Projekt).", { name: p.name })))) return;
    try { await store.api.ws("project/delete", { project_id: p.id }); this.setTab = null; await store.load(); navigate("/projects"); }
    catch (e: any) { store.notify(e.message); }
  }
  private async upload(e: any) {
    const files: File[] = Array.from(e.target.files || []); e.target.value = "";
    if (!files.length) return;
    const task = new UploadTask(files); this.upTask = task;
    task.listen(() => this.requestUpdate());
    try {
      await store.api.upload("project", this.projectId!, files, task); task.finish();
      this.files = await store.api.ws("files", { scope: "project", owner: this.projectId });
    } catch (err: any) { task.finish(err); if (!task.shown) store.notify(err.message); }
  }
  private async download(name: string) {
    const a = document.createElement("a"); a.href = await store.api.fileUrl("project", this.draft.id, name);
    a.download = name.split("/").pop() || "file"; document.body.appendChild(a); a.click(); a.remove();
  }
  private async delFile(name: string) {
    if (!(await confirmDialog(t("Datei „{name}“ löschen?", { name })))) return;
    try { this.files = await store.api.ws("file/delete", { scope: "project", owner: this.draft.id, name }); } catch (e: any) { store.notify(e.message); }
  }

  render() {
    const p = this.draft;
    if (!p) return html`<div class="page hint">${t("Projekt nicht gefunden.")}</div>`;
    const simple = isSimple();
    const instrPh = simple ? t("Zum Beispiel: Worum es geht, wer beteiligt ist, was wichtig ist und wie Antworten aussehen sollen.")
      : t("Was soll das Modell in diesem Projekt immer wissen und beachten? (Rolle, Ziele, Regeln, Formate …)");
    const spine = isColor(p.color) ? `--pc:var(--lm-c-${p.color})` : "";
    const head = html`<div class="ph">
      <button class="iconbtn" title=${t("Projekte")} aria-label=${t("Projekte")} @click=${() => navigate("/projects")}>${icon("left")}</button>
      <div class="names" style=${spine}>
        <input class="title" placeholder=${t("Name des Projekts")} aria-label=${t("Name des Projekts")} .value=${p.name}
          @input=${(e: any) => this.set("name", e.target.value)}>
        <input class="desc" placeholder=${t("Kurzbeschreibung")} aria-label=${t("Kurzbeschreibung")} .value=${p.description || ""}
          @input=${(e: any) => this.set("description", e.target.value)}></div>
      ${p.id ? html`<button class="iconbtn" title=${t("Projekt-Einstellungen")} aria-label=${t("Projekt-Einstellungen")}
        @click=${() => { this.setTab = "allgemein"; }}>${icon("settings")}</button>` : nothing}</div>`;
    if (!p.id) return html`<div class="page">${head}
      <div class="newp">
        <p class="hint" style="margin:0">${t("Gib einen Namen ein und speichere – danach kannst du Dateien hochladen und Chats und Code-Sessions in diesem Projekt starten.")}</p>
        <label class="f"><span>${simple ? t("Was soll LLMitMir in diesem Projekt immer wissen?") : t("Anweisungen")}</span>
          <textarea rows="10" placeholder=${instrPh} .value=${p.instructions || ""} @input=${(e: any) => this.set("instructions", e.target.value)}></textarea></label>
        <div class="acts"><button class="btn ghost" @click=${() => navigate("/projects")}>${t("Abbrechen")}</button>
          <button class="btn primary" @click=${this.save} ?disabled=${!String(p.name || "").trim()}>${icon("check", 16)} ${t("Projekt anlegen")}</button></div></div></div>`;
    const d = store.data;
    const code = !simple && sideMode(d.user?.id) === "code";
    return html`<div class="page">${head}
      ${p.auto ? html`<div class="note">${icon("sparkle", 16)}<span>${t("Dieses Projekt hat LLMitMir selbst angelegt: Jedes neue Gespräch mit dem Roboter landet hier, damit die Chatliste übersichtlich bleibt. Die Lebensdauer in den Projekt-Einstellungen gilt ab der letzten Benutzung – du kannst sie ändern oder das Projekt löschen; beim nächsten Gespräch entsteht es neu.")}</span></div>` : nothing}
      <div class="cols">
        <div class="comp"><lm-composer .simple=${simple} .projectId=${p.id} .mode=${simple ? "chat" : sideMode(d.user?.id)} .env=${p.code_env || null}
          .lockText=${klassenSperre({ project_id: p.id, env: p.code_env })} .lockShort=${klassenKurz({ project_id: p.id, env: p.code_env })}
          .model=${code ? p.model_agent || d.defaults.agent : p.model_chat || d.defaults.chat}
          .draftKey=${draftProject(p.id)} placeholder=${code ? t("Neue Code-Session in diesem Projekt …") : t("Neuer Chat in diesem Projekt …")}
          @send=${async (e: CustomEvent) => { try { await startChat({ ...e.detail, project_id: p.id }); } catch (err: any) { store.notify(err.message); } }}></lm-composer></div>
        ${this.chatList(p)}
        <aside class="side" aria-label=${t("Projekt")}>${this.instrCard(p)}${this.filesCard(p)}${this.setCard(p)}</aside>
      </div>
      ${this.instrOpen ? instructionsDialog(p, { placeholder: instrPh, set: (v) => this.set("instructions", v), close: () => { this.instrOpen = false; } }) : nothing}
      ${this.setTab ? settingsDialog(p, this.setTab, this.ctl, () => { this.setTab = null; }) : nothing}
    </div>`;
  }

  private chatList(p: any) {
    const all = projectChats(store.data?.chats, p.id);
    const { shown, hidden } = cut(all, 8, this.allChats);
    return html`<section class="chats"><div class="sh"><h2>${t("Chats & Code-Sessions")}</h2>${all.length ? html`<span class="n">${all.length}</span>` : nothing}</div>
      ${all.length ? html`<div class="rows">${shown.map((c: any) => html`<button class="crow" @click=${() => navigate(`/chat/${c.id}`)}>
          ${icon(c.kind === "chat" ? "chat" : isCodeKind(c.kind) ? "code" : "task", 18)}<span class="grow ellipsis">${c.title || t("Neuer Chat")}</span>
          ${c.pinned ? html`<span class="pin" title=${t("Angeheftet")}>${icon("pin", 16)}</span>` : nothing}<span class="tm">${fmtTime(c.updated)}</span></button>`)}</div>
        ${hidden ? html`<button class="lnk" @click=${() => { this.allChats = true; }}>${icon("down", 16)} ${t("{n} weitere anzeigen", { n: hidden })}</button>`
          : this.allChats && all.length > 9 ? html`<button class="lnk" @click=${() => { this.allChats = false; }}>${icon("up", 16)} ${t("Weniger anzeigen")}</button>` : nothing}`
        : html`<div class="empty">${t("Noch keine Chats in diesem Projekt.")}</div>`}</section>`;
  }

  private instrCard(p: any) {
    const prev = instructionsPreview(p.instructions);
    return html`<section class="card pc"><div class="ch"><h3 class="grow">${t("Anweisungen")}</h3>
        <button class="iconbtn sm" title=${t("Bearbeiten")} aria-label=${t("Anweisungen bearbeiten")} @click=${() => { this.instrOpen = true; }}>${icon("edit", 18)}</button></div>
      ${prev ? html`<button class="prev" title=${t("Anweisungen bearbeiten")} @click=${() => { this.instrOpen = true; }}>${prev}</button>`
        : html`<p class="ph0">${isSimple() ? t("Was soll LLMitMir in diesem Projekt immer wissen?") : t("Was das Modell in diesem Projekt immer wissen soll: Rolle, Ziele, Regeln, Formate.")}</p>
          <button class="btn" @click=${() => { this.instrOpen = true; }}>${icon("plus", 16)} ${t("Anweisungen hinzufügen")}</button>`}</section>`;
  }

  private filesCard(p: any) {
    const all = recentFiles(this.files);
    const { shown, hidden } = cut(all, 5, this.allFiles);
    const busy = !!this.upTask?.running;
    return html`<section class="card pc"><div class="ch"><h3>${t("Dateien")}</h3>${all.length ? html`<span class="n">${all.length}</span>` : nothing}<span class="grow"></span>
        ${busy ? nothing : html`<label class="iconbtn sm" title=${t("Hochladen")} aria-label=${t("Hochladen")}>${icon("upload", 18)}<input type="file" multiple hidden @change=${this.upload}></label>`}</div>
      ${shown.map((f: any) => html`<div class="frow">${icon("file", 16)}
        <button class="nm ellipsis" title=${t("Ansehen")} @click=${() => openFileViewer("project", p.id, f.name)}>${f.name}</button>
        <span class="sz">${fmtSize(f.size)}</span>
        <span class="act"><button class="iconbtn" title=${t("Herunterladen")} aria-label=${`${t("Herunterladen")}: ${f.name}`} @click=${() => this.download(f.name)}>${icon("download", 16)}</button>
          <button class="iconbtn" title=${t("Entfernen")} aria-label=${`${t("Entfernen")}: ${f.name}`} @click=${() => this.delFile(f.name)}>${icon("trash", 16)}</button></span></div>`)}
      ${hidden ? html`<button class="lnk" @click=${() => { this.allFiles = true; }}>${t("{n} weitere anzeigen", { n: hidden })}</button>`
        : this.allFiles && all.length > 6 ? html`<button class="lnk" @click=${() => { this.allFiles = false; }}>${t("Weniger anzeigen")}</button>` : nothing}
      ${all.length ? nothing : html`<p class="ph0">${isSimple() ? t("LLMitMir schaut in diese Dateien, wenn sie für eine Frage wichtig sind.") : t("Das Modell liest sie bei Bedarf mit „Datei lesen“ (Bereich Projekt).")}</p>
        ${busy ? nothing : html`<label class="btn">${icon("upload", 16)} ${t("Hochladen")}<input type="file" multiple hidden @change=${this.upload}></label>`}`}
      <lm-upload-status style="margin-top:8px" .task=${this.upTask} @close=${() => (this.upTask = null)}></lm-upload-status></section>`;
  }

  private setCard(p: any) {
    const d = store.data;
    const items = settingsSummary(p, {
      simple: isSimple(), code: codeVisible(), t,
      model: (id) => (d.models || []).find((m: any) => m.id === id)?.name || id,
      days: (n) => daysText(n), klasse: klasseLabel, env: (e) => envLabel(e),
      groups: Object.keys(d.tool_groups || {}).filter(g => !FIXED_GROUPS.includes(g)),
    });
    return html`<section class="card pc"><div class="ch"><h3 class="grow">${t("Einstellungen")}</h3>
        <button class="iconbtn sm" title=${t("Projekt-Einstellungen")} aria-label=${t("Projekt-Einstellungen")} @click=${() => { this.setTab = "allgemein"; }}>${icon("settings", 18)}</button></div>
      ${items.length ? items.map(it => html`<button class="srow ${it.warn ? "warn" : ""}" @click=${() => { this.setTab = it.tab; }}>${icon(it.icon, 16)}<span class="grow ellipsis">${it.text}</span></button>`)
        : html`<p class="ph0" style="margin:0">${t("Alles wie in deinen Standard-Einstellungen.")}</p>`}
      <button class="lnk" @click=${() => { this.setTab = "allgemein"; }}>${t("Zugänge, Skills, Werkzeuge, Datenschutz")} ${icon("right", 16)}</button></section>`;
  }
}

function fmtSize(n: any): string {
  const b = Number(n);
  if (!Number.isFinite(b) || b <= 0) return "";
  return b < 1024 ? `${b} B` : b < 1024 * 1024 ? `${fmtNum(Math.round(b / 102.4) / 10)} KB` : `${fmtNum(Math.round(b / 104857.6) / 10)} MB`;
}

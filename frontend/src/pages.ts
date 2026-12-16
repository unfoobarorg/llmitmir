// Home (new chat/code session), chat list, projects and project detail.
import { LitElement, css, html, nothing } from "lit";
import { property, state } from "lit/decorators.js";
import { StoreElement, base, icon, fmtTime, daysText, confirmDialog, safeElement } from "./ui";
import { switchCss, switchEl } from "./switch";
import { store, navigate, isSimple, codeVisible } from "./api";
import "./envpick";
import { t, tb } from "./i18n";
import { UploadTask } from "./uploadtask";
import "./uploadui";
import { defaultLabel } from "./modelpick";
import { draftNew, draftProject, type SendDetail } from "./composer";
import { explainer, explainerCss, more } from "./simple";
import "./inbox";
import { openFileViewer } from "./viewer";
import { ObjectSaver } from "./objsave";
import { COLORS, colorDot, colorLabel } from "./colors";
import { bgAttrs } from "./backgrounds";
import { bgCss } from "./bgstyle";
import { imageUrl } from "./bgimages";
import { klasseSelect, klassenHinweis } from "./datenklasse";
import { inModeItems, isCodeKind, sideMode } from "./codemode";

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
    .nokey { margin-bottom: 16px; }
  `];
  connectedCallback() { super.connectedCallback(); this.mode = this.initialMode; this.pickModel(); }
  updated(ch: Map<string, any>) { if (ch.has("initialMode")) { this.mode = this.initialMode; this.manual = false; this.pickModel(); } }
  willUpdate() { if (!this.manual) this.pickModel(); }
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
    return html`<div class="wrap">
      ${u && !u.has_key ? html`<div class="card nokey row">${icon("key")}<div class="grow">${d.key_mode === "per_user_own"
        ? t("Trag zuerst deinen API-Schlüssel ein.") : `${t("Es ist noch kein API-Schlüssel hinterlegt.")} ${d.user.is_admin ? t("Lege ihn unter Admin fest.") : t("Bitte den Admin, einen einzutragen.")}`}</div>
        <button class="btn" @click=${() => navigate(d.key_mode === "per_user_own" ? "/settings/keys" : "/admin/providers")}>${t("Öffnen")}</button></div>` : nothing}
      <lm-inbox></lm-inbox>
      <h1><lm-spark size="34" .active=${false}></lm-spark>${greeting()}${name ? `, ${name}` : ""}</h1>
      <lm-composer big ?showProject=${!simple} .simple=${simple} .mode=${mode} .model=${this.model} .projectId=${this.projectId} .busy=${this.busy}
        .automode=${!simple && store.data?.automode_allowed ? (this.auto ? "auto" : "ask") : ""} @automode=${(e: CustomEvent) => (this.auto = e.detail)}
        .env=${this.env || (store.data?.projects || []).find((x: any) => x.id === this.projectId)?.code_env || null}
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
        : `${d?.provider?.name || ""} · ${t("Open-Weight-Modelle – Antworten können je nach Auslastung dauern.")}`}</div>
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

@safeElement("lm-project")
export class ProjectPage extends StoreElement {
  @property() projectId = "";
  @state() private draft: any = null;
  @state() private files: any[] = [];
  /** Upload von Projektdateien: Fortschritt, Abbrechen und Fehler stehen in der Karte „Dateien“. */
  @state() private upTask: UploadTask | null = null;
  @state() private dirty = false;
  static styles = [base, explainerCss, switchCss, css`:host { display: block; height: 100%; overflow-y: auto; }
    .cols { display: grid; grid-template-columns: minmax(0, 1fr) 340px; gap: 28px; align-items: start; }
    .side { display: grid; gap: 14px; }
    .side .card h3 { margin: 0 0 10px; font-size: 13.5px; display: flex; gap: 6px; align-items: center; }
    .tw { position: relative; flex: 1; min-width: 0; }
    .title { font-family: var(--lm-head); font-weight: 650; font-size: 24px; padding: 8px 44px 8px 12px; border: 1px solid var(--lm-line);
      background: var(--lm-panel); border-radius: 12px; }
    .title:hover { border-color: color-mix(in srgb, var(--lm-accent) 35%, var(--lm-line)); }
    .tw .pen { position: absolute; right: 12px; top: 50%; transform: translateY(-50%); color: var(--lm-faint); pointer-events: none; }
    .lock { display: grid; place-items: center; text-align: center; gap: 8px; padding: 28px 16px; border: 1px dashed var(--lm-line); border-radius: 16px; color: var(--lm-muted); }
    .chips { display: flex; flex-wrap: wrap; gap: 6px; }
    .chips button { border: 1px solid var(--lm-line); background: var(--lm-panel); border-radius: 999px; padding: 4px 10px; font-size: 12.5px; cursor: pointer; display: inline-flex; gap: 4px; align-items: center; max-width: 100%; overflow-wrap: anywhere; text-align: left; }
    .chips button.on { background: var(--lm-accent-soft); border-color: transparent; color: var(--lm-accent); }
    .sw { display: flex; flex-wrap: wrap; gap: 6px; }
    .sw button { width: 26px; height: 26px; border-radius: 50%; border: 2px solid transparent; cursor: pointer; padding: 0; }
    .sw button.on { border-color: var(--lm-text); box-shadow: inset 0 0 0 2px var(--lm-panel); }
    .savebar { position: sticky; bottom: 12px; display: flex; justify-content: flex-end; gap: 8px; margin-top: 12px; }
    @media (max-width: 900px) { .cols { grid-template-columns: minmax(0, 1fr); } }`];
  /** Auto-Save für ein vorhandenes Projekt (objsave.ts); ein neues legt erst „Projekt anlegen“ an. */
  private os = new ObjectSaver(this, {
    get: () => this.draft, put: (d) => { this.draft = d; },
    save: (d, o) => store.api.ws("project/save", { project: d, ...o }),
    reload: () => { void store.load().then(() => this.reload()); },
    label: () => this.draft?.name || t("Projekt"),
    validate: (d) => (String(d.name || "").trim() ? null : t("Bitte gib dem Projekt einen Namen.")),
  });
  disconnectedCallback() { super.disconnectedCallback(); this.os.dispose(); }
  updated(ch: Map<string, any>) {
    if (ch.has("projectId")) void this.os.switching().then(() => this.reload());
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
  render() {
    const p = this.draft;
    if (!p) return html`<div class="page hint">${t("Projekt nicht gefunden.")}</div>`;
    const d = store.data;
    const chats = (d.chats || []).filter((c: any) => c.project_id === p.id && !c.parent_id);
    const models = d.models || [];
    const groups = d.tool_groups || {};
    const writeTools = Object.entries(d.tools || {}).filter(([, v]: any) => v.write && !v.confirm);  // confirm: always asks
    const simple = isSimple();
    const pdays = Number(p.retention_days ?? d.retention?.default ?? 0) || 0;
    const instrLabel = simple ? t("Was soll LLMitMir in diesem Projekt immer wissen?") : t("Anweisungen");
    const instrPh = simple ? t("Zum Beispiel: Worum es geht, wer beteiligt ist, was wichtig ist und wie Antworten aussehen sollen.")
      : t("Was soll das Modell in diesem Projekt immer wissen und beachten? (Rolle, Ziele, Regeln, Formate …)");
    const adv = (c: unknown) => (simple ? more(c, t("Mehr Optionen: Zugänge, Skills, Freigaben")) : c);
    return html`<div class="page">
      <div class="row"><button class="iconbtn" @click=${() => navigate("/projects")}>${icon("left")}</button>
        <label class="tw"><input class="title" placeholder=${t("Name des Projekts")} aria-label=${t("Name des Projekts")} .value=${p.name}
          @input=${(e: any) => this.set("name", e.target.value)}><span class="pen">${icon("edit", 18)}</span></label></div>
      <input style="margin:4px 0 18px" placeholder=${t("Kurzbeschreibung")} .value=${p.description || ""} @input=${(e: any) => this.set("description", e.target.value)}>
      ${p.auto ? html`<div class="hint" style="margin:-10px 0 16px">${icon("sparkle", 14)} ${t("Dieses Projekt hat LLMitMir selbst angelegt: Jedes neue Gespräch mit dem Roboter landet hier, damit die Chatliste übersichtlich bleibt. Die Lebensdauer unten gilt ab der letzten Benutzung – du kannst sie ändern oder das Projekt löschen; beim nächsten Gespräch entsteht es neu.")}</div>` : nothing}
      ${!p.id ? html`<div class="lock">${icon("project", 26)}<b>${t("Neues Projekt")}</b><span class="hint">${t("Gib einen Namen ein und speichere – danach kannst du Dateien hochladen und Chats und Code-Sessions in diesem Projekt starten.")}</span>
        <div class="row" style="justify-content:center;margin-top:6px"><button class="btn" @click=${() => navigate("/projects")}>${t("Abbrechen")}</button>
        <button class="btn primary" @click=${this.save} ?disabled=${!String(p.name || "").trim()}>${icon("check", 16)} ${t("Projekt anlegen")}</button></div></div>
        <h2>${instrLabel}</h2><textarea rows="10" placeholder=${instrPh}
          .value=${p.instructions || ""} @input=${(e: any) => this.set("instructions", e.target.value)}></textarea>` : html`
      <div class="cols"><div>
        <lm-composer .simple=${simple} .projectId=${p.id} .mode=${simple ? "chat" : sideMode(d.user?.id)} .env=${p.code_env || null}
          .model=${!simple && sideMode(d.user?.id) === "code" ? p.model_agent || d.defaults.agent : p.model_chat || d.defaults.chat}
          .draftKey=${draftProject(p.id)} placeholder=${!simple && sideMode(d.user?.id) === "code" ? t("Neue Code-Session in diesem Projekt …") : t("Neuer Chat in diesem Projekt …")}
          @send=${async (e: CustomEvent) => { try { await startChat({ ...e.detail, project_id: p.id }); } catch (err: any) { store.notify(err.message); } }}></lm-composer>
        <h2>${t("Chats & Code-Sessions")}</h2>
        <div class="list">${chats.length ? chats.map((c: any) => html`<div class="item" @click=${() => navigate(`/chat/${c.id}`)}>
          ${icon(c.kind === "chat" ? "chat" : isCodeKind(c.kind) ? "code" : "task")}<div class="grow ellipsis">${c.title}</div><span class="hint">${fmtTime(c.updated)}</span></div>`)
          : html`<div class="hint">${t("Noch keine Chats in diesem Projekt.")}</div>`}</div>
        <h2>${instrLabel}</h2>
        <textarea rows="12" placeholder=${instrPh}
          .value=${p.instructions || ""} @input=${(e: any) => this.set("instructions", e.target.value)}></textarea>
      </div>
      <div class="side">
        ${!simple && codeVisible() ? html`<div class="card"><h3>${icon("code", 18)} ${t("Standard-Ordner für Code")}</h3>
          <div class="hint" style="margin-bottom:8px">${t("Neue Code-Sessions in diesem Projekt starten in diesem Ordner; im Chat lässt er sich wechseln.")}</div>
          <lm-env-pick .env=${p.code_env || null} @env=${(e: CustomEvent) => this.set("code_env", e.detail?.art && e.detail.art !== "arbeitsbereich" ? e.detail : null)}></lm-env-pick></div>` : nothing}
        <div class="card"><h3>${icon("mdi:palette-outline", 18)} ${t("Farbe")}</h3>
          <div class="sw">${COLORS.map(k => html`<button class=${p.color === k ? "on" : ""} style="background:var(--lm-c-${k})"
            title=${colorLabel(k)} aria-label=${colorLabel(k)} aria-pressed=${p.color === k}
            @click=${() => this.set("color", p.color === k ? "" : k)}></button>`)}</div>
          <div class="hint" style="margin-top:6px">${t("Zum Wiederfinden: Die Suche filtert und sortiert danach (/farbe).")}</div></div>
        <div class="card"><h3>${icon("file", 18)} ${t("Dateien")}</h3>
          ${this.files.map(f => html`<div class="row" style="padding:4px 0"><span class="grow ellipsis" style="font-size:13px">${f.name}</span>
            <button class="iconbtn" title=${t("Ansehen")} @click=${() => openFileViewer("project", p.id, f.name)}>${icon("eye", 16)}</button>
            <button class="iconbtn" title=${t("Herunterladen")} @click=${async () => { const a = document.createElement("a"); a.href = await store.api.fileUrl("project", p.id, f.name); a.download = f.name.split("/").pop() || "file"; document.body.appendChild(a); a.click(); a.remove(); }}>${icon("download", 16)}</button>
            <button class="iconbtn" title=${t("Entfernen")} @click=${async () => { if (!(await confirmDialog(t("Datei „{name}“ löschen?", { name: f.name })))) return;
              this.files = await store.api.ws("file/delete", { scope: "project", owner: p.id, name: f.name }); }}>${icon("trash", 16)}</button></div>`)}
          <lm-upload-status style="margin-top:6px" .task=${this.upTask} @close=${() => (this.upTask = null)}></lm-upload-status>
          ${this.upTask?.running ? nothing : html`<label class="btn" style="margin-top:6px">${icon("upload", 16)} ${t("Hochladen")}<input type="file" multiple hidden @change=${this.upload}></label>`}
          <div class="hint" style="margin-top:6px">${simple ? t("LLMitMir schaut in diese Dateien, wenn sie für eine Frage wichtig sind.") : t("Das Modell liest sie bei Bedarf mit „Datei lesen“ (Bereich Projekt).")}</div></div>
        <div class="card"><h3>${icon("hourglass", 18)} ${t("Lebensdauer")}</h3>
          <label class="row hint" style="align-items:center;gap:10px">${switchEl(pdays > 0, (on) => this.set("retention_days", on ? (d.retention?.suggest || 30) : 0))}
            ${t("Chats und Code-Sessions dieses Projekts automatisch löschen")}</label>
          ${pdays > 0 ? html`<label class="f" style="margin-top:8px"><span>${t("… nach so vielen Tagen")}</span>
            <input type="number" min="1" max=${d.retention?.max || 3650} .value=${String(pdays)}
              @change=${(e: any) => this.set("retention_days", Math.max(1, Number(e.target.value) || 1))}></label>` : nothing}
          <div class="hint" style="margin-top:6px">${pdays > 0
            ? t("Derzeit: {d} ab der letzten Benutzung; danach wird der Chat samt Anhängen, Arbeitsbereich und Sandbox restlos gelöscht.", { d: daysText(pdays) })
            : t("Aus – die Chats und Code-Sessions dieses Projekts bleiben, bis du sie selbst löschst.")}
            ${t("Angeheftete Chats und die Läufe geplanter Aufgaben bleiben.")}</div></div>
        <div class="card"><h3>${icon("shield", 18)} ${t("Datenklasse")}</h3>
          <label class="f"><span>${t("Wie schützenswert sind die Inhalte dieses Projekts?")}</span>${klasseSelect(p.datenklasse, (v) => { if (v) this.set("datenklasse", v); })}</label>
          <div class="hint" style="margin-top:6px">${t("Gilt auch für die geplanten Aufgaben des Projekts. Lässt sich ändern, aber nicht wieder entfernen.")} ${klassenHinweis()}</div></div>
        ${adv(html`<div class="card"><h3>${icon("key", 18)} ${t("Zugänge")}</h3><div class="chips">
          ${(d.credentials || []).map((c: any) => html`<button class=${(p.credentials || []).includes(c.id) ? "on" : ""} @click=${() => this.toggle("credentials", c.id)}>${c.name}</button>`)}
          ${!(d.credentials || []).length ? html`<span class="hint">${t("Noch keine Zugänge angelegt.")}</span>` : nothing}</div>
          <div class="hint" style="margin-top:8px">${t("Ausgewählte Zugänge sind in allen Chats, Code-Sessions und Aufgaben dieses Projekts vorab erlaubt; in Chats und Code-Sessions sind auch ihre Werkzeuge gleich eingeschaltet. Jeden anderen Zugang muss die Person beim ersten Gebrauch freigeben.")}</div>
          <label class="row hint" style="margin-top:8px;gap:10px">${switchEl(!!p.credentials_only, (on) => this.set("credentials_only", on))} ${t("Nur diese Zugänge erlauben")}</label></div>
        ${d.external?.any_access || p.no_external ? html`<div class="card"><h3>${icon("external", 18)} ${t("Externe Modelle")}</h3>
          <label class="row hint" style="gap:10px">${switchEl(!!p.no_external, (on) => this.set("no_external", on))} ${t("Nie an externe Modelle senden")}</label>
          <div class="hint" style="margin-top:6px">${t("Für Projekte mit sensiblen Inhalten: Chats und Aufgaben dieses Projekts laufen dann nur im Rechenzentrum des Hauptanbieters – weder mit kostenpflichtigen externen Modellen (auch nicht im Notfall) noch mit Modellen, die der Hauptanbieter als extern kennzeichnet.")}</div></div>` : nothing}
        <div class="card"><h3>${icon("skill", 18)} ${t("Skills")}</h3>
          ${!(d.skills || []).length ? html`<span class="hint">${t("Noch keine Skills angelegt.")}</span>` : html`
          <div class="hint" style="margin:0 0 6px"><b>${t("Verfügbar")}</b> – ${t("stehen im Skill-Verzeichnis oben; das Modell lädt sie, wenn sie passen.")}</div>
          <div class="chips">${(d.skills || []).map((s: any) => html`<button class=${(p.skills || []).includes(s.id) ? "on" : ""} @click=${() => this.toggle("skills", s.id)}>${s.name}</button>`)}</div>
          <label class="row hint" style="margin-top:8px;gap:10px">${switchEl(!!p.skills_only, (on) => this.set("skills_only", on))} ${t("Nur diese Skills anbieten")}</label>
          <div class="hint" style="margin:14px 0 6px"><b>${t("Bei jedem neuen Chat geladen")}</b> – ${t("die ganze Anleitung steht von Anfang an im Kontext (kostet bei jeder Anfrage Tokens).")}</div>
          <div class="chips">${(d.skills || []).map((s: any) => html`<button class=${(p.skills_auto || []).includes(s.id) ? "on" : ""} @click=${() => this.toggle("skills_auto", s.id)}>${s.name}</button>`)}</div>
          <div class="hint" style="margin-top:8px">${t("Dazu kommen die Skills, die in den Einstellungen unter Plugins → Skills bei jedem Chat geladen sind. Im Chat lädst du weitere mit „/skill“.")}</div>`}</div>
        ${simple ? nothing : html`<div class="card"><h3>${icon("sparkle", 18)} ${t("Modelle")}</h3>
          <label class="f"><span>${t("Chat")}</span><select @change=${(e: any) => this.set("model_chat", e.target.value || null)}>
            <option value="">${defaultLabel("chat")}</option>${models.filter((m: any) => !m.external).map((m: any) => html`<option value=${m.id} ?selected=${p.model_chat === m.id}>${m.name}</option>`)}</select></label>
          <label class="f" style="margin-top:8px"><span>${t("Code / Aufgaben")}</span><select @change=${(e: any) => this.set("model_agent", e.target.value || null)}>
            <option value="">${defaultLabel("agent")}</option>${models.filter((m: any) => !m.external).map((m: any) => html`<option value=${m.id} ?selected=${p.model_agent === m.id}>${m.name}</option>`)}</select></label></div>`}
        <div class="card"><h3>${icon("tools", 18)} ${t("Werkzeuge & Freigaben")}</h3>
          <div class="chips">${Object.entries(groups).filter(([g]) => !["files", "skills", "progress", "ha"].includes(g)).map(([g, info]: any) => {
            const on = p.tool_groups == null || p.tool_groups.includes(g);
            return html`<button class=${on ? "on" : ""} @click=${() => {
              const all = Object.keys(groups); const cur = new Set(p.tool_groups ?? all); cur.has(g) ? cur.delete(g) : cur.add(g); this.set("tool_groups", [...cur]); }}>${tb(info.label)}</button>`; })}</div>
          <div class="hint" style="margin:6px 0 0">${t("{ha} ist immer dabei; Schaltaktionen fragen wie unten eingestellt nach.", { ha: tb(groups.ha?.label) || "Home Assistant" })}</div>
          ${(p.grant_groups || []).length ? html`<div class="hint" style="margin:10px 0 6px">${t("In Chats und Code-Sessions ohne Rückfrage eingeschaltet („Immer erlauben“):")}</div>
            <div class="chips">${(p.grant_groups || []).map((g: string) => html`<button class="on" title=${t("Wieder nachfragen")}
              @click=${() => this.set("grant_groups", (p.grant_groups || []).filter((x: string) => x !== g))}>${tb(groups[g]?.label) || g} ${icon("close", 13)}</button>`)}</div>` : nothing}
          <div class="hint" style="margin:10px 0 6px">${t("Schreibende Aktionen:")}</div>
          ${writeTools.map(([n, v]: any) => html`<div class="row" style="padding:3px 0;font-size:13px"><span class="grow">${tb(v.label)}</span>
            <select style="width:auto;padding:4px 6px" @change=${(e: any) => this.set("permissions", { ...(p.permissions || {}), [n]: e.target.value })}>
              ${[["ask", t("fragen")], ["allow", t("erlauben")], ["deny", t("verbieten")]].map(([k, l]) => html`<option value=${k} ?selected=${((p.permissions || {})[n] || "ask") === k}>${l}</option>`)}</select></div>`)}</div>`)}
        <button class="btn danger" @click=${async () => { if (await confirmDialog(t("Projekt „{name}“ löschen? Chats bleiben erhalten (ohne Projekt).", { name: p.name }))) {
          try { await store.api.ws("project/delete", { project_id: p.id }); await store.load(); navigate("/projects"); } catch (e: any) { store.notify(e.message); } } }}>${icon("trash", 16)} ${t("Projekt löschen")}</button>
      </div></div>`}
    </div>`;
  }
}

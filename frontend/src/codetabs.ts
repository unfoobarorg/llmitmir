// LLMitMir Code im Seitenbereich (Paket 15d, ADR-0016): drei Reiter im Rahmen des Split-Screens (splitview.ts).
//   Umgebung  – wo die Session arbeitet (Art, Zugang, Projekt, Branch, Ordner), letzter Commit, Ordner wechseln
//   Dateien   – Dateibrowser des Ordners (GitLab/Nextcloud) bzw. die Dateien des Arbeitsbereichs
//   Editor    – Textdatei öffnen, ändern, speichern (GitLab: ein Commit je Speichern; Nextcloud: mit ETag)
// Öffnen von überall: openSide("editor", { pfad }) – z. B. am Werkzeug-Schritt im Chat.
import { LitElement, css, html, nothing } from "lit";
import { property, state } from "lit/decorators.js";
import { base, icon, fmtNum, safeElement, confirmDialog } from "./ui";
import { store } from "./api";
import { t, tb } from "./i18n";
import { openFileViewer } from "./viewer";
import { registerSideTab, openSide } from "./splitview";
import { branchGone, folderDetails, folderLabel, hasFolder, isCodeKind, parentPath } from "./codemode";
import "./envpick";

/** Hat dieser Chat einen Code-Seitenbereich? Code-Sessions und Läufe von Aufgaben mit Ordner. */
const isCodeChat = (chat: any) => isCodeKind(chat?.kind) || (chat?.kind === "task_run" && hasFolder(chat?.env));
/** Ordner der Session (Teilaufgaben: der ihres Hauptchats – der Server liefert ihn mit). */
const envOf = (chat: any) => chat?.env || null;
const credName = (id: string) => (store.data?.credentials || []).find((c: any) => c.id === id)?.name || "";

const tabCss = css`
  :host { display: block; padding: 4px 14px 16px; font-size: 13.5px; }
  .kv { display: grid; grid-template-columns: max-content minmax(0, 1fr); gap: 6px 12px; margin: 6px 0 12px; }
  .kv .k { color: var(--lm-muted); }
  .kv .v { overflow-wrap: anywhere; }
  .kv .gone { color: var(--lm-err); white-space: nowrap; }   /* Branch gelöscht (code_status) */
  .bar { display: flex; align-items: center; gap: 6px; margin: 6px 0 8px; min-width: 0; }
  .crumb { flex: 1; min-width: 0; color: var(--lm-muted); font-size: 12.5px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; direction: rtl; text-align: left; }
  .list { display: grid; gap: 1px; }
  .it { display: flex; align-items: center; gap: 8px; width: 100%; border: 0; background: none; color: inherit; font: inherit; text-align: left;
    padding: 6px 6px; border-radius: 8px; cursor: pointer; min-width: 0; }
  .it:hover { background: var(--lm-hover); }
  .it .nm { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .it .sz { color: var(--lm-faint); font-size: 12px; font-variant-numeric: tabular-nums; }
  .err { color: var(--lm-err); font-size: 13px; margin: 6px 0; }
  .commit { display: flex; gap: 6px; align-items: center; color: var(--lm-muted); font-size: 12.5px; }
  a { color: var(--lm-accent); }
`;

// ---------------------------------------------------------------- Umgebung
@safeElement("lm-code-env")
export class CodeEnvTab extends LitElement {
  @property({ attribute: false }) chat: any = null;
  @state() private web = "";
  @state() private branch = "";
  private loadedFor = "";
  static styles = [base, tabCss];

  updated() {
    const e = envOf(this.chat);
    const key = `${this.chat?.id}|${JSON.stringify(e)}`;
    if (key === this.loadedFor) return;
    this.loadedFor = key; this.web = ""; this.branch = "";
    if (hasFolder(e)) store.api.ws("code/files", { chat_id: this.chat.id, pfad: "" })
      .then((r: any) => { this.web = r.web || ""; this.branch = r.branch || ""; }).catch(() => { /* Anzeige ohne Link */ });
  }

  private lastCommit(): any {
    const full = store.chats.get(this.chat?.id);
    const msgs = full?.messages || [];
    for (let i = msgs.length - 1; i >= 0; i--) if (msgs[i].code_commit) return msgs[i].code_commit;
    return null;
  }

  render() {
    const chat = this.chat;
    if (!chat) return nothing;
    const e = envOf(chat);
    const fixed = !!chat.parent_id || chat.kind === "task_run";
    const c = this.lastCommit();
    const art = e?.art || "arbeitsbereich";
    const label: Record<string, string> = { arbeitsbereich: t("Arbeitsbereich"), gitlab: "GitLab", nextcloud: "Nextcloud" };
    return html`
      <div class="bar">${fixed ? html`<span class="muted">${t("Der Ordner ist hier fest (Teilaufgabe bzw. Lauf einer Aufgabe).")}</span>`
        : html`<lm-env-pick .env=${e} .chatId=${chat.id}></lm-env-pick>`}</div>
      <div class="kv">
        <span class="k">${t("Art")}</span><span class="v">${label[art] || art}</span>
        ${hasFolder(e) ? html`
          <span class="k">${t("Zugang")}</span><span class="v">${credName(e.zugang) || "–"}</span>
          ${art === "gitlab" ? html`<span class="k">${t("Projekt")}</span><span class="v">${e.projekt}</span>
            <span class="k">${t("Branch")}</span><span class="v">${this.branch || e.branch || t("Standard-Branch")}${branchGone(e) ? html` <span class="gone" title=${t("Den Branch {branch} gibt es nicht mehr (gelöscht, z. B. nach dem Merge). Das Modell kann den Ordner mit code_branch umstellen; du kannst ihn entfernen oder neu wählen.", { branch: e.branch })}>${icon("alert", 13)} ${t("Branch gelöscht")}</span>` : nothing}</span>` : nothing}
          <span class="k">${t("Ordner")}</span><span class="v">/${e.ordner || ""}</span>` : nothing}
        ${(chat.env_extra || []).map((x: any) => html`<span class="k">${t("Weiterer Ordner")}</span><span class="v" title=${folderDetails(x, credName(x.zugang), t)}>${folderLabel(x)}:
          ${x.art === "gitlab" ? `${x.projekt} ` : ""}/${x.ordner || ""} · ${credName(x.zugang) || "–"}${x.quelle === "freigabe" && x.recht === "lesen" ? ` · ${t("nur lesen")}` : ""}${branchGone(x) ? html` <span class="gone" title=${t("Den Branch {branch} gibt es nicht mehr (gelöscht, z. B. nach dem Merge). Das Modell kann den Ordner mit code_branch umstellen; du kannst ihn entfernen oder neu wählen.", { branch: x.branch })}>${icon("alert", 13)} ${t("Branch gelöscht")}</span>` : nothing}</span>`)}
      </div>
      ${this.web ? html`<p><a href=${this.web} target="_blank" rel="noopener noreferrer">${icon("external", 14)} ${t("In GitLab öffnen")}</a></p>` : nothing}
      ${c ? html`<div class="commit">${icon(c.fehler ? "alert" : "commit", 15)}<span class="ellipsis">${c.fehler ? tb(c.fehler)
        : t("Letzter Commit {id}: {text}", { id: c.id || "", text: c.text || "" })}</span></div>` : nothing}
      <p class="hint">${hasFolder(e)
        ? art === "gitlab" ? t("Die CLAUDE.md des Ordners und der Ordner darüber gelten von selbst. Alle Änderungen einer Antwort werden ein Commit.")
          : t("Die CLAUDE.md des Ordners und der Ordner darüber gelten von selbst. Änderungen landen sofort in der Nextcloud.")
        : t("Anhänge und Ergebnisdateien liegen im Chat. Wähle oben einen GitLab- oder Nextcloud-Ordner, um darin zu arbeiten.")}</p>`;
  }
}

// ---------------------------------------------------------------- Dateien
@safeElement("lm-code-files")
export class CodeFilesTab extends LitElement {
  @property({ attribute: false }) chat: any = null;
  @state() private path = "";
  @state() private items: any[] = [];
  @state() private loading = false;
  @state() private error = "";
  private loadedFor = "";
  private _on = () => this.requestUpdate();
  static styles = [base, tabCss];
  connectedCallback() { super.connectedCallback(); store.addEventListener("change", this._on); }
  disconnectedCallback() { super.disconnectedCallback(); store.removeEventListener("change", this._on); }

  updated() {
    const key = `${this.chat?.id}|${JSON.stringify(envOf(this.chat))}`;
    if (key !== this.loadedFor) { this.loadedFor = key; this.path = ""; void this.load(); }
  }

  private async load(path = this.path) {
    if (!hasFolder(envOf(this.chat))) return;
    this.loading = true; this.error = "";
    try {
      const r = await store.api.ws("code/files", { chat_id: this.chat.id, pfad: path });
      this.path = r.ordner || ""; this.items = r.eintraege || [];
    } catch (e: any) { this.error = String(e.message || e); this.items = []; }
    this.loading = false;
  }

  /** Arbeitsbereich: die Dateien des Chats (bei Teilaufgaben die des Hauptchats). */
  private workspace() {
    const owner = this.chat.root_id || this.chat.parent_id || this.chat.id;
    const files = store.chatFiles.get(owner) || [];
    return html`<div class="list">${files.length ? files.map((f: any) => html`<button class="it" @click=${() => openFileViewer("chat", owner, f.name)}>
        ${icon("file", 17)}<span class="nm">${f.name}</span><span class="sz">${fmtSize(f.size)}</span></button>`)
      : html`<div class="hint">${t("Noch keine Dateien in diesem Chat.")}</div>`}</div>`;
  }

  render() {
    if (!this.chat) return nothing;
    if (!hasFolder(envOf(this.chat))) return this.workspace();
    return html`<div class="bar">
        ${this.path ? html`<button class="iconbtn" title=${t("Ordner höher")} @click=${() => this.load(parentPath(this.path))}>${icon("back", 17)}</button>` : nothing}
        <span class="crumb" title=${`/${this.path}`}>‎/${this.path}</span>
        ${this.loading ? html`<lm-spark size="14" .active=${true}></lm-spark>` : nothing}
        <button class="iconbtn" title=${t("Neu laden")} @click=${() => this.load()}>${icon("retry", 17)}</button></div>
      ${this.error ? html`<div class="err">${this.error}</div>` : nothing}
      <div class="list">${this.items.map((i: any) => html`<button class="it"
          @click=${() => i.ordner ? this.load(i.pfad) : openSide("editor", { pfad: i.pfad }, this)}>
          ${icon(i.ordner ? "folder" : "file", 17)}<span class="nm">${i.name}</span>
          ${i.ordner ? icon("right", 15) : html`<span class="sz">${fmtSize(i.groesse)}</span>`}</button>`)}
        ${!this.loading && !this.error && !this.items.length ? html`<div class="hint">${t("Der Ordner ist leer.")}</div>` : nothing}</div>`;
  }
}

function fmtSize(n: any): string {
  const b = Number(n);
  if (!Number.isFinite(b) || b <= 0) return "";
  return b < 1024 ? `${b} B` : b < 1024 * 1024 ? `${fmtNum(Math.round(b / 102.4) / 10)} KB` : `${fmtNum(Math.round(b / 104857.6) / 10)} MB`;
}

// ---------------------------------------------------------------- Editor
@safeElement("lm-code-editor")
export class CodeEditorTab extends LitElement {
  @property({ attribute: false }) chat: any = null;
  @property({ attribute: false }) target: { value: any; seq: number } | null = null;
  @state() private file: any = null;      // Antwort von code/file_get
  @state() private text = "";
  @state() private busy = false;
  @state() private error = "";
  @state() private conflict = false;
  private seenSeq = 0;
  private chatId = "";
  static styles = [base, tabCss, css`
    :host { display: flex; flex-direction: column; height: 100%; box-sizing: border-box; }
    textarea { flex: 1; min-height: 260px; width: 100%; box-sizing: border-box; resize: none; font-family: var(--lm-mono, ui-monospace, monospace);
      font-size: 13px; line-height: 1.5; tab-size: 2; white-space: pre; overflow: auto; }
    .warn { border: 1px solid var(--lm-err); border-radius: 10px; padding: 8px 10px; margin: 6px 0; display: grid; gap: 6px; }
    .warn .row { display: flex; gap: 6px; flex-wrap: wrap; }
  `];

  private get dirty() { return !!this.file && this.file.inhalt !== undefined && this.text !== this.file.inhalt; }

  updated() {
    if (this.chat?.id !== this.chatId) { this.chatId = this.chat?.id || ""; this.file = null; this.text = ""; }
    const tg = this.target;
    if (tg && tg.seq !== this.seenSeq && tg.value?.pfad) { this.seenSeq = tg.seq; void this.open(String(tg.value.pfad)); }
  }

  private async open(pfad: string) {
    if (this.dirty && !(await confirmDialog(t("Ungespeicherte Änderungen an „{path}“ verwerfen?", { path: this.file.pfad })))) return;
    this.busy = true; this.error = ""; this.conflict = false;
    try { this.file = await store.api.ws("code/file_get", { chat_id: this.chat.id, pfad }); this.text = this.file.inhalt ?? ""; }
    catch (e: any) { this.error = String(e.message || e); this.file = null; }
    this.busy = false;
  }

  /** Speichern; `force`: nach einem Konflikt auf den neuesten Stand (die fremde Änderung bleibt in Historie bzw. Versionen). */
  private async save(force = false) {
    if (!this.file || this.busy) return;
    this.busy = true; this.error = "";
    try {
      let version = this.file.version;
      if (force) version = (await store.api.ws("code/file_get", { chat_id: this.chat.id, pfad: this.file.pfad })).version;
      const r = await store.api.ws("code/file_put", { chat_id: this.chat.id, pfad: this.file.pfad, inhalt: this.text, version });
      this.file = { ...this.file, version: r.version, inhalt: this.text }; this.conflict = false;
      store.notify(r.commit ? t("Gespeichert – Commit {id}", { id: r.commit }) : t("Gespeichert"));
    } catch (e: any) {
      if (e?.code === "conflict") this.conflict = true; else this.error = String(e.message || e);
    }
    this.busy = false;
  }

  private key = (e: KeyboardEvent) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") { e.preventDefault(); void this.save(); }
  };

  render() {
    if (!this.chat) return nothing;
    if (!hasFolder(envOf(this.chat))) return html`<p class="hint">${t("Der Editor arbeitet mit Dateien in einem GitLab- oder Nextcloud-Ordner. Dateien im Arbeitsbereich öffnest du im Reiter „Dateien“.")}</p>`;
    const f = this.file;
    if (!f) return html`${this.error ? html`<div class="err">${this.error}</div>` : nothing}
      <p class="hint">${this.busy ? t("Wird geöffnet …") : t("Wähle eine Datei im Reiter „Dateien“ oder am Schritt im Chat.")}</p>`;
    const git = envOf(this.chat)?.art === "gitlab";
    return html`<div class="bar"><span class="crumb" title=${`/${f.pfad}`}>‎/${f.pfad}</span>
        ${this.dirty ? html`<span class="chip warn">${t("geändert")}</span>` : nothing}
        ${f.web ? html`<a class="iconbtn" href=${f.web} target="_blank" rel="noopener noreferrer" title=${t("In GitLab öffnen")}>${icon("external", 16)}</a>` : nothing}
        <button class="iconbtn" title=${t("Neu laden")} ?disabled=${this.busy} @click=${() => this.open(f.pfad)}>${icon("retry", 16)}</button>
        <button class="btn primary" ?disabled=${!this.dirty || this.busy} @click=${() => this.save()}>${git ? t("Committen") : t("Speichern")}</button></div>
      ${this.error ? html`<div class="err">${this.error}</div>` : nothing}
      ${this.conflict ? html`<div class="warn"><b>${t("Die Datei wurde zwischendurch geändert.")}</b>
        <span class="hint">${t("Neu laden verwirft deine Änderung hier; Überschreiben ersetzt die andere Fassung (sie bleibt in der Git-Historie bzw. den Versionen der Nextcloud).")}</span>
        <div class="row"><button class="btn" @click=${() => { this.file = { ...this.file, inhalt: this.text }; void this.open(f.pfad); }}>${t("Neu laden")}</button>
          <button class="btn ghost danger" @click=${() => this.save(true)}>${t("Überschreiben")}</button></div></div>` : nothing}
      ${f.inhalt === undefined
        ? html`<p class="hint">${f.text ? t("Die Datei ist zu groß für den Editor ({n}).", { n: fmtSize(f.groesse) }) : t("Keine Textdatei ({n}) – Bilder und PDFs liest das Modell mit code_read.", { n: fmtSize(f.groesse) })}</p>`
        : html`<textarea spellcheck="false" .value=${this.text} aria-label=${t("Inhalt von {path}", { path: f.pfad })}
            @input=${(e: any) => { this.text = e.target.value; }} @keydown=${this.key}></textarea>
          <p class="hint">${git ? t("„Committen“ schreibt einen eigenen Commit (Strg+S). Überschreibt das Modell die Datei danach ganz, fragt LLMitMir dich vorher.")
            : t("„Speichern“ schreibt sofort in die Nextcloud (Strg+S). Überschreibt das Modell die Datei danach ganz, fragt LLMitMir dich vorher.")}</p>`}`;
  }
}

registerSideTab({
  id: "code-env", icon: "code", order: 20, label: () => t("Umgebung"), when: isCodeChat,
  render: (chat) => html`<lm-code-env .chat=${chat}></lm-code-env>`,
});
registerSideTab({
  id: "code-files", icon: "folder", order: 30, label: () => t("Dateien"), when: isCodeChat,
  render: (chat) => html`<lm-code-files .chat=${chat}></lm-code-files>`,
});
registerSideTab({
  id: "editor", icon: "edit", order: 40, label: () => t("Editor"), when: (chat) => isCodeChat(chat) && hasFolder(envOf(chat)),
  render: (chat, c) => html`<lm-code-editor .chat=${chat} .target=${c.target}></lm-code-editor>`,
});

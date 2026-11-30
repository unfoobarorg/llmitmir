// Umgebung einer Code-Session wählen: Chip unten im Eingabefeld, Popup in Stufen (LLMitMir Code, ADR-0016).
// Art (Arbeitsbereich, GitLab, Nextcloud – immer alle, nicht eingerichtete ausgegraut) → Zugang → bei GitLab das
// Projekt → Ordner. Mit `chatId` wechselt der Chip den Ordner der Session sofort (chat/env), sonst meldet er die
// Wahl als Ereignis `env` (neue Session auf der Startseite).
import { LitElement, css, html, nothing } from "lit";
import { property, state } from "lit/decorators.js";
import { base, icon, safeElement } from "./ui";
import { store } from "./api";
import { t, tb } from "./i18n";
import { envLabel } from "./codemode";
import "./popup";

type Step = "art" | "zugang" | "projekt" | "ordner";

@safeElement("lm-env-pick")
export class EnvPick extends LitElement {
  @property({ type: Object }) env: any = null;
  @property() chatId = "";
  @property({ type: Boolean }) disabled = false;
  /** Weiteren Ordner hinzufügen (ADR 0018) statt den Hauptordner zu wählen: ohne Chip, ohne „Arbeitsbereich“.
   *  Mit `chatId` speichert die Wahl gleich (chat/env_extra) und meldet die neue Liste als `extra`, sonst `extra-add`. */
  @property({ type: Boolean }) addMode = false;
  @state() private open = false;
  @state() private step: Step = "art";
  @state() private opts: any = null;
  @state() private draft: any = {};
  @state() private projects: any[] = [];
  @state() private folders: string[] = [];
  @state() private loading = false;
  @state() private error = "";
  @state() private filter = "";

  static styles = [base, css`
    :host { display: block; min-width: 0; }   /* schrumpft im Eingabefeld mit, der Chip kürzt mit „…“ */
    .chip { display: inline-flex; align-items: center; gap: 5px; max-width: min(240px, 100%); box-sizing: border-box; border: 1px solid var(--lm-line); border-radius: 999px;
      padding: 3px 10px; font-size: 13px; background: transparent; color: var(--lm-muted); cursor: pointer; }
    .chip:hover:not([disabled]) { background: var(--lm-hover); color: var(--lm-text); }
    .chip[disabled] { opacity: .6; cursor: default; }
    .head { display: flex; align-items: center; gap: 8px; padding: 14px 16px 10px; border-bottom: 1px solid var(--lm-line); }
    .head b { flex: 1; font-size: 15px; }
    .body { padding: 10px 12px 14px; overflow-y: auto; }
    .row { display: flex; align-items: center; gap: 10px; width: 100%; text-align: left; border: 0; background: transparent; color: inherit;
      padding: 10px; border-radius: 10px; cursor: pointer; font-size: 14px; }
    .row:hover:not([disabled]) { background: var(--lm-hover); }
    .row[disabled] { opacity: .5; cursor: default; }
    .row .sub { display: block; font-size: 12.5px; color: var(--lm-faint); }
    .crumb { font-size: 13px; color: var(--lm-muted); padding: 2px 10px 8px; word-break: break-all; }
    .foot { display: flex; gap: 8px; align-items: center; padding: 10px 12px; border-top: 1px solid var(--lm-line); flex-wrap: wrap; }
    .foot input { flex: 1; min-width: 120px; }
    .err { color: var(--lm-err); font-size: 13px; padding: 6px 10px; }
    input.f { width: 100%; box-sizing: border-box; margin: 0 0 8px; }
  `];

  private credName(id: string): string {
    for (const a of this.opts?.arten || []) for (const z of a.zugaenge || []) if (z.id === id) return z.name;
    return "";
  }

  private label(): string {
    const e = this.env;
    if (!e || !e.art || e.art === "arbeitsbereich") return t("Arbeitsbereich");
    return envLabel(e, this.credName(e.zugang));
  }

  /** Öffnet die Ordnerwahl (Chip oder „+“-Menü im Eingabefeld). */
  async show() {
    if (this.disabled) return;
    this.open = true; this.step = "art"; this.error = ""; this.draft = {}; this.filter = "";
    try { this.opts = await store.api.ws("code/options"); } catch (e: any) { this.error = String(e.message || e); }
  }

  private async pickArt(a: any) {
    if (!a.ok) return;
    if (a.art === "arbeitsbereich") return this.done({ art: "arbeitsbereich" });
    this.draft = { art: a.art };
    if ((a.zugaenge || []).length === 1) return this.pickCred(a.zugaenge[0].id);
    this.step = "zugang";
  }

  private async pickCred(id: string) {
    this.draft = { ...this.draft, zugang: id, ordner: "" };
    if (this.draft.art === "gitlab") {
      this.step = "projekt";
      await this.load(async () => { this.projects = (await store.api.ws("code/browse", { art: "gitlab", zugang: id })).projekte || []; });
    } else {
      this.step = "ordner";
      await this.browse("");
    }
  }

  private async pickProject(p: any) {
    this.draft = { ...this.draft, projekt: p.pfad, branch: p.branch || "", ordner: "" };
    this.step = "ordner";
    await this.browse("");
  }

  private async browse(ordner: string) {
    this.draft = { ...this.draft, ordner };
    await this.load(async () => {
      const r = await store.api.ws("code/browse", { art: this.draft.art, zugang: this.draft.zugang, projekt: this.draft.projekt || "",
        ordner, branch: this.draft.branch || "" });
      this.folders = r.unterordner || [];
    });
  }

  private async load(fn: () => Promise<void>) {
    this.loading = true; this.error = "";
    try { await fn(); } catch (e: any) { this.error = tb(String(e.message || e)); }
    this.loading = false;
  }

  private async done(env: any) {
    if (this.addMode) {
      try {
        if (this.chatId) {
          const r = await store.api.ws("chat/env_extra", { chat_id: this.chatId, add: env });
          this.dispatchEvent(new CustomEvent("extra", { detail: r.env_extra || [] }));
        } else this.dispatchEvent(new CustomEvent("extra-add", { detail: env }));
        this.open = false;
      } catch (e: any) { this.error = tb(String(e.message || e)); }
      return;
    }
    try {
      if (this.chatId) await store.api.ws("chat/env", { chat_id: this.chatId, env });
      this.env = env;
      this.dispatchEvent(new CustomEvent("env", { detail: env }));
      this.open = false;
    } catch (e: any) { this.error = tb(String(e.message || e)); }
  }

  private back() {
    if (this.step === "ordner" && this.draft.ordner) {
      const parts = String(this.draft.ordner).split("/"); parts.pop(); this.browse(parts.join("/")); return;
    }
    const multi = (this.opts?.arten || []).find((a: any) => a.art === this.draft.art)?.zugaenge?.length > 1;
    this.step = this.step === "ordner" ? (this.draft.art === "gitlab" ? "projekt" : multi ? "zugang" : "art")
      : this.step === "projekt" ? (multi ? "zugang" : "art") : "art";
  }

  private artIcon(a: string) { return a === "gitlab" ? "gitlab" : a === "nextcloud" ? "cloud" : "folder"; }

  private stepBody() {
    if (this.step === "art") {
      return html`${(this.opts?.arten || []).filter((a: any) => !this.addMode || a.art !== "arbeitsbereich").map((a: any) => html`<button class="row" ?disabled=${!a.ok} @click=${() => this.pickArt(a)}>
        ${icon(this.artIcon(a.art), 20)}<span class="grow">${tb(a.label)}
          <span class="sub">${a.ok ? (a.art === "arbeitsbereich" ? t("Anhänge und Ergebnisdateien im Chat")
            : a.art === "gitlab" ? t("Ein Ordner in einem GitLab-Repo, ein Commit je Antwort") : t("Ein Ordner in deiner Nextcloud"))
            : tb(a.grund || "")}</span></span>${a.ok ? icon("right", 16) : nothing}</button>`)}`;
    }
    if (this.step === "zugang") {
      const a = (this.opts?.arten || []).find((x: any) => x.art === this.draft.art);
      return html`${(a?.zugaenge || []).map((z: any) => html`<button class="row" @click=${() => this.pickCred(z.id)}>
        ${icon("key", 18)}<span class="grow">${z.name}${z.nur_lesen ? html`<span class="sub">${t("nur lesen")}</span>` : nothing}</span>${icon("right", 16)}</button>`)}`;
    }
    if (this.step === "projekt") {
      const q = this.filter.trim().toLowerCase();
      const list = this.projects.filter(p => !q || `${p.name} ${p.pfad}`.toLowerCase().includes(q));
      return html`<input class="f" type="search" placeholder=${t("Projekt suchen")} .value=${this.filter}
          @input=${(e: any) => { this.filter = e.target.value; }} />
        ${list.map(p => html`<button class="row" @click=${() => this.pickProject(p)}>${icon("gitlab", 18)}
          <span class="grow ellipsis">${p.name}<span class="sub">${p.pfad}${p.branch ? ` · ${p.branch}` : ""}</span></span>${icon("right", 16)}</button>`)}
        ${!this.loading && !list.length ? html`<div class="hint" style="padding:8px 10px">${t("Keine Projekte gefunden – braucht der Token Zugriff auf das Repo?")}</div>` : nothing}`;
    }
    return html`<div class="crumb">${this.draft.art === "gitlab" ? `${this.draft.projekt} › ` : ""}/${this.draft.ordner || ""}</div>
      ${this.folders.map(f => html`<button class="row" @click=${() => this.browse(this.draft.ordner ? `${this.draft.ordner}/${f}` : f)}>
        ${icon("folder", 18)}<span class="grow ellipsis">${f}</span>${icon("right", 16)}</button>`)}
      ${!this.loading && !this.folders.length ? html`<div class="hint" style="padding:8px 10px">${t("Keine Unterordner. Neue Ordner legt LLMitMir beim Schreiben selbst an.")}</div>` : nothing}`;
  }

  render() {
    const titles: Record<Step, string> = { art: this.addMode ? t("Weiteren Ordner hinzufügen") : t("Wo soll gearbeitet werden?"), zugang: t("Zugang wählen"),
      projekt: t("GitLab-Projekt wählen"), ordner: t("Ordner wählen") };
    const art = this.env?.art || "arbeitsbereich";
    return html`${this.addMode ? nothing : html`<button class="chip" ?disabled=${this.disabled} title=${t("Ordner dieser Code-Session")} @click=${this.show}>
        ${icon(this.artIcon(art), 15)}<span class="ellipsis">${this.label()}</span>${icon("down", 14)}</button>`}
      <lm-popup .open=${this.open} label=${titles[this.step]} width="520px" @close=${() => { this.open = false; }}>
        <div class="head">${this.step !== "art" ? html`<button class="iconbtn" title=${t("Zurück")} @click=${this.back}>${icon("back", 18)}</button>` : nothing}
          <b>${titles[this.step]}</b>${this.loading ? html`<lm-spark size="16" .active=${true}></lm-spark>` : nothing}
          <button class="iconbtn" title=${t("Schließen")} @click=${() => { this.open = false; }}>${icon("close", 18)}</button></div>
        <div class="body">${this.error ? html`<div class="err">${this.error}</div>` : nothing}${this.opts ? this.stepBody() : nothing}</div>
        ${this.step === "ordner" ? html`<div class="foot">
          ${this.draft.art === "gitlab" ? html`<span class="muted">${icon("branch", 16)}</span><input placeholder=${t("Branch (leer = Standard)")}
            .value=${this.draft.branch || ""} @change=${(e: any) => { this.draft = { ...this.draft, branch: e.target.value.trim() }; }} />` : html`<span class="grow"></span>`}
          <button class="btn primary" @click=${() => this.done({ ...this.draft })}>${this.addMode ? t("Diesen Ordner hinzufügen") : t("Diesen Ordner wählen")}</button></div>` : nothing}
      </lm-popup>`;
  }
}

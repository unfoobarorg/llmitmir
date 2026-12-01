// Bauteil für die Seite „Plugins → Konnektoren“: die Skills einer Verbindung ansehen, zuordnen und lösen (n:n, ADR-0021).
// Die Logik steht in skillconn.ts.
import { LitElement, css, html, nothing } from "lit";
import { property, state } from "lit/decorators.js";
import { base, icon, safeElement } from "./ui";
import { store, navigate } from "./api";
import { t } from "./i18n";
import { linkable, newSkillPath, skillsOf } from "./skillconn";
type Skill = { id: string; name?: string; credentials?: string[] };

@safeElement("lm-skill-links")
export class SkillLinks extends LitElement {
  /** Die Verbindung (Zugang eines Konnektors), deren Skills hier verwaltet werden. */
  @property({ attribute: false }) credential: any = null;
  @state() private picking = false;
  @state() private chosen = new Set<string>();
  @state() private busy = false;
  static styles = [base, css`:host { display: block; }
    .sk { display: flex; gap: 6px; align-items: center; font-size: 13px; min-height: 30px; }
    .sk .grow { min-width: 0; }
    .btn.tiny { padding: 2px 9px; font-size: 12px; border-radius: 8px; min-height: 26px; }
    .pick { border: 1px solid var(--lm-line); border-radius: 10px; padding: 8px 10px; margin-top: 6px; display: grid; gap: 6px; background: var(--lm-panel); }
    .pick label { display: flex; gap: 8px; align-items: center; font-size: 13px; cursor: pointer; }
    .pick input { width: auto; }
    .pick .list { display: grid; gap: 4px; max-height: 200px; overflow-y: auto; }
    .acts { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }`];

  private async change(add: string[], remove: string[], msg: string) {
    this.busy = true;
    try { await store.api.ws("connector/skills", { credential_id: this.credential.id, add, remove }); await store.load(); store.notify(msg); }
    catch (e: any) { store.notify(String(e?.message || e)); }
    finally { this.busy = false; }
  }
  private async assign() {
    const ids = [...this.chosen];
    if (!ids.length) return;
    this.picking = false; this.chosen = new Set();
    await this.change(ids, [], ids.length === 1 ? t("Skill zugeordnet") : t("{n} Skills zugeordnet", { n: ids.length }));
  }
  private toggle(id: string) { const n = new Set(this.chosen); n.has(id) ? n.delete(id) : n.add(id); this.chosen = n; }

  render() {
    const c = this.credential; if (!c) return nothing;
    const all: Skill[] = store.data?.skills || [];
    const mine = skillsOf(all, c.id), free = linkable(all, c.id);
    return html`
      ${mine.length ? mine.map(s => html`<div class="sk">${icon("skill", 15)}<span class="grow ellipsis">${t("Skill")}: ${s.name}</span>
          <button class="btn ghost tiny" @click=${() => navigate(`/skill/${s.id}`)}>${t("Bearbeiten")}</button>
          <button class="btn ghost tiny" ?disabled=${this.busy} title=${t("Vom Konnektor lösen – der Skill bleibt unter „Skills“")}
            @click=${() => this.change([], [s.id], t("Skill „{name}“ gelöst – er bleibt unter „Skills“.", { name: s.name || "" }))}>${t("Lösen")}</button></div>`)
        : html`<div class="sk">${icon("skill", 15)}<span class="grow hint">${t("Kein Skill")}</span></div>`}
      ${this.picking ? html`<div class="pick">
          ${free.length ? html`<b style="font-size:13px">${t("Vorhandene Skills zuordnen")}</b>
            <div class="list">${free.map(s => html`<label><input type="checkbox" .checked=${this.chosen.has(s.id)} @change=${() => this.toggle(s.id)}>
              <span class="ellipsis">${s.name}</span></label>`)}</div>`
            : html`<span class="hint">${t("Alle vorhandenen Skills sind schon zugeordnet.")}</span>`}
          <div class="acts">
            ${free.length ? html`<button class="btn primary tiny" ?disabled=${!this.chosen.size || this.busy} @click=${() => this.assign()}>${icon("check", 14)}
              ${this.chosen.size ? t("{n} zuordnen", { n: this.chosen.size }) : t("Zuordnen")}</button>` : nothing}
            <button class="btn tiny" @click=${() => navigate(newSkillPath(c.id))}>${icon("plus", 14)} ${t("Neuer Skill")}</button>
            <button class="btn ghost tiny" @click=${() => { this.picking = false; this.chosen = new Set(); }}>${t("Abbrechen")}</button></div></div>`
        : html`<div class="sk"><span class="grow"></span>
          <button class="btn ghost tiny" @click=${() => (this.picking = true)}>${icon("plus", 14)} ${t("Skill hinzufügen")}</button></div>`}`;
  }
}

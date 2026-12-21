// Konnektoren: vom Admin vorbereitete Anbindungen, die jede Person mit dem eigenen Konto verbindet (connectors.py).
// Ein Konnektor lässt sich mehrfach verbinden (z. B. GitLab mit je einem Token je Projekt). Eingerichtet wird er in einem
// geführten Chat; das Formular (lm-connector-form) gibt es dort und hier auf der Seite: erst Anmeldedaten und Prüfung,
// danach „Wofür darf der Zugang verwendet werden?“. Zugang und Skill einer Verbindung bearbeitet man nur von hier aus.
import { css, html, nothing } from "lit";
import { FOLD_IGNORE, isExpanded, openConnector, toggled } from "./connfold";
import { property, state } from "lit/decorators.js";
import { StoreElement, base, icon, confirmDialog, safeElement } from "./ui";
import { store, navigate } from "./api";
import { t, tb } from "./i18n";
import { ext } from "./external";
import { isMatrix } from "./matrix";
import { flipped, skillsOf } from "./skillconn";
import { freeName, groupConnections, listedConnections, loadShown, needsAttention, saveShown, visibleItems } from "./conngroups";
import { countText, groupCss, moreToggle } from "./conngroupview";
import { hasProjectPick, projectNames, projectsSummary } from "./gitlablogic";
import { openGitlabProjects } from "./gitlabpick";
import { closeOverlays } from "./overlays";
import "./skilllinks";

const LABELS: Record<string, string> = { url: "Adresse", username: "Benutzername", password: "Passwort", token: "Token",
  share_token: "Freigabe-Token", header: "Header-Name", key: "Schlüssel", chat_ids: "Chat-IDs", imap_host: "IMAP-Server",
  smtp_host: "SMTP-Server", login: "Benutzerkennung" };

/** Beschriftung eines Feldes: die des Typs (z. B. GWDG: E-Mail-Adresse, Benutzerkennung), sonst die allgemeine. */
export function fieldLabel(type: string, f: string): string {
  const own = store.data?.credential_types?.[type]?.labels?.[f];
  return own ? tb(own) : LABELS[f] ? t(LABELS[f]) : f;
}

/** Beschriftung eines Feldes eines Konnektors: die des Admins (Typ Sonstiges), sonst die des Typs. */
export function connectorFieldLabel(k: any, f: string): string {
  return k?.labels?.[f] || fieldLabel(k?.type, f);
}

/** Symbol eines Konnektors nach seinem Typ. */
export function connectorIcon(k: any): string {
  if (k?.mcp_tools) return "mdi:connection";
  if (isMatrix(k)) return "mdi:forum-outline";
  return k?.type === "webdav" ? "cloud" : ["imap", "ews", "gwdg"].includes(k?.type) ? "mdi:email-outline" : "key";
}

/** Kurz, wofür eine Verbindung verwendet werden darf. */
export function rightsText(c: any): string {
  const svc: Record<string, string> = store.data?.credential_types?.[c.type]?.services || {};
  if ((c.services || []).length) return c.services.map((s: string) => `${svc[s] || s}: ${c.access?.[s] === "write" ? t("lesen und schreiben") : t("nur lesen")}`).join(" · ");
  return c.readonly ? t("nur lesen") : t("lesen und schreiben");
}

/** Den geführten Einrichtungs-Chat öffnen (neu oder für eine bestehende Verbindung). */
export async function openSetupChat(k: any, credentialId?: string) {
  try {
    const chat = await store.api.ws("connector/setup_chat", { connector_id: k.id, credential_id: credentialId || null });
    navigate(`/chat/${chat.id}`);
  } catch (e: any) { store.notify(e.message); }
}

const formCss = css`:host { display: block; }
  .cf { display: grid; gap: 10px; }
  .steps { display: flex; gap: 8px; font-size: 12.5px; color: var(--lm-muted); align-items: center; }
  .steps .n { width: 20px; height: 20px; border-radius: 50%; display: inline-grid; place-items: center; background: var(--lm-side); font-size: 11.5px; font-weight: 600; }
  .steps .on { color: var(--lm-text); font-weight: 600; } .steps .on .n { background: var(--lm-accent); color: var(--lm-on-accent); }
  .steps .done .n { background: var(--lm-accent-soft); color: var(--lm-accent); }
  .fixed { font-family: var(--lm-mono); font-size: 12px; color: var(--lm-muted); word-break: break-all; }
  .opt { display: flex; gap: 10px; align-items: flex-start; padding: 10px 12px; border: 1px solid var(--lm-line); border-radius: 12px; cursor: pointer; }
  .opt.on { border-color: var(--lm-accent); background: var(--lm-accent-soft); }
  .opt input { width: auto; margin-top: 3px; }
  .svc { display: grid; grid-template-columns: max-content minmax(0, 220px); gap: 8px 16px; align-items: center; }
  .msg { display: flex; gap: 10px; align-items: flex-start; padding: 10px 12px; border-radius: 10px; background: var(--lm-side); font-size: 13.5px; }
  .msg.err { color: var(--lm-err); } .msg.ok { color: var(--lm-ok); }`;

/** Formular einer Verbindung in zwei Schritten: 1. Anmeldedaten und Prüfung, 2. wofür der Zugang verwendet werden darf.
 *  Im Einrichtungs-Chat gehört es zu einer offenen Frage (permissionId): Fertig schließt sie ab, Abbrechen lehnt sie ab. */
@safeElement("lm-connector-form")
export class ConnectorForm extends StoreElement {
  @property({ attribute: false }) connector: any = null;
  @property({ attribute: false }) credential: any = null;
  @property() permissionId = "";
  @property() suggested = "";
  @property() hint = "";
  /** Gleich mit Schritt 2 beginnen (Rechte einer bestehenden Verbindung ändern). */
  @property({ type: Boolean }) optionsOnly = false;
  @state() private step: "creds" | "options" = "creds";
  @state() private fields: Record<string, string> = {};
  @state() private name = "";
  @state() private busy = false;
  @state() private cred: any = null;
  @state() private opts: any = {};
  @state() private flow: { flow_id: string; login: string; status: string; error?: string } | null = null;
  private isNew = true;
  private timer: number | undefined;
  static styles = [base, formCss];

  connectedCallback() {
    super.connectedCallback();
    this.isNew = !this.credential;
    this.cred = this.credential;
    this.name = this.credential?.name || this.suggested || this.connector?.name || "";
    if (this.optionsOnly && this.cred) this.toOptions(this.cred);
  }
  disconnectedCallback() { super.disconnectedCallback(); window.clearTimeout(this.timer); closeOverlays(this); }

  private toOptions(c: any) {
    this.cred = c;
    this.opts = { access: { ...(c.access || {}) }, readonly: c.readonly ?? this.isNew, external: !!c.external, valid_until: c.valid_until || "" };
    this.step = "options";
  }
  /** Der Server hat die Verbindung gespeichert: seinen Namen übernehmen (er macht vergebene Namen eindeutig, sonst
   *  schickte „Fertig“ den alten zurück) und der Seite melden, welche Verbindung hier entsteht (listedConnections). */
  private created(c: any) {
    this.cred = c; this.fields = {};
    if (c?.name) this.name = c.name;
    if (this.isNew) this.dispatchEvent(new CustomEvent("created", { detail: c, bubbles: true, composed: true }));
  }
  private done(c: any) { this.dispatchEvent(new CustomEvent("done", { detail: c, bubbles: true, composed: true })); }
  private async cancel() {
    window.clearTimeout(this.timer);
    if (this.flow) { try { await store.api.ws("connector/flow_status", { flow_id: this.flow.flow_id, cancel: true }); } catch { /* egal */ } }
    if (this.permissionId) { try { await store.api.ws("permission/answer", { permission_id: this.permissionId, decision: "deny" }); } catch { /* egal */ } }
    this.dispatchEvent(new CustomEvent("cancel", { bubbles: true, composed: true }));
  }

  private async connect() {
    this.busy = true;
    try {
      const c = await store.api.ws("connector/connect", { connector_id: this.connector.id, fields: this.fields, name: this.name,
        credential_id: this.cred?.id || null, check: true, permission_id: this.permissionId || null });
      this.created(c);
      if (!c.check || c.check.ok) this.toOptions(c);
    } catch (e: any) { store.notify(e.message); }
    this.busy = false;
  }
  private async startFlow() {
    this.busy = true;
    const win = window.open("about:blank", "_blank");  // sofort öffnen, sonst blockt der Browser das Fenster
    try {
      const r = await store.api.ws("connector/flow_start", { connector_id: this.connector.id, credential_id: this.cred?.id || null,
        name: this.name, permission_id: this.permissionId || null });
      if (win) win.location.href = r.login; else window.open(r.login, "_blank");
      this.flow = { flow_id: r.flow_id, login: r.login, status: "waiting" };
      this.poll();
    } catch (e: any) { win?.close(); store.notify(e.message); }
    this.busy = false;
  }
  private poll() {
    window.clearTimeout(this.timer);
    this.timer = window.setTimeout(async () => {
      if (!this.flow) return;
      try {
        const s = await store.api.ws("connector/flow_status", { flow_id: this.flow.flow_id });
        this.flow = { ...this.flow, status: s.status, error: s.error };
        if (s.status === "waiting") return this.poll();
        if (s.status === "done" && s.credential) { this.flow = null; this.created(s.credential); if (!s.credential.check || s.credential.check.ok) this.toOptions(s.credential); }
      } catch (e: any) { store.notify(e.message); this.flow = null; }
    }, 2500);
  }
  private async finish() {
    this.busy = true;
    try {
      const svc = (this.cred.services || []).length;
      const c = await store.api.ws("connector/options", { credential_id: this.cred.id, name: this.name,
        ...(svc ? { access: this.opts.access } : { readonly: !!this.opts.readonly }),
        ...(this.extShown() ? { external: !!this.opts.external } : {}),
        valid_until: this.opts.valid_until || "", permission_id: this.permissionId || null });
      store.notify(t("Gespeichert")); this.done(c);
    } catch (e: any) { store.notify(e.message); }
    this.busy = false;
  }
  private extShown() { return !!(ext().configured || ext().any_access || this.cred?.external); }

  private stepper() {
    const s1 = this.step === "creds";
    return html`<div class="steps"><span class=${s1 ? "on" : "done"}><span class="n">${s1 ? "1" : icon("check", 12)}</span> ${t("Anmelden")}</span>
      <span>›</span><span class=${s1 ? "" : "on"}><span class="n">2</span> ${t("Wofür darf der Zugang verwendet werden?")}</span></div>`;
  }

  private credsStep() {
    const k = this.connector;
    // Matrix: Anmeldung mit Gerät-Code, Sicherheitsschlüssel und Räume (matrix.ts), danach weiter mit den Rechten
    if (isMatrix(k)) return html`<lm-matrix-connect .connector=${k} .credential=${this.cred} .name=${this.name}
      @connected=${(e: CustomEvent) => this.toOptions(e.detail)} @abort=${(e: Event) => { e.stopPropagation(); void this.cancel(); }}></lm-matrix-connect>`;
    const ty = store.data?.credential_types?.[k.type] || {};
    const secret = new Set<string>([...(ty.secret || []), ...(k.secret || [])]);
    const c = this.cred;
    const bad = c?.check && !c.check.ok;
    const flowUi = k.login === "nextcloud_flow";
    return html`
      ${this.hint ? html`<div class="hint">${this.hint}</div>` : nothing}
      <label class="f"><span>${t("Name der Verbindung")}</span><input .value=${this.name} @input=${(e: any) => (this.name = e.target.value)}
        placeholder=${k.name}><span class="hint">${t("Verbindest du den Konnektor mehrfach (z. B. je Projekt ein Token), unterscheidest du die Verbindungen am Namen.")}</span></label>
      ${Object.keys(k.fixed || {}).length ? html`<div class="fixed">${Object.entries(k.fixed).map(([f, v]) => html`<div>${connectorFieldLabel(k, f)}: ${v}</div>`)}</div>` : nothing}
      ${!flowUi && !k.user_fields.length ? html`<div class="hint">${t("Hier ist nichts einzutragen – der Admin hat alles vorgegeben.")}</div>` : nothing}
      ${flowUi ? (this.flow ? html`<div class="msg">${icon(this.flow.status === "waiting" ? "hourglass" : "alert", 18)}<div>
            ${this.flow.status === "waiting" ? html`${t("Melde dich im neuen Fenster bei der Nextcloud an und erlaube den Zugriff. LLMitMir bekommt dann ein eigenes App-Passwort – dein Passwort sieht es nie.")}
              <div style="margin-top:6px"><a href=${this.flow.login} target="_blank" rel="noopener">${t("Anmeldeseite erneut öffnen")}</a></div>`
            : this.flow.status === "expired" ? t("Die Anmeldung hat zu lange gedauert. Bitte noch einmal versuchen.") : tb(this.flow.error) || t("Die Anmeldung ist fehlgeschlagen.")}</div></div>` : nothing)
      : k.user_fields.map((f: string) => html`<label class="f"><span>${connectorFieldLabel(k, f)}</span>
          <input type=${secret.has(f) ? "password" : "text"} autocomplete="off" placeholder=${c && secret.has(f) ? t("unverändert lassen") : (ty.placeholders || {})[f] || ""}
            .value=${this.fields[f] ?? (c && !secret.has(f) ? c.fields?.[f] || "" : "")}
            @input=${(e: any) => (this.fields = { ...this.fields, [f]: e.target.value })}></label>`)}
      ${store.data?.cred_policy?.tips?.[k.type] ? html`<div class="hint">${store.data.cred_policy.tips[k.type]}</div>` : nothing}
      ${bad ? html`<div class="msg err">${icon("alert", 18)}<div><b>${t("Die Prüfung ist fehlgeschlagen:")}</b> ${tb(c.check.message)}</div></div>` : nothing}
      <div class="row" style="flex-wrap:wrap">
        ${flowUi ? html`<button class="btn primary" ?disabled=${this.busy || (this.flow?.status === "waiting")} @click=${() => this.startFlow()}>${icon("cloud", 16)} ${c ? t("Neu anmelden") : t("Mit Nextcloud anmelden")}</button>`
          : html`<button class="btn primary" ?disabled=${this.busy} @click=${() => this.connect()}>${this.busy ? html`<lm-spark size="16"></lm-spark>` : icon("check", 16)} ${this.busy ? t("Prüfe …") : t("Verbinden und prüfen")}</button>`}
        ${c ? html`<button class="btn" ?disabled=${this.busy} @click=${() => this.toOptions(c)}>${bad ? t("Trotzdem weiter") : t("Anmeldedaten behalten, weiter")}</button>` : nothing}
        <button class="btn ghost" @click=${() => this.cancel()}>${t("Abbrechen")}</button></div>`;
  }

  /** GitLab: Projekte des Tokens wählen (nichts gewählt = alle); die Karte zeigt immer den aktuellen Stand aus dem Store. */
  private projectsOption(c: any) {
    const cur = (store.data?.credentials || []).find((x: any) => x.id === c.id) || c;
    const { shown, more } = projectNames(cur, 6);
    return html`<div class="f"><span>${t("Projekte")}</span>
      <div class="row" style="gap:8px"><span class="grow">${projectsSummary(cur)}${shown.length ? html`: ${shown.join(", ")}${more ? ` +${more}` : ""}` : nothing}</span>
        <button class="btn" @click=${() => void openGitlabProjects(cur, this)}>${icon("gitlab", 14)} ${t("Projekte wählen")}</button></div>
      <span class="hint">${t("Nur gewählte Projekte sind für das Modell freigegeben. Nichts gewählt: alle Projekte, die dein Token sehen darf.")}</span></div>`;
  }

  private optionsStep() {
    const c = this.cred; const o = this.opts;
    // Matrix: Rechte im Stil der übrigen Einrichtung (matrix.ts), gleiche Logik (finish, cancel)
    if (isMatrix(c)) return html`<lm-matrix-rights .credential=${c} .opts=${o} ?ext=${this.extShown()} ?busy=${this.busy} ?steps=${!this.optionsOnly}
      @change=${(e: CustomEvent) => (this.opts = { ...this.opts, ...e.detail })} @finish=${() => this.finish()}
      @abort=${(e: Event) => { e.stopPropagation(); void this.cancel(); }}></lm-matrix-rights>`;
    const svcDefs: Record<string, string> = store.data?.credential_types?.[c.type]?.services || {};
    const svc: string[] = c.services || [];
    const set = (patch: any) => (this.opts = { ...this.opts, ...patch });
    return html`
      ${c.check?.skipped || (c.type === "other" && !c.check) ? html`<div class="msg">${icon("info", 18)}<div>${t("Gespeichert. Für diese Verbindung gibt es keine automatische Prüfung.")}</div></div>`
        : c.check?.ok ? html`<div class="msg ok">${icon("check", 18)}<div>${t("Verbunden – die Anmeldung funktioniert.")}</div></div>` : nothing}
      ${svc.length ? html`<div class="svc">${svc.map(s => html`<span>${svcDefs[s] || s}</span>
          <select @change=${(e: any) => set({ access: { ...o.access, [s]: e.target.value } })}>
            <option value="read" ?selected=${(o.access?.[s] || "read") === "read"}>${t("nur lesen")}</option>
            <option value="write" ?selected=${o.access?.[s] === "write"}>${t("lesen und schreiben")}</option></select>`)}</div>
          <div class="hint">${t("„Nur lesen“ gilt wirklich: Die KI bekommt das Passwort nie und kann dann weder Mails senden, verschieben oder löschen noch Termine oder Kontakte anlegen, ändern oder löschen.")}</div>`
      : html`${[[true, t("Nur lesen (empfohlen)"), t("LLMitMir darf mit diesem Zugang nur lesen. Schreibende Aufrufe (Anlegen, Ändern, Löschen) und Werkbank-Befehle damit lehnt es ab.")],
                [false, t("Lesen und schreiben"), t("LLMitMir darf mit diesem Zugang auch ändern – jede schreibende Aktion fragt trotzdem vorher nach.")]].map(([v, l, d]) => html`
          <label class="opt ${!!o.readonly === v ? "on" : ""}"><input type="radio" name="ro" .checked=${!!o.readonly === v} @change=${() => set({ readonly: v })}>
            <div><b>${l}</b><div class="hint">${d}</div></div></label>`)}`}
      ${this.extShown() ? html`<label class="opt ${o.external ? "on" : ""}"><input type="checkbox" .checked=${!!o.external} @change=${(e: any) => set({ external: e.target.checked })}>
          <div><b>${t("Auch für externe Modelle freigeben")}</b><div class="hint">${t("Aus (Standard): Externe Modelle sehen diesen Zugang nicht. An: Was sie damit abrufen, geht an den externen Anbieter – das Passwort selbst nie.")}</div></div></label>` : nothing}
      ${hasProjectPick(c) ? this.projectsOption(c) : nothing}
      ${isMatrix(c) ? nothing : html`<label class="f"><span>${t("Gültig bis")} <span class="hint">(${t("optional")})</span></span>
        <input type="date" .value=${o.valid_until || ""} @input=${(e: any) => set({ valid_until: e.target.value })}>
        <span class="hint">${t("Läuft dein Token ab, warnt LLMitMir zwei Wochen vorher.")}</span></label>`}
      <div class="row" style="flex-wrap:wrap">
        <button class="btn primary" ?disabled=${this.busy} @click=${() => this.finish()}>${icon("check", 16)} ${t("Fertig")}</button>
        ${this.optionsOnly || isMatrix(c) ? nothing : html`<button class="btn ghost" @click=${() => (this.step = "creds")}>${t("Zurück")}</button>`}
        <button class="btn ghost" @click=${() => this.cancel()}>${t("Abbrechen")}</button></div>`;
  }

  render() {
    if (!this.connector) return nothing;
    // Matrix hat eine eigene Schrittanzeige (Anmelden, Sicherheitsschlüssel, Räume)
    const own = isMatrix(this.connector);
    return html`<div class="cf">${this.optionsOnly || own ? nothing : this.stepper()}${this.step === "creds" ? this.credsStep() : this.optionsStep()}</div>`;
  }
}

const styles = css`:host { display: block; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 360px), 1fr)); gap: 12px; align-items: start; }
  .kn { display: flex; flex-direction: column; gap: 10px; }
  .kn .head { display: flex; gap: 10px; align-items: center; }
  .kn .head.fold { cursor: pointer; border-radius: 10px; margin: -4px; padding: 4px; }
  .kn .head.fold:hover { background: var(--lm-hover); }
  .kn .head.fold:focus-visible { outline: 2px solid var(--lm-accent); outline-offset: 0; }
  .kn .chev { color: var(--lm-muted); flex: none; display: inline-flex; }
  .kn .ic { width: 36px; height: 36px; border-radius: 10px; display: grid; place-items: center; background: var(--lm-accent-soft); color: var(--lm-accent); flex: none; }
  .conn { border: 1px solid var(--lm-line); border-radius: 12px; padding: 10px 12px; display: grid; gap: 6px; background: var(--lm-bg); }
  .conn .row { flex-wrap: wrap; row-gap: 4px; }
  .conn .acts { display: flex; flex-wrap: wrap; gap: 4px; }
  .conn .acts .btn, .kn .more .btn { padding: 4px 10px; font-size: 12.5px; min-height: 30px; }
  .btn.tiny { padding: 2px 9px; font-size: 12px; border-radius: 8px; min-height: 26px; }`;

@safeElement("lm-connectors")
export class ConnectorsPage extends StoreElement {
  /** In der Plugins-Seite eingebettet: ohne eigene Überschrift. */
  @property({ type: Boolean }) embedded = false;
  /** Offenes Formular: "<connector>:new" (ohne Chat einrichten), "<credential>" (Anmeldedaten) oder "<credential>:opts" (Rechte). */
  @state() private open = "";
  /** Id der Verbindung, die im offenen Formular „neue Verbindung“ gerade entsteht (die Liste zeigt sie nicht doppelt). */
  @state() private creating = "";
  /** Konnektoren, die die Person aufgeklappt hat (nicht gespeichert: beim nächsten Öffnen der Seite sind sie wieder zu). */
  @state() private expanded: ReadonlySet<string> = new Set();
  /** Matrix-Verbindungen, bei denen die Skill-Zuordnung unter der Karte offen ist (die anderen zeigen sie immer). */
  @state() private skillsOpen: ReadonlySet<string> = new Set();
  /** Konnektoren, bei denen die Person „Alle N anzeigen“ gewählt hat (gemerkt im Browser, conngroups.ts). */
  @state() private showAll: ReadonlySet<string> = loadShown();
  static styles = [base, styles, groupCss];
  disconnectedCallback() { super.disconnectedCallback(); closeOverlays(this); }  // die Projektauswahl hängt an body und geht sonst nicht mit

  private flipAll(kid: string) {
    this.showAll = toggled(this.showAll, kid);
    saveShown(this.showAll);
  }

  /** Wer ein Formular öffnet, hat die Karte offen: sie bleibt es, wenn das Formular schließt (auch nach dem Verbinden). */
  willUpdate(ch: Map<string, any>) {
    if (!ch.has("open")) return;
    if (!this.open.endsWith(":new")) this.creating = "";  // Formular zu (Fertig, Abbrechen): ab jetzt normal in der Liste
    const kid = openConnector(this.open, id => (store.data?.credentials || []).find((c: any) => c.id === id)?.connector_id);
    if (kid && !this.expanded.has(kid)) this.expanded = new Set([...this.expanded, kid]);
  }

  private async disconnect(k: any, c: any) {
    const sk = skillsOf(store.data?.skills || [], c.id);
    if (!(await confirmDialog(t("Verbindung {name} trennen? Der Zugang wird gelöscht; Aufgaben und Skills, die ihn nutzen, gehen dann nicht mehr.", { name: `„${c.name}“` })
      + (sk.length ? " " + t("Die Skills {names} bleiben erhalten, sind dann aber keiner Verbindung mehr zugeordnet.", { names: sk.map((s: any) => `„${s.name}“`).join(", ") }) : ""), t("Trennen")))) return;
    try { await store.api.ws("connector/disconnect", { credential_id: c.id }); await store.load(); store.notify(t("Getrennt")); } catch (e: any) { store.notify(e.message); }
  }

  /** GitLab: welche Projekte des Tokens LLMitMir nutzen darf (Auswahl-Dialog; nichts gewählt = alle). */
  private projectsRow(c: any) {
    const { shown, more } = projectNames(c);
    return html`<div class="row" style="gap:8px"><span class="hint grow">${icon("gitlab", 13)} ${projectsSummary(c)}${shown.length ? html`: ${shown.join(", ")}${more ? ` +${more}` : ""}` : nothing}</span>
      <button class="btn tiny" @click=${() => void openGitlabProjects(c, this)}>${t("Projekte wählen")}</button></div>`;
  }

  private connection(k: any, c: any) {
    const bad = c.check && !c.check.ok;
    const sk = skillsOf(store.data?.skills || [], c.id);
    if (this.open === c.id || this.open === `${c.id}:opts`) {
      const form = html`<lm-connector-form .connector=${k} .credential=${c} ?optionsOnly=${this.open === `${c.id}:opts`}
        @done=${async () => { this.open = ""; await store.load(); }} @cancel=${() => (this.open = "")}></lm-connector-form>`;
      // Matrix bringt beim Neu-Anmelden einen eigenen Rahmen mit (Schrittliste)
      return isMatrix(c) ? form : html`<div class="conn">${form}</div>`;
    }
    if (isMatrix(c)) {
      // Variante B (Nutzer, 30.11.2026): Verbindung als Schlüsselanhänger, eigene Karte in matrix.ts
      const manage = this.skillsOpen.has(c.id);
      return html`<lm-matrix-card .credential=${c} .skills=${sk} .rights=${rightsText(c) + (c.external ? ` · ${t("extern frei")}` : ` · ${t("externe Modelle gesperrt")}`)}
        @matrix-reconnect=${() => (this.open = c.id)} @matrix-rights=${() => (this.open = `${c.id}:opts`)}
        @matrix-skills=${() => (this.skillsOpen = flipped(this.skillsOpen, c.id))}
        @matrix-new=${() => (this.open = `${k.id}:new`)} @matrix-disconnect=${() => this.disconnect(k, c)}></lm-matrix-card>
        ${manage ? html`<div class="conn"><lm-skill-links .credential=${c}></lm-skill-links></div>` : nothing}`;
    }
    return html`<div class="conn">
      <div class="row"><b class="grow ellipsis">${c.name}</b>
        ${c.setup_pending ? html`<span class="chip warn" title=${t("Räume und Rechte festlegen, dann „Fertig“.")}>${t("Einrichtung nicht abgeschlossen")}</span>`
          : bad ? html`<span class="chip err" title=${tb(c.check.message)}>${icon("alert", 13)} ${t("Anmeldung prüfen")}</span>` : html`<span class="chip ok">${icon("check", 13)} ${t("verbunden")}</span>`}</div>
      <div class="hint">${icon("shield", 13)} ${rightsText(c)}${c.external ? ` · ${t("extern frei")}` : ""}${c.valid_until ? ` · ${t("bis")} ${c.valid_until.split("-").reverse().join(".")}` : ""}</div>
      ${bad ? html`<div class="hint" style="color:var(--lm-err)">${tb(c.check.message)}</div>` : nothing}
      ${hasProjectPick(c) ? this.projectsRow(c) : nothing}
      <lm-skill-links .credential=${c}></lm-skill-links>
      <div class="acts">
        <button class="btn" @click=${() => (this.open = c.id)}>${icon("edit", 14)} ${isMatrix(c) ? t("Neu anmelden") : t("Anmeldedaten")}</button>
        <button class="btn" @click=${() => (this.open = `${c.id}:opts`)}>${icon("shield", 14)} ${t("Rechte")}</button>
        <button class="btn ghost" @click=${() => navigate(`/credential/${c.id}/connector`)}>${icon("key", 14)} ${t("Zugang")}</button>
        <button class="btn ghost danger" @click=${() => this.disconnect(k, c)}>${t("Trennen")}</button></div></div>`;
  }

  private newForm(k: any) {
    // vergebene Namen zählen weiter: „GitLab (3)“, nie „GitLab (2)“ ein zweites Mal (freeName, Befund 21.12.2026)
    const taken = (store.data?.credentials || []).map((c: any) => c.name);
    const form = html`<lm-connector-form .connector=${k} .suggested=${freeName(k.name, taken)}
      @created=${(e: CustomEvent) => (this.creating = e.detail?.id || "")}
      @done=${async () => { this.open = ""; await store.load(); }} @cancel=${() => (this.open = "")}></lm-connector-form>`;
    return isMatrix(k) ? form : html`<div class="conn">${form}</div>`;  // Matrix: eigener Rahmen mit Schrittliste
  }

  private card(k: any) {
    // nach Name sortiert, wie unter Zugänge (conngroups.ts)
    const conns: any[] = groupConnections(store.data?.credentials || [], [k]).find(g => g.id === k.id)?.items || [];
    // Viele Verbindungen: die ersten drei, der Rest hinter „Alle N anzeigen“ – Warnungen und offene Formulare bleiben sichtbar
    const all = this.showAll.has(k.id);
    const listed = listedConnections(conns, this.open === `${k.id}:new`, this.creating);  // läuft gerade unten im Formular
    const vis = visibleItems(listed, all, (c: any) => needsAttention(c) || this.open === c.id || this.open === `${c.id}:opts`);
    // Mit Verbindungen standardmäßig eingeklappt: nur die Kopfzeile. Ein Klick darauf (oder Enter/Leertaste) klappt auf und zu.
    const foldable = conns.length > 0;
    const open = isExpanded(k.id, conns.map((c: any) => c.id), this.open, this.expanded);
    const flip = () => (this.expanded = toggled(this.expanded, k.id));
    const problem = !open && conns.some((c: any) => c.setup_pending || (c.check && !c.check.ok));  // eine Warnung soll nicht im zugeklappten Kasten verschwinden
    return html`<div class="card kn">
      <div class="head ${foldable ? "fold" : ""}" role=${foldable ? "button" : nothing} tabindex=${foldable ? "0" : nothing} aria-expanded=${foldable ? String(open) : nothing}
        title=${foldable ? (open ? t("Zuklappen") : t("Aufklappen")) : nothing}
        @click=${foldable ? (e: Event) => { if (!(e.target as HTMLElement).closest(FOLD_IGNORE)) flip(); } : nothing}
        @keydown=${foldable ? (e: KeyboardEvent) => { if ((e.key === "Enter" || e.key === " ") && e.target === e.currentTarget) { e.preventDefault(); flip(); } } : nothing}>
        <div class="ic">${icon(connectorIcon(k), 20)}</div>
        <div class="grow"><b>${k.name}</b><div class="hint">${conns.length ? countText(conns.length) : t("nicht verbunden")}</div></div>
        ${problem ? html`<span class="chip warn">${icon("alert", 13)} ${t("Anmeldung prüfen")}</span>` : nothing}
        ${foldable ? html`<span class="chev">${icon(open ? "down" : "right", 18)}</span>` : nothing}</div>
      ${open ? html`${k.description ? html`<div class="hint">${k.description}</div>` : nothing}
      ${k.mcp_tools ? html`<div class="hint">${icon("mdi:connection", 13)} ${t("MCP-Server mit {n} Werkzeugen", { n: k.mcp_tools.length })}${k.mcp_tools.length ? `: ${k.mcp_tools.slice(0, 6).join(", ")}${k.mcp_tools.length > 6 ? " …" : ""}` : ""}</div>` : nothing}
      ${(k.rules || []).length ? html`<div class="hint">${icon("shield", 13)} ${t("Datenregeln:")} ${k.rules.map((r: any) => r.name + (r.scope ? ` (${r.scope})` : "")).join(", ")}</div>` : nothing}
      ${vis.shown.map((c: any) => this.connection(k, c))}
      ${moreToggle(vis.foldable, listed.length, all, () => this.flipAll(k.id))}
      ${this.open === `${k.id}:new` ? this.newForm(k)
        : html`<div class="row more" style="flex-wrap:wrap">
          <!-- Einrichten direkt hier im Formular (Nutzer, 30.11.2026: die Variante mit geführtem Chat entfällt auf dieser Seite) -->
          <button class="btn ${conns.length ? "" : "primary"}" @click=${() => (this.open = `${k.id}:new`)}>${icon("plus", 16)} ${conns.length ? t("Weitere Verbindung") : t("Verbinden")}</button></div>`}` : nothing}
    </div>`;
  }

  render() {
    const ks: any[] = store.data?.connectors || [];
    return html`<div class=${this.embedded ? "" : "page"}>${this.embedded ? nothing : html`<h1>${t("Konnektoren")}</h1>`}
      <p class="hint">${t("Konnektoren hat der Admin vorbereitet: Adresse und Einstellungen stehen fest, du verbindest nur dein eigenes Konto – auch mehrfach, z. B. mit je einem Token für verschiedene Projekte.")}</p>
      ${ks.length ? html`<div class="grid">${ks.map(k => this.card(k))}</div>` : html`<div class="hint">${t("Der Admin hat noch keine Konnektoren eingerichtet.")}</div>`}</div>`;
  }
}

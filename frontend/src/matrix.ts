// Matrix (Element): Verbinden mit Gerät-Code, Sicherheitsschlüssel einmal, Entsperren/Sperren und Raumauswahl
// (Backend: matrix_auth.py, matrix_client.py, ws.py matrix/*; ADR-0014). Gilt in beiden Ansichten.
// Ablauf beim Verbinden: 1. „Mit <Konnektor> anmelden“ – Code und Link, im Browser bestätigen. 2. Sicherheitsschlüssel aus
// Element und ein eigenes Entsperr-Kennwort. 3. Räume wählen. Danach geht es im Formular des Konnektors mit den Rechten weiter.
import { css, html, nothing } from "lit";
import { property, state } from "lit/decorators.js";
import { StoreElement, base, icon, safeElement, copyText, menuItemStyles } from "./ui";
import { nextName } from "./credmenu";
import { store } from "./api";
import { t, tb } from "./i18n";
import { AutoSave } from "./autosave";
import { showSaveState } from "./undobar";
import { showCheckResult } from "./checkdialog";

export const MATRIX_LOGIN = "matrix_device";
export const MIN_PASSPHRASE = 10;   // wie matrix_vault.MIN_PASSPHRASE

/** Ist das ein Matrix-Konnektor bzw. ein Matrix-Zugang? */
export const isMatrix = (x: any) => x?.login === MATRIX_LOGIN || x?.type === "matrix";

/** Fehler im Formular für Kennwort und Wiederholung (leer = in Ordnung). Ohne DOM testbar. */
export function passphraseProblem(p: string, again: string): string {
  if ((p || "").length < MIN_PASSPHRASE) return t("Das Entsperr-Kennwort braucht mindestens {n} Zeichen.", { n: MIN_PASSPHRASE });
  if (p !== again) return t("Die beiden Kennwörter stimmen nicht überein.");
  return "";
}

/** Ergebnis der Einrichtung in einem Satz. */
/** Art eines Raums für die Liste: Direktchat (laut Server, m.direct) oder Gruppe mit Mitgliederzahl. */
export function roomKind(r: { direct?: boolean; members?: number }): string {
  if (r.direct) return t("Direktchat");
  return r.members === 1 ? t("nur du") : t("{n} Mitglieder", { n: r.members ?? 0 });
}

export function setupSummary(r: { verified?: boolean; imported?: number; failed?: number }): string {
  const parts = [r.verified ? t("Das Gerät „LLMitMir“ ist bestätigt.") : t("Das Gerät „LLMitMir“ ist noch nicht bestätigt – neue verschlüsselte Nachrichten kann es dann nicht lesen.")];
  if (r.imported) parts.push(t("{n} Schlüssel aus der Sicherung übernommen.", { n: r.imported }));
  if (r.failed) parts.push(t("{n} Einträge der Sicherung ließen sich nicht lesen.", { n: r.failed }));
  return parts.join(" ");
}

/** Meldung zu einem Fehler bei Anmeldung oder Einrichtung – nie leer. „Unbekannte Anmeldung“ heißt: Home Assistant wurde
 *  neu gestartet, die laufende Anmeldung ist weg. Ohne DOM testbar. */
export function setupError(message: string | undefined | null): string {
  const m = String(message || "");
  if (/Unbekannte Matrix-Anmeldung|Unknown Matrix sign-in/.test(m))
    return t("Die Anmeldung ist abgelaufen (Home Assistant wurde neu gestartet). Bitte noch einmal anmelden.");
  return tb(m) || t("Die Einrichtung ist fehlgeschlagen – bitte noch einmal versuchen.");
}

async function check(c: any) {
  try { const r = await store.api.ws("credential/check", { credential_id: c.id }); await showCheckResult(c.id, c.name, null, r); }
  catch (e: any) { store.notify(e.message); }
}

const css_ = css`:host { display: block; }
  .mx { display: grid; gap: 10px; }
  .msg { display: flex; gap: 10px; align-items: flex-start; padding: 10px 12px; border-radius: 10px; background: var(--lm-side); font-size: 13.5px; line-height: 1.45; }
  .msg.err { color: var(--lm-err); } .msg.ok { color: var(--lm-ok); }
  .code { font-family: var(--lm-mono); font-size: 26px; letter-spacing: .12em; font-weight: 700; padding: 8px 14px; border-radius: 10px;
    background: var(--lm-bg); border: 1px solid var(--lm-line); display: inline-block; user-select: all; }
  .codebox { display: grid; gap: 8px; justify-items: start; }
  .rooms { display: grid; gap: 6px; max-height: 360px; overflow: auto; }
  .room { display: flex; gap: 10px; align-items: center; padding: 8px 10px; border: 1px solid var(--lm-line); border-radius: 10px; }
  .room.on { border-color: var(--lm-accent); background: var(--lm-accent-soft); }
  .room input { width: auto; }
  .status { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
  .status .btn { padding: 4px 10px; font-size: 12.5px; min-height: 30px; }
  .status input { max-width: 240px; }
  .loading { display: flex; gap: 8px; align-items: center; padding: 14px 4px; color: var(--lm-muted); font-size: 13.5px; }
  .chips { display: flex; flex-wrap: wrap; gap: 6px; }
  .rchip { display: inline-flex; gap: 6px; align-items: center; border: 1px solid var(--lm-accent); background: var(--lm-accent-soft);
    color: var(--lm-text); border-radius: 999px; padding: 3px 10px; font-size: 12.5px; cursor: pointer; max-width: 100%; }
  .rchip span { opacity: .6; } .rchip:hover span { opacity: 1; }
  .rchip.left { border-color: var(--lm-warn); background: transparent; }
  .steps { display: flex; gap: 8px; font-size: 12.5px; color: var(--lm-muted); align-items: center; flex-wrap: wrap; }
  .steps .n { width: 20px; height: 20px; border-radius: 50%; display: inline-grid; place-items: center; background: var(--lm-side); font-size: 11.5px; font-weight: 600; }
  .steps .on { color: var(--lm-text); font-weight: 600; } .steps .on .n { background: var(--lm-accent); color: var(--lm-on-accent); }
  .steps .done .n { background: var(--lm-accent-soft); color: var(--lm-accent); }`;

/** Verbinden: Gerät-Code, Sicherheitsschlüssel, Räume. Meldet ``connected`` (detail = Zugang) oder ``abort``. */
@safeElement("lm-matrix-connect")
export class MatrixConnect extends StoreElement {
  @property({ attribute: false }) connector: any = null;
  @property({ attribute: false }) credential: any = null;
  @property() name = "";
  @state() private phase: "start" | "code" | "setup" | "rooms" = "start";
  @state() private flow: any = null;
  @state() private status = "";
  @state() private error = "";
  @state() private busy = false;
  @state() private recovery = "";
  @state() private pass = "";
  @state() private pass2 = "";
  @state() private result: any = null;
  private timer: number | undefined;
  static styles = [base, css_];

  disconnectedCallback() { super.disconnectedCallback(); window.clearTimeout(this.timer); }

  private async start() {
    this.busy = true; this.error = "";
    const win = window.open("about:blank", "_blank");  // sofort öffnen, sonst blockt der Browser das Fenster
    try {
      const r = await store.api.ws("matrix/login_start", { connector_id: this.connector.id, credential_id: this.credential?.id || null, name: this.name || null });
      const url = r.verification_uri_complete || r.verification_uri;
      if (win) { try { win.opener = null; } catch { /* egal */ } win.location.href = url; } else window.open(url, "_blank", "noopener");
      this.flow = r; this.status = "waiting"; this.phase = "code"; this.poll();
    } catch (e: any) { win?.close(); this.error = tb(e.message); }
    this.busy = false;
  }
  private poll() {
    window.clearTimeout(this.timer);
    this.timer = window.setTimeout(async () => {
      if (!this.flow) return;
      try {
        const s = await store.api.ws("matrix/login_status", { flow_id: this.flow.flow_id });
        this.status = s.status;
        if (s.status === "waiting") return this.poll();
        if (s.status === "confirmed") { this.flow = { ...this.flow, user_id: s.user_id }; this.phase = "setup"; return; }
        this.error = s.status === "expired" ? t("Der Code ist abgelaufen. Bitte noch einmal anmelden.") : tb(s.error) || t("Die Anmeldung ist fehlgeschlagen.");
        this.phase = "start";
      } catch (e: any) { this.error = setupError(e?.message); this.phase = "start"; this.flow = null; }
    }, 3000);
  }
  private async setup() {
    const bad = passphraseProblem(this.pass, this.pass2);
    if (bad) { this.error = bad; return; }
    if (!this.recovery.trim()) { this.error = t("Bitte den Wiederherstellungsschlüssel eingeben."); return; }
    this.busy = true; this.error = "";
    try {
      const r = await store.api.ws("matrix/setup", { flow_id: this.flow.flow_id, passphrase: this.pass, recovery_key: this.recovery });
      this.recovery = ""; this.pass = ""; this.pass2 = "";  // nichts davon bleibt in der Oberfläche
      this.result = r; this.phase = "rooms";
      await store.load();
      void check(r.credential);  // Prüf-Anzeige wie bei den anderen Zugängen
    } catch (e: any) {
      // Test mit echtem Server (30.11.2026): Die Einrichtung lief durch, die Antwort kam aber nicht an – dann fragen,
      // ob der Zugang schon da ist, und mit den Räumen weitermachen statt hängen zu bleiben.
      if (!(await this.recover())) {
        this.error = setupError(e?.message);
        if (/Unbekannte Matrix-Anmeldung|Unknown Matrix sign-in/.test(String(e?.message || ""))) { this.phase = "start"; this.flow = null; }
      }
    }
    this.busy = false;
  }
  private async recover(): Promise<boolean> {
    try {
      const s = await store.api.ws("matrix/login_status", { flow_id: this.flow.flow_id });
      if (s.status !== "done" || !s.credential_id) return false;
      await store.load();
      const c = (store.data?.credentials || []).find((x: any) => x.id === s.credential_id);
      if (!c) return false;
      this.recovery = ""; this.pass = ""; this.pass2 = "";
      this.result = { credential: c }; this.phase = "rooms"; this.error = "";
      return true;
    } catch { return false; }
  }
  private async abort() {
    window.clearTimeout(this.timer);
    if (this.flow && this.phase !== "rooms") { try { await store.api.ws("matrix/login_status", { flow_id: this.flow.flow_id, cancel: true }); } catch { /* egal */ } }
    this.recovery = ""; this.pass = ""; this.pass2 = "";
    this.dispatchEvent(new CustomEvent("abort", { bubbles: true, composed: true }));
  }
  private next() {
    const c = (store.data?.credentials || []).find((x: any) => x.id === this.result?.credential?.id) || this.result?.credential;
    this.dispatchEvent(new CustomEvent("connected", { detail: c, bubbles: true, composed: true }));
  }

  private stepper() {
    const order = ["start", "setup", "rooms"];
    const cur = Math.max(0, order.indexOf(this.phase === "code" ? "start" : this.phase));
    const steps = [t("Anmelden"), t("Schlüssel"), t("Räume")];
    return html`<div class="steps">${steps.map((s, i) => html`<span class=${i === cur ? "on" : i < cur ? "done" : ""}><span class="n">${i < cur ? icon("check", 12) : String(i + 1)}</span> ${s}</span>${i < steps.length - 1 ? html`<span>›</span>` : nothing}`)}</div>`;
  }

  private body() {
    const k = this.connector;
    if (this.phase === "start") return html`
      <div class="hint">${t("LLMitMir meldet sich als eigenes Gerät „LLMitMir“ in deinem Matrix-Konto an. Du bestätigst das im Browser mit deinem Konto – dein Passwort sieht LLMitMir nie. Abmelden kannst du das Gerät jederzeit in der Kontoverwaltung deines Matrix-Servers.")}</div>
      ${k?.fixed?.url ? html`<div class="hint">${t("Server")}: <span class="mono">${k.fixed.url}</span></div>` : nothing}
      <div class="row" style="flex-wrap:wrap"><button class="btn primary" ?disabled=${this.busy} @click=${() => this.start()}>
        ${this.busy ? html`<lm-spark size="16"></lm-spark>` : icon("mdi:forum-outline", 16)} ${this.credential ? t("Neu anmelden") : t("Mit {name} anmelden", { name: k?.name || "Matrix" })}</button>
        <button class="btn ghost" @click=${() => this.abort()}>${t("Abbrechen")}</button></div>`;
    if (this.phase === "code") {
      const f = this.flow;
      return html`<div class="codebox">
        <div class="hint">${t("Im neuen Fenster: mit deinem Konto anmelden und diesen Code bestätigen.")}</div>
        <span class="code" aria-label=${t("Code")}>${f.user_code}</span>
        <div class="row" style="flex-wrap:wrap">
          <a class="btn" href=${f.verification_uri_complete || f.verification_uri} target="_blank" rel="noopener noreferrer">${icon("external", 16)} ${t("Anmeldeseite öffnen")}</a>
          <button class="btn ghost" @click=${() => { copyText(f.user_code); store.notify(t("Kopiert")); }}>${icon("copy", 16)} ${t("Code kopieren")}</button></div>
        <div class="msg">${html`<lm-spark size="16"></lm-spark>`}<div>${t("Warte auf die Bestätigung …")}</div></div>
        <button class="btn ghost" @click=${() => this.abort()}>${t("Abbrechen")}</button></div>`;
    }
    if (this.phase === "setup") return html`
      <div class="msg ok">${icon("check", 18)}<div>${t("Angemeldet als {user}.", { user: this.flow?.user_id || "?" })}</div></div>
      <label class="f"><span>${t("Wiederherstellungsschlüssel aus Element")}</span>
        <input type="password" autocomplete="off" spellcheck="false" .value=${this.recovery} @input=${(e: any) => (this.recovery = e.target.value)}
          placeholder="EsTc 1234 …">
        <span class="hint">${t("Steht in Element unter Einstellungen → Verschlüsselung (Encryption) als Wiederherstellungsschlüssel (Recovery key, 48 Zeichen in Vierergruppen). Hast du ihn nicht mehr: dort „Wiederherstellungsschlüssel ändern“ wählen – Element zeigt einen neuen, den du sicher ablegst. Eine Sicherheitsphrase geht auch. LLMitMir braucht ihn nur jetzt: Damit bestätigt es sein Gerät und übernimmt die Schlüssel älterer Nachrichten. Gespeichert wird er nicht.")}</span></label>
      <div class="two"><label class="f"><span>${t("Entsperr-Kennwort")}</span>
          <input type="password" autocomplete="new-password" .value=${this.pass} @input=${(e: any) => (this.pass = e.target.value)}></label>
        <label class="f"><span>${t("Kennwort wiederholen")}</span>
          <input type="password" autocomplete="new-password" .value=${this.pass2} @input=${(e: any) => (this.pass2 = e.target.value)}></label></div>
      <div class="hint">${t("Damit liegen die Schlüssel nur verschlüsselt auf dem Server. Nach jedem Neustart von Home Assistant entsperrst du den Zugang mit diesem Kennwort – leg es am besten in deinem Passwortmanager ab. Vergessen heißt: neu verbinden.")}</div>
      <div class="row" style="flex-wrap:wrap"><button class="btn primary" ?disabled=${this.busy} @click=${() => this.setup()}>
        ${this.busy ? html`<lm-spark size="16"></lm-spark>` : icon("lock", 16)} ${this.busy ? t("Richte ein …") : t("Einrichten")}</button>
        <button class="btn ghost" @click=${() => this.abort()}>${t("Abbrechen")}</button></div>`;
    return html`
      <div class="msg ${this.result?.verified ? "ok" : ""}">${icon(this.result?.verified ? "check" : "info", 18)}<div>${setupSummary(this.result || {})}</div></div>
      <lm-matrix-rooms .credential=${this.result?.credential}></lm-matrix-rooms>
      <div class="row"><button class="btn primary" @click=${() => this.next()}>${t("Weiter")}</button></div>`;
  }

  render() {
    if (!this.connector) return nothing;
    return html`<div class="mx">${this.stepper()}
      ${this.error ? html`<div class="msg err">${icon("alert", 18)}<div>${this.error}</div></div>` : nothing}
      ${this.body()}</div>`;
  }
}

/** Räume eines Matrix-Zugangs freigeben (opt-in). Jeder Haken speichert sofort, mit „Rückgängig“ (autosave.ts). */
@safeElement("lm-matrix-rooms")
export class MatrixRooms extends StoreElement {
  @property({ attribute: false }) credential: any = null;
  @state() private rooms: any[] | null = null;
  @state() private error = "";
  @state() private q = "";
  private allowed: string[] = [];
  private saver = new AutoSave({
    save: async (_key, value) => { await store.api.ws("matrix/rooms_save", { credential_id: this.credential.id, rooms: value }); await store.load(); },
    apply: (_key, value) => { this.allowed = [...value]; this.requestUpdate(); },
    confirm: async () => true,
    conflict: () => { void this.load(); },
    onState: (s, sv) => showSaveState(s, sv),
    label: () => t("Räume"),
  });
  static styles = [base, css_];

  connectedCallback() { super.connectedCallback(); void this.load(); }
  disconnectedCallback() { super.disconnectedCallback(); void this.saver.flush(); }

  private async load() {
    if (!this.credential?.id) return;
    try {
      const r = await store.api.ws("matrix/rooms", { credential_id: this.credential.id });
      this.rooms = r.rooms; this.allowed = r.rooms.filter((x: any) => x.allowed).map((x: any) => x.id); this.error = "";
    } catch (e: any) { this.error = tb(e.message); this.rooms = []; }
  }
  /** Die gewählten Räume als kleine Chips – auch wenn die Suche gerade anderes zeigt. Ein Klick wählt ab. */
  private chosen() {
    const byId = new Map((this.rooms || []).map(r => [r.id, r]));
    const sel = this.allowed.map(id => byId.get(id) || { id, name: id });
    if (!sel.length) return nothing;
    return html`<div class="chips" aria-label=${t("Freigegebene Räume")}>${sel.map((r: any) => html`<button class="rchip ${r.left ? "left" : ""}"
      title=${t("Abwählen")} @click=${() => this.toggle(r.id, false)}>${r.name}<span aria-hidden="true">×</span></button>`)}</div>`;
  }
  private toggle(id: string, on: boolean) {
    const prev = [...this.allowed];
    const next = on ? [...prev.filter(x => x !== id), id] : prev.filter(x => x !== id);
    this.allowed = next; this.requestUpdate();
    this.saver.change("rooms", next, prev, { label: t("Räume") });
  }

  render() {
    if (this.rooms === null) return html`<div class="loading"><lm-spark size="16"></lm-spark> ${t("Lade Räume …")}</div>`;
    const q = this.q.trim().toLowerCase();
    const list = this.rooms.filter(r => !q || `${r.name} ${r.alias}`.toLowerCase().includes(q));
    return html`<div class="mx">
      <div class="hint">${t("Welche Räume und Direktchats darf LLMitMir sehen? Am Anfang ist keiner freigegeben. Was du anhakst, gilt sofort.")}</div>
      ${this.error ? html`<div class="msg err">${icon("alert", 18)}<div>${this.error}</div></div>` : nothing}
      ${this.chosen()}
      ${this.rooms.length > 8 ? html`<input type="search" placeholder=${t("Räume filtern")} .value=${this.q} @input=${(e: any) => (this.q = e.target.value)}>` : nothing}
      <div class="rooms">${list.map(r => {
        const on = this.allowed.includes(r.id);
        return html`<label class="room ${on ? "on" : ""}"><input type="checkbox" .checked=${on} @change=${(e: any) => this.toggle(r.id, e.target.checked)}>
          <span class="grow"><b>${r.name}</b><div class="hint">${r.left ? t("nicht mehr Mitglied (verlassen oder gelöscht)") : roomKind(r)}${r.alias ? ` · ${r.alias}` : ""}</div></span>
          ${r.left ? html`<span class="chip warn">${t("verlassen")}</span>` : nothing}
          ${r.encrypted ? html`<span class="chip" title=${t("Ende-zu-Ende-verschlüsselt")}>${icon("lock", 12)} ${t("verschlüsselt")}</span>` : nothing}</label>`;
      })}${list.length ? nothing : html`<div class="hint">${t("Keine Räume gefunden.")}</div>`}</div></div>`;
  }
}

/** Zustand einer Matrix-Verbindung auf der Seite der Konnektoren: gesperrt/entsperrt, Entsperren, Sperren, Räume, Prüfen.
 *  Menü ⋯ wie in der Zugangsliste: Umbenennen, „Weiteres Gerät verbinden“ statt Duplizieren (eine Kopie wäre dasselbe Gerät
 *  ohne Schlüssel – das Backend lehnt sie ab), Trennen. Die beiden letzten meldet es als matrix-new / matrix-disconnect. */
@safeElement("lm-matrix-status")
export class MatrixStatus extends StoreElement {
  @property({ attribute: false }) credential: any = null;
  @state() private unlocked: boolean | null = null;
  @state() private pass = "";
  @state() private busy = false;
  @state() private showRooms = false;
  @state() private renaming = false;
  static styles = [base, css_, menuItemStyles, css`.top { display: flex; gap: 8px; align-items: center; } .top .grow { min-width: 0; }
    .top input { max-width: 260px; }`];

  connectedCallback() { super.connectedCallback(); void this.refresh(); }
  private async refresh() {
    try { const s = await store.api.ws("matrix/status"); this.unlocked = !!s?.[this.credential?.id]?.unlocked; }
    catch { this.unlocked = false; }
  }
  private async unlock() {
    if (!this.pass) return;
    this.busy = true;
    try {
      await store.api.ws("matrix/unlock", { credential_id: this.credential.id, passphrase: this.pass });
      this.pass = ""; this.unlocked = true; store.notify(t("Entsperrt"));
    } catch (e: any) { store.notify(tb(e.message)); }
    this.busy = false;
  }
  private fire(name: string) { this.dispatchEvent(new CustomEvent(name, { bubbles: true, composed: true })); }
  private startRename() {
    this.renaming = true;
    this.updateComplete.then(() => { const i = this.renderRoot.querySelector("input.rn") as HTMLInputElement | null; i?.focus(); i?.select(); });
  }
  private async finishRename(value: string, save: boolean) {
    if (!this.renaming) return;   // Enter und der folgende Fokusverlust speichern nur einmal
    this.renaming = false;
    const name = nextName(this.credential.name || "", value);
    if (!save || name === null) return;
    try { await store.api.ws("credential/rename", { credential_id: this.credential.id, name, via_connector: true }); await store.load(); store.notify(t("Umbenannt")); }
    catch (e: any) { store.notify(tb(String(e?.message || e))); }
  }
  private async lock() {
    this.busy = true;
    try { await store.api.ws("matrix/lock", { credential_id: this.credential.id }); this.unlocked = false; this.showRooms = false; store.notify(t("Gesperrt")); }
    catch (e: any) { store.notify(tb(e.message)); }
    this.busy = false;
  }

  render() {
    const c = this.credential; if (!c) return nothing;
    const n = (c.rooms || []).length;
    if (this.unlocked === null) return nothing;
    return html`<div class="mx">
      <div class="top"><div class="hint grow ellipsis">${icon("mdi:forum-outline", 13)} ${c.fields?.user_id || ""} · ${n === 1 ? t("1 Raum freigegeben") : t("{n} Räume freigegeben", { n })}</div>
        <lm-menu direction="down" align="right"><button slot="trigger" class="iconbtn" title=${t("Mehr")} aria-label=${t("Mehr")}>${icon("dots", 18)}</button>
          <button class="mi" data-close @click=${() => this.startRename()}>${icon("edit", 18)} ${t("Umbenennen")}</button>
          <button class="mi" data-close title=${t("Eine Kopie gibt es bei Matrix nicht: Jede Verbindung ist ein eigenes Gerät mit eigener Anmeldung.")}
            @click=${() => this.fire("matrix-new")}>${icon("plus", 18)} ${t("Weiteres Gerät verbinden")}</button>
          <div class="msep"></div>
          <button class="mi" style="color:var(--lm-err)" data-close @click=${() => this.fire("matrix-disconnect")}>${icon("trash", 18)} ${t("Trennen")}</button>
        </lm-menu></div>
      ${this.renaming ? html`<input class="rn" .value=${c.name || ""} maxlength="80" aria-label=${t("Umbenennen")}
          @keydown=${(e: KeyboardEvent) => { if (e.key === "Enter") this.finishRename((e.target as HTMLInputElement).value, true);
            else if (e.key === "Escape") { e.preventDefault(); this.finishRename("", false); } }}
          @blur=${(e: Event) => this.finishRename((e.target as HTMLInputElement).value, true)}>` : nothing}
      ${this.unlocked ? html`<div class="status"><span class="chip ok">${icon("mdi:lock-open-variant-outline", 12)} ${t("entsperrt")}</span>
          <button class="btn" @click=${() => (this.showRooms = !this.showRooms)}>${icon("mdi:forum-outline", 14)} ${t("Räume")}</button>
          <button class="btn" ?disabled=${this.busy} @click=${() => check(c)}>${icon("shield", 14)} ${t("Jetzt prüfen")}</button>
          <button class="btn" ?disabled=${this.busy} @click=${() => this.lock()}>${icon("lock", 14)} ${t("Sperren")}</button></div>
        ${this.showRooms ? html`<lm-matrix-rooms .credential=${c}></lm-matrix-rooms>` : nothing}`
      : html`<div class="status"><span class="chip">${icon("lock", 12)} ${t("gesperrt")}</span>
          <input type="password" autocomplete="current-password" placeholder=${t("Entsperr-Kennwort")} .value=${this.pass}
            @input=${(e: any) => (this.pass = e.target.value)} @keydown=${(e: KeyboardEvent) => e.key === "Enter" && this.unlock()}>
          <button class="btn primary" ?disabled=${this.busy || !this.pass} @click=${() => this.unlock()}>${icon("mdi:lock-open-variant-outline", 14)} ${t("Entsperren")}</button></div>
        <div class="hint">${t("Nach jedem Neustart von Home Assistant gesperrt. Solange gesperrt, liest und sendet LLMitMir nichts in Matrix – auch geplante Aufgaben nicht.")}</div>`}
    </div>`;
  }
}

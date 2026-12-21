// Matrix (Element): Verbinden mit Gerät-Code, Wiederherstellungsschlüssel einmal, Entsperren/Sperren und Raumauswahl
// (Backend: matrix_auth.py, matrix_client.py, ws.py matrix/*; ADR-0014). Gilt in beiden Ansichten.
// Gestaltung nach Variante B (Nutzer, 30.11.2026), entstanden mit dem Skill „unslop“ von Damir Sokolovsky (CC BY 4.0):
// ruhig und verschwiegen, die Verbindung als Schlüsselanhänger mit Schloss, Codes und Geräte-ID als Tasten, eine
// Hauptaktion je Zustand. Farben aus den Tokens von LLMitMir, damit Hell und Dunkel stimmen.
import { css, html, nothing } from "lit";
import { property, state } from "lit/decorators.js";
import { StoreElement, base, icon, safeElement, copyText, menuItemStyles, tokens } from "./ui";
import { nextName } from "./credmenu";
import { store, navigate } from "./api";
import { lang, t, tb } from "./i18n";
import { count, setupRows, type SetupProgress, type SetupStep } from "./mxprogress";
import { AutoSave } from "./autosave";
import { showSaveState } from "./undobar";
import { showCheckResult } from "./checkdialog";
import { addOverlay, closeOverlays, type OverlayHandle } from "./overlays";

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

/** Art eines Raums für die Liste: Direktchat (laut Server, m.direct) oder Gruppe mit Mitgliederzahl. */
export function roomKind(r: { direct?: boolean; members?: number }): string {
  if (r.direct) return t("Direktchat");
  return r.members === 1 ? t("nur du") : t("{n} Mitglieder", { n: r.members ?? 0 });
}

/** Ergebnis der Einrichtung in einem Satz. */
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

/** Anmeldecode in Tasten zerlegen: „W7KQ-4M2T“ → ["W","7","K","Q","","4",…] (leer = Lücke). Ohne DOM testbar. */
export function codeKeys(code: string): string[] {
  return String(code || "").toUpperCase().split("").map(ch => (/[\s-]/.test(ch) ? "" : ch));
}

async function check(c: any) {
  try { const r = await store.api.ws("credential/check", { credential_id: c.id }); await showCheckResult(c.id, c.name, null, r); }
  catch (e: any) { store.notify(e.message); }
}

const look = css`:host { display: block; --mx-deep: var(--lm-bg); container-type: inline-size; }
  .mx { display: grid; gap: 16px; min-width: 0; }
  button { font: inherit; }
  .txt { height: 32px; padding: 0 8px; border-radius: 8px; border: 0; background: none; color: var(--lm-muted); font-size: 13px;
    font-weight: 500; cursor: pointer; white-space: nowrap; transition: background-color .15s, color .15s; }
  .txt:hover { color: var(--lm-text); background: var(--lm-hover); }
  .key { font-family: var(--lm-mono); font-size: 12px; color: var(--lm-muted); padding: 1px 6px; border-radius: 5px; background: var(--mx-deep);
    border: 1px solid var(--lm-line); box-shadow: inset 0 -1px 0 var(--lm-line); white-space: nowrap; }
  .dot { width: 6px; height: 6px; border-radius: 50%; background: var(--lm-faint); flex: none; }
  .dot.on { background: var(--lm-ok); } .dot.off { background: var(--lm-warn); } .dot.bad { background: var(--lm-err); }
  .state { display: inline-flex; align-items: center; gap: 6px; font-size: 13px; color: var(--lm-muted); white-space: nowrap; }
  .note { color: var(--lm-faint); font-size: 12.5px; margin: 0; }
  .msg { display: flex; gap: 8px; align-items: flex-start; font-size: 13.5px; color: var(--lm-muted); }
  .msg.err { color: var(--lm-err); } .msg.ok { color: var(--lm-text); }
  .msg svg { flex: none; margin-top: 1px; }
  .msg.ok svg { color: var(--lm-ok); }
  input[type=password], input[type=search], input.rn { height: 36px; border-radius: 8px; border: 1px solid var(--lm-line); background: var(--mx-deep);
    color: var(--lm-text); padding: 0 12px; font: 13.5px var(--lm-sans); min-width: 0; width: 100%; }
  label.f { display: grid; gap: 6px; font-size: 13px; color: var(--lm-muted); }
  .pair { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
  .actions { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
  a.btn { text-decoration: none; }
  /* Räume als eingerahmte Chips (Nutzer: auch in der Übersicht) */
  .toks { display: flex; flex-wrap: wrap; gap: 6px; min-width: 0; }
  .tok { display: inline-flex; align-items: center; gap: 4px; height: 26px; padding: 0 10px; border-radius: 7px; background: var(--lm-raise);
    border: 1px solid var(--lm-line); color: var(--lm-text); font-size: 12.5px; max-width: 100%; overflow: hidden; }
  .tok > span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .tok.gone { color: var(--lm-warn); border-color: color-mix(in srgb, var(--lm-warn) 45%, transparent); background: none; }
  .tok.rm { padding-right: 2px; background: var(--lm-accent-soft); border-color: transparent; }
  .tok.rm.gone { background: none; border-color: color-mix(in srgb, var(--lm-warn) 45%, transparent); }
  .tok.rm button { width: 22px; height: 22px; border: 0; border-radius: 5px; background: none; color: var(--lm-muted); display: grid; place-items: center; cursor: pointer; flex: none; }
  .tok.rm button:hover { background: var(--lm-hover); color: var(--lm-text); }
  @container (max-width: 480px) { .pair { grid-template-columns: 1fr; } }`;

/** Verbinden: Gerät-Code, Wiederherstellungsschlüssel, Räume. Meldet ``connected`` (detail = Zugang) oder ``abort``. */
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
  @state() private progress: SetupProgress | null = null;
  private timer: number | undefined;
  private progTimer: number | undefined;
  static styles = [base, look, css`
    .wiz { display: grid; grid-template-columns: 152px minmax(0, 1fr); border: 1px solid var(--lm-line); border-radius: 12px; background: var(--lm-panel); }
    .wiz ol { list-style: none; margin: 0; padding: 20px 16px; border-right: 1px solid var(--lm-line); display: grid; gap: 12px; align-content: start; }
    .wiz li { display: flex; gap: 10px; color: var(--lm-faint); font-size: 13px; white-space: nowrap; }
    .wiz li .n { font-family: var(--lm-mono); font-size: 12px; width: 14px; }
    .wiz li.done { color: var(--lm-muted); } .wiz li.done .n { color: var(--lm-accent); }
    .wiz li.on { color: var(--lm-text); } .wiz li.on .n { color: var(--lm-accent); }
    .body { padding: 20px 24px 24px; display: grid; gap: 16px; align-content: start; min-width: 0; }
    h3 { margin: 0; font-size: 15px; font-weight: 500; }
    p.lead { margin: 0; color: var(--lm-muted); font-size: 13.5px; max-width: 56ch; }
    .code { display: flex; gap: 6px; flex-wrap: wrap; }
    .code span { width: 36px; height: 44px; display: grid; place-items: center; font-family: var(--lm-mono); font-size: 20px; border-radius: 8px;
      background: var(--mx-deep); border: 1px solid var(--lm-line); box-shadow: inset 0 -2px 0 var(--lm-line); user-select: all; }
    .code span.gap { width: 6px; background: none; border: 0; box-shadow: none; }
    .rooms-box { border: 1px solid var(--lm-line); border-radius: 10px; overflow: hidden; }
    .prog { list-style: none; margin: 0; padding: 0; display: grid; gap: 8px; font-size: 13px; color: var(--lm-faint); }
    .prog li { display: flex; align-items: center; gap: 10px; min-width: 0; }
    .prog li .n { width: 16px; display: grid; place-items: center; flex: none; }
    .prog li.done { color: var(--lm-muted); } .prog li.done .n { color: var(--lm-accent); }
    .prog li.on { color: var(--lm-text); }
    .prog .bar { flex: 1; max-width: 160px; height: 4px; border-radius: 2px; background: var(--lm-line); overflow: hidden; }
    .prog .bar span { display: block; height: 100%; background: var(--lm-accent); }
    /* nach der eigenen Breite, nicht nach dem Bildschirm: im schmalen Kartenraster stapeln */
    @container (max-width: 560px) {
      .wiz { grid-template-columns: minmax(0, 1fr); }
      .wiz ol { grid-auto-flow: column; border-right: 0; border-bottom: 1px solid var(--lm-line); padding: 12px 16px; overflow-x: auto; justify-content: start; gap: 16px; }
      .body { padding: 16px; } .code span { width: 30px; height: 40px; font-size: 18px; }
    }`];

  disconnectedCallback() { super.disconnectedCallback(); window.clearTimeout(this.timer); window.clearTimeout(this.progTimer); }

  private async start() {
    this.busy = true; this.error = "";
    const win = window.open("about:blank", "_blank");  // sofort öffnen, sonst blockt der Browser das Fenster
    try {
      const r = await store.api.ws("matrix/login_start", { connector_id: this.connector.id, credential_id: this.credential?.id || null, name: this.name || null });
      const url = r.verification_uri_complete || r.verification_uri;
      if (win) { try { win.opener = null; } catch { /* egal */ } win.location.href = url; } else window.open(url, "_blank", "noopener");
      this.flow = r; this.status = "waiting"; this.phase = "code"; this.poll();
    } catch (e: any) { win?.close(); this.error = setupError(e?.message); }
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
  private async setup(e?: Event) {
    e?.preventDefault();
    const bad = passphraseProblem(this.pass, this.pass2);
    if (bad) { this.error = bad; return; }
    if (!this.recovery.trim()) { this.error = t("Bitte den Wiederherstellungsschlüssel eingeben."); return; }
    this.busy = true; this.error = ""; this.progress = null;
    this.pollProgress();
    // die Schrittliste steht unter dem Formular – einmal in den Blick holen, sonst sieht man auf kleinen Fenstern nichts
    void this.updateComplete.then(() => this.renderRoot.querySelector(".prog")?.scrollIntoView({ block: "nearest", behavior: "smooth" }));
    try {
      const r = await store.api.ws("matrix/setup", { flow_id: this.flow.flow_id, passphrase: this.pass, recovery_key: this.recovery });
      this.recovery = ""; this.pass = ""; this.pass2 = "";  // nichts davon bleibt in der Oberfläche
      this.result = r; this.phase = "rooms";
      await store.load();
      void check(r.credential);  // Prüf-Anzeige wie bei den anderen Zugängen
    } catch (err: any) {
      // Test mit echtem Server (30.11.2026): Die Einrichtung lief durch, die Antwort kam aber nicht an – dann fragen,
      // ob der Zugang schon da ist, und mit den Räumen weitermachen statt hängen zu bleiben.
      if (!(await this.recover())) {
        this.error = setupError(err?.message);
        if (/Unbekannte Matrix-Anmeldung|Unknown Matrix sign-in/.test(String(err?.message || ""))) { this.phase = "start"; this.flow = null; }
      }
    }
    this.busy = false;
    window.clearTimeout(this.progTimer); this.progress = null;
  }
  /** Während matrix/setup läuft: Stand abfragen (Tresor, Gerät, Sicherung, n von N Schlüsseln) statt nur „Richte ein …“. */
  private pollProgress() {
    window.clearTimeout(this.progTimer);
    this.progTimer = window.setTimeout(async () => {
      if (!this.busy || !this.flow || this.phase !== "setup") return;
      try {
        const s = await store.api.ws("matrix/login_status", { flow_id: this.flow.flow_id });
        if (this.busy && s.progress) this.progress = s.progress;
      } catch { /* egal: die Einrichtung selbst meldet Fehler */ }
      this.pollProgress();
    }, 700);
  }
  private progressView() {
    const label: Record<SetupStep, string> = { vault: t("Tresor anlegen"), device: t("Gerät bestätigen"),
      backup: t("Schlüsselsicherung laden"), keys: t("Schlüssel übernehmen") };
    return html`<ol class="prog" aria-live="polite">${setupRows(this.progress).map(r => html`<li class=${r.state}>
      <span class="n">${r.state === "done" ? "✓" : r.state === "on" ? html`<lm-spark size="14"></lm-spark>` : "·"}</span>
      <span>${r.step === "keys" && r.total ? t("Schlüssel übernehmen: {done} von {total}", { done: count(r.done, lang()), total: count(r.total, lang()) }) : label[r.step]}</span>
      ${r.step === "keys" && r.total ? html`<span class="bar"><span style="width:${Math.min(100, Math.round(r.done / r.total * 100))}%"></span></span>` : nothing}
      </li>`)}</ol>`;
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

  private steps() {
    const cur = { start: 0, code: 0, setup: 1, rooms: 2 }[this.phase];
    return html`<ol>${[t("Anmelden"), t("Schlüssel"), t("Räume"), t("Rechte")].map((s, i) => html`<li class=${i === cur ? "on" : i < cur ? "done" : ""}>
      <span class="n">${i < cur ? "✓" : String(i + 1)}</span>${s}</li>`)}</ol>`;
  }

  private body() {
    const k = this.connector;
    if (this.phase === "start") return html`
      <h3>${this.credential ? t("Neu anmelden") : t("Mit {name} verbinden", { name: k?.name || "Matrix" })}</h3>
      <p class="lead">${t("LLMitMir meldet sich als eigenes Gerät „LLMitMir“ in deinem Matrix-Konto an. Du bestätigst das im Browser mit deinem Konto – dein Passwort sieht LLMitMir nie. Abmelden kannst du das Gerät jederzeit in der Kontoverwaltung deines Matrix-Servers.")}</p>
      ${k?.fixed?.url ? html`<p class="note">${t("Server")} <span class="key">${k.fixed.url.replace(/^https:\/\//, "")}</span></p>` : nothing}
      <div class="actions"><button class="btn primary" ?disabled=${this.busy} @click=${() => this.start()}>
        ${this.busy ? html`<lm-spark size="16"></lm-spark>` : nothing}${t("Mit {name} anmelden", { name: k?.name || "Matrix" })}</button>
        <button class="txt" @click=${() => this.abort()}>${t("Abbrechen")}</button></div>`;
    if (this.phase === "code") {
      const f = this.flow;
      return html`
        <h3>${t("Im Browser bestätigen")}</h3>
        <p class="lead">${t("Melde dich auf der Anmeldeseite deines Matrix-Servers an und tippe diesen Code ein.")}</p>
        <div class="code" aria-label=${t("Code")} title=${f.user_code}>${codeKeys(f.user_code).map(ch => html`<span class=${ch ? "" : "gap"}>${ch}</span>`)}</div>
        <div class="actions">
          <a class="btn primary" href=${f.verification_uri_complete || f.verification_uri} target="_blank" rel="noopener noreferrer">${t("Anmeldeseite öffnen")}</a>
          <button class="btn" @click=${() => { copyText(f.user_code); store.notify(t("Kopiert")); }}>${t("Code kopieren")}</button>
          <button class="txt" @click=${() => this.abort()}>${t("Abbrechen")}</button></div>
        <div class="state"><span class="dot"></span>${t("Wartet auf die Bestätigung")}</div>`;
    }
    if (this.phase === "setup") return html`<form class="mx" @submit=${(e: Event) => this.setup(e)}>
      <h3>${t("Angemeldet als {user}", { user: this.flow?.user_id || "?" })}</h3>
      <label class="f">${t("Wiederherstellungsschlüssel aus Element")}
        <input type="password" autocomplete="off" spellcheck="false" .value=${this.recovery} @input=${(e: any) => (this.recovery = e.target.value)} placeholder="EsTc 1234 …"></label>
      <p class="note">${t("Element, Einstellungen, Verschlüsselung (Recovery key). Hast du ihn nicht mehr, erzeugt „Wiederherstellungsschlüssel ändern“ dort einen neuen. Nur jetzt gebraucht, damit LLMitMir sein Gerät bestätigt und ältere Nachrichten lesen kann. Gespeichert wird er nicht.")}</p>
      <div class="pair">
        <label class="f">${t("Entsperr-Kennwort")}<input type="password" autocomplete="new-password" .value=${this.pass} @input=${(e: any) => (this.pass = e.target.value)}></label>
        <label class="f">${t("Wiederholen")}<input type="password" autocomplete="new-password" .value=${this.pass2} @input=${(e: any) => (this.pass2 = e.target.value)}></label></div>
      <p class="note">${t("Damit entsperrst du den Zugang nach jedem Neustart von Home Assistant. Am besten im Passwortmanager ablegen – vergessen heißt neu verbinden.")}</p>
      <div class="actions"><button class="btn primary" type="submit" ?disabled=${this.busy}>
        ${this.busy ? html`<lm-spark size="16"></lm-spark>` : nothing}${this.busy ? t("Richte ein …") : t("Einrichten")}</button>
        <button class="txt" type="button" ?disabled=${this.busy} @click=${() => this.abort()}>${t("Abbrechen")}</button></div>
      ${this.busy ? this.progressView() : nothing}</form>`;
    return html`
      <h3>${t("Räume freigeben")}</h3>
      <div class="msg ${this.result?.verified ? "ok" : ""}">${icon(this.result?.verified ? "check" : "info", 16)}<span>${setupSummary(this.result || {})}</span></div>
      <div class="rooms-box"><lm-matrix-rooms .credential=${this.result?.credential}></lm-matrix-rooms></div>
      <div class="actions"><button class="btn primary" @click=${() => this.next()}>${t("Weiter zu den Rechten")}</button></div>`;
  }

  render() {
    if (!this.connector) return nothing;
    return html`<div class="wiz">${this.steps()}<div class="body">
      ${this.error ? html`<div class="msg err">${icon("alert", 16)}<span>${this.error}</span></div>` : nothing}
      ${this.body()}</div></div>`;
  }
}

/** Räume eines Matrix-Zugangs freigeben (opt-in): oben die gewählten als Chips (× wählt ab), darunter Suche und nur die
 *  übrigen Räume (Antippen gibt frei). Jede Änderung speichert sofort, mit „Rückgängig“ (autosave.ts). */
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
  static styles = [base, look, css`
    .picked { padding: 12px 16px; display: grid; gap: 8px; border-bottom: 1px solid var(--lm-line); }
    .find { padding: 12px 16px 4px; }
    .opts { padding: 4px 8px 8px; max-height: 320px; overflow: auto; }
    .opt { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: center; gap: 12px; min-height: 44px; padding: 0 8px;
      border-radius: 8px; cursor: pointer; border: 0; background: none; color: var(--lm-text); width: 100%; text-align: left; }
    .opt:hover { background: var(--lm-hover); }
    .opt .n { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 13.5px; }
    .opt .n svg { color: var(--lm-faint); vertical-align: -2px; margin-left: 6px; }
    .opt .m { color: var(--lm-faint); font-size: 12.5px; white-space: nowrap; }
    .loading { display: flex; gap: 8px; align-items: center; padding: 16px; color: var(--lm-muted); font-size: 13.5px; }
    .empty { padding: 12px 8px; }
    .foot { padding: 8px 16px 12px; }`];

  connectedCallback() { super.connectedCallback(); void this.load(); }
  disconnectedCallback() { super.disconnectedCallback(); void this.saver.flush(); }

  private async load() {
    if (!this.credential?.id) return;
    try {
      const r = await store.api.ws("matrix/rooms", { credential_id: this.credential.id });
      this.rooms = r.rooms; this.allowed = r.rooms.filter((x: any) => x.allowed).map((x: any) => x.id); this.error = "";
    } catch (e: any) { this.error = tb(e.message); this.rooms = []; }
  }
  private toggle(id: string, on: boolean) {
    const prev = [...this.allowed];
    const next = on ? [...prev.filter(x => x !== id), id] : prev.filter(x => x !== id);
    this.allowed = next; this.requestUpdate();
    this.saver.change("rooms", next, prev, { label: t("Räume") });
  }

  render() {
    if (this.rooms === null) return html`<div class="loading"><lm-spark size="16"></lm-spark>${t("Lade Räume …")}</div>`;
    const byId = new Map(this.rooms.map(r => [r.id, r]));
    const picked = this.allowed.map(id => byId.get(id) || { id, name: id, left: true });
    const q = this.q.trim().toLowerCase();
    const rest = this.rooms.filter(r => !this.allowed.includes(r.id) && !r.left && (!q || `${r.name} ${r.alias}`.toLowerCase().includes(q)));
    return html`
      ${this.error ? html`<div class="picked"><div class="msg err">${icon("alert", 16)}<span>${this.error}</span></div></div>` : nothing}
      <div class="picked">
        <span class="note">${picked.length ? t("Freigegeben · {n}", { n: picked.length }) : t("Noch kein Raum freigegeben – LLMitMir sieht nichts, bis du Räume antippst.")}</span>
        ${picked.length ? html`<div class="toks">${picked.map((r: any) => html`<span class="tok rm ${r.left ? "gone" : ""}"
            title=${r.left ? t("Verlassen oder gelöscht – LLMitMir kann ihn nicht mehr lesen") : roomKind(r)}><span>${r.name}</span>
            <button title=${t("Abwählen")} aria-label=${t("{name} abwählen", { name: r.name })} @click=${() => this.toggle(r.id, false)}>${icon("close", 12)}</button></span>`)}</div>` : nothing}
      </div>
      <div class="find"><input type="search" placeholder=${t("Raum suchen")} .value=${this.q} @input=${(e: any) => (this.q = e.target.value)}></div>
      <div class="opts">${rest.map(r => html`<button class="opt" @click=${() => this.toggle(r.id, true)} title=${t("Freigeben")}>
          <span class="n">${r.name}${r.encrypted ? html`<span title=${t("Ende-zu-Ende-verschlüsselt")}>${icon("lock", 13)}</span>` : nothing}</span>
          <span class="m">${roomKind(r)}</span></button>`)}
        ${rest.length ? nothing : html`<p class="note empty">${q ? t("Keine Räume gefunden.") : t("Alle Räume sind freigegeben.")}</p>`}</div>
      <div class="foot"><p class="note">${t("Antippen gibt frei, gilt sofort. Gelb umrandet: verlassen oder gelöscht.")}</p></div>`;
  }
}

/** Raumauswahl als Popup (Top-Layer wie das Prüf-Fenster), damit sie die Seite nicht verlängert.
 *  Es hängt an `document.body`, also an keinem Popup: Darum schließt es mit seinem Besitzer (`owner`, z. B. der Karte),
 *  bei jedem Adresswechsel (overlays.ts) und nur einmal gleichzeitig – ein zweiter Klick liefert das offene Fenster. */
let roomsOpen: { el: MatrixRoomsDialog; done: Promise<void> } | null = null;
export function openRoomsDialog(credential: any, owner: unknown = null): Promise<void> {
  if (roomsOpen?.el.isConnected) return roomsOpen.done;
  const el = document.createElement("lm-matrix-rooms-dialog") as MatrixRoomsDialog;
  el.credential = credential; el.dark = !!store.data?.__dark;
  el.owner = owner;
  document.body.appendChild(el);
  const done = new Promise<void>(resolve => el.addEventListener("done", () => { el.remove(); if (roomsOpen?.el === el) roomsOpen = null; resolve(); }));
  roomsOpen = { el, done };
  return done;
}

@safeElement("lm-matrix-rooms-dialog")
export class MatrixRoomsDialog extends StoreElement {
  @property({ attribute: false }) credential: any = null;
  @property({ type: Boolean, reflect: true }) dark = false;
  static styles = [tokens, base, look, css`
    dialog { padding: 0; border: 0; background: transparent; color: var(--lm-text); max-width: calc(100vw - 24px); max-height: calc(100dvh - 24px); overflow: visible; }
    dialog::backdrop { background: rgba(0,0,0,.45); }
    .box { width: min(480px, calc(100vw - 24px)); max-height: calc(100dvh - 48px); display: grid; grid-template-rows: auto minmax(0, 1fr) auto;
      background: var(--lm-panel); border: 1px solid var(--lm-line); border-radius: 14px; box-shadow: var(--lm-shadow); overflow: hidden; }
    .head { display: flex; align-items: center; padding: 14px 8px 8px 16px; gap: 8px; }
    .head h2 { margin: 0; font-size: 15px; font-weight: 500; flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .scroll { overflow: auto; min-height: 0; }
    .end { display: flex; justify-content: flex-end; padding: 12px 16px; border-top: 1px solid var(--lm-line); }`];
  private closed = false;
  owner: unknown = null;
  private reg: OverlayHandle | null = null;
  connectedCallback() { super.connectedCallback(); this.reg = addOverlay(() => this.close(), this.owner); }
  /** Wird das Element entfernt, ohne dass jemand „done“ hörte, darf es sich nicht als offen halten. */
  disconnectedCallback() { super.disconnectedCallback(); this.reg?.remove(); this.reg = null; }
  firstUpdated() {
    const d = this.renderRoot.querySelector("dialog");
    if (d && !d.open) { try { d.showModal(); } catch { d.setAttribute("open", ""); } }
  }
  willUpdate() { if (store.data?.__dark !== undefined) this.dark = !!store.data.__dark; }
  private close() {
    if (this.closed) return;
    this.closed = true;
    this.reg?.remove(); this.reg = null;
    this.renderRoot.querySelector("dialog")?.close();
    this.dispatchEvent(new CustomEvent("done"));
  }
  render() {
    return html`<dialog aria-label=${t("Räume wählen")} @cancel=${(e: Event) => { e.preventDefault(); this.close(); }} @close=${() => this.close()}
        @click=${(e: Event) => e.target === e.currentTarget && this.close()}>
      <div class="box">
        <div class="head"><h2>${t("Räume für {name}", { name: this.credential?.name || "Matrix" })}</h2>
          <button class="iconbtn" title=${t("Schließen")} aria-label=${t("Schließen")} @click=${() => this.close()}>${icon("close", 18)}</button></div>
        <div class="scroll"><lm-matrix-rooms .credential=${this.credential}></lm-matrix-rooms></div>
        <div class="end"><button class="btn primary" @click=${() => this.close()}>${t("Fertig")}</button></div>
      </div></dialog>`;
  }
}

/** Eine Matrix-Verbindung auf der Seite der Konnektoren – als „Schlüsselanhänger“: Schloss, Name, Konto, Gerät und Zustand;
 *  darunter Räume (Chips), Rechte und Skill mit je einer leisen Aktion; eine Hauptaktion je Zustand (gesperrt: Entsperren,
 *  nicht fertig eingerichtet: Fertigstellen). Menü ⋯: Umbenennen, Neu anmelden, Weiteres Gerät (statt Duplizieren – eine
 *  Kopie wäre dasselbe Gerät ohne Schlüssel), Trennen. Nach außen meldet sie matrix-reconnect, matrix-rights, matrix-new,
 *  matrix-disconnect. */
@safeElement("lm-matrix-card")
export class MatrixCard extends StoreElement {
  @property({ attribute: false }) credential: any = null;
  /** Rechte in Worten (connectors.rightsText) – von außen, damit matrix.ts connectors.ts nicht importieren muss. */
  @property() rights = "";
  /** Skills, die zu dieser Verbindung gehören (n:n, ADR-0021). */
  @property({ attribute: false }) skills: any[] = [];
  @state() private unlocked: boolean | null = null;
  @state() private left: string[] = [];
  @state() private pass = "";
  @state() private busy = false;
  @state() private renaming = false;
  static styles = [base, look, menuItemStyles, css`
    .card { border: 1px solid var(--lm-line); border-radius: 12px; background: var(--lm-bg); min-width: 0; }
    .tag { display: flex; align-items: center; gap: 12px; padding: 14px 12px 14px 16px; }
    .ring { width: 36px; height: 36px; border-radius: 50%; border: 2px solid var(--lm-line); display: grid; place-items: center; color: var(--lm-muted); flex: none; }
    .ring.open { border-color: color-mix(in srgb, var(--lm-accent) 55%, transparent); color: var(--lm-accent); }
    .who { flex: 1; min-width: 0; display: grid; gap: 2px; }
    .who .name { font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .who .acct { color: var(--lm-muted); font-size: 12.5px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .who input.rn { height: 30px; }
    .r { display: grid; grid-template-columns: 80px minmax(0, 1fr) auto; gap: 12px; align-items: center; min-height: 44px; padding: 6px 12px 6px 16px;
      border-top: 1px solid var(--lm-line); }
    .r .l { color: var(--lm-faint); font-size: 13px; }
    .r .v { min-width: 0; font-size: 13.5px; overflow: hidden; text-overflow: ellipsis; }
    .r .v .sec { color: var(--lm-faint); }
    .act { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; padding: 12px 12px 12px 16px; border-top: 1px solid var(--lm-line); }
    .act .grow { flex: 1; }
    .err-line { padding: 0 16px 12px; font-size: 12.5px; color: var(--lm-err); }
    form.unlock { display: flex; gap: 8px; flex: 1 1 260px; min-width: 0; }
    @container (max-width: 420px) { .r { grid-template-columns: minmax(0, 1fr) auto; } .r .l { grid-column: 1 / -1; padding-top: 4px; }
      .state .st { display: none; } /* auf dem Handy nur der Punkt, damit der Name Platz hat */ }`];

  connectedCallback() { super.connectedCallback(); void this.refresh(); }
  /** Die Karte verschwindet (Popup zu, Seite gewechselt): Ihre Raumauswahl hängt an `body` und geht sonst nicht mit. */
  disconnectedCallback() { super.disconnectedCallback(); closeOverlays(this); }
  private async refresh() {
    try { const s = await store.api.ws("matrix/status"); const me = s?.[this.credential?.id]; this.unlocked = !!me?.unlocked; this.left = me?.left || []; }
    catch { this.unlocked = false; }
  }
  /** Echtes Formular: Passwortmanager (Bitwarden) erkennen es und füllen es aus, ohne auf andere Knöpfe durchzuklicken. */
  private async unlock(e: Event) {
    e.preventDefault();
    if (!this.pass) return;
    this.busy = true;
    try {
      await store.api.ws("matrix/unlock", { credential_id: this.credential.id, passphrase: this.pass });
      this.pass = ""; this.unlocked = true; store.notify(t("Entsperrt"));
    } catch (err: any) { store.notify(tb(err.message)); }
    this.busy = false;
  }
  private async lock() {
    this.busy = true;
    try { await store.api.ws("matrix/lock", { credential_id: this.credential.id }); this.unlocked = false; store.notify(t("Gesperrt")); }
    catch (e: any) { store.notify(tb(e.message)); }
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

  private menu() {
    return html`<lm-menu direction="down" align="right"><button slot="trigger" class="iconbtn" title=${t("Mehr")} aria-label=${t("Mehr")}>${icon("dots", 18)}</button>
      <button class="mi" data-close @click=${() => this.startRename()}>${icon("edit", 18)} ${t("Umbenennen")}</button>
      <button class="mi" data-close @click=${() => this.fire("matrix-reconnect")}>${icon("retry", 18)} ${t("Neu anmelden")}</button>
      <button class="mi" data-close title=${t("Eine Kopie gibt es bei Matrix nicht: Jede Verbindung ist ein eigenes Gerät mit eigener Anmeldung.")}
        @click=${() => this.fire("matrix-new")}>${icon("plus", 18)} ${t("Weiteres Gerät verbinden")}</button>
      <div class="msep"></div>
      <button class="mi" style="color:var(--lm-err)" data-close @click=${() => this.fire("matrix-disconnect")}>${icon("trash", 18)} ${t("Trennen")}</button>
    </lm-menu>`;
  }

  render() {
    const c = this.credential; if (!c || this.unlocked === null) return nothing;
    const f = c.fields || {};
    const pending = !!c.setup_pending;
    const bad = c.check && !c.check.ok && !c.check.locked;
    const rooms: any[] = c.rooms || [];
    const [stateCls, stateText] = !this.unlocked ? ["off", t("Gesperrt")] : pending ? ["off", t("Einrichtung nicht abgeschlossen")]
      : bad ? ["bad", t("Anmeldung prüfen")] : ["on", t("Entsperrt")];
    const tag = html`<div class="tag">
      <div class="ring ${this.unlocked ? "open" : ""}">${icon(this.unlocked ? "mdi:lock-open-variant-outline" : "lock", 18)}</div>
      <div class="who">${this.renaming ? html`<input class="rn" .value=${c.name || ""} maxlength="80" aria-label=${t("Umbenennen")}
            @keydown=${(e: KeyboardEvent) => { if (e.key === "Enter") this.finishRename((e.target as HTMLInputElement).value, true);
              else if (e.key === "Escape") { e.preventDefault(); this.finishRename("", false); } }}
            @blur=${(e: Event) => this.finishRename((e.target as HTMLInputElement).value, true)}>`
          : html`<span class="name">${c.name}</span>`}
        <span class="acct">${this.unlocked ? html`${f.user_id || ""}${f.device_id ? html` · ${t("Gerät")} <span class="key">${f.device_id}</span>` : nothing}`
          : t("Gesperrt seit dem Neustart · liest und sendet nichts")}</span></div>
      <span class="state" title=${stateText}><span class="dot ${stateCls}"></span><span class="st">${stateText}</span></span>
      ${this.menu()}</div>`;
    if (!this.unlocked) return html`<div class="card">${tag}
      <div class="act">
        <form class="unlock" @submit=${(e: Event) => this.unlock(e)}>
          <input type="text" name="username" autocomplete="username" .value=${f.user_id || ""} hidden>
          <input type="password" name="password" autocomplete="current-password" placeholder=${t("Entsperr-Kennwort")}
            .value=${this.pass} @input=${(e: any) => (this.pass = e.target.value)}>
          <button class="btn primary" type="submit" ?disabled=${this.busy || !this.pass}>${t("Entsperren")}</button>
        </form></div></div>`;
    return html`<div class="card">${tag}
      ${bad ? html`<div class="err-line">${tb(c.check.message)}</div>` : nothing}
      <div class="r"><span class="l">${t("Räume")}</span>
        <div class="v">${rooms.length ? html`<div class="toks">${rooms.map((r: any) => { const gone = r.left || this.left.includes(r.id);
            return html`<span class="tok ${gone ? "gone" : ""}" title=${gone ? t("Verlassen oder gelöscht – LLMitMir kann ihn nicht mehr lesen") : r.alias || r.id}><span>${r.name || r.id}</span></span>`; })}</div>`
          : html`<span class="sec">${t("Noch keiner – LLMitMir sieht nichts")}</span>`}</div>
        <button class="txt" @click=${() => openRoomsDialog(c, this)}>${t("Wählen")}</button></div>
      <div class="r"><span class="l">${t("Rechte")}</span><div class="v">${this.rights}</div>
        <button class="txt" @click=${() => this.fire("matrix-rights")}>${t("Ändern")}</button></div>
      <div class="r"><span class="l">${t("Skills")}</span><div class="v">${this.skills.length ? this.skills.map((s: any) => s.name).join(", ") : html`<span class="sec">${t("Keine")}</span>`}</div>
        <button class="txt" @click=${() => this.fire("matrix-skills")}>${t("Verwalten")}</button></div>
      <div class="act">
        ${pending ? html`<button class="btn primary" @click=${() => this.fire("matrix-rights")}>${t("Fertigstellen")}</button>`
          : html`<button class="btn" ?disabled=${this.busy} @click=${() => check(c)}>${t("Jetzt prüfen")}</button>`}
        <span class="grow"></span>
        <button class="txt" ?disabled=${this.busy} @click=${() => this.lock()}>${t("Sperren")}</button></div></div>`;
  }
}

/** Rechte einer Matrix-Verbindung im Stil der Einrichtung (vierter Schritt, oder allein über „Ändern“ an der Karte).
 *  Nur die Darstellung: Die Werte gibt es als ``change`` (detail: {readonly} / {external}) zurück, gespeichert wird im
 *  Konnektorformular (``finish``), damit Name, Freigabe-Formular im Chat und Prüfung wie bei allen Konnektoren laufen. */
@safeElement("lm-matrix-rights")
export class MatrixRights extends StoreElement {
  @property({ attribute: false }) credential: any = null;
  @property({ attribute: false }) opts: any = {};
  @property({ type: Boolean }) ext = false;
  @property({ type: Boolean }) busy = false;
  /** Mit Schrittliste (nach der Einrichtung) oder allein (Ändern an der Karte). */
  @property({ type: Boolean }) steps = false;
  static styles = [base, look, css`
    .frame { border: 1px solid var(--lm-line); border-radius: 12px; background: var(--lm-panel); display: grid; grid-template-columns: 152px minmax(0, 1fr); }
    .frame.solo { grid-template-columns: minmax(0, 1fr); }
    ol { list-style: none; margin: 0; padding: 20px 16px; border-right: 1px solid var(--lm-line); display: grid; gap: 12px; align-content: start; }
    li { display: flex; gap: 10px; color: var(--lm-muted); font-size: 13px; white-space: nowrap; }
    li .n { font-family: var(--lm-mono); font-size: 12px; width: 14px; color: var(--lm-accent); }
    li.on { color: var(--lm-text); }
    .body { padding: 20px 24px 24px; display: grid; gap: 16px; align-content: start; min-width: 0; }
    h3 { margin: 0; font-size: 15px; font-weight: 500; }
    .choice { display: grid; border: 1px solid var(--lm-line); border-radius: 10px; overflow: hidden; }
    .choice label { display: grid; grid-template-columns: 20px minmax(0, 1fr); gap: 10px; padding: 12px 14px; cursor: pointer; }
    .choice label + label { border-top: 1px solid var(--lm-line); }
    .choice label.on { background: var(--lm-accent-soft); }
    .choice input { width: auto; margin: 3px 0 0; accent-color: var(--lm-accent); }
    .choice b { font-weight: 500; font-size: 13.5px; }
    .choice .note { margin-top: 2px; }
    @container (max-width: 560px) {
      .frame { grid-template-columns: minmax(0, 1fr); }
      ol { grid-auto-flow: column; border-right: 0; border-bottom: 1px solid var(--lm-line); padding: 12px 16px; overflow-x: auto; justify-content: start; gap: 16px; }
      .body { padding: 16px; }
    }`];

  private set(patch: any) { this.dispatchEvent(new CustomEvent("change", { detail: patch })); }

  render() {
    const o = this.opts || {};
    const ro = !!o.readonly;
    const opt = (v: boolean, title: string, text: string) => html`<label class=${ro === v ? "on" : ""}>
      <input type="radio" name="ro" .checked=${ro === v} @change=${() => this.set({ readonly: v })}>
      <span><b>${title}</b><p class="note">${text}</p></span></label>`;
    return html`<div class="frame ${this.steps ? "" : "solo"}">
      ${this.steps ? html`<ol>${[t("Anmelden"), t("Schlüssel"), t("Räume"), t("Rechte")].map((s, i) => html`<li class=${i === 3 ? "on" : ""}>
        <span class="n">${i < 3 ? "✓" : "4"}</span>${s}</li>`)}</ol>` : nothing}
      <div class="body">
        <h3>${t("Was darf LLMitMir mit {name}?", { name: this.credential?.name || "Matrix" })}</h3>
        <div class="choice">
          ${opt(true, t("Nur lesen (empfohlen)"), t("Räume lesen und durchsuchen. Senden ist gesperrt."))}
          ${opt(false, t("Lesen und senden"), t("Auch Nachrichten und Dateien in die freigegebenen Räume schicken – jedes Senden fragt vorher nach."))}
        </div>
        ${this.ext ? html`<div class="choice"><label class=${o.external ? "on" : ""}>
            <input type="checkbox" .checked=${!!o.external} @change=${(e: any) => this.set({ external: e.target.checked })}>
            <span><b>${t("Auch für externe Modelle freigeben")}</b><p class="note">${t("Aus (empfohlen): Nachrichten aus Matrix gehen nur an Modelle deines Hauptanbieters, nicht an externe.")}</p></span></label></div>` : nothing}
        <div class="actions"><button class="btn primary" ?disabled=${this.busy} @click=${() => this.dispatchEvent(new CustomEvent("finish"))}>
          ${this.busy ? html`<lm-spark size="16"></lm-spark>` : nothing}${t("Fertig")}</button>
          <button class="txt" @click=${() => this.dispatchEvent(new CustomEvent("abort", { bubbles: true, composed: true }))}>${t("Abbrechen")}</button></div>
      </div></div>`;
  }
}

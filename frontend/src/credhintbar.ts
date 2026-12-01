// Hinweisleiste über dem Eingabefeld: ein Werkzeug ist an einem Zugang gescheitert (gesperrt, Anmeldung abgelehnt,
// gedrosselt, vom Admin gesperrt). Welcher Zugang, was los ist, ein Knopf zur Lösung – Matrix entsperrt direkt hier.
// Welche Hinweise offen sind, entscheidet credhint.ts aus dem Feld `problem` der Schritte (credproblem.py).
import { css, html, nothing, type PropertyValues } from "lit";
import { property, state } from "lit/decorators.js";
import { StoreElement, base, icon, safeElement } from "./ui";
import { navigate, store } from "./api";
import { t, tb } from "./i18n";
import { clock, hintKey, openProblems, type Problem } from "./credhint";

/** Kurzer Grund für die Kopfzeile eines eingeklappten Schritts. */
export function reasonLabel(kind: string): string {
  return kind === "locked" ? t("gesperrt") : kind === "auth" ? t("Anmeldung abgelehnt")
    : kind === "throttled" ? t("gedrosselt") : kind === "blocked" ? t("vom Admin gesperrt") : "";
}

@safeElement("lm-cred-hint")
export class CredHint extends StoreElement {
  @property({ attribute: false }) messages: any[] = [];
  @property({ type: Boolean }) simple = false;
  @state() private dismissed = new Set<string>();
  @state() private unlocking = "";     // Zugang, dessen Entsperr-Formular offen ist
  @state() private pass = "";
  @state() private busy = false;
  @state() private error = "";
  private asked = new Set<string>();  // Matrix-Stand einmal beim Server erfragt
  private timer: number | undefined;
  static styles = [base, css`
    :host { display: block; }
    .hint { --h: var(--lm-warn); position: relative; display: flex; align-items: center; gap: 12px; flex-wrap: wrap; margin: 0 6px 10px; padding: 10px 44px 10px 14px;
      border-radius: 14px; border: 1px solid color-mix(in srgb, var(--h) 45%, var(--lm-line));
      background: color-mix(in srgb, var(--h) 10%, var(--lm-raise)); animation: in .18s ease-out; }
    .hint.auth, .hint.blocked { --h: var(--lm-err); }
    @keyframes in { from { opacity: 0; transform: translateY(4px); } }
    .ic { color: var(--h); display: grid; place-items: center; flex: none; }
    .txt { flex: 1 1 220px; min-width: 0; display: grid; gap: 1px; font-size: 13.5px; }
    .txt span { color: var(--lm-muted); font-size: 13px; }
    .acts { display: flex; gap: 6px; align-items: center; flex-wrap: wrap; }
    form { display: flex; gap: 6px; flex: 1 1 260px; min-width: 0; }
    form input[type=password] { flex: 1; min-width: 0; }
    .x { position: absolute; top: 8px; right: 8px; }
    .err { flex-basis: 100%; color: var(--lm-err); font-size: 12.5px; padding-left: 32px; }
    @media (prefers-reduced-motion: reduce) { .hint { animation: none; } }`];

  disconnectedCallback() { super.disconnectedCallback(); window.clearTimeout(this.timer); }

  private open(): Problem[] {
    const creds = store.data?.credentials || [];
    return openProblems(this.messages || [], {
      now: Date.now() / 1000, dismissed: this.dismissed, unlocked: store.matrixUnlocked,
      checks: Object.fromEntries(creds.map((c: any) => [c.id, c.check || {}])),
    });
  }

  protected updated(_: PropertyValues) {
    const list = this.open();
    // Matrix: Stand beim Server nachfragen, falls inzwischen entsperrt (z. B. auf einem anderen Gerät)
    const ask = list.filter(p => p.kind === "locked" && p.cred_type === "matrix" && !this.asked.has(p.cred_id));
    if (ask.length) {
      ask.forEach(p => this.asked.add(p.cred_id));
      store.api.ws("matrix/status").then((s: any) => {
        for (const [id, v] of Object.entries(s || {})) store.matrixUnlocked[id] = !!(v as any)?.unlocked;
        this.requestUpdate();
      }).catch(() => { /* egal: der Hinweis bleibt */ });
    }
    // Drosselung: verschwindet von selbst, wenn die Wartezeit um ist
    window.clearTimeout(this.timer);
    const next = Math.min(...list.filter(p => p.until).map(p => p.until! * 1000 - Date.now()));
    if (Number.isFinite(next)) this.timer = window.setTimeout(() => this.requestUpdate(), Math.max(1000, next + 500));
  }

  private async unlock(e: Event, p: Problem) {
    e.preventDefault();
    if (!this.pass) return;
    this.busy = true; this.error = "";
    try {
      await store.api.ws("matrix/unlock", { credential_id: p.cred_id, passphrase: this.pass });
      store.matrixUnlocked[p.cred_id] = true;
      this.pass = ""; this.unlocking = ""; store.notify(t("Entsperrt"));
    } catch (err: any) { this.error = tb(String(err?.message || err)); }
    this.busy = false;
  }

  private close(p: Problem) { this.dismissed = new Set([...this.dismissed, hintKey(p)]); if (this.unlocking === p.cred_id) this.unlocking = ""; }

  private details(p: Problem) {
    this.dispatchEvent(new CustomEvent("details", { detail: p.step_id, bubbles: true, composed: true }));
  }

  private row(p: Problem) {
    const name = p.cred || "?";
    const [ic, title, sub] = p.kind === "locked" ? ["lock", t("„{name}“ ist gesperrt", { name }),
        p.cred_type === "matrix" ? t("Nach jedem Neustart von Home Assistant einmal entsperren – dann liest und sendet LLMitMir wieder.")
          : t("Der Zugang muss erst entsperrt werden.")]
      : p.kind === "auth" ? ["key", t("Anmeldung bei „{name}“ abgelehnt", { name }), t("Die Anmeldung ist abgelaufen oder ungültig.")]
      : p.kind === "throttled" ? ["clock", t("„{name}“ bremst gerade", { name }),
        p.until ? t("Zu viele Anfragen – wieder ab etwa {zeit} Uhr.", { zeit: clock(p.until) }) : t("Zu viele Anfragen – bitte kurz warten.")]
      : ["shield", t("„{name}“ ist nicht freigegeben", { name }), t("Der Admin hat den Zugang oder seinen Konnektor gesperrt.")];
    const unlockable = p.kind === "locked" && p.cred_type === "matrix";
    const form = this.unlocking === p.cred_id;
    const action = unlockable
      ? (form ? nothing : html`<button class="btn primary" @click=${() => { this.unlocking = p.cred_id; this.pass = ""; this.error = "";
          this.updateComplete.then(() => (this.renderRoot.querySelector("input[type=password]") as HTMLInputElement | null)?.focus()); }}>
          ${icon("mdi:lock-open-variant-outline", 16)} ${t("Entsperren")}</button>`)
      : p.kind === "auth" ? html`<button class="btn primary" @click=${() => navigate(p.connector_id ? "/plugins/connectors" : "/plugins/credentials")}>${t("Anmeldung prüfen")}</button>`
      : this.simple || !p.step_id ? nothing : html`<button class="btn" @click=${() => this.details(p)}>${t("Details")}</button>`;
    return html`<div class="hint ${p.kind}" role="status">
      <span class="ic">${icon(ic, 20)}</span>
      <div class="txt"><b>${title}</b><span>${sub}</span></div>
      ${form ? html`<form @submit=${(e: Event) => this.unlock(e, p)}>
          <input type="text" name="username" autocomplete="username" .value=${name} hidden>
          <input type="password" name="password" autocomplete="current-password" placeholder=${t("Entsperr-Kennwort")} aria-label=${t("Entsperr-Kennwort")}
            .value=${this.pass} @input=${(e: any) => (this.pass = e.target.value)}>
          <button class="btn primary" type="submit" ?disabled=${this.busy || !this.pass}>${this.busy ? html`<lm-spark size="14"></lm-spark>` : nothing}${t("Entsperren")}</button>
          <button class="btn ghost" type="button" @click=${() => { this.unlocking = ""; this.pass = ""; this.error = ""; }}>${t("Abbrechen")}</button>
        </form>` : html`<div class="acts">${action}</div>`}
      <button class="iconbtn x" title=${t("Schließen")} aria-label=${t("Schließen")} @click=${() => this.close(p)}>${icon("close", 16)}</button>
      ${form && this.error ? html`<div class="err">${this.error}</div>` : nothing}
    </div>`;
  }

  render() {
    const list = this.open();
    return list.length ? html`${list.map(p => this.row(p))}` : nothing;
  }
}

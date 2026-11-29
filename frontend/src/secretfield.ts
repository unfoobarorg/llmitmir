// Geheimnisfeld für Auto-Save: Schlüssel, Passwörter und Tokens werden nicht beim Tippen gespeichert, sondern erst
// mit „Übernehmen“ (danach fragt der Server nach, siehe autosave.ts). Zeigt „•••“ für gespeicherte Werte.
import { LitElement, css, html, nothing } from "lit";
import { property, state } from "lit/decorators.js";
import { safeElement, base } from "./ui";
import { t } from "./i18n";

export const MASK = "•••";

/** Liegt das Feld in einem Geheimnisfeld? (Der Elementname kann je nach Installation einen Präfix haben.) */
export const inSecretField = (el: Element | null | undefined) => (el?.getRootNode() as any)?.host instanceof SecretField;

@safeElement("lm-secret")
export class SecretField extends LitElement {
  /** Gespeicherter Wert („•••“ oder leer). */
  @property() value = "";
  @property() placeholder = "";
  /** Leeres Feld übernehmen = Geheimnis entfernen (nur, wo das erlaubt ist). */
  @property({ type: Boolean }) clearable = false;
  @state() private draft: string | null = null;
  static styles = [base, css`
    :host { display: flex; gap: 6px; align-items: center; min-width: 0; }
    input { flex: 1; min-width: 0; }
    .btn { flex: none; }`];

  private apply() {
    const v = this.draft ?? "";
    if (!v && !this.clearable) return;
    this.dispatchEvent(new CustomEvent("apply", { detail: v, bubbles: true, composed: true }));
    this.draft = null;
  }

  render() {
    const editing = this.draft !== null;
    const show = editing ? this.draft! : this.value || "";
    return html`<input type="password" autocomplete="off" placeholder=${this.placeholder} .value=${show}
        @focus=${(e: any) => { if (e.target.value === MASK) { e.target.value = ""; this.draft = ""; } }}
        @input=${(e: any) => { this.draft = e.target.value; }}
        @keydown=${(e: KeyboardEvent) => { if (e.key === "Enter") { e.preventDefault(); this.apply(); } if (e.key === "Escape") this.draft = null; }}
        @blur=${() => { if (this.draft === "") this.draft = null; }}>
      ${editing && (this.draft || this.clearable) ? html`<button class="btn primary" type="button" @mousedown=${(e: Event) => e.preventDefault()}
        @click=${() => this.apply()}>${t("Übernehmen")}</button>` : nothing}`;
  }
}

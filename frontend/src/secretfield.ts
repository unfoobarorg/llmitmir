// Geheimnisfeld für Auto-Save: Schlüssel, Passwörter und Tokens werden nicht beim Tippen gespeichert, sondern erst
// mit „Übernehmen“ (danach fragt der Server nach, siehe autosave.ts). Zeigt „•••“ für gespeicherte Werte.
import { LitElement, css, html, nothing } from "lit";
import { property, state } from "lit/decorators.js";
import { safeElement, base } from "./ui";
import { t } from "./i18n";

export const MASK = "•••";

/** Steckt irgendwo darunter (auch in Shadow-DOMs) ein getipptes, noch nicht übernommenes Geheimnis?
 *  Das Popup für Einstellungen und Admin fragt dann vor dem Schließen nach – alles andere speichert Auto-Save selbst.
 *  Erkannt werden lm-secret und Seiten, die `unsavedChanges` melden (eigene Geheimnisfelder im Zugang, Entwurf im Modell-Popup). */
export function secretDraftIn(root: Element | ShadowRoot | null | undefined): boolean {
  if (!root) return false;
  const walk = (r: Element | ShadowRoot): boolean => {
    for (const el of Array.from(r.querySelectorAll("*"))) {
      if ((el instanceof SecretField && el.pending) || (el as any).unsavedChanges === true) return true;
      if (el.shadowRoot && walk(el.shadowRoot)) return true;
    }
    return false;
  };
  if (root instanceof Element && (root as any).unsavedChanges === true) return true;  // z. B. lm-admin selbst (Modell-Popup)
  return (root instanceof Element && root.shadowRoot ? walk(root.shadowRoot) : false) || walk(root);
}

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
  /** Etwas getippt, aber noch nicht übernommen. */
  get pending() { return !!this.draft; }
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
        @keydown=${(e: KeyboardEvent) => { if (e.key === "Enter") { e.preventDefault(); this.apply(); } if (e.key === "Escape" && this.draft !== null) { e.preventDefault(); this.draft = null; } }}
        @blur=${() => { if (this.draft === "") this.draft = null; }}>
      ${editing && (this.draft || this.clearable) ? html`<button class="btn primary" type="button" @mousedown=${(e: Event) => e.preventDefault()}
        @click=${() => this.apply()}>${t("Übernehmen")}</button>` : nothing}`;
  }
}

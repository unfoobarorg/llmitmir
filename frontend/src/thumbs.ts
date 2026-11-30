// Miniaturen verarbeiteter Bilder (Rückmeldung L1): rechts neben dem Prompt (angehängte Fotos, Screenshots) und neben
// der Antwort (Bilder, die ein Werkzeug in diesem Schritt gelesen hat). Ein Klick zeigt das Bild groß und wo es
// verarbeitet wurde. Geladen wird nur, was die Person ohnehin sehen darf: Dateien ihres Arbeitsbereichs oder Projekts
// (mit Anmeldung) und Vorschauen, die als data:-JPEG im Werkzeugschritt stecken – nie eine fremde Adresse (safeurl.ts).
import { LitElement, css, html, nothing } from "lit";
import { property, state } from "lit/decorators.js";
import { icon, safeElement } from "./ui";
import { store } from "./api";
import { t } from "./i18n";
import { openFileViewer, openImagePreview } from "./viewer";
import { MAX_SHOWN, safeThumbSrc, type Thumb } from "./thumblogic";

export { IMAGE_NAME, attachmentThumbs, toolThumbs, type Thumb } from "./thumblogic";

/** Kleine Bilder untereinander; Klick öffnet die Großansicht. */
@safeElement("lm-thumbs")
export class Thumbs extends LitElement {
  @property({ attribute: false }) items: Thumb[] = [];
  @state() private urls: Record<string, string> = {};
  private made: string[] = [];

  static styles = css`
    :host { display: flex; flex-direction: column; gap: 6px; flex: none; }
    button { width: 48px; height: 48px; padding: 0; border: 1px solid var(--lm-line); border-radius: 10px; overflow: hidden;
      background: var(--lm-hover); cursor: zoom-in; display: grid; place-items: center; color: var(--lm-muted); }
    button:hover { border-color: var(--lm-accent); }
    button:focus-visible { outline: 2px solid var(--lm-accent); outline-offset: 1px; }
    img { width: 100%; height: 100%; object-fit: cover; display: block; }
    .more { font-size: 12px; font-weight: 600; cursor: pointer; }
    svg { width: 18px; height: 18px; }
  `;

  disconnectedCallback() {
    super.disconnectedCallback();
    this.made.forEach(u => URL.revokeObjectURL(u));
    this.made = [];
    this.urls = {};
  }

  updated() {
    // Dateien ohne Vorschau (angehängte Bilder): mit Anmeldung aus dem Arbeitsbereich laden
    for (const it of this.items.slice(0, MAX_SHOWN)) {
      const key = it.file ? `${it.file.scope}/${it.file.owner}/${it.file.name}` : "";
      if (it.src || !key || key in this.urls) continue;
      this.urls = { ...this.urls, [key]: "" };
      store.api.fileBlob(it.file!.scope, it.file!.owner, it.file!.name).then(({ blob, type }) => {
        if (!type.startsWith("image/") || /heic|heif|tiff/i.test(type)) return;  // HEIC/TIFF zeigt der Browser nicht: Symbol
        const u = URL.createObjectURL(blob);
        if (!this.isConnected) { URL.revokeObjectURL(u); return; }
        this.made.push(u);
        this.urls = { ...this.urls, [key]: u };
      }).catch(() => { /* Datei weg: Symbol bleiben */ });
    }
  }

  private open(it: Thumb) {
    if (it.file) openFileViewer(it.file.scope, it.file.owner, it.file.name, it.caption);
    else if (it.src && safeThumbSrc(it.src)) openImagePreview(it.src, it.name, it.caption);
  }

  render() {
    const items = this.items || [];
    if (!items.length) return nothing;
    const shown = items.length > MAX_SHOWN ? items.slice(0, MAX_SHOWN - 1) : items;
    return html`${shown.map(it => {
      const key = it.file ? `${it.file.scope}/${it.file.owner}/${it.file.name}` : "";
      const src = it.src && safeThumbSrc(it.src) ? it.src : this.urls[key] || "";
      return html`<button title=${`${it.name} – ${it.caption}`} aria-label=${t("Bild {n} groß anzeigen", { n: it.name })}
        @click=${() => this.open(it)}>${src ? html`<img src=${src} alt="" loading="lazy">` : icon("mdi:image-outline", 18)}</button>`;
    })}
    ${items.length > MAX_SHOWN ? html`<button class="more" title=${items.slice(MAX_SHOWN - 1).map(x => x.name).join(", ")}
      aria-label=${t("{n} weitere Bilder", { n: items.length - (MAX_SHOWN - 1) })}
      @click=${() => this.open(items[MAX_SHOWN - 1])}>+${items.length - (MAX_SHOWN - 1)}</button>` : nothing}`;
  }
}

// Eigene Hintergrundbilder: Liste mit Hochladen und Löschen – im Hintergrund-Dialog (zum Wählen) und unter
// Einstellungen → Allgemein (zum Verwalten). Server: custom_components/llmitmir/backgrounds.py, ADR 0011.
// Hochladen und Löschen sind sofortige Aktionen (kein Speichern-Knopf); das Bild lädt der Browser vorverkleinert hoch.
import { css, html, nothing } from "lit";
import { property, state } from "lit/decorators.js";
import { StoreElement, base, icon, confirmDialog, safeElement } from "./ui";
import { store } from "./api";
import { t } from "./i18n";
import { forgetImage, imageUrl, prepareUpload } from "./bgimages";

@safeElement("lm-bg-images")
export class BgImages extends StoreElement {
  /** Bilder lassen sich anklicken (Ereignis „pick“ mit der Bild-ID); sonst nur verwalten. */
  @property({ type: Boolean }) pickable = false;
  /** ID des aktuell gewählten Bildes (Rahmen). */
  @property() current = "";
  @state() private busy = false;
  @state() private error = "";

  static styles = [base, css`
    :host { display: block; }
    .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(110px, 1fr)); gap: 8px; }
    .thumb { aspect-ratio: 16 / 10; border-radius: 9px; border: 1px solid var(--lm-line); background: var(--lm-side) center / cover; position: relative; padding: 0; }
    .thumb.pick { cursor: pointer; }
    .thumb.on { outline: 2px solid var(--lm-accent); outline-offset: 1px; }
    .thumb .x { position: absolute; top: 3px; right: 3px; width: 24px; height: 24px; border-radius: 50%; background: var(--lm-raise);
      border: 1px solid var(--lm-line); display: grid; place-items: center; color: var(--lm-text); cursor: pointer; }
    .name { position: absolute; left: 4px; bottom: 4px; max-width: calc(100% - 8px); font-size: 11px; padding: 1px 6px; border-radius: 6px;
      background: color-mix(in srgb, var(--lm-side) 82%, transparent); color: var(--lm-text); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .own { display: flex; gap: 8px; margin-top: 10px; align-items: center; flex-wrap: wrap; }
    .err { color: var(--lm-err); font-size: 13px; margin-top: 6px; }
  `];

  private get images(): any[] { return store.data?.backgrounds?.images || []; }
  private get limit(): number { return store.data?.backgrounds?.limit ?? 0; }

  private async upload(file: File | undefined) {
    if (!file) return;
    this.error = ""; this.busy = true;
    try {
      const { name, data } = await prepareUpload(file);
      const img = await store.api.ws("background/add", { name, data });
      await store.load();
      if (this.pickable) this.dispatchEvent(new CustomEvent("pick", { detail: img.id, bubbles: true, composed: true }));
    } catch (e: any) { this.error = String(e?.message || e); }
    this.busy = false;
  }

  private async del(img: any) {
    if (!(await confirmDialog(t("Bild „{name}“ löschen? Wo es Hintergrund ist, fällt der Hintergrund weg.", { name: img.name })))) return;
    this.error = "";
    try {
      await store.api.ws("background/delete", { image_id: img.id });
      forgetImage(img.id);
      await store.load();
      this.dispatchEvent(new CustomEvent("deleted", { detail: img.id, bubbles: true, composed: true }));
    } catch (e: any) { this.error = String(e?.message || e); }
  }

  render() {
    const full = this.limit <= this.images.length;
    return html`
      <div class="grid">${this.images.map((img: any) => html`<div class="thumb ${this.pickable ? "pick" : ""} ${this.current === img.id ? "on" : ""}"
        style=${imageUrl(img.id) ? `background-image:url("${imageUrl(img.id)}")` : ""} title=${img.name}
        @click=${() => this.pickable && this.dispatchEvent(new CustomEvent("pick", { detail: img.id, bubbles: true, composed: true }))}>
        <span class="name">${img.name}</span>
        <span class="x" role="button" tabindex="0" title=${t("Bild löschen")} @click=${(e: Event) => { e.stopPropagation(); this.del(img); }}
          @keydown=${(e: KeyboardEvent) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); e.stopPropagation(); this.del(img); } }}>${icon("trash", 14)}</span></div>`)}</div>
      ${!this.images.length ? html`<div class="hint">${t("Noch keine eigenen Bilder.")}</div>` : nothing}
      <div class="hint" style="margin-top:10px">${t("Nur du siehst deine Bilder. JPEG, PNG oder WebP bis 2 MB; sie werden auf 1024 Pixel verkleinert, Ortsangaben fallen weg.")}</div>
      <div class="own"><label class="btn ${full ? "disabled" : ""}" style="cursor:pointer">${icon("plus", 16)} ${t("Bild hochladen")}
        <input type="file" hidden accept="image/jpeg,image/png,image/webp" ?disabled=${this.busy || full}
          @change=${(e: Event) => { const i = e.target as HTMLInputElement; this.upload(i.files?.[0]); i.value = ""; }} /></label>
        <span class="hint">${this.images.length} / ${this.limit}</span>
        ${this.limit <= 0 ? html`<span class="hint">${t("Eigene Bilder sind vom Admin ausgeschaltet.")}</span>` : nothing}</div>
      ${this.error ? html`<div class="err">${this.error}</div>` : nothing}`;
  }
}

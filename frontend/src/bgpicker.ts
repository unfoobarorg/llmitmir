// Hintergrund wählen (im Popup): Muster in einer der zwölf Farben, Emoji oder eigenes Bild – für Chat, Projekt oder Sektion.
// Gespeichert wird über WS `background/set` (Server: backgrounds.py). Nur Expertenansicht (zuerst), siehe main.ts.
import { css, html, nothing } from "lit";
import { property, state } from "lit/decorators.js";
import { StoreElement, base, icon, confirmDialog, safeElement } from "./ui";
import { store } from "./api";
import { t } from "./i18n";
import { COLORS, colorCss, colorDot, colorLabel, colorTokens, isColor } from "./colors";
import { EMOJIS, PATTERNS, bgAttrs, type Pattern } from "./backgrounds";
import { bgCss, bgTokens } from "./bgstyle";
import { forgetImage, imageUrl, prepareUpload } from "./bgimages";

type Tab = "pattern" | "emoji" | "image";

const patternName = (p: Pattern) => ({ solid: t("Einfarbig"), dots: t("Punkte"), stripes: t("Streifen"), checks: t("Karo"),
  grid: t("Raster"), waves: t("Wellen"), zigzag: t("Zickzack"), gradient: t("Farbverlauf") })[p];

@safeElement("lm-bg-picker")
export class BgPicker extends StoreElement {
  /** Was einen Hintergrund bekommt: "chat", "project" oder "section" – und der Eintrag selbst (Objekt aus store.data). */
  @property() kind: "chat" | "project" | "section" = "chat";
  @property({ attribute: false }) item: any = null;
  @state() private tab: Tab = "pattern";
  @state() private color = "";
  @state() private emoji = "";
  @state() private busy = false;
  @state() private error = "";

  static styles = [base, colorTokens, bgTokens, colorCss, bgCss, css`
    :host { display: flex; flex-direction: column; min-height: 0; flex: 1; }
    header { display: flex; align-items: center; gap: 8px; padding: 14px 16px 6px; }
    header b { font-size: 15px; }
    .prev { margin: 4px 16px 10px; padding: 10px 14px; border-radius: 9px; background: var(--lm-side); font-size: 13.5px; display: flex; align-items: center; gap: 8px; }
    .tabs { display: flex; gap: 4px; padding: 0 16px 8px; }
    .tabs button { flex: 1; }
    .tabs button.on { background: var(--lm-accent-soft); color: var(--lm-accent); border-color: transparent; }
    .body { flex: 1; overflow-y: auto; padding: 4px 16px 12px; min-height: 0; }
    .colors { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 12px; }
    .colors button { width: 28px; height: 28px; border-radius: 50%; padding: 0; display: grid; place-items: center; }
    .colors button.on { outline: 2px solid var(--lm-text); outline-offset: 2px; }
    .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(96px, 1fr)); gap: 8px; }
    .sw { height: 56px; border-radius: 9px; border: 1px solid var(--lm-line); background: var(--lm-side); padding: 0; position: relative;
      cursor: pointer; display: flex; align-items: flex-end; justify-content: center; font-size: 11.5px; color: var(--lm-text); }
    .sw span { padding: 1px 6px; border-radius: 6px; background: color-mix(in srgb, var(--lm-side) 80%, transparent); margin-bottom: 4px; }
    .sw.on { outline: 2px solid var(--lm-accent); outline-offset: 1px; }
    .em { display: grid; grid-template-columns: repeat(auto-fill, minmax(44px, 1fr)); gap: 6px; }
    .em button { font-size: 22px; height: 44px; padding: 0; }
    .em button.on { outline: 2px solid var(--lm-accent); outline-offset: 1px; }
    .own { display: flex; gap: 6px; margin-top: 12px; } .own input { flex: 1; min-width: 0; }
    .thumb { aspect-ratio: 16 / 10; border-radius: 9px; border: 1px solid var(--lm-line); background: var(--lm-side) center / cover; position: relative; cursor: pointer; padding: 0; }
    .thumb.on { outline: 2px solid var(--lm-accent); outline-offset: 1px; }
    .thumb .x { position: absolute; top: 3px; right: 3px; width: 24px; height: 24px; border-radius: 50%; background: var(--lm-raise);
      border: 1px solid var(--lm-line); display: grid; place-items: center; color: var(--lm-text); }
    footer { display: flex; align-items: center; gap: 8px; padding: 10px 16px 14px; border-top: 1px solid var(--lm-line); }
    .err { color: var(--lm-err); font-size: 13px; padding: 0 16px 6px; }
  `];

  private get images(): any[] { return store.data?.backgrounds?.images || []; }
  private get limit(): number { return store.data?.backgrounds?.limit ?? 0; }
  private get cur(): any { return this.item?.bg || null; }

  willUpdate(ch: Map<string, any>) {
    if (ch.has("item") && this.item) {
      this.color = isColor(this.item.color) ? this.item.color : (this.color || "blue");
      this.tab = this.cur?.kind === "emoji" ? "emoji" : this.cur?.kind === "image" ? "image" : "pattern";
      this.emoji = ""; this.error = "";
    }
  }

  private async set(bg: any, color?: string) {
    this.error = ""; this.busy = true;
    try {
      const msg: any = { kind: this.kind, item_id: this.item.id, bg };
      if (color !== undefined) msg.color = color;
      const res = await store.api.ws("background/set", msg);
      this.item = { ...this.item, ...res };   // die Vorschau folgt gleich, der Store zieht nach
    } catch (e: any) { this.error = String(e?.message || e); }
    this.busy = false;
  }

  private async upload(file: File | undefined) {
    if (!file) return;
    this.error = ""; this.busy = true;
    try {
      const { name, data } = await prepareUpload(file);
      const img = await store.api.ws("background/add", { name, data });
      await store.load();
      await this.set({ kind: "image", image: img.id });
    } catch (e: any) { this.error = String(e?.message || e); }
    this.busy = false;
  }

  private async del(img: any) {
    if (!(await confirmDialog(t("Bild „{name}“ löschen? Wo es Hintergrund ist, fällt der Hintergrund weg.", { name: img.name })))) return;
    try {
      await store.api.ws("background/delete", { image_id: img.id });
      forgetImage(img.id);
      await store.load();
      this.item = { ...this.item, bg: this.cur?.image === img.id ? null : this.cur };
    } catch (e: any) { this.error = String(e?.message || e); }
  }

  private close() { this.dispatchEvent(new CustomEvent("close", { bubbles: true, composed: true })); }

  private swatch(p: Pattern) {
    const a = bgAttrs({ bg: { kind: "pattern", pattern: p }, color: this.color });
    const on = this.cur?.kind === "pattern" && this.cur.pattern === p && this.item?.color === this.color;
    return html`<button class="sw ${a.cls} ${on ? "on" : ""}" style=${a.style} ?disabled=${this.busy} @click=${() => this.set({ kind: "pattern", pattern: p }, this.color)}>
      <span>${patternName(p)}</span></button>`;
  }

  render() {
    if (!this.item) return nothing;
    const a = bgAttrs(this.item, imageUrl);
    const canImages = this.limit > 0 || this.images.length > 0;
    const tabs: [Tab, string][] = [["pattern", t("Muster")], ["emoji", t("Emoji")], ...(canImages ? [["image", t("Eigene Bilder")] as [Tab, string]] : [])];
    return html`
      <header><b class="grow">${t("Hintergrund")}</b>
        <button class="iconbtn" title=${t("Schließen")} @click=${() => this.close()}>${icon("close", 18)}</button></header>
      <div class="prev ${a.cls}" style=${a.style}>${colorDot(this.item.color, 10)}<span class="ellipsis">${this.item.name || this.item.title || t("Neuer Chat")}</span></div>
      <div class="tabs">${tabs.map(([k, label]) => html`<button class="btn ${this.tab === k ? "on" : ""}" @click=${() => (this.tab = k)}>${label}</button>`)}</div>
      <div class="body">${this.tab === "pattern" ? html`
          <div class="colors">${COLORS.map(c => html`<button class="btn ${this.color === c ? "on" : ""}" title=${colorLabel(c)} style="background:var(--lm-c-${c})"
            @click=${() => (this.color = c)}></button>`)}</div>
          <div class="grid">${PATTERNS.map(p => this.swatch(p))}</div>
          <div class="hint" style="margin-top:10px">${t("Das Muster nutzt die Farbe des Eintrags – wer es wählt, setzt damit auch seine Farbmarke.")}</div>`
        : this.tab === "emoji" ? html`
          <div class="em">${EMOJIS.map(e => html`<button class="btn ${this.cur?.kind === "emoji" && this.cur.emoji === e ? "on" : ""}" ?disabled=${this.busy}
            @click=${() => this.set({ kind: "emoji", emoji: e })}>${e}</button>`)}</div>
          <div class="own"><input .value=${this.emoji} maxlength="16" placeholder=${t("Eigenes Emoji")} aria-label=${t("Eigenes Emoji")}
            @input=${(e: Event) => (this.emoji = (e.target as HTMLInputElement).value)}
            @keydown=${(e: KeyboardEvent) => { e.stopPropagation(); if (e.key === "Enter" && this.emoji.trim()) this.set({ kind: "emoji", emoji: this.emoji.trim() }); }} />
            <button class="btn" ?disabled=${this.busy || !this.emoji.trim()} @click=${() => this.set({ kind: "emoji", emoji: this.emoji.trim() })}>${t("Übernehmen")}</button></div>`
        : html`
          <div class="grid">${this.images.map((img: any) => html`<button class="thumb ${this.cur?.kind === "image" && this.cur.image === img.id ? "on" : ""}"
            style=${imageUrl(img.id) ? `background-image:url("${imageUrl(img.id)}")` : ""} title=${img.name} ?disabled=${this.busy}
            @click=${() => this.set({ kind: "image", image: img.id })}>
            <span class="x" role="button" title=${t("Bild löschen")} @click=${(e: Event) => { e.stopPropagation(); this.del(img); }}>${icon("trash", 14)}</span></button>`)}</div>
          ${!this.images.length ? html`<div class="hint">${t("Noch keine eigenen Bilder.")}</div>` : nothing}
          <div class="hint" style="margin-top:10px">${t("Nur du siehst deine Bilder. JPEG, PNG oder WebP bis 2 MB; sie werden auf 1024 Pixel verkleinert, Ortsangaben fallen weg.")}</div>
          <div class="own"><label class="btn ${this.limit > this.images.length ? "" : "disabled"}" style="cursor:pointer">${icon("plus", 16)} ${t("Bild hochladen")}
            <input type="file" hidden accept="image/jpeg,image/png,image/webp" ?disabled=${this.busy || this.limit <= this.images.length}
              @change=${(e: Event) => { const i = e.target as HTMLInputElement; this.upload(i.files?.[0]); i.value = ""; }} /></label>
            <span class="hint" style="align-self:center">${this.images.length} / ${this.limit}</span></div>`}</div>
      ${this.error ? html`<div class="err">${this.error}</div>` : nothing}
      <footer><button class="btn" ?disabled=${this.busy || !this.cur} @click=${() => this.set(null)}>${t("Kein Hintergrund")}</button>
        <span class="grow"></span><button class="btn primary" @click=${() => this.close()}>${t("Fertig")}</button></footer>`;
  }
}

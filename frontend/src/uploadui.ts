// Anzeige eines Uploads: Dateiname, Balken, „Lädt hoch … 42 % (78 von 187 MB)“, Abbrechen – und Fehler, die stehen
// bleiben, bis man sie schließt. Genutzt am Eingabefeld, bei Projektdateien und bei Skill-Dateien.
import { LitElement, css, html, nothing } from "lit";
import { property } from "lit/decorators.js";
import { base, icon, safeElement } from "./ui";
import { t } from "./i18n";
import type { UploadTask } from "./uploadtask";

@safeElement("lm-upload-status")
export class UploadStatus extends LitElement {
  /** Laufender oder gescheiterter Upload; erledigte Uploads zeigt das Element nicht mehr. */
  @property({ attribute: false }) task: UploadTask | null = null;
  /** Fehler, der vor dem Hochladen auffiel (Datei zu groß). */
  @property() note = "";
  /** Zusatz unter einer Fehlermeldung, z. B. dass Text und Anhänge wieder im Eingabefeld stehen. */
  @property() restored = "";
  private _off?: () => void;
  private _watched: UploadTask | null = null;

  static styles = [base, css`
    :host { display: block; }
    .up { display: flex; align-items: center; gap: 10px; margin: 0 6px 8px; padding: 9px 10px 9px 12px; border-radius: 14px;
      font-size: 13.5px; background: var(--lm-panel); border: 1px solid var(--lm-line); color: var(--lm-text); animation: fadeIn .2s; }
    .up > svg { flex: none; color: var(--lm-accent); }
    .up.err { background: color-mix(in srgb, var(--lm-err) 10%, var(--lm-panel)); border-color: color-mix(in srgb, var(--lm-err) 40%, var(--lm-line)); }
    .up.err > svg { color: var(--lm-err); }
    .grow { flex: 1 1 auto; min-width: 0; }
    .ut { display: flex; gap: 8px; align-items: baseline; justify-content: space-between; }
    .ut .ellipsis { min-width: 0; font-weight: 500; }
    .ut .pct { flex: none; color: var(--lm-muted); font-variant-numeric: tabular-nums; }
    .ubar { height: 6px; border-radius: 3px; background: var(--lm-hover); overflow: hidden; margin-top: 6px; }
    .ubar i { display: block; height: 100%; background: var(--lm-accent); border-radius: 3px; transition: width .3s; }
    .btn { flex: none; }
    .hint { margin-top: 2px; }
    @container (max-width: 420px) { .ut { flex-direction: column; gap: 0; } }
  `];

  protected willUpdate(ch: Map<string, any>) {
    if (ch.has("task") && this.task !== this._watched) this.watch();
  }
  connectedCallback() { super.connectedCallback(); if (this.task) this.watch(); }
  disconnectedCallback() { super.disconnectedCallback(); this._off?.(); this._off = undefined; this._watched = null; }

  private watch() {
    this._off?.();
    this._watched = this.task;
    this._off = this.task?.listen(() => this.requestUpdate());
  }

  private close() { this.dispatchEvent(new CustomEvent("close")); }

  render() {
    if (this.note) return this.error(this.note, "");
    const u = this.task;
    if (!u || u.state === "ok") return nothing;
    if (u.running) {
      return html`<div class="up" role="status" aria-live="polite">${icon("upload", 18)}
        <div class="grow"><div class="ut"><span class="ellipsis" title=${u.name}>${u.name}</span><span class="pct">${u.label}</span></div>
          <div class="ubar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow=${Math.round(u.frac * 100)}>
            <i style="width:${(u.frac * 100).toFixed(1)}%"></i></div></div>
        <button class="btn" @click=${() => u.abort()}>${t("Abbrechen")}</button></div>`;
    }
    return this.error(u.state === "aborted" ? t("Hochladen abgebrochen") : t("Hochladen fehlgeschlagen"), u.state === "error" ? u.error : "");
  }

  private error(title: string, detail: string) {
    return html`<div class="up err" role="alert">${icon("alert", 18)}
      <div class="grow"><b>${title}</b>${detail ? html` – ${detail}` : nothing}${this.restored && !this.note ? html`<div class="hint">${this.restored}</div>` : nothing}</div>
      <button class="iconbtn" title=${t("Schließen")} @click=${this.close}>${icon("close", 16)}</button></div>`;
  }
}

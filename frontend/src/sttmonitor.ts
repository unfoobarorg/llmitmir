// Admin → Monitoring: Tempo der Spracherkennung. Wo bei einer Abschrift die Zeit bleibt – bei LLMitMir (Drossel,
// Warten auf ein Limit, Empfang) oder beim Anbieter. Nur Zahlen der letzten Abschriften seit dem Start von Home
// Assistant, nur im Arbeitsspeicher (sttstats.py).
import { css, html, nothing } from "lit";
import { state } from "lit/decorators.js";
import { StoreElement, base, icon, safeElement, fmtTime } from "./ui";
import { store } from "./api";
import { t, dateLocale } from "./i18n";
import { group, row, more, empty, settingsCss } from "./setui";
import { STT_ROWS, fmtValue, sttVerdict } from "./sttstatsview";

const KINDS: [string, string][] = [["", "Alle"], ["final", "Diktat und fertige Äußerungen"], ["interim", "Zwischenabschriften"],
  ["check", "Lauschen auf Stopp und Rufnamen"], ["part", "Teile langer Diktate"]];

const styles = css`
  :host { display: block; }
  .tiles { display: grid; grid-template-columns: repeat(auto-fill, minmax(130px, 1fr)); gap: 8px; padding: 12px 14px; }
  .tile { border: 1px solid var(--lm-line); border-radius: 12px; padding: 10px 12px; background: var(--lm-panel); }
  .tile b { display: block; font-size: 20px; font-variant-numeric: tabular-nums; } .tile span { font-size: 12px; color: var(--lm-muted); }
  .tw { overflow-x: auto; padding: 0 14px 12px; }
  table { width: 100%; border-collapse: collapse; font-size: 13px; }
  td, th { padding: 6px; border-bottom: 1px solid var(--lm-line); text-align: left; }
  th { font-weight: 600; color: var(--lm-muted); font-size: 12px; white-space: nowrap; }
  td.num, th.num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
  .filters { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; padding: 12px 14px 0; }
  .filters select { width: auto; padding: 6px 8px; font-size: 13.5px; }
  .verdict { padding: 0 14px 10px; font-size: 13.5px; }
`;

@safeElement("lm-stt-monitor")
export class SttMonitor extends StoreElement {
  @state() private res: any = null;
  @state() private kind = "";
  @state() private busy = false;
  static styles = [base, settingsCss, styles];
  connectedCallback() { super.connectedCallback(); void this.load(); }

  private async load() {
    this.busy = true;
    try { this.res = await store.api.ws("admin/stt_stats", this.kind ? { kind: this.kind } : {}); } catch (e: any) { store.notify(e.message); }
    this.busy = false;
  }
  private async reset() {
    try { await store.api.ws("admin/stt_stats_reset"); void this.load(); } catch (e: any) { store.notify(e.message); }
  }

  private verdict(r: any) {
    const v = sttVerdict(r);
    const text = v === "provider" ? t("Die Zeit liegt fast ganz beim Anbieter (Erkennung und Übertragung dorthin). LLMitMir kann daran wenig ändern.")
      : v === "waiting" ? t("Ein großer Teil ist Wartezeit in LLMitMir: eigene Drossel oder Limit des Anbieters. Viele Abschriften kurz hintereinander?")
      : v === "upload" ? t("Ein großer Teil geht beim Empfang der Aufnahme verloren – die Verbindung vom Gerät zu Home Assistant ist langsam.")
      : t("Die Zeit verteilt sich – siehe Tabelle.");
    return v === "none" ? nothing : html`<div class="verdict">${text}</div>`;
  }

  private body() {
    const r = this.res; const loc = dateLocale();
    if (!r) return html`<lm-spark></lm-spark>`;
    const s = r.stats || {};
    const share = r.provider_share === null || r.provider_share === undefined ? "–" : `${Math.round(r.provider_share * 100)} %`;
    const rtf = r.provider_per_audio_s === null || r.provider_per_audio_s === undefined ? "–"
      : t("{s} s je Minute", { s: (r.provider_per_audio_s * 60).toLocaleString(loc, { maximumFractionDigits: 1 }) });
    return html`
      <div class="filters"><select @change=${(e: any) => { this.kind = e.target.value; void this.load(); }}>
        ${KINDS.map(([k, l]) => html`<option value=${k} ?selected=${this.kind === k}>${t(l)}</option>`)}</select>
        <button class="btn ghost" ?disabled=${this.busy} @click=${() => this.load()}>${icon("retry", 15)} ${t("Aktualisieren")}</button></div>
      ${!r.count ? empty("sparkle", t("Seit dem Start von Home Assistant noch keine Abschrift.")) : html`
        <div class="tiles">
          ${[[t("Abschriften"), String(r.count)],
            [t("Median gesamt"), fmtValue(s.total_ms?.median, "ms", loc)],
            [t("95 % unter"), fmtValue(s.total_ms?.p95, "ms", loc)],
            [t("Anteil Anbieter"), share],
            [t("Anbieter je Minute Audio"), rtf],
            [t("Am Limit / ausgelassen"), `${r.outcomes?.limit || 0} / ${r.outcomes?.skipped || 0}`],
            [t("Je Minute Audio: Sprache fest / automatisch"), `${perMin(r.by_lang?.fixed?.provider_per_audio_s)} / ${perMin(r.by_lang?.auto?.provider_per_audio_s)}`]]
            .map(([l, v]) => html`<div class="tile"><b>${v}</b><span>${l}</span></div>`)}</div>
        ${this.verdict(r)}
        <div class="tw"><table>
          <tr><th></th><th class="num">${t("Median")}</th><th class="num">${t("95 % unter")}</th></tr>
          ${STT_ROWS.map(([k, l, u]) => html`<tr><td>${t(l)}</td><td class="num">${fmtValue(s[k]?.median, u, loc)}</td><td class="num">${fmtValue(s[k]?.p95, u, loc)}</td></tr>`)}
        </table></div>
        <div class="tw"><table>
          <tr><th>${t("Zeit")}</th><th>${t("Art")}</th><th>${t("Ergebnis")}</th><th class="num">${t("Audio")}</th><th class="num">${t("Gesamt")}</th><th class="num">${t("Anbieter")}</th><th class="num">${t("Warten")}</th></tr>
          ${(r.recent || []).map((x: any) => html`<tr><td>${x.at ? fmtTime(x.at) : "–"}</td><td>${x.kind}</td><td>${x.outcome}</td>
            <td class="num">${fmtValue(x.audio_s, "s", loc)}</td><td class="num">${fmtValue(x.total_ms, "ms", loc)}</td>
            <td class="num">${fmtValue(x.provider_ms, "ms", loc)}</td><td class="num">${fmtValue((x.throttle_ms || 0) + (x.limit_ms || 0), "ms", loc)}</td></tr>`)}
        </table></div>`}`;
  }

  render() {
    return group(t("Tempo der Spracherkennung"), html`${this.body()}
      ${row(t("Messung zurücksetzen"), t("Zum Beispiel nach einem Wechsel des Anbieters oder Modells, um neu zu messen."),
        html`<button class="btn ghost" @click=${() => this.reset()}>${t("Zurücksetzen")}</button>`)}
      ${more(html`${t("Gemessen wird in Home Assistant, vom Eingang der Aufnahme bis zur fertigen Abschrift. „Beim Anbieter“ enthält die Übertragung von Home Assistant zum Anbieter, die Erkennung und die Antwort. „Eigene Drossel“ ist der Abstand, den LLMitMir zu anderen Anfragen mit demselben Schlüssel hält; „Warten auf Limit“ die Pausen, wenn der Anbieter ein Limit meldet.")}
        ${t("„Sprache fest / automatisch“ vergleicht die Anbieterzeit, wenn die Sprache beim Sprechen fest eingestellt ist bzw. die Spracherkennung sie selbst erkennt (Einstellungen → Sprache beim Sprechen).")}
        ${t("Nur Zahlen der letzten {n} Abschriften, nur im Arbeitsspeicher – nach einem Neustart beginnt die Messung von vorn. Keine Texte, keine Personen.", { n: r0(this.res?.keep) })}`)}`,
      { desc: t("Wo bei einer Abschrift die Zeit bleibt: bei LLMitMir oder beim Anbieter.") });
  }
}

/** Anbieterzeit je Minute Audio, aus Sekunden je Sekunde. */
const perMin = (v: any) => (typeof v === "number" ? `${(v * 60).toLocaleString(dateLocale(), { maximumFractionDigits: 1 })} s` : "–");
const r0 = (n: any) => (Number.isFinite(n) ? String(n) : "200");

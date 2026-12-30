// Admin → Kontextauslastung: wie voll der Kontext der Modelle im Alltag ist, wie oft gekürzt und zusammengefasst wird.
// Nur Zahlen je Modell und Art des Laufs, keine Personen und keine Inhalte (ctxstats.py). Die Einstellungen (an/aus,
// Schwelle) speichert der Admin-Bereich selbst über Auto-Save (`change`), die Zahlen lädt dieses Element.
import { css, html, nothing } from "lit";
import { property, state } from "lit/decorators.js";
import { StoreElement, base, icon, fmtNum, safeElement, confirmDialog } from "./ui";
import { store } from "./api";
import { t, dateLocale } from "./i18n";
import { RANGES } from "./auditview";
import { group, row, switchRow, choices, more, empty, settingsCss } from "./setui";
import { band, bucketLabel, dayMax, level, pct, segments, splitRows, BUCKETS } from "./ctxstatsview";
import "./popup";

/** compact_at: gewählte Schwelle oder null = Standard (ctxstats.COMPACT_DEFAULT, folgt späteren Änderungen). v: Format (ctxstats.CONFIG_V). */
export type CtxCfg = { enabled: boolean; warn: number; compact: boolean; compact_at: number | null; v?: number };
export const CTX_DEFAULT: CtxCfg = { enabled: true, warn: 60, compact: true, compact_at: null, v: 2 };
/** Wie ctxstats.py: Standard und Auswahl für „Verdichten ab“. */
export const COMPACT_DEFAULT = 80, COMPACT_CHOICES = [60, 65, 70, 75, 80, 85];

const KIND_LABEL: Record<string, string> = { chat: "Chats", code: "Code", task: "Geplante Aufgaben", sub: "Teilaufgaben" };

const styles = css`
  :host { display: block; }
  .bar { display: flex; height: 10px; border-radius: 5px; overflow: hidden; background: var(--lm-hover); min-width: 90px; }
  .bar > span { display: block; height: 100%; }
  .b-ok { background: color-mix(in srgb, var(--lm-ok, #2f9e44) 70%, var(--lm-panel)); }
  .b-warn { background: var(--lm-warn, #c90); }
  .b-high { background: color-mix(in srgb, var(--lm-err, #d33) 80%, var(--lm-warn, #c90)); }
  .b-over { background: var(--lm-err, #d33); }
  .tw { overflow-x: auto; }
  table { width: 100%; border-collapse: collapse; font-size: 13px; }
  td, th { padding: 7px 6px; border-bottom: 1px solid var(--lm-line); text-align: left; vertical-align: middle; }
  th { font-weight: 600; color: var(--lm-muted); font-size: 12px; white-space: nowrap; }
  td.num, th.num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
  tr.click { cursor: pointer; } tr.click:hover td { background: var(--lm-hover); }
  .l-warn { color: var(--lm-warn, #b7791f); font-weight: 600; } .l-high { color: var(--lm-err); font-weight: 600; }
  .tiles { display: grid; grid-template-columns: repeat(auto-fill, minmax(130px, 1fr)); gap: 8px; padding: 12px 14px; }
  .tile { border: 1px solid var(--lm-line); border-radius: 12px; padding: 10px 12px; background: var(--lm-panel); }
  .tile b { display: block; font-size: 20px; font-variant-numeric: tabular-nums; } .tile span { font-size: 12px; color: var(--lm-muted); }
  .bar-row { display: flex; gap: 10px; align-items: center; padding: 10px 14px 0; }
  .bar-row .bar { flex: 1; height: 12px; }
  td.mname { min-width: 150px; }
  .legend { display: flex; flex-wrap: wrap; gap: 10px; font-size: 12px; color: var(--lm-muted); padding: 8px 14px 12px; }
  .legend i { display: inline-block; width: 10px; height: 10px; border-radius: 3px; margin-right: 4px; vertical-align: -1px; }
  .hist { display: grid; grid-template-columns: repeat(11, 1fr); gap: 4px; align-items: end; height: 130px; }
  .hist .col { display: flex; flex-direction: column; justify-content: flex-end; height: 100%; }
  .hist .col span { display: block; border-radius: 4px 4px 0 0; min-height: 1px; }
  .hlab { display: grid; grid-template-columns: repeat(11, 1fr); gap: 4px; font-size: 10.5px; color: var(--lm-muted); text-align: center; }
  .mpop { display: grid; gap: 14px; padding: 16px 18px; overflow: auto; }
  .mpop h3 { margin: 0; font-size: 17px; padding-right: 40px; }
  .mpop h4 { margin: 0 0 6px; font-size: 13.5px; }
  .dayrow { display: grid; grid-template-columns: 86px 1fr 52px; gap: 8px; align-items: center; font-size: 12.5px; }
  .dayrow .dbar { height: 8px; border-radius: 4px; background: var(--lm-hover); overflow: hidden; display: flex; }
  .filters { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; padding: 12px 14px 0; }
  .filters select { width: auto; padding: 6px 8px; font-size: 13.5px; }
`;

@safeElement("lm-ctx-monitor")
export class CtxMonitor extends StoreElement {
  @property({ attribute: false }) cfg: CtxCfg = CTX_DEFAULT;
  /** Einstellung ändern – speichert der Admin-Bereich (Auto-Save). */
  @property({ attribute: false }) change: (v: CtxCfg) => void = () => {};
  @state() private days = 7;
  @state() private res: any = null;
  @state() private busy = false;
  @state() private open = "";
  static styles = [base, settingsCss, styles];
  connectedCallback() { super.connectedCallback(); void this.load(); }
  updated(ch: Map<string, any>) {
    // Schwelle geändert (Auto-Save): Auswertung neu rechnen lassen
    const old = ch.get("cfg") as CtxCfg | undefined;
    if (old && old.warn !== this.cfg.warn && this.res) void this.load();
  }

  private async load() {
    this.busy = true;
    try { this.res = await store.api.ws("admin/ctx_stats", { days: this.days }); } catch (e: any) { store.notify(e.message); }
    this.busy = false;
  }
  private async reset() {
    if (!(await confirmDialog(t("Alle Zähler der Kontextauslastung löschen? Das lässt sich nicht rückgängig machen."), t("Löschen")))) return;
    try { await store.api.ws("admin/ctx_stats_reset"); store.notify(t("Zähler gelöscht")); void this.load(); } catch (e: any) { store.notify(e.message); }
  }

  private bar(dist: number[], warn: number) {
    const segs = segments(dist || [], warn, this.res?.high || 80);
    return html`<div class="bar" title=${segs.map(s => `${bucketLabel(s.i, t("ab"))}: ${s.n}`).join(" · ")}>
      ${segs.map(s => html`<span class="b-${s.band}" style="width:${s.share}%"></span>`)}</div>`;
  }
  private share(v: number, strong = true) {
    const l = strong ? level(v) : "ok";
    return html`<span class=${l === "ok" ? "" : `l-${l}`}>${pct(v, dateLocale())}</span>`;
  }
  private legend(warn: number) {
    const high = this.res?.high || 80;
    return html`<div class="legend">
      <span><i class="b-ok"></i>${t("unter {w} %", { w: warn })}</span>
      <span><i class="b-warn"></i>${t("{w}–{h} %: wird dümmer", { w: warn, h: high })}</span>
      <span><i class="b-high"></i>${t("{h}–100 %: fast voll", { h: high })}</span>
      <span><i class="b-over"></i>${t("über der Grenze (gekürzt oder abgelehnt)")}</span></div>`;
  }

  private table(rows: any[], warn: number) {
    const r = this.res;
    return html`<div class="tw"><table>
      <tr><th>${t("Modell")}</th><th class="num">${t("Kontext")}</th><th class="num">${t("Aufrufe")}</th><th>${t("Verteilung")}</th>
        <th class="num">Ø</th><th class="num">${t("ab {w} %", { w: warn })}</th><th class="num">${t("ab {h} %", { h: r.high })}</th>
        <th class="num">${t("gekürzt")}</th><th class="num">${t("Läufe ab {h} %", { h: r.high })}</th><th class="num">${t("Zusammengefasst")}</th></tr>
      ${rows.map(m => html`<tr class="click" @click=${() => { this.open = m.model; }}>
        <td class="mname">${r.names?.[m.model] || m.model}</td>
        <td class="num">${r.context?.[m.model] ? fmtNum(r.context[m.model]) : "–"}</td>
        <td class="num">${m.calls.toLocaleString(dateLocale())}</td>
        <td>${this.bar(m.dist, warn)}</td>
        <td class="num">${pct(m.mean, dateLocale())}</td>
        <td class="num">${this.share(m.over_warn)}</td>
        <td class="num">${this.share(m.over_high)}</td>
        <td class="num">${this.share(m.cut)}</td>
        <td class="num">${m.runs ? this.share(m.runs_over_high) : "–"}</td>
        <td class="num">${(m.summaries?.switch || 0) + (m.summaries?.auto || 0) + (m.summaries?.manual || 0) || "–"}</td></tr>`)}
    </table></div>`;
  }

  private tiles(tot: any, warn: number) {
    const sum = (tot.summaries?.switch || 0) + (tot.summaries?.auto || 0) + (tot.summaries?.manual || 0);
    return html`<div class="tiles">
      ${[[t("Modellaufrufe"), tot.calls.toLocaleString(dateLocale())],
        [t("ab {w} % voll", { w: warn }), pct(tot.over_warn, dateLocale())],
        [t("ab {h} % voll", { h: this.res.high }), pct(tot.over_high, dateLocale())],
        [t("gekürzt"), pct(tot.cut, dateLocale())],
        [t("Läufe ab {h} %", { h: this.res.high }), tot.runs ? pct(tot.runs_over_high, dateLocale()) : "–"],
        [t("Zusammenfassungen"), sum.toLocaleString(dateLocale())]]
        .map(([l, v]) => html`<div class="tile"><b>${v}</b><span>${l}</span></div>`)}</div>
      <div class="bar-row">${this.bar(tot.dist, warn)}</div>${this.legend(warn)}`;
  }

  private popup(warn: number) {
    const r = this.res;
    const m = this.open && r ? r.models.find((x: any) => x.model === this.open) : null;
    const close = () => { this.open = ""; };
    if (!m) return html`<lm-popup .open=${false} label="" @close=${close}></lm-popup>`;
    const max = Math.max(1, ...m.dist);
    const dmax = Math.max(1, dayMax(m.days));
    const name = r.names?.[m.model] || m.model;
    return html`<lm-popup open closable place="center" label=${name} width="640px" height="fit-content" @close=${close}><div class="mpop">
      <h3>${name}</h3>
      <div class="hint">${m.model} · ${m.cls === "external" ? t("externes Modell") : t("Hauptanbieter")} · ${t("Kontext {n} Tokens", { n: r.context?.[m.model] ? fmtNum(r.context[m.model]) : "?" })}</div>
      <div><h4>${t("Wie voll war der Kontext bei {n} Aufrufen?", { n: m.calls.toLocaleString(dateLocale()) })}</h4>
        <div class="hist">${Array.from({ length: BUCKETS }, (_, i) => html`<div class="col" title=${`${bucketLabel(i, t("ab"))}: ${m.dist[i] || 0}`}>
          <span class="b-${band(i, warn, r.high)}" style="height:${((m.dist[i] || 0) * 100) / max}%"></span></div>`)}</div>
        <div class="hlab">${Array.from({ length: BUCKETS }, (_, i) => html`<span>${i === BUCKETS - 1 ? "100+" : i * 10}</span>`)}</div></div>
      <div class="tw"><table>
        <tr><th></th><th class="num">${t("Aufrufe")}</th><th class="num">${t("ab {w} %", { w: warn })}</th><th class="num">${t("ab {h} %", { h: r.high })}</th><th class="num">${t("gekürzt")}</th><th class="num">${t("Läufe")}</th><th class="num">${t("Läufe ab {h} %", { h: r.high })}</th></tr>
        ${Object.entries(m.kinds).map(([k, v]: [string, any]) => html`<tr><td>${t(KIND_LABEL[k] || k)}</td><td class="num">${v.calls}</td>
          <td class="num">${this.share(v.over_warn)}</td><td class="num">${this.share(v.over_high)}</td><td class="num">${this.share(v.cut)}</td>
          <td class="num">${v.runs}</td><td class="num">${v.runs ? this.share(v.runs_over_high) : "–"}</td></tr>`)}</table></div>
      <div class="hint">${t("Median {a}, 90 % der Aufrufe unter {b}, höchster Stand {c}. Weggelassene Nachrichten: {d}. Server meldete „zu lang“: {e}-mal. Mit Zusammenfassung statt älterer Nachrichten: {f}.", {
        a: m.median === null ? "–" : bucketLabel(m.median / 10, t("ab")), b: m.p90 === null ? "–" : `${Math.min(100, m.p90 + 10)} %`, c: pct(m.max, dateLocale()),
        d: pct(m.drop, dateLocale()), e: m.retry, f: pct(m.sumu, dateLocale()) })}
        ${t("Zusammengefasst: {s}× beim Modellwechsel, {a}× bei langen Chats, {m}× von Hand.", { s: m.summaries?.switch || 0, a: m.summaries?.auto || 0, m: m.summaries?.manual || 0 })}</div>
      ${m.days.length > 1 ? html`<div><h4>${t("Je Tag (Aufrufe, Anteil ab {w} %)", { w: warn })}</h4>
        ${m.days.slice(-31).map((d: any) => html`<div class="dayrow"><span class="hint">${new Date(d.day + "T12:00:00").toLocaleDateString(dateLocale(), { day: "2-digit", month: "2-digit" })}</span>
          <span class="dbar"><span class="b-ok" style="width:${((d.calls - d.over_warn) * 100) / dmax}%"></span><span class="b-warn" style="width:${((d.over_warn - d.over_high) * 100) / dmax}%"></span><span class="b-high" style="width:${(d.over_high * 100) / dmax}%"></span></span>
          <span class="num hint">${d.calls}</span></div>`)}</div>` : nothing}
    </div></lm-popup>`;
  }

  render() {
    const c = this.cfg; const r = this.res; const warn = c.warn || 60;
    const parts = r ? splitRows(r.models || []) : { local: [], external: [] };
    return html`
      ${group(t("Erfassen"), html`
        ${switchRow(t("Kontextauslastung zählen"), t("Bei jedem Modellaufruf: wie voll der Kontext war, ob gekürzt oder zusammengefasst wurde. Nur Zahlen je Modell und Tag – keine Personen, keine Chats, keine Inhalte."),
          c.enabled, (on) => this.change({ ...c, enabled: on }))}
        ${row(t("„Wird dümmer“ ab"), t("Ab dieser Füllung arbeiten Modelle erfahrungsgemäß merklich schlechter. Die Auswertung markiert den Bereich gelb."), nothing)}
        ${choices("ctxwarn", [50, 60, 70].map(v => ({ value: String(v), label: `${v} %`, desc: v === 60 ? t("Empfohlen") : undefined })),
          String(warn), (v) => this.change({ ...c, warn: Number(v) }))}`)}
      ${group(t("Lange Chats"), html`
        ${switchRow(t("Lange Chats verdichten"), t("Wird ein Chat zu lang, verdichtet ihn das Modell des Chats: Es fasst den älteren Verlauf zusammen, statt ihn später still wegzulassen. Die Nachrichten bleiben im Chat sichtbar. Der Aufruf zählt zum Kontingent der Person; bei einem kostenpflichtigen Modell kostet er Geld."),
          c.compact !== false, (on) => this.change({ ...c, compact: on }))}
        ${row(t("Verdichten ab"), t("Füllung des Kontexts, ab der LLMitMir verdichtet. Kleine Modelle verdichten früher, weil Antwort und Werkzeugergebnisse dort einen größeren Teil brauchen."), html`<select ?disabled=${c.compact === false}
          @change=${(e: any) => this.change({ ...c, v: 2, compact_at: e.target.value ? Number(e.target.value) : null })}>
          <option value="" ?selected=${!c.compact_at}>${t("Standard ({p})", { p: `${COMPACT_DEFAULT} %` })}</option>
          ${COMPACT_CHOICES.map(v => html`<option value=${v} ?selected=${c.compact_at === v}>${v} %</option>`)}</select>`, { dim: c.compact === false })}
        ${more(t("Claude Code fasst bei rund 83 % zusammen, Codex und Cursor bei 90 %, Roo Code erst bei 100 % – alle mit großen Kontextfenstern und eigenem Platz für die Antwort. Lokale Modelle werden nach Messungen (NoLiMa, „Context Rot“) schon früher schlechter. Deshalb 80 % als Standard. LLMitMir kürzt je nach Modell ab 75–90 % und fasst mindestens 5 Prozentpunkte davor zusammen – bei einem Modell mit 8.000 Tokens also schon ab 70 %. Wer möglichst nie im Bereich „wird dümmer“ arbeiten will, stellt die Schwelle darauf."))}`)}
      ${group(t("Lokale Modelle (Hauptanbieter)"), !r ? html`<lm-spark></lm-spark>` : html`
        <div class="filters"><select @change=${(e: any) => { this.days = Number(e.target.value); void this.load(); }}>
          ${(RANGES as [number, string][]).map(([d, l]) => html`<option value=${d} ?selected=${this.days === d}>${t(l)}</option>`)}</select>
          <button class="btn ghost" ?disabled=${this.busy} @click=${() => this.load()}>${icon("retry", 15)} ${t("Aktualisieren")}</button></div>
        ${parts.local.length ? html`${this.tiles(r.totals.local, warn)}${this.table(parts.local, warn)}`
          : empty("sparkle", r.enabled ? t("Noch keine Daten in diesem Zeitraum. Gezählt wird ab dem nächsten Modellaufruf: Schreibe einen Chat mit einem lokalen Modell, dann „Aktualisieren“ antippen oder einen längeren Zeitraum wählen.") : t("Die Zählung ist ausgeschaltet. Schalte oben unter „Erfassen“ „Kontextauslastung zählen“ ein; danach füllt sich diese Tabelle mit den nächsten Modellaufrufen."))}`,
        { desc: t("Hier zählt es: Lokale Modelle haben oft kleine Kontextfenster. Zeile antippen für Verteilung, Arten und Verlauf.") })}
      ${r && parts.external.length ? group(t("Externe Modelle (zum Vergleich)"), html`${this.table(parts.external, warn)}`,
        { desc: t("Große Kontextfenster, deshalb selten voll. Getrennt gezählt, damit sie das Bild der lokalen Modelle nicht verwässern.") }) : nothing}
      ${group(t("Zähler"), html`
        ${row(t("Aufbewahrung"), t("Tageszähler bleiben {n} Tage und werden dann stündlich gelöscht.", { n: r?.keep_days || 400 }), nothing)}
        ${row(t("Alle Zähler löschen"), t("Zum Beispiel nach einer Änderung an Modellen oder am Regler für Teilaufgaben, um neu zu messen."),
          html`<button class="btn ghost danger" @click=${() => this.reset()}>${t("Löschen")}</button>`)}
        ${more(html`${t("Gezählt wird jeder Modellaufruf in Chats, Code, geplanten Aufgaben und Teilaufgaben: Tokens der Anfrage plus Antwort im Verhältnis zur Kontextgröße, mit der LLMitMir für das Modell rechnet (Admin → Modelle, sonst Liste des Anbieters oder vom Server gelernt). Ist die Größe nur geschätzt, sind es die Prozente auch.")}
          ${t("„Gekürzt“ heißt: alte Werkzeugergebnisse gekürzt oder ältere Nachrichten weggelassen. „Läufe ab 80 %“ zählt jeden Lauf (eine Antwort mit allen Schritten) einmal mit seinem höchsten Stand.")}`)}`)}
      ${this.popup(warn)}`;
  }
}

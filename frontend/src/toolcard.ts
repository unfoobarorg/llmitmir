// Aufgeklappte Werkzeugkarte (Entwurf D „Mischung“, Expertenansicht): Eingabe und Ergebnis untereinander,
// Kopieren und Roh oben rechts. Der allgemeine Leser zeigt jedes JSON; eigene Ansichten nur für Befehl (Terminal mit
// Exit-Code) und Fehler (fehlendes Feld markiert). Der Diff steht wie bisher in chat.ts unter der Zeile; hier werden
// lange Texte in der Eingabe dann nur noch als „10 Zeilen, 245 B“ gezeigt. Logik: toolview.ts.
import { LitElement, css, html, nothing } from "lit";
import { property, state } from "lit/decorators.js";
import { base, copyText, icon, safeElement } from "./ui";
import { dateLocale, t } from "./i18n";
import {
  MAX_HITS, MAX_ROWS, clipLines, columns, errorLine, errorText, foldedText, getPath, hitTitle, isHits, isObj, isScalar,
  isTable, argProblems, linkable, parseResult, preview, rawText, shellParts, shown, type Shown,
} from "./toolview";

@safeElement("lm-toolcard")
export class ToolCard extends LitElement {
  @property({ attribute: false }) m: any = null;
  @state() private flags = new Set<string>();

  static styles = [base, css`
    :host { display: block; min-width: 0; position: relative; font-size: 12.5px; container-type: inline-size; }
    .tools { position: absolute; top: -2px; right: 0; display: flex; gap: 2px; }
    .tb { display: inline-flex; align-items: center; gap: 4px; border: 0; background: none; color: var(--lm-faint); font-size: 11.5px;
      padding: 3px 6px; border-radius: 6px; cursor: pointer; }
    .tb:hover { background: var(--lm-hover); color: var(--lm-text); }
    .tb.on { color: var(--lm-accent); }
    .grid { display: grid; grid-template-columns: minmax(88px, max-content) minmax(0, 1fr); gap: 0 16px; min-width: 0; }   /* .grid aus ui.ts bringt sonst 12 px Abstand mit */
    .k { color: var(--lm-faint); padding: 3px 0; white-space: nowrap; }
    .v { padding: 3px 0; min-width: 0; overflow-wrap: anywhere; font-family: var(--lm-mono); font-size: 12px; }
    .wide { grid-column: 1 / -1; }
    .sh { grid-column: 1 / -1; color: var(--lm-muted); font-weight: 550; padding: 10px 0 2px; }
    .sh:first-child { padding-top: 0; }
    .nest { display: grid; grid-template-columns: max-content minmax(0, 1fr); gap: 0 12px; padding-left: 10px; border-left: 1px solid var(--lm-line); }
    .nest > .k { font-family: var(--lm-sans); font-size: 12px; padding: 1px 0; }
    .nest > .v { padding: 1px 0; }
    .fold { cursor: pointer; color: var(--lm-muted); border: 0; background: none; padding: 0; font: inherit; text-align: left; }
    .fold:hover { color: var(--lm-text); }
    .faint { color: var(--lm-faint); }
    .link { color: var(--lm-accent); }
    .miss { color: var(--lm-err); font-family: var(--lm-sans); }
    .k.miss { color: var(--lm-err); }
    .miss.note { font-size: 12px; margin-left: 4px; }
    pre { margin: 2px 0; font-family: var(--lm-mono); font-size: 12px; line-height: 1.5; white-space: pre-wrap; word-break: break-word;
      color: var(--lm-muted); background: var(--lm-panel); border: 1px solid var(--lm-line); border-radius: 8px; padding: 6px 10px;
      max-height: 360px; overflow-y: auto; }
    pre.term { color: var(--lm-text); }
    pre.term .e { color: var(--lm-err); }
    pre.term .sep { color: var(--lm-faint); }
    pre.cmd { color: var(--lm-text); }
    pre.cmd::before { content: "$ "; color: var(--lm-faint); }
    .more { border: 0; background: none; color: var(--lm-accent); font-family: var(--lm-mono); font-size: 11.5px; padding: 2px 0; cursor: pointer; }
    .more:hover { text-decoration: underline; }
    .badge { display: inline-block; font-family: var(--lm-mono); font-size: 11px; padding: 0 6px; border-radius: 5px; background: var(--lm-hover); color: var(--lm-muted); }
    .badge.ok { background: color-mix(in srgb, var(--lm-ok) 15%, transparent); color: var(--lm-ok); }
    .badge.err { background: color-mix(in srgb, var(--lm-err) 15%, transparent); color: var(--lm-err); }
    .badge.warn { background: color-mix(in srgb, var(--lm-warn) 16%, transparent); color: var(--lm-warn); }
    .exit { display: flex; align-items: center; gap: 8px; color: var(--lm-faint); font-family: var(--lm-sans); }
    .fehler { display: flex; gap: 8px; align-items: flex-start; margin: 4px 0; padding: 8px 10px; border-radius: 8px; font-family: var(--lm-sans);
      color: var(--lm-err); border: 1px solid color-mix(in srgb, var(--lm-err) 40%, var(--lm-line)); background: color-mix(in srgb, var(--lm-err) 8%, transparent); }
    .tbl { overflow-x: auto; margin: 2px 0; }
    table { border-collapse: collapse; font-family: var(--lm-mono); font-size: 12px; }
    th { font-family: var(--lm-sans); font-weight: 450; color: var(--lm-faint); text-align: left; padding: 3px 14px 3px 0; white-space: nowrap; }
    td { padding: 3px 14px 3px 0; border-top: 1px solid var(--lm-line); white-space: nowrap; max-width: 320px; overflow: hidden; text-overflow: ellipsis; }
    .hits { display: grid; gap: 8px; font-family: var(--lm-sans); }
    .hit { display: grid; gap: 1px; min-width: 0; }
    .hit .h1 { display: flex; gap: 8px; align-items: baseline; min-width: 0; }
    .hit .ti { color: var(--lm-text); font-size: 13px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; text-decoration: none; }
    .hit .ti:hover { text-decoration: underline; }
    .hit .en { margin-left: auto; flex: none; color: var(--lm-faint); font-size: 11.5px; }
    .hit .u { font-family: var(--lm-mono); font-size: 11.5px; color: var(--lm-accent); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .hit .ax { color: var(--lm-muted); font-size: 12px; line-height: 1.45; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
    .note { color: var(--lm-faint); font-family: var(--lm-sans); }
    /* schmale Karte (Telefon, Seitenleiste offen): Schlüssel über dem Wert */
    @container (max-width: 480px) {
      .grid { grid-template-columns: minmax(0, 1fr); }
      .grid > .k { padding-bottom: 0; padding-top: 6px; }
      .grid > .v { padding-top: 0; }
    }
  `];

  private flag(k: string) { return this.flags.has(k); }
  private toggle(k: string) {
    const s = new Set(this.flags);
    s.has(k) ? s.delete(k) : s.add(k);
    this.flags = s;
  }

  // ------------------------------------------------------------------ Leser
  private scalar(v: any, key: string) {
    const s: Shown = shown(v, key, dateLocale());
    if (s.kind === "badge") return html`<span class="badge ${s.tone || ""}">${s.text}</span>`;
    return html`<span class=${s.kind || ""} title=${s.title || nothing}>${s.text}</span>`;
  }

  private textBlock(path: string, s: string) {
    if (/^Fehler:/.test(s)) return html`<div class="fehler">${icon("alert", 16)}<span>${errorText(s)}</span></div>`;
    const c = clipLines(s, this.flag(path + ":mehr"));
    const more = this.flag(path + ":mehr") ? t("Weniger") : t("Noch {n} Zeilen", { n: c.hidden });
    return html`<pre>${c.text}</pre>${c.hidden || this.flag(path + ":mehr")
      ? html`<button class="more" @click=${() => this.toggle(path + ":mehr")}>${more}</button>` : nothing}`;
  }

  private table(path: string, rows: any[]) {
    const all = this.flag(path + ":mehr");
    const cols = columns(rows);
    const shownRows = all ? rows : rows.slice(0, MAX_ROWS);
    return html`<div class="tbl"><table><tr>${cols.map(p => html`<th>${p.join(".")}</th>`)}</tr>
      ${shownRows.map(r => html`<tr>${cols.map(p => { const x = getPath(r, p);
        return html`<td>${isScalar(x) ? this.scalar(x, p[p.length - 1]) : html`<span class="faint">${preview(x, 60)}</span>`}</td>`; })}</tr>`)}</table></div>
      ${rows.length > MAX_ROWS ? html`<button class="more" @click=${() => this.toggle(path + ":mehr")}>${all ? t("Weniger") : t("Alle {n} Einträge", { n: rows.length })}</button>` : nothing}`;
  }

  /** Allgemeine Regel, kein Werkzeug-Sonderfall: Objekte mit Titel und Adresse werden eine Trefferliste. */
  private hits(path: string, list: any[]) {
    const all = this.flag(path + ":mehr");
    const items = all ? list : list.slice(0, MAX_HITS);
    return html`<div class="hits">${items.map(h => { const u = shown(h.url);
      const ax = h.auszug ?? h.snippet ?? h.content ?? h.text;
      const en = Array.isArray(h.engines) ? h.engines : null;
      // nur http(s) wird ein Link; eine fremde Antwort mit „javascript:“ o. ä. bleibt reiner Text (safeurl.ts)
      const title = linkable(h.url) ? html`<a class="ti" href=${h.url} target="_blank" rel="noopener noreferrer">${hitTitle(h)}</a>`
        : html`<span class="ti">${hitTitle(h)}</span>`;
      return html`<div class="hit"><div class="h1">${title}
        ${en ? html`<span class="en" title=${en.join(", ")}>${en.length === 1 ? t("1 Engine") : t("{n} Engines", { n: en.length })}</span>` : nothing}</div>
        <div class="u" title=${h.url}>${u.text}</div>${typeof ax === "string" && ax ? html`<div class="ax">${ax}</div>` : nothing}</div>`; })}</div>
      ${list.length > MAX_HITS ? html`<button class="more" @click=${() => this.toggle(path + ":mehr")}>${all ? t("Weniger") : t("Alle {n} Treffer", { n: list.length })}</button>` : nothing}`;
  }

  private val(path: string, v: any, depth: number, key = ""): unknown {
    if (typeof v === "string" && (v.includes("\n") || /^Fehler:/.test(v))) return this.textBlock(path, v);
    if (isScalar(v)) return this.scalar(v, key);
    if (Array.isArray(v)) {
      if (!v.length) return html`<span class="faint">${t("leer")}</span>`;
      if (v.every(isScalar)) return v.map(x => shown(x).text).join(", ");
      if (isHits(v)) return this.hits(path, v);
      if (isTable(v)) return this.table(path, v);
    }
    // Objekt (oder gemischte Liste): oberste Ebene offen, ab der zweiten zugeklappt mit Vorschau
    const key2 = path + (depth < 1 ? ":zu" : ":auf");
    const open = depth < 1 ? !this.flag(key2) : this.flag(key2);
    const entries = Object.entries(v);
    if (!open) return html`<button class="fold" @click=${() => this.toggle(key2)}>${icon("right", 12)} ${preview(v)}</button>`;
    return html`${depth >= 1 ? html`<button class="fold" @click=${() => this.toggle(key2)}>${icon("down", 12)}</button>` : nothing}
      <div class="nest">${entries.map(([k, x]) => html`<span class="k">${k}</span><span class="v">${this.val(`${path}.${k}`, x, depth + 1, k)}</span>`)}</div>`;
  }

  /** Felder eines Objekts als Zeilen im Raster. Fehlende Pflichtfelder rot als „fehlt“, falsch benannte Felder rot mit
   *  „kein Feld“ und, wenn toolargs.py einen hat, dem Vorschlag. */
  private rows(path: string, o: any, miss: string[] = [], foldLong = false, unknown: Record<string, string> = {}) {
    const present = isObj(o) ? Object.entries(o) : [];
    const empty = (v: any) => v == null || v === "";
    return html`${miss.filter(k => !(k in (o || {}))).map(k => html`<span class="k miss">${k}</span><span class="v miss">${t("fehlt")}</span>`)}
      ${present.map(([k, v]) => k in unknown
        ? html`<span class="k miss">${k}</span><span class="v">${this.val(`${path}.${k}`, v, 0, k)}
            <span class="miss note">· ${t("kein Feld")}${unknown[k] ? html` – ${t("meintest du „{f}“?", { f: unknown[k] })}` : nothing}</span></span>`
        : miss.includes(k) && empty(v) ? html`<span class="k miss">${k}</span><span class="v miss">${t("fehlt")}</span>`
        : html`<span class="k">${k}</span><span class="v">${foldLong && typeof v === "string" && v.includes("\n")
          ? this.folded(`${path}.${k}`, v) : this.val(`${path}.${k}`, v, 0, k)}</span>`)}`;
  }

  /** Langer Text, den der Diff schon zeigt: eingeklappt „10 Zeilen, 245 B“. */
  private folded(path: string, s: string) {
    if (!this.flag(path + ":inhalt")) return html`<button class="fold" @click=${() => this.toggle(path + ":inhalt")}>${icon("right", 12)} ${foldedText(s)}</button>`;
    return html`${this.textBlock(path, s)}<button class="more" @click=${() => this.toggle(path + ":inhalt")}>${t("Einklappen")}</button>`;
  }

  private result(r: any) {
    if (typeof r === "string") return r ? html`<span class="v wide">${this.val("Ergebnis", r, 0)}</span>` : html`<span class="v wide faint">${t("leer")}</span>`;
    if (Array.isArray(r)) return html`<span class="v wide">${this.val("Ergebnis", r, 0)}</span>`;
    return this.rows("Ergebnis", r);
  }

  // ------------------------------------------------------------------ Sonderansichten
  private shell(a: any, content: string) {
    const p = shellParts(content)!;
    const { befehl, ...rest } = a || {};
    const lines = (s: string) => s.split("\n").map((l, i) => html`${i ? "\n" : ""}${errorLine(l) ? html`<span class="e">${l}</span>` : l}`);
    const ok = p.code === 0 && !p.timedOut;
    return html`<span class="sh">${t("Eingabe")}</span>
      <span class="v wide"><pre class="cmd">${befehl ?? ""}</pre></span>${this.rows("Eingabe", rest)}
      <span class="sh">${t("Ergebnis")}</span>
      <span class="v wide"><div class="exit"><span class="badge ${ok ? "ok" : "err"}">Exit ${p.code ?? "?"}</span>
        ${p.sec ? html`<span>${p.sec.replace(".", dateLocale().startsWith("de") ? "," : ".")} s</span>` : nothing}
        ${p.timedOut ? html`<span>· ${t("Zeitlimit erreicht")}</span>` : nothing}${p.cut ? html`<span>· ${t("Ausgabe gekürzt")}</span>` : nothing}</div></span>
      <span class="v wide">${p.stdout || p.stderr ? html`<pre class="term">${p.stdout ? lines(p.stdout) : nothing}${p.stderr
        ? html`${p.stdout ? "\n" : ""}<span class="sep">stderr</span>\n<span class="e">${p.stderr}</span>` : nothing}</pre>` // i18n-ok: stderr ist ein Fachwort
        : html`<span class="note">${t("keine Ausgabe")}</span>`}</span>`;
  }

  private failure(a: any, content: string) {
    const p = argProblems(content, a);
    return html`<span class="sh">${t("Eingabe")}</span>${this.rows("Eingabe", a, p?.missing || [], false, p?.unknown || {})}
      <span class="sh">${t("Ergebnis")}</span>
      <span class="v wide"><div class="fehler">${icon("alert", 16)}<span>${errorText(content)}</span></div></span>`;
  }

  render() {
    const m = this.m;
    if (!m) return nothing;
    const a = m.args || {};
    const content = String(m.content ?? "");
    const roh = this.flag("roh");
    const tools = html`<div class="tools">
      <button class="tb" title=${t("Eingabe und Ergebnis kopieren")} @click=${() => copyText(rawText(m))}>${icon("copy", 12)} ${t("Kopieren")}</button>
      <button class="tb ${roh ? "on" : ""}" title=${t("Rohdaten zeigen")} aria-pressed=${roh ? "true" : "false"} @click=${() => this.toggle("roh")}>${icon("code", 12)} ${t("Roh")}</button></div>`;
    if (roh) return html`${tools}<pre style="margin-top: 22px">${rawText(m)}</pre>`;
    let body: unknown;
    if (m.status === "error") body = this.failure(a, content);
    else if (m.name === "shell" && shellParts(content)) body = this.shell(a, content);
    else {
      const showInput = !m.change;   // Änderungsvorschau (changeView) zeigt die Eingabe schon
      body = html`${showInput ? html`<span class="sh">${t("Eingabe")}</span>${this.rows("Eingabe", a, [], !!m.diff)}` : nothing}
        ${content ? html`<span class="sh">${t("Ergebnis")}</span>${this.result(parseResult(content))}` : nothing}`;
    }
    return html`${tools}<div class="grid">${body}</div>`;
  }
}

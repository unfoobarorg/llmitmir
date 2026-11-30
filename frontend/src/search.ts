// Globale Suche als Popup (Strg+K / ⌘K oder „Suchen“ in der Seitenleiste). Ersetzt die frühere Seite „Chats“.
// Sucht standardmäßig in allem; Reiter per Klick oder Pfeil links/rechts. „/“ setzt Filter (Projekt, Zeit, Modell,
// Farbe), Escape schließt. Gesucht wird auf dem Server (WS „search“, search.py) – auch in den Chatinhalten, die
// relevantesten zuerst. Zerlegen des Suchfelds und Tastenlogik: searchquery.ts (getestet).
import { css, html, nothing } from "lit";
import { property, query, state } from "lit/decorators.js";
import { StoreElement, base, icon, fmtTime, safeElement } from "./ui";
import { store, navigate, isSimple, codeVisible } from "./api";
import { t } from "./i18n";
import { COLORS, colorCss, colorDot, colorLabel } from "./colors";
import { FILTER_NAMES, TIME_KEYS, arrowSwitches, extractFilters, markParts, serverFilters, stepTab, suggest, tokenAt,
  visibleTabs, isMac, type FilterKind, type FilterValue, type FilterValues, type TabKey } from "./searchquery";

const RECENT = 10;   // ohne Suchtext: so viele zuletzt geänderte Einträge
const DEBOUNCE = 160;

/** Anzeigename eines Filters hinter „/“ in der Sprache der Oberfläche. */
const filterName = (k: FilterKind) => ({ project: t("projekt"), time: t("zeit"), model: t("modell"), color: t("farbe") })[k] || FILTER_NAMES[k][0];

/** Die Tastenkombination zum Öffnen, passend zum Gerät. */
export const searchKeyLabel = () => (isMac() ? "⌘K" : t("Strg+K"));

@safeElement("lm-search")
export class SearchPopup extends StoreElement {
  @property({ type: Boolean }) open = false;
  @state() private q = "";
  @state() private tab: TabKey = "all";
  @state() private chips: FilterValue[] = [];
  @state() private items: any[] = [];
  @state() private loading = false;
  @state() private sel = 0;
  @state() private sugSel = 0;
  @state() private sugOff = false;
  @state() private caret = 0;
  @state() private help = false;
  @state() private sort: "relevance" | "newest" | "color" = "relevance";
  @state() private info: { searched: number; total: number; indexed: boolean } | null = null;
  @state() private err = "";
  @query("input.q") private input!: HTMLInputElement;
  private seq = 0;
  private timer: any = null;

  static styles = [base, colorCss, css`
    :host { display: flex; flex-direction: column; min-height: 0; flex: 1; }
    .bar { display: flex; align-items: center; gap: 6px; padding: 10px 10px 8px 14px; border-bottom: 1px solid var(--lm-line); flex-wrap: wrap; }
    .bar > .i { color: var(--lm-muted); }
    input.q { flex: 1; min-width: 120px; border: 0; background: transparent; padding: 8px 4px; font-size: 16px; box-shadow: none !important; }
    .chip { display: inline-flex; align-items: center; gap: 5px; padding: 3px 4px 3px 9px; border-radius: 999px; font-size: 12.5px;
      background: var(--lm-accent-soft); color: var(--lm-accent); white-space: nowrap; max-width: 220px; }
    .chip span { overflow: hidden; text-overflow: ellipsis; }
    .chip button { border: 0; background: none; cursor: pointer; color: inherit; display: grid; place-items: center; width: 20px; height: 20px; border-radius: 50%; padding: 0; }
    .chip button:hover { background: var(--lm-hover); }
    .tabs { display: flex; gap: 4px; padding: 8px 10px; border-bottom: 1px solid var(--lm-line); overflow-x: auto; scrollbar-width: none; align-items: center; }
    .tabs::-webkit-scrollbar { display: none; }
    .tabs button.tb { border: 1px solid transparent; background: none; border-radius: 999px; padding: 5px 12px; cursor: pointer; font-size: 13px;
      white-space: nowrap; color: var(--lm-muted); }
    .tabs button.tb:hover { background: var(--lm-hover); color: var(--lm-text); }
    .tabs button.tb.on { background: var(--lm-text); color: var(--lm-bg); }
    .tabs select { margin-left: auto; width: auto; padding: 4px 8px; font-size: 12.5px; border-radius: 8px; min-height: 0; }
    .res { flex: 1; overflow-y: auto; padding: 6px; min-height: 120px; }
    .sec { font-size: 11.5px; color: var(--lm-faint); padding: 8px 10px 4px; font-weight: 550; }
    .row { display: flex; gap: 10px; align-items: flex-start; padding: 8px 10px; border-radius: 10px; cursor: pointer; }
    .row.on { background: var(--lm-hover); outline: 1px solid var(--lm-line); }
    .row .ic { color: var(--lm-muted); padding-top: 1px; }
    .row .grow { flex: 1; min-width: 0; }
    .row .tt { display: flex; align-items: center; gap: 7px; font-size: 14px; }
    .row .tt .ellipsis { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .row .meta { font-size: 12px; color: var(--lm-faint); margin-top: 2px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .hit { font-size: 12.5px; color: var(--lm-muted); margin-top: 3px; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
    .hit .src { color: var(--lm-faint); }
    mark { background: color-mix(in srgb, var(--lm-warn) 28%, transparent); color: var(--lm-text); border-radius: 3px; padding: 0 1px; font-weight: 600; }
    .go { color: var(--lm-faint); font-size: 12px; align-self: center; visibility: hidden; }
    .row.on .go { visibility: visible; }
    .empty { padding: 26px 16px; text-align: center; color: var(--lm-muted); font-size: 13.5px; display: grid; gap: 6px; }
    .note { padding: 4px 10px 8px; font-size: 12px; color: var(--lm-faint); }
    .sug .row .tt b { font-family: var(--lm-mono); font-weight: 550; font-size: 13px; }
    .legend { display: flex; flex-wrap: wrap; gap: 4px 14px; padding: 8px 14px; border-top: 1px solid var(--lm-line); font-size: 12px; color: var(--lm-muted); align-items: center; }
    .legend span { display: inline-flex; align-items: center; gap: 5px; }
    kbd { font-family: var(--lm-sans); font-size: 11px; border: 1px solid var(--lm-line); border-bottom-width: 2px; border-radius: 5px; padding: 0 5px;
      background: var(--lm-panel); color: var(--lm-text); min-width: 18px; text-align: center; }
    .legend .hb { margin-left: auto; border: 1px solid var(--lm-line); background: none; border-radius: 999px; width: 24px; height: 24px; cursor: pointer; font-size: 12px; color: var(--lm-muted); }
    .legend .hb.on { background: var(--lm-text); color: var(--lm-bg); }
    .help { padding: 10px 16px; font-size: 13px; display: grid; gap: 6px; }
    .help code { font-family: var(--lm-mono); background: var(--lm-hover); border-radius: 5px; padding: 1px 5px; font-size: 12.5px; }
    .help .r { display: grid; grid-template-columns: minmax(130px, auto) 1fr; gap: 10px; align-items: baseline; }
    /* Touch: keine Tasten-Legende, aber der „?“-Knopf für die Hilfe bleibt */
    @media (hover: none) { .legend > span { display: none; } .legend { border-top: 0; padding: 4px 14px 10px; } }
  `];

  willUpdate() {
    if (!this.tabs().includes(this.tab)) this.tab = "all";   // z. B. Reiter Code, wenn es keine Coworks mehr gibt
  }

  updated(ch: Map<string, any>) {
    if (ch.has("open") && this.open) {
      this.q = ""; this.chips = []; this.tab = "all"; this.items = []; this.info = null; this.sel = 0; this.help = false; this.err = "";
      this.caret = 0; this.sugOff = false;
      requestAnimationFrame(() => this.input?.focus());
    }
  }

  // ---------------------------------------------------------------- Daten
  private values(): FilterValues {
    const d = store.data || {};
    const models = [...new Set((d.chats || []).map((c: any) => c.model).filter(Boolean))].sort() as string[];
    const timeLabel: Record<string, string> = { today: t("Heute"), "7d": t("Letzte 7 Tage"), "30d": t("Letzte 30 Tage"), year: t("Dieses Jahr") };
    return {
      project: [...(d.projects || []).map((p: any) => ({ kind: "project" as const, value: p.id, label: p.name || "" })),
        { kind: "project", value: "none", label: t("Ohne Projekt") }],
      time: TIME_KEYS.map(k => ({ kind: "time" as const, value: k, label: timeLabel[k] })),
      model: models.map(m => ({ kind: "model" as const, value: m, label: m })),
      color: COLORS.map(c => ({ kind: "color" as const, value: c, label: colorLabel(c) })),
    };
  }

  private tabs(): TabKey[] {
    const chats = store.data?.chats || [];
    return visibleTabs({ code: codeVisible(), hasCode: chats.some((c: any) => c.kind === "cowork" || c.kind === "code"), hasArtifacts: false });
  }

  private tabLabel(k: TabKey): string {
    return ({ all: t("Alles"), sessions: t("Chats"), code: t("Code"), scheduled: t("Geplant"), projects: t("Projekte"),
      artifacts: t("Artifacts") } as Record<TabKey, string>)[k];
  }

  /** Suchtext ohne das Filter-Wort, an dem gerade getippt wird, und ohne aufgelöste Filter. */
  private request(): { text: string; chips: FilterValue[] } {
    const tok = tokenAt(this.q, this.caret);
    const typing = tok.token.startsWith("/") && !this.sugOff ? this.q.slice(0, tok.start) + this.q.slice(tok.end) : this.q;
    const r = extractFilters(typing, this.values(), filterName);
    const chips = [...this.chips.filter(c => !r.filters.some(f => f.kind === c.kind)), ...r.filters];
    return { text: r.text, chips };
  }

  private schedule() {
    clearTimeout(this.timer);
    this.timer = setTimeout(() => this.run(), DEBOUNCE);
  }

  private async run() {
    const { text, chips } = this.request();
    const seq = ++this.seq;
    if (!text.trim() && !chips.length) { this.items = []; this.info = null; this.loading = false; this.err = ""; return; }
    this.loading = true;
    try {
      const r = await store.api.ws("search", { text, tab: this.tab, filters: serverFilters(chips), sort: this.sort, limit: 30 });
      if (seq !== this.seq) return;
      this.items = r.items || []; this.info = { searched: r.searched, total: r.total, indexed: r.indexed }; this.err = "";
      this.sel = 0;
    } catch (e: any) {
      if (seq === this.seq) { this.items = []; this.err = String(e?.message || e); }
    } finally { if (seq === this.seq) this.loading = false; }
  }

  /** Ohne Suchtext und Filter: die zuletzt geänderten Einträge des Reiters. */
  private recent(): any[] {
    const d = store.data || {};
    const chats = (d.chats || []).filter((c: any) => !c.parent_id);
    const asChat = (c: any) => ({ type: "chat", id: c.id, title: c.title, kind: c.kind, updated: c.updated, color: c.color,
      project_id: c.project_id, tile_id: c.tile_id, hits: [] });
    const by = (a: any, b: any) => (b.updated || 0) - (a.updated || 0);
    switch (this.tab) {
      case "sessions": return chats.filter((c: any) => c.kind === "chat" && !c.tile_id).sort(by).slice(0, RECENT).map(asChat);
      case "code": return chats.filter((c: any) => c.kind === "cowork" || c.kind === "code").sort(by).slice(0, RECENT).map(asChat);
      case "scheduled": return [...(d.tasks || []).map((x: any) => ({ type: "task", id: x.id, title: x.name, updated: x.updated || x.created,
        schedule_text: x.schedule_text })), ...chats.filter((c: any) => c.kind === "task_run" || c.tile_id).map(asChat)].sort(by).slice(0, RECENT);
      case "projects": return (d.projects || []).map((p: any) => ({ type: "project", id: p.id, title: p.name, updated: p.updated || p.created,
        color: p.color })).sort(by).slice(0, RECENT);
      case "artifacts": return [];
      default: return chats.filter((c: any) => !c.tile_id).sort(by).slice(0, RECENT).map(asChat);
    }
  }

  private shown(): any[] {
    const { text, chips } = this.request();
    return text.trim() || chips.length ? this.items : this.recent();
  }

  // ---------------------------------------------------------------- Vorschläge hinter „/“
  private suggestions(): { label: any; hint?: string; apply: () => void }[] {
    if (this.sugOff) return [];
    const tok = tokenAt(this.q, this.caret);
    const s = suggest(tok.token, this.values(), filterName);
    if (s.stage === 1) {
      const hint: Record<FilterKind, string> = { project: t("nur Chats eines Projekts"), time: t("nur aus einem Zeitraum"),
        model: t("nur mit einem Modell"), color: t("nur mit einer Farbe") };
      return s.kinds.map(k => ({ label: html`<b>/${filterName(k)}</b>`, hint: hint[k], apply: () => this.replaceToken(tok, `/${filterName(k)}:`) }));
    }
    if (s.stage === 2) {
      return s.values.slice(0, 30).map(v => ({ label: html`${v.kind === "color" ? colorDot(v.value) : nothing}<span class="ellipsis">${v.label}</span>`,
        apply: () => this.addChip(v, tok) }));
    }
    return [];
  }

  private replaceToken(tok: { start: number; end: number }, text: string) {
    const v = this.q.slice(0, tok.start) + text + this.q.slice(tok.end);
    this.setQ(v, tok.start + text.length);
  }

  private addChip(v: FilterValue, tok: { start: number; end: number }) {
    this.chips = [...this.chips.filter(c => c.kind !== v.kind), v];
    const rest = (this.q.slice(0, tok.start) + this.q.slice(tok.end)).replace(/\s{2,}/g, " ");
    this.setQ(rest.trimStart(), Math.min(tok.start, rest.trimStart().length));
    this.run();
  }

  private removeChip(i: number) {
    this.chips = this.chips.filter((_, j) => j !== i);
    this.run();
    this.input?.focus();
  }

  private setQ(v: string, caret: number) {
    this.q = v; this.caret = caret; this.sugSel = 0; this.sugOff = false;
    const el = this.input;
    if (el) { el.value = v; el.focus(); el.setSelectionRange(caret, caret); }
    this.schedule();
  }

  // ---------------------------------------------------------------- Bedienung
  private setTab(k: TabKey) {
    if (k === this.tab) return;
    this.tab = k; this.sel = 0;
    this.run();
  }

  private openItem(x: any) {
    if (!x) return;
    if (x.type === "project") navigate(`/project/${x.id}`);
    else if (x.type === "task") navigate(`/task/${x.id}`);
    else navigate(`/chat/${x.id}`);
    this.close();
  }

  private close() { this.dispatchEvent(new CustomEvent("close", { bubbles: true, composed: true })); }

  private onInput(e: InputEvent) {
    const el = e.target as HTMLInputElement;
    this.q = el.value; this.caret = el.selectionStart ?? el.value.length; this.sugSel = 0; this.sugOff = false;
    this.schedule();
  }

  private onKey(e: KeyboardEvent) {
    const el = e.target as HTMLInputElement;
    const sug = this.suggestions();
    const list = this.shown();
    switch (e.key) {
      case "Escape":
        e.preventDefault(); e.stopPropagation();
        if (sug.length) this.sugOff = true;
        else if (this.help) this.help = false;
        else this.close();
        return;
      case "ArrowDown": case "ArrowUp": {
        e.preventDefault();
        const d = e.key === "ArrowDown" ? 1 : -1;
        if (sug.length) this.sugSel = (this.sugSel + d + sug.length) % sug.length;
        else if (list.length) { this.sel = (this.sel + d + list.length) % list.length; this.scrollSel(); }
        return;
      }
      case "Enter":
        if (e.isComposing) return;
        e.preventDefault();
        if (sug.length) sug[Math.min(this.sugSel, sug.length - 1)].apply();
        else this.openItem(list[this.sel]);
        return;
      case "Tab":
        if (sug.length) { e.preventDefault(); sug[Math.min(this.sugSel, sug.length - 1)].apply(); }
        return;
      case "ArrowLeft": case "ArrowRight": {
        if (sug.length) return;
        const dir = arrowSwitches(e.key, el.value, el.selectionStart ?? 0, el.selectionEnd ?? 0);
        if (dir) { e.preventDefault(); this.setTab(stepTab(this.tabs(), this.tab, dir)); }
        return;
      }
      case "Backspace":
        if (!el.value && this.chips.length) { e.preventDefault(); this.removeChip(this.chips.length - 1); }
        return;
      case "?":
        if (!el.value) { e.preventDefault(); this.help = !this.help; }
        return;
    }
  }

  private scrollSel() {
    this.updateComplete.then(() => (this.renderRoot.querySelector(".res .row.on") as HTMLElement | null)?.scrollIntoView({ block: "nearest" }));
  }

  // ---------------------------------------------------------------- Darstellung
  private itemIcon(x: any) {
    if (x.type === "project") return "project";
    if (x.type === "task") return "task";
    if (x.parent_id) return "subtask";
    if (x.kind === "cowork" || x.kind === "code") return "code";
    if (x.kind === "task_run" || x.tile_id) return "task";
    return "chat";
  }

  private itemMeta(x: any): string {
    const proj = (id: string) => (store.data?.projects || []).find((p: any) => p.id === id)?.name;
    const kind = x.type === "project" ? t("Projekt") : x.type === "task" ? t("Geplante Aufgabe")
      : x.parent_id ? t("Teilaufgabe") : x.tile_id ? t("Kachel-Lauf") : x.kind === "task_run" ? t("Aufgabenlauf")
      : x.kind === "cowork" || x.kind === "code" ? t("Code") : t("Chat");
    return [kind, x.type === "task" ? x.schedule_text : "", x.project_id ? proj(x.project_id) : "", x.updated ? fmtTime(x.updated) : ""]
      .filter(Boolean).join(" · ");
  }

  private row(x: any, i: number) {
    return html`<div class="row ${i === this.sel ? "on" : ""}" role="option" aria-selected=${i === this.sel}
        @click=${() => this.openItem(x)} @mousemove=${() => { if (this.sel !== i) this.sel = i; }}>
      <span class="ic">${icon(this.itemIcon(x), 18)}</span>
      <div class="grow"><div class="tt">${colorDot(x.color)}<span class="ellipsis">${x.title || (x.type === "chat" ? t("Neuer Chat") : "–")}</span></div>
        ${(x.hits || []).slice(0, 2).map((h: any) => html`<div class="hit">${h.role === "tool" ? html`<span class="src">${t("Werkzeug")} · </span>` : nothing}${markParts(h.text, h.marks).map(([s, m]) => (m ? html`<mark>${s}</mark>` : s))}</div>`)}
        <div class="meta">${this.itemMeta(x)}</div></div>
      <span class="go"><kbd>↵</kbd></span></div>`;
  }

  private helpView() {
    const r = (code: string, text: string) => html`<div class="r"><code>${code}</code><span>${text}</span></div>`;
    // einfache Ansicht: nur das, was man ohne Vorwissen braucht
    if (isSimple()) return html`<div class="help">
      ${r(t("strom rechnung"), t("Alle Wörter müssen vorkommen – irgendwo im Chat"))}
      ${r(t("\"genaue Wortfolge\""), t("Genau diese Wörter in dieser Reihenfolge"))}
      <div class="hint">${t("Groß- und Kleinschreibung ist egal.")}</div></div>`;
    return html`<div class="help">
      ${r(t("strom rechnung"), t("Alle Wörter müssen vorkommen – irgendwo im Chat"))}
      ${r(t("\"genaue Wortfolge\""), t("Genau diese Wörter in dieser Reihenfolge"))}
      ${r(t("rech*  me?er"), t("Platzhalter: * beliebig viele Zeichen, ? genau ein Zeichen"))}
      ${r(t("strom OR gas"), t("Eins von beiden genügt (auch ODER)"))}
      ${r(t("-entwurf"), t("Schließt Treffer mit diesem Wort aus"))}
      ${r(t("titel:heizung"), t("Nur im Titel suchen"))}
      ${r(`/${filterName("project")}  /${filterName("time")}  /${filterName("model")}  /${filterName("color")}`, t("Filter setzen – Vorschläge erscheinen beim Tippen"))}
      <div class="hint">${t("Groß- und Kleinschreibung ist egal, ü und ue gelten gleich. Treffer im Titel und neuere Chats stehen weiter oben.")}</div></div>`;
  }

  private legend() {
    const k = (keys: string, label: string) => html`<span><kbd>${keys}</kbd>${label}</span>`;
    const hb = html`<button class="hb ${this.help ? "on" : ""}" title=${t("Suchhilfe")} aria-label=${t("Suchhilfe")} aria-pressed=${this.help}
      @click=${() => { this.help = !this.help; this.input?.focus(); }}>?</button>`;
    if (isSimple()) return html`<div class="legend">${k("↑↓", t("Auswahl"))}${k("↵", t("Öffnen"))}${k("Esc", t("Schließen"))}${hb}</div>`;
    return html`<div class="legend">${k("←→", t("Reiter"))}${k("↑↓", t("Auswahl"))}${k("↵", t("Öffnen"))}${k("/", t("Filter"))}${k("Esc", t("Schließen"))}${hb}</div>`;
  }

  render() {
    if (!this.open) return nothing;
    const tabs = this.tabs();
    const sug = this.suggestions();
    const list = this.shown();
    const { text, chips } = this.request();
    const searching = !!(text.trim() || chips.length);
    const names = (c: FilterValue) => html`${c.kind === "color" ? colorDot(c.value) : nothing}<span>${filterName(c.kind)}: ${c.label}</span>`;
    return html`
      <div class="bar">${this.loading ? html`<lm-spark size="18"></lm-spark>` : icon("search", 20)}
        ${this.chips.map((c, i) => html`<span class="chip">${names(c)}<button title=${t("Filter entfernen")} aria-label=${t("Filter entfernen")}
          @click=${() => this.removeChip(i)}>${icon("close", 13)}</button></span>`)}
        <input class="q" .value=${this.q} placeholder=${isSimple() ? t("Suchen …") : t("Suchen … ( / für Filter)")} aria-label=${t("Suchen")}
          autocomplete="off" spellcheck="false" enterkeyhint="search"
          @input=${this.onInput} @keydown=${this.onKey}
          @click=${(e: any) => { this.caret = e.target.selectionStart ?? 0; }} @keyup=${(e: any) => { if (e.key.startsWith("Arrow") || e.key === "Home" || e.key === "End") this.caret = e.target.selectionStart ?? 0; }}>
        <button class="iconbtn" title=${t("Schließen")} aria-label=${t("Schließen")} @click=${() => this.close()}>${icon("close", 18)}</button></div>
      <div class="tabs" role="tablist">${tabs.map(k => html`<button class="tb ${k === this.tab ? "on" : ""}" role="tab" aria-selected=${k === this.tab}
          @click=${() => { this.setTab(k); this.input?.focus(); }}>${this.tabLabel(k)}</button>`)}
        ${searching ? html`<select aria-label=${t("Sortierung")} @change=${(e: any) => { this.sort = e.target.value; this.run(); }}>
          <option value="relevance" ?selected=${this.sort === "relevance"}>${t("Relevanz")}</option>
          <option value="newest" ?selected=${this.sort === "newest"}>${t("Neueste")}</option>
          <option value="color" ?selected=${this.sort === "color"}>${t("Farbe")}</option></select>` : nothing}</div>
      ${this.help ? this.helpView() : nothing}
      <div class="res ${sug.length ? "sug" : ""}" role="listbox">
        ${sug.length ? html`<div class="sec">${t("Filter")}</div>${sug.map((s, i) => html`<div class="row ${i === this.sugSel ? "on" : ""}"
            @click=${() => s.apply()} @mousemove=${() => { this.sugSel = i; }}>
            <div class="grow"><div class="tt">${s.label}</div>${s.hint ? html`<div class="meta">${s.hint}</div>` : nothing}</div>
            <span class="go"><kbd>↵</kbd></span></div>`)}`
        : html`${!searching && list.length ? html`<div class="sec">${t("Zuletzt")}</div>` : nothing}
          ${list.map((x, i) => this.row(x, i))}
          ${this.err ? html`<div class="empty">${icon("alert", 20)}<span>${this.err}</span></div>`
            : searching && !list.length && !this.loading ? html`<div class="empty">${icon("search", 22)}<span>${t("Keine Treffer")}</span>
              ${!isSimple() ? html`<span class="hint">${t("Tipp: weniger Wörter, Platzhalter wie rech* oder einen anderen Reiter versuchen.")}</span>` : nothing}</div>`
            : !searching && !list.length ? html`<div class="empty"><span>${t("Noch nichts da.")}</span></div>` : nothing}
          ${searching && this.info && this.info.searched < this.info.total ? html`<div class="note">${t("Durchsucht wurden die jüngsten {n} von {m} Chats.", { n: this.info.searched, m: this.info.total })}</div>` : nothing}`}
      </div>
      ${this.legend()}`;
  }
}

// Session Rail: der erste Reiter des Seitenbereichs (splitview.ts). Abschnitte untereinander, aufklappbar:
// Kontext (Tokens nach Gruppe, absteigend, mit Einzelheiten und „Session verdichten“), Geladene Skills,
// bei Cowork Fortschritt und Dateien, im Chat die Dateien des Chats (hochgeladen, erstellt, geändert), dann Info.
// Die Zahlen misst der Server bei jeder Modellanfrage (custom_components/llmitmir/ctxparts.py, chat.ctx).
import { LitElement, css, html, nothing } from "lit";
import { property, state } from "lit/decorators.js";
import { base, icon, fmtNum, fmtTime, safeElement, confirmDialog } from "./ui";
import { store, navigate } from "./api";
import { t, tb } from "./i18n";
import { modelById, modelName } from "./modelpick";
import { openFileViewer } from "./viewer";
import { fmtPct } from "./limits";
import { ctxView, pinnedSkills, skillGroups, skillRoute, sideKind, type CtxView } from "./splitlogic";
import { registerSideTab, side } from "./splitview";
import { chatFileList, kindLabel as fileKind } from "./chatfiles";

/** Name und Farbe je Gruppe (Schlüssel aus ctxparts.GROUPS, Rückmeldung C3 vom 30.11.2026). */
export function kindLabel(kind: string): string {
  const names: Record<string, string> = {
    messages: t("Nachrichten"), tool_results: t("Werkzeugergebnisse"), summary: t("Zusammenfassung"),
    files: t("Anhänge und Bilder"), tools: t("System-Werkzeuge"), mcp: t("MCP-Werkzeuge"), system: t("Systemprompt"),
    instructions: t("Anweisungen"), skills: t("Skills"), creds: t("Zugänge und Konnektoren"),
  };
  return names[kind] || kind;
}
const KIND_COLOR: Record<string, string> = {
  messages: "blue", tool_results: "cyan", summary: "green", files: "yellow", tools: "teal", mcp: "purple",
  system: "gray", instructions: "red", skills: "indigo", creds: "brown",
};
function fmtBytes(b: number): string {
  return b < 1024 ? `${b} B` : b < 1024 * 1024 ? `${fmtNum(Math.round(b / 102.4) / 10)} KB` : `${fmtNum(Math.round(b / 104857.6) / 10)} MB`;
}

const color = (kind: string) => `var(--lm-c-${KIND_COLOR[kind] || "gray"}, var(--lm-muted))`;

/** Werkzeuggruppen ohne Eintrag in tool_groups (immer dabei, je nach Lauf). Die dev-Variante heißt „llmitmir_dev“. */
function internalGroup(g: string): string {
  const names: Record<string, string> = {
    llmitmir: t("LLMitMir selbst (Dashboards, Aufgaben, Skills, Einstellungen)"), unterchat: t("Teilaufgaben"),
    teilergebnis: t("Ergebnis melden (Teilaufgabe)"), konnektor: t("Konnektor einrichten"), zwischen: t("Zwischenprompts einordnen"),
  };
  return names[/^llmitmir(_[a-z]+)?$/.test(g) ? "llmitmir" : g] || g;
}

/** Name einer Einzelheit (Werkzeuggruppe, MCP-Werkzeug, Anweisung, Skill, Zugänge). */
function itemLabel(kind: string, it: any): string {
  if (kind === "tools") return tb(store.data?.tool_groups?.[it.group]?.label) || internalGroup(it.group || "");
  if (kind === "mcp") return it.connector ? `${it.connector} · ${it.name}` : it.name || "";
  if (it.part === "admin") return it.name ? t("Vorgabe: {n}", { n: it.name }) : t("Vorgaben des Admins");
  if (it.part === "memory") return t("Persönliche Hinweise");
  if (it.part === "project") return it.name ? t("Projekt „{n}“", { n: it.name }) : t("Projekt");
  if (it.part === "index") return t("Skill-Verzeichnis");
  if (it.part === "creds") return t("Zugänge");
  if (it.part === "connectors") return t("Konnektor-Anweisungen");
  return it.name || "";
}

@safeElement("lm-session-rail")
export class SessionRail extends LitElement {
  @property({ attribute: false }) chat: any = null;
  @property({ attribute: false }) target: { value: any; seq: number } | null = null;
  private seenSeq = 0;
  @state() private compacting = false;
  private _on = () => this.requestUpdate();

  static styles = [base, css`
    :host { display: block; padding: 0 10px 16px; }
    .sec { border-top: 1px solid var(--lm-line); }
    .sec:first-child { border-top: 0; }
    .sh { display: flex; align-items: center; gap: 8px; width: 100%; padding: 11px 6px; border: 0; background: none; color: var(--lm-text);
      font: inherit; font-size: 13.5px; font-weight: 600; cursor: pointer; text-align: left; border-radius: 9px; }
    .sh:hover { background: var(--lm-hover); }
    .sh:focus-visible { outline: 2px solid var(--lm-accent); outline-offset: -2px; }
    .sh .sum { margin-left: auto; font-weight: 450; font-size: 12px; color: var(--lm-muted); }
    .sh .chev { color: var(--lm-faint); flex: none; }
    .sb { padding: 0 6px 12px; display: grid; grid-template-columns: minmax(0, 1fr); gap: 8px; font-size: 13px; }
    .bar { position: relative; display: flex; height: 10px; border-radius: 999px; overflow: hidden; background: var(--lm-hover); }
    .bar span { height: 100%; min-width: 2px; }
    .trim { position: absolute; top: -2px; bottom: -2px; width: 2px; background: var(--lm-text); opacity: .55; }
    .rows { display: grid; grid-template-columns: minmax(0, 1fr); gap: 2px; }
    .pinrow { display: flex; align-items: center; gap: 2px; } .pinrow > :first-child { flex: 1; min-width: 0; }
    .r { display: flex; align-items: center; gap: 8px; padding: 4px 4px; border-radius: 7px; min-height: 26px; min-width: 0; }
    .r > .ellipsis { min-width: 0; flex: 0 1 auto; }
    .r .chip { flex: none; white-space: nowrap; }
    .r .dot { width: 9px; height: 9px; border-radius: 3px; flex: none; }
    .r .n { margin-left: auto; color: var(--lm-muted); font-variant-numeric: tabular-nums; white-space: nowrap; }
    .r .p { width: 3.6em; text-align: right; color: var(--lm-faint); font-variant-numeric: tabular-nums; white-space: nowrap; }
    button.r { border: 0; background: none; color: inherit; font: inherit; width: 100%; text-align: left; cursor: pointer; }
    button.r:hover, a.r:hover { background: var(--lm-hover); }
    .sub { padding-left: 21px; font-size: 12.5px; color: var(--lm-muted); }
    .free .dot { background: var(--lm-hover); border: 1px solid var(--lm-line); }
    .buf .dot { background: repeating-linear-gradient(45deg, var(--lm-line) 0 2px, transparent 2px 4px); }
    .r .cnt { font-size: 11px; color: var(--lm-faint); margin-left: 2px; }
    .act { display: flex; justify-content: flex-start; padding-top: 2px; }
    .act .btn { min-height: 32px; font-size: 12.5px; padding: 5px 12px; gap: 6px; }
    .note { font-size: 12px; color: var(--lm-muted); line-height: 1.45; display: flex; gap: 6px; align-items: flex-start; }
    .note.warn { color: var(--lm-warn); }
    .note svg { flex: none; margin-top: 1px; }
    .gh { font-size: 11.5px; color: var(--lm-faint); font-weight: 550; padding: 4px 4px 0; }
    a.r { color: inherit; text-decoration: none; cursor: pointer; }
    .chip { font-size: 11px; padding: 1px 7px; }
    .chip.warn { color: var(--lm-warn); }
    .gone { color: var(--lm-faint); }
    .fl { align-items: flex-start; }
    .fl > svg { margin-top: 2px; }
    .fn { display: grid; min-width: 0; flex: 1; line-height: 1.3; }
    .fm { font-size: 11.5px; color: var(--lm-muted); }
    .prog { display: grid; gap: 6px; }
    .prog div { display: flex; gap: 8px; align-items: flex-start; line-height: 1.4; overflow-wrap: anywhere; }
    .prog .done { color: var(--lm-muted); text-decoration: line-through; text-decoration-color: var(--lm-faint); }
    .ok { color: var(--lm-ok); } .err { color: var(--lm-err); }
    .spin { width: 16px; height: 16px; border: 2px solid var(--lm-accent-soft); border-top-color: var(--lm-accent); border-radius: 50%;
      animation: rot .8s linear infinite; flex: none; margin-top: 1px; }
    @keyframes rot { to { transform: rotate(360deg); } }
    @media (prefers-reduced-motion: reduce) { .spin { animation: none; } }
    .info { display: grid; gap: 4px; color: var(--lm-muted); font-size: 12.5px; }
  `];

  connectedCallback() { super.connectedCallback(); side.addEventListener("change", this._on); store.addEventListener("change", this._on); }
  disconnectedCallback() { super.disconnectedCallback(); side.removeEventListener("change", this._on); store.removeEventListener("change", this._on); }

  private reveal = "";

  willUpdate() {
    // openSide("rail", "context") u. ä.: den genannten Abschnitt aufklappen und zeigen (einmal je Aufruf)
    const tg = this.target;
    if (tg && tg.seq !== this.seenSeq) {
      this.seenSeq = tg.seq;
      if (typeof tg.value === "string") {
        this.reveal = tg.value;
        if (!side.sectionOpen(`rail:${tg.value}`)) side.setSection(`rail:${tg.value}`, true);
      }
    }
  }

  updated() {
    if (!this.reveal) return;
    const el = this.renderRoot.querySelector(`[data-sec="${this.reveal}"]`) as HTMLElement | null;
    this.reveal = "";
    el?.scrollIntoView?.({ block: "nearest" });
  }

  private section(key: string, ic: string, title: string, sum: unknown, body: () => unknown) {
    const k = `rail:${key}`, open = side.sectionOpen(k);
    return html`<div class="sec" data-sec=${key}>
      <button class="sh" aria-expanded=${open ? "true" : "false"} @click=${() => side.setSection(k, !open)}>
        ${icon(ic, 18)}<span>${title}</span>${sum ? html`<span class="sum">${sum}</span>` : nothing}
        <span class="chev">${icon(open ? "down" : "right", 16)}</span></button>
      ${open ? html`<div class="sb">${body()}</div>` : nothing}</div>`;
  }

  // ---------------------------------------------------------------- Kontext
  private view(): CtxView | null {
    const chat = this.chat;
    return ctxView(chat?.ctx, chat?.model || "", (modelById(chat?.model || "") as any)?.context || chat?.usage?.context_max || 0);
  }

  private context(v: CtxView | null) {
    const chat = this.chat;
    if (!v) return html`<div class="note">${icon("info", 15)}<span>${t("Erscheint nach der ersten Antwort.")}</span></div>`;
    const tr = chat.ctx?.trimmed || {};
    return html`
      <div class="r" style="padding:0 4px;min-height:0"><span>${t("{a} von {b} Tokens", { a: fmtNum(v.used), b: fmtNum(v.max) })}</span>
        <span class="n ellipsis">${modelName(chat.model)}</span></div>
      <div class="bar" role="img" aria-label=${t("{a} von {b} Tokens belegt", { a: fmtNum(v.used), b: fmtNum(v.max) })}>
        ${v.rows.map(r => html`<span style="width:${(r.frac * 100).toFixed(2)}%;background:${color(r.kind)}" title=${kindLabel(r.kind)}></span>`)}
        <i class="trim" style="left:${v.compactAt || v.trimPct}%" title=${v.compactAt ? t("Ab hier fasst LLMitMir den älteren Verlauf zusammen") : t("Ab hier kürzt LLMitMir den Verlauf")}></i></div>
      <div class="rows">
        ${v.rows.map(r => this.row(r, v))}
        <div class="r free"><span class="dot"></span><span>${t("Freier Platz")}</span><span class="n">${fmtNum(v.free)}</span>
          <span class="p">${fmtPct(v.max ? v.free / v.max : 0)}</span></div>
        ${v.buffer ? html`<div class="r free buf" title=${v.compactAt ? t("Ab hier fasst LLMitMir den älteren Verlauf zusammen") : t("Ab hier kürzt LLMitMir den Verlauf")}>
          <span class="dot"></span><span>${v.compactAt ? t("Puffer bis zum Verdichten") : t("Puffer bis zum Kürzen")}</span>
          <span class="n">${fmtNum(v.buffer)}</span><span class="p">${fmtPct(v.max ? v.buffer / v.max : 0)}</span></div>` : nothing}
      </div>
      <div class="note">${icon("info", 15)}<span>${v.compactAt
        ? t("Ab {p} ({n} Tokens) fasst LLMitMir den älteren Verlauf zusammen.", { p: fmtPct(v.compactAt / 100), n: fmtNum(v.limitAt) })
        : t("Ab {p} ({n} Tokens) kürzt LLMitMir ältere Werkzeugergebnisse und dann die ältesten Nachrichten.", { p: fmtPct(v.trimPct / 100), n: fmtNum(v.trimAt) })}</span></div>
      ${this.compactButton()}
      ${tr.shortened || tr.dropped ? html`<div class="note warn">${icon("alert", 15)}<span>${t("Bei der letzten Anfrage gekürzt:")}
        ${[tr.shortened ? t("{n} alte Werkzeugergebnisse gekürzt", { n: tr.shortened }) : "",
           tr.dropped ? t("{n} ältere Nachrichten weggelassen", { n: tr.dropped }) : ""].filter(Boolean).join(", ")}</span></div>` : nothing}
      ${v.otherModel ? html`<div class="note">${icon("info", 15)}<span>${t("Gemessen mit {a}, gerechnet mit der Größe von {b}.", { a: modelName(chat.ctx.model), b: modelName(chat.model) })}</span></div>` : nothing}
      ${v.willCompact ? html`<div class="note warn">${icon("alert", 15)}<span>${t("Wird bei der nächsten Antwort zusammengefasst.")}</span></div>`
        : v.willTrim ? html`<div class="note warn">${icon("alert", 15)}<span>${t("Wird bei der nächsten Antwort gekürzt.")}</span></div>` : nothing}
      ${v.estimated ? html`<div class="note">${icon("info", 15)}<span>${t("Geschätzt – der Anbieter hat keine Tokens gemeldet.")}</span></div>` : nothing}`;
  }

  /** Eine Gruppe; mit Einzelheiten aufklappbar (System- und MCP-Werkzeuge, Anweisungen, Skills, Zugänge – C4). */
  private row(r: any, v: CtxView) {
    const items: any[] = r.items || [];
    const head = (extra: unknown = nothing) => html`<span class="dot" style="background:${color(r.kind)}"></span>
      <span class="ellipsis">${kindLabel(r.kind)}</span>${extra}<span class="n">${fmtNum(r.tokens)}</span><span class="p">${fmtPct(r.frac)}</span>`;
    if (!items.length) return html`<div class="r">${head()}</div>`;
    const key = `rail:context-${r.kind}`, open = side.sectionOpen(key);
    return html`<button class="r" aria-expanded=${open ? "true" : "false"} @click=${() => side.setSection(key, !open)}>
        ${head(html`<span class="cnt">${items.length}</span>${icon(open ? "down" : "right", 14)}`)}</button>
      ${open ? items.map(it => html`<div class="r sub" title=${itemLabel(r.kind, it)}>
        <span class="grow ellipsis ${it.state === "weg" ? "gone" : ""}">${itemLabel(r.kind, it)}</span>
        ${it.deferred ? html`<span class="chip" title=${t("Eingeschaltet erst nach deiner Freigabe; die Beschreibung geht trotzdem mit.")}>${t("nach Rückfrage")}</span>` : nothing}
        ${it.state === "gekuerzt" ? html`<span class="chip warn">${t("gekürzt")}</span>` : nothing}
        <span class="n">${fmtNum(it.tokens)}</span><span class="p">${fmtPct(v.max ? it.tokens / v.max : 0)}</span></div>`) : nothing}`;
  }

  /** „Session verdichten“ (C5): fasst den älteren Verlauf jetzt zusammen, die letzte Runde bleibt wörtlich. */
  private compactButton() {
    const chat = this.chat;
    if (!chat || (chat.messages?.length || 0) < 4) return nothing;
    const busy = this.compacting || !!store.runs[chat.id];
    return html`<div class="act"><button class="btn" ?disabled=${busy} @click=${() => this.compact()}
        title=${t("Älteren Verlauf jetzt verdichten: Das Modell bekommt statt der älteren Nachrichten eine Zusammenfassung, die letzte Runde bleibt wörtlich. Die Nachrichten bleiben sichtbar.")}>
        ${this.compacting ? html`<span class="spin"></span>` : icon("sparkle", 16)} ${t("Session verdichten")}</button></div>`;
  }

  private async compact() {
    const chat = this.chat;
    if (!chat || this.compacting) return;
    if (!(await confirmDialog(t("Den älteren Verlauf jetzt verdichten? Das Modell sieht danach statt der älteren Nachrichten eine Zusammenfassung; die Nachrichten bleiben im Chat sichtbar."), t("Verdichten")))) return;
    this.compacting = true;
    try {
      const r = await store.api.ws("chat/compact", { chat_id: chat.id });
      store.notify(r?.summarized ? t("Verlauf verdichtet")
        : r?.reason === "short" ? t("Der Chat ist noch zu kurz zum Verdichten.") : t("Verdichten hat nicht geklappt."));
    } catch (e: any) { store.notify(tb(String(e?.message || e))); }
    finally { this.compacting = false; }
  }

  // ---------------------------------------------------------------- Skills
  private skills() {
    const g = skillGroups(this.chat?.ctx, pinnedSkills(this.chat, store.data?.skills || []));
    if (!g.always.length && !g.loaded.length && !g.pinned.length) return html`<div class="note">${icon("info", 15)}<span>${this.chat?.ctx ? t("In diesem Chat ist noch kein Skill geladen.") : t("Erscheint nach der ersten Antwort.")}</span></div>`;
    const row = (s: any) => {
      const route = skillRoute(s);
      const inner = html`<span class="grow ellipsis ${s.state === "weg" ? "gone" : ""}">${s.name}</span>
        ${s.state === "gekuerzt" ? html`<span class="chip warn">${t("gekürzt")}</span>` : s.state === "weg" ? html`<span class="chip">${t("nicht mehr im Kontext")}</span>` : nothing}
        ${s.tokens ? html`<span class="n">${fmtNum(s.tokens)}</span>` : nothing}`;
      return route ? html`<a class="r" href="#" title=${t("Skill öffnen")} @click=${(e: Event) => { e.preventDefault(); navigate(route); }}>${inner}</a>`
        : html`<div class="r">${inner}</div>`;
    };
    return html`
      ${g.always.length ? html`<div class="gh">${t("Immer aktiv (vom Admin)")}</div><div class="rows">${g.always.map(row)}</div>` : nothing}
      ${g.pinned.length ? html`<div class="gh">${t("Fest geladen")}</div><div class="rows">${g.pinned.map((s: any) => html`<div class="pinrow">${row(s)}
        <button class="iconbtn" title=${t("Aus diesem Chat entfernen")} @click=${() => this.unpin(s.id)}>${icon("close", 14)}</button></div>`)}</div>` : nothing}
      ${g.loaded.length ? html`<div class="gh">${t("In diesem Chat geladen")}</div><div class="rows">${g.loaded.map(row)}</div>` : nothing}`;
  }

  /** Einen fest geladenen Skill aus dem Chat nehmen (ADR-0022): gilt ab der nächsten Anfrage. */
  private async unpin(id: string) {
    try {
      const r = await store.api.ws("chat/skills", { chat_id: this.chat.id, skill_id: id, on: false });
      this.chat.skills_loaded = r?.skills_loaded || []; this.requestUpdate();
    }
    catch (e: any) { store.notify(tb(String(e?.message || e))); }
  }

  // ---------------------------------------------------------------- Cowork: Fortschritt, Dateien
  private progress() {
    const chat = this.chat, prog = chat.progress || [];
    // ein beendeter Lauf dreht nicht weiter: ohne Lauf gilt ein Schritt „laeuft“ als erledigt
    const live = !!store.runs[chat.id] || chat.status === "running";
    const status = (p: any) => (p.status === "laeuft" && !live ? "erledigt" : p.status);
    return prog.length ? html`<div class="prog">${prog.map((p: any) => { const st = status(p); return html`<div>
        ${st === "erledigt" ? html`<span class="ok">${icon("check", 18)}</span>` : st === "laeuft" ? html`<span class="spin"></span>`
          : st === "fehler" ? html`<span class="err">${icon("alert", 18)}</span>` : html`<span class="muted">${icon("mdi:circle-outline", 18)}</span>`}
        <span class=${st === "erledigt" ? "done" : ""}>${p.text}</span></div>`; })}</div>`
      : html`<div class="hint">${t("Der Plan erscheint hier, sobald das Modell ihn anlegt.")}</div>`;
  }

  private files(files: any[]) {
    const owner = this.chat.parent_id || this.chat.id;
    return files.length ? html`<div class="rows">${files.map((f: any) => html`<button class="r" @click=${() => openFileViewer("chat", owner, f.name)}>
        ${icon("file", 16)}<span class="grow ellipsis">${f.name}</span><span class="n" style="font-size:11.5px">${fmtNum(f.size)} B</span>${icon("download", 15)}</button>`)}</div>`
      : html`<div class="hint">${t("Noch keine Dateien.")}</div>`;
  }

  /** Chat: alle Dateien des Chats, neueste oben – mit Art (hochgeladen, erstellt, geändert) und Zeit; ein Klick öffnet sie. */
  private chatFiles() {
    const chat = this.chat, owner = chat.root_id || chat.parent_id || chat.id;
    const list = chatFileList(chat.messages || [], store.chatFiles.get(owner));
    return list.length ? html`<div class="rows">${list.map(f => html`<button class="r fl" title=${f.name} @click=${() => openFileViewer("chat", owner, f.name)}>
        ${icon("file", 16)}<span class="fn"><span class="ellipsis">${f.name}</span>
          <span class="fm">${fileKind(f.kind)}${f.time ? ` · ${fmtTime(f.time)}` : ""}${f.size ? ` · ${fmtBytes(f.size)}` : ""}</span></span>${icon("download", 15)}</button>`)}</div>`
      : html`<div class="hint">${t("Noch keine Dateien in diesem Chat.")}</div>`;
  }

  // ---------------------------------------------------------------- Info
  private info() {
    const chat = this.chat, u = chat.usage || {};
    const proj = (store.data?.projects || []).find((p: any) => p.id === chat.project_id);
    const subs = (store.data?.chats || []).filter((c: any) => c.parent_id === chat.id);
    const tok = (x: any) => (x?.prompt || 0) + (x?.completion || 0);
    return html`<div class="info">
      ${proj ? html`<span>${t("Projekte")}: <a href="#" @click=${(e: Event) => { e.preventDefault(); navigate(`/project/${proj.id}`); }}>${proj.name}</a></span>` : nothing}
      <span>${t("Modell")}: ${modelName(chat.model)}${chat.model_auto ? ` (${t("automatisch gewählt")})` : ""}</span>
      <span>${t("Anfragen: {r} · Tokens: {n}", { r: u.requests || 0, n: fmtNum(tok(u)) })}</span>
      ${subs.length ? html`<span>${t("Mit Teilaufgaben")}: ${fmtNum(subs.reduce((n: number, c: any) => n + tok(c.usage), tok(u)))} ${t("Tokens")}</span>` : nothing}
      <span>${t("Erstellt: {x}", { x: fmtTime(chat.created) })}</span></div>`;
  }

  render() {
    const chat = this.chat;
    if (!chat) return nothing;
    const v = this.view();
    const sk = skillGroups(chat.ctx, pinnedSkills(chat, store.data?.skills || []));
    const nSkills = sk.always.length + sk.pinned.length + sk.loaded.filter((s: any) => s.state !== "weg").length;
    const work = sideKind(chat) === "work";
    const files = work ? store.chatFiles.get(chat.root_id || chat.parent_id || chat.id) || [] : [];
    const chatList = work ? [] : chatFileList(chat.messages || [], store.chatFiles.get(chat.root_id || chat.parent_id || chat.id));
    const prog = chat.progress || [];
    const done = prog.filter((p: any) => p.status === "erledigt").length;
    return html`
      ${this.section("context", "gauge", t("Kontext"), v ? t("{p} belegt", { p: fmtPct(v.frac) }) : "", () => this.context(v))}
      ${this.section("skills", "mdi:school-outline", t("Geladene Skills"), nSkills ? String(nSkills) : "", () => this.skills())}
      ${work ? this.section("progress", "list", t("Fortschritt"), prog.length ? `${done}/${prog.length}` : "", () => this.progress()) : nothing}
      ${work ? this.section("files", "file", t("Dateien"), files.length ? String(files.length) : "", () => this.files(files)) : nothing}
      ${work ? nothing : this.section("files", "file", t("Dateien"), chatList.length ? String(chatList.length) : "", () => this.chatFiles())}
      ${this.section("info", "info", t("Info"), "", () => this.info())}`;
  }
}

registerSideTab({
  id: "rail", icon: "panel", order: 10, label: () => t("Session Rail"),
  when: () => true,
  render: (chat, c) => html`<lm-session-rail .chat=${chat} .target=${c.target}></lm-session-rail>`,
});

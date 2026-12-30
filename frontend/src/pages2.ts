// Scheduled tasks, skills and credentials.
import { LitElement, css, html, nothing } from "lit";
import { property, state } from "lit/decorators.js";
import { StoreElement, base, icon, md, fmtTime, fmtDuration, confirmDialog, copyText, safeElement, menuItemStyles } from "./ui";
import { store, navigate, isSimple, codeVisible } from "./api";
import "./envpick";
import { t, tb, dateLocale } from "./i18n";
import { UploadTask } from "./uploadtask";
import "./uploadui";
import { defaultLabel } from "./modelpick";
import { taskUsageCard, taskUsageCss } from "./taskusage";
import { explainer, explainerCss, more } from "./simple";
import { ensureConsent, ext, fmtEur, isBilled, isExternal, priceText } from "./external";
import { openFileViewer } from "./viewer";
import { showCheckResult } from "./checkdialog";
import { fmtDay } from "./credresult";
import { schedulePresets, runsPerDay } from "./pages3";
import { switchCss, switchEl } from "./switch";
import { ObjectSaver } from "./objsave";
import { roleChip, roleTaskPage } from "./roletask";
import { credUsers, nextName, userCount, userLine } from "./credmenu";
import { blockedSkill, connectionsOf } from "./skillconn";
import { groupConnections, loadShown, needsAttention, saveShown, visibleItems } from "./conngroups";
import { groupCss, groupHead, moreToggle } from "./conngroupview";
import { connectorIcon } from "./connectors";
import { toggled } from "./connfold";
import { klasseChip, klasseLabel, klassenHinweis, pbSwitch } from "./datenklasse";
import { antragStand, genehmigtInzwischen, klasseWahl } from "./klassenantrag";

const LS_TILES = "llmitmir.tasks.tiles";
const showTileTasks = () => { try { return localStorage.getItem(LS_TILES) === "1"; } catch { return false; } };
const tileTasks = () => store.data?.boards?.tile_tasks || [];

const pageCss = css`:host { display: block; height: 100%; overflow-y: auto; }
  ${explainerCss}
  .item.owned { opacity: .55; cursor: default; background: var(--lm-side); }
  .item.owned:hover { background: var(--lm-side); }
  .item.owned .btn { opacity: 1; }
  h3.sub { display: flex; align-items: center; gap: 7px; font-size: 15px; margin: 26px 0 4px; }
  .form { display: grid; grid-template-columns: minmax(0, 1fr); gap: 14px; }
  .two { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 12px; }
  .savebar { position: sticky; bottom: 12px; display: flex; justify-content: flex-end; gap: 8px; margin-top: 16px; }
  .banner { display: flex; gap: 10px; align-items: flex-start; background: var(--lm-accent-soft); color: var(--lm-text); border-radius: 12px;
    padding: 12px 14px; font-size: 13.5px; line-height: 1.5; margin-bottom: 16px; }
  .banner .i { color: var(--lm-accent); margin-top: 1px; }
  ${switchCss}
  .days { display: flex; gap: 4px; flex-wrap: wrap; } .days button { width: 40px; height: 36px; border-radius: 9px; border: 1px solid var(--lm-line); background: var(--lm-panel); cursor: pointer; }
  .days button.on { background: var(--lm-accent); color: var(--lm-on-accent); border-color: var(--lm-accent); }
  .checks { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 6px; }
  .checks label { display: flex; gap: 8px; align-items: center; font-size: 13.5px; padding: 6px 8px; border: 1px solid var(--lm-line); border-radius: 9px; cursor: pointer; background: var(--lm-panel); }
  .checks input { width: auto; }
  .tabs { display: flex; gap: 4px; } .tabs button { border: 0; background: none; padding: 6px 10px; border-radius: 8px; cursor: pointer; color: var(--lm-muted); }
  .tabs button.on { background: var(--lm-hover); color: var(--lm-text); }
  .st-narrow { display: none; margin-top: 6px; }
  @media (max-width: 640px) { .st-wide { display: none; } .st-narrow { display: block; } }
  .preview { border: 1px solid var(--lm-line); border-radius: 10px; padding: 14px; background: var(--lm-panel); min-height: 200px; }
  /* Zugang, dessen letzte Pruefung fehlgeschlagen ist: sofort ins Auge fallend */
  .item.cred.bad { border-color: var(--lm-err); background: color-mix(in srgb, var(--lm-err) 7%, var(--lm-panel)); }
  .item.cred.bad > .i { color: var(--lm-err); }
  .item.cred.bad:hover { border-color: var(--lm-err); }
  /* Aufgabe, deren Lauf an der Hoechstzahl an Schritten gescheitert ist: rot, bis sie freigegeben wird */
  .item.task.bad { border-color: var(--lm-err); background: color-mix(in srgb, var(--lm-err) 7%, var(--lm-panel)); }
  .item.task.bad > .i { color: var(--lm-err); }
  .item.task.bad:hover { border-color: var(--lm-err); }
  .cred-err { color: var(--lm-err); font-size: 12.5px; line-height: 1.4; overflow-wrap: anywhere; }
  .checkbox { display: flex; gap: 10px; align-items: flex-start; border-radius: 12px; padding: 12px 14px; font-size: 13.5px; line-height: 1.5; }
  .checkbox.ok { background: rgba(63,143,91,.10); }
  .checkbox.warn { background: rgba(197,138,22,.12); }
  .chips { display: flex; flex-wrap: wrap; gap: 6px; }
  .chips button { border: 1px solid var(--lm-line); background: var(--lm-panel); border-radius: 999px; padding: 4px 10px; font-size: 12.5px; cursor: pointer; max-width: 100%; overflow-wrap: anywhere; text-align: left; }
  .chips button.on { background: var(--lm-accent-soft); border-color: transparent; color: var(--lm-accent); }
  .chips button:disabled { cursor: default; opacity: .8; }
  .checkbox.err { background: rgba(194,69,59,.10); border: 1px solid var(--lm-err); }
  .checkbox .i { flex: none; margin-top: 1px; }
  .checkbox.ok .i { color: var(--lm-ok); } .checkbox.err .i { color: var(--lm-err); }
  @media (max-width: 640px) { .two { grid-template-columns: 1fr; } }`;

// ---------------------------------------------------------------- tasks
/** Aufgaben, deren Lauf an der Hoechstzahl an Schritten gescheitert ist und die noch nicht freigegeben sind. */
const limitHit = (tasks: any[]) => (tasks || []).filter((x: any) => x.limit_hit && !x.heavy);

/** Eine vorgeschlagene Aufgabe einrichten: geführter Chat, der die Aufgabe am Ende anlegt (die Person bestätigt). */
async function openSuggestionChat(skillId: string) {
  try { const chat = await store.api.ws("task/suggestion_chat", { skill_id: skillId }); navigate(`/chat/${chat.id}`); }
  catch (e: any) { store.notify(e.message); }
}

@safeElement("lm-tasks")
export class Tasks extends StoreElement {
  static styles = [base, pageCss, taskUsageCss, css`.suggest { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 10px; margin-bottom: 8px; }
    .sug { display: grid; gap: 8px; align-content: start; padding: 12px; border: 1px solid var(--lm-line); border-radius: 12px; background: var(--lm-panel); }
    .sug.off { opacity: .6; }
    .sug .sic { width: 32px; height: 32px; border-radius: 9px; display: grid; place-items: center; background: var(--lm-accent-soft); color: var(--lm-accent); flex: none; }`];
  @state() private showHidden = false;
  @state() private keyDays: any[] | null = null;
  connectedCallback() {
    super.connectedCallback();
    store.api.ws("usage/history").then(r => (this.keyDays = r.task_key_days || [])).catch(() => {});
  }
  private status(task: any) {
    const q = store.data?.queue || {};
    if (q.running === task.id) return html`<span class="chip accent"><lm-spark size="14"></lm-spark> ${t("läuft")}</span>`;
    if (q.position?.[task.id]) return html`<span class="chip warn">${icon("wait", 13)} ${t("wartet (Platz {n})", { n: q.position[task.id] })}</span>`;
    const l = task.last_run;
    if (!l) return html`<span class="chip">${t("noch nie gelaufen")}</span>`;
    if (l.status === "running") return html`<span class="chip accent">${t("läuft")}</span>`;
    return l.status === "done" ? html`<span class="chip ok">${icon("check", 13)} ${fmtTime(l.finished)}</span>` : html`<span class="chip err">${icon("alert", 13)} ${fmtTime(l.finished)}</span>`;
  }
  /** History from the server with today's bar kept current by live usage events. */
  private liveDays() {
    const days = this.keyDays; const today = store.data?.usage?.tasks?.key_today;
    if (!days?.length || !today) return days;
    return [...days.slice(0, -1), { ...days[days.length - 1], ...today }];
  }
  render() {
    const tasks = store.data?.tasks || [];
    const tiles = tileTasks();
    return html`<div class="page"><div class="row"><h1 class="grow">${isSimple() ? t("Geplante Aufgaben") : t("Geplant")}</h1>
      ${tiles.length ? html`<label class="row" style="gap:8px;font-size:13.5px;color:var(--lm-muted)" title=${t("Aufgaben, die Dashboard-Kacheln mit Daten füllen")}>
        ${switchEl(showTileTasks(), v => { try { localStorage.setItem(LS_TILES, v ? "1" : "0"); } catch { /* ignore */ } this.requestUpdate(); }, { stop: true })} ${t("Kachel-Aufgaben")} (${tiles.length})</label>` : nothing}
      <button class="btn primary" @click=${() => navigate("/task/new")}>${icon("plus", 18)} ${t("Neue Aufgabe")}</button></div>
      ${isSimple() ? explainer("tasks", !tasks.length) : html`
      <div class="banner">${icon("hourglass")}<div><b>${t("Geplante Aufgaben laufen mit Open-Weight-Modellen.")}</b> ${t("Sie starten in einer gemeinsamen Warteschlange und können sich verzögern, wenn die Modelle ausgelastet sind oder ein Limit erreicht ist – dann wartet LLMitMir und versucht es weiter (bis zu 6 Stunden). Einzelne Läufe können auch selbst lange dauern. Plane deshalb nichts, das auf die Minute genau fertig sein muss.")}</div></div>`}
      ${store.data?.usage?.tasks?.missing ? html`<div class="banner" style="background:color-mix(in srgb, var(--lm-err) 10%, var(--lm-panel))">${icon("key")}
        <div><b>${t("Für geplante Aufgaben fehlt dein eigener API-Schlüssel.")}</b> ${t("Der Admin hat festgelegt, dass Aufgaben nur mit eigenen Schlüsseln laufen – ohne ihn startet kein Lauf.")} <a href="#" @click=${(e: Event) => { e.preventDefault(); navigate("/settings/keys"); }}>${t("In den Einstellungen eintragen")}</a>.</div></div>` : nothing}
      ${tasks.length && !isSimple() ? html`<div style="margin-bottom:16px">${taskUsageCard(store.data?.usage?.tasks, this.liveDays())}</div>` : nothing}
      ${limitHit(tasks).length ? html`<div class="checkbox err" style="margin-bottom:14px">${icon("alert", 18)}
        <div><b>${limitHit(tasks).length === 1 ? t("Eine Aufgabe hat das Limit der Modellaufrufe erreicht") : t("{n} Aufgaben haben das Limit der Modellaufrufe erreicht", { n: limitHit(tasks).length })}:</b>
        ${limitHit(tasks).map((x: any) => x.name).join(", ")}. ${t("Öffne die Aufgabe und gib sie für mehr Modellaufrufe frei – dann hat ein Lauf bis zu 150 statt 60.")}</div></div>` : nothing}
      ${this.suggestions()}
      <div class="list">${tasks.length ? tasks.map((x: any) => html`<div class="item task ${x.limit_hit && !x.heavy ? "bad" : ""}" @click=${() => navigate(`/task/${x.id}`)}>
        ${icon("task")}<div class="grow"><div class="row" style="flex-wrap:wrap"><span class="clamp2">${x.name}</span>${roleChip(x)}${x.imported && !x.enabled ? html`<span class="chip warn">${t("importiert – prüfen")}</span>` : nothing}
          ${x.central_skill_id ? html`<span class="chip" title=${t("Nach einem Vorschlag des Admins eingerichtet – beruht auf einem zentralen Skill")}>${icon("skill", 13)} ${x.central_skill_name || t("zentraler Skill fehlt")}</span>` : nothing}
          ${x.heavy ? html`<span class="chip" title=${t("Besonders aufwändig: bis zu 150 Modellaufrufe je Lauf")}>${icon("list", 13)} ${t("150 Modellaufrufe")}</span>` : nothing}
          ${x.limit_hit && !x.heavy ? html`<span class="chip err" title=${t("Ein Lauf hat das Limit von 60 Modellaufrufen erreicht – die Aufgabe lässt sich für 150 freigeben")}>${icon("alert", 13)} ${t("Limit erreicht")}</span>` : nothing}
          ${x.limit_hit && x.heavy ? html`<span class="chip warn" title=${t("Auch 150 Modellaufrufe haben für einen Lauf nicht gereicht")}>${icon("alert", 13)} ${t("150 Modellaufrufe erschöpft")}</span>` : nothing}
          ${x.werkbank_missing ? html`<span class="chip err" title=${x.requires_note || ""}>${icon("mdi:console", 13)} ${t("braucht Werkbank")}</span>` : (x.requires || []).includes("werkbank") ? html`<span class="chip">${icon("mdi:console", 13)} ${t("nutzt Werkbank")}</span>` : nothing}
          ${x.external_fallback ? html`<span class="chip" title=${t("Darf im Notfall auf kostenpflichtige externe Modelle ausweichen")}>${icon("euro", 13)} ${t("Notfall extern")}</span>` : nothing}
          ${x.last_run?.external ? html`<span class="chip warn" title=${t("Der letzte Lauf lief über ein externes Modell")}>${icon(isBilled(x.last_run.external) ? "euro" : "external", 13)} ${t("zuletzt extern")}</span>` : nothing}</div>
          <div class="hint">${tb(x.schedule_text)}${x.enabled && x.next_run ? ` · ${t("nächster Lauf {x}", { x: fmtTime(x.next_run) })}` : ""}${x.schedule_error ? ` · ⚠ ${tb(x.schedule_error)}` : ""}</div>
          <div class="st-narrow">${this.status(x)}</div></div>
        <span class="st-wide">${this.status(x)}</span>
        <button class="iconbtn" title=${t("Jetzt ausführen")} @click=${async (e: Event) => { e.stopPropagation(); const r = await store.api.ws("task/run_now", { task_id: x.id });
          store.notify(r.position > 0 ? t("In der Warteschlange (Platz {n})", { n: r.position }) : t("Läuft bereits oder wartet schon")); }}>${icon("play")}</button>
        ${x.locked ? nothing : switchEl(!!x.enabled, async (v) => { await store.api.ws("task/save", { task: { ...x, enabled: v } }); }, { stop: true, label: `${x.name || ""} ${t("Aktiv")}`.trim() })}
      </div>`) : html`<div class="hint">${isSimple() ? t("Noch keine geplanten Aufgaben.") : t("Noch keine geplanten Aufgaben. Lege eine an oder importiere sie aus Claude (Einstellungen → Import aus Claude).")}</div>`}</div>
      ${tiles.length && showTileTasks() ? this.tileRows(tiles) : nothing}</div>`;
  }

  /** Vorschläge des Admins (zentrale Skills mit Aufgaben-Vorschlag): „Einrichten“ öffnet einen geführten Chat. */
  private suggestions() {
    const all: any[] = store.data?.task_suggestions || [];
    const shown = all.filter((x: any) => !x.hidden);
    const hidden = all.length - shown.length;
    if (!all.length) return nothing;
    return html`<h3 class="sub" style="margin-top:4px">${icon("sparkle", 16)} ${t("Vorschläge")}</h3>
      <div class="hint" style="margin:-2px 0 10px">${t("Vom Admin vorbereitete Aufgaben. „Einrichten“ führt dich in einem Chat Schritt für Schritt durch – du passt Auftrag, Zeitplan und Benachrichtigung an deine Wünsche an.")}
        ${hidden ? html` <a href="#" @click=${(e: Event) => { e.preventDefault(); this.showHidden = !this.showHidden; }}>${this.showHidden ? t("Ausgeblendete verbergen") : t("{n} ausgeblendet – anzeigen", { n: hidden })}</a>` : nothing}</div>
      <div class="suggest">${(this.showHidden ? all : shown).map((x: any) => html`<div class="sug ${x.hidden ? "off" : ""}">
        <div class="row" style="gap:8px;align-items:flex-start"><span class="sic">${icon("task", 18)}</span>
          <div class="grow" style="min-width:0"><b>${x.title}</b><div class="hint">${tb(x.schedule_text)}</div></div>
          <button class="iconbtn" title=${x.hidden ? t("Wieder anzeigen") : t("Ausblenden")} @click=${() => store.api.ws("task/suggestion_hide", { skill_id: x.skill_id, hidden: !x.hidden }).catch((e: any) => store.notify(e.message))}>${icon(x.hidden ? "eye" : "close", 16)}</button></div>
        ${x.description ? html`<div class="hint clamp2" style="color:var(--lm-text)">${x.description}</div>` : nothing}
        ${x.tasks?.length ? html`<div class="hint">${icon("check", 13)} ${t("Eingerichtet: {x}", { x: x.tasks.join(", ") })}</div>` : nothing}
        <div><button class="btn ${x.tasks?.length ? "" : "primary"}" @click=${() => openSuggestionChat(x.skill_id)}>${icon("chat", 16)} ${x.tasks?.length ? t("Noch einmal einrichten") : t("Einrichten")}</button></div></div>`)}</div>
      <h3 class="sub">${icon("task", 16)} ${t("Deine Aufgaben")}</h3>`;
  }

  /** Tasks of dashboard tiles: own lane, own budget – changed through their tile. */
  private tileRows(tiles: any[]) {
    const runs = store.tileRuns;
    const st = (x: any) => {
      const r = runs[x.tile_key];
      if (r === "running") return html`<span class="chip accent"><lm-spark size="14"></lm-spark> ${t("läuft")}</span>`;
      if (r === "queued") return html`<span class="chip warn">${icon("wait", 13)} wartet</span>`;
      if (x.paused === "unplaced") return html`<span class="chip">${t("nicht platziert")}</span>`;
      const l = x.last_run;
      if (!l) return html`<span class="chip">${t("noch nie gelaufen")}</span>`;
      return l.status === "done" ? html`<span class="chip ok">${icon("check", 13)} ${fmtTime(l.finished)}</span>` : html`<span class="chip err">${icon("alert", 13)} ${fmtTime(l.finished)}</span>`;
    };
    const b = store.data?.boards?.budget || {};
    return html`<h2>${t("Kachel-Aufgaben")}</h2>
      <div class="hint" style="margin:-4px 0 10px">${t("Sie füllen Dashboard-Kacheln mit Daten und laufen in einer eigenen Warteschlange – deine anderen Aufgaben warten nie auf sie.")}
        ${b.limit ? t("Heute {used} von {limit} Kachel-Läufen verbraucht.", { used: b.used, limit: b.limit }) : ""}</div>
      <div class="list">${tiles.map((x: any) => html`<div class="item task" @click=${() => navigate(`/task/${x.id}`)}>
        ${icon("mdi:view-grid-outline")}<div class="grow"><div class="row" style="flex-wrap:wrap"><span class="clamp2">${x.tile_name || x.name}</span>
          <span class="chip">≈ ${x.runs_per_day} ${t("Läufe/Tag")}</span></div>
          <div class="hint">${tb(x.schedule_text)}${x.enabled && x.next_run ? ` · ${t("nächster Lauf {x}", { x: fmtTime(x.next_run) })}` : ""}</div>
          <div class="st-narrow">${st(x)}</div></div>
        <span class="st-wide">${st(x)}</span>
        <button class="iconbtn" title=${t("Kachel öffnen")} @click=${(e: Event) => { e.stopPropagation(); navigate(`/dashboards?tile=${x.tile_key}`); }}>${icon("mdi:view-dashboard-outline")}</button>
        <button class="iconbtn" title=${t("Jetzt ausführen")} @click=${async (e: Event) => { e.stopPropagation();
          try { const r = await store.api.ws("tile/run", { key: x.tile_key }); store.notify(r.position > 0 ? t("In der Warteschlange (Platz {n})", { n: r.position }) : t("Läuft bereits oder wartet schon")); }
          catch (er: any) { store.notify(er.message); } }}>${icon("play")}</button>
        ${switchEl(!!x.enabled, async (v) => { try { await store.api.ws("task/save", { task: { ...x, enabled: v } }); await store.loadBoards(); } catch (er: any) { store.notify(er.message); } }, { stop: true, label: `${x.name || ""} ${t("Aktiv")}`.trim() })}
      </div>`)}</div>`;
  }
}

@safeElement("lm-task")
export class TaskPage extends StoreElement {
  @property() taskId = "";
  @state() private d: any = null;
  @state() private preview: any = null;
  @state() private dirty = false;
  @state() private people: any[] | null = null;
  static styles = [base, pageCss, css`.share { display: grid; gap: 8px; }
    .share .who { display: grid; grid-template-columns: minmax(0, 1fr) auto auto auto; gap: 8px; align-items: center; }
    .share .who .nm { overflow-wrap: anywhere; }
    .share .who label { display: flex; gap: 5px; align-items: center; font-size: 12.5px; color: var(--lm-muted); white-space: nowrap; }
    .share .who input[type=checkbox] { width: auto; }`];
  /** Auto-Save einer vorhandenen Aufgabe (objsave.ts); eine neue legt erst „Speichern“ an. */
  private os = new ObjectSaver(this, {
    get: () => this.d, put: (d) => { this.d = d; },
    save: async (d, o) => { const r = await store.api.ws("task/save", { task: d, ...o }); if (d.tile) void store.loadBoards(); return r; },
    reload: () => { void store.load().then(() => { void store.loadBoards(); this.reload(); }); },
    label: () => this.d?.tile_name || this.d?.name || t("Aufgabe"),
  });
  updated(ch: Map<string, any>) { if (ch.has("taskId")) void this.os.switching().then(() => this.reload()); }
  connectedCallback() { super.connectedCallback(); this.loadPeople(); }
  disconnectedCallback() { super.disconnectedCallback(); this.os.dispose(); }
  /** Neuer Stand: vorhandene Aufgabe speichert automatisch, eine neue erst mit „Speichern“. */
  private edit(next: any) { if (this.d?.id) this.os.change(next); else { this.d = next; this.dirty = true; } }
  private async loadPeople() {
    try { this.people = (await store.api.ws("task/people")).people || []; } catch { this.people = []; }
  }
  @state() private tileRuns: any[] | null = null;
  @state() private cron: any = null;
  private reload() {
    const tt = tileTasks().find((y: any) => y.id === this.taskId);
    if (tt) {
      this.d = JSON.parse(JSON.stringify({ ...tt, tile: true }));
      this.dirty = false; this.tileRuns = null;
      store.api.ws("task/runs", { task_id: tt.id }).then(r => (this.tileRuns = r.runs || [])).catch(() => (this.tileRuns = []));
      return;
    }
    const x = (store.data?.tasks || []).find((y: any) => y.id === this.taskId);
    this.d = x ? JSON.parse(JSON.stringify(x)) : { name: "", prompt: "", schedule: { type: "daily", time: "08:00" }, enabled: true, notify: "always", allow_write: ["notify"], share: { users: [] } };
    if (!this.d.share) this.d.share = { users: [] };
    this.dirty = this.taskId === "new"; this.loadPreview();
  }
  /** Sharing is the owner's business: who else sees the task, who may change it, who gets a notification. */
  private shareUsers(): any[] { return this.d?.share?.users || []; }
  private setShare(users: any[]) { this.edit({ ...this.d, share: { users } }); }
  private toggleShare(uid: string, on: boolean) {
    const users = this.shareUsers().filter((u: any) => u.user_id !== uid);
    if (on) users.push({ user_id: uid, edit: false, notify: false });
    this.setShare(users);
  }
  private setShareFlag(uid: string, key: "edit" | "notify", on: boolean) {
    this.setShare(this.shareUsers().map((u: any) => (u.user_id === uid ? { ...u, [key]: on } : u)));
  }
  private set(k: string, v: any) { this.edit({ ...this.d, [k]: v }); }
  /** LLMitMir Code: Ordner, in dem die Läufe arbeiten (GitLab/Nextcloud). Ändert nur die Eigentümerin bzw. der Eigentümer. */
  private envCard(x: any) {
    return html`<div class="card"><b>${icon("code", 16)} ${t("Ordner (Code)")}</b>
      <div class="hint" style="margin:4px 0 10px">${t("Die Läufe arbeiten in diesem GitLab- oder Nextcloud-Ordner, mit dessen CLAUDE.md. Bei GitLab wird jeder Lauf ein Commit. Zum Schreiben „Datei schreiben“ (code_write) unter den Freigaben anhaken; bei Konflikten legt der Lauf eine Kopie an.")}</div>
      <lm-env-pick .env=${x.env || null} @env=${(e: CustomEvent) => this.set("env", e.detail?.art && e.detail.art !== "arbeitsbereich" ? e.detail : null)}></lm-env-pick></div>`;
  }

  /** Einen von jemand anderem geänderten Auftrag bestätigen oder verwerfen (nur, wem die Aufgabe gehört). */
  private async approve(ok: boolean) {
    try { await store.api.ws("task/approve", { task_id: this.d.id, approve: ok }); await store.load(); this.dirty = false; this.reload();
      store.notify(ok ? t("Bestätigt – die Aufgabe läuft wieder") : t("Verworfen – der alte Auftrag gilt wieder")); }
    catch (e: any) { store.notify(e.message); }
  }
  /** Hinweis, solange ein geänderter Auftrag auf die Bestätigung wartet (Aufgaben und Kachel-Aufgaben). */
  private pendingBanner(x: any, mine: boolean) {
    const p = x.pending_approval || (x.pending ? {} : null);
    if (!p) return nothing;
    if (!mine) return html`<div class="banner">${icon("clock")}<div>${t("Der geänderte Auftrag wartet auf die Bestätigung von {owner}. Bis dahin läuft die Aufgabe nicht.", { owner: x.owner_name || t("der Person, der sie gehört") })}</div></div>`;
    return html`<div class="banner" style="background:color-mix(in srgb, var(--lm-warn, #e0a800) 14%, var(--lm-panel))">${icon("alert")}<div>
      <b>${t("{name} hat den Auftrag geändert.", { name: x.pending_by_name || t("Jemand") })}</b> ${t("Die Aufgabe läuft mit deinen Zugängen und Freigaben – deshalb erst wieder, wenn du bestätigst.")}
      ${p.prompt_before !== undefined ? html`<div class="hint" style="margin-top:6px">${t("Vorher:")} ${p.prompt_before}</div>` : nothing}
      <div class="row" style="margin-top:8px"><button class="btn primary" @click=${() => this.approve(true)}>${icon("check", 16)} ${t("Bestätigen")}</button>
        <button class="btn" @click=${() => this.approve(false)}>${t("Verwerfen")}</button></div></div></div>`;
  }
  private sched(k: string, v: any) { this.edit({ ...this.d, schedule: { ...this.d.schedule, [k]: v } }); this.loadPreview(); }
  private async loadPreview() {
    try { this.preview = await store.api.ws("task/preview", { schedule: this.d.schedule }); } catch (e: any) { this.preview = { error: e.message }; }
  }
  /** A tile's task: schedule, active, notification, project and model – the prompt is the tile's description. */
  private tileTask(x: any) {
    const d = store.data;
    const cron = x.schedule?.cron || "";
    const presets = schedulePresets(x.tile_id || x.name || "x", cron);
    const preset = presets.find(p => p[2] === cron)?.[0] || "custom";
    const perDay = cron ? runsPerDay(cron) : x.runs_per_day;
    const tile = (d.boards?.tiles || []).find((y: any) => y.key === x.tile_key);
    return html`<div class="page">
      <div class="row"><button class="iconbtn" @click=${() => navigate("/tasks")}>${icon("left")}</button><h1 class="grow">${x.tile_name || x.name}</h1>
        <button class="btn" @click=${() => navigate(`/dashboards?tile=${x.tile_key}`)}>${icon("mdi:view-dashboard-outline", 16)} ${t("Kachel öffnen")}</button></div>
      <div class="banner">${icon("info")}<div>${t("Diese Aufgabe füllt die Kachel „{name}“ mit Daten. Ihr Auftrag ist die Beschreibung der Kachel – ändern lässt er sich dort. Gelöscht wird sie zusammen mit der Kachel.", { name: x.tile_name })}${x.paused === "unplaced" ? html`<br><b>${t("Pausiert:")}</b> ${t("Die Kachel liegt auf keinem Dashboard.")}` : nothing}</div></div>
      ${this.pendingBanner(x, true)}
      <div class="form">
        <div class="card"><b>${t("Zeitplan")}</b><div class="two" style="margin-top:10px">
          <label class="f"><span>${t("Wie oft?")}</span><select @change=${(e: any) => { const p = presets.find(q => q[0] === e.target.value); this.set("schedule", { type: "cron", cron: p ? p[2] : cron || presets[0][2] }); }}>
            ${presets.map(([k, l]) => html`<option value=${k} ?selected=${preset === k}>${l}</option>`)}<option value="custom" ?selected=${preset === "custom"}>${t("Eigener Zeitplan (Cron)")}</option></select></label>
          ${preset === "custom" ? html`<label class="f"><span>${t("Cron")}</span><input class="code" .value=${cron} @change=${async (e: any) => {
            const c = e.target.value.trim(); this.set("schedule", { type: "cron", cron: c });
            try { this.cron = await store.api.ws("task/preview", { schedule: { type: "cron", cron: c } }); } catch (er: any) { this.cron = { error: er.message }; } }}>
            ${this.cron ? html`<span class="hint">${this.cron.error || tb(this.cron.text)}</span>` : nothing}</label>` : html`<div></div>`}</div>
          <div class="hint" style="margin-top:8px">≈ ${isFinite(perDay) ? perDay : "?"} ${t("Läufe pro Tag · höchstens alle 15 Minuten")}${x.schedule_error ? ` · ⚠ ${tb(x.schedule_error)}` : ""}</div></div>
        <div class="two">
          <label class="f"><span>${t("Aktiv")}</span><div class="row" style="min-height:40px">${switchEl(!!x.enabled, v => this.set("enabled", v))}<span class="muted">${x.enabled ? t("Aktiv") : t("Pausiert")}</span></div></label>
          <label class="f"><span>${isSimple() ? t("Nachricht aufs Handy") : t("Benachrichtigen")}</span><select @change=${(e: any) => this.set("notify", e.target.value)}>
            ${[["error", t("nur bei Fehlern")], ["on_change", t("wenn sich die Überschrift ändert, oder bei Fehlern")], ["always", t("nach jedem Lauf")], ["never", t("nie")]].map(([k, l]) => html`<option value=${k} ?selected=${x.notify === k}>${l}</option>`)}</select></label></div>
        ${isSimple() ? nothing : html`<div class="two">
          <label class="f"><span>${t("Projekte")}</span><select @change=${(e: any) => this.set("project_id", e.target.value || null)}>
            <option value="">${t("Ohne Projekt")}</option>${(d.projects || []).map((p: any) => html`<option value=${p.id} ?selected=${x.project_id === p.id}>${p.name}</option>`)}</select></label>
          <label class="f"><span>${t("Modell")}</span><select @change=${(e: any) => this.set("model", e.target.value || null)}>
            <option value="">${defaultLabel("agent")}</option>${(d.models || []).filter((m: any) => !m.external).map((m: any) => html`<option value=${m.id} ?selected=${x.model === m.id}>${m.name}</option>`)}</select></label></div>`}
        <div class="card"><b>${t("Auftrag")}</b> <span class="hint">(${t("aus der Kachel")})</span><div class="md" style="margin-top:6px">${md(tile?.description || "")}</div></div>
      </div>
      <h2>${t("Läufe")}</h2><div class="list">${this.tileRuns === null ? html`<div class="hint">${t("Laden …")}</div>`
        : this.tileRuns.length ? this.tileRuns.map((c: any) => html`<div class="item" @click=${() => navigate(`/chat/${c.id}`)}>
          ${icon(c.status === "error" ? "alert" : "check", 18)}<span class="grow ellipsis">${c.title}</span><span class="hint">${fmtTime(c.updated)}</span></div>`)
        : html`<div class="hint">${t("Noch keine Läufe.")}</div>`}</div>
      ${x.last_summary ? html`<h2>${t("Letztes Ergebnis")}</h2><div class="card md">${md(x.last_summary)}</div>` : nothing}
    </div>`;
  }

  private async save() {
    try {
      const r = await store.api.ws("task/save", { task: this.d });
      this.dirty = false; store.notify(t("Gespeichert")); await store.load();
      if (this.taskId === "new") navigate(`/task/${r.id}`, true);
    } catch (e: any) { store.notify(e.message); }
  }
  private fallbackCard(x: any) {
    const e = ext();
    if (!e.has_access && !x.external_fallback) return nothing;
    const simple = isSimple();
    return html`<div class="card"><label class="row" style="gap:10px">${switchEl(!!x.external_fallback, async (on) => {
          if (on && !(await ensureConsent())) return false;
          this.set("external_fallback", on); })}
        <b>${simple ? t("Im Notfall mit einer kostenpflichtigen Ersatz-KI ausführen") : t("Im Notfall auf kostenpflichtige externe Modelle ausweichen")}</b></label>
      <div class="hint" style="margin:4px 0 0">${t("Ist der Hauptanbieter gerade nicht nutzbar (z. B. Limit erreicht), läuft diese Aufgabe dann über ein externes Modell ({ops}), statt auszufallen. Dabei gehen der Auftrag und die Ergebnisse der Werkzeuge dorthin – nie Passwörter, und nur Zugänge, die für externe Modelle freigegeben sind. Kosten zählen zu deinem Monatslimit ({used} von {limit} verbraucht). Bitte nur ankreuzen, wenn der Auftrag keine sensiblen Informationen enthält.",
        { ops: (e.providers || []).filter((p: any) => p.id !== "main").map((p: any) => tb(p.operator)).join(t(" oder ")) || "Claude", used: fmtEur(e.month_eur || 0), limit: fmtEur(e.limit_eur || 0) })}</div></div>`;
  }
  /** Zugänge, die ein geplanter Lauf nutzen darf – er kann nicht nachfragen (Zugänge des Projekts sind ohnehin erlaubt). */
  private credCard(x: any) {
    const cs: any[] = store.data?.credentials || [];
    const proj = (store.data?.projects || []).find((p: any) => p.id === x.project_id);
    const viaProject = new Set<string>(proj?.credentials || []);
    const allow = new Set<string>(x.cred_allow || []);
    const toggle = (id: string) => { const n = new Set(allow); n.has(id) ? n.delete(id) : n.add(id); this.set("cred_allow", [...n]); this.set("cred_allow_migrated", false); };
    return html`<div class="card"><b>${icon("key", 16)} ${t("Zugänge")}</b>
      <div class="hint" style="margin:4px 0 10px">${t("Ein geplanter Lauf kann nicht nachfragen: Er nutzt nur die Zugänge, die hier oder im Projekt der Aufgabe erlaubt sind. Alle anderen lehnt er ab und nennt das im Bericht.")}</div>
      ${x.cred_allow_migrated ? html`<div class="checkbox warn" style="margin-bottom:10px">${icon("info", 18)}<div>${t("Beim Update hat LLMitMir alle Zugänge übernommen, die es damals gab, damit die Aufgabe weiterläuft. Bitte nur die anhaken, die sie wirklich braucht.")}</div></div>` : nothing}
      <div class="chips">${cs.length ? cs.map((c: any) => viaProject.has(c.id)
        ? html`<button class="on" disabled title=${t("Im Projekt erlaubt")}>${c.name} · ${t("Projekt")}</button>`
        : html`<button class=${allow.has(c.id) ? "on" : ""} @click=${() => toggle(c.id)}>${c.name}</button>`) : html`<span class="hint">${t("Noch keine Zugänge angelegt.")}</span>`}</div></div>`;
  }
  /** Besonders aufwaendige Aufgabe: bis zu 150 statt 60 Schritte – und die Freigabe, wenn die Grenze erreicht war. */
  private stepsCard(x: any) {
    const simple = isSimple();
    const hit = !!x.limit_hit && !x.heavy;
    return html`<div class="card" style=${hit ? "border-color:var(--lm-err);background:color-mix(in srgb, var(--lm-err) 7%, var(--lm-panel))" : ""}>
      ${hit ? html`<div class="checkbox err" style="margin:0 0 14px">${icon("alert", 18)}
        <div><b>${t("Diese Aufgabe hat das Limit von 60 Modellaufrufen erreicht.")}</b> ${t("Ein Lauf wurde deshalb abgebrochen, bevor er fertig war. Gib die Aufgabe hier für mehr Modellaufrufe frei – dann hat jeder Lauf bis zu 150.")}</div></div>` : nothing}
      <label class="row" style="gap:10px">${switchEl(!!x.heavy, (on) => this.set("heavy", on))}
        <b>${simple ? t("Besonders aufwändige Aufgabe (mehr Modellaufrufe)") : t("Besonders aufwändig – bis zu 150 Modellaufrufe je Lauf")}</b></label>
      <div class="hint" style="margin:4px 0 0">${t("Normal sind es 60 Modellaufrufe je Lauf. Reicht das für eine Aufgabe nicht (viele Dateien, viele Abfragen, lange Prüfungen), bekommt sie mit dieser Markierung bis zu 150. Ein Lauf dauert dann entsprechend länger und verbraucht mehr Kontingent.")}</div>
      ${hit ? html`<div class="row" style="margin-top:12px"><button class="btn primary" @click=${async () => {
          this.set("heavy", true); if (this.d?.id) await this.os.flush(); else await this.save(); }}>${icon("check", 16)} ${t("Für 150 Modellaufrufe freigeben")}</button></div>` : nothing}
      ${x.limit_hit && x.heavy ? html`<div class="hint" style="margin-top:10px">${t("Auch 150 Modellaufrufe haben für einen Lauf nicht gereicht. Teile die Aufgabe auf oder formuliere den Auftrag enger – mehr gibt es nicht.")}</div>` : nothing}</div>`;
  }

  /** Owner only: who else sees the task, who may change it, who gets a notification of their own. */
  private shareCard(x: any) {
    const simple = isSimple();
    const chosen = this.shareUsers();
    const people = this.people || [];
    const known = new Set(chosen.map((u: any) => u.user_id));
    const missing = chosen.filter((u: any) => !people.some((p: any) => p.id === u.user_id));
    return html`<div class="card"><b>${simple ? t("Mit anderen teilen") : t("Teilen")}</b>
      <div class="hint" style="margin:4px 0 10px">${simple
        ? t("Andere Personen in diesem Home Assistant sehen die Aufgabe dann unter „Geplant“. Du entscheidest, wer sie auch ändern darf und wer bei jedem Lauf eine Nachricht aufs eigene Handy bekommt.")
        : t("Die Aufgabe erscheint bei den gewählten Personen unter „Geplant“. „Bearbeiten“ erlaubt Änderungen und „Jetzt ausführen“, „Benachrichtigen“ schickt jedem Lauf eine Nachricht auf das Gerät der Person. Löschen und das Teilen selbst bleiben bei dir.")}</div>
      ${people.length ? html`<div class="share">${people.map((p: any) => {
        const u = chosen.find((c: any) => c.user_id === p.id);
        return html`<div class="who"><span class="nm">${p.name}</span>
          <label><input type="checkbox" .checked=${!!u} @change=${(e: any) => this.toggleShare(p.id, e.target.checked)}> ${t("sehen")}</label>
          <label><input type="checkbox" ?disabled=${!u} .checked=${!!u?.edit} @change=${(e: any) => this.setShareFlag(p.id, "edit", e.target.checked)}> ${t("bearbeiten")}</label>
          <label><input type="checkbox" ?disabled=${!u} .checked=${!!u?.notify} @change=${(e: any) => this.setShareFlag(p.id, "notify", e.target.checked)}> ${t("Benachrichtigung")}</label></div>`;
      })}</div>` : html`<div class="hint">${t("Es gibt keine weiteren Personen, die LLMitMir nutzen dürfen. Admins legen das unter Admin → Personen fest.")}</div>`}
      ${missing.length ? html`<div class="hint">${t("Nicht mehr verfügbar:")} ${missing.map((u: any) => u.name || u.user_id).join(", ")}</div>` : nothing}
      ${!x.id ? html`<div class="hint" style="margin-top:8px">${t("Teilen lässt sich erst nach dem ersten Speichern einstellen.")}</div>` : nothing}</div>`;
  }

  /** A task somebody else shared without the right to change it: everything visible, nothing editable. */
  private readOnly(x: any) {
    const live = (store.data?.tasks || []).find((y: any) => y.id === x.id) || x;
    const runs = live.run_chats || (live.runs || []).map((id: string) => (store.data?.chats || []).find((c: any) => c.id === id)).filter(Boolean);
    return html`<div class="page">
      <div class="row"><button class="iconbtn" @click=${() => navigate("/tasks")}>${icon("left")}</button><h1 class="grow">${x.name || t("Aufgabe")}</h1></div>
      <div class="banner">${icon("info")}<div>${t("Diese Aufgabe gehört {owner}.", { owner: x.owner_name || t("jemand anderem") })} ${t("Du kannst sie ansehen, aber nicht ändern.")}</div></div>
      <div class="form">
        <div class="card"><b>${t("Zeitplan")}</b><div class="hint" style="margin-top:6px">${tb(x.schedule_text)}</div></div>
        <div class="card"><b>${t("Auftrag")}</b><div class="md" style="margin-top:6px">${md(x.prompt || "")}</div></div>
        <div class="card"><b>${isSimple() ? t("Nachricht aufs Handy") : t("Benachrichtigen")}</b>
          <div class="hint" style="margin-top:6px">${x.can_notify ? t("Du bekommst bei jedem Lauf eine Nachricht auf dein Gerät.") : t("Du bekommst keine eigene Nachricht zu dieser Aufgabe.")}</div></div>
      </div>
      <h2>${isSimple() ? t("Bisherige Ergebnisse") : t("Läufe")}</h2><div class="list">
        ${runs.length ? runs.map((c: any) => html`<div class="item" @click=${() => navigate(`/chat/${c.id}`)}>
          ${store.runs[c.id] || c.status === "running" ? html`<lm-spark size="18"></lm-spark>` : icon(c.status === "error" ? "alert" : "check", 18)}
          <span class="grow ellipsis">${c.title}</span><span class="hint">${fmtTime(c.updated)}</span></div>`) : html`<div class="hint">${t("Noch keine Läufe.")}</div>`}</div>
      ${live.last_run?.summary ? html`<h2>${t("Letztes Ergebnis")}</h2><div class="card md">${md(live.last_run.summary)}</div>` : nothing}
    </div>`;
  }

  render() {
    const x = this.d; if (!x) return nothing;
    if (x.tile) return this.tileTask(x);
    if (x.locked) return roleTaskPage(x);   // Pflichtaufgabe (roletask.ts): nur lesen, eigene Zugänge zuordnen
    if (x.shared && !x.can_edit) return this.readOnly(x);
    const d = store.data; const s = x.schedule || {};
    // confirm: always asks; dashboard_update belongs to the tasks of dashboard tiles only
    const writeTools = Object.entries(d.tools || {}).filter(([n, v]: any) => v.write && !v.confirm && n !== "dashboard_update");
    // Runs and the last result come from the live task in the store, not from the edit copy in this.d,
    // so a run started here ("Jetzt ausführen" or on schedule) shows up without reopening the page.
    const live = (d.tasks || []).find((y: any) => y.id === x.id) || x;
    const runs = (x.shared && live.run_chats) ? live.run_chats
      : (live.runs || []).map((id: string) => (d.chats || []).find((c: any) => c.id === id)).filter(Boolean);
    const waiting = x.id ? d.queue?.position?.[x.id] : 0;
    const dn = ["So", "Mo", "Di", "Mi", "Do", "Fr", "Sa"].map(x => t(x));
    const simple = isSimple();
    const types = [["daily", t("täglich")], ["weekdays", t("werktags (Mo–Fr)")], ["weekly", t("an bestimmten Wochentagen")], ["monthly", t("monatlich")], ["interval", t("alle n Stunden")],
      ["hourly", t("stündlich")], ["once", t("einmalig")], ["cron", t("eigener Cron-Ausdruck")]]
      // simple view: the everyday choices (a technical schedule set earlier stays visible)
      .filter(([k]) => !simple || ["daily", "weekdays", "weekly", "monthly", "once"].includes(k) || k === s.type);
    const projectSel = html`<label class="f"><span>${t("Projekte")}</span><select @change=${(e: any) => this.set("project_id", e.target.value || null)}>
      <option value="">${t("Ohne Projekt")}</option>${(d.projects || []).map((p: any) => html`<option value=${p.id} ?selected=${x.project_id === p.id}>${p.name}</option>`)}</select></label>`;
    const apprTitle = simple ? t("Was darf die Aufgabe selbst tun?") : t("Freigaben für schreibende Aktionen");
    const apprHint = simple ? t("Die Aufgabe läuft, ohne dich zu fragen. Sie darf nur, was hier angehakt ist – zum Beispiel dir eine Nachricht schicken.")
      : t("Läufe sind unbeaufsichtigt und können nicht nachfragen. Nur hier angehakte Aktionen sind erlaubt, alles andere wird abgelehnt.");
    return html`<div class="page">
      <div class="row"><button class="iconbtn" @click=${() => navigate("/tasks")}>${icon("left")}</button><h1 class="grow">${x.id ? x.name || t("Aufgabe") : t("Neue Aufgabe")}</h1>
        ${x.id && x.can_edit !== false ? html`<button class="btn" @click=${async () => { const r = await store.api.ws("task/run_now", { task_id: x.id }); store.notify(r.position > 0 ? t("In der Warteschlange (Platz {n})", { n: r.position }) : t("Läuft bereits")); }}>${icon("play", 16)} ${t("Jetzt ausführen")}</button>` : nothing}</div>
      ${x.shared ? html`<div class="banner">${icon("info")}<div>${x.owner_name
        ? t("Diese Aufgabe gehört {owner} und ist mit dir geteilt. Du darfst Name, Zeitplan, Benachrichtigung und Auftrag ändern und sie starten. Ein neuer Auftrag gilt erst, wenn {owner} ihn bestätigt; Freigaben, Werkzeuge, Modell und Projekt, löschen und weitergeben bleiben bei {owner}.", { owner: x.owner_name })
        : t("Diese Aufgabe gehört jemand anderem und ist mit dir geteilt. Du darfst Name, Zeitplan, Benachrichtigung und Auftrag ändern und sie starten. Ein neuer Auftrag gilt erst, wenn die Person, der sie gehört, ihn bestätigt; Freigaben, Werkzeuge, Modell und Projekt, löschen und weitergeben bleiben bei ihr.")}</div></div>` : nothing}
      ${this.pendingBanner(x, !x.shared)}
      ${x.central_skill_id ? html`<div class="banner">${icon("skill")}<div>${x.central_skill_name
        ? html`${t("Nach einem Vorschlag des Admins eingerichtet: Die Aufgabe beruht auf dem zentralen Skill {name}. Den Skill pflegt der Admin; Auftrag, Zeitplan und alles andere hier gehören dir.", { name: `„${x.central_skill_name}“` })}
          ${x.shared ? nothing : html`<br><a href="#" @click=${(e: Event) => { e.preventDefault(); navigate(`/skill/${x.central_skill_id}/central`); }}>${t("Skill ansehen")}</a>`}`
        : t("Nach einem Vorschlag des Admins eingerichtet. Den zentralen Skill, auf dem sie beruht, gibt es nicht mehr – die Aufgabe erledigt, was ohne ihn geht. Frag den Admin.")}</div></div>` : nothing}
      ${x.imported && !x.enabled ? html`<div class="banner">${icon("info")}<div>${t("Aus Claude importiert und deshalb pausiert. Prüfe Auftrag, Zugänge und Freigaben – Verweise auf Claude-Werkzeuge (z. B. Gmail-Connector, list_triggers) gibt es hier nicht.")}${x.imported_note ? html`<br><i>${x.imported_note}</i>` : nothing}</div></div>` : nothing}
      ${x.werkbank_missing ? html`<div class="banner" style="background:color-mix(in srgb, var(--lm-err) 10%, var(--lm-panel))">${icon("mdi:console")}<div>
        <b>${t("Für diese Aufgabe fehlt die Werkbank.")}</b> ${t("Sie läuft trotzdem, erledigt aber nur, was ohne Werkbank geht, und nennt im Ergebnis, was ausgelassen wurde.")}
        ${x.requires_note ? html`<br><i>${t("Ohne Werkbank fehlt:")} ${x.requires_note}</i>` : nothing}
        <br><a href="#" @click=${(e: Event) => { e.preventDefault(); navigate("/settings/capabilities"); }}>${t("Was ist die Werkbank und wie richte ich sie ein?")}</a></div></div>` : nothing}
      <div class="form">
        <label class="f"><span>${t("Name")}</span><input .value=${x.name} @input=${(e: any) => this.set("name", e.target.value)}></label>
        <label class="f"><span>${simple ? t("Was soll passieren?") : t("Auftrag")}</span><textarea rows=${simple ? 8 : 14} placeholder=${simple
          ? t("Zum Beispiel: Schau dir die Wettervorhersage für heute an und schick mir eine kurze Zusammenfassung – mit dem Hinweis, ob ich einen Schirm brauche.")
          : t("Was soll bei jedem Lauf passieren? So genau wie für einen Menschen, der das zum ersten Mal macht.")}
          .value=${x.prompt} @input=${(e: any) => this.set("prompt", e.target.value)}></textarea></label>
        <div class="card"><b>${t("Zeitplan")}</b>
          <div class="two" style="margin-top:10px">
            <label class="f"><span>${t("Wiederholung")}</span><select @change=${(e: any) => this.sched("type", e.target.value)}>
              ${types.map(([k, l]) => html`<option value=${k} ?selected=${s.type === k}>${l}</option>`)}</select></label>
            ${["daily", "weekdays", "weekly", "monthly", "interval"].includes(s.type) ? html`<label class="f"><span>${t("Uhrzeit")}${s.type === "interval" ? t(" (Minute zählt)") : ""}</span>
              <input type="time" .value=${s.time || "08:00"} @change=${(e: any) => this.sched("time", e.target.value)}></label>` : nothing}
            ${s.type === "interval" ? html`<label class="f"><span>${t("Alle … Stunden")}</span><input type="number" min="1" max="23" .value=${String(s.hours || 2)} @change=${(e: any) => this.sched("hours", Number(e.target.value))}></label>` : nothing}
            ${s.type === "hourly" ? html`<label class="f"><span>${t("Zur Minute")}</span><input type="number" min="0" max="59" .value=${String(s.minute || 0)} @change=${(e: any) => this.sched("minute", Number(e.target.value))}></label>` : nothing}
            ${s.type === "monthly" ? html`<label class="f"><span>${t("Tag im Monat")}</span><input type="number" min="1" max="31" .value=${String(s.day || 1)} @change=${(e: any) => this.sched("day", Number(e.target.value))}></label>` : nothing}
            ${s.type === "once" ? html`<label class="f"><span>${t("Zeitpunkt")}</span><input type="datetime-local" .value=${(s.at || "").slice(0, 16)} @change=${(e: any) => this.sched("at", e.target.value)}></label>` : nothing}
            ${s.type === "cron" ? html`<label class="f"><span>${t("Cron (Minute Stunde Tag Monat Wochentag)")}</span><input class="code" placeholder="23 6 * * *" .value=${s.cron || ""} @change=${(e: any) => this.sched("cron", e.target.value)}></label>` : nothing}
          </div>
          ${s.type === "weekly" ? html`<div class="days" style="margin-top:10px">${[1, 2, 3, 4, 5, 6, 0].map(i => html`<button class=${(s.days || [1]).includes(i) ? "on" : ""}
            @click=${() => { const set = new Set(s.days || [1]); set.has(i) ? set.delete(i) : set.add(i); this.sched("days", [...set]); }}>${dn[i]}</button>`)}</div>` : nothing}
          <div class="hint" style="margin-top:10px">${this.preview?.error ? html`<span style="color:var(--lm-err)">${tb(this.preview.error)}</span>` :
            html`${tb(this.preview?.text)}${this.preview?.next?.length ? html` · ${t("nächste Läufe:")} ${this.preview.next.slice(0, 3).map((n: string) => fmtTime(n)).join(", ")}` : ""}
            <br>${simple ? t("Ist gerade viel los, startet die Aufgabe manchmal etwas später.") : t("Geplant ist der Start – mit Open-Weight-Modellen beginnt ein Lauf oft später und kann länger dauern.")}`}</div></div>
        ${simple ? nothing : html`<div class="two">
          ${projectSel}
          <label class="f"><span>${t("Modell")}</span><select @change=${async (e: any) => {
              const v = e.target.value || null;
              if (v && isExternal(v) && !(await ensureConsent())) { e.target.value = x.model || ""; return; }
              this.set("model", v); }}>
            <option value="">${defaultLabel("agent")}</option>
            ${(d.models || []).filter((m: any) => !m.external).map((m: any) => html`<option value=${m.id} ?selected=${x.model === m.id}>${m.name}</option>`)}
            ${(d.models || []).some((m: any) => m.external && !m.billed) ? html`<optgroup label=${t("Extern (über den Hauptanbieter)")}>${(d.models || []).filter((m: any) => m.external && !m.billed).map((m: any) => html`<option value=${m.id} ?selected=${x.model === m.id}>${m.name}</option>`)}</optgroup>` : nothing}
            ${(d.models || []).some((m: any) => m.billed) ? html`<optgroup label=${t("Kostenpflichtig (extern)")}>${(d.models || []).filter((m: any) => m.billed).map((m: any) => html`<option value=${m.id} ?selected=${x.model === m.id}>${m.name}${m.locked ? t(" – nur im Notfall") : ""}</option>`)}</optgroup>` : nothing}</select>
            ${isBilled(x.model) ? html`<span class="hint">${icon("euro", 13)} ${t("Jeder Lauf kostet Geld ({price}). Ist das Modell gerade nicht wählbar, läuft die Aufgabe beim Hauptanbieter.", { price: priceText((d.models || []).find((m: any) => m.id === x.model)?.price) })}</span>`
              : isExternal(x.model) ? html`<span class="hint">${icon("external", 13)} ${t("Läuft bei einem kommerziellen Anbieter, an den der Hauptanbieter weiterleitet; nur für externe Modelle freigegebene Zugänge. Ist das Modell gerade nicht wählbar, läuft die Aufgabe mit dem Standardmodell.")}</span>` : nothing}</label>
        </div>`}
        ${this.fallbackCard(x)}
        ${this.stepsCard(x)}
        <div class="two">
          <label class="f"><span>${simple ? t("Nachricht aufs Handy") : t("Benachrichtigen")}</span><select @change=${(e: any) => this.set("notify", e.target.value)}>
            ${[["always", t("nach jedem Lauf")], ["on_change", t("nur bei neuem Ergebnis, Rückfrage oder Fehler")], ["error", t("nur bei Fehlern")], ["never", t("nie")]].map(([k, l]) => html`<option value=${k} ?selected=${x.notify === k}>${l}</option>`)}</select>
            ${!d.settings.notify_device ? html`<span class="hint">${t("Wähle zuerst in den Einstellungen dein Gerät für Benachrichtigungen.")}</span>` : nothing}</label>
          <label class="f"><span>${t("Aktiv")}</span><div class="row" style="min-height:40px">${switchEl(!!x.enabled, v => this.set("enabled", v))}<span class="muted">${x.enabled ? t("Aktiv") : t("Pausiert")}</span></div></label>
        </div>
        ${!x.shared ? this.shareCard(x) : nothing}
        ${(simple ? (c: unknown) => more(c, t("Mehr Optionen: Projekt, Freigaben, Werkbank")) : (c: unknown) => c)(html`${simple ? projectSel : nothing}
        <div class="card"><b>${apprTitle}</b><div class="hint" style="margin:4px 0 10px">${apprHint}</div>
          <div class="checks">${writeTools.map(([n, v]: any) => {
            // "Braucht die Werkbank" implies running commands there (server side the same rule applies)
            const viaWb = n === "shell" && (x.requires || []).includes("werkbank");
            return html`<label title=${viaWb ? t("Freigegeben durch „Braucht die Werkbank“") : ""}><input type="checkbox" ?disabled=${viaWb} .checked=${viaWb || (x.allow_write || []).includes(n)}
            @change=${(e: any) => { const set = new Set(x.allow_write || []); e.target.checked ? set.add(n) : set.delete(n); this.set("allow_write", [...set]); }}>${icon(v.icon, 16)} ${tb(v.label)}</label>`; })}</div></div>
        ${!x.shared ? this.credCard(x) : nothing}
        ${!x.shared && !x.tile && !simple && codeVisible() ? this.envCard(x) : nothing}
        <div class="card"><label class="row" style="gap:10px">${switchEl((x.requires || []).includes("werkbank"), (on) => this.set("requires", on ? ["werkbank"] : []))}<b>${t("Braucht die Werkbank")}</b></label>
          <div class="hint" style="margin:4px 0 8px">${t("Für Schritte mit Befehlen, Python-Skripten, Office-Dateien oder Whisper. Gibt „Befehl ausführen“ frei. Ohne Werkbank läuft die Aufgabe nur teilweise.")}</div>
          ${(x.requires || []).includes("werkbank") ? html`<textarea rows="2" placeholder=${t("Was geht ohne Werkbank nicht? (z. B. Sprachnachrichten abschreiben)")} .value=${x.requires_note || ""}
            @input=${(e: any) => this.set("requires_note", e.target.value)}></textarea>` : nothing}</div>`)}
      </div>
      ${x.id ? html`<h2>${simple ? t("Bisherige Ergebnisse") : t("Läufe")}</h2><div class="list">
        ${waiting ? html`<div class="item">${icon("wait", 18)}<span class="grow ellipsis">${t("Wartet in der Warteschlange (Platz {n})", { n: waiting })}</span></div>` : nothing}
        ${runs.length ? runs.map((c: any) => html`<div class="item" @click=${() => navigate(`/chat/${c.id}`)}>
        ${store.runs[c.id] || c.status === "running" ? html`<lm-spark size="18"></lm-spark>` : icon(c.status === "error" ? "alert" : "check", 18)}<span class="grow ellipsis">${c.title}</span>
        <span class="hint">${simple ? fmtTime(c.updated) : `${c.usage?.requests || 0} ${t("Anfragen")}`}</span></div>`) : waiting ? nothing : html`<div class="hint">${t("Noch keine Läufe.")}</div>`}</div>
        ${live.last_run?.summary ? html`<h2>${t("Letztes Ergebnis")}</h2><div class="card md">${md(live.last_run.summary)}</div>` : nothing}
        ${!x.shared ? html`<div style="margin-top:24px"><button class="btn danger" @click=${async () => { if (await confirmDialog(t("Aufgabe „{name}“ löschen? Die bisherigen Läufe bleiben als Chats erhalten.", { name: x.name }))) {
          await store.api.ws("task/delete", { task_id: x.id }); navigate("/tasks"); } }}>${icon("trash", 16)} ${t("Aufgabe löschen")}</button></div>` : nothing}` : nothing}
      ${this.dirty && !x.id ? html`<div class="savebar fade-in">
        <button class="btn primary" @click=${this.save}>${icon("check", 16)} ${t("Aufgabe anlegen")}</button></div>` : nothing}
    </div>`;
  }
}

// ---------------------------------------------------------------- skills
@safeElement("lm-skills")
export class Skills extends StoreElement {
  /** In der Plugins-Seite eingebettet: ohne eigene Überschrift. */
  @property({ type: Boolean }) embedded = false;
  static styles = [base, pageCss];
  render() {
    const all = store.data?.skills || [];
    // Skills und Verbindungen sind frei zugeordnet (n:n, ADR-0021): alle Skills in einer Liste, Verbindungen als Chip
    const sk = all;
    const creds: any[] = store.data?.credentials || [];
    const konn: any[] = store.data?.connectors || [];
    const connChip = (s: any) => {
      const cs = connectionsOf(s, creds);
      if (!cs.length) return nothing;
      const names = [...new Set(cs.map((c: any) => konn.find((k: any) => k.id === c.connector_id)?.name || c.name))];
      const label = names.length === 1 ? names[0] : t("{n} Konnektoren", { n: names.length });
      return blockedSkill(s, creds, konn.map((k: any) => k.id))
        ? html`<span class="chip err" title=${t("Keine ihrer Verbindungen ist nutzbar – das Modell sieht diesen Skill nicht.")}>${icon("lock", 13)} ${t("gesperrt")}</span>`
        : html`<span class="chip" title=${cs.map((c: any) => c.name).join(", ")}>${icon("share", 13)} ${label}</span>`;
    };
    // zentrale Skills, die die Person über eine eingerichtete Aufgabe nutzt (nur lesen)
    const zs: any[] = store.data?.used_central_skills || [];
    // „Bei jedem Chat laden“ (ADR-0022): Standard-Skills, die in jedem neuen Chat schon geladen sind
    const auto: string[] = store.data?.settings?.skills_auto || [];
    const setAuto = async (id: string, on: boolean) => {
      const next = on ? [...auto.filter(x => x !== id), id] : auto.filter(x => x !== id);
      try { await store.api.ws("settings/save", { settings: { skills_auto: next } }); await store.load(); }
      catch (e: any) { store.notify(tb(String(e?.message || e))); return false; }
    };
    const item = (s: any) => html`<div class="item" @click=${() => navigate(`/skill/${s.id}`)}>
        ${icon("skill")}<div class="grow"><div class="ellipsis">${s.name}</div><div class="hint clamp2">${s.description}</div></div>
        ${connChip(s)}
        ${(s.credentials || []).length ? html`<span class="chip">${icon("key", 13)} ${s.credentials.length}</span>` : nothing}
        ${s.internal_only ? html`<span class="chip" title=${t("Nur für interne Modelle")}>${icon("lock", 13)} ${t("intern")}</span>` : nothing}
        ${s.enabled === false ? html`<span class="chip">${t("aus")}</span>` : nothing}
        ${checkStateChip(s)}
        <span class="autoload" title=${t("Bei jedem neuen Chat laden: Die ganze Anleitung steht dann von Anfang an im Kontext (kostet bei jeder Anfrage Tokens).")}>
          ${switchEl(auto.includes(s.id), (on) => setAuto(s.id, on), { stop: true, label: t("Bei jedem Chat laden") })}</span></div>`;
    return html`<div class=${this.embedded ? "" : "page"}><div class="row">${this.embedded ? html`<span class="grow"></span>` : html`<h1 class="grow">${t("Skills")}</h1>`}
      <button class="btn primary" @click=${() => navigate("/skill/new")}>${icon("plus", 18)} ${t("Neuer Skill")}</button></div>
      ${isSimple() ? explainer("skills", !sk.length) : html`
      <p class="hint">${t("Skills sind Anleitungen für wiederkehrende Themen. Das Modell sieht Name und Beschreibung und lädt die ganze Anleitung, wenn sie passt. Zugangsdaten gehören nicht in den Skill-Text, sondern unter „Zugänge“ – im Skill verweist du nur darauf.")}</p>
      <p class="hint">${t("Mit dem Schalter rechts ist ein Skill in jedem neuen Chat schon geladen. Im Chat lädst du einen Skill mit „/skill“.")}</p>`}
      <div class="list">${sk.length ? sk.map(item) : html`<div class="hint">${t("Noch keine eigenen Skills.")}</div>`}</div>
      ${zs.length ? html`<h3 class="sub">${icon("shield", 16)} ${t("Zentrale Skills")}</h3>
        <p class="hint">${t("Diese Skills stellt der Admin bereit. Du siehst sie, weil eine deiner geplanten Aufgaben auf ihnen beruht oder weil sie für deine Rolle gelten – ändern kann sie nur der Admin.")}</p>
        <div class="list">${zs.map((s: any) => html`<div class="item" @click=${() => navigate(`/skill/${s.id}/central`)}>
          ${icon("skill")}<div class="grow"><div class="ellipsis">${s.name}</div><div class="hint clamp2">${s.description || (s.tasks.length ? t("Für: {x}", { x: s.tasks.join(", ") }) : "")}</div></div>
          ${(s.roles || []).map((r: string) => html`<span class="chip" title=${t("Gilt für deine Rolle")}>${tb(r)}</span>`)}
          <span class="chip">${icon("lock", 13)} ${t("zentral")}</span></div>`)}</div>` : nothing}</div>`;
  }
}

/** Seite eines Skills oder Zugangs eines Konnektors, die nicht über den Konnektor geöffnet wurde: nur der Weg dorthin. */
function ownedPage(what: string, name: string, credId: string, back: string) {
  const c = (store.data?.credentials || []).find((x: any) => x.id === credId);
  const k = (store.data?.connectors || []).find((x: any) => x.id === c?.connector_id);
  return html`<div class="page"><div class="row"><button class="iconbtn" @click=${() => navigate(back)}>${icon("left")}</button><h1 class="grow">${name}</h1></div>
    <div class="checkbox">${icon("share", 18)}<div>${t("{what} gehört zum Konnektor {name}. Damit Verbindung, Zugang und Skill zusammenbleiben, öffnest und änderst du ihn nur über den Konnektor.", { what, name: `„${k?.name || "?"}“` })}
      <div style="margin-top:8px"><button class="btn primary" @click=${() => navigate("/plugins/connectors")}>${icon("share", 16)} ${t("Zum Konnektor")}</button></div></div></div></div>`;
}

/** Ausgegrauter Eintrag eines Skills oder Zugangs, der zu einem Konnektor gehört (nicht anklickbar, Weg zum Konnektor). */
/** Zeile eines Elements, das einem Konnektor gehört. `inGroup`: steht unter dem Kopf seines Konnektors (conngroupview.ts),
 *  der Name des Konnektors und „Zum Konnektor“ stehen dann schon dort. */
function ownedItem(ic: string, name: string, desc: string, credId: string, inGroup = false) {
  const c = (store.data?.credentials || []).find((x: any) => x.id === credId);
  const k = (store.data?.connectors || []).find((x: any) => x.id === c?.connector_id);
  return html`<div class="item owned" aria-disabled="true" title=${t("Gehört zum Konnektor – bearbeiten unter Konnektoren")}>
    ${icon(ic)}<div class="grow"><div class="ellipsis">${name}</div>${desc ? html`<div class="hint clamp2">${desc}</div>` : nothing}</div>
    ${inGroup ? nothing : html`<span class="chip">${icon("share", 13)} ${k?.name || t("Konnektor (aus)")}${c && k && c.name !== k.name ? ` · ${c.name}` : ""}</span>
    <button class="btn ghost" @click=${(e: Event) => { e.stopPropagation(); navigate("/plugins/connectors"); }}>${t("Zum Konnektor")}</button>`}</div>`;
}

/** Ein zentraler Skill, den die Person über eine Aufgabe nutzt: nur lesen, mit den Aufgaben, die auf ihm beruhen. */
@safeElement("lm-central-skill")
export class CentralSkillPage extends StoreElement {
  @property() skillId = "";
  static styles = [base, pageCss];
  render() {
    const s = (store.data?.used_central_skills || []).find((x: any) => x.id === this.skillId);
    const back = html`<button class="iconbtn" @click=${() => navigate("/plugins/skills")}>${icon("left")}</button>`;
    if (!s) return html`<div class="page"><div class="row">${back}<h1 class="grow">${t("Zentraler Skill")}</h1></div>
      <div class="hint">${t("Diesen Skill siehst du nicht (mehr) – er gehört zu keiner deiner geplanten Aufgaben, oder der Admin hat ihn ausgeschaltet.")}</div></div>`;
    const tasks = (store.data?.tasks || []).filter((x: any) => x.central_skill_id === s.id && !x.shared);
    return html`<div class="page"><div class="row">${back}<h1 class="grow">${s.name}</h1><span class="chip">${icon("lock", 13)} ${t("zentral")}</span></div>
      <div class="banner">${icon("shield")}<div>${s.roles?.length ? t("Diesen Skill gibt der Admin für deine Rolle vor ({roles}). Du kannst ihn ansehen, aber nicht ändern oder ausschalten.", { roles: s.roles.map((r: string) => tb(r)).join(", ") })
        : t("Diesen Skill stellt der Admin für alle bereit. Du kannst ihn ansehen, aber nicht ändern. Was deine Aufgabe genau tun soll, legst du in ihrem Auftrag fest.")}</div></div>
      <div class="form">
        ${s.description ? html`<div class="card"><b>${t("Beschreibung")}</b><div class="hint" style="margin-top:6px;color:var(--lm-text)">${s.description}</div></div>` : nothing}
        ${tasks.length ? html`<div class="card"><b>${t("Deine Aufgaben mit diesem Skill")}</b><div class="list" style="margin-top:8px">${tasks.map((x: any) => html`<div class="item task" @click=${() => navigate(`/task/${x.id}`)}>
          ${icon("task")}<div class="grow"><div class="ellipsis">${x.name}</div><div class="hint">${tb(x.schedule_text)}</div></div>${icon("right", 18)}</div>`)}</div></div>` : nothing}
        <div><b>${t("Anleitung")}</b><div class="preview md" style="margin-top:8px">${md(s.body || "")}</div></div></div></div>`;
  }
}

@safeElement("lm-skill")
export class SkillPage extends StoreElement {
  @property() skillId = "";
  /** Neuer Skill für diese Verbindung (Zugang eines Konnektors): sie ist gleich zugeordnet. */
  @property() connectionId = "";
  @state() private d: any = null;
  @state() private files: any[] = [];
  /** Upload von Skill-Dateien: Fortschritt, Abbrechen und Fehler stehen in der Karte „Dateien“. */
  @state() private upTask: UploadTask | null = null;
  @state() private tab = "edit";
  private async uploadFiles(id: string, e: any) {
    const files: File[] = Array.from(e.target.files || []); e.target.value = "";
    if (!files.length) return;
    const task = new UploadTask(files); this.upTask = task;
    task.listen(() => this.requestUpdate());
    try {
      await store.api.upload("skill", id, files, task); task.finish();
      this.files = await store.api.ws("files", { scope: "skill", owner: id });
    } catch (err: any) { task.finish(err); if (!task.shown) store.notify(err.message); }
  }
  @state() private dirty = false;
  static styles = [base, pageCss, css`.chips { display: flex; flex-wrap: wrap; gap: 6px; }
    .chips button { border: 1px solid var(--lm-line); background: var(--lm-panel); border-radius: 999px; padding: 4px 10px; font-size: 12.5px; cursor: pointer; max-width: 100%; overflow-wrap: anywhere; text-align: left; }
    .chips button.on { background: var(--lm-accent-soft); border-color: transparent; color: var(--lm-accent); }`];
  /** Auto-Save eines vorhandenen Skills (objsave.ts). Geprüft wird er erst 30 s nach der letzten Änderung (Server). */
  private os = new ObjectSaver(this, {
    get: () => this.d, put: (d) => { this.d = d; },
    save: (d, o) => store.api.ws("skill/save", { skill: d, ...o }),
    reload: () => { void store.load().then(() => this.reload()); },
    label: () => this.d?.name || "Skill",
    validate: (d) => (String(d.name || "").trim() ? null : t("Name fehlt")),
  });
  disconnectedCallback() { super.disconnectedCallback(); this.os.dispose(); }
  updated(ch: Map<string, any>) { if (ch.has("skillId")) void this.os.switching().then(() => this.reload()); }
  private async reload() {
    const s = (store.data?.skills || []).find((x: any) => x.id === this.skillId);
    this.d = s ? JSON.parse(JSON.stringify(s)) : { name: "", description: "", body: t("# Anleitung\n\n"), credentials: this.connectionId ? [this.connectionId] : [], enabled: true };
    this.dirty = !s; this.files = s ? await store.api.ws("files", { scope: "skill", owner: s.id }) : [];
  }
  private set(k: string, v: any) {
    if (this.d?.id) { this.os.set(k, v); return; }
    this.d = { ...this.d, [k]: v }; this.dirty = true;
  }
  private async save() {
    try { const r = await store.api.ws("skill/save", { skill: this.d });
      this.dirty = false; store.notify(t("Gespeichert")); await store.load();
      if (this.skillId === "new") navigate(this.connectionId ? "/plugins/connectors" : `/skill/${r.id}`, true); } catch (e: any) { store.notify(e.message); }
  }
  render() {
    const s = this.d; if (!s) return nothing;
    const back = this.connectionId ? "/plugins/connectors" : "/plugins/skills";
    const allCreds: any[] = store.data?.credentials || [];
    const konn: any[] = store.data?.connectors || [];
    const blocked = !!s.id && blockedSkill(s, allCreds, konn.map((k: any) => k.id));
    const simple = isSimple();
    const intern = ext().configured || ext().any_access || s.internal_only ? html`<div class="card">
          <label class="row" style="gap:10px;align-items:flex-start">${switchEl(!!s.internal_only, (on) => this.set("internal_only", on))}<span><b>${icon("lock", 15)} ${t("Nur für interne Modelle")}</b><br><span class="hint">${t("Externe Modelle sehen diesen Skill nicht und können ihn nicht laden. Wird er in einem Chat geladen, nimmt dieser Chat danach kein externes Modell mehr an. Für Anleitungen mit internen Inhalten (Namen, Abläufe, Zahlen).")}</span></span></label></div>` : nothing;
    // Zugänge und Verbindungen von Konnektoren: Wer eine Verbindung anhakt, ordnet den Skill dem Konnektor zu (n:n, ADR-0021)
    const chip = (c: any) => html`<button class=${(s.credentials || []).includes(c.id) ? "on" : ""} title=${c.connector_id ? t("Verbindung eines Konnektors") : ""}
            @click=${() => { const set = new Set(s.credentials || []); set.has(c.id) ? set.delete(c.id) : set.add(c.id); this.set("credentials", [...set]); }}>${c.connector_id ? html`${icon("share", 12)} ` : nothing}${c.name}</button>`;
    const extra = html`${intern}<div class="card"><b>${t("Zugänge, die dieser Skill nutzt")}</b><div class="chips" style="margin-top:8px">
          ${allCreds.map(chip)}
          ${!allCreds.length ? html`<span class="hint">${t("Noch keine Zugänge.")}</span>` : nothing}</div>
          ${allCreds.some((c: any) => c.connector_id) ? html`<div class="hint" style="margin-top:8px">${t("Mit dem Symbol sind Verbindungen von Konnektoren markiert: Wer eine anhakt, ordnet den Skill diesem Konnektor zu. Hat ein Skill Verbindungen, sieht ihn das Modell nur, solange mindestens eine davon nutzbar ist.")}</div>` : nothing}</div>
        ${s.id ? html`<div class="card"><b>${t("Dateien (Skripte, Vorlagen, Referenzen)")}</b>
          ${this.files.map(f => html`<div class="row" style="padding:4px 0"><span class="grow ellipsis" style="font-size:13px">${f.name}</span>
            <button class="iconbtn" title=${t("Ansehen")} @click=${() => openFileViewer("skill", s.id, f.name)}>${icon("eye", 16)}</button>
            <button class="iconbtn" title=${t("Herunterladen")} @click=${async () => { const a = document.createElement("a"); a.href = await store.api.fileUrl("skill", s.id, f.name); a.download = f.name.split("/").pop() || "file"; document.body.appendChild(a); a.click(); a.remove(); }}>${icon("download", 16)}</button>
            <button class="iconbtn" title=${t("Entfernen")} @click=${async () => { if (!(await confirmDialog(t("Datei „{name}“ löschen?", { name: f.name })))) return;
              this.files = await store.api.ws("file/delete", { scope: "skill", owner: s.id, name: f.name }); }}>${icon("trash", 16)}</button></div>`)}
          <lm-upload-status style="margin-top:6px" .task=${this.upTask} @close=${() => (this.upTask = null)}></lm-upload-status>
          ${this.upTask?.running ? nothing : html`<label class="btn" style="margin-top:6px">${icon("upload", 16)} ${t("Hochladen")}<input type="file" multiple hidden @change=${(e: any) => this.uploadFiles(s.id, e)}></label>`}
          <div class="hint" style="margin-top:6px">${t("Skripte werden erst mit der Werkbank ausführbar; bis dahin kann das Modell sie lesen.")}</div></div>` : nothing}`;
    return html`<div class="page">
      <div class="row"><button class="iconbtn" @click=${() => navigate(back)}>${icon("left")}</button><h1 class="grow">${s.id ? s.name : t("Neuer Skill")}</h1>
        ${switchEl(s.enabled !== false, v => this.set("enabled", v), { label: t("Aktiv") })}</div>
      ${checkBanner(s)}
      ${blocked ? html`<div class="checkbox warn" style="margin-bottom:12px">${icon("lock", 18)}<div><b>${t("Keine Verbindung dieses Skills ist nutzbar")}</b> – ${t("der Konnektor ist aus oder gelöscht. Das Modell sieht den Skill, bis eine Verbindung wieder nutzbar ist, nicht.")}</div></div>` : nothing}
      <div class="form">
        <label class="f"><span>${t("Name")}</span><input .value=${s.name} @input=${(e: any) => this.set("name", e.target.value)}></label>
        <label class="f"><span>${simple ? t("Wann soll LLMitMir diese Anleitung benutzen?") : t("Beschreibung – wann soll der Skill benutzt werden?")}</span><textarea rows="3" .value=${s.description}
          @input=${(e: any) => this.set("description", e.target.value)} placeholder=${t("z. B. „Immer verwenden, wenn es um … geht, auch wenn … nicht ausdrücklich genannt wird.“")}></textarea></label>
        ${simple ? html`<label class="f"><span>${t("Anleitung – was soll LLMitMir dabei wissen und beachten?")}</span><textarea rows="14" .value=${s.body}
          placeholder=${t("Schreib es so auf, als würdest du es einem neuen Kollegen erklären.")} @input=${(e: any) => this.set("body", e.target.value)}></textarea>
          <span class="hint">${t("Passwörter gehören nicht hierher, sondern unter „Zugänge“.")}</span></label>
          ${more(extra, s.internal_only ? t("Mehr Optionen: nur intern, Zugänge, Dateien") : t("Mehr Optionen: Zugänge, Dateien"))}` : html`
        <div><div class="row"><b class="grow">${t("Anleitung (Markdown, wie SKILL.md)")}</b><div class="tabs">
          <button class=${this.tab === "edit" ? "on" : ""} @click=${() => (this.tab = "edit")}>${t("Bearbeiten")}</button>
          <button class=${this.tab === "view" ? "on" : ""} @click=${() => (this.tab = "view")}>${t("Vorschau")}</button></div></div>
          ${this.tab === "edit" ? html`<textarea class="code" rows="22" style="margin-top:8px" .value=${s.body} @input=${(e: any) => this.set("body", e.target.value)}></textarea>`
            : html`<div class="preview md" style="margin-top:8px">${md(s.body)}</div>`}
          <div class="hint" style="margin-top:6px">${t("Geheimnisse nie hineinschreiben. Verweise mit {a} auf einen Zugang, z. B. {b}.", { a: "{{cred:Name:feld}}", b: "{{cred:Hof Nextcloud:password}}" })}</div></div>
        ${extra}`}
        ${s.id ? html`<div><button class="btn danger" @click=${async () => { if (await confirmDialog(t("Skill „{name}“ löschen?", { name: s.name }))) {
          try { await store.api.ws("skill/delete", { skill_id: s.id }); navigate(back); } catch (e: any) { store.notify(e.message); } } }}>${icon("trash", 16)} ${t("Skill löschen")}</button></div>` : nothing}
      </div>
      ${this.dirty && !s.id ? html`<div class="savebar fade-in">
        <button class="btn primary" @click=${this.save}>${icon("check", 16)} ${t("Skill anlegen")}</button></div>` : nothing}
    </div>`;
  }
}

// ---------------------------------------------------------------- credentials
/** External uses since the secret last changed (older Zugänge without a change: all uses count). */
const usesSince = (c: any) => (c.ext_uses_since ?? c.ext_uses ?? 0) as number;

/** How often tools used the Zugang at all (every model), with the last time. */
function useChip(c: any) {
  if (!c.uses) return nothing;
  return html`<span class="chip" title=${t(c.last_model ? "Zuletzt {x} mit {m}" : "Zuletzt {x}", { x: fmtTime(c.last_used), m: c.last_model })}>${t("{n}× genutzt", { n: c.uses })}</span>`;
}

function extUseChip(c: any) {
  if (!c.ext_uses && !c.secret_changed) return nothing;
  const since = usesSince(c);
  if (c.secret_changed) return html`<span class="chip ${since ? "warn" : "ok"}" title=${t("Geheimnis geändert {x} · insgesamt {n}× extern genutzt", { x: fmtTime(c.secret_changed), n: c.ext_uses || 0 })}>
    ${since ? t("seit Änderung {n}× extern genutzt", { n: since }) : t("seit Änderung nicht extern genutzt")}</span>`;
  return html`<span class="chip warn" title=${t("Zuletzt {x}", { x: fmtTime(c.ext_last) })}>${t("{n}× extern genutzt", { n: since })}</span>`;
}

/** Ablaufdatum: rot, wenn vorbei, gelb, wenn es in den nächsten 14 Tagen so weit ist. */
function expiryChip(c: any) {
  const e = c.expiry;
  if (!e?.date) return nothing;
  const day = fmtDay(e.date);
  if (e.expired) return html`<span class="chip err" title=${t("Abgelaufen am {d} – bitte erneuern", { d: day })}>${icon("alert", 13)} ${t("abgelaufen")}</span>`;
  if (e.soon) return html`<span class="chip warn" title=${t("Läuft am {d} ab", { d: day })}>${icon("clock", 13)} ${t("läuft am {d} ab", { d: day })}</span>`;
  return html`<span class="chip" title=${t("Gültig bis {d}", { d: day })}>${icon("clock", 13)} ${t("bis {d}", { d: day })}</span>`;
}

/** Letzte Prüfung der Zugangsdaten: grün, wenn sie durchging, rot, wenn nicht. */
/** Ergebnis der Skill-Richtlinien (skillcheck.py) als Chip in der Liste. */
function checkStateChip(s: any) {
  const c = s.check || {};
  if (c.state === "blocked") return html`<span class="chip err" title=${(c.findings || []).map((f: any) => tb(f.reason)).join("; ")}>${icon("lock", 13)} ${t("gesperrt")}</span>`;
  if (c.state === "pending") return html`<span class="chip warn">${icon("hourglass", 13)} ${t("wird geprüft")}</span>`;
  if (c.state === "warn") return html`<span class="chip warn" title=${(c.findings || []).map((f: any) => tb(f.reason)).join("; ")}>${icon("info", 13)} ${t("Hinweis")}</span>`;
  return nothing;
}

/** Befunde der Skill-Richtlinien auf der Seite des Skills. */
function checkBanner(s: any) {
  const c = s?.check || {};
  if (!c.state || c.state === "ok") return nothing;
  const head = c.state === "blocked" ? t("Dieser Skill ist gesperrt – eine Richtlinie des Admins verbietet ihn. Kein Modell sieht ihn, bis du ihn änderst.")
    : c.state === "pending" ? (c.error ? t("Die Prüfung war gerade nicht möglich und wird wiederholt. Bis dahin ist der Skill gesperrt.") : t("Der Skill wird gerade gegen die Richtlinien des Admins geprüft."))
    : t("Hinweis aus den Richtlinien des Admins:");
  return html`<div class="checkbox ${c.state === "blocked" ? "err" : "warn"}" style="margin-bottom:12px">${icon(c.state === "blocked" ? "lock" : "info", 18)}
    <div><b>${head}</b>${(c.findings || []).map((f: any) => html`<div>${tb(f.name)}: ${tb(f.reason)}</div>`)}</div></div>`;
}

/** Art des Zugangs als Chip: fehlt, persönlich (abgeraten), zentral (gesperrt, wenn der Admin es nicht erlaubt). */
function scopeChip(c: any) {
  const pol = store.data?.cred_policy || {};
  if (!c.scope) return html`<span class="chip warn" title=${t("Öffnen und die Art des Zugangs wählen")}>${icon("info", 13)} ${t("Art fehlt")}</span>`;
  if (c.scope === "central") return pol.allow_central
    ? html`<span class="chip warn" title=${tb(pol.scopes?.central)}>${icon("shield", 13)} ${t("zentral")}</span>`
    : html`<span class="chip err" title=${t("Zentrale Systemzugänge hat der Admin nicht erlaubt – gesperrt.")}>${icon("lock", 13)} ${t("zentral, gesperrt")}</span>`;
  if (c.scope === "personal") return html`<span class="chip" title=${tb(pol.scopes?.personal)}>${icon("user", 13)} ${t("persönlich")}</span>`;
  return nothing;
}

function checkChip(c: any) {
  const k = c.check;
  if (!k) return nothing;
  const when = t("Zuletzt geprüft {x}", { x: fmtTime(k.at) });
  if (k.ok) return html`<span class="chip ok" title=${`${when}: ${tb(k.message)}`}>${icon("check", 13)} ${t("geprüft")}</span>`;
  return html`<span class="chip err" title=${`${when}: ${tb(k.message)}`}>${icon("alert", 13)} ${t("Prüfung fehlgeschlagen")}</span>`;
}

/** Klartext zur letzten Prüfung, für die Seite des Zugangs. */
function checkText(c: any) {
  const k = c.check;
  if (!k) return html`${t("Noch nicht geprüft. Die Prüfung meldet sich mit einer harmlosen Leseanfrage an – sie liest nichts, ändert nichts und kostet nichts.")}`;
  return html`${k.ok ? t("Zuletzt geprüft {x}", { x: fmtTime(k.at) }) : t("Zuletzt fehlgeschlagen {x}", { x: fmtTime(k.at) })}: <b>${tb(k.message)}</b>`;
}

function useText(c: any) {
  if (!c.uses) return t("Von Werkzeugen noch nicht genutzt.");
  return html`${t("Von Werkzeugen genutzt:")} <b>${c.uses}×</b>, ${t(c.last_model ? "zuletzt {x} mit {m}" : "zuletzt {x}", { x: fmtTime(c.last_used), m: c.last_model })}.`;
}

function extUseText(c: any) {
  const since = usesSince(c);
  if (c.secret_changed) {
    const before = c.ext_uses_before ?? Math.max(0, (c.ext_uses || 0) - since);
    return html`${t("Passwort bzw. Token zuletzt geändert am {x}.", { x: fmtTime(c.secret_changed) })}
      ${since ? t("Seitdem {n}× von externen Modellen genutzt, zuletzt {x}.", { n: since, x: fmtTime(c.ext_last) }) : t("Seitdem nicht von externen Modellen genutzt.")}
      ${before ? t("Davor {n}× – die alte Form ist durch die Änderung ungültig.", { n: before }) : ""}`;
  }
  return c.ext_uses ? html`${t("Von externen Modellen genutzt:")} <b>${c.ext_uses}×</b>, ${t("zuletzt {x}", { x: fmtTime(c.ext_last) })}. ${t("Das Passwort selbst geht dabei nie hinaus; wer ganz sichergehen will, ändert es beim Dienst und trägt das neue hier ein – dann zählt LLMitMir neu.")}` : t("Noch nie von einem externen Modell genutzt.");
}

@safeElement("lm-credentials")
export class Credentials extends StoreElement {
  /** In der Plugins-Seite eingebettet: ohne eigene Überschrift. */
  @property({ type: Boolean }) embedded = false;
  static styles = [base, pageCss, menuItemStyles, groupCss, css`
    /* Menü ⋯ immer oben rechts in der Kachel, egal wie Name und Chips umbrechen (die Kachel lässt rechts Platz dafür) */
    .item.cred { position: relative; padding-right: 54px; }
    .item.cred > .credmenu { position: absolute; top: 10px; right: 8px; }
    .rn { width: 100%; font: inherit; color: var(--lm-text); background: var(--lm-bg); border: 1.5px solid var(--lm-accent);
      border-radius: 7px; padding: 3px 7px; margin: -4px 0; outline: none; box-sizing: border-box; }`];
  @state() private checking = false;
  /** Konnektor-Gruppen, bei denen „Alle N anzeigen“ gewählt ist (derselbe gemerkte Satz wie auf der Seite Konnektoren). */
  @state() private showAll: ReadonlySet<string> = loadShown();
  /** Id des Zugangs, dessen Name gerade in der Kachel geändert wird. */
  @state() private renaming: string | null = null;
  private startRename(c: any) {
    this.renaming = c.id;
    this.updateComplete.then(() => { const i = this.shadowRoot?.querySelector("input.rn") as HTMLInputElement | null; i?.focus(); i?.select(); });
  }
  private async finishRename(c: any, value: string, save: boolean) {
    if (this.renaming !== c.id) return;   // Enter und der folgende Fokusverlust speichern nur einmal
    this.renaming = null;
    const name = nextName(c.name || "", value);
    if (!save || name === null) return;
    try { await store.api.ws("credential/rename", { credential_id: c.id, name }); await store.load(); store.notify(t("Umbenannt")); }
    catch (e: any) { store.notify(String(e?.message || e)); }
  }
  /** Kopie ohne Passwort und Token; sie öffnet sich gleich, damit die Person die neuen Geheimnisse einträgt. */
  private async duplicate(c: any) {
    try {
      const r = await store.api.ws("credential/duplicate", { credential_id: c.id }); await store.load();
      store.notify(t("Kopie angelegt – Passwort bzw. Token trägst du neu ein."));
      navigate(`/credential/${r.id}`);
    } catch (e: any) { store.notify(String(e?.message || e)); }
  }
  /** Löschen mit Rückfrage; wird der Zugang noch benutzt, nennt sie die Nutzer. */
  private async deleteCred(c: any) {
    const u = credUsers(c.id, store.data?.skills, store.data?.projects, store.data?.tasks);
    const used = userCount(u) ? userLine(u, { skills: t("Skills"), projects: t("Projekte"), tasks: t("Aufgaben") }) : "";
    const q = used ? t("Zugang „{name}“ löschen? Er wird noch verwendet von: {used}. Diese Verweise gehen verloren.", { name: c.name, used })
      : t("Zugang „{name}“ löschen? Das gespeicherte Passwort bzw. der Token geht verloren.", { name: c.name });
    if (!(await confirmDialog(q))) return;
    try { await store.api.ws("credential/delete", { credential_id: c.id }); await store.load(); }
    catch (e: any) { store.notify(String(e?.message || e)); }
  }
  private async checkAll() {
    this.checking = true;
    try { await store.api.ws("credential/check_all"); await store.load(); }
    catch (e: any) { store.notify(e.message); }
    finally { this.checking = false; }
  }
  /** Zugänge eines Konnektors als Gruppe: Kopf, die ersten drei, „Alle N anzeigen“ (conngroups.ts). */
  private connGroup(g: { id: string; connector: any; items: any[] }, types: any) {
    const all = this.showAll.has(g.id);
    const vis = visibleItems(g.items, all, needsAttention);
    const go = html`<button class="btn ghost" @click=${() => navigate("/plugins/connectors")}>${t("Zum Konnektor")}</button>`;
    return html`<div class="cg">
      ${groupHead(g.connector ? connectorIcon(g.connector) : "share", g.connector?.name || t("Konnektor (aus)"), g.items.length, go)}
      <div class="list">${vis.shown.map((c: any) => ownedItem(c.check && !c.check.ok ? "alert" : "key", c.name,
        `${tb(types[c.type]?.label) || c.type}${c.fields?.url ? ` · ${c.fields.url}` : ""}`, c.id, true))}</div>
      ${moreToggle(vis.foldable, g.items.length, all, () => { this.showAll = toggled(this.showAll, g.id); saveShown(this.showAll); })}</div>`;
  }
  render() {
    const allc = store.data?.credentials || [];
    // Zugänge von Konnektor-Verbindungen: ausgegraut, nur über die Seite „Konnektoren“ zu öffnen
    const cs = allc.filter((c: any) => !c.connector_id);
    const kn = allc.filter((c: any) => c.connector_id);
    const types = store.data?.credential_types || {};
    const extShown = !!(ext().configured || ext().any_access || cs.some((c: any) => c.external || c.ext_uses));
    // Skills and projects that point at the Zugang – not a usage counter, that is c.uses
    const refs = (id: string) => [...(store.data?.skills || []).filter((s: any) => (s.credentials || []).includes(id)).map((s: any) => s.name),
      ...(store.data?.projects || []).filter((p: any) => (p.credentials || []).includes(id)).map((p: any) => p.name)];
    const broken = allc.filter((c: any) => c.check && !c.check.ok);
    return html`<div class=${this.embedded ? "" : "page"}><div class="row" style="margin-bottom:14px">${this.embedded ? html`<span class="grow"></span>` : html`<h1 class="grow">${t("Zugänge")}</h1>`}
      ${allc.length ? html`<button class="btn" ?disabled=${this.checking} @click=${this.checkAll}>
        ${icon("shield", 18)} ${this.checking ? t("Prüfe …") : t("Alle prüfen")}</button>` : nothing}
      ${store.data?.cred_policy?.free_credentials !== false ? html`<button class="btn primary" @click=${() => navigate("/credential/new")}>${icon("plus", 18)} ${t("Neuer Zugang")}</button>` : nothing}</div>
      ${store.data?.cred_policy?.free_credentials === false ? html`<div class="hint" style="margin-bottom:12px">${t("Eigene Zugänge ohne Konnektor hat der Admin abgeschaltet – neue Systeme verbindest du unter Konnektoren.")}</div>` : nothing}
      ${broken.length ? html`<div class="checkbox err" style="margin-bottom:14px">${icon("alert", 18)}
        <div><b>${broken.length === 1 ? t("Ein Zugang funktioniert nicht") : t("{n} Zugänge funktionieren nicht", { n: broken.length })}:</b>
        ${broken.map((c: any) => c.name).join(", ")}. ${t("Öffne den Zugang und trag das neue Passwort bzw. den neuen Token ein – sonst schlagen die Aufgaben fehl, die ihn brauchen.")}</div></div>` : nothing}
      ${isSimple() ? explainer("credentials", !cs.length) : html`
      <div class="banner">${icon("lock")}<div>${t("Zugangsdaten liegen getrennt von Skills und Projekten.")} <b>${t("Das Modell sieht nie ein Passwort oder Token")}</b> – ${t("es nennt nur den Namen des Zugangs, und die Werkzeuge setzen die Geheimnisse auf dem Server ein. Ergebnisse werden zusätzlich nach Geheimnissen durchsucht und geschwärzt.")}</div></div>`}
      <div class="list">${cs.length ? cs.map((c: any) => html`<div class="item cred ${c.check && !c.check.ok ? "bad" : ""}" @click=${() => navigate(`/credential/${c.id}`)}>
        ${icon(c.check && !c.check.ok ? "alert" : "key")}<div class="grow">${this.renaming === c.id ? html`<input class="rn" .value=${c.name || ""} maxlength="80" aria-label=${t("Umbenennen")}
            @click=${(e: Event) => e.stopPropagation()}
            @keydown=${(e: KeyboardEvent) => { e.stopPropagation();
              if (e.key === "Enter") this.finishRename(c, (e.target as HTMLInputElement).value, true);
              else if (e.key === "Escape") { e.preventDefault(); this.finishRename(c, "", false); } }}
            @blur=${(e: Event) => this.finishRename(c, (e.target as HTMLInputElement).value, true)}>` : html`<div class="ellipsis">${c.name}</div>`}<div class="hint ellipsis">${tb(types[c.type]?.label) || c.type}${c.fields?.url ? ` · ${c.fields.url}` : ""}${c.fields?.username ? ` · ${c.fields.username}` : ""}</div>
        ${c.check && !c.check.ok ? html`<div class="cred-err">${tb(c.check.message)}</div>` : nothing}</div>
        <div class="tags">
        ${checkChip(c)}
        ${c.connector_id ? html`<span class="chip" title=${t("Verbunden über einen Konnektor")}>${icon("share", 13)} ${(store.data?.connectors || []).find((k: any) => k.id === c.connector_id)?.name || t("Konnektor (aus)")}</span>` : scopeChip(c)}
        ${extShown ? (c.external ? html`<span class="chip warn" title=${t("Für externe Modelle freigegeben")}>${icon("external", 13)} ${t("extern frei")}</span>`
          : html`<span class="chip" title=${t("Für externe Modelle gesperrt")}>${icon("lock", 13)} ${t("extern gesperrt")}</span>`) : nothing}
        ${useChip(c)}
        ${extUseChip(c)}
        ${expiryChip(c)}
        ${refs(c.id).length ? html`<span class="chip" title=${t("Wird verwendet von: {x}", { x: refs(c.id).join(", ") })}>${t("{n}× verknüpft", { n: refs(c.id).length })}</span>` : nothing}</div>
        <lm-menu class="credmenu" direction="down" align="right" @click=${(e: Event) => e.stopPropagation()}><button slot="trigger" class="iconbtn" title=${t("Mehr")} aria-label=${t("Mehr")}>${icon("dots", 18)}</button>
          <button class="mi" data-close @click=${() => this.startRename(c)}>${icon("edit", 18)} ${t("Umbenennen")}</button>
          ${store.data?.cred_policy?.free_credentials !== false ? html`<button class="mi" data-close @click=${() => this.duplicate(c)}>${icon("copy", 18)} ${t("Duplizieren")}</button>` : nothing}
          <div class="msep"></div>
          <button class="mi" style="color:var(--lm-err)" data-close @click=${() => this.deleteCred(c)}>${icon("trash", 18)} ${t("Löschen")}</button>
        </lm-menu></div>`) : html`<div class="hint">${t("Noch keine eigenen Zugänge.")}</div>`}</div>
      ${kn.length ? html`<h3 class="sub">${icon("share", 16)} ${t("Zugänge von Konnektoren")}</h3>
        <p class="hint">${t("Diese Zugänge sind beim Verbinden eines Konnektors entstanden. Du änderst oder trennst sie über den Konnektor – sonst funktioniert er nicht mehr.")}</p>
        ${groupConnections(kn, store.data?.connectors || []).map(g => this.connGroup(g, types))}` : nothing}</div>`;
  }
}

@safeElement("lm-credential")
export class CredentialPage extends StoreElement {
  @property() credId = "";
  /** Über die Seite „Konnektoren“ geöffnet: nur dann lässt sich der Zugang einer Verbindung bearbeiten. */
  @property({ type: Boolean }) viaConnector = false;
  @state() private d: any = null;
  @state() private shown = new Set<string>();
  @state() private revealed: any = null;
  @state() private dirty = false;
  @state() private checking = false;
  @state() private newField = "";
  static styles = [base, pageCss, css`.fieldrow { display: flex; gap: 6px; align-items: center; } .fieldrow input { flex: 1; font-family: var(--lm-mono); font-size: 13.5px; } .svcgrid { display: grid; grid-template-columns: max-content minmax(0, 220px); gap: 8px 16px; align-items: center; }`];
  /** Auto-Save eines vorhandenen Zugangs (objsave.ts). Passwörter und Tokens erst mit „Übernehmen“ (secretDraft). */
  private os = new ObjectSaver(this, {
    get: () => this.d, put: (d) => { this.d = d; },
    save: async (d, o) => {
      const prevAt = (store.data?.credentials || []).find((x: any) => x.id === d.id)?.check?.at;
      const r = await store.api.ws("credential/save", { credential: d, ...o, ...(d.connector_id ? { via_connector: true } : {}) });
      // Nach „Übernehmen“ (und der Rückfrage) eines Passworts oder Tokens: Ergebnis der neuen Prüfung als Popup – nur wenn der
      // Server wirklich neu prüft (Antwort ohne „check“), nicht bei jedem Auto-Save von Name oder Notiz
      if (this.checkAfterSave) { this.checkAfterSave = false; if (r?.type !== "other" && !r?.check) void showCheckResult(r.id, r.name, prevAt); }
      return r;
    },
    reload: () => { void store.load().then(() => this.reload()); },
    label: () => this.d?.name || t("Zugang"),
    validate: (d) => (!d.scope && !d.connector_id ? t("Bitte die Art des Zugangs wählen.") : null),
  });
  /** Getippte, noch nicht übernommene Geheimnisse eines vorhandenen Zugangs. */
  @state() private secretDraft: Record<string, string> = {};
  /** Das nächste erfolgreiche Speichern kam von „Übernehmen“: danach das Prüf-Popup zeigen. */
  private checkAfterSave = false;
  /** Getipptes Passwort oder Token ohne „Übernehmen“: das Popup fragt vor dem Schließen nach (secretfield.ts). */
  get unsavedChanges() { return Object.values(this.secretDraft).some(v => !!v); }
  disconnectedCallback() { super.disconnectedCallback(); this.os.dispose(); }
  updated(ch: Map<string, any>) {
    if (ch.has("credId")) void this.os.switching().then(() => this.reload());
    else if (!this.unsavedChanges && !this.os.saver.dirtyKeys.length && genehmigtInzwischen("zugang", this.d)) this.reload();
  }
  private reload() {
    const c = (store.data?.credentials || []).find((x: any) => x.id === this.credId);
    this.d = c ? JSON.parse(JSON.stringify(c)) : { name: "", type: "webdav", fields: {}, notes: "" };
    this.revealed = null; this.shown = new Set(); this.dirty = !c; this.secretDraft = {}; this.checkAfterSave = false;
  }
  /** Neuer Stand: ein vorhandener Zugang speichert automatisch, ein neuer erst mit „Zugang anlegen“. */
  private edit(next: any, now = false) { if (this.d?.id) this.os.change(next, now); else { this.d = next; this.dirty = true; } }
  private set(k: string, v: any) { this.edit({ ...this.d, [k]: v }); }
  private setField(k: string, v: string) { this.edit({ ...this.d, fields: { ...this.d.fields, [k]: v } }); }
  /** Geheimnis übernehmen: jetzt speichern (der Server fragt nach). */
  private applySecret(k: string) {
    const v = this.secretDraft[k]; if (!v) return;
    const { [k]: _done, ...rest } = this.secretDraft; this.secretDraft = rest;
    this.checkAfterSave = true;
    this.edit({ ...this.d, fields: { ...this.d.fields, [k]: v } }, true);
  }
  private async reveal(k: string) {
    if (!this.revealed && this.d.id) this.revealed = await store.api.ws("credential/reveal", { credential_id: this.d.id });
    const s = new Set(this.shown); s.has(k) ? s.delete(k) : s.add(k); this.shown = s;
    if (this.revealed && this.d.fields[k] === "•••") this.d = { ...this.d, fields: { ...this.d.fields, [k]: this.revealed.fields[k] } };
  }
  private async save() {
    if (!this.d.scope && !this.d.connector_id) { store.notify(t("Bitte die Art des Zugangs wählen.")); return; }
    // Ein neuer Zugang ohne Adresse oder Token lässt sich nicht prüfen: gar nicht erst anlegen
    const miss = this.d.id || this.d.connector_id ? "" : ((store.data?.credential_types || {})[this.d.type]?.required || []).find((k: string) => !String(this.d.fields?.[k] ?? "").trim());
    if (miss) { store.notify(t("Bitte „{f}“ ausfüllen.", { f: this.fieldLabel(miss) })); return; }
    const prevAt = (store.data?.credentials || []).find((x: any) => x.id === this.d.id)?.check?.at;
    try { const r = await store.api.ws("credential/save", { credential: this.d, ...(this.d.connector_id ? { via_connector: true } : {}) }); this.dirty = false; store.notify(t("Gespeichert")); await store.load();
      const isNew = this.credId === "new";
      if (isNew) navigate(`/credential/${r.id}`, true); else this.reload();
      // Das Fenster nur, wenn der Server den Zugang neu prüft (neu oder Adresse/Anmeldung geändert, dann fehlt das alte Ergebnis) – nicht bei Notiz oder Name
      if (r.type !== "other" && (isNew || !r.check)) {
        const level = await showCheckResult(r.id, r.name, prevAt);  // Ergebnis der Prüfung als Popup, sobald es da ist
        // Neuer Zugang, der funktioniert: nach „Schließen“ zurück in die Übersicht. Bei einem Fehler bleibt die Seite offen.
        if (isNew && (level === "ok" || level === "warn") && this.credId === r.id) navigate("/plugins/credentials");
      } else if (isNew) navigate("/plugins/credentials"); } catch (e: any) { store.notify(e.message); }
  }
  /** Beschriftung eines Felds wie im Formular (Typ-Beschriftung, sonst Standard). */
  private fieldLabel(k: string): string {
    const own = (store.data?.credential_types || {})[this.d?.type]?.labels?.[k];
    return own ? tb(String(own)) : ({ url: "URL", username: t("Benutzername"), password: t("Passwort"), token: "Token", key: t("Schlüssel"), imap_host: t("IMAP-Server") } as Record<string, string>)[k] || k;
  }
  private async check() {
    const { id, name } = this.d || {};
    if (!id) return;
    this.checking = true;
    // Die Prüfung kann lange dauern: Ist inzwischen ein anderer Zugang offen, gehört das Ergebnis trotzdem zu diesem
    try { const r = await store.api.ws("credential/check", { credential_id: id });
      if (this.d?.id === id) this.d = { ...this.d, check: r };
      await store.load();
      void showCheckResult(id, name, null, r); }  // statt einer Meldung, die man leicht übersieht
    catch (e: any) { store.notify(e.message); }
    finally { this.checking = false; }
  }
  /** Datenklasse (KI-Strategie P0.3): beim eigenen Zugang wählbar, beim Zugang eines Konnektors von dort geerbt. */
  private klasseCard(c: any) {
    if (c.connector_id) {
      const k = c.datenklasse_wirksam;
      return html`<div class="card"><b>${icon("shield", 16)} ${t("Datenklasse")}</b>
        <div class="row" style="gap:6px;margin-top:8px;flex-wrap:wrap"><span class="chip ${klasseChip(k)}">${klasseLabel(k)}</span>
          ${c.personenbezogen_wirksam ? html`<span class="chip">${t("personenbezogen")}</span>` : nothing}
          ${c.datenklasse_gesetzt === false ? html`<span class="hint">(${t("nicht festgelegt, gilt als {k}", { k: klasseLabel(k) })})</span>` : nothing}</div>
        <div class="hint" style="margin-top:6px">${t("Vom Konnektor geerbt – nur der Admin ändert sie dort.")}</div></div>`;
    }
    return html`<div class="card"><b>${icon("shield", 16)} ${t("Datenklasse")}</b>
      <div class="form" style="margin-top:8px;gap:8px">
        <label class="f"><span>${t("Wie schützenswert sind die Daten hinter diesem Zugang?")}</span>${klasseWahl("zugang", c, (v) => this.set("datenklasse", v || null), "")}</label>
        ${antragStand("zugang", c)}
        <label class="row hint" style="gap:10px">${pbSwitch(!!c.personenbezogen, (on) => this.set("personenbezogen", on))} ${t("Enthält personenbezogene Daten")}</label>
        <div class="hint">${klassenHinweis()}</div></div></div>`;
  }
  private scopeSection(c: any) {
    const pol = store.data?.cred_policy || {};
    const labels: Record<string, string> = pol.scopes || {};
    const desc: Record<string, string> = {
      dedicated: t("Empfohlen: ein Zugang nur für LLMitMir, der im Zielsystem in deinem Namen und mit möglichst wenigen Rechten läuft – z. B. ein App-Passwort oder ein eigener Token. Er lässt sich einzeln widerrufen."),
      personal: t("Deine eigenen Anmeldedaten im Zielsystem. Abgeraten: Das Modell könnte dann alles, was du kannst. Nur, wenn das System keine eigenen Zugänge kennt."),
      central: pol.allow_central ? t("Ein Systemzugang, der nicht an dich gebunden ist und oft weitreichende Rechte hat – nur im Notfall.")
        : t("Hat der Admin nicht erlaubt. Zentrale Zugänge sind gesperrt – kein Modell sieht oder nutzt sie."),
    };
    const locked = c.scope === "central" && !pol.allow_central;
    return html`<div class="f"><span>${t("Art des Zugangs")} ${c.scope ? nothing : html`<span class="chip warn">${t("bitte wählen")}</span>`}</span>
      <div class="checkbox" style="margin-bottom:8px">${icon("info", 18)}<div>${md(tb(pol.hint))}<div class="hint" style="margin-top:4px">${tb(pol.tips?.[c.type])}</div></div></div>
      ${Object.keys(labels).map(k => html`<label class="opt ${c.scope === k ? "on" : ""}" style="display:flex;gap:10px;align-items:flex-start;padding:10px;border:1px solid var(--lm-line);border-radius:12px;margin-bottom:6px;cursor:pointer;${k === "central" && !pol.allow_central && c.scope !== "central" ? "opacity:.55;cursor:not-allowed" : ""}">
        <input type="radio" name="scope" style="width:auto;margin-top:3px" .checked=${c.scope === k} ?disabled=${k === "central" && !pol.allow_central && c.scope !== "central"}
          @change=${() => this.set("scope", k)}><div><b>${tb(labels[k])}</b><div class="hint">${desc[k]}</div></div></label>`)}
      ${locked ? html`<div class="checkbox err">${icon("lock", 18)}<div>${t("Dieser zentrale Zugang ist gesperrt, weil der Admin zentrale Systemzugänge nicht erlaubt.")}</div></div>` : nothing}</div>`;
  }
  render() {
    const c = this.d; if (!c) return nothing;
    if (c.connector_id && !this.viaConnector) return ownedPage(t("Zugang"), c.name, c.id, "/plugins/credentials");
    const back = c.connector_id ? "/plugins/connectors" : "/plugins/credentials";
    const types = store.data?.credential_types || {};
    const ty = types[c.type] || { fields: [], secret: [] };
    const secret = new Set([...(ty.secret || []), ...(c.secret_fields || [])]);
    // GWDG-Exchange: Dienste (Postfach, Kalender, Kontakte) wählen; deren Adressen erzeugt der Server beim Speichern
    const svcDefs: Record<string, string> = ty.services || {};
    const svc: string[] = c.services ?? ty.default_services ?? [];
    const svcFields: Record<string, string[]> = ty.service_fields || {};
    // automatisch erzeugte Felder und Adressen früherer Versionen zeigt das Formular nicht als „weiteres Feld“
    const auto = new Set([...Object.values(svcFields).flat(), ...(ty.obsolete || [])]);
    // Adressen, die LLMitMir selbst setzt (GWDG), stehen im Hinweis statt als Feld im Formular
    const hidden = new Set<string>(ty.hidden || []);
    // Konnektor-Zugang: die festen Felder des Admins sind nicht änderbar, nicht verwendete Felder erscheinen nicht
    const kn = c.connector_id ? (store.data?.connectors || []).find((k: any) => k.id === c.connector_id) : null;
    const unused = new Set<string>(kn?.disabled || []);
    const own = [...ty.fields, ...Object.entries(svcFields).filter(([k]) => svc.includes(k)).flatMap(([, v]) => v)]
      .filter(k => !hidden.has(k) && !unused.has(k));
    const keys = [...own, ...Object.keys(c.fields || {}).filter(k => !own.includes(k) && !auto.has(k) && !unused.has(k))];
    const readonly = new Set<string>([...(ty.readonly || []), ...Object.keys(kn?.fixed || {})]);
    const labels: Record<string, string> = { url: "URL", username: t("Benutzername"), password: t("Passwort"), token: "Token", share_token: t("Freigabe-Token"),
      header: t("Header-Name"), key: t("Schlüssel"), chat_ids: t("Chat-IDs"), imap_host: t("IMAP-Server"), smtp_host: t("SMTP-Server"),
      ...Object.fromEntries(Object.entries(ty.labels || {}).map(([k, v]) => [k, tb(String(v))])), ...(kn?.labels || {}) };
    const placeholders: Record<string, string> = Object.fromEntries(Object.entries(ty.placeholders || {}).map(([k, v]) => [k, tb(String(v))]));
    return html`<div class="page">
      <div class="row"><button class="iconbtn" @click=${() => navigate(back)}>${icon("left")}</button><h1 class="grow">${c.id ? c.name : t("Neuer Zugang")}</h1></div>
      <div class="form">
        <div class="two"><label class="f"><span>${t("Name")}</span><input .value=${c.name} placeholder=${t("z. B. Hof Nextcloud")} @input=${(e: any) => this.set("name", e.target.value)}></label>
          <label class="f"><span>${t("Typ")}</span><select ?disabled=${!!c.connector_id} @change=${(e: any) => {
            const nt = types[e.target.value] || {};
            this.edit({ ...this.d, type: e.target.value, services: nt.services ? (this.d.services ?? nt.default_services ?? []) : undefined,
              name: this.d.name || (e.target.value === "gwdg" ? "GWDG-Exchange" : e.target.value === "ews" ? "Exchange" : "") }); }}>
            ${Object.entries(types).filter(([k]) => k !== "matrix" || c.type === "matrix")  // Matrix nur über den Konnektor (matrix.ts)
              .map(([k, v]: any) => html`<option value=${k} ?selected=${c.type === k}>${tb(v.label)}</option>`)}</select></label></div>
        ${c.connector_id ? html`<div class="checkbox">${icon("share", 18)}<div>${t("Verbunden über den Konnektor „{name}“. Adresse und Einstellungen legt der Admin fest; Anmeldedaten und Rechte änderst du auf der Seite des Konnektors.", { name: (store.data?.connectors || []).find((k: any) => k.id === c.connector_id)?.name || "?" })}</div></div>`
          : html`${ty.hint ? html`<div class="hint">${tb(ty.hint)}</div>` : nothing}${this.scopeSection(c)}`}
        ${Object.keys(svcDefs).length ? html`<div class="f"><span>${t("Verwenden für")}</span>
          <div class="svcgrid">${Object.entries(svcDefs).map(([k, l]) => html`<label class="row" style="gap:6px;white-space:nowrap">
            <input type="checkbox" style="width:auto" .checked=${svc.includes(k)} @change=${(e: any) => this.set("services",
              Object.keys(svcDefs).filter(x => x === k ? e.target.checked : svc.includes(x)))}> ${tb(String(l))}</label>
            <select ?disabled=${!svc.includes(k)} title=${t("Was LLMitMir mit diesem Dienst darf")}
              @change=${(e: any) => this.set("access", { ...(c.access || {}), [k]: e.target.value })}>
              <option value="read" ?selected=${(c.access?.[k] || "read") === "read"}>${t("nur lesen")}</option>
              <option value="write" ?selected=${c.access?.[k] === "write"}>${t("lesen und schreiben")}</option></select>`)}</div>
          <span class="hint">${t("„Nur lesen“ gilt wirklich: Die KI bekommt das Passwort nie und kann dann weder Mails senden, verschieben oder löschen noch Termine oder Kontakte anlegen, ändern oder löschen.")}</span>
          ${svc.length ? nothing : html`<span class="hint" style="color:var(--lm-err)">${t("Wähl mindestens einen Dienst aus.")}</span>`}</div>`
          : c.type !== "other" ? html`<label class="f"><span>${t("Was LLMitMir damit darf")}</span>
            <select @change=${(e: any) => this.set("readonly", e.target.value === "read")}>
              <option value="write" ?selected=${!c.readonly}>${t("lesen und schreiben")}</option>
              <option value="read" ?selected=${!!c.readonly}>${t("nur lesen")}</option></select>
            <span class="hint">${t("„Nur lesen“: schreibende Aufrufe mit diesem Zugang (Anlegen, Ändern, Löschen, Senden) und Werkbank-Befehle damit lehnt LLMitMir ab.")}</span></label>` : nothing}
        ${keys.map(k => html`<label class="f"><span>${labels[k] || k}${secret.has(k) ? html` <span class="chip">${icon("lock", 12)} ${t("geheim")}</span>` : nothing}</span>
          <div class="fieldrow"><input type=${secret.has(k) && !this.shown.has(k) ? "password" : "text"} autocomplete="off"
            .value=${c.id && secret.has(k) && k in this.secretDraft ? this.secretDraft[k] : c.fields?.[k] ?? ""}
            placeholder=${placeholders[k] || (readonly.has(k) ? t("Wird beim Speichern automatisch ergänzt") : "")} ?readonly=${readonly.has(k)}
            @focus=${(e: any) => { if (e.target.value === "•••") { e.target.value = ""; } }}
            @input=${(e: any) => { if (c.id && secret.has(k)) this.secretDraft = { ...this.secretDraft, [k]: e.target.value }; else this.setField(k, e.target.value); }}
            @keydown=${(e: KeyboardEvent) => { if (e.key === "Enter" && c.id && secret.has(k)) { e.preventDefault(); this.applySecret(k); } }}>
            ${c.id && secret.has(k) && this.secretDraft[k] ? html`<button class="btn primary" @mousedown=${(e: Event) => e.preventDefault()} @click=${() => this.applySecret(k)}>${t("Übernehmen")}</button>` : nothing}
            ${secret.has(k) ? html`<button class="iconbtn" title=${this.shown.has(k) ? t("Verbergen") : t("Anzeigen")} @click=${() => this.reveal(k)}>${icon(this.shown.has(k) ? "eyeOff" : "eye", 18)}</button>` : nothing}
            ${c.id && c.fields?.[k] ? html`<button class="iconbtn" title=${t("Kopieren")} @click=${async () => {
              const v = secret.has(k) ? (this.revealed || await store.api.ws("credential/reveal", { credential_id: c.id })).fields[k] : c.fields[k]; copyText(v); }}>${icon("copy", 18)}</button>` : nothing}
            ${!own.includes(k) ? html`<button class="iconbtn" title=${t("Feld entfernen")} @click=${() => { const f = { ...c.fields }; delete f[k];
              this.edit({ ...c, fields: f, remove_fields: [...(c.remove_fields || []), k] }); }}>${icon("trash", 18)}</button>` : nothing}</div></label>`)}
        ${(isSimple() ? (x: unknown) => more(x, t("Weiteres Feld hinzufügen")) : (x: unknown) => x)(html`<div class="row"><input placeholder=${t("Weiteres Feld (Name)")} .value=${this.newField} @input=${(e: any) => (this.newField = e.target.value)}>
          <button class="btn" @click=${() => { if (this.newField.trim()) { this.setField(this.newField.trim().replace(/\W+/g, "_"), ""); this.newField = ""; } }}>${icon("plus", 16)} ${t("Feld")}</button>
          <label class="row hint" style="white-space:nowrap"><input type="checkbox" style="width:auto" @change=${(e: any) => {
            if (!this.newField.trim()) return; const n = this.newField.trim().replace(/\W+/g, "_"); this.set("secret_fields", e.target.checked ? [...(c.secret_fields || []), n] : (c.secret_fields || []).filter((x: string) => x !== n)); }}> ${t("geheim")}</label></div>`)}
        ${c.type === "gwdg" ? nothing : html`<label class="f"><span>${icon("shield", 13)} ${t("Erlaubte Server")}</span>
          <input placeholder="api.example.org, *.example.org" .value=${(c.hosts || []).join(", ")}
            @change=${(e: any) => this.set("hosts", e.target.value.split(/[\s,;]+/).map((x: string) => x.trim()).filter(Boolean))}>
          <span class="hint">${(c.auto_hosts || []).length ? t("Automatisch aus den Adressen des Zugangs: {hosts}.", { hosts: c.auto_hosts.join(", ") }) + " " : ""}${t("Weitere Server, an die dieser Zugang ohne Rückfrage gehen darf – getrennt durch Komma, auch *.example.org. Für jeden anderen Server fragt LLMitMir vorher nach, geplante Aufgaben lehnen ab.")}</span></label>`}
        ${c.id && c.type === "bearer" && !c.connector_id && !isSimple() ?  /* nur bei vorhandenen Zugängen; neue wählen den Typ „GitLab“ */ html`<label class="row" style="gap:10px;align-items:flex-start"><input type="checkbox" style="width:auto;margin-top:3px" .checked=${!!c.gitlab}
            @change=${(e: any) => this.set("gitlab", e.target.checked)}><span><b>${t("GitLab-Token")}</b><br><span class="hint">${t("Die Prüfung liest bei GitLab Gültigkeit, Ablaufdatum und Rechte des Tokens aus und übernimmt das Ablaufdatum als „Gültig bis“. Tokens mit dem Vorsatz glpat- oder einem Servernamen mit „gitlab“ erkennt LLMitMir auch ohne Haken; die Adresse deiner GitLab-Instanz steht im Feld URL.")}</span></span></label>` : nothing}
        ${c.type === "gitlab" && !c.connector_id ? (() => { const iso = (store.data?.credentials || []).find((x: any) => x.id === c.id)?.valid_until;
          return html`<label class="f"><span>${t("Gültig bis")}</span><span class="hint">${iso ? t("{d} – aus GitLab gelesen.", { d: fmtDay(iso) })
            : t("Wird nach dem Speichern aus GitLab gelesen.")}</span></label>`; })()
        : html`<label class="f"><span>${t("Gültig bis")} <span class="hint">(${t("optional")})</span></span>
          <input type="date" .value=${c.valid_until || ""} @input=${(e: any) => this.set("valid_until", e.target.value)}>
          <span class="hint">${t("Viele Tokens laufen ab. LLMitMir warnt zwei Wochen vorher in der Liste und nennt den Grund, wenn ein Werkzeug deshalb scheitert.")}</span></label>`}
        <label class="f"><span>${t("Notiz")}</span><textarea rows="3" placeholder=${t("Wofür, wo erneuern …")} .value=${c.notes || ""} @input=${(e: any) => this.set("notes", e.target.value)}></textarea></label>
        ${c.id ? html`<div class="card"><b>${icon("shield", 16)} ${t("Funktionieren die Zugangsdaten?")}</b>
          <div class="checkbox ${c.check ? (c.check.ok ? "ok" : "err") : ""}" style="margin-top:8px">
            ${icon(c.check && !c.check.ok ? "alert" : c.check ? "check" : "info", 18)}<div>${checkText(c)}</div></div>
          <div class="row" style="margin-top:10px"><button class="btn" ?disabled=${this.checking} @click=${this.check}>
            ${icon("shield", 16)} ${this.checking ? t("Prüfe …") : t("Jetzt prüfen")}</button>
            <span class="hint">${t("Meldet sich mit einer Leseanfrage an, ändert nichts.")}</span></div></div>` : nothing}
        ${c.id ? html`<div class="hint">${useText(c)}</div>` : nothing}
        ${this.klasseCard(c)}
        ${ext().configured || ext().any_access || c.external || c.ext_uses ? html`<div class="card"><b>${icon("external", 16)} ${t("Externe Modelle")}</b>
          <div class="form" style="margin-top:8px;gap:8px">
            <label class="row" style="gap:10px;align-items:flex-start"><input type="radio" name="extcred" style="width:auto;margin-top:3px" .checked=${!c.external}
              @change=${() => this.set("external", false)}><span><b>${t("Gesperrt")}</b> (${t("Standard")})<br><span class="hint">${t("Externe Modelle (Claude bei Microsoft Azure oder Anthropic und Modelle, die der Hauptanbieter als extern kennzeichnet) sehen diesen Zugang gar nicht, können ihn nicht nutzen, und frühere Ergebnisse aus ihm werden aus dem Verlauf entfernt.")}
              ${ext().lock_chats !== false ? t("Ein Chat, in dem er benutzt wurde, nimmt danach gar kein externes Modell mehr an.") : ""}</span></span></label>
            <label class="row" style="gap:10px;align-items:flex-start"><input type="radio" name="extcred" style="width:auto;margin-top:3px" .checked=${!!c.external}
              @change=${() => this.set("external", true)}><span><b>${t("Freigegeben")}</b><br><span class="hint">${t("Externe Modelle dürfen ihn nutzen; was sie damit abrufen (z. B. Dateien, Termine), geht an den externen Anbieter. Das Passwort selbst bekommt nie ein Modell zu sehen. Nur für Zugänge ohne sensible Inhalte.")}</span></span></label>
            <div class="hint">${extUseText(c)}</div>
          </div></div>` : nothing}
        ${isSimple() ? html`<div class="hint">${icon("lock", 15)} ${t("Deine Passwörter sieht die KI nie – LLMitMir setzt sie erst beim Zugriff im Hintergrund ein.")}</div>` : nothing}
        ${c.id && !isSimple() ? html`<div class="card hint">${t("Im Skill oder Auftrag verweisen:")} <code>{{cred:${c.name}:${ty.secret?.[0] || "feld"}}}</code> – ${t("oder in Werkzeugen")} <code>zugang: "${c.name}"</code>.</div>` : nothing}  <!-- i18n-ok -->
        ${c.id && !c.connector_id ? html`<div><button class="btn danger" @click=${async () => { if (await confirmDialog(t("Zugang „{name}“ löschen? Skills und Projekte verlieren den Verweis.", { name: c.name }))) {
          await store.api.ws("credential/delete", { credential_id: c.id }); navigate(back); } }}>${icon("trash", 16)} ${t("Zugang löschen")}</button></div>` : nothing}
      </div>
      ${this.dirty && !c.id ? html`<div class="savebar fade-in">
        <button class="btn primary" @click=${this.save}>${icon("check", 16)} ${t("Zugang anlegen")}</button></div>` : nothing}
    </div>`;
  }
}

export { fmtDuration };

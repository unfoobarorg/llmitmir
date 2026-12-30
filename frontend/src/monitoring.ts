// Admin → Monitoring: Zugriffsprotokoll und Agenten-Verzeichnis (nur Metadaten, nur für Admins).
import { css, html, nothing } from "lit";
import { property, state } from "lit/decorators.js";
import { StoreElement, base, icon, fmtTime, safeElement } from "./ui";
import { store, navigate } from "./api";
import { switchCss, switchEl } from "./switch";
import { t, tb } from "./i18n";
import { engineHealth } from "./websearchui";
import { AGENT_KINDS, MODEL_CLASSES, RANGES, agentLabel, credsText, outcomeText, shortId, targetText, toCsv } from "./auditview";

const styles = css`:host { display: block; height: 100%; overflow-y: auto; }
  :host([embedded]) { height: auto; overflow: visible; } .embedded { padding: 0; max-width: none; } .embedded h2 { font-size: 15px; margin: 26px 0 10px; font-weight: 600; }
  section { margin-bottom: 22px; } section > h2 { display: flex; gap: 8px; align-items: center; }
  .tabs { display: flex; gap: 4px; margin: 6px 0 14px; } .tabs button { border: 0; background: none; padding: 7px 12px; border-radius: 9px; cursor: pointer; color: var(--lm-muted); font-size: 14px; }
  .tabs button.on { background: var(--lm-hover); color: var(--lm-text); font-weight: 560; }
  .filters { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 12px; }
  .filters select, .filters input[type=text] { width: auto; padding: 6px 8px; font-size: 13.5px; }
  .filters label.cb { display: inline-flex; gap: 6px; align-items: center; font-size: 13.5px; } .filters label.cb input { width: auto; }
  .tiles { display: grid; grid-template-columns: repeat(auto-fill, minmax(120px, 1fr)); gap: 8px; margin-bottom: 14px; }
  .tile { border: 1px solid var(--lm-line); border-radius: 12px; padding: 10px 12px; background: var(--lm-panel); }
  .tile b { display: block; font-size: 20px; font-variant-numeric: tabular-nums; } .tile span { font-size: 12px; color: var(--lm-muted); }
  .tw { overflow-x: auto; }
  table { width: 100%; border-collapse: collapse; font-size: 13px; } td, th { padding: 7px 6px; border-bottom: 1px solid var(--lm-line); text-align: left; vertical-align: top; }
  th { font-weight: 600; color: var(--lm-muted); font-size: 12px; white-space: nowrap; }
  td.nw { white-space: nowrap; } td.num { text-align: right; font-variant-numeric: tabular-nums; }
  .agent { display: inline-flex; gap: 6px; align-items: center; cursor: pointer; color: var(--lm-accent); }
  .agent:hover { text-decoration: underline; }
  .id { font-family: var(--lm-mono); font-size: 11.5px; color: var(--lm-muted); }
  .denied { color: var(--lm-err); } .error { color: var(--lm-warn, #b7791f); }
  .ext { color: var(--lm-accent); }
  .tgt { font-family: var(--lm-mono); font-size: 12px; word-break: break-all; }`;

@safeElement("lm-monitoring")
export class MonitoringPage extends StoreElement {
  /** In den Admin-Einstellungen als Bereich eingebettet: ohne eigenen Kopf und Seitenrand. */
  @property({ type: Boolean, reflect: true }) embedded = false;
  @state() private tab: "events" | "agents" | "control" = "events";
  @state() private ctl: any = null;
  @state() private rv: { user: string; cred: string; projects: boolean } = { user: "", cred: "", projects: false };
  @state() private days = 7;
  @state() private f: Record<string, any> = {};
  @state() private res: any = null;
  @state() private agents: any = null;
  @state() private busy = false;
  @state() private retention = 180;
  @state() private retDirty = false;
  static styles = [base, styles, switchCss];
  connectedCallback() { super.connectedCallback(); this.load(); }

  private async load() {
    this.busy = true;
    try {
      if (this.tab === "events") {
        const filters = { ...this.f, since: Date.now() / 1000 - this.days * 86400 };
        this.res = await store.api.ws("admin/audit", { filters });
        if (!this.retDirty) this.retention = this.res.retention_days;
      } else if (this.tab === "agents") {
        this.agents = await store.api.ws("admin/audit_agents");
        if (!this.retDirty) this.retention = this.agents.retention_days;
      } else {
        const [admin, agents, anomalies] = await Promise.all([store.api.ws("admin/get"), store.api.ws("admin/audit_agents"), store.api.ws("admin/anomalies")]);
        this.agents = agents;
        this.ctl = { users: admin.users.filter((u: any) => u.is_active), export: admin.audit.export || {}, state: admin.audit.export_state || {},
          anomalies: anomalies.items, creds: null, search: admin.search || {} };
        if (!this.retDirty) this.retention = admin.audit.retention_days;
      }
    } catch (e: any) { store.notify(e.message); }
    this.busy = false;
  }
  private setF(k: string, v: any) { const f = { ...this.f }; if (v) f[k] = v; else delete f[k]; this.f = f; this.load(); }
  private showAgent(id: string) { this.tab = "events"; this.f = { agent_tree: id }; this.load(); }
  private async saveRetention() {
    try { await store.api.ws("admin/save", { config: { audit: { retention_days: Number(this.retention) } } }); this.retDirty = false; store.notify(t("Gespeichert")); }
    catch (e: any) { store.notify(e.message); }
  }
  private download() {
    const r = this.res; if (!r) return;
    const blob = new Blob(["﻿" + toCsv(r.events, r.names || {}, r.agents || {})], { type: "text/csv;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob); a.download = `llmitmir-zugriffe-${new Date().toISOString().slice(0, 10)}.csv`;
    a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  }

  private agentCell(id: string, info: any) {
    const k = AGENT_KINDS[info?.kind || ""];
    return html`<span class="agent" title=${id} @click=${() => this.showAgent(id)}>${icon(k?.icon || "robot", 15)} ${agentLabel(id, info)}</span>`;
  }

  private eventsTab() {
    const r = this.res; const f = this.f;
    const names: Record<string, string> = r?.names || {};
    const s = r?.summary;
    const sel = (k: string, opts: [string, string][], all: string) => html`<select @change=${(e: any) => this.setF(k, e.target.value)}>
      <option value="" ?selected=${!f[k]}>${all}</option>${opts.map(([v, l]) => html`<option value=${v} ?selected=${f[k] === v}>${l}</option>`)}</select>`;
    return html`
      <div class="filters">
        <select @change=${(e: any) => { this.days = Number(e.target.value); this.load(); }}>
          ${RANGES.map(([d, l]) => html`<option value=${d} ?selected=${this.days === d}>${t(l)}</option>`)}</select>
        ${sel("user", Object.entries(names), t("alle Personen"))}
        ${sel("outcome", [["ok", t("ausgeführt")], ["denied", t("abgelehnt")], ["error", t("Fehler")]], t("jedes Ergebnis"))}
        ${sel("model_class", Object.entries(MODEL_CLASSES).map(([k, v]) => [k, t(v)] as [string, string]), t("jede Modellklasse"))}
        ${sel("agent_kind", Object.entries(AGENT_KINDS).map(([k, v]) => [k, t(v.label)] as [string, string]), t("jede Agenten-Art"))}
        <input type="text" placeholder=${t("Zugang")} .value=${f.cred || ""} @change=${(e: any) => this.setF("cred", e.target.value.trim())}>
        <input type="text" placeholder=${t("Server")} .value=${f.host || ""} @change=${(e: any) => this.setF("host", e.target.value.trim())}>
        <label class="cb">${switchEl(!!f.only_creds, (on) => this.setF("only_creds", on))} ${t("nur mit Zugang")}</label>
        <label class="cb">${switchEl(!!f.write, (on) => this.setF("write", on))} ${t("nur schreibend")}</label>
        ${f.agent_tree ? html`<span class="chip">${icon("robot", 13)} ${agentLabel(f.agent_tree, r?.agents?.[f.agent_tree])} (${t("mit Teilaufgaben")})
          <button class="iconbtn" title=${t("Filter entfernen")} @click=${() => this.setF("agent_tree", "")}>${icon("close", 13)}</button></span>` : nothing}
        <span class="grow"></span>
        <button class="btn ghost" ?disabled=${this.busy} @click=${() => this.load()}>${icon("retry", 15)} ${t("Aktualisieren")}</button>
        <button class="btn ghost" ?disabled=${!r?.events?.length} @click=${() => this.download()}>${icon("download", 15)} CSV</button>
      </div>
      ${s ? html`<div class="tiles">
        ${[[t("Werkzeugaufrufe"), s.tool_calls], [t("mit Zugang"), s.with_creds], [t("schreibend"), s.writes], [t("abgelehnt"), s.denied],
          [t("Fehler"), s.errors], [t("mit externem Modell"), s.external], [t("Agenten"), s.agents], [t("Personen"), s.users]]
          .map(([l, v]) => html`<div class="tile"><b>${v}</b><span>${l}</span></div>`)}</div>` : nothing}
      ${r?.more ? html`<div class="hint" style="margin-bottom:8px">${icon("info", 14)} ${t("Es gibt mehr Treffer als angezeigt (neueste 1000). Die Zahlen oben zählen alle – für die Liste den Zeitraum oder die Filter eingrenzen.")}</div>` : nothing}
      ${!r ? html`<lm-spark></lm-spark>` : !r.events.length ? html`<div class="hint">${t("Keine Zugriffe in diesem Zeitraum.")}</div>` : html`<div class="tw"><table>
        <tr><th>${t("Zeit")}</th><th>${t("Person")}</th><th>${t("Agent")}</th><th>${t("Werkzeug")}</th><th>${t("Zugang")}</th><th>${t("Ziel")}</th><th>${t("Modell")}</th><th>${t("Ergebnis")}</th></tr>
        ${r.events.map((ev: any) => html`<tr>
          <td class="nw">${fmtTime(ev.ts)}</td>
          <td class="nw">${names[ev.user] || shortId(ev.user)}</td>
          <td>${this.agentCell(ev.agent, r.agents?.[ev.agent])}${ev.parent ? html`<div class="id">in ${agentLabel(ev.parent, r.agents?.[ev.parent])}</div>` : nothing}</td>
          <td class="nw">${ev.kind === "host_approval" ? html`${icon("shield", 13)} ` : ev.kind === "cred_approval" ? html`${icon("key", 13)} ${t("Freigabe")} · ` : nothing}${ev.tool || "–"}${ev.write ? html` <span class="chip">${t("schreibt")}</span>` : nothing}</td>
          <td>${credsText(ev) ? html`${icon("key", 13)} ${credsText(ev)}` : nothing}</td>
          <td class="tgt">${targetText(ev)}</td>
          <td class=${ev.model_class && ev.model_class !== "main" ? "ext" : ""}>${ev.model || ""}${ev.model_class && ev.model_class !== "main" ? html`<div class="id">${t(MODEL_CLASSES[ev.model_class] || ev.model_class)}</div>` : nothing}</td>
          <td class=${ev.outcome === "denied" ? "denied" : ev.outcome === "error" ? "error" : ""}>${outcomeText(ev)}</td></tr>`)}
      </table></div>`}`;
  }

  private agentsTab() {
    const a = this.agents;
    if (!a) return html`<lm-spark></lm-spark>`;
    const running = new Set(a.running || []);
    const byId = Object.fromEntries((a.agents || []).map((x: any) => [x.id, x]));
    if (!a.agents.length) return html`<div class="hint">${t("Noch keine Agenten erfasst. Jeder Chat, jede Code-Session, jede Teilaufgabe, geplante Aufgabe und Kachel erscheint hier, sobald sie arbeitet.")}</div>`;
    return html`<div class="tw"><table>
      <tr><th>${t("Agent")}</th><th>ID</th><th>${t("Person")}</th><th>${t("Zuerst")}</th><th>${t("Zuletzt")}</th><th class="num">${t("Läufe")}</th><th class="num">${t("Aufrufe")}</th><th>${t("Zugänge")}</th><th>${t("Modell")}</th></tr>
      ${a.agents.map((x: any) => html`<tr>
        <td>${this.agentCell(x.id, x)}${running.has(x.id) ? html` <span class="chip ok">${t("läuft")}</span>` : nothing}
          ${x.parent ? html`<div class="id">${t("in {x}", { x: agentLabel(x.parent, byId[x.parent]) })}</div>` : nothing}</td>
        <td class="id">${x.id}</td>
        <td class="nw">${a.names?.[x.owner] || shortId(x.owner)}</td>
        <td class="nw">${fmtTime(x.first_seen)}</td><td class="nw">${fmtTime(x.last_seen)}</td>
        <td class="num">${x.runs || 0}</td><td class="num">${x.calls || 0}</td>
        <td>${Object.values(x.creds || {}).join(", ")}</td>
        <td class=${x.model_class && x.model_class !== "main" ? "ext" : ""}>${x.model || ""}</td></tr>`)}
    </table></div>`;
  }

  private async stopAgent(id: string) {
    try { const r = await store.api.ws("admin/agent_stop", { agent_id: id }); store.notify(t("{n} Lauf/Läufe angehalten", { n: r.stopped })); this.load(); }
    catch (e: any) { store.notify(e.message); }
  }
  private async revoke() {
    if (!this.rv.user) return;
    try {
      const r = await store.api.ws("admin/revoke", { user_id: this.rv.user, credential_id: this.rv.cred || null, projects: this.rv.projects });
      store.notify(this.rv.projects ? t("Entzogen: {c} Chats, {a} Aufgaben, {p} Projekte", { c: r.chats, a: r.tasks, p: r.projects }) : t("Entzogen: {c} Chats, {a} Aufgaben", { c: r.chats, a: r.tasks }));
    } catch (e: any) { store.notify(e.message); }
  }
  private setExp(path: string, v: any) {
    const [a, b] = path.split(".");
    const ex = { ...(this.ctl.export || {}) };
    if (b) ex[a] = { ...(ex[a] || {}), [b]: v }; else ex[a] = v;
    this.ctl = { ...this.ctl, export: ex, expDirty: true };
  }
  private async saveExport(test = false) {
    try {
      if (this.ctl.expDirty) { await store.api.ws("admin/save", { config: { audit: { export: this.ctl.export } } }); this.ctl = { ...this.ctl, expDirty: false }; }
      if (test) { const r = await store.api.ws("admin/audit_export_test"); this.ctl = { ...this.ctl, state: r.state }; }
      store.notify(test ? t("Test gesendet – Ergebnis unten") : t("Gespeichert"));
    } catch (e: any) { store.notify(e.message); }
  }
  private controlTab() {
    const c = this.ctl; const a = this.agents;
    if (!c || !a) return html`<lm-spark></lm-spark>`;
    const running = (a.agents || []).filter((x: any) => (a.running || []).includes(x.id));
    const ex = c.export || {}; const wh = ex.webhook || {}; const sl = ex.syslog || {};
    const kinds: string[] = ex.kinds || ["run", "tool", "host_approval", "cred_approval", "skill_check", "data_rule", "admin_action"];
    const allKinds: [string, string][] = [["run", t("Laufbeginn")], ["tool", t("Werkzeugaufrufe")], ["host_approval", t("fremde Server")], ["cred_approval", t("Zugangs-Freigaben")],
      ["skill_check", t("Skill-Prüfungen")], ["data_rule", t("Datenregeln")], ["admin_action", t("Admin-Eingriffe")]];
    const st = (k: string) => c.state?.[k] ? html`<div class="hint">${c.state[k].error ? html`<span class="denied">${t("Letzter Versuch {x}", { x: fmtTime(c.state[k].at) })}: ${tb(c.state[k].error)}</span>` : t("Zuletzt {x}: {n} Ereignisse", { x: fmtTime(c.state[k].at), n: c.state[k].sent })}</div>` : nothing;
    return html`
      <section><h2>${icon("robot", 18)} ${t("Laufende Agenten")}</h2>
        ${running.length ? html`<div class="tw"><table><tr><th>${t("Agent")}</th><th>${t("Person")}</th><th>${t("seit")}</th><th></th></tr>
          ${running.map((x: any) => html`<tr><td>${this.agentCell(x.id, x)}</td><td>${a.names?.[x.owner] || shortId(x.owner)}</td><td class="nw">${fmtTime(x.last_seen)}</td>
            <td><button class="btn ghost danger" @click=${() => this.stopAgent(x.id)}>${icon("stop", 14)} ${t("Anhalten")}</button></td></tr>`)}</table></div>`
          : html`<div class="hint">${t("Gerade läuft kein Agent.")}</div>`}</section>
      <section><h2>${icon("alert", 18)} ${t("Auffälligkeiten (24 Stunden)")}</h2>
        ${c.anomalies.length ? html`<div class="tw"><table>${c.anomalies.map((i: any) => html`<tr><td class="nw">${i.user_name || shortId(i.user)}</td><td>${tb(i.text)}</td>
            <td><button class="btn ghost" @click=${() => { this.tab = "events"; this.f = { user: i.user }; this.days = 1; this.load(); }}>${t("Zugriffe")}</button></td></tr>`)}</table></div>`
          : html`<div class="hint">${t("Nichts Auffälliges: keine ungewöhnlich vielen Aufrufe oder Sperren, keine neuen Server, keine nächtliche Aktivität in Chats.")}</div>`}
        <div class="hint">${t("Admins bekommen Auffälligkeiten jeden Morgen um 6:07 als Karte auf der Startseite.")}</div></section>
      <section><h2>${icon("key", 18)} ${t("Freigaben entziehen")}</h2>
        <div class="hint" style="margin-bottom:8px">${t("Nimmt „für diesen Chat erlaubt“ in allen Chats und Code-Sessions und die Zugangslisten geplanter Aufgaben und Kacheln zurück – für einen Zugang oder alle Zugänge einer Person. Danach fragt LLMitMir wieder nach; Aufgaben nutzen den Zugang erst, wenn die Person ihn neu erlaubt.")}</div>
        <div class="filters">
          <select @change=${async (e: any) => { this.rv = { ...this.rv, user: e.target.value, cred: "" }; }}>
            <option value="">${t("Person wählen")}</option>${c.users.map((u: any) => html`<option value=${u.id} ?selected=${this.rv.user === u.id}>${u.name}</option>`)}</select>
          <input type="text" placeholder=${t("Zugangs-ID (leer = alle Zugänge)")} .value=${this.rv.cred} @input=${(e: any) => (this.rv = { ...this.rv, cred: e.target.value.trim() })}>
          <label class="cb">${switchEl(!!this.rv.projects, (on) => { this.rv = { ...this.rv, projects: on }; })} ${t("auch Vorab-Freigaben in Projekten")}</label>
          <button class="btn danger" ?disabled=${!this.rv.user} @click=${() => this.revoke()}>${t("Entziehen")}</button></div>
        <div class="hint">${t("Die Zugangs-ID steht im Reiter „Agenten“ und in den Zugriffen (Filter „Zugang“ nimmt auch den Namen).")}</div></section>
      ${c.search?.provider === "searxng" ? html`<section><h2>${icon("search", 18)} ${t("Websuche: Suchmaschinen")}</h2>
        ${engineHealth(c.search.engine_health)}
        <div class="hint" style="margin-top:8px">${c.search.engine_health?.length ? t("Seit dem letzten Neustart. Einstellungen und Test unter Weitere Dienste → Websuche.") : t("Einstellungen und Test unter Weitere Dienste → Websuche.")}</div></section>` : nothing}
      <section><h2>${icon("upload", 18)} ${t("Export in Drittsysteme")}</h2>
        <div class="hint" style="margin-bottom:8px">${t("Jedes Ereignis geht zusätzlich an die gewählten Ziele – dieselben Metadaten wie hier, nie Inhalte.")}</div>
        <div class="card" style="display:grid;gap:8px">
          <label class="cb">${switchEl(!!wh.enabled, (on) => this.setExp("webhook.enabled", on))} <b>${t("Webhook (JSON per POST)")}</b></label>
          <div class="filters"><input type="text" style="min-width:260px" placeholder="https://siem.example.org/llmitmir" .value=${wh.url || ""} @input=${(e: any) => this.setExp("webhook.url", e.target.value)}>
            <input type="text" placeholder=${t("Header (Authorization)")} .value=${wh.header || ""} @input=${(e: any) => this.setExp("webhook.header", e.target.value)}>
            <input type="password" autocomplete="off" placeholder=${t("Token (optional)")} .value=${wh.token || ""} @focus=${(e: any) => { if (e.target.value === "•••") e.target.value = ""; }}
              @input=${(e: any) => this.setExp("webhook.token", e.target.value)}></div>${st("webhook")}
          <label class="cb">${switchEl(!!sl.enabled, (on) => this.setExp("syslog.enabled", on))} <b>${t("Syslog (RFC 5424)")}</b></label>
          <div class="filters"><input type="text" placeholder=${t("Server")} .value=${sl.host || ""} @input=${(e: any) => this.setExp("syslog.host", e.target.value)}>
            <input type="text" style="width:90px" placeholder=${t("Port")} .value=${String(sl.port || "")} @input=${(e: any) => this.setExp("syslog.port", e.target.value)}>
            <select @change=${(e: any) => this.setExp("syslog.protocol", e.target.value)}>${["udp", "tcp", "tls"].map(p => html`<option value=${p} ?selected=${(sl.protocol || "udp") === p}>${p.toUpperCase()}</option>`)}</select></div>${st("syslog")}
          <div class="filters">${allKinds.map(([k, l]) => html`<label class="cb"><input type="checkbox" .checked=${kinds.includes(k)}
            @change=${(e: any) => this.setExp("kinds", e.target.checked ? [...kinds, k] : kinds.filter(x => x !== k))}> ${l}</label>`)}</div>
          <div class="row" style="gap:8px"><button class="btn primary" ?disabled=${!c.expDirty} @click=${() => this.saveExport()}>${t("Speichern")}</button>
            <button class="btn" @click=${() => this.saveExport(true)}>${t("Test senden")}</button></div></div></section>`;
  }

  render() {
    return html`<div class=${this.embedded ? "embedded" : "page"}>
      ${this.embedded ? nothing : html`<div class="row"><button class="btn ghost" @click=${() => navigate("/admin")}>${icon("back", 16)} ${t("Admin")}</button></div>
      <h1>${icon("shield", 22)} ${t("Monitoring")}</h1>
      <div class="hint">${t("Welcher Agent mit welchem Zugang worauf zugegriffen hat – nur für Admins sichtbar. Erfasst werden nur Metadaten: Werkzeug, Zugang, Server und Pfad, Entitäten, Modell, Ergebnis und wer freigegeben hat. Inhalte (Texte, Suchbegriffe, Dateien, Empfänger, Chat-Titel) stehen nie im Protokoll. Jeder Chat, jede Code-Session und jede Teilaufgabe ist ein eigener Agent; eine geplante Aufgabe oder Kachel ist über alle ihre Läufe derselbe Agent.")}</div>`}
      <div class="tabs">${([["events", t("Zugriffe")], ["agents", t("Agenten")], ["control", t("Zentrale")]] as const).map(([k, l]) =>
        html`<button class=${this.tab === k ? "on" : ""} @click=${() => { this.tab = k; this.load(); }}>${l}</button>`)}</div>
      ${this.tab === "events" ? this.eventsTab() : this.tab === "agents" ? this.agentsTab() : this.controlTab()}
      <section style="margin-top:26px"><h2>${icon("hourglass", 18)} ${t("Aufbewahrung")}</h2>
        <div class="row" style="flex-wrap:wrap;gap:8px"><input type="number" min="7" max="3650" style="width:110px" .value=${String(this.retention)}
          @input=${(e: any) => { this.retention = e.target.value; this.retDirty = true; }}> <span>${t("Tage")}</span>
          <button class="btn primary" ?disabled=${!this.retDirty} @click=${() => this.saveRetention()}>${t("Speichern")}</button></div>
        <div class="hint">${t("Ältere Einträge löscht LLMitMir stündlich (7 bis 3650 Tage, Vorgabe 180). Das Agenten-Verzeichnis behält Agenten, die in dieser Frist aktiv waren.")}</div></section>
    </div>`;
  }
}

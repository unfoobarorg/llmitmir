// Admin-Einstellungen: nach Bereichen geordnet wie die Claude-Einstellungen (links Bereiche, rechts Gruppen mit Zeilen).
// Auto-Save (autosave.ts): jede Änderung speichert ihren Bereich über admin/save – Schalter sofort, Textfelder nach einer
// Sekunde Pause; heikle Änderungen fragt der Server ab, Konflikte mit einem anderen Admin laden neu.
import { css, html, nothing } from "lit";
import { property, state } from "lit/decorators.js";
import { StoreElement, base, icon, fmtNum, fmtTime, safeElement, confirmDialog, decStr } from "./ui";
import { store, navigate } from "./api";
import { t, tb, dateLocale } from "./i18n";
import { load, loadDot } from "./modelpick";
import { taskUsageCss, usageBlock, taskKeyLabel } from "./taskusage";
import { fmtEur } from "./external";
import { fmtPct, showAbsolute } from "./limits";
import { extraCss, werkbankInfo } from "./settings";
import { settingsLayout, settingsCss, centerActiveNav, group, row, pad, toggle, switchRow, choices, more, empty, itemCard, type NavItem } from "./setui";
import "./monitoring";
import "./sttmonitor";
import "./modellzulassung";
import "./policyadmin";
import "./meldestelle";
import { meldeBadge } from "./meldelogik";
import { CTX_DEFAULT } from "./ctxmonitor";
import { inSecretField } from "./secretfield";
import { AutoSave, confirmText, focusInfo, same, type SaveOpts } from "./autosave";
import { showSaveState } from "./undobar";
import { fieldLabel } from "./connectors";
import { connectorUsers, NEW_AUDIENCE, audienceOf } from "./knusers";
import { websuche } from "./websearchui";
import { searchSection } from "./websearch";
import { automodeAdminGroup } from "./automodeui";
import { orgSection, orgUiStart, rolePicker, type OrgHost, type OrgUi } from "./orgadmin";
import { adminCode } from "./admincode";
import { klasseChip, klasseLabel, klasseSelect, klassenHinweis, pbSwitch } from "./datenklasse";
import "./popup";
import { accessState, addGroup, adminView, allowed, catalog, groupAccess, isExternal, moveGroup, moveModel, patchGroup, placeModel, removeGroup, setAccess,
  type Groups } from "./modelgroups";

/** Geheimnisfeld: zeigt „•••“ für gespeicherte Werte; gespeichert wird erst mit „Übernehmen“ (mit Rückfrage). */
const secret = (value: string, change: (v: string) => void, placeholder = t("nicht gesetzt"), clearable = false) =>
  html`<lm-secret .value=${value || ""} placeholder=${placeholder} ?clearable=${clearable} @apply=${(e: CustomEvent) => change(e.detail)}></lm-secret>`;

/** Preis eines kostenpflichtigen Modells setzen (€ je Million Tokens, leer = Listenpreis). */
function withPrice(b: any, key: string, k: string, v: string) {
  const pr = { ...(b.prices || {}) }; const cur = { ...(pr[key] || {}) };
  if (v === "") delete cur[k]; else cur[k] = v.replace(",", ".");
  if (!cur.in && !cur.out) delete pr[key]; else pr[key] = cur;
  return { ...b, prices: pr };
}

/** Bereich der Admin-Einstellungen, den ein Feld des Zustands `a` speichert, und sein Wert für admin/save. */
export function adminSection(k: string, v: any): [string, any] {
  if (k === "notify_overrides") return ["notify_devices", { overrides: v || {} }];
  if (k === "models") return ["models", { enabled: v.enabled, defaults: v.defaults, context: v.context, auto_enable_new: v.auto_enable_new !== false, effort: v.effort || {} }];
  // Teilaufgaben und Suchindex: nur die speicherbaren Felder, nicht die Anzeige (code_defaults, ranges, bytes …)
  if (k === "subchats") return ["subchats", { defaults: v?.defaults, users: v?.users, neigung: v?.neigung, small_auto: v?.small_auto, small_below: v?.small_below }];
  if (k === "search") return ["search", searchSection(v)];
  if (k === "search_index") return ["search_index", { limit: v?.limit }];
  if (k === "providers") return ["providers", (v || []).map((p: any) => ({ id: p.id, enabled: p.enabled, mode: p.mode, key: p.key, endpoint: p.endpoint, extra_models: p.extra_models }))];
  return [k, v];
}

@safeElement("lm-admin")
export class AdminPage extends StoreElement {
  @property() tab = "";
  @state() private a: any = null;
  @state() private antraege = 0;   // offene Anträge auf eine niedrigere Datenklasse (klassenantrag.py)
  @state() private loading = false;
  @state() private wbTest: any = null;
  @state() private guide = false;
  @state() private checks: any = null;
  @state() private idmPlan: any = null;
  @state() private idmBusy = false;
  @state() private mcpSecret: Record<number, string> = {};
  @state() private mcpBusy = -1;
  @state() private provBusy = "";
  /** Geöffneter Konnektor in der Kachel-Übersicht (Index), -1 = Übersicht. */
  @state() private knOpen = -1;
  @state() private knSort = false;          // Konnektoren umsortieren (Pfeile und Ziehen statt Öffnen)
  @state() private knDrag = -1;             // gerade gezogene Kachel
  /** Modellgruppen: Modell im Popup (Schlüssel), Gruppe im Freigabe-Popup, gezogenes Modell bzw. gezogene Gruppe. */
  @state() private mdlOpen = "";
  /** Entwurf im Modell-Popup (D2: Speichern-Knopf statt Auto-Save) und ob gerade gespeichert wird. */
  @state() private mdraft: any = null;
  @state() private mBusy = false;
  @state() private grpAccess = "";
  @state() private mDrag = "";
  @state() private gDrag = -1;
  /** Geöffneter zentraler Skill in der Kachel-Übersicht (Index), -1 = Übersicht. */
  @state() private zsOpen = -1;
  /** Rollen & Teams (orgadmin.ts): geöffnete Einheit, Rolle, Pflichtaufgabe. */
  @state() private orgUi: OrgUi = orgUiStart();
  static styles = [base, settingsCss, extraCss, taskUsageCss, css`
    .kntiles { display: grid; grid-template-columns: repeat(auto-fill, minmax(250px, 1fr)); gap: 10px; padding: 14px 16px; }
    .kntile { display: flex; gap: 10px; align-items: flex-start; text-align: left; padding: 12px; border: 1px solid var(--lm-line); border-radius: 12px;
      background: var(--lm-raise, var(--lm-panel)); color: inherit; font: inherit; cursor: pointer; transition: background .15s, border-color .15s; min-width: 0; }
    .kntile:hover { background: var(--lm-hover); border-color: var(--lm-accent); }
    .kntile.off { opacity: .6; }
    .kntile.add { border-style: dashed; align-items: center; color: var(--lm-muted); }
    .kntile .kic { width: 36px; height: 36px; border-radius: 10px; display: grid; place-items: center; background: var(--lm-accent-soft); color: var(--lm-accent); flex: none; }
    .kntile .ktx { display: grid; gap: 3px; flex: 1; min-width: 0; }
    .kntile .ktx b { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .kntile .kchips { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 3px; }
    .kntile .kgo { color: var(--lm-muted); align-self: center; }
    .kntiles.sorting .kntile { cursor: grab; user-select: none; transition: transform .15s, box-shadow .15s, opacity .15s; }
    .kntiles.sorting .kntile:active { cursor: grabbing; }
    .kntiles.sorting .kntile.drag { opacity: .55; transform: scale(.98); box-shadow: 0 0 0 2px var(--lm-accent); }
    .kntile .kgrip { color: var(--lm-faint); align-self: center; margin: 0 -4px 0 -6px; }
    .kntile .kmove { display: flex; flex-direction: column; gap: 2px; align-self: center; }
    .kntile .kmove .iconbtn { width: 28px; height: 28px; }
    .kntile .kmove .iconbtn[disabled] { opacity: .3; }
    .kform { display: grid; gap: 12px; }
    .mgs { display: grid; gap: 10px; padding: 12px 14px; }
    .mgc { border: 1px solid var(--lm-line); border-radius: 12px; background: var(--lm-raise, var(--lm-panel)); transition: border-color .15s, box-shadow .15s; }
    .mgc.una { border-color: color-mix(in srgb, var(--lm-warn, #c90) 55%, var(--lm-line)); background: color-mix(in srgb, var(--lm-warn, #c90) 7%, var(--lm-panel)); }
    .mgc.over { border-color: var(--lm-accent); box-shadow: 0 0 0 2px var(--lm-accent-soft); }
    .mgc.drag { opacity: .55; }
    .mgh { display: flex; align-items: center; gap: 6px; padding: 8px 10px; flex-wrap: wrap; }
    .mgh .mgname { flex: 1; min-width: 140px; font-weight: 600; border: 1px solid transparent; background: transparent; padding: 4px 6px; border-radius: 8px; color: inherit; font: inherit; font-weight: 600; }
    .mgh .mgname:hover, .mgh .mgname:focus { border-color: var(--lm-line); background: var(--lm-panel); }
    .mgh .grip { cursor: grab; color: var(--lm-faint); display: grid; }
    .mgh .mgact { display: flex; align-items: center; gap: 4px; margin-left: auto; flex-wrap: nowrap; }
    @media (max-width: 600px) { .mgh .mgact .lbl { display: none; } }
    .mghint { padding: 0 10px 8px; }
    .mghint input { width: 100%; box-sizing: border-box; }
    .mgl { display: grid; padding: 0 6px 6px; }
    .mgr { display: flex; align-items: center; gap: 8px; text-align: left; padding: 7px 8px; border: 0; border-radius: 8px; background: none; color: inherit; font: inherit; cursor: pointer; min-width: 0; }
    .mgr:hover { background: var(--lm-hover); }
    .mgr.before { box-shadow: inset 0 2px 0 var(--lm-accent); }
    .mgr[draggable="true"] { cursor: grab; }
    .mgr.off { opacity: .55; }
    .mgr { flex-wrap: wrap; row-gap: 4px; }
    .mgr .nm { flex: 1 1 150px; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .mgempty { padding: 4px 12px 10px; }
    .mpop { display: grid; gap: 12px; padding: 16px 18px; overflow: auto; }
    /* Kopf bleibt stehen, wenn das Modell-Popup scrollt (unter dem X des Popups, das liegt darüber) */
    .mpop .mph { display: flex; align-items: center; gap: 8px; position: sticky; top: -16px; z-index: 1; margin: -16px -18px 0;
      padding: 16px 18px 8px; background: var(--popup-bg, var(--lm-raise)); }
    .mpop .srow { padding: 6px 0; }
    .mpop .mph h3 { margin: 0; flex: 1; font-size: 17px; padding-right: 40px; }
    .mpop .acc { display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 6px 14px; }
    .mpop .acc label { display: flex; align-items: center; gap: 8px; }
    .mpop .mfoot { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; justify-content: flex-end; padding-top: 4px; }
    .kfields { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 280px), 1fr)); gap: 8px; align-items: start; }
    .kfield { border: 1px solid var(--lm-line); border-radius: 10px; padding: 8px 10px; display: grid; gap: 6px; background: var(--lm-bg); }
    .kfield.off { opacity: .65; }
    .rng { display: flex; align-items: center; gap: 10px; flex-wrap: nowrap; }
    .ctl .rng input[type=range] { width: 160px; max-width: 40vw; margin: 0; }  /* schlägt .ctl input:not(…) aus setui.ts */
    .rng .hint { white-space: nowrap; }`];
  private saver = new AutoSave({
    save: (k, v, o) => this.saveKey(k, v, o),
    apply: (k, v) => { this.a = { ...this.a, [k]: v }; },
    confirm: (text) => confirmDialog(confirmText(text), t("Bestätigen")),
    conflict: (_k, msg) => { store.notify(msg); void this.load(true); },
    onState: (st, sv) => showSaveState(st, sv),
    label: () => (this.items().find(i => i.id === this.tab) || this.items()[0]).label,
  });
  private onLeave = () => { void this.saver.flush(); };
  connectedCallback() { super.connectedCallback(); this.load(); this.addEventListener("focusout", this.onLeave); window.addEventListener("pagehide", this.onLeave); }
  disconnectedCallback() {
    super.disconnectedCallback(); this.removeEventListener("focusout", this.onLeave); window.removeEventListener("pagehide", this.onLeave);
    void this.saver.flush().then(() => this.saver.dispose());
  }
  /** `keepPending`: nach einem Konflikt – was in anderen Bereichen noch nicht gespeichert ist, bleibt stehen. */
  private async load(keepPending = false) {
    const keep = keepPending && this.a ? Object.fromEntries(this.saver.dirtyKeys.map(x => [x, this.a[x]])) : {};
    try { this.a = { ...(await store.api.ws("admin/get")), ...keep }; } catch (e: any) { store.notify(e.message); }
    // nur für die Zahl an „Gruppen-Policy“ – ohne sie geht alles andere trotzdem
    try { this.antraege = (await store.api.ws("governance/klasse/antraege")).length; } catch { this.antraege = 0; }
  }
  /** Ändern und automatisch speichern. `now`: ohne Tipp-Pause (z. B. „Übernehmen“), `later`: mit Pause (Ziehen),
   *  `confirmed`: schon nachgefragt (Löschen). */
  private set(k: string, v: any, o: { now?: boolean; later?: boolean; confirmed?: boolean } = {}) {
    const prev = this.a[k];
    this.a = { ...this.a, [k]: v };
    const f = focusInfo(this.renderRoot as ShadowRoot);
    if (inSecretField(f.el)) o = { ...o, now: true };  // „Übernehmen“: sofort
    this.saver.change(k, v, prev, { field: o.later ? `sort:${k}` : f.field, typing: o.later || (!o.now && f.typing), el: o.now || o.later ? null : f.el, confirmed: o.confirmed });
  }
  private async saveKey(k: string, v: any, o: SaveOpts) {
    const [sec, val] = adminSection(k, v);
    const view = await store.api.ws("admin/save", { config: { [sec]: val }, base: { [sec]: this.a.revisions?.[sec] || 0 },
      ...(o.confirmed ? { confirmed: true } : {}), ...(o.undo ? { undo: true } : {}) });
    // Stand vom Server übernehmen; was gerade noch getippt wird (andere Bereiche), bleibt stehen
    const keep = Object.fromEntries(this.saver.dirtyKeys.map(x => [x, this.a[x]]));
    this.a = { ...view, ...keep };
    window.dispatchEvent(new CustomEvent("llmitmir-admin-saved"));
    if (store.data) void store.load();
  }
  /** Vor Aktionen, die den gespeicherten Stand brauchen (Modelle abrufen, Abgleich): Ausstehendes speichern. */
  private async saved(): Promise<boolean> { await this.saver.flush(); return !this.saver.dirtyKeys.length; }
  private async refresh() {
    this.loading = true;
    try { this.a = await store.api.ws("admin/models_refresh", this.a.shared_key && this.a.shared_key !== "•••" ? { key: this.a.shared_key } : {}); store.notify(t("Modelle geladen")); }
    catch (e: any) { store.notify(e.message); }
    this.loading = false;
  }
  private setList(k: string, i: number, patch: any) { this.set(k, (this.a[k] || []).map((x: any, j: number) => (j === i ? { ...x, ...patch } : x))); }
  /** Eintrag i einer Liste an Stelle j verschieben (Reihenfolge der Konnektoren). */
  private moveItem(k: string, i: number, j: number) {
    const list = [...(this.a[k] || [])];
    if (i === j || i < 0 || j < 0 || i >= list.length || j >= list.length) return;
    const [x] = list.splice(i, 1); list.splice(j, 0, x); this.set(k, list, { later: true });  // Ziehen: erst nach der Pause speichern
  }
  private dropItem(k: string, i: number, confirmed = false) { this.set(k, (this.a[k] || []).filter((_: any, j: number) => j !== i), { confirmed }); }
  private users() { return this.a.users.filter((u: any) => u.is_active); }

  // ================================================================ Personen
  private people() {
    const a = this.a; const users = this.users();
    const quota = (u: any) => a.quota_users[u.id] || {};
    const setQ = (u: any, k: string, v: string) => this.set("quota_users", { ...a.quota_users, [u.id]: { ...quota(u), [k]: v === "" ? null : Number(v) } });
    return html`
      ${group(t("Wer darf LLMitMir nutzen?"), html`
        <div class="tw"><table><tr><th>${t("Zugriff")}</th><th>${t("Person")}</th><th class="num">${t("Anfragen/Tag")}</th><th class="num">${t("Tokens/Tag")}</th><th class="num">${t("Heute")}</th></tr>
          ${users.map((u: any) => { const q = quota(u); const us = a.usage_today[u.id];
            return html`<tr><td>${toggle(a.allowed_users.includes(u.id), (on) => this.set("allowed_users",
                on ? [...a.allowed_users, u.id] : a.allowed_users.filter((x: string) => x !== u.id)), { label: u.name })}</td>
              <td>${u.name}${u.is_admin ? html` <span class="chip">Admin</span>` : nothing}</td>
              <td class="num"><input type="number" min="0" style="width:100px" placeholder=${String(a.quota_default.requests_day || "∞")} .value=${q.requests_day ?? ""}
                @input=${(e: any) => setQ(u, "requests_day", e.target.value)}></td>
              <td class="num"><input type="number" min="0" style="width:120px" placeholder=${String(a.quota_default.tokens_day || "∞")} .value=${q.tokens_day ?? ""}
                @input=${(e: any) => setQ(u, "tokens_day", e.target.value)}></td>
              <td class="num hint">${us ? `${us.requests} · ${fmtNum(us.prompt + us.completion)}` : "–"}${us?.task_requests ? html`<br>${t("Aufgaben")} ${us.task_requests} · ${fmtNum((us.task_prompt || 0) + (us.task_completion || 0))}` : nothing}</td></tr>`; })}</table></div>
        ${row(t("Standard-Kontingent Anfragen/Tag"), t("Gilt für alle ohne eigenen Wert in der Tabelle. 0 = unbegrenzt."),
          html`<input class="short" type="number" min="0" .value=${String(a.quota_default.requests_day || 0)} @input=${(e: any) => this.set("quota_default", { ...a.quota_default, requests_day: Number(e.target.value) })}>`)}
        ${row(t("Standard-Kontingent Tokens/Tag"), "0 = unbegrenzt.",
          html`<input class="short" type="number" min="0" .value=${String(a.quota_default.tokens_day || 0)} @input=${(e: any) => this.set("quota_default", { ...a.quota_default, tokens_day: Number(e.target.value) })}>`)}`,
        { desc: html`${t("Ohne Freigabe sieht die Person den Eintrag in der Seitenleiste, bekommt aber keinen Zugriff (HA kann Seitenleisten-Einträge nicht pro Person ausblenden).")}
          ${!a.allowed_users.length ? html` <b>${t("Solange niemand freigegeben ist, haben nur Admins Zugriff.")}</b>` : ""}` })}
      ${this.viewGroup(users)}
      ${automodeAdminGroup(this.a.automode, users, (v) => this.set("automode", v, { now: true }))}
      ${this.idmGroup()}`;
  }
  private viewGroup(users: any[]) {
    const vw = this.a.views || { default: "choice", users: {} };
    const opts: [string, string][] = [["choice", t("Selbst wählen (startet einfach)")], ["simple", t("Immer einfache Ansicht")], ["expert", t("Immer Expertenansicht")]];
    const setV = (next: any) => this.set("views", { ...vw, ...next });
    const effective = (u: any) => {
      const p = vw.users?.[u.id] || vw.default || "choice";
      return p === "choice" ? (u.view === "expert" ? t("Experten (selbst gewählt)") : u.view === "simple" ? t("Einfach (selbst gewählt)") : t("Einfach")) : p === "expert" ? t("Experten") : t("Einfach");
    };
    return group(t("Ansicht"), html`
      ${row(t("Für alle"), t("Mit „Selbst wählen“ startet jede Person einfach und kann die Expertenansicht in ihren Einstellungen einschalten."),
        html`<select @change=${(e: any) => setV({ default: e.target.value })}>${opts.map(([k, l]) => html`<option value=${k} ?selected=${(vw.default || "choice") === k}>${l}</option>`)}</select>`)}
      <div class="tw"><table><tr><th>${t("Person")}</th><th>${t("Ansicht")}</th><th>${t("Derzeit")}</th></tr>
        ${users.map((u: any) => html`<tr><td>${u.name}${u.is_admin ? html` <span class="chip">Admin</span>` : nothing}</td>
          <td><select style="width:auto;padding:6px 8px" @change=${(e: any) => { const us = { ...(vw.users || {}) }; if (e.target.value) us[u.id] = e.target.value; else delete us[u.id]; setV({ users: us }); }}>
            <option value="" ?selected=${!vw.users?.[u.id]}>${t("Wie für alle")}</option>
            ${opts.map(([k, l]) => html`<option value=${k} ?selected=${vw.users?.[u.id] === k}>${l}</option>`)}</select></td>
          <td class="hint">${effective(u)}</td></tr>`)}</table></div>`,
      { desc: t("Die einfache Ansicht zeigt nur Nachricht und Antwort wie in einem Messenger, wählt Modelle automatisch und erklärt alles verständlich. Die Expertenansicht ist die volle Oberfläche.") });
  }
  /** Nutzerverwaltung mit AD/LDAP (idm.py): Verbindung, Gruppen-Zuordnung, Probelauf, Abgleich. */
  private idmGroup() {
    const x = this.a.idm || {}; const maps: any[] = x.mappings || [];
    const set = (patch: any) => this.set("idm", { ...x, ...patch });
    const run = async (apply: boolean) => {
      if (!(await this.saved())) return;
      if (apply && !(await confirmDialog(t("Abgleich jetzt ausführen? Benutzer werden angelegt, geändert oder deaktiviert (nie gelöscht)."), t("Ausführen")))) return;
      this.idmBusy = true;
      try { const r = await store.api.ws(apply ? "admin/idm_apply" : "admin/idm_preview"); this.idmPlan = { ...r, applied: apply }; }
      catch (e: any) { store.notify(e.message); }
      this.idmBusy = false;
    };
    const label: Record<string, string> = { create: t("anlegen"), update: t("ändern"), deactivate: t("deaktivieren"), reactivate: t("wieder aktivieren"),
      allow: t("LLMitMir freigeben"), disallow: t("LLMitMir entziehen"), skip: t("übersprungen") };
    const p = this.idmPlan;
    const f = (lbl: string, el: any) => html`<label class="f"><span>${lbl}</span>${el}</label>`;
    return group(t("Nutzerverwaltung (Active Directory / LDAP)"), html`
      ${switchRow(t("Mit dem Verzeichnis abgleichen"), t("Legt Home-Assistant-Benutzer nach Gruppen im Verzeichnis an, passt Admin-Rechte und den Zugriff auf LLMitMir an und deaktiviert, wer aus allen Gruppen fällt – nie löschen."),
        !!x.enabled, (on) => set({ enabled: on }))}
      ${x.enabled ? html`
        ${pad(html`<div class="form" style="display:grid;gap:12px">
          <div class="two">${f("Server", html`<input placeholder="ldaps://dc.example.org" .value=${x.server || ""} @input=${(e: any) => set({ server: e.target.value })}>`)}
            ${f("Basis-DN", html`<input placeholder="DC=example,DC=org" .value=${x.base_dn || ""} @input=${(e: any) => set({ base_dn: e.target.value })}>`)}</div>
          <div class="two">${f(t("Bind-Konto (nur lesen)"), html`<input placeholder="CN=svc-llmitmir,OU=Dienste,DC=example,DC=org" .value=${x.bind_dn || ""} @input=${(e: any) => set({ bind_dn: e.target.value })}>`)}
            ${f(t("Passwort"), secret(x.bind_password, (v) => set({ bind_password: v }), ""))}</div>
          ${f("Filter", html`<input class="code" .value=${x.user_filter || "(&(objectCategory=person)(objectClass=user))"} @input=${(e: any) => set({ user_filter: e.target.value })}>`)}
          <div class="two">${f(t("Attribut Anmeldename"), html`<input .value=${x.attr_username || "sAMAccountName"} @input=${(e: any) => set({ attr_username: e.target.value })}>`)}
            ${f(t("Anmeldeanbieter in Home Assistant"), html`<select @change=${(e: any) => set({ auth_provider: e.target.value })}>
              ${[...new Set(["command_line", ...(this.a.auth_providers || [])])].map((v: string) => html`<option value=${v} ?selected=${(x.auth_provider || "command_line") === v}>${v}${(this.a.auth_providers || []).includes(v) ? "" : t(" (nicht eingerichtet)")}</option>`)}</select>`)}</div></div>`)}
        ${row(t("Gruppen-Zuordnung"), t("Jede Gruppe: Wer drin ist, bekommt einen Benutzer – optional mit Admin-Rechten und Zugriff auf LLMitMir."), nothing, { stack: true })}
        ${maps.map((mp: any, j: number) => pad(html`<div class="row" style="flex-wrap:wrap;gap:10px">
          <input class="code" style="flex:1;min-width:240px" placeholder="CN=HA-Nutzer,OU=Gruppen,DC=example,DC=org" .value=${mp.group || ""}
            @input=${(e: any) => set({ mappings: maps.map((q: any, n: number) => (n === j ? { ...q, group: e.target.value } : q)) })}>
          <label class="row hint" style="gap:6px">${toggle(!!mp.admin, (on) => set({ mappings: maps.map((q: any, n: number) => (n === j ? { ...q, admin: on } : q)) }))} Admin</label>
          <label class="row hint" style="gap:6px">${toggle(mp.llmitmir !== false, (on) => set({ mappings: maps.map((q: any, n: number) => (n === j ? { ...q, llmitmir: on } : q)) }))} LLMitMir</label>
          <button class="iconbtn" title=${t("Entfernen")} @click=${() => set({ mappings: maps.filter((_: any, n: number) => n !== j) })}>${icon("trash", 16)}</button></div>`))}
        <div class="gfoot"><button class="btn ghost" @click=${() => set({ mappings: [...maps, { group: "", admin: false, llmitmir: true }] })}>${icon("plus", 14)} ${t("Gruppe hinzufügen")}</button></div>
        ${switchRow(t("Jede Nacht abgleichen"), t("Um 4:23 Uhr automatisch."), !!x.auto, (on) => set({ auto: on }))}
        ${row(t("Abgleich"), t("Erst der Probelauf zeigt, was sich ändern würde."),
          html`<button class="btn" ?disabled=${this.idmBusy} @click=${() => run(false)}>${icon("eye", 15)} ${t("Probelauf")}</button>
            <button class="btn danger" ?disabled=${this.idmBusy || !p || p.applied} @click=${() => run(true)}>${icon("check", 15)} ${t("Ausführen")}</button>`)}
        ${p ? pad(p.applied ? html`<b>${t("Ausgeführt:")}</b> ${Object.entries(p.counts || {}).map(([k, v]) => `${v}× ${label[k] || k}`).join(", ") || t("keine Änderung")}
            ${(p.errors || []).map((er: string) => html`<div class="hint" style="color:var(--lm-err)">${tb(er)}</div>`)}`
          : html`<b>${t("Probelauf:")}</b> ${t("{n} Personen im Verzeichnis, {m} Änderungen", { n: p.entries, m: p.actions.length })}
            ${p.actions.length ? html`<div class="tw" style="margin-top:8px"><table><tr><th>${t("Aktion")}</th><th>${t("Anmeldename")}</th><th>Name</th><th>${t("Grund")}</th></tr>
              ${p.actions.map((ac: any) => html`<tr><td>${label[ac.action] || ac.action}${ac.admin === true ? " (Admin)" : ac.admin === false && ac.action === "update" ? t(" (kein Admin)") : ""}</td>
                <td class="code">${ac.username}</td><td>${ac.name || ""}</td><td class="hint">${tb(ac.reason)}</td></tr>`)}</table></div>` : nothing}`) : nothing}
        ${pad(more(html`${t("Von Hand angelegte Benutzer bleiben unberührt, der letzte aktive Admin auch. Angemeldet wird mit dem Verzeichnis-Passwort über den HA-Anmeldeanbieter {p} mit einem LDAP-Skript (siehe Doku); MFA richten die Personen selbst ein.", { p: "command_line" })}`))}` : nothing}`,
      { desc: t("Optional: Benutzer automatisch aus dem Verzeichnis pflegen.") });
  }

  // ================================================================ Anbieter & Schlüssel
  private providers() {
    const a = this.a; const users = this.users();
    const lim = a.key_limits?.shared;
    const pv = (patch: any) => this.set("provider", { ...a.provider, ...patch });
    return html`
      ${group(t("Hauptanbieter"), html`
        ${row(t("Vorlage"), tb(a.presets[a.provider.preset]?.hint) || t("Voreinstellungen für bekannte OpenAI-kompatible Anbieter."),
          html`<select @change=${(e: any) => { const p = a.presets[e.target.value];
            pv({ preset: e.target.value, name: p.name, base_url: p.base_url || a.provider.base_url, transcription_model: p.transcription_model }); }}>
            ${Object.entries(a.presets).map(([k, p]: any) => html`<option value=${k} ?selected=${a.provider.preset === k}>${p.name}</option>`)}</select>`)}
        ${row(t("Anzeigename"), t("So heißt der Anbieter in der Oberfläche."), html`<input .value=${a.provider.name || ""} @input=${(e: any) => pv({ name: e.target.value })}>`)}
        ${row(t("Basis-URL"), t("OpenAI-kompatible Adresse, endet meist auf /v1."), html`<input class="code" .value=${a.provider.base_url} @input=${(e: any) => pv({ base_url: e.target.value })}>`)}
        ${row(t("Modell für Spracheingabe"), t("Für /audio/transcriptions."), html`<input .value=${a.provider.transcription_model || ""} @input=${(e: any) => pv({ transcription_model: e.target.value })}>`)}`,
        { desc: t("Kostenlos für die Personen, immer wählbar; nur seine Modelle wählt LLMitMir automatisch.") })}
      ${group(t("API-Schlüssel"), html`
        ${choices("km", [
          { value: "shared", label: t("Ein gemeinsamer Schlüssel"), desc: t("Alle nutzen denselben Schlüssel – und teilen sich dessen Limits (bei SAIA 800 Anfragen am Tag).") },
          { value: "per_user_admin", label: t("Admin trägt je Person einen Schlüssel ein"), desc: t("Jede Person hat eigene Limits; du verwaltest die Schlüssel zentral hier.") },
          { value: "per_user_own", label: t("Jede Person trägt ihren eigenen Schlüssel ein"), desc: t("In den persönlichen Einstellungen. Ohne Schlüssel kein Zugriff auf Modelle.") },
        ], a.key_mode, (k) => this.set("key_mode", k))}
        ${a.key_mode === "shared" ? row(t("Gemeinsamer Schlüssel"), lim?.limit_requests_day
            ? html`${t("Heute {a} verbraucht, diese Stunde {b}.", { a: fmtPct(1 - (lim.remaining_requests_day ?? lim.limit_requests_day) / lim.limit_requests_day),
                b: fmtPct(lim.limit_requests_hour ? 1 - (lim.remaining_requests_hour ?? lim.limit_requests_hour) / lim.limit_requests_hour : 0) })}${showAbsolute()
                ? ` ${t("({a} von {b} Anfragen heute)", { a: lim.limit_requests_day - (lim.remaining_requests_day ?? lim.limit_requests_day), b: lim.limit_requests_day })}` : ""}` : null,
          secret(a.shared_key, (v) => this.set("shared_key", v), "")) : nothing}
        ${a.key_mode === "per_user_admin" ? html`<div class="tw"><table><tr><th>${t("Person")}</th><th>${t("Schlüssel")}</th></tr>${users.map((u: any) => html`<tr><td>${u.name}</td>
          <td>${secret(a.user_keys[u.id], (v) => this.set("user_keys", { ...a.user_keys, [u.id]: v }))}</td></tr>`)}</table></div>` : nothing}`,
        { desc: t("Mit welchem Schlüssel Chats und Code-Sessions beim Hauptanbieter laufen.") })}
      ${this.taskKeyGroup()}
      ${this.providersGroup()}`;
  }
  private taskKeyGroup() {
    const a = this.a; const tm = a.task_key_mode || "same"; const tu = a.task_usage || {};
    return group(t("Schlüssel für geplante Aufgaben"), html`
      ${choices("tkm", [
        { value: "same", label: t("Gleicher Schlüssel wie für alles andere"), desc: t("Geplante Aufgaben teilen sich die Limits mit Chats und Code-Sessions.") },
        { value: "shared", label: t("Zentraler Aufgaben-Schlüssel für alle"), desc: t("Alle geplanten Aufgaben aller Personen laufen über einen eigenen Schlüssel – spontane Chats und Code-Sessions behalten ihr volles Kontingent.") },
        { value: "user", label: t("Jede Person entscheidet selbst"), desc: t("Ein Schlüssel für alles, ein eigener Aufgaben-Schlüssel oder der zentrale Aufgaben-Schlüssel (wenn du einen einträgst).") },
        { value: "own", label: t("Jede Person muss einen eigenen Schlüssel verwenden"), desc: t("Kein zentraler Schlüssel für Aufgaben. Wer bereits einen eigenen Schlüssel für Chats hat, darf denselben für alles nutzen – ein gemeinsamer Schlüssel gilt nie für Aufgaben.") },
      ], tm, (k) => this.set("task_key_mode", k))}
      ${tm === "shared" || tm === "user" ? row(tm === "user" ? t("Zentraler Aufgaben-Schlüssel (optional)") : t("Zentraler Aufgaben-Schlüssel"),
        tm === "shared" && !a.shared_task_key ? t("Solange kein Schlüssel eingetragen ist, nutzen Aufgaben den normalen Schlüssel.") : null,
        secret(a.shared_task_key, (v) => this.set("shared_task_key", v))) : nothing}
      ${tm === "own" ? html`${pad(html`<div class="hint">${icon("lock", 13)} ${t("Dabei wird ein bisher eingetragener zentraler Aufgaben-Schlüssel entfernt. Aufgaben, die noch auf ihm laufen, nutzen danach den eigenen Schlüssel der Person – fehlt der, meldet der Lauf das im Ergebnis.")}</div>`)}
        <div class="tw"><table><tr><th>${t("Person")}</th><th>${t("Eigener Aufgaben-Schlüssel")}</th></tr>
          ${this.users().map((u: any) => html`<tr><td>${u.name}</td>
            <td>${u.has_own_task_key ? html`<span class="chip ok">${icon("check", 13)} eingetragen</span>`
              : u.has_own_key ? html`<span class="chip">${t("nutzt den eigenen Schlüssel für alles")}</span>`
              : html`<span class="chip warn">${icon("alert", 13)} ${t("fehlt – keine Läufe")}</span>`}</td></tr>`)}</table></div>` : nothing}
      ${tu.central ? usageBlock({ title: t("Geplante Aufgaben auf dem zentralen Aufgaben-Schlüssel"), label: taskKeyLabel("shared"), accent: true,
          todayLabel: t("Alle Aufgaben aller Personen heute"), today: tu.central.today, limits: tu.central.limits, days: tu.central.days }) : nothing}
      ${tu.shared && (tm !== "shared" || !tu.central) ? usageBlock({ title: t("Geplante Aufgaben auf dem gemeinsamen Schlüssel"), label: t("gemeinsamer Schlüssel"),
          todayLabel: t("Alle Aufgaben aller Personen heute"), today: tu.shared.today, limits: tu.shared.limits, days: tu.shared.days,
          notes: [t("Nur Läufe geplanter Aufgaben; Chats und Code-Sessions auf diesem Schlüssel sind hier nicht mitgezählt.")] }) : nothing}`,
      { desc: t("Damit geplante Aufgaben nicht das Kontingent für spontane Chats aufbrauchen.") });
  }
  private setProv(pid: string, patch: any) { this.set("providers", this.a.providers.map((p: any) => (p.id === pid ? { ...p, ...patch } : p))); }
  private moveProv(i: number, dir: number) {
    const list = [...this.a.providers]; const j = i + dir; if (j < 0 || j >= list.length) return;
    [list[i], list[j]] = [list[j], list[i]]; this.set("providers", list);
  }
  private async refreshProv(pid: string) {
    if (!(await this.saved())) return;
    this.provBusy = pid;
    try { this.a = await store.api.ws("admin/provider_refresh", { provider_id: pid }); store.notify(t("Modelle abgerufen")); if (store.data) await store.load(); }
    catch (e: any) { store.notify(e.message); }
    this.provBusy = "";
  }
  private async removeProv(pid: string, label: string) {
    if (!(await this.saved())) return;
    const n = (this.a.providers.find((p: any) => p.id === pid)?.models || []).length;
    if (!(await confirmDialog(t("„{n}“ wirklich löschen? Zugang, Schlüssel und {c} abgerufene Modelle werden entfernt, ebenso ihre Freigaben, Preise und Gruppenzuordnungen. Bestehende Chats mit diesen Modellen lassen sich danach nicht mehr mit ihnen fortsetzen. Das kann nicht rückgängig gemacht werden.", { n: label, c: String(n) }), t("Löschen")))) return;
    this.provBusy = pid;
    try { this.a = await store.api.ws("admin/provider_remove", { provider_id: pid }); store.notify(t("Anbieter gelöscht")); if (store.data) await store.load(); }
    catch (e: any) { store.notify(e.message); }
    this.provBusy = "";
  }
  private providersGroup() {
    const a = this.a; const info = a.provider_info || {};
    const f = (lbl: string, el: any) => html`<label class="f"><span>${lbl}</span>${el}</label>`;
    return group(t("Reihenfolge und Notfall-Anbieter"), html`
      ${a.sdk === false ? pad(html`<div style="color:var(--lm-err)">${icon("alert", 16)} ${t("Das Python-Paket „anthropic“ fehlt noch – Home Assistant neu starten, damit es installiert wird.")}</div>`) : nothing}
      ${a.providers.map((p: any, i: number) => { const ext = p.id !== "main"; const st = p.state || {};
        return itemCard(html`<span class="step keep">${i + 1}</span><b class="grow">${ext ? tb(info[p.id]?.label) : `${a.provider.name || t("Hauptanbieter")} (${t("Hauptanbieter")})`}</b>
            <button class="iconbtn keep" title=${t("Nach oben")} ?disabled=${i === 0} @click=${() => this.moveProv(i, -1)}>${icon("up", 18)}</button>
            <button class="iconbtn keep" title=${t("Nach unten")} ?disabled=${i === a.providers.length - 1} @click=${() => this.moveProv(i, 1)}>${icon("arrowDown", 18)}</button>
            ${ext ? html`<button class="iconbtn keep" title=${t("Anbieter löschen")} ?disabled=${this.provBusy === p.id} @click=${() => this.removeProv(p.id, tb(info[p.id]?.label))}>${icon("trash", 18)}</button>` : nothing}
            ${ext ? html`<span class="keep">${toggle(!!p.enabled, (on) => this.setProv(p.id, { enabled: on }), { label: t("eingeschaltet") })}</span>` : nothing}`,
          !ext ? html`<div class="hint">${t("Einstellungen oben unter „Hauptanbieter“ und „API-Schlüssel“.")}</div>` : !p.enabled ? nothing : html`
          <div class="two">${f(t("Verfügbarkeit"), html`<select @change=${(e: any) => this.setProv(p.id, { mode: e.target.value })}>
              <option value="fallback" ?selected=${p.mode !== "always"}>${t("Nur im Notfall")}</option><option value="always" ?selected=${p.mode === "always"}>${t("Immer wählbar")}</option></select>`)}
            ${p.id === "foundry" ? f(t("Endpunkt (Ressourcenname oder Claude-Adresse)"), html`<input placeholder="https://<ressource>.services.ai.azure.com/anthropic" .value=${p.endpoint || ""}
              @input=${(e: any) => this.setProv(p.id, { endpoint: e.target.value })}>`) : f(t("API-Schlüssel (Anthropic Console)"), secret(p.key, (v) => this.setProv(p.id, { key: v }), "sk-ant-…"))}</div>
          ${p.id === "foundry" ? html`<div class="two">${f(t("API-Schlüssel der Foundry-Ressource"), secret(p.key, (v) => this.setProv(p.id, { key: v }), t("Schlüssel aus „Schlüssel und Endpunkt“")))}
            ${f(t("Weitere Deployment-Namen (optional, durch Komma getrennt)"), html`<input placeholder=${t("z. B. {x}", { x: "mein-claude-sonnet" })} .value=${(p.extra_models || []).join(", ")}
              @input=${(e: any) => this.setProv(p.id, { extra_models: e.target.value.split(",").map((x: string) => x.trim()).filter(Boolean) })}>`)}</div>
            ${more(html`${t("Endpunkt: der Name der Ressource oder die Claude-Adresse {url} (die Azure-OpenAI-Adresse derselben Ressource rechnet LLMitMir um). Foundry hat keine Modellliste: LLMitMir fragt jedes bekannte Claude-Modell (und die Namen oben) kostenlos per Token-Zählung ab und übernimmt die Deployments, die antworten. Nur „Hosted on Azure“-Deployments verlassen Azure nicht. Abgerechnet wird über die Azure-Rechnung zu den Anthropic-Listenpreisen.", { url: "https://<ressource>.services.ai.azure.com/anthropic" })}`)}`
            : html`<div class="hint">${t("Die Modellliste kommt direkt von der Anthropic-API. Abgerechnet wird über die Anthropic Console – dort am besten zusätzlich ein Ausgabenlimit setzen.")}</div>`}
          <div class="row" style="flex-wrap:wrap">
            <button class="btn" ?disabled=${this.provBusy === p.id} @click=${() => this.refreshProv(p.id)}>${this.provBusy === p.id ? html`<lm-spark size="16"></lm-spark>` : icon("retry", 16)} ${t("Modelle abrufen")}</button>
            <span class="hint">${(p.models || []).length} ${t("Modelle")}${p.models_at ? ` · ${t("abgerufen {x}", { x: fmtTime(p.models_at) })}` : ""}</span>
            ${st.blocked ? html`<span class="chip err">${icon("alert", 13)} ${t("gesperrt: {r} (noch {n} min)", { r: tb(st.reason), n: Math.ceil(st.blocked_for / 60) })}</span>`
              : st.last_ok ? html`<span class="chip ok">${icon("check", 13)} ${t("zuletzt erfolgreich {x}", { x: fmtTime(st.last_ok) })}</span>` : nothing}
            ${st.last_error && !st.blocked ? html`<span class="hint" style="color:var(--lm-err)">${tb(st.last_error)}</span>` : nothing}</div>`, ext && !p.enabled); })}
      ${pad(more(html`${t("Ein Anbieter mit „Nur im Notfall“ wird erst wählbar, wenn alle eingeschalteten Anbieter davor für die Person gerade nicht nutzbar sind (Limit erreicht, Schlüssel abgelehnt, Monatslimit verbraucht). „Immer wählbar“ heißt: im Modellmenü jederzeit auswählbar. LLMitMir nimmt externe Modelle nie von selbst – nur auf ausdrücklichen Wunsch oder wenn eine geplante Aufgabe im Notfall ausweichen darf.")} ${t("Wer welches Modell bekommt und die Preise legst du hier fest:")} ${this.tabLink("costs", t("Externe Modelle & Kosten"))}.`,
        t("Wie funktioniert die Reihenfolge?")))}`,
      { desc: t("Kostenpflichtige Anbieter für Claude (Microsoft Foundry, Anthropic) als Notfall hinter dem Hauptanbieter.") });
  }

  // ================================================================ Modelle
  private models() {
    const a = this.a; const users = this.users();
    const known = a.models.known || [];
    const defs = a.models.defaults || {};
    const live: Record<string, any> = Object.fromEntries((a.models_live || []).map((m: any) => [m.id, m]));
    const roles: [string, string, string][] = [["chat", t("Chats"), t("Normale Unterhaltungen.")], ["agent", t("Code und Aufgaben"), t("Längere Arbeit mit Werkzeugen.")],
      ["vision", t("Bilder und Scans lesen"), t("Wenn ein Bild, ein Scan oder ein PDF gelesen werden muss.")], ["sub", t("Teilaufgaben"), t("Sparsames Modell für abgezweigte Teilarbeit.")]];
    return html`
      ${group(t("Standardmodelle"), html`
        ${roles.map(([r, l, h]) => row(l, h, html`<select @change=${(e: any) => this.set("models", { ...a.models, defaults: { ...defs, [r]: e.target.value } })}>
          <option value="" ?selected=${!defs[r] || defs[r] === "auto"}>${t("Automatisch (derzeit {m})", { m: live[a.auto_models?.[r]]?.name || a.auto_models?.[r] || "–" })}</option>
          ${known.filter((m: any) => !isExternal(m, a.model_klassen)).map((m: any) => html`<option value=${m.id} ?selected=${defs[r] === m.id}>${m.name}</option>`)}</select>`))}
        ${switchRow(t("Neue Modelle automatisch freigeben"), t("Sobald der Anbieter ein neues Modell anbietet, steht es allen zur Verfügung."),
          a.models.auto_enable_new !== false, (on) => this.set("models", { ...a.models, auto_enable_new: on }))}
        ${pad(more(t("„Automatisch“ nimmt das am besten geeignete freigegebene Modell, das gerade nicht überlastet ist: Die Liste samt Auslastung wird alle drei Minuten neu geladen (zählt bei SAIA nicht zum Limit), neu erschienene Modelle werden anhand ihrer Vorgänger eingeschätzt. Hängt ein Modell im Chat, empfiehlt LLMitMir einen Wechsel; geplante Aufgaben mit automatischem Modell wechseln selbst.")))}`,
        { desc: t("Vorgaben für alle Personen; sie können in ihren Einstellungen eigene wählen.") })}
      ${this.groupsBlock(users)}
      ${this.mainExtGroup(users, known)}
      ${this.subchatsGroup(users)}`;
  }

  /** Teilaufgaben: Regler „Wie gern aufteilen?“, Automatik für kleine Kontexte, Grenzen (Standard und je Person). */
  private subchatsGroup(users: any[]) {
    const s = this.a.subchats; if (!s) return nothing;
    const def = s.defaults || {}; const code = s.code_defaults || {}; const per = s.users || {};
    const set = (patch: any) => this.set("subchats", { ...s, ...patch });
    const steps = [t("kaum"), t("selten"), t("normal"), t("oft"), t("sehr oft")];
    const lv = Number.isInteger(s.neigung) ? s.neigung : 2;
    const cols: [string, string, string][] = [["parallel", t("Gleichzeitig"), t("So viele Teilaufgaben einer Person arbeiten auf einmal (alle Ebenen zusammen); weitere warten.")],
      ["per_run_root", t("Je Antwort im Hauptchat"), t("So viele Teilaufgaben darf eine Antwort des Hauptchats starten.")],
      ["per_run_sub", t("Je Antwort in einer Teilaufgabe"), t("Zweite Ebene: so viele darf eine Teilaufgabe selbst starten (0 = keine).")],
      ["steps", t("Modellaufrufe je Teilaufgabe"), t("Danach meldet sie ein Teilergebnis.")]];
    const num = (v: string) => v === "" ? undefined : Number(v);
    const setUser = (uid: string, k: string, v: string) => {
      const u = { ...(per[uid] || {}) }; const n = num(v);
      if (n === undefined) delete u[k]; else u[k] = n;
      const all = { ...per }; if (Object.keys(u).length) all[uid] = u; else delete all[uid];
      set({ users: all });
    };
    return group(t("Teilaufgaben"), html`
      ${row(t("Wie gern aufteilen?"), html`${t("Wie deutlich das Modell zum Auslagern in Teilaufgaben angehalten wird und ab welcher Kontextfüllung es den Hinweis „lieber auslagern“ bekommt. Gilt für alle, die „Automatisch“ eingestellt haben.")}
          <b>${steps[lv]}</b>`,
        // Beschriftung links und rechts neben dem Regler, in einer Zeile (.ctl ist eine umbrechende Flex-Zeile)
        html`<div class="rng"><span class="hint">${steps[0]}</span><input type="range" min="0" max="4" step="1" .value=${String(lv)}
          aria-label=${t("Wie gern aufteilen?")} aria-valuetext=${steps[lv]} @input=${(e: any) => set({ neigung: Number(e.target.value) })}>
          <span class="hint">${steps[4]}</span></div>`)}
      ${switchRow(t("Bei kleinem Kontext eine Stufe höher"), t("Modelle mit kleinem Kontextfenster teilen dann früher auf, damit ihr Kontext klein bleibt. Nur Modelle des Hauptanbieters, nicht externe."),
        s.small_auto !== false, (on) => set({ small_auto: on }))}
      ${s.small_auto !== false ? row(t("Klein heißt unter"), t("Tokens Kontextfenster."), html`<input class="short" type="number" min="1000" step="1000" .value=${String(s.small_below || 32000)}
          @input=${(e: any) => set({ small_below: Number(e.target.value) })}>`) : nothing}
      ${cols.map(([k, l, h]) => row(l, h, html`<input class="short" type="number" min=${s.ranges?.[k]?.[0] ?? 0} max=${s.ranges?.[k]?.[1] ?? 400}
          placeholder=${String(code[k] ?? "")} .value=${def[k] != null && def[k] !== code[k] ? String(def[k]) : ""}
          @input=${(e: any) => set({ defaults: { ...def, [k]: num(e.target.value) ?? code[k] } })}>`))}
      ${pad(html`<div class="hint">${t("Abweichend je Person (leer = Standard). Sinnvoll, wenn jemand beim Anbieter ein höheres Rate-Limit hat.")}</div>`)}
      <div class="tw"><table><tr><th>${t("Person")}</th>${cols.map(([, l]) => html`<th class="num">${l}</th>`)}</tr>
        ${users.map((u: any) => html`<tr><td>${u.name}</td>${cols.map(([k]) => html`<td class="num"><input style="width:70px" type="number"
          placeholder=${String(def[k] ?? code[k] ?? "")} .value=${per[u.id]?.[k] != null ? String(per[u.id][k]) : ""}
          @input=${(e: any) => setUser(u.id, k, e.target.value)}></td>`)}</tr>`)}</table></div>`,
      { desc: t("Expertenansicht: Teilaufgaben laufen im Hintergrund, der Chat ist sofort wieder frei, und Teilaufgaben dürfen selbst einmal weiter aufteilen (höchstens zwei Ebenen).") });
  }
  // ---------------------------------------------------------------- Modellgruppen (modelgroups.ts, modelgroups.py)
  private mg(): Groups { const g = this.a.model_groups || {}; return { groups: g.groups || [], assign: g.assign || {}, order: g.order || [] }; }
  private catalog() {
    const live: Record<string, any> = Object.fromEntries((this.a.models_live || []).map((m: any) => [m.id, m]));
    return catalog(this.a.models?.known || [], this.a.ext_models || [], live, this.a.model_klassen);
  }
  /** Warum ein Modell des Hauptanbieters als extern gilt: Angabe des Anbieters oder Einstufung unter „Modellzulassung“. */
  private externGrund(forwarded: boolean, klasse?: string) {
    return forwarded ? t("leitet an einen kommerziellen Anbieter weiter")
      : klasse === "unklar" ? t("Klasse „unklar“ laut Modellzulassung, gilt wie extern") : t("in der Modellzulassung als extern eingestuft");
  }
  private unassignedCount() { return this.a ? adminView(this.mg(), this.catalog()).unassigned.length : 0; }
  private setMg(next: Groups, o: { later?: boolean; confirmed?: boolean } = {}) { this.set("model_groups", next, o); }
  private async dropGroup(id: string, name: string) {
    if (!(await confirmDialog(t("Gruppe „{n}“ löschen? Ihre Modelle stehen danach unter „Nicht zugeordnet“.", { n: name }), t("Löschen")))) return;
    this.setMg(removeGroup(this.mg(), id), { confirmed: true });
  }
  /** Ziehen: ein Modell auf eine Gruppe (oder „Nicht zugeordnet“), eine Gruppe auf eine andere (Reihenfolge). */
  private dropOn(gid: string | null, gi: number) {
    if (this.mDrag) this.placeDragged(gid, null);
    else if (this.gDrag >= 0 && gi >= 0) this.setMg(moveGroup(this.mg(), this.gDrag, gi), { later: true });
    this.mDrag = ""; this.gDrag = -1;
  }
  /** Gezogenes Modell in Gruppe `gid` vor `before` legen (null = ans Ende) – Reihenfolge und Gruppe in einem Schritt. */
  private placeDragged(gid: string | null, before: string | null) {
    const key = this.mDrag; this.mDrag = "";
    if (key) this.setMg(placeModel(this.mg(), this.catalog(), key, gid, before));
  }
  private dropZone(gid: string | null, gi: number) {
    return {
      over: (e: DragEvent) => { if (this.mDrag || (this.gDrag >= 0 && gi >= 0)) { e.preventDefault(); (e.currentTarget as HTMLElement).classList.add("over"); } },
      leave: (e: DragEvent) => (e.currentTarget as HTMLElement).classList.remove("over"),
      drop: (e: DragEvent) => { e.preventDefault(); (e.currentTarget as HTMLElement).classList.remove("over"); this.dropOn(gid, gi); },
    };
  }
  private modelRow(m: any, gid: string | null) {
    const a = this.a; const off = !m.billed && !(a.models?.enabled || []).includes(m.key);
    // Ein anderes Modell auf diese Zeile ziehen: es landet davor (D1); auf den freien Platz der Gruppe: ans Ende
    const over = (e: DragEvent) => { if (this.mDrag && this.mDrag !== m.key) { e.preventDefault(); e.stopPropagation(); (e.currentTarget as HTMLElement).classList.add("before"); } };
    return html`<button class="mgr ${off ? "off" : ""}" draggable="true" title=${t("Klicken für Details, ziehen zum Verschieben")}
      @dragstart=${(e: DragEvent) => { this.mDrag = m.key; e.dataTransfer?.setData("text/plain", m.key); }} @dragend=${() => { this.mDrag = ""; }}
      @dragover=${over} @dragleave=${(e: DragEvent) => (e.currentTarget as HTMLElement).classList.remove("before")}
      @drop=${(e: DragEvent) => { if (!this.mDrag) return; e.preventDefault(); e.stopPropagation(); (e.currentTarget as HTMLElement).classList.remove("before"); this.placeDragged(gid, m.key); }}
      @click=${() => { void this.openModel(m.key); }}>
      ${m.billed ? icon("euro", 14) : m.external ? icon("external", 14) : loadDot(m)}<span class="nm">${m.name}</span>
      ${m.new ? html`<span class="chip accent">${t("neu")}</span>` : nothing}
      ${m.billed ? html`<span class="chip">${m.provider_name}</span>` : html`<span class="chip" title=${a.provider?.base_url || ""}>${a.provider?.name || t("Hauptanbieter")}</span>`}
      ${!m.billed && m.external ? html`<span class="chip warn" title=${this.externGrund(m.forwarded, m.klasse)}>${m.klasse === "unklar" ? t("unklar") : t("extern")}</span>` : nothing}
      ${off ? html`<span class="chip">${t("aus")}</span>` : nothing}
      ${a.models?.defaults && Object.values(a.models.defaults).includes(m.key) ? html`<span class="chip">${t("Standard")}</span>` : nothing}</button>`;
  }
  private groupsBlock(users: any[]) {
    const mg = this.mg(); const v = adminView(mg, this.catalog());
    const z = (gid: string | null, gi: number) => this.dropZone(gid, gi);
    const una = z(null, -1);
    return html`${group(t("Modellgruppen"), html`<div class="mgs">
      ${v.unassigned.length ? html`<div class="mgc una" @dragover=${una.over} @dragleave=${una.leave} @drop=${una.drop}>
        <div class="mgh">${icon("alert", 16)}<b class="grow">${t("Nicht zugeordnet ({n})", { n: v.unassigned.length })}</b><span class="hint">${t("bitte einer Gruppe zuordnen – im Chat stehen sie bis dahin unter „Weitere“")}</span></div>
        <div class="mgl">${v.unassigned.map(m => this.modelRow(m, null))}</div></div>` : nothing}
      ${v.groups.map(({ group: g, models }, gi) => { const dz = z(g.id, gi);
        return html`<div class="mgc ${this.gDrag === gi ? "drag" : ""}" @dragover=${dz.over} @dragleave=${dz.leave} @drop=${dz.drop}>
          <div class="mgh">
            <span class="grip" draggable="true" title=${t("Ziehen zum Umsortieren")} @dragstart=${(e: DragEvent) => { this.gDrag = gi; e.dataTransfer?.setData("text/plain", g.id); }} @dragend=${() => { this.gDrag = -1; }}>${icon("mdi:drag-vertical", 20)}</span>
            <input class="mgname" aria-label=${t("Name der Gruppe")} .value=${g.name} @input=${(e: any) => this.setMg(patchGroup(this.mg(), g.id, { name: e.target.value }))}>
            <span class="hint">${models.length}</span>
            <span class="mgact">
              <button class="btn ghost" title=${t("Wer darf die Modelle dieser Gruppe nutzen?")} ?disabled=${!models.length} @click=${() => { this.grpAccess = g.id; }}>${icon("user", 16)} ${t("Wer darf?")}</button>
              <!-- „eingeklappt“ entfällt: Im Chat öffnet jede Gruppe ein Untermenü (D4) -->
              <button class="iconbtn" title=${t("Nach oben")} ?disabled=${gi === 0} @click=${() => this.setMg(moveGroup(this.mg(), gi, gi - 1), { later: true })}>${icon("up", 16)}</button>
              <button class="iconbtn" title=${t("Gruppe löschen")} @click=${() => this.dropGroup(g.id, g.name)}>${icon("trash", 16)}</button></span></div>
          <div class="mghint"><input placeholder=${t("Hinweis im Modellmenü (optional), z. B. „Für schwierige Aufgaben“")} .value=${g.hint || ""}
            @input=${(e: any) => this.setMg(patchGroup(this.mg(), g.id, { hint: e.target.value }))}></div>
          ${models.length ? html`<div class="mgl">${models.map(m => this.modelRow(m, g.id))}</div>`
            : html`<div class="hint mgempty">${t("Leer – Modelle hierher ziehen. Leere Gruppen erscheinen im Chat nicht.")}</div>`}</div>`; })}
      </div>
      ${pad(more(t("Gruppen ordnen nur das Modellmenü im Chat: in dieser Reihenfolge, je Gruppe ein Untermenü mit Hinweistext. Innerhalb einer Gruppe legst du die Reihenfolge per Ziehen fest; noch nie gezogene Modelle stehen dahinter, günstigste zuerst, dann die geeignetsten. Wer ein Modell nutzen darf, steht weiter je Person und Modell; „Wer darf?“ an einer Gruppe setzt das nur für alle ihre Modelle auf einmal. Automatik, Notfall-Reihenfolge und Monatslimits hängen nicht von den Gruppen ab. Neue Modelle stehen zuerst unter „Nicht zugeordnet“.")))}`,
      { desc: t("Klick auf ein Modell zeigt alles dazu. Ziehen verschiebt es in eine andere Gruppe oder an eine andere Stelle."),
        aside: html`<div class="row" style="gap:6px"><button class="btn" @click=${() => this.setMg(addGroup(this.mg(), t("Neue Gruppe")))}>${icon("plus", 16)} ${t("Gruppe")}</button>
          <button class="btn" @click=${this.refresh} ?disabled=${this.loading}>${this.loading ? html`<lm-spark size="16"></lm-spark>` : icon("retry", 16)} ${t("Liste laden")}</button></div>` })}
      ${this.modelPopup(users)}${this.groupAccessPopup(users)}`;
  }
  /** Alles zu einem Modell an einer Stelle (Q9). Auf dem Handy füllt das Popup den Bildschirm; „Gruppe“ ersetzt dort das Ziehen.
   *  Anders als der Rest des Admins speichert das Popup nicht automatisch, sondern mit „Speichern“ (D2): Änderungen stehen
   *  bis dahin in `mdraft` (Bereiche models, model_groups, billing, model_access). */
  private modelPopup(users: any[]) {
    const d = this.mdraft; const m = this.mdlOpen && d ? this.catalog().find(x => x.key === this.mdlOpen) : null;
    if (!m) return html`<lm-popup .open=${false} label="" @close=${() => this.closeModel()}></lm-popup>`;
    const a = { ...this.a, ...d };
    const mg: Groups = { groups: a.model_groups?.groups || [], assign: a.model_groups?.assign || {}, order: a.model_groups?.order || [] };
    const everyone = users.map((u: any) => u.id); const acc = a.model_access || {};
    const enabled = new Set<string>(a.models?.enabled || []); const q = m.quality || {}; const l = load(m);
    const b = a.billing || {}; const ov = (b.prices || {})[m.key] || {};
    const origin = m.billed ? m.provider_name : (a.provider?.name || t("Hauptanbieter"));
    const set = (k: string, v: any) => { this.mdraft = { ...this.mdraft, [k]: v }; };
    const dirty = this.modelDirty();
    return html`<lm-popup open closable place="center" label=${m.name} width="620px" height="fit-content" @close=${() => this.closeModel()}><div class="mpop">
      <div class="mph"><h3>${m.name}</h3></div>
      <div class="hint"><span class="chip">${origin}</span> ${m.key}${m.billed ? ` · ${t("extern, kostenpflichtig")}` : m.external ? ` · ${this.externGrund(m.forwarded, m.klasse)}` : ""}</div>
      ${m.billed ? nothing : switchRow(t("Freigegeben"), t("Ausgeschaltet bietet LLMitMir das Modell niemandem an."), enabled.has(m.key),
        (on) => { const s2 = new Set(enabled); on ? s2.add(m.key) : s2.delete(m.key); set("models", { ...a.models, enabled: [...s2] }); })}
      ${row(t("Gruppe"), null, html`<select @change=${(e: any) => set("model_groups", { ...a.model_groups, ...moveModel(mg, m.key, e.target.value || null) })}>
        <option value="" ?selected=${!mg.assign[m.key]}>${t("Nicht zugeordnet")}</option>
        ${mg.groups.map(g => html`<option value=${g.id} ?selected=${mg.assign[m.key] === g.id}>${g.name}</option>`)}</select>`)}
      ${m.billed ? row(t("Preise"), t("€ je Million Tokens; leer = Listenpreis."), html`<span class="row" style="gap:6px">
          <input style="width:84px" inputmode="decimal" aria-label=${t("Lesen €/Mio.")} placeholder=${m.price ? decStr(m.price.in) : "?"} .value=${ov.in != null ? decStr(ov.in) : ""} @input=${(e: any) => set("billing", withPrice(b, m.key, "in", e.target.value))}>
          <input style="width:84px" inputmode="decimal" aria-label=${t("Schreiben €/Mio.")} placeholder=${m.price ? decStr(m.price.out) : "?"} .value=${ov.out != null ? decStr(ov.out) : ""} @input=${(e: any) => set("billing", withPrice(b, m.key, "out", e.target.value))}></span>`)
        : row(t("Kontext"), a.learned_context?.[m.key] ? t("Server: {n}", { n: Number(a.learned_context[m.key]).toLocaleString(dateLocale()) }) : t("Leer = Angabe des Anbieters."),
          html`<input type="number" style="width:120px" placeholder=${String(a.known_context?.[m.key] || 128000)} .value=${a.models.context?.[m.key] ?? ""}
            @input=${(e: any) => set("models", { ...a.models, context: { ...(a.models.context || {}), [m.key]: e.target.value ? Number(e.target.value) : undefined } })}>`)}
      ${(a.effort_levels?.[m.key] || []).length ? row(t("Effort (Standard)"), t("Gilt, bis jemand im Chat etwas anderes wählt."),
        html`<select @change=${(e: any) => set("models", { ...a.models, effort: { ...(a.models.effort || {}), [m.key]: e.target.value || undefined } })}>
          <option value="" ?selected=${!a.models.effort?.[m.key]}>${m.billed ? t("Wie bisher (Chat mittel, Code hoch)") : t("Vom Anbieter")}</option>
          ${a.effort_levels[m.key].map((v: string) => html`<option value=${v} ?selected=${a.models.effort?.[m.key] === v}>${({ low: t("Niedrig"), medium: t("Mittel"), high: t("Hoch") } as Record<string, string>)[v] || v}</option>`)}</select>`) : nothing}
      <div><div class="sl1">${t("Wer darf es nutzen?")}</div><div class="acc" style="margin-top:6px">${users.map((u: any) => html`<label>${toggle(allowed(acc, m.key, u.id, m.external),
        (on) => set("model_access", setAccess(acc, m.key, u.id, on, m.external, everyone)), { label: `${u.name}: ${m.name}` })}${u.name}</label>`)}</div></div>
      <div class="hint">${m.billed ? nothing : html`${t("Eignung")} ${q.chat || "–"} / ${q.agent || "–"} / ${q.vision || "–"} / ${q.sub || "–"} · `}${(m.input || []).join(", ")} → ${(m.output || []).join(", ")}${m.billed ? nothing : html` · ${t("Auslastung")} ${l ? l.text : "–"}`}</div>
      <div class="mfoot"><span class="hint grow">${dirty ? t("Noch nicht gespeichert") : nothing}</span>
        <button class="btn" @click=${() => this.closeModel()}>${t("Abbrechen")}</button>
        <button class="btn primary" ?disabled=${!dirty || this.mBusy} @click=${() => this.saveModel()}>${icon("check", 16)} ${t("Speichern")}</button></div>
    </div></lm-popup>`;
  }
  /** Bereiche, die das Modell-Popup bearbeitet. */
  private static MODEL_KEYS = ["models", "model_groups", "billing", "model_access"];
  /** Modell-Popup öffnen: erst Ausstehendes speichern, dann einen Entwurf vom gespeicherten Stand anlegen. */
  private async openModel(key: string) {
    await this.saver.flush();
    this.mdraft = Object.fromEntries(AdminPage.MODEL_KEYS.map(k => [k, JSON.parse(JSON.stringify(this.a[k] ?? null))]));
    this.mdlOpen = key;
  }
  private modelDirty(): boolean {
    const d = this.mdraft; return !!d && AdminPage.MODEL_KEYS.some(k => !same(d[k], this.a[k] ?? null));
  }
  /** Ungespeicherte Änderungen im Modell-Popup: das Popup für Einstellungen und Admin fragt vor dem Schließen nach. */
  get unsavedChanges() { return !!this.mdlOpen && this.modelDirty(); }
  /** Schließen (X, Escape, Abbrechen, Klick daneben): bei Änderungen erst fragen. */
  private async closeModel() {
    if (this.modelDirty() && !(await confirmDialog(t("Ungespeicherte Änderungen verwerfen?"), t("Verwerfen"), t("Weiter bearbeiten")))) return;
    this.mdlOpen = ""; this.mdraft = null;
  }
  /** „Speichern“: alle geänderten Bereiche in einem Aufruf, mit Version je Bereich; Heikles fragt wie sonst nach. */
  private async saveModel() {
    const d = this.mdraft; if (!d || this.mBusy) return;
    const config: Record<string, any> = {}; const base: Record<string, number> = {};
    for (const k of AdminPage.MODEL_KEYS) {
      if (same(d[k], this.a[k] ?? null)) continue;
      const [sec, val] = adminSection(k, d[k]); config[sec] = val; base[sec] = this.a.revisions?.[sec] || 0;
    }
    if (!Object.keys(config).length) { this.mdlOpen = ""; this.mdraft = null; return; }
    this.mBusy = true;
    try {
      let view: any;
      try { view = await store.api.ws("admin/save", { config, base }); }
      catch (e: any) {
        if (e?.code !== "confirm") throw e;
        if (!(await confirmDialog(confirmText(e.message || ""), t("Bestätigen")))) return;
        view = await store.api.ws("admin/save", { config, base, confirmed: true });
      }
      const keep = Object.fromEntries(this.saver.dirtyKeys.map(x => [x, this.a[x]]));
      this.a = { ...view, ...keep }; this.mdlOpen = ""; this.mdraft = null;
      store.notify(t("Gespeichert"));
      window.dispatchEvent(new CustomEvent("llmitmir-admin-saved"));
      if (store.data) void store.load();
    } catch (e: any) {
      store.notify(e?.message || String(e));
      if (e?.code === "conflict") { this.mdlOpen = ""; this.mdraft = null; void this.load(true); }
    } finally { this.mBusy = false; }
  }
  /** Freigabe für alle Modelle einer Gruppe auf einmal – gespeichert wird weiter je Person und Modell. */
  private groupAccessPopup(users: any[]) {
    const g = this.mg().groups.find(x => x.id === this.grpAccess);
    const close = () => { this.grpAccess = ""; };
    if (!g) return html`<lm-popup .open=${false} label="" @close=${close}></lm-popup>`;
    const models = adminView(this.mg(), this.catalog()).groups.find(x => x.group.id === g.id)?.models || [];
    const everyone = users.map((u: any) => u.id);
    return html`<lm-popup open closable place="center" label=${g.name} width="520px" height="fit-content" @close=${close}><div class="mpop">
      <div class="mph"><h3>${t("Freigabe: {g}", { g: g.name })}</h3></div>
      <div class="hint">${t("Schaltet alle {n} Modelle der Gruppe für eine Person ein oder aus. Einzelne Modelle änderst du im Modell selbst.", { n: models.length })}</div>
      <div class="acc">${users.map((u: any) => { const st = accessState(this.a.model_access || {}, models, u.id);
        return html`<label>${toggle(st === "all", (on) => this.set("model_access", groupAccess(this.a.model_access || {}, models, u.id, on, everyone)), { label: `${u.name}: ${g.name}` })}${u.name}${st === "some" ? html` <span class="hint">(${t("teilweise")})</span>` : nothing}</label>`; })}</div>
    </div></lm-popup>`;
  }
  private setPrice(key: string, k: string, v: string) { this.set("billing", withPrice(this.a.billing || {}, key, k, v)); }
  updated() {
    centerActiveNav(this.renderRoot);
  }
  /** Models the main provider marks as external (SAIA forwards them to commercial vendors): released per person, like
   *  the billed external models – but without prices, LLMitMir cannot know them. */
  private mainExtGroup(users: any[], known: any[]) {
    const klassen = this.a.model_klassen || {};
    const models = known.filter((m: any) => isExternal(m, klassen) && !m.gone);
    if (!models.length) return nothing;
    const acc = this.a.model_access || {};
    const setAcc = (key: string, uid: string, on: boolean) => {
      const cur = new Set<string>(acc[key] || []); on ? cur.add(uid) : cur.delete(uid);
      this.set("model_access", { ...acc, [key]: [...cur] });
    };
    return group(t("Externe Modelle des Hauptanbieters"), html`<div class="tw"><table class="matrix"><tr><th>${t("Modell")}</th>${users.map((u: any) => html`<th>${u.name}</th>`)}</tr>
        ${models.map((m: any) => html`<tr><td>${m.name}<div class="hint">${m.id}${m.external ? nothing : ` · ${this.externGrund(false, klassen[m.id])}`}</div></td>
          ${users.map((u: any) => html`<td>${toggle((acc[m.id] || []).includes(u.id), (on) => setAcc(m.id, u.id, on), { label: `${u.name}: ${m.name}` })}</td>`)}</tr>`)}</table></div>
      ${pad(more(t("LLMitMir behandelt sie wie die kostenpflichtigen externen Modelle: nie automatisch gewählt, nur für hier angehakte Personen, erst nach deren Zustimmung, Zugänge nur mit Freigabe für externe Modelle, Projekte lassen sich sperren. Kosten bucht LLMitMir für sie nicht – wie und zu welchem Preis der Anbieter sie einkauft, ist nicht bekannt; sie zählen zum normalen Kontingent.")))}`,
      { desc: t("Vom Anbieter weitergeleitet oder unter „Modellzulassung“ als extern oder unklar eingestuft. Nur angehakte Personen dürfen sie nutzen.") });
  }

  // ================================================================ Externe Modelle & Kosten
  private costs() {
    const users = this.users();
    const ext = this.extModelsGroup(users); const costs = this.costsGroup(users);
    if (ext === nothing && costs === nothing) return empty("euro", html`${t("Noch keine kostenpflichtigen Anbieter eingerichtet. Schalte Microsoft Foundry oder die Anthropic-API ein und rufe die Modelle ab – dann legst du hier Preise, Freigaben und Monatslimits fest.")} ${this.tabLink("providers", t("Anbieter & Schlüssel"))}`);
    return html`${ext}${costs}`;
  }
  private extModelsGroup(users: any[]) {
    const a = this.a; const b = a.billing || {}; const models = a.ext_models || [];
    if (!models.length) return nothing;
    const acc = a.model_access || {};
    const setAcc = (key: string, uid: string, on: boolean) => {
      const cur = new Set<string>(acc[key] || []); on ? cur.add(uid) : cur.delete(uid);
      this.set("model_access", { ...acc, [key]: [...cur] });
    };
    const setPrice = (key: string, k: string, v: string) => this.setPrice(key, k, v);
    const sorted = [...models].sort((x: any, y: any) => (x.blended || 0) - (y.blended || 0));
    return group(t("Preise und Freigaben"), html`
      <div class="tw"><table class="matrix"><tr><th>${t("Modell")}</th><th class="num">${t("Lesen €/Mio.")}</th><th class="num">${t("Schreiben €/Mio.")}</th>${users.map((u: any) => html`<th>${u.name}</th>`)}</tr>
        ${sorted.map((m: any) => { const ov = (b.prices || {})[m.key] || {}; const p = m.price;
          return html`<tr><td>${m.name}<div class="hint"><span class="chip">${m.provider_name}</span> ${m.id}${p ? "" : html` · <span style="color:var(--lm-err)">${t("Preis fehlt")}</span>`}</div></td>
            <td class="num"><input style="width:84px" inputmode="decimal" placeholder=${p ? decStr(p.in) : "?"} .value=${ov.in != null ? decStr(ov.in) : ""} @input=${(e: any) => setPrice(m.key, "in", e.target.value)}></td>
            <td class="num"><input style="width:84px" inputmode="decimal" placeholder=${p ? decStr(p.out) : "?"} .value=${ov.out != null ? decStr(ov.out) : ""} @input=${(e: any) => setPrice(m.key, "out", e.target.value)}></td>
            ${users.map((u: any) => html`<td>${toggle((acc[m.key] || []).includes(u.id), (on) => setAcc(m.key, u.id, on), { label: `${u.name}: ${m.name}` })}</td>`)}</tr>`; })}</table></div>
      ${row(t("Umrechnungskurs USD → EUR"), t("Für die Anthropic-Listenpreise."), html`<input class="short" inputmode="decimal" .value=${decStr(b.usd_eur ?? 0.86)}
          @input=${(e: any) => this.set("billing", { ...b, usd_eur: e.target.value.replace(",", ".") })}>`)}
      ${row(t("Ersatzmodell für Notfälle"), t("Für die einfache Ansicht und geplante Aufgaben."), html`<select @change=${(e: any) => this.set("billing", { ...b, fallback_model: e.target.value })}>
          <option value="" ?selected=${!b.fallback_model}>${t("Das günstigste freigegebene Modell")}</option>
          ${sorted.map((m: any) => html`<option value=${m.key} ?selected=${b.fallback_model === m.key}>${m.name} (${m.provider_name})</option>`)}</select>`)}
      ${pad(more(t("Preise in € je Million Tokens; leer = Anthropic-Listenpreis umgerechnet mit dem Kurs. Ohne Preis wird ein Modell niemandem angeboten (keine Abrechnung möglich). Die Personen sehen die Modelle vom günstigsten zum teuersten. Cache-Preise leitet LLMitMir aus dem Lesepreis ab (Listenpreise: genau nach Anthropic). Jede Anfrage wird mit dem Preis gebucht, der in dem Moment galt – spätere Preisänderungen ändern die Vergangenheit nicht.")))}`,
      { desc: t("Ein externes Modell bekommt nur, wer hier angehakt ist und unten ein Monatslimit über 0 € hat.") });
  }
  private costsGroup(users: any[]) {
    const a = this.a; const b = a.billing || {}; const costs = a.costs || {};
    if (!(a.providers || []).some((p: any) => p.id !== "main" && p.enabled) && !Object.values(costs).some((c: any) => c.months?.some((m: any) => m.eur > 0))) return nothing;
    const limits = b.limits || {};
    const all = users.map((u: any) => costs[u.id]?.months || []);
    const max = Math.max(0.01, ...all.flat().map((m: any) => m.eur));
    const total = all.reduce((sum: number, ms: any[]) => sum + (ms[ms.length - 1]?.eur || 0), 0);
    const monthLabel = (k: string) => { const [y, m] = k.split("-"); return `${m}/${y.slice(2)}`; };
    return group(t("Kosten und Monatslimits"), html`
      ${row(t("Standard-Limit je Person"), t("€ je Monat. 0 € = keine externen Modelle."), html`<input class="short" inputmode="decimal" .value=${decStr(b.limit_default ?? 0)}
        @input=${(e: any) => this.set("billing", { ...b, limit_default: e.target.value.replace(",", ".") })}> <span class="hint">€</span>`)}
      <div class="tw"><table><tr><th>${t("Person")}</th><th class="num">${t("Limit €/Monat")}</th><th class="num">${t("Dieser Monat")}</th><th>${t("Letzte 12 Monate")}</th><th class="num">${t("Gesamt")}</th></tr>
        ${users.map((u: any, i: number) => { const ms = all[i]; const cur = ms[ms.length - 1] || {}; const sum = ms.reduce((x: number, m: any) => x + m.eur, 0);
          const lim = costs[u.id]?.limit || 0;
          return html`<tr><td>${u.name}</td>
            <td class="num"><input style="width:90px" inputmode="decimal" placeholder=${decStr(b.limit_default || 0)} .value=${limits[u.id] != null ? decStr(limits[u.id]) : ""}
              @input=${(e: any) => { const l = { ...limits }; if (e.target.value === "") delete l[u.id]; else l[u.id] = e.target.value.replace(",", "."); this.set("billing", { ...b, limits: l }); }}></td>
            <td class="num">${fmtEur(cur.eur || 0)}${lim ? html`<div class="hint">${Math.round(100 * (cur.eur || 0) / lim)} %</div>` : nothing}</td>
            <td><div class="mbars">${ms.map((m: any) => html`<div title="${monthLabel(m.month)}: ${fmtEur(m.eur)} · ${m.requests} ${t("Anfragen")} · ${fmtNum(m.input + m.output + m.cache_read + m.cache_write)} ${t("Tokens")}${m.task_eur ? ` · ${t("davon Aufgaben {x}", { x: fmtEur(m.task_eur) })}` : ""}"
              style="height:${Math.max(1, (m.eur / max) * 32)}px"></div>`)}</div></td>
            <td class="num">${fmtEur(sum)}</td></tr>`; })}
        <tr><td><b>${t("Alle")}</b></td><td></td><td class="num"><b>${fmtEur(total)}</b></td><td></td><td></td></tr></table></div>`,
      { desc: t("Jede Anfrage an ein externes Modell wird mit Tokens und Kosten erfasst. Ist das Limit erreicht, sind externe Modelle für die Person bis zum Monatsersten gesperrt.") });
  }

  // ================================================================ Zugänge & Konnektoren
  private credentials() { return html`${this.credPolicyGroup()}${this.connectorsGroup()}`; }
  private credPolicyGroup() {
    const a = this.a; const cp = a.credentials_policy || {}; const sc = a.cred_scopes || {};
    const rows = this.users().filter((u: any) => sc[u.id]);
    const setCp = (k: string, v: boolean) => this.set("credentials_policy", { ...cp, [k]: v });
    return group(t("Regeln für Zugänge"), html`
      ${switchRow(t("Eigene Zugänge ohne Konnektor erlauben"), t("Aus: Neue Systeme lassen sich nur noch über Konnektoren verbinden. Vorhandene eigene Zugänge bleiben nutzbar."),
        cp.free_credentials !== false, (on) => setCp("free_credentials", on))}
      ${switchRow(t("Chats mit internen Daten für externe Modelle sperren"), html`${t("Empfohlen. Sobald ein Chat interne Daten enthält, nimmt er samt Teilaufgaben kein externes Modell mehr an – auch nicht als Notfall.")} ${more(t("An (empfohlen): Sobald in einem Chat ein Zugang ohne Freigabe für externe Modelle benutzt, eine Datenregel nur für interne Modelle durchgelassen oder ein Skill „nur für interne Modelle“ geladen wurde, nimmt dieser Chat samt Teilaufgaben kein externes Modell mehr an – auch nicht als Notfall-Ausweichmodell. Aus: Wie bisher werden beim Wechsel nur die Ergebnisse solcher Zugänge aus dem Verlauf entfernt; was ein Modell daraus geschrieben hat (Antworten, Dateien, Ergebnisse von Teilaufgaben), geht mit."))}`,
        cp.lock_chats !== false, (on) => setCp("lock_chats", on))}
      ${switchRow(html`${t("Zentrale Systemzugänge erlauben")} <span class="chip warn">${t("nur im Notfall")}</span>`, t("Aus: Zugänge der Art „zentraler Systemzugang“ lassen sich nicht anlegen, vorhandene sind gesperrt – kein Modell sieht oder nutzt sie."),
        !!cp.allow_central, (on) => setCp("allow_central", on))}
      ${rows.length ? html`<div class="tw"><table><tr><th>${t("Person")}</th><th class="num">eigene</th><th class="num">${t("persönliche")}</th><th class="num">zentrale</th><th class="num">${t("ohne Art")}</th></tr>
        ${rows.map((u: any) => html`<tr><td>${u.name}</td><td class="num">${sc[u.id].dedicated}</td><td class="num">${sc[u.id].personal}</td>
          <td class="num" style=${sc[u.id].central ? "color:var(--lm-warn)" : ""}>${sc[u.id].central}</td><td class="num">${sc[u.id].none}</td></tr>`)}</table></div>
        ${pad(html`<div class="hint">${t("Gezählt werden die Personen, die LLMitMir seit dem letzten Start benutzt haben. Inhalte der Zugänge siehst du hier nicht.")}</div>`)}` : nothing}`,
      { desc: t("Personen sollen eigene Zugänge in ihrem Nutzerkontext verwenden (App-Passwort, eigener Token mit minimalen Rechten) – keine persönlichen Anmeldedaten und keine zentralen Systemzugänge. Jeder Zugang braucht in jedem Chat die Freigabe der Person.") });
  }
  /** Konnektoren: Vorlagen für Zugänge, die jede Person mit dem eigenen Konto verbindet (connectors.py).
   *  Übersicht als Kacheln wie auf der Seite der Personen; ein Klick öffnet den Konnektor zum Bearbeiten. */
  private connectorsGroup() {
    const list: any[] = this.a.connectors || [];
    const types: Record<string, any> = store.data?.credential_types || {};
    const desc = html`${t("Vorbereitete Anbindungen: Du legst Typ, feste Felder und erlaubte Server fest, jede Person verbindet auf der Seite „Konnektoren“ nur ihr eigenes Konto – auch mehrfach.")}
      ${more(t("Daraus entsteht je Verbindung ein Zugang im Nutzerkontext der Person. Eingerichtet wird in einem geführten Chat: Das Modell folgt deiner Einrichtungsanleitung Schritt für Schritt, Passwörter und Tokens trägt die Person in ein Formular ein, das das Modell nie sieht. Danach wählt sie, wofür der Zugang verwendet werden darf, und kann einen Skill hinterlegen. Beim Nextcloud Login Flow meldet sich die Person im Browser bei der Nextcloud an, und LLMitMir bekommt ein eigenes App-Passwort. Die Anleitung für das Modell gilt bei jeder Arbeit mit einem verbundenen Zugang. Ausgeschaltete Konnektoren sperren ihre Zugänge."))}`;
    const i = this.knOpen;
    if (i >= 0 && i < list.length) return group(t("Konnektoren"), this.connectorEditor(list[i], i, types), { desc });
    const add = () => { this.set("connectors", [...list, { name: "", type: "webdav", login: "form", fixed: {}, hosts: [], enabled: true, ...NEW_AUDIENCE }]); this.knOpen = list.length; };
    return group(t("Konnektoren"), html`
      ${list.length ? nothing : empty("share", t("Noch keine Konnektoren. Ein Konnektor ist eine vorbereitete Anbindung, z. B. an die Nextcloud – jede Person verbindet nur noch ihr Konto."))}
      ${this.knSort ? html`<div class="pad"><div class="hint">${icon("info", 13)} ${t("Zieh die Kacheln an die gewünschte Stelle oder nimm die Pfeile. In dieser Reihenfolge sehen alle Personen die Konnektoren. Gespeichert wird automatisch.")}</div></div>` : nothing}
      <div class="kntiles ${this.knSort ? "sorting" : ""}">${list.map((x: any, j: number) => html`<div class="kntile ${x.enabled === false ? "off" : ""} ${this.knDrag === j ? "drag" : ""}"
          role="button" tabindex="0" draggable=${this.knSort ? "true" : "false"}
          @click=${() => { if (!this.knSort) this.knOpen = j; }}
          @keydown=${(e: KeyboardEvent) => { if (!this.knSort && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); this.knOpen = j; } }}
          @dragstart=${(e: DragEvent) => { this.knDrag = j; e.dataTransfer?.setData("text/plain", String(j)); if (e.dataTransfer) e.dataTransfer.effectAllowed = "move"; }}
          @dragover=${(e: DragEvent) => { if (this.knSort && this.knDrag >= 0) { e.preventDefault(); if (this.knDrag !== j) { this.moveItem("connectors", this.knDrag, j); this.knDrag = j; } } }}
          @drop=${(e: DragEvent) => { e.preventDefault(); this.knDrag = -1; }}
          @dragend=${() => (this.knDrag = -1)}>
          ${this.knSort ? html`<span class="kgrip" title=${t("Ziehen zum Umsortieren")}>${icon("mdi:drag-vertical", 20)}</span>` : nothing}
          <span class="kic">${icon(x.mcp ? "mdi:connection" : x.type === "webdav" ? "cloud" : ["imap", "ews", "gwdg"].includes(x.type) ? "mdi:email-outline" : "key", 20)}</span>
          <span class="ktx"><b>${x.name || t("Ohne Namen")}</b><span class="hint">${tb(types[x.type]?.label) || x.type}${x.login === "nextcloud_flow" ? t(" · Login Flow") : x.type === "matrix" ? t(" · Gerät-Code") : ""}</span>
            <span class="kchips">${x.enabled === false ? html`<span class="chip">${t("aus")}</span>` : html`<span class="chip ok">${t("aktiv")}</span>`}
              ${audienceOf(x) === "all" ? html`<span class="chip">${t("alle Personen")}</span>` : (x.users || []).length ? html`<span class="chip">${x.users.length === 1 ? t("1 Person") : t("{n} Personen", { n: x.users.length })}</span>`
                : html`<span class="chip warn" title=${t("Noch niemand eingetragen – der Konnektor ist für keine Person nutzbar.")}>${t("für niemanden")}</span>`}
              <span class="chip ${x.datenklasse ? klasseChip(x.datenklasse) : ""}" title=${t("Datenklasse")}>${icon("shield", 12)} ${x.datenklasse ? klasseLabel(x.datenklasse) : t("Klasse nicht festgelegt")}</span>
              ${x.setup ? html`<span class="chip accent" title=${t("Einrichtungsanleitung hinterlegt")}>${icon("chat", 12)} ${t("Anleitung")}</span>` : nothing}
              ${x.mcp ? html`<span class="chip">MCP · ${(x.mcp.tools || []).filter((tl: any) => tl.enabled !== false).length}</span>` : nothing}
              ${(x.rules || []).length ? html`<span class="chip">${icon("shield", 12)} ${x.rules.length}</span>` : nothing}</span></span>
          ${this.knSort ? html`<span class="kmove">
              <button class="iconbtn" title=${t("Nach vorn")} ?disabled=${j === 0} @click=${(e: Event) => { e.stopPropagation(); this.moveItem("connectors", j, j - 1); }}>${icon("up", 16)}</button>
              <button class="iconbtn" title=${t("Nach hinten")} ?disabled=${j === list.length - 1} @click=${(e: Event) => { e.stopPropagation(); this.moveItem("connectors", j, j + 1); }}>${icon("arrowDown", 16)}</button></span>`
            : html`<span class="kgo">${icon("right", 18)}</span>`}</div>`)}
        ${this.knSort ? nothing : html`<button class="kntile add" @click=${add}><span class="kic">${icon("plus", 20)}</span><span class="ktx"><b>${t("Konnektor hinzufügen")}</b></span></button>`}</div>`,
      { desc, aside: list.length > 1 ? html`<button class="btn ${this.knSort ? "primary" : "ghost"}" @click=${() => { this.knSort = !this.knSort; this.knDrag = -1; }}>
          ${icon(this.knSort ? "check" : "mdi:sort", 16)} ${this.knSort ? t("Fertig") : t("Reihenfolge ändern")}</button>` : undefined });
  }
  /** Einen Konnektor bearbeiten (aus der Kachel-Übersicht geöffnet). Gespeichert wird automatisch (autosave.ts). */
  private connectorEditor(x: any, i: number, types: Record<string, any>) {
    const ty = types[x.type] || { fields: [], secret: [] };
    const drop = async () => {
      if (!(await confirmDialog(t("Konnektor {name} entfernen? Die Zugänge der Personen dazu werden gesperrt.", { name: `„${x.name || "?"}“` }), t("Entfernen")))) return;
      this.dropItem("connectors", i, true); this.knOpen = -1;
    };
    return html`<div class="pad"><div class="row" style="flex-wrap:wrap;gap:8px">
        <button class="btn ghost" @click=${() => (this.knOpen = -1)}>${icon("left", 16)} ${t("Alle Konnektoren")}</button><span class="grow"></span>
        ${toggle(x.enabled !== false, (on) => this.setList("connectors", i, { enabled: on }), { label: t("aktiv") })} <span class="hint">${x.enabled !== false ? t("aktiv") : t("aus")}</span>
        <button class="btn ghost danger" @click=${drop}>${icon("trash", 16)} ${t("Entfernen")}</button></div></div>
      ${pad(html`<div class="kform">
        <div class="two"><label class="f"><span>${t("Name")}</span><input placeholder=${t("z. B. {x}", { x: "GitLab" })} .value=${x.name || ""} @input=${(e: any) => this.setList("connectors", i, { name: e.target.value })}></label>
          <label class="f"><span>${t("Typ")}</span><select @change=${(e: any) => this.setList("connectors", i, { type: e.target.value, fixed: {}, login: "form", disabled: [],
              custom_fields: e.target.value === "other" ? [{ name: "", label: "", secret: false }] : [] })}>
            ${Object.entries(types).map(([k, v]: any) => html`<option value=${k} ?selected=${x.type === k}>${tb(v.label)}</option>`)}</select></label></div>
        <label class="f"><span>${t("Beschreibung für die Personen")}</span><input .value=${x.description || ""} @input=${(e: any) => this.setList("connectors", i, { description: e.target.value })}></label>
        <div class="two"><label class="f"><span>${t("Anmeldung")}</span><select ?disabled=${x.type === "matrix"} @change=${(e: any) => this.setList("connectors", i, { login: e.target.value })}>
            ${x.type === "matrix" ? html`<option value="matrix_device" selected>${t("Im Browser mit Gerät-Code (Matrix)")}</option>` : nothing}
            <option value="form" ?selected=${x.login !== "nextcloud_flow" && x.type !== "matrix"}>${t("Per Formular")}</option>
            ${x.type === "webdav" ? html`<option value="nextcloud_flow" ?selected=${x.login === "nextcloud_flow"}>${t("Nextcloud Login Flow")}</option>` : nothing}</select></label>
          <label class="f"><span>${t("Weitere erlaubte Server")}</span><input placeholder=${t("Komma-getrennt, auch *.example.org")} .value=${(x.hosts || []).join(", ")}
            @change=${(e: any) => this.setList("connectors", i, { hosts: e.target.value.split(/[\s,;]+/).map((h: string) => h.trim()).filter(Boolean) })}></label></div>
        <div class="two"><label class="f"><span>${icon("shield", 13)} ${t("Datenklasse")}</span>${klasseSelect(x.datenklasse, (v) => this.setList("connectors", i, { datenklasse: v || null }))}</label>
          <div class="f"><span>${t("Personenbezogene Daten")}</span><label class="row hint" style="gap:8px">${pbSwitch(!!x.personenbezogen, (on) => this.setList("connectors", i, { personenbezogen: on }))} ${x.personenbezogen ? t("ja") : t("nein")}</label></div></div>
        <span class="hint" style="margin-top:-6px">${t("Gilt für alle Zugänge dieses Konnektors; die Personen können sie nicht ändern.")} ${klassenHinweis()}</span>
        ${connectorUsers(x, this.users(), (patch) => this.setList("connectors", i, patch))}
        ${x.type === "other" ? this.customFieldsEditor(x, i) : this.typeFieldsEditor(x, i, ty)}
        ${Object.keys(ty.services || {}).length ? html`<div class="f"><span class="hint">${t("Wofür der Konnektor gilt (ob lesen oder auch schreiben, wählt jede Person beim Verbinden)")}</span>
          <div class="row" style="flex-wrap:wrap;gap:12px">${Object.entries(ty.services).map(([k, l]: any) => html`<label class="row hint" style="gap:8px">
          ${toggle((x.services || ty.default_services || []).includes(k), (on) => { const cur = new Set<string>(x.services || ty.default_services || []); on ? cur.add(k) : cur.delete(k); this.setList("connectors", i, { services: [...cur] }); })} ${l}</label>`)}</div></div>` : nothing}
        <label class="f"><span>${icon("chat", 14)} ${t("Einrichtungsanleitung für den geführten Chat")} <span class="hint">(${t("empfohlen")})</span></span>
          <textarea rows="7" placeholder=${t("Schritt für Schritt, z. B.:\n1. In GitLab oben rechts auf dein Profilbild → Einstellungen → Access Tokens.\n2. Name „LLMitMir“, Ablaufdatum in einem Jahr, Rolle Reporter, Scope read_api.\n3. Token kopieren – er wird nur einmal angezeigt.\nFrag auch, für welches Projekt der Zugang gedacht ist, und schlag einen passenden Skill vor.")}
            .value=${x.setup || ""} @input=${(e: any) => this.setList("connectors", i, { setup: e.target.value })}></textarea>
          <span class="hint">${t("Danach richtet sich das Modell im Einrichtungs-Chat: Es führt Frage für Frage durch, Passwörter und Tokens trägt die Person in ein Formular ein, das das Modell nie sieht. Anschließend wählt sie, wofür der Zugang verwendet werden darf, und kann einen Skill hinterlegen.")}</span></label>
        <label class="f"><span>${t("Anleitung für das Modell")} <span class="hint">(${t("optional, gilt bei jeder Arbeit mit dem Zugang")})</span></span><textarea rows="3" placeholder=${t("Wie mit diesem System gearbeitet wird")} .value=${x.instructions || ""}
          @input=${(e: any) => this.setList("connectors", i, { instructions: e.target.value })}></textarea></label>
        ${["bearer", "header", "basic"].includes(x.type) ? this.mcpEditor(x, i) : nothing}
        ${this.rulesEditor(x, i)}</div>`)}`;
  }
  /** Felder eines Konnektors mit festem Typ: je Feld fester Wert, „trägt die Person ein“ oder „nicht verwendet“. */
  private typeFieldsEditor(x: any, i: number, ty: any) {
    const sec = new Set<string>(ty.secret || []);
    const hidden = new Set<string>([...(ty.hidden || []), ...(ty.obsolete || [])]);
    const all: string[] = (ty.fields || []).filter((f: string) => !hidden.has(f));
    if (!all.length) return nothing;
    const off = new Set<string>(x.disabled || []);
    const use = (f: string, on: boolean) => {
      const next = new Set(off); on ? next.delete(f) : next.add(f);
      const fixed = { ...(x.fixed || {}) }; if (!on) delete fixed[f];
      this.setList("connectors", i, { disabled: all.filter(g => next.has(g)), fixed });
    };
    return html`<div class="f"><span>${t("Felder")}</span>
      <span class="hint">${t("Fester Wert: gilt für alle. Leer: trägt jede Person selbst ein. Ausgeschaltet: wird nicht gebraucht – die Person sieht das Feld nicht und die Prüfung verlangt es nicht.")}</span>
      <div class="kfields">${all.map(f => {
        const on = !off.has(f);
        return html`<div class="kfield ${on ? "" : "off"}">
          <div class="row" style="gap:8px">${toggle(on, (v) => use(f, v), { label: t("{name} verwenden", { name: fieldLabel(x.type, f) }) })}
            <b class="grow">${fieldLabel(x.type, f)}</b>${sec.has(f) ? html`<span class="chip">${icon("lock", 12)} ${t("geheim")}</span>` : nothing}</div>
          ${!on ? html`<span class="hint">${t("Nicht verwendet")}</span>`
            : sec.has(f) ? html`<span class="hint">${t("Trägt jede Person selbst ein")}</span>`
            : html`<input .value=${(x.fixed || {})[f] || ""} placeholder=${(ty.placeholders || {})[f] || t("leer = trägt die Person ein")}
                @input=${(e: any) => this.setList("connectors", i, { fixed: { ...(x.fixed || {}), [f]: e.target.value } })}>`}</div>`;
      })}</div></div>`;
  }
  /** Felder eines Konnektors vom Typ Sonstiges: der Admin legt sie selbst an (Name, Beschriftung, geheim, fester Wert). */
  private customFieldsEditor(x: any, i: number) {
    // ältere Konnektoren ohne Liste: die festen Felder sind die Felder
    const cf: any[] = Array.isArray(x.custom_fields) ? x.custom_fields
      : Object.keys(x.fixed || {}).map(n => ({ name: n, label: "", secret: false }));
    const save = (list: any[], fixed: Record<string, string>) => this.setList("connectors", i, { custom_fields: list, fixed });
    const upd = (j: number, patch: any) => {
      const old = cf[j]; const fixed: Record<string, string> = { ...(x.fixed || {}) };
      const nf = { ...old, ...patch };
      if (patch.name !== undefined && old.name !== nf.name && old.name in fixed) { if (nf.name) fixed[nf.name] = fixed[old.name]; delete fixed[old.name]; }
      if (nf.secret) delete fixed[nf.name];
      save(cf.map((c, k) => (k === j ? nf : c)), fixed);
    };
    const drop = (j: number) => { const fixed = { ...(x.fixed || {}) }; delete fixed[cf[j].name]; save(cf.filter((_, k) => k !== j), fixed); };
    return html`<div class="f"><span>${t("Felder")}</span>
      <span class="hint">${t("Lege die Felder an, die jede Person beim Verbinden einträgt. Mit festem Wert gilt das Feld für alle. Das Modell nutzt die Felder über {{cred:Zugang:feldname}} – geheime Felder sieht es nie.")}
        ${t("Heißt ein Feld url, ist sein Server automatisch erlaubt; andere Server trägst du oben unter „Weitere erlaubte Server“ ein.")}</span>
      <div class="kfields">${cf.map((c, j) => html`<div class="kfield">
        <div class="two"><label class="f"><span>${t("Feldname")}</span><input .value=${c.name || ""} placeholder="api_key"
            @input=${(e: any) => upd(j, { name: e.target.value.replace(/\W+/g, "_").slice(0, 40) })}></label>
          <label class="f"><span>${t("Beschriftung für die Personen")}</span><input .value=${c.label || ""} placeholder=${t("z. B. {x}", { x: "API-Schlüssel" })}
            @input=${(e: any) => upd(j, { label: e.target.value })}></label></div>
        ${c.secret ? html`<span class="hint">${t("Trägt jede Person selbst ein")}</span>`
          : html`<input .value=${(x.fixed || {})[c.name] || ""} ?disabled=${!c.name} placeholder=${t("Fester Wert (leer = trägt die Person ein)")}
              @input=${(e: any) => this.setList("connectors", i, { fixed: { ...(x.fixed || {}), [c.name]: e.target.value } })}>`}
        <div class="row" style="gap:8px"><label class="row hint" style="gap:6px">${toggle(!!c.secret, (on) => upd(j, { secret: on }), { label: t("geheim (Passwort, Token, Schlüssel)") })}
            ${icon("lock", 12)} ${t("geheim (Passwort, Token, Schlüssel)")}</label><span class="grow"></span>
          <button class="iconbtn" title=${t("Feld entfernen")} @click=${() => drop(j)}>${icon("trash", 16)}</button></div></div>`)}
        <button class="btn ghost" @click=${() => save([...cf, { name: "", label: "", secret: false }], { ...(x.fixed || {}) })}>${icon("plus", 16)} ${t("Feld hinzufügen")}</button></div>
      ${cf.some(c => c.name) ? nothing : html`<span class="hint" style="color:var(--lm-err)">${t("Lege mindestens ein Feld an – sonst hat die Person nichts einzutragen.")}</span>`}</div>`;
  }
  /** MCP-Server (mcp.py): Werkzeuge abrufen und einzeln freigeben – die Liste wird eingefroren. */
  private mcpEditor(x: any, i: number) {
    const on = !!x.mcp; const tools: any[] = x.mcp?.tools || [];
    const setTools = (list: any[]) => this.setList("connectors", i, { mcp: { tools: list } });
    const secretField = x.type === "bearer" ? "token" : x.type === "header" ? "key" : "password";
    const fetchTools = async () => {
      this.mcpBusy = i;
      try {
        const fields: any = { ...(x.fixed || {}), [secretField]: this.mcpSecret[i] || "" };
        const r = await store.api.ws("admin/mcp_tools", { url: x.fixed?.url || "", auth_type: x.type, fields });
        const old = new Map(tools.map((tl: any) => [tl.name, tl]));
        setTools(r.tools.map((tl: any) => old.has(tl.name) ? { ...tl, enabled: old.get(tl.name).enabled, write: old.get(tl.name).write, auto: old.get(tl.name).auto } : tl));
        store.notify(t("{n} Werkzeuge abgerufen – bitte einzeln freigeben", { n: r.tools.length }));
      } catch (e: any) { store.notify(e.message); }
      this.mcpBusy = -1;
    };
    return html`<div class="row" style="gap:10px">${toggle(on, (v) => this.setList("connectors", i, { mcp: v ? { tools } : null }))}
        <span><b style="font-size:13.5px">MCP-Server</b> <span class="hint">– ${t("Adresse oben = MCP-Endpunkt, nur https")}</span></span></div>
      ${on ? html`<div class="card" style="display:grid;gap:8px;background:var(--lm-bg)">
        <div class="hint">${t("Werkzeuge einmal abrufen und einzeln freigeben. Beschreibungen und Parameter werden eingefroren – ändert der Server etwas, gilt das erst nach erneutem Abrufen und Freigeben. Jede Person verbindet den Konnektor mit ihrem eigenen Token. Schreibende Werkzeuge fragen vor jedem Aufruf nach.")}</div>
        <div class="row" style="flex-wrap:wrap;gap:6px"><input type="password" autocomplete="off" style="flex:1;min-width:160px" placeholder=${t("Dein Token nur für den Abruf (wird nicht gespeichert)")}
          .value=${this.mcpSecret[i] || ""} @input=${(e: any) => (this.mcpSecret = { ...this.mcpSecret, [i]: e.target.value })}>
          <button class="btn" ?disabled=${this.mcpBusy === i || !x.fixed?.url} @click=${fetchTools}>${icon("retry", 15)} ${t("Werkzeuge abrufen")}</button></div>
        ${tools.length ? html`<div class="tw"><table><tr><th>${t("Frei")}</th><th>${t("Werkzeug")}</th><th>${t("schreibt")}</th><th title=${t("Im Auto-Modus ohne Rückfrage (der Wächter prüft weiter)")}>${t("Auto")}</th></tr>
          ${tools.map((tl: any, j: number) => html`<tr><td>${toggle(tl.enabled !== false, (on) => setTools(tools.map((u: any, n: number) => (n === j ? { ...u, enabled: on } : u))), { label: `${tl.name}: ${t("Frei")}` })}</td>
            <td><b>${tl.name}</b><div class="hint">${tl.description}</div></td>
            <td>${toggle(!!tl.write, (on) => setTools(tools.map((u: any, n: number) => (n === j ? { ...u, write: on, auto: on && u.auto } : u))), { label: `${tl.name}: ${t("schreibt")}` })}</td>
            <td>${toggle(!!tl.write && !!tl.auto, (on) => setTools(tools.map((u: any, n: number) => (n === j ? { ...u, auto: on } : u))), { label: `${tl.name}: ${t("Auto")}`, disabled: !tl.write })}</td></tr>`)}</table></div>`
          : html`<div class="hint">${t("Noch keine Werkzeuge abgerufen.")}</div>`}</div>` : nothing}`;
  }
  /** Datenregeln eines Konnektors (datarules.py): Bereich, Anweisung in Worten, für welche Modelle. */
  private rulesEditor(x: any, i: number) {
    const rules: any[] = x.rules || [];
    const setRule = (j: number, patch: any) => this.setList("connectors", i, { rules: rules.map((r: any, n: number) => (n === j ? { ...r, ...patch } : r)) });
    return html`<details ?open=${rules.length > 0}><summary class="hint" style="cursor:pointer">${icon("shield", 14)} ${t("Datenregeln ({n})", { n: rules.length })}</summary>
      <div class="hint" style="margin:6px 0">${t("Bevor ein Werkzeug Inhalte aus dem Bereich abruft, prüft ein Wächter auf dem Hauptanbieter die Anweisung anhand der Metadaten (bei Nextcloud: Tags, Typ, Größe, Besitzer) – nie anhand der Inhalte. Gesperrt heißt: kein Abruf. Bereich mit * und **, z. B. /Gruppen/Finanzen/** – leer = ganzer Konnektor. Rohzugriffe (Werkbank-Befehle, freie HTTP-Anfragen) sind für Konnektoren mit Datenregeln gesperrt; Ordnerlisten gelten als Metadaten.")}</div>
      ${rules.map((r: any, j: number) => html`<div class="card" style="display:grid;gap:6px;margin-bottom:6px;background:var(--lm-bg)">
        <div class="row" style="flex-wrap:wrap;gap:8px"><input style="flex:1;min-width:120px" placeholder="Name" .value=${r.name || ""} @input=${(e: any) => setRule(j, { name: e.target.value })}>
          <input style="flex:1;min-width:160px" class="code" placeholder=${t("Bereich, z. B. /Gruppen/Finanzen/**")} .value=${r.scope || ""} @input=${(e: any) => setRule(j, { scope: e.target.value })}>
          <select style="width:auto" @change=${(e: any) => setRule(j, { applies: e.target.value })}>
            <option value="external" ?selected=${r.applies !== "all"}>${t("nur externe Modelle")}</option><option value="all" ?selected=${r.applies === "all"}>${t("alle Modelle")}</option></select>
          ${toggle(r.enabled !== false, (on) => setRule(j, { enabled: on }), { label: t("aktiv") })}
          <button class="iconbtn" title=${t("Entfernen")} @click=${() => this.setList("connectors", i, { rules: rules.filter((_: any, n: number) => n !== j) })}>${icon("trash", 16)}</button></div>
        <textarea rows="2" placeholder=${t("Anweisung, z. B.: Nur Dateien mit Tag public oder internal dürfen an externe Modelle, nie restricted. Ungelabelte Dateien sind für alle Modelle gesperrt.")}
          .value=${r.instruction || ""} @input=${(e: any) => setRule(j, { instruction: e.target.value })}></textarea></div>`)}
      <button class="btn ghost" @click=${() => this.setList("connectors", i, { rules: [...rules, { name: "", scope: "", applies: "external", instruction: "", enabled: true }] })}>${icon("plus", 14)} ${t("Datenregel")}</button></details>`;
  }

  // ================================================================ Skills
  private skills() { return html`${this.centralSkillsGroup()}${this.skillPoliciesGroup()}`; }

  // ================================================================ Rollen & Teams (orgadmin.ts)
  private orgHost(): OrgHost {
    return { a: this.a, set: (k, v, o) => this.set(k, v, o), ui: this.orgUi, setUi: (p) => { this.orgUi = { ...this.orgUi, ...p }; },
      models: store.data?.models || [], tools: store.data?.tools || {} };
  }
  /** Zentrale Skills: gelten für alle, in der Oberfläche der Personen unsichtbar (skillcheck.py).
   *  Übersicht als Kacheln wie bei den Konnektoren; ein Klick öffnet den Skill zum Bearbeiten. */
  private centralSkillsGroup() {
    const list: any[] = this.a.central_skills || [];
    const desc = html`${t("Gelten für alle Personen und alle Läufe und erscheinen in deren Oberfläche nicht. „Immer aktiv“ steht im Systemprompt jedes Laufs, „bei Bedarf“ lädt das Modell wie einen eigenen Skill.")}
      ${more(t("„Immer aktiv“ hat Vorrang vor persönlichen Hinweisen, Projekt-Anweisungen, eigenen Skills und Bitten im Chat. Eigene Skills mit demselben Namen lassen sich nicht anlegen; widersprechende fängt eine Skill-Richtlinie ab (Vorlage „Widerspruch zu zentralen Vorgaben“). Die Inhalte sind nicht geheim. An einem Skill kannst du allen eine geplante Aufgabe vorschlagen – wer sie einrichtet, sieht den Skill danach unter „Skills“, ohne ihn ändern zu können."))}`;
    const i = this.zsOpen;
    if (i >= 0 && i < list.length) return group(t("Zentrale Skills"), this.centralSkillEditor(list[i], i), { desc });
    const add = () => { this.set("central_skills", [...list, { name: "", mode: "always", body: "", enabled: true }]); this.zsOpen = list.length; };
    return group(t("Zentrale Skills"), html`
      ${list.length ? nothing : empty("skill", t("Noch keine zentralen Skills – etwa Stilrichtlinien oder Gebote und Verbote, die für alle gelten."))}
      <div class="kntiles">${list.map((x: any, j: number) => html`<button class="kntile ${x.enabled === false ? "off" : ""}" @click=${() => (this.zsOpen = j)}>
          <span class="kic">${icon("skill", 20)}</span>
          <span class="ktx"><b>${x.name || t("Ohne Namen")}</b><span class="hint clamp2">${x.mode === "on_demand" ? x.description || t("bei Bedarf") : t("immer aktiv")}</span>
            <span class="kchips">${x.enabled === false ? html`<span class="chip">${t("aus")}</span>` : html`<span class="chip ok">${t("aktiv")}</span>`}
              <span class="chip">${x.mode === "on_demand" ? t("bei Bedarf") : t("immer aktiv")}</span>
              ${x.suggestion ? html`<span class="chip ${x.suggestion.enabled !== false ? "accent" : ""}" title=${t("Geplante Aufgabe vorgeschlagen")}>${icon("task", 12)} ${x.suggestion.enabled !== false ? t("Vorschlag") : t("Vorschlag aus")}</span>` : nothing}</span></span>
          <span class="kgo">${icon("right", 18)}</span></button>`)}
        <button class="kntile add" @click=${add}><span class="kic">${icon("plus", 20)}</span><span class="ktx"><b>${t("Zentralen Skill hinzufügen")}</b></span></button></div>`,
      { desc });
  }
  /** Einen zentralen Skill bearbeiten (aus der Kachel-Übersicht geöffnet). Gespeichert wird über die Speicherleiste. */
  private centralSkillEditor(x: any, i: number) {
    const drop = async () => {
      if (!(await confirmDialog(t("Zentralen Skill {name} entfernen? Aufgaben, die nach seinem Vorschlag eingerichtet wurden, laufen dann ohne ihn.", { name: `„${x.name || "?"}“` }), t("Entfernen")))) return;
      this.dropItem("central_skills", i); this.zsOpen = -1;
    };
    const set = (patch: any) => this.setList("central_skills", i, patch);
    return html`<div class="pad"><div class="row" style="flex-wrap:wrap;gap:8px">
        <button class="btn ghost" @click=${() => (this.zsOpen = -1)}>${icon("left", 16)} ${t("Alle zentralen Skills")}</button><span class="grow"></span>
        ${toggle(x.enabled !== false, (on) => set({ enabled: on }), { label: t("aktiv") })} <span class="hint">${x.enabled !== false ? t("aktiv") : t("aus")}</span>
        <button class="btn ghost danger" @click=${drop}>${icon("trash", 16)} ${t("Entfernen")}</button></div></div>
      ${pad(html`<div class="kform">
        <div class="two"><label class="f"><span>${t("Name")}</span><input .value=${x.name || ""} @input=${(e: any) => set({ name: e.target.value })}></label>
          <label class="f"><span>${t("Gilt")}</span><select @change=${(e: any) => set({ mode: e.target.value })}>
            <option value="always" ?selected=${x.mode !== "on_demand"}>${t("immer aktiv")}</option><option value="on_demand" ?selected=${x.mode === "on_demand"}>${t("bei Bedarf")}</option></select></label></div>
        ${x.mode === "on_demand" ? html`<label class="f"><span>${t("Beschreibung: wann der Skill gilt")}</span><input .value=${x.description || ""} @input=${(e: any) => set({ description: e.target.value })}></label>` : nothing}
        ${this.a.org?.enabled ? html`<div class="f"><span>${t("Gilt für")}</span>
          ${rolePicker(this.a.org_info?.roles || [], x.roles?.length ? x.roles : ["all"], (next) => set({ roles: next.includes("all") || !next.length ? [] : next }))}
          <span class="hint">${t("Für bestimmte Rollen: Die Personen sehen den Skill dann unter „Skills“, können ihn aber nicht ändern.")}</span></div>` : nothing}
        <label class="f"><span>${t("Anleitung (Markdown)")}</span><textarea rows="12" class="code" .value=${x.body || ""} @input=${(e: any) => set({ body: e.target.value })}></textarea></label>
        ${this.suggestionEditor(x, i)}</div>`)}`;
  }
  /** Vorschlag für eine geplante Aufgabe an einem zentralen Skill (skillcheck.py): erscheint bei allen unter „Geplant“,
   *  eingerichtet wird sie in einem geführten Chat. Der Skill wird für eine Person erst mit ihrer Aufgabe sichtbar. */
  private suggestionEditor(x: any, i: number) {
    const sg = x.suggestion;
    if (!sg) return html`<div class="card" style="display:flex;gap:12px;align-items:center;flex-wrap:wrap">
      <div class="grow" style="min-width:200px"><b>${icon("task", 15)} ${t("Geplante Aufgabe vorschlagen")}</b>
        <div class="hint">${t("Allen Personen eine geplante Aufgabe mit diesem Skill vorschlagen. Sie richten sie in einem geführten Chat nach ihren Wünschen ein.")}</div></div>
      <button class="btn" @click=${() => this.setList("central_skills", i, { suggestion: { enabled: true, title: x.name || "", description: "", prompt: "", setup: "",
        schedule: { type: "weekdays", time: "07:30" }, notify: "on_change" } })}>${icon("plus", 16)} ${t("Als geplante Aufgabe vorschlagen")}</button></div>`;
    const set = (patch: any) => this.setList("central_skills", i, { suggestion: { ...sg, ...patch } });
    const sc = sg.schedule || { type: "daily", time: "08:00" };
    const setSc = (patch: any) => set({ schedule: { ...sc, ...patch } });
    const types: [string, string][] = [["daily", t("täglich")], ["weekdays", t("werktags (Mo–Fr)")], ["weekly", t("an bestimmten Wochentagen")],
      ["monthly", t("monatlich")], ["interval", t("alle n Stunden")], ["hourly", t("stündlich")]];
    const dn = ["So", "Mo", "Di", "Mi", "Do", "Fr", "Sa"].map(d => t(d));
    const notify: [string, string][] = [["always", t("nach jedem Lauf")], ["on_change", t("nur bei neuem Ergebnis, Rückfrage oder Fehler")],
      ["error", t("nur bei Fehlern")], ["never", t("nie")]];
    return html`<div class="card kform">
      <div class="row" style="gap:8px;flex-wrap:wrap"><b class="grow">${icon("task", 15)} ${t("Vorschlag für eine geplante Aufgabe")}</b>
        ${toggle(sg.enabled !== false, (on) => set({ enabled: on }), { label: t("vorschlagen") })} <span class="hint">${sg.enabled !== false ? t("wird vorgeschlagen") : t("aus")}</span>
        <button class="btn ghost danger" @click=${() => this.setList("central_skills", i, { suggestion: null })}>${icon("trash", 16)} ${t("Vorschlag entfernen")}</button></div>
      <div class="hint">${t("Erscheint bei allen Personen unter „Geplant“. „Einrichten“ öffnet einen Chat, der Schritt für Schritt durch die Einrichtung führt und die Aufgabe nach ihren Wünschen anlegt. Wer so eine Aufgabe hat, sieht diesen Skill unter „Skills“ – nur lesend.")}</div>
      <div class="two"><label class="f"><span>${t("Titel")}</span><input placeholder=${t("z. B. {x}", { x: t("Mails ins Taskboard übernehmen") })} .value=${sg.title || ""} @input=${(e: any) => set({ title: e.target.value })}></label>
        <label class="f"><span>${t("Kurzbeschreibung für die Personen")}</span><input placeholder=${t("Was die Aufgabe für sie tut")} .value=${sg.description || ""} @input=${(e: any) => set({ description: e.target.value })}></label></div>
      <label class="f"><span>${t("Vorgeschlagener Auftrag")} <span class="hint">(${t("Ausgangspunkt, den die Person im Chat anpasst")})</span></span>
        <textarea rows="4" .value=${sg.prompt || ""} @input=${(e: any) => set({ prompt: e.target.value })}></textarea></label>
      <label class="f"><span>${icon("chat", 14)} ${t("Hinweise für die Einrichtung im Chat")}</span>
        <textarea rows="4" placeholder=${t("Was erfragt und angepasst werden soll, z. B. welches Postfach, welches Board, welche Zugänge")} .value=${sg.setup || ""} @input=${(e: any) => set({ setup: e.target.value })}></textarea></label>
      <div class="two"><label class="f"><span>${t("Wiederholung")}</span><select @change=${(e: any) => setSc({ type: e.target.value })}>${types.map(([k, l]) => html`<option value=${k} ?selected=${sc.type === k}>${l}</option>`)}</select></label>
        ${["daily", "weekdays", "weekly", "monthly", "interval"].includes(sc.type) ? html`<label class="f"><span>${t("Uhrzeit")}</span><input type="time" .value=${sc.time || "08:00"} @change=${(e: any) => setSc({ time: e.target.value })}></label>` : nothing}
        ${sc.type === "interval" ? html`<label class="f"><span>${t("Alle … Stunden")}</span><input type="number" min="1" max="23" .value=${String(sc.hours || 2)} @change=${(e: any) => setSc({ hours: Number(e.target.value) })}></label>` : nothing}
        ${sc.type === "hourly" ? html`<label class="f"><span>${t("Zur Minute")}</span><input type="number" min="0" max="59" .value=${String(sc.minute || 0)} @change=${(e: any) => setSc({ minute: Number(e.target.value) })}></label>` : nothing}
        ${sc.type === "monthly" ? html`<label class="f"><span>${t("Tag im Monat")}</span><input type="number" min="1" max="31" .value=${String(sc.day || 1)} @change=${(e: any) => setSc({ day: Number(e.target.value) })}></label>` : nothing}
        <label class="f"><span>${t("Benachrichtigen")}</span><select @change=${(e: any) => set({ notify: e.target.value })}>${notify.map(([k, l]) => html`<option value=${k} ?selected=${(sg.notify || "on_change") === k}>${l}</option>`)}</select></label></div>
      ${sc.type === "weekly" ? html`<div class="row" style="gap:4px;flex-wrap:wrap">${[1, 2, 3, 4, 5, 6, 0].map(d => html`<button class=${(sc.days || [1]).includes(d) ? "btn primary" : "btn ghost"}
        @click=${() => { const ds = new Set(sc.days || [1]); ds.has(d) ? ds.delete(d) : ds.add(d); setSc({ days: [...ds] }); }}>${dn[d]}</button>`)}</div>` : nothing}
      <div class="hint">${t("Zeitplan und Benachrichtigung sind nur Vorschläge – die Person kann sie im Chat ändern.")}</div></div>`;
  }
  /** Skill-Richtlinien: Prüfungen aller eigenen Skills mit Aktion (sperren, benachrichtigen, protokollieren). */
  private skillPoliciesGroup() {
    const list: any[] = this.a.skill_policies || [];
    const kinds: [string, string][] = [["regex", t("Muster (regulärer Ausdruck)")], ["max_length", t("Höchstlänge")], ["forbidden_hosts", t("Verbotene Server")],
      ["secrets", t("Geheimnisse im Klartext")], ["model", t("Prüfauftrag an ein Modell")]];
    const acts: [string, string][] = [["block", t("sperren")], ["notify", t("Person benachrichtigen")], ["log", t("nur protokollieren")]];
    const param = (x: any, i: number) => x.kind === "regex" ? html`<input class="code" placeholder=${t("z. B. {x}", { x: "ftp://\\S+" })} .value=${x.pattern || ""} @input=${(e: any) => this.setList("skill_policies", i, { pattern: e.target.value })}>`
      : x.kind === "max_length" ? html`<input type="number" min="100" placeholder=${t("Zeichen")} .value=${String(x.value ?? "")} @input=${(e: any) => this.setList("skill_policies", i, { value: Number(e.target.value) })}>`
      : x.kind === "forbidden_hosts" ? html`<input placeholder="evil.example, *.example.org" .value=${x.hosts || ""} @input=${(e: any) => this.setList("skill_policies", i, { hosts: e.target.value })}>`
      : x.kind === "model" ? html`<textarea rows="2" placeholder=${t("Prüfauftrag in Worten – läuft nur auf dem Hauptanbieter")} .value=${x.prompt || ""} @input=${(e: any) => this.setList("skill_policies", i, { prompt: e.target.value })}></textarea>`
      : html`<div class="hint">${t("Erkennt Tokens, Schlüssel und Passwörter im Text des Skills (Platzhalter {{cred:…}} sind erlaubt).")}</div>`;
    const c = this.checks;
    return html`${group(t("Skill-Richtlinien"), html`
      ${list.length ? nothing : empty("shield", t("Noch keine Richtlinien. Unten findest du Vorlagen zum Hinzufügen."))}
      ${list.map((x: any, i: number) => itemCard(html`<input placeholder="Name" .value=${x.name || ""} @input=${(e: any) => this.setList("skill_policies", i, { name: e.target.value })}>
          <select @change=${(e: any) => this.setList("skill_policies", i, { kind: e.target.value })}>${kinds.map(([k, l]) => html`<option value=${k} ?selected=${x.kind === k}>${l}</option>`)}</select>
          <select @change=${(e: any) => this.setList("skill_policies", i, { action: e.target.value })}>${acts.map(([k, l]) => html`<option value=${k} ?selected=${(x.action || "log") === k}>${l}</option>`)}</select>
          <span class="keep">${toggle(x.enabled !== false, (on) => this.setList("skill_policies", i, { enabled: on }), { label: t("aktiv") })}</span>
          <button class="iconbtn keep" title=${t("Entfernen")} @click=${() => this.dropItem("skill_policies", i)}>${icon("trash", 16)}</button>`, param(x, i), x.enabled === false))}
      <div class="gfoot">
        <button class="btn" @click=${() => this.set("skill_policies", [...list, { name: "", kind: "regex", action: "log", enabled: true }])}>${icon("plus", 16)} ${t("Richtlinie")}</button>
        ${(this.a.skill_presets || []).map((p: any) => html`<button class="btn ghost" title=${t("Vorlage hinzufügen")} @click=${() => this.set("skill_policies", [...list, { ...p, enabled: true }])}>${icon("plus", 14)} ${p.name}</button>`)}</div>`,
      { desc: html`${t("Jeder eigene Skill wird beim Speichern, beim Import und nachts geprüft.")} <b>${t("Sperren")}</b>: ${t("kein Modell sieht den Skill, die Person erfährt den Grund.")}
        <b>${t("Benachrichtigen")}</b>: ${t("Karte auf der Startseite der Person.")}
        ${more(t("Nachts wird nur geprüft, wenn sich Richtlinien oder zentrale Skills geändert haben. Solange eine sperrende Modell-Prüfung aussteht oder scheitert, bleibt der Skill gesperrt. Jeder Befund steht im Monitoring. Modell-Prüfungen laufen auf dem Hauptanbieter und zählen zum Kontingent der Person."))}` })}
      ${group(t("Ergebnisse der Prüfung"), c ? (c.rows.length ? html`<div class="tw"><table><tr><th>${t("Person")}</th><th>Skill</th><th>${t("Zustand")}</th><th>${t("Befunde")}</th></tr>
          ${c.rows.map((r: any) => html`<tr><td>${r.user_name}</td><td>${r.skill}</td>
            <td><span class="chip ${r.state === "blocked" ? "err" : r.state === "pending" ? "warn" : ""}">${({ blocked: "gesperrt", pending: t("Prüfung steht aus"), warn: t("Hinweis"), ok: "ok" } as any)[r.state] || r.state}</span></td>
            <td>${r.findings.map((f: any) => html`<div><b>${tb(f.name)}:</b> ${tb(f.reason)}</div>`)}${r.error ? html`<div class="hint">${t("Prüfung nicht möglich:")} ${tb(r.error)}</div>` : nothing}</td></tr>`)}</table></div>`
          : empty("check", t("Keine Befunde bei {n} Skills.", { n: c.total })))
        : pad(html`<div class="hint">${t("Gespeicherte Richtlinien greifen sofort; „Laden“ zeigt Skills mit Befunden (ohne deren Text).")}</div>`),
        { aside: html`<button class="btn ghost" @click=${async () => { try { this.checks = await store.api.ws("admin/skill_checks"); } catch (e: any) { store.notify(e.message); } }}>${icon("retry", 15)} ${t("Laden")}</button>
          <button class="btn ghost" @click=${async () => { try { await store.api.ws("admin/skill_recheck"); store.notify(t("Prüfung gestartet")); } catch (e: any) { store.notify(e.message); } }}>${icon("play", 15)} ${t("Alle jetzt prüfen")}</button>` })}`;
  }

  // ================================================================ Werkbank
  private werkbank() {
    const a = this.a;
    const wb = (patch: any) => this.set("werkbank", { ...a.werkbank, ...patch });
    return html`
      ${group(t("Verbindung"), html`
        ${row(t("URL der Werkbank"), t("Adresse samt Port, auf dem der Werkbank-Dienst läuft."), html`<input class="code" placeholder="http://192.168.1.50:8787" .value=${a.werkbank?.url || ""}
          @input=${(e: any) => wb({ url: e.target.value })}>`)}
        ${row(t("Token"), t("Steht nach der Installation auf dem Bildschirm."), secret(a.werkbank?.token, (v) => wb({ token: v }), t("Token eintragen")))}
        ${row(t("Verbindung testen"), this.wbTest && !this.wbTest.testing ? (this.wbTest.ok
            ? html`<span class="chip ok">${icon("check", 13)} ${t("verbunden")} · ${t("Version {v}", { v: this.wbTest.version })} · ${this.wbTest.sessions}/${this.wbTest.max_sessions} ${t("Sandboxen")}${this.wbTest.sandbox_image_ready ? "" : t(" · Sandbox-Image fehlt!")}</span>`
            : html`<span class="chip err">${icon("alert", 13)} ${tb(this.wbTest.error)}</span>`) : null,
          html`<button class="btn" @click=${async () => { this.wbTest = { testing: true };
            try { this.wbTest = await store.api.ws("admin/werkbank_test", { url: a.werkbank?.url || "", token: a.werkbank?.token || "" }); } catch (e: any) { this.wbTest = { ok: false, error: e.message }; } }}>
            ${this.wbTest?.testing ? html`<lm-spark size="16"></lm-spark>` : icon("retry", 16)} ${t("Testen")}</button>`)}
        ${a.werkbank?.url ? row(t("Werkbank entfernen"), t("Danach laufen keine Befehle mehr; alles andere funktioniert weiter."),
          html`<button class="btn danger" @click=${() => this.set("werkbank", { url: "", token: "" })}>${t("Entfernen")}</button>`) : nothing}`,
        { desc: t("Befehle auf der Werkbank fragen wie andere schreibende Aktionen nach einer Freigabe.") })}
      ${group(t("Was die Werkbank kann"), werkbankInfo(!!a.werkbank?.url && !!a.werkbank?.token, this.guide, () => (this.guide = !this.guide), true))}`;
  }

  // ================================================================ Benachrichtigungen
  private notifications() {
    const users = this.a.users;
    const devs: any[] = this.a.notify_devices || [];
    const ov: Record<string, string> = this.a.notify_overrides || {};
    const setOv = (key: string, uid: string) => {
      const next = { ...ov };
      if (uid) next[key] = uid; else delete next[key];
      this.set("notify_overrides", next);
    };
    const byUser = new Map<string, string[]>();
    for (const d of devs) {
      const uid = ov[d.key] !== undefined ? ov[d.key] : d.user_id;
      if (uid) byUser.set(uid, [...(byUser.get(uid) || []), d.name]);
    }
    return html`
      ${group(t("Geräte und Personen"), devs.length ? html`<div class="tw"><table><tr><th>${t("Gerät")}</th><th>${t("Person")}</th><th>${t("Herkunft")}</th></tr>
        ${devs.map((d: any) => { const uid = ov[d.key] !== undefined ? ov[d.key] : (d.user_id || "");
          return html`<tr><td><b>${d.name}</b>${d.available ? nothing : html` <span class="chip">${t("nicht erreichbar")}</span>`}
              <div class="hint">${d.service || d.entity_id || t("kein Dienst")}</div></td>
            <td><select style="width:auto;padding:6px 8px" @change=${(e: any) => setOv(d.key, e.target.value)}>
              <option value="" ?selected=${!uid}>– ${t("keine Person")} –</option>
              ${users.map((u: any) => html`<option value=${u.id} ?selected=${uid === u.id}>${u.name}</option>`)}</select></td>
            <td class="hint">${ov[d.key] !== undefined ? html`${t("von dir zugeordnet")}${d.user_id && d.user_id !== ov[d.key] ? " " + t("(Home Assistant sagt: {name})", { name: users.find((u: any) => u.id === d.user_id)?.name || t("andere Person") }) : ""}`
              : d.user_id ? t("aus Home Assistant") : t("in Home Assistant keiner Person zugeordnet")}</td></tr>`; })}</table></div>`
        : empty("bell", t("Keine Geräte gefunden – die Home-Assistant-App muss auf dem Handy eingerichtet sein.")),
        { desc: t("Ein Handy gehört der Person, die die Home-Assistant-App darauf eingerichtet hat. Stimmt eine Zuordnung nicht, korrigierst du sie hier – die Korrektur überlebt neue Anmeldungen des Geräts.") })}
      ${group(t("Übersicht je Person"), html`${users.filter((u: any) => u.is_active).map((u: any) => row(u.name, byUser.get(u.id)?.join(", ") || t("kein Gerät"), nothing))}`,
        { desc: t("Hat eine Person mehrere Geräte, wählt sie selbst; hat sie nur eines, gilt das automatisch.") })}`;
  }

  // ================================================================ Weitere Dienste
  private services() {
    const a = this.a;
    return html`
      ${websuche({ a, set: (k, v, o) => this.set(k, v, o), saved: () => this.saved(), requestUpdate: () => this.requestUpdate() })}
      ${group(t("Sprachausgabe"), html`
        ${switchRow(t("Eigene Stimme des Roboters"), html`${t("Klingt auf jedem Gerät gleich. Dafür geht jeder vorgelesene Antworttext an den Vorlesedienst von Microsoft Edge (über das Paket edge-tts). Ausgeschaltet liest die Sprachausgabe von Home Assistant oder des Browsers vor – dann verlässt kein Antworttext Home Assistant für die Stimme.")}
            ${a.speech?.installed === false ? html`<br><span style="color:var(--lm-err)">${t("Das Paket edge-tts ist nicht installiert.")}</span>` : nothing}`,
          a.speech?.enabled !== false, (on) => this.set("speech", { ...(a.speech || {}), enabled: on }))}`)}
      ${this.messagesGroup()}
      ${group(t("Dashboards"), html`
        ${row(t("Modell-Läufe je Person und Tag"), t("So oft dürfen Kacheln mit Modell-Quelle je Person am Tag laufen (0 = ohne Grenze). Kacheln aus Home Assistant zählen nicht."),
          html`<input class="short" type="number" min="0" max="10000" .value=${String(a.dashboards?.tile_budget ?? 96)}
            @input=${(e: any) => this.set("dashboards", { ...a.dashboards, tile_budget: Number(e.target.value) })}>`)}
        ${row(t("Gleichzeitige Kachel-Läufe"), t("Eigene Warteschlange neben den geplanten Aufgaben. Mehr gleichzeitige Läufe teilen sich die Limits des Anbieters."),
          html`<select style="min-width:80px" @change=${(e: any) => this.set("dashboards", { ...a.dashboards, tile_parallel: Number(e.target.value) })}>
            ${[1, 2, 3].map(n => html`<option value=${n} ?selected=${(a.dashboards?.tile_parallel || 1) === n}>${n}</option>`)}</select>`)}`)}
      ${this.searchIndexGroup()}
      ${this.backgroundsGroup()}`;
  }

  /** Nachricht schreiben und Schreibstil lernen (ADR 0015): zwei Schalter, beide standardmäßig an. */
  private messagesGroup() {
    const m = this.a.messages || {};
    return group(t("Nachrichten"), html`
      ${switchRow(t("Nachrichten generieren"), t("Popup „Nachricht schreiben“ an Chat-Antworten und gelesenen Mails (Expertenansicht). Entwürfe schreibt ein internes Modell ohne Werkzeuge; gesendet wird nur auf Knopfdruck der Person."),
        m.enabled !== false, (on) => this.set("messages", { ...m, enabled: on }))}
      ${switchRow(t("Schreibstil lernen"), t("Personen können aus eigenen Texten (gesendete Mails, Dokumente) ein Stilprofil lernen lassen, und Korrekturen an Entwürfen werden als Beobachtung gemerkt. Nur mit internen Modellen; Rohtexte werden nicht gespeichert. Ausschalten, wenn der Datenschutz das in deiner Organisation verlangt – vorhandene Profile bleiben nutzbar."),
        m.style !== false, (on) => this.set("messages", { ...m, style: on }))}`);
  }

  /** Chatsuche: Größe des Suchindex im Arbeitsspeicher (search.py) und „Jetzt aufräumen“. */
  private searchIndexGroup() {
    const si = this.a.search_index || {};
    const mb = ((si.bytes || 0) / 1e6).toLocaleString(undefined, { maximumFractionDigits: 1 });
    return group(t("Chatsuche"), html`
      ${row(t("Suchindex: Höchstzahl Chats im Arbeitsspeicher"),
        t("Gezählt werden Chats (nicht Zeichen oder Treffer), für alle Personen zusammen. So viele Chat-Texte hält LLMitMir im Arbeitsspeicher, damit die Suche im Inhalt schnell ist. Ist die Zahl zu klein, kommen nur die jüngsten Chats der suchenden Person in den Index, ältere werden nicht durchsucht, und die Indizes anderer Personen werden verworfen und beim nächsten Suchen neu aufgebaut (langsamer). Höher: mehr ältere Chats auffindbar, mehr Arbeitsspeicher (siehe Belegung). Sinnvoll: etwas mehr als alle Chats zusammen, 5000 reicht meist. 0 = kein Index: Jede Suche liest dann die jüngsten 400 Chats von der Platte (langsamer, ältere Chats werden nicht durchsucht)."),
        html`<input class="short" type="number" min="0" max="100000" step="500" .value=${String(si.limit ?? 5000)}
          @input=${(e: any) => this.set("search_index", { ...si, limit: Number(e.target.value) })}> <span class="hint">${t("Chats")}</span>`)}
      ${row(t("Belegung"), t("Wer {m} Minuten nicht gesucht hat, fällt von selbst heraus. „Jetzt aufräumen“ kürzt sofort auf die gespeicherte Höchstzahl – die am längsten nicht Suchenden zuerst.", { m: si.idle_minutes ?? 30 }),
        html`<div class="row" style="gap:10px;flex-wrap:wrap"><span class="hint">${t("Chats im Index: {n} · Personen: {p} · etwa {mb} MB", { n: si.chats ?? 0, p: si.people ?? 0, mb })}</span>
          <button class="btn" @click=${() => this.trimIndex()}>${icon("trash", 16)} ${t("Jetzt aufräumen")}</button></div>`)}`);
  }
  /** Eigene Hintergrundbilder: Höchstzahl je Person (backgrounds.py, ADR 0011). 0 = ausgeschaltet; vorhandene Bilder bleiben. */
  private backgroundsGroup() {
    const bg = this.a.backgrounds || {};
    return group(t("Hintergrundbilder"), html`
      ${row(t("Eigene Bilder: höchstens so viele je Person"),
        t("Personen können eigene Bilder als Hintergrund für Chats, Projekte und Sektionen hochladen (privat, höchstens 2 MB, auf 1024 Pixel verkleinert, ohne Ortsangaben). 0 = ausgeschaltet. Vorhandene Bilder bleiben, nur Neues geht dann nicht mehr."),
        html`<input class="short" type="number" min="0" max="100" step="1" .value=${String(bg.limit ?? 20)}
          @input=${(e: any) => this.set("backgrounds", { limit: Number(e.target.value) })}>`)}`);
  }
  private async trimIndex() {
    if (!(await this.saved())) return;  // erst die eingestellte Höchstzahl speichern, dann darauf kürzen
    try {
      const r = await store.api.ws("admin/search_index_trim");
      this.a = { ...this.a, search_index: r };
      store.notify(t("{n} Chats aus dem Suchindex entfernt", { n: r.removed }));
    } catch (e: any) { store.notify(e.message); }
  }

  // ================================================================ Rahmen
  private tabLink(id: string, text: string) {
    return html`<a href="#" @click=${(e: Event) => { e.preventDefault(); this.pick(id); }}>${text}</a>`;
  }
  private items(): NavItem[] {
    const a = this.a;
    const noAccess = !a.allowed_users.length;
    return [
      { id: "people", label: t("Personen"), icon: "mdi:account-group-outline", badge: noAccess ? "!" : null },
      { id: "providers", label: t("Anbieter & Schlüssel"), icon: "cloud" },
      { id: "models", label: t("Modelle"), icon: "sparkle", badge: this.unassignedCount() ? "!" : null },
      { id: "costs", label: t("Externe Modelle & Kosten"), icon: "euro" },
      { id: "zulassung", label: t("Modellzulassung"), icon: "mdi:shield-check-outline" },  // modellzulassung.ts (KI-Strategie P0.2)
      { id: "credentials", label: t("Zugänge & Konnektoren"), icon: "key", sep: true },
      { id: "skills", label: t("Skills"), icon: "skill" },
      { id: "org", label: t("Rollen & Teams"), icon: "mdi:sitemap-outline", badge: a.org?.enabled && a.org_info?.warnings?.length ? "!" : null },
      { id: "policy", label: t("Gruppen-Policy"), icon: "mdi:shield-account-outline", badge: this.antraege ? String(this.antraege) : null },  // policyadmin.ts (KI-Strategie P0.22)
      { id: "code", label: t("Code"), icon: "code" },
      { id: "werkbank", label: t("Werkbank"), icon: "mdi:console" },
      { id: "meldungen", label: t("Meldungen"), icon: "mdi:bell-ring-outline", badge: meldeBadge(store.data?.meldungen) },  // meldestelle.ts (ADR-0029)
      { id: "notifications", label: t("Benachrichtigungen"), icon: "bell" },
      { id: "services", label: t("Weitere Dienste"), icon: "mdi:application-cog-outline" },
      { id: "monitoring", label: t("Monitoring"), icon: "shield", sep: true },
      { id: "context", label: t("Kontextauslastung"), icon: "mdi:gauge" },  // ctxmonitor.ts, auch lange Chats (ADR 0017)
    ];
  }
  private pick(id: string) {
    // Eingebettet (Seite „Kein Zugriff“) gibt es keine eigene Adresse – dort nur den Bereich wechseln.
    if (this.embedded) this.tab = id; else navigate(`/admin/${id}`);
    this.scrollTop = 0;
  }
  @property({ type: Boolean }) embedded = false;
  render() {
    const a = this.a;
    if (!a) return html`<div class="sp"><lm-spark></lm-spark></div>`;
    const items = this.items();
    const active = items.find(i => i.id === this.tab)?.id || items[0].id;
    const meta: Record<string, [string, string, () => any]> = {
      people: [t("Personen"), t("Wer LLMitMir nutzen darf, wie viel und in welcher Ansicht."), () => this.people()],
      providers: [t("Anbieter & Schlüssel"), t("Woher die KI kommt und mit welchen Schlüsseln die Anfragen laufen."), () => this.providers()],
      models: [t("Modelle"), t("Welche Modelle freigegeben sind und welche LLMitMir standardmäßig nimmt."), () => this.models()],
      costs: [t("Externe Modelle & Kosten"), t("Kostenpflichtige Modelle: Preise, wer sie nutzen darf und wie viel."), () => this.costs()],
      zulassung: [t("Modellzulassung"), t("Ob ein Modell lokal oder extern läuft und welche Modelle überhaupt genutzt werden dürfen."), () => html`<lm-modellzulassung @klassen=${() => void this.load(true)}></lm-modellzulassung>`],
      credentials: [t("Zugänge & Konnektoren"), t("Wie Personen andere Systeme anbinden und was mit ihren Daten passieren darf."), () => this.credentials()],
      skills: [t("Skills"), t("Vorgaben für alle und Prüfregeln für eigene Skills."), () => this.skills()],
      org: [t("Rollen & Teams"), t("Wer in welchem Team arbeitet, wer leitet – und welche Vorgaben für welche Rolle gelten."), () => orgSection(this.orgHost())],
      policy: [t("Gruppen-Policy"), t("Welche Grenzen für welches Team gelten und wer erweiterte Funktionen nutzen darf."), () => html`<lm-policyadmin @antraege=${(e: CustomEvent) => { this.antraege = e.detail; }}></lm-policyadmin>`],
      code: [t("Code"), t("Arbeit in GitLab- und Nextcloud-Ordnern: wie groß eine Datei sein darf und wer Code nutzt."),
        () => adminCode(this.a.code, this.users(), (v) => this.set("code", v))],
      werkbank: [t("Werkbank"), t("Ein abgeschotteter Rechner, auf dem die Modelle Programme ausführen."), () => this.werkbank()],
      meldungen: [t("Meldungen"), t("Was Admins wissen müssen, und wie sie es außerhalb von LLMitMir erfahren."), () => html`<lm-meldestelle></lm-meldestelle>`],
      notifications: [t("Benachrichtigungen"), t("Welches Handy zu welcher Person gehört."), () => this.notifications()],
      services: [t("Weitere Dienste"), t("Websuche, Sprachausgabe, Dashboards und Chatsuche."), () => this.services()],
      context: [t("Kontextauslastung"), t("Wie voll der Kontext der Modelle im Alltag ist, wie oft LLMitMir kürzen oder verdichten muss – je Modell, ohne Personen und ohne Inhalte."),
        () => html`<lm-ctx-monitor .cfg=${{ ...CTX_DEFAULT, ...(this.a.ctx_monitor || {}) }} .change=${(v: any) => this.set("ctx_monitor", v)}></lm-ctx-monitor>`],
      monitoring: [t("Monitoring"), t("Welcher Agent mit welchem Zugang worauf zugegriffen hat – nur Metadaten (Werkzeug, Zugang, Server und Pfad, Entitäten, Modell, Ergebnis, wer freigegeben hat), nie Inhalte. Jeder Chat, jede Code-Session und jede Teilaufgabe ist ein eigener Agent; eine geplante Aufgabe oder Kachel ist über alle Läufe derselbe Agent."), () => html`<div class="hint" style="margin-bottom:12px">${t("Wie voll der Kontext der Modelle im Alltag ist und wie oft gekürzt wird, steht unter")} ${this.tabLink("context", t("Kontextauslastung"))}.</div><lm-stt-monitor></lm-stt-monitor><lm-monitoring embedded></lm-monitoring>`],
    };
    const [heading, lead, body] = meta[active];
    return settingsLayout({ title: t("Admin"), items, active, pick: (id) => this.pick(id), heading, lead, body: body(),
    });
  }
}

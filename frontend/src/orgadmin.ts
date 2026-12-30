// Admin → Rollen & Teams (Paket 17, ADR-0013): Organisation (Teams unter Gruppen, Leitungen und Stellvertretungen,
// Mitglieder), Rollen (feste aus dem Baum, freie von Hand) und Pflichtaufgaben je Rolle.
// Eigenes Modul mit Wirt-Schnittstelle, damit es später ohne Umbau in ein Popup wandern kann (feature/menue-popup).
// Gespeichert wird wie überall im Admin automatisch über die Bereiche „org“ und „role_tasks“ von admin/save
// (autosave.ts); heikle Änderungen fragt der Server ab, Konflikte laden neu.
import { html, nothing } from "lit";
import { icon, confirmDialog } from "./ui";
import { navigate } from "./api";
import { t, tb } from "./i18n";
import { group, row, pad, toggle, more, empty } from "./setui";

export type OrgUi = { unit: string | null; role: string | null; task: number };
export type OrgHost = {
  /** Stand der Admin-Seite (admin/get bzw. admin/save). */
  a: any;
  /** Ändern und automatisch speichern (wie AdminPage.set). */
  set: (k: string, v: any, o?: { now?: boolean; later?: boolean; confirmed?: boolean }) => void;
  ui: OrgUi;
  setUi: (patch: Partial<OrgUi>) => void;
  /** Modelle und Werkzeuge aus dem Stand der Person (store.data). */
  models: any[];
  tools: Record<string, any>;
};

export const orgUiStart = (): OrgUi => ({ unit: null, role: null, task: -1 });

const BUILTIN_SHOWN = ["member", "team_lead", "group_lead"];   // „top_lead“ (Geschäftsführung) ist vorbereitet, aber ausgeblendet
const newId = (p: string) => p + Math.random().toString(36).slice(2, 10);

function people(h: OrgHost): any[] {
  return (h.a.users || []).filter((u: any) => u.is_active);
}
function nameOf(h: OrgHost, id: string) {
  return (h.a.users || []).find((u: any) => u.id === id)?.name || id;
}
function org(h: OrgHost): any {
  return h.a.org || { enabled: false, units: {}, roles: {}, labels: {} };
}
function setOrg(h: OrgHost, next: any, o: { confirmed?: boolean } = {}) {
  h.set("org", next, o);
}
function setUnit(h: OrgHost, id: string, patch: any) {
  const o = org(h);
  setOrg(h, { ...o, units: { ...o.units, [id]: { ...o.units[id], ...patch } } });
}
function levelLabel(h: OrgHost, lv: string) {
  const l = org(h).labels || {};
  // gespeicherte Bezeichnung (Vorgabe deutsch) wie die übrigen Texte vom Server übersetzen
  return tb(l[lv] || (lv === "group" ? "Gruppe" : lv === "top" ? "Geschäftsführung" : "Team"));
}
const kindLabel = (k: string) => (k === "deputy" ? t("Stellvertretung") : t("Leitung"));

/** Der ganze Bereich. */
export function orgSection(h: OrgHost) {
  return html`${enableGroup(h)}${org(h).enabled ? html`${unitsGroup(h)}${rolesGroup(h)}${roleTasksGroup(h)}` : nothing}`;
}

// ---------------------------------------------------------------- Schalter und Hinweise
function enableGroup(h: OrgHost) {
  const o = org(h);
  const warn: string[] = h.a.org_info?.warnings || [];
  return group(t("Rollen & Teams"), html`
    ${row(t("Rollen & Teams verwenden"), t("Teams, Gruppen und Leitungen festlegen; darauf bauen rollenbasierte Skills und Pflichtaufgaben auf."),
      toggle(!!o.enabled, (on) => setOrg(h, { ...o, enabled: on }), { label: t("Rollen & Teams verwenden") }))}
    ${o.enabled && warn.length ? pad(html`<div class="banner">${icon("alert")}<div>${warn.map(w => html`<div>${tb(w)}</div>`)}</div></div>`) : nothing}`,
    { desc: html`${t("Eine Leitungsrolle gibt keinen Zugriff auf Chats, Projekte, Dateien oder Kosten anderer. Jede Person sieht ihre Einheit, ihre Leitungen und alle Vorgaben für sie.")}
      ${more(t("Vor dem Einschalten Datenschutz und Mitbestimmung (Betriebs- bzw. Personalrat) klären – das ist kein Rechtsrat. Ein Datenblatt beschreibt, welche Daten die Funktion speichert und wer was sieht (docs/ROLLEN.md)."))}` });
}

// ---------------------------------------------------------------- Teams und Gruppen
function unitsGroup(h: OrgHost) {
  const o = org(h);
  const units: any[] = Object.values(o.units || {});
  const open = h.ui.unit && o.units?.[h.ui.unit] ? o.units[h.ui.unit] : null;
  const title = t("Teams und Gruppen");
  if (open) return group(title, unitEditor(h, open));
  const add = (level: string) => {
    const id = newId("u");
    const name = level === "group" ? t("Neue Gruppe") : t("Neues Team");
    setOrg(h, { ...o, units: { ...o.units, [id]: { id, name: uniqueName(units, level, name), level, parent: null, leads: [], members: [] } } });
    h.setUi({ unit: id });
  };
  const tile = (u: any) => html`<button class="kntile" @click=${() => h.setUi({ unit: u.id })}>
      <span class="kic">${icon(u.level === "group" ? "mdi:account-group-outline" : "mdi:account-multiple-outline", 20)}</span>
      <span class="ktx"><b>${u.name}</b>
        <span class="hint clamp2">${u.leads.length ? u.leads.map((e: any) => `${nameOf(h, e.user_id)} (${kindLabel(e.kind)})`).join(", ") : t("ohne Leitung")}</span>
        <span class="kchips"><span class="chip">${levelLabel(h, u.level)}</span>
          ${u.members.length ? html`<span class="chip">${t("{n} Mitglieder", { n: u.members.length })}</span>` : nothing}</span></span>
      <span class="kgo">${icon("right", 18)}</span></button>`;
  const groups = units.filter(u => u.level !== "team");
  const loose = units.filter(u => u.level === "team" && !(u.parent && o.units[u.parent]));
  return group(title, html`
    ${units.length ? nothing : empty("mdi:sitemap-outline", t("Noch keine Teams oder Gruppen. Leg zuerst eine Gruppe an, dann die Teams darin."))}
    ${groups.map(g => html`<div class="hint" style="padding:12px 16px 0;font-weight:600">${g.name}</div>
      <div class="kntiles" style="padding-top:6px">${tile(g)}${units.filter(u => u.parent === g.id).map(u => tile(u))}</div>`)}
    ${loose.length ? html`<div class="hint" style="padding:12px 16px 0;font-weight:600">${t("Ohne Gruppe")}</div>
      <div class="kntiles" style="padding-top:6px">${loose.map(u => tile(u))}</div>` : nothing}
    <div class="kntiles">
      <button class="kntile add" @click=${() => add("group")}><span class="kic">${icon("plus", 20)}</span><span class="ktx"><b>${t("Gruppe hinzufügen")}</b></span></button>
      <button class="kntile add" @click=${() => add("team")}><span class="kic">${icon("plus", 20)}</span><span class="ktx"><b>${t("Team hinzufügen")}</b></span></button>
    </div>`, { desc: html`${t("Jede Person ist höchstens in einer Einheit Mitglied. Berichtet wird an die Einheit: alle ihre Leitungen und Stellvertretungen lesen mit. Hat eine Einheit keine Leitung, geht es eine Ebene höher.")}
    ${t("Grenzen und Rechte-Rollen je Einheit:")} <a href="#" @click=${(e: Event) => { e.preventDefault(); navigate("/admin/policy"); }}>${t("Gruppen-Policy")}</a>` });
}

function uniqueName(units: any[], level: string, base: string) {
  let n = 1, name = base;
  while (units.some(u => u.level === level && u.name.toLowerCase() === name.toLowerCase())) name = `${base} ${++n}`;
  return name;
}

/** Wer schon irgendwo Mitglied ist (eine Stammeinheit je Person). */
function homeOf(h: OrgHost, uid: string): any {
  return Object.values(org(h).units || {}).find((u: any) => u.members.includes(uid));
}

function unitEditor(h: OrgHost, u: any) {
  const o = org(h);
  const set = (patch: any) => setUnit(h, u.id, patch);
  const parents = Object.values(o.units).filter((p: any) => (u.level === "team" ? p.level === "group" : u.level === "group" ? p.level === "top" : false));
  const leadIds = u.leads.map((e: any) => e.user_id);
  const freeForLead = people(h).filter(p => !leadIds.includes(p.id) && !u.members.includes(p.id));
  const freeForMember = people(h).filter(p => !leadIds.includes(p.id) && !u.members.includes(p.id) && !homeOf(h, p.id));
  const drop = async () => {
    if (!(await confirmDialog(t("{name} löschen? Mitglieder und Leitungen verlieren damit diese Zuordnung.", { name: `„${u.name}“` }), t("Löschen")))) return;
    const units = Object.fromEntries(Object.entries(o.units).filter(([k]) => k !== u.id)
      .map(([k, v]: any) => [k, v.parent === u.id ? { ...v, parent: null } : v]));
    setOrg(h, { ...o, units }, { confirmed: true });
    h.setUi({ unit: null });
  };
  return html`<div class="pad"><div class="row" style="flex-wrap:wrap;gap:8px">
      <button class="btn ghost" @click=${() => h.setUi({ unit: null })}>${icon("left", 16)} ${t("Alle Teams und Gruppen")}</button><span class="grow"></span>
      <button class="btn ghost danger" @click=${drop}>${icon("trash", 16)} ${t("Löschen")}</button></div></div>
    ${pad(html`<div class="kform">
      <div class="two"><label class="f"><span>${t("Name")}</span><input .value=${u.name} @input=${(e: any) => set({ name: e.target.value })}></label>
        <label class="f"><span>${t("Ebene")}</span><select @change=${(e: any) => set({ level: e.target.value, parent: null })}>
          ${["team", "group"].map(lv => html`<option value=${lv} ?selected=${u.level === lv}>${levelLabel(h, lv)}</option>`)}</select></label></div>
      ${u.level === "team" ? html`<label class="f"><span>${t("Gehört zu")}</span><select @change=${(e: any) => set({ parent: e.target.value || null })}>
        <option value="">${t("keiner Gruppe")}</option>
        ${parents.map((p: any) => html`<option value=${p.id} ?selected=${u.parent === p.id}>${p.name}</option>`)}</select></label>` : nothing}
      <div class="card"><b>${t("Leitung")}</b>
        <div class="hint">${t("Mehrere sind möglich (Doppelspitze, fusionierte Gruppe). Leitung und Stellvertretung sind gleichberechtigt.")}</div>
        ${u.leads.map((e: any, i: number) => html`<div style="display:flex;gap:8px;align-items:center;margin-top:8px">
          <span style="flex:1;min-width:0">${nameOf(h, e.user_id)}</span>
          <select style="width:auto;flex:none" @change=${(ev: any) => set({ leads: u.leads.map((x: any, j: number) => (j === i ? { ...x, kind: ev.target.value } : x)) })}>
            ${["lead", "deputy"].map(k => html`<option value=${k} ?selected=${e.kind === k}>${kindLabel(k)}</option>`)}</select>
          <button class="iconbtn" title=${t("Entfernen")} @click=${() => set({ leads: u.leads.filter((_: any, j: number) => j !== i) })}>${icon("close", 16)}</button></div>`)}
        ${freeForLead.length ? html`<select style="margin-top:8px" @change=${(e: any) => { if (e.target.value) set({ leads: [...u.leads, { user_id: e.target.value, kind: u.leads.length ? "deputy" : "lead" }] }); e.target.value = ""; }}>
          <option value="">${t("Leitung hinzufügen …")}</option>${freeForLead.map(p => html`<option value=${p.id}>${p.name}</option>`)}</select>` : nothing}</div>
      <div class="card"><b>${t("Mitglieder")}</b>
        <div class="tags" style="margin-top:8px;justify-content:flex-start;flex-wrap:wrap">${u.members.length ? u.members.map((m: string) => html`<span class="chip">${nameOf(h, m)}
          <button class="iconbtn" style="width:20px;height:20px" title=${t("Entfernen")} @click=${() => set({ members: u.members.filter((x: string) => x !== m) })}>${icon("close", 12)}</button></span>`)
          : html`<span class="hint">${t("Noch keine Mitglieder.")}</span>`}</div>
        ${freeForMember.length ? html`<select style="margin-top:8px" @change=${(e: any) => { if (e.target.value) set({ members: [...u.members, e.target.value] }); e.target.value = ""; }}>
          <option value="">${t("Mitglied hinzufügen …")}</option>${freeForMember.map(p => html`<option value=${p.id}>${p.name}</option>`)}</select>` : nothing}
        <div class="hint" style="margin-top:6px">${t("Wer schon in einer anderen Einheit ist, steht hier nicht zur Wahl. Weitere Zugehörigkeiten gehen über freie Rollen.")}</div></div>
    </div>`)}`;
}

// ---------------------------------------------------------------- Rollen
function rolesGroup(h: OrgHost) {
  const o = org(h);
  const roles = o.roles || {};
  const setRole = (id: string, patch: any) => setOrg(h, { ...o, roles: { ...roles, [id]: { ...roles[id], ...patch } } });
  const free = Object.entries(roles).filter(([id]) => !["member", "team_lead", "group_lead", "top_lead"].includes(id));
  const add = () => { const id = newId("r"); setOrg(h, { ...o, roles: { ...roles, [id]: { name: uniqueRole(roles, t("Neue Rolle")), description: "", members: [] } } }); h.setUi({ role: id }); };
  const freePeople = (r: any) => people(h).filter(p => !(r.members || []).includes(p.id));
  return group(t("Rollen"), html`
    ${BUILTIN_SHOWN.map(id => row(html`<input .value=${roles[id]?.name || ""} @input=${(e: any) => setRole(id, { name: e.target.value })} aria-label=${t("Name der Rolle")}>`,
      t("Ergibt sich aus Teams und Gruppen."),
      html`<textarea rows="2" style="min-width:min(320px,60vw)" placeholder=${t("Rollenkontext: was diese Rolle ausmacht")} .value=${roles[id]?.description || ""}
        @input=${(e: any) => setRole(id, { description: e.target.value })}></textarea>`, { stack: true }))}
    ${free.map(([id, r]: any) => h.ui.role === id ? pad(html`<div class="card kform">
        <div class="row" style="gap:8px"><input class="grow" .value=${r.name} @input=${(e: any) => setRole(id, { name: e.target.value })} aria-label=${t("Name der Rolle")}>
          <button class="btn ghost" @click=${() => h.setUi({ role: null })}>${t("Fertig")}</button>
          <button class="btn ghost danger" @click=${async () => {
            if (!(await confirmDialog(t("Rolle {name} löschen?", { name: `„${r.name}“` }), t("Löschen")))) return;
            setOrg(h, { ...o, roles: Object.fromEntries(Object.entries(roles).filter(([k]) => k !== id)) }); h.setUi({ role: null }); }}>${icon("trash", 16)}</button></div>
        <textarea rows="2" placeholder=${t("Rollenkontext: was diese Rolle ausmacht")} .value=${r.description || ""} @input=${(e: any) => setRole(id, { description: e.target.value })}></textarea>
        <div class="tags" style="justify-content:flex-start;flex-wrap:wrap">${(r.members || []).map((m: string) => html`<span class="chip">${nameOf(h, m)}
          <button class="iconbtn" style="width:20px;height:20px" title=${t("Entfernen")} @click=${() => setRole(id, { members: r.members.filter((x: string) => x !== m) })}>${icon("close", 12)}</button></span>`)}</div>
        ${freePeople(r).length ? html`<select @change=${(e: any) => { if (e.target.value) setRole(id, { members: [...(r.members || []), e.target.value] }); e.target.value = ""; }}>
          <option value="">${t("Person hinzufügen …")}</option>${freePeople(r).map(p => html`<option value=${p.id}>${p.name}</option>`)}</select>` : nothing}</div>`)
      : row(r.name, r.description || t("{n} Personen", { n: (r.members || []).length }), html`<button class="btn ghost" @click=${() => h.setUi({ role: id })}>${t("Bearbeiten")}</button>`))}
    ${pad(html`<button class="btn" @click=${add}>${icon("plus", 16)} ${t("Eigene Rolle hinzufügen")}</button>`)}`,
    { desc: t("Rollen bestimmen, welche zentralen Skills und Pflichtaufgaben für jemanden gelten. Sie erben nichts voneinander – weise Vorgaben bei Bedarf mehreren Rollen zu.") });
}

function uniqueRole(roles: Record<string, any>, base: string) {
  let n = 1, name = base;
  while (Object.values(roles).some((r: any) => (r.name || "").toLowerCase() === name.toLowerCase())) name = `${base} ${++n}`;
  return name;
}

/** Chips zum An- und Abwählen von Rollen (für zentrale Skills und Pflichtaufgaben). */
export function rolePicker(roles: any[], cur: string[], change: (next: string[]) => void, allLabel = true) {
  const has = (id: string) => cur.includes(id);
  return html`<div class="tags" style="justify-content:flex-start;flex-wrap:wrap">${roles.filter(r => allLabel || r.id !== "all").filter(r => r.id !== "top_lead").map(r => html`<button
    class="chip ${has(r.id) ? "accent" : ""}" aria-pressed=${has(r.id) ? "true" : "false"}
    @click=${() => change(has(r.id) ? cur.filter(x => x !== r.id) : [...cur.filter(x => (r.id === "all" ? false : x !== "all")), r.id])}>${tb(r.name)}</button>`)}</div>`;
}

// ---------------------------------------------------------------- Pflichtaufgaben
const NOTIFY = (): [string, string][] => [["always", t("nach jedem Lauf")], ["on_change", t("nur bei neuem Ergebnis, Rückfrage oder Fehler")],
  ["error", t("nur bei Fehlern")], ["never", t("nie")]];

function roleTasksGroup(h: OrgHost) {
  const list: any[] = h.a.role_tasks || [];
  const desc = html`${t("Geplante Aufgaben, die für alle mit einer Rolle gelten. Sie laufen als die Person – mit ihrem Schlüssel, ihren Zugängen und Rechten – und melden das Ergebnis nur ihr. Ändern, pausieren oder löschen kann sie nur der Admin.")}
    ${more(t("Pflichtaufgaben laufen nur mit Modellen des Hauptanbieters. Braucht eine Aufgabe einen Zugang (z. B. Nextcloud), ordnet die Person ihren eigenen zu; bis dahin wartet die Aufgabe. Sie zählen auf das Tageskontingent der Person; ist es aufgebraucht, laufen sie bis zum eigenen Tagesbudget weiter."))}`;
  const i = h.ui.task;
  if (i >= 0 && i < list.length) return group(t("Pflichtaufgaben"), roleTaskEditor(h, list[i], i), { desc });
  const add = () => {
    h.set("role_tasks", [...list, { id: newId("p"), name: uniqueTask(list, t("Neue Pflichtaufgabe")), prompt: t("Beschreibe, was bei jedem Lauf passieren soll."),
      roles: ["member"], schedule: { type: "weekly", time: "15:00", days: [5] }, notify: "on_change", allow_write: [], needs_creds: [], enabled: false }]);
    h.setUi({ task: list.length });
  };
  const roleName = (id: string) => (h.a.org_info?.roles || []).find((r: any) => r.id === id)?.name || id;
  return group(t("Pflichtaufgaben"), html`
    ${list.length ? nothing : empty("task", t("Noch keine Pflichtaufgaben – etwa ein Wochenbericht für alle Teammitglieder."))}
    <div class="kntiles">${list.map((x: any, j: number) => html`<button class="kntile ${x.enabled === false ? "off" : ""}" @click=${() => h.setUi({ task: j })}>
        <span class="kic">${icon("task", 20)}</span>
        <span class="ktx"><b>${x.name}</b><span class="hint clamp2">${x.description || (x.roles || []).map((r: string) => tb(roleName(r))).join(", ")}</span>
          <span class="kchips">${x.enabled === false ? html`<span class="chip">${t("aus")}</span>` : html`<span class="chip ok">${t("aktiv")}</span>`}
            ${(x.roles || []).map((r: string) => html`<span class="chip">${tb(roleName(r))}</span>`)}
            ${x.allow_write?.length ? html`<span class="chip warn" title=${x.allow_write.join(", ")}>${icon("edit", 12)} ${t("schreibt")}</span>` : nothing}</span></span>
        <span class="kgo">${icon("right", 18)}</span></button>`)}
      <button class="kntile add" @click=${add}><span class="kic">${icon("plus", 20)}</span><span class="ktx"><b>${t("Pflichtaufgabe hinzufügen")}</b></span></button></div>`,
    { desc });
}

function uniqueTask(list: any[], base: string) {
  let n = 1, name = base;
  while (list.some(x => (x.name || "").toLowerCase() === name.toLowerCase())) name = `${base} ${++n}`;
  return name;
}

function roleTaskEditor(h: OrgHost, x: any, i: number) {
  const list: any[] = h.a.role_tasks || [];
  const set = (patch: any) => h.set("role_tasks", list.map((y, j) => (j === i ? { ...y, ...patch } : y)));
  const s = x.schedule || { type: "weekly", time: "15:00", days: [5] };
  const sched = (patch: any) => set({ schedule: { ...s, ...patch } });
  const dn = ["So", "Mo", "Di", "Mi", "Do", "Fr", "Sa"].map(d => t(d));
  const writeTools = Object.entries(h.tools || {}).filter(([n, v]: any) => v.write && !v.confirm && n !== "dashboard_update");
  const credTypes: Record<string, string> = h.a.org_info?.credential_types || {};
  const toggleIn = (k: string, v: string) => { const cur: string[] = x[k] || []; set({ [k]: cur.includes(v) ? cur.filter(y => y !== v) : [...cur, v] }); };
  const drop = async () => {
    if (!(await confirmDialog(t("Pflichtaufgabe {name} löschen? Sie verschwindet bei allen Personen; ihre bisherigen Läufe bleiben.", { name: `„${x.name}“` }), t("Löschen")))) return;
    h.set("role_tasks", list.filter((_, j) => j !== i), { confirmed: true }); h.setUi({ task: -1 });
  };
  return html`<div class="pad"><div class="row" style="flex-wrap:wrap;gap:8px">
      <button class="btn ghost" @click=${() => h.setUi({ task: -1 })}>${icon("left", 16)} ${t("Alle Pflichtaufgaben")}</button><span class="grow"></span>
      ${toggle(x.enabled !== false, (on) => set({ enabled: on }), { label: t("aktiv") })} <span class="hint">${x.enabled !== false ? t("aktiv") : t("aus")}</span>
      <button class="btn ghost danger" @click=${drop}>${icon("trash", 16)} ${t("Löschen")}</button></div></div>
    ${pad(html`<div class="kform">
      <div class="two"><label class="f"><span>${t("Name")}</span><input .value=${x.name || ""} @input=${(e: any) => set({ name: e.target.value })}></label>
        <label class="f"><span>${t("Kurzbeschreibung für die Personen")}</span><input .value=${x.description || ""} @input=${(e: any) => set({ description: e.target.value })}></label></div>
      <div class="f"><span>${t("Gilt für")}</span>${rolePicker(h.a.org_info?.roles || [], x.roles || [], (next) => set({ roles: next }))}</div>
      <label class="f"><span>${t("Auftrag")}</span><textarea rows="10" .value=${x.prompt || ""} @input=${(e: any) => set({ prompt: e.target.value })}></textarea></label>
      <div class="card"><b>${t("Zeitplan")}</b><div class="two" style="margin-top:8px">
        <label class="f"><span>${t("Wiederholung")}</span><select @change=${(e: any) => sched({ type: e.target.value })}>
          ${[["daily", t("täglich")], ["weekdays", t("werktags (Mo–Fr)")], ["weekly", t("an bestimmten Wochentagen")], ["monthly", t("monatlich")]]
            .map(([k, l]) => html`<option value=${k} ?selected=${s.type === k}>${l}</option>`)}</select></label>
        <label class="f"><span>${t("Uhrzeit")}</span><input type="time" .value=${s.time || "08:00"} @change=${(e: any) => sched({ time: e.target.value })}></label>
        ${s.type === "monthly" ? html`<label class="f"><span>${t("Tag im Monat")}</span><input type="number" min="1" max="31" .value=${String(s.day || 1)} @change=${(e: any) => sched({ day: Number(e.target.value) })}></label>` : nothing}</div>
        ${s.type === "weekly" ? html`<div class="row" style="gap:4px;flex-wrap:wrap;margin-top:10px">${[1, 2, 3, 4, 5, 6, 0].map(d => html`<button class=${(s.days || [1]).includes(d) ? "btn primary" : "btn ghost"}
          @click=${() => { const st = new Set<number>(s.days || [1]); st.has(d) ? st.delete(d) : st.add(d); sched({ days: [...st] }); }}>${dn[d]}</button>`)}</div>` : nothing}</div>
      <div class="two">
        <label class="f"><span>${t("Modell")}</span><select @change=${(e: any) => set({ model: e.target.value || null })}>
          <option value="">${t("Standard")}</option>
          ${(h.models || []).filter((m: any) => !m.external && !m.billed).map((m: any) => html`<option value=${m.id} ?selected=${x.model === m.id}>${m.name}</option>`)}</select>
          <span class="hint">${t("Nur Modelle des Hauptanbieters – Daten über Beschäftigte gehen nie an externe Anbieter.")}</span></label>
        <label class="f"><span>${t("Benachrichtigen")}</span><select @change=${(e: any) => set({ notify: e.target.value })}>
          ${NOTIFY().map(([k, l]) => html`<option value=${k} ?selected=${(x.notify || "on_change") === k}>${l}</option>`)}</select></label></div>
      <div class="two">
        <label class="f"><span>${t("Zentraler Skill")}</span><select @change=${(e: any) => set({ central_skill_id: e.target.value || null })}>
          <option value="">${t("keiner")}</option>
          ${(h.a.central_skills || []).map((z: any) => html`<option value=${z.id} ?selected=${x.central_skill_id === z.id}>${z.name}</option>`)}</select></label>
        <label class="f"><span>${t("Tagesbudget über das Kontingent hinaus (Modellaufrufe)")}</span>
          <input type="number" min="0" .value=${String(x.budget_requests_day || 0)} @input=${(e: any) => set({ budget_requests_day: Number(e.target.value) || 0 })}>
          <span class="hint">${t("0 = keins: Ist das Tageskontingent der Person aufgebraucht, wartet die Aufgabe wie alles andere.")}</span></label></div>
      <div class="card"><b>${t("Braucht einen eigenen Zugang der Person")}</b>
        <div class="tags" style="margin-top:8px;justify-content:flex-start;flex-wrap:wrap">${Object.entries(credTypes).map(([k, l]) => html`<button class="chip ${(x.needs_creds || []).includes(k) ? "accent" : ""}"
          aria-pressed=${(x.needs_creds || []).includes(k) ? "true" : "false"} @click=${() => toggleIn("needs_creds", k)}>${tb(l)}</button>`)}</div></div>
      <div class="card"><b>${t("Freigaben für schreibende Aktionen")}</b>
        <div class="hint">${t("Läufe sind unbeaufsichtigt und können nicht nachfragen. Nur hier angehakte Aktionen sind erlaubt, alles andere wird abgelehnt.")}</div>
        <div class="tags" style="margin-top:8px;justify-content:flex-start;flex-wrap:wrap">${writeTools.map(([n, v]: any) => html`<button class="chip ${(x.allow_write || []).includes(n) ? "accent" : ""}"
          aria-pressed=${(x.allow_write || []).includes(n) ? "true" : "false"} @click=${() => toggleIn("allow_write", n)}>${tb(v.label || n)}</button>`)}</div></div>
      ${x.version ? html`<div class="hint">${t("Fassung {n} – eine Änderung gilt beim nächsten Lauf bei allen.", { n: x.version })}</div>` : nothing}
    </div>`)}`;
}

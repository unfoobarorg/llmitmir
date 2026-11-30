// Rollen & Teams aus Sicht der Person (Paket 17, ADR-0013): Pflichtaufgaben (nur lesen, eigene Zugänge zuordnen)
// und „Meine Organisation“ in den Einstellungen. Gilt in beiden Ansichten: Vorgaben sind verbindlich, also sichtbar.
import { html, nothing } from "lit";
import { icon, md, fmtTime } from "./ui";
import { store, navigate, isSimple } from "./api";
import { t, tb } from "./i18n";
import { group, row } from "./setui";

/** Chip in der Liste „Geplant“. */
export function roleChip(x: any) {
  if (!x.locked) return nothing;
  return html`<span class="chip" title=${t("Von deiner Organisation vorgegeben – ändern kann sie nur der Admin")}>${icon("lock", 13)} ${t("Vorgegeben")}</span>
    ${x.setup_missing?.length ? html`<span class="chip err" title=${t("Ordne erst einen eigenen Zugang zu")}>${icon("key", 13)} ${t("Zugang fehlt")}</span>` : nothing}`;
}

const credLabel = (k: string) => tb(store.data?.credential_types?.[k]?.label || k);

/** Seite einer Pflichtaufgabe: Auftrag und Zeitplan nur lesen, eigene Zugänge zuordnen, starten, Läufe. */
export function roleTaskPage(x: any) {
  const d = store.data || {};
  const live = (d.tasks || []).find((y: any) => y.id === x.id) || x;
  const runs = (live.runs || []).map((id: string) => (d.chats || []).find((c: any) => c.id === id)).filter(Boolean);
  const rt = live.role_task || {};
  const needs: string[] = rt.needs_creds || [];
  const creds: any[] = (d.credentials || []).filter((c: any) => !needs.length || needs.includes(c.type));
  const chosen: string[] = live.cred_allow || [];
  const pick = async (id: string, on: boolean) => {
    const next = on ? [...chosen, id] : chosen.filter(c => c !== id);
    try { await store.api.ws("task/role_credentials", { task_id: x.id, credentials: next }); await store.load(); }
    catch (e: any) { store.notify(e.message); }
  };
  const run = async () => {
    try { const r = await store.api.ws("task/run_now", { task_id: x.id }); store.notify(r.position > 0 ? t("In der Warteschlange (Platz {n})", { n: r.position }) : t("Läuft bereits")); }
    catch (e: any) { store.notify(e.message); }
  };
  const tools = d.tools || {};
  return html`<div class="page">
    <div class="row"><button class="iconbtn" @click=${() => navigate("/tasks")}>${icon("left")}</button><h1 class="grow">${live.name}</h1>
      <button class="btn" ?disabled=${!!live.setup_missing?.length} @click=${run}>${icon("play", 16)} ${t("Jetzt ausführen")}</button></div>
    <div class="banner">${icon("lock")}<div>${rt.roles?.length
      ? t("Von deiner Organisation vorgegeben für: {roles}. Auftrag, Zeitplan und Rechte legt der Admin fest. Die Aufgabe läuft als du und meldet das Ergebnis nur dir.", { roles: rt.roles.map((r: string) => tb(r)).join(", ") })
      : t("Von deiner Organisation vorgegeben. Auftrag, Zeitplan und Rechte legt der Admin fest. Die Aufgabe läuft als du und meldet das Ergebnis nur dir.")}</div></div>
    ${live.setup_missing?.length ? html`<div class="banner" style="background:color-mix(in srgb, var(--lm-err) 10%, var(--lm-panel))">${icon("key")}<div>
      <b>${t("Diese Aufgabe braucht einen eigenen Zugang von dir:")}</b> ${live.setup_missing.map(credLabel).join(", ")}.
      ${t("Bis du ihn unten zuordnest, läuft sie nicht.")}</div></div>` : nothing}
    <div class="form">
      ${rt.description ? html`<div class="card"><b>${t("Worum es geht")}</b><div class="hint" style="margin-top:6px;color:var(--lm-text)">${rt.description}</div></div>` : nothing}
      <div class="card"><b>${t("Zeitplan")}</b><div class="hint" style="margin-top:6px">${tb(live.schedule_text)}${live.enabled && live.next_run ? ` · ${t("nächster Lauf {x}", { x: fmtTime(live.next_run) })}` : ""}</div></div>
      <div class="card"><b>${t("Auftrag")}</b><div class="md" style="margin-top:6px">${md(live.prompt || "")}</div></div>
      <div class="card"><b>${t("Deine Zugänge für diese Aufgabe")}</b>
        <div class="hint" style="margin-top:4px">${t("Der Admin sieht deine Zugänge nicht – deshalb wählst du hier, welche die Aufgabe nutzen darf.")}</div>
        ${creds.length ? html`<div class="chips" style="margin-top:8px">${creds.map((c: any) => html`<button class=${chosen.includes(c.id) ? "on" : ""}
            aria-pressed=${chosen.includes(c.id) ? "true" : "false"} @click=${() => pick(c.id, !chosen.includes(c.id))}>${c.name} · ${credLabel(c.type)}</button>`)}</div>`
          : html`<div class="hint" style="margin-top:8px">${needs.length ? html`${t("Du hast noch keinen passenden Zugang.")}
            <a href="#" @click=${(e: Event) => { e.preventDefault(); navigate("/plugins/credentials"); }}>${t("Zugang anlegen")}</a>` : t("Diese Aufgabe braucht keinen Zugang.")}</div>`}</div>
      ${!isSimple() && (live.allow_write || []).length ? html`<div class="card"><b>${t("Darf ohne Rückfrage")}</b>
        <div class="tags" style="margin-top:8px;justify-content:flex-start;flex-wrap:wrap">${live.allow_write.map((n: string) => html`<span class="chip">${tb(tools[n]?.label || n)}</span>`)}</div></div>` : nothing}
    </div>
    <h2>${isSimple() ? t("Bisherige Ergebnisse") : t("Läufe")}</h2><div class="list">
      ${runs.length ? runs.map((c: any) => html`<div class="item" @click=${() => navigate(`/chat/${c.id}`)}>
        ${store.runs[c.id] || c.status === "running" ? html`<lm-spark size="18"></lm-spark>` : icon(c.status === "error" ? "alert" : "check", 18)}
        <span class="grow ellipsis">${c.title}</span><span class="hint">${fmtTime(c.updated)}</span></div>`) : html`<div class="hint">${t("Noch keine Läufe.")}</div>`}</div>
    ${live.last_run?.summary ? html`<h2>${t("Letztes Ergebnis")}</h2><div class="card md">${md(live.last_run.summary)}</div>` : nothing}
  </div>`;
}

/** Einstellungen → Allgemein: „Meine Organisation“ (Transparenz). Nur, wenn der Admin Rollen & Teams eingeschaltet hat. */
export function orgGroup() {
  const o = store.data?.org;
  if (!o?.enabled) return nothing;
  const leads = (u: any) => (u.leads || []).map((e: any) => `${e.name} (${tb(e.kind_label)})`).join(", ") || t("ohne Leitung");
  const simple = isSimple();
  const tasks: any[] = o.role_tasks || [];
  const skills: any[] = o.role_skills || [];
  return group(t("Meine Organisation"), html`
    ${o.home ? row(html`${tb(o.home.level_label)}: ${o.home.name}`, html`${t("Leitung")}: ${leads(o.home)}${simple ? nothing
      : html`<br>${t("Mitglieder")}: ${(o.home.members || []).map((m: any) => m.name).join(", ")}`}`, nothing) : nothing}
    ${(o.leads || []).map((u: any) => row(html`${tb(u.kind_label)}: ${u.name}`, simple ? null : html`${t("Mitglieder")}: ${(u.members || []).map((m: any) => m.name).join(", ") || "–"}`, nothing))}
    ${!simple && (o.report_to || []).length ? row(t("Berichtet an"), (o.report_to || []).map((u: any) => `${u.name} – ${leads(u)}`).join("; "), nothing) : nothing}
    ${(o.roles || []).length ? row(t("Meine Rollen"), (o.roles || []).map((r: any) => tb(r.name)).join(", "), nothing) : nothing}
    ${row(t("Von deiner Organisation vorgegeben"), tasks.length || skills.length
      ? html`${tasks.map((x: any) => html`<a href="#" @click=${(e: Event) => { e.preventDefault(); navigate(`/task/${x.task_id}`); }}>${x.name}</a>${x.setup_missing?.length ? html` <span class="chip err">${t("Zugang fehlt")}</span>` : nothing}`)
        .flatMap((x, i) => (i ? [html`, `, x] : [x]))}${tasks.length && skills.length ? html` · ` : nothing}${skills.map((s: any) => s.name).join(", ")}`
      : t("Nichts – für dich gelten keine Pflichtaufgaben oder Rollen-Skills."), nothing)}`,
    { desc: t("Deine Leitung bekommt dadurch keinen Zugriff auf deine Chats, Projekte, Dateien oder Aufgaben.") });
}

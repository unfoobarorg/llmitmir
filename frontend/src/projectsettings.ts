// Dialog „Projekt-Einstellungen“: alles, was man an einem Projekt selten ändert, gruppiert in vier Bereiche –
// aufgebaut aus denselben Bausteinen wie die persönlichen Einstellungen (setui.ts). Die Projektseite (pages.ts) hält
// den Entwurf und speichert (ObjectSaver); dieses Element zeigt nur an und meldet Änderungen über `ctl`.
import { css, html, nothing } from "lit";
import { property } from "lit/decorators.js";
import { StoreElement, base, icon, daysText, safeElement } from "./ui";
import { store, codeVisible, isSimple } from "./api";
import { t, tb } from "./i18n";
import { settingsLayout, settingsCss, group, row, pad, switchRow, type NavItem } from "./setui";
import { COLORS, colorLabel } from "./colors";
import { defaultLabel } from "./modelpick";
import { klassenHinweis } from "./datenklasse";
import { antragStand, klasseWahl } from "./klassenantrag";
import { PROJECT_TABS, type ProjectTab } from "./projectview";
import "./envpick";
import "./popup";

export interface ProjectCtl {
  set: (k: string, v: any) => void;
  toggle: (k: string, id: string) => void;
  remove: () => void;
  pick: (tab: ProjectTab) => void;
}

/** Werkzeuggruppen, die man je Projekt abwählen kann (Dateien, Skills, Fortschritt und Home Assistant sind immer dabei). */
export const FIXED_GROUPS = ["files", "skills", "progress", "ha"];

@safeElement("lm-project-settings")
export class ProjectSettings extends StoreElement {
  @property({ attribute: false }) project: any = null;
  @property() tab: ProjectTab = "allgemein";
  @property({ attribute: false }) ctl!: ProjectCtl;

  static styles = [base, settingsCss, css`
    .chips { display: flex; flex-wrap: wrap; gap: 8px; }
    .chips button { border: 1px solid var(--lm-line); background: var(--lm-bg); border-radius: 999px; padding: 4px 12px; min-height: 32px;
      font-size: 13px; cursor: pointer; display: inline-flex; gap: 4px; align-items: center; max-width: 100%; overflow-wrap: anywhere; text-align: left;
      transition: background .15s, border-color .15s, color .15s; }
    .chips button:hover { border-color: color-mix(in srgb, var(--lm-accent) 40%, var(--lm-line)); }
    .chips button.on { background: var(--lm-accent-soft); border-color: transparent; color: var(--lm-accent); }
    .chips button:focus-visible, .sw button:focus-visible { outline: 2px solid var(--lm-accent); outline-offset: 2px; }
    .sw { display: flex; flex-wrap: wrap; gap: 8px; }
    .sw button { width: 28px; height: 28px; border-radius: 50%; border: 2px solid transparent; cursor: pointer; padding: 0; }
    .sw button.on { border-color: var(--lm-text); box-shadow: inset 0 0 0 2px var(--lm-panel); }
    .sub { font-size: 13px; font-weight: 550; margin: 0 0 8px; }
    .pad + .pad { padding-top: 0; }
    .gb > .pad + .pad { border-top: 0; }
    .pad > .hint { margin-top: 8px; }
  `];

  private nav(): NavItem[] {
    const labels: Record<ProjectTab, [string, string]> = {
      allgemein: [t("Allgemein"), "settings"], zugriff: [t("Zugänge & Skills"), "key"],
      werkzeuge: [t("Werkzeuge & Freigaben"), "tools"], schutz: [t("Datenschutz"), "shield"],
    };
    return PROJECT_TABS.map(id => ({ id, label: labels[id][0], icon: labels[id][1] }));
  }

  render() {
    const p = this.project;
    if (!p || !store.data) return nothing;
    const meta: Record<ProjectTab, [string, string, () => unknown]> = {
      allgemein: [t("Allgemein"), t("Farbe, Modelle, Ordner und wie lange die Chats dieses Projekts bleiben."), () => this.general(p)],
      zugriff: [t("Zugänge & Skills"), t("Was die Chats, Code-Sessions und Aufgaben dieses Projekts ohne Rückfrage nutzen dürfen."), () => this.access(p)],
      werkzeuge: [t("Werkzeuge & Freigaben"), t("Welche Werkzeuge im Projekt bereitstehen und wann LLMitMir vorher fragt."), () => this.tools(p)],
      schutz: [t("Datenschutz"), t("Wie schützenswert die Inhalte sind und wohin sie gehen dürfen."), () => this.privacy(p)],
    };
    const tab = PROJECT_TABS.includes(this.tab) ? this.tab : "allgemein";
    const [heading, lead, body] = meta[tab];
    return settingsLayout({ title: p.name || t("Projekt"), items: this.nav(), active: tab, pick: (id) => this.ctl.pick(id as ProjectTab),
      heading, lead, body: body() as any });
  }

  private general(p: any) {
    const d = store.data;
    const simple = isSimple();
    const models = (d.models || []).filter((m: any) => !m.external);
    const pdays = Number(p.retention_days ?? d.retention?.default ?? 0) || 0;
    const modelSel = (k: "model_chat" | "model_agent", kind: "chat" | "agent") => html`<select aria-label=${kind === "chat" ? t("Chat") : t("Code / Aufgaben")}
      @change=${(e: any) => this.ctl.set(k, e.target.value || null)}>
      <option value="">${defaultLabel(kind)}</option>${models.map((m: any) => html`<option value=${m.id} ?selected=${p[k] === m.id}>${m.name}</option>`)}</select>`;
    return html`
      ${group(t("Farbe"), pad(html`<div class="sw">${COLORS.map(k => html`<button class=${p.color === k ? "on" : ""} style="background:var(--lm-c-${k})"
          title=${colorLabel(k)} aria-label=${colorLabel(k)} aria-pressed=${p.color === k}
          @click=${() => this.ctl.set("color", p.color === k ? "" : k)}></button>`)}</div>`),
        { desc: t("Zum Wiederfinden: Die Suche filtert und sortiert danach (/farbe).") })}
      ${simple ? nothing : group(t("Modelle"), [row(t("Chat"), null, modelSel("model_chat", "chat")), row(t("Code / Aufgaben"), null, modelSel("model_agent", "agent"))],
        { desc: t("Ohne Auswahl gilt dein Standard aus den Einstellungen.") })}
      ${!simple && codeVisible() ? group(t("Standard-Ordner für Code"), pad(html`<lm-env-pick .env=${p.code_env || null}
          @env=${(e: CustomEvent) => this.ctl.set("code_env", e.detail?.art && e.detail.art !== "arbeitsbereich" ? e.detail : null)}></lm-env-pick>`),
        { desc: t("Neue Code-Sessions in diesem Projekt starten in diesem Ordner; im Chat lässt er sich wechseln.") }) : nothing}
      ${group(t("Lebensdauer"), [
        switchRow(t("Chats und Code-Sessions dieses Projekts automatisch löschen"), pdays > 0
          ? t("Derzeit: {d} ab der letzten Benutzung; danach wird der Chat samt Anhängen, Arbeitsbereich und Sandbox restlos gelöscht.", { d: daysText(pdays) })
          : t("Aus – die Chats und Code-Sessions dieses Projekts bleiben, bis du sie selbst löschst."),
        pdays > 0, (on) => this.ctl.set("retention_days", on ? (d.retention?.suggest || 30) : 0)),
        pdays > 0 ? row(t("… nach so vielen Tagen"), null, html`<input class="short" type="number" min="1" max=${d.retention?.max || 3650} .value=${String(pdays)}
          aria-label=${t("… nach so vielen Tagen")} @change=${(e: any) => this.ctl.set("retention_days", Math.max(1, Number(e.target.value) || 1))}>`) : nothing,
      ], { desc: t("Angeheftete Chats und die Läufe geplanter Aufgaben bleiben.") })}
      ${group(t("Projekt löschen"), row(t("Projekt löschen"), t("Chats und Code-Sessions bleiben erhalten, dann ohne Projekt. Die Projektdateien werden gelöscht."),
        html`<button class="btn danger" @click=${() => this.ctl.remove()}>${icon("trash", 16)} ${t("Löschen")}</button>`))}`;
  }

  private access(p: any) {
    const d = store.data;
    const creds = d.credentials || [], skills = d.skills || [];
    const chips = (list: any[], k: string) => html`<div class="chips">${list.map((x: any) => html`<button class=${(p[k] || []).includes(x.id) ? "on" : ""}
      aria-pressed=${(p[k] || []).includes(x.id)} @click=${() => this.ctl.toggle(k, x.id)}>${x.name}</button>`)}</div>`;
    return html`
      ${group(t("Zugänge"), creds.length ? [
        pad(chips(creds, "credentials")),
        switchRow(t("Nur diese Zugänge erlauben"), t("Jeden anderen Zugang muss die Person beim ersten Gebrauch freigeben – mit diesem Schalter gibt es ihn im Projekt gar nicht."),
          !!p.credentials_only, (on) => this.ctl.set("credentials_only", on)),
      ] : pad(html`<span class="hint">${t("Noch keine Zugänge angelegt.")}</span>`),
        { icon: "key", desc: t("Ausgewählte Zugänge sind in allen Chats, Code-Sessions und Aufgaben dieses Projekts vorab erlaubt; in Chats und Code-Sessions sind auch ihre Werkzeuge gleich eingeschaltet. Jeden anderen Zugang muss die Person beim ersten Gebrauch freigeben.") })}
      ${group(t("Skills"), skills.length ? [
        pad(html`<div class="sub">${t("Verfügbar")}</div>${chips(skills, "skills")}<div class="hint">${t("stehen im Skill-Verzeichnis oben; das Modell lädt sie, wenn sie passen.")}</div>`),
        switchRow(t("Nur diese Skills anbieten"), null, !!p.skills_only, (on) => this.ctl.set("skills_only", on)),
        pad(html`<div class="sub">${t("Bei jedem neuen Chat geladen")}</div>${chips(skills, "skills_auto")}
          <div class="hint">${t("die ganze Anleitung steht von Anfang an im Kontext (kostet bei jeder Anfrage Tokens).")} ${t("Dazu kommen die Skills, die in den Einstellungen unter Plugins → Skills bei jedem Chat geladen sind. Im Chat lädst du weitere mit „/skill“.")}</div>`),
      ] : pad(html`<span class="hint">${t("Noch keine Skills angelegt.")}</span>`), { icon: "skill" })}`;
  }

  private tools(p: any) {
    const d = store.data;
    const groups = d.tool_groups || {};
    const writeTools = Object.entries(d.tools || {}).filter(([, v]: any) => v.write && !v.confirm);  // confirm: fragt immer
    const sel = Object.entries(groups).filter(([g]) => !FIXED_GROUPS.includes(g));
    return html`
      ${group(t("Werkzeuge"), pad(html`<div class="chips">${sel.map(([g, info]: any) => {
          const on = p.tool_groups == null || p.tool_groups.includes(g);
          return html`<button class=${on ? "on" : ""} aria-pressed=${on} @click=${() => {
            const cur = new Set(p.tool_groups ?? Object.keys(groups)); cur.has(g) ? cur.delete(g) : cur.add(g); this.ctl.set("tool_groups", [...cur]); }}>${tb(info.label)}</button>`; })}</div>
        <div class="hint">${t("{ha} ist immer dabei; Schaltaktionen fragen wie unten eingestellt nach.", { ha: tb(groups.ha?.label) || "Home Assistant" })}</div>`), { icon: "tools" })}
      ${(p.grant_groups || []).length ? group(t("Ohne Rückfrage eingeschaltet"), pad(html`<div class="chips">${(p.grant_groups || []).map((g: string) => html`<button class="on"
          title=${t("Wieder nachfragen")} aria-label=${`${tb(groups[g]?.label) || g}: ${t("Wieder nachfragen")}`}
          @click=${() => this.ctl.set("grant_groups", (p.grant_groups || []).filter((x: string) => x !== g))}>${tb(groups[g]?.label) || g} ${icon("close", 14)}</button>`)}</div>`),
        { desc: t("In Chats und Code-Sessions ohne Rückfrage eingeschaltet („Immer erlauben“):") }) : nothing}
      ${writeTools.length ? group(t("Schreibende Aktionen"), writeTools.map(([n, v]: any) => row(tb(v.label), null, html`<select aria-label=${tb(v.label)}
          @change=${(e: any) => this.ctl.set("permissions", { ...(p.permissions || {}), [n]: e.target.value })}>
          ${[["ask", t("fragen")], ["allow", t("erlauben")], ["deny", t("verbieten")]].map(([k, l]) => html`<option value=${k} ?selected=${((p.permissions || {})[n] || "ask") === k}>${l}</option>`)}</select>`)),
        { desc: t("Was LLMitMir in diesem Projekt ändern oder verschicken darf.") }) : nothing}`;
  }

  private privacy(p: any) {
    const d = store.data;
    return html`
      ${group(t("Datenklasse"), row(t("Wie schützenswert sind die Inhalte dieses Projekts?"), html`${t("Gilt auch für die geplanten Aufgaben des Projekts. Lässt sich ändern, aber nicht wieder entfernen.")} ${klassenHinweis()}${antragStand("projekt", p)}`,
        klasseWahl("projekt", p, (v) => { if (v) this.ctl.set("datenklasse", v); })), { icon: "shield" })}
      ${d.external?.any_access || p.no_external ? group(t("Externe Modelle"), switchRow(t("Nie an externe Modelle senden"),
        t("Für Projekte mit sensiblen Inhalten: Chats und Aufgaben dieses Projekts laufen dann nur im Rechenzentrum des Hauptanbieters – weder mit kostenpflichtigen externen Modellen (auch nicht im Notfall) noch mit Modellen, die der Hauptanbieter als extern kennzeichnet."),
        !!p.no_external, (on) => this.ctl.set("no_external", on)), { icon: "external" }) : nothing}`;
  }
}

/** Anweisungen bearbeiten: großes Textfeld im Dialog; gespeichert wird beim Tippen (Auto-Save der Projektseite). */
@safeElement("lm-project-instructions")
export class ProjectInstructions extends StoreElement {
  @property({ attribute: false }) project: any = null;
  @property() placeholder = "";
  @property({ attribute: false }) set: (v: string) => void = () => undefined;
  static styles = [base, css`
    :host { display: grid; gap: 12px; padding: 24px; }
    h2 { margin: 0 48px 0 0; font-family: var(--lm-head); font-size: 21px; font-weight: 650; letter-spacing: -.01em; }
    p { margin: 0; }
    textarea { min-height: min(52vh, 440px); }
    .acts { display: flex; justify-content: flex-end; }`];
  firstUpdated() { (this.renderRoot.querySelector("textarea") as HTMLTextAreaElement | null)?.focus(); }
  render() {
    const p = this.project;
    if (!p) return nothing;
    return html`<h2>${t("Anweisungen")}</h2>
      <p class="hint">${isSimple() ? t("Was soll LLMitMir in diesem Projekt immer wissen?") : t("Gelten in jedem Chat und jeder Code-Session dieses Projekts. Änderungen werden gleich gespeichert.")}</p>
      <textarea placeholder=${this.placeholder} aria-label=${t("Anweisungen")} .value=${p.instructions || ""} @input=${(e: any) => this.set(e.target.value)}></textarea>
      <div class="acts"><button class="btn primary" @click=${() => this.dispatchEvent(new CustomEvent("done"))}>${t("Fertig")}</button></div>`;
  }
}

export const instructionsDialog = (p: any, o: { placeholder: string; set: (v: string) => void; close: () => void }) =>
  html`<lm-popup open closable place="center" width="760px" maxHeight="760px" label=${t("Anweisungen")} @close=${o.close}>
    <lm-project-instructions .project=${p} .placeholder=${o.placeholder} .set=${o.set} @done=${o.close}></lm-project-instructions></lm-popup>`;

export const settingsDialog = (p: any, tab: ProjectTab, ctl: ProjectCtl, close: () => void) =>
  html`<lm-popup open closable place="center" label=${t("Projekt-Einstellungen")} width="1000px"
      height="min(760px, calc(100dvh - 48px))" maxHeight="760px" style="--popup-bg:var(--lm-bg)" @close=${close}>
    <lm-project-settings style="flex:1;min-height:0;height:auto" .project=${p} .tab=${tab} .ctl=${ctl}></lm-project-settings></lm-popup>`;

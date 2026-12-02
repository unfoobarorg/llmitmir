// Auto-Modus (ADR 0012): Bereiche für Admin und persönliche Einstellungen – eigenes Modul, damit sie mit den
// Seiten (später Popups) wandern können. Speichern übernimmt das Auto-Save der Seite; Lockern fragt dort nach.
import { html, nothing } from "lit";
import { t } from "./i18n";
import { group, row, switchRow } from "./setui";
import { allowedFor, cleanCfg, withUser, type AutomodeCfg } from "./automodecfg";

/** Admin → Personen: wer den Auto-Modus nutzen darf. */
export function automodeAdminGroup(raw: any, users: any[], set: (v: AutomodeCfg) => void) {
  const c = cleanCfg(raw);
  const set2 = (patch: Partial<AutomodeCfg>) => set({ ...c, ...patch });
  const pick = (u: any) => (u.id in c.users ? (c.users[u.id] ? "on" : "off") : "");
  return group(t("Auto-Modus"), html`
    ${switchRow(t("Auto-Modus verfügbar"), t("Hauptschalter. Aus heißt: Niemand kann ihn nutzen, auch nicht mit Ausnahme."), c.enabled, (on) => set2({ enabled: on }))}
    ${switchRow(t("Für alle erlauben"), t("Sonst nur für die Personen, die unten „erlaubt“ haben. Gilt auch für Personen, die später dazukommen."),
      c.default, (on) => set2({ default: on }), { disabled: !c.enabled })}
    ${c.enabled ? html`<div class="tw"><table><tr><th>${t("Person")}</th><th>${t("Auto-Modus")}</th><th>${t("Derzeit")}</th></tr>
      ${users.map((u: any) => html`<tr><td>${u.name}${u.is_admin ? html` <span class="chip">Admin</span>` : nothing}</td>
        <td><select style="width:auto;padding:6px 8px" aria-label=${`${u.name}: ${t("Auto-Modus")}`}
          @change=${(e: any) => set(withUser(c, u.id, e.target.value))}>
          <option value="" ?selected=${pick(u) === ""}>${t("Wie für alle")}</option>
          <option value="on" ?selected=${pick(u) === "on"}>${t("erlaubt")}</option>
          <option value="off" ?selected=${pick(u) === "off"}>${t("nicht erlaubt")}</option></select></td>
        <td class="hint">${allowedFor(c, u.id) ? (u.view === "simple" ? t("erlaubt, aber einfache Ansicht") : t("erlaubt")) : t("nicht erlaubt")}</td></tr>`)}</table></div>` : nothing}`,
    { desc: t("Im Auto-Modus handelt LLMitMir ohne Karte; ein Wächter prüft jede schreibende Aktion. Mails, Chatnachrichten, Einladungen, Änderungen an LLMitMir selbst, das Umschreiben der Git-Historie und alles, was sich nicht zurückholen lässt, fragen weiter. Nur in der Expertenansicht; die Person schaltet ihn je Chat ein. Erlauben fragt nach, weil es den Schutz lockert.") });
}

/** Einstellungen → Funktionen: Standard für neue Code-Sessions (nur mit Freigabe des Admins, Expertenansicht). */
export function automodeSettingsGroup(s: any, allowed: boolean, set: (v: boolean) => void) {
  if (!allowed) return nothing;
  return group(t("Auto-Modus"), html`
    ${switchRow(t("Neue Code-Sessions im Auto-Modus starten"), t("Gilt für Code-Sessions, die du neu beginnst. In jedem Chat wählst du unten neben dem Modell „Fragen“ oder „Auto“."),
      !!s.automode_new, set)}
    ${row(t("Was weiter fragt"), t("Mails, Chatnachrichten und Einladungen, Änderungen an Skills, Aufgaben und Zugängen, das Umschreiben der Git-Historie, MCP-Werkzeuge ohne Freigabe für Auto und alles, was sich nicht zurückholen lässt. Nach 3 Rückfragen in Folge pausiert Auto."), nothing)}`,
    { desc: t("LLMitMir handelt ohne zu fragen; ein Wächter prüft, ob die Aktion zu deinem Auftrag passt. Jede Entscheidung steht im Protokoll.") });
}

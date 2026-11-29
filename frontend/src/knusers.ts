// Admin → Konnektoren: wer einen Konnektor verbinden darf (connectors.py, Feld „users“). Leer = alle Personen mit Zugriff.
// Gebraucht vor allem für Matrix mit dem persönlichen Konto (ADR-0014), gilt aber für jeden Konnektor.
import { html } from "lit";
import { t } from "./i18n";
import { toggle } from "./setui";

/** Auswahl der Personen; ``set`` bekommt die neue Liste (HA-Personen-IDs). */
export function connectorUsers(x: any, users: any[], set: (ids: string[]) => void) {
  const chosen: string[] = x.users || [];
  const flip = (id: string, on: boolean) => set(on ? [...chosen.filter(u => u !== id), id] : chosen.filter(u => u !== id));
  return html`<div class="f"><span>${t("Wer darf verbinden?")}</span>
    <span class="hint">${chosen.length ? t("Nur die angehakten Personen sehen den Konnektor.") : t("Niemand angehakt: Alle Personen mit Zugriff auf LLMitMir sehen den Konnektor.")}</span>
    <div class="row" style="flex-wrap:wrap;gap:12px">${users.map((u: any) => html`<label class="row hint" style="gap:8px">
      ${toggle(chosen.includes(u.id), (on) => flip(u.id, on), { label: u.name })} ${u.name}</label>`)}</div></div>`;
}

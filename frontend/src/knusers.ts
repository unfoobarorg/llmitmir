// Admin → Konnektoren: wer einen Konnektor verbinden und nutzen darf (connectors.py, Felder „audience“ und „users“).
// Schalter mit zwei Stellungen (Nutzer, 29.11.2026): „Alle Personen“ (keine Liste) oder „Nur diese Personen“ (White-List,
// leer = niemand). Neue Konnektoren beginnen mit „Nur diese Personen“. Der Server prüft das auch; „Alle“ fragt nach.
import { html, nothing } from "lit";
import { t } from "./i18n";
import { toggle } from "./setui";

export type Audience = "all" | "list";

/** Stellung des Schalters – ältere Konnektoren ohne Schalter: mit Liste „list“, ohne Liste „all“ (wie connectors.audience). */
export function audienceOf(x: any): Audience {
  if (x?.audience === "all" || x?.audience === "list") return x.audience;
  return (x?.users || []).length ? "list" : "all";
}

/** Voreinstellung für einen neuen Konnektor: für niemanden, bis der Admin Personen einträgt. */
export const NEW_AUDIENCE = { audience: "list" as Audience, users: [] as string[] };

/** Schalter und Personenliste; ``set`` bekommt die geänderten Felder ({audience, users}). */
export function connectorUsers(x: any, users: any[], set: (patch: { audience: Audience; users: string[] }) => void) {
  const aud = audienceOf(x);
  const chosen: string[] = aud === "list" ? x.users || [] : [];
  const flip = (id: string, on: boolean) => set({ audience: "list", users: on ? [...chosen.filter(u => u !== id), id] : chosen.filter(u => u !== id) });
  const opt = (v: Audience, label: string) => html`<label class="row" style="gap:6px;white-space:nowrap">
    <input type="radio" style="width:auto" name=${`aud-${x.id || "neu"}`} .checked=${aud === v}
      @change=${() => set({ audience: v, users: v === "all" ? [] : chosen })}> ${label}</label>`;
  return html`<div class="f"><span>${t("Wer darf verbinden?")}</span>
    <div class="row" style="flex-wrap:wrap;gap:16px">${opt("list", t("Nur diese Personen"))}${opt("all", t("Alle Personen"))}</div>
    ${aud === "all" ? html`<span class="hint">${t("Alle Personen mit Zugriff auf LLMitMir sehen und nutzen den Konnektor.")}</span>`
      : html`<span class="hint">${chosen.length ? t("Nur die angehakten Personen sehen und nutzen den Konnektor.")
          : t("Noch niemand eingetragen – der Konnektor ist für keine Person nutzbar.")}</span>
        <div class="row" style="flex-wrap:wrap;gap:12px">${users.map((u: any) => html`<label class="row hint" style="gap:8px">
          ${toggle(chosen.includes(u.id), (on) => flip(u.id, on), { label: u.name })} ${u.name}</label>`)}${users.length ? nothing : html`<span class="hint">${t("Keine Personen")}</span>`}</div>`}</div>`;
}

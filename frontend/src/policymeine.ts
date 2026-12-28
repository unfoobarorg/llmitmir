// Einstellungen → Datenschutz & Freigaben: „Vorgaben deiner Organisation“ (KI-Strategie P0.22). Zeigt der Person nur
// lesend, welche Regeln der Gruppen-Policy und welche Rechte-Rollen für sie gelten. Ohne aktive Policy erscheint nichts.
import { css, html, nothing } from "lit";
import { state } from "lit/decorators.js";
import { StoreElement, base, icon, safeElement } from "./ui";
import { store } from "./api";
import { t, tb } from "./i18n";
import { settingsCss, group, row } from "./setui";
import { modelName } from "./modelpick";
import { einheitText, feldName, ZAHLEN, type Feld } from "./policylogic";

type Vorgabe = { feld: Feld; wert: string[] | number; durchgesetzt: boolean; einheiten: string[]; standard: boolean };
type Meine = { aktiv: boolean; felder: Vorgabe[]; werkzeuggruppen?: Record<string, string> };
type Rechte = { aktiv: boolean; rollen: string[]; gesperrt: Record<string, string | null>; namen?: Record<string, string> };

/** Namen der Rechte-Rollen (rechte.NAMEN), übersetzt. */
export function rolleName(r: string): string {
  switch (r) {
    case "nutzung": return t("Nutzung");
    case "erweitert": return t("Erweitert");
    case "freigabe": return t("Freigabe");
    case "admin": return t("Admin");
    case "datenschutz": return t("Datenschutz/Audit");
    default: return r;
  }
}

@safeElement("lm-policy-meine")
export class PolicyMeine extends StoreElement {
  @state() private v: Meine | null = null;
  @state() private r: Rechte | null = null;
  static styles = [base, settingsCss, css`:host { display: block; height: auto; overflow: visible; }`];

  connectedCallback() { super.connectedCallback(); void this.laden(); }
  private async laden() {
    try {
      const [v, r] = await Promise.all([store.api.ws("governance/gruppenpolicy/meine"), store.api.ws("governance/rechte/meine")]);
      this.v = v; this.r = r;
    } catch (e: any) { store.notify(tb(e?.message || String(e))); }
  }

  private wert(x: Vorgabe): string {
    if (ZAHLEN.includes(x.feld)) return t("höchstens {n} {einheit}", { n: x.wert as number, einheit: einheitText(x.feld) });
    const liste = x.wert as string[];
    if (!liste.length) return t("nichts erlaubt");
    const g = this.v?.werkzeuggruppen || {};
    return liste.map(w => (x.feld === "modelle" ? modelName(w) || w : x.feld === "domains" ? w : tb(g[w] || w))).join(", ");
  }

  render() {
    const v = this.v, r = this.r;
    if (!v?.aktiv || !r) return nothing;
    const zu = Object.values(r.gesperrt).filter(Boolean) as string[];
    return group(t("Vorgaben deiner Organisation"), html`
      ${row(t("Deine Rechte-Rollen"), zu.length ? zu.map(x => html`<div>${tb(x)}</div>`) : t("Code-Sessions, geplante Aufgaben und Werkbank sind für dich freigeschaltet."),
        html`${r.rollen.map(x => html`<span class="chip">${rolleName(x)}</span>`)}`)}
      ${v.felder.length ? v.felder.map(x => row(feldName(x.feld), html`${this.wert(x)}
          <div>${x.einheiten.length ? t("Festgelegt für: {n}", { n: x.einheiten.join(", ") }) : t("Aus der Standard-Policy")}</div>`,
        x.durchgesetzt ? html`<span class="chip ok">${icon("check", 13)} ${t("gilt")}</span>`
          : html`<span class="chip warn" title=${t("Festgelegt, aber LLMitMir setzt diese Vorgabe noch nicht durch.")}>${t("noch ohne Wirkung")}</span>`))
        : row(t("Grenzen"), t("Für dich sind keine weiteren Vorgaben festgelegt."), nothing)}`,
      { desc: t("Festgelegt von einem Admin, hier nur zum Ansehen. In einzelnen Projekten und Aufgaben kann es strenger sein.") });
  }
}

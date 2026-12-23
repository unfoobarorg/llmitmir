// Datenklasse an Konnektor, Zugang und Projekt (KI-Strategie P0.3, ADR-0024): Auswahlfeld und Texte an einer Stelle.
// Die Regeln selbst stehen im Backend (custom_components/llmitmir/datenklasse.py); hier nur Anzeige und Auswahl.
import { html, nothing } from "lit";
import { t } from "./i18n";
import { switchEl } from "./switch";
import { DATENKLASSEN, OHNE_KLASSE, normal, type Datenklasse } from "./klassenlogik";
export { DATENKLASSEN, OHNE_KLASSE, normal, type Datenklasse };

export function klasseLabel(k: unknown): string {
  const n = normal(k);
  return n === "oeffentlich" ? t("öffentlich") : n === "intern" ? t("intern") : t("vertraulich+");
}

/** Chip-Farbe je Klasse (ui.ts: ok, accent, warn). */
export const klasseChip = (k: unknown): string => ({ oeffentlich: "ok", intern: "accent", vertraulich: "warn" } as Record<string, string>)[normal(k)];

/** Auswahlfeld. `leer`: Beschriftung der Option „nicht festgelegt“ (weglassen, wenn sie nicht angeboten wird). */
// `.selected` statt `?selected`: Nach einer Bedienung beachtet der Browser das Attribut nicht mehr – eine genehmigte Klasse
// bliebe sonst unsichtbar.
export function klasseSelect(value: unknown, change: (v: Datenklasse | "", el: HTMLSelectElement) => void, o: { leer?: string; disabled?: boolean; label?: string; gesperrt?: (k: Datenklasse) => boolean } = {}) {
  const cur = value ? normal(value) : "";
  return html`<select ?disabled=${o.disabled} aria-label=${o.label || t("Datenklasse")} @change=${(e: any) => change(e.target.value, e.target)}>
    ${o.leer !== undefined || !cur ? html`<option value="" .selected=${!cur}>${o.leer || t("nicht festgelegt (gilt als {k})", { k: klasseLabel(OHNE_KLASSE) })}</option>` : nothing}
    ${DATENKLASSEN.map(k => html`<option value=${k} .selected=${cur === k} ?disabled=${cur !== k && !!o.gesperrt?.(k)}>${klasseLabel(k)}</option>`)}</select>`;
}

/** Schalter „personenbezogene Daten“. */
export const pbSwitch = (on: boolean, change: (v: boolean) => void, disabled = false) =>
  switchEl(on, change, { disabled, label: t("Enthält personenbezogene Daten") });

/** Kurze Erklärung der drei Klassen für die Hinweiszeile. */
export const klassenHinweis = () =>
  t("öffentlich: darf jeder sehen. intern: nur für die eigene Organisation. vertraulich+: besonders schützenswert. Ab „intern“ laufen bei aktiver Gruppen-Policy nur lokale Modelle.");

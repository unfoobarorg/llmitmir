// Datenklasse an Konnektor, Zugang und Projekt (KI-Strategie P0.3, ADR-0024): Auswahlfeld und Texte an einer Stelle.
// Die Regeln selbst stehen im Backend (custom_components/llmitmir/datenklasse.py); hier nur Anzeige und Auswahl.
import { html, nothing } from "lit";
import { t } from "./i18n";
import { switchEl } from "./switch";

export type Datenklasse = "oeffentlich" | "intern" | "vertraulich";
/** Aufsteigend, wie KLASSEN in datenklasse.py. */
export const DATENKLASSEN: Datenklasse[] = ["oeffentlich", "intern", "vertraulich"];
/** Was ohne Angabe gilt (OHNE_KLASSE in datenklasse.py; Annahme bis zur Abstimmung). */
export const OHNE_KLASSE: Datenklasse = "intern";

/** Gespeicherten Wert lesen wie datenklasse.normal: leer → OHNE_KLASSE, unbekannt → höchste Klasse. */
export function normal(v: unknown): Datenklasse {
  if (v === null || v === undefined || v === "") return OHNE_KLASSE;
  const s = String(v).trim().toLowerCase();
  const k = s === "öffentlich" ? "oeffentlich" : s === "vertraulich+" ? "vertraulich" : s;
  return (DATENKLASSEN as string[]).includes(k) ? k as Datenklasse : "vertraulich";
}

export function klasseLabel(k: unknown): string {
  const n = normal(k);
  return n === "oeffentlich" ? t("öffentlich") : n === "intern" ? t("intern") : t("vertraulich+");
}

/** Chip-Farbe je Klasse (ui.ts: ok, accent, warn). */
export const klasseChip = (k: unknown): string => ({ oeffentlich: "ok", intern: "accent", vertraulich: "warn" } as Record<string, string>)[normal(k)];

/** Auswahlfeld. `leer`: Beschriftung der Option „nicht festgelegt“ (weglassen, wenn sie nicht angeboten wird). */
export function klasseSelect(value: unknown, change: (v: Datenklasse | "") => void, o: { leer?: string; disabled?: boolean; label?: string } = {}) {
  const cur = value ? normal(value) : "";
  return html`<select ?disabled=${o.disabled} aria-label=${o.label || t("Datenklasse")} @change=${(e: any) => change(e.target.value)}>
    ${o.leer !== undefined || !cur ? html`<option value="" ?selected=${!cur}>${o.leer || t("nicht festgelegt (gilt als {k})", { k: klasseLabel(OHNE_KLASSE) })}</option>` : nothing}
    ${DATENKLASSEN.map(k => html`<option value=${k} ?selected=${cur === k}>${klasseLabel(k)}</option>`)}</select>`;
}

/** Schalter „personenbezogene Daten“. */
export const pbSwitch = (on: boolean, change: (v: boolean) => void, disabled = false) =>
  switchEl(on, change, { disabled, label: t("Enthält personenbezogene Daten") });

/** Kurze Erklärung der drei Klassen für die Hinweiszeile. */
export const klassenHinweis = () =>
  t("öffentlich: darf jeder sehen. intern: nur für die eigene Organisation. vertraulich+: besonders schützenswert. Wirkt sich später auf die Modellwahl aus.");

// „Enthält diese Datei interne Daten?“ – Karte, bevor eine hochgeladene Datei an ein externes Modell oder eine
// Tondatei an eine externe Spracherkennung geht (`ton`, dateifrage.py).
// Gefragt und durchgesetzt wird im Lauf auf dem Server; hier stehen nur Darstellung und Antwort, für beide Ansichten.
import { html, nothing } from "lit";
import { t } from "./i18n";
import { icon } from "./ui";

export const isDateiFrage = (p: any) => p?.tool === "datei_frage";

export const dateiFrageText = (p: any): string =>
  (p?.dateien?.length || 1) > 1 ? t("Enthalten diese Dateien interne Daten?") : t("Enthält diese Datei interne Daten?");

/** Knöpfe Ja, Unsicher, Nein – bewusst gleich gewichtet, damit niemand nur den hervorgehobenen drückt. */
const knoepfe = (answer: (decision: string) => void) => html`
  <button class="btn" @click=${() => answer("datei_ja")}>${t("Ja")}</button>
  <button class="btn" @click=${() => answer("datei_unsicher")}>${t("Unsicher")}</button>
  <button class="btn" @click=${() => answer("datei_nein")}>${t("Nein")}</button>`;

const namen = (p: any): string => {
  const n: string[] = p?.dateien || [];
  return n.slice(0, 3).join(", ") + (n.length > 3 ? `, ${t("{n} weitere", { n: n.length - 3 })}` : "");
};

/** `from`: Herkunft aus einer Teilaufgabe (chat.ts, permFrom). */
export function dateiFrageCard(p: any, simple: boolean, from: any, answer: (decision: string) => void) {
  const warum = p.ton
    ? t("Die Spracherkennung läuft nicht lokal. Bei „Ja“ oder „Unsicher“ gilt der Chat dauerhaft als intern, und die Aufnahme wird nicht gesendet.")
    : t("Das Modell dieses Chats läuft nicht lokal. Bei „Ja“ oder „Unsicher“ gilt der Chat dauerhaft als intern, und es geht mit einem lokalen Modell weiter.");
  const dateien = namen(p) ? html`<div class="hint">${namen(p)}</div>` : nothing;
  return simple
    ? html`<div class="bubble ai ask">${from}<div>${dateiFrageText(p)}</div>${dateien}
        <div class="brow">${knoepfe(answer)}</div><div class="hint">${warum}</div></div>`
    : html`<div class="perm">${from}<div class="row">${icon("lock")}<b class="grow">${dateiFrageText(p)}</b></div>${dateien}
        <div class="row">${knoepfe(answer)}</div><div class="hint">${warum}</div></div>`;
}

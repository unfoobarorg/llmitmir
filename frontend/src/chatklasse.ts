// Datenklasse und Ort des Modells im Chat (KI-Strategie P0.5, ADR-0024): Abzeichen im Chatkopf, Grund der Sperre und das
// Angebot, auf ein lokales Modell zu wechseln. Alles nur bei aktiver Gruppen-Policy; ohne sie liefert der Server
// `external.nur_lokal_ab` nicht. Rechnen: klassenlogik.ts, Entscheiden: modellgate.py.
import { html, nothing } from "lit";
import { store } from "./api";
import { t } from "./i18n";
import { icon } from "./ui";
import { modelById } from "./modelpick";
import { klasseChip, klasseLabel } from "./datenklasse";
import { ausloeser, chatStand, modellOrt, nurLokal, type Ort, type Quelle, type Stand } from "./klassenlogik";

const grenze = (): string => store.data?.external?.nur_lokal_ab || "";
export const klassenAktiv = () => !!grenze();
export const standVon = (chat: any): Stand => chatStand(chat, store.data || {});

const ICON = { oeffentlich: "web", intern: "home", vertraulich: "mdi:shield-lock-outline" } as const;

function quelleText(q: Quelle): string {
  switch (q.art) {
    case "projekt": return t("Projekt „{n}“", { n: q.name });
    case "zugang": return t("Zugang „{n}“", { n: q.name });
    case "datei": return t("hochgeladene Datei");
    case "netz": return t("Seite im eigenen Netz „{n}“", { n: q.name });
    case "kachel": return t("Kachel „{n}“", { n: q.name });
    case "homeassistant": return "Home Assistant";
    case "werkzeug": return t("Werkzeug „{n}“", { n: q.name });
    default: return t("Aufgabe „{n}“", { n: q.name });
  }
}

function quellenText(s: Stand): string {
  const names = ausloeser(s).map(quelleText);
  return names.slice(0, 3).join(", ") + (names.length > 3 ? `, ${t("{n} weitere", { n: names.length - 3 })}` : "");
}

/** Warum dieser Chat wegen seiner Datenklasse kein externes Modell annimmt (leer = frei). Text wie datalock.why. */
export function klassenSperre(chat: any): string {
  if (!chat || !klassenAktiv()) return "";
  const s = standVon(chat);
  if (!nurLokal(s, grenze())) return "";
  const k = klasseLabel(s.klasse), q = quellenText(s);
  return q ? t("Datenklasse {k} erfordert ein lokales Modell ({q}).", { k, q }) : t("Datenklasse {k} erfordert ein lokales Modell.", { k });
}

/** Kurzfassung für die gesperrte Zeile im Modellmenü und die Fußzeile. */
export const klassenKurz = (chat: any): string =>
  klassenSperre(chat) ? t("Datenklasse {k}: nur lokale Modelle", { k: klasseLabel(standVon(chat).klasse) }) : "";

export const ortText = (o: Ort): string => o === "lokal" ? t("lokal") : o === "extern" ? t("extern") : o === "unklar" ? t("unklar") : "";

/** Chatkopf: Datenklasse mit Symbol und Text, daneben „lokal“ bzw. „unklar“ („extern“ zeigt chat.ts schon immer). */
export function klassenChips(chat: any) {
  if (!klassenAktiv()) return nothing;
  const s = standVon(chat);
  const q = quellenText(s);
  const tip = !s.klasse ? t("Dieser Chat hat noch keine eingestuften Daten berührt.")
    : [t("Datenklasse dieses Chats: {k}", { k: klasseLabel(s.klasse) }) + (q ? ` (${q})` : ""),
       s.personenbezogen ? t("Enthält personenbezogene Daten") : "",
       nurLokal(s, grenze()) ? t("Hier laufen nur lokale Modelle.") : ""].filter(Boolean).join("\n");
  const ort = modellOrt(modelById(chat.model));
  return html`<span class="chip ${s.klasse ? klasseChip(s.klasse) : ""}" title=${tip}>${icon(s.klasse ? ICON[s.klasse] : "info", 14)}
      ${s.klasse ? klasseLabel(s.klasse) : t("ohne Datenklasse")}</span>
    ${ort === "lokal" ? html`<span class="chip ok" title=${t("Das Modell läuft lokal, nicht bei einem externen Anbieter.")}>${icon("home", 14)} ${t("lokal")}</span>` : nothing}`;
}

/** Nach einer Ablehnung wegen der Datenklasse: Wechsel auf ein lokales Modell anbieten. Gewechselt wird erst beim Klick. */
export function lokalCard(chatId: string, offer: any, simple: boolean, last: boolean) {
  const m = offer?.lokal ? offer.models?.[0] : null;
  if (!m || !last) return nothing;
  const go = async () => {
    try {
      let model = m.id;
      if (!simple) {   // passt der Verlauf ins neue Modell? (ADR 0010)
        const r = await (await import("./switchdialog")).confirmSwitch(chatId, m.id);
        if (!r) return;
        model = r.model;
      }
      await store.api.ws("chat/switch_model", { chat_id: chatId, model });
      const r = await store.api.ws("chat/retry", { chat_id: chatId });
      store.chats.set(chatId, r.chat); store.changed();
    } catch (e: any) { store.notify(String(e.message || e)); }
  };
  return html`<div class="offer"><div>${icon("home", 16)} ${t("Mit einem lokalen Modell kann es hier weitergehen.")}</div>
    <div class="brow"><button class="btn primary" @click=${go}>${t("Auf {m} wechseln", { m: m.name })}</button></div></div>`;
}

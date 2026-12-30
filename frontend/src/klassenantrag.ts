// Datenklasse lockern nur über einen Admin (klassenantrag.py, Entscheidung E1 zu ADR-0023): Auswahl am Projekt und am
// eigenen Zugang, Antrag mit Begründung und sein Stand. Ohne aktive Gruppen-Policy bleibt es die einfache Auswahl.
import { LitElement, css, html, nothing } from "lit";
import { property, state } from "lit/decorators.js";
import { base, confirmDialog, icon, modalBoxCss, safeElement, tokens } from "./ui";
import { StayModal, showModal } from "./modal";
import { addOverlay, type OverlayHandle } from "./overlays";
import { store } from "./api";
import { t, tb } from "./i18n";
import { klassenAktiv } from "./chatklasse";
import { klasseLabel, klasseSelect, OHNE_KLASSE, type Datenklasse } from "./datenklasse";
import { antragGenehmigt, lockert, normal } from "./klassenlogik";

export type Art = "projekt" | "zugang";
export type Antrag = { id: string; von: Datenklasse; nach: Datenklasse; grund: string; am: number; stand: "offen" | "genehmigt" | "abgelehnt"; entschieden_am?: number };
/** Zeile der Admin-Liste (governance/klasse/antraege). */
export type OffenerAntrag = { id: string; person: string; person_name: string; art: Art; objekt: string; name: string; von: Datenklasse; nach: Datenklasse; grund: string; am: number };

const GRUND_MIN = 5, GRUND_MAX = 300;   // wie klassenantrag.py
const gespeichert = (art: Art, id: string): any => ((art === "projekt" ? store.data?.projects : store.data?.credentials) || []).find((x: any) => x.id === id);
/** Darf die Person hier nicht selbst lockern? */
const gebunden = () => klassenAktiv() && !store.data?.user?.is_admin;

/** Ein Admin hat die Klasse geändert, während die Seite offen war: Dann lädt sie den neuen Stand. */
export const genehmigtInzwischen = (art: Art, d: any): boolean => !!d?.id && antragGenehmigt(d, gespeichert(art, d.id));

/** Auswahl der Klasse. Lockern öffnet den Antrag, strenger stellen fragt nach (zurück geht es nur über einen Admin).
 *  `leer`: wie klasseSelect. Bei einem neuen Eintrag sind lockerere Klassen gesperrt. */
export function klasseWahl(art: Art, d: any, set: (v: Datenklasse | "") => void, leer?: string) {
  const jetzt = normal(d.datenklasse);
  return klasseSelect(d.datenklasse, async (v, el) => {
    const zurueck = () => { el.value = d.datenklasse ? jetzt : ""; };
    if (!gebunden() || !d.id) { set(v); return; }
    const neu = v || OHNE_KLASSE;
    if (lockert(jetzt, neu)) {
      zurueck();
      antragDialog(art, d, neu);
    } else if (neu !== jetzt && !(await confirmDialog(t("Auf „{k}“ stellen? Zurück geht es nur über einen Admin.", { k: klasseLabel(neu) }), t("Strenger stellen")))) zurueck();
    else set(v);
  }, { leer, gesperrt: (k) => gebunden() && !d.id && lockert(OHNE_KLASSE, k) });
}

/** Hinweis und Stand des Antrags unter der Auswahl. */
export function antragStand(art: Art, d: any) {
  if (!klassenAktiv()) return nothing;
  const a: Antrag | undefined = d.id ? gespeichert(art, d.id)?.klassenantrag : undefined;
  const chip = !a ? nothing : a.stand === "offen" ? html`<span class="chip warn">${icon("hourglass", 13)} ${t("offen")}</span>`
    : a.stand === "genehmigt" ? html`<span class="chip ok">${icon("check", 13)} ${t("genehmigt")}</span>` : html`<span class="chip err">${icon("close", 13)} ${t("abgelehnt")}</span>`;
  return html`${gebunden() ? html`<div class="hint" style="margin-top:6px">${d.id ? t("Strenger stellst du selbst. Eine niedrigere Datenklasse beantragst du beim Admin: einfach auswählen.")
      : t("Neue Zugänge beginnen höchstens mit „intern“. Eine niedrigere Datenklasse beantragst du nach dem Anlegen beim Admin.")}</div>` : nothing}
    ${a ? html`<div class="hint" style="margin-top:6px">${t("Antrag auf „{k}“", { k: klasseLabel(a.nach) })} ${chip}
      ${a.stand === "offen" ? html`<div>${t("Bis zur Entscheidung gilt „{k}“.", { k: klasseLabel(a.von) })}</div>` : nothing}</div>` : nothing}`;
}

function antragDialog(art: Art, d: any, nach: Datenklasse) {
  const el = document.createElement("lm-klassenantrag") as KlassenAntrag;
  el.art = art; el.objekt = d.id; el.name = d.name || ""; el.nach = nach; el.dark = !!store.data?.__dark;
  document.body.appendChild(el);
}

@safeElement("lm-klassenantrag")
export class KlassenAntrag extends LitElement {
  @property() art: Art = "projekt";
  @property() objekt = "";
  @property() name = "";
  @property() nach: Datenklasse = "oeffentlich";
  @property({ type: Boolean, reflect: true }) dark = false;
  @state() private grund = "";
  @state() private busy = false;
  @state() private fehler = "";
  private reg: OverlayHandle | null = null;
  static styles = [tokens, base, modalBoxCss, css`
    .box { max-height: calc(100dvh - 32px); overflow-y: auto; background: var(--lm-panel); color: var(--lm-text); border-radius: 16px; padding: 20px;
      width: min(460px, calc(100vw - 32px)); box-sizing: border-box; box-shadow: 0 20px 60px rgba(0,0,0,.3); display: grid; gap: 12px; }
    h2 { margin: 0; font-size: 17px; font-weight: 620; } p { margin: 0; line-height: 1.5; }
    textarea { width: 100%; box-sizing: border-box; } .err { color: var(--lm-err); }`];
  connectedCallback() { super.connectedCallback(); this.reg = addOverlay(() => this.remove()); }
  disconnectedCallback() { super.disconnectedCallback(); this.reg?.remove(); this.reg = null; }
  private stay = new StayModal(this);
  firstUpdated() { showModal(this.renderRoot.querySelector("dialog")); this.renderRoot.querySelector("textarea")?.focus(); }
  private async senden() {
    this.busy = true; this.fehler = "";
    try {
      await store.api.ws("governance/klasse/beantragen", { art: this.art, objekt: this.objekt, klasse: this.nach, grund: this.grund });
      await store.load();
      store.notify(t("Antrag gestellt"));
      this.remove();
    } catch (e: any) { this.fehler = tb(e?.message || String(e)); } finally { this.busy = false; }
  }
  render() {
    return html`<dialog class="mbox" aria-label=${t("Niedrigere Datenklasse beantragen")} @cancel=${(e: Event) => { e.preventDefault(); this.remove(); }}>
      <div class="box"><h2>${t("Niedrigere Datenklasse beantragen")}</h2>
        <p>${t("„{name}“ soll „{k}“ werden. Das entscheidet ein Admin. Er sieht den Namen, dich und deine Begründung, keine Inhalte.", { name: this.name, k: klasseLabel(this.nach) })}</p>
        <label class="f"><span>${t("Begründung")}</span><textarea rows="3" maxlength=${GRUND_MAX} .value=${this.grund}
          placeholder=${t("z. B.: Enthält nur Texte, die schon auf der Webseite stehen.")} @input=${(e: any) => { this.grund = e.target.value; }}></textarea></label>
        <p class="hint">${t("Bitte keine vertraulichen Inhalte in die Begründung schreiben.")}</p>
        ${this.fehler ? html`<p class="err" role="alert">${this.fehler}</p>` : nothing}
        <div class="row" style="justify-content:flex-end;flex-wrap:wrap"><button class="btn" @click=${() => this.remove()}>${t("Abbrechen")}</button>
          <button class="btn primary" ?disabled=${this.busy || this.grund.trim().length < GRUND_MIN} @click=${() => void this.senden()}>${t("Antrag stellen")}</button></div></div></dialog>`;
  }
}

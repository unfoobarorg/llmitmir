// Gemeinsame Liste zum Einstufen mehrerer Modelle (KI-Strategie E3): beim Einschalten der Gruppen-Policy
// (policyadmin.ts) und unter Admin → Modellzulassung (modellzulassung.ts). Die Liste speichert nichts selbst: „fertig“
// meldet die Änderungen, wer sie einbindet, schickt sie an den Server. Regeln: einstufunglogik.ts.
import { css, html, nothing } from "lit";
import { property, state } from "lit/decorators.js";
import { StoreElement, base, icon, safeElement, confirmDialog } from "./ui";
import { t } from "./i18n";
import { settingsCss } from "./setui";
import { anwenden, fehlt, nutzlast, ohneChatmodell, vorbelegen, zaehlen, type Eintrag, type Quelle, type Vorschlag } from "./einstufunglogik";

@safeElement("lm-modelleinstufung")
export class Modelleinstufung extends StoreElement {
  @property({ attribute: false }) zeilen: Quelle[] = [];
  /** Alle Modelle für die Zahlen der Fußzeile, wenn `zeilen` nur ein Teil davon ist. */
  @property({ attribute: false }) alle: Quelle[] = [];
  @property() knopf = "";
  /** Vor dem Einschalten der Gruppen-Policy: Ohne freigegebenes Chatmodell geht es nicht weiter. */
  @property({ type: Boolean }) einschalten = false;
  @property({ type: Boolean }) busy = false;
  @state() private liste: Eintrag[] = [];
  @state() private markiert = new Set<string>();
  private geaendert = false;
  static styles = [base, settingsCss, css`
    :host { display: contents; }
    /* Titel und Knöpfe bleiben stehen, nur die Mitte scrollt: Das X liegt so nie über einer Zeile. */
    .mpop { display: flex; flex-direction: column; flex: 1 1 auto; min-height: 0; overflow: hidden; }
    .mpop h3 { margin: 0; font-size: 17px; padding: 18px 58px 12px 18px; flex: none; }
    .mitte { display: grid; gap: 12px; padding: 0 18px 12px; overflow: auto; flex: 1 1 auto; min-height: 0; overscroll-behavior: contain; }
    .werk { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; }
    .ze { display: grid; grid-template-columns: auto minmax(130px, 1.4fr) auto minmax(110px, 1fr) minmax(110px, 1fr) auto; gap: 8px;
      align-items: center; padding: 8px 0; border-top: 1px solid var(--lm-border); }
    .ze input[type=checkbox] { width: auto; }
    .ze .nm { min-width: 0; display: grid; }
    .ze .nm b { font-weight: 560; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .ze .nm .hint { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .ze input:not([type]) { width: 100%; box-sizing: border-box; min-width: 0; }
    .ze input.leer { border-color: var(--lm-warn); }
    .ze .frei { display: flex; gap: 6px; align-items: center; white-space: nowrap; }
    .mfoot { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; justify-content: flex-end; flex: none;
      padding: 10px 18px 14px; border-top: 1px solid var(--lm-border); }
    .mfoot .warn { color: var(--lm-warn); }
    .ze .nm .chip { justify-self: start; }
    @media (max-width: 760px) {
      .ze { grid-template-columns: auto minmax(0, 1fr) auto; }
      .ze .frei { grid-column: 2 / -1; }
      .ze .feld { grid-column: 2 / -1; }
    }`];

  willUpdate(ch: Map<string, unknown>) {
    if (!ch.has("zeilen")) return;
    this.liste = vorbelegen(this.zeilen); this.markiert = new Set(); this.geaendert = false;
  }
  private setze(keys: Iterable<string>, patch: Partial<Vorschlag>) {
    this.liste = anwenden(this.liste, new Set(keys), patch); this.geaendert = true;
  }
  private markieren(keys: string[]) { this.markiert = new Set(keys); }
  private async zu() {
    if (this.busy) return;
    if (this.geaendert && !(await confirmDialog(t("Ungespeicherte Änderungen verwerfen?"), t("Verwerfen"), t("Weiter bearbeiten")))) return;
    this.dispatchEvent(new CustomEvent("zu"));
  }
  private fertig() { this.dispatchEvent(new CustomEvent("fertig", { detail: nutzlast(this.liste, this.zeilen) })); }

  render() {
    if (!this.zeilen.length) return nothing;
    const l = this.liste, { frei, gesamt } = zaehlen(l, this.alle), ohneChat = this.einschalten && ohneChatmodell(l), offen = l.filter(e => fehlt(e).length).length;
    const wahl = this.markiert, ohne = !wahl.size;
    return html`<lm-popup open closable place="center" label=${t("Modelle einstufen")} width="900px" height="fit-content" @close=${() => void this.zu()}><div class="mpop">
      <h3>${t("Modelle einstufen")}</h3><div class="mitte">
      <div class="hint">${t("Lege je Modell fest, ob es lokal oder extern läuft, und gib es frei. Die Vorschläge stammen aus den Angaben des Anbieters und dem Namen der Modellfamilie. Bitte prüfen. Was nicht freigegeben ist, kann bei eingeschalteter Gruppen-Policy niemand nutzen.")}</div>
      <div class="hint">${t("Externe Modelle brauchen zusätzlich eine Freigabe je Person unter „Modelle“.")}</div>
      <div class="werk" role="group" aria-label=${t("Auswahl")}>
        <button class="btn ghost" @click=${() => this.markieren(l.map(e => e.key))}>${t("Alle markieren")}</button>
        <button class="btn ghost" @click=${() => this.markieren(l.filter(e => e.klasse === "lokal").map(e => e.key))}>${t("Lokale markieren")}</button>
        <button class="btn ghost" ?disabled=${ohne} @click=${() => this.markieren([])}>${t("Markierung aufheben")}</button>
        <span class="hint">${t("{n} markiert", { n: wahl.size })}</span></div>
      <div class="werk" role="group" aria-label=${t("Für markierte Modelle")}>
        <button class="btn" ?disabled=${ohne} @click=${() => this.setze(wahl, { klasse: "lokal" })}>${t("Läuft lokal")}</button>
        <button class="btn" ?disabled=${ohne} @click=${() => this.setze(wahl, { klasse: "extern" })}>${t("Läuft extern")}</button>
        <button class="btn" ?disabled=${ohne} @click=${() => this.setze(wahl, { zugelassen: true })}>${icon("check", 15)} ${t("Zulassen")}</button>
        <button class="btn" ?disabled=${ohne} @click=${() => this.setze(wahl, { zugelassen: false })}>${t("Gesperrt lassen")}</button></div>
      <div>${l.map(e => this.zeile(e))}</div></div>
      <div class="mfoot"><span class="hint grow">${t("{f} von {n} Modellen freigegeben", { f: frei, n: gesamt })}${ohneChat
        ? html` · <span class="warn">${t("Zum Einschalten mindestens ein Chatmodell freigeben, das unter „Modelle“ eingeschaltet ist")}</span>` : nothing}${offen ? html` · ${t("Bei {n} fehlen Herkunft oder Hosting-Ort", { n: offen })}` : nothing}</span>
        <button class="btn" ?disabled=${this.busy} @click=${() => void this.zu()}>${t("Abbrechen")}</button>
        <button class="btn primary" ?disabled=${this.busy || offen > 0 || ohneChat} @click=${() => this.fertig()}>${this.knopf || t("Speichern")}</button></div>
    </div></lm-popup>`;
  }

  private zeile(e: Eintrag) {
    const leer = fehlt(e);
    const markieren = (an: boolean) => { const s = new Set(this.markiert); if (an) s.add(e.key); else s.delete(e.key); this.markiert = s; };
    const feld = (f: "herkunft" | "hosting", name: string) => html`<input class="feld ${leer.includes(f) ? "leer" : ""}" .value=${e[f]} maxlength="200" placeholder=${name}
      aria-label=${`${name}: ${e.name}`} @input=${(x: any) => this.setze([e.key], { [f]: x.target.value })}>`;
    return html`<div class="ze">
      <input type="checkbox" aria-label=${t("{n} markieren", { n: e.name })} .checked=${this.markiert.has(e.key)} @change=${(x: any) => markieren(x.target.checked)}>
      <span class="nm"><b title=${e.name}>${e.name}</b><span class="hint">${e.key}</span>
        ${e.sprache ? html`<span class="chip" title=${t("Schreibt Diktate, Sprachgespräche und Tonaufnahmen ab. Braucht keine Freigabe je Person.")}>${t("Spracherkennung")}</span>` : nothing}</span>
      <select aria-label=${`${t("Klasse")}: ${e.name}`} .value=${e.klasse} @change=${(x: any) => this.setze([e.key], { klasse: x.target.value })}>
        <option value="lokal" ?selected=${e.klasse === "lokal"} ?disabled=${e.anbieter_extern}>${t("lokal")}</option>
        <option value="extern" ?selected=${e.klasse === "extern"}>${t("extern")}</option></select>
      ${feld("herkunft", t("Herkunft"))}${feld("hosting", t("Hosting-Ort"))}
      <label class="frei"><input type="checkbox" .checked=${e.zugelassen} @change=${(x: any) => this.setze([e.key], { zugelassen: x.target.checked })}>${t("freigegeben")}</label></div>`;
  }
}

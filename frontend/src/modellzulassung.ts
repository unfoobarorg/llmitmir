// Admin → Modellzulassung (KI-Strategie P0.2): je Modell die Klasse lokal/extern/unklar und die Freigabe, dazu der
// Schalter für die Zulassungsliste. Nutzt die Befehle governance/modellzulassung/* (ws_governance.py), nicht admin/save.
// Wie das Modell-Popup unter „Modelle“ speichert das Popup erst mit „Speichern“; der Schalter fragt vorher nach.
import { css, html, nothing } from "lit";
import { state } from "lit/decorators.js";
import { StoreElement, base, icon, fmtTime, safeElement, confirmDialog } from "./ui";
import { store } from "./api";
import { t, tb } from "./i18n";
import { settingsCss, group, row, pad, more, empty, switchRow, toggle } from "./setui";
import { confirmText } from "./autosave";
import { zuEntscheiden, type Nutzlast, type Quelle, type Vorschlag } from "./einstufunglogik";
import "./modelleinstufung";

export type Klasse = "lokal" | "extern" | "unklar";
export type Zeile = {
  key: string; name: string; anbieter_extern: boolean; billed: boolean; angeboten: boolean; eingetragen: boolean;
  klasse: Klasse | null; wirksam: Klasse; extern: boolean; zugelassen: boolean; freigegeben: boolean;
  herkunft: string; lizenz: string; hosting: string; modellkarte: string; geaendert: number; von: string; hinweis: string;
  sprache: boolean; chatmodell: boolean; uebergang: boolean; ausgeschaltet: boolean; vorschlag: Vorschlag;   // modellfreigabe.py: nur mit Gruppen-Policy von Belang
};
export type Ansicht = { aktiv: boolean; policy: boolean; modelle: Zeile[]; klassen: Klasse[]; pflicht: string[] };
type Entwurf = { klasse: Klasse | ""; zugelassen: boolean; herkunft: string; lizenz: string; hosting: string; modellkarte: string };

const FELDER = ["herkunft", "lizenz", "hosting", "modellkarte"] as const;

/** Entwurf für das Popup aus einer Zeile der Ansicht. */
export function entwurf(z: Zeile): Entwurf {
  return { klasse: z.klasse || "", zugelassen: z.freigegeben, herkunft: z.herkunft, lizenz: z.lizenz, hosting: z.hosting, modellkarte: z.modellkarte };
}

/** Was sich gegenüber der Zeile geändert hat – nur diese Felder gehen an governance/modellzulassung/modell.
 *  Eine leere Klasse wird nicht geschickt (zurücksetzen geht über „Eintrag entfernen“). */
export function aenderungen(z: Zeile, d: Entwurf): Record<string, any> {
  const out: Record<string, any> = {};
  if (d.klasse && d.klasse !== z.klasse) out.klasse = d.klasse;
  for (const f of FELDER) if (d[f].trim() !== (z[f] || "")) out[f] = d[f].trim();
  if (d.zugelassen !== z.freigegeben) out.zugelassen = d.zugelassen;
  return out;
}

/** Fehlt etwas für die Zulassung? (Gleiche Regel wie modellzulassung.setzen, damit der Knopf vorher Bescheid sagt.)
 *  Mit Gruppen-Policy genügt „unklar“ nicht. */
export function fehltFuerZulassung(d: Entwurf, pflicht: string[], policy = false): string[] {
  const out: string[] = [];
  if (!d.klasse || (policy && d.klasse === "unklar")) out.push("klasse");
  for (const f of pflicht) if (!String((d as any)[f] || "").trim()) out.push(f);
  return out;
}

const klasseText = (k: Klasse | null | ""): string =>
  k === "lokal" ? t("lokal") : k === "extern" ? t("extern") : k === "unklar" ? t("unklar") : t("nicht festgelegt");
const feldText: Record<string, string> = {};
function feld(f: string): string {
  if (!feldText[f]) Object.assign(feldText, { klasse: t("Klasse"), herkunft: t("Herkunft"), lizenz: t("Lizenz"), hosting: t("Hosting-Ort"), modellkarte: t("Modellkarte") });
  return feldText[f] || f;
}

@safeElement("lm-modellzulassung")
export class ModellzulassungPage extends StoreElement {
  @state() private v: Ansicht | null = null;
  @state() private offen = "";
  @state() private d: Entwurf | null = null;
  @state() private busy = false;
  @state() private sammel: Quelle[] = [];   // offene Liste zum Einstufen (nur mit Gruppen-Policy)
  static styles = [base, settingsCss, css`
    :host { display: block; }
    .ml { display: grid; padding: 6px; }
    .mr { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; row-gap: 4px; text-align: left; padding: 8px 10px; border: 0;
      border-radius: 8px; background: none; color: inherit; font: inherit; cursor: pointer; min-width: 0; }
    .mr:hover { background: var(--lm-hover); }
    .mr.off { opacity: .6; }
    .mr .nm { flex: 1 1 180px; min-width: 0; display: grid; gap: 2px; }
    .mr .nm b { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-weight: 560; }
    .mr .nm .hint { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .mr .chips { display: flex; gap: 4px; flex-wrap: wrap; }
    .mpop { display: grid; gap: 12px; padding: 16px 18px; overflow: auto; }
    .mpop h3 { margin: 0; font-size: 17px; padding-right: 40px; }
    .mpop .srow { padding: 6px 0; }
    /* Das Popup ist schmal genug für die Container-Regel aus setui (flex-wrap); untereinander gestapelte Zeilen nicht umbrechen. */
    .mpop .srow.stack { flex-wrap: nowrap; }
    .mpop .srow.stack > .stx, .mpop .srow.stack > .ctl { flex: none; }
    .mpop input:not([type]) { width: 100%; box-sizing: border-box; }
    .mpop .mfoot { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; justify-content: flex-end; padding-top: 4px; }
    .warnline { display: flex; gap: 6px; align-items: flex-start; color: var(--lm-warn); }`];

  connectedCallback() { super.connectedCallback(); void this.laden(); }
  private async laden() {
    try { this.v = await store.api.ws("governance/modellzulassung/get"); } catch (e: any) { store.notify(tb(e?.message || String(e))); }
  }

  /** Schalter: Einschalten fragt der Server ab (Zahl der danach gesperrten Modelle), Ausschalten fragt die Oberfläche. */
  private async schalten(an: boolean) {
    if (this.busy) return;
    if (!an && !(await confirmDialog(t("Zulassungsliste ausschalten? Danach sind wieder alle freigegebenen Modelle wählbar, auch nicht zugelassene."), t("Ausschalten")))) { this.requestUpdate(); return; }
    this.busy = true;
    try {
      try { this.v = await store.api.ws("governance/modellzulassung/schalten", { aktiv: an }); }
      catch (e: any) {
        if (e?.code !== "confirm") throw e;
        if (!(await confirmDialog(confirmText(e.message || ""), t("Einschalten")))) { this.requestUpdate(); return; }
        this.v = await store.api.ws("governance/modellzulassung/schalten", { aktiv: an, confirmed: true });
      }
      this.melden();
      store.notify(an ? t("Zulassungsliste eingeschaltet") : t("Zulassungsliste ausgeschaltet"));
    } catch (e: any) { store.notify(tb(e?.message || String(e))); this.requestUpdate(); }
    finally { this.busy = false; }
  }

  /** Klassen haben sich geändert: Der Admin lädt neu, damit „Modelle“ die Freigabe richtig zeigt. */
  private melden() { this.dispatchEvent(new CustomEvent("klassen")); }
  private zeile(): Zeile | null { return this.v?.modelle.find(z => z.key === this.offen) || null; }
  private oeffnen(z: Zeile) { this.offen = z.key; this.d = entwurf(z); }
  private dirty(): boolean { const z = this.zeile(); return !!z && !!this.d && Object.keys(aenderungen(z, this.d)).length > 0; }
  private async schliessen() {
    if (this.dirty() && !(await confirmDialog(t("Ungespeicherte Änderungen verwerfen?"), t("Verwerfen"), t("Weiter bearbeiten")))) return;
    this.offen = ""; this.d = null;
  }
  private async speichern() {
    const z = this.zeile(); if (!z || !this.d || this.busy) return;
    const werte = aenderungen(z, this.d);
    if (!Object.keys(werte).length) { this.offen = ""; this.d = null; return; }
    this.busy = true;
    try {
      this.v = await store.api.ws("governance/modellzulassung/modell", { modell: z.key, ...werte });
      this.offen = ""; this.d = null; this.melden(); store.notify(t("Gespeichert"));
    } catch (e: any) { store.notify(tb(e?.message || String(e))); }
    finally { this.busy = false; }
  }
  /** Mehrere auf einmal: gespeichert wird alles oder nichts, bei einem Fehler bleibt die Liste offen. */
  private async sammeln(modelle: Nutzlast[]) {
    if (this.busy) return;
    if (!modelle.length) { this.sammel = []; return; }
    this.busy = true;
    try {
      this.v = await store.api.ws("governance/modellzulassung/sammeln", { modelle });
      this.sammel = []; this.melden(); store.notify(t("Gespeichert"));
    } catch (e: any) { store.notify(tb(e?.message || String(e))); }
    finally { this.busy = false; }
  }
  private async entfernen() {
    const z = this.zeile(); if (!z || this.busy) return;
    if (!(await confirmDialog(t("Eintrag zu „{n}“ entfernen? Klasse, Freigabe und Angaben sind danach wieder nicht festgelegt.", { n: z.name })
      + (this.v?.policy ? "\n" + t("Das Modell ist dann für alle gesperrt. War es extern, verfällt auch die Freigabe je Person.") : ""), t("Entfernen")))) return;
    this.busy = true;
    try {
      this.v = await store.api.ws("governance/modellzulassung/entfernen", { modell: z.key });
      this.offen = ""; this.d = null; this.melden(); store.notify(t("Eintrag entfernt"));
    } catch (e: any) { store.notify(tb(e?.message || String(e))); }
    finally { this.busy = false; }
  }

  private chips(z: Zeile, aktiv: boolean) {
    const k = z.wirksam;
    return html`<span class="chips">
      ${z.sprache ? html`<span class="chip">${t("Spracherkennung")}</span>` : nothing}
      <span class="chip ${k === "lokal" ? "ok" : k === "unklar" ? "warn" : "accent"}" title=${t("Wirksame Klasse")}>${klasseText(k)}</span>
      ${!z.eingetragen ? html`<span class="chip">${t("nicht festgelegt")}</span>` : nothing}
      ${z.freigegeben ? html`<span class="chip ok">${icon("check", 13)} ${t("zugelassen")}</span>`
        : z.uebergang ? html`<span class="chip warn" title=${t("Lief schon, bevor die Gruppen-Policy Modelle sperrte. Es läuft weiter, bis ein Admin entscheidet.")}>${t("läuft übergangsweise")}</span>`
        : aktiv ? html`<span class="chip err">${t("nicht zugelassen")}</span>` : nothing}
      ${this.v?.policy && z.freigegeben && z.ausgeschaltet ? html`<span class="chip warn" title=${t("Unter „Modelle“ ausgeschaltet. Bis es dort eingeschaltet ist, kann es niemand wählen.")}>${t("unter „Modelle“ aus")}</span>` : nothing}
      ${z.hinweis ? html`<span class="chip warn" title=${tb(z.hinweis)}>${icon("info", 13)} ${t("Anbieter: extern")}</span>` : nothing}
      ${!z.angeboten ? html`<span class="chip">${t("nicht mehr angeboten")}</span>` : nothing}</span>`;
  }

  render() {
    const v = this.v;
    if (!v) return html`<div class="pad"><lm-spark></lm-spark></div>`;
    const frei = v.modelle.filter(z => z.angeboten && z.freigegeben).length;
    const angeboten = v.modelle.filter(z => z.angeboten).length;
    const an = v.aktiv || v.policy;
    return html`
      ${v.policy ? this.offeneModelle(v) : nothing}
      ${group(t("Zulassungsliste"), html`
        ${switchRow(t("Nur zugelassene Modelle wählbar"), v.policy
          ? t("Gilt immer, solange die Gruppen-Policy eingeschaltet ist: {f} von {n} angebotenen Modellen sind zugelassen.", { f: frei, n: angeboten })
          : v.aktiv ? t("Eingeschaltet: {f} von {n} angebotenen Modellen sind zugelassen. Alle anderen kann niemand wählen, auch nicht die Automatik.", { f: frei, n: angeboten })
          : t("Ausgeschaltet: Alle freigegebenen Modelle sind wählbar wie bisher. Eine festgelegte Klasse gilt trotzdem."),
          an, (on) => void this.schalten(on), { disabled: this.busy || v.policy })}
        ${pad(more(t("Einschalten geht erst, wenn mindestens ein angebotenes Modell zugelassen ist, und nur mit Bestätigung. Neue Modelle des Anbieters sind bis zur Freigabe nicht zugelassen. Jede Änderung steht im Zugriffsprotokoll (Monitoring).")))}`,
        { desc: t("Legt fest, welche Modelle überhaupt genutzt werden dürfen.") })}
      ${group(t("Modelle"), v.modelle.length ? html`<div class="ml">${v.modelle.map(z => html`
          <button class="mr ${z.angeboten ? "" : "off"}" @click=${() => this.oeffnen(z)}>
            <span class="nm"><b>${z.name}</b><span class="hint">${z.key}</span></span>${this.chips(z, an)}</button>`)}</div>
          ${pad(more(t("„lokal“: läuft im eigenen bzw. im Rechenzentrum des Hauptanbieters. „extern“: läuft bei einem Dritten. „unklar“: nicht bekannt – gilt wie extern. Ohne Eintrag gilt bei ausgeschalteter Liste die Angabe des Anbieters, bei eingeschalteter „unklar“. Meldet der Anbieter ein Modell als extern, bleibt es extern, auch wenn hier „lokal“ steht.")))}`
        : empty("sparkle", t("Noch keine Modelle – erst unter „Anbieter & Schlüssel“ einen Anbieter einrichten.")),
        { desc: t("Klick auf ein Modell legt Klasse, Herkunft und Freigabe fest."),
          aside: html`<button class="btn" @click=${() => void this.laden()}>${icon("retry", 16)} ${t("Neu laden")}</button>` })}
      ${this.popup(v)}
      <lm-modelleinstufung .zeilen=${this.sammel} .alle=${v.modelle} .busy=${this.busy} @zu=${() => { this.sammel = []; }}
        @fertig=${(e: CustomEvent<Nutzlast[]>) => void this.sammeln(e.detail)}></lm-modelleinstufung>`;
  }

  /** Mit Gruppen-Policy: was ein Admin noch entscheiden muss. Hierher führt die Meldung „Neues Modell verfügbar“. */
  private offeneModelle(v: Ansicht) {
    const l = v.modelle.filter(z => z.angeboten && (!z.klasse || z.uebergang)), weiter = v.modelle.filter(z => z.uebergang).length;
    const gesperrt = zuEntscheiden(v.modelle);
    return group(t("Freigabe"), row(l.length === 1 ? t("1 Modell wartet auf eine Einstufung") : l.length ? t("{n} Modelle warten auf eine Einstufung", { n: l.length }) : t("Alle angebotenen Modelle sind eingestuft"),
      html`${t("Neue Modelle sind für alle gesperrt, bis ein Admin sie einstuft und freigibt.")}${weiter
        ? html` ${t("Schon vorher genutzt und bis zu deiner Entscheidung weiter nutzbar: {n}.", { n: weiter })}` : nothing}`,
      html`<button class="btn ${l.length ? "primary" : ""}" ?disabled=${!gesperrt.length || this.busy} @click=${() => { this.sammel = l.length ? l : gesperrt; }}>${t("Modelle einstufen")}</button>`));
  }

  private popup(v: Ansicht) {
    const z = this.zeile(); const d = this.d;
    if (!z || !d) return html`<lm-popup .open=${false} label="" @close=${() => void this.schliessen()}></lm-popup>`;
    const set = (p: Partial<Entwurf>) => { this.d = { ...d, ...p }; };
    const fehlt = fehltFuerZulassung(d, v.pflicht, v.policy);
    const input = (f: typeof FELDER[number], ph: string) => html`<input .value=${d[f]} placeholder=${ph} maxlength=${f === "modellkarte" ? 500 : 200}
      @input=${(e: any) => set({ [f]: e.target.value } as Partial<Entwurf>)}>`;
    const dirty = this.dirty();
    return html`<lm-popup open closable place="center" label=${z.name} width="580px" height="fit-content" @close=${() => void this.schliessen()}><div class="mpop">
      <h3>${z.name}</h3>
      <div class="hint">${z.key}${z.billed ? ` · ${t("extern, kostenpflichtig")}` : z.anbieter_extern ? ` · ${t("leitet an einen kommerziellen Anbieter weiter")}` : ""}
        · ${t("Wirksam: {k}", { k: klasseText(z.wirksam) })}</div>
      ${z.hinweis ? html`<div class="warnline">${icon("alert", 16)}<span>${tb(z.hinweis)}</span></div>` : nothing}
      ${z.uebergang ? html`<div class="warnline">${icon("info", 16)}<span>${t("Dieses Modell läuft übergangsweise weiter. Sobald du Klasse oder Freigabe speicherst, zählt nur noch der Schalter „Zugelassen“.")}</span></div>` : nothing}
      ${z.sprache ? html`<div class="hint">${t("Spracherkennung: Schreibt Diktate, Sprachgespräche und Tonaufnahmen ab. Läuft sie extern, geht sie bei eingeschalteter Gruppen-Policy nicht in Chats mit internen Daten. Eine Freigabe je Person braucht sie nicht.")}</div>` : nothing}
      ${v.policy && !z.sprache && d.klasse && d.klasse !== "lokal" ? html`<div class="hint">${t("Externe Modelle brauchen zusätzlich eine Freigabe je Person unter „Modelle“. War das Modell bisher lokal, gilt eine frühere Personenliste nicht weiter.")}</div>` : nothing}
      ${row(t("Klasse"), v.policy ? t("Wo das Modell läuft. „unklar“ gilt wie extern und lässt sich nicht freigeben.") : t("Wo das Modell läuft. „unklar“ gilt wie extern."), html`<select @change=${(e: any) => set({ klasse: e.target.value, ...(v.policy && e.target.value === "unklar" ? { zugelassen: false } : {}) })}>
        ${!z.eingetragen || !z.klasse ? html`<option value="" ?selected=${!d.klasse}>${t("nicht festgelegt")}</option>` : nothing}
        ${v.klassen.map(k => html`<option value=${k} ?selected=${d.klasse === k} ?disabled=${k === "lokal" && z.billed}>${klasseText(k)}</option>`)}</select>`)}
      ${row(t("Herkunft"), t("Wer das Modell entwickelt hat."), input("herkunft", t("z. B. Hersteller")), { stack: true })}
      ${row(t("Hosting-Ort"), t("Wo es betrieben wird."), input("hosting", t("z. B. Rechenzentrum des Hauptanbieters")), { stack: true })}
      ${row(t("Lizenz"), t("Optional."), input("lizenz", t("z. B. Apache-2.0")), { stack: true })}
      ${row(t("Modellkarte"), t("Optional: Link zur Beschreibung des Modells (http:// oder https://)."), input("modellkarte", "https://…"), { stack: true })}
      ${row(t("Zugelassen"), fehlt.length && !d.zugelassen ? t("Dafür fehlen: {f}", { f: fehlt.map(feld).join(", ") }) : t("Darf gewählt werden, wenn die Zulassungsliste eingeschaltet ist."),
        toggle(d.zugelassen, (on) => set({ zugelassen: on }), { disabled: !d.zugelassen && fehlt.length > 0, label: t("Zugelassen") }))}
      ${z.eingetragen && z.geaendert ? html`<div class="hint">${t("Zuletzt geändert: {d}", { d: fmtTime(z.geaendert) })}</div>` : nothing}
      <div class="mfoot">
        ${z.eingetragen ? html`<button class="btn ghost" ?disabled=${this.busy} @click=${() => void this.entfernen()}
          title=${t("Klasse und Freigabe wieder auf „nicht festgelegt“ setzen")}>${icon("trash", 16)} ${t("Eintrag entfernen")}</button>` : nothing}
        <span class="hint grow">${dirty ? t("Noch nicht gespeichert") : nothing}</span>
        <button class="btn" @click=${() => void this.schliessen()}>${t("Abbrechen")}</button>
        <button class="btn primary" ?disabled=${!dirty || this.busy} @click=${() => void this.speichern()}>${icon("check", 16)} ${t("Speichern")}</button></div>
    </div></lm-popup>`;
  }
}

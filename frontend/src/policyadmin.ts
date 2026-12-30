// Admin → Gruppen-Policy (KI-Strategie P0.22, ADR-0023/0025): Hauptschalter, Standard-Policy, Policy je Einheit aus
// „Rollen & Teams“ und die Zuordnung der Rechte-Rollen. Nutzt die Befehle governance/gruppenpolicy/* und
// governance/rechte/* (ws_governance.py), nicht admin/save. Speichert automatisch (autosave.ts, ADR-0007): je Policy und
// für die Rollen ein Schlüssel; Lockern und Entfernen fragt der Server ab, ein veralteter Stand lädt neu.
import { css, html, nothing } from "lit";
import { state } from "lit/decorators.js";
import { StoreElement, base, icon, safeElement, confirmDialog } from "./ui";
import { store, navigate } from "./api";
import { t, tb } from "./i18n";
import { settingsCss, group, row, pad, more, empty, switchRow } from "./setui";
import { AutoSave, confirmText, focusInfo, type SaveOpts } from "./autosave";
import { showSaveState } from "./undobar";
import { rolleName } from "./policymeine";
import { klasseLabel } from "./datenklasse";
import { zuEntscheiden, type Nutzlast, type Quelle } from "./einstufunglogik";
import "./modelleinstufung";
import type { OffenerAntrag } from "./klassenantrag";
import { FELDER, baum, domainsAus, einheitText, feldName, gesetzt, leer, ohneVerwaiste, punkte, rolleUmschalten, umschalten, ungueltig,
  verwaisteRollen, zahlAus, type Einheit, type Feld, type Policy, type Zuordnung } from "./policylogic";

type Ansicht = {
  aktiv: boolean; beschaedigt: boolean; org_aktiv: boolean; rev: number; standard: Policy; einheiten: Einheit[];
  verwaist: { id: string; felder: Feld[] }[]; ausnahmen: number; grenzen: Record<string, [number, number]>; durchgesetzt: Feld[];
  modelle: { key: string; name: string }[]; werkzeuggruppen: { id: string; label: string }[];
};
type Person = { user_id: string; name: string; zugriff: boolean; rollen: string[]; herkunft: Record<string, string[]> };
type EigeneQuelle = { id: string; gelockert: boolean };    // eingebaute Quellen (quellenklasse.py)
type Rechte = { rev: number; beschaedigt: boolean; zuweisbar: string[]; wirksam: string[]; zuordnung: Zuordnung; personen: Person[] };

const ROLLEN = "rechte";       // Schlüssel der Rechte-Rollen im Auto-Save; alles andere ist ein Ziel der Policy
type ListenFeld = "modelle" | "werkzeuggruppen" | "domains";

@safeElement("lm-policyadmin")
export class PolicyAdmin extends StoreElement {
  @state() private v: Ansicht | null = null;
  @state() private r: Rechte | null = null;
  @state() private antraege: OffenerAntrag[] = [];
  @state() private quellen: EigeneQuelle[] = [];
  @state() private offen = "";                         // geöffnetes Ziel: standard oder einheit:<id>
  @state() private listeOffen = new Set<string>();     // „Nur ausgewählte“ gewählt, aber noch nichts ausgewählt (nicht gespeichert)
  @state() private domain = "";
  @state() private busy = false;
  @state() private einstufen: Quelle[] = [];           // Modelle in der Liste vor dem Einschalten
  static styles = [base, settingsCss, css`
    :host { display: block; height: auto; overflow: visible; }
    .ml { display: grid; padding: 6px; }
    .mr { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; row-gap: 4px; text-align: left; padding: 9px 10px; border: 0;
      border-radius: 8px; background: none; color: inherit; font: inherit; cursor: pointer; min-width: 0; }
    .mr:hover { background: var(--lm-hover); }
    .mr .nm { flex: 1 1 180px; min-width: 0; display: grid; gap: 2px; }
    .mr .nm b { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-weight: 560; }
    .chips { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; }
    button.chip { border: 0; font-family: inherit; cursor: pointer; }
    button.chip[disabled] { cursor: default; opacity: .6; }
    .chip .iconbtn { width: 20px; height: 20px; }
    .feld { display: grid; gap: 10px; width: 100%; }
    .srow.stack .ctl > .feld select, .srow.stack .ctl > .feld input { width: auto; max-width: 100%; }
    .warnline { display: flex; gap: 6px; align-items: flex-start; color: var(--lm-warn); font-size: 13px; }
    .grund { margin-top: 4px; color: var(--lm-text); overflow-wrap: anywhere; }
    .t1 { padding-left: 26px; } .t2 { padding-left: 42px; }`];

  private saver = new AutoSave({
    save: (k, v, o) => this.speichern(k, v, o),
    apply: (k, v) => this.setzen(k, v),
    confirm: (text) => confirmDialog(confirmText(text), t("Bestätigen")),
    conflict: (_k, msg) => { store.notify(tb(msg)); void this.laden(true); },
    onState: (st, sv) => showSaveState(st, sv),
    validate: (k, v) => (k === ROLLEN ? null : ungueltig(v, this.v?.grenzen || {})),
    label: (k) => (k === ROLLEN ? t("Rechte-Rollen") : this.name(k)),
  });
  private onLeave = () => { void this.saver.flush(); };
  connectedCallback() {
    super.connectedCallback(); void this.laden();
    this.addEventListener("focusout", this.onLeave); window.addEventListener("pagehide", this.onLeave);
  }
  disconnectedCallback() {
    super.disconnectedCallback(); this.removeEventListener("focusout", this.onLeave); window.removeEventListener("pagehide", this.onLeave);
    void this.saver.flush().then(() => this.saver.dispose());
  }

  // ------------------------------------------------------------ Laden und Speichern
  private async laden(behalten = false) {
    try {
      const [v, r] = await Promise.all([store.api.ws("governance/gruppenpolicy/get"), store.api.ws("governance/rechte/get")]);
      this.uebernehmen(v, r, behalten);
      this.antraegeSetzen(await store.api.ws("governance/klasse/antraege"));
      this.quellen = await store.api.ws("governance/quellen/get");
    } catch (e: any) { store.notify(tb(e?.message || String(e))); }
  }
  /** Stand vom Server übernehmen; was gerade noch getippt wird, bleibt stehen. */
  private uebernehmen(v: Ansicht | null, r: Rechte | null, behalten = true) {
    const alt = behalten ? this.saver.dirtyKeys.map(k => [k, this.wert(k)] as [string, any]) : [];
    if (v) this.v = v;
    if (r) this.r = r;
    for (const [k, w] of alt) this.setzen(k, w);
  }
  private async speichern(k: string, wert: any, o: SaveOpts) {
    const mehr = { ...(o.confirmed ? { confirmed: true } : {}), ...(o.undo ? { undo: true } : {}) };
    if (k === ROLLEN) {
      await store.api.ws("governance/rechte/save", { zuordnung: ohneVerwaiste(wert, this.v!.einheiten), base: this.r!.rev, ...(o.undo ? { undo: true } : {}) });
      this.uebernehmen(null, await store.api.ws("governance/rechte/get"));   // Herkunft je Person rechnet der Server
      return;
    }
    this.uebernehmen(await store.api.ws("governance/gruppenpolicy/save", { ziel: k, policy: wert, base: this.v!.rev, ...mehr }), null);
  }
  private wert(k: string): any {
    if (k === ROLLEN) return this.r!.zuordnung;
    return k === "standard" ? this.v!.standard : this.einheit(k)?.policy ?? null;
  }
  private setzen(k: string, wert: any) {
    if (k === ROLLEN) { this.r = { ...this.r!, zuordnung: wert }; return; }
    if (k === "standard") { this.v = { ...this.v!, standard: wert || leer() }; return; }
    this.v = { ...this.v!, einheiten: this.v!.einheiten.map(e => (`einheit:${e.id}` === k ? { ...e, policy: wert } : e)) };
  }
  private aendern(k: string, wert: any) {
    const prev = this.wert(k);
    this.setzen(k, wert);
    const f = focusInfo(this.renderRoot as ShadowRoot);
    this.saver.change(k, wert, prev, { field: f.field, typing: f.typing, el: f.typing ? f.el : null });
  }
  private einheit(ziel: string): Einheit | undefined { return this.v?.einheiten.find(e => `einheit:${e.id}` === ziel); }
  private name(ziel: string): string { return ziel === "standard" ? t("Standard-Policy") : this.einheit(ziel)?.name || t("Gelöschte Einheit"); }

  /** Offene Anträge auf eine niedrigere Datenklasse (klassenantrag.py); die Zahl steht auch in der Navigation. */
  private antraegeSetzen(l: OffenerAntrag[]) {
    this.antraege = l;
    this.dispatchEvent(new CustomEvent("antraege", { detail: l.length }));
  }
  private async entscheiden(a: OffenerAntrag, genehmigt: boolean) {
    if (this.busy) return;
    this.busy = true;
    try {
      if (genehmigt && !(await confirmDialog(t("„{name}“ von {person} auf „{k}“ herunterstufen?", { name: a.name, person: a.person_name, k: klasseLabel(a.nach) })
        + "\n" + (a.nach === "oeffentlich" ? t("Danach dürfen auch externe Modelle diese Daten verarbeiten.") : t("Es bleibt bei lokalen Modellen."))
        + "\n" + t("Chats, die schon höher eingestuft sind, bleiben es."), t("Genehmigen")))) return;
      this.antraegeSetzen(await store.api.ws("governance/klasse/entscheiden",
        { person: a.person, art: a.art, objekt: a.objekt, antrag: a.id, genehmigt }));
      store.notify(genehmigt ? t("Antrag genehmigt") : t("Antrag abgelehnt"));
    } catch (e: any) {
      store.notify(tb(e?.message || String(e)));
      if (e?.code === "conflict") void this.laden(true);
    } finally { this.busy = false; }
  }

  /** Hauptschalter: Ein- und Ausschalten fragt immer nach; die Folgen (mit Zahlen) nennt der Server. Sind Modelle nicht
   *  freigegeben, kommt vor dem Einschalten die gemeinsame Liste. Gespeichert wird sie erst zusammen mit dem Schalter. */
  private async schalten(an: boolean, modelle?: Nutzlast[]) {
    if (this.busy) return;
    this.busy = true;
    try {
      await this.saver.flush();
      if (this.saver.dirtyKeys.length) { store.notify(t("Erst die markierte Eingabe berichtigen – sie ist noch nicht gespeichert.")); return; }
      if (an && !modelle) {
        const z: Quelle[] = (await store.api.ws("governance/modellzulassung/get", { einschalten: true })).modelle;
        if (zuEntscheiden(z).length) { this.einstufen = z; return; }
      }
      const daten = { aktiv: an, base: this.v!.rev, ...(modelle?.length ? { modelle } : {}) };
      try { this.v = await store.api.ws("governance/gruppenpolicy/schalten", daten); }
      catch (e: any) {
        if (e?.code !== "confirm") throw e;
        const frage = [an ? t("Gruppen-Policy einschalten?") : t("Gruppen-Policy ausschalten?"), ...punkte(e.message).map(x => `• ${tb(x)}`)].join("\n");
        if (!(await confirmDialog(frage, an ? t("Einschalten") : t("Ausschalten")))) return;
        this.v = await store.api.ws("governance/gruppenpolicy/schalten", { ...daten, confirmed: true });
      }
      this.einstufen = [];
      this.saver.clear();
      this.antraegeSetzen(await store.api.ws("governance/klasse/antraege"));
      store.notify(an ? t("Gruppen-Policy eingeschaltet") : t("Gruppen-Policy ausgeschaltet"));
    } catch (e: any) {
      store.notify(tb(e?.message || String(e)));
      if (e?.code === "conflict") void this.laden();
    } finally { this.busy = false; this.requestUpdate(); }
  }

  /** Eine eingebaute Quelle für alle lockern (der Server fragt nach) oder wieder als intern zählen. */
  private async quelleSetzen(quelle: string, gelockert: boolean) {
    if (this.busy) return;
    this.busy = true;
    try {
      try { this.quellen = await store.api.ws("governance/quellen/setzen", { quelle, gelockert }); }
      catch (e: any) {
        if (e?.code !== "confirm") throw e;
        if (!(await confirmDialog(confirmText(e.message), t("Lockern")))) return;
        this.quellen = await store.api.ws("governance/quellen/setzen", { quelle, gelockert, confirmed: true });
      }
      store.notify(gelockert ? t("Quelle gelockert") : t("Quelle gilt als intern"));
    } catch (e: any) { store.notify(tb(e?.message || String(e))); }
    finally { this.busy = false; this.requestUpdate(); }
  }

  /** Policy einer gelöschten Einheit entfernen (nach Rückfrage des Servers). */
  private async verwaisteEntfernen(id: string) {
    if (this.busy) return;
    this.busy = true;
    const daten = { ziel: `einheit:${id}`, policy: null };
    try {
      await this.saver.flush();
      try { this.uebernehmen(await store.api.ws("governance/gruppenpolicy/save", { ...daten, base: this.v!.rev }), null); }
      catch (e: any) {
        if (e?.code !== "confirm") throw e;
        if (!(await confirmDialog(confirmText(e.message), t("Entfernen")))) return;
        this.uebernehmen(await store.api.ws("governance/gruppenpolicy/save", { ...daten, base: this.v!.rev, confirmed: true }), null);
      }
      store.notify(t("Policy entfernt"));
    } catch (e: any) {
      store.notify(tb(e?.message || String(e)));
      if (e?.code === "conflict") void this.laden(true);
    } finally { this.busy = false; }
  }

  // ------------------------------------------------------------ Ansicht
  render() {
    const v = this.v, r = this.r;
    if (!v || !r) return html`<div class="pad"><lm-spark></lm-spark></div>`;
    const ziel = this.offen === "standard" || this.einheit(this.offen) ? this.offen : "";
    return html`${this.schalter(v)}${v.aktiv ? html`${this.antragsliste()}${this.quellenliste()}` : nothing}${ziel ? this.editor(v, ziel) : this.uebersicht(v)}${this.rollen(v, r)}
      <lm-modelleinstufung einschalten .zeilen=${this.einstufen} .busy=${this.busy} knopf=${t("Weiter")} @zu=${() => { this.einstufen = []; }}
        @fertig=${(e: CustomEvent<Nutzlast[]>) => void this.schalten(true, e.detail)}></lm-modelleinstufung>`;
  }

  private schalter(v: Ansicht) {
    return group(t("Gruppen-Policy"), html`
      ${switchRow(t("Gruppen-Policy verwenden"), v.aktiv
        ? t("Eingeschaltet: Ab der Datenklasse „intern“ antworten nur lokale Modelle. Code-Sessions, geplante Aufgaben und Werkbank brauchen die Rechte-Rolle „Erweitert“, neue Konnektoren eine Datenklasse. Neue Modelle sind gesperrt, bis ein Admin sie freigibt.")
        : t("Ausgeschaltet: Nichts ändert sich. Du kannst Vorgaben und Rollen schon vorbereiten; sie gelten erst nach dem Einschalten."),
        v.aktiv, (an) => void this.schalten(an), { disabled: this.busy })}
      ${v.aktiv ? pad(this.link("/admin/zulassung", t("Modelle einstufen und freigeben"))) : nothing}
      ${v.beschaedigt ? pad(html`<div class="banner">${icon("alert")}<div>${v.aktiv
        ? t("Die gespeicherte Policy ist beschädigt. Bis sie ersetzt ist, gilt für alle „nichts erlaubt“. Die erste gespeicherte Änderung ersetzt sie.")
        : t("Die gespeicherte Policy ist beschädigt. Die erste gespeicherte Änderung ersetzt sie.")}</div></div>`) : nothing}
      ${v.verwaist.map(x => row(t("Policy für eine gelöschte Einheit"),
        t("Kennung {id}, Vorgaben: {felder}. Sie wirkt für niemanden mehr.", { id: x.id, felder: x.felder.map(feldName).join(", ") || t("keine") }),
        html`<span class="chip warn">${icon("alert", 13)} ${t("ohne Einheit")}</span>
          <button class="btn ghost" ?disabled=${this.busy} @click=${() => void this.verwaisteEntfernen(x.id)}>${icon("trash", 16)} ${t("Entfernen")}</button>`))}
      ${v.ausnahmen ? row(t("Ausnahmen für Projekte"), t("{n} gespeichert. Sie lassen sich hier noch nicht bearbeiten.", { n: v.ausnahmen }), nothing) : nothing}
      ${pad(more(t("Bei mehreren Policies gilt je Feld die strengste. Eine Policy gilt auch in den Teams unter der Einheit und für deren Leitungen. Projekte und Aufgaben können nur verschärfen. Lockern und Entfernen fragt nach, und jede Änderung steht ohne Werte im Zugriffsprotokoll (Monitoring).")))}`,
      { desc: t("Zentrale Vorgaben je Team oder Gruppe. Vor dem Einschalten Datenschutz und Mitbestimmung klären.") });
  }

  private antragsliste() {
    return group(t("Anträge: niedrigere Datenklasse"), this.antraege.length ? this.antraege.map(a => row(
      html`${a.name} <span class="chip">${a.art === "projekt" ? t("Projekt") : t("Zugang")}</span>`,
      html`${a.person_name}: ${klasseLabel(a.von)} → <b>${klasseLabel(a.nach)}</b><div class="grund">${a.grund}</div>`,
      html`<button class="btn ghost" ?disabled=${this.busy} @click=${() => void this.entscheiden(a, false)}>${t("Ablehnen")}</button>
        <button class="btn" ?disabled=${this.busy} @click=${() => void this.entscheiden(a, true)}>${icon("check", 16)} ${t("Genehmigen")}</button>`))
      : pad(html`<span class="hint">${t("Keine offenen Anträge.")}</span>`),
      { desc: t("Strenger stellt jede Person selbst, lockerer nur ein Admin. Du siehst Name und Begründung, keine Inhalte.") });
  }

  private quellenliste() {
    const texte: Record<string, [string, string]> = {
      eigenes_netz: [t("Seiten im eigenen Netz"), t("Beim Abruf von Adressen im eigenen Netz. Öffentliche Seiten sind immer frei.")],
      kacheln: [t("Kacheln ohne Projekt"), t("Beim Lesen von Dashboards. Gehört eine Kachel zu einem Projekt, gilt dessen Datenklasse.")],
      home_assistant: ["Home Assistant", t("Zustände, Verlauf und Dienste.")],
    };
    return group(t("Quellen ohne eigene Datenklasse"), this.quellen.filter(q => texte[q.id]).map(q => switchRow(texte[q.id][0], texte[q.id][1],
      q.gelockert, (an) => void this.quelleSetzen(q.id, an), { disabled: this.busy })),
      { desc: t("Diese Daten gelten als „intern“. Eingeschaltet heißt gelockert: Die Quelle zählt für alle nicht mehr, auch externe Modelle dürfen sie verarbeiten. Chats, die schon intern sind, bleiben es.") });
  }

  private uebersicht(v: Ansicht) {
    const zeile = (ziel: string, name: string, hint: string, p: Policy | null, tiefe = 0) => {
      const n = p ? gesetzt(p).length : 0;
      return html`<button class="mr ${tiefe ? `t${Math.min(tiefe, 2)}` : ""}" @click=${() => { this.offen = ziel; this.domain = ""; }}>
        <span class="nm"><b>${name}</b><span class="hint">${hint}</span></span>
        <span class="chip ${n ? "accent" : ""}">${!p ? t("keine Policy") : n === 1 ? t("1 Vorgabe") : n ? t("{n} Vorgaben", { n }) : t("ohne Vorgaben")}</span>${icon("right", 18)}</button>`;
    };
    return group(t("Vorgaben"), html`
      <div class="ml">${zeile("standard", t("Standard-Policy"), t("Für alle, deren Einheiten keine eigene Policy haben"), v.standard)}
        ${v.org_aktiv ? baum(v.einheiten).map(({ e, tiefe }) => zeile(`einheit:${e.id}`, e.name, t("{n} Mitglieder", { n: e.mitglieder }), e.policy, tiefe)) : nothing}</div>
      ${!v.org_aktiv ? pad(html`<div class="hint">${t("„Rollen & Teams“ ist ausgeschaltet. Deshalb gilt für alle die Standard-Policy.")} ${this.link("/admin/org", t("Rollen & Teams öffnen"))}</div>`)
        : v.einheiten.length ? nothing : empty("mdi:sitemap-outline", html`${t("Noch keine Teams oder Gruppen.")} ${this.link("/admin/org", t("Rollen & Teams öffnen"))}`)}`,
      { desc: t("Klick auf eine Zeile öffnet die Vorgaben.") });
  }
  private link(pfad: string, text: string) {
    return html`<a href="#" @click=${(e: Event) => { e.preventDefault(); navigate(pfad); }}>${text}</a>`;
  }

  // ------------------------------------------------------------ Eine Policy bearbeiten
  private editor(v: Ansicht, ziel: string) {
    const p: Policy | null = this.wert(ziel);
    const kopf = pad(html`<div class="row" style="flex-wrap:wrap;gap:8px">
      <button class="btn ghost" @click=${() => { this.offen = ""; }}>${icon("left", 16)} ${t("Alle Vorgaben")}</button><span class="grow"></span>
      ${p && ziel !== "standard" ? html`<button class="btn ghost danger" @click=${() => this.aendern(ziel, null)}>${icon("trash", 16)} ${t("Policy entfernen")}</button>` : nothing}</div>`);
    if (!p) return group(this.name(ziel), html`${kopf}
      ${empty("shield", t("Keine eigene Policy. Es gelten die Vorgaben der übergeordneten Einheiten oder, wenn es dort keine gibt, die Standard-Policy."))}
      ${pad(html`<button class="btn primary" @click=${() => this.aendern(ziel, leer())}>${icon("plus", 16)} ${t("Policy anlegen")}</button>`)}`,
      { desc: t("Mit einer eigenen Policy gilt die Standard-Policy hier nicht mehr zusätzlich.") });
    const offen = FELDER.some(f => !v.durchgesetzt.includes(f));
    return group(this.name(ziel), html`${kopf}
      ${offen ? pad(html`<div class="warnline">${icon("info", 16)}<span>${t("„noch ohne Wirkung“: LLMitMir speichert die Vorgabe und zeigt sie den Personen, setzt sie aber noch nicht durch.")}</span></div>`) : nothing}
      ${FELDER.map(f => this.feld(v, ziel, p, f))}`,
      { desc: ziel === "standard" ? t("Für alle, deren Einheiten keine eigene Policy haben") : t("Gilt für Mitglieder und Leitungen dieser Einheit und der Teams darunter.") });
  }

  private feld(v: Ansicht, ziel: string, p: Policy, f: Feld) {
    const set = (wert: any) => this.aendern(ziel, { ...(this.wert(ziel) || leer()), [f]: wert });
    const label = html`${feldName(f)}${v.durchgesetzt.includes(f) ? nothing : html` <span class="chip warn">${t("noch ohne Wirkung")}</span>`}`;
    if (f === "modelle" || f === "werkzeuggruppen" || f === "domains") return row(label, this.hinweis(f), this.liste(v, ziel, p, f, set), { stack: true });
    if (f === "nur_lesen") return row(label, this.hinweis(f), this.gruppenChips(v, p.nur_lesen, set, feldName(f)), { stack: true });
    const g = v.grenzen[f] || [1, 1];
    return row(label, this.hinweis(f), html`<input class="short" type="number" step="1" min=${g[0]} max=${g[1]} aria-label=${feldName(f)}
      placeholder="–" .value=${p[f] === null ? "" : String(p[f])} @input=${(e: any) => set(zahlAus(e.target.value))}> <span class="hint">${einheitText(f)}</span>`);
  }
  private hinweis(f: Feld): string {
    switch (f) {
      case "modelle": return t("Nur diese Modelle dürfen gewählt werden. Die Modellzulassung gilt zusätzlich.");
      case "werkzeuggruppen": return t("Nur diese Werkzeuge darf ein Lauf benutzen.");
      case "domains": return t("Nur an diese Server dürfen Daten gehen. *.example.org deckt alle Unterdomains, nicht example.org selbst.");
      case "nur_lesen": return t("Diese Werkzeuge dürfen lesen, aber nichts ändern oder senden. Nichts gewählt: keine Vorgabe.");
      case "max_freigabe_stunden": return t("So lange gilt „Immer erlauben“ höchstens. Leer: keine Vorgabe.");
      case "lebensdauer_tage": return t("Nach so vielen Tagen ohne Benutzung werden Chats gelöscht. Leer: keine Vorgabe.");
      case "max_modellaufrufe": return t("So viele Anfragen an ein Modell sind in einem Chat höchstens möglich. Leer: keine Vorgabe.");
    }
  }

  private gruppenChips(v: Ansicht, cur: string[], set: (x: string[]) => void, label: string) {
    const alle = [...v.werkzeuggruppen, ...cur.filter(x => !v.werkzeuggruppen.some(g => g.id === x)).map(id => ({ id, label: id }))];
    return html`<div class="chips" role="group" aria-label=${label}>${alle.map(g => html`<button class="chip ${cur.includes(g.id) ? "accent" : ""}"
      aria-pressed=${cur.includes(g.id) ? "true" : "false"} @click=${() => set(umschalten(cur, g.id))}>${cur.includes(g.id) ? icon("check", 13) : nothing}${tb(g.label)}</button>`)}</div>`;
  }

  /** Erlaubte Liste: „keine Vorgabe“ oder „nur ausgewählte“. Leer gewählt wird erst gespeichert, wenn etwas drinsteht –
   *  sonst hieße schon das Umschalten „nichts erlaubt“. */
  private liste(v: Ansicht, ziel: string, p: Policy, f: ListenFeld, set: (x: string[] | null) => void) {
    const k = `${ziel}/${f}`;
    const cur = p[f];
    const an = cur !== null || this.listeOffen.has(k);
    const merken = (offen: boolean) => { const s = new Set(this.listeOffen); if (offen) s.add(k); else s.delete(k); this.listeOffen = s; };
    const modus = (wahl: string) => {
      if (wahl === "keine") { merken(false); if (cur !== null) set(null); }
      else if (f === "werkzeuggruppen") set(v.werkzeuggruppen.map(g => g.id));   // alle an, dann abwählen
      else merken(true);
    };
    const neu = (x: string[]) => { merken(false); set(x); };
    const name = (x: string) => (f === "modelle" ? v.modelle.find(m => m.key === x)?.name || x : x);
    const l = cur || [];
    const frei = v.modelle.filter(m => !l.includes(m.key));
    const dazu = () => {
      const { ok, falsch } = domainsAus(this.domain);
      if (falsch.length) { store.notify(t("Kein gültiger Servername: {x}", { x: falsch.join(", ") })); return; }
      if (!ok.length) return;
      this.domain = ""; neu([...l, ...ok.filter(x => !l.includes(x))]);
    };
    return html`<div class="feld">
      <div><select aria-label=${feldName(f)} @change=${(e: any) => modus(e.target.value)}>
        <option value="keine" ?selected=${!an}>${t("Keine Vorgabe")}</option><option value="nur" ?selected=${an}>${t("Nur ausgewählte")}</option></select></div>
      ${!an ? nothing : f === "werkzeuggruppen" ? this.gruppenChips(v, l, neu, feldName(f)) : html`
        ${l.length ? html`<div class="chips">${l.map(x => html`<span class="chip" title=${x}>${name(x)}
          <button class="iconbtn" title=${t("Entfernen")} aria-label=${`${t("Entfernen")}: ${name(x)}`} @click=${() => neu(l.filter(y => y !== x))}>${icon("close", 12)}</button></span>`)}</div>` : nothing}
        ${f === "modelle" ? (frei.length ? html`<div><select aria-label=${t("Modell hinzufügen …")} @change=${(e: any) => { const x = e.target.value; e.target.value = ""; if (x) neu([...l, x]); }}>
            <option value="">${t("Modell hinzufügen …")}</option>${frei.map(m => html`<option value=${m.key}>${m.name}</option>`)}</select></div>` : nothing)
          : html`<div class="row" style="flex-wrap:wrap;gap:8px"><input placeholder="api.example.org, *.example.org" aria-label=${t("Server hinzufügen")} .value=${this.domain}
              @input=${(e: any) => { this.domain = e.target.value; }} @keydown=${(e: KeyboardEvent) => { if (e.key === "Enter") dazu(); }}>
            <button class="btn" ?disabled=${!this.domain.trim()} @click=${dazu}>${icon("plus", 15)} ${t("Hinzufügen")}</button></div>`}`}
      ${an && cur === null ? html`<div class="hint">${t("Noch nicht gespeichert: Füge mindestens einen Eintrag hinzu.")}</div>` : nothing}
      ${cur !== null && !cur.length ? html`<div class="warnline">${icon("alert", 16)}<span>${t("Die Liste ist leer. Das heißt: nichts erlaubt.")}</span></div>` : nothing}</div>`;
  }

  // ------------------------------------------------------------ Rechte-Rollen
  private rollen(v: Ansicht, r: Rechte) {
    const z = r.zuordnung;
    const ich = `person:${store.data?.user?.id || ""}`;
    // Datenschutz/Audit gibt sich niemand selbst (rechte.selbst_vergeben); über „Alle“ oder die eigene Einheit lehnt es der Server ab
    const zu = (wo: string, x: string, cur: string[]) => x === "datenschutz" && wo === ich && !cur.includes(x);
    const chips = (wo: string, cur: string[]) => html`<div class="chips">${r.zuweisbar.map(x => html`<button class="chip ${cur.includes(x) ? "accent" : ""}"
      ?disabled=${zu(wo, x, cur)} title=${zu(wo, x, cur) ? t("Das muss ein anderer Admin tun.") : nothing}
      aria-pressed=${cur.includes(x) ? "true" : "false"} @click=${() => this.aendern(ROLLEN, rolleUmschalten(this.r!.zuordnung, wo, x))}>${cur.includes(x) ? icon("check", 13) : nothing}${rolleName(x)}</button>`)}</div>`;
    const woher = (p: Person): string => Object.entries(p.herkunft).flatMap(([rolle, q]) => q.filter(x => x !== "person")
      .map(x => t("Zusätzlich über {quelle}: {rolle}", { rolle: rolleName(rolle), quelle: x === "standard" ? t("„Alle Personen“") : this.name(x) }))).join(" · ");
    const weg = verwaisteRollen(z, v.einheiten);
    const einheiten = v.org_aktiv ? baum(v.einheiten) : [];
    const beschreibung: [string, string][] = [
      ["erweitert", t("Code-Sessions, geplante Aufgaben und Werkbank.")],
      ["freigabe", t("Darf später Anträge im Vier-Augen-Prinzip bestätigen.")],
      ["datenschutz", t("Darf später das Zugriffsprotokoll lesen und exportieren. Kann sich niemand selbst geben.")]];
    return html`${group(t("Rechte-Rollen"), html`
      ${r.beschaedigt ? pad(html`<div class="banner">${icon("alert")}<div>${t("Die gespeicherte Zuordnung ist beschädigt. Bis zur nächsten Änderung hat niemand eine vergebene Rolle.")}</div></div>`) : nothing}
      ${weg.length ? row(t("Rollen für gelöschte Einheiten"), t("Nicht mehr vorhandene Einheiten: {n}. Ihre Rollen wirken für niemanden und fallen bei der nächsten Änderung an den Rollen weg.", { n: weg.length }),
        html`<button class="btn ghost" @click=${() => this.aendern(ROLLEN, ohneVerwaiste(z, v.einheiten))}>${icon("trash", 16)} ${t("Entfernen")}</button>`) : nothing}
      ${beschreibung.filter(([x]) => r.zuweisbar.includes(x)).map(([x, text]) => row(rolleName(x), text,
        r.wirksam.includes(x) ? html`<span class="chip ${v.aktiv ? "ok" : ""}">${v.aktiv ? t("wirkt") : t("wirkt nach dem Einschalten")}</span>` : html`<span class="chip warn">${t("noch ohne Wirkung")}</span>`))}`,
      { desc: html`${t("Schalten Funktionen frei und addieren sich. Sie geben nie Einblick in Daten anderer Personen und haben nichts mit den Rollen unter „Rollen & Teams“ zu tun.")}
        ${more(t("„Nutzung“ hat jede Person mit Zugriff auf LLMitMir, „Admin“ jeder Admin von Home Assistant; beide werden hier nicht vergeben. Admins haben „Erweitert“ nicht automatisch. Rollen einer Einheit bekommen ihre Mitglieder und die der Teams darunter, nicht die Leitungen."))}` })}
      ${group(t("Rollen für alle und je Einheit"), html`
        ${row(t("Alle Personen"), t("Gilt für jede Person mit Zugriff auf LLMitMir."), chips("standard", z.standard))}
        ${einheiten.map(({ e }) => row(e.name, t("{n} Mitglieder", { n: e.mitglieder }), chips(`einheit:${e.id}`, z.gruppen[e.id] || [])))}`)}
      ${group(t("Rollen je Person"), r.personen.map(p => row(html`${p.name}${p.zugriff ? nothing : html` <span class="chip">${t("kein Zugriff")}</span>`}`,
        woher(p) || null, chips(`person:${p.user_id}`, z.personen[p.user_id] || []))),
        { desc: t("Markiert ist, was direkt an der Person hängt. Was sie zusätzlich über „Alle Personen“ oder ihre Einheit hat, steht unter dem Namen.") })}`;
  }
}

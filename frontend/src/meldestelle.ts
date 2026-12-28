// Admin → Meldungen (ADR-0029): offene Meldungen für alle Admins, dazu Absender, Empfänger und Uhrzeit des Versands.
// Nutzt meldestelle/* (ws_meldestelle.py), nicht admin/save. Die Einstellungen gehören zusammen (Server, Anmeldung,
// Passwort) und werden deshalb wie im Popup der Modellzulassung erst mit „Speichern“ übernommen.
import { css, html, nothing } from "lit";
import { state } from "lit/decorators.js";
import { StoreElement, base, icon, fmtTime, safeElement } from "./ui";
import { store, navigate } from "./api";
import { t, tb } from "./i18n";
import { settingsCss, group, row, pad, more, empty, switchRow } from "./setui";
import { MASK } from "./secretfield";
import { basisVorschlag, fehlerText, geaendert, kopie, portFuer, type Ansicht, type Einstellungen, type Meldung } from "./meldelogik";

@safeElement("lm-meldestelle")
export class MeldestellePage extends StoreElement {
  @state() private v: Ansicht | null = null;
  @state() private d: Einstellungen | null = null;   // Entwurf der Einstellungen
  @state() private busy = false;
  @state() private alle = false;                     // auch erledigte zeigen
  private kurz: any = null;
  static styles = [base, settingsCss, css`
    :host { display: block; height: auto; overflow: visible; }
    .m { display: grid; gap: 6px; padding: 14px 16px; }
    .mk { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
    .mk b { font-weight: 560; }
    .m.fertig { opacity: .65; }
    .m ul { margin: 0; padding-left: 20px; overflow-wrap: anywhere; }
    .mf { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
    .banner { display: flex; gap: 10px; align-items: flex-start; background: var(--lm-accent-soft); color: var(--lm-text); border-radius: 12px;
      padding: 12px 14px; margin-bottom: 16px; font-size: 14px; line-height: 1.5; }
    .banner .i { flex: none; color: var(--lm-accent); margin-top: 1px; }
    .fuss { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; justify-content: flex-end; }`];

  connectedCallback() { super.connectedCallback(); this.kurz = store.data?.meldungen; void this.laden(); }
  willUpdate() {
    // Ein Ereignis „meldungen“ legt ein neues Objekt an: dann hat sich etwas getan (auch durch andere Admins)
    const k = store.data?.meldungen;
    if (k !== this.kurz) { this.kurz = k; if (!this.busy) void this.laden(); }
  }
  /** Fragt das Popup von Admin vor dem Schließen ab (secretfield.ts). */
  get unsavedChanges() { return this.dirty; }
  private get dirty() { return !!this.v && !!this.d && geaendert(this.v.einstellungen, this.d); }

  private uebernehmen(v: Ansicht, entwurfVerwerfen = false) {
    const behalten = !entwurfVerwerfen && this.dirty;
    this.v = v;
    if (!behalten) this.d = kopie(v.einstellungen);
  }
  private async laden() {
    try { this.uebernehmen(await store.api.ws("meldestelle/get")); } catch (e: any) { store.notify(tb(e?.message || String(e))); }
  }
  private async tun(f: () => Promise<void>) {
    if (this.busy) return;
    this.busy = true;
    try { await f(); } catch (e: any) {
      store.notify(tb(e?.message || String(e)));
      if (e?.code === "conflict") { this.d = null; await this.laden(); }
    } finally { this.busy = false; }
  }
  private speichern = () => this.tun(async () => {
    this.uebernehmen(await store.api.ws("meldestelle/save", { einstellungen: this.d, base: this.v!.rev }), true);
    store.notify(t("Gespeichert"));
  });
  private testen = () => this.tun(async () => {
    const r = await store.api.ws("meldestelle/test");
    this.uebernehmen(r);
    store.notify(r.ok ? t("Testnachricht verschickt") : fehlerText(r.code));
  });
  private erledigt = (m: Meldung, ja: boolean) => this.tun(async () => {
    this.uebernehmen(await store.api.ws("meldestelle/erledigt", { meldung: m.id, erledigt: ja }));
  });

  render() {
    const v = this.v, d = this.d;
    if (!v || !d) return html`<div class="pad"><lm-spark></lm-spark></div>`;
    return html`${this.stoerung(v)}${this.liste(v)}${this.versand(d)}${this.empfaenger(v, d)}${this.fuss()}`;
  }

  private stoerung(v: Ansicht) {
    return v.stoerungen.map(s => html`<div class="banner" role="status">${icon("alert")}<div>
      <b>${s.kanal === "push" ? t("Der Versand über Push ist gestört.") : t("Der Versand per E-Mail ist gestört.")}</b> ${fehlerText(s.code)}
      ${s.ruht ? t("Nächster Versuch: {d}.", { d: fmtTime(s.naechster) }) : t("LLMitMir versucht es gleich noch einmal.")}
      ${t("Die Meldungen stehen weiter hier.")}</div></div>`);
  }

  private liste(v: Ansicht) {
    const offen = v.meldungen.filter(m => !m.erledigt), fertig = v.meldungen.filter(m => m.erledigt);
    return group(t("Offene Meldungen"), html`
      ${offen.length ? offen.map(m => this.meldung(m)) : empty("check", t("Nichts offen."))}
      ${fertig.length ? pad(html`<button class="btn ghost" aria-expanded=${this.alle} @click=${() => { this.alle = !this.alle; }}>
        ${this.alle ? t("Erledigte ausblenden") : t("Erledigte anzeigen ({n})", { n: fertig.length })}</button>`) : nothing}
      ${this.alle ? fertig.map(m => this.meldung(m)) : nothing}`,
      { desc: t("Für alle Admins sichtbar, bis jemand sie abhakt. Namen und Einzelheiten stehen nur hier.") });
  }

  private meldung(m: Meldung) {
    return html`<div class="m ${m.erledigt ? "fertig" : ""}">
      <div class="mk"><b class="grow">${tb(m.titel)}</b>
        ${m.eilig ? html`<span class="chip ${m.erledigt || m.behoben ? "" : "err"}">${t("dringend")}</span>` : nothing}
        ${m.behoben && !m.erledigt ? html`<span class="chip ok">${t("wieder in Ordnung")}</span>` : nothing}
        ${m.anzahl > 1 ? html`<span class="chip">${t("{n}-mal", { n: m.anzahl })}</span>` : nothing}</div>
      ${m.angaben.length ? html`<ul>${m.angaben.map(a => html`<li>${a}</li>`)}${m.mehr ? html`<li>${t("und {n} weitere", { n: m.mehr })}</li>` : nothing}</ul>` : nothing}
      <div class="mf"><span class="hint grow">${m.erledigt
        ? m.erledigt_von ? t("Erledigt von {name}, {d}", { name: m.erledigt_von, d: fmtTime(m.erledigt) }) : t("Erledigt: {d}", { d: fmtTime(m.erledigt) })
        : m.behoben ? t("Zuerst {a}, wieder in Ordnung seit {b}", { a: fmtTime(m.erst), b: fmtTime(m.behoben) })
          : m.anzahl > 1 ? t("Zuerst {a}, zuletzt {b}", { a: fmtTime(m.erst), b: fmtTime(m.letzt) }) : fmtTime(m.erst)}</span>
        ${m.ziel && !m.erledigt ? html`<button class="btn ghost" @click=${() => navigate(`/admin/${m.ziel}`)}>${t("Ansehen")}</button>` : nothing}
        ${m.erledigt ? html`<button class="btn ghost" ?disabled=${this.busy} @click=${() => this.erledigt(m, false)}>${t("Wieder öffnen")}</button>`
          : html`<button class="btn" ?disabled=${this.busy} @click=${() => this.erledigt(m, true)}>${icon("check", 16)} ${t("Erledigt")}</button>`}</div></div>`;
  }

  private versand(d: Einstellungen) {
    const e = d.email;
    const mail = (p: Partial<Einstellungen["email"]>) => { this.d = { ...d, email: { ...e, ...p } }; };
    const text = (k: "host" | "absender" | "benutzer", ph: string, label: string) => html`<input .value=${e[k]} placeholder=${ph} aria-label=${label}
      autocomplete="off" spellcheck="false" @input=${(x: any) => mail({ [k]: x.target.value } as any)}>`;
    const vorschlag = basisVorschlag(location.origin, location.pathname);
    return html`${group(t("Versand per E-Mail"), html`
      ${switchRow(t("Meldungen per E-Mail verschicken"), t("Dringendes sofort, alles andere einmal am Tag gesammelt. Verschickt werden nur ein fester Text und der Link hierher."),
        e.an, (an) => mail({ an }), { disabled: this.busy })}
      ${row(t("Mailserver"), t("Name des Servers für ausgehende E-Mails (SMTP)."), text("host", "mail.example.org", t("Mailserver")))}
      ${row(t("Verschlüsselung"), e.verschluesselung === "keine" ? t("Nur für einen Mailserver im eigenen Netz, der keine Anmeldung verlangt.") : null, html`<select aria-label=${t("Verschlüsselung")}
        @change=${(x: any) => mail({ verschluesselung: x.target.value, port: portFuer(x.target.value, e.verschluesselung, Number(e.port)) })}>
        ${[["starttls", "STARTTLS"], ["tls", "TLS"], ["keine", t("keine")]].map(([k, l]) => html`<option value=${k} ?selected=${e.verschluesselung === k}>${l}</option>`)}</select>`)}
      ${row(t("Port"), null, html`<input class="short" type="number" min="1" max="65535" aria-label=${t("Port")} .value=${String(e.port)} @input=${(x: any) => mail({ port: Number(x.target.value) })}>`)}
      ${row(t("Absenderadresse"), t("Ein Funktionspostfach, kein Konto einer Person."), text("absender", "llmitmir@example.org", t("Absenderadresse")))}
      ${e.verschluesselung === "keine" && !e.benutzer ? nothing : html`
        ${row(t("Benutzer"), t("Leer, wenn der Mailserver keine Anmeldung verlangt."), text("benutzer", "", t("Benutzer")))}
        ${row(t("Passwort"), t("Wird gespeichert, aber nie wieder angezeigt. Nach einer Änderung an Server oder Benutzer neu eingeben."), html`<input type="password" autocomplete="new-password"
          aria-label=${t("Passwort")} .value=${e.passwort} @focus=${(x: any) => { if (x.target.value === MASK) x.target.value = ""; }}
          @blur=${(x: any) => { if (!x.target.value && e.passwort === MASK) x.target.value = MASK; }}
          @input=${(x: any) => mail({ passwort: x.target.value || (this.v!.einstellungen.email.passwort) })}>`)}`}`,
      { desc: t("Der eigene Absender von LLMitMir. Ohne ihn stehen Meldungen nur hier.") })}
    ${group(t("Zeit, Link und Push"), html`
      ${row(t("Gesammelte Meldungen um"), t("Einmal am Tag, nur wenn etwas offen ist."), html`<input class="short" type="time" required aria-label=${t("Gesammelte Meldungen um")} .value=${d.uhrzeit}
        @input=${(x: any) => { this.d = { ...d, uhrzeit: x.target.value }; }}>`)}
      ${row(t("Basisadresse"), t("Unter dieser Adresse öffnen Admins LLMitMir. Daraus entsteht der Link in der Nachricht."), html`
        <input .value=${d.basis} placeholder=${vorschlag} aria-label=${t("Basisadresse")} spellcheck="false" @input=${(x: any) => { this.d = { ...d, basis: x.target.value }; }}>
        ${d.basis ? nothing : html`<button class="btn ghost" @click=${() => { this.d = { ...d, basis: vorschlag }; }}>${t("Aktuelle Adresse einsetzen")}</button>`}`)}
      ${switchRow(t("Zusätzlich Push über Home Assistant"), t("An das Gerät jedes Admins, dem eins zugeordnet ist. Gleicher fester Text."), d.push,
        (push) => { this.d = { ...d, push }; }, { disabled: this.busy })}`)}`;
  }

  private empfaenger(v: Ansicht, d: Einstellungen) {
    return group(t("Empfänger"), html`${v.admins.map(a => row(a.name, null, html`<input type="email" .value=${d.empfaenger[a.id] || ""} aria-label=${t("E-Mail-Adresse von {name}", { name: a.name })}
        placeholder=${t("keine E-Mail")} autocomplete="off" @input=${(x: any) => { this.d = { ...d, empfaenger: { ...d.empfaenger, [a.id]: x.target.value } }; }}>`))}
      ${pad(more(t("Jede Person bekommt eine eigene E-Mail. Wer kein Admin mehr ist, bekommt nichts mehr. Klappt der Versand nicht, versucht LLMitMir es höchstens fünfmal und dann erst wieder zur nächsten Sammelzeit.")))}`,
      { desc: t("Nur Admins. Ohne Adresse sieht die Person die Meldungen nur hier.") });
  }

  private fuss() {
    const dirty = this.dirty;
    return html`<div class="fuss"><span class="hint grow">${dirty ? t("Noch nicht gespeichert") : nothing}</span>
      <button class="btn" ?disabled=${dirty || this.busy} title=${t("An deine eigene Adresse, mit den gespeicherten Einstellungen")} @click=${this.testen}>${t("Testnachricht an mich")}</button>
      ${dirty ? html`<button class="btn" ?disabled=${this.busy} @click=${() => { this.d = kopie(this.v!.einstellungen); }}>${t("Verwerfen")}</button>` : nothing}
      <button class="btn primary" ?disabled=${!dirty || this.busy} @click=${this.speichern}>${icon("check", 16)} ${t("Speichern")}</button></div>`;
  }
}

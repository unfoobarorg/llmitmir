// Popup „Nachricht schreiben“ (Paket 19, ADR 0015): aus einem Prompt einen Entwurf generieren oder selbst schreiben,
// bearbeiten und senden. Zuerst nur in der Expertenansicht. Geöffnet wird es über openMessage() von überall:
// an einer Chat-Antwort, an einer gelesenen Mail im Chat und in der Seitenleiste.
// Das Modell schreibt nur den Entwurf (WS „message/generate“, ohne Werkzeuge). Gesendet wird erst nach
// „Annehmen + Versenden“ und fünf Sekunden zum Zurücknehmen (WS „message/send“). Logik: messagelogic.ts (getestet).
// Rückmeldung 04.12.2026: höher und mitwachsend, nebeneinander auf breiten Bildschirmen, Überarbeitungsstände (Undo/Redo),
// Signaturen nur für E-Mail (WS „message/signatures“, angehängt beim Senden, nie ans Modell).
import { css, html, nothing } from "lit";
import { property, state } from "lit/decorators.js";
import { StoreElement, base, confirmDialog, copyText, icon, safeElement } from "./ui";
import { store } from "./api";
import { t, tb } from "./i18n";
import { MAX_SIGNATURES, UNDO_SECONDS, WIDE_MIN, newSignatureId, setDefault, signatureFor, withSignature, type Signature, canRedo, canUndo, historyPush, historyRedo, historyStart, historyUndo, textMaxHeight, useWide, type TextHistory,
  editAnswer, draftKey, isEmpty, pickMatrix, prefillTo, problems, readDraft, replySubject, writeDraft, type MsgContext } from "./messagelogic";

export const MESSAGE_EVENT = "lm-message-open";

/** Popup öffnen (main.ts hört darauf und zeigt es über allem). */
export function openMessage(ctx: MsgContext | null) {
  window.dispatchEvent(new CustomEvent(MESSAGE_EVENT, { detail: ctx }));
}

/** Nebeneinander (gemerkt je Browser) */
const WIDE_KEY = "lm-message:wide";

const PROBLEM_TEXT: Record<string, string> = {
  zugang: "Bitte einen Zugang wählen.", an: "Bitte mindestens einen Empfänger angeben.",
  adresse: "Eine E-Mail-Adresse ist nicht gültig.", text: "Der Text ist leer.", raum: "Bitte einen Raum wählen.",
};

@safeElement("lm-message")
export class MessagePopup extends StoreElement {
  @property({ attribute: false }) context: MsgContext | null = null;
  @property({ type: Boolean }) open = false;
  @state() private opts: any = null;
  @state() private channel = "mail";
  @state() private zugang = "";
  @state() private mxZugang = "";        // Matrix-Konto (Paket 19b)
  @state() private raum = "";            // Matrix-Raum-ID, nur freigegebene Räume
  @state() private pass = "";            // Entsperr-Kennwort, nur bis zum Entsperren im Speicher
  @state() private unlocking = false;
  @state() private an = "";
  @state() private cc = "";
  @state() private showCc = false;
  @state() private betreff = "";
  @state() private prompt = "";
  @state() private text = "";
  @state() private draft = "";           // zuletzt generierter Entwurf (für „Lernen aus Korrekturen“)
  @state() private useStyle = true;
  @state() private reference = true;
  @state() private busy: "" | "gen" | "send" = "";
  @state() private countdown = 0;
  @state() private err = "";
  @state() private model = "";
  /** Überarbeitungsstände (Undo/Redo über mehrere Stufen, messagelogic.ts) */
  @state() private hist: TextHistory = historyStart();
  /** Nebeneinander gewünscht (gemerkt im Browser); wirkt nur mit genug Platz (useWide) */
  @state() private wideWanted = false;
  @state() private vw = window.innerWidth;
  /** Signatur (nur E-Mail): gewählte ID ("" = keine) und offener Editor (anlegen/bearbeiten) */
  @state() private sigId = "";
  @state() private sigEdit: { id: string; name: string; text: string; standard: boolean } | null = null;
  @state() private sigBusy = false;
  private timer: any = null;
  private seq = 0;
  private ro: ResizeObserver | null = null;
  private onWin = () => { this.vw = window.innerWidth; this.fit(); };

  static styles = [base, css`
    :host { display: flex; flex-direction: column; min-height: 0; flex: 1; }
    .head { display: flex; align-items: center; gap: 8px; padding: 12px 10px 10px 16px; border-bottom: 1px solid var(--lm-line); }
    .head b { font-size: 15.5px; }
    .body { flex: 1; min-height: 0; overflow-y: auto; padding: 12px 16px; display: flex; flex-direction: column; gap: 10px; }
    .body > * { flex: none; }
    .fields { display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 8px 10px; align-items: center; }
    .fields > span { font-size: 13px; color: var(--lm-muted); }
    .fields input, .fields select { padding: 7px 10px; }
    .fixed { display: flex; align-items: center; gap: 6px; min-width: 0; padding: 7px 10px; font-size: 14px;
      border: 1px dashed var(--lm-line); border-radius: 8px; color: var(--lm-text); }
    .fixed .tag { margin-left: auto; font-size: 12px; color: var(--lm-muted); }
    .files { display: flex; gap: 8px; align-items: flex-start; font-size: 13px; }
    .files .chip { margin: 0 6px 4px 0; }
    .ctx { font-size: 12.5px; color: var(--lm-muted); background: var(--lm-hover); border-radius: 10px; padding: 7px 10px; }
    .prompt { display: flex; gap: 8px; align-items: flex-end; }
    .prompt textarea { min-height: 44px; max-height: 160px; }
    /* Standard höher (Rückmeldung 04.12.2026); mit dem Griff vergrößert wächst das Popup mit, bis es an den Fensterrand
       stößt – weiter nicht: --text-max hält das Textfeld immer im Popup (fit()). */
    textarea.text { min-height: min(300px, var(--text-max, 300px)); resize: vertical; max-height: var(--text-max, 60vh); }
    .tools { display: flex; align-items: center; gap: 4px; font-size: 12.5px; color: var(--lm-muted); }
    .tools .iconbtn { width: 30px; height: 30px; }
    /* Nebeneinander: links überarbeiten (Felder, Prompt, Stände), rechts der Text, der gesendet wird */
    .body.wide { display: grid; grid-template-columns: minmax(300px, 2fr) minmax(0, 3fr); gap: 16px; overflow: hidden; }
    .body.wide > .col { min-height: 0; overflow-y: auto; display: flex; flex-direction: column; gap: 10px; }
    .body.wide > .col > * { flex: none; }
    .body.wide > .col.send { overflow: hidden; }
    .body.wide textarea.text { flex: 1 1 auto; min-height: 240px; max-height: none; resize: none; }
    .sendlabel { font-size: 12.5px; color: var(--lm-muted); }
    .sig { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; color: var(--lm-muted); font-size: 13px; }
    .sig select { width: auto; max-width: 260px; padding: 5px 8px; }
    .sigtext { white-space: pre-wrap; font-size: 13px; color: var(--lm-muted); border-left: 3px solid var(--lm-line);
      padding: 2px 0 2px 10px; max-height: 120px; overflow-y: auto; }
    .sigedit { display: flex; flex-direction: column; gap: 8px; background: var(--lm-hover); border-radius: 10px; padding: 10px; }
    .sigedit input, .sigedit textarea { padding: 7px 10px; }
    .sigedit .check { display: inline-flex; align-items: center; gap: 6px; font-size: 13px; cursor: pointer; }
    .sigedit .check input { width: auto; }
    .body.wide > .col.send > .sig, .body.wide > .col.send > .sigtext, .body.wide > .col.send > .sigedit { flex: none; }
    .opts { display: flex; gap: 14px; flex-wrap: wrap; font-size: 13px; color: var(--lm-muted); }
    .opts label { display: inline-flex; align-items: center; gap: 6px; cursor: pointer; }
    .opts input { width: auto; }
    .foot { display: flex; gap: 8px; padding: 10px 16px 14px; border-top: 1px solid var(--lm-line); flex-wrap: wrap; align-items: center; }
    .err { color: var(--lm-err); font-size: 13px; }
    .unlock { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; background: var(--lm-hover); border-radius: 10px; padding: 8px 10px; }
    .unlock input[type=password] { width: 200px; flex: 1 1 160px; padding: 7px 10px; }
    .undo { display: flex; align-items: center; gap: 10px; background: var(--lm-accent-soft); color: var(--lm-text); border-radius: 10px;
      padding: 8px 10px; font-size: 13.5px; }
    @media (max-width: 600px) { .fields { grid-template-columns: minmax(0, 1fr); } .fields > span { margin-top: 4px; }
      textarea.text { min-height: 220px; }
      .prompt { flex-direction: column; align-items: stretch; } .foot .btn.primary { flex: 1; justify-content: center; } }
  `];

  connectedCallback() {
    super.connectedCallback();
    try { this.wideWanted = localStorage.getItem(WIDE_KEY) === "1"; } catch { /* ignore */ }
    window.addEventListener("resize", this.onWin);
  }

  updated(ch: Map<string, any>) {
    if ((ch.has("open") || ch.has("context")) && this.open) this.start();
    if (ch.has("open") && !this.open) this.cancelSend();
    if (ch.has("wideWanted") || ch.has("vw") || ch.has("open")) this.layoutEvent();
    this.watch();
  }

  disconnectedCallback() {
    super.disconnectedCallback(); this.cancelSend();
    window.removeEventListener("resize", this.onWin);
    this.ro?.disconnect(); this.ro = null;
  }

  private wide(): boolean { return useWide(this.wideWanted, this.vw); }

  /** main.ts passt Breite und Höhe des Popups an (nebeneinander breiter und fest hoch). */
  private layoutEvent() { this.dispatchEvent(new CustomEvent("layout", { detail: { wide: this.wide() } })); }

  private toggleWide() {
    this.wideWanted = !this.wideWanted;
    try { localStorage.setItem(WIDE_KEY, this.wideWanted ? "1" : "0"); } catch { /* ignore */ }
  }

  /** Größe des Textfelds beobachten: Zieht die Person es größer, wächst das Popup mit (Höhe „auto“) – aber nie über
   *  den Fensterrand, sonst stünde das Textfeld über das Popup hinaus. */
  private watch() {
    const ta = this.renderRoot.querySelector("textarea.text");
    if (!ta || typeof ResizeObserver === "undefined") return;
    if (!this.ro) this.ro = new ResizeObserver(() => this.fit());
    if ((this.ro as any)._el !== ta) { this.ro.disconnect(); this.ro.observe(ta); (this.ro as any)._el = ta; }
    this.fit();   // auch ohne ResizeObserver-Takt (z. B. Hintergrund-Tab): nach jedem Rendern und nach dem Ziehen (pointerup)
  }

  private fit() {
    const ta = this.renderRoot.querySelector("textarea.text") as HTMLElement | null;
    const body = this.renderRoot.querySelector(".body") as HTMLElement | null;
    if (!ta || !body || this.wide()) return;
    const chrome = this.offsetHeight - body.clientHeight + (body.scrollHeight - ta.offsetHeight);
    this.style.setProperty("--text-max", `${textMaxHeight(window.innerHeight, chrome)}px`);
  }

  /** Beim Öffnen: Optionen laden, gemerkten Entwurf zurückholen oder aus dem Kontext vorbelegen. */
  private async start() {
    const my = ++this.seq;
    const ctx = this.context;
    this.err = ""; this.busy = ""; this.countdown = 0; this.model = "";
    const saved = (() => { try { return readDraft(localStorage.getItem(draftKey(ctx))); } catch { return null; } })();
    Object.assign(this, { channel: "mail", zugang: "", mxZugang: "", raum: "", an: "", cc: "", betreff: "", text: "", prompt: "", draft: "", pass: "" });
    if (saved) {
      Object.assign(this, saved);
      if (saved.channel === "matrix") { this.mxZugang = saved.zugang; this.zugang = ""; }
    }
    if (!saved && ctx?.art === "mail") this.betreff = replySubject(ctx.betreff || "");
    const vl = ctx?.vorlage?.form;
    if (vl && !saved) {
      // Entwurf einer geplanten Aufgabe: vorbelegt, alles änderbar, gesendet wird wie im freien Popup
      Object.assign(this, { channel: vl.channel, an: vl.an || "", cc: vl.cc || "", betreff: vl.betreff || "", text: vl.text || "",
        raum: vl.raum || "", draft: vl.text || "" });
      if (vl.channel === "matrix") this.mxZugang = vl.zugang; else this.zugang = vl.zugang;
    }
    const fg = ctx?.freigabe;
    if (fg) {
      // Entwurf des Modells; Kanal und Zugang bleiben fest (sonst ginge die Nachricht an der Zugangsfreigabe vorbei)
      const f = fg.form;
      if (!saved) Object.assign(this, { an: f.an || "", cc: f.cc || "", betreff: f.betreff || "", text: f.text || "", raum: f.raum || "" });
      this.draft = f.text || "";
      this.channel = f.channel;
      if (f.channel === "matrix") { this.mxZugang = f.zugang; this.zugang = ""; } else { this.zugang = f.zugang; }
    }
    this.hist = historyStart(this.text);
    try {
      const o = await store.api.ws("message/options", { context: ctx || {} });
      if (my !== this.seq) return;
      this.apply(o);
      this.sigEdit = null;
      if (fg) { this.useStyle = !!o.stil?.nutzbar; this.sigId = this.defaultSig(); return; }
      if (!this.zugang || !o.zugaenge.some((z: any) => z.name === this.zugang)) {
        const reply = ctx?.antwort_auf?.zugang;
        this.zugang = (o.zugaenge.find((z: any) => z.name === reply) || o.zugaenge[0])?.name || "";
      }
      const ids = (o.channels || []).map((c: any) => c.id);
      if (!ids.includes(this.channel)) this.channel = ids.includes("mail") || !ids.length ? "mail" : ids[0];
      this.an = prefillTo(this.an, o.empfaenger || [], ctx);
      this.useStyle = !!o.stil?.nutzbar;
      this.sigId = this.defaultSig();
    } catch (e: any) { this.err = tb(String(e.message || e)); }
  }

  private sigs(): Signature[] { return this.opts?.signaturen || []; }

  /** Standard-Signatur des gewählten Mail-Zugangs (oder keine). */
  private defaultSig(): string { return signatureFor(this.sigs(), this.opts?.signatur_standard || {}, this.zugang); }

  /** Text der gewählten Signatur – nur bei E-Mail. */
  private sigText(): string {
    if (this.channel !== "mail") return "";
    return this.sigs().find(s => s.id === this.sigId)?.text || "";
  }

  private editSig(id: string) {
    const s = this.sigs().find(x => x.id === id);
    const std = this.opts?.signatur_standard || {};
    this.sigEdit = s ? { id: s.id, name: s.name, text: s.text, standard: signatureFor(this.sigs(), std, this.zugang) === s.id }
      : { id: "", name: "", text: "", standard: !this.defaultSig() };
  }

  /** Signaturen speichern (ganze Liste, WS „message/signatures“): anlegen, ändern oder löschen. */
  private async saveSigs(list: Signature[], standard: Record<string, string>, pick: (saved: Signature[]) => string) {
    this.sigBusy = true; this.err = "";
    try {
      const r = await store.api.ws("message/signatures", { signaturen: list, standard });
      this.opts = { ...this.opts, signaturen: r.signaturen, signatur_standard: r.signatur_standard };
      this.sigId = pick(r.signaturen);
      this.sigEdit = null;
      store.notify(t("Signatur gespeichert"));
    } catch (e: any) { this.err = tb(String(e.message || e)); }
    this.sigBusy = false;
  }

  private submitSig() {
    const e = this.sigEdit;
    if (!e || !e.name.trim() || !e.text.trim()) { this.err = t("Signatur braucht einen Namen und einen Text."); return; }
    const id = e.id || newSignatureId();
    const list = e.id ? this.sigs().map(s => s.id === e.id ? { id, name: e.name, text: e.text } : s) : [...this.sigs(), { id, name: e.name, text: e.text }];
    void this.saveSigs(list, setDefault(this.opts?.signatur_standard || {}, this.zugang, id, e.standard), () => id);
  }

  private async deleteSig(id: string) {
    if (!(await confirmDialog(t("Diese Signatur löschen?"), t("Löschen")))) return;
    await this.saveSigs(this.sigs().filter(s => s.id !== id), this.opts?.signatur_standard || {}, () => this.sigId === id ? "" : this.sigId);
  }

  /** Signatur-Zeile unter dem Text (nur E-Mail): wählen, anlegen, bearbeiten; darunter sichtbar, was angehängt wird. */
  private signatureBox(locked: boolean) {
    if (this.channel !== "mail") return nothing;
    const sigs = this.sigs();
    const e = this.sigEdit;
    if (e) return html`<div class="sigedit" role="group" aria-label=${t("Signatur")}>
        <input .value=${e.name} placeholder=${t("Name der Signatur (z. B. Dienstlich)")} maxlength="80"
          @input=${(ev: any) => { this.sigEdit = { ...e, name: ev.target.value }; }}>
        <textarea rows="4" .value=${e.text} placeholder=${t("Text der Signatur (Name, Funktion, Telefon …)")}
          @input=${(ev: any) => { this.sigEdit = { ...e, text: ev.target.value }; }}></textarea>
        <div class="row wrap">
          ${this.zugang ? html`<label class="check"><input type="checkbox" .checked=${e.standard}
            @change=${(ev: any) => { this.sigEdit = { ...e, standard: ev.target.checked }; }}>${t("Standard für {z}", { z: this.zugang })}</label>` : nothing}
          <span class="grow"></span>
          ${e.id ? html`<button class="btn ghost danger" ?disabled=${this.sigBusy} @click=${() => void this.deleteSig(e.id)}>${t("Löschen")}</button>` : nothing}
          <button class="btn ghost" ?disabled=${this.sigBusy} @click=${() => { this.sigEdit = null; }}>${t("Abbrechen")}</button>
          <button class="btn primary" ?disabled=${this.sigBusy || !e.name.trim() || !e.text.trim()} @click=${() => this.submitSig()}>${t("Speichern")}</button>
        </div></div>`;
    const cur = sigs.find(s => s.id === this.sigId);
    return html`<div class="sig">${icon("mdi:signature-freehand", 16)}
        <select aria-label=${t("Signatur")} ?disabled=${locked} @change=${(ev: any) => { this.sigId = ev.target.value; }}>
          <option value="" ?selected=${!this.sigId}>${t("Keine Signatur")}</option>
          ${sigs.map(s => html`<option value=${s.id} ?selected=${s.id === this.sigId}>${s.name}</option>`)}</select>
        ${cur ? html`<button class="btn ghost" ?disabled=${locked} @click=${() => this.editSig(cur.id)}>${icon("edit", 15)} ${t("Bearbeiten")}</button>` : nothing}
        <button class="btn ghost" ?disabled=${locked || sigs.length >= MAX_SIGNATURES} @click=${() => this.editSig("")}>+ ${t("Neue Signatur")}</button></div>
      ${cur ? html`<div class="sigtext" title=${t("Wird beim Senden unter den Text gesetzt")}>${cur.text}</div>` : nothing}`;
  }

  /** Optionen übernehmen; Matrix-Konto und Raum bleiben, wenn es sie noch gibt. */
  private apply(o: any) {
    this.opts = o;
    const mx = pickMatrix(o.matrix || [], this.mxZugang, this.raum);
    if (this.context?.freigabe?.form.channel === "matrix" && mx.zugang !== this.mxZugang) return;  // Konto der Karte bleibt
    this.mxZugang = mx.zugang; this.raum = mx.raum;
  }

  /** Nach dem Entsperren (oder einer Sperre beim Senden) nur die Optionen neu holen – der Entwurf bleibt (Q22). */
  private async refresh() {
    try { this.apply(await store.api.ws("message/options", { context: this.context || {} })); }
    catch (e: any) { this.err = tb(String(e.message || e)); }
  }

  /** Anhänge des Modells (fest): an der Karte gehen sie mit, an einer Vorlage nicht (das Popup sendet ohne Dateien). */
  private files(): string[] { return this.context?.freigabe?.form.anhaenge || this.context?.vorlage?.form.anhaenge || []; }

  /** Freigabe-Modus: wartet die Karte noch? (Antwort an einem anderen Gerät, Zeitablauf oder Neustart: nicht mehr) */
  private cardGone(): boolean {
    const fg = this.context?.freigabe;
    return !!fg && !this.busy && this.countdown <= 0 && !store.permissions.some((p: any) => p.id === fg.id);
  }

  private account(): any { return (this.opts?.matrix || []).find((a: any) => a.name === this.mxZugang) || null; }

  private async unlock() {
    const acc = this.account();
    if (!acc || !this.pass) return;
    this.unlocking = true; this.err = "";
    try {
      await store.api.ws("matrix/unlock", { credential_id: acc.id, passphrase: this.pass });
      this.pass = "";
      await this.refresh();
      store.notify(t("Entsperrt"));
    } catch (e: any) { this.err = tb(String(e.message || e)); }
    this.unlocking = false;
  }

  private save() {
    try {
      const key = draftKey(this.context);
      const f = { channel: this.channel, zugang: this.channel === "matrix" ? this.mxZugang : this.zugang, raum: this.raum, an: this.an,
        cc: this.cc, betreff: this.betreff, text: this.text, prompt: this.prompt, draft: this.draft };
      if (isEmpty(f)) localStorage.removeItem(key); else localStorage.setItem(key, writeDraft(f));
    } catch { /* Speicher gesperrt: der Entwurf lebt dann nur, solange das Popup offen ist */ }
  }

  private forget() { try { localStorage.removeItem(draftKey(this.context)); } catch { /* ignore */ } }

  // eigenes Ereignis ohne bubbles: ein „close“ aus dem Inneren würde sonst auch das Popup darum schließen (popup.test.ts)
  private close() { this.dispatchEvent(new CustomEvent("done")); }

  /** fresh: „Neu generieren“ im freien Popup schreibt von vorn; sonst überarbeitet das Modell den Text, der dasteht. */
  private async generate(fresh = false) {
    if (this.busy) return;
    this.busy = "gen"; this.err = "";
    try {
      // Überarbeiten: Steht schon ein Text da, verbessert das Modell ihn (auch im freien Popup). Das läuft im Hintergrund
      // (ein Modellaufruf, kein Chat); das Backend gibt den Verlauf des Ursprungschats als Kontext mit.
      const r = await store.api.ws("message/generate", { channel: this.channel, context: this.context || {}, prompt: this.prompt,
        style: this.useStyle, reference: this.reference, signature: !!this.sigText(), ...(this.text.trim() && !fresh ? { previous: this.text } : {}) });
      this.hist = historyPush(historyPush(this.hist, this.text), r.text || "");
      this.text = r.text || "";
      this.draft = this.text;
      if (r.betreff && !this.betreff.trim()) this.betreff = r.betreff;
      this.model = (store.data?.models || []).find((x: any) => x.id === r.model)?.name || r.model || "";
      this.save();
    } catch (e: any) { this.err = tb(String(e.message || e)); }
    this.busy = "";
  }

  private undo() {
    const r = historyUndo(this.hist, this.text);
    if (r) { this.hist = r.h; this.text = r.text; this.save(); }
  }

  private redo() {
    const r = historyRedo(this.hist, this.text);
    if (r) { this.hist = r.h; this.text = r.text; this.save(); }
  }

  /** Stand x von y mit Zurück/Vor – nur, wenn es mehr als einen Stand gibt. */
  private historyTools(locked: boolean) {
    const u = canUndo(this.hist, this.text), r = canRedo(this.hist, this.text);
    if (!u && !r) return nothing;
    const atStage = this.hist.stack[this.hist.pos] === this.text;
    return html`<span class="tools" role="group" aria-label=${t("Überarbeitungsstände")}>
      <button class="iconbtn" ?disabled=${locked || !u} title=${t("Vorheriger Stand")} aria-label=${t("Vorheriger Stand")} @click=${() => this.undo()}>${icon("mdi:undo", 17)}</button>
      <span>${atStage ? t("Stand {n} von {m}", { n: this.hist.pos + 1, m: this.hist.stack.length }) : t("geändert")}</span>
      <button class="iconbtn" ?disabled=${locked || !r} title=${t("Nächster Stand")} aria-label=${t("Nächster Stand")} @click=${() => this.redo()}>${icon("mdi:redo", 17)}</button></span>`;
  }

  /** Ablehnen: Entwurf verwerfen und schließen. */
  private reject() {
    this.cancelSend();
    const fg = this.context?.freigabe;
    if (fg) store.api.ws("permission/answer", { permission_id: fg.id, decision: "deny" }).catch(() => { /* Karte schon weg */ });
    this.text = ""; this.prompt = ""; this.draft = ""; this.hist = historyStart();
    this.forget();
    this.close();
  }

  /** Annehmen + Versenden: erst die Prüfung, dann fünf Sekunden zum Zurücknehmen, dann wirklich senden. */
  private accept() {
    const mx = this.channel === "matrix";
    const bad = problems({ channel: this.channel, zugang: mx ? this.mxZugang : this.zugang, raum: this.raum, an: this.an, cc: this.cc,
      betreff: this.betreff, text: this.text }, !!this.context?.freigabe && this.files().length > 0);
    if (bad.length) { this.err = bad.map(k => t(PROBLEM_TEXT[k])).join(" "); return; }
    if (mx && this.account()?.gesperrt) { this.err = t("Matrix ist gesperrt – erst entsperren."); return; }
    this.err = "";
    this.countdown = UNDO_SECONDS;
    this.timer = setInterval(() => {
      this.countdown -= 1;
      if (this.countdown <= 0) { this.cancelSend(); void (this.context?.freigabe ? this.answerCard() : this.send()); }
    }, 1000);
  }

  private cancelSend() {
    if (this.timer) clearInterval(this.timer);
    this.timer = null;
    this.countdown = 0;
  }

  /** Freigabe-Modus: „Annehmen + Versenden“ beantwortet die Karte – das Werkzeug des Modells sendet genau einmal. */
  private async answerCard() {
    const fg = this.context?.freigabe;
    if (!fg) return;
    this.busy = "send";
    const mx = this.channel === "matrix";
    try {
      const sig = this.sigText();
      const r = await store.api.ws("permission/answer", { permission_id: fg.id, decision: "edit", draft: this.draft && withSignature(this.draft, sig),
        edit: editAnswer(this.channel, { an: this.an, cc: this.cc, betreff: this.betreff, text: withSignature(this.text, sig), raum: mx ? this.raum : "" }) });
      this.busy = "";
      if (!r?.ok) { this.err = t("Diese Freigabe ist nicht mehr offen – das Modell hat inzwischen ohne sie weitergemacht."); return; }
      this.forget();
      this.text = ""; this.prompt = ""; this.draft = ""; this.hist = historyStart();
      store.notify(t("Freigegeben – LLMitMir sendet die Nachricht jetzt."));
      this.close();
    } catch (e: any) { this.err = tb(String(e.message || e)); this.busy = ""; }
  }

  private async send() {
    this.busy = "send";
    try {
      const mx = this.channel === "matrix";
      const r = await store.api.ws("message/send", mx
        ? { channel: "matrix", zugang: this.mxZugang, raum: this.raum, text: this.text, context: this.context || {}, draft: this.draft }
        : { channel: this.channel, zugang: this.zugang, an: this.an, cc: this.cc, betreff: this.betreff,
          text: withSignature(this.text, this.sigText()), context: this.context || {}, draft: this.draft && withSignature(this.draft, this.sigText()) });
      if (r.gesperrt) {   // inzwischen gesperrt (Neustart): nichts gesendet, Entwurf bleibt, Entsperren anbieten
        this.err = t("Matrix ist gesperrt – erst entsperren."); this.busy = ""; await this.refresh(); return;
      }
      this.forget();
      this.text = ""; this.prompt = ""; this.draft = ""; this.hist = historyStart();
      store.notify(mx ? t("Gesendet in {raum}", { raum: r.raum || "" })
        : r.abgelehnt ? t("Gesendet, aber nicht an alle Empfänger zugestellt.") : t("Gesendet an {an}", { an: r.an || this.an }));
      this.busy = "";
      this.close();
    } catch (e: any) { this.err = tb(String(e.message || e)); this.busy = ""; }
  }

  /** E-Mail: Zugang, An/Cc, Betreff. */
  private mailFields(o: any, noSender: boolean, locked: boolean) {
    return html`<span>${t("Zugang")}</span>
          ${noSender ? html`<div class="hint">${t("Kein Zugang darf Mails senden. Unter „Plugins → Zugänge“ einen E-Mail-Zugang mit „lesen und schreiben“ einrichten – oder den Text kopieren.")}</div>`
            : this.context?.freigabe ? this.fixed(this.zugang)
            : html`<select .value=${this.zugang} ?disabled=${locked} @change=${(e: any) => { this.zugang = e.target.value; this.sigId = this.defaultSig(); this.save(); }}>
              ${(o?.zugaenge || []).map((z: any) => html`<option value=${z.name} ?selected=${z.name === this.zugang}>${z.name}</option>`)}</select>`}
          <span>${t("An")}</span>
          <div class="row"><input class="grow" list="lm-msg-to" .value=${this.an} ?disabled=${locked} placeholder=${t("name@beispiel.de")}
              @input=${(e: any) => { this.an = e.target.value; this.save(); }}>
            ${this.showCc ? nothing : html`<button class="btn ghost" @click=${() => { this.showCc = true; }}>${t("Cc")}</button>`}</div>
          <datalist id="lm-msg-to">${(o?.empfaenger || []).map((a: string) => html`<option value=${a}></option>`)}</datalist>
          ${this.showCc || this.cc ? html`<span>${t("Cc")}</span><input .value=${this.cc} ?disabled=${locked}
              @input=${(e: any) => { this.cc = e.target.value; this.save(); }}>` : nothing}
          <span>${t("Betreff")}</span>
          <input .value=${this.betreff} ?disabled=${locked} @input=${(e: any) => { this.betreff = e.target.value; this.save(); }}>
`;
  }

  /** Matrix (Paket 19b): Konto und freigegebener Raum – kein Betreff, keine Empfänger. */
  private matrixFields(acc: any, locked: boolean) {
    const accounts: any[] = this.opts?.matrix || [];
    return html`<span>${t("Konto")}</span>
      ${this.context?.freigabe ? this.fixed(acc?.name || this.mxZugang)
        : accounts.length > 1 ? html`<select ?disabled=${locked} @change=${(e: any) => { this.mxZugang = e.target.value; this.raum = ""; this.apply(this.opts); this.save(); }}>
          ${accounts.map(a => html`<option value=${a.name} ?selected=${a.name === this.mxZugang}>${a.name}</option>`)}</select>`
        : html`<div class="ellipsis">${acc?.name || ""}</div>`}
      <span>${t("Raum")}</span>
      ${acc?.raeume?.length ? html`<select ?disabled=${locked} @change=${(e: any) => { this.raum = e.target.value; this.save(); }}>
          ${this.raum ? nothing : html`<option value="" selected>${t("bitte wählen")}</option>`}
          ${acc.raeume.map((r: any) => html`<option value=${r.id} ?selected=${r.id === this.raum}>${r.name}</option>`)}</select>`
        : html`<div class="hint">${t("Noch kein Raum freigegeben. Räume wählst du unter „Plugins → Zugänge“ am Matrix-Zugang.")}</div>`}`;
  }

  /** Feld, das im Freigabe-Modus fest bleibt (Kanal, Zugang, Konto): als Wert mit Schloss statt grauer Auswahl. */
  private fixed(value: string) {
    return html`<div class="fixed" aria-disabled="true" title=${t("Fest durch die Freigabe")}>${icon("lock", 14)}
      <span class="ellipsis">${value}</span><span class="tag">${t("fest")}</span></div>`;
  }

  /** Gesperrt nach einem Neustart: hier entsperren, ohne den Entwurf zu verlieren (Q22). */
  private unlockBox() {
    return html`<form class="unlock" @submit=${(e: Event) => { e.preventDefault(); void this.unlock(); }}>
      <div class="hint grow">${icon("lock", 15)} ${t("Matrix ist gesperrt (nach einem Neustart). Mit deinem Entsperr-Kennwort entsperren – der Entwurf bleibt.")}</div>
      <input type="text" name="username" autocomplete="username" .value=${this.account()?.name || ""} hidden>
      <input type="password" name="password" autocomplete="current-password" placeholder=${t("Entsperr-Kennwort")} .value=${this.pass}
        @input=${(e: any) => { this.pass = e.target.value; }}>
      <button class="btn" type="submit" ?disabled=${this.unlocking || !this.pass}>${this.unlocking ? t("Entsperren …") : t("Entsperren")}</button></form>`;
  }

  render() {
    const o = this.opts;
    const ctx = this.context;
    const mx = this.channel === "matrix";
    const acc = this.account();
    const noSender = o && (mx ? !acc || !acc.raeume?.length : !o.zugaenge?.length);
    const locked = !!this.busy || this.countdown > 0;
    const channels: any[] = o?.channels?.length ? o.channels : [{ id: "mail", label: "E-Mail" }];
    const wide = this.wide();
    const edit = html`
        ${ctx?.freigabe ? html`<div class="ctx">${icon("lock", 14)} ${t("LLMitMir möchte diese Nachricht senden. Prüfe und ändere sie – gesendet wird erst mit „Annehmen + Versenden“. „Ablehnen“ verwirft sie, ✕ lässt sie an der Karte im Chat warten.")}</div>` : nothing}
        ${o && !o.enabled ? html`<div class="hint">${t("Der Admin hat „Nachrichten generieren“ ausgeschaltet.")}</div>` : nothing}
        ${ctx?.bezug ? html`<div class="ctx ellipsis">${ctx.art === "mail" ? t("Antwort auf: {x}", { x: ctx.bezug }) : t("Bezug: {x}", { x: ctx.bezug })}</div>` : nothing}
        <div class="fields">
          <span>${t("Kanal")}</span>
          ${ctx?.freigabe ? this.fixed(t(channels.find((c: any) => c.id === this.channel)?.label || this.channel))
            : html`<select .value=${this.channel} ?disabled=${locked} @change=${(e: any) => { this.channel = e.target.value; this.err = ""; this.save(); }}>
            ${channels.map((c: any) => html`<option value=${c.id} ?selected=${c.id === this.channel}>${t(c.label)}</option>`)}</select>`}
          ${mx ? this.matrixFields(acc, locked) : this.mailFields(o, noSender, locked)}
        </div>
        ${ctx?.freigabe ? html`<div class="hint">${t("Kanal und Zugang stehen fest – sie gehören zu dieser Freigabe.")}</div>` : nothing}
        ${this.files().length ? html`<div class="files">${icon("mdi:paperclip", 15)}<span class="grow">${this.files().map(f => html`<span class="chip">${f}</span>`)}</span></div>
          <div class="hint">${ctx?.freigabe ? t("Die Anhänge hat LLMitMir gewählt; sie gehen so mit.")
            : t("Die Anhänge liegen in den Dateien der Aufgabe. Dieses Popup sendet ohne sie – bei Bedarf selbst anhängen.")}</div>` : nothing}
        ${this.cardGone() ? html`<div class="err" role="alert">${t("Diese Nachricht wartet nicht mehr auf dich (an einem anderen Gerät beantwortet, abgelaufen oder nach einem Neustart). Den Text kannst du kopieren.")}</div>` : nothing}
        ${mx && acc?.gesperrt ? this.unlockBox() : nothing}
        <div class="prompt"><textarea class="grow" rows="2" .value=${this.prompt} ?disabled=${locked}
            placeholder=${this.text.trim() ? t("Was soll sich ändern? (z. B. „kürzer und förmlicher“)") : t("Was soll die Nachricht sagen? (z. B. „Kurz zusagen, Termin Montag 10 Uhr“)")}
            @input=${(e: any) => { this.prompt = e.target.value; this.save(); }}
            @keydown=${(e: KeyboardEvent) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); void this.generate(); } }}></textarea>
          <button class="btn primary" ?disabled=${locked || (o && !o.enabled)} @click=${() => this.generate()}>
            ${this.busy === "gen" ? html`<span class="shimmer">${t("Schreibt …")}</span>`
              : html`${icon("sparkle", 16)} ${this.text.trim() ? t("Überarbeiten") : t("Generieren")}`}</button></div>
        <div class="opts">
          <label title=${o?.stil?.vorhanden ? "" : t("Noch kein Stilprofil – im Chat „Lerne meinen Schreibstil“ sagen.")}>
            <input type="checkbox" .checked=${this.useStyle} ?disabled=${!o?.stil?.nutzbar || locked} @change=${(e: any) => { this.useStyle = e.target.checked; }}>
            ${t("In meinem Stil")}</label>
          ${ctx?.bezug && ctx.art !== "mail" ? html`<label><input type="checkbox" .checked=${this.reference} ?disabled=${locked}
            @change=${(e: any) => { this.reference = e.target.checked; }}>${t("Bezug als Text einfügen")}</label>` : nothing}
          ${this.model ? html`<span>${t("Entwurf von {m}", { m: this.model })}</span>` : nothing}
          <span class="grow"></span>${this.historyTools(locked)}
        </div>`;
    const text = html`<textarea class="text" .value=${this.text} ?disabled=${locked} aria-label=${t("Text der Nachricht")}
          placeholder=${t("Hier erscheint der Entwurf – oder selbst schreiben.")}
          @pointerup=${() => this.fit()}
          @input=${(e: any) => { this.text = e.target.value; this.save(); }}></textarea>`;
    const err = this.err ? html`<div class="err" role="alert">${this.err}</div>` : nothing;
    return html`<div class="head">${icon("compose", 20)}<b class="grow">${t("Nachricht schreiben")}</b>
        ${this.vw >= WIDE_MIN ? html`<button class="iconbtn ${wide ? "on" : ""}" aria-pressed=${wide ? "true" : "false"}
          title=${wide ? t("Untereinander anzeigen") : t("Nebeneinander anzeigen: links überarbeiten, rechts der Text")}
          aria-label=${t("Nebeneinander anzeigen")} @click=${() => this.toggleWide()}>${icon("mdi:view-split-vertical", 19)}</button>` : nothing}
        <button class="iconbtn" title=${t("Schließen")} aria-label=${t("Schließen")} @click=${() => { this.save(); this.close(); }}>${icon("close")}</button></div>
      ${wide ? html`<div class="body wide"><div class="col edit">${edit}${err}</div>
          <div class="col send"><div class="sendlabel">${t("Wird gesendet")}</div>${text}${this.signatureBox(locked)}</div></div>`
        : html`<div class="body">${edit}${text}${this.signatureBox(locked)}${err}</div>`}
      ${this.countdown > 0 ? html`<div class="foot"><div class="undo grow" role="status">${icon("clock", 16)}
          <span class="grow">${t("Wird in {n} s gesendet …", { n: this.countdown })}</span>
          <button class="btn" @click=${() => this.cancelSend()}>${t("Rückgängig")}</button></div></div>` : html`<div class="foot">
        <button class="btn ghost danger" ?disabled=${this.busy === "send"} @click=${() => this.reject()}>${t("Ablehnen")}</button>
        <button class="btn ghost" ?disabled=${locked || !this.text.trim() || (o && !o.enabled)} @click=${() => this.generate(!ctx?.freigabe)}>
          ${icon("retry", 16)} ${t("Neu generieren")}</button>
        <button class="btn ghost" ?disabled=${!this.text.trim()} title=${t("Kopieren")} @click=${() => copyText(this.text)}>${icon("copy", 16)}</button>
        <span class="grow"></span>
        <button class="btn primary" ?disabled=${locked || noSender || (!this.text.trim() && !(ctx?.freigabe && this.files().length))
          || (!ctx?.freigabe && o && !o.enabled) || this.cardGone()} @click=${() => this.accept()}>
          ${this.busy === "send" ? html`<span class="shimmer">${t("Sendet …")}</span>` : html`${icon("mdi:send-outline", 16)} ${t("Annehmen + Versenden")}`}</button>
      </div>`}`;
  }
}

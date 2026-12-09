// Einstellungen → Funktionen → „Schreibstil“ (Paket 19, ADR 0015), nur Expertenansicht. Eigenes Bauteil, damit es
// beim Umbau der Einstellungen zum Popup (feature/menue-popup) unverändert mitwandert.
// Zeigt das Stilprofil, „Aus meinen Korrekturen lernen“ (gespeichert über die Einstellungsseite im Auto-Save-Muster:
// Ereignis „learn“) und die Beobachtungen aus Korrekturen – einzeln löschbar. Ab zehn Beobachtungen der Vorschlag,
// das Profil nachzuschärfen; das geschieht in einem Chat mit Änderungskarte.
import { css, html, nothing } from "lit";
import { property, state } from "lit/decorators.js";
import { StoreElement, base, icon, fmtTime, safeElement } from "./ui";
import { store, navigate } from "./api";
import { t, tb } from "./i18n";
import { settingsCss, group, row, pad, switchRow } from "./setui";
import { startChat } from "./pages";

const LEARN_PROMPT = "Lerne meinen Schreibstil.";
const REFINE_PROMPT = "Schärfe mein Stilprofil „Mein Schreibstil“ mit den Beobachtungen aus meinen Korrekturen nach.";

function chat(text: string) {
  void startChat({ text: t(text), files: [], model: "", mode: "chat", tools: null, project_id: null })
    .catch((e: any) => store.notify(tb(String(e?.message || e))));
}

@safeElement("lm-style-settings")
export class StyleSettings extends StoreElement {
  /** Wert der Einstellung `style_learn` (kommt von der Einstellungsseite, die ihn auch speichert). */
  @property({ type: Boolean }) learn = true;
  @state() private info: any = null;
  @state() private err = "";
  static styles = [base, settingsCss, css`
    :host { display: block; height: auto; overflow: visible; }
    .obs { display: flex; align-items: center; gap: 8px; padding: 8px 16px; border-top: 1px solid var(--lm-line); font-size: 13.5px; }
    .obs .when { color: var(--lm-muted); font-size: 12px; white-space: nowrap; }
  `];

  connectedCallback() { super.connectedCallback(); void this.load(); }

  private async load() {
    try { this.info = await store.api.ws("style/get"); this.err = ""; }
    catch (e: any) { this.err = tb(String(e?.message || e)); }
  }

  private async drop(id: string) {
    try {
      const r = await store.api.ws("style/observation_delete", { observation_id: id });
      this.info = { ...this.info, beobachtungen: r.beobachtungen, vorschlag: false };
      store.notify(t("Beobachtung gelöscht"));
    } catch (e: any) { store.notify(tb(String(e?.message || e))); }
  }

  render() {
    const i = this.info;
    if (this.err) return group(t("Schreibstil"), pad(html`<div class="hint">${this.err}</div>`));
    if (!i) return nothing;
    const p = i.profil;
    const obs: any[] = i.beobachtungen || [];
    const allowed = i.stil_lernen !== false;
    return group(t("Schreibstil"), html`
      ${row(t("Stilprofil"), p ? (p.nur_intern ? t("Vorhanden – nur interne Modelle sehen es.") : t("Vorhanden – auch externe Modelle sehen es."))
          : allowed ? t("Noch keins. Im Chat sammelt LLMitMir eigene Texte (gesendete Mails, Dateien, Nextcloud, eingefügter Text), wertet sie aus und zeigt Probetexte, bevor du speicherst.")
            : t("Der Admin hat „Schreibstil lernen“ ausgeschaltet."),
        p ? html`<button class="btn" @click=${() => navigate(`/skill/${p.id}`)}>${icon("eye", 16)} ${t("Ansehen")}</button>`
          : allowed ? html`<button class="btn" @click=${() => chat(LEARN_PROMPT)}>${icon("compose", 16)} ${t("Schreibstil lernen")}</button>` : nothing)}
      ${switchRow(t("Aus meinen Korrekturen lernen"),
        t("Änderst du einen Entwurf vor dem Senden stark, merkt sich LLMitMir, was du am Stil geändert hast (z. B. „kürzt Grußformeln“) – nie den Text. Die nächsten Entwürfe beachten das."),
        this.learn, (on) => this.dispatchEvent(new CustomEvent("learn", { detail: on })), { disabled: !allowed })}
      ${i.vorschlag && allowed ? row(t("Profil nachschärfen"), t("Es gibt genug Beobachtungen, um das Profil anzupassen. Du siehst die Änderung, bevor sie gilt."),
        html`<button class="btn primary" @click=${() => chat(REFINE_PROMPT)}>${icon("sparkle", 16)} ${t("Nachschärfen")}</button>`) : nothing}
      ${p ? html`${row(t("Beobachtungen aus Korrekturen"), obs.length === 1 ? t("Eine Beobachtung. Sie gehört zum Stilprofil und verschwindet mit ihm.")
          : obs.length ? t("{n} Beobachtungen. Sie gehören zum Stilprofil und verschwinden mit ihm.", { n: obs.length })
          : t("Noch keine."), nothing)}
        ${obs.map(o => html`<div class="obs"><span class="grow">${o.text}</span>
          ${(o.anzahl || 1) > 1 ? html`<span class="chip">${t("{n}×", { n: o.anzahl })}</span>` : nothing}
          <span class="when">${fmtTime(o.ts)}</span>
          <button class="iconbtn" title=${t("Löschen")} aria-label=${t("Löschen")} @click=${() => this.drop(o.id)}>${icon("trash", 16)}</button></div>`)}` : nothing}`,
      { desc: t("Entwürfe im Popup „Nachricht schreiben“ folgen deinem Stil. Gelernt wird nur mit internen Modellen.") });
  }
}

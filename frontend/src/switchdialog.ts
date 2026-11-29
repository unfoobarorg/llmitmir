// Popup vor einem Modellwechsel mitten im Chat (Expertenansicht): viele Tokens, Kosten, was das neue Modell nicht kann,
// und – ist der Chat zu lang – passende Modelle oder „Trotzdem – Verlauf zusammenfassen“. Logik in modelswitch.ts.
import { LitElement, css, html, nothing } from "lit";
import { property, state } from "lit/decorators.js";
import { base, fmtNum, icon, safeElement, tokens } from "./ui";
import { store } from "./api";
import { t } from "./i18n";
import { externalReminder, fmtEur, isBilled, isExternal } from "./external";
import { firstCallCost, roundTokens, switchPlan, type SwitchCheck, type SwitchPlan } from "./modelswitch";
import "./popup";

const modelOf = (id: string) => (store.data?.models || []).find((x: any) => x.id === id) || { id, name: id };

/** Prüfen und bei Bedarf fragen. Liefert das Modell, auf das gewechselt wird (auch ein Vorschlag), oder null bei
 *  „Abbrechen“. ``reminded``: Der Hinweis für externe Modelle stand schon im Popup (confirmExternal fragt dann nur
 *  noch nach der Zustimmung). Geht die Prüfung schief, wird wie bisher ohne Popup gewechselt. */
export async function confirmSwitch(chatId: string, modelId: string): Promise<{ model: string; reminded: boolean } | null> {
  let c: SwitchCheck;
  try { c = await store.api.ws("chat/switch_check", { chat_id: chatId, model: modelId }); }
  catch { return { model: modelId, reminded: false }; }
  const plan = switchPlan(c, { billed: isBilled(modelId), quiet: !!store.data?.settings?.switch_quiet });
  if (plan === "go") return { model: modelId, reminded: false };
  const r = await new Promise<{ model: string; quiet: boolean } | null>(resolve => {
    const el = document.createElement("lm-switchdialog") as SwitchDialog;
    el.check = c; el.plan = plan; el.dark = !!store.data?.__dark;
    el.addEventListener("done", (e: any) => { resolve(e.detail); el.remove(); });
    document.body.appendChild(el);
  });
  if (!r) return null;
  if (r.quiet) {
    if (store.data?.settings) store.data.settings.switch_quiet = true;
    // ohne „base“: keine Versionsprüfung; die neue Version übernehmen, damit die Einstellungsseite danach nicht
    // „in einem anderen Fenster geändert“ meldet. Zurücksetzen: Einstellungen → Allgemein → Bedienung.
    store.api.ws("settings/save", { settings: { switch_quiet: true } })
      .then((x: any) => { if (store.data?.settings && x?.rev != null) store.data.settings.rev = x.rev; })
      .catch((e: any) => store.notify(String(e.message || e)));
  }
  return { model: r.model, reminded: r.model === modelId && isExternal(modelId) };
}

@safeElement("lm-switchdialog")
export class SwitchDialog extends LitElement {
  @property({ attribute: false }) check!: SwitchCheck;
  @property() plan: SwitchPlan = "warn";
  @property({ type: Boolean, reflect: true }) dark = false;
  @state() private quiet = false;

  static styles = [tokens, base, css`
    .box { padding: 20px 22px; overflow-y: auto; }
    h2 { margin: 0 0 12px; padding-right: 36px; font-size: 17px; display: flex; gap: 8px; align-items: center; }
    p { margin: 0 0 10px; line-height: 1.5; }
    .alts { display: grid; gap: 6px; margin: 4px 0 12px; }
    .alts button { justify-content: flex-start; text-align: left; }
    .sum { display: grid; gap: 4px; margin: 6px 0 12px; }
    label { display: flex; gap: 8px; align-items: center; font-size: 14px; margin: 6px 0 4px; cursor: pointer; }
    label input { width: auto; }
    .foot { display: flex; gap: 8px; justify-content: flex-end; flex-wrap: wrap; margin-top: 14px; }`];

  private done(model: string | null) {
    this.dispatchEvent(new CustomEvent("done", { detail: model ? { model, quiet: this.quiet } : null }));
  }

  /** Sätze, die in beiden Fällen gelten: geschätzte Größe, fehlende Fähigkeiten, externe Modelle. */
  private notes(name: string) {
    const c = this.check;
    return html`
      ${c.source === "default" ? html`<p class="hint">${t("Die Kontextgröße von {m} ist nur geschätzt.", { m: name })}</p>` : nothing}
      ${c.lacks.includes("images") ? html`<p>${icon("image", 15)} ${t("{m} sieht keine Bilder – die Bilder im Verlauf bekommt es nur als Dateinamen.", { m: name })}</p>` : nothing}
      ${c.lacks.includes("tools") ? html`<p>${icon("alert", 15)} ${t("{m} kann keine Werkzeuge benutzen.", { m: name })}</p>` : nothing}
      ${isExternal(c.model) ? html`<p class="hint">${externalReminder(c.model, true, !isBilled(c.model))}</p>` : nothing}`;
  }

  private warn(m: any) {
    const c = this.check;
    const cost = isBilled(c.model) ? firstCallCost(c.tokens, m.price) : 0;
    return html`<h2>${icon("gauge", 20)} ${t("Zu {m} wechseln?", { m: m.name })}</h2>
      ${c.warn ? html`<p>${t("{m} liest den ganzen bisherigen Verlauf mit, rund {n} Tokens. Schon die nächste Antwort verbraucht entsprechend viel.", { m: m.name, n: fmtNum(roundTokens(c.tokens)) })}</p>` : nothing}
      ${cost ? html`<p>${t("Mit diesem Verlauf kostet jeder Modellaufruf bei {m} grob {x}.", { m: m.name, x: fmtEur(cost, 3) })}</p>` : nothing}
      ${c.summarized ? html`<p class="hint">${t("Den älteren Verlauf bekommt {m} als Zusammenfassung.", { m: m.name })}</p>` : nothing}
      ${this.notes(m.name)}
      ${c.warn && !isBilled(c.model) ? html`<label><input type="checkbox" .checked=${this.quiet} @change=${(e: any) => (this.quiet = e.target.checked)}>
        ${t("Bei kostenlosen Modellen nicht mehr nachfragen")}</label>` : nothing}
      <div class="foot"><button class="btn" @click=${() => this.done(null)}>${t("Abbrechen")}</button>
        <button class="btn primary" @click=${() => this.done(c.model)}>${t("Wechseln")}</button></div>`;
  }

  private small(m: any) {
    const c = this.check;
    const by = c.summarizer;
    return html`<h2>${icon("alert", 20)} ${t("Dieser Chat ist für {m} zu lang", { m: m.name })}</h2>
      <p>${t("Der Verlauf hat rund {n} Tokens, {m} fasst etwa {c}.", { n: fmtNum(roundTokens(c.tokens)), m: m.name, c: fmtNum(c.context) })}</p>
      ${c.suggestions.length ? html`<div class="hint">${t("Diese Modelle fassen den ganzen Verlauf:")}</div>
        <div class="alts">${c.suggestions.map(id => { const s: any = modelOf(id); return html`<button class="btn" @click=${() => this.done(id)}>
          ${icon(s.billed ? "euro" : s.external ? "external" : "check", 16)}<span class="grow">${t("{m} nehmen", { m: s.name })}</span>
          <span class="muted" style="font-size:12px">${fmtNum(s.context || 0)} ${t("Kontext")}</span></button>`; })}</div>` : nothing}
      <div class="sum"><button class="btn primary" @click=${() => this.done(c.model)}>${by
        ? t("Trotzdem {m} – Verlauf zusammenfassen", { m: m.name }) : t("Trotzdem {m} – ältere Nachrichten weglassen", { m: m.name })}</button>
        <div class="hint">${by
          ? t("{s} fasst die älteren Nachrichten zusammen, die letzte Runde bleibt wörtlich. Im Chat bleibt alles sichtbar.", { s: by.name })
            + (by.billed ? " " + t("Das ist ein zusätzlicher kostenpflichtiger Aufruf.") : "")
          : t("Gerade kann kein Modell zusammenfassen. {m} bekommt nur die neueren Nachrichten.", { m: m.name })}</div></div>
      ${this.notes(m.name)}
      <div class="foot"><button class="btn" @click=${() => this.done(null)}>${t("Abbrechen")}</button></div>`;
  }

  render() {
    if (!this.check) return nothing;
    const m: any = modelOf(this.check.model);
    return html`<lm-popup open closable place="center" width="480px" height="fit-content" label=${t("Modell wechseln")} @close=${() => this.done(null)}>
      <div class="box" role="document">${this.plan === "small" ? this.small(m) : this.warn(m)}</div></lm-popup>`;
  }
}

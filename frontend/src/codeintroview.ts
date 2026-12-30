// Einführung beim ersten Öffnen von Code: drei kurze Schritte (was Code ist → Ort wählen → optional GitLab verbinden).
// Erscheint einmal je Person (codeintro.ts), lässt sich überspringen und auf der Code-Startseite erneut aufrufen.
// Meldet die Wahl des Orts als Ereignis `place` (Art); die Startseite öffnet dann die Ordnerwahl im Eingabefeld.
import { LitElement, css, html, nothing } from "lit";
import { property, state } from "lit/decorators.js";
import { base, icon, safeElement } from "./ui";
import { store, navigate } from "./api";
import { t, tb } from "./i18n";
import { gitlabState, introSteps, setIntroSeen, type IntroStep } from "./codeintro";
import "./popup";

@safeElement("lm-code-intro")
export class CodeIntro extends LitElement {
  @property({ type: Boolean }) open = false;
  @state() private step = 0;
  @state() private arten: any[] | undefined;
  @state() private art = "arbeitsbereich";

  static styles = [base, css`
    .in { padding: 24px 24px 8px; display: grid; gap: 12px; }
    .k { font-family: var(--lm-mono); font-size: 12.5px; color: var(--lm-code); }
    h2 { margin: 0; font-family: var(--lm-head); font-size: 21px; font-weight: 600; letter-spacing: -.01em; }
    p { margin: 0; color: var(--lm-muted); line-height: 1.55; font-size: 14.5px; }
    dl { margin: 4px 0 0; display: grid; grid-template-columns: auto 1fr; gap: 10px 12px; font-size: 14px; line-height: 1.45; }
    dt { color: var(--lm-muted); padding-top: 1px; }
    dd { margin: 0; } dd span { color: var(--lm-muted); }
    .opts { display: grid; gap: 6px; }
    .opt { display: flex; align-items: center; gap: 12px; text-align: left; font: inherit; color: inherit; padding: 12px; border-radius: 10px;
      border: 1px solid var(--lm-line); background: transparent; cursor: pointer; }
    .opt:hover:not([disabled]) { background: var(--lm-hover); }
    .opt[aria-checked="true"] { border-color: var(--lm-code); background: var(--lm-code-soft); }
    .opt[disabled] { opacity: .55; cursor: default; }
    .opt .grow span { display: block; font-size: 12.5px; color: var(--lm-muted); margin-top: 2px; }
    .opt .mk { width: 16px; height: 16px; border-radius: 50%; border: 1.5px solid var(--lm-line); flex: none; box-sizing: border-box; }
    .opt[aria-checked="true"] .mk { border: 5px solid var(--lm-code); }
    .note { font-size: 13px; color: var(--lm-faint); }
    .foot { display: flex; align-items: center; gap: 8px; padding: 16px 24px 20px; }
    .dots { display: flex; gap: 6px; margin-right: auto; }
    .dots i { width: 6px; height: 6px; border-radius: 50%; background: var(--lm-line); transition: background-color .2s; }
    .dots i.on { background: var(--lm-code); }
  `];

  updated(ch: Map<string, any>) {
    if (ch.has("open") && this.open) {
      this.step = 0; this.art = "arbeitsbereich";
      store.api.ws("code/options").then((r: any) => { this.arten = r.arten || []; }).catch(() => { this.arten = []; });
    }
  }

  private get steps(): IntroStep[] { return introSteps(this.arten); }

  private close(seen = true) {
    if (seen) setIntroSeen(store.data?.user?.id || "");
    this.dispatchEvent(new CustomEvent("close"));
  }

  /** Fertig: Einführung gilt als gesehen; ein Ordner außerhalb des Arbeitsbereichs öffnet gleich die Ordnerwahl. */
  private finish() {
    this.close();
    if (this.art !== "arbeitsbereich") this.dispatchEvent(new CustomEvent("place", { detail: this.art }));
  }

  private body(s: IntroStep) {
    if (s === "was") return html`<div class="k">${t("Code")}</div>
      <h2>${t("In Code arbeitet LLMitMir an einem festen Ort")}</h2>
      <p>${t("Im Chat stellst du Fragen und bekommst Antworten. In Code bekommt LLMitMir einen Ordner: Es liest dort Dateien, legt neue an, ändert sie und sagt am Ende, was es getan hat.")}</p>
      <dl>
        <dt>${icon("folder", 18)}</dt><dd>${t("Ort")} <span>– ${t("Arbeitsbereich, ein GitLab-Repo oder ein Ordner in der Nextcloud. Den wählst du zuerst.")}</span></dd>
        <dt>${icon("shield", 18)}</dt><dd>${t("Freigaben")} <span>– ${t("Was nach außen wirkt, fragt vorher nach.")}</span></dd>
        <dt>${icon("panel", 18)}</dt><dd>${t("Überblick")} <span>– ${t("Rechts in der Session siehst du Umgebung, Dateien und Editor.")}</span></dd>
      </dl>`;
    if (s === "ort") {
      const sub = (a: any) => !a.ok ? tb(a.grund || "") : a.art === "arbeitsbereich" ? t("Nichts einzurichten. Anhänge und Ergebnisse bleiben in der Session.")
        : a.art === "gitlab" ? t("Ein Ordner in einem Repo. Jede Antwort wird ein Commit.") : t("Ein Ordner in deiner Nextcloud.");
      return html`<div class="k">${t("Schritt 1")}</div>
        <h2>${t("Wo soll gearbeitet werden?")}</h2>
        <div class="opts" role="radiogroup" aria-label=${t("Ort")}>${(this.arten || [{ art: "arbeitsbereich", label: "Arbeitsbereich", ok: true }]).map((a: any) => html`
          <button class="opt" role="radio" aria-checked=${this.art === a.art} ?disabled=${!a.ok} @click=${() => { this.art = a.art; }}>
            <span class="mk"></span>${icon(a.art === "gitlab" ? "gitlab" : a.art === "nextcloud" ? "cloud" : "folder", 20)}
            <span class="grow">${tb(a.label)}<span>${sub(a)}</span></span></button>`)}</div>
        <div class="note">${t("Du kannst den Ort jeder Session später unten im Eingabefeld ändern.")}</div>`;
    }
    const g = gitlabState(this.arten);
    return html`<div class="k">${t("Optional")}</div>
      <h2>${g === "da" ? t("GitLab ist verbunden") : t("Dein GitLab verbinden")}</h2>
      <p>${g === "da" ? t("Welche Projekte LLMitMir sehen darf, legst du beim Zugang fest. Ohne Auswahl gelten alle Projekte deines Tokens.")
        : t("Mit einem persönlichen GitLab-Zugang arbeitet LLMitMir direkt in deinen Repos, auf dem Branch, den du wählst. Dafür brauchst du einen Token mit dem Recht „api“.")}</p>
      <div><button class="btn" @click=${() => { this.close(); navigate(g === "da" ? "/plugins/credentials" : "/credential/new"); }}>
        ${icon(g === "da" ? "key" : "plus", 16)} ${g === "da" ? t("Zugänge öffnen") : t("GitLab-Zugang anlegen")}</button></div>
      ${g === "da" ? nothing : html`<div class="note">${t("Beim Anlegen den Typ „GitLab“ wählen. Das geht auch später unter Plugins → Zugänge.")}</div>`}`;
  }

  render() {
    const steps = this.steps, i = Math.min(this.step, steps.length - 1), last = i === steps.length - 1;
    return html`<lm-popup .open=${this.open} label=${t("Einführung in Code")} width="540px" place="center" @close=${() => this.close()}>
      <div class="in">${this.body(steps[i])}</div>
      <div class="foot">
        <span class="dots" aria-hidden="true">${steps.map((_, n) => html`<i class=${n === i ? "on" : ""}></i>`)}</span>
        ${i > 0 ? html`<button class="btn ghost" @click=${() => { this.step = i - 1; }}>${t("Zurück")}</button>`
          : html`<button class="btn ghost" @click=${() => this.close()}>${t("Überspringen")}</button>`}
        <button class="btn primary" @click=${() => (last ? this.finish() : (this.step = i + 1))}>${last ? t("Fertig") : t("Weiter")}</button>
      </div></lm-popup>`;
  }
}

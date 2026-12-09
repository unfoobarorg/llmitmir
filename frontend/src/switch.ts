// Schalter (Ein/Aus) – eine Stelle für Aussehen und Bedienung, wiederverwendbar überall in der Oberfläche.
//
// Umsetzung nach dem WAI-ARIA-Muster „Switch“: ein <button role="switch" aria-checked>. Damit gilt ohne weiteren Code:
// per Tab erreichbar, Leertaste und Enter schalten um, Bildschirmleser sagen „ein/aus“. Steht der Schalter in einem
// <label>, schaltet ein Klick auf den Text ihn um und der Text ist sein Name; sonst gibt man `label` mit.
// Farben kommen aus den Design-Variablen (--lm-*), also gilt dasselbe in Hell und Dunkel. Die Stile (`switchCss`) muss
// jedes Element mit Shadow-DOM, das Schalter zeigt, in `static styles` aufnehmen (settingsCss und pageCss tun das schon).
import { css, html, type TemplateResult } from "lit";
import { live } from "lit/directives/live.js";
import { ifDefined } from "lit/directives/if-defined.js";

export interface SwitchOptions {
  /** Gesperrt: nicht bedienbar, grau. */
  disabled?: boolean;
  /** Name für Bildschirmleser und Tooltip – nötig, wenn kein <label> mit Text um den Schalter steht. */
  label?: string;
  /** Klick nicht an umgebende Elemente weitergeben (Schalter in einer anklickbaren Karte). */
  stop?: boolean;
}

/** Neuer Zustand nach einem Klick auf einen Schalter, dessen aria-checked-Wert `attr` ist. */
export const nextState = (attr: string | null): boolean => attr !== "true";

/** Schalter. `change` bekommt den neuen Zustand und darf `false` (auch als Promise) zurückgeben, um die Änderung abzulehnen. Der Schalter springt sofort um und folgt danach wieder dem Wert `on`:
 *  Lehnt der Aufrufer die Änderung ab (Fehler beim Speichern), zeichnet das nächste Rendern ihn zurück. */
export function switchEl(on: boolean, change: (v: boolean) => void | boolean | Promise<void | boolean>, o: SwitchOptions = {}): TemplateResult {
  const click = (e: Event) => {
    if (o.stop) e.stopPropagation();
    const el = e.currentTarget as HTMLElement;
    const next = nextState(el.getAttribute("aria-checked"));
    el.setAttribute("aria-checked", String(next));
    // Gibt der Aufrufer false zurück (oder wirft), z. B. weil die Zustimmung fehlt oder das Speichern scheitert: zurückschalten.
    const undo = () => el.setAttribute("aria-checked", String(!next));
    const r = change(next);
    if (r === false) undo();
    else if (r && typeof (r as Promise<unknown>).then === "function") (r as Promise<void | boolean>).then(v => { if (v === false) undo(); }, (err) => { undo(); throw err; });
  };
  return html`<button type="button" class="tgl" role="switch" aria-checked=${live(String(!!on))} aria-label=${ifDefined(o.label || undefined)}
    title=${ifDefined(o.label || undefined)} ?disabled=${o.disabled} @click=${click}><span class="knob"></span></button>`;
}

export const switchCss = css`
  .tgl { position: relative; display: inline-block; flex: none; width: 42px; height: 24px; padding: 0; margin: 0; border: 0; border-radius: 999px;
    background: color-mix(in srgb, var(--lm-muted) 38%, var(--lm-line)); box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--lm-muted) 30%, transparent);
    cursor: pointer; vertical-align: middle; transition: background .2s; font: inherit; }
  .tgl .knob { position: absolute; top: 3px; left: 3px; width: 18px; height: 18px; border-radius: 50%; background: #fff;
    box-shadow: 0 1px 3px rgba(0,0,0,.28); transition: transform .2s; pointer-events: none; }
  .tgl[aria-checked="true"] { background: var(--lm-accent); box-shadow: none; }
  .tgl[aria-checked="true"] .knob { transform: translateX(18px); }
  .tgl:focus-visible { outline: 0; box-shadow: 0 0 0 3px var(--lm-accent-soft); }
  .tgl:disabled { cursor: default; opacity: .55; }
  @media (prefers-reduced-motion: reduce) { .tgl, .tgl .knob { transition: none; } }
  @media (forced-colors: active) {
    .tgl { border: 1px solid CanvasText; background: Canvas; }
    .tgl .knob { background: CanvasText; }
    .tgl[aria-checked="true"] { background: Highlight; }
    .tgl[aria-checked="true"] .knob { background: HighlightText; }
  }`;

// Websuche im Admin-Bereich „Weitere Dienste“ (ADR-0009): Suchdienst, Recherchestufen, Engine-Listen, Rückfall und Test.
// Eigenes Modul statt Code in admin.ts: Die Seite gibt sich selbst als `WebsearchHost` herein, so bleibt der Anschluss
// klein (eine Zeile in services()) und lässt sich in andere Rahmen verschieben. Auto-Save: Auswahl und Schalter speichern
// sofort, Textfelder (SearXNG-Adresse) nach der Tipp-Pause, Engine-Listen beim Verlassen des Feldes („change“) – nicht
// bei jedem Buchstaben, denn eine Ausweitung der Suchmaschinen fragt der Server ab.
import { html, nothing } from "lit";
import { icon } from "./ui";
import { store } from "./api";
import { t } from "./i18n";
import { group, row, switchRow } from "./setui";
import { AREAS, STAGES, areaName, enginesText, healthText, healthTitle, probeStatus, sameEngines, stageHint, stageName, withArea, withDefault, withEngines, withMax } from "./websearch";

/** Zustand der Suchmaschinen seit dem letzten Neustart (aus admin/get → search.engine_health). Auch im Monitoring. */
export function engineHealth(rows: any[] | undefined) {
  if (!rows?.length) return html`<span class="hint">${t("Noch keine Suche seit dem letzten Neustart.")}</span>`;
  return html`<div class="row" style="gap:6px;flex-wrap:wrap">${rows.map((r: any) => {
    const s = healthText(r);
    return html`<span class="chip ${s.kind}" title=${healthTitle(r)}><b>${r.engine}</b> · ${s.text}${r.fehler_24h ? html` · ${t("{n} Fehler/24 h", { n: r.fehler_24h })}` : nothing}</span>`;
  })}</div>`;
}

/** Was die Admin-Seite dem Modul gibt. */
export interface WebsearchHost {
  a: any;
  set(k: string, v: any, o?: { now?: boolean }): void;
  /** Ausstehendes speichern; false, wenn etwas nicht gespeichert werden konnte. */
  saved(): Promise<boolean>;
  requestUpdate(): void;
}

type Probe = { busy: boolean; res: any; error: string };
let probe: Probe = { busy: false, res: null, error: "" };

async function runProbe(h: WebsearchHost) {
  if (probe.busy || !(await h.saved())) return;  // erst speichern: getestet wird die gespeicherte Einstellung
  probe = { busy: true, res: null, error: "" };
  h.requestUpdate();
  try { probe = { busy: false, res: await store.api.ws("admin/search_test"), error: "" }; }
  catch (e: any) { probe = { busy: false, res: null, error: e.message || String(e) }; }
  h.requestUpdate();
}

function probeView(h: WebsearchHost) {
  if (probe.busy) return html`<span class="hint">${t("Testet …")}</span>`;
  if (probe.error) return html`<span class="chip err">${probe.error}</span>`;
  const r = probe.res;
  if (!r) return nothing;
  if (r.error) return html`<span class="chip err" style="white-space:normal;height:auto;line-height:1.4">${r.error}</span>`;
  return html`<div class="row" style="gap:6px;flex-wrap:wrap">${(r.engines || []).map((e: any) => {
    const s = probeStatus(e.status);
    return html`<span class="chip ${s.kind}" title=${e.status}><b>${e.engine}</b> · ${s.text}</span>`;
  })}</div>`;
}

export function websuche(h: WebsearchHost) {
  const s = h.a.search || {};
  const searx = s.provider === "searxng";
  const set = (next: any, now = true) => h.set("search", next, { now });
  const stageSelect = (value: string, change: (v: string) => void) =>
    html`<select @change=${(e: any) => change(e.target.value)}>
      ${STAGES.map(x => html`<option value=${x} ?selected=${value === x}>${stageName(x)} – ${stageHint(x)}</option>`)}</select>`;
  const engineRow = (stage: string) => {
    const list: string[] = s.engines?.[stage] || [];
    const def: string[] = s.engine_defaults?.[stage] || [];
    const changed = !sameEngines(list, def);
    return row(stageName(stage), changed ? t("Geändert gegenüber der Vorgabe: {liste}", { liste: enginesText(def) }) : null,
      html`<div class="row" style="gap:8px;align-items:center;width:100%">
        <input class="code" style="flex:1;min-width:0;width:100%" .value=${enginesText(list)}
          @change=${(e: any) => set(withEngines(s, stage, e.target.value))}>
        ${changed ? html`<button class="btn ghost tiny" style="flex:none" @click=${() => set({ ...s, engines: { ...(s.engines || {}), [stage]: [...def] } })}>${t("Zurücksetzen")}</button>` : nothing}</div>`,
      { stack: true });
  };
  const main = group(t("Websuche"), html`
    ${row(t("Suchdienst"), searx ? t("Eigene SearXNG-Instanz.") : t("DuckDuckGo funktioniert ohne Schlüssel über die einfache HTML-Seite und kann bei vielen Anfragen kurz sperren."),
      html`<select @change=${(e: any) => set({ ...s, provider: e.target.value })}>
        <option value="duckduckgo" ?selected=${!searx}>${t("DuckDuckGo (ohne Schlüssel)")}</option>
        <option value="searxng" ?selected=${searx}>${t("SearXNG (eigene Instanz)")}</option></select>`)}
    ${s.ddg_block ? row(t("DuckDuckGo hat blockiert"), t("In den letzten {h} Stunden {n}-mal, zuletzt vor {m} Minuten (Bot-Schutz, HTTP 202). Die Suche meldet dann einen Fehler. Empfehlung: SearXNG einrichten und hier eintragen.",
      { h: s.ddg_block.stunden, n: s.ddg_block.anzahl, m: s.ddg_block.minuten }), nothing) : nothing}
    ${searx ? html`
      ${row(t("SearXNG-URL"), null, html`<input class="code" .value=${s.searxng_url || ""} @input=${(e: any) => set({ ...s, searxng_url: e.target.value }, false)}>`)}
      ${row(t("Standard-Recherche"), t("Mit dieser Tiefe sucht LLMitMir, wenn das Modell keine wählt."),
        stageSelect(s.depth_default, (v) => set(withDefault(s, v))))}
      ${row(t("Höchste Recherche"), t("Das Modell wählt je Suche eine Tiefe bis hierher, bei dünnen Treffern oder auf Wunsch der Person eine höhere. Mehr Tiefe heißt mehr Anbieter, die den Suchtext sehen, mehr Wartezeit und eher Sperren. Höchstens drei gründliche Suchen je Antwort."),
        stageSelect(s.depth_max, (v) => set(withMax(s, v))))}
      ${switchRow(t("Bei Ausfall DuckDuckGo versuchen"), t("Antwortet SearXNG nicht oder sind alle Suchmaschinen gesperrt, geht der Suchtext von der Server-IP an DuckDuckGo. Aus: Die Suche meldet dann nur einen Fehler."),
        s.ddg_fallback !== false, (on) => set({ ...s, ddg_fallback: on }))}
      ${switchRow(t("Ganze Fragen auf Stichwörter kürzen"), t("Schickt das Modell eine Frage mit Fragezeichen, entfernt LLMitMir Frage- und Füllwörter („Wie sind die Öffnungszeiten der Stadtbibliothek?“ → „Öffnungszeiten Stadtbibliothek“). Hilft nur bei Suchmaschinen, die sonst das Fragewort treffen; Yahoo braucht es nicht. Standard aus."),
        s.query_clean === true, (on) => set({ ...s, query_clean: on }))}`
      : nothing}
    ${switchRow(t("Treffer ohne Bezug aussortieren"), t("Treffer, in denen kein Wort der Suche vorkommt, rutschen nach hinten; bleiben genug passende, fallen sie weg. Nie alle."),
      s.relevance !== false, (on) => set({ ...s, relevance: on }))}`,
    { desc: searx ? t("Jeder Suchtext geht von der IP dieses Servers an die Suchmaschinen der gewählten Tiefe; deine Personen und ihre Chats bleiben für die Anbieter unsichtbar.") : undefined });
  if (!searx) return main;
  const engines = group(t("Suchmaschinen je Tiefe"), html`
    ${STAGES.map(engineRow)}
    ${row(t("Websuche testen"), t("Schickt eine Suche (Home Assistant) an alle Suchmaschinen bis zur höchsten Tiefe und zeigt, welche antworten. Gesperrte Suchmaschinen lässt LLMitMir danach eine Weile aus."),
      html`<button class="btn" ?disabled=${probe.busy} @click=${() => { void runProbe(h); }}>${icon("search", 16)} ${t("Testen")}</button>`)}
    ${probe.busy || probe.error || probe.res ? html`<div class="pad">${probeView(h)}</div>` : nothing}`,
    { desc: t("Das sind Startwerte. Welche Suchmaschinen von der IP deines Servers aus nicht sperren, zeigt erst der Test. Eine Suchmaschine, die hier in keiner Liste steht, wird nie gefragt. Namen wie in SearXNG, mit Komma getrennt.") });
  const areaRow = (area: string) => {
    const list: string[] = s.areas?.[area] || [];
    const sug: string[] = s.area_suggest?.[area] || [];
    return row(areaName(area), list.length ? null : t("Aus. Vorschlag: {liste}", { liste: enginesText(sug) }),
      html`<div class="row" style="gap:8px;align-items:center;width:100%">
        <input class="code" style="flex:1;min-width:0;width:100%" .value=${enginesText(list)} placeholder=${t("aus")}
          @change=${(e: any) => set(withArea(s, area, e.target.value))}>
        ${!list.length && sug.length ? html`<button class="btn ghost tiny" style="flex:none" @click=${() => set(withArea(s, area, enginesText(sug)))}>${t("Vorschlag übernehmen")}</button>` : nothing}</div>`,
      { stack: true });
  };
  const areas = group(t("Fachsuchmaschinen"), html`${AREAS.map(areaRow)}`,
    { desc: t("Das Modell kann je Suche einen Bereich wählen; dann fragt LLMitMir diese Suchmaschinen zusätzlich. Leer heißt: Bereich aus. Der Test oben prüft sie mit. Mehr Suchmaschinen heißt: mehr Anbieter sehen den Suchtext.") });
  const health = group(t("Zustand der Suchmaschinen"), html`<div class="pad">${engineHealth(s.engine_health)}</div>`,
    { desc: t("Seit dem letzten Neustart: welche Suchmaschinen antworten, welche gerade gesperrt sind und wie oft sie in 24 Stunden ausfielen. Gesperrte lässt LLMitMir bis zum Ende der Pause aus.") });
  return html`${main}${engines}${areas}${health}`;
}

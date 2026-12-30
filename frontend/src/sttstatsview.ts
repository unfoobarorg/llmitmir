// Admin → Monitoring → Tempo der Spracherkennung: Zahlen aufbereiten (reine Logik, ohne Browser testbar).
// Die Messung selbst steht in custom_components/llmitmir/sttstats.py.
// i18n-ok-file: die Bezeichnungen übersetzt sttmonitor.ts mit t(); die englischen Texte stehen in locales/en.json.

/** Zeilen der Übersicht: Feld aus sttstats.FIELDS, Bezeichnung (Deutsch, über t() übersetzt), Einheit. */
export const STT_ROWS: [string, string, "ms" | "s" | "B"][] = [
  ["total_ms", "Gesamt in Home Assistant", "ms"],
  ["provider_ms", "Beim Anbieter", "ms"],
  ["throttle_ms", "Eigene Drossel", "ms"],
  ["limit_ms", "Warten auf Limit des Anbieters", "ms"],
  ["recv_ms", "Empfang der Aufnahme", "ms"],
  ["enc_ms", "Aufbereiten im Browser", "ms"],
  ["audio_s", "Länge der Aufnahme", "s"],
  ["bytes", "Größe der Aufnahme", "B"],
];

/** Wert lesbar: 850 ms, 2,4 s, 31 KB, 1,2 MB. */
export function fmtValue(v: number | null | undefined, unit: "ms" | "s" | "B", locale = "de"): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "–";
  const n = (x: number, d = 1) => x.toLocaleString(locale, { maximumFractionDigits: d });
  if (unit === "B") return v >= 1e6 ? `${n(v / 1e6)} MB` : `${n(v / 1e3, 0)} KB`;
  const ms = unit === "s" ? v * 1000 : v;
  return ms < 1000 ? `${n(ms, 0)} ms` : `${n(ms / 1000)} s`;
}

export type SttVerdict = "none" | "provider" | "waiting" | "upload" | "mixed";

/** Wo bleibt die Zeit? Aus den Medianen: Anbieter, Wartezeiten von LLMitMir (Drossel, Limit), Upload oder gemischt. */
export function sttVerdict(r: any): SttVerdict {
  const s = r?.stats; const tot = s?.total_ms?.median;
  if (!tot || !s) return "none";
  const part = (k: string) => (s[k]?.median || 0) / tot;
  if ((r.provider_share ?? part("provider_ms")) >= 0.75) return "provider";
  if (part("throttle_ms") + part("limit_ms") >= 0.25) return "waiting";
  if (part("recv_ms") >= 0.25) return "upload";
  return "mixed";
}

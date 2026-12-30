// Gruppen-Policy (KI-Strategie P0.22): Namen, Texte und kleine Regeln für die Admin-Ansicht (policyadmin.ts) und die
// Anzeige bei der Person (policymeine.ts). Ohne DOM, damit es sich testen lässt; gerechnet und geprüft wird im Backend
// (gruppenpolicy.py, policyadmin.py, rechte.py).
import { t } from "./i18n";

export type Feld = "modelle" | "werkzeuggruppen" | "nur_lesen" | "domains" | "max_freigabe_stunden" | "lebensdauer_tage" | "max_modellaufrufe";
export type Policy = {
  modelle: string[] | null; werkzeuggruppen: string[] | null; nur_lesen: string[]; domains: string[] | null;
  max_freigabe_stunden: number | null; lebensdauer_tage: number | null; max_modellaufrufe: number | null;
};
/** Reihenfolge wie FELDER in gruppenpolicy.py. */
export const FELDER: Feld[] = ["modelle", "werkzeuggruppen", "domains", "nur_lesen", "max_freigabe_stunden", "lebensdauer_tage", "max_modellaufrufe"];
export const ZAHLEN: Feld[] = ["max_freigabe_stunden", "lebensdauer_tage", "max_modellaufrufe"];

export type Einheit = { id: string; name: string; ebene: string; ueber: string | null; mitglieder: number; policy: Policy | null };
export type Zuordnung = { standard: string[]; personen: Record<string, string[]>; gruppen: Record<string, string[]> };

export const leer = (): Policy => ({ modelle: null, werkzeuggruppen: null, nur_lesen: [], domains: null,
  max_freigabe_stunden: null, lebensdauer_tage: null, max_modellaufrufe: null });

/** Namen wie NAMEN in policyadmin.py (dort für Meldungen und Rückfragen). */
export function feldName(f: Feld): string {
  switch (f) {
    case "modelle": return t("Erlaubte Modelle");
    case "werkzeuggruppen": return t("Erlaubte Werkzeuggruppen");
    case "nur_lesen": return t("Nur lesen");
    case "domains": return t("Erlaubte Ziel-Domains");
    case "max_freigabe_stunden": return t("Längste Dauerfreigabe");
    case "lebensdauer_tage": return t("Lebensdauer von Chats");
    case "max_modellaufrufe": return t("Modellaufrufe je Chat");
  }
}

export function einheitText(f: Feld): string {
  return f === "max_freigabe_stunden" ? t("Stunden") : f === "lebensdauer_tage" ? t("Tage") : t("Aufrufe");
}

/** Felder mit einer Vorgabe: Eine leere erlaubte Liste ist eine („nichts erlaubt“), leeres „nur lesen“ nicht. */
export function gesetzt(p: Policy): Feld[] {
  return FELDER.filter(f => (f === "nur_lesen" ? p.nur_lesen.length > 0 : p[f] !== null && p[f] !== undefined));
}

/** Eintrag in einer Liste an- oder abwählen; die Reihenfolge der übrigen bleibt. */
export const umschalten = (liste: string[], x: string): string[] => (liste.includes(x) ? liste.filter(y => y !== x) : [...liste, x]);

/** Eingabe einer oder mehrerer Domains: normalisiert, ohne Doppelte. `falsch` nennt Ungültiges (gleiche Regel wie
 *  gruppenpolicy.py: Hostname, optional „*.“ davor; keine Adresse mit https:// oder Pfad). */
export function domainsAus(text: string): { ok: string[]; falsch: string[] } {
  const label = "[a-z0-9]([a-z0-9-]{0,62}[a-z0-9])?";
  const re = new RegExp(`^(\\*\\.)?${label}(\\.${label})*$`);
  const ok: string[] = [], falsch: string[] = [];
  for (const roh of text.split(/[\s,;]+/)) {
    const d = roh.toLowerCase().replace(/\.+$/, "");
    if (!d) continue;
    if (d.length > 253 || !re.test(d)) falsch.push(roh);
    else if (!ok.includes(d)) ok.push(d);
  }
  return { ok, falsch };
}

/** Zahl aus dem Eingabefeld: leer = keine Vorgabe. */
export const zahlAus = (text: string): number | null => (text.trim() === "" ? null : Number(text));

/** Was an einer Policy noch nicht gespeichert werden kann (Zahlen außerhalb der Grenzen), sonst null. */
export function ungueltig(p: Policy | null, grenzen: Record<string, [number, number]>): string | null {
  for (const f of p ? ZAHLEN : []) {
    const v = p![f] as number | null;
    const g = grenzen[f];
    if (v === null || !g) continue;
    if (!Number.isInteger(v) || v < g[0] || v > g[1]) return t("{feld}: ganze Zahl zwischen {a} und {b}", { feld: feldName(f), a: g[0], b: g[1] });
  }
  return null;
}

/** Einheiten in Baumreihenfolge mit Einrücktiefe: oben die ohne übergeordnete Einheit, darunter jeweils die Teams. */
export function baum(einheiten: Einheit[]): { e: Einheit; tiefe: number }[] {
  const out: { e: Einheit; tiefe: number }[] = [];
  const da = new Set<string>();
  const geh = (ueber: string | null, tiefe: number) => {
    for (const e of einheiten) {
      if (e.ueber !== ueber || da.has(e.id)) continue;
      da.add(e.id); out.push({ e, tiefe }); geh(e.id, tiefe + 1);
    }
  };
  geh(null, 0);
  return out;
}

/** Zuordnung der Rechte-Rollen mit einer Rolle mehr oder weniger. `wo`: standard, person:<id> oder einheit:<id>. */
export function rolleUmschalten(z: Zuordnung, wo: string, rolle: string): Zuordnung {
  if (wo === "standard") return { ...z, standard: umschalten(z.standard, rolle) };
  const i = wo.indexOf(":");
  const k = wo.slice(0, i) === "person" ? "personen" : "gruppen";
  const id = wo.slice(i + 1);
  const { [id]: alt, ...rest } = z[k];
  const neu = umschalten(alt || [], rolle);
  return { ...z, [k]: neu.length ? { ...z[k], [id]: neu } : rest };
}

/** Rollen für Einheiten, die es nicht mehr gibt. Der Server nimmt eine Zuordnung mit ihnen nicht an. */
export const verwaisteRollen = (z: Zuordnung, einheiten: Einheit[]): string[] =>
  Object.keys(z.gruppen).filter(id => !einheiten.some(e => e.id === id));

export const ohneVerwaiste = (z: Zuordnung, einheiten: Einheit[]): Zuordnung => {
  const weg = verwaisteRollen(z, einheiten);
  return { ...z, gruppen: Object.fromEntries(Object.entries(z.gruppen).filter(([id]) => !weg.includes(id))) };
};

/** Die einzelnen Punkte einer Rückfrage vom Server („Bitte bestätigen: a; b“, configrev.NeedsConfirm). */
export const punkte = (msg: string): string[] => (msg || "").replace(/^Bitte bestätigen: /, "").split("; ").filter(Boolean);

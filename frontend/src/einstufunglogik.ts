// Gemeinsame Liste zum Einstufen mehrerer Modelle (KI-Strategie E3): Regeln ohne Browser, getestet in
// frontend/test/einstufunglogik.test.ts. Entschieden wird auf dem Server (modellfreigabe.py, modellzulassung.py).

export type Vorschlag = { klasse: "lokal" | "extern"; herkunft: string; hosting: string; zugelassen: boolean };
/** Was die Liste von einer Zeile der Zulassungsansicht braucht (modellzulassung.ts, Zeile). */
export type Quelle = {
  key: string; name: string; angeboten: boolean; anbieter_extern: boolean; eingetragen: boolean; freigegeben: boolean;
  klasse: string | null; herkunft: string; hosting: string; vorschlag: Vorschlag;
};
export type Eintrag = Vorschlag & { key: string; name: string; anbieter_extern: boolean };
export type Nutzlast = Vorschlag & { modell: string };

/** Zeilen der Liste mit den Vorschlägen des Servers. Nur Modelle, die gerade angeboten werden. */
export function vorbelegen(zeilen: Quelle[]): Eintrag[] {
  return zeilen.filter(z => z.angeboten).map(z => ({ key: z.key, name: z.name, anbieter_extern: z.anbieter_extern, ...z.vorschlag }));
}

/** Gibt es noch etwas zu entscheiden? Nur dann lohnt sich die Liste vor dem Einschalten. */
export const zuEntscheiden = (zeilen: Quelle[]): Quelle[] => zeilen.filter(z => z.angeboten && !z.freigegeben);

/** Eine Änderung auf alle markierten Zeilen anwenden. Was der Anbieter als extern meldet, wird dabei nie lokal. */
export function anwenden(liste: Eintrag[], markiert: Set<string>, patch: Partial<Vorschlag>): Eintrag[] {
  return liste.map(e => {
    if (!markiert.has(e.key)) return e;
    if (patch.klasse === "lokal" && e.anbieter_extern) return { ...e, ...patch, klasse: "extern" as const };
    return { ...e, ...patch };
  });
}

/** Pflichtangaben, die einer freizugebenden Zeile fehlen (gleiche Regel wie modellzulassung.setzen). */
export function fehlt(e: Eintrag): ("herkunft" | "hosting")[] {
  if (!e.zugelassen) return [];
  return (["herkunft", "hosting"] as const).filter(f => !e[f].trim());
}

/** Was an den Server geht: nur Zeilen, die vom gespeicherten Stand abweichen. */
export function nutzlast(liste: Eintrag[], zeilen: Quelle[]): Nutzlast[] {
  const alt = new Map(zeilen.map(z => [z.key, z]));
  return liste.filter(e => {
    const z = alt.get(e.key);
    return !z?.eingetragen || z.klasse !== e.klasse || z.freigegeben !== e.zugelassen || z.herkunft !== e.herkunft.trim() || z.hosting !== e.hosting.trim();
  }).map(e => ({ modell: e.key, klasse: e.klasse, zugelassen: e.zugelassen, herkunft: e.herkunft.trim(), hosting: e.hosting.trim() }));
}

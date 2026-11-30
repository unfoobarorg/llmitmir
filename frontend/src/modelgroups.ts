// Modellgruppen (Server: modelgroups.py): Der Admin ordnet alle Modelle in benannte Gruppen; das Modellmenü im Chat
// zeigt oben das aktive Modell und darunter die Gruppen. Hier nur reine Funktionen, damit sie ohne Browser testbar sind.
// Gruppen ändern keine Rechte: Freigaben bleiben je Person und Modell (model_access), Limits und Notfall bleiben, wie sie sind.

export type Group = { id: string; name: string; hint?: string; collapsed?: boolean };
export type Groups = { groups: Group[]; assign: Record<string, string> };
export type Section = { id: string | null; name: string; hint: string; collapsed: boolean; models: any[] };

/** Reihenfolge in einer Gruppe: günstigste zuerst, dann die für die Aufgabe am besten geeigneten. */
export function byFit(role: string) {
  return (a: any, b: any) => (a.blended || 0) - (b.blended || 0) || (b.quality?.[role] || 0) - (a.quality?.[role] || 0);
}

/** Modellmenü im Chat: das aktive Modell oben (nicht noch einmal in seiner Gruppe), darunter die Gruppen in der
 *  Reihenfolge des Admins, leere Gruppen fallen weg. Modelle ohne (bekannte) Gruppe stehen zuletzt unter „Weitere“. */
export function menuSections(models: any[], groups: Group[] | undefined, activeId: string, role: string, other: string):
  { active: any | null; sections: Section[] } {
  const active = models.find(m => m.id === activeId) || null;
  const rest = models.filter(m => m.id !== activeId).sort(byFit(role));
  const gs = groups || [];
  const known = new Set(gs.map(g => g.id));
  const sections: Section[] = gs.map(g => ({ id: g.id, name: g.name, hint: g.hint || "", collapsed: !!g.collapsed,
    models: rest.filter(m => m.group === g.id) })).filter(s => s.models.length);
  const loose = rest.filter(m => !m.group || !known.has(m.group));
  if (loose.length) sections.push({ id: null, name: other, hint: "", collapsed: false, models: loose });
  return { active, sections };
}

/** Alle gerade angebotenen Modelle für den Admin: die des Hauptanbieters (ohne „nicht mehr angeboten“) und die der
 *  eingeschalteten externen Anbieter – je Modell der Schlüssel aus model_access. */
export function catalog(known: any[], ext: any[], live: Record<string, any> = {}): any[] {
  const main = (known || []).filter(m => !m.gone).map(m => ({ ...m, ...(live[m.id] || {}), key: m.id, name: m.name || m.id,
    external: !!m.external, billed: false, blended: 0 }));
  const paid = (ext || []).map(m => ({ ...m, key: m.key, name: m.name || m.key, external: true, billed: true }));
  return [...main, ...paid];
}

export function groupOf(mg: Groups | undefined, key: string): string | null {
  const gid = mg?.assign?.[key];
  return gid && (mg?.groups || []).some(g => g.id === gid) ? gid : null;
}

/** Für die Admin-Seite: „Nicht zugeordnet“ und die Gruppen mit ihren Modellen (in der Gruppe nach Preis und Eignung). */
export function adminView(mg: Groups | undefined, cat: any[]): { unassigned: any[]; groups: { group: Group; models: any[] }[] } {
  const sorted = [...cat].sort(byFit("chat"));
  return {
    unassigned: sorted.filter(m => !groupOf(mg, m.key)),
    groups: (mg?.groups || []).map(g => ({ group: g, models: sorted.filter(m => groupOf(mg, m.key) === g.id) })),
  };
}

export function newGroupId(): string { return "g" + Math.random().toString(16).slice(2, 10); }

export function addGroup(mg: Groups, name: string, id = newGroupId()): Groups {
  return { ...mg, groups: [...mg.groups, { id, name, hint: "", collapsed: false }] };
}

export function patchGroup(mg: Groups, id: string, patch: Partial<Group>): Groups {
  return { ...mg, groups: mg.groups.map(g => (g.id === id ? { ...g, ...patch } : g)) };
}

/** Gruppe löschen: ihre Modelle wandern nach „Nicht zugeordnet“. */
export function removeGroup(mg: Groups, id: string): Groups {
  return { groups: mg.groups.filter(g => g.id !== id),
    assign: Object.fromEntries(Object.entries(mg.assign || {}).filter(([, gid]) => gid !== id)) };
}

/** Gruppe i an Stelle j schieben. */
export function moveGroup(mg: Groups, i: number, j: number): Groups {
  const gs = [...mg.groups];
  if (i === j || i < 0 || j < 0 || i >= gs.length || j >= gs.length) return mg;
  const [g] = gs.splice(i, 1); gs.splice(j, 0, g);
  return { ...mg, groups: gs };
}

/** Modell in eine Gruppe verschieben (null = „Nicht zugeordnet“). */
export function moveModel(mg: Groups, key: string, gid: string | null): Groups {
  const assign = { ...(mg.assign || {}) };
  if (gid) assign[key] = gid; else delete assign[key];
  return { ...mg, assign };
}

/** Darf eine Person das Modell nutzen? Externe nur, wer gelistet ist; die des Hauptanbieters alle, außer es gibt eine Liste. */
export function allowed(access: Record<string, string[]>, key: string, uid: string, external: boolean): boolean {
  const acc = access?.[key];
  return external ? !!acc && acc.includes(uid) : !acc || acc.includes(uid);
}

/** Freigabe einer Person für ein Modell setzen. Bei Modellen des Hauptanbieters ohne Liste (= alle) entsteht beim
 *  Entziehen eine Liste mit allen anderen Personen. */
export function setAccess(access: Record<string, string[]>, key: string, uid: string, on: boolean, external: boolean,
  everyone: string[]): Record<string, string[]> {
  if (allowed(access, key, uid, external) === on) return access;
  const cur = new Set<string>(access?.[key] || (external ? [] : everyone));
  if (on) cur.add(uid); else cur.delete(uid);
  return { ...(access || {}), [key]: [...cur] };
}

/** Freigabe für alle Modelle einer Gruppe auf einmal – nur eine Abkürzung: gespeichert wird je Person und Modell. */
export function groupAccess(access: Record<string, string[]>, models: { key: string; external: boolean }[], uid: string,
  on: boolean, everyone: string[]): Record<string, string[]> {
  return models.reduce((acc, m) => setAccess(acc, m.key, uid, on, m.external, everyone), access || {});
}

/** Wie viele Modelle einer Gruppe eine Person nutzen darf: "all", "some" oder "none". */
export function accessState(access: Record<string, string[]>, models: { key: string; external: boolean }[], uid: string): "all" | "some" | "none" {
  const n = models.filter(m => allowed(access, m.key, uid, m.external)).length;
  return !models.length || n === 0 ? "none" : n === models.length ? "all" : "some";
}

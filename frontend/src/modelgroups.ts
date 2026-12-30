// Modellgruppen (Server: modelgroups.py): Der Admin ordnet alle Modelle in benannte Gruppen; das Modellmenü im Chat
// zeigt oben das aktive Modell und darunter die Gruppen. Hier nur reine Funktionen, damit sie ohne Browser testbar sind.
// Gruppen ändern keine Rechte: Freigaben bleiben je Person und Modell (model_access), Limits und Notfall bleiben, wie sie sind.

export type Group = { id: string; name: string; hint?: string; collapsed?: boolean };
/** `order`: vom Admin gezogene Reihenfolge der Modelle (Schlüssel). Wer nicht darin steht, kommt dahinter nach Preis und Eignung. */
export type Groups = { groups: Group[]; assign: Record<string, string>; order?: string[] };
export type Section = { id: string | null; name: string; hint: string; collapsed: boolean; models: any[] };

/** Reihenfolge in einer Gruppe: günstigste zuerst, dann die für die Aufgabe am besten geeigneten. */
export function byFit(role: string) {
  return (a: any, b: any) => (a.blended || 0) - (b.blended || 0) || (b.quality?.[role] || 0) - (a.quality?.[role] || 0);
}

/** Erst die Reihenfolge des Admins (`rank` = Platz, fehlt = nicht gezogen), dann Preis und Eignung. */
export function byRank(rank: (m: any) => number | null | undefined, role: string) {
  const fit = byFit(role);
  return (a: any, b: any) => {
    const ra = rank(a), rb = rank(b);
    if (ra != null || rb != null) return ra == null ? 1 : rb == null ? -1 : ra - rb;
    return fit(a, b);
  };
}

/** Modellmenü im Chat: das aktive Modell oben (nicht noch einmal in seiner Gruppe), darunter die Gruppen in der
 *  Reihenfolge des Admins, leere Gruppen fallen weg. Modelle ohne (bekannte) Gruppe stehen zuletzt unter „Weitere“. */
export function menuSections(models: any[], groups: Group[] | undefined, activeId: string, role: string, other: string):
  { active: any | null; sections: Section[] } {
  const active = models.find(m => m.id === activeId) || null;
  const rest = models.filter(m => m.id !== activeId).sort(byRank(m => m.rank, role));
  const gs = groups || [];
  const known = new Set(gs.map(g => g.id));
  const sections: Section[] = gs.map(g => ({ id: g.id, name: g.name, hint: g.hint || "", collapsed: !!g.collapsed,
    models: rest.filter(m => m.group === g.id) })).filter(s => s.models.length);
  const loose = rest.filter(m => !m.group || !known.has(m.group));
  if (loose.length) sections.push({ id: null, name: other, hint: "", collapsed: false, models: loose });
  return { active, sections };
}

/** Gilt ein Modell des Hauptanbieters als extern? Wie Manager.is_external: „unklar“ zählt wie „extern“. */
export const isExternal = (m: any, klassen: Record<string, string> = {}): boolean => !!m.external || (klassen[m.id] || "lokal") !== "lokal";

/** Alle gerade angebotenen Modelle für den Admin: die des Hauptanbieters (ohne „nicht mehr angeboten“) und die der
 *  eingeschalteten externen Anbieter – je Modell der Schlüssel aus model_access. `external` folgt der wirksamen Klasse
 *  (`klassen`, admin/get model_klassen) und damit der Freigabe auf dem Server; `forwarded` ist die Angabe des Anbieters. */
export function catalog(known: any[], ext: any[], live: Record<string, any> = {}, klassen: Record<string, string> = {}): any[] {
  const main = (known || []).filter(m => !m.gone).map(m => ({ ...m, ...(live[m.id] || {}), key: m.id, name: m.name || m.id,
    external: isExternal(m, klassen), forwarded: !!m.external, klasse: klassen[m.id], billed: false, blended: 0 }));
  const paid = (ext || []).map(m => ({ ...m, key: m.key, name: m.name || m.key, external: true, billed: true }));
  return [...main, ...paid];
}

export function groupOf(mg: Groups | undefined, key: string): string | null {
  const gid = mg?.assign?.[key];
  return gid && (mg?.groups || []).some(g => g.id === gid) ? gid : null;
}

/** Für die Admin-Seite: „Nicht zugeordnet“ und die Gruppen mit ihren Modellen (in der Reihenfolge des Admins, sonst nach
 *  Preis und Eignung). */
export function adminView(mg: Groups | undefined, cat: any[]): { unassigned: any[]; groups: { group: Group; models: any[] }[] } {
  const pos = new Map((mg?.order || []).map((k, i) => [k, i]));
  const sorted = [...cat].sort(byRank(m => pos.get(m.key), "chat"));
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
  return { ...mg, groups: mg.groups.filter(g => g.id !== id),
    assign: Object.fromEntries(Object.entries(mg.assign || {}).filter(([, gid]) => gid !== id)) };
}

/** Gruppe i an Stelle j schieben. */
export function moveGroup(mg: Groups, i: number, j: number): Groups {
  const gs = [...mg.groups];
  if (i === j || i < 0 || j < 0 || i >= gs.length || j >= gs.length) return mg;
  const [g] = gs.splice(i, 1); gs.splice(j, 0, g);
  return { ...mg, groups: gs };
}

/** Modell per Ziehen an eine Stelle legen: in Gruppe `gid` (null = „Nicht zugeordnet“) vor `before` (null = ans Ende).
 *  Die Reihenfolge wird danach vollständig gespeichert, wie die Admin-Seite sie gerade zeigt. */
export function placeModel(mg: Groups, cat: any[], key: string, gid: string | null, before: string | null): Groups {
  if (key === before) return mg;
  const v = adminView(mg, cat);
  const lists: { id: string | null; keys: string[] }[] = [{ id: null, keys: v.unassigned.map(m => m.key) },
    ...v.groups.map(x => ({ id: x.group.id, keys: x.models.map(m => m.key) }))];
  for (const l of lists) l.keys = l.keys.filter(k => k !== key);
  const target = lists.find(l => l.id === gid);
  if (!target) return mg;
  const at = before ? target.keys.indexOf(before) : -1;
  if (at >= 0) target.keys.splice(at, 0, key); else target.keys.push(key);
  const moved = moveModel(mg, key, gid);
  return { ...moved, order: lists.flatMap(l => l.keys) };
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

/** Oberster Abschnitt im Modellmenü: die meistgenutzten Modelle der Person (`top` vom Server, meistgenutztes zuerst),
 *  höchstens `n`, nur solche, die sie gerade wählen kann. Fehlen welche (neue Person), füllen `fill` (aktives Modell,
 *  Standard, Empfehlung) auf. */
export function favorites(models: any[], top: string[] | undefined, fill: (string | undefined | null)[], n = 4,
  usable: (m: any) => boolean = () => true): any[] {
  const byId = new Map(models.map(m => [m.id, m]));
  const out: any[] = [];
  for (const id of [...(top || []), ...fill]) {
    const m = id ? byId.get(id) : null;
    if (m && usable(m) && !out.includes(m)) out.push(m);
    if (out.length >= n) break;
  }
  return out;
}

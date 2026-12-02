// Skills und Konnektor-Verbindungen sind frei zugeordnet (n:n, ADR-0021): reine Logik ohne Oberfläche
// (frontend/test/skilllinks.test.ts). Die Zuordnung ist die Zugangsliste des Skills: Steht die Id einer Verbindung
// (Zugang mit connector_id) darin, gehört der Skill zu ihr. Das Bauteil dazu steht in skilllinks.ts.

type Skill = { id: string; name?: string; credentials?: string[] };
type Cred = { id: string; connector_id?: string };

const byName = (a: Skill, b: Skill) => String(a.name || "").localeCompare(String(b.name || ""), undefined, { sensitivity: "base" });

/** Skills, die zu der Verbindung gehören (nach Name sortiert). */
export const skillsOf = (skills: Skill[], credId: string): Skill[] => skills.filter(s => (s.credentials || []).includes(credId)).sort(byName);

/** Skills, die der Verbindung noch nicht zugeordnet sind (zum Auswählen). */
export const linkable = (skills: Skill[], credId: string): Skill[] => skills.filter(s => !(s.credentials || []).includes(credId)).sort(byName);

/** Die Verbindungen (Zugänge eines Konnektors), zu denen ein Skill gehört. */
export const connectionsOf = (skill: Skill, creds: Cred[]): Cred[] =>
  (skill.credentials || []).map(id => creds.find(c => c.id === id)).filter((c): c is Cred => !!c && !!c.connector_id);

/** Hat der Skill Verbindungen, von denen keine mehr nutzbar ist (Konnektor aus oder gelöscht)? Dann sieht ihn kein Modell. */
export function blockedSkill(skill: Skill, creds: Cred[], connectorIds: string[]): boolean {
  const conns = connectionsOf(skill, creds);
  return conns.length > 0 && !conns.some(c => connectorIds.includes(c.connector_id as string));
}

/** Neuer Satz mit umgeschalteter Id (der alte bleibt unverändert, damit Lit die Änderung bemerkt). */
export function flipped(set: ReadonlySet<string>, id: string): Set<string> {
  const next = new Set(set);
  if (!next.delete(id)) next.add(id);
  return next;
}

/** Die Neu-Anlegen-Adresse eines Skills, der gleich dieser Verbindung zugeordnet ist. */
export const newSkillPath = (credId: string) => `/skill/new/connector/${credId}`;

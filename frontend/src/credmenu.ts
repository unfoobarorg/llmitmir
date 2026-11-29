// Menü ⋯ der Zugangsliste: wer einen Zugang benutzt (für die Rückfrage beim Löschen) und was beim Umbenennen gilt.
// Ohne Browser testbar (frontend/test/credmenu.test.ts).

export interface CredUsers { skills: string[]; projects: string[]; tasks: string[]; }

type Named = { name?: string; credentials?: string[]; cred_allow?: string[] };

/** Skills, Projekte und Aufgaben, die den Zugang (Id) verwenden. Aufgaben erlauben ihn über `cred_allow`. */
export function credUsers(id: string, skills: Named[] = [], projects: Named[] = [], tasks: Named[] = []): CredUsers {
  const names = (xs: Named[], key: "credentials" | "cred_allow") => xs.filter(x => (x[key] || []).includes(id)).map(x => x.name || "?");
  return { skills: names(skills, "credentials"), projects: names(projects, "credentials"), tasks: names(tasks, "cred_allow") };
}

export const userCount = (u: CredUsers) => u.skills.length + u.projects.length + u.tasks.length;

/** „Skills: A, B · Projekte: C · Aufgaben: D“ – nur die Gruppen, die es gibt. */
export function userLine(u: CredUsers, labels: { skills: string; projects: string; tasks: string }): string {
  return ([["skills", u.skills], ["projects", u.projects], ["tasks", u.tasks]] as const)
    .filter(([, names]) => names.length)
    .map(([k, names]) => `${labels[k]}: ${names.join(", ")}`).join(" · ");
}

/** Neuer Name nach dem Eintippen: leer oder unverändert heißt „nichts tun“ (null). */
export function nextName(old: string, input: string): string | null {
  const v = input.trim();
  return !v || v === old ? null : v;
}

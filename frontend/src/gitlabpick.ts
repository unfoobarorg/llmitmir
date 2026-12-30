// GitLab-Projekte eines Zugangs auswählen: Anbindung des allgemeinen Auswahl-Dialogs (pickdialog.ts) an die WS-Befehle
// gitlab/projects (Seiten, Suche) und gitlab/projects_save. Nur ausgewählte Projekte sind für das Modell freigegeben;
// nichts gewählt heißt alle Projekte des Tokens (wie vor dieser Funktion).
import { store } from "./api";
import { t } from "./i18n";
import { projectToItem, itemToProject } from "./gitlablogic";
import { openPickDialog } from "./pickdialog";

export async function openGitlabProjects(cred: any, owner: unknown = null): Promise<boolean> {
  const saved = await openPickDialog({
    title: t("Projekte für {name}", { name: cred?.name || "GitLab" }),
    owner,
    selected: (cred?.projects || []).map(projectToItem),
    load: async (page, q) => {
      const r = await store.api.ws("gitlab/projects", { credential_id: cred.id, page, search: q });
      return { items: (r.items || []).map(projectToItem), next: r.next ?? null };
    },
    save: async items => { await store.api.ws("gitlab/projects_save", { credential_id: cred.id, projects: items.map(itemToProject) }); },
    hint: t("Nichts gewählt: LLMitMir darf alle Projekte deines Tokens nutzen."),
    emptyText: t("Dein Token hat keine Projekte, in denen er Mitglied ist."),
    emptySearchText: t("Kein Projekt gefunden."),
    searchPlaceholder: t("Projekt suchen …"),
  });
  if (saved) { await store.load(); store.notify(t("Gespeichert")); }
  return saved;
}

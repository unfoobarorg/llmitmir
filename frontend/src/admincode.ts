// Admin → Code (LLMitMir Code, ADR-0016): Grenze je Datei und je Person Code bzw. GitLab/Nextcloud aus.
// Eigenes Modul, damit der Bereich später unverändert in ein Popup umziehen kann; gespeichert wird im Auto-Save-Muster
// des Admins (admin.ts: `set("code", …)` → admin/save, Bereich „code“).
import { html } from "lit";
import { t } from "./i18n";
import { group, row, toggle } from "./setui";
import { toggleCode, type CodeConfig } from "./codemode";

const labeled = (label: string, ctl: unknown) =>
  html`<span style="display:inline-flex;gap:6px;align-items:center;font-size:13px">${label}${ctl}</span>`;

export function adminCode(cfg: CodeConfig | undefined, people: any[], set: (v: CodeConfig) => void) {
  const c: CodeConfig = { max_file_mb: cfg?.max_file_mb ?? 50, users: cfg?.users || {} };
  const on = (uid: string, what: string) => what === "code" ? !c.users[uid]?.off : !(c.users[uid]?.arts_off || []).includes(what);
  return html`
    ${group(t("Dateien"), html`
      ${row(t("Größte Datei in einem Ordner (MB)"), t("Gilt für GitLab- und Nextcloud-Ordner. Große Dateien wie Videos machen ein Git-Repo dauerhaft groß; GitLab nimmt höchstens 300 MB je Anfrage an. 0 = keine Grenze."),
        html`<input class="short" type="number" min="0" max="300" step="1" .value=${String(c.max_file_mb)}
          @input=${(e: any) => set({ ...c, max_file_mb: Number(e.target.value) })}>`)}`)}
    ${group(t("Wer Code nutzen darf"), html`
      ${people.map((u: any) => row(u.name, on(u.id, "code") ? t("GitLab und Nextcloud lassen sich einzeln sperren.") : t("Code ist für diese Person aus – sie sieht nur Chats."),
        html`<span style="display:inline-flex;gap:14px;flex-wrap:wrap;align-items:center">
          ${labeled(t("Code"), toggle(on(u.id, "code"), (v) => set(toggleCode(c, u.id, "code", v)), { label: t("Code") }))}
          ${labeled(t("GitLab"), toggle(on(u.id, "gitlab"), (v) => set(toggleCode(c, u.id, "gitlab", v)), { label: t("GitLab"), disabled: !on(u.id, "code") }))}
          ${labeled(t("Nextcloud"), toggle(on(u.id, "nextcloud"), (v) => set(toggleCode(c, u.id, "nextcloud", v)), { label: t("Nextcloud"), disabled: !on(u.id, "code") }))}</span>`))}`,
      { desc: t("Code gibt es nur in der Expertenansicht. Der Arbeitsbereich bleibt immer erlaubt.") })}`;
}

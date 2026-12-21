// Einführung beim ersten Öffnen von Code und die Ortszeile über dem Eingabefeld (LLMitMir Code) – reine Logik, ohne
// Browser getestet. Die Ansicht steht in codeintroview.ts, die Ortszeile auf der Startseite (pages.ts).
//
// „Gesehen“ gilt je Person und Gerät (Browser-Speicher, Schlüssel mit der Person) – wie der Schalter Chat | Code.
// Wer schon Code-Sessions hat, kennt Code: Dann erscheint die Einführung nicht von selbst, bleibt aber aufrufbar.

type Store = Pick<Storage, "getItem" | "setItem" | "removeItem">;

const KEY = "lm.code.einfuehrung";
const key = (user: string) => `${KEY}:${user || "-"}`;
const local = (): Store | null => { try { return globalThis.localStorage ?? null; } catch { return null; } };

export function introSeen(user = "", s: Store | null = local()): boolean {
  try { return s?.getItem(key(user)) === "1"; } catch { return false; }
}

export function setIntroSeen(user = "", seen = true, s: Store | null = local()): void {
  try { if (seen) s?.setItem(key(user), "1"); else s?.removeItem(key(user)); } catch { /* privates Fenster: gilt bis zum Neuladen */ }
}

/** Von selbst zeigen? Nur, wenn noch nicht gesehen und noch keine Code-Session da ist. */
export const needsIntro = (seen: boolean, codeSessions: number) => !seen && codeSessions === 0;

export type IntroStep = "was" | "ort" | "gitlab";

/** Stand von GitLab aus code/options: eingerichtet, fehlt noch oder vom Admin gesperrt. */
export function gitlabState(arten: any[] | undefined): "da" | "fehlt" | "gesperrt" {
  const g = (arten || []).find((a: any) => a.art === "gitlab");
  if (!g || g.gesperrt) return "gesperrt";
  return g.ok ? "da" : "fehlt";
}

/** Schritte der Einführung. Ist GitLab gesperrt, entfällt der letzte Schritt (es gäbe nichts zu tun). */
export function introSteps(arten: any[] | undefined): IntroStep[] {
  return gitlabState(arten) === "gesperrt" ? ["was", "ort"] : ["was", "ort", "gitlab"];
}

export type Place = { art: "arbeitsbereich" | "gitlab" | "nextcloud"; name: string; path: string; branch: string };

/** Ortszeile: was, wo, welcher Branch. `credName` ist der Name des Zugangs (Nextcloud). */
export function placeOf(env: any, credName = ""): Place {
  const art = env?.art;
  const path = `/${String(env?.ordner || "").replace(/^\/+/, "")}`;
  if (art === "gitlab") return { art, name: String(env.projekt || credName || "GitLab"), path, branch: String(env.branch || "") };
  if (art === "nextcloud") return { art, name: credName || "Nextcloud", path, branch: "" };
  return { art: "arbeitsbereich", name: "", path: "", branch: "" };
}

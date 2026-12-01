// Texte der Zugangskarte „Darf ich mit ‚Zugang‘: {Art}?“ (policy.category) – ohne Browser, getestet in
// test/credcard.test.ts. Beide Knöpfe gelten für den Chat (bzw. die Code-Session) samt Unterchats; der Unterschied
// ist nur, ob diese eine Art der Nutzung oder alles mit dem Zugang erlaubt wird (Fix-Runde 5, Nutzer 01.12.2026).
import { t } from "./i18n";

/** Ein Name in den Anführungszeichen der Oberflächensprache: Deutsch „…“, Englisch “…”. */
export const quoted = (name: string) => t("„{name}“", { name });
/** Mehrere Namen, jeder in Anführungszeichen, mit Komma getrennt. */
export const quotedList = (names: string[]) => names.map(quoted).join(", ");

export function credCardTexts(o: { cred: string; what: string; code: boolean }) {
  const name = quoted(o.cred);
  return {
    title: t("Darf ich mit {name}: {what}?", { name, what: o.what }),
    onlyThis: t("Nur „{what}“ erlauben", { what: o.what }),
    all: t("Alles mit {name} erlauben", { name }),
    hint: o.code ? t("Gilt für diese Code-Session und ihre Unterchats. Schreibende Aktionen fragen weiter einzeln.")
      : t("Gilt für diesen Chat und seine Unterchats. Schreibende Aktionen fragen weiter einzeln."),
  };
}

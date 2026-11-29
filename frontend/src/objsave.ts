// Auto-Save für Seiten, die ein ganzes Objekt bearbeiten (Projekt, Aufgabe, Skill, Zugang): Jede Änderung speichert
// das Objekt mit der Version, die die Seite kennt (Feld „rev“). Neu angelegt wird weiter ausdrücklich („Anlegen“) –
// erst ein Objekt mit Kennung speichert automatisch. Die Logik steht in objsavecore.ts (ohne Browser testbar), hier
// nur Rückfrage, Leiste (undobar.ts) und Nachladen.
import { t } from "./i18n";
import { store } from "./api";
import { confirmDialog } from "./ui";
import { showSaveState } from "./undobar";
import { inSecretField } from "./secretfield";
import { ObjectSaverCore, type ObjectSaverOpts } from "./objsavecore";

export type { ObjectSaverOpts } from "./objsavecore";

export class ObjectSaver extends ObjectSaverCore {
  constructor(host: HTMLElement & { renderRoot: any }, o: ObjectSaverOpts) {
    super(host, o, {
      confirm: (text) => confirmDialog(text, t("Bestätigen")),
      notify: (msg) => store.notify(msg),
      onState: (st, sv) => showSaveState(st, sv),
      afterSave: () => { void store.load(); },
      isSecret: inSecretField,
    });
  }
}

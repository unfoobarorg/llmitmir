// Auto-Save für Seiten, die ein ganzes Objekt bearbeiten (Projekt, Aufgabe, Skill, Zugang): Jede Änderung speichert
// das Objekt mit der Version, die die Seite kennt (Feld „rev“). Neu angelegt wird weiter ausdrücklich („Anlegen“) –
// erst ein Objekt mit Kennung speichert automatisch. Siehe autosave.ts (Logik) und undobar.ts (Leiste).
import { t } from "./i18n";
import { store } from "./api";
import { confirmDialog } from "./ui";
import { AutoSave, confirmText, focusInfo } from "./autosave";
import { showSaveState } from "./undobar";
import { inSecretField } from "./secretfield";

export type ObjectSaverOpts = {
  /** Aktueller Stand der Seite. */
  get: () => any;
  /** Stand der Seite setzen (neu zeichnen). */
  put: (d: any) => void;
  /** Speichern; gibt das gespeicherte Objekt zurück (mit neuer „rev“). */
  save: (d: any, o: { base: number; confirmed?: boolean }) => Promise<any>;
  /** Nach einem Konflikt: vom Server neu laden. */
  reload: () => void;
  label: () => string;
  /** Nur zusammen gültig (Zeitplan, Zugang …): Fehlertext oder null. */
  validate?: (d: any) => string | null;
};

export class ObjectSaver {
  readonly saver: AutoSave;
  private leave = () => { void this.saver.flush(); };

  constructor(private host: HTMLElement & { renderRoot: any }, private o: ObjectSaverOpts) {
    this.saver = new AutoSave({
      save: async (_k, d, opts) => {
        const cur = this.o.get() || {};
        const r = await this.o.save({ ...d, rev: cur.rev }, { base: cur.rev || 0, ...(opts.confirmed ? { confirmed: true } : {}) });
        // vom Server nur die neue Version übernehmen – was inzwischen getippt wurde, bleibt stehen
        this.o.put({ ...this.o.get(), rev: r?.rev ?? cur.rev });
        void store.load();
      },
      apply: (_k, d) => this.o.put({ ...d, rev: this.o.get()?.rev }),
      confirm: (text) => confirmDialog(confirmText(text), t("Bestätigen")),
      conflict: (_k, msg) => { store.notify(msg); this.o.reload(); },
      onState: (st, sv) => showSaveState(st, sv),
      label: () => this.o.label(),
      validate: this.o.validate ? (_k, d) => this.o.validate!(d) : undefined,
    });
    host.addEventListener("focusout", this.leave);
    window.addEventListener("pagehide", this.leave);
  }

  /** Ein Feld ändern und speichern. `now`: ohne Tipp-Pause (z. B. „Übernehmen“ eines Passworts). */
  set(k: string, v: any, now = false) { this.change({ ...this.o.get(), [k]: v }, now); }

  /** Mehrere Felder auf einmal (der neue Stand des Objekts). */
  change(next: any, now = false) {
    const prev = this.o.get();
    this.o.put(next);
    const f = focusInfo(this.host.renderRoot as ShadowRoot);
    const typing = !now && f.typing && !inSecretField(f.el);
    this.saver.change("obj", next, prev, { field: f.field, typing, el: now ? null : f.el });
  }

  flush() { return this.saver.flush(); }

  /** Vor dem Wechsel auf ein anderes Objekt: Ausstehendes speichern, Rückgängig verwerfen. */
  async switching() { await this.saver.flush(); this.saver.clear(); }

  /** Seite verlassen. */
  dispose() {
    this.host.removeEventListener("focusout", this.leave);
    window.removeEventListener("pagehide", this.leave);
    void this.saver.flush().then(() => this.saver.dispose());
  }
}

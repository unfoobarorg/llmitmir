// Kern von objsave.ts ohne Browser-Abhängigkeiten (Rückfrage, Leiste, Nachladen kommen von außen) – testbar ohne DOM.
import { AutoSave, confirmText, focusInfo, type Clock, type SaveState } from "./autosave";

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

/** Was der Kern von außen braucht: Rückfrage, Meldung, Leiste, Nachladen, Geheimnisfeld erkennen, Uhr. */
export type ObjectSaverEnv = {
  confirm: (text: string) => Promise<boolean>;
  notify: (msg: string) => void;
  onState: (s: SaveState, saver: AutoSave) => void;
  afterSave: () => void;
  isSecret: (el: Element | null) => boolean;
  clock?: Clock;
};

export class ObjectSaverCore {
  readonly saver: AutoSave;
  private leave = () => { void this.saver.flush(); };

  constructor(private host: EventTarget & { renderRoot: any }, private o: ObjectSaverOpts, private env: ObjectSaverEnv) {
    this.saver = new AutoSave({
      save: async (_k, d, opts) => {
        const cur = this.o.get() || {};
        const r = await this.o.save({ ...d, rev: cur.rev }, { base: cur.rev || 0, ...(opts.confirmed ? { confirmed: true } : {}) });
        // vom Server nur die neue Version übernehmen – was inzwischen getippt wurde, bleibt stehen
        this.o.put({ ...this.o.get(), rev: r?.rev ?? cur.rev });
        this.env.afterSave();
      },
      apply: (_k, d) => this.o.put({ ...d, rev: this.o.get()?.rev }),
      confirm: (text) => this.env.confirm(confirmText(text)),
      conflict: (_k, msg) => { this.env.notify(msg); this.o.reload(); },
      onState: (st, sv) => this.env.onState(st, sv),
      label: () => this.o.label(),
      validate: this.o.validate ? (_k, d) => this.o.validate!(d) : undefined,
      ...(env.clock ? { clock: env.clock } : {}),
    });
    host.addEventListener("focusout", this.leave);
    if (typeof window !== "undefined") window.addEventListener("pagehide", this.leave);
  }

  /** Ein Feld ändern und speichern. `now`: ohne Tipp-Pause (z. B. „Übernehmen“ eines Passworts). */
  set(k: string, v: any, now = false) { this.change({ ...this.o.get(), [k]: v }, now); }

  /** Mehrere Felder auf einmal (der neue Stand des Objekts). */
  change(next: any, now = false) {
    const prev = this.o.get();
    this.o.put(next);
    const f = focusInfo(this.host.renderRoot as ShadowRoot);
    const typing = !now && f.typing && !this.env.isSecret(f.el);
    this.saver.change("obj", next, prev, { field: f.field, typing, el: now ? null : f.el });
  }

  flush() { return this.saver.flush(); }

  /** Vor dem Wechsel auf ein anderes Objekt: Ausstehendes speichern, Rückgängig verwerfen. */
  async switching() { await this.saver.flush(); this.saver.clear(); }

  /** Seite verlassen. */
  dispose() {
    this.host.removeEventListener("focusout", this.leave);
    if (typeof window !== "undefined") window.removeEventListener("pagehide", this.leave);
    void this.saver.flush().then(() => this.saver.dispose());
  }
}

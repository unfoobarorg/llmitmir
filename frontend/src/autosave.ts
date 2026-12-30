// Auto-Save mit „Rückgängig“ (ADR „Auto-Save“, Konzept admin-autosave-modellgruppen): gemeinsame Schicht für den
// Admin und alle Seiten mit Einstellungen. Schalter und Auswahl speichern sofort, Text- und Zahlenfelder nach einer
// Sekunde Tipp-Pause oder beim Verlassen des Feldes. Heikles fragt der Server ab („confirm“), dann fragt die
// Oberfläche nach; Konflikte („conflict“) laden neu statt zu überschreiben.
// Diese Datei kennt kein DOM außer dem optional übergebenen Feld – die Logik ist ohne Browser testbar.
import { t, tb } from "./i18n";

export type SaveOpts = { undo?: boolean; confirmed?: boolean };
/** Einen Bereich bzw. ein Objekt speichern. Wirft bei Fehlern; `code` "confirm" / "conflict" vom Server. */
export type Saver = (key: string, value: any, opts: SaveOpts) => Promise<void>;

export type Phase = "idle" | "saving" | "saved" | "error" | "invalid";
export type SaveState = { phase: Phase; label: string; message: string; count: number };

export interface Clock { now(): number; set(fn: () => void, ms: number): any; clear(h: any): void }
const realClock: Clock = { now: () => Date.now(), set: (fn, ms) => setTimeout(fn, ms), clear: (h) => clearTimeout(h) };

type Entry = { key: string; field: string; prev: any; next: any; at: number; label: string };
type Pending = { value: any; prev: any; field: string; label: string; timer: any; el?: Element | null; confirmed?: boolean };

export const DELAY = 1000;   // Tipp-Pause, nach der gespeichert wird
export const KEEP = 8000;    // so lange steht „Rückgängig“ da

/** Text der Rückfrage aus der Meldung des Servers („Bitte bestätigen: a; b“) – jeder Punkt einzeln übersetzt.
 *  Ein Punkt, der schon eine ganze Frage ist („X lockern? Danach …“), bleibt, wie er ist. */
export function confirmText(msg: string): string {
  const m = /^Bitte bestätigen: (.*)$/s.exec(msg || "");
  if (!m) return tb(msg);
  if (/\? .*\.$/s.test(m[1])) return tb(m[1]);
  const what = m[1].split("; ").map(x => tb(x)).join(", ");
  return t("Wirklich {what}?", { what });
}

/** Gleichheit für Einstellungswerte (JSON-artig). */
export function same(a: any, b: any): boolean {
  if (a === b) return true;
  try { return JSON.stringify(a) === JSON.stringify(b); } catch { return false; }
}

export type AutoSaveOpts = {
  save: Saver;
  /** Wert lokal setzen (bei Rückgängig, abgelehnter Rückfrage). */
  apply: (key: string, value: any) => void;
  /** Rückfrage bei heiklen Änderungen; Text kommt vom Server. */
  confirm: (text: string) => Promise<boolean>;
  /** Jemand anderes hat gespeichert: neu laden. */
  conflict: (key: string, message: string) => void;
  /** Zustand für die Leiste unten (undobar.ts). */
  onState?: (s: SaveState, saver: AutoSave) => void;
  /** Gültig erst zusammen (Zeitplan, Zugang …): Fehlertext oder null. Ungültiges wird nicht gespeichert. */
  validate?: (key: string, value: any) => string | null;
  /** Lesbarer Name eines Bereichs für „Gespeichert · …“. */
  label?: (key: string) => string;
  clock?: Clock; delay?: number; keep?: number;
};

export class AutoSave {
  private pending = new Map<string, Pending>();
  private stack: Entry[] = [];
  private hide: any = null;
  private chain: Promise<void> = Promise.resolve();
  private clock: Clock;
  state: SaveState = { phase: "idle", label: "", message: "", count: 0 };

  constructor(private o: AutoSaveOpts) { this.clock = o.clock || realClock; }

  get delay() { return this.o.delay ?? DELAY; }
  get keep() { return this.o.keep ?? KEEP; }
  /** Noch nicht gespeicherte Bereiche (für das Zusammenführen mit dem Stand vom Server). */
  get dirtyKeys(): string[] { return [...this.pending.keys()]; }
  get undoCount() { return this.stack.length; }

  /** Eine Änderung melden. `typing`: Text-/Zahlenfeld – erst nach der Pause speichern. `prev`: Wert vor der Änderung. */
  /** `confirmed`: die Oberfläche hat schon nachgefragt (z. B. beim Löschen) – ohne Rückgängig. */
  change(key: string, value: any, prev: any, o: { field?: string; typing?: boolean; label?: string; el?: Element | null; confirmed?: boolean } = {}) {
    const cur = this.pending.get(key);
    if (cur) this.clock.clear(cur.timer);
    const p: Pending = { value, prev: cur ? cur.prev : prev, field: o.field || cur?.field || "", label: o.label || this.label(key), timer: null, el: o.el ?? cur?.el,
      confirmed: o.confirmed || cur?.confirmed };
    this.pending.set(key, p);
    if (o.typing) p.timer = this.clock.set(() => { void this.flush(key); }, this.delay);
    else void this.flush(key);
  }

  /** Ausstehendes jetzt speichern (beim Verlassen eines Feldes, der Seite, vor Aktionen). */
  flush(key?: string): Promise<void> {
    const keys = key ? [key] : [...this.pending.keys()];
    for (const k of keys) {
      const p = this.pending.get(k);
      if (!p) continue;
      this.clock.clear(p.timer);
      this.pending.delete(k);
      this.chain = this.chain.then(() => this.commit(k, p)).catch(() => { /* Fehler zeigt commit selbst an */ });
    }
    return this.chain;
  }

  private label(key: string) { return this.o.label?.(key) || ""; }

  private set(s: Partial<SaveState>) {
    this.state = { ...this.state, ...s, count: this.stack.length };
    this.o.onState?.(this.state, this);
  }

  private mark(el: Element | null | undefined, msg: string) {
    if (!el || typeof (el as any).setAttribute !== "function") return;
    if (msg) { el.setAttribute("aria-invalid", "true"); el.setAttribute("title", msg); }
    else if (el.getAttribute("aria-invalid")) { el.removeAttribute("aria-invalid"); el.removeAttribute("title"); }
  }

  private async commit(key: string, p: Pending) {
    if (same(p.value, p.prev)) { this.mark(p.el, ""); return; }
    const bad = this.o.validate?.(key, p.value) || null;
    if (bad) {
      // nicht speichern, aber merken: die nächste Änderung (oder ein Verlassen des Feldes) versucht es wieder
      this.pending.set(key, { ...p, timer: null });
      this.mark(p.el, bad);
      this.set({ phase: "invalid", label: p.label, message: bad });
      this.later();
      return;
    }
    this.set({ phase: "saving", label: p.label, message: "" });
    let undoable = !p.confirmed;
    try {
      await this.o.save(key, p.value, p.confirmed ? { confirmed: true } : {});
    } catch (e: any) {
      if (e?.code === "confirm") {
        if (!(await this.o.confirm(e.message || ""))) {
          this.o.apply(key, p.prev); this.mark(p.el, ""); this.set({ phase: "idle", message: "" }); return;
        }
        try { await this.o.save(key, p.value, { confirmed: true }); undoable = false; }
        catch (e2: any) { this.failed(key, p, e2); return; }
      } else { this.failed(key, p, e); return; }
    }
    this.mark(p.el, "");
    if (undoable) this.push({ key, field: p.field, prev: p.prev, next: p.value, at: this.clock.now(), label: p.label });
    this.set({ phase: "saved", label: p.label, message: "" });
    this.later();
  }

  private failed(key: string, p: Pending, e: any) {
    if (e?.code === "conflict") {
      this.stack = this.stack.filter(x => x.key !== key);
      this.mark(p.el, "");
      this.set({ phase: "error", label: p.label, message: e.message || "" });
      this.o.conflict(key, e.message || "");
    } else {
      // Wert bleibt in der Oberfläche stehen (rot markiert); gespeichert ist er nicht
      this.pending.set(key, { ...p, timer: null });
      this.mark(p.el, e?.message || "");
      this.set({ phase: "error", label: p.label, message: e?.message || String(e) });
    }
    this.later();
  }

  /** Tippen im selben Feld ist eine Änderung: an den obersten Eintrag anhängen, solange die Leiste steht. */
  private push(x: Entry) {
    const top = this.stack[this.stack.length - 1];
    if (top && top.key === x.key && x.field && top.field === x.field && x.at - top.at < this.keep) {
      top.next = x.next; top.at = x.at;
      if (same(top.prev, top.next)) this.stack.pop();
      return;
    }
    this.stack.push(x);
  }

  /** Leiste nach KEEP ausblenden – danach gibt es kein Rückgängig mehr. */
  private later() {
    this.clock.clear(this.hide);
    this.hide = this.clock.set(() => { this.stack = []; this.hide = null; this.set({ phase: "idle", message: "" }); }, this.keep);
  }

  /** Letzte Änderung zurücknehmen (jeder Aufruf eine weitere, solange die Leiste steht). */
  async undo(): Promise<void> {
    await this.flush();
    const top = this.stack.pop();
    if (!top) return;
    this.o.apply(top.key, top.prev);
    this.set({ phase: "saving", label: top.label, message: "" });
    this.chain = this.chain.then(async () => {
      try {
        try { await this.o.save(top.key, top.prev, { undo: true }); }
        catch (e: any) {
          if (e?.code !== "confirm" || !(await this.o.confirm(e.message || ""))) throw e;
          await this.o.save(top.key, top.prev, { undo: true, confirmed: true });
        }
        this.set({ phase: "saved", label: top.label, message: "" });
      } catch (e: any) {
        this.o.apply(top.key, top.next);
        this.failed(top.key, { value: top.next, prev: top.prev, field: top.field, label: top.label, timer: null }, e);
        this.pending.delete(top.key);
        return;
      }
      this.later();
    });
    return this.chain;
  }

  /** Anderes Objekt geöffnet: Rückgängig gilt nicht mehr (vorher flush() aufrufen). */
  clear() {
    this.stack = [];
    this.clock.clear(this.hide); this.hide = null;
    if (this.state.phase !== "idle") this.set({ phase: "idle", message: "" });
  }

  /** Seite verlassen: Tipp-Timer weg (vorher flush() aufrufen). Der Timer, der die Leiste ausblendet, läuft weiter –
   *  sonst bliebe „Gespeichert · …“ stehen, wenn ein Popup während des Speicherns geschlossen wurde. */
  dispose() {
    for (const p of this.pending.values()) this.clock.clear(p.timer);
  }
}

/** Welches Feld hat gerade den Fokus (über Shadow-DOM hinweg), und tippt man darin (oder zieht einen Regler)? */
const ids = new WeakMap<Element, string>();
let nextId = 0;
export function focusInfo(root: Document | ShadowRoot | null | undefined): { field: string; typing: boolean; el: Element | null } {
  let el: Element | null = (root as any)?.activeElement || null;
  while (el && (el as any).shadowRoot?.activeElement) el = (el as any).shadowRoot.activeElement;
  if (!el) return { field: "", typing: false, el: null };
  if (!ids.has(el)) ids.set(el, `f${++nextId}`);
  const tag = el.tagName;
  const type = (el.getAttribute("type") || "text").toLowerCase();
  const typing = tag === "TEXTAREA" || (tag === "INPUT" && ["text", "number", "password", "search", "email", "url", "tel", "range"].includes(type))
    || (el as any).isContentEditable === true;
  return { field: ids.get(el)!, typing, el };
}

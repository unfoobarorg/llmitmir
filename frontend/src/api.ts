// Websocket/HTTP access and the shared client-side state.
import { ortAnhaengen, sttGrund, type SttOrt } from "./sttort";
import { builtVersion, isStale } from "./version";
import { lang, setLang, t, tb } from "./i18n";
import { replaceInPopup } from "./popuproute";
import { PART_PARALLEL, encodeMs, inParallel, type SttKind } from "./sttplan";
import { CHUNK, MAX_FILE, PARALLEL, abortError, isAbort, partCount, sendParts, tooLarge, tooLargeText, type UploadOptions } from "./uploadtask";

// Version, mit der dieses Skript geladen wurde (aus seiner eigenen Adresse)
const BUILT = builtVersion(import.meta.url);

export type Hass = any;

/** Die Spracherkennung ist am Limit des Anbieters; nach `retryAfter` Sekunden geht es wieder. */
export class SttLimit extends Error {
  constructor(message: string, public retryAfter: number) { super(message); this.name = "SttLimit"; }
}

/** Die Spracherkennung ist hier gesperrt (Gruppen-Policy, ADR-0030): Es wurde nichts übertragen. */
export class SttGesperrt extends Error {
  constructor(message: string) { super(message); this.name = "SttGesperrt"; }
}

export class Api {
  constructor(public hass: Hass) {}
  ws<T = any>(type: string, data: Record<string, any> = {}): Promise<T> {
    // Fehlermeldungen des Servers sind deutsch – hier einmal zentral in die Sprache der Oberfläche. Rückfragen („confirm“)
    // bleiben deutsch: confirmText und punkte teilen sie erst auf und übersetzen dann jeden Punkt.
    return this.hass.connection.sendMessagePromise({ type: `llmitmir/${type}`, ...data }).catch((e: any) => {
      if (e && typeof e.message === "string" && e.code !== "confirm") e.message = tb(e.message);
      throw e;
    });
  }
  subscribe(cb: (e: any) => void): Promise<() => Promise<void>> {
    return this.hass.connection.subscribeMessage(cb, { type: "llmitmir/subscribe" });
  }
  /** Upload in Teilen von 768 KB (Proxys mit 1-MB-Grenze), bis zu vier gleichzeitig; der Server setzt sie nach Index
   *  zusammen (uploadparts.py). `onProgress` bekommt die fertigen Bytes dieser Datei. */
  private async sendFile(scope: string, owner: string, file: File, onProgress?: (done: number, total: number) => void, signal?: AbortSignal): Promise<any> {
    if (file.size > MAX_FILE) throw new Error(tooLargeText(file));
    const parts = partCount(file.size);
    const id = Math.random().toString(36).slice(2) + Date.now().toString(36);
    let sent = 0;
    const one = async (i: number) => {
      const fd = new FormData();
      fd.append("scope", scope); fd.append("owner", owner); fd.append("filename", file.name);
      if (parts > 1) { fd.append("upload_id", id); fd.append("index", String(i)); fd.append("last", i === parts - 1 ? "1" : "0"); }
      const blob = file.slice(i * CHUNK, (i + 1) * CHUNK);
      fd.append("file", blob, file.name);
      let r: Response | null = null;
      for (let attempt = 0; attempt < 3; attempt++) {
        if (signal?.aborted) throw abortError();
        try { r = await this.hass.fetchWithAuth("/api/llmitmir/upload", { method: "POST", body: fd, signal }); if (r!.status < 500) break; }
        catch (e) { if (signal?.aborted || isAbort(e)) throw abortError(); }
        if (attempt < 2) await new Promise(res => setTimeout(res, 1000 * (attempt + 1)));
      }
      if (!r) throw new Error(t("Upload fehlgeschlagen: keine Verbindung zum Server"));
      const j = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(tb(j.message) || (r.status === 413 ? t("Datei zu groß für den Webserver") : t("Upload fehlgeschlagen (HTTP {status})", { status: r.status })));
      sent += blob.size;
      onProgress?.(Math.min(file.size, sent), file.size);
      return j;
    };
    return sendParts(parts, one, PARALLEL, signal);
  }
  /** Dateien nacheinander hochladen. `opts.onProgress` zählt über alle Dateien; `opts.signal` bricht ab. Zu große
   *  Dateien fallen vor dem ersten Byte auf. */
  async upload(scope: string, owner: string, files: File[] | FileList, opts: UploadOptions = {}): Promise<any> {
    const list = Array.from(files);
    const big = tooLarge(list);
    if (big.length) throw new Error(tooLargeText(big[0]));
    const total = list.reduce((s, f) => s + f.size, 0);
    let before = 0;
    const out: any[] = [];
    opts.onProgress?.(0, total, list[0]?.name || "");
    for (const f of list) {
      const r = await this.sendFile(scope, owner, f, d => opts.onProgress?.(before + d, total, f.name), opts.signal);
      out.push(...(r.files || []));
      before += f.size;
    }
    return { files: out };
  }
  uploadImport(file: File, onProgress?: (done: number, total: number) => void): Promise<any> {
    return this.sendFile("import", "import", file, onProgress);
  }
  private filePath(scope: string, owner: string, name: string): string {
    return `/api/llmitmir/file/${scope}/${owner}/${name.split("/").map(encodeURIComponent).join("/")}`;
  }
  /** Datei als Blob samt Inhaltstyp – Grundlage für den Betrachter (Bild, PDF, Text, Ton, Video). */
  async fileBlob(scope: string, owner: string, name: string): Promise<{ blob: Blob; type: string }> {
    const r = await this.hass.fetchWithAuth(this.filePath(scope, owner, name));
    if (!r.ok) throw new Error(r.status === 404 ? t("Datei nicht gefunden") : `HTTP ${r.status}`);
    return { blob: await r.blob(), type: (r.headers.get("content-type") || "").split(";")[0].trim() };
  }
  /** Vorschau einer PDF-Seite (oder eines HEIC/TIFF-Bildes) als JPEG – die mobilen Apps stellen PDFs nicht selbst dar. */
  async preview(scope: string, owner: string, name: string, page = 1): Promise<{ url: string; pages: number }> {
    const r = await this.hass.fetchWithAuth(`/api/llmitmir/preview/${scope}/${owner}/${name.split("/").map(encodeURIComponent).join("/")}?page=${page}`);
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    return { url: URL.createObjectURL(await r.blob()), pages: Number(r.headers.get("x-llmitmir-pages") || 1) || 1 };
  }
  /** Word- und Excel-Dateien als fertig maskiertes HTML (docpreview.py) – für den Betrachter. */
  async docHtml(scope: string, owner: string, name: string): Promise<string> {
    const r = await this.hass.fetchWithAuth(`/api/llmitmir/doc/${scope}/${owner}/${name.split("/").map(encodeURIComponent).join("/")}`);
    if (!r.ok) throw new Error(r.status === 415 ? t("Keine Vorschau möglich") : `HTTP ${r.status}`);
    return await r.text();
  }
  async fileUrl(scope: string, owner: string, name: string): Promise<string> {
    return URL.createObjectURL((await this.fileBlob(scope, owner, name)).blob);
  }
  /** Aufnahme abschreiben. `kind` „interim“/„check“: Zwischenabschrift bzw. Lauschen im Gespräch – der Server lässt
   *  sie aus, wenn der Schlüssel gerade ausgelastet ist, statt sie anzustellen. Am Limit kommt ein `SttLimit` mit der
   *  Wartezeit. Art und Zeit fürs Aufbereiten gehen für die Zeitmessung mit (Admin → Monitoring). */
  async transcribe(wav: Blob, kind: SttKind = "final", ort?: SttOrt): Promise<string> {
    const q = ortAnhaengen(new URLSearchParams({ kind }), ort);
    if (kind === "interim" || kind === "check") q.set("interim", "1");
    const enc = encodeMs.get(wav);
    if (enc !== undefined) q.set("enc_ms", enc.toFixed(1));
    const r = await this.hass.fetchWithAuth(`/api/llmitmir/transcribe?${q}`,
      { method: "POST", body: wav, headers: { "Content-Type": "audio/wav" } });
    const j = await r.json().catch(() => ({}));
    if (r.status === 429) throw new SttLimit(tb(j.message) || t("Die Spracherkennung ist gerade ausgelastet."), Number(j.retry_after) || 5);
    if (r.status === 403 && j.gesperrt) throw new SttGesperrt(tb(j.message));
    if (r.status === 413) throw new Error(t("Die Aufnahme ist zu lang für einen Durchgang."));
    if (!r.ok) throw new Error(tb(j.message) || `HTTP ${r.status}`);
    return j.text || "";
  }

  /** Vor der Aufnahme: Grund, aus dem hier nicht gesprochen werden kann, sonst leer (sttort.ts). */
  async sttGrund(ort: SttOrt): Promise<string> {
    return tb(await sttGrund(store.data?.stt, ort, o => this.ws("transcribe/check", o)));
  }

  /** Lange Aufnahmen in Stücken abschreiben (Home Assistant nimmt höchstens 16 MB je Anfrage an). Zwei Stücke
   *  gleichzeitig statt nacheinander – das Limit des Anbieters (10 je 10 s) lässt dafür reichlich Luft. */
  async transcribeParts(parts: Blob[], ort?: SttOrt, onPart?: (done: number, total: number) => void): Promise<string> {
    let done = 0;
    const kind: SttKind = parts.length > 1 ? "part" : "final";
    const out = await inParallel(parts.map(p => async () => {
      const txt = await this.transcribe(p, kind, ort);
      onPart?.(++done, parts.length);
      return txt.trim();
    }), PART_PARALLEL);
    return out.filter(Boolean).join(" ");
  }
}

/** Home Assistant pushed a new `hass` object (states changed): HA tiles listen and redraw what concerns them. */
export const hassBus = new EventTarget();

export interface RunState { run_id: string; status: string; detail: any; started: number; hint?: any;
  /** Modellaufrufe dieses Laufs: {used, limit} */
  steps?: { used: number; limit: number } }

/** Ereignis des Stores für neue Textstücke einer laufenden Antwort (statt "change"). */
export const DELTA = "delta";
const EARLY_MAX = 500;

/** Global reactive store; components re-render on "change" (Textstücke: DELTA). */
export class Store extends EventTarget {
  api!: Api;
  data: any = null;
  chats = new Map<string, any>();      // full chat objects (loaded on demand)
  chatFiles = new Map<string, any[]>();
  runs: Record<string, RunState> = {};
  permissions: any[] = [];
  matrixUnlocked: Record<string, boolean> = {};  // Matrix-Zugänge: zuletzt gemeldet entsperrt/gesperrt (Hinweis im Chat)
  inbox: any[] = [];        // Benachrichtigungen auf der Startseite (inbox.ts)
  inboxPing = 0;            // Zähler: steigt, wenn eine neue Karte kam (die Startseite spielt dann einen Ton)
  tileData = new Map<string, any>();   // Kacheldaten (key "owner:id" -> record), geladen für sichtbare Dashboards
  tileRuns: Record<string, string> = {}; // key -> "queued" | "running" (Modell-Kacheln)
  private boardsLoading: Promise<void> | null = null;
  error = "";
  toast = "";
  private _t: any;
  changed() { this.dispatchEvent(new Event("change")); }
  notify(msg: string) {
    this.toast = msg; this.changed();
    clearTimeout(this._t); this._t = setTimeout(() => { this.toast = ""; this.changed(); }, 4500);
  }
  /** Auf dem Server läuft inzwischen eine andere Version als in diesem Fenster (version.ts): diese Version. */
  newVersion = "";
  private firstVersion = "";
  private loading: Promise<void> | null = null;
  private loadAgain = false;
  /** Alles neu laden (Bootstrap). Läuft schon ein Neuladen, kommt kein zweites gleichzeitig dazu: Das laufende
   *  wird danach genau einmal wiederholt (es könnte den neuen Stand verpasst haben), und alle Aufrufer warten auf
   *  das Ende. Vorher lösten mehrere „meta“-Ereignisse kurz hintereinander je einen vollen Bootstrap aus. */
  load(): Promise<void> {
    if (this.loading) { this.loadAgain = true; return this.loading; }
    this.loading = (async () => {
      try { do { this.loadAgain = false; await this.loadOnce(); } while (this.loadAgain); }
      finally { this.loading = null; }
    })();
    return this.loading;
  }
  private async loadOnce() {
    this.data = await this.api.ws("bootstrap");
    // Der Hell/Dunkel-Zustand gehört nicht zum Bootstrap, aber Dialoge (confirmDialog u. a.) lesen ihn hier: nach jedem Neuladen
    // neu setzen, sonst erscheinen sie im Dunkelmodus hell (sonst käme er nur mit einer Änderung von `hass` zurück).
    if (this.data) this.data.__dark = !!this.api.hass?.themes?.darkMode;
    // Sprache: Wahl in den Einstellungen, „Automatisch“ folgt Home Assistant
    setLang(this.data?.settings?.language || "auto", this.api.hass?.language);
    // Push-Nachrichten und Sprachausgabe kommen vom Server – er erfährt so die Sprache, die hier wirklich gilt
    const ui = lang();
    if (this.data?.settings && this.data.settings.ui_lang !== ui) {
      this.data.settings.ui_lang = ui;
      this.api.ws("settings/save", { settings: { ui_lang: ui } }).catch(() => { /* nicht wichtig genug für eine Meldung */ });
    }
    const server = String(this.data?.version || "");
    this.firstVersion = this.firstVersion || server;
    this.newVersion = isStale(BUILT, this.firstVersion, server) ? server : "";
    this.runs = this.data.runs || {};
    this.permissions = this.data.permissions || [];
    this.inbox = this.data.inbox || [];
    // Ereignisse, die vor dem ersten Bootstrap kamen (Abo und Bootstrap starten gleichzeitig), jetzt in Reihenfolge
    const early = this.early; this.early = [];
    for (const e of early) this.handle(e);
    this.changed();
  }
  /** Ereignisse vor dem ersten Bootstrap (höchstens EARLY_MAX). */
  private early: any[] = [];
  /** Dashboards, Kacheln und Kachel-Aufgaben neu holen – ohne den ganzen Bootstrap. */
  async loadBoards() {
    if (this.boardsLoading) return this.boardsLoading;
    this.boardsLoading = (async () => {
      try { if (this.data) { this.data.boards = await this.api.ws("dashboards/list"); this.changed(); } }
      finally { this.boardsLoading = null; }
    })();
    return this.boardsLoading;
  }
  async loadTileData(keys: string[], force = false) {
    const want = keys.filter(k => force || !this.tileData.has(k));
    if (!want.length) return;
    const r = await this.api.ws("tile/data", { keys: want });
    for (const k of want) this.tileData.set(k, r.records?.[k] ?? null);
    this.changed();
  }
  private chatLoads = new Map<string, Promise<any>>();
  /** Stand je geladenem Chat (`rev` von chat/get). */
  private chatRevs = new Map<string, string>();
  /** Einen Chat holen. Derselbe Chat wird nicht zweimal gleichzeitig angefragt (Öffnen, Seitenbereich, Karte …). */
  loadChat(id: string, force = false): Promise<any> {
    if (!force && this.chats.has(id)) return Promise.resolve(this.chats.get(id));
    const running = this.chatLoads.get(id);
    if (running) return running;
    const p = (async () => {
      try {
        // Stand, den dieses Fenster schon hat: Ist er unverändert, schickt der Server nicht den ganzen Verlauf
        const known = this.chats.has(id) ? this.chatRevs.get(id) : undefined;
        const r = await this.api.ws("chat/get", known ? { chat_id: id, rev: known } : { chat_id: id });
        if (r.rev) this.chatRevs.set(id, r.rev);
        if (!r.unchanged) this.chats.set(id, r.chat);
        this.chatFiles.set(id, r.files);
        this.changed();
        return this.chats.get(id);
      } finally { this.chatLoads.delete(id); }
    })();
    this.chatLoads.set(id, p);
    return p;
  }
  /** Chat geöffnet = gelesen. Der Server speichert dabei `last_seen` und zählt den Stand hoch; kannte dieses Fenster
   *  den Stand davor, übernimmt es den neuen samt `last_seen`. Sonst würde chat/get nie „unchanged“ antworten.
   *  Liefert, bis wann gelesen ist (Serverzeit). */
  async markSeen(id: string): Promise<number> {
    const r = await this.api.ws("chat/seen", { chat_id: id });
    await this.chatLoads.get(id)?.catch(() => undefined);   // ein laufendes chat/get setzt den Stand gleich selbst
    const chat = this.chats.get(id);
    if (chat && r?.rev && r.rev_before && this.chatRevs.get(id) === r.rev_before) {
      chat.last_seen = r.last_seen;
      this.chatRevs.set(id, r.rev);
    }
    return Number(r?.last_seen) || 0;
  }
  handle(e: any) {
    const d = this.data;
    if (!d) { if (this.early.length < EARLY_MAX) this.early.push(e); return; }
    switch (e.type) {
      case "chat": {
        const i = d.chats.findIndex((c: any) => c.id === e.chat.id);
        if (i >= 0) d.chats[i] = e.chat; else d.chats.unshift(e.chat);
        d.chats.sort((a: any, b: any) => (b.updated || 0) - (a.updated || 0));
        const full = this.chats.get(e.chat.id);
        if (full) {
          Object.assign(full, { title: e.chat.title, status: e.chat.status, model: e.chat.model, model_auto: e.chat.model_auto, pinned: e.chat.pinned, project_id: e.chat.project_id, tools: e.chat.tools, internal_only: e.chat.internal_only, klassenmarke: e.chat.klassenmarke, env: e.chat.env, env_extra: e.chat.env_extra });
          if (e.chat.automode) full.automode = { ...(full.automode || {}), on: e.chat.automode.mode === "auto", paused: !!e.chat.automode.paused };
          // Teilaufgabe: ihr Stand kommt mit der Zusammenfassung (die Karte im Hauptchat und die Leiste lesen ihn)
          if (full.sub && e.chat.sub_status) full.sub.status = e.chat.sub_status;
        }
        break;
      }
      case "automode": {
        // Auto-Modus hat nachgefragt oder pausiert (Notbremse): Moduswahl und Abzeichen nachziehen
        const c = this.chats.get(e.chat_id);
        if (c) c.automode = { ...(c.automode || {}), on: e.mode === "auto", paused: !!e.paused };
        break;
      }
      case "queued": {
        // Nachrichten, die während eines Laufs geschrieben wurden und noch warten
        const c = this.chats.get(e.chat_id);
        if (c) c.queued = e.items || [];
        break;
      }
      case "chat_deleted":
        d.chats = d.chats.filter((c: any) => c.id !== e.chat_id); this.chats.delete(e.chat_id); break;
      case "message": {
        const c = this.chats.get(e.chat_id);
        if (c) {
          const i = c.messages.findIndex((m: any) => m.id === e.message.id);
          if (i >= 0) c.messages[i] = { ...c.messages[i], ...e.message };
          else {
            // tool result replaces its "running" placeholder (same id)
            c.messages.push(e.message);
          }
          // eine wartende Nachricht ist jetzt dran: aus der Warteschlange in den Verlauf
          if (c.queued?.length) c.queued = c.queued.filter((q: any) => q.id !== e.message.id);
          if (e.message.role === "tool" && e.message.status !== "running") {
            c.messages = c.messages.filter((m: any) => !(m.status === "running" && m.tool_call_id === e.message.tool_call_id && m.id !== e.message.id));
          }
        }
        break;
      }
      case "messages": {
        // der Verlauf wurde zurückgenommen (Sprachgespräch: Nachsatz mit der ersten Hälfte verbunden)
        const c = this.chats.get(e.chat_id);
        if (c) c.messages = e.messages || [];
        break;
      }
      case "delta": {
        const c = this.chats.get(e.chat_id);
        const m = c?.messages.find((x: any) => x.id === e.message_id);
        if (m) {
          // Textstücke sind je Nachricht fortlaufend nummeriert. Kommt eines zweimal an (zwei Abos
          // derselben Person, Neuverbindung), wird es nur einmal angehängt – sonst stünde die
          // halbe Antwort mehrfach im Chat, bis die fertige Nachricht sie wieder zusammenzieht.
          if (typeof e.seq === "number") {
            if (typeof m.dseq === "number" && e.seq <= m.dseq) break;
            m.dseq = e.seq;
          }
          m.content = (m.content || "") + (e.content || "");
          m.reasoning = (m.reasoning || "") + (e.reasoning || "");
        }
        // Textstücke wecken nur, wer den laufenden Text zeigt (Chat, Gespräch) – nicht Seitenleiste und Seiten,
        // die sonst rund zwölfmal je Sekunde komplett neu zeichneten
        this.dispatchEvent(new Event(DELTA));
        return;
      }
      case "run":
        if (["done", "error", "stopped"].includes(e.status)) {
          delete this.runs[e.chat_id];
          const c = this.chats.get(e.chat_id);
          if (c) c.messages = c.messages.filter((m: any) => !(m.streaming && !m.content));
        } else this.runs[e.chat_id] = { run_id: e.run_id, status: e.status, detail: e.detail, started: e.started, hint: e.hint, steps: e.steps };
        break;
      case "permission": this.permissions = [...this.permissions.filter(p => p.id !== e.permission.id), e.permission]; break;
      case "permission_done": this.permissions = this.permissions.filter(p => p.id !== e.id); break;
      case "progress": { const c = this.chats.get(e.chat_id); if (c) c.progress = e.items; break; }
      case "files": this.chatFiles.set(e.chat_id, e.files); break;
      case "usage":
        d.usage = e.usage;
        if (e.usage?.external) d.external = e.usage.external;
        if (e.chat_id && e.chat_usage) { const c = this.chats.get(e.chat_id); if (c) { c.usage = e.chat_usage; if (e.chat_ctx) c.ctx = e.chat_ctx; } }
        break;
      case "cred_usage": {
        const c = (d.credentials || []).find((x: any) => x.id === e.id);
        if (c) { c.uses = e.uses; c.last_used = e.last_used; c.last_model = e.last_model;
          c.ext_uses = e.ext_uses; c.ext_uses_since = e.ext_uses_since; c.ext_last = e.ext_last; }
        break;
      }
      case "matrix_lock": this.matrixUnlocked[e.id] = !!e.unlocked; break;
      case "cred_check": {
        const c = (d.credentials || []).find((x: any) => x.id === e.id);
        if (c) c.check = e.check;
        break;
      }
      case "tasks_queue": d.queue = e.queue; break;
      case "maintenance": d.maintenance = e.state; break;  // Wartung vor einem Neustart (maintenance.py)
      case "meldungen": d.meldungen = { offen: e.offen, stoerung: e.stoerung }; break;  // Meldestelle für Admins (meldestelle.py)
      case "inbox": {
        // neue Karten von geplanten Aufgaben – die Startseite zeigt sie und spielt einen kurzen Ton
        const before = new Set(this.inbox.map((x: any) => x.id));
        this.inbox = e.items || [];
        if (this.inbox.some((x: any) => !before.has(x.id))) this.inboxPing++;
        break;
      }
      case "models": d.models = e.models; d.defaults = e.defaults; if (e.external) d.external = e.external; if (e.model_groups) d.model_groups = e.model_groups; if (e.model_top) d.model_top = e.model_top; break;
      case "meta": this.load(); return;
      case "boards": this.loadBoards(); return;
      case "tile_data": this.tileData.set(e.key, e.record); break;
      case "tile_run":
        if (e.state === "idle") { delete this.tileRuns[e.key]; this.loadBoards(); } else this.tileRuns[e.key] = e.state;
        break;
      case "import_done": this.notify("Import abgeschlossen"); break;
    }
    this.changed();
  }
}

export const store = new Store();

/** Simple view (Laien-Ansicht, the default): no model choice, chats show only request and answer, features explained. */
export const isSimple = () => store.data?.view?.view !== "expert";

/** Gehört die Freigabe in diesen Chat? Sie erscheint in der Teilaufgabe selbst und in allen Chats darüber. */
export const permHere = (p: any, id: string) => p.chat_id === id || p.root_chat_id === id || (p.chain || []).includes(id);
/** Ob „Code“ zu sehen ist – Seitenleiste und Reiter der Suche: Expertenansicht, und der Admin hat es nicht ausgeschaltet.
 *  Die eine Stelle, an der Code
 *  später auch für die einfache Ansicht freigeschaltet wird. */
export const codeVisible = () => !isSimple() && !store.data?.code_off;

export function navigate(path: string, replace = false) {
  const url = `/llmitmir${path.startsWith("/") ? path : "/" + path}`;
  // Innerhalb der Popups (Einstellungen, Admin) kein neuer Verlaufseintrag: Zurück schließt das Popup
  if (replaceInPopup(location.pathname.replace(/^\/[^/]+/, ""), path)) replace = true;
  if (replace) history.replaceState(null, "", url); else history.pushState(null, "", url);
  window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace } }));
}

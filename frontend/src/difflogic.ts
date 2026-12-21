// Code-Änderungen als Diff – reine Logik ohne Browser (Tests: frontend/test/difflogic.test.ts).
// Der Server liefert `diff` am Werkzeugschritt und `changes` an der Antwort, beide in derselben Form
// (custom_components/llmitmir/diffs.py): { dateien: [...], plus, minus, mehr?, commit_fehler? }.
// Die Diff-Zeilen sind [op, text] mit op " " (gleich), "-", "+" oder "…" (text = Zahl ausgelassener Zeilen).

export type DiffStatus = "neu" | "geaendert" | "geloescht" | "verschoben";
export type Row = [" " | "+" | "-", string] | ["…", number];
export interface DiffFile {
  ordner: string; pfad: string; status: DiffStatus; plus: number; minus: number;
  von?: string; rows?: Row[]; gekuerzt?: boolean; grund?: "bin" | "gross"; groesse?: (number | null)[];
}
export interface DiffSet { dateien: DiffFile[]; plus: number; minus: number; mehr?: number; commit_fehler?: boolean }
/** Eine Zeile mit Nummern: `a` alte, `b` neue Zeilennummer; bei „…“ steht in `skip` die Zahl der ausgelassenen Zeilen. */
export interface NumRow { op: " " | "+" | "-" | "…"; text: string; a?: number; b?: number; skip?: number }

const STATUS: DiffStatus[] = ["neu", "geaendert", "geloescht", "verschoben"];
const num = (v: any) => (Number.isFinite(Number(v)) && Number(v) > 0 ? Math.floor(Number(v)) : 0);

const cache = new WeakMap<object, DiffSet | null>();

/** Feld `diff` bzw. `changes` einer Nachricht prüfen; null, wenn nichts Brauchbares drinsteht.
 *  Dasselbe Feld gibt dasselbe Objekt zurück – so zeichnet der Verlauf die Diff-Ansicht nicht bei jeder Änderung neu. */
export function diffSet(v: any): DiffSet | null {
  if (!v || typeof v !== "object" || !Array.isArray(v.dateien)) return null;
  if (!cache.has(v)) cache.set(v, parse(v));
  return cache.get(v)!;
}

function parse(v: any): DiffSet | null {
  const dateien: DiffFile[] = [];
  for (const f of v.dateien) {
    if (!f || typeof f.pfad !== "string" || !f.pfad) continue;
    const d: DiffFile = { ordner: String(f.ordner || ""), pfad: f.pfad, status: STATUS.includes(f.status) ? f.status : "geaendert",
      plus: num(f.plus), minus: num(f.minus) };
    if (typeof f.von === "string" && f.von) d.von = f.von;
    if (Array.isArray(f.rows)) d.rows = f.rows.filter((r: any) => Array.isArray(r) && [" ", "+", "-", "…"].includes(r[0]));
    if (f.gekuerzt) d.gekuerzt = true;
    if (f.grund === "bin" || f.grund === "gross") d.grund = f.grund;
    if (Array.isArray(f.groesse)) d.groesse = f.groesse.map((x: any) => (typeof x === "number" ? x : null));
    dateien.push(d);
  }
  if (!dateien.length && !num(v.mehr)) return null;
  const out: DiffSet = { dateien, plus: num(v.plus), minus: num(v.minus) };
  if (num(v.mehr)) out.mehr = num(v.mehr);
  if (v.commit_fehler) out.commit_fehler = true;
  return out;
}

/** Zeilennummern alt/neu aus dem Format berechnen (die erste Zeile ist Zeile 1, „…“ überspringt Zeilen). */
export function numberRows(rows: Row[] | undefined): NumRow[] {
  let a = 1, b = 1;
  const out: NumRow[] = [];
  for (const [op, v] of rows || []) {
    if (op === "…") { const n = num(v); out.push({ op, text: "", skip: n }); a += n; b += n; continue; }
    const text = String(v ?? "");
    if (op === " ") out.push({ op, text, a: a++, b: b++ });
    else if (op === "-") out.push({ op, text, a: a++ });
    else out.push({ op, text, b: b++ });
  }
  return out;
}

/** Zeigt die Liste den Ordner je Datei? Nur, wenn die Dateien aus mehr als einem Ordner stammen. */
export const showFolder = (s: DiffSet) => new Set(s.dateien.map(f => f.ordner)).size > 1;

/** Pfad für die Zeile: Ordner davor gedämpft, Dateiname hervorgehoben. */
export function splitPath(p: string): { dir: string; name: string } {
  const i = p.lastIndexOf("/");
  return i < 0 ? { dir: "", name: p } : { dir: p.slice(0, i + 1), name: p.slice(i + 1) };
}

/** Schlüssel einer Datei für Auf- und Zuklappen. */
export const fileKey = (f: DiffFile) => `${f.ordner}\u0000${f.pfad}`;

/** Ein kleiner Schritt (eine Datei, wenige Zeilen) zeigt seinen Diff gleich offen – wie eine Bearbeitung in Claude Code. */
export const OPEN_ROWS = 24;
export const opensItself = (s: DiffSet) => s.dateien.length === 1 && !!s.dateien[0].rows?.length && s.dateien[0].rows.length <= OPEN_ROWS;

/** Größe als Text: „812 B“, „1,4 KB“, „2,1 MB“ (Komma im Deutschen). */
export function sizeText(n: number | null | undefined, de = true): string {
  if (typeof n !== "number" || n < 0) return "";
  const one = (x: number) => { const s = (Math.round(x * 10) / 10).toString(); return de ? s.replace(".", ",") : s; };
  return n < 1024 ? `${n} B` : n < 1024 * 1024 ? `${one(n / 1024)} KB` : `${one(n / 1048576)} MB`;
}

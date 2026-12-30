// Datenklasse eines Chats fürs Panel (KI-Strategie P0.5, ADR-0024): reine Logik, ohne Browser getestet.
// Spiegelt custom_components/llmitmir/modellgate.py (stand); entschieden wird dort, hier nur angezeigt.

export type Datenklasse = "oeffentlich" | "intern" | "vertraulich";
/** Aufsteigend, wie KLASSEN in datenklasse.py. */
export const DATENKLASSEN: Datenklasse[] = ["oeffentlich", "intern", "vertraulich"];
/** Was ohne Angabe gilt (OHNE_KLASSE in datenklasse.py; Annahme bis zur Abstimmung). */
export const OHNE_KLASSE: Datenklasse = "intern";

/** Gespeicherten Wert lesen wie datenklasse.normal: leer → OHNE_KLASSE, unbekannt → höchste Klasse. */
export function normal(v: unknown): Datenklasse {
  if (v === null || v === undefined || v === "") return OHNE_KLASSE;
  const s = String(v).trim().toLowerCase();
  const k = s === "öffentlich" ? "oeffentlich" : s === "vertraulich+" ? "vertraulich" : s;
  return (DATENKLASSEN as string[]).includes(k) ? k as Datenklasse : "vertraulich";
}

export const mindestens = (k: Datenklasse, grenze: Datenklasse) => DATENKLASSEN.indexOf(k) >= DATENKLASSEN.indexOf(grenze);

export interface Quelle { art: "projekt" | "zugang" | "aufgabe" | "datei" | "netz" | "kachel" | "homeassistant" | "werkzeug"; name: string; klasse: Datenklasse }
/** klasse null: Der Chat hat noch keine eingestuften Daten berührt. */
export interface Stand { klasse: Datenklasse | null; personenbezogen: boolean; quellen: Quelle[] }

export interface Umfeld { chats?: any[]; projects?: any[]; credentials?: any[] }

/** Höchste berührte Klasse eines Chats: Marke am Chat und am Hauptchat, Projekt, Aufgabe, Ordner der Code-Session. */
export function chatStand(chat: any, d: Umfeld): Stand {
  const find = (id: any) => (id ? (d.chats || []).find(c => c.id === id) : null);
  const root = chat?.parent_id ? find(chat.root_id || chat.parent_id) : null;
  const quellen: Quelle[] = [];
  const klassen: Datenklasse[] = [];
  let pb = false;
  const add = (q: Quelle) => {
    klassen.push(q.klasse);
    if (!quellen.some(x => x.art === q.art && x.name === q.name && x.klasse === q.klasse)) quellen.push(q);
  };
  for (const c of [chat, find(chat?.id), root]) {
    const m = c?.klassenmarke;
    if (!m) continue;
    klassen.push(normal(m.klasse || "unlesbar"));
    pb ||= !!m.personenbezogen;
    for (const q of m.quellen || []) add({ art: q.art, name: q.name, klasse: normal(q.klasse) });
  }
  const p = (d.projects || []).find(x => x.id === chat?.project_id);
  if (p) add({ art: "projekt", name: p.name || "", klasse: normal(p.datenklasse) });
  else if (chat?.kind === "task_run") add({ art: "aufgabe", name: chat.title || "", klasse: OHNE_KLASSE });
  const env = chat?.env || root?.env, extra = chat?.env_extra ?? root?.env_extra;
  for (const e of [env, ...(extra || [])]) {
    const z = e?.zugang ? (d.credentials || []).find(x => x.id === e.zugang) : null;
    if (!z) continue;
    add({ art: "zugang", name: z.name || "", klasse: normal(z.datenklasse_wirksam) });
    pb ||= !!z.personenbezogen_wirksam;
  }
  const klasse = klassen.length ? klassen.reduce((a, b) => (mindestens(b, a) ? b : a)) : null;
  return { klasse, personenbezogen: pb, quellen };
}

/** Nimmt der Chat nur lokale Modelle an? `grenze`: vom Server (external.nur_lokal_ab), leer ohne Gruppen-Policy. */
export const nurLokal = (s: Stand, grenze: string | null | undefined): boolean =>
  !!grenze && !!s.klasse && mindestens(s.klasse, normal(grenze));

/** Die Quellen, die die geltende Klasse verursachen. */
export const ausloeser = (s: Stand): Quelle[] => s.quellen.filter(q => q.klasse === s.klasse);

export type Ort = "lokal" | "extern" | "unklar" | "";
/** Kennzeichnung eines Modells. Leer, wenn der Server nichts dazu sagt: nie „lokal“ behaupten, was nicht feststeht. */
export function modellOrt(m: any): Ort {
  const k = m?.modellklasse;
  return k === "lokal" || k === "extern" || k === "unklar" ? k : "";
}

/** Ist `neu` eine niedrigere Klasse als `alt`? (klassenantrag.lockert) */
export const lockert = (alt: unknown, neu: unknown): boolean => !mindestens(normal(neu), normal(alt));

/** Hat ein Admin die Klasse genehmigt, seit die Seite `offen` geladen hat? Nur dann ersetzt der gespeicherte Stand den der
 *  Seite – eigene Änderungen haben nach dem Speichern dieselbe Version. */
export const antragGenehmigt = (offen: any, gespeichert: any): boolean =>
  gespeichert?.klassenantrag?.stand === "genehmigt" && (gespeichert.rev || 0) > (offen?.rev || 0) && normal(gespeichert.datenklasse) !== normal(offen?.datenklasse);

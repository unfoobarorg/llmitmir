// Meldestelle (ADR-0029): Regeln der Admin-Ansicht ohne Browser – getestet in frontend/test/meldelogik.test.ts.
import { t } from "./i18n";

export type Meldung = {
  id: string; art: string; titel: string; eilig: boolean; ziel: string; angaben: string[]; mehr: number;
  erst: number; letzt: number; anzahl: number; behoben: number; erledigt: number; erledigt_von: string;
};
export type Stoerung = { kanal: string; code: string; seit: number; personen: number; naechster: number; ruht: boolean };
export type Einstellungen = {
  email: { an: boolean; host: string; port: number; verschluesselung: string; absender: string; benutzer: string; passwort: string };
  push: boolean; basis: string; uhrzeit: string; empfaenger: Record<string, string>;
};
export type Ansicht = {
  meldungen: Meldung[]; stoerungen: Stoerung[]; einstellungen: Einstellungen; admins: { id: string; name: string }[]; rev: number;
};

/** Zahl an „Admin“ und „Meldungen“; „!“, wenn nichts offen, aber der Versand gestört ist. */
export function meldeBadge(k: { offen: number; stoerung: boolean } | null | undefined): string | null {
  if (!k) return null;
  return k.offen > 99 ? "99+" : k.offen > 0 ? String(k.offen) : k.stoerung ? "!" : null;
}

/** Üblicher Port zur Verschlüsselung – nur, solange noch der übliche der alten eingetragen ist. */
export function portFuer(neu: string, alt: string, port: number): number {
  const ueblich: Record<string, number> = { starttls: 587, tls: 465, keine: 25 };
  return port === ueblich[alt] ? ueblich[neu] ?? port : port;
}

export const kopie = (e: Einstellungen): Einstellungen => ({ ...e, email: { ...e.email }, empfaenger: { ...e.empfaenger } });

const norm = (e: Einstellungen) => JSON.stringify([
  Object.entries(e.email).sort(([a], [b]) => a.localeCompare(b)), e.push, e.basis, e.uhrzeit,
  Object.entries(e.empfaenger).filter(([, v]) => v.trim()).sort(([a], [b]) => a.localeCompare(b))]);
export const geaendert = (a: Einstellungen, b: Einstellungen) => norm(a) !== norm(b);

/** Vorschlag für die Basisadresse: so, wie LLMitMir gerade geöffnet ist. */
export const basisVorschlag = (origin: string, pathname: string) => `${origin}/${pathname.split("/")[1] || ""}`.replace(/\/$/, "");

/** Fehler des Versands in Worten. Der Server schickt nur das feste Wort, nie den Text des Mailservers. */
export function fehlerText(code: string): string {
  switch (code) {
    case "anmeldung": return t("Der Mailserver lehnt Benutzer oder Passwort ab.");
    case "verbindung": return t("Der Mailserver ist nicht erreichbar oder antwortet nicht. Server, Port und Verschlüsselung prüfen.");
    case "zertifikat": return t("Das Zertifikat des Mailservers ist ungültig oder passt nicht zum Namen.");
    case "verschluesselung": return t("Die Verschlüsselung passt nicht zum Mailserver. Port und Verschlüsselung prüfen.");
    case "absender": return t("Der Mailserver lehnt die Absenderadresse ab.");
    case "empfaenger": return t("Der Mailserver lehnt eine Empfängeradresse ab.");
    case "server": return t("Der Mailserver hat die Nachricht nicht angenommen.");
    case "geraet": return t("Home Assistant konnte die Push-Nachricht nicht senden.");
    default: return t("Unbekannter Fehler beim Versand.");
  }
}

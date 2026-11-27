// Ergebnis der Zugangsprüfung für das Popup: Stufe, Überschrift, Grund und nächster Schritt.
// Reine Logik ohne Oberfläche (frontend/test/credresult.test.ts); die Meldung selbst kommt vom Server (credcheck.py).
import { t, tb } from "./i18n";

export type Level = "wait" | "ok" | "warn" | "err";
export interface Outcome { level: Level; title: string; reason: string; next: string; }

/** Ablaufdatum JJJJ-MM-TT als TT.MM.JJJJ – eindeutig in jeder Sprache (kein 02/12 für den 2. Dezember oder den 12. Februar). */
export function fmtDay(iso: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(iso || ""));
  return m ? `${m[3]}.${m[2]}.${m[1]}` : String(iso || "");
}
const day = fmtDay;

/** Nächster Schritt zu einer fehlgeschlagenen Prüfung – aus Status und Wortlaut der Meldung. */
export function nextStep(check: { status?: number | null; message?: string }): string {
  const m = String(check.message || "");
  const s = check.status ?? 0;
  if (/fehlt das Recht|lacks the permission/.test(m)) return t("Erzeuge einen neuen Token mit den fehlenden Rechten und trage ihn hier ein.");
  if (s === 401 || s === 407 || /abgelehnt|zurückgezogen|abgelaufen|revoked|expired|rejected/.test(m))
    return t("Prüfe Benutzername, Passwort bzw. Token – oder erzeuge einen neuen und trage ihn hier ein.");
  if (s === 403) return t("Dem Zugang fehlen Rechte im Zielsystem. Gib ihm die nötigen Rechte oder nimm einen anderen Zugang.");
  if (s >= 500) return t("Der Dienst meldet einen Fehler. Versuche es später noch einmal.");
  if (s === 404 || /Keine Verbindung|Zeitüberschreitung|DNS|TLS|Port/.test(m))
    return t("Prüfe die Adresse und ob Home Assistant den Server erreichen kann.");
  return t("Prüfe die Angaben und drücke danach „Jetzt prüfen“.");
}

/**
 * Einordnung für das Popup. ``check`` ist das gespeicherte Ergebnis (ok, message, status), ``expiry`` das Ablaufdatum des
 * Zugangs ({date, days, expired, soon}). Ohne Ergebnis läuft die Prüfung noch.
 */
export function outcome(check: { ok?: boolean; message?: string; status?: number | null } | null | undefined,
                        expiry?: { date?: string; expired?: boolean; soon?: boolean } | null): Outcome {
  if (!check) return { level: "wait", title: t("Prüfe den Zugang …"), reason: t("LLMitMir meldet sich mit einer harmlosen Leseanfrage an – sie liest nichts und ändert nichts."),
    next: t("Du kannst das Fenster schließen; das Ergebnis steht danach in der Liste.") };
  const reason = tb(check.message);
  if (!check.ok) return { level: "err", title: t("Der Zugang funktioniert nicht"), reason, next: nextStep(check) };
  if (expiry?.date && (expiry.expired || expiry.soon))
    return { level: "warn", title: expiry.expired ? t("Der Zugang ist abgelaufen") : t("Der Zugang läuft bald ab"), reason,
      next: t("Erzeuge rechtzeitig einen neuen Token und ersetze ihn hier – der alte gilt nur bis {d}.", { d: day(expiry.date) }) };
  return { level: "ok", title: t("Der Zugang funktioniert"), reason, next: "" };
}

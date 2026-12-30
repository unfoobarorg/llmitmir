// „Neu“-Linie im Chat: vor dem ersten Eintrag, der seit dem letzten Blick dazukam. Logik ohne DOM (newline.test.ts).
// Alle Zeiten stammen vom Server (created, ended, last_seen), die Uhr des Geräts spielt keine Rolle.
import { silentAssistant } from "./toolgroups";

/** Wann ein Eintrag fertig war. Läuft er noch, ist er auf jeden Fall neu. Antworten beginnen oft vor dem letzten Blick
 *  („Denkt nach …“) und werden danach fertig; dafür speichert agent.py `ended`. */
function doneAt(m: any): number {
  if (m.streaming || m.status === "running") return Infinity;
  return Number(m.ended) || (Number(m.created) || 0) + (Number(m.ms) || 0) / 1000;
}

/** Id des ersten neuen Eintrags oder "" – auch dann, wenn alles neu ist (nie geöffneter Chat): Die Linie trennt
 *  Gelesenes von Neuem, ganz oben hätte sie keinen Sinn. Eigene Nachrichten zählen nicht als neu. */
export function firstNew(msgs: any[], lastSeen: number | undefined): string {
  if (!lastSeen || !msgs?.length || !((Number(msgs[0].created) || 0) <= lastSeen)) return "";
  const m = msgs.find((x, i) => i > 0 && x.id && x.role !== "user" && x.name !== "zwischenprompt_einordnen"
    && !silentAssistant(x) && doneAt(x) > lastSeen);
  return m?.id || "";
}

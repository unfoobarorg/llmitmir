// Kennt LLMitMir das Limit des Anbieters für den Schlüssel? Reine Logik ohne Browser (getestet in frontend/test/keylimit.test.ts).
// Das Limit stammt aus den Antwort-Kopfzeilen `x-ratelimit-*` (z. B. SAIA: Anfragen je Stunde und Tag, Server: provider.py).
// Schickt der Anbieter sie nicht, ist `known` falsch – dann wird nichts geraten.

export function keyLimitInfo(u: any): { known: boolean; hour: boolean; day: boolean } {
  const lim = u?.key_limits || {};
  const has = (per: string) => Number(lim[`limit_requests_${per}`]) > 0;
  const hour = has("hour"), day = has("day");
  return { known: hour || day, hour, day };
}

// Herkunft einer Karte aus einer Teilaufgabe: welche Namen oben auf der Karte stehen und wohin jeder führt.
// Ohne Lit, damit frontend/test es ohne Browser prüfen kann.

/** Namen und Chat-IDs der Teilaufgaben, aus denen eine Freigabe kommt – aus Sicht des Chats ``here``.
 *  Zwei Ebenen: ``chain`` = [A, B], ``chat_id`` = C, ``sub_path`` = [Name B, Name C]. In A stehen B und C, in B nur C.
 *  Ohne ``sub_path`` (ältere Freigaben, eine Ebene) nur die Teilaufgabe selbst. */
export function subPath(p: any, here: string, fallback: string): [string, string][] {
  const chain: string[] = p?.chain || [];
  const path: string[] = p?.sub_path?.length ? p.sub_path : [p?.sub_title || fallback];
  const ids: string[] = p?.sub_path?.length ? [...chain.slice(1), p.chat_id] : [p?.chat_id];
  const from = chain.indexOf(here);
  const start = from > 0 ? from : 0;
  return path.slice(start).map((name, i) => [name, ids.slice(start)[i]]);
}

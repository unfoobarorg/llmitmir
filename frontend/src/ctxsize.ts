// Kontextgröße, gegen die die Belegung eines Chats gerechnet wird – ohne Browser (getestet).
//
// Der Server schreibt nach jedem Modellaufruf `usage.context_max` (Größe des Modells, das gerade geantwortet hat)
// und seit dem Modellwechsel auch `usage.context_model`. Wählt die Person ein anderes Modell, gilt sofort dessen
// Größe; vorher stand bis zum nächsten Aufruf noch die Größe des alten Modells da.

export interface ChatUsage { context?: number; context_max?: number; context_model?: string }

/** Größe für die Anzeige: die vom Server für genau dieses Modell gemeldete (die ist frischer, etwa nach einer
 * gelernten Grenze), sonst die Größe des gewählten Modells aus der Modellliste, sonst die zuletzt gemeldete. */
export function contextMax(cu: ChatUsage | null | undefined, model: string, modelMax = 0): number {
  const reported = Number(cu?.context_max) || 0;
  if (reported && cu?.context_model && cu.context_model === model) return reported;
  return Number(modelMax) || reported;
}

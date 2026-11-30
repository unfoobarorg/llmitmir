// Eigene Hintergrundbilder: laden (mit Anmeldung, daher als Blob), merken und für Zeilen bereithalten.
// Zeilen fragen `imageUrl(id)`; solange ein Bild noch lädt, ist die Antwort "" (dann gibt es noch keinen Hintergrund) und
// beim Eintreffen meldet sich der Store („change“), sodass alles neu gezeichnet wird.
import { store } from "./api";

const urls = new Map<string, string>();
const loading = new Set<string>();
const failed = new Set<string>();

export function imageUrl(id: string): string {
  const u = urls.get(id);
  if (u) return u;
  if (!loading.has(id) && !failed.has(id) && store.api) {
    loading.add(id);
    store.api.fileUrl("background", "img", `${id}.webp`).then(url => { urls.set(id, url); }, () => { failed.add(id); })
      .finally(() => { loading.delete(id); store.changed(); });
  }
  return "";
}

/** Ein Bild wurde gelöscht: URL freigeben. */
export function forgetImage(id: string) {
  const u = urls.get(id);
  if (u) URL.revokeObjectURL(u);
  urls.delete(id); failed.delete(id);
}

/**
 * Bild für den Upload vorbereiten: auf höchstens `edge` Pixel verkleinern (der Server prüft und kodiert danach noch
 * einmal selbst) und als base64 liefern – so bleibt der Upload klein und passt in eine WebSocket-Nachricht.
 */
export async function prepareUpload(file: File, edge = 1024): Promise<{ name: string; data: string }> {
  const bmp = await createImageBitmap(file).catch(() => null);
  if (!bmp) throw new Error("Das Bild lässt sich nicht lesen");
  const k = Math.min(1, edge / Math.max(bmp.width, bmp.height));
  const c = document.createElement("canvas");
  c.width = Math.max(1, Math.round(bmp.width * k)); c.height = Math.max(1, Math.round(bmp.height * k));
  c.getContext("2d")!.drawImage(bmp, 0, 0, c.width, c.height);
  bmp.close?.();
  const blob: Blob | null = await new Promise(r => c.toBlob(r, "image/webp", 0.82));
  if (!blob) throw new Error("Das Bild lässt sich nicht lesen");
  const bytes = new Uint8Array(await blob.arrayBuffer());
  let bin = "";
  for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return { name: file.name.replace(/\.[^.]+$/, "").slice(0, 60), data: btoa(bin) };
}

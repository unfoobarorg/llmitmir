// Modale Fenster (<dialog> im Top-Layer) sicher öffnen und offen halten – eine Stelle für alle Fenster.
// Wird ein Element im DOM umgehängt, nimmt der Browser seinen Dialog aus dem Top-Layer, lässt aber `open` stehen: Das Fenster
// steht dann als gewöhnliches Element unter der App, verlängert die Seite und lässt sie scrollen. Das passiert von außen:
// - Passwortmanager schieben das letzte Element von `body` vor ihr eigenes Menü (Fenster an `document.body`),
// - Home Assistant nimmt das Panel aus einem länger verborgenen Tab heraus und hängt es später wieder ein (lm-popup).
// StayModal holt den Dialog danach zurück. Ohne Lit und ohne Browser prüfbar (frontend/test/modal.test.ts).

/** Geöffnete Dialoge, zuletzt geöffneter hinten. Nötig, damit ein zurückgeholtes Popup nicht über seiner Rückfrage liegt. */
const stack: HTMLDialogElement[] = [];

/** Liegt der Dialog wirklich im Top-Layer? Kennt der Browser `:modal` nicht, zählt `open`. */
export const isModal = (d: Element): boolean => { try { return d.matches(":modal"); } catch { return !!(d as HTMLDialogElement).open; } };

function open(d: HTMLDialogElement) {
  // `open` ohne Top-Layer: showModal() würde werfen. Attribut weg statt close() – das meldete „close“ und schlösse das Fenster.
  if (d.open) d.removeAttribute("open");
  try { d.showModal(); } catch { d.setAttribute("open", ""); }  // ohne Unterstützung wenigstens sichtbar (fest im Bild, dialogCss)
}

/** Einen <dialog> als Modal öffnen. Ist er schon modal offen, passiert nichts. */
export function showModal(d: HTMLDialogElement | null | undefined) {
  if (!d || (d.open && isModal(d))) return;
  for (let i = stack.length - 1; i >= 0; i--) if (stack[i] === d || !stack[i].open) stack.splice(i, 1);
  stack.push(d);
  open(d);
}

/** Nach dem Umhängen: den noch offenen Dialog wieder ins Top-Layer holen. Was später geöffnet wurde, bleibt darüber. */
export function restoreModal(d: HTMLDialogElement | null | undefined) {
  if (!d || !d.open || isModal(d)) return;
  const at = stack.indexOf(d);
  const above = at < 0 ? [] : stack.slice(at + 1).filter(x => x.isConnected && x.open && isModal(x));
  open(d);
  for (const x of above) lift(x);
}

/** Einen modalen Dialog nach ganz oben holen: herausnehmen und an derselben Stelle wieder einsetzen. Nur showModal() noch
 *  einmal aufzurufen reicht nicht überall – was schon im Top-Layer liegt, darf der Browser dort an seinem Platz lassen. */
function lift(d: HTMLDialogElement) {
  d.parentNode?.insertBefore(d, d.nextSibling);
  open(d);
}

type Host = { addController(c: any): void; renderRoot?: ParentNode | null };

/** Lit-Controller: hält das eine <dialog> eines Elements modal, auch wenn das Element umgehängt wird. */
export class StayModal {
  constructor(private host: Host) { host.addController(this); }
  hostConnected() { restoreModal(this.host.renderRoot?.querySelector("dialog")); }
}

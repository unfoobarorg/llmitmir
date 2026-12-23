// Gezielter DOM-Abgleich für laufende Antworten: Das neue (bereits gesäuberte) Markdown-HTML wird auf den vorhandenen
// DOM-Baum übertragen, statt ihn zu ersetzen. Unveränderte Knoten bleiben bestehen – damit bleiben Hover, Fokus,
// Textauswahl, Kopierknopf, Aufklapp-Zustand und „Kopiert“ erhalten, und ein Klick geht nicht zwischen mousedown und
// mouseup verloren. Reine DOM-Logik ohne Lit (und ohne Säuberung: die steht vorher in ui.ts), damit sie testbar bleibt.

/** Klassen, die nur durch Bedienung entstehen (Aufklappen, „Kopiert“) und beim Abgleich nicht verschwinden dürfen. */
const STATE_CLASSES = ["open", "done"];
/** Attribute, die der Klick-Handler an Codeblock-Bedienelementen setzt (Aufklapp-Animation, ARIA). */
const STATE_ATTRS = ["style", "aria-expanded"];

const tokens = (v: string | null) => (v || "").split(/\s+/).filter(Boolean);

/** Gehört das Element zur Codeblock-Bedienung (Rahmen, Körper, Knöpfe), deren Zustand der Klick-Handler setzt? */
function isCodeUi(el: Element): boolean {
  return tokens(el.getAttribute("class")).some(c => c.startsWith("md-code"));
}

function syncAttrs(from: Element, to: Element) {
  const keep = isCodeUi(from);
  for (const name of to.getAttributeNames()) {
    const want = to.getAttribute(name) as string;
    if (keep && STATE_ATTRS.includes(name)) continue;
    if (keep && name === "class") {
      const have = tokens(from.getAttribute("class"));
      const next = [...tokens(want), ...have.filter(c => STATE_CLASSES.includes(c) && !tokens(want).includes(c))].join(" ");
      if (from.getAttribute("class") !== next) from.setAttribute("class", next);
      continue;
    }
    if (from.getAttribute(name) !== want) from.setAttribute(name, want);
  }
  for (const name of from.getAttributeNames()) {
    if (to.hasAttribute(name)) continue;
    if (keep && STATE_ATTRS.includes(name)) continue;
    from.removeAttribute(name);
  }
}

/** Kinder von `from` so umbauen, dass sie `to` entsprechen. `to` wird dabei geleert (Knoten wandern nach `from`). */
export function morphChildren(from: Node, to: Node): void {
  const target = Array.from(to.childNodes);
  for (let i = 0; i < target.length; i++) {
    const want = target[i];
    const have = from.childNodes[i];
    if (!have) { from.appendChild(want); continue; }
    if (have.nodeType !== want.nodeType || have.nodeName !== want.nodeName) { from.replaceChild(want, have); continue; }
    if (want.nodeType === 1) {
      syncAttrs(have as Element, want as Element);
      morphChildren(have, want);
    } else if (have.nodeValue !== want.nodeValue) {
      have.nodeValue = want.nodeValue;
    }
  }
  while (from.childNodes.length > target.length) from.removeChild(from.lastChild as Node);
}

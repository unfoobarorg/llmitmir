// Warum ein Chat seine Datenklasse hat, als ein kurzer Satz fürs Abzeichen im Chatkopf: reine Logik, ohne Browser getestet.
// Anzeige: chatklasse.ts.
import { t } from "./i18n";
import { ausloeser, type Quelle, type Stand } from "./klassenlogik";

export function quelleText(q: Quelle): string {
  switch (q.art) {
    case "projekt": return t("Projekt „{n}“", { n: q.name });
    case "zugang": return t("Zugang „{n}“", { n: q.name });
    case "datei": return t("hochgeladene Datei");
    case "netz": return t("Seite im eigenen Netz „{n}“", { n: q.name });
    case "kachel": return t("Kachel „{n}“", { n: q.name });
    case "homeassistant": return "Home Assistant";
    case "werkzeug": return t("Werkzeug „{n}“", { n: q.name });
    default: return t("Aufgabe „{n}“", { n: q.name });
  }
}

/** Höchstens drei Quellen, der Rest als Zahl. */
export const quellenListe = (quellen: Quelle[]): string =>
  quellen.slice(0, 3).map(quelleText).join(", ") + (quellen.length > 3 ? `, ${t("{n} weitere", { n: quellen.length - 3 })}` : "");

/** `projekt`: Name des Projekts, in dem der Chat liegt. Andere Projekte hat er nur nachgeschlagen. */
function satz(q: Quelle, k: string, projekt: string): string {
  const p = { k, n: q.name };
  switch (q.art) {
    case "projekt": return projekt && q.name === projekt ? t("Dieser Chat ist {k}, weil er zum Projekt „{n}“ gehört.", p)
      : t("Dieser Chat ist {k}, weil er Daten aus dem Projekt „{n}“ enthält.", p);
    case "zugang": return t("Dieser Chat ist {k}, weil er den Zugang „{n}“ nutzt.", p);
    case "datei": return t("Dieser Chat ist {k}, weil eine hochgeladene Datei als {k} zählt.", p);
    case "netz": return t("Dieser Chat ist {k}, weil er eine Seite im eigenen Netz gelesen hat ({n}).", p);
    case "kachel": return t("Dieser Chat ist {k}, weil er Daten der Kachel „{n}“ enthält.", p);
    case "homeassistant": return t("Dieser Chat ist {k}, weil er Home Assistant genutzt hat.", p);
    case "werkzeug": return t("Dieser Chat ist {k}, weil er das Werkzeug „{n}“ genutzt hat.", p);
    default: return t("Dieser Chat ist {k}, weil er Daten der Aufgabe „{n}“ enthält.", p);
  }
}

/** `k`: Bezeichnung der Klasse. `lokal`: Der Chat nimmt nur lokale Modelle an. */
export function klassenGrund(s: Stand, k: string, lokal: boolean, projekt = ""): string {
  if (!s.klasse) return t("Dieser Chat hat noch keine eingestuften Daten berührt.");
  const [erste, ...rest] = ausloeser(s);
  return [erste ? satz(erste, k, projekt) : t("Dieser Chat ist {k}.", { k }),
    rest.length ? t("Außerdem: {q}.", { q: quellenListe(rest) }) : "",
    s.personenbezogen ? t("Er enthält personenbezogene Daten.") : "",
    lokal ? t("Hier antworten nur lokale Modelle.") : ""].filter(Boolean).join(" ");
}

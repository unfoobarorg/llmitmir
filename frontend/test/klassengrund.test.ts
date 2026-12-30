// Der Satz am Abzeichen im Chatkopf (frontend/src/klassengrund.ts)
import { test } from "node:test";
import assert from "node:assert/strict";
import { klassenGrund } from "../src/klassengrund";
import type { Quelle, Stand } from "../src/klassenlogik";
import { setLang } from "../src/i18n";

const q = (art: Quelle["art"], name = "", klasse: Quelle["klasse"] = "intern"): Quelle => ({ art, name, klasse });
const stand = (quellen: Quelle[], mehr: Partial<Stand> = {}): Stand => ({ klasse: "intern", personenbezogen: false, quellen, ...mehr });

test("Ein Auslöser: ein Satz mit Grund und Folge", () => {
  assert.equal(klassenGrund(stand([q("netz", "wiki.example.org")]), "intern", true),
    "Dieser Chat ist intern, weil er eine Seite im eigenen Netz gelesen hat (wiki.example.org). Hier antworten nur lokale Modelle.");
  assert.equal(klassenGrund(stand([q("homeassistant")]), "intern", true),
    "Dieser Chat ist intern, weil er Home Assistant genutzt hat. Hier antworten nur lokale Modelle.");
});

test("Eigenes Projekt und nachgeschlagenes Projekt", () => {
  const s = stand([q("projekt", "Planung")]);
  assert.match(klassenGrund(s, "intern", true, "Planung"), /weil er zum Projekt „Planung“ gehört\./);
  assert.match(klassenGrund(s, "intern", true, "Webseite"), /weil er Daten aus dem Projekt „Planung“ enthält\./);
  assert.match(klassenGrund(s, "intern", true), /weil er Daten aus dem Projekt „Planung“ enthält\./);
});

test("Weitere Auslöser stehen dahinter, niedrigere Klassen nicht", () => {
  const s = stand([q("projekt", "Webseite", "oeffentlich"), q("kachel", "Wert"), q("zugang", "Ablage"), q("datei"), q("aufgabe", "A"), q("werkzeug", "x")],
    { personenbezogen: true });
  assert.equal(klassenGrund(s, "intern", true), "Dieser Chat ist intern, weil er Daten der Kachel „Wert“ enthält. "
    + "Außerdem: Zugang „Ablage“, hochgeladene Datei, Aufgabe „A“, 1 weitere. Er enthält personenbezogene Daten. Hier antworten nur lokale Modelle.");
});

test("Ohne Klasse, ohne bekannten Auslöser, öffentlich", () => {
  assert.equal(klassenGrund(stand([], { klasse: null }), "", false), "Dieser Chat hat noch keine eingestuften Daten berührt.");
  assert.equal(klassenGrund(stand([], { klasse: "vertraulich" }), "vertraulich+", true), "Dieser Chat ist vertraulich+. Hier antworten nur lokale Modelle.");
  assert.equal(klassenGrund(stand([q("projekt", "Webseite", "oeffentlich")], { klasse: "oeffentlich" }), "öffentlich", false, "Webseite"),
    "Dieser Chat ist öffentlich, weil er zum Projekt „Webseite“ gehört.");
});

test("Auf Englisch ist jede Art übersetzt", () => {
  setLang("en");
  try {
    for (const art of ["projekt", "zugang", "aufgabe", "datei", "netz", "kachel", "homeassistant", "werkzeug"] as const) {
      const text = klassenGrund(stand([q(art, "X"), q(art, "Y")], { personenbezogen: true }), "internal", true);
      assert.match(text, /^This chat is internal because .*\. Also: .*\. It contains personal data\. Only local models answer here\.$/);
    }
  } finally { setLang("de"); }
});

// Rückfragen vom Server auf dem ganzen Weg: api.ts reicht sie unverändert durch, das Panel teilt sie auf und übersetzt
// jeden Punkt. Dass es zu jedem Punkt eine Übersetzung gibt, prüft tests/test_policyadmin.py an den echten Texten.
import { test } from "node:test";
import assert from "node:assert/strict";
import { Api } from "../src/api";
import { confirmText } from "../src/autosave";
import { punkte } from "../src/policylogic";
import { setLang, tb } from "../src/i18n";

const EIN = ["Achtung: 1 von 3 Personen haben kein lokales Modell. Ihre Chats mit internen Daten bekommen dann keine Antwort mehr",
  "Ab der Datenklasse „intern“ antworten nur noch lokale Modelle, externe werden abgelehnt",
  "Heute ohne Datenklasse: Projekte 4, eigene Zugänge 2, Konnektoren 1",
  "Datenschutz und Mitbestimmung (Betriebs- bzw. Personalrat) sollten vorher geklärt sein"];
const AUS = ["Die Vorgaben gelten dann für niemanden mehr", "Code-Sessions, geplante Aufgaben und Werkbank stehen wieder allen offen"];

const fehler = async (code: string, message: string): Promise<any> => {
  const api = new Api({ connection: { sendMessagePromise: async () => { throw { code, message }; } } });
  return api.ws("x").then(() => assert.fail("Fehler erwartet"), (e: any) => e);
};

test("Rückfrage mit mehreren Punkten: jeder Punkt ganz auf Englisch", async () => {
  setLang("en");
  try {
    for (const liste of [EIN, AUS]) {
      const e = await fehler("confirm", "Bitte bestätigen: " + liste.join("; "));
      const teile = punkte(e.message).map(x => tb(x));
      assert.equal(teile.length, liste.length);
      teile.forEach((x, i) => { assert.notEqual(x, liste[i]); assert.doesNotMatch(x, /[äöüß„]|\b(und|der|die|für|ohne)\b/); });
    }
    const e = await fehler("confirm", "Bitte bestätigen: den Zugang für externe Modelle freigeben; Passwort oder Token des Zugangs ersetzen");
    const frage = confirmText(e.message);
    assert.match(frage, /^Really .*, .*\?$/);
    assert.doesNotMatch(frage, /[äöüß„]|Zugang/);
    // ganze Fragen bleiben ganze Fragen, ohne „Really“ davor
    const ganz = async (x: string) => confirmText((await fehler("confirm", "Bitte bestätigen: " + x)).message);
    assert.equal(await ganz("Seiten im eigenen Netz lockern? Danach dürfen auch externe Modelle diese Daten verarbeiten."),
      "Relax “Pages in your own network”? After that, external models may process this data too.");
    assert.equal(await ganz("Zulassungsliste einschalten? Danach sind 3 nicht zugelassene Modelle nicht mehr wählbar."),
      "Turn on the approval list? After that, 3 unapproved models can no longer be chosen.");
    // andere Fehler übersetzt weiter api.ts
    assert.equal((await fehler("invalid", "Die Vorgaben gelten dann für niemanden mehr")).message, "The limits then no longer apply to anyone");
  } finally { setLang("de"); }
});

test("Betreiber eines weitergeleiteten Modells auf Englisch", () => {
  setLang("en");
  try {
    assert.equal(tb("einem kommerziellen Anbieter (weitergeleitet über SAIA (GWDG / KISSKI))"), "a commercial provider (forwarded via SAIA (GWDG / KISSKI))");
    assert.equal(tb("einem kommerziellen Anbieter (weitergeleitet über den Hauptanbieter)"), "a commercial provider (forwarded via the main provider)");
  } finally { setLang("de"); }
});

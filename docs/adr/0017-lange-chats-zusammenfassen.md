---
status: vorgeschlagen
datum: 2026-11-30
entscheidung: Projektinhaber
---

# 0017: Lange Chats automatisch zusammenfassen statt still zu kürzen

## Ausgangslage

`agent.py: api_messages()` hält den Verlauf bei rund 75 % des Kontexts. Wird ein Chat länger, kürzt
`_fit_context()` still: erst alte Werkzeugergebnisse, dann die ältesten Nachrichten. Das Modell vergisst damit Ziel,
Entscheidungen und Fakten vom Anfang, ohne dass die Person es merkt. Lokale Modelle über den Hauptanbieter haben oft
kleine Kontextfenster, dort passiert das im Alltag. Dazu arbeiten Modelle nach Erfahrung des Projektinhabers schon ab
60–70 % Füllung merklich schlechter.

Für den Modellwechsel gibt es seit ADR 0010 eine Zusammenfassung (`role: "summary"`): Sie ersetzt beim Bauen der
Anfrage die älteren Nachrichten, die Originale bleiben im Chat. ADR 0010 beschränkt das ausdrücklich auf den Wechsel
auf ein kleineres Modell; wächst ein Chat ohne Wechsel, wird weiter gekürzt.

Gewünscht ist dasselbe Verhalten wie bei Claude: Wird der Kontext voll, fasst LLMitMir den älteren Verlauf zusammen.

## Entscheidungstreiber

- Nichts geht unbemerkt verloren; die Person sieht weiter den ganzen Chat.
- Das Modell soll möglichst nicht im „wird dümmer“-Bereich arbeiten.
- Kein neuer Datenweg nach außen (Regeln aus ADR 0010 gelten weiter).
- Vorhersehbare Kosten: kein überraschender bezahlter Aufruf.
- Messbar: Das Monitoring der Kontextauslastung zeigt, wie oft zusammengefasst wird.

## Optionen

1. Automatisch zusammenfassen ab einer Schwelle, mit demselben Mechanismus wie beim Modellwechsel.
2. Die Person fragen, sobald der Kontext voll wird („Älteren Verlauf zusammenfassen?“).
3. Weiter still kürzen, nur deutlicher anzeigen (Hinweis „neuen Chat beginnen“).

## Entscheidung

Vorschlag: **Option 1, automatisch ab einer Schwelle, ein Mechanismus mit dem Modellwechsel.** Offene Punkte stehen
als Fragen in `_vorbereitung/unterchats/kontext-monitoring.md` (außerhalb des Repos); dieser Abschnitt wird nach der
Antwort des Projektinhabers angepasst.

- **Auslöser:** Vor jedem Modellaufruf eines Laufs (wo heute `maybe_summarize` prüft): Liegt der Verlauf, mit einer
  vorhandenen Zusammenfassung gerechnet, über der Schwelle, fasst LLMitMir zusammen, höchstens einmal je Lauf.
  Schwelle ist die „Wird dümmer“-Schwelle aus dem Monitoring (Admin, Standard 60 %).
- **Wer:** das Modell des Chats. Ist es kostenpflichtig, das kostenlose Modell des Hauptanbieters mit dem größten
  Kontext, aus der Sicht für externe Modelle (wie ADR 0010). Der Aufruf zählt zum Kontingent der Person bzw. zum
  Aufgaben-Schlüssel.
- **Was bleibt wörtlich:** wie ADR 0010: der Auftrag einer Teilaufgabe und die letzten Runden bis 25 % des Kontexts.
- **Kette:** Wird es wieder zu lang, arbeitet die neue Zusammenfassung die alte ein.
- **Sichtbar:** eine aufklappbare Zeile im Chat, Status „Fasst älteren Verlauf zusammen …“, keine Rückfrage.
- **Kennzeichnung:** Die Nachricht `summary` bekommt `why: "switch" | "auto"`; das Monitoring zählt beide getrennt.
- **Fehlschlag:** kürzen wie bisher, nächster Versuch im nächsten Lauf.
- **Abschalten:** Admin-Schalter „Lange Chats zusammenfassen“ (Standard an).

Damit gilt der Satz aus ADR 0010 „Automatisch wird nur direkt nach einem Wechsel … zusammengefasst“ nicht mehr; alle
übrigen Regeln aus ADR 0010 (Sicht, Datenfluss, Kosten beim Wechsel) bleiben.

### Folgen

- Gut, weil ältere Inhalte als Zusammenfassung erhalten bleiben und das Modell seltener im vollen Bereich arbeitet.
- Gut, weil keine neue Technik nötig ist: `summarize()`, die Nachricht `summary` und ihre Anzeige gibt es schon.
- Schlecht, weil jedes Zusammenfassen ein zusätzlicher Aufruf mit dem älteren Verlauf ist (Zeit, Kontingent).
- Schlecht, weil eine Zusammenfassung Einzelheiten verliert. Die Originale bleiben im Chat; ein größeres Modell
  bekommt wieder den vollen Verlauf, wenn er passt.
- Schlecht, weil die Schwelle auf geschätzten Zahlen beruht (Kontextgröße, Tokenizer).

### Überprüfung

- `tests/test_modelswitch.py`: Auslöser über der Schwelle, nicht darunter, mit vorhandener Zusammenfassung gerechnet,
  höchstens einmal je Lauf, `why` gesetzt.
- `tests_ha`: Ein langer Chat ohne Wechsel bekommt eine Zusammenfassung, das Modell sieht Zusammenfassung und letzte
  Runden, das Monitoring zählt „auto“. Ausgeschaltet wird gekürzt wie bisher.
- Im Betrieb: Admin → Kontextauslastung zeigt Anteil gekürzter Aufrufe und Zahl der Zusammenfassungen je Modell.

## Vor- und Nachteile der Optionen

### Option 1: automatisch ab Schwelle

- Gut, weil die Person nichts tun muss und nichts unbemerkt verschwindet.
- Gut, weil derselbe Weg wie beim Modellwechsel (eine Stelle, ein Test).
- Schlecht, weil zusätzliche Aufrufe ohne Rückfrage entstehen.

### Option 2: vorher fragen

- Gut, weil die Person jeden Zusatzaufruf sieht.
- Schlecht, weil die Rückfrage mitten in einer Werkzeugkette oder bei geplanten Aufgaben niemand beantworten kann.

### Option 3: weiter kürzen, deutlicher anzeigen

- Gut, weil keine Zusatzaufrufe.
- Schlecht, weil das Modell weiter still vergisst; genau das soll sich ändern.

---
status: vorgeschlagen
datum: 2026-11-29
entscheidung: Projektinhaber
---

# 0010: Verlauf beim Modellwechsel zusammenfassen: wer fasst zusammen, was darf hinein, wann gilt es

## Ausgangslage

Der Verlauf eines Chats gehört keinem Modell. `agent.py: api_messages()` baut ihn bei jedem Aufruf neu für das
aktuelle Modell und hält ihn bei rund 75 % von dessen Kontext. Wechselt die Person mitten im Chat auf ein Modell mit
kleinerem Kontext, fielen bisher still die ältesten Nachrichten weg. Gewünscht ist stattdessen eine Rückfrage mit
passenden Modellen und auf Wunsch eine Zusammenfassung des älteren Verlaufs.

Eine Zusammenfassung ist neuer Text, den ein Modell aus dem Verlauf schreibt. Damit stellen sich zwei Fragen:

1. **Datenfluss:** Für externe Modelle ersetzt LLMitMir Ergebnisse von Zugängen, die nicht für externe Modelle
   freigegeben sind, und Daten, die eine Datenregel nur dem Hauptanbieter erlaubt. Schreibt ein internes Modell die
   Zusammenfassung aus dem vollen Verlauf, stehen diese Inhalte in eigenen Worten darin. Der Filter greift dann nicht
   mehr, wenn die Zusammenfassung später an ein externes Modell geht. Umgekehrt darf ein externes Ausgangsmodell nicht
   den ungefilterten Verlauf bekommen, nur weil das Zielmodell intern ist.
2. **Kosten:** Die Zusammenfassung ist ein zusätzlicher Aufruf mit dem ganzen älteren Verlauf. Ist das zusammenfassende
   Modell kostenpflichtig, kostet er Geld.

## Entscheidungstreiber

- Kein Weg, auf dem gesperrte Daten über eine Zusammenfassung zu einem externen Modell gelangen.
- Gute Zusammenfassung: Das Modell braucht einen Kontext, der den älteren Verlauf fasst.
- Vorhersehbare Kosten, kein überraschender bezahlter Aufruf.
- Nichts geht verloren: Die Person sieht weiter den ganzen Chat.

## Optionen

1. Das Ausgangsmodell fasst zusammen, aus der Sicht des strengeren der beiden Modelle.
2. Immer ein kostenloses Modell des Hauptanbieters mit großem Kontext fasst zusammen, aus dem vollen Verlauf.
3. Das Zielmodell fasst selbst zusammen, in Stücken.

## Entscheidung

Gewählt: **Option 1: Das Ausgangsmodell fasst zusammen, aus der Sicht des strengeren Modells**, weil es den Verlauf
schon kennt und meist den größeren Kontext hat, und weil die strengere Sicht keinen neuen Datenweg nach außen öffnet.
Die Person hat das am 27.11.2026 im Konzept bestätigt (Fragen Q5, Q6, Q8, Q12).

- Zusammenfassen tut das **Ausgangsmodell**. Ist es nicht nutzbar (überlastet, entzogen) oder extern bei einem Chat
  mit internen Daten, übernimmt das kostenlose Modell des Hauptanbieters mit dem größten Kontext.
- Die Eingabe ist der Verlauf **mit den Filtern für externe Modelle, sobald eines der beiden Modelle extern ist**
  (dieselben Regeln wie in `api_messages()`: gesperrte Zugänge, Datenregeln, Geheimnisse). Der Systemprompt des Chats
  geht nicht mit.
- Die Zusammenfassung ist eine eigene Nachricht `role: "summary"` mit der Sicht, aus der sie entstand (`view`:
  `intern` oder `extern`). Eine interne Zusammenfassung geht nie an ein externes Modell. Dann kürzt LLMitMir wie bisher.
- Sie wird nur genutzt, wenn der volle Verlauf nicht passt. Die Originalnachrichten bleiben im Chat; die letzte Runde
  bleibt wörtlich.
- Automatisch wird nur direkt nach einem Wechsel auf ein Modell mit kleinerem Kontext zusammengefasst, nicht wenn ein
  Chat ohne Wechsel wächst.
- Der Aufruf zählt wie jeder andere zum Verbrauch und Tageskontingent der Person. Ist das zusammenfassende Modell
  kostenpflichtig, sagt das Popup das vorher.

### Folgen

- Gut, weil kein neuer Datenweg nach außen entsteht und die Zusammenfassung von dem Modell kommt, das den Verlauf kennt.
- Gut, weil der Rückweg auf ein großes Modell wieder den vollen Verlauf bekommt.
- Schlecht, weil ein Wechsel zwischen intern und extern hin und zurück zwei Zusammenfassungen brauchen kann.
- Schlecht, weil ein kostenpflichtiges Ausgangsmodell einen bezahlten Zusatzaufruf macht (wird angesagt).
- Schlecht, weil die Prüfung auf geschätzten Zahlen beruht (Kontextgröße vom Admin oder aus einer Liste, Tokenizer
  verschieden). Deshalb rechnet LLMitMir mit 15 % Abstand und warnt nur, statt zu sperren.

### Überprüfung

`tests/test_modelswitch.py` (Passt-Prüfung, Vorschläge, Schnitt, Sichten, Bitte ans Modell) und
`tests_ha/test_modelswitch.py`: Das Ausgangsmodell fasst zusammen, das kleine Modell bekommt Zusammenfassung und
letzte Runde, der Rückweg den vollen Verlauf. Ein Ergebnis aus einem gesperrten Zugang fehlt in der Sicht für ein
externes Modell. Ohne Wechsel wird nicht zusammengefasst.

## Vor- und Nachteile der Optionen

### Option 1: Ausgangsmodell, strengere Sicht

- Gut, weil das Modell den Verlauf schon kannte und meist einen großen Kontext hat.
- Gut, weil kein Modell mehr sieht als vorher.
- Schlecht, weil ein externes Ausgangsmodell den gefilterten Verlauf zusammenfasst, also weniger weiß.

### Option 2: Immer ein kostenloses Modell des Hauptanbieters

- Gut, weil nie Kosten entstehen.
- Schlecht, weil aus dem vollen Verlauf eine Zusammenfassung entsteht, die später an ein externes Modell gehen könnte
  (oder eine eigene Filterregel bräuchte).
- Schlecht, weil das Modell den Verlauf vorher nicht kannte und schwächer sein kann.

### Option 3: Das Zielmodell fasst in Stücken zusammen

- Gut, weil kein zweites Modell beteiligt ist.
- Schlecht, weil mehrere Aufrufe nötig sind und ein kleines Modell schlechter zusammenfasst.

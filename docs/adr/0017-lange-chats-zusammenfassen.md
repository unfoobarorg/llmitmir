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

Gewählt: **Option 1, automatisch ab einer einstellbaren Schwelle, ein Mechanismus mit dem Modellwechsel.** Der
Projektinhaber hat die Fragen am 30.11.2026 beantwortet (1: Schwelle nach Recherche vorschlagen, einstellbar;
3b; sonst die Empfehlungen).

- **Schwelle:** 70 % des Kontexts, im Admin einstellbar 50–75 % (*Admin → Kontextauslastung → Lange Chats*). Grund:
  Claude Code (je nach Version ca. 75–95 %, inzwischen einstellbar), Codex (90 %) und Roo Code (100 %) fassen spät
  zusammen, aber mit großen Fenstern. Lokale Werkzeuge (LM Studio, Ollama) schneiden standardmäßig nur ab. Messungen
  (NoLiMa, RULER, „Context Rot“) zeigen, dass viele Modelle schon bei 32k Tokens deutlich nachlassen. Über 75 % kürzt
  LLMitMir ohnehin, und Antwort und Werkzeugergebnisse brauchen Platz. Die Monitoring-Schwelle „wird dümmer“ (Standard
  60 %) bleibt eine eigene Einstellung.
- **Auslöser:** Vor jedem Modellaufruf eines Laufs (wo `maybe_summarize` prüft), höchstens einmal je Lauf. Gerechnet
  wird mit dem Verlauf, so wie er mitgehen würde (mit vorhandener Zusammenfassung), plus Systemprompt und Werkzeugen
  vom letzten Aufruf (Session Rail). Ein Wechsel auf ein kleineres Modell fasst wie bisher sofort zusammen (ADR 0010).
  Zusammengefasst wird nur, wenn der wörtliche Verlauf seit der letzten Zusammenfassung mehr als ein Viertel des
  Kontexts ausmacht (so viel bleibt ohnehin wörtlich). Sonst füllen Systemprompt und Werkzeuge ein kleines Modell
  allein, und jeder Lauf fasste erneut zusammen, ohne etwas zu gewinnen.
- **Wer:** immer das Modell des Chats, auch wenn es kostenpflichtig ist (3b). Ist es nicht nutzbar, das kostenlose
  Modell des Hauptanbieters mit dem größten Kontext (wie ADR 0010). Der Aufruf zählt zum Kontingent der Person bzw.
  zum Aufgaben-Schlüssel; ein kostenpflichtiges Modell kostet Geld (steht in der Admin-Einstellung).
- **Was bleibt wörtlich:** wie ADR 0010: der Auftrag einer Teilaufgabe und die letzten Runden bis 25 % des Kontexts.
- **Kette:** Wird es wieder zu lang, arbeitet die neue Zusammenfassung die alte ein. Keine Obergrenze.
- **Gilt für:** jedes Modell, dessen Kontext nicht größer ist als der, für den sie entstand (Feld `ctx`). Ein größeres
  Modell bekommt wieder den vollen Verlauf, solange er passt.
- **Sichtbar:** aufklappbare Zeile „Älterer Verlauf zusammengefasst“, Status „Fasst den älteren Verlauf zusammen …“,
  keine Rückfrage. Auch in der einfachen Ansicht (dort die kurze Zeile wie beim Wechsel).
- **Kennzeichnung:** Die Nachricht `summary` hat `why: "switch" | "auto"` und `ctx`; das Monitoring zählt beide getrennt.
- **Fehlschlag:** kürzen wie bisher, nächster Versuch im nächsten Lauf.
- **Abschalten:** Admin-Schalter „Lange Chats zusammenfassen“ (Standard an), nichts je Person.

Damit gilt der Satz aus ADR 0010 „Automatisch wird nur direkt nach einem Wechsel … zusammengefasst“ nicht mehr; alle
übrigen Regeln aus ADR 0010 (Sicht, Datenfluss) bleiben.

### Folgen

- Gut, weil ältere Inhalte als Zusammenfassung erhalten bleiben und das Modell seltener im vollen Bereich arbeitet.
- Gut, weil keine neue Technik nötig ist: `summarize()`, die Nachricht `summary` und ihre Anzeige gibt es schon.
- Schlecht, weil jedes Zusammenfassen ein zusätzlicher Aufruf mit dem älteren Verlauf ist (Zeit, Kontingent).
- Schlecht, weil eine Zusammenfassung Einzelheiten verliert. Die Originale bleiben im Chat; ein größeres Modell
  bekommt wieder den vollen Verlauf, wenn er passt.
- Schlecht, weil die Schwelle auf geschätzten Zahlen beruht (Kontextgröße, Tokenizer).

### Überprüfung

- `tests/test_modelswitch.py`: Schwelle, Systemprompt und Werkzeuge mitgerechnet, wann eine Zusammenfassung gilt, Bitte
  ans Modell. `tests/test_ctxstats.py`: Einstellung.
- `tests_ha/test_modelswitch.py`: Ein langer Chat ohne Wechsel bekommt eine Zusammenfassung vom eigenen Modell, das
  Modell sieht Zusammenfassung und neuere Runden, das Monitoring zählt „auto“, der nächste Lauf nutzt sie ohne neuen
  Aufruf. Ausgeschaltet wird gekürzt wie bisher.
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

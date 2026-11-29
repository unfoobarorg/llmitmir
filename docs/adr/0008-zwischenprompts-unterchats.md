---
status: vorgeschlagen
datum: 2026-11-27
entscheidung: Projektinhaber
---

# 0008: Gemeinsame Warteschlange je Chat, Teilaufgaben im Hintergrund auf zwei Ebenen

## Ausgangslage

Bisher sieht das Modell eine Nachricht, die während eines Laufs geschrieben wird, erst nach dem Lauf. Ein Hauptchat, der
Teilaufgaben startet, bleibt blockiert, bis alle fertig sind, und Teilaufgaben gibt es nur auf einer Ebene. Gewünscht
sind Zwischenprompts mit sichtbarer Entscheidung, ein sofort wieder nutzbarer Hauptchat und eine zweite Ebene
(A → B → C). Das ändert die Laufschleife und das gespeicherte Datenmodell der Chats. Außerdem entstehen Modellaufrufe
ohne neue Eingabe der Person, was Kosten verursacht.

## Entscheidungstreiber

- Zwischenprompts mit sichtbarer Entscheidung; Teilaufgaben, nach deren Start der Hauptchat sofort wieder frei ist;
  Meldungen von Teilaufgaben nach demselben Prinzip wie Zwischenprompts.
- Höchstens zwei Ebenen, Austausch nur zwischen direkt verbundenen Ebenen.
- Kosten und Rate-Limits: Anbieter antworten bei zu vielen gleichzeitigen Anfragen mit 429, die Limits unterscheiden
  sich je Person.
- Freigaben bleiben immer bei der Person.
- Logik HA-frei und testbar; bestehende Chats bleiben ohne Umstellung lesbar.

## Optionen

1. Zwei getrennte Wege: Zwischenprompts in der Warteschlange, Meldungen von Teilaufgaben weiter gesondert,
   Teilaufgaben synchron.
2. Eine gemeinsame Reihe je Chat, Einordnung durch das laufende Modell an jeder Schrittgrenze, Teilaufgaben im
   Hintergrund mit Autostart des Elternchats, fest zwei Ebenen.
3. Wie 2, aber ein eigenes, sparsames Modell ordnet vor dem Einschleusen ein.

## Entscheidung

Gewählt: **Option 2: gemeinsame Reihe, laufendes Modell entscheidet, Teilaufgaben im Hintergrund**. Eine Logik genügt
für beide Arten von Einträgen. Nur das laufende Modell kennt die Aufgabe, also braucht es keinen Extra-Aufruf. Und nur
Teilaufgaben im Hintergrund machen den Hauptchat sofort frei.

Kernpunkte:

- Eingeschleust wird zwischen zwei Schritten, nie mitten in einer Antwort. Das Modell ordnet mit
  `zwischenprompt_einordnen` ein: eingebaut, Aufgabe geändert oder danach. Ordnet es nicht ein, gilt „danach“, und am
  Ende kommt eine Erinnerung.
- Die Reihe des Chats (`queued`) nimmt Zwischenprompts und Meldungen von Teilaufgaben auf. Rückfragen kommen zuerst,
  der Rest in der Reihenfolge des Eingangs.
- Teilaufgaben melden „braucht Aktion“ (Rückfrage) und „fertig“ an den direkten Elternchat. Ein Chat startet von
  selbst, wenn eine vom Modell gestartete Teilaufgabe fertig ist oder eine Rückfrage hat. Mit
  `unterchat_warten` wartet er gezielt, wenn er ein Ergebnis für den nächsten Schritt braucht.
- Freigabe-Karten erscheinen in allen Chats der Kette (A, B, C). Freigeben kann nur die Person. Eine neue Nachricht
  überspringt nur die Freigaben des eigenen Chats.
- „Stopp“ hält nur den eigenen Lauf an, „Alle anhalten“ den ganzen Baum.
- Grenzen (gleichzeitig, je Antwort im Hauptchat, je Antwort in einer Teilaufgabe, Modellaufrufe je Teilaufgabe)
  haben einen Standard im Code, einen Standard im Admin und Ausnahmen je Person.
- Ein Regler „Wie gern aufteilen?“ im Admin gilt zentral. Optional stellt er sich bei Modellen mit kleinem
  Kontextfenster eine Stufe höher (nur beim Hauptanbieter).
- Das alles gilt zuerst nur in der Expertenansicht. In der einfachen Ansicht bleibt der bisherige Ablauf: synchron
  und auf einer Ebene.

### Folgen

- Gut, weil der Hauptchat sofort nutzbar ist und eine testbare Reihe zwei Sonderwege ersetzt. Außerdem lassen sich
  die Grenzen an die echten Rate-Limits je Person anpassen.
- Gut, weil die Kontexte kleiner bleiben, was bei lokalen Modellen mit kleinem Kontextfenster wichtig ist.
- Schlecht, weil der Autostart Modellaufrufe ohne neue Eingabe auslöst. Kontingent und Monatslimit gelten zwar, aber
  der Verbrauch ist schwerer vorherzusehen.
- Schlecht, weil sich das Datenmodell erweitert (`root_id`, `sub.ebene`, `sub.hintergrund`, Meldungen in `queued`).
  Ältere Versionen lesen neue Chats nur teilweise. Annahme: Nach einem Downgrade gehen wartende Meldungen verloren.
- Schlecht, weil sich einfache Ansicht und Expertenansicht unterschiedlich verhalten, bis die einfache Ansicht
  nachzieht.

### Überprüfung

- `tests/test_warteschlange.py` prüft Reihe, Einordnung, Ebenen, Grenzen, Freigabe-Kette und dass sich die Plätze
  nicht gegenseitig blockieren.
- `tests_ha/test_zwischenprompts.py` prüft den Zwischenprompt im Lauf, „danach“ mit Erinnerung, die unveränderte
  einfache Ansicht, den Autostart, die zweite Ebene, das Warten und das Anhalten.
- Das Verhalten ist in `docs/TEILAUFGABEN.md` beschrieben, die Werkzeuge stehen in `docs/WERKZEUGE.md`.

## Vor- und Nachteile der Optionen

### Option 1: getrennte Wege, synchron

- Pro: wenig Umbau.
- Contra: Der Hauptchat bleibt blockiert, die Logik gibt es doppelt, und die Anforderungen sind nicht erfüllt.

### Option 2: gemeinsame Reihe, laufendes Modell entscheidet, im Hintergrund

- Pro: eine Logik, kein Extra-Aufruf, der Hauptchat ist frei.
- Contra: größerer Umbau der Laufschleife. Das Modell muss das Einordnungswerkzeug zuverlässig nutzen, sonst greift
  der Rückfall „danach“.

### Option 3: ein eigenes Modell entscheidet

- Pro: Die Entscheidung ist schon vor dem nächsten Schritt sichtbar.
- Contra: ein Extra-Aufruf je Eintrag (Kosten, Rate-Limit). Das Modell kennt den Lauf nicht und entscheidet deshalb
  schlechter.

## Offene Fragen

- Werte für die Stufen des Reglers und für „kleiner Kontext“ nach Tests mit lokalen Modellen prüfen.
- Zusammenspiel mit Limits je Modellgruppe (eigenes ADR).
- Ob und wann die einfache Ansicht Zwischenprompts mit sichtbarer Entscheidung übernimmt (zweite Ebene dort nicht).

## Weitere Informationen

- Ergänzt die bestehenden Teilaufgaben (`docs/TEILAUFGABEN.md`, `custom_components/llmitmir/subchats.py`).
- Neu bewerten, wenn die einfache Ansicht nachzieht oder die Limits je Modellgruppe kommen.

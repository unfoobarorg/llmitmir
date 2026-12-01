---
status: vorgeschlagen
datum: 2026-12-01
entscheidung: Projektinhaber
---

# 0020: Nachrichten im Namen der Person nur über das Popup senden

## Ausgangslage

Seit ADR 0015 gibt es das Popup „Nachricht schreiben“: Die Person prüft und sendet selbst. Will dagegen das Modell im
Chat senden (`mail_send`, `matrix_send`), entscheidet eine Freigabe-Karte. „Bearbeiten“ öffnet dort zwar das Popup
(Ergänzung in ADR 0015), doch daneben gab es mehrere Wege ohne Popup oder ganz ohne Karte:

1. „Immer erlauben“ an der Karte – danach sendet das Modell ohne Karte.
2. Dauerfreigabe `mail_send`/`matrix_send` = erlauben in den Einstellungen, im Projekt oder in einer Teilaufgabe.
3. Im Sprachgespräch gilt ein einmaliges „Ja“ für den Rest des Gesprächs.
4. Geplante Aufgaben mit `mail_send` in ihren Freigaben senden unbeaufsichtigt.
5. „Einmal erlauben“ an der Karte sendet den Text des Modells, ohne dass die Person ihn im Popup gesehen hat.

Außerdem schrieb das Modell auf „Schreib eine Nachricht an …“ oft nur einen Entwurf in den Chat, statt das Werkzeug
aufzurufen. Dicht waren schon: der Auto-Modus (Nachrichten fragen immer, ADR 0012), „nur lesen“ und das
Zugriffsprotokoll.

Regel des Nutzers (01.12.2026): Jede Nachricht, die mit den Zugängen einer Person in ihrem Namen gesendet wird, geht
durch das Popup und wird dort von der Person selbst abgesendet. „Sende eine Nachricht an XY“ soll direkt das Popup
öffnen.

## Entscheidungstreiber

- Nichts geht in fremdem Namen raus, das die Person nicht im Popup gesehen und selbst abgeschickt hat.
- Eine Regel, keine Ausnahmen: alle Ansichten, Projekte, Teilaufgaben, Sprachgespräch, Auto-Modus.
- Wenig neuer Code: Popup, Freigabe-Karte und die Antwort `edit` (ADR 0015) gibt es schon.
- Rechte, Zugriffsprotokoll und Prüfungen beim Senden bleiben dieselben wie bisher.

## Optionen

1. Wie bisher, nur „Immer erlauben“ für Sendewerkzeuge entfernen.
2. Sendewerkzeuge senden nie direkt: Der Aufruf öffnet das Popup, die Karte im Chat kennt nur „Nachricht öffnen“ und
   „Verwerfen“, keine Dauerfreigabe gilt. Geplante Aufgaben legen nur einen Entwurf ab.
3. Werkzeuge `mail_send`/`matrix_send` für das Modell ganz entfernen; das Modell schreibt nur Entwürfe in den Chat.

## Entscheidung

Gewählt: **Option 2**, weil sie alle fünf Wege schließt, die Bedienung vereinfacht (das Popup kommt von selbst) und
den vorhandenen Weg über die Karte (`permission/answer` mit `edit`) wiederverwendet.

Im Einzelnen:

1. **Aufruf = Popup.** `mail_send`/`matrix_send` (`messages.SEND_TOOLS`) stellen eine Karte mit `popup` und der
   Vorbelegung (`editable`: Kanal, Zugang, Empfänger bzw. Raum, Betreff, Text, Anhänge). Zeigt ein Gerät den Chat (bzw.
   seinen Hauptchat), öffnet sich dort das Popup von selbst, einmal je Karte und Gerät (nach dem Neuladen wieder).
   Andere Geräte zeigen nur die Karte und bekommen die Push-Nachricht wie bei jeder Freigabe.
   Die Karte im Chat bietet nur „Nachricht öffnen“ und „Verwerfen“. Anhänge des Modells stehen fest im Popup und gehen
   mit.
2. **Senden nur per Klick im Popup** („Annehmen + Versenden“, 10 s Rückgängig). Das beantwortet die Karte mit `edit`;
   das Werkzeug sendet einmal mit den Feldern aus dem Popup, über denselben Weg mit Zugriffsprotokoll. Andere Antworten
   als `edit`, `deny` und `skip` lehnt das Backend an diesen Karten ab (`messages.POPUP_ANSWERS`).
3. **Ergebnis an das Modell:** unverändert gesendet, bearbeitet gesendet (mit dem gesendeten Text) oder verworfen
   (`messages.DISCARDED`: nicht noch einmal senden, außer die Person bittet darum).
4. **Keine Dauerfreigabe** für Sendewerkzeuge: Einstellungen, Projekt, Teilaufgabe, Sprachgespräch und geplante
   Aufgaben gelten nicht (`permission_for` gibt immer „fragen“, `task_write_allowed` ohne sie). In den Listen der
   Freigaben tauchen sie nicht mehr auf (`confirm` in den Werkzeug-Metadaten). Eine Gruppen- oder Zugangskarte gibt es
   davor nicht; das Popup zeigt Kanal und Zugang fest, der Klick ist die Freigabe. Hat die Person den Zugang in diesem
   Chat ausdrücklich abgelehnt, bleibt es dabei.
5. **Geplante Aufgaben** senden nie. Der Aufruf legt den Entwurf in den Verlauf (`vorlage` am Werkzeugschritt, Text
   `messages.TASK_DRAFT`); „Entwurf öffnen und selbst senden“ öffnet das Popup vorbelegt, die Person sendet selbst
   (`message/send`, ADR 0015). Anhänge gehen auf diesem Weg nicht mit; das Popup sagt das.
6. **Prompt:** Bei „schreib/sende eine Nachricht an …“ ruft das Modell sofort das Werkzeug auf, statt den Entwurf in den
   Chat zu schreiben (`messages.SEND_PROMPT`, nur in Chats mit E-Mail- oder Matrix-Werkzeugen).
7. **Sprachgespräch:** „Ja“ gibt nicht frei, sondern beendet das Gespräch und zeigt den Chat, wo sich das Popup öffnet;
   „Nein“ verwirft.
8. **Popup mit ✕ geschlossen:** Die Karte bleibt offen und holt das Popup zurück; erst „Ablehnen“/„Verwerfen“ verwirft.
   Antwortet die Person an einem anderen Gerät oder läuft die Karte ab, meldet das noch offene Popup das und sendet nicht.
9. Gilt in Experten- und einfacher Ansicht und für Karten aus Teilaufgaben (das Popup öffnet sich im Hauptchat).

Rückfragen, vom Nutzer am 01.12.2026 entschieden (jeweils wie vorgeschlagen):

- Popup mit ✕ geschlossen: Die Karte bleibt offen, „Nachricht öffnen“ holt das Popup zurück; erst „Ablehnen“ verwirft (Punkt 8).
- Keine Zugangskarte vor dem Popup: Das Popup zeigt den Zugang fest, der Klick auf Senden ist die Freigabe (Punkt 4).
- Einfache Ansicht: gleiche Regel, das Popup öffnet sich dort genauso (Punkt 9).
- Anhänge: fest mit Namen im Popup, sie gehen mit (Punkt 1).
- Vom Hauptchat bestätigt: Gespeicherte Dauerfreigaben für `mail_send`/`matrix_send` werden ignoriert und tauchen in
  keiner Liste mehr auf (Punkt 4). Das Popup öffnet sich nur auf Geräten, die den Chat zeigen; sonst gibt es Karte und
  Push (Punkt 1).

### Folgen

- Gut, weil keine Nachricht mehr ohne die Person rausgeht, egal über welchen Weg das Modell es versucht.
- Gut, weil „Sende … an …“ jetzt direkt im Popup landet, mit Schreibstil und Rückgängig.
- Schlecht, weil geplante Aufgaben keine Nachrichten mehr selbst verschicken können (z. B. ein wöchentlicher Bericht per
  Mail); dafür gibt es weiter `notify` an das eigene Gerät.
- Schlecht, weil vorhandene Dauerfreigaben für Sendewerkzeuge ohne Hinweis wirkungslos werden.
- Schlecht, weil eine Karte ohne offenes Gerät bis zum Zeitablauf (Standard eine Stunde) wartet.

### Überprüfung

- `tests/test_messages.py`: Sendewerkzeuge, erlaubte Antworten, Anhänge, Prompt.
- `tests_ha/test_nachrichten.py`: Popup trotz Dauerfreigaben und Sprachgespräch, „einmal“/„immer“ abgelehnt, einmal
  gesendet, Verwerfen sendet nichts, geplante Aufgabe legt nur einen Entwurf ab.
- `frontend/test/message.test.ts`: Popup öffnet sich einmal je Karte und Gerät, Entwurf einer Aufgabe, Anhänge.

## Vor- und Nachteile der Optionen

### Option 1: nur „Immer erlauben“ entfernen

- Pro: kleinste Änderung.
- Contra: Einstellungen, Projekt, Sprachgespräch, Aufgaben und „Einmal erlauben“ ohne Popup blieben offen.

### Option 2: Aufruf öffnet das Popup, keine Dauerfreigabe

- Pro: eine Regel für alle Wege, vorhandene Bausteine.
- Contra: unbeaufsichtigtes Senden aus Aufgaben entfällt.

### Option 3: Sendewerkzeuge für das Modell entfernen

- Pro: am einfachsten zu prüfen.
- Contra: Die Person müsste jeden Entwurf selbst ins Popup holen; Empfänger und Zugang aus dem Gespräch gingen verloren.

## Offene Fragen

- Aufgaben mit Anhängen: Das Popup kann im freien Modus noch keine Dateien aus dem Verlauf einer Aufgabe mitsenden.
- Einfache Ansicht: Die Karte heißt dort „Ich habe eine Nachricht an … vorbereitet“; ob mehr Erklärung nötig ist, zeigt
  der Test mit Laien.

## Weitere Informationen

Wunsch des Nutzers über den Hauptchat am 01.12.2026 („Ja, mit ADR“). Verwandt: ADR 0012 (Auto-Modus), ADR 0014 (Matrix),
ADR 0015 (Nachrichten und Stilprofil).

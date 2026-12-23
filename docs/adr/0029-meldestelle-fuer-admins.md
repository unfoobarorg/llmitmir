---
# Vorlage nach MADR (Markdown Architectural Decision Records), deutsch.
status: vorgeschlagen
datum: 2026-12-23
entscheidung: Grundsatz am 23.12.2026 festgelegt; Umsetzung und Einzelheiten mit dem Merge Request
---

# 0029: Meldestelle für Admins – fester Text und Link nach außen, eigener Absender

## Status der Abstimmung

Festgelegt am 23.12.2026: eine zentrale Meldestelle, zuerst für Admins, ein eigener Absender, erst E-Mail und dann Matrix,
nach außen nur fester Text und Link, Dringendes sofort und der Rest einmal am Tag. Die Einzelheiten unter „Umsetzung“
(Schwellen, Wiederholungen, Fristen) sind Vorschläge dieses ADR.

## Ausgangslage

Meldungen verschicken bisher einzelne Stellen selbst (`scheduler.py`, `maintenance.py`, `agent.py`), über Push von Home
Assistant und Karten auf der Startseite. Eine gemeinsame Stelle für alle Admins fehlt: Ob ein Anbieter den Schlüssel
ablehnt oder ein neues Modell da ist, steht nur im Log. Push gibt es nur mit Home Assistant; LLMitMir soll sich davon
lösen können.

## Entscheidungstreiber

- Der Weg nach außen funktioniert ohne Home Assistant.
- Datenschutz: Postfächer und Sperrbildschirme sind kein Ort für Namen, Modelle, Projekttitel oder Fehlertexte.
- Keine Flut und keine Schleife, wenn etwas dauerhaft kaputt ist – auch der Versand selbst.
- Neue Auslöser und Kanäle ohne Umbau.

## Betrachtete Optionen

1. **Eigene Meldestelle mit austauschbaren Kanälen, zuerst E-Mail (SMTP).**
2. Versand nur über die Dienste von Home Assistant. Bindet LLMitMir fest daran.
3. Telegram-Bot. Ein externer Dienst, der auch ohne Inhalte sieht, wer wann eine Meldung bekommt.
4. Persönliche Zugänge (E-Mail, Matrix) als Absender. Persönliche Matrix-Zugänge sind nach jedem Neustart gesperrt, und
   ein Konto einer Person soll nicht für LLMitMir sprechen.

## Entscheidung

Option 1. HA-Push bleibt ein abschaltbarer Zusatz.

## Umsetzung

- **Kern** `meldestelle.py`, ohne Home Assistant: Meldungsarten (`ARTEN`) mit fester Kennung, Dringlichkeit und festem
  Satz; Zusammenfassen, Stand offen/erledigt, Versand. **Kanäle** `meldekanaele.py` hinter der Schnittstelle `Kanal`;
  dort liegt auch die einzige Anbindung an Home Assistant (`einrichten`).
- **Nach außen** geht eine `Nachricht`. Sie entsteht nur aus Kennungen der Arten, Sprache und Basisadresse; ein Kanal
  bekommt die Meldung selbst nie. Ein Test prüft jede Art bis zur fertigen E-Mail.
- **Absender**: eigener SMTP-Zugang in der Admin-Konfiguration, Standard aus. Das Passwort wird wie die anderen
  Schlüssel dort gespeichert und nur als „•••“ angezeigt. Bei anderem Server, Port, Benutzer oder anderer
  Verschlüsselung muss es neu eingegeben werden, sonst ginge es an einen fremden Server. Ohne Verschlüsselung ist keine
  Anmeldung möglich. Die Absenderadresse darf nicht zugleich Empfänger sein; ob es wirklich ein Funktionspostfach ist,
  kann LLMitMir nicht prüfen.
- **Zeit**: Eiliges sofort, höchstens eine Nachricht je Person in 15 Minuten; alles andere zur eingestellten Uhrzeit.
- **Neustart**: Je Meldung, Kanal und Person wird sofort gespeichert, was verschickt ist. Bricht LLMitMir genau zwischen
  Versand und Speichern ab, geht die Nachricht noch einmal hinaus, mit derselben Message-ID. Genau einmal lässt sich mit
  SMTP nicht zusichern; im Zweifel lieber einmal doppelt als verloren.
- **Fehler**: höchstens fünf Versuche (Pausen 1, 5, 15 und 60 Minuten), dann Ruhe bis zur nächsten Sammelzeit. Ein
  Fehler des Versands ist nie selbst eine Meldung, er steht als Störung im Admin-Bereich. Gespeichert und geloggt wird
  nur ein festes Wort, nie der Text des Mailservers.
- **Anbieter gestört** (`anbieterwacht.py`): erst nach drei gleichen Befunden über mindestens zehn Minuten. Limits
  (HTTP 429) und abgelehnte Schlüssel einzelner Personen zählen nicht.

## Folgen

- Gut: Weitere Auslöser sind ein Eintrag und ein Aufruf. Ein Matrix-Bot ist eine weitere Klasse.
- Gut: Wer ein Postfach oder Handy mitliest, erfährt nur, dass etwas anliegt.
- Schlecht: Die Nachricht sagt nicht, welcher Anbieter gestört ist. Dafür muss man LLMitMir öffnen.
- Schlecht: Steht LLMitMir oder Home Assistant selbst still, kommt keine Meldung.

## Offen

- Schwellen und Fristen nach den ersten Wochen prüfen.
- Meldungen für alle Personen mit eigener Wahl des Kanals; Matrix-Bot als zweiter Kanal.

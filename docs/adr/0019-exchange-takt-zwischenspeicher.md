---
status: vorgeschlagen
datum: 2026-11-30
entscheidung: Projektinhaber
---

# 0019: Exchange schneller und sparsamer – Takt je Konto, Zwischenspeicher im Arbeitsspeicher, keine harte Grenze

## Ausgangslage

Mail-Aufgaben über Exchange (EWS, GWDG) waren im Alltag zu langsam und liefen in die Drosselung des Servers. Ein
Modell mit Reasoning brauchte für „Mail lesen und Kontext aus früheren Mails holen“ elf Minuten mit sehr vielen Suchen.
Die Analyse (Code-Stand dev `0ca6282`) fand die Ursachen vor allem bei LLMitMir:

- Vor jeder Suche wurde die Feld-Schreibweise des Servers neu geprüft (11 zusätzliche Anfragen), jede Anfrage begann
  mit einem abgelehnten Basic-Versuch, eine Drosselung wurde nicht abgewartet (behoben in `fix/ews-aufrufe`).
- `suche` fand nur Wörter im Betreff, `absender` nur unter den neuesten Treffern, `alle_ordner` fragte jeden Ordner
  einzeln. Das Modell suchte deshalb immer weiter.
- Jede Mail wurde einzeln und als ganze MIME-Datei gelesen, mit der zitierten Vorgeschichte; einen Mailverlauf gab es
  nicht in einem Schritt.

Exchange drosselt je Konto über die **verbrauchte Serverzeit** (ein Budget, das sich wieder auflädt), nicht über die
Zahl der Anfragen. Microsoft nennt die Standardwerte nicht, ein Client kann sie nicht abfragen; gemeldet wird
`ErrorServerBusy` mit `BackOffMilliseconds` (beobachtet: Minuten). Quellen: Recherche vom 30.11.2026 (Microsoft Learn
„EWS throttling in Exchange“, „Search and EWS in Exchange“, „GetConversationItems“, exchangelib).

Nachtrag 01.12.2026: Für den Server aus der Messung hat dessen Betreiber die Werte genannt (Standard der Organisation,
keine eigene Zuordnung des Postfachs): Vorrat (`EwsMaxBurst`) 300 s Serverzeit, Aufladung (`EwsRechargeRate`) 1.800 s
je Stunde, bis zu 27 gleichzeitige Anfragen (`EwsMaxConcurrency`), `EwsCutoffBalance` 0. Gerechnet, nicht gemessen:
Die Aufladung ist 0,5 s Serverzeit je Sekunde. Eine Verbindung, die ohne Pause Anfrage an Anfrage reiht, verbraucht
bis zu 1 s je Sekunde, also netto 0,5 s mehr, als nachkommt – der Vorrat ist dann nach **rund 10 Minuten** leer. Das
passt zu den elf Minuten Suchen vor der Drosselung. Annahme: Antwortzeit ≈ Serverzeit (eher zu hoch geschätzt). Was
`EwsCutoffBalance` 0 genau bewirkt (nur verzögern oder sofort sperren), dokumentiert Microsoft nicht; der Code kommt
mit beidem zurecht.

## Entscheidungstreiber

- Schnell guten Kontext, präzise, ohne ewiges Auslesen; große Aufgaben mit viel Postfach-Kontext bleiben möglich.
- Exchange nicht überlasten – lieber vorausschauend takten als in die Sperre laufen.
- Datenschutz: Mailinhalte nicht zusätzlich dauerhaft speichern.
- Das Konstrukt bleibt: fester Code plus Anleitung im Systemprompt (`selfdoc.py`) und in den Werkzeugbeschreibungen.

## Optionen

1. Nur die Fehler beheben, sonst nichts.
2. Weniger, aber größere Aufrufe (Volltextsuche, Verlauf, Sammel-Lesen), Takt je Konto, Zwischenspeicher nur im
   Arbeitsspeicher, keine harte Grenze.
3. Wie 2, dazu eine feste Obergrenze an Exchange-Aufrufen je Antwort.
4. Lokaler Mail-Index je Person auf der Platte (SyncFolderItems), Suche lokal.

## Entscheidung

Option 2.

- **Weniger Aufrufe**: `mail_list` mit `suche`/`absender` ist eine Volltextsuche des Servers (AQS, `QueryString`) über
  alle Mailordner in **einem** FindItem (mehrere `ParentFolderIds`; ohne Papierkorb, Junk, Entwürfe). Der GWDG-Exchange
  lehnt AQS über mehrere Ordner ab („Shared folder search cannot be performed on multiple folders“, gemessen
  30.11.2026): Dann Volltext je Ordner für Posteingang, Gesendete und die größten Ordner (höchstens 8), alle übrigen in
  einem Aufruf über den Betreff. Kann ein Server gar kein AQS, gilt der alte Weg (Betreff). Beides wird je Server gemerkt. Zeitraum und „ungelesen“
  filtert dann der Client. `mail_read` liest bis zu 20 Mails, je GetItem 10, als Text mit nur dem neuen Teil
  (`UniqueBody`), höchstens 8.000 Zeichen je Mail; `vollstaendig: true` liefert alles (MIME), Anhänge nur auf Wunsch.
  `verlauf: true` holt den ganzen Verlauf mit `GetConversationItems` in einem Aufruf.
- **Takt je Konto** (`ewstakt.py`): eine Anfrage nach der anderen; jede Anfrage wird mit ihrer Dauer im Fenster der
  letzten 5 Minuten gemerkt. Bis zur ersten Bremse gilt ein **Startbudget von 105 s Serverzeit je 5 Minuten**
  (Nachtrag 01.12.2026: dauerhaft tragbar sind beim gemessenen Server 150 s je 5 Minuten, davon 30 % Puffer; normale
  Aufgaben brauchen 5–10 s, eine Schleife wird gebremst, bevor der Vorrat leer ist). Bremst Exchange, gilt 30 % unter
  dem, was im Fenster lag, als Budget, höchstens das Startbudget; vor jeder Anfrage wird gewartet, bis das Fenster
  wieder darunter liegt. Ohne Bremse wächst das Budget alle 15 Minuten um 10 %, bis es wieder beim Startbudget ist.
  Das Startbudget ist eine Konstante (`START_BUDGET`), kein Einstellungsfeld: Andere Server mit kleinerem Vorrat
  bremsen einmal, danach gilt das Gelernte.
  Kurze Wartezeiten (bis 30 s) wartet LLMitMir ab, längere sperren das Konto bis zum Ende der Wartezeit.
  Budget und „gesperrt bis“ werden im EwsStore gespeichert und überdauern einen Neustart – **nur Zahlen und Zeiten**.
- **Eigene Verbindung je Konto**: NTLM meldet eine Verbindung an. Über eine eigene Verbindung je Konto (höchstens eine)
  braucht eine Folgeanfrage keinen neuen Handschlag; über die gemeinsame Session von Home Assistant ginge das nicht
  sicher, weil eine angemeldete Verbindung bei einem anderen Konto landen könnte. Hält ein Server die Anmeldung nicht,
  wird das gemerkt und jede Anfrage wieder angemeldet.
- **Zwischenspeicher nur im Arbeitsspeicher** (`ewscache.py`), je Person und Konto: Ordnerliste und gelesene Mails 15
  Minuten, Suchergebnisse 2 Minuten, höchstens 300 Einträge. Nichts auf der Platte, ein Neustart leert alles. Schreibt
  ein Werkzeug (senden, verschieben, markieren), wird der Speicher des Kontos geleert.
- **Keine harte Grenze** für Exchange-Aufrufe. Gegen Schleifen gilt die bestehende Schrittgrenze des Chats; die
  Expertenansicht zeigt je Werkzeugschritt die Zahl der Exchange-Anfragen und die Wartezeit, die laufende Karte einen
  Hinweis („Exchange bremst – warte 12 s“).
- **Anleitung**: drei Sätze im Systemprompt (erst Verlauf, mehrere Mails auf einmal, wenige gezielte Suchen, bei
  „bremst“ nicht wiederholen), die Einzelheiten in den Beschreibungen von `mail_list` und `mail_read`.
- Nur Exchange/EWS. IMAP bleibt, wie es ist.

## Vor- und Nachteile der Optionen

1. **Nur Fehler beheben**: wenig Aufwand, aber die Suchschleife bleibt (Betreff-Suche, viele Einzelabrufe).
2. **Gewählt**: deutlich weniger Aufrufe und Wartezeit, Inhalte nur kurz im Arbeitsspeicher. Nachteile: Das Budget ist
   eine Näherung (Antwortzeit statt echter Serverzeit); AQS-Ergebnisse hängen vom Suchindex des Servers ab (sehr neue
   Mails evtl. erst nach kurzer Zeit); eine Wartezeit im Takt kann einen Werkzeugschritt verlängern.
3. **Harte Grenze**: schützt vor Ausreißern, bremst aber große Aufgaben aus, die der Projektinhaber ausdrücklich will.
   Die Schrittgrenze reicht als Schutz vor Schleifen.
4. **Lokaler Index**: schnellste Suche, aber Kopien aller Mails auf der Platte (Datenschutz, Speicher, Löschfristen),
   viel Aufwand und ein eigener Abgleich. Zurückgestellt; neu zu entscheiden, falls Option 2 nicht reicht.

## Folgen

- Messung am 30.11.2026 im lokalen Home Assistant mit dem GWDG-Exchange (deepseek-v4.1-flash): Testaufgabe 53 → 40 s,
  Nachfrage, ob eine bestimmte Person geantwortet hat: 143 → 6–10 s, Exchange-Anfragen je Aufgabe von geschätzt ~450
  auf 20–40, keine Bremse; Qualität gleich oder besser. Kleines Modell ohne Reasoning (qwen3-30b-a3b-instruct): sparsam, sucht aber zu
  eng und lief einmal in eine Schleife (der Zwischenspeicher fing über 100 Wiederholungen ab).
- `MaximumBodySize` liest der GWDG-Exchange als Bytes, nicht als KB (Doku): angegeben werden deshalb Bytes.
- Die echten Drosselungswerte des gemessenen Servers dienen seit 01.12.2026 als Startbudget (siehe Entscheidung).
  Spielraum für später: Erlaubt wären mehrere gleichzeitige Anfragen je Konto; LLMitMir bleibt bei einer, weil die
  Werkzeugzeit ohnehin klein ist (2–8 s je Aufgabe).
- 0 Treffer der Volltextsuche sind belastbar; das Ergebnis sagt das dem Modell ausdrücklich, damit kleine Modelle
  nicht mit immer neuen Schreibweisen weitersuchen.
- Rückfallwege (Betreff-Suche, MIME je Mail) bleiben im Code für andere Exchange-Server.
- Eigenes Thema außerhalb von Exchange: Schutz der Agentenschleife gegen identische Wiederholungen.

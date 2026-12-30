---
status: vorgeschlagen
datum: 2026-12-30
entscheidung: Grundsatz am 30.12.2026 festgelegt; Umsetzung und Einzelheiten mit dem Merge Request
---

# 0032: Eingebaute Quellen zählen danach, woher ihre Daten kommen

## Ausgangslage

Projekte, Zugänge und Konnektoren tragen eine Datenklasse ([ADR-0024](0024-datenklassen-und-modellwahl.md)). Eingebaute
Quellen haben keine: Seitenabruf, Dashboards, Home Assistant, Werkbank. Was sie lieferten, hob die Klasse des Chats nicht an
und ging damit auch an externe Modelle.

## Optionen

1. Jede eingebaute Quelle gilt als intern.
2. Es zählt, woher die Daten kommen, festgelegt in einer Regel je Werkzeug.
3. Ein Admin stuft jedes Werkzeug selbst ein.

## Entscheidung

Option 2, nur bei eingeschalteter Gruppen-Policy. Option 1 würde schon nach einer Websuche externe Modelle sperren, Option 3
verlangt viele Entscheidungen, die für alle gleich ausfallen.

| Quelle | Klasse | Lockerbar |
|---|---|---|
| Websuche | hebt nichts an | – |
| Seitenabruf, HTTP-Anfrage: öffentliche Adresse | hebt nichts an | – |
| Seitenabruf, HTTP-Anfrage: eigenes Netz oder Lage unklar | intern | ja |
| HTTP-Anfrage am Server eines benutzten Zugangs | Klasse des Zugangs | – |
| Code-Werkzeuge | höchste Klasse der Ordner der Session, ohne erkennbaren Zugang intern | – |
| Kachel mit Projekt | Klasse des Projekts | – |
| Kachel ohne Projekt | intern | ja |
| Werkbank | hebt nichts an | – |
| Home Assistant | intern | ja |
| Einzelheiten eines Projekts oder einer Aufgabe (`llmitmir_info`) | deren Klasse | – |
| Liste der Projekte, Aufgaben und Kacheln (`llmitmir_info`) | hebt nichts an, zeigt dafür weniger | – |
| Werkzeug ohne Eintrag | intern | nein |

## Umsetzung

- **Eine Tabelle**: `quellenklasse.REGELN` nennt die Regel je Werkzeug. Ein Test verlangt für jedes einen Eintrag.
- **Wirkung**: Der Chat trägt die Klasse, bevor das Ergebnis ein Modell erreicht. Danach gilt das vorhandene Verhalten:
  Externe Modelle werden abgelehnt, ein lokales wird angeboten, der Grund nennt die Quelle.
- **Eigenes Netz** (`netzlage.py`): Als intern zählen private, link-lokale und andere nicht öffentliche Adressen (IPv4 und
  IPv6, auch eingebettete), Namen ohne Punkt und Endungen wie `.local`, `.lan` und `.internal`. Namen werden aufgelöst; eine
  nicht öffentliche Adresse genügt. Schlägt das fehl, gilt intern. Jede Station einer Weiterleitung zählt, auch eine
  Fehlerseite. Die bestehenden Sperren bleiben.
- **Kacheln**: Schreibt ein interner Chat in eine Kachel, merken sich ihre Daten die Klasse, bis sie gelöscht werden. Sonst
  kämen interne Daten über eine Kachel in einem öffentlichen Projekt wieder heraus. Ebenso behält die Meldung einer Aufgabe
  ihre Klasse für den nächsten Lauf.
- **Liste** (`quellenklasse.Sicht`, entschieden am 30.12.2026): Sie zeigt alles bis zur Klasse des Chats. Internes darüber
  steht nur mit Namen da, Vertrauliches nur als Anzahl. Namen interner Einträge dürfen also an externe Modelle gehen. Die Liste
  sagt, dass etwas fehlt. Ein Dashboard zählt wie seine höchste Kachel, ein Skill „Nur für interne Modelle“ wie intern.
- **Lockern**: Unter *Admin → Gruppen-Policy*, für alle, mit Rückfrage und Eintrag im Zugriffsprotokoll. Gelockert heißt: Die
  Quelle hebt nichts mehr an. Schon eingestufte Chats bleiben es. Eine Klasse am Projekt oder Zugang lockert das nie.

## Folgen

- Gut: Websuche und öffentliche Seiten bleiben mit externen Modellen nutzbar, Daten aus dem eigenen Netz nicht.
- Gut: Ein neues Werkzeug ist ohne weiteres Zutun auf der sicheren Seite.
- Schlecht: Die **Werkbank** ist eine Lücke. Ein Befehl kann selbst etwas aus dem eigenen Netz holen, ohne dass der Chat
  intern wird. Schließen lässt sie sich nur über das Netz der Werkbank.
- Schlecht: Interne Dienste mit öffentlicher Adresse erkennt die Prüfung nicht. Für sie hilft ein Zugang mit Datenklasse.
- Schlecht: Ändert ein Name zwischen Prüfung und Verbindung seine Adresse, fällt das nur auf, solange die Verbindung noch
  offen ist.
- Schlecht: Namen interner Projekte und Aufgaben erreichen externe Modelle. Was nicht einmal dem Namen nach hinausgehen soll,
  muss vertraulich sein.

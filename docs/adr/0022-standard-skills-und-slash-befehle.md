---
status: angenommen
datum: 2026-12-04
entscheidung: Projektinhaber
---

# 0022: Standard-Skills (global und je Projekt) und Slash-Befehle im Chat

## Ausgangslage

Skills sind Anleitungen, die das Modell **bei Bedarf** lädt: Im Systemprompt steht ein Verzeichnis (Name und Beschreibung),
den Text holt das Modell mit `skill_load`. Ob es das tut, entscheidet allein das Modell.

Bisherige Praxis am Projekt (Stand `dev`, 04.12.2026):

- Die Skill-Chips auf der Projektseite (`project["skills"]`) wirken **nur zusammen mit „Nur diese Skills anbieten“**
  (`skills_only`). Ohne den Schalter liest kein Code die Auswahl – sie ändert nichts.
- Mit dem Schalter zeigt das Verzeichnis nur die gewählten Skills, und `skill_load`/`skill_file` finden nur sie. Geladen
  wird trotzdem nichts von selbst. Bei wenigen eigenen Skills sieht man daher auch mit Schalter keinen Unterschied.
- Anders als bei „Zugänge“ fehlt auf der Karte jeder Hinweis, was die Auswahl bewirkt.

Anlass (Nutzer, 04.12.2026): „Zwei Skills an, nichts ändert sich.“ Gewünscht: Standard-Skills, die in jedem Chat geladen
sind (global und je Projekt), und Slash-Befehle im Chat wie in Claude Code/Claude Desktop (Skill laden, Ordner hinzufügen,
Compact …) mit Vorschlagsliste beim Tippen von „/“. Slash-Befehle gibt es bisher nur in der globalen Suche (Filter), nicht
im Chat.

## Entscheidungstreiber

- Was man einschaltet, muss spürbar wirken – oder die Oberfläche sagt, was es tut.
- Kosten: Ein geladener Skill kostet bei **jeder** Anfrage Tokens. Das muss sichtbar und begrenzt sein.
- Rechte bleiben wie bisher: „Nur diese Skills“, „Nur für interne Modelle“, gesperrte oder ungeprüfte Skills, Skills mit
  nicht nutzbarer Verbindung (ADR-0021) werden nie geladen.
- Zusammenfassen (ADR-0017) darf einen geladenen Skill nicht wegkürzen.
- Ein Slash-Befehl darf nie versehentlich als Nachricht ans Modell gehen – und normaler Text mit „/“ (Pfade) muss gehen.

## Optionen

Für „Skill ist geladen“:

1. Nur im Verzeichnis hervorheben („für dieses Projekt“), weiter lädt das Modell selbst.
2. Beim Anlegen des Chats ein künstliches `skill_load`-Ergebnis in den Verlauf schreiben.
3. Der Chat merkt sich geladene Skills (`chat["skills_loaded"]`); ihr Text steht bei jeder Anfrage im Systemprompt,
   mit Obergrenze.

Für Slash-Befehle:

A. Freitext, den das Modell deutet.
B. Feste Befehle, die die Oberfläche selbst ausführt (Vorschlagsliste, nichts geht ans Modell).

## Entscheidung

Gewählt: **Option 3 und Option B**, dazu Option 1 als Ergänzung für „verfügbar“.

- **Global:** Einstellungen → Plugins → Skills: je Skill „Bei jedem Chat laden“ (`settings["skills_auto"]`).
- **Projekt:** Karte „Skills“ mit zwei Abschnitten: *Verfügbar* (`skills`, wie bisher, mit „Nur diese anbieten“) und
  *Bei jedem neuen Chat geladen* (`skills_auto`). Verfügbare Skills stehen im Verzeichnis oben mit „für dieses Projekt“ –
  so wirkt die Auswahl auch ohne Schalter. Ein Hinweis auf der Karte erklärt beides.
- **Chat:** Beim Anlegen bekommt der Chat `skills_loaded` = global ∪ Projekt (nur erlaubte, nutzbare Skills). Ihr Text
  steht im Systemprompt unter „Geladene Skills“, höchstens 5 Skills und 30 000 Zeichen zusammen; was darüber liegt, bleibt
  im Verzeichnis. Externe Modelle bekommen nur, was `allowed_skills` erlaubt. Im Kontext-Popup zählt der Teil „Skills“.
  Teilaufgaben erben die geladenen Skills ihres Hauptchats nicht automatisch (eigener Auftrag, weniger Kosten).
- **Slash-Befehle** (nur Oberfläche, deutsch und englisch): `/skill <Name>` (lädt in diesen Chat, bei neuem Chat für den
  ersten Lauf), `/compact` (wie „Session zusammenfassen“), `/ordner` (Code: weiteren Ordner hinzufügen), `/modell <Name>`,
  `/neu`, `/usage`, `/hilfe`. Beim Tippen von „/“ am Anfang erscheint die Liste (Pfeile, Tab/Enter, Escape). Text, der zu
  keinem Befehl passt, geht unverändert als Nachricht.
- Die Logik (Befehle erkennen, Skills zusammenstellen und begrenzen) steht HA-frei in eigenen Modulen mit Tests.

### Folgen

- Gut, weil die Projektauswahl sichtbar wirkt und häufige Anleitungen nicht mehr vom Modell „vergessen“ werden.
- Gut, weil Slash-Befehle schnelle Wege zu vorhandenen Funktionen sind, ohne Modellaufruf.
- Schlecht, weil jeder geladene Skill jede Anfrage teurer macht (Obergrenze, Anzeige im Kontext-Popup).
- Schlecht, weil zwei Felder mehr am Projekt und eins in den Einstellungen; alte Projekte behalten ihr Verhalten.

### Überprüfung

Tests für die Befehlserkennung (`frontend`), für das Zusammenstellen und Begrenzen der geladenen Skills (`tests/`), Blick im
lokalen Home Assistant: Projekt mit „geladen“-Skill → neuer Chat → Kontext-Popup zeigt den Skill-Anteil.

## Vor- und Nachteile der Optionen

### Option 1: Nur hervorheben

- Gut: keine Mehrkosten.
- Schlecht: erfüllt „immer geladen“ nicht; das Modell entscheidet weiter allein.

### Option 2: Künstliches `skill_load` im Verlauf

- Gut: einmalige Kosten, nutzt Caches der Anbieter.
- Schlecht: Zusammenfassen und Modellwechsel kürzen es weg; Änderungen am Skill kommen nicht an.

### Option 3: Im Systemprompt je Anfrage

- Gut: immer aktuell, übersteht Zusammenfassen, einfach zu prüfen.
- Schlecht: Tokens bei jeder Anfrage (begrenzt und sichtbar).

### Option A: Freitext ans Modell

- Gut: nichts zu bauen.
- Schlecht: kostet einen Modellaufruf, unzuverlässig, nicht vorhersehbar.

### Option B: Feste Befehle in der Oberfläche

- Gut: sofort, ohne Kosten, Vorschlagsliste wie gewohnt.
- Schlecht: Befehlsliste muss gepflegt werden.

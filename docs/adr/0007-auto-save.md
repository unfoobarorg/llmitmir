---
status: vorgeschlagen
datum: 2026-11-27
entscheidung: Projektinhaber
---

# 0007: Auto-Save überall, mit Versionsprüfung und Rückfrage nur bei heiklen Änderungen

## Ausgangslage

Bisher sammelten der Admin-Bereich und alle Seiten mit Speicherleiste ihre Änderungen und speicherten sie erst über
„Speichern“: persönliche Einstellungen, Projekte, Aufgaben, Skills, Zugänge, Dashboards und Kacheln. Im Admin gab es
keine Versionsprüfung – speicherten zwei Admins, überschrieb der Letzte still die Änderungen des anderen. Dasselbe galt
für geteilte Projekte und Aufgaben und für eine Person mit zwei Geräten; nur Dashboards prüften eine Version.

Gewünscht ist Auto-Save ohne Speichern-Knopf, ein kurzes „Rückgängig“ und eine Rückfrage nur noch bei heiklen
Änderungen – im Admin und auf allen Seiten. Das ändert, wie sicherheitsrelevante Einstellungen zustande kommen
(Schlüssel, Schutz interner Daten, Schreibrechte von Aufgaben, Löschungen), deshalb dieses ADR.

## Entscheidungstreiber

- Bedienung wie in der Claude-App: Änderungen gelten sofort, kein vergessenes „Speichern“
- Sicherheit: Schlüssel und Schutzfunktionen dürfen sich nicht nebenbei oder halb getippt ändern
- Gleichzeitiges Ändern: Auto-Save speichert viel öfter, stilles Überschreiben wird wahrscheinlicher
- Kein halber Stand bei Feldern, die nur zusammen gültig sind (Zeitplan, Zugang)
- Nachvollziehbarkeit im Zugriffsprotokoll für den Admin, ohne Werte; kein Protokoll persönlicher Einstellungen
  (Datenschutz)

## Optionen

1. Speicherleisten behalten (bisherige Praxis)
2. Auto-Save für alles ohne Rückfragen, nur „Rückgängig“
3. Auto-Save mit Versionsprüfung, „Rückgängig“ für normale Änderungen, Rückfrage für eine feste Liste heikler
   Änderungen, Geheimnisse nur per „Übernehmen“ – eine gemeinsame Schicht für Admin und alle Seiten

## Entscheidung

Gewählt: **Option 3: Auto-Save mit Versionen und Liste heikler Änderungen**, weil sie die gewünschte Bedienung bringt,
heikle Änderungen bewusst hält und die Versionsprüfung stilles Überschreiben verhindert. Eine gemeinsame Schicht
(`frontend/src/autosave.ts`, `custom_components/llmitmir/configrev.py`) sorgt dafür, dass sich alle Seiten gleich
verhalten.

Regeln für alle Seiten:

- Schalter und Auswahl speichern sofort, Text und Zahlen nach 1 s Pause oder beim Verlassen des Feldes.
- Geheimnisse (Schlüssel, Passwörter, Tokens) speichern nur per „Übernehmen“ und mit Rückfrage.
- Neues legt man weiter mit „… anlegen“ an; danach speichert es automatisch.
- Felder, die nur zusammen gültig sind, speichern erst, wenn alles gültig ist; bis dahin sind sie als „noch nicht
  gespeichert“ markiert.
- „Rückgängig“ ist 8 s sichtbar und nimmt die letzte Änderung zurück, mit Zähler bei mehreren (in der einfachen
  Ansicht ohne Zähler). Die Leiste liegt im Top-Layer, also auch über Popups.
- **Heikel** (Rückfrage, kein Rückgängig):
  - Löschen jeder Art, auch einzelner Dateien
  - Geheimnisse ersetzen oder entfernen
  - Admin: Art der API-Schlüssel wechseln, Basis-URL des Hauptanbieters ändern, Konnektor oder Werkbank entfernen,
    sich selbst den Zugriff entziehen
  - Schutz lockern – Admin: „Chats mit internen Daten sperren“ aus, „Zentrale Systemzugänge“ an; Personen: Aufgabe
    bekommt Schreibrechte oder darf im Notfall extern laufen, Projekt erlaubt eine schreibende Aktion ohne Nachfrage,
    „Nie an externe Modelle senden“ aus, Zugang für externe Modelle freigeben
  - Aufbewahrung verkürzen
- **Nicht heikel:** Limits, Preise, Freigaben, Reihenfolge, Namen, Texte, Modell, Zeitplan, Benachrichtigung, Ansicht,
  Sprache.
- **Versionen:** im Admin je Bereich (oberster Schlüssel der Konfiguration), sonst je Objekt (Projekt, Aufgabe, Skill,
  Zugang, Dashboard, Kachel) und für die persönlichen Einstellungen je Person. Bei veralteter Version wird nichts
  gespeichert; die Meldung nennt, wer geändert hat, und der Stand wird neu geladen.
- **Server:** Die Liste der heiklen Änderungen steht nur im Server (`configrev.py`). Er nimmt sie nur mit
  `confirmed: true` an und antwortet sonst mit „bitte bestätigen“; die Oberfläche fragt dann nach. Die Lösch-Befehle
  selbst fragen in der Oberfläche nach.
- **Zugriffsprotokoll:** im Admin wer, wann, welcher Bereich, nie Werte; „Rückgängig“ ist ein eigener Eintrag;
  Speichervorgänge derselben Person im selben Bereich innerhalb von 60 s werden zu einem Eintrag mit Zähler
  zusammengefasst. Persönliche Änderungen werden wie bisher nicht protokolliert.
- **Verzögerte Prüfungen:** Eigene Skills werden 30 s nach der letzten Änderung geprüft, Zugänge 5 s danach und nur,
  wenn sich Adresse, Anmeldung oder Geheimnis geändert haben – keine Fehlanmeldungen mitten beim Tippen.

### Folgen

- Gut, weil nichts mehr ungespeichert verloren geht, niemand still überschrieben wird und heikle Änderungen bewusst
  bleiben; alle Seiten verhalten sich gleich, auch in der einfachen Ansicht.
- Schlecht, weil mehr Speichervorgänge mehr Ereignisse an die offenen Panels schicken (gemildert durch Zusammenfassen
  im Protokoll und verzögerte Prüfungen).
- Schlecht, weil die Liste der heiklen Änderungen bei jeder neuen Einstellung mitgepflegt werden muss.
- Schlecht, weil jeder Speicherweg (`admin/save`, `settings/save`, `project/save`, `task/save`, `skill/save`,
  `credential/save`, Dashboard und Kachel) Teil-Speichern und eine Versionsprüfung braucht.

### Überprüfung

- `tests/test_configrev.py`: Versionen, Zusammenfassen und die Liste der heiklen Änderungen
- `tests_ha/test_autosave.py`: Versionskonflikt je Speicherweg, Ablehnung heikler Änderungen ohne `confirmed`
- `frontend/test/autosave.test.ts`: Warteschlange, „Rückgängig“ und „zusammen gültig“
- Review: Jede neue Einstellung wird im Merge Request als „heikel ja/nein“ eingeordnet.

## Vor- und Nachteile der Optionen

### Option 1: Speicherleisten behalten

- Pro: kein Aufwand, jede Änderung bewusst
- Contra: widerspricht der gewünschten Bedienung; ungespeicherte Änderungen gehen verloren; stilles Überschreiben
  bleibt

### Option 2: Auto-Save ohne Rückfragen

- Pro: am einfachsten zu bedienen
- Contra: Ein Schlüssel, eine Schutzfunktion oder eine Löschung ändert sich durch einen Fehlklick. „Rückgängig“ hilft
  nicht, wenn ein Schlüssel schon ersetzt ist, Daten weg sind oder in den 8 s schon ein Lauf mit Schreibrechten begann.

### Option 3: Auto-Save mit Versionen und Liste heikler Änderungen

- Pro: siehe Entscheidung
- Contra: mehr Aufwand (Versionen in allen Speicherwegen, Warteschlange, Liste)

## Offene Fragen

- Keine inhaltlichen; offen ist nur die Annahme im Merge Request.

## Weitere Informationen

- Benutzersicht: `docs/FUNKTIONEN.md`, Abschnitt Auto-Save.
- Für Limits gibt es kein eigenes ADR: Die Kostenregel (Euro-Monatslimit je Person) bleibt unverändert.

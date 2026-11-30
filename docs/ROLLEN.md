# Rollen & Teams – Datenblatt

*Zurück zu [FUNKTIONEN.md](FUNKTIONEN.md). Entscheidung und Begründung: [ADR-0013](adr/0013-rollen-und-teams.md).*

Dieses Datenblatt beschreibt, welche Daten die Funktion *Rollen & Teams* verarbeitet und wer was sieht. Es soll
Betreibern helfen, die Funktion mit Datenschutz und Interessenvertretung (Betriebsrat, Personalrat) abzustimmen.
**Es ist keine Rechtsberatung.** Ob und wie eine Vereinbarung nötig ist, klärt der Betreiber.

## Kurz

- Die Funktion ist **ausgeschaltet**, bis ein Admin sie bewusst einschaltet (mit Rückfrage).
- Sie speichert, **wer in welcher Einheit ist und wer sie leitet**, und **freie Rollen**. Mehr nicht.
- Eine Leitungsrolle gibt **keinen Zugriff** auf Chats, Projekte, Dateien, Aufgaben, Nutzung oder Kosten anderer.
- Rollen steuern nur, welche **zentralen Skills** und **Pflichtaufgaben** für eine Person gelten.
- Pflichtaufgaben laufen **als die Person** und melden ihr Ergebnis **nur ihr**.

## Welche Daten

| Daten | Wo | Wer pflegt | Wie lange |
|---|---|---|---|
| Einheiten (Name, Ebene, übergeordnete Einheit) | Admin-Einstellungen | Admin | bis der Admin sie ändert |
| Mitglieder, Leitungen, Stellvertretungen | Admin-Einstellungen (HA-Benutzer-IDs) | Admin | bis der Admin sie ändert |
| Freie Rollen mit Mitgliedern | Admin-Einstellungen | Admin | bis der Admin sie ändert |
| Pflichtaufgaben (Definition) | Admin-Einstellungen | Admin | bis der Admin sie ändert |
| Lauf einer Pflichtaufgabe (Chat, Ergebnis) | Speicher der Person | – | wie ihre übrigen Aufgaben-Läufe |
| Verbrauch je Pflichtaufgabe (Anfragen, Tokens je Tag) | Speicher der Person | – | 14 Tage |
| Änderungen an Rollen & Teams (wer, wann, welcher Bereich) | Zugriffsprotokoll | – | Aufbewahrung des Protokolls |

## Wer sieht was

- **Admin:** die ganze Organisation, alle Rollen und Pflichtaufgaben, Hinweise (z. B. Einheit ohne Leitung). Kosten und
  Nutzung sieht der Admin wie bisher.
- **Jede Person:** ihre Stammeinheit mit Leitungen und Mitgliedern, die Einheiten, die sie selbst leitet, wohin sie
  berichtet (mit den Leitungen dort), ihre Rollen und alle Skills und Pflichtaufgaben, die für sie gelten.
- **Leitungen:** dasselbe wie jede Person. Keine Daten der Mitglieder, keine Auswertung, keine Statistik.

## Technische Schranken

- Rollen fließen nur in die Auswahl zentraler Skills und Pflichtaufgaben ein; keine Rechteprüfung leitet aus einer
  Rolle einen Zugriff ab (Test: `tests_ha/test_rollen_teams.py`).
- Pflichtaufgaben nutzen nur Modelle des Hauptanbieters, nie externe, auch nicht als Notfall.
- Die Person kann eine Pflichtaufgabe nicht ändern; sie ordnet nur ihre eigenen Zugänge zu. Der Admin sieht diese
  Zugänge nicht.
- Weitergabe von Informationen an Vorgesetzte gibt es mit dieser Funktion **nicht**. Sie kommt erst mit einem späteren
  Baustein (Team- & Gruppen-Connector) und dann nur mit Freigabe der Person, ohne automatische Freigabe.

## Hinweise für Betreiber

- Zusammenfassungen über die Arbeit von Beschäftigten, die an Vorgesetzte gehen, können als technische Einrichtung zur
  Leistungs- oder Verhaltenskontrolle gelten. Je nach Arbeitgeber kommen das Betriebsverfassungsrecht, das
  Personalvertretungsrecht von Bund oder Land und das Datenschutzrecht für Beschäftigtendaten in Betracht.
- Vor dem Einschalten klären: Zweck, betroffene Personen, wer Rollen pflegt, welche Pflichtaufgaben laufen sollen.
- Die Inhalte der Pflichtaufgaben und rollenbasierten Skills sind für die betroffenen Personen lesbar – das erleichtert
  Transparenz und Abstimmung.

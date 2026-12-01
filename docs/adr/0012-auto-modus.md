---
status: vorgeschlagen
datum: 2026-11-29
entscheidung: Projektinhaber
---

# 0012: Auto-Modus – Schreibaufrufe ohne Rückfrage, mit Sperrliste, Rückholbarkeit und Wächter

## Ausgangslage

LLMitMir fragt vor jedem Schreibaufruf, außer die Person hat ihn dauerhaft erlaubt (Projekt oder persönliche
Einstellungen). Bei längeren Arbeiten in Coworks (und künftig in LLMM Code) unterbricht das ständig. Gewünscht ist ein
Auto-Modus wie bei Claude: im Normalfall handeln, bei Unsicherem fragen, Löschungen unversionierter Daten immer
fragen. Der Admin gibt ihn je Person frei. Bisher galt: „Freigeben kann nur die Person, nie ein Modell“
(ADR 0008). Der Auto-Modus weicht davon bewusst ab, aber nur dort, wo nichts Unrückholbares geschieht.

## Entscheidungstreiber

- Weniger Unterbrechungen bei langen Arbeiten.
- Nichts Unrückholbares ohne Person: Löschen und Überschreiben ohne Version, Nachrichten nach außen, Änderungen an
  Rechten und an LLMitMir selbst, Git veröffentlichen.
- Schutz gegen untergeschobene Anweisungen (Prompt-Injection aus Webseiten, Mails, Dateien).
- Nachvollziehbarkeit ohne Inhalte (Zugriffsprotokoll, Datenschutz).
- Kosten im Rahmen (Wächter-Aufrufe).
- Keine Regel wird gelockert: „nur lesen“, Datenregeln, „nicht erlaubt“, Server-Freigaben bleiben.

## Optionen

1. **Kein Auto-Modus**, nur „Immer erlauben“ je Werkzeug wie bisher.
2. **Feste Liste** erlaubter Werkzeuge im Auto-Modus, kein Modell entscheidet.
3. **Sperrliste + Rückholbarkeit + Wächter:** feste Sperrliste und feste Prüfung der Rückholbarkeit im Code; für den
   Rest entscheidet ein Wächter „erlauben“ oder „fragen“.
4. **Nur Wächter**, ohne feste Listen.

## Entscheidung

Gewählt: **Option 3: Sperrliste + Rückholbarkeit + Wächter**, weil sie den Bedienwunsch erfüllt und die harten
Grenzen nicht vom Urteil eines Modells abhängen. Der Wächter kann nur dort von „fragen“ auf „erlauben“ wechseln, wo
der Code es zulässt.

Regeln:
- **Freigabe:** Der Admin erlaubt den Modus je Person (`automode`: Standard aus, Ausnahmen je Person, Hauptschalter).
  Die Person schaltet ihn je Chat oder Cowork ein; der Server verlangt dafür eine Bestätigung (`confirmed`).
- **Geltung:** die Karte „Schreibwerkzeug fragt“ und (seit der Rückmeldung vom 30.11.2026) die Karte „Werkzeuge
  nutzen?“ für Gruppen, die im Chat nicht eingeschaltet sind. Änderungskarten (Skills, Aufgaben, Zugänge, Dashboards,
  Kacheln), Server-Freigaben, Datenregeln, „nur lesen“ und „nicht erlaubt“ bleiben unverändert.
- **Zugänge einmal je Art** (Nutzer, 30.11.2026: auch ohne Auto-Modus): Die Zugangskarte fragt je Zugang und Art der
  Nutzung (Mails lesen, Kalender lesen, Kontakte suchen, Dateien schreiben …; Konnektor- und MCP-Werkzeuge je
  Werkzeug) und merkt sich „Nur „{Art}“ erlauben“ am Hauptchat, nicht dauerhaft. „Alles mit „{Zugang}“ erlauben“ gibt
  es weiter (beide für Chat und Unterchats; Knopftexte seit 01.12.2026). Schreibendes fragt außerhalb des Auto-Modus weiter einzeln.
- **Harmlose Werkbank-Befehle** (nur Programme, die lesen, rechnen oder umwandeln, ohne Umleitung in Dateien, ohne
  Befehlsersetzung und Zugänge) laufen ohne Wächter.
- **Sperrliste (immer fragen):** alles, was als Nachricht an Menschen geht – Mail senden, Matrix-Nachrichten,
  Benachrichtigungs- und Messenger-Dienste in Home Assistant (`notify`, `telegram_bot` …), Termine mit Einladungen oder
  Absagen (`ews_save` mit Einladungen, CalDAV mit `ATTENDEE`). Dazu in der Werkbank Force-Push (`--force`,
  `--force-with-lease`, `-f`, `+refspec`, Löschen entfernter Branches) und Historie umschreiben (`rebase`, `reset --hard`,
  `commit --amend`, `filter-branch` …) sowie MCP-Werkzeuge ohne Freigabe des Admins für Auto.
- **Git push** (Nutzer, 01.12.2026: „Im Auto-Modus soll er einfach Sachen pushen dürfen“): Ein normales Push ist
  rückholbar (ein Commit lässt sich zurücknehmen) und geht über den Wächter wie andere Befehle. Force-Push und
  Umschreiben der Historie bleiben auf der Sperrliste, weil sie fremde oder alte Commits unwiederbringlich ersetzen
  können. Die Werkzeuge von LLMitMir Code (`code_*`) schreiben in GitLab direkt als Commit und hatten nie ein eigenes
  Push-Verbot. Nachrichten über E-Mail oder Chat nimmt die Person dagegen immer selbst ab.
- **Rückholbarkeit:** Für jedes Schreibwerkzeug ohne Änderungskarte steht in `automode.py`, was verloren gehen kann:
  `kein_verlust`, `versioniert`, `papierkorb`, `verloren`, `unbekannt`. Die letzten beiden fragen. Löschen umfasst
  Überschreiben und Verschieben auf Bestehendes. Ausnahme: Was LLMitMir im selben Chat in der Nextcloud selbst
  angelegt hat. Papierkorb und Versionen der Nextcloud fragt LLMitMir beim Server ab (Capabilities, eine Stunde
  gemerkt). Die Werkbank-Sandbox gilt als unversioniert, bis es Schnappschüsse gibt.
- **Wächter:** Modell des Hauptanbieters (wie beim Wächter der Datenregeln), Kontingent der Person, Urteil je Lauf
  gemerkt. Er sieht nur die Nachrichten der Person, bei Teilaufgaben deren Auftrag als „vom Modell geschrieben“
  markiert, und den geplanten Aufruf; nie Werkzeug-Ergebnisse. Keine oder unklare Antwort heißt fragen.
- **Notbremse:** 3 Rückfragen in Folge oder 20 je Chat → Pause, bis die Person „Auto“ erneut wählt.
- **Nicht in:** geplanten Aufgaben (feste Freigaben), einfacher Ansicht. Teilaufgaben folgen ihrem Hauptchat.
- **Protokoll:** Entscheidung `automode`, dazu `auto` (`allow`/`ask`) und `rv`; keine Inhalte, keine Begründungen.

### Folgen

- Gut, weil lange Arbeiten ohne ständige Karten laufen und harte Grenzen im Code bleiben.
- Gut, weil das Protokoll zeigt, was ohne Person geschah und ob es zurückholbar ist.
- Schlecht, weil der Wächter je Schreibaufruf Zeit und Tokens kostet.
- Schlecht, weil jedes neue Schreibwerkzeug einen Eintrag in `automode.py` braucht (Test erzwingt das).
- Schlecht, weil die Muster für Shell-Befehle grob sind; im Zweifel fragen sie.
- Risiko: Der Wächter irrt in Richtung „erlauben“. Abfederung: Nur Rückholbares erreicht ihn überhaupt.

### Überprüfung

- `tests/test_automode.py`: Freigabe, Notbremse, Sperrliste, Rückholbarkeit je Werkzeug, Shell-Muster, selbst
  Angelegtes, Wächter ohne Werkzeug-Ergebnisse, „Fehler → fragen“, jedes Schreibwerkzeug ist eingeordnet.
- `tests_ha/test_automode.py`: Schalter nur mit Freigabe und Bestätigung, Wächter erlaubt ohne Karte, Grund auf der
  Karte, Notbremse, Löschen ohne Wächter, einfache Ansicht und fehlende Freigabe ohne Auto, Protokoll `automode`.

## Vor- und Nachteile der Optionen

### Option 1: Kein Auto-Modus
- Pro: nichts Neues, kein Risiko.
- Contra: Wunsch nicht erfüllt; „Immer erlauben“ ist gröber, es gilt auch für Löschungen.

### Option 2: Feste Liste
- Pro: vorhersagbar, keine Kosten.
- Contra: `shell`, `http_request`, `ha_service` sind je Aufruf harmlos oder gefährlich; eine Liste trennt das nicht.

### Option 3: Sperrliste + Rückholbarkeit + Wächter
- Pro: harte Grenzen deterministisch, Feinheiten beurteilt der Wächter; nah am Vorbild.
- Contra: Kosten, Pflegeaufwand, Abweichung von ADR 0008.

### Option 4: Nur Wächter
- Pro: wenig Code.
- Contra: Löschungen und Nachrichten nach außen hingen an einem Modell; widerspricht „Löschungen immer fragen“.

## Offene Fragen

- Schnappschüsse der Werkbank-Sandbox vor einem Befehl (Infrastruktur), damit Löschen dort rückholbar wird.
- Papierkorb für Nextcloud-Kalender: am Server prüfen; bis dahin „unbekannt“.
- „Standard für neue Code-Sessions“: bis LLMM Code da ist, gilt die Einstellung „Neue Coworks im Auto-Modus starten“.
- LLMM Code: Regeln für Git-Ordner (committet und unverändert = versioniert).
- Ob „einfach pushen“ auch Force-Push meinen könnte: angenommen nein (nicht rückholbar), bitte beim Annehmen bestätigen.
- Rückgängig-Knöpfe später: zuerst Nextcloud (Version/Papierkorb), dann Git, dann Mail.

## Weitere Informationen

Ergänzt ADR 0008 (Zwischenprompts und Teilaufgaben) und das ADR zum automatischen Speichern (heikle Einstellungen).
Neu bewerten nach einigen Wochen Betrieb: einfache Ansicht, Werte der Notbremse, Shell-Muster.

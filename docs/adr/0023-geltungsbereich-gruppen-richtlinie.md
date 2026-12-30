---
# Vorlage nach MADR (Markdown Architectural Decision Records), deutsch.
status: vorgeschlagen
datum: 2026-12-14
entscheidung: Abstimmung am 16.12.2026 (Geltungsbereich) und 23.12.2026 (Bestand ohne Datenklasse); Schreibrechte und Dauerfreigaben offen; Freigabe mit dem Merge Request
---

# 0023: Geltungsbereich der Richtlinien-Funktionen und Umgang mit Bestandsdaten

## Status der Abstimmung

Status bleibt `vorgeschlagen`; angenommen wird mit der Freigabe des Merge Requests. Am 16.12.2026 abgestimmt:
der **Geltungsbereich** (nur bei aktiver Gruppen-Policy, Option 2). Am 23.12.2026 abgestimmt: der **Bestand ohne
Datenklasse** (Entscheidung Punkt 3). **Noch offen:** bestehende Schreibrechte und Dauerfreigaben (ebenfalls Punkt 3)
und die Changelog-Regel.

## Ausgangslage

Die interne KI-Richtlinie einer Organisation verlangt für eine Arbeitsgruppe zusätzliche Schutzfunktionen:
Datenklassen mit erzwungener Modellwahl, Scanner vor dem Abfluss, „nur lesen“ als Standard, befristete Freigaben,
Gruppen-Policy, ein manipulationssicheres Protokoll. Dazu gibt es einen Satz Arbeitspakete (Issue #1 und die
Unter-Issues).

LLMitMir ist aber auch ein öffentliches HACS-Projekt für Privatpersonen mit einem einzelnen Home Assistant. Neue
Standardwerte wie „nur lesen“ oder „Datenklasse intern“ würden dort bestehende Abläufe ändern, ohne dass jemand es
verlangt hat. Außerdem existieren Projekte, Zugänge und Konnektoren ohne Datenklasse; was mit ihnen beim Einschalten
geschieht, ist schwer rückgängig zu machen (Datenmodell, Erwartungen, Sicherheitslage).

Dieses ADR legt vorab fest, **wann** die Funktionen aus den Folge-ADRs gelten ([0024](0024-datenklassen-und-modellwahl.md),
[0025](0025-gruppen-policy-und-rechte-rollen.md), [0026](0026-protokoll-integritaet-fristen-loeschung.md),
[0027](0027-vertrauensgrenze-und-vier-augen.md)) und wie der Bestand übernommen wird.

## Entscheidungstreiber

- Bestehende Installationen und Privatnutzer behalten ihr Verhalten; nichts wird ohne Zustimmung strenger.
- Wer die Richtlinie braucht, kann sie **technisch** erzwingen lassen, nicht nur empfehlen.
- Eine Schalterlandschaft mit vielen Einzelschaltern ist schwer zu prüfen; ein Hauptschalter ist nachvollziehbar.
- Der Bestand darf beim Einschalten weder stillschweigend gelockert noch plötzlich unbenutzbar werden.
- Die Prüfung („greift die Regel wirklich?“) muss mit und ohne Richtlinie testbar bleiben.

## Optionen

1. **Immer für alle:** neue Standardwerte und Sperren gelten in jeder Installation.
2. **Nur bei aktiver Gruppen-Policy:** ohne Policy verhält sich LLMitMir wie bisher; mit Policy gelten die Regeln.
3. **Einzelschalter je Funktion**, ohne gemeinsamen Hauptschalter.

## Entscheidung

Gewählt: **Option 2: nur bei aktiver Gruppen-Policy**, weil sie das Verhalten für alle Bestandsinstallationen
unverändert lässt und trotzdem einen klaren Zustand „Richtlinie gilt“ liefert, den man prüfen und testen kann.

1. **Hauptschalter „Gruppen-Policy aktiv“** (Admin, je Installation, Standard: aus). Das Einschalten verlangt eine
   Rückfrage mit Hinweis auf Datenschutz und Mitbestimmung, wie bei ADR-0013. Ohne Policy ändert keines der neuen
   Pakete das Verhalten; die Prüfpunkte im Agentenlauf geben „erlaubt“ zurück.
2. **Fähigkeiten ohne Policy bleiben nutzbar.** Was unabhängig von der Richtlinie sinnvoll ist (Scanner als
   Werkzeug, Hash-Kette im Protokoll, Zulassungsliste als Option), darf der Admin einzeln einschalten. Es gilt nie
   „aus Versehen strenger“.
3. **Bestandsdaten bei Aktivierung** (Datenklasse am 23.12.2026 abgestimmt; Schreibrechte, Dauerfreigaben und laufende
   Chats sind weiter ein Vorschlag):
   - Was **keine Datenklasse** hat (Projekte, Zugänge, Konnektoren), gilt als `intern`.
   - **Strenger** stellt jede Person ihre Projekte und eigenen Zugänge selbst. **Lockerer** stellt nur ein Admin;
     Ausgangspunkt ist die wirksame Klasse, also auch `intern` ohne Angabe und bei neuen Einträgen.
   - Die Person **beantragt** die Lockerung mit kurzer Begründung. Bis zur Genehmigung gilt die bisherige Klasse. Der Admin
     sieht Name, Person, gewünschte Klasse und Begründung, keine Inhalte.
   - Antrag, Entscheidung und jede Änderung stehen im Zugriffsprotokoll, ohne die Begründung. Die Klasse, die ein Chat
     sich gemerkt hat, hebt eine Genehmigung nicht auf.
   - Verworfen: die Daten aller Personen automatisch einstufen (unsicher, Datenschutz, nur einmal von Nutzen).
   - **Bestehende Schreibrechte bleiben**, bis ein Admin sie geprüft hat. Sie erscheinen in der Admin-Liste
     „Schreibrechte und Dauerfreigaben“ (Wirksamkeitsanzeige, ADR-0025). Neue Zugänge starten dagegen auf „nur lesen“.
   - **Bestehende Dauerfreigaben** („Immer erlauben“) bekommen beim Aktivieren ein Ablaufdatum, gerechnet ab
     Aktivierung, höchstens bis zur Grenze der Policy.
   - **Laufende Chats** behalten ihre Markierung (`datalock.py`); die Datenklasse kommt ab dem nächsten Werkzeugaufruf
     dazu. Nichts wird rückwirkend verworfen.
4. **Ausschalten der Policy** stellt das frühere Verhalten wieder her. Gespeicherte Datenklassen und Protokolleinträge
   bleiben erhalten.

### Folgen

- Gut, weil HACS-Nutzer und bestehende Installationen unberührt bleiben und die Pakete unabhängig von der
  Richtlinie gebaut und getestet werden können.
- Gut, weil ein einziger Zustand beschreibt, ob die Richtlinie gilt (für Prüfung und Dokumentation).
- Schlecht, weil „Policy aus“ ein Zustand mit schwächerem Schutz bleibt; wer ihn nicht einschaltet, erhält die
  Funktionen nicht automatisch.
- Schlecht, weil „kein Wert heißt intern“ beim Einschalten viele Projekte auf einmal sperrt (nur lokale Modelle). Das
  ist gewollt, braucht aber einen Hinweis und eine Übersicht für den Admin.
- Grenze: Ein Admin kann die Policy ausschalten. Wo das nicht gewünscht ist, braucht es eine organisatorische Regel
  (Rolle Datenschutz/Audit, ADR-0025) und die Protokollierung der Umschaltung.

### Überprüfung

- `tests/test_gruppenpolicy.py` (später): ohne aktive Policy liefert `wirksam(...)` die heutigen Standardwerte; mit
  Policy gilt „ohne Klasse = intern“.
- Jedes Paket testet beide Zustände (Policy aus: Verhalten unverändert).
- Das Umschalten ist im Zugriffsprotokoll sichtbar (`admin_action`).

## Vor- und Nachteile der Optionen

### Option 1: Immer für alle

- Pro: einfach, ein Verhalten.
- Contra: ändert Privatinstallationen ohne Anlass; „nur lesen“ als Standard bricht bestehende Abläufe.

### Option 2: Nur bei aktiver Gruppen-Policy

- Pro: Bestand bleibt, ein klarer Zustand, gut testbar.
- Contra: Schutz hängt am Einschalten.

### Option 3: Einzelschalter je Funktion

- Pro: feine Steuerung.
- Contra: viele Kombinationen, kaum prüfbar, „halb eingeschaltete“ Richtlinie.

## Offene Fragen

- **Offen:** Bestandsdaten (Entscheidung Punkt 3): Was gilt für bestehende Schreibrechte und Dauerfreigaben? Die Antwort
  steht noch aus. (Projekte, Zugänge und Konnektoren ohne Klasse: entschieden am 23.12.2026.)
- **Offen:** Gilt die Aktivierung je Installation oder je Gruppe (eine Installation mit einer Arbeitsgruppe und anderen
  Personen ohne Policy)? Annahme hier: je Installation; Personen ohne Gruppe fallen unter eine Standard-Policy.
- **Offen:** Die Changelog-Regel für parallele Arbeit (Feature-MRs ohne Versionssprung, Abschnitt „Unveröffentlicht“)
  ist eine Änderung des Ablaufs, kein Teil dieses ADR, und noch nicht beantwortet.

## Weitere Informationen

- Bezug: Issue #1 (Ausgangsanforderungen), #2 (dieses Paket), ADR-0013 (Hauptschalter und Rückfrage).
- Neu bewerten, wenn die Funktionen so verbreitet sind, dass ein „immer an“ für Neuinstallationen sinnvoll wird.

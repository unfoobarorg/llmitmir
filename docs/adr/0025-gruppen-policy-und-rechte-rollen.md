---
# Vorlage nach MADR (Markdown Architectural Decision Records), deutsch.
status: vorgeschlagen
datum: 2026-12-14
entscheidung: Abstimmung am 16.12.2026; Freigabe mit dem Merge Request
---

# 0025: Gruppen-Policy und Rechte-Rollen – getrennt von den Organisations-Rollen

## Status der Abstimmung

Status bleibt `vorgeschlagen`; angenommen wird mit der Freigabe des Merge Requests. Am 16.12.2026 abgestimmt:
Policy an der Org-Einheit, bei mehreren Gruppen gilt die strengste Regel (Optionen 1), eigene Rechte-Rollen
statt Änderung von ADR-0013 (Option 4). Die Optionen 2, 3 und 5 gelten als verworfen. Die Unterfragen im Abschnitt
„Offene Fragen“ sind **nicht** abgestimmt.

## Ausgangslage

Für eine Arbeitsgruppe braucht es eine zentrale Policy, die Einzeleinstellungen überschreibt: erlaubte Modelle und
Werkzeuggruppen, Pflicht „nur lesen“, erlaubte Ziel-Domains, maximale Freigabedauer, Standard-Lebensdauer, Grenzen für
Modellaufrufe. Dazu kommen Rollen, die Funktionen freischalten: Nutzung, Erweitert (Code/Cowork, geplante Aufgaben,
Werkbank), Freigabe, Admin, Datenschutz/Audit.

Zwei Dinge stehen im Weg:

1. **„Gruppe“ ist doppelt belegt.** In `org.py` ist eine Gruppe eine Ebene im Organisationsbaum (Team → Gruppe). Die
   Richtlinie meint eine Arbeitsgruppe als Träger der Policy.
2. **ADR-0013** legt fest: Rollen sind Etiketten ohne Rechte, eine Leitung bekommt keinen Zugriff. Rollen mit Rechten
   widersprechen dem. Ein angenommenes ADR wird nicht umgeschrieben.

## Entscheidungstreiber

- ADR-0013 bleibt gültig: Org-Rollen und Leitungen geben keine Rechte auf Daten anderer Personen.
- Ein Berichtsweg und eine Policy sind verschiedene Dinge; die Policy braucht keine Leitung.
- Mehrdeutigkeit vermeiden: Wer in mehreren Gruppen steht, muss vorhersehbar behandelt werden.
- Eine Policy darf nicht durch lockere Projekt- oder Personeneinstellungen unterlaufen werden.
- Wenig Neues: Berechnung HA-frei und getestet, Durchsetzung durch die jeweiligen Pakete.

## Optionen

Gruppe:

1. **Policy an einer Einheit des Organisationsbaums** (`org.py`).
2. **Eigenes Objekt „Richtlinien-Gruppe“**, unabhängig vom Baum.
3. **Policy an einer freien Rolle** (Etikett aus ADR-0013).

Rechte:

4. **Rechte-Rollen als eigenes Konzept**, getrennt von Org-Rollen.
5. **Rechte in die Org-Rollen eintragen** (ADR-0013 ändern).

## Entscheidung

Gewählt: **Option 1 (Policy an einer Org-Einheit)** und **Option 4 (eigene Rechte-Rollen)**, weil der Baum bereits
Mitglieder, Berichtsweg und Pflege durch Admins liefert und ADR-0013 unverändert bleibt.

1. **Policy-Träger ist die Org-Einheit.** Mitglieder sind die Personen der Einheit. Eine Person ohne Einheit fällt
   unter die **Standard-Policy** der Installation.
2. **Mehrere Gruppen: die strengste Regel gewinnt**, feldweise (kleinste Freigabedauer, Schnittmenge der erlaubten
   Modelle und Domains, „nur lesen“ gewinnt über „schreiben“). Die Regel ist bewusst einfach; die Wirksamkeitsanzeige
   zeigt, welche Gruppe den Wert bestimmt.
3. **Vererbung:** Projekt erbt von der Gruppe, Aufgabe vom Projekt. Ein Projekt kann die Gruppenregel **nur
   verschärfen**. Eine Ausnahme braucht die Freigabe eines Admins und einen Protokolleintrag.
4. **Berechnung ist HA-frei** (`gruppenpolicy.wirksam(person, projekt, aufgabe)`); andere Pakete lesen nur über diese
   Funktion. Bis sie vorliegt, gelten feste Standardwerte. Die Policy liegt unter dem Schlüssel `governance` der
   Admin-Konfiguration.
5. **Rechte-Rollen**, getrennt von den Org-Rollen:
   - `Nutzung`: Chat, Lesen, eigene Freigaben.
   - `Erweitert`: Code/Cowork, geplante Aufgaben, Werkbank.
   - `Freigabe`: darf Anträge der Vier-Augen-Prüfung bestätigen ([0027](0027-vertrauensgrenze-und-vier-augen.md)).
   - `Admin`: Policy, Konnektoren, Modellzulassung.
   - `Datenschutz/Audit`: Protokoll nur lesen und exportieren, keine Änderung, kein Zugriff auf Chats.
   Namen sind vorläufig; sie heißen im Code neutral (z. B. „Rechte-Rolle“), um sie nicht mit den Org-Rollen zu
   verwechseln.
6. **Zuordnung** durch Admins (je Person oder über die Gruppen-Policy), jede Änderung im Zugriffsprotokoll.
   Rechte-Rollen **vergrößern nie** die Sicht auf Daten anderer Personen. `Datenschutz/Audit` sieht das Protokoll, nicht
   den Inhalt von Chats (das Protokoll enthält ohnehin keine Inhalte).
7. **Rolle „Erweitert“ fehlt:** Code-Sessions, geplante Aufgaben und Werkbank sind gesperrt, mit Hinweis. Das gilt nur
   bei aktiver Policy ([0023](0023-geltungsbereich-gruppen-richtlinie.md)).
8. **Wirksamkeitsanzeige für Admins:** Listen der dauerhaften Freigaben, der Zugänge mit Schreibrechten und der
   Abweichungen von der Policy, filterbar nach Gruppe, Projekt und Zeitraum. Die Abweichungsliste nennt **Zugänge,
   Freigaben und Projekte, keine Ranglisten von Personen** (siehe [0026](0026-protokoll-integritaet-fristen-loeschung.md)).
9. **ADR-0013 bleibt unverändert.** Dieses ADR ergänzt es: Org-Rollen sind weiter Etiketten; die Rechte-Rollen sind ein
   zweites, getrenntes Konzept.

### Folgen

- Gut, weil kein Widerspruch zu ADR-0013 entsteht und der Berichtsweg weiter nur Berichtsweg ist.
- Gut, weil eine einfache Regel für mehrere Gruppen vorhersehbar ist.
- Schlecht, weil es zwei Rollen-Begriffe gibt; Oberfläche und Doku müssen sie klar benennen.
- Schlecht, weil „strengste gewinnt“ in Matrix-Organisationen zu strenge Werte liefern kann; Ausnahmen laufen über den
  Admin.
- Grenze: Eine Policy ist kein Ersatz für eine Dienstvereinbarung. Mitbestimmung und Datenschutz bleiben Sache der
  Organisation.

### Überprüfung

- `tests/test_gruppenpolicy.py` (später): strengste Regel je Feld, Vererbung, Projekt kann nicht lockern, Person
  ohne Einheit, Policy aus.
- Test, dass eine Leitung oder Rechte-Rolle keinen Zugriff auf fremde Chats, Projekte oder Dateien bekommt.
- `tests/test_org.py` bleibt unverändert grün (Beleg, dass ADR-0013 gilt).

## Vor- und Nachteile der Optionen

### Option 1: Policy an Org-Einheit

- Pro: Mitglieder und Pflege sind vorhanden, ein Berichtsweg bleibt eindeutig.
- Contra: Fachliche Gruppen quer zum Baum sind nur über freie Rollen oder Einheiten abbildbar.

### Option 2: Eigenes Objekt (verworfen)

- Pro: unabhängig vom Baum, flexibel.
- Contra: zweite Mitgliederverwaltung, doppelte Pflege.

### Option 3: Freie Rolle als Träger (verworfen)

- Pro: quer zum Baum.
- Contra: Rollen sind laut ADR-0013 Etiketten; Policy-Wirkung an ihnen vermischt die Konzepte.

### Option 4: Eigene Rechte-Rollen

- Pro: ADR-0013 bleibt, klare Trennung von Berichtsweg und Recht.
- Contra: zwei Begriffe.

### Option 5: ADR-0013 ändern (verworfen)

- Pro: ein Rollenbegriff.
- Contra: widerspricht dem Grundsatz „keine Rechte durch Leitung“ und dem Leitsatz, angenommene ADRs nicht
  umzuschreiben.

## Offene Fragen

- **Offen:** Reicht „strengste gewinnt“ auf Dauer, oder braucht es eine Rangfolge der Gruppen? (Beschlossen ist
  „strengste gewinnt“; neu bewerten, falls Matrix-Organisationen zu strenge Werte ergeben.)
- **Offen:** Wer vergibt die Rolle `Datenschutz/Audit`, und darf ein Admin sie sich selbst geben? Vorschlag: nicht
  selbst; die Vergabe steht im Protokoll.
- **Offen:** Gehört die Rolle `Freigabe` dem Admin allein oder auch der Leitung einer Einheit? Wegen ADR-0013 nur über
  eine Rechte-Rolle, nie automatisch durch die Leitung.

## Weitere Informationen

- Ergänzt ADR-0013, ersetzt es nicht. Bezug: Issue #1 Punkte 6 und 7.
- Neu bewerten, wenn Gruppen quer zum Organisationsbaum häufig werden oder ein AD/LDAP-Abgleich dazukommt.

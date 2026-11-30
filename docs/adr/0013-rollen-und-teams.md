---
# Vorlage nach MADR (Markdown Architectural Decision Records), deutsch.
status: vorgeschlagen   # vorgeschlagen | angenommen | abgelehnt | ersetzt durch ADR-NNNN | veraltet
datum: 2026-11-29       # letzte Statusänderung (Europe/Berlin)
entscheidung: Projektinhaber
---

# 0013: Organisation, Rollen und Pflichtvorgaben – eine Leitung bekommt keinen automatischen Zugriff

## Ausgangslage

LLMitMir unterscheidet bisher nur Admin und Person; jede Person hat ihre eigenen Daten, geteilt wird einzeln (Aufgaben,
Dashboards). Gewünscht sind Teamleitung, Gruppenleitung und Team-Zugehörigkeit, darauf aufbauend Skills und geplante
Aufgaben je Rolle, die die Person nicht ändern kann. Spätere Bausteine (Team- & Gruppen-Connector, Leitungs-Dashboard)
leiten Informationen über die Arbeit von Beschäftigten an Vorgesetzte weiter. Das berührt Rechte, Datenschutz und
Mitbestimmung und ist schwer rückgängig zu machen (Datenmodell, Erwartungen der Nutzenden).

## Entscheidungstreiber

- Der Connector braucht einen eindeutigen Berichtsweg („nächsthöhere Instanz“).
- Vorgaben des Admins für Rollen gelten bei allen sofort, und niemand umgeht sie.
- Vorgaben laufen im Namen der Person: Sie haben nie mehr Rechte als die Person.
- Datenschutz und Mitbestimmung: Auswertungen über Beschäftigte können als Leistungs- oder Verhaltenskontrolle gelten
  (Hinweis, keine Rechtsberatung). Die Technik hält das Risiko klein und macht alles für die Person sichtbar.
- Wenig Neues: zentrale Skills, geplante Aufgaben und Zugriffsprotokoll wiederverwenden.

## Optionen

1. **Nur freie Rollen** (Etiketten, Mitglieder von Hand).
2. **Feste Stufen** Teammitglied/Teamleitung/Gruppenleitung als Eigenschaft der Person.
3. **Organisationsbaum plus freie Rollen**: Einheiten (Team, Gruppe, vorbereitet Geschäftsführung) mit Leitungen und
   Mitgliedern; die festen Rollen ergeben sich aus dem Baum, freie Rollen kommen dazu.

## Entscheidung

Gewählt: **Option 3: Organisationsbaum plus freie Rollen**, weil nur der Baum den Berichtsweg und die Sicht eines
Leitungs-Dashboards eindeutig liefert und freie Rollen trotzdem fachliche Gruppen erlauben.

Grundsätze:

1. **Keine Rechte durch Leitung.** Eine Leitungsrolle gibt keinen Zugriff auf Chats, Projekte, Dateien, Aufgaben,
   Nutzung oder Kosten anderer Personen. Informationen fließen später nur über das, was die Person selbst freigibt
   (ohne automatische Freigabe).
2. **Berichtet wird an die Einheit.** Jede Person hat höchstens eine Stammeinheit. Eine Einheit hat eine oder mehrere
   Leitungen, je als *Leitung* oder *Stellvertretung* (Doppelspitze, fusionierte Gruppen mit z. B. 2× Leitung und
   2× Stellvertretung); alle lesen mit, was an die Einheit geht. Eine Person darf mehrere Einheiten leiten und zugleich
   in einer höheren Einheit Stellvertretung sein. Der Baum hat höchstens drei Ebenen; die übergeordnete Einheit liegt
   immer eine Ebene höher, deshalb gibt es keine Kreise. Hat eine Einheit keine Leitung, geht der Bericht eine Ebene
   höher, und der Admin sieht einen Hinweis.
3. **Stellvertretung ist gleichberechtigt.** Leitung und Stellvertretung haben dieselben festen Rollen und Rechte; sie
   unterscheiden sich nur in der Bezeichnung.
4. **Keine Vererbung.** Rollen erben nichts voneinander; der Admin weist Skills und Pflichtaufgaben je Rolle zu
   (mehrere Rollen je Eintrag oder „alle“).
5. **Pflege nur durch Admins.** Einheiten, Rollen, Zuordnungen und Vorgaben pflegen nur Admins; jede Änderung steht
   im Zugriffsprotokoll. Heikel und deshalb mit Rückfrage: einschalten, Einheiten löschen, Leitungen ändern,
   Schreibfreigaben einer Pflichtaufgabe. Quelle zunächst von Hand; ein Abgleich mit AD/LDAP ist im Datenmodell
   vorbereitet (`source`), aber nicht gebaut.
6. **Rollenbasierte Skills** sind zentrale Skills mit Rollenliste. Die Person kann sie nicht ändern, ausschalten oder
   mit einem eigenen Skill überschreiben, sieht sie aber (nur lesend, mit der Rolle).
7. **Pflichtaufgaben** sind zentral definiert. Bei der Person steht nur eine Instanz mit Laufzustand und ihren
   Zugängen; alles andere wird bei jeder Änderung und vor jedem Lauf aus der Definition neu geschrieben. Sie laufen
   **als die Person** (ihr Schlüssel, ihre Zugänge, ihre Rechte); die Person ordnet nur ihre eigenen Zugänge zu. Das
   Ergebnis geht nur an sie. Sie laufen nur mit Modellen des Hauptanbieters, nie extern, auch nicht als Notfall, und
   lassen sich nicht pausieren (Abwesenheit kommt mit dem Connector).
8. **Kosten.** Pflichtaufgaben zählen auf das Tageskontingent der Person und werden eigens ausgewiesen. Ist es
   aufgebraucht, laufen sie weiter, bis ihr eigenes Tagesbudget (Modellaufrufe je Person und Tag, vom Admin je
   Pflichtaufgabe gesetzt, Vorgabe 0 = kein Budget darüber hinaus) verbraucht ist.
9. **Transparenz.** Jede Person sieht ihre Einheit mit Leitungen und Mitgliedern, wohin sie berichtet, ihre Rollen und
   alle für sie geltenden Vorgaben. Den ganzen Baum sieht nur der Admin.
10. **Aus als Vorgabe.** Die Funktion ist je Installation ausgeschaltet; das Einschalten verlangt eine Rückfrage mit
    Hinweis auf Datenschutz und Mitbestimmung. Ein Datenblatt beschreibt Daten und Sichtbarkeit
    ([ROLLEN.md](../ROLLEN.md)).

### Folgen

- Gut, weil Connector und Leitungs-Dashboard ein klares Fundament bekommen und kein Leitungszugriff nebenbei entsteht.
- Gut, weil Admin-Änderungen sofort für alle gelten und Pflichtaufgaben keine fremden Rechte haben.
- Schlecht, weil Matrix-Organisationen (eine Person in zwei Linien-Teams) nur über freie Rollen abbildbar sind.
- Schlecht, weil Pflichtaufgaben Zugänge der Person brauchen: ohne Zuordnung laufen sie nicht.
- Grenze: Ein Modell lässt sich durch Text im Chat nie vollständig binden. „Nicht änderbar“ gilt für die gespeicherten
  Vorgaben, nicht für jede Antwort des Modells.

### Überprüfung

- `tests/test_org.py`: Rollen aus dem Baum, Berichtsweg an die Einheit, Stellvertretung, Einheit ohne Leitung, eine
  Stammeinheit, keine Kreise, Sicht der Person.
- `tests/test_roletasks.py`: Prüfung der Definition (nie extern), Instanz in place, Austritt, Zugang gelöscht, Budget,
  Rollen an zentralen Skills.
- `tests_ha/test_rollen_teams.py`: Rückfrage beim Einschalten, Sperren für die Person, Zugang zuordnen, Leitung bekommt
  keine Läufe der Person, rollenbasierte Skills nur für ihre Rolle.

## Vor- und Nachteile der Optionen

### Option 1: Nur freie Rollen

- Pro: einfach, flexibel.
- Contra: kein Berichtsweg; der Connector müsste „wer berichtet an wen“ getrennt pflegen.

### Option 2: Feste Stufen

- Pro: sehr einfach.
- Contra: sagt nicht, *welche* Teamleitung zuständig ist; keine fachlichen Rollen.

### Option 3: Organisationsbaum plus freie Rollen

- Pro: eindeutiger Berichtsweg, Sicht für Dashboards, fachliche Rollen, Geschäftsführung später ohne Umbau.
- Contra: mehr Admin-Oberfläche; Matrix nur eingeschränkt.

## Offene Fragen

- Passt die Kostenregel (Grundsatz 8) zu den Limits je Modellgruppe? Beim Zusammenführen abgleichen.
- Abgleich der Organisation mit AD/LDAP: eigenes Thema, nicht Teil dieses ADR.

## Weitere Informationen

- Grundlage für den Team- & Gruppen-Connector und das Leitungs-Dashboard; deren ADRs bauen auf Grundsatz 1 auf.
- Neu bewerten, wenn die Ebene Geschäftsführung oder ein AD/LDAP-Abgleich dazukommt.

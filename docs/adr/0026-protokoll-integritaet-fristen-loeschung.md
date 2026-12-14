---
# Vorlage nach MADR (Markdown Architectural Decision Records), deutsch.
status: vorgeschlagen
datum: 2026-12-14
entscheidung: offen (Entwurf, mit dem Mitentwickler und dem Datenschutz zu klären)
---

# 0026: Protokoll – Integrität, Fristen, Löschung und Auswertung über Personen

## Ausgangslage

Das Zugriffsprotokoll (`audit.py`) speichert nur Metadaten, keine Inhalte, in Tagesdateien (`jsonl`). Der Admin stellt
eine Frist ein; gelöscht wird dateiweise (`purge`). Es gibt keine Hash-Kette, und Suchbegriffe werden gar nicht
gespeichert. `auditexport.anomalies()` wertet je Person aus (viele Aufrufe, Ablehnungen, neue Server, nächtliche
Aktivität).

Die Richtlinie verlangt gleichzeitig:

- ein **unveränderliches** Protokoll (Hash-Kette, keine Löschung durch Admins),
- **Löschfristen** je Eintragstyp (90 Tage normal, 2 Jahre für Vorfälle) mit automatischer Löschung,
- **Löschen auf Antrag** (Art. 17 DSGVO),
- **keine Auswertung über Personen** und keine Leistungs- oder Verhaltenskontrolle,
- aber auch eine Erkennung von Auffälligkeiten, eine Anzeige „welche Person weicht ab“ und einen Export „nach Person“,
- Suchbegriffe „gehasht“ zu protokollieren.

Das widerspricht sich in drei Punkten: Unveränderlichkeit gegen Fristen und Löschung, Auswertung gegen
Auffälligkeiten, gehashte Suchbegriffe gegen den heutigen, sichereren Zustand.

## Entscheidungstreiber

- Nachträgliche Änderungen müssen auffallen; Löschen nach Frist muss trotzdem möglich bleiben.
- Datenminimierung: Das Protokoll enthält keine Inhalte und so wenig Personenbezug wie möglich.
- Das Protokoll dient Sicherheit und Prüfung, nicht der Kontrolle von Beschäftigten (Zweckbindung; Hinweis, keine
  Rechtsberatung).
- Auffälligkeiten sollen Vorfälle (Abfluss, Injection) erkennen, nicht Personen bewerten.
- Kurze Suchbegriffe lassen sich aus einem Hash per Wörterbuch zurückrechnen.
- Wenig Neues im Speicherformat; Fristen je Typ müssen möglich sein.

## Optionen

Integrität und Löschung:

1. **Hash-Kette je Tag** mit Ankerwert: Ganze Tage bleiben nach Frist löschbar.
2. **Pseudonymisierung** der Personen im Protokoll; für Art. 17 wird nur der Schlüssel gelöscht (Crypto-Shredding).
3. **Eine durchgehende Kette** über alle Einträge; Löschen bricht die Kette.

Auswertung:

4. **Auswertung je Person aus**; Auffälligkeiten nur je Vorfall und Quelle (Zugang, Ziel, Werkzeug).
5. **Auswertung je Person bleibt** wie heute.

Suchbegriffe:

6. **Nicht speichern**; nur „Suche, Datenklasse, Entscheidung“.
7. **Gehasht speichern.**

## Entscheidung

Gewählt: **Option 1** (Hash-Kette je Tag), **Option 4** (keine Auswertung je Person) und **Option 6**
(Suchbegriffe nicht speichern), weil sie Unveränderlichkeit und Löschfristen vereinbaren und keine neuen
personenbezogenen Auswertungen schaffen.

1. **Hash-Kette je Tag.** Jeder Eintrag enthält den Hash des vorherigen innerhalb des Tages. Der Tagesanker
   (Schlusshash) wird in einer eigenen Ankerdatei geführt. Ganze Tage nach Ablauf der Frist zu löschen bricht die Kette
   der übrigen Tage nicht, nur die Prüfung der gelöschten Tage entfällt. Eine Prüffunktion meldet Brüche; ein Versuch,
   Einträge zu ändern oder zu löschen, gilt als Sicherheitsvorfall. Das ist **Manipulationserkennung, kein
   Schreibschutz**: Wer Zugriff auf das Dateisystem hat, kann Tage ersetzen; der Anker erschwert es nur. Wo mehr
   verlangt ist, gehört der Anker in ein System außerhalb von LLMitMir (offen).
2. **Fristen je Eintragstyp** (Lauf, Werkzeug, Ausgang, Scanner-Treffer, Vorfall). Vorschlag: 90 Tage, für Vorfälle 2
   Jahre. Dafür wird je Typ getrennt abgelegt oder der Typ als Frist am Eintrag geführt; das Format muss das zulassen.
3. **Legal Hold:** Nur Admins setzen und lösen ihn, mit Begründung. Er setzt das automatische Löschen aus und ist im
   Protokoll sichtbar.
4. **Art. 17 (Löschen auf Antrag).** Vorschlag: Das Protokoll enthält keine Inhalte; der Personenbezug liegt in der
   Kennung der Person. Für Löschanträge gilt zuerst die **Frist**; vor Ablauf bleibt der Eintrag aus Sicherheitsgründen
   (Art. 17 Abs. 3, Hinweis, keine Rechtsberatung). **Alternative, falls der Datenschutz mehr verlangt:**
   Personenkennung im Protokoll pseudonymisieren und bei Antrag nur den Schlüssel löschen. Die Entscheidung gehört in
   die Abstimmung mit dem Datenschutz; bis dahin wird nur die Hash-Kette gebaut, die beide Wege zulässt.
5. **Keine Auswertung je Person** bei aktiver Policy ([0023](0023-geltungsbereich-gruppen-richtlinie.md)). Die
   bestehende Funktion `anomalies()` wird umgebaut: Auffälligkeiten beziehen sich auf **Vorfälle** (Scanner-Treffer
   beim Ausgang, wiederholte Injection-Muster, ungewöhnliches Volumen je Zugang oder Ziel) und nennen die Quelle, nicht
   die Person. Die Regel „Nachtaktivität“ je Person entfällt. Ohne Policy bleibt das heutige Verhalten.
6. **Einsicht und Export** nur für Admin und Rolle Datenschutz/Audit ([0025](0025-gruppen-policy-und-rechte-rollen.md)).
   Jede Einsicht wird protokolliert (wer, wann, Grund). **Export nach Person** gibt es nur für `Datenschutz/Audit` und
   mit Begründung; Ranglisten und Abfragen wie „Anzahl Chats je Person“ gibt es nicht. Der Export trägt Hashwerte, die
   Prüfung ist beschrieben.
7. **Suchbegriffe werden nicht gespeichert**, auch nicht gehasht: Ein Hash kurzer Begriffe lässt sich zurückrechnen
   und wäre schwächer als heute. Protokolliert wird „Suche, Datenklasse, Entscheidung“.
8. **Ausgänge** bekommen einen eigenen Eintragstyp (Ziel-Domain, Zeit, Datenklasse, Entscheidung), ohne Inhalte.

### Folgen

- Gut, weil Änderungen auffallen und trotzdem Fristen eingehalten werden können.
- Gut, weil keine neue personenbezogene Auswertung entsteht und die bestehende entschärft wird.
- Schlecht, weil die Kette je Tag keine Löschung einzelner Einträge innerhalb eines Tages erlaubt; einzelne Einträge
  zu löschen (Art. 17) geht nur über ganze Tage oder Pseudonymisierung.
- Schlecht, weil „keine Auswertung je Person“ legitime Sicherheitsfälle erschwert; sie laufen über den Export für
  `Datenschutz/Audit` mit Begründung.
- Grenze: Eine Hash-Kette im selben Dateisystem ist kein Beweis gegen einen Angreifer mit Vollzugriff.

### Überprüfung

- `tests/test_audit.py` (später): Kette läuft, Bruch wird erkannt, Löschen eines Tages nach Frist lässt die übrigen
  prüfbar, Legal Hold verhindert die Löschung, Fristen je Typ.
- Test, dass das Protokoll keine Suchbegriffe und Inhalte enthält.
- Test der umgebauten Auffälligkeiten: keine Personenkennung, keine Nachtregel bei aktiver Policy.

## Vor- und Nachteile der Optionen

### Option 1: Hash-Kette je Tag

- Pro: einfach, passt zur heutigen Tagesdatei, Löschen nach Frist bleibt möglich.
- Contra: schützt nur gegen unbemerkte Änderung, einzelne Einträge nicht löschbar.

### Option 2: Pseudonymisierung mit Schlüssel

- Pro: Art. 17 sauber erfüllbar, einzelne Personen lassen sich entkoppeln.
- Contra: Schlüsselverwaltung, mehr Aufwand; Pseudonyme sind weiter personenbeziehbar, solange der Schlüssel existiert.

### Option 3: Durchgehende Kette

- Pro: stärkste Integrität.
- Contra: jede Löschung bricht die Kette; mit Fristen nicht vereinbar.

### Option 4/5: Auswertung je Person

- Pro (5): bestehende Funktion bleibt.
- Contra (5): Leistungs- und Verhaltenskontrolle, widerspricht der Zweckbindung. Option 4 vermeidet das.

### Option 6/7: Suchbegriffe

- Pro (6): nichts zum Zurückrechnen.
- Contra (6): keine Suche nach einem Begriff möglich. Option 7 ist schwächer (Wörterbuch-Angriff).

## Offene Fragen

- **Offen, mit dem Datenschutz klären:** Art. 17 beim Protokoll: Frist abwarten oder Pseudonymisierung? Das hängt an
  Rechtsgrundlage und Zweck des Protokolls und ist keine Aufgabe der Technik allein.
- **Offen, mit dem Mitentwickler klären:** Genügt eine Kette je Tag mit Anker in derselben Installation, oder soll der
  Anker an ein externes System (Syslog, Zeitstempeldienst)?
- **Offen:** Welche Fristen genau (90 Tage und 2 Jahre sind Vorschläge der Vorlage)?
- **Offen:** Welche Kennzahlen darf die Auffälligkeitserkennung je Zugang und Ziel bilden, ohne dass Rückschlüsse auf
  einzelne Personen entstehen (bei kleinen Gruppen unvermeidlich)?
- **Offen:** Die Auswertung „welche Person weicht von der Policy ab“ (Wirksamkeitsanzeige) bleibt auf Zugänge und
  Freigaben begrenzt; ob Personen namentlich erscheinen dürfen, ist mit Datenschutz und Mitbestimmung zu klären.

## Weitere Informationen

- Bezug: Issue #1 Punkte 3, 7, 9, 13. Baut auf `audit.py`, `auditexport.py` auf und schafft die Grundlage für die
  Protokoll-Pakete (Kette, Fristen, Export, Modellwahl, Zweckbindung).
- Neu bewerten, wenn ein externer Anker (z. B. zentrales Log) zur Verfügung steht.

---
# Vorlage nach MADR (Markdown Architectural Decision Records), deutsch.
status: vorgeschlagen
datum: 2026-12-23
entscheidung: Grundsatz am 23.12.2026 festgelegt; Umsetzung und Einzelheiten mit dem Merge Request
---

# 0030: Neue Modelle erst nach Einstufung und Freigabe

## Status der Abstimmung

Festgelegt am 23.12.2026: Bei eingeschalteter Gruppen-Policy sind neue Modelle gesperrt, bis ein Admin sie einstuft und
freigibt. Die Einzelheiten unter „Umsetzung“ sind Vorschläge dieses ADR.

## Ausgangslage

Die Zulassungsliste aus [ADR-0024](0024-datenklassen-und-modellwahl.md) gibt es, sie hat aber einen eigenen Schalter und
ist standardmäßig aus. Ohne sie gilt ein neues Modell des Hauptanbieters als lokal und ist sofort für alle wählbar, auch
bei eingeschalteter Gruppen-Policy. Ob es wirklich lokal läuft, hat dann niemand geprüft.

## Entscheidungstreiber

- Niemand nutzt ein Modell, dessen Standort und Herkunft kein Admin bestätigt hat.
- Ein Update sperrt niemanden ohne Hinweis aus.
- Eine Liste, nicht zwei.
- Ohne Gruppen-Policy ändert sich nichts.

## Betrachtete Optionen

1. **Die Gruppen-Policy setzt die vorhandene Zulassungsliste durch.**
2. Die Gruppen-Policy legt den Schalter der Liste um. Beim Ausschalten wäre unklar, welcher Stand vorher galt.
3. Eine eigene Sperrliste nur für neue Modelle. Zwei Listen können sich widersprechen.

## Entscheidung

Option 1.

## Umsetzung

- **Kopplung**: Die Liste gilt, wenn ihr eigener Schalter an ist **oder** die Gruppen-Policy. Der eigene Schalter behält
  seinen Wert und gilt nach dem Ausschalten der Policy wieder. Solange die Policy an ist, lässt er sich nicht ausschalten.
- **Sperre** (`modellfreigabe.py`, ohne Home Assistant): Auswahl, Chat, Code, geplante Aufgaben, Kacheln, Teilaufgaben,
  Automatik, Notfallmodell und einzelne Modellaufrufe. Ein fest gewähltes gesperrtes Modell wird abgelehnt, mit Grund und
  Eintrag im Zugriffsprotokoll. Es wird nie still ersetzt; das gilt auch für ein fest eingestelltes Notfallmodell. Die
  Automatik wählt nur unter freigegebenen Modellen.
- **Einstufen**: Klasse, Herkunft und Hosting-Ort bleiben Pflicht für die Freigabe. LLMitMir schlägt sie vor: die Klasse
  nach der Angabe des Anbieters, die Herkunft nach der Modellfamilie. Vorausgewählt sind nur lokale Modelle mit
  vollständigen Angaben. Externe Modelle brauchen weiterhin zusätzlich die Freigabe je Person.
- **Einschalten der Policy**: erst die gemeinsame Liste, dann eine Rückfrage. Sie nennt die Zahl der gesperrten Modelle und
  warnt, wenn jemand ohne nutzbares lokales Modell dastünde. Liste und Schalter werden zusammen gespeichert oder gar nicht.
- **Update bei schon eingeschalteter Policy**: Einmalig merkt sich LLMitMir die vorhandenen Modelle. Sie laufen
  übergangsweise weiter, bis ein Admin je Modell entscheidet; die Admins bekommen eine Meldung. Neue Modelle sind gesperrt.
- **Meldung** (`neues_modell`, [ADR-0029](0029-meldestelle-fuer-admins.md)): einmal je Modell. LLMitMir merkt sich, was
  gemeldet ist, damit ein gestörter Anbieter keine Wiederholungen auslöst.
- **Personenlisten**: Bei lokalen Modellen schränkt die Liste je Person ein, bei externen gibt sie frei. Bei
  eingeschalteter Policy verfällt sie deshalb, wenn eine externe Einstufung entfernt wird oder ein Modell neu als extern
  gilt. Sonst würde aus einer alten Liste eine ungewollte Freigabe.

## Folgen

- Gut: Jedes neue Modell hat eine Entscheidung mit Name und Datum.
- Gut: Nach der Freigabe ist das Modell ohne Neuladen nutzbar.
- Schlecht: Ein neues Modell wartet auf einen Admin. Benennt der Anbieter ein Modell um, ist es ein neues Modell.
- Schlecht: Nach einem Update laufen nicht eingestufte Modelle ohne Frist weiter, bis jemand die Liste durchgeht.

## Offen

- Soll der Übergang nach dem Update eine Frist bekommen?
- Soll sich die Policy ohne ein einziges freigegebenes Modell einschalten lassen? Bisher warnt LLMitMir nur.
- Soll sich ein Modell mit der Klasse „unklar“ freigeben lassen? Bisher ja; es zählt wie extern.
- Das Modell für die Spracherkennung ist von der Sperre nicht erfasst.

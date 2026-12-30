# Zielbild

*Zurück zur [README](../README.md).*

Diese Datei beschreibt, wohin LLMitMir sich entwickelt und nach welchen Regeln. Sie ist der Einstieg für alle, die am
Projekt mitarbeiten – Menschen wie Coding-Assistenten. Details stehen in den [ADRs](adr/README.md) und in
[FUNKTIONEN.md](FUNKTIONEN.md); hier wird verlinkt, nicht wiederholt. Widerspricht etwas hier einem angenommenen ADR, gilt
das ADR.

## Vision

- LLMitMir ist ein Assistent nach dem Vorbild der Claude-Desktop-App – direkt in Home Assistant, mit Open-Weight-Modellen
  über OpenAI-kompatible Anbieter, mit Rechten, Kosten und Kontingenten je Person.
- Er bedient ein **breites Spektrum**: IT-Fachleute in der Expertenansicht ebenso wie Menschen ohne technischen Hintergrund
  in der einfachen Ansicht.
- Er ist **kontrollierbar**: Admins sehen und begrenzen, was passiert – Protokoll, Freigaben, Richtlinien, Monitoring.
- Claude ist Vorbild für Funktionen und Bedienung, aber keine Schablone: Wo LLMitMir eine bessere Lösung hat, bleibt sie.

## Zielgruppen

- **Fachleute (Expertenansicht):** Code, Werkbank, Konnektoren, Teilaufgaben, Filter in der Suche.
- **Fachbereiche ohne IT-Wissen (einfache Ansicht):** wenige Begriffe, geführte Einrichtung, Onboarding.
- **Admins:** Kontrolle, Rechte, Kosten, Monitoring, möglichst wenig Pflegeaufwand.

## Chat und Code

- **Chat** ist ein Gespräch ohne festen Arbeitsort.
- **Code** arbeitet selbstständig mit Werkzeugen an einem Ort: einem Arbeitsbereich (Ordner auf dem Server, GitLab-Repo,
  Nextcloud-Ordner) – siehe [ADR-0016](adr/0016-code-statt-cowork.md) und [ADR-0018](adr/0018-mehrere-ordner-je-code-session.md).
- Dieser Unterschied bleibt. Verbessert wird, dass man ihn erkennt: Code-Bereich mit eigener Anmutung (Richtung
  Entwicklungsumgebung), Arbeitsbereich als erster Schritt, Onboarding beim ersten Öffnen in der einfachen Ansicht.

## Grundregeln

1. **Expertenansicht zuerst.** Neue Funktionen zuerst für die Expertenansicht bauen, dann bewusst entscheiden, was in die
   einfache Ansicht kommt. Einfache Bedienung darf Fortgeschrittenes enthalten, das man nicht sehen muss.
2. **Software oder Schulung?** Vor jeder Funktion prüfen, ob die Software das abbilden muss oder ob es eine Arbeitsweise ist,
   die man zeigt (Ordnerstruktur, ADRs, Teilaufgaben für frischen Kontext, Zusammenarbeit). Arbeitsweisen gehören in
   Doku und Schulung.
3. **Code klein, Konfiguration statt fest eingebaut.** Erst prüfen, ob etwas als Konfiguration (Vorlage, Skill,
   Admin-Einstellung) mitgegeben werden kann. Keine Sonderfälle für einzelne Dienste, wenn ein allgemeiner Basistyp mit
   Konfiguration reicht.
4. **Version bei jeder Änderung am Integrationscode.** `manifest.json` und `VERSION` in `const.py` gemeinsam hochzählen
   (Semver) und einen Abschnitt im [CHANGELOG](../CHANGELOG.md) schreiben – sonst erkennen Home-Assistant-Instanzen kein
   Update. Reine Entwicklungsdoku und -werkzeuge brauchen keine neue Version.
5. **Monitoring mitdenken.** Was Ressourcen braucht (Arbeitsspeicher, Platte, Werkbank, externe Abfragen), soll messbar
   sein – im Admin unter Monitoring oder als Home-Assistant-Sensor.
6. **Klein und zügig mergen.** Kleine Merge Requests mit grüner Pipeline; lange offene Branches erzeugen Konflikte.

Bauen, Testen, Branches und Konventionen: [ENTWICKLUNG.md](ENTWICKLUNG.md).

## Prioritäten

**Kern:**
- Chat mit Anhängen und Kontextverwaltung – verdichten statt abschneiden ([ADR-0010](adr/0010-modellwechsel-zusammenfassung.md),
  [ADR-0017](adr/0017-lange-chats-zusammenfassen.md))
- Zwischenprompts und Teilaufgaben ([ADR-0008](adr/0008-zwischenprompts-unterchats.md))
- Code mit Arbeitsbereich
- Konnektoren und Skills ([ADR-0021](adr/0021-skills-und-konnektoren-n-zu-n.md), [ADR-0022](adr/0022-standard-skills-und-slash-befehle.md))
- Rechte, Freigaben, Protokoll und Richtlinien ([ADR-0012](adr/0012-auto-modus.md), [ADR-0013](adr/0013-rollen-und-teams.md),
  [ADR-0020](adr/0020-senden-nur-ueber-popup.md), Entwürfe [0023–0027](adr/README.md))
- Monitoring
- Diktat als Power-Feature

**Nicht Kern** (pflegen, nicht ausbauen):
- Sprachgespräch, bei dem das Modell antwortet
- Mail-Funktionen über Anbieter hinweg vereinheitlichen – bewusst nicht; die Anbieter sind zu verschieden

**Später:** Berichte an Leitungen aus Rollen und Teams, Modellgruppen mit persönlichen Schlüsseln – erst nach den
Richtlinien-Funktionen neu ansehen.

## Richtung (beschlossen, noch umzusetzen)

- **Konnektor-Vorlagen statt vieler fester Zugangsarten:** wenige Basistypen (etwa Bearer-Token, Basic, OAuth im Browser);
  Vorlagen bringen Formular, Prüfung, Auswahl-Dialoge und Logo mit und werden in einem eigenen Open-Source-Repository
  gepflegt. Erste Vorlagen: GitLab, Nextcloud, Matrix, Exchange (EWS). Ein ADR dazu folgt.
- **GitLab mit persönlichem Token:** Projekte aus einer Liste mit Suche auswählen.
- **Diffs** bei Codeänderungen (geänderte Dateien, Zeilen +/−).
- **Ressourcen-Monitoring** für Server und Werkbank.

## Offene Fragen

- Braucht der Chat Projekte, oder reichen sie im Code?
- Dateigrenzen und automatisches Aufräumen (Upload, Server, GitLab, Nextcloud, Werkbank).
- Monitoring eigenständig oder angebunden an ein vorhandenes Monitoring des Betreibers?

## Pflege

Nach jeder Abstimmung neue Richtungsentscheidungen und offene Fragen nachziehen. Schwer umkehrbare Entscheidungen bekommen
ein ADR; hier bleibt nur der Verweis.

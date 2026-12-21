---
# Vorlage nach MADR (Markdown Architectural Decision Records), deutsch.
status: vorgeschlagen
datum: 2026-12-14
entscheidung: Abstimmung am 16.12.2026; Freigabe mit dem Merge Request
---

# 0024: Datenklassen und Modellwahl – ablehnen statt still wechseln

## Status der Abstimmung

Status bleibt `vorgeschlagen`; angenommen wird mit der Freigabe des Merge Requests. Am 16.12.2026 abgestimmt:
**Ablehnen mit Wechselangebot statt stillem Wechsel** (Option 1). Die Optionen 2 und 3 gelten als verworfen.

## Ausgangslage

Heute gibt es zwei Zustände: Ein Chat ist „intern markiert“ (`datalock.py`) oder nicht. Ist er markiert, nimmt er kein
externes Modell mehr an, auch nicht als Notfall-Ausweichmodell. Ausgelöst wird das durch Zugänge, die nicht für
externe Modelle freigegeben sind, durch Datenregeln und durch „nur intern“-Skills. LLMitMir wählt nie von selbst ein
externes Modell (`providers.py`), und beim Modellwechsel fragt es zuerst (ADR-0010).

Die Richtlinie verlangt drei Klassen (öffentlich, intern, vertraulich+), dazu die Eigenschaft „personenbezogen“.
Sobald Daten der Klasse `intern` oder höher berührt werden, darf nur ein lokal gehostetes Modell laufen, technisch
erzwungen. An zwei Stellen widerspricht sich die Vorlage: „Modell festnageln“ und „auf lokales Modell umleiten“.

Zu klären: Wie verhält sich das zur bestehenden Sperre, was passiert bei einem Verstoß, woher kommt die Klasse, und was
ist ein „lokales“ Modell überhaupt?

## Entscheidungstreiber

- Kein Datenweg zu einem externen Modell, auch nicht über Zusammenfassungen oder Teilaufgaben (ADR-0010).
- Kein stiller Modellwechsel: Die Person sieht, welches Modell läuft und warum (Nachvollziehbarkeit, Kosten, Qualität).
- Die Klasse kommt aus Metadaten oder Admin-Einstellung, nicht aus einer Inhaltsvermutung.
- Das Bestehende (`datalock.py`) wird erweitert, nicht doppelt gebaut.
- „Lokal“ darf nicht aus einem Namen geraten werden.

## Optionen

1. **Ablehnen** mit Begründung; dazu ein Angebot „auf lokales Modell wechseln“, das die Person bestätigt.
2. **Automatisch auf ein lokales Modell umleiten**, mit Hinweis.
3. **Nur warnen**, die Person entscheidet.

## Entscheidung

Gewählt: **Option 1: ablehnen und Wechsel anbieten**, weil es technisch erzwingt, was die Richtlinie verlangt, und
trotzdem keinen stillen Wechsel erzeugt (passt zu ADR-0010: Wechsel nur mit Rückfrage).

1. **Drei Klassen plus Merkmal.** `öffentlich` < `intern` < `vertraulich+`, dazu das Merkmal `personenbezogen`
   (ja/nein). Die bestehende Sperre (`datalock.py`) bleibt als Vorstufe mit zwei Zuständen; sie wird um die höchste
   berührte Klasse erweitert. Die Markierung am Chat bleibt dauerhaft und gilt für Hauptchat und Teilaufgaben (wie
   heute). Die Klasse eines Chats ist die **höchste** berührte Klasse.
2. **Woher die Klasse kommt:** vom Admin je Konnektor (Pflicht beim Anlegen) und je Projekt (Standard `intern` für
   neue Projekte, vererbbar an Aufgaben); je Datei aus Metadaten (Nextcloud-Tags), nicht aus dem Inhalt; ohne Tag gilt
   die Klasse von Projekt bzw. Konnektor. Ein Scanner-Treffer („Vermerk Vertraulich“) hebt die Klasse an, senkt sie
   nie.
3. **Das Gate.** Ab `intern` laufen nur Modelle der Modellklasse `lokal`. Das gilt für Chat, Cowork, Code, geplante
   Aufgaben, Kachel-Läufe und Teilaufgaben, angeschlossen über den Prüfpunkt „vor dem Modellaufruf“.
4. **Bei einem Verstoß:** Ablehnung mit konkretem Grund („Datenklasse intern erfordert ein lokales Modell“),
   Protokolleintrag, **kein Fallback auf ein externes Modell**, auch nicht bei Ausfall des Anbieters. Dazu bietet
   die Oberfläche „auf lokales Modell wechseln“ an; die Person klickt, dann gilt ADR-0010 (Zusammenfassung aus Sicht
   des strengeren Modells). Läuft kein lokales Modell, bleibt es bei der Ablehnung. Unbeaufsichtigte Läufe (geplante
   Aufgaben, Kacheln) lehnen ab und melden es im Bericht; sie wechseln nicht von selbst.
5. **Modellklasse von Hand:** Jedes Modell ist `lokal`, `extern` oder `unklar`, vom Admin gesetzt. `unklar` gilt wie
   `extern`. Neue Modelle sind „nicht zugelassen“, bis der Admin sie freigibt (Herkunft, Lizenz, Hosting-Ort, Link zur
   Modellkarte). Das ist Voraussetzung des Gates und wird deshalb vorgezogen (Arbeitspaket zur Modellzulassung).
6. **Anzeige:** Im Chatkopf stehen Datenklasse und das Kennzeichen `lokal`/`extern`; ein gesperrtes externes Modell
   zeigt den Grund im Modellmenü.
7. **Geltungsbereich und Bestand:** nur bei aktiver Gruppen-Policy, Bestand ohne Klasse gilt als `intern`
   ([0023](0023-geltungsbereich-gruppen-richtlinie.md)).

### Folgen

- Gut, weil die Regel technisch erzwungen wird und die Person immer sieht, was geschieht.
- Gut, weil die bestehende Sperre weiterverwendet wird und sich schrittweise erweitern lässt.
- Schlecht, weil eine Ablehnung einen Klick mehr bedeutet als eine stille Umleitung.
- Schlecht, weil „intern“ als Standard viele Projekte auf lokale Modelle beschränkt; kleine lokale Modelle können
  schwächer sein. Der Admin muss die Klassen sorgfältig pflegen.
- Grenze: Was ein Modell aus gesperrten Daten in eigenen Worten schreibt, ist nur über die dauerhafte Markierung
  des Chats beherrschbar, nicht über Textfilter (wie bei `datalock.py` beschrieben).
- Grenze: Die Modellklasse ist eine Angabe des Admins; ob ein Anbieter wirklich lokal hostet, prüft LLMitMir nicht.

### Überprüfung

- `tests/test_datalock.py` und `tests/test_datenklasse.py` (später): höchste Klasse, Vererbung auf Teilaufgaben,
  Ablehnung ohne Fallback, auch bei Anbieterausfall; `unklar` gilt wie `extern`; ohne Policy unverändertes Verhalten.
- `tests_ha/`: ein Chat mit Daten der Klasse `intern` nimmt kein externes Modell an, ein Wechselangebot erscheint.

## Vor- und Nachteile der Optionen

### Option 1: Ablehnen und Wechsel anbieten

- Pro: erzwungen und nachvollziehbar, passt zu ADR-0010.
- Contra: ein Klick mehr; in unbeaufsichtigten Läufen bleibt nur die Ablehnung.

### Option 2: Automatisch umleiten (verworfen)

- Pro: bequem, Läufe brechen nicht ab.
- Contra: stiller Wechsel von Modell, Qualität und Kosten; widerspricht ADR-0010; Verlauf und Fähigkeiten ändern sich
  ohne Wissen der Person.

### Option 3: Nur warnen (verworfen)

- Pro: einfach.
- Contra: keine technische Erzwingung, erfüllt die Richtlinie nicht.

## Offene Fragen

- **Offen:** Zählt eine Datenregel („nur dem Hauptanbieter erlaubt“) als eigene Klasse oder bleibt sie daneben
  bestehen? Vorschlag: daneben, weil sie ein Modell des Hauptanbieters meint, nicht lokal gegen extern.
- **Offen:** Das Merkmal `personenbezogen` wird erfasst, wirkt aber zunächst nur im Protokoll und in der Anzeige. Ob es
  die Modellwahl zusätzlich einschränkt (z. B. nur Modelle mit Auftragsverarbeitung), ist offen.
- **Offen:** Reihenfolge der Prüfungen, wenn Gate und Scanner (Stufe „intern → umleiten“) beide über das Modell
  entscheiden: Vorschlag, zuerst das Gate; der Scanner hebt nur die Klasse an.

## Weitere Informationen

- Baut auf ADR-0010 (Modellwechsel mit Rückfrage) und dem bestehenden `datalock.py` auf; ersetzt sie nicht.
- Bezug: Issue #1 Punkte 1, 2, 10; Unter-Issues zu Datenklasse, Gate und Modellzulassung.
- Neu bewerten, wenn eine vierte Klasse oder mehrere Mandanten in einer Installation nötig werden.

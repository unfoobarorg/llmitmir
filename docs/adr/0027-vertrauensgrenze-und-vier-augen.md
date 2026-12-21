---
# Vorlage nach MADR (Markdown Architectural Decision Records), deutsch.
status: vorgeschlagen
datum: 2026-12-14
entscheidung: Abstimmung am 16.12.2026 (fremde Inhalte); Vier-Augen offen; Freigabe mit dem Merge Request
---

# 0027: Vertrauensgrenze für fremde Inhalte und Vier-Augen-Freigabe

## Status der Abstimmung

Status bleibt `vorgeschlagen`; angenommen wird mit der Freigabe des Merge Requests. Am 16.12.2026 abgestimmt:
**fremde Inhalte und Auto-Modus** (Taint je Lauf, Schreiben fragt auch im Auto-Modus, Option 1; Optionen 2 und 3 verworfen).
**Noch offen:** das **Vier-Augen-Prinzip** (Entscheidung Punkt 6 und 7, Optionen 4 und 5).

## Ausgangslage

Mails, Webseiten und Dateien sind fremde Inhalte; sie können Anweisungen enthalten, die das Modell befolgt
(Prompt-Injection). Die Richtlinie verlangt eine Herkunftskennzeichnung je Werkzeugergebnis, Taint-Tracking und
Bestätigung für schreibende Aktionen, die fremde Inhalte auslösen. Außerdem sollen Aktionen mit Außenwirkung (Mail
an externe Empfänger bei Daten ab `intern`, Freigaben für andere, Änderungen an Konnektoren oder Projekten) von einer
zweiten Person bestätigt werden.

Zwei Reibungen:

1. **Auto-Modus (ADR-0012).** Fast jedes Werkzeugergebnis ist „fremd ungeprüft“. Streng umgesetzt wäre jede
   schreibende Aktion bestätigungspflichtig und der Auto-Modus faktisch aus.
2. **Private Chats (ADR-0013).** „Bestätigung im selben Chat“ hieße, dass die zweite Person den Chat sieht. Chats sind
   privat.

## Entscheidungstreiber

- Lesen bleibt frei; geschützt wird, was etwas verändert oder nach außen geht.
- Der Auto-Modus bleibt nutzbar, solange kein fremder Inhalt im Kontext ist.
- Die zweite Person sieht nur, was sie zur Entscheidung braucht (Aktion, Ziel, Datenklasse), nie den Chat.
- Unbeaufsichtigte Läufe können niemanden fragen und lehnen deshalb ab.
- Keine Prüfung hängt allein am Urteil eines Modells; Regeln stehen im Code.

## Optionen

Fremde Inhalte:

1. **Taint je Lauf:** Sobald fremder, ungeprüfter Inhalt im Kontext ist, brauchen schreibende Aktionen eine
   Bestätigung, auch im Auto-Modus.
2. **Taint je Aktion:** Nur wenn die Aktion nachweislich aus fremdem Inhalt stammt (Datenflussverfolgung).
3. **Auto-Modus bleibt unverändert**, Hinweis im Chat.

Vier-Augen:

4. **Eigener Freigabeweg:** Die zweite Person sieht nur den Antrag.
5. **Bestätigung im selben Chat.**

## Entscheidung

Gewählt: **Option 1 (Taint je Lauf)** und **Option 4 (eigener Freigabeweg)**, weil Option 1 ohne Datenflussverfolgung
auskommt und der Auto-Modus für Läufe ohne fremden Inhalt erhalten bleibt, und weil Option 4 die Privatheit der Chats
wahrt.

1. **Herkunft je Werkzeugergebnis:** Jede Werkzeugnachricht trägt `quelle`, `datenklasse` und `vertrauen`
   (`system` | `person` | `fremd_geprüft` | `fremd_ungeprüft`). Werkzeugergebnisse bleiben in der Rolle `tool`, nie
   `system`. Typische Injection-Muster werden erkannt und markiert; wiederholte Treffer gelten als Sicherheitsvorfall.
2. **Taint je Lauf.** Ist `fremd_ungeprüft` im Kontext, gilt der Lauf als gefärbt; die Färbung **vererbt sich auf
   Teilaufgaben** und endet nicht innerhalb des Chats. Welche Quellen als `fremd_geprüft` gelten (z. B. Dateien aus
   eigenen Projekten), legt die Policy fest; Voreinstellung: alles, was nicht von der Person oder dem System kommt,
   ist ungeprüft.
3. **Folge im gefärbten Lauf:** Lesende Werkzeuge laufen weiter. Schreibende Aktionen sind **bestätigungspflichtig,
   auch bei „Immer erlauben“ und im Auto-Modus**; der Wächter (ADR-0012) darf in gefärbten Läufen nicht von „fragen“
   auf „erlauben“ wechseln. Die Sperrliste und die Rückholbarkeitsprüfung des Auto-Modus bleiben unverändert und gehen
   vor. **Unbeaufsichtigte Läufe** (geplante Aufgaben, Kacheln) lehnen die Aktion ab und melden es im Bericht.
4. **Verhältnis zum Auto-Modus:** ADR-0012 bleibt gültig. Ohne fremden Inhalt im Kontext (z. B. nur eigene Dateien
   und Eingaben der Person) verhält sich der Auto-Modus wie bisher; mit fremdem Inhalt fragt er bei Schreibaktionen,
   die ihm sonst erlaubt wären. Das ist die vorgesehene Verschärfung, keine Änderung der Sperrliste.
5. **Code aus Werkzeugergebnissen** läuft nur in der Sandbox, nie direkt in Home-Assistant-Diensten oder der Shell
   ohne Bestätigung.
6. **Vier-Augen-Freigabe** (**offen, noch nicht abgestimmt**; Vorschlag): Für festgelegte Aktionen (Mail an externe Empfänger bei Datenklasse `intern` oder höher,
   Freigaben für andere Personen, Änderungen an Konnektoren oder Projekten) entsteht ein **Antrag**. Die zweite Person
   sieht Aktion, Ziel und Datenklasse, **nicht den Chat und nicht den Inhalt**. Bestätigen dürfen nur Personen mit der
   Rechte-Rolle `Freigabe` ([0025](0025-gruppen-policy-und-rechte-rollen.md)), nie die antragstellende Person. Beide
   Personen stehen im Protokoll. Der Lauf wartet wie bei heutigen Freigaben, mit Zeitlimit; danach gilt die Aktion als
   abgelehnt.
7. **Vorschau:** Die zweite Person bekommt, was sie sieht, aus dem Antrag; das Sende-Popup (ADR-0020) bleibt die
   Bestätigung der antragstellenden Person.
8. **Geltung:** nur bei aktiver Gruppen-Policy ([0023](0023-geltungsbereich-gruppen-richtlinie.md)). Ohne Policy
   verhält sich der Auto-Modus wie heute.

### Folgen

- Gut, weil das Risiko „fremder Inhalt löst Schreibaktion aus“ technisch begrenzt wird, ohne Lesen zu bremsen.
- Gut, weil der Auto-Modus für Läufe ohne fremde Inhalte erhalten bleibt.
- Gut, weil die zweite Person nichts sieht, was ihr nicht gehört.
- Schlecht, weil ein gefärbter Lauf mehr Rückfragen erzeugt (z. B. nach dem ersten Lesen einer Mail); die Policy
  braucht eine Möglichkeit, vertrauenswürdige Quellen zu benennen.
- Schlecht, weil die Färbung je Lauf grob ist: Eine Aktion kann gefärbt sein, obwohl sie nichts mit dem Fremdinhalt zu
  tun hat.
- Grenze: Mustererkennung für Injection ist unvollständig. Der Schutz liegt in der Bestätigung, nicht in der Erkennung.

### Überprüfung

- `tests/test_herkunft.py` (später): Rolle bleibt `tool`, Taint wird gesetzt und an Teilaufgaben vererbt, Lesen
  bleibt frei, Schreiben im gefärbten Lauf fragt auch im Auto-Modus und bei „Immer erlauben“, unbeaufsichtigter Lauf
  lehnt ab.
- Tests der Vier-Augen-Freigabe: die zweite Person sieht nur den Antrag; Antragsteller kann nicht selbst bestätigen;
  Zeitlimit.
- Ein manueller Versuch im lokalen Home Assistant, vor dem Zusammenführen: Wie viele zusätzliche Rückfragen entstehen?

## Vor- und Nachteile der Optionen

### Option 1: Taint je Lauf

- Pro: einfach, ohne Datenflussverfolgung, sicher.
- Contra: viele Rückfragen, grob.

### Option 2: Taint je Aktion (verworfen)

- Pro: weniger Rückfragen.
- Contra: aufwendig, in einem Modell nicht zuverlässig nachzuverfolgen; falsche Entwarnung ist gefährlicher als eine
  Rückfrage.

### Option 3: Unverändert (verworfen)

- Pro: keine Reibung.
- Contra: erfüllt die Anforderung nicht; Injection löst Aktionen im Auto-Modus aus.

### Option 4: Eigener Freigabeweg

- Pro: Chats bleiben privat, die zweite Person sieht das Nötige.
- Contra: eigene Ansicht und Benachrichtigung nötig.

### Option 5: Im selben Chat

- Pro: einfach.
- Contra: widerspricht der Privatheit der Chats (ADR-0013).

## Offene Fragen

- **Offen:** Das Vier-Augen-Prinzip insgesamt (eigener Freigabeweg gegen Bestätigung im selben Chat) ist noch nicht
  beantwortet.
- **Offen:** Welche Quellen gelten als `fremd_geprüft`? Vorschlag: Dateien aus Projekten der Person und Einträge aus
  Konnektoren, die der Admin als vertrauenswürdig kennzeichnet.
- **Offen:** Ob die Färbung sich nach einer Bestätigung zurücksetzen darf. Vorschlag: nein, sie gilt für den
  Rest des Laufs.
- **Offen:** Wie oft darf eine Vier-Augen-Anfrage ablaufen, bevor die Person informiert wird, und gibt es eine
  Vertretung bei Abwesenheit der Freigebenden?
- **Offen:** Welche Aktionen genau unter Vier-Augen fallen; die Liste ist eine Vorlage der Richtlinie und gehört der
  Organisation.

## Weitere Informationen

- Baut auf ADR-0012 (Auto-Modus, Wächter, Sperrliste), ADR-0013 (private Chats) und ADR-0020 (Senden über Popup) auf.
- Bezug: Issue #1 Punkte 4 und 5; Unter-Issues zu Herkunft, Taint, Vier-Augen und Not-Aus.
- Neu bewerten, wenn eine zuverlässige Datenflussverfolgung zwischen Werkzeugergebnis und Aktion möglich wird.

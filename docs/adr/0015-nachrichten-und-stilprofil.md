---
status: vorgeschlagen
datum: 2026-11-29
entscheidung: Projektinhaber
---

# 0015: Nachrichten per Knopf senden und Schreibstil als persönlicher Skill

## Ausgangslage

LLMitMir soll Nachrichten in einem Popup entwerfen und auf Knopfdruck senden – zuerst als E-Mail, später über Matrix.
Ein Stil-Analyser lernt aus eigenen Texten, wie eine Person schreibt, und die Entwürfe folgen diesem Stil. Bisher sendet
nur das Modell selbst (`mail_send`), abgesichert durch Freigabe-Karte, Recht des Zugangs, Datenregeln und
Zugriffsprotokoll. Gesendete Mails enthalten Daten Dritter (Empfänger, Zitate, Inhalte); ein Stilprofil daraus ist
personenbezogen.

## Entscheidungstreiber

- Kein Weg am Recht des Zugangs und am Zugriffsprotokoll vorbei, auch nicht über das Popup.
- Das Modell darf nichts senden, was die Person nicht gesehen hat.
- Datensparsamkeit: so wenig wie möglich speichern, alles Gespeicherte sichtbar und löschbar.
- Gute Stiltreue (Nutzer: „das soll gut sein“) – dafür viel eigener Text als Grundlage.
- Wenig neuer Code: vorhandene Bausteine (Skills, Änderungskarte, `Manager.complete`, `lm-popup`) nutzen.

## Optionen

1. Popup ruft `mail_send` als Werkzeug über das Modell auf (mit Freigabe-Karte).
2. Popup sendet über einen eigenen Websocket-Befehl mit derselben Sendefunktion und denselben Prüfungen; der Klick ist die
   Freigabe. Stilprofil als persönlicher Skill.
3. Wie 2, aber das Stilprofil als eigene Datenart mit eigener Seite.

## Entscheidung

Gewählt: **Option 2**, weil sie die Prüfungen von `mail_send` wiederverwendet (gemeinsame Funktion `tools/mail.deliver`),
der Person eine doppelte Bestätigung erspart und Einsehen, Ändern, Löschen und „Nur für interne Modelle“ über die
Skills schon geregelt sind.

Im Einzelnen:

1. **Das Modell sendet im Popup nie.** Der Entwurf entsteht mit `Manager.complete()` ohne Werkzeuge und mit dem internen
   Standardmodell. Gesendet wird über `message/send` (`ws_messages.py`): Zugang muss senden dürfen, „nur lesen“ sperrt,
   Empfänger werden geprüft, das Zugriffsprotokoll hält Zugang, Ziel und Ergebnis fest (nie den Inhalt). Der Klick auf
   „Annehmen + Versenden“ ist die Freigabe; davor bleiben 10 Sekunden zum Zurücknehmen.
2. **Stilprofil = persönlicher Skill** „Mein Schreibstil“ mit Kennzeichen `style_profile`, standardmäßig „Nur für interne
   Modelle“. Höchstens eines je Person. Keine automatische Frist; die Skill-Richtlinien des Admins gelten.
3. **Analyser mit viel Input, aber ohne Speicher:** Quellen sind gesendete Mails (bis 300 je Zugang aus 12 Monaten, nur
   der eigene Text), Dateien, Nextcloud-Ordner und eingefügter Text – nicht die eigenen Prompts an LLMitMir. Rohtexte
   liegen nur im Arbeitsspeicher (zwei Stunden, nach dem Speichern verworfen), nie auf der Platte und nie beim
   Chat-Modell. Vorher werden Zitate, Signaturen und Kontaktdaten entfernt. Ausgewertet wird in Stufen je Textart, nur mit
   internen Modellen, nicht in geplanten Aufgaben. Die Person sieht vorher Menge und geschätzten Aufwand.
4. **Profilinhalt:** Regeln und höchstens fünf kurze Beispiele je Abschnitt, ohne Namen und Inhalte Dritter; die Person
   bestätigt es auf der Änderungskarte, vorher bewertet sie drei Probetexte.
5. **Lernen aus Korrekturen** ist standardmäßig an und abschaltbar (`style_learn`). Weicht die gesendete Fassung stark
   vom Entwurf ab, hält ein internes Modell eine Beobachtung auf Regelebene fest (nie den Text). Die Beobachtungen hängen
   am Profil, sind einzeln löschbar und ändern das Profil nur über eine bestätigte Änderung.
6. **Admin-Schalter** „Nachrichten generieren“ (`messages.enabled`) und „Schreibstil lernen“ (`messages.style`), beide
   standardmäßig an.

### Folgen

- Gut, weil Rechte und Protokoll beim Senden gleich greifen, egal ob Modell oder Person sendet.
- Gut, weil externe Modelle das Stilprofil nicht sehen und Rohtexte nirgends liegen bleiben.
- Schlecht, weil es neben `agent.execute` eine zweite Sendestelle gibt; Tests müssen beide Wege abdecken.
- Schlecht, weil gelöschte Rohtexte eine spätere Neuberechnung nicht ersparen (die Person sammelt dann neu).

### Überprüfung

- `tests/test_style.py`, `tests/test_messages.py`, `tests/test_style_tools.py`: Bereinigung, Grenzen, nur interne
  Modelle, Änderungskarte, keine Rohtexte im Ergebnis für das Modell.
- `frontend/test/message.test.ts`: Prüfung vor dem Senden, Rückgängig-Frist, Entwurf je Stelle.

## Vor- und Nachteile der Optionen

### Option 1: Senden über das Modell-Werkzeug

- Pro: nur ein Sendeweg.
- Contra: doppelte Bestätigung im Popup; das Modell müsste Text und Empfänger unverändert weitergeben.

### Option 2: Eigener Befehl, Profil als Skill

- Pro: einfache Bedienung, vorhandene Rechte- und Skill-Mechanik.
- Contra: zweite Sendestelle.

### Option 3: Profil als eigene Datenart

- Pro: freie Gestaltung.
- Contra: eigene Seite, eigenes Löschen und eigene Freigaben – mehr Code ohne Nutzen.

## Offene Fragen

- Matrix als Kanal und Quelle (Paket 19b, 30.11.2026, ergänzt solange „vorgeschlagen“): gleiche Regeln wie bei Mail –
  das Modell sendet nie, der Klick ist die Freigabe, sonst gelten die Regeln von `matrix_send` (ADR 0014). Gesendet wird
  nur in freigegebene Räume; ein gesperrter Zugang sendet nichts, das Popup bietet das Entsperren an. Als Quelle zählen
  nur eigene Nachrichten aus freigegebenen Räumen, nur entsperrt.
- „Bearbeiten“ an der Freigabe-Karte (30.11.2026, ergänzt solange „vorgeschlagen“): Sendet das Modell selbst
  (`mail_send`, `matrix_send`), öffnet „Bearbeiten“ das Popup mit seinem Entwurf. Das Popup sendet dann **nicht** selbst,
  sondern beantwortet die Karte (Entscheidung `edit`); das Werkzeug sendet einmal mit den geänderten Feldern, über
  denselben Weg mit Zugriffsprotokoll. Kanal und Zugang sind im Popup fest, damit die Zugangsfreigabe des Chats nicht
  umgangen wird. Im Auto-Modus fragen Nachrichten weiter immer (ADR 0012).
- Hinweis (keine Rechtsberatung): Bei dienstlichem Einsatz kann das Lernen aus dienstlichen Mails Datenschutz und
  Personalrat berühren – vor dem Einsatz in einer Organisation klären; dafür gibt es den Admin-Schalter.

## Weitere Informationen

Konzept und Antworten des Nutzers: Paket 19 der Featureliste vom 27.11.2026. Verwandt: ADR 0014 (Matrix).

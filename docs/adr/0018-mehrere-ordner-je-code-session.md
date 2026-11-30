---
status: vorgeschlagen
datum: 2026-11-30
entscheidung: Projektinhaber
---

# 0018: Mehrere Ordner je Code-Session, weitere Ordner nur nach Freigabe

## Ausgangslage

Eine Code-Session hat genau einen Ordner (`chat["env"]`, ADR 0016). Die `code_*`-Werkzeuge arbeiten nur darin. Für die
Arbeit braucht es aber manchmal einen zweiten Ordner: ein anderes Repo, eine Doku in der Nextcloud oder einen Blick in
einen Nachbarordner.

Außerdem war die Ordnergrenze nur „weich“. In Code sind auch die Gruppen Nextcloud/WebDAV und HTTP-Anfragen an. Mit
demselben Zugang erreichten sie alles, was der Token darf; dafür reichte die Freigabe des Zugangs.

## Entscheidungstreiber

- Standard bleibt eng: ohne Zutun nur der gewählte Ordner.
- Wer es vorher weiß, gibt der Session gleich mehrere Ordner – ohne Rückfragen im Lauf.
- Braucht das Modell unterwegs einen anderen Ordner, entscheidet die Person, ausnahmsweise und sichtbar.
- Die Grenze gilt für alle Wege mit dem Zugang eines Ordners, nicht nur für die Code-Werkzeuge.
- Unbeaufsichtigte Läufe bekommen nie neue Rechte.

## Optionen

1. **Hauptordner plus Liste weiterer Ordner; Rückfrage per Karte; Nextcloud/HTTP auf die Ordner begrenzt.**
2. Mehrere gleichrangige Ordner ohne Hauptordner.
3. Nur Rückfrage im Lauf, keine Ordner im Voraus.
4. Alles beim Alten (ein Ordner, Grenze nur für `code_*`).

## Entscheidung

Gewählt (Vorschlag, Antworten des Nutzers vom 30.11.2026): **Option 1**.

- **Weitere Ordner** (`chat["env_extra"]`, höchstens 5) neben dem Hauptordner. Jeder hat Art, Zugang, Projekt, Branch,
  Pfad, einen Kurznamen, die Quelle (`person` bzw. `freigabe`) und ein Recht.
  - **Von der Person hinzugefügt** („+“ → *Weiteren Ordner hinzufügen*, auch vor dem Start einer Session): gleichwertig
    mit dem Hauptordner, also lesen und schreiben. Schreiben fragt wie eingestellt nach, im Auto-Modus prüft der
    Wächter.
  - **Per Rückfrage freigegeben:** Recht *lesen* oder *schreiben*, wie die Person auf der Karte entscheidet.
  - Den Zugang eines selbst gewählten oder freigegebenen Ordners gilt für die Session als erlaubt (wie beim Hauptordner).
- **Werkzeuge:** Die `code_*`-Werkzeuge nehmen `ordner` (Kurzname); ohne ihn gilt der Hauptordner. Die `CLAUDE.md` jedes
  Ordners und der Ordner darüber stehen im Systemprompt. GitLab: ein Commit je Projekt und Antwort.
- **Rückfrage:** `code_ordner_anfragen` (Zugang, Projekt, Pfad, gewünschtes Recht, Grund) zeigt eine Karte: *Lesen
  erlauben*, *Lesen und schreiben*, *Ablehnen*. Sie erscheint immer, auch im Auto-Modus. Geplante Aufgaben fragen nie.
- **Grenze für Nextcloud und HTTP:** In einer Code-Session mit Ordner arbeiten `dav_list`, `dav_read`, `dav_write`,
  `dav_request` (Dateien) und `http_request` mit dem Zugang eines Ordners nur innerhalb der Ordner. Bei GitLab gilt
  das für die Projekte der Ordner. Sonst lehnt LLMitMir ab und verweist auf die Rückfrage. Kalender und Kontakte
  sowie Zugänge, die zu keinem Ordner gehören, prüft das nicht; dort gilt weiter die Freigabe je Zugang.
- **Teilaufgaben** arbeiten in den Ordnern des Hauptchats. Aufgabenläufe nehmen nur den Ordner der Aufgabe.

## Vor- und Nachteile der Optionen

- **Option 1:**
  - Vorteile: entspricht dem Wunsch, Standard bleibt eng, und die Rückfrage ist sichtbar. Die Grenze gilt auch für die
    anderen Werkzeuge.
  - Nachteile: mehr Zustand je Lauf (Stand je Speicher) und ein längerer Prompt. Eine GitLab-Projekt-ID als Zahl in
    `http_request` erkennt die Grenze nicht als erlaubt; dann fragt das Modell nach.
- **Option 2:** einfacher Begriff, bricht aber Seitenbereich, Aufgaben und Teilaufgaben, die einen Ordner erwarten.
- **Option 3:** stört bei geplanter Arbeit über mehrere Repos mit vielen Karten.
- **Option 4:** lässt die Lücke offen.

## Offene Fragen

- Seitenbereich *Dateien* und *Editor* zeigen nur den Hauptordner. Weitere Ordner stehen im Reiter *Umgebung*.
- Geplante Aufgaben mit mehreren Ordnern: später, über die Aufgabe selbst (ohne Rückfrage).
- Soll auch der Chat-Modus Ordner bekommen? Vorschlag: nein. Ordner bleiben Code; im Chat regeln Zugänge und Projekte
  den Zugriff.

## Weitere Informationen

ADR 0016 (Code statt Cowork), ADR 0012 (Auto-Modus). Umsetzung: `codeenv.py` (`add_extra`, `pick_folder`, `folder_guard`),
`tools/code.py` (`ordner`, `code_ordner_anfragen`, Commit je Projekt), `agent.py` (Prompt, Zugang je Ordner, Grenze),
`ws.py` (`chat/env_extra`, `chat/create` mit `env_extra`), Oberfläche `composer.ts`, `envpick.ts`, `chat.ts`, `codetabs.ts`.

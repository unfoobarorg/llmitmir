---
status: vorgeschlagen
datum: 2026-11-29
entscheidung: Projektinhaber
---

# 0016: LLMitMir Code ersetzt Cowork – Arbeit in GitLab- und Nextcloud-Ordnern

## Ausgangslage

Cowork war ein Chat mit `kind = "cowork"`: alle Werkzeuge, 60 Modellaufrufe, Schrittliste, Ergebnisse im Arbeitsbereich
des Chats. Gewünscht ist „Code“: arbeiten wie mit Claude Code in einem Ordner je Projekt – Unterordner, Markdown-Dateien,
eine `CLAUDE.md` als Index –, aber versioniert und nicht lokal, etwa in einem persönlichen GitLab-Repo mit den Projekten
als Ordnern auf oberster Ebene, oder in einer Nextcloud. Geplante Aufgaben sollen genauso arbeiten. Das berührt
Zugangsdaten, Rechte, Datenverlust und Kosten.

## Entscheidungstreiber

- Nichts verlieren: vorhandene Coworks, Aufgaben und das Zugriffsprotokoll bleiben nutzbar.
- Keine fremden Änderungen überschreiben (parallel am PC, in der Nextcloud, von anderen).
- Zugangsdaten verlassen LLMitMir nur zu ihrem Server; das Modell sieht sie nie.
- Ohne neue Infrastruktur nutzbar: Die Werkbank ist optional und gehört nicht zu dieser Integration.
- Der spätere Auto-Modus braucht je Aktion die Angabe, ob sie wiederherstellbar ist.

## Optionen

1. **Code als Chat-Art mit Umgebung; GitLab über die API aus Home Assistant, Nextcloud per WebDAV.**
2. Code mit Klon in der Werkbank-Sandbox (git in der Sandbox, Push auf einen Branch je Session).
3. Code neben Cowork als zusätzliche Art.
4. Nur Werkzeuge erweitern (Git- und Nextcloud-Befehle im Cowork), ohne Umgebung als Begriff.

## Entscheidung

Gewählt (Vorschlag): **Option 1**, weil sie ohne Werkbank und ohne neue Infrastruktur auskommt, das Token in Home
Assistant bleibt und die Regeln (Ordnergrenze, Konflikte, Commit) im Code durchgesetzt werden statt im Prompt.

- **Art und Überführung:** `kind = "code"` ersetzt `cowork`. Coworks werden beim Laden zu Code-Sessions mit Umgebung
  `arbeitsbereich`; `cowork` gilt beim Lesen weiter als Code. Alte Protokolleinträge behalten „cowork“.
- **Umgebung je Session** (`chat["env"]`): `arbeitsbereich`, `gitlab` (Zugang, Projekt, Branch, Ordner) oder `nextcloud`
  (Zugang, Ordner). Teilaufgaben arbeiten im Ordner ihres Hauptchats. Die Person wählt sie selbst; damit gilt der Zugang
  für diese Session als freigegeben.
- **GitLab:** Tree-, Files- und Commits-API mit dem Token des Zugangs, nur an dessen Adresse, ohne Weiterleitungen.
  Direkt auf dem gewählten Branch (Standard: Standard-Branch des Projekts), **ein Commit je Antwort**; Autor ist der
  Besitzer des Tokens, Text vom Modell, Zeile `Co-Authored-By: LLMitMir (<Modell>)`. Kein Branch je Session: Die
  Versionierung ist der Zweck, nicht die Prüfung. Ein Zugang auf „nur lesen“ committet nicht.
- **Nextcloud:** WebDAV mit `If-Match` auf das zuletzt gelesene ETag, neue Dateien mit `If-None-Match: *`.
- **Wie Claude Code:** `CLAUDE.md` des Ordners und aller Ordner darüber gelten zu Beginn, die eines Unterordners bei
  Bedarf. Geschrieben wird nur im gewählten Ordner (`..` und Pfade außerhalb werden abgelehnt).
- **Konflikte:** Vorhandene Dateien nur nach dem Lesen überschreiben. Ändert sich eine Datei seit dem Lesen, entscheidet
  die Person (neu anwenden, Kopie, überschreiben); unbeaufsichtigte Läufe legen immer eine Kopie an. Scheitert der Commit
  an einer zwischenzeitlichen Änderung, gehen die betroffenen Dateien als Kopie in den Commit.
- **Aufgaben:** Feld `env`; nur die Eigentümerin bzw. der Eigentümer ändert es (`taskedit.OWNER_ONLY`); der Zugang des
  Ordners gilt für die Läufe als erlaubt; Schreiben braucht die Freigabe `code_write` (gilt auch für Ändern und
  Verschieben, Löschen bleibt eigene Freigabe).
- **Rechte:** Code gibt es in der Expertenansicht für alle, wie vorher Cowork. Der Admin kann Code und einzelne Arten je
  Person sperren und die Größe je Datei festlegen (Standard 50 MB; `config["code"]`).
- **Kosten:** Modellaufrufe wie Cowork; GitLab begrenzt Anfragen (über 20 MB: 3 je 30 s, über 300 MB abgelehnt).
- **Wiederherstellbar:** GitLab über die Historie, Nextcloud über Versionen und Papierkorb, der Arbeitsbereich nicht
  (`codeenv.versioned`).

### Folgen

- Gut, weil nichts verloren geht, keine Werkbank nötig ist, das Token Home Assistant nicht verlässt und dieselbe Arbeit mit
  Claude Code am PC im selben Repo möglich bleibt (gemeinsame `CLAUDE.md`, Konfliktschutz).
- Schlecht, weil ohne Klon keine Befehle (Tests, Build) im Ordner laufen und große Binärdateien das Repo dauerhaft
  vergrößern. Änderungen einer Antwort, die bei einem Neustart von Home Assistant mitten im Lauf noch nicht committet
  sind, gehen verloren.

### Überprüfung

- `tests/test_codeenv.py`: Überführung, Umgebung prüfen, Ordnergrenze, `CLAUDE.md`-Kette, ein Commit je Antwort mit
  `last_commit_id`, Konfliktkarte und Kopie, Rückfall beim Commit, Nextcloud mit ETag, Rechte der Aufgabe.
- `frontend/test/codemode.test.ts`: Schalter Chat | Code und Anzeige der Umgebung.

## Vor- und Nachteile der Optionen

### Option 1: Chat-Art mit Umgebung, API aus Home Assistant

- Pro: keine Werkbank, kein Klon, Token bleibt in Home Assistant; Regeln im Code; Aufgaben bekommen dauerhafte Ordner.
- Contra: keine Befehle im Ordner; je Anbieter eine eigene API (zuerst nur GitLab).

### Option 2: Klon in der Werkbank-Sandbox

- Pro: Befehle, Tests und Build möglich; jeder Git-Server.
- Contra: braucht die Werkbank und dort dauerhaften Speicher; Token in einer Sandbox mit Internet; ohne dauerhaften Ordner
  muss nach jeder Antwort gepusht werden.

### Option 3: Code neben Cowork

- Pro: kein Risiko für bestehende Coworks.
- Contra: widerspricht dem Wunsch („Cowork soll weg“); doppelte Pflege.

### Option 4: Nur Werkzeuge erweitern

- Pro: wenig Aufwand.
- Contra: Ordnergrenze und Konfliktregeln hingen am Prompt; kein Schalter Chat | Code.

## Offene Fragen

- Gegen ein echtes GitLab prüfen: Antwort bei veraltetem `last_commit_id`, Kopf `X-Gitlab-Last-Commit-Id` bei `HEAD`,
  `move` ohne Inhalt behält die Datei.
- Admin-Oberfläche für `config["code"]` und die Felder „Ordner“ auf Aufgaben- und Projektseite (nach dem Auto-Save).
- Später: Klon in der Werkbank für Code-Projekte mit Befehlen (Option 2 als Ergänzung, eigener ADR), GitHub und Gitea.

## Weitere Informationen

- Ergänzt die Freigaben je Agent (`policy.py`) und ADR-0008 (Teilaufgaben arbeiten im Ordner ihres Hauptchats).
- Grundlage für den Auto-Modus und für die Reiter Environment, Dateibrowser und Texteditor im Split-Screen.

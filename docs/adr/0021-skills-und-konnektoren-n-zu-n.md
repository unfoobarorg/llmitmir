---
status: vorgeschlagen
datum: 2026-12-01
entscheidung: Projektinhaber
---

# 0021: Skills und Konnektor-Verbindungen sind frei zugeordnet (n:n)

## Ausgangslage

Bis dahin gehörte zu jeder Verbindung eines Konnektors **höchstens ein Skill**, und der Skill gehörte **fest** zu ihr:

- Am Skill stand `connection_id` (und `connector_id`), `connectors.skill_of` fand genau einen Skill je Verbindung.
- Der Skill einer Verbindung war gesperrt: auf der Seite „Skills“ ausgegraut unter „Skills von Konnektoren“, ändern und löschen
  nur über die Seite „Konnektoren“ (`via_connector`), im Chat lehnten `skill_save` und `skill_delete` ihn ab.
- „Trennen“ einer Verbindung löschte den Zugang **und** den Skill mit.
- Anlegen ging nur dort: „Skill hinterlegen“ öffnete einen leeren neuen Skill, `konnektor_skill` gab es nur im geführten
  Einrichtungs-Chat. Ein vorhandener Skill ließ sich nicht zuordnen.

Anlass (Nutzer, 01.12.2026): Ein im Chat angelegter Skill für Exchange hing an keiner Verbindung und ließ sich nicht an sie
hängen. Wunsch: „Ein Skill darf an mehreren Konnektoren hängen und ein Konnektor mehrere Skills haben – n:n.“ Beispiele:
ein Kontext-Skill, ein Schreib-Skill, ein Skill je Aufgabe an derselben Verbindung.

## Entscheidungstreiber

- Frei zuordnen, in beide Richtungen (von der Verbindung und vom Skill aus), auch im Chat.
- Nichts Gesperrtes mehr, das niemand ändern darf: Ohne einen einzelnen Besitzer gibt es keinen Grund für die Sperre.
- Das Modell sieht keinen Skill, dessen Verbindungen nicht nutzbar sind (Konnektor aus oder gelöscht, bei externen Modellen
  nicht freigegeben) – wie bisher.
- Kein Datenverlust: Wissen im Skill-Text soll ein Trennen überstehen.
- Möglichst wenig neue Begriffe und Felder.

## Optionen

1. Beim Stand bleiben (1:1, fest), nur „vorhandenen Skill zuordnen“ ergänzen.
2. Neues Feld `connection_ids` am Skill, daneben die Zugangsliste `credentials`.
3. Die vorhandene Zugangsliste `credentials` des Skills ist die Zuordnung: Steht die Id einer Verbindung darin, gehört der
   Skill zu ihr. `connection_id` und `connector_id` am Skill entfallen.

## Entscheidung

Option 3.

- **Datenmodell:** `skill["credentials"]` (die Liste „Zugänge, die dieser Skill nutzt“ ist schon n:n). Eine **Verbindung** ist
  ein Zugang mit `connector_id`. Beim Laden entfernt `connectors.migrate_skills` die beiden alten Felder; die Id stand bei
  festen Skills schon in der Liste und wird bei Bedarf ergänzt (idempotent). Ein Zurückspielen einer alten Version behandelt
  die Skills danach als normale Skills.
- **Sichtbarkeit für das Modell:** Ein Skill ohne Verbindung ist nie betroffen. Hat er Verbindungen, sieht ihn ein Lauf,
  wenn **mindestens eine** davon dort nutzbar ist (`connectors.hidden_skills`, `Agent.allowed_skills`). Gesperrter Konnektor
  und externes Modell ohne Freigabe der Verbindung zählen als nicht nutzbar, wie bei freien Zugängen.
- **Keine Sperre mehr:** Zugeordnete Skills sind normale Skills: auf der Seite „Skills“ änderbar und löschbar, im Chat mit
  `skill_save`/`skill_delete` (mit Änderungskarte). In der Liste zeigt ein Chip den Konnektor (bei mehreren „n Konnektoren“),
  „gesperrt“, wenn keine Verbindung nutzbar ist. Der **Zugang** der Verbindung bleibt gesperrt (nur über die Konnektor-Seite).
- **Zuordnen und Lösen:**
  - Konnektor-Seite: je Verbindung die Skills mit „Bearbeiten“ und „Lösen“ (der Skill bleibt), „Skill hinzufügen“ wählt
    vorhandene Skills (Mehrfachauswahl) oder legt einen neuen an, der gleich zugeordnet ist. Neuer Befehl `connector/skills`
    (`add`, `remove`); der Skill bekommt eine neue Version (`rev`), damit offene Skill-Seiten den Auto-Save-Konflikt melden.
  - Skill-Seite: Verbindungen stehen bei „Zugänge, die dieser Skill nutzt“ und lassen sich anhaken.
  - Chat: `skill_save` mit `zugaenge` (Namen, auch von Verbindungen); nicht sichtbare Zugänge bleiben beim Ändern der Liste
    erhalten. `konnektor_skill` (nur im Einrichtungs-Chat) legt mit `name` einen weiteren Skill der Verbindung an oder ändert
    einen und fragt bei mehreren ohne Namen nach.
- **Zuordnen gibt keine Rechte.** Die Liste `skill["credentials"]` bestimmt nicht, was ein Lauf mit einem Zugang darf: Die
  Zugangsfreigabe im Chat (Karte, Kategorie, „nur lesen“, Datenregeln, externe Modelle) bleibt unverändert und gilt je Aufruf.
  `skill_load` nennt dem Modell die Zugänge des Skills nur als Hinweis (`tools/misc.py`), und nur die, die der Lauf nutzen darf.
- **Sperre für interne Daten (`datalock.py`) unverändert:** Ein Chat wird durch `internal_only` am Skill oder durch einen Aufruf mit
  einem für externe Modelle geschlossenen Zugang gesperrt – nicht durch die Zuordnung. Test: `tests/test_datalock.py`.
- **Trennen** einer Verbindung löscht nur den Zugang; die Skills bleiben, die Zuordnung fällt weg (`delete_credential`
  entfernt die Id aus allen Zugangslisten). Die Rückfrage nennt die Skills; die Antwort von `connector/disconnect` enthält
  ihre Namen.
- Ändern sich Skill-Texte nicht, wird nicht neu gegen Skill-Richtlinien geprüft (die Zuordnung ändert den Text nicht).
- Migration getestet (`tests/test_connectors.py`): Ein alter Skill mit `connection_id` ist danach in jedem Lauf genauso sichtbar oder versteckt wie vorher.

## Vor- und Nachteile der Optionen

1. **Nur ergänzen:** wenig Aufwand, aber ein Skill an zwei Konnektoren und mehrere Skills je Verbindung gingen weiter nicht;
   die Sperre bliebe.
2. **Neues Feld:** eindeutig, aber zwei Listen für fast dasselbe (`credentials`, `connection_ids`), die auseinanderlaufen können;
   `delete_credential` müsste beide pflegen.
3. **Gewählt:** keine neue Datenstruktur, Zuordnen von beiden Seiten mit derselben Liste, Trennen räumt von allein auf.
   Nachteile: Die Liste bedeutet zwei Dinge („nutzt diesen Zugang“ und „gehört zu dieser Verbindung“) – für Verbindungen sind
   beide dasselbe; `skill.credentials` ist unabhängig von der Liste der Zugänge des Projekts. Wer die Verbindung in der
   Zugangsliste abwählt, löst damit auch die Zuordnung.

## Folgen

- Alte Fenster, die `via_connector`/`connection_id` schicken, laufen weiter (die Felder werden ignoriert).
- Neue Texte in `locales/en.json`, Test in `tests/test_connectors.py`, `tests_ha/test_connectors.py`,
  `frontend/test/skilllinks.test.ts`.
- Admin-Konnektoren (Katalog) sind nicht betroffen; zentrale Skills des Admins bleiben getrennt.

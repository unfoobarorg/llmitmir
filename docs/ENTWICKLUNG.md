# Entwicklung

*Zurück zur [README](../README.md).*

Entwickelt wird auf [git.unfoobar.org/ha-integrations/llmitmir](https://git.unfoobar.org/ha-integrations/llmitmir)
(Merge Requests nach `dev`, Release über `main`). [github.com/unfoobarorg/llmitmir](https://github.com/unfoobarorg/llmitmir)
ist ein Spiegel – darüber installiert HACS die Integration; Änderungen dort gehen beim nächsten Spiegeln verloren.

## Bauen

```bash
npm ci
npm run build      # baut custom_components/llmitmir/frontend/llmitmir-panel.js und THIRD_PARTY_LICENSES.txt (beide eingecheckt)
npm run watch      # baut das Bundle bei jeder Änderung neu (ohne Lizenzdatei)
npm run check      # TypeScript prüfen
npm test           # Frontend-Logik ohne Browser (Raster, Vorlesetext, Achsen, sichere Bildadressen)
```

Das Frontend wird nur in `frontend/src/*.ts` geändert, nie im Bundle. Texte gibt es auf Deutsch (Quelle) und Englisch
(`frontend/src/i18n.ts`, `custom_components/llmitmir/translations/`).

## Tests

```bash
pip install -r requirements_test.txt
PYTHONPATH=. pytest                 # tests/: ohne Home Assistant – Logik, Sicherheit, Werkbank, Projektregeln
ruff check .

# eigene Umgebung (Python 3.14; installiert Home Assistant mit)
pip install -r requirements_test_ha.txt
PYTHONPATH=. pytest tests_ha        # gegen ein echtes Home Assistant – Einrichtung, Rechte, Trennung der Personen
```

- `tests/` lädt die Module ohne Home Assistant; was HA importiert, bekommt Attrappen nur während des Ladens
  (`tests/_lm.py`). Die Zeitzone stellen die Tests selbst ein.
- `tests_ha/` nutzt `pytest-homeassistant-custom-component`; die Version in `requirements_test_ha.txt` legt die
  HA-Version fest. Die CI testet zusätzlich die Mindestversion aus `hacs.json`.
- `tests/fixtures/grid_cases.json` prüfen beide Seiten: `dashboards.py` (Python) und `grid.ts` (Node).
- Ein bekannter, noch offener Fehler steht als `xfail(strict=True)` mit seiner ID im Test. Ist er behoben, schlägt der
  Test als „XPASS“ fehl – dann den Marker entfernen.

## CI (`.gitlab-ci.yml`)

Die Pipeline ist gestuft: schnell vor dem Merge nach `dev`, voll vor `main`. Grund: Der Runner führt Jobs nacheinander
aus, und jeder Branch wird ohnehin vor dem Push im lokalen Home Assistant getestet (ADR-0004).

| Stufe | Jobs |
|---|---|
| lint | ruff, Syntax aller Python-Module, JSON, Shell-Skripte der Werkbank |
| test | Unit-Tests (`unit` mit Python 3.14, `unit-py313` mit 3.13) · HA-Tests gegen die aktuelle (`homeassistant`, Python 3.14) und die Mindestversion (`homeassistant-py313`) · neuestes HA (nur Warnung) · Frontend: tsc, Tests, Bundle und Lizenzdatei aktuell · Schwachstellen: `pip-audit` (Abhängigkeiten aus dem Manifest) und `npm audit` (nur Warnung) |
| release | nur für `main`, Merge Requests nach `main` und Tags: dieselben Tests mit `--runxfail` (kein offener Befund) · ein Tag muss der Version im Manifest entsprechen |

Welche Jobs wann laufen:

| Anlass | Jobs |
|---|---|
| Merge Request nach `dev` | `lint`, `unit` (3.14), `frontend` · `homeassistant` (3.14) nur, wenn sich `custom_components/**/*.py`, `custom_components/**/manifest.json`, `tests_ha/**`, `requirements*.txt` oder `.gitlab-ci.yml` ändern |
| Push auf `dev` (nach dem Merge) | `lint`, `unit` (3.14), `frontend` |
| Merge Request nach `main`, Push auf `main`, Tag, nächtlicher Lauf (`schedule`) | volles Programm: beide Matrizen, Audits, dazu die Release-Jobs (`--runxfail`) |
| `homeassistant-latest` | nur nächtlich und auf `main` (nur Warnung) |

Wer `dev` ändert, muss also nicht auf die Mindestversion und die Audits warten – die laufen vor `main` und nachts.
Die gemeinsamen Regeln stehen in `.rules-voll`; ein neuer Job, der nur im vollen Programm laufen soll, nimmt
`rules: [!reference [.rules-voll, rules]]`.

## Konventionen

- Version in `custom_components/llmitmir/manifest.json` und `VERSION` in `const.py` immer gemeinsam hochzählen
  (Semver); Änderungen in [CHANGELOG.md](../CHANGELOG.md) eintragen.
- Logik möglichst in HA-freien, testbaren Modulen (`access.py`, `taskedit.py`, `credentials.py`, `dashboards.py` …).
- Das Repository ist öffentlich: keine Geheimnisse, internen Adressen oder persönlichen Daten in Code, Tests und Commits
  (`tests/test_release.py` sucht nach Token-Mustern).
- **Popups und Seiten mit Leiste oder festem Kopf/Fuß:** Leiste, Kopf und Fuß stehen, nur der Inhalt scrollt – als
  eigener Scrollbereich (`flex: 1; min-height: 0; overflow-y: auto`), nicht die ganze Seite mit `position: sticky`.
  Vorlage: `settingsLayout()` in `frontend/src/setui.ts` (`.snav` und `.sc` scrollen getrennt), Popups über
  `lm-popup` (`frontend/src/popup.ts`). Eingebettete Seiten (`embedded`) scrollen nie selbst.
  `frontend/test/scrollareas.test.ts` prüft das.

## Sprachen

- Deutsch ist die Ausgangssprache: Der deutsche Text ist zugleich der Schlüssel. Die Übersetzungen stehen in
  `custom_components/llmitmir/locales/<code>.json` – eine Datei für Panel und Backend.
- **Panel:** jeder sichtbare Text läuft über `t("…", { platzhalter })` aus `frontend/src/i18n.ts`; Texte vom Server
  (Fehlermeldungen, Prüfergebnisse, Zeitpläne, Werkzeugnamen) über `tb(…)`, das auch Muster mit Platzhaltern erkennt
  („Zugang „{name}“ nicht verfügbar“). Datum und Zahlen mit `dateLocale()`. Websocket-Fehler übersetzt `Api.ws` zentral.
- **Backend:** `i18n.py` kennt die gewählte Sprache je Person (`Manager.lang`) und übersetzt Texte, die ohne Panel
  ankommen (Push-Nachrichten, Hinweise im Chat): `I18N.t(text, lang, **platzhalter)` und `I18N.tr(fertiger_text, lang)`.
  Fehlermeldungen bleiben deutsch und brauchen nur einen Eintrag in `locales/en.json`.
- **Tests:** `frontend/test/i18n.test.ts` findet deutsche Texte außerhalb von `t()` und fehlende Übersetzungen,
  `tests/test_i18n.py` prüft, dass jede angezeigte Fehlermeldung und jeder Werkzeugname übersetzt ist. Bewusste
  Ausnahmen markiert `// i18n-ok` (Zeile) bzw. `i18n-ok-file` (Datei).
- **Neue Sprache:** `locales/<code>.json` mit denselben Schlüsseln anlegen und in `LANGUAGES` (`frontend/src/i18n.ts`)
  eintragen; das Backend lädt die Datei von selbst. Für die Werkbank-Anleitung `docs/WERKBANK.<code>.md` ergänzen.

## Aufbau

| Bereich | Dateien |
|---|---|
| Einrichtung, Panel | `__init__.py`, `config_flow.py`, `const.py`, `manifest.json`; Auslieferung des Panel-Skripts (Hash, `.gz`/`.br`) `panelfiles.py` |
| Chat- und Code-Schleife, Freigaben | `agent.py` |
| LLMitMir Code: Umgebung (GitLab, Nextcloud), CLAUDE.md, Konflikte, Commit | `codeenv.py` (HA-frei), `tools/code.py`; WS `code/options`, `code/browse`, `code/mkdir`, `code/new_project`, `chat/env`; Oberfläche `frontend/src/codemode.ts`, `envpick.ts`; Seitenbereich `codetabs.ts` (Reiter Umgebung, Dateien, Editor; WS `code/files`, `code/file_get`, `code/file_put`) |
| Anbieter, Modelle, Kosten | `provider.py`, `providers.py`, `models.py`, `claude_client.py`, `claude_convert.py`, `pricing.py` |
| Schnittstellen des Panels | `ws.py` (Websocket), `http.py` (Dateien, Vorschau, Sprache, Import) |
| Speicher, Lebensdauer | `storage.py`, `retention.py` |
| Globale Suche, Farbmarken | `search.py` (HA-frei: Syntax, Bewertung, Index im Arbeitsspeicher; WS `search`, `admin/search_index_trim`), `colors.py`; Popup `frontend/src/search.ts`, `searchquery.ts` (getestet), `popup.ts` |
| Sektionen der Seitenleiste | `sections.py` (HA-frei: Anlegen, Reihenfolge, Löschen, Modus Chat | Code samt einmaliger Zuordnung `migrate_modes`; WS `section/save`, `section/move`, `section/delete`, `section/assign`, `project/order`, `mode/set`; Felder `section_id` und `mode` an Projekt und Sektion, `section_id` am Hauptchat); Oberfläche `frontend/src/sections.ts` (Einteilung und Ziehen-Regeln, getestet), Aufbau in `main.ts` |
| Hintergründe | `backgrounds.py` (HA-frei: Beschreibung, Emoji-Prüfung, Bildprüfung mit Pillow, Höchstzahl; WS `background/set`, `background/add`, `background/delete`; Admin `backgrounds.limit`; Feld `bg`; Ablage `files/background/img/`); Oberfläche `frontend/src/backgrounds.ts` (Logik, Kontrast, getestet), `bgstyle.ts`, `bgimages.ts`, `bgimageslist.ts` (Bildverwaltung, auch in den Einstellungen), `bgpicker.ts`; ADR 0011 |
| Split-Screen, Session Rail | `ctxparts.py` (HA-frei: Kontext einer Anfrage nach Art, gemessen in `ToolContext._measure`, gespeichert als `chat.ctx` mit Gruppen `GROUPS` und Einzelheiten; „Session zusammenfassen“ über WS `chat/compact` → `Manager.compact_now`); `frontend/src/splitview.ts` (Rahmen, Reiter), `sessionrail.ts`, `splitlogic.ts` (getestet) |
| Standard-Skills, Slash-Befehle | `skillsauto.py` (HA-frei: Standard-Skills global/Projekt, `chat.skills_loaded`, Grenzen, Block „Geladene Skills“ in `ToolContext.system_prompt`; WS `chat/skills`), `frontend/src/slash.ts` (getestet: Befehle, Vorschläge), Ausführung in `composer.ts` (ADR-0022) |
| Miniaturen verarbeiteter Bilder | `imagethumbs.py` (HA-frei: Vorschau, Einträge, nur `data:`-JPEG), gemerkt in `tools/files.py` (`_note_image`) und `ToolContext.execute` (Feld `images` am Werkzeugschritt); `frontend/src/thumbs.ts`, `thumblogic.ts` (getestet), Großansicht in `viewer.ts` |
| Aufgaben, Teilen | `scheduler.py`, `cron.py`, `sharing.py`, `taskedit.py`, `taskkeys.py`, `tasknotify.py`, `inbox.py` |
| Dashboards | `dashboards.py`, `access.py`, `boards.py` |
| Rollen & Teams, Pflichtaufgaben | `org.py`, `roletasks.py` (HA-frei; Rollen in `skillcheck.py`, Abgleich in `Manager.sync_role_tasks`, vor jedem Lauf im `scheduler.py`; Bereiche `org`, `role_tasks` von `admin/save`, geprüft in `ws._org_plan`; WS `org/mine`, `task/role_credentials`); Oberfläche `frontend/src/orgadmin.ts` (Admin), `roletask.ts` (Person), ADR-0013 |
| Zugänge | `credentials.py`, `credcheck.py`, `ews.py`, `ntlm.py`, `mailbox.py` |
| Nutzerverwaltung mit AD/LDAP | `idm.py` (Plan HA-frei, `read_directory` mit ldap3, `apply` mit `hass.auth`; WS `admin/idm_preview`, `admin/idm_apply`) |
| Wartungsmodus, Sensor laufende Agenten | `maintenance.py`, `sensor.py`, `services.yaml` |
| Trusted-AI-Zentrale: Export, Auffälligkeiten, Entzug | `auditexport.py` (HA-frei; WS `admin/agent_stop`, `admin/revoke`, `admin/anomalies`, `admin/audit_export_test`) |
| MCP-Konnektoren | `mcp.py` (HA-frei; Werkzeuge je Lauf in `ToolContext.mcp_tools`, WS `admin/mcp_tools`) |
| Datenregeln, Wächter | `datarules.py` (HA-frei; eingehängt in `ToolContext._data_guard` vor dem Werkzeug) |
| Modellwechsel mitten im Chat, Zusammenfassung | `modelswitch.py` (HA-frei; `Manager.switch_check`, `Manager.maybe_summarize` vor jedem Schritt, `ToolContext.history_view`; Panel `frontend/src/modelswitch.ts`, `switchdialog.ts`; ADR 0010) |
| Chats mit internen Daten sperren | `datalock.py` (HA-frei; markiert in `ToolContext.execute`, Sperre in `Manager.chat_lock`, letzte Schranke in `ToolContext._guard_external` vor jeder Anfrage) |
| Konnektoren, Nextcloud Login Flow v2 | `connectors.py` (HA-frei; WS `connector/*` in `ws.py`, Seite `frontend/src/connectors.ts`) |
| Zentrale Skills, Skill-Richtlinien | `skillcheck.py` (Prüflogik HA-frei; `check_skill`/`recheck_all` mit dem Manager) |
| Freigabe von Zugängen je Agent, Art des Zugangs | `policy.py` (HA-frei; eingehängt in `ToolContext._approve_creds`) |
| Agenten-Identitäten, Zugriffsprotokoll | `audit.py` (HA-frei; eingehängt in `ToolContext.execute`, Admin → Monitoring in `frontend/src/monitoring.ts`) |
| Werkzeuge | `tools/` – Übersicht in [WERKZEUGE.md](WERKZEUGE.md) |
| Frontend | `frontend/src/` (Lit, esbuild, marked + DOMPurify); 3D-Roboter `robot3d.ts`, Sprachgespräch `voice*.ts`, Dashboards `pages3.ts`, `grid.ts`, `tiles/` |
| Werkbank | `werkbank/` – siehe [WERKBANK.md](WERKBANK.md) |

**Seitenbereich erweitern (Split-Screen):** Ein neuer Reiter meldet sich mit `registerSideTab({ id, icon, label, order, when, render })`
aus `frontend/src/splitview.ts` an; `when(chat)` legt fest, in welchen Chats es ihn gibt (z. B. nur Code), `render(chat, { target })`
liefert den Inhalt. Öffnen geht von überall mit `openSide(reiter, ziel)` oder dem Ereignis `lm-open-side`
(`{ tab, target }`, `bubbles` und `composed`), etwa eine Datei aus dem Chat im Editor. Breite, offen/zu und aufgeklappte
Abschnitte speichert der Bereich je Gerät; Abschnitte heißen `reiter:abschnitt` (`side.sectionOpen`, `side.setSection`).
Der Seitenbereich ist kein Popup: Chat und Bereich bleiben gleichzeitig bedienbar. Eingebettete Seiten (iframe) gehören
nicht in den Rahmen, sondern in den Reiter, der sie braucht – mit eigener Sandbox.

Daten liegen je Person unter `<config>/.storage/llmitmir/<user_id>/` (Chats als Dateien, `files/`, `tiles/`), die
Admin-Konfiguration in `.storage/llmitmir.config`, das Kostenbuch in `.storage/llmitmir.billing`, das
Zugriffsprotokoll in `.storage/llmitmir_audit/` (eine JSONL-Datei je Tag plus `agents.json`).

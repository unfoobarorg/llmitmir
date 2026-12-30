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
pip install -c constraints_test_ha.txt -r requirements_test_ha.txt
PYTHONPATH=. pytest tests_ha -n auto # gegen ein echtes Home Assistant – Einrichtung, Rechte, Trennung der Personen (parallel)
```

- `tests/` lädt die Module ohne Home Assistant; was HA importiert, bekommt Attrappen nur während des Ladens
  (`tests/_lm.py`). Die Zeitzone stellen die Tests selbst ein.
- `tests_ha/` nutzt `pytest-homeassistant-custom-component`; die Version in `requirements_test_ha.txt` legt die
  HA-Version fest. Die CI testet zusätzlich die Mindestversion aus `hacs.json`.
- `tests/fixtures/grid_cases.json` prüfen beide Seiten: `dashboards.py` (Python) und `grid.ts` (Node).
- Suchqualität: `tests/websuche_messen.py` misst den Testsatz `tests/fixtures/websuche_testsatz.json` gegen eine
  SearXNG-URL (Vorher/Nachher von Bereinigung, Relevanzfilter und Fachbereichen). Schickt echte Suchanfragen, deshalb nicht
  Teil von pytest und der CI; höchstens eine Anfrage je Suchtext und Engine, mindestens 3 s Pause. `--auswerten` wertet eine
  gespeicherte Messung ohne Netz neu aus.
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

Wohin sich LLMitMir entwickelt, was Kern ist und welche Grundregeln gelten: [ZIELBILD.md](ZIELBILD.md).

- **Expertenansicht zuerst:** Neue Funktionen entstehen in der Expertenansicht; was in die einfache Ansicht kommt, wird
  danach bewusst entschieden.
- **Software oder Schulung:** Arbeitsweisen (Ordnerstruktur, ADRs, Teilaufgaben, Zusammenarbeit) gehören in Doku und
  Schulung, nicht in Code.
- **Code klein halten:** Was sich als Konfiguration mitgeben lässt (Vorlage, Skill, Admin-Einstellung), wird nicht fest
  eingebaut.
- **Monitoring:** Funktionen mit spürbarem Ressourcenbedarf liefern Messwerte (Admin → Monitoring oder Sensor).
- Version in `custom_components/llmitmir/manifest.json` und `VERSION` in `const.py` bei jeder Änderung am
  Integrationscode gemeinsam hochzählen (Semver), sonst erkennt Home Assistant das Update nicht; Änderungen in
  [CHANGELOG.md](../CHANGELOG.md) eintragen. Reine Entwicklungsdoku und -werkzeuge brauchen keine neue Version.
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
| Meldestelle für Admins | `meldestelle.py` (HA-frei: Arten, Stand, Versand), `meldekanaele.py` (E-Mail, HA-Push, Anbindung), `anbieterwacht.py` (HA-frei: Schwelle für gestörte Anbieter); WS `meldestelle/*` in `ws_meldestelle.py`; Oberfläche `frontend/src/meldestelle.ts`, `meldelogik.ts` (getestet). **Neuer Auslöser:** `Art` in `ARTEN` eintragen, beide Texte in `locales/en.json` übersetzen, dann `await manager.meldestelle.melden("kennung", schluessel, [Angaben])`, bei Entwarnung `behoben(["kennung"], schluessel)`; Angaben bleiben im Admin-Bereich. ADR-0029 |
| Globale Suche, Farbmarken | `search.py` (HA-frei: Syntax, Bewertung, Index im Arbeitsspeicher; WS `search`, `admin/search_index_trim`), `colors.py`; Popup `frontend/src/search.ts`, `searchquery.ts` (getestet), `popup.ts` |
| Sektionen der Seitenleiste | `sections.py` (HA-frei: Anlegen, Reihenfolge, Löschen, Modus Chat | Code samt einmaliger Zuordnung `migrate_modes`; WS `section/save`, `section/move`, `section/delete`, `section/assign`, `project/order`, `mode/set`; Felder `section_id` und `mode` an Projekt und Sektion, `section_id` am Hauptchat); Oberfläche `frontend/src/sections.ts` (Einteilung und Ziehen-Regeln, getestet), Aufbau in `main.ts` |
| Hintergründe | `backgrounds.py` (HA-frei: Beschreibung, Emoji-Prüfung, Bildprüfung mit Pillow, Höchstzahl; WS `background/set`, `background/add`, `background/delete`; Admin `backgrounds.limit`; Feld `bg`; Ablage `files/background/img/`); Oberfläche `frontend/src/backgrounds.ts` (Logik, Kontrast, getestet), `bgstyle.ts`, `bgimages.ts`, `bgimageslist.ts` (Bildverwaltung, auch in den Einstellungen), `bgpicker.ts`; ADR 0011 |
| Split-Screen, Session Rail | `ctxparts.py` (HA-frei: Kontext einer Anfrage nach Art, gemessen in `ToolContext._measure`, gespeichert als `chat.ctx` mit Gruppen `GROUPS` und Einzelheiten; „Session verdichten“ über WS `chat/compact` → `Manager.compact_now`); `frontend/src/splitview.ts` (Rahmen, Reiter), `sessionrail.ts`, `splitlogic.ts` (getestet) |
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
| Prüfpunkte im Agentenlauf (KI-Strategie) | `governance.py` (HA-frei; aufgerufen in `Manager._run` und `ToolContext._execute`, Helfer `ToolContext.gv_*`/`_gv_*`), WS-Befehle in `ws_governance.py`, Admin-Einstellungen unter `governance` – siehe „Prüfung einhängen“ |
| Gruppen-Policy (KI-Strategie) | `gruppenpolicy.py` (HA-frei): Policy je Org-Einheit (`org.py`, nur lesend), Standard-Policy, wirksame Policy `wirksam(cfg, person, projekt, aufgabe)` mit strengster Regel je Feld, Projekt/Aufgabe nur verschärfend, Ausnahmen des Admins je Projekt; Admin-Konfiguration `governance` → `gruppenpolicy`; ADR-0023, ADR-0025 |
| Gruppen-Policy pflegen (KI-Strategie) | `policyadmin.py` (HA-frei): Ansicht, Prüfung, Rückfragen, Protokoll, Sicht der Person; WS `governance/gruppenpolicy/get`, `save`, `schalten` (Admin) und `meine` in `ws_governance.py`; Oberfläche `policyadmin.ts`, `policymeine.ts`, `policylogic.ts`. Wer ein Feld durchsetzt, trägt es in `policyadmin.DURCHGESETZT` ein, sonst zeigt die Oberfläche „noch ohne Wirkung“ |
| Rechte-Rollen (KI-Strategie) | `rechte.py` (HA-frei): Rollen Nutzung, Erweitert, Freigabe, Admin, Datenschutz/Audit, getrennt von den Org-Rollen; Zuordnung je Person, je Einheit (nur Stammeinheit, keine Leitung) und als Standard unter `governance` → `rechte`; ohne „Erweitert“ bei aktiver Gruppen-Policy gesperrt: Code-Session und geplante Aufgabe (`sperre` am Anfang von `Manager._run`), Werkbank (Prüfpunkt `vor_werkzeug`); WS-Befehle `governance/rechte/*` in `ws_governance.py`; ADR-0023, ADR-0025 |
| Datenklasse an Konnektor, Zugang, Projekt (KI-Strategie) | `datenklasse.py` (HA-frei; gesetzt in `connectors.clean`, `manage.build_credential`, `ws_project_save` und beim Import in `http.py`; Regel für Bestand ohne Klasse nur in `OHNE_KLASSE`; ADR 0024) |
| Nachfrage vor Dateien an externe Modelle (KI-Strategie) | `dateifrage.py` (HA-frei), gefragt im Lauf (`ToolContext.datei_frage`; mit `ton` vor der Spracherkennung in `tools/files.transcribe_audio`), Karte in `dateifrage.ts` |
| Datenklasse lockern auf Antrag (KI-Strategie) | `klassenantrag.py` (HA-frei): Vergleich, Antrag am Projekt bzw. Zugang (`klassenantrag`), Entscheidung, Protokoll. Jeder Weg, der ein Projekt oder einen Zugang ablegt, ruft `manage.klasse_pruefen` auf (Kopie und Import: `neu_ohne_lockerung`); vor einem Projektwechsel hält `manage.klasse_vor_umzug` die Klasse am Chat fest. WS `governance/klasse/beantragen`, `antraege`, `entscheiden` in `ws_governance.py`; Oberfläche `klassenantrag.ts`, Admin-Liste in `policyadmin.ts` |
| Modellwahl nach Datenklasse (KI-Strategie) | `modellgate.py` (HA-frei; Prüfpunkte `vor_modell`, `vor_werkzeug`, `nach_werkzeug`), dauerhafte Klasse am Chat in `datalock.py` (`klassenmarke`); Wege neben dem Prüfpunkt (Wechsel von Hand, Notfallmodell, Zusammenfassung, Titel) über `Manager.chat_lock` und `Manager.klassen_sperre`; nur bei aktiver Gruppen-Policy; ADR-0023, ADR-0024 |
| Datenklasse eingebauter Quellen (KI-Strategie) | `quellenklasse.py` (HA-frei): Regel je Werkzeug in `REGELN`, ohne Eintrag gilt „intern“ (getestet); angewendet in `modellgate.aus_aufruf`. Hängt die Klasse vom Aufruf ab, meldet das Werkzeug sie mit `modellgate.beruehrt`, bevor es etwas zurückgibt. Adressen: `netzlage.py`, geprüft je Station in `tools/web.fetch`. Kacheln und Aufgaben: Klasse am Datensatz bzw. an `_prev_result`. Lockern: `governance` → `quellen`, WS `governance/quellen/get` und `setzen`, Oberfläche `policyadmin.ts` ([ADR-0032](adr/0032-datenklasse-eingebauter-quellen.md)) |
| Modellklasse von Hand, Zulassungsliste (KI-Strategie) | `modellzulassung.py` (HA-frei; gelesen in `Manager.is_external`/`modellklasse`, `may_use_model`, `model_selectable`, `model_usable`, `live_models` und einmal in `Manager._run`), WS `governance/modellzulassung/*` in `ws_governance.py`; Liste standardmäßig aus |
| Neue Modelle erst nach Freigabe (KI-Strategie) | `modellfreigabe.py` (HA-frei): Sperre bei aktiver Gruppen-Policy (Prüfpunkt `vor_modell`, `sperre` für Wege außerhalb des Laufs), Vorschläge und Sammelliste, Meldung `neues_modell`, einmaliger Übergang beim Update (`koppeln`), Spracherkennung (`sprache_grund`, `ort`; geprüft in `http.TranscribeView`, `tools/files.transcribe_audio` und vor der Aufnahme über WS `transcribe/check`, Oberfläche `sttort.ts`); Anbindung in `Manager.modelle_koppeln`/`modelle_melden`/`modelle_entschieden`, WS `governance/modellzulassung/sammeln` und `gruppenpolicy/schalten` mit `modelle`; Oberfläche `modelleinstufung.ts`, Logik `einstufunglogik.ts` ([ADR-0030](adr/0030-neue-modelle-erst-nach-freigabe.md)) |
| Vorlesen in internen Chats (KI-Strategie) | `modellfreigabe.vorlesen_grund`, geprüft in `http.SpeakView` vor `speech.synthesize`; Oberfläche: Wahl der Gerätestimme in `geraetestimme.ts`, Vorlesen in `voiceio.ts` (`Speaker.nurGeraet`); nur bei aktiver Gruppen-Policy ([ADR-0031](adr/0031-vorlesen-in-internen-chats.md)) |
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

## Prüfung einhängen

Prüfungen der KI-Strategie (Datenklasse, Scanner, Ausgangskontrolle, Herkunft, Mengen, Not-Aus …) ändern `agent.py`
nicht. Sie melden sich an einem der vier Prüfpunkte in `governance.py` an; `agent.py` ruft jeden Punkt an genau einer
Stelle auf:

| Prüfpunkt | Argumente | Wo | Mögliche Entscheidungen |
|---|---|---|---|
| `vor_modell` | `lauf, modell, nachrichten` | `Manager._run`, vor jedem Modellaufruf (auch nach einem Wechsel) | erlaubt · umleiten (anderes Modell, `ziel`) · gesperrt (Lauf endet mit dem Grund) |
| `vor_werkzeug` | `lauf, werkzeug, argumente` | `ToolContext._execute`, nach den vorhandenen Freigaben | erlaubt · fragen (Freigabekarte; unbeaufsichtigt abgelehnt) · gesperrt |
| `vor_ausgang` | `lauf, ziel, inhalt` | `ToolContext._execute`, danach; nur wenn das Ziel einen Server hat (Adresse oder Zugang) | erlaubt · fragen · gesperrt |
| `nach_werkzeug` | `lauf, werkzeug, ergebnis` | `ToolContext._execute`, nach einem erfolgreichen Werkzeug, vor dem Kürzen | erlaubt (ggf. mit ersetztem `inhalt` und `felder`) · gesperrt (Ergebnis zurückgehalten) |

Danach folgen wie bisher Host-Freigabe (`_approve_host`) und Datenregeln (`_data_guard`).

```python
# custom_components/llmitmir/mengen.py (HA-frei)
from . import governance as GV

def _grenze(lauf: GV.Lauf, werkzeug: str, argumente: dict) -> GV.Entscheidung | None:
    if werkzeug == "mail_send" and _heute(lauf.user_id) >= 20:
        return GV.fragen("Heute schon 20 Mails gesendet")
    return None  # = erlaubt

def governance_anmelden() -> None:
    GV.anmelden(GV.VOR_WERKZEUG, "mengen", _grenze, reihenfolge=50)
```

Dazu eine Zeile `"mengen",` in `governance.PAKETE`. Die Pakete werden beim Import von `governance.py` geladen und
angemeldet. HA importiert die Integration im Executor, ein späterer Import im Event-Loop wäre ein blockierender Aufruf.

- **Entscheidung:** `GV.erlaubt()`, `GV.fragen(grund)`, `GV.gesperrt(grund)`, `GV.umleiten(ziel, grund)` oder `None`.
  Prüfungen dürfen `async` sein. Was ein Punkt nicht umsetzen kann (z. B. „fragen“ vor dem Modell), gilt als gesperrt.
- **Inhalt nur bei Bedarf:** Wer an `vor_modell` die Nachrichten nicht braucht, meldet sich mit `liest_inhalt=False` an.
  Braucht sie keine Prüfung, baut `agent.py` sie nicht extra und übergibt eine leere Liste.
- **Mehrere Prüfungen:** Sie laufen nach `reihenfolge` (dann Anmeldung). Die strengste Entscheidung gewinnt
  (gesperrt > umleiten > fragen > erlaubt), eine Sperre beendet die Runde. Zwei Prüfungen für dieselbe Frage (z. B.
  Datenklasse P0.4 und Scanner P0.8 vor dem Modell) sprechen ihre `reihenfolge` ab.
- **Fail closed:** Wirft eine Prüfung oder liefert sie Unsinn, ist das Ergebnis „gesperrt“ und der Fehler steht im Log.
  Ein Paket aus `PAKETE`, das sich nicht laden lässt, sperrt alle Punkte.
- **Ohne Prüfung** gibt es keinen Mehraufwand: `GV.aktiv(punkt)` ist falsch, `agent.py` baut dann weder Nachrichten noch
  Ziel.
- **Ablehnung und Protokoll:** Gesperrt erscheint wie jede Ablehnung als Werkzeugschritt mit `status="denied"` und dem
  Grund (das Modell liest ihn und arbeitet ohne die Aktion weiter). Jede Entscheidung außer „erlaubt“ kommt als
  Ereignis `data_rule` ins Zugriffsprotokoll, mit `target.object = "<prüfpunkt>: <prüfung>"`. Der Grund kommt nicht
  hinein, damit keine Inhalte im Protokoll landen. „fragen“ nutzt die Freigabekarte (`ask_permission`, Feld
  `governance`). „Immer erlauben“ wirkt dort nur einmal.
- **`lauf`** (`GV.Lauf`): `art` (chat, code, cowork, voice, sub, task, tile), Person, Chat, Lauf, Agent, Projekt,
  Modell, `extern`, `unbeaufsichtigt`, `teilaufgabe`; `kontext` ist der `ToolContext` (nur lesen).
- **Für wen es gilt:** Chat, Code/Cowork, Gespräch, geplante Aufgaben, Kachel-Läufe und Teilaufgaben laufen alle über
  `Manager._run` und `ToolContext._execute` (`tests/test_governance.py` prüft das). **Nicht** erfasst sind die
  Hilfsaufrufe über `Manager.complete` (Titel, Zusammenfassung, Wächter der Datenregeln und des Auto-Modus, Einordnen
  von Zwischenprompts, Bild lesen, Stilprofil, Skill-Prüfung, „Nachricht schreiben“) und das Senden aus dem Popup
  „Nachricht schreiben“ (`ws_messages.py`, eine Aktion der Person, kein Werkzeugaufruf). Wer dort prüfen muss, hängt
  sich dort ein.
- **Admin-Einstellungen** liegen in der Admin-Konfiguration unter dem Schlüssel `governance` (`const.GOVERNANCE_KEY`),
  je Paket ein Unterschlüssel; lesen mit `GV.einstellungen(cfg, "<paket>")`. Standardwerte stehen im Paket. Gespeichert
  wird über eigene Befehle `governance/<paket>/…` in `ws_governance.py` (nicht über `admin/save`).
- **Oberflächentexte:** Deutsch im Code, Übersetzung in `locales/en.json` (eine Datei für Panel und Backend; `i18n.py`
  und `i18n.ts` lesen nur `<code>.json`). Ein Paket fügt seine Schlüssel als zusammenhängenden Block hinter verwandten
  Schlüsseln ein, nicht ans Dateiende; bei einem Merge-Konflikt beide Blöcke behalten. `en.json` steckt im Bundle,
  danach also `npm run build`. Neue Panel-Ansichten in eigene Dateien (`frontend/src/<paket>.ts`), in
  `admin.ts`/`pages*.ts` nur eintragen.
- **Tests:** je Paket `tests/test_<modul>.py`; vor jedem Test `GV.zuruecksetzen()`.

Daten liegen je Person unter `<config>/.storage/llmitmir/<user_id>/` (Chats als Dateien, `files/`, `tiles/`), die
Admin-Konfiguration in `.storage/llmitmir.config`, das Kostenbuch in `.storage/llmitmir.billing`, das
Zugriffsprotokoll in `.storage/llmitmir_audit/` (eine JSONL-Datei je Tag plus `agents.json`).

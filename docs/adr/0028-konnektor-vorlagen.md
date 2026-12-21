---
# Vorlage nach MADR (Markdown Architectural Decision Records), deutsch.
status: vorgeschlagen
datum: 2026-12-21
entscheidung: Grundsatz in der Abstimmung der Entwickler am 21.12.2026; Format, Bezug und Vertrauen offen; Freigabe mit dem Merge Request
---

# 0028: Konnektor-Vorlagen statt vieler fest eingebauter Zugangsarten

## Status der Abstimmung

Am 21.12.2026 beschlossen ist der **Grundsatz**: wenige Basistypen im Code, darüber Konnektor-Vorlagen, gepflegt in einem
eigenen, offenen Repository; erste Vorlagen GitLab, Nextcloud, Matrix und Exchange; die Anmeldung im Browser (OAuth) kommt
mit den Vorlagen. Matrix ist kein Sonderfall, nur seine Einrichtung ist besonders.
**Noch offen** und Gegenstand dieses Entwurfs: Vorlagenformat, wie LLMitMir Vorlagen bekommt (mitgeliefert, importiert,
nachgeladen), Versionierung und Vertrauen, die Grenzen einer Vorlage und die Migration.

## Ausgangslage

### Begriffe heute

- **Zugang** (`credentials.py`): Typ, Felder, geheime Felder, erlaubte Server (`hosts`), Datenklasse, „nur lesen“,
  Ablaufdatum. Das Modell sieht nie Geheimnisse; Werkzeuge bekommen den Namen des Zugangs.
- **Konnektor** (`connectors.py`): vom Admin vorbereitete Anbindung – Typ, feste Felder, abgeschaltete Felder, eigene Felder
  (Typ Sonstiges), Anmeldeart, Server, Dienste, Anleitung fürs Modell, Einrichtungsanleitung, Datenregeln, MCP-Werkzeuge,
  Zielgruppe, Datenklasse. Verbindet eine Person ihn, entsteht ein Zugang mit `connector_id`.
- Der Konnektor ist damit schon heute eine **Vorlage für einen Zugang**, die der Admin von Hand ausfüllt. Was fehlt, ist eine
  Vorlage für den Konnektor selbst.

### Bestand: fest eingebaute Typen (`credentials.TYPES`, Stand `dev`, Version 2.8.2)

| Typ | Fest eingebaut | Davon echte Logik |
|-----|----------------|-------------------|
| `basic`, `bearer`, `header` | Felder | Anmeldung am HTTP-Aufruf, MCP-Anmeldung (`mcp.TYPES`) |
| `other` | Schlüssel/Wert, Felder des Admins | keine (Platzhalter `{{cred:…}}`) |
| `webdav` | Felder, Hinweis, `share_token` | WebDAV/CalDAV-Werkzeuge (`tools/dav.py`), Prüfung per PROPFIND, Nextcloud Login Flow v2 (`connectors.flow_*`) |
| `gitlab` | Felder, Beschriftungen, Platzhalter, langer Hinweis | Token-Prüfung mit Ablauf und Rechten (`credcheck.gitlab_verdict`), Code-Umgebung (`codeenv.py`, `tools/code.py`); dazu die Erkennung `is_gitlab` für Bearer-Tokens |
| `telegram` | Felder | Prüfung `getMe`, Senden |
| `imap` | Felder | IMAP/SMTP-Werkzeuge, Prüfung per LOGIN |
| `ews` | Felder, Dienste (Postfach, Kalender, Kontakte) | EWS mit NTLM (`ews.py`, `ntlm.py`, `tools/ews.py`, `tools/mail_ews.py`), Takt und Zwischenspeicher (ADR-0019) |
| fester Exchange eines Rechenzentrums | Felder, feste EWS-Adresse, Anmeldedomäne, Ergänzung der Mail-Domäne, veraltete Felder | **keine eigene** – nutzt die EWS-Logik; alles Übrige ist Formular und feste Werte |
| `matrix` | Felder (meist verborgen), Hinweis | Geräte-Anmeldung (`matrix_auth.py`: Discovery, dynamische Client-Registrierung, Device Authorization Grant, Erneuern, Widerruf), Tresor (`matrix_vault.py`), Ende-zu-Ende-Verschlüsselung, Raumauswahl (ADR-0014) |

Anmeldearten der Konnektoren: Formular, Nextcloud Login Flow, Matrix-Geräte-Anmeldung (`connectors.LOGINS`).

Befund: Die **Protokolle** (WebDAV, EWS, IMAP, Matrix, GitLab-API, MCP, HTTP) sind echte Logik und gehören in den Code.
Was je **Dienst** fest eingebaut ist – Beschriftungen, Hinweise, Platzhalter, feste Adressen, Erkennung am Hostnamen,
ein eigener Typ für einen einzelnen Anbieter –, ist Konfiguration. Der Typ `gitlab` ist ein Bearer-Token mit Prüfung; der
Exchange-Typ eines Rechenzentrums ist `ews` mit festen Werten. Mit jedem weiteren Dienst wüchse `TYPES` weiter.

Grundregel aus der Abstimmung (Zielbild R3): **Code klein, Konfiguration statt fest eingebaut.**

## Entscheidungstreiber

- Neue Dienste ohne neuen Code anbinden; der Code wächst mit den Protokollen, nicht mit den Diensten.
- Für Personen bleibt es einfach: „GitLab“ anklicken, nur die nötigen Felder sehen, mit Logo und Prüfung.
- Andere können Vorlagen beisteuern, ohne LLMitMir zu ändern.
- **Eine Vorlage ist fremder Inhalt.** Sie darf keinen Code ausführen, keine Rechte erweitern, keine Geheimnisse
  umlenken und keine Prüfung abschalten, die heute gilt.
- Kein Datenverlust: Bestehende Zugänge, Konnektoren, Skills und Freigaben laufen unverändert weiter.
- Keine neue Abhängigkeit, wo es ohne geht.

## Optionen

Aufbau:

1. **Beim Stand bleiben:** je Dienst ein Typ in `TYPES`, Logik daneben.
2. **Zugangstypen auslagern:** Typen samt Formular als Daten, aber weiter ein Typ je Dienst.
3. **Basistypen und Protokolle im Code, Vorlagen als Daten:** Eine Vorlage füllt einen Konnektor aus.
4. **Vorlagen mit Code** (Plugins wie Home-Assistant-Integrationen).

Bezug der Vorlagen:

- **A Nur mitgeliefert:** im Paket, neue Vorlagen mit einer neuen Version von LLMitMir.
- **B Nachgeladen:** LLMitMir lädt zur Laufzeit aus dem Vorlagen-Repository.
- **C Mitgeliefert und Import:** im Paket; der Admin kann zusätzlich eine Vorlagendatei importieren.

## Entscheidung

Gewählt: **Option 3** und **Bezug C**; B nur später, mit Signatur und als Einstellung des Admins (Etappe 5).

### 1. Vier Ebenen

```
Basistyp (Code)  →  Vorlage (Daten)  →  Konnektor (Admin)  →  Verbindung = Zugang (Person)
```

- **Basistyp** – wie angemeldet wird. Im Code, eine kleine, feste Liste:
  - `token`: Token im Header (`Authorization: Bearer …` oder ein eigener Header), ersetzt `bearer` und `header`;
  - `passwort`: Benutzer und Passwort (HTTP Basic, NTLM bei EWS, LOGIN bei IMAP);
  - `oauth`: Anmeldung im Browser – Authorization Code mit PKCE, Device Authorization Grant (Matrix);
  - `app_passwort`: Anmeldung im Browser, deren Ergebnis ein App-Passwort ist (Nextcloud Login Flow v2);
  - `frei`: Schlüssel/Wert wie heute `other`.
- **Protokoll** – was LLMitMir mit dem Zugang kann. Im Code, je Protokoll eine Werkzeugfamilie: `http`, `webdav`, `ews`,
  `imap`, `matrix`, `gitlab`, `telegram`, `mcp`. Neue Protokolle kommen weiter per Merge Request in den Code.
- **Vorlage** – Daten: welcher Basistyp, welches Protokoll, Formular, Prüfung, Auswahl, Logo, Skills, Server.
- **Konnektor** – wie heute, mit dem neuen Feld `vorlage` (siehe 4). Ohne Vorlage bleibt er, wie er ist.

### 2. Inhalt einer Vorlage

Eine Vorlage ist **eine JSON-Datei** nach einem festen JSON-Schema (JSON, weil LLMitMir dafür nichts Neues braucht), dazu
höchstens ein Logo und Skill-Texte im selben Ordner.

| Feld | Inhalt |
|------|--------|
| `id`, `version`, `schema` | eindeutige Kennung (`gitlab`), Version nach Semver, Formatversion |
| `name`, `beschreibung`, `herausgeber`, `lizenz` | Anzeige im Katalog; Texte zweisprachig (`de`, `en`) |
| `basistyp`, `protokoll` | aus den festen Listen oben |
| `felder` | Name, Beschriftung, Platzhalter, Hinweis, `geheim`, `pflicht`, Art (`url`, `email`, `text`), vom Admin fest oder von der Person |
| `ergaenzen` | einfache, feste Umformungen: Endung ergänzen (Mail-Domäne), Schrägstrich kürzen, kleinschreiben – keine Ausdrücke |
| `server` | aus welchen Feldern die erlaubten Server folgen (`url`), dazu feste Server mit Begründung |
| `dienste` | bei EWS: Postfach, Kalender, Kontakte, mit Vorauswahl |
| `pruefung` | eine lesende Anfrage: Methode (`GET`, `HEAD`, `PROPFIND`), Pfad relativ zur Adresse, erwartete Antworten, optional Felder für Ablaufdatum und Rechte (einfacher Punkt-Pfad, z. B. `expires_at`, `scopes`) und welche Rechte nötig sind |
| `auswahl` | Auswahl-Dialog (Räume, Projekte): lesende Anfrage, Seitenweise, Felder für Kennung und Name; nur bei Protokollen, die eine Auswahl selbst durchsetzen (siehe 3.4) |
| `oauth` | Endpunkte oder Discovery-Adresse, Scopes (lesend und schreibend getrennt), Art (Code oder Gerät) – nie ein Client-Secret |
| `anleitung`, `einrichtung` | Vorschlag für die Anleitung fürs Modell und für den geführten Einrichtungs-Chat |
| `skills` | mitgelieferte Skill-Texte (Markdown) |
| `logo` | Datei im Ordner der Vorlage |
| `vorschlag` | Zweck, Datenarten und Datenklasse als **Vorschlag** für den Admin (KI-Strategie P0.3, P2.5) |

Die GitLab-Projektauswahl (Branch `feature/gitlab-projektauswahl`) wird so gebaut, dass ihr Dialog später aus `auswahl` gespeist
wird; sie ist die erste Fähigkeit dieser Art neben der Matrix-Raumauswahl.

### 3. Was eine Vorlage nicht darf (Sicherheit)

**3.1 Nur Daten, kein Code.** Kein Python, kein JavaScript, kein HTML, keine Ausdrücke, keine Vorlagensprache. Das Schema ist
streng: unbekannte Schlüssel, falsche Arten, zu lange Texte oder zu viele Felder führen zur **Ablehnung der ganzen Vorlage**
(fail closed), nicht zum Überspringen. Größengrenzen: Vorlage höchstens 64 KB, Skill-Texte je höchstens so groß wie
eigene Skills, Logo siehe 3.6. Die Oberfläche zeigt Texte nur als Text oder über denselben Markdown-Weg wie Skills.

**3.2 Keine Rechte.** Eine Vorlage kann nichts an Freigaben ändern:

- Neue Verbindungen beginnen mit „nur lesen“; Schreiben wählt die Person wie heute (`connectors.clean_options`).
- Schreibwerkzeuge brauchen weiter die Freigabe im Chat; Auto-Modus (ADR-0012), Senden nur über das Popup (ADR-0020),
  Taint und Vier-Augen (ADR-0027) gelten unverändert.
- Freigabe für externe Modelle, Zielgruppe, Datenregeln und Datenklasse setzt nur der Admin. `vorschlag` füllt das
  Formular vor; gespeichert wird erst, was der Admin bestätigt. Fehlt eine Klasse, gilt die Regel aus ADR-0024 (fail closed).
- Eine Vorlage legt keinen Konnektor von selbst an und schaltet keinen ein. Nur der Admin legt einen Konnektor aus einer
  Vorlage an; Personen sehen Vorlagen nur über Konnektoren.

**3.3 Geheimnisse bleiben, wo sie hingehören.**

- Eine Vorlage enthält nie Geheimnisse; geheime Felder sind nie fest. Das Vorlagen-Repository prüft das in der CI
  (Muster wie `tests/test_release.py`), LLMitMir beim Laden.
- Geheimnisse gehen nur an die Server des Zugangs (`credentials.hosts`), wie heute. Feste Server einer Vorlage zeigt der
  Admin-Dialog einzeln mit Begründung und übernimmt sie erst nach Bestätigung.
- Das Modell sieht keine Geheimnisse; Ergebnisse von Prüfung und Auswahl werden wie jedes Werkzeugergebnis geschwärzt.

**3.4 Anfragen einer Vorlage sind eng begrenzt.** Prüfung und Auswahl schicken nur lesende Anfragen (`GET`, `HEAD`,
`PROPFIND`), nur an einen erlaubten Server des Zugangs, nur über https (http nur, wenn der Admin den Server ausdrücklich so
einträgt), mit Zeit- und Größengrenze, ohne Weiterleitung auf einen anderen Server. Ausgewertet wird nur über einfache
Punkt-Pfade. Eine **Auswahl beschränkt Rechte nur, wenn der Code sie durchsetzt**: Die Liste (Räume, Projekte) steht am
Zugang, die Werkzeugfamilie des Protokolls lehnt alles außerhalb ab. Für Protokolle ohne solche Durchsetzung ist `auswahl`
nicht erlaubt – sonst sähe die Person eine Grenze, die es nicht gibt.

**3.5 Texte sind fremder Inhalt, bis der Admin sie übernimmt.** Anleitung, Einrichtungsanleitung und Skills landen im
Prompt; eine Vorlage könnte darüber Anweisungen einschleusen (Prompt-Injection). Deshalb:

- Der Admin sieht beim Anlegen alle Texte vollständig und übernimmt sie ausdrücklich; erst dann gelten sie als Inhalt des
  Admins.
- Mitgelieferte Skills durchlaufen die Skill-Prüfung (`skillcheck.py`) und sind danach normale Skills (ADR-0021, ADR-0022).
- Neue Fassungen ändern keinen Text eines bestehenden Konnektors von selbst (siehe 4).

**3.6 Logos.** Nur PNG oder WebP, höchstens 64 KB und 512 × 512 Pixel; **kein SVG** (kann Skripte enthalten). LLMitMir liefert
Logos mit eigenem Content-Type und ohne Verweise nach außen aus. Herstellerlogos nur, wenn die Nutzung erlaubt ist; das
Vorlagen-Repository hält Herkunft und Bedingungen je Logo fest, sonst bleibt es beim neutralen Symbol.

**3.7 OAuth.** Authorization Code nur mit PKCE (S256) und einmaligem `state` mit Ablauf; Rückleitung nur an die feste
Adresse von LLMitMir; Aussteller der Metadaten muss passen; `resource` (RFC 8707), wo der Dienst es kennt. Das
**Client-Secret liegt nur am Konnektor** und wird nicht in jeden Zugang kopiert. Access- und Refresh-Token sieht das Modell
nie, den Refresh-Token auch keine Werkbank. Scopes sind in lesend und schreibend getrennt; schreibende Scopes zeigt der
Admin-Dialog hervorgehoben, sie ersetzen nicht die Freigabe je Aufruf. Endpunkte und Scopes aus einer Vorlage sind ein
Vorschlag, den der Admin bestätigt.

### 4. Versionierung

- Jede Vorlage hat `version` (Semver) und `schema`. LLMitMir lädt nur Formatversionen, die es kennt; eine neuere wird
  abgelehnt, mit Hinweis auf ein Update.
- Ein Konnektor aus einer Vorlage speichert `vorlage = {id, version, sha256}` **und eine Kopie** der übernommenen Werte. Er
  ändert sich nicht, wenn eine neue Fassung kommt.
- Kommt eine neue Fassung (mit einem Update von LLMitMir oder per Import), zeigt die Admin-Seite „neue Fassung“ mit
  Unterschieden. Übernommen wird nur nach Bestätigung, Feld für Feld wie beim Anlegen.
- Umbenannte Felder beschreibt die neue Fassung mit einer festen Liste `umbenannt` (alt → neu); andere Umbauten gibt es nicht.

### 5. Ablage und Vertrauen

- **Eigenes, öffentliches Repository** für Vorlagen, getrennt von LLMitMir. Ein Ordner je Vorlage. CI prüft Schema,
  Geheimnismuster, Logos und Lizenzangaben; Änderungen nur per Merge Request mit Review durch die Pflegenden.
  Veröffentlichte Stände bekommen Tags, die nicht verschoben werden (wie ADR-0003).
- **Mitgeliefert:** LLMitMir bündelt einen festen Stand (Tag) unter `custom_components/llmitmir/vorlagen/` mit einer Liste
  der SHA-256-Summen; ein Test prüft die Summen. Das Bündel wird **per Merge Request im LLMitMir-Repository** erneuert – mit
  sichtbarem Diff. Damit gilt für Vorlagen derselbe Weg wie für Code.
- **Import:** Der Admin kann eine Vorlagendatei hochladen (z. B. eine Vorlage nur für die eigene Organisation, die nicht in
  ein öffentliches Repository gehört). Sie durchläuft dieselbe Prüfung und dieselbe Bestätigung; der Katalog zeigt
  „importiert“ statt „mitgeliefert“.
- **Nachladen (später, Etappe 5):** nur als Einstellung des Admins, nur aus einem festen Katalog, nur mit gültiger Signatur
  (Ed25519) über die Liste der Summen; der öffentliche Schlüssel steht im Code von LLMitMir. Nachgeladene Fassungen werden
  nie von selbst in bestehende Konnektoren übernommen (siehe 4). Ohne Netz oder bei falscher Signatur gilt das Bündel.

### 6. Migration ohne Datenverlust

- Gespeicherte Zugänge und Konnektoren werden **nicht umgeschrieben**. Die Zuordnung alter Typen zu Basistyp und
  Protokoll geschieht **beim Lesen** (wie die Datenklasse, ADR-0024), an einer Stelle:
  `gitlab` → `token` + `gitlab`; `bearer` mit GitLab-Erkennung → `token` + `gitlab`; `webdav` → `passwort` + `webdav`;
  `ews` → `passwort` + `ews`; fester Exchange eines Rechenzentrums → `passwort` + `ews` mit den Werten der passenden Vorlage;
  `matrix` → `oauth` (Gerät) + `matrix`; `header` → `token`; `other` → `frei`.
- Alte Typnamen bleiben als Alias lesbar und schreibbar, bis eine eigene Entscheidung sie entfernt. Eine ältere Version von
  LLMitMir liest neue Daten weiter, solange keine Etappe neue Felder zur Pflicht macht (Rückspielen bleibt möglich).
- Bestehende Konnektoren bekommen keine Vorlage zugewiesen. Der Admin kann einen Konnektor einer Vorlage zuordnen; dann zeigt
  der Dialog die Unterschiede wie bei einer neuen Fassung, und nichts geht verloren, was er nicht abwählt.
- Freigaben, Skills (Zuordnung über `skill["credentials"]`, ADR-0021), Raumlisten, Ablaufdaten, Prüfergebnisse und
  Datenklassen bleiben am Zugang, wie sie sind.
- Tests: Lesen alter Daten ergibt dieselben Werkzeuge, Server und Rechte wie vorher; die Zuordnung ist idempotent.

### 7. Etappen

1. **Vorlagen-Repository und Format:** Schema, CI, vier Vorlagen (GitLab, Nextcloud, Matrix, Exchange), die den heutigen
   Stand abbilden. In LLMitMir: Bündel, Katalog im Admin-Bereich, „Konnektor aus Vorlage“, Logos. Nichts am Datenmodell der
   Zugänge.
2. **Prüfung und Auswahl aus der Vorlage:** deklarative Prüfung (GitLab-Ablauf und -Rechte als erste), Auswahl-Dialog aus
   `auswahl` (GitLab-Projekte, Matrix-Räume).
3. **Typen zusammenlegen:** Zuordnung beim Lesen, neue Zugänge nur noch mit Basistypen; Formulartexte aus `TYPES` wandern in
   Vorlagen; `TYPES` behält nur Basistypen und Aliase. Der Exchange-Typ eines Rechenzentrums wird eine Vorlage zum Import.
4. **OAuth als Basistyp:** Authorization Code mit PKCE und Device Grant, Matrix-Anmeldung als Fall davon. Ein früherer
   Branch `feature/oauth-zugaenge` dient als Ideenquelle (Discovery nach RFC 9728/8414, Client-Anmeldung per CIMD oder
   RFC 7591, Erneuern vor Ablauf); seine fest eingebauten Anbieter werden Vorlagen.
5. **Optional: Nachladen mit Signatur** (Abschnitt 5).

Jede Etappe ist ein eigener Merge Request mit eigener Version; Etappe 1 und 2 ändern keine gespeicherten Daten.

## Vor- und Nachteile der Optionen

1. **Beim Stand bleiben:** kein Umbau. Aber jeder Dienst ist Code, Sonderfälle (Erkennung am Hostnamen, feste Adressen einer
   Organisation) wachsen weiter, Beiträge Dritter gehen nur über LLMitMir selbst.
2. **Typen auslagern:** Formulare werden Daten, aber Typ und Protokoll bleiben vermischt; die Rechte- und Prüflogik müsste je
   Typ trotzdem im Code stehen, und es gäbe weiter einen Typ je Dienst.
3. **Gewählt:** Code wächst nur mit Protokollen; Dienste sind Daten; Beiträge ohne Release von LLMitMir möglich; der heutige
   Konnektor bleibt die Stelle, an der der Admin entscheidet. Nachteile: eine weitere Ebene (Vorlage) und ein zweites
   Repository, das gepflegt werden muss; deklarative Prüfung und Auswahl decken nicht jeden Dienst ab – was nicht passt,
   braucht weiter ein Protokoll im Code.
4. **Vorlagen mit Code:** am mächtigsten, aber fremder Code liefe mit den Rechten von Home Assistant und hätte Zugriff auf
   alle Zugänge. Nicht vereinbar mit ADR-0005 und ADR-0027. Verworfen.

- **A Nur mitgeliefert:** am sichersten, aber neue Dienste nur mit Release, und Vorlagen nur für eine Organisation hätten
  keinen Platz.
- **B Nachgeladen:** am schnellsten, aber ein kompromittiertes Repository oder eine gekaperte Adresse wirkt sofort auf alle
  Installationen; braucht Signatur, Schlüsselverwaltung und Netz.
- **C Gewählt:** Bündel mit Review im LLMitMir-Repository, dazu Import für eigene Vorlagen, beides mit Bestätigung des
  Admins. B bleibt als Erweiterung möglich.

## Folgen

- Neues Repository für Vorlagen (Name, Ort, Spiegel, Lizenz, Pflegende: Abstimmung offen).
- Neue Dokumentation „Vorlagen schreiben“ im Vorlagen-Repository; in LLMitMir ein Abschnitt in `docs/ENTWICKLUNG.md` und
  der Katalog in der Admin-Oberfläche (Deutsch als Quelle, Englisch über `i18n.ts`).
- Etappe 3 ändert `credentials.py`, `connectors.py` und `credcheck.py`, wie KI-Strategie P0.3 und P2.5; die Reihenfolge
  wird abgestimmt, damit nicht zweimal an denselben Stellen gebaut wird. Zweck, Datenarten und Datenklasse aus `vorschlag`
  füllen die Pflichtfelder aus P2.5 vor.
- Die Prüfung von Zugängen und der Auswahl-Dialog werden allgemein; die GitLab-Projektauswahl ist der erste Fall.
- Neue Tests: Schema (gültig, ungültig, unbekannte Schlüssel, Größen), Summen des Bündels, Zuordnung alter Typen, Anfragen
  nur an erlaubte Server, Logos ohne SVG, keine Geheimnisse in Vorlagen.

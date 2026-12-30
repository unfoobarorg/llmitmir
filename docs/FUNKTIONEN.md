# Funktionen im Detail

*Kurzfassung und Einstieg: [README](../README.md). Werkzeuge: [WERKZEUGE.md](WERKZEUGE.md).*

- **Einfache Ansicht und Expertenansicht**: Standard ist die einfache Ansicht für technische Laien – der Chat zeigt wie ein
  Messenger nur Nachricht und Antwort mit Warte-Animation, Modelle werden nie angezeigt und immer automatisch gewählt
  (auch bei Überlastung wechselt LLMitMir selbst), die Modelle antworten verständlich und ohne Fachbegriffe, und Skills,
  geplante Aufgaben, Zugänge und Projekte sind erklärt und lassen sich im Chat einrichten. Die Expertenansicht (alles
  Folgende) schaltet jede Person unter *Einstellungen → Allgemein → Ansicht* frei; Admins legen unter *Admin → Personen → Ansicht* für alle oder
  je Person fest, ob sie selbst wählen darf oder immer eine bestimmte Ansicht bekommt.
- **Sprache: Deutsch oder Englisch**: Unter *Einstellungen → Allgemein → Sprache* wählt jede Person Deutsch, English
  oder „Automatisch“ (folgt der Sprache ihres Profils in Home Assistant; eine Sprache, die LLMitMir nicht kennt, wird
  Englisch). Nach dem Speichern lädt die Seite einmal neu. Die Wahl gilt für die ganze Oberfläche samt Datum und Zahlen,
  für Fehlermeldungen und Hinweise des Servers, Push-Nachrichten (Freigaben, Ergebnisse geplanter Aufgaben) und die
  Stimme im Sprachgespräch, außerdem für Berichte geplanter Aufgaben. Im Chat antworten die Modelle (und Chat-Titel)
  dagegen immer in der Sprache der letzten Nachricht der Person: Eine deutsche Frage bekommt eine deutsche Antwort,
  auch bei englischer Oberfläche (`i18n.answer_language_prompt`). Das gilt auch für Code-Sessions, Teilaufgaben (in der
  Sprache des Auftrags) und nach einem Modellwechsel. **Sprache beim Sprechen** ist eine eigene Einstellung daneben, unabhängig von der Oberfläche:
  „Automatisch erkennen“ (Standard; die Spracherkennung hört selbst, welche Sprache gesprochen wird) oder eine feste
  Sprache (Deutsch, English, Français, Español, Italiano, Nederlands, Polski, Türkçe). Sie gilt für die Spracheingabe,
  das Gespräch mit dem Roboter und Tonaufnahmen als Anhang. Die Anleitung zur Werkbank gibt es auf Englisch in [WERKBANK.en.md](WERKBANK.en.md). Inhalte, die
  jemand selbst geschrieben hat (Skills, Aufträge, Namen), bleiben, wie sie sind.
- **Einstellungen wie bei Claude**: Persönliche Einstellungen und Admin-Einstellungen sind in Bereiche geteilt – links die
  Liste, rechts Gruppen aus Zeilen mit kurzer Erklärung und Schalter, Auswahl oder Eingabefeld; längere Erklärungen stehen
  hinter „Mehr dazu“. Jeder Bereich hat eine eigene Adresse (`/llmitmir/settings/<bereich>`, `/llmitmir/admin/<bereich>`),
  auf schmalen Bildschirmen wird die Liste zur waagerechten Leiste. Persönlich: *Allgemein* (Sprache, Ansicht, persönliche Hinweise,
  Bedienung), *Modelle* (Standardmodelle, externe Modelle), *Funktionen* (Teilaufgaben, Werkbank), *Benachrichtigungen*,
  *Datenschutz & Freigaben* (Lebensdauer, Freigaben, erlaubte Server), *Nutzung*, *API-Schlüssel* (nur wenn der Admin
  eigene Schlüssel vorsieht) und *Import aus Claude*. Admin: *Personen* (Zugriff, Kontingente, Ansicht, AD/LDAP),
  *Anbieter & Schlüssel*, *Modelle*, *Externe Modelle & Kosten*, *Zugänge & Konnektoren*, *Skills*, *Werkbank*,
  *Meldungen* (Meldestelle für Admins), *Benachrichtigungen* (Geräte je Person), *Weitere Dienste* (Websuche, Sprachausgabe, Dashboards, Chatsuche), *Monitoring* und
  *Kontextauslastung* (auch lange Chats zusammenfassen).
  Jede Änderung speichert automatisch (siehe *Auto-Save*).
- **Auto-Save mit „Rückgängig“** (`frontend/src/autosave.ts`, `configrev.py`): Im Admin-Portal, in den persönlichen
  Einstellungen und bei vorhandenen Projekten, Aufgaben, Skills, Zugängen, Dashboards und Kacheln gibt es keinen
  Speichern-Knopf mehr (`frontend/src/objsave.ts`); **neu angelegt** wird weiter ausdrücklich („Projekt anlegen“,
  „Aufgabe anlegen“ …), danach speichert alles von selbst. Schalter und Auswahllisten speichern sofort, Text- und Zahlenfelder nach einer Sekunde Tipp-Pause oder beim Verlassen
  des Feldes. Unten erscheint acht Sekunden lang „Gespeichert · Bereich [Rückgängig]“; mehrere Änderungen zählt die Leiste mit
  („Rückgängig (3)“), jeder Klick nimmt eine weitere zurück. Tippen im selben Feld zählt als eine Änderung. Die Leiste liegt im
  Top-Layer des Browsers und ist auch über einem geöffneten Dialog bedienbar. **Schlüssel, Passwörter und Tokens** werden erst
  mit „Übernehmen“ am Feld gespeichert. **Heikle Änderungen** fragen nach und haben kein Rückgängig: Schlüssel ändern oder
  entfernen, die Art der Schlüssel wechseln, die Basis-URL des Hauptanbieters ändern, einen Konnektor, eine Modellgruppe oder die Werkbank
  entfernen, „Chats mit internen Daten sperren“ ausschalten, zentrale Systemzugänge erlauben und sich selbst den Zugriff
  entziehen. Die Liste steht nur im Server (`configrev.admin_sensitive`), er nimmt solche Änderungen nur mit Bestätigung an.
  Jeder Bereich hat eine **Versionsnummer**: Hat ein anderer Admin ihn inzwischen geändert, wird nicht überschrieben, sondern
  neu geladen („Anna hat das gerade geändert – neu geladen“). Gespeichert wird immer nur der geänderte Bereich. Ungültige
  Eingaben (z. B. ein halber Umrechnungskurs) werden rot markiert und nicht gespeichert. Im **Zugriffsprotokoll** steht wie
  bisher, wer wann welchen Bereich geändert hat (nie Werte); viele Speichervorgänge desselben Admins im selben Bereich
  innerhalb einer Minute ergeben einen Eintrag mit Zähler, „Rückgängig“ steht als eigener Eintrag (`admin_undo`). Ändern sich
  zentrale Skills oder Richtlinien, prüft LLMitMir die Skills erst 30 Sekunden nach der letzten Änderung neu.
  **Auf den Seiten der Personen** fragen nach: Löschen (auch einzelner Dateien), ein neues Passwort oder Token eines Zugangs,
  ein neuer eigener API- oder Aufgaben-Schlüssel (beide nur mit „Übernehmen“), eine kürzere Aufbewahrung, „Nie an externe
  Modelle senden“ ausschalten, eine schreibende Aktion im Projekt ohne Nachfrage erlauben, einer Aufgabe Schreibrechte
  geben, eine Aufgabe im Notfall extern laufen lassen und einen Zugang für externe Modelle freigeben
  (`configrev.settings_sensitive`, `project_sensitive`, `task_sensitive`, `credential_sensitive`). Jedes Objekt hat eine
  Versionsnummer (`rev`, bei Dashboards und Kacheln `version`), die persönlichen Einstellungen eine je Person – so
  überschreiben sich auch zwei Geräte derselben Person oder zwei Personen bei geteilten Aufgaben nicht. Ein eigener Skill
  wird erst 30 Sekunden nach der letzten Änderung geprüft, ein Zugang fünf Sekunden danach und nur, wenn sich Adresse,
  Anmeldung oder Geheimnis geändert haben. Persönliche Änderungen stehen nicht im Zugriffsprotokoll. In der einfachen
  Ansicht zeigt die Leiste nur „Gespeichert · Rückgängig“ ohne Zähler.
- **Einstellungen und Admin als Popup**: Beide öffnen sich wie in der Claude-Desktop-App als Fenster über dem Chat (in jeder
  Ansicht). Die Seite dahinter bleibt stehen. Schließen über das X oben rechts, mit Escape, mit einem Klick daneben oder mit der
  Zurück-Taste im Browser bzw. in der Home-Assistant-App; ein Wechsel der Bereiche ist kein eigener Schritt im Verlauf. Auto-Save
  speichert beim Schließen mit; nur ein getippter, nicht übernommener Schlüssel bzw. ein Passwort (auch auf der Seite eines
  Zugangs) oder ungespeicherte Änderungen im Modell-Popup führen zur Rückfrage
  „Ungespeicherte Änderungen verwerfen?“ (Escape im Feld verwirft erst die Eingabe). „Gespeichert · Rückgängig“ erscheint im Popup. Am Desktop ist das Fenster
  mittig und gleich hoch, auf dem Handy füllt es den Bildschirm. Die Adressen bleiben: Ein Link auf
  `/llmitmir/settings/<bereich>` oder `/llmitmir/admin/<bereich>` öffnet das Popup über einem neuen Chat. Rückfragen
  (z. B. „Löschen?“), die Zustimmung zu externen Modellen und Meldungen erscheinen über dem Popup; Escape
  schließt immer nur das oberste Fenster (auch die Suche mit Strg+K darüber). Technik: gemeinsame Hülle `lm-popup`
  (`frontend/src/popup.ts`), Adresslogik in `frontend/src/popuproute.ts`.
- **Schalter statt Häkchen**: Ein/Aus-Einstellungen (Admin-Portal, Einstellungen, Projekte, Aufgaben, Skills, Spracheinstellungen,
  Protokoll-Seite) sind Schalter. Sie sind eine einzige Komponente (`frontend/src/switch.ts`): ein Knopf mit `role="switch"` und
  `aria-checked`, per Tab erreichbar, mit Leertaste oder Enter bedienbar, in Hell und Dunkel lesbar. Lehnt die Seite eine Änderung ab
  (fehlende Zustimmung, Speichern scheitert), springt der Schalter zurück. Häkchen bleiben dort, wo mehrere Einträge aus einer Liste
  gewählt werden, in Filtern oder beim Bestätigen: Ereignisarten im Protokoll, „Auch in Nachrichten suchen“, Freigaben je Person
  (*sehen/bearbeiten/Benachrichtigung*), Schreibrechte je Werkzeug eines Skills, „Verwenden für“ bei Zugängen, Zugänge je Kachel,
  Zustimmung zu externen Modellen. Noch nicht umgestellt (nächste Runde): „Ergebnisse an den Hauptchat melden“ im Chat und die Option
  „externe Modelle“ im Konnektor-Assistenten.
- **Websuche mit Recherchestufen** (ADR-0009): Mit einer eigenen SearXNG-Instanz sucht `web_search` in drei Stufen: *schnell*
  (1–2 Suchmaschinen), *normal* (2–3, Standard) und *gründlich* (4 und mehr). Das Modell wählt je Suche, bei dünnen Treffern oder
  auf Wunsch der Person höher; höchstens drei gründliche Suchen je Antwort, danach „normal“. Der Admin legt unter *Weitere Dienste*
  Standard und Höchststufe fest und kann die Engine-Liste je Stufe ändern; eine Engine außerhalb der Listen wird nie gefragt.
  Meldet SearXNG eine Engine als gesperrt (CAPTCHA, „too many requests“, „access denied“), lässt LLMitMir sie eine Weile aus (3 bis
  30 Minuten, nur im Speicher) und nimmt einen Ersatz aus der nächsthöheren Stufe. Gleiche Suchen kommen zehn Minuten aus dem
  Speicher. Das Ergebnis nennt je Treffer die Engines, dazu Antworten und Infoboxen (z. B. Wikipedia), den Parameter `zeitraum` und
  ausgefallene Engines. Fällt SearXNG ganz aus, versucht LLMitMir DuckDuckGo (Schalter, Standard an: dann geht der Suchtext von der
  Server-IP dorthin). *Websuche testen* zeigt je Engine „ok“, „CAPTCHA“ oder „too many requests“. Die Expertenansicht zeigt Stufe und
  Engines an der Werkzeugkarte, die einfache Ansicht nichts außer einem Alltagssatz bei eingeschränkter Suche. Die Engine-Listen
  sind Startwerte aus einem Heimtest; welche Engines von der Server-IP aus laufen, zeigt erst ein Lauf auf dem Zielserver.
  Antwortet SearXNG selbst nicht brauchbar, nennen Test und Suche den Grund (DNS, Zeitüberschreitung, Verbindung abgelehnt,
  TLS, HTTP-Status, kein JSON bzw. 403: `search.formats: json` fehlt).
- **Suchqualität**: Die Werkzeugbeschreibung lenkt das Modell zu Stichwörtern statt ganzer Fragen. Auf Wunsch entfernt
  LLMitMir aus Fragen Frage- und Füllwörter (nur mit Fragezeichen am Ende, nie in Anführungszeichen, Eigennamen bleiben; das
  Ergebnis nennt den gesendeten `suchtext`). Treffer ohne jedes Wort der Suche rutschen nach hinten und fallen weg, wenn
  mindestens drei passende bleiben – nie alle. Beides stellt der Admin unter *Weitere Dienste → Websuche* ein (Standard:
  Kürzen aus, weil es bei Yahoo gemessen nichts brachte; Filter an). *Fachsuchmaschinen*: Für die Bereiche
  `it`, `wissenschaft` und `wissen` trägt der Admin Zusatz-Engines ein (Vorschläge per Klick, leer = aus); das Modell wählt den
  Bereich je Suche mit `bereich`. Neue Fach-Engines fragen wie jede Ausweitung nach. *Zustand der Suchmaschinen* (Websuche und
  *Admin → Monitoring → Kontrolle*) zeigt seit dem letzten Neustart je Engine: antwortet, gesperrt mit Restzeit oder zuletzt Fehler,
  dazu Grund und Fehler in 24 Stunden. Messen lässt sich die Wirkung mit `tests/websuche_messen.py` und dem Testsatz
  `tests/fixtures/websuche_testsatz.json` (keine eigenen Zusatzpakete, nur was `websearch.py` importiert; läuft im Container
  von Home Assistant auf dem Server).
- **Versionsnummer**: In jeder Ansicht, einfach und Experte, steht die Version von LLMitMir dezent grau unten links im Hauptfenster (rechts neben der Seitenleiste).
- **Herkunft der Modelle**: Unter *Admin → Modelle* steht der Anbieter als Marke an jedem Modell und im Modell-Popup (Name des Hauptanbieters;
  bei Modellen, die er an kommerzielle Anbieter weiterleitet, mit Hinweis). Unter *Admin → Externe Modelle & Kosten*
  steht der Anbieter (Foundry, Anthropic) bei jedem Modell als Marke.
- **Modellgruppen** (`modelgroups.py`, `frontend/src/modelgroups.ts`): Der Admin ordnet unter *Admin → Modelle* alle Modelle
  aller Anbieter in benannte Gruppen – jedes Modell in genau einer. Beim Update entstehen zwei Startgruppen: „{Hauptanbieter} lokal“
  (bei SAIA „GWDG lokal“) und „Extern“ (weitergeleitete und kostenpflichtige Modelle). Neue Modelle stehen zuerst oben unter
  **„Nicht zugeordnet“**, der Menüpunkt *Modelle* zeigt dann ein „!“. Gruppen lassen sich anlegen („+ Gruppe“), umbenennen (direkt
  im Titel), per Ziehen oder Pfeil umsortieren, mit Hinweistext versehen und löschen (mit
  Rückfrage; die Modelle wandern nach „Nicht zugeordnet“). Modelle zieht man zwischen den Gruppen hin und her und innerhalb einer
  Gruppe an die gewünschte Stelle (auf ein Modell gezogen landet es davor); diese Reihenfolge gilt auch im Modellmenü des Chats
  (`order` in `model_groups`). Noch nie gezogene Modelle stehen dahinter, günstigste zuerst, dann die geeignetsten. Ein Klick
  auf ein Modell öffnet ein **Popup** mit allem dazu: freigegeben an/aus, Gruppe (ersetzt auf dem Handy das Ziehen),
  Kontextgröße oder Preise, wer es nutzen darf, dazu Anbieter, Kennung, Eignung, Fähigkeiten und Auslastung. Anders als der Rest
  des Admins speichert das Popup **nicht automatisch**, sondern mit „Speichern“ (alle geänderten Bereiche in einem Aufruf, mit
  Version je Bereich); „Abbrechen“, X oder Escape fragen bei Änderungen nach. „Wer darf?“ an einer Gruppe schaltet alle ihre Modelle für eine Person
  auf einmal – gespeichert wird weiter je Person und Modell. **Gruppen ändern keine Rechte:** Freigaben, Automatik,
  Notfall-Reihenfolge und Limits hängen nicht davon ab; das Monatslimit gilt weiter je Person über alle kostenpflichtigen
  Modelle. Zuordnungen von Modellen, die seit 90 Tagen nicht mehr angeboten werden, entfallen. Die einfache Ansicht zeigt keine
  Gruppen (sie wählt Modelle nie von Hand).
- **Modellzulassung** (*Admin → Modellzulassung*, `modellzulassung.py`): Der Admin legt je Modell die Klasse fest
  (lokal, extern oder unklar; „unklar“ gilt wie extern, ein vom Anbieter als extern gemeldetes Modell bleibt extern) und
  hält Herkunft, Lizenz, Hosting-Ort und Modellkarte fest. Mit der eingeschalteten **Zulassungsliste** sind nur
  zugelassene Modelle wählbar – von Hand, für die Automatik, als Notfall- oder Ersatzmodell und beim Wechsel mitten
  im Lauf. Zum Einschalten muss mindestens ein angebotenes Modell zugelassen sein. Änderungen stehen im Zugriffsprotokoll.
- **Neue Modelle erst nach Freigabe** (`modellfreigabe.py`, nur bei aktiver Gruppen-Policy,
  [ADR-0030](adr/0030-neue-modelle-erst-nach-freigabe.md)): Die Zulassungsliste gilt dann immer, ihr eigener Schalter lässt
  sich nicht ausschalten. Ein neues Modell ist für alle gesperrt, bis ein Admin es einstuft und freigibt; die Admins bekommen
  eine Meldung. Ein fest gewähltes gesperrtes Modell wird mit Grund abgelehnt und protokolliert, nie still ersetzt; die
  Automatik wählt nur unter freigegebenen. „Modelle einstufen“ zeigt die offenen Modelle mit Vorschlägen und Sammelauswahl.
  Externe Modelle brauchen zusätzlich die Freigabe je Person unter *Modelle*. War die Policy beim Update schon an, laufen
  vorhandene Modelle weiter (Kennzeichen „läuft übergangsweise“), bis ein Admin entscheidet.
  Einschalten geht erst mit einem freigegebenen Chatmodell, und das letzte lässt sich nicht sperren. „Unklar“ genügt nicht für
  eine Freigabe. **Spracherkennung:** Das eingetragene Modell steht mit in der Liste und braucht Einstufung und Freigabe. Läuft es
  extern, geht in Chats mit internen Daten keine Spracheingabe, auch keine Abschrift von Tonaufnahmen; der Hinweis kommt vor der
  Aufnahme. Die Spracherkennung des Browsers bleibt bei eingeschalteter Gruppen-Policy aus.
- **Gruppen-Policy** (*Admin → Gruppen-Policy*, `policyadmin.py`): Vorgaben für alle (Standard-Policy) und je Einheit aus
  *Rollen & Teams*, dazu die Rechte-Rollen „Erweitert“, „Freigabe“ und „Datenschutz/Audit“. Standard: aus. Vor dem
  Einschalten kommt die Liste zum Einstufen der Modelle, dann eine Rückfrage mit den Folgen. Eingeschaltet
  antworten ab der Datenklasse „intern“ nur noch lokale Modelle (ohne Angabe gilt „intern“). Bevor in einem Chat ohne
  Projekt eine hochgeladene Datei an ein externes Modell geht, fragt LLMitMir, ob sie interne Daten enthält; ebenso
  bevor eine Tondatei an eine externe Spracherkennung geht, auch mit lokalem Chatmodell. Außerdem brauchen
  Code-Sessions, geplante Aufgaben und die Werkbank die Rolle „Erweitert“, neue Konnektoren eine Datenklasse.
  Die einzelnen Vorgaben (Modelle, Werkzeuge, Domains, Fristen, Mengen) werden gespeichert und angezeigt, aber noch nicht
  durchgesetzt; die Oberfläche kennzeichnet das. Jede Person sieht unter *Einstellungen → Datenschutz & Freigaben*, was für
  sie gilt.
- **Dateien ansehen statt nur herunterladen**: Erzeugte Dateien und Anhänge öffnen sich in einem eigenen Betrachter im
  Panel – Bilder, PDFs (seitenweise, als Bild gerendert), Texte, Ton, Video sowie **Word- und Excel-Dateien** (Absätze
  und Tabellen als lesbarer Ausschnitt, ohne Makros und ohne Formeln). Das funktioniert im Browser und in den mobilen
  Apps gleichermaßen; ein neues Fenster (das die Apps nicht öffnen) ist dafür nicht nötig. Was der Betrachter nicht
  darstellen kann, lässt sich herunterladen.
- **Chats** mit Streaming, sichtbaren Gedanken der Modelle, Markdown (Codeblöcke mit Kopierknopf, lange Blöcke ab 16
  Zeilen eingeklappt und aufklappbar), Anhängen (Bilder, PDFs, Texte, **Tonaufnahmen** –
  sie werden mit derselben Spracherkennung wie die Spracheingabe abgeschrieben; zwei Anhänge mit demselben Namen
  bleiben beide erhalten, der zweite heißt dann `image (2).png`) und **Spracheingabe**
  (über `/audio/transcriptions` des Anbieters, Fallback Browser-Spracherkennung; Stille am Anfang und Ende wird abgeschnitten,
  lange Diktate gehen in Stücken von höchstens 4 Minuten an den Anbieter, je zwei gleichzeitig, ein kurzes Limit des Anbieters wird abgewartet; das Mikrofon bleibt auch während
  einer Antwort neben dem Stopp-Knopf und neben „Senden“, wenn schon Text im Feld steht – ein weiteres Diktat hängt seinen
  Text hinten an). Das **„+“** links im Eingabefeld fügt Dateien oder Fotos hinzu, wählt in Code
  den Ordner und schaltet im Chat die Werkzeuge (einfache Ansicht: nur Dateien). Stehen in der Seitenleiste mehr als
  zehn Chats, bietet sie *Chats auswählen* an: mehrere Chats markieren (einzeln oder alle) und in einem Zug löschen.
- **Globale Suche** (ersetzt die frühere Seite *Chats*): *Suchen* in der Seitenleiste oder **Strg+K** (am Mac ⌘K) öffnet ein
  Popup, auf dem Handy bildschirmfüllend. Es sucht standardmäßig in **allem** – Chats samt **Inhalt** (auch Werkzeug-Eingaben
  und Fehlermeldungen), Projekte und geplante Aufgaben – und zeigt die **relevantesten** Treffer zuerst, je Chat bis zu drei
  Ausschnitte mit markierten Fundstellen. Werkzeugergebnisse (etwa einer Websuche) erscheinen dabei als lesbarer Text mit
  dem Hinweis *Werkzeug* – nur die Werte, ohne JSON-Klammern und Feldnamen. Reiter *Alles*, *Chats*, *Code* (Code-Sessions, früher Coworks, nur Expertenansicht), *Geplant*
  (Aufgaben, ihre Läufe und Kachel-Läufe) und *Projekte*; *Artifacts* kommt dazu, sobald es sie gibt. Ohne Suchtext zeigt
  jeder Reiter die zuletzt geänderten Einträge. Bedienung: Pfeil links/rechts (am Rand des Suchtexts) wechselt den Reiter,
  Pfeil hoch/runter wählt, Enter öffnet, Escape schließt; unten steht eine Legende der Tasten. **„/“ setzt Filter** mit
  Vorschlägen beim Tippen: `/projekt`, `/zeit` (heute, 7 Tage, 30 Tage, dieses Jahr), `/modell`, `/farbe`; ein Filter steht
  dann als Chip im Suchfeld (Backspace entfernt ihn). Sortierung nach Relevanz, Neueste oder Farbe.
  Bewertung: Alle Wörter müssen vorkommen (irgendwo im Chat), Groß-/Kleinschreibung ist egal, ü = ue, ß = ss; Treffer im
  Titel zählen deutlich mehr als im Inhalt, am Wortanfang mehr als mitten im Wort, mehr Treffer mehr (gedämpft), neuere
  Einträge bekommen einen kleinen Bonus. Hinter „?“ unten rechts steht eine kurze Hilfe (auch auf dem Handy und in der
  einfachen Ansicht, dort nur mehrere Wörter und `"genaue Wortfolge"`). Für Erfahrene: `"genaue Wortfolge"`,
  Platzhalter `rech*` und `me?er`, `-wort` schließt aus, `a OR b` (auch `ODER`), `titel:wort`. Kaputte Syntax wird einfach
  als Text gesucht. Die alte Adresse `/llmitmir/chats` öffnet das Popup über der Startseite.
  **Suchindex**: Damit die Suche im Inhalt schnell ist, hält LLMitMir die Chattexte (vereinfacht, nur zum Vergleichen) im
  Arbeitsspeicher, je Person; geänderte Chats werden beim nächsten Suchen neu gelesen, wer 30 Minuten nicht gesucht hat,
  fällt heraus. Der Admin legt unter *Admin → Weitere Dienste → Chatsuche* die Höchstzahl der Chats im Arbeitsspeicher fest (für alle Personen
  zusammen gezählt; ist sie zu klein, werden nur die jüngsten Chats der suchenden Person durchsucht; Standard 5000, 0 = kein Index: jede Suche liest dann die jüngsten 400 Chats) und sieht die Belegung; *Jetzt aufräumen*
  kürzt sofort auf die Einstellung.
- **Farbmarken**: Chats (Menü → *Farbe*) und Projekte (Projektseite → *Einstellungen* → *Allgemein*) bekommen eine von zwölf Grundfarben. Sie
  erscheint als Punkt in der Seitenleiste und in der Suche, die danach filtert (`/farbe`) und sortiert. Gespeichert wird nur
  der Name der Farbe; spätere Hintergründe hängen sich an diese Grundfarbe.
- **Nachricht schreiben** (Expertenansicht): An jeder Antwort im Chat und an gelesenen Mails (*Antworten*) öffnet das
  Icon „Blatt mit Stift“ ein Popup. Kanal (zunächst E-Mail), Zugang, An/Cc und Betreff stehen oben,
  bei einer Antwort vorbelegt; das Promptfeld bleibt offen. *Generieren* schreibt einen Entwurf (ohne Werkzeuge, mit dem
  internen Standardmodell, auf Wunsch im eigenen Stil), der sich frei bearbeiten lässt – oder man schreibt selbst.
  *Annehmen + Versenden* sendet nach 5 Sekunden, in denen *Rückgängig* das Senden abbricht. Es gelten dieselben Rechte wie
  beim Werkzeug `mail_send`; das Zugriffsprotokoll nennt Zugang und Ergebnis, nie den Inhalt. Bezug zum Chat steht als
  Text in der Mail (abschaltbar), nie als Link. Zuletzt benutzte Empfänger werden vorgeschlagen.
  Steht schon ein Text da, *überarbeitet* das Modell ihn mit dem Prompt (z. B. „kürzer und förmlicher“). Dafür bekommt es
  den Verlauf des Chats, aus dem das Popup kommt (nur Text, höchstens 6000 Zeichen); das ist ein einzelner Modellaufruf im
  Hintergrund, es entsteht kein Chat. *Vorheriger/Nächster Stand* gehen mehrstufig durch die Entwürfe; eigene Änderungen
  dazwischen bleiben als Stand erhalten. Das Popup ist höher als früher und wächst mit, wenn man das Textfeld größer
  zieht, aber nie über den Fensterrand. Auf breiten Bildschirmen (ab 1000 px) zeigt *Nebeneinander* links Felder und
  Prompt, rechts den Text, der gesendet wird; die Wahl merkt sich der Browser, auf dem Handy bleibt es untereinander.
  **Signaturen (nur E-Mail):** Unter dem Text wählt man eine Signatur, legt neue an oder bearbeitet sie; sie liegen je
  Person in LLMitMir, eine kann Standard für einen Mail-Zugang sein. Die Signatur steht sichtbar unter dem Text und wird
  beim Senden angehängt; das Modell sieht sie nicht (es weiß nur, dass eine da ist, und schreibt dann keinen eigenen
  Gruß). Outlook-Signaturen lassen sich über EWS nicht zuverlässig lesen und werden deshalb nicht übernommen.
  **Kanal Matrix (Element):** Mit einem Matrix-Zugang wählt man Konto und Raum statt Empfänger und Betreff. Gesendet wird
  über das persönliche Konto, nur in Räume, die am Zugang freigegeben sind (auch bestehende Direktnachrichten), neue
  Direktnachrichten legt LLMitMir nicht an. Ist der Zugang nach einem Neustart gesperrt, entsperrt man ihn direkt im Popup
  mit dem Entsperr-Kennwort; der Entwurf bleibt. Es gelten die Regeln von `matrix_send` („nur lesen“ sperrt), das
  Zugriffsprotokoll nennt Zugang und Raum, nie den Text. Der zuletzt genutzte Raum ist vorgewählt.
  **Senden nur über das Popup** (ADR 0020): Will das Modell selbst eine Mail (`mail_send`) oder Matrix-Nachricht
  (`matrix_send`) senden – etwa auf „Sende Kim eine Nachricht …“ –, öffnet sich dieses Popup von selbst mit seinem
  Entwurf (auf dem Gerät, das den Chat zeigt). Kanal und Zugang bleiben fest, Empfänger bzw. Raum, Betreff und Text lassen
  sich ändern, Anhänge stehen fest dabei, *Neu generieren* verbessert den Entwurf mit dem Prompt. Erst *Annehmen +
  Versenden* (nach 5 Sekunden mit *Rückgängig*) sendet: Das Werkzeug sendet genau einmal mit den Feldern aus dem Popup,
  und das Modell erfährt, was wirklich gesendet wurde. Die Karte im Chat hat nur *Nachricht öffnen* und *Verwerfen*; mit ✕
  geschlossen, wartet die Nachricht dort. Es gibt kein „Immer erlauben“ und keine Dauerfreigabe (Einstellungen, Projekt,
  Teilaufgabe, Sprachgespräch, Auto-Modus). Im Sprachgespräch zeigt „Ja“ die Nachricht im Chat. Geplante Aufgaben senden
  nie: Sie legen einen Entwurf in ihren Verlauf, *Entwurf öffnen und selbst senden* öffnet ihn im Popup. Gilt auch in der
  einfachen Ansicht und für Teilaufgaben.
- **Schreibstil lernen**: Im Chat „Lerne meinen Schreibstil“ sagen. Das Modell sammelt mit `style_collect` eigene Texte –
  gesendete Mails (bis 300 je Zugang aus 12 Monaten, nur der eigene Text), eigene Matrix-Nachrichten aus freigegebenen
  Räumen (bis 500, nur entsperrt; ältere verschlüsselte nur mit Schlüsselsicherung), Dateien, Nextcloud-Ordner, eingefügte Texte –,
  nennt Menge und geschätzten Aufwand und wertet nach Zustimmung mit `style_analyze` in Stufen je Textart aus (förmlich,
  kollegial, Chat, Dokumentation). Drei Probetexte zeigen das Ergebnis; danach speichert `style_profile_save` nach
  Bestätigung den Skill „Mein Schreibstil“ (nur interne Modelle, unter *Skills* einsehbar, änderbar, löschbar). Die
  Rohtexte sieht das Chat-Modell nie, und sie werden nicht gespeichert. Nur mit internen Modellen, nicht in geplanten
  Aufgaben. **Lernen aus Korrekturen** ist an: Wer einen Entwurf stark ändert, hinterlässt eine Beobachtung (z. B. „kürzt
  Grußformeln“) am Profil, die die nächsten Entwürfe beachten. Unter *Einstellungen → Funktionen → Schreibstil* stehen
  Profil, Schalter und Beobachtungen (einzeln löschbar); ab zehn Beobachtungen schlägt LLMitMir *Nachschärfen* vor – ein
  Chat, in dem `style_analyze` das Profil ohne neue Texte anpasst, bestätigt über die Änderungskarte. Der Admin schaltet
  unter *Admin → Weitere Dienste → Nachrichten* beides getrennt ab („Nachrichten generieren“, „Schreibstil lernen“).
- **Chats ordnen in der Seitenleiste**: Das Menü eines Chats (drei Punkte) bietet *Anheften*, *Umbenennen* (der Titel wird
  direkt in der Zeile bearbeitet, Enter speichert, Escape verwirft), *Gespräch*, *Farbe*, *In Projekt verschieben* und *Löschen*.
  *In Projekt verschieben* ist ein Untermenü mit den Projekten: Mit der Maus klappt es beim Überfahren rechts auf (links,
  wenn rechts kein Platz ist), auf dem Handy per Tippen; liegt der Chat schon in einem Projekt, gibt es dort auch *Aus Projekt
  entfernen*. Pfeiltasten, Pfeil rechts/links und Escape bedienen das Menü ohne Maus. Alternativ lässt sich ein Chat (in beiden Ansichten) mit der Maus
  auf ein Projekt (oder den aufgeklappten Bereich eines Projekts) ziehen; beim Ziehen leuchtet das Ziel auf, und ein Chat
  lässt sich so auch in „Ohne Projekt“ zurückholen. Auf dem Handy öffnet langes Halten auf einem Chat die Projektauswahl –
  Scrollen und Tippen verschieben nie etwas.
- **Sektionen in der Seitenleiste** (Expertenansicht): Mit dem „+“ neben *Sektionen* legst du Gruppen an, in die Projekte und
  Chats ohne Projekt kommen. Sektionen sind nur für dich sichtbar, nicht verschachtelt, haben einen Namen und eine Farbe,
  lassen sich nach oben und unten verschieben und merken sich, ob sie auf- oder zugeklappt sind (auf allen Geräten). Einsortiert
  wird per Ziehen mit der Maus, über das Menü *In Sektion verschieben* (Chats und Projekte) oder auf dem Handy durch langes
  Halten. Chats in einem Projekt stehen mit ihrem Projekt in dessen Sektion. Löschst du eine Sektion, bleibt ihr Inhalt erhalten.
- **Hintergründe** (Expertenansicht): Im Menü eines Chats, Projekts oder einer Sektion öffnet *Hintergrund …* einen Dialog mit
  Mustern in den zwölf Farben, Emoji und eigenen Bildern. Der Hintergrund liegt hinter der Zeile in der Seitenleiste und auf
  der Projektkarte; der Text bleibt in Hell und Dunkel lesbar. Ein Muster setzt die Farbmarke des Eintrags mit. Eigene Bilder
  (JPEG, PNG, WebP bis 2 MB) werden auf dem Server geprüft, verkleinert und ohne Ortsangaben gespeichert; nur du siehst sie,
  bis zu 20; verwalten (hochladen, löschen) kannst du sie im Hintergrund-Dialog und unter *Einstellungen → Allgemein → Hintergrundbilder*. Der Admin stellt die Höchstzahl unter *Weitere Dienste → Hintergrundbilder* ein (0 = aus).
- **Chat-Titel aus dem Inhalt**: Beim Absenden steht zunächst der Anfang der Nachricht in der Seitenleiste. Ist die erste
  Antwort fertig, schreibt ein sparsames Modell (Rolle „Teilaufgabe“, ohne Denkphase, im Hintergrund) einen kurzen Titel
  aus dem Verlauf – 2 bis 5 Wörter, das konkrete Thema wie eine Überschrift („Kündigung Fitnessstudio“ statt „Kannst du
  mir bei einem Brief helfen“), in der Sprache, in der die Person schreibt – nicht in der Sprache der Oberfläche; die
  gilt nur, wenn die Nachrichten keine Sprache erkennen lassen. Nach der vierten Nachricht wird der Titel einmal
  nachgeschärft, weil sich das Thema oft erst dann zeigt. Selbst umbenannte Chats, geplante Aufgaben, Einrichtungs-Chats
  und Teilaufgaben behalten ihren Titel. Ältere Chats, deren Titel noch der Anfang der ersten Nachricht ist, bekommen
  beim nächsten Lauf einen neuen. Schlägt der Aufruf fehl, bleibt der bisherige Titel stehen. Ein internes Titelmodell
  sieht die Titel von bis zu acht anderen Chats (zuerst aus demselben Projekt) und nimmt für dasselbe Vorhaben denselben
  Anfang. Ist kein internes Modell da, schreibt das (externe) Modell des Chats den Titel – nur, wenn der Chat ohnehin
  extern läuft und nicht gesperrt ist, und ohne die Titel anderer Chats. Teilaufgaben, die zusammengehören, benennt das
  Modell mit gemeinsamem Anfang („Welle 1 – …“).
- **Teilaufgaben (Unterchats)**: Ein Chat oder eine Code-Session kann Teilaufgaben haben – eigene Chats mit eigenem Verlauf, die in
  der Seitenleiste leicht eingerückt unter ihrem Hauptchat stehen, mit Symbol und Status-Punkt (läuft, wartet, fertig,
  Fehler); ein Pfeil am Hauptchat klappt sie ein und aus. Unter jeder Antwort legt *Als Teilaufgabe weiterarbeiten* eine
  an, mit der Antwort als Ausgangspunkt. Teilaufgaben teilen Dateien und Sandbox mit ihrem Hauptchat, ziehen mit ihm in
  ein anderes Projekt und werden mit ihm gelöscht (auch über die Lebensdauer). Der Hauptchat sieht nur ihre
  Zusammenfassungen, nie ihren Verlauf – so bleibt er kurz und aufgeräumt. Auch das Modell selbst verteilt Arbeit:
  Mit `unterchat_starten` startet es Teilaufgaben mit eigenem Kontext und eigenem Modell (Standard *sparsam*, eine eigene
  Rolle der automatischen Modellwahl, einstellbar unter *Einstellungen → Modelle* und *Admin → Modelle*), mehrere im
  selben Schritt parallel, und wartet auf ihre Zusammenfassungen. Im Hauptchat erscheint je Teilaufgabe eine Karte mit
  Modell, Stand (auch „wartet auf einen freien Platz“ und „Grenze erreicht“), Laufzeit, Verbrauch und *Öffnen*.
  Grenzen: 3 gleichzeitig je Person, 8 je Lauf, 40 Modellaufrufe je Teilaufgabe; jede erreichte Grenze meldet sofort ein
  Teilergebnis an den Hauptchat, „Stopp“ hält den ganzen Baum an. Freigaben, Änderungskarten und die Frage nach mehr
  Modellaufrufen aus einer Teilaufgabe erscheinen zentral im Hauptchat („aus Teilaufgabe ›Titel‹“) und – wenn kein Panel offen
  ist – als Push „Teilaufgabe braucht dich“ mit Link auf den Hauptchat; „Immer erlauben“ gilt dabei nur für die eine
  Teilaufgabe. Unter *Einstellungen → Funktionen → Teilaufgaben* wählt jede Person *automatisch* (Standard in der Expertenansicht:
  feste Regeln im Systemprompt, ab halb vollem Kontext ein Hinweis), *nur auf Wunsch* (Standard in der einfachen
  Ansicht) oder *aus*. Wer selbst in einer Teilaufgabe weiterarbeitet, bekommt das neue Ergebnis als Nachtrag im
  Hauptchat (abschaltbar, *Jetzt melden* schickt es sofort). In der einfachen Ansicht laufen Teilaufgaben unsichtbar
  im Hintergrund („Arbeitet an 3 Teilaufgaben …“). Die Kopfzeile des Hauptchats zeigt den Verbrauch samt Teilaufgaben.
  **Expertenansicht:** Teilaufgaben laufen im Hintergrund – der Chat ist sofort wieder frei, ihr Ergebnis kommt als
  Meldung und startet ihn von selbst (`unterchat_warten`, wenn das Modell es für den nächsten Schritt braucht). Eine
  Teilaufgabe darf selbst noch einmal aufteilen (höchstens zwei Ebenen, A → B → C); gesprochen wird nur zwischen direkt
  verbundenen Ebenen, Rückfragen gehen mit `rueckfrage_stellen` nach oben. Freigaben aus C erscheinen in C, B und A.
  *Stopp* hält nur den eigenen Lauf an, *Alle anhalten* im Kopf des Hauptchats den ganzen Baum. Grenzen (Standard und je
  Person) und der Regler *Wie gern aufteilen?* stehen unter *Admin → Modelle → Teilaufgaben*. Details: [docs/TEILAUFGABEN.md](TEILAUFGABEN.md).
- **Gespräch (Sprachgespräch)**: Eine eigene Ansicht – erreichbar von der Startseite, aus der Seitenleiste und aus
  jedem Chat und jeder Code-Session über den Knopf *Gespräch* –, in der man mit LLMitMir redet wie am Telefon, beliebig lange und
  über viele Runden. Aus einem Chat heraus setzt das Gespräch dessen Verlauf fort (die letzte Antwort wird einmal
  vorgelesen, damit klar ist, wo es weitergeht); getippt und gesprochen wechseln sich also im selben Chat ab. Das Mikrofon bleibt offen; eine
  Sprechpause beendet die Äußerung (keine Taste halten), sie wird abgeschrieben (`/audio/transcriptions` des Anbieters,
  Fallback Browser-Spracherkennung) und als normale Nachricht in einen Chat gestellt. Die Antwort wird Satz für Satz
  vorgelesen, noch während sie entsteht – mit der **festen Stimme des Roboters**, die LLMitMir selbst mitbringt
  (auf dem Server gesprochen, damit sie auf iPad, im Browser und in der Android-App gleich klingt – dort gibt es
  keine brauchbare Stimme des Systems). Standard ist die **Roboterstimme**: eine neutrale, männliche deutsche
  Stimme, nicht so tief wie eine Erzählerstimme, mit einem leichten Maschinenklang (Ringmodulation, Bass weg,
  Höhen betont). Wahlweise die **männliche Stimme** (dieselbe Stimme ohne Klangbearbeitung, tiefer und ruhiger)
  oder die **weibliche Stimme** (natürlich, ohne Klangbearbeitung).
  Gesprochen wird über den Vorlesedienst von Microsoft Edge (Paket `edge-tts`) – der vorgelesene Text geht also dorthin;
  der Admin kann die eigene Stimme unter *Admin → Sprachausgabe* ausschalten.
  Bei eingeschalteter Gruppen-Policy gilt das nicht für Chats mit internen Daten: Dort liest nur eine Stimme vor, die auf dem
  Gerät läuft, sonst steht der Text nur im Bild ([ADR-0031](adr/0031-vorlesen-in-internen-chats.md)). Neue Gespräche zählen
  ohne Angabe am Projekt „Gespräche“ als intern.
  Ist die Stimme nicht erreichbar oder ausgeschaltet, liest die **Sprachausgabe von Home Assistant** (die Stimme des bevorzugten
  Sprachassistenten, z. B. Piper oder Home Assistant Cloud), sonst die Stimme des Browsers oder nur als Untertitel. Es ist ein ganz normaler Chat: Open-Weight-Modelle wie
  kostenpflichtige externe Modelle (Expertenansicht: Modellwahl in den Einstellungen der Ansicht), Werkzeuge und
  Freigaben (als Karte zum Antippen) funktionieren wie dort – mit einem Unterschied: Was im Gespräch einmal erlaubt
  wurde (ein Werkzeug oder eine ganze Werkzeuggruppe), gilt für den Rest des Gesprächs und wird nicht bei jeder
  Aktion erneut gefragt; sonst stockt der Gesprächsfluss. Getippt wird weiterhin jede Aktion einzeln bestätigt.
  Das Gespräch steht danach in der Chatliste zum Nachlesen und Weiterschreiben. Neue Gespräche landen von selbst im
  Projekt **„Gespräche“**, das LLMitMir beim ersten Gespräch anlegt und das eine Lebensdauer von 14 Tagen hat – wer oft
  mit dem Roboter spricht, behält so eine übersichtliche Chatliste. Das Projekt lässt sich umbenennen, die Frist ändern
  oder löschen; beim nächsten Gespräch entsteht es neu. **Kurzweg von außen:** Der Pfad `/llmitmir/voice/last` öffnet
  das jüngste Gespräch und hört sofort zu – als Shortcut der Home-Assistant-App (Einstellungen → Companion App →
  Shortcuts verwalten, Typ *Dashboard*, Pfad `/llmitmir/voice/last`) ist das Gespräch damit einen Tipp entfernt, etwa
  auf dem Autoradio im Auto. Gesprochene Nachrichten tragen ein Kennzeichen; solange gesprochen wird, antwortet
  das Modell kurz und vorlesbar (kein Markdown, keine Tabellen oder Links).
  **Ein Assistent, der nebenher läuft** (Auto, Tablet) – bedienbar, ohne den Bildschirm zu sehen oder zu berühren:
  *Sofort losreden:* Wer die Ansicht öffnet – von der Startseite, aus der Seitenleiste oder aus einem Chat –, wird
  gleich gehört; begrüßt wird nur, wer vier Sekunden nichts sagt. Der Roboter kommt mit einem kurzen Auftritt ins
  Bild (steigt auf und nickt, neigt den Kopf oder winkt – jedes Mal etwas anders).
  *Rufname:* Beim ersten Gespräch fragt der Roboter, wie er heißen soll (später in den Einstellungen der Ansicht
  änderbar). Zwanzig Sekunden nach dem letzten Wort geht er in Bereitschaft und reagiert nur noch auf Äußerungen mit
  seinem Namen am Anfang oder Ende („Robo, wie spät ist es?“); alles andere – Radio, Mitfahrende – lässt er
  vorbeiziehen. Der Name wird großzügig erkannt, weil die Spracherkennung ihn selten zweimal gleich schreibt.
  Läuft im Raum dauernd etwas, prüft er in Bereitschaft seltener (bis alle 8 Sekunden), um das Limit der
  Spracherkennung beim Anbieter zu schonen; Zwischenabschriften werden bei langen Äußerungen ebenfalls seltener.
  *Jederzeit unterbrechen:* Das Mikrofon bleibt offen, auch während der Roboter spricht oder arbeitet. „Stopp“ (auch
  „Halt“, „Warte“, „Hör auf“ …) oder der Rufname unterbrechen ihn; anderes Gesagtes gilt dann nicht ihm.
  *Sagen, was er tut:* Bei längerer Arbeit sagt er jeden neuen Schritt an („Jetzt schaue ich in den Kalender.“) und
  meldet sich, wenn ein Schritt dauert („Ich suche noch im Internet.“) – samt Hinweis, dass „Stopp“ abbricht.
  *Freigaben per Stimme:* Er sagt, was er tun möchte („Darf ich das tun: Licht einschalten?“), und versteht Ja,
  Nein und Immer. „Immer“ gilt dauerhaft für das Projekt des Gesprächs – bei neuen Gesprächen also für den ganzen
  Ordner „Gespräche“. Wer am Bildschirm schneller war, wird nicht mehr gefragt.
  *Tempo vor Tiefe:* Für gesprochene Runden wählt LLMitMir ein eigenes Modell – das schnellste, das Werkzeuge
  zuverlässig bedient (`models.pick_voice`). Es misst dafür je Modell die Zeit bis zum ersten Ausgabezeichen und
  stützt sich, solange nichts gemessen ist, auf die Bauart (wenige aktive Parameter, „Flash“). Modelle mit Denkphase
  antworten im Gespräch ohne sie (`chat_template_kwargs.enable_thinking: false`, sofern der Anbieter den Schalter
  kennt); kommt sieben Sekunden nichts, übernimmt das nächste schnelle Modell. Wird im selben Chat wieder getippt,
  gilt wieder das Modell für Chats.
  *Schnell antworten:* Derselbe Schalter lässt sich im Chat selbst setzen (Modellmenü → *Schnell antworten*). Er gilt
  je Chat und ab der nächsten Nachricht – gut für kurze Fragen, schwächer bei schwierigen.
  *Nahtlos aus dem Chat:* Arbeitet der Chat beim Wechsel noch, übernimmt das Gespräch den Lauf – der Roboter zeigt
  und sagt sofort, was gerade passiert, und liest vor, was ab da an Antwort entsteht.
  *Fehlende Skills:* Braucht eine alltägliche Bitte Herumprobieren oder Recherche, bietet der Roboter danach an,
  den Weg als Skill festzuhalten, damit es beim nächsten Mal sofort klappt.
  **Gesprächsfluss statt Chat in Tonform** – mehrere Dinge laufen gleichzeitig:
  *Mitdenken beim Zuhören:* Schon in einer kurzen Sprechpause wird das bisher Gesagte abgeschrieben (als Text unter
  dem Roboter mitzulesen). Klingt der Satz fertig, genügt eine kurze Stille und die Nachricht geht mit fertiger
  Abschrift sofort hinaus; bricht er mitten im Gedanken ab („… und“, „… weil“), wartet LLMitMir länger.
  *Nachschieben:* Solange LLMitMir still überlegt, bleibt das Mikrofon offen. Wer weiterspricht, bevor die Antwort
  kommt, wird nicht übergangen – der Nachsatz wird mit dem ersten Teil zu einer Nachricht verbunden und neu überlegt
  (solange noch kein Werkzeug lief; sonst hängt er sich an den Verlauf an).
  *Sprechen, während weitergedacht wird:* Die Antwort beginnt mit dem ersten fertigen Satz. Dauert es, überbrückt
  LLMitMir die Stille gesprochen statt mit einem Text am Bildschirm – „Hm, Moment.“ nach gut zweieinhalb Sekunden,
  „Ich schaue kurz im Kalender nach.“ beim ersten Werkzeug, bei langem Nachschlagen ab und zu ein „Einen Moment
  noch.“ (abschaltbar; die Sätze liegen vorab bereit und kommen ohne Verzögerung).
  *Kurze Beiträge:* Das Modell antwortet im Wechsel – meist ein, zwei Sätze, das Wichtigste zuerst, den Rest als
  Angebot („soll ich alle nennen?“) – und fragt bei Unklarem kurz zurück, statt alles abzuarbeiten.
  *Ruhige Gesten:* Der Roboter folgt nicht jedem technischen Zwischenschritt. Kurze Wartezeiten zeigt er
  **aufmerksam** (Blickkontakt, langsames Nicken) und ohne Text; die Denkerpose und „Ich überlege noch“ kommen erst
  nach rund viereinhalb Sekunden stillen Wartens; wer einmal nachschlägt, bleibt beim Nachschlagen, bis er
  antwortet, und jede Geste wird ausgespielt, bevor die nächste kommt. Denkt er nebenher (schreibt beim Zuhören
  schon mit, arbeitet beim Sprechen noch weiter), pulsiert die Antenne.
  Den Bildschirm füllt der **Roboter aus dem LLMitMir-Icon in 3D** (eigenes kleines WebGL, keine 3D-Bibliothek): weiße
  Schale, grüne Gesichtsscheibe, leuchtende Augen, Antenne – menschenähnlich in Haltung und Gesten, in der Oberfläche
  klar eine Maschine. Er ist durchgehend in Bewegung und zeigt, was gerade passiert: **Zuhören** (beugt sich vor, Hand
  hinters Ohr, die Ohren leuchten mit der Stimme), **Warten** (schaut sich um, wiegt sich), **Nachdenken** (Hand ans
  Kinn, Blick nach oben, Antenne pulsiert), **Recherchieren** (tippt auf einer schwebenden Tafel, Augen lesen Zeilen,
  Lichtpunkte kreisen um die Antenne) und **Antworten** (der Mund bewegt sich mit der Lautstärke der Stimme, die Hände
  gestikulieren). Tippen auf den Roboter unterbricht die Antwort, das Mikrofon lässt sich pausieren (nach fünf Minuten
  Stille von selbst), optional unterbricht auch Dazwischenreden. Der Bildschirm bleibt während des Gesprächs an.
  Voraussetzung fürs Mikrofon: HTTPS und kein `Permissions-Policy: microphone=()` am Webserver.
- **Hinweis nach einem Update**: Eine offene Seite – vor allem die Home-Assistant-App, die ihre Ansicht tagelang
  behält – arbeitet nach einem Update mit der alten Oberfläche weiter, bis sie vollständig neu geladen wird. Das Panel
  vergleicht deshalb seine eigene Version mit der des Servers (beim Start und nach jedem Wiederverbinden) und bietet
  oben *Neu laden* an.
- **Entwurf je Chat und je Projekt**: Was halb getippt ist und welche Dateien schon angehängt sind, bleibt beim Wechsel
  in einen anderen Chat erhalten und steht beim Zurückkommen wieder da – auch auf der Startseite und auf einer
  Projektseite, wo ein neuer Chat oder eine Code-Session beginnt. Wer dort etwas tippt, kurz in einen Chat schaut und zurückkommt,
  findet den Text wieder vor (im Browser, nicht über ein Neuladen der Seite hinweg).
- **Ungelesen-Punkt**: Hat ein Chat ein neues Ergebnis bekommen, seit er zuletzt offen war, steht in der Seitenleiste ein
  Punkt neben dem Titel – auch bei Läufen geplanter Aufgaben. Öffnen nimmt ihn weg.
- **Lange Läufe mitlesen** (Expertenansicht): Vor einem neuen Arbeitsabschnitt sagt das Modell in ein, zwei Sätzen, was es
  gefunden hat und was es als Nächstes tut (`ansagen.py`; nicht in Kachel-Läufen und im Gespräch). Alle Werkzeugaufrufe
  zwischen zwei Texten stehen als eine Zeile da („3 Dateien gelesen, 2-mal im Web gesucht“), der laufende Aufruf live
  darunter; ein Klick zeigt die einzelnen Schritte samt Gedanken. Befehle der Werkbank zählen mit, wenn sie
  ohne Freigabe liefen und mit Exit-Code 0 endeten. Einzeln sichtbar bleiben Schreibendes, neu entstandene
  Dateien, Freigaben, Rückfragen, Abgelehntes und Fehler. Eine Linie **Neu** steht vor dem ersten Eintrag, der seit dem
  letzten Blick dazukam – auch wenn der Chat offen, das Fenster aber länger als zehn Sekunden verdeckt war. Passt das
  Neue nicht auf den Bildschirm, geht der Chat an der Linie auf statt ganz unten.
- **Weiterschreiben während einer Antwort** (wie bei Claude): Läuft schon eine Antwort, lässt sich die nächste Nachricht
  trotzdem abschicken – mit Enter oder dem Senden-Knopf. Sie erscheint blass unter der laufenden Antwort („Kommt als
  Nächstes dran“) und wird beantwortet, sobald der laufende Schritt fertig ist; das Modell sieht sie nicht mitten im Lauf.
  Mehrere Nachrichten stellen sich der Reihe nach an, ein ✕ nimmt eine wieder zurück. Der Knopf ist nur noch dann
  *Stopp*, wenn das Eingabefeld leer ist.
- **Zwischenprompts** (Expertenansicht): Eine Nachricht, die während einer Antwort kommt, sieht das Modell schon an der
  nächsten Schrittgrenze (nach einem Werkzeugergebnis, nie mitten im Text) und ordnet sie selbst ein: *eingebaut* (passt
  in die laufende Aufgabe), *Aufgabe geändert* (es richtet sich neu aus) oder *kommt danach dran* (eigene Sache, nach
  der laufenden Aufgabe). Bei Unsicherheit und wenn es nicht einordnet, gilt „danach“. Eine graue Zeile mit Icon und einem
  Satz unter der Nachricht zeigt die Entscheidung. Meldungen von Teilaufgaben laufen durch dieselbe Warteschlange
  (Rückfragen zuerst, sonst nach Eingang).
- **Code** (ersetzt Cowork, ADR-0016, nur Expertenansicht): Das Modell arbeitet eine Aufgabe selbstständig mit Werkzeugen ab,
  zeigt Plan, Schritte und Ergebnisdateien. Oben in der Seitenleiste schaltet **Chat | Code** um: unter *Chat* stehen
  Chats, Gespräch und Dashboards, unter *Code* die Code-Sessions; Projekte, Geplant und Plugins gibt es in beiden. Vorhandene
  Coworks wurden zu Code-Sessions (Verlauf, Dateien und Freigaben bleiben).
  - **Umgebung**: Ein Chip unten im Eingabefeld wählt, wo gearbeitet wird – beim Start und während der Arbeit. Das Popup
    zeigt immer alle Arten, nicht eingerichtete ausgegraut: *Arbeitsbereich* (wie früher: Anhänge und Ergebnisdateien im
    Chat), *GitLab* (Zugang mit GitLab-Token, Projekt, Ordner, Branch) oder *Nextcloud* (Zugang, Ordner).
  - **GitLab-Ordner**: LLMitMir liest und schreibt über die GitLab-API direkt aus Home Assistant – kein Klon, keine
    Werkbank. Alle Änderungen einer Antwort werden am Ende **ein Commit** auf dem Branch (Autor ist der Besitzer des Tokens,
    Text vom Modell, Zeile `Co-Authored-By: LLMitMir (<Modell>)`); unter der Antwort steht der Commit mit Link. Ein Token
    auf „nur lesen“ committet nicht. Das Token geht nur an die Adresse des Zugangs, ohne Weiterleitungen.
  - **Nextcloud-Ordner**: direkt per WebDAV; geschrieben wird nur mit dem zuletzt gelesenen ETag (`If-Match`), neue Dateien
    mit `If-None-Match: *`.
  - **Wie Claude Code**: Die `CLAUDE.md` des gewählten Ordners und aller Ordner darüber gelten von selbst, die eines
    Unterordners kommt dazu, sobald dort gearbeitet wird. Geschrieben wird nur im gewählten Ordner.
  - **Mehrere Ordner** (ADR 0018): Über „+“ → *Weiteren Ordner hinzufügen* bekommt eine Session bis zu fünf weitere Ordner
    (auch schon vor dem Start) – gleichwertig mit dem Hauptordner; sie stehen als Chips neben dem Ordner-Chip und lassen
    sich dort entfernen. Ordner wählen, hinzufügen und entfernen geht auch, während eine Antwort oder Teilaufgaben laufen:
    Der nächste Schritt arbeitet schon mit den neuen Ordnern. Braucht das Modell unterwegs einen anderen Ordner, fragt es mit einer Karte: *Lesen erlauben*,
    *Lesen und schreiben* oder *Ablehnen* (immer, auch im Auto-Modus; geplante Aufgaben fragen nie). Nextcloud- und
    HTTP-Werkzeuge bleiben mit dem Zugang eines Ordners in den Ordnern der Session (bei GitLab in deren Projekten).
  - **Diffs** (nur Expertenansicht): Unter jedem Werkzeugschritt, der Dateien geändert hat, steht je Datei eine Zeile
    mit Pfad und Zeilen +/−, aufklappbar zum Diff mit Zeilennummern (kleine Änderungen sind gleich offen). An der Antwort
    fasst eine Karte „n Dateien geändert +x −y“ alle Dateien der Antwort zusammen (erste gegen letzte Fassung), je Datei
    aufklappbar. Erfasst werden die Code-Werkzeuge in GitLab und Nextcloud (auch Verschieben, Löschen, Konfliktkopien)
    und Textdateien im Arbeitsbereich. Text bis 300 KB je Fassung, höchstens 400 Diff-Zeilen je Datei und 2000 je
    Antwort; Binärdateien zeigen nur die Größen. Die Diffs liegen an der Nachricht im Chat und gehen nie an ein Modell.
  - **Konflikte**: Eine vorhandene Datei überschreibt das Modell nur, wenn es sie gelesen hat. Hat sie sich seitdem
    geändert, fragt eine Karte: *Neu lesen und Änderung neu anwenden*, *Als Kopie speichern* oder *Überschreiben*.
    Geplante Aufgaben speichern immer eine Kopie (`Name (Konflikt LLMitMir JJJJ-MM-TT HH-MM).ext`).
  - **Grenzen**: höchstens 50 MB je Datei, in GitLab- und Nextcloud-Ordnern gleich; größere Dateien bleiben im Chat
    zum Herunterladen (kein Verweis auf einen lokalen Klon). Gelesen wird bis zur selben Grenze, mindestens bis 30 MB und höchstens bis 300 MB; größere Dateien lehnt LLMitMir ab, abgeschnitten wird nie. Unter *Admin → Code* stellt der Admin die Grenze ein (0–300 MB; ganz aufheben fragt nach) und schaltet je Person Code, GitLab und
    Nextcloud ein oder aus – wer Code nicht nutzen darf, sieht den Schalter Chat | Code nicht.
  - **Projekte und Aufgaben**: Ein Projekt kann einen Standard-Ordner haben (`code_env`), eine geplante Aufgabe einen
    Ordner (`env`, nur die Eigentümerin bzw. der Eigentümer; Schreiben braucht die Freigabe `code_write`, bei GitLab ein
    Commit je Lauf). Auf der Aufgabenseite heißt das Feld *Ordner (Code)*, in den Projekt-Einstellungen *Standard-Ordner
    für Code*; beide speichern automatisch. Im Chat legt `task_save` den Ordner mit `ordner` fest.
  Schreibende Aktionen fragen nach („Einmal erlauben“, „Immer erlauben“, „Ablehnen“, „Ohne sie weitermachen“). Braucht das Modell ein Werkzeug,
  das im Chat oder Projekt nicht eingeschaltet ist, fragt es ebenfalls („Einmal erlauben“, „Für diesen Chat einschalten“),
  statt die Aufgabe abzulehnen. Ein **Zugang fragt einmal je Art der Nutzung** („Darf ich mit „Exchange“: Kontakte
  suchen?“ → *Nur „Kontakte suchen“ erlauben*): danach nicht bei jeder Suche wieder, im Chat und seinen Unterchats,
  nicht dauerhaft. Mails lesen, Kalender lesen, Kontakte suchen, Dateien schreiben … sind getrennte Arten, Konnektor- und
  MCP-Werkzeuge zählen je Werkzeug; *Alles mit „Exchange“ erlauben* gilt für jede Art, ebenfalls nur für Chat und
  Unterchats. Schreibende Aktionen fragen trotzdem einzeln.
- **Kennt sich selbst**: Wie LLMitMir funktioniert und wie man Home Assistant gezielt abfragt, steht fest im Systemprompt
  und in `llmitmir_info` – das Modell sucht dafür nie im Web.
- **Skills, Aufgaben und Zugänge im Chat verwalten**: Das Modell legt sie an, ändert oder löscht sie; jede Änderung
  erscheint als Karte mit allen betroffenen Feldern (lange Texte Zeile für Zeile) und gilt erst nach „Übernehmen“.
  Geheimnisse bleiben dabei verdeckt, geplante Läufe dürfen das nie. Soll das Modell vorher etwas prüfen, recherchieren,
  auslesen oder gegenchecken, tut es das zuerst, zeigt Ergebnis und Offenes und stellt seine Fragen; erst dann kommt die
  Karte. Schreibt die Person weiter, statt die Karte zu bestätigen, klärt das Modell zuerst und schlägt danach neu vor.
  Scheitert eine nötige Quelle (Zugang gesperrt, Anmeldung abgelaufen, gedrosselt, keine Rechte), hält es an, sagt, was
  fehlt und was die Person tun kann (z. B. Matrix entsperren), und schlägt nichts vor, was darauf aufbaut.
- **Geplante Aufgaben** mit Zeitplan (täglich, werktags, Wochentage, monatlich, Intervall, einmalig, Cron), gemeinsamer
  Warteschlange, langen Wiederholungsfristen und Push-Benachrichtigung über die HA-App. Ausdrücklich für Open-Weight-Modelle
  gebaut: Läufe dürfen verzögert starten und lange dauern.
- **Besonders aufwändige Aufgaben**: Normal hat ein Lauf 60 Modellaufrufe. Reicht das nicht, markiert man die Aufgabe als
  besonders aufwändig und gibt ihr damit bis zu 150. Erreicht eine Aufgabe ohne diese Markierung die 60,
  wird sie unter *Geplant* rot markiert („Limit erreicht“) und lässt sich dort mit einem Klick für 150 Modellaufrufe
  freigeben – wie ein Zugang, dessen Prüfung fehlgeschlagen ist.
- **Aufgaben teilen**: Eine Aufgabe gehört der Person, die sie anlegt. Sie lässt sich mit anderen Personen der
  HA-Instanz teilen – je Person einstellbar, ob sie die Aufgabe nur sieht, sie auch ändern und starten darf und ob sie
  bei jedem Lauf eine Nachricht aufs eigene Gerät bekommt. Geteilte Aufgaben stehen bei allen unter *Geplant* mit dem
  Namen der Besitzerperson; löschen und weitergeben kann sie nur die Besitzerperson, Läufe laufen immer auf deren
  Schlüssel, Kontingent und Freigaben. Deshalb ändern Bearbeitende nie Freigaben, Werkzeuge, Werkbank, Modell oder
  Projekt, und ein geänderter Auftrag läuft erst, wenn die Besitzerperson ihn bestätigt (Karte auf der Startseite, Push).
- **Passendes Modell, auch unter Last**: LLMitMir lädt die Modellliste alle drei Minuten neu – bei SAIA mit Auslastung
  (`demand`) und Veröffentlichungsdatum, der Abruf zählt nicht zum Limit. „Standard“ wählt für Chat, Code/Aufgaben und
  Bildlesen das am besten geeignete Modell, das gerade nicht überlastet ist; neu erscheinende Modelle werden automatisch
  freigegeben und anhand ihrer Vorgänger eingeschätzt (`models.py`), zurückgezogene ersetzt. Das Modellmenü ist schmal und
  scrollt nur, wenn der Platz nicht reicht. Oben stehen die **vier meistgenutzten Modelle** der Person (`modeluse.py`: ein
  Chat- oder Code-Lauf zählt einmal je Modell, Halbwertszeit 14 Tage über 42 Tage; geplante Aufgaben und Teilaufgaben zählen
  nicht; nur Modelle, die sie gerade wählen kann; ohne Nutzung aktives Modell, Standard und Empfehlung). Darunter je
  Modellgruppe des Admins eine Zeile mit ›: Überfahren (Tippen, Pfeil rechts) öffnet rechts daneben, ohne Platz links, ein
  Untermenü mit ihren Modellen und Angaben (leere Gruppen fallen weg, Modelle ohne Gruppe stehen unter „Weitere“; der Haken
  zeigt, wo das aktive Modell steht). Eingerückte Linien trennen die Abschnitte. Die Auslastung steht als Punkt an jedem
  Modell (Erklärung als Tooltip), in Untermenüs mit externen Modellen steht „Extern: keine sensiblen Daten eingeben“, der
  Hinweistext des Admins steht darüber; das Monatsbudget zeigt das Verbrauchsmenü. „Schnell antworten“ erklärt sich als Tooltip.
  **Effort** (`effort.py`): Direkt unter den meistgenutzten Modellen steht „Effort“ mit Untermenü (Standard des Modells,
  niedrig, mittel, hoch), nur wenn das gewählte Modell ihn kennt – Claude ab 4.6 (`output_config.effort`, nicht Haiku 4.5)
  sowie GPT-OSS, GPT-5 und o1/o3/o4 beim Hauptanbieter (`reasoning_effort`; SAIA leitet GPT-5 und o3 an OpenAI weiter, die GWDG dokumentiert ihn für SAIA nicht, lehnt der Server ihn ab,
  lernt `params.py` das je Modell und der Eintrag verschwindet). Qwen3 und andere kennen nur Denken an/aus („Schnell
  antworten“). Die Wahl gilt je Chat; sonst gilt der Standard des Admins im Modell-Popup, bei Claude sonst wie bisher Chat
  mittel, Code und Aufgaben hoch (`EFFORT_*` in `const.py`); bei den OpenAI-Modellen ohne Wahl schickt LLMitMir nichts. Vor dem Senden an ein stark ausgelastetes Modell und wenn ein Modell 20 s lang nichts liefert,
  schlägt der Chat ein freies, ähnlich gutes vor – der Wechsel geht mitten im Lauf und macht beim aktuellen Schritt
  weiter. Geplante Aufgaben mit Standardmodell wechseln nach drei Minuten ohne Antwort selbst. „Stopp“ greift auch,
  während ein Modell hängt.
- **Kontextgröße je Modell**: SAIA nennt in der Modellliste keine Kontextgröße. LLMitMir rechnet deshalb mit den
  Angaben aus der GWDG-Modellliste (`KNOWN_CONTEXT` in `const.py`, unbekannte Modelle 128.000 Tokens) oder mit dem Wert,
  den der Admin unter *Admin → Modelle* einträgt, und hält den Verlauf je nach Größe bei 75–90 % davon: frei bleiben 15 % für Antwort und Werkzeugergebnis,
  mindestens 2.048 und höchstens 16.384 Tokens (`modelswitch.budget_share`). Lehnt der Server eine Anfrage
  als zu lang ab, liest LLMitMir die echte Grenze aus der Fehlermeldung (vLLM, SGLang, OpenAI), merkt sie sich 30 Tage
  (auch unter einem Admin-Wert), kürzt und fragt bis zu dreimal je Lauf neu (`ctxlimit.py`). Nennt der Server keine Zahl,
  kürzt LLMitMir bei jedem Versuch stärker.
- **Modell mitten im Chat wechseln** (Expertenansicht): Das neue Modell bekommt den ganzen bisherigen Verlauf. Vor dem
  Wechsel prüft das Panel (`chat/switch_check`): Bei viel Verlauf (ab 20.000 Tokens) oder einem kostenpflichtigen Modell
  kommt ein Hinweis mit der Token-Zahl und den Kosten je Modellaufruf, bei kostenlosen Modellen abschaltbar
  („Nicht mehr nachfragen“, je Person). Ebenso, wenn das neue Modell keine Bilder sieht oder keine Werkzeuge kann.
  Passt der Verlauf nicht in den Kontext des neuen Modells, schlägt das Popup bis zu drei passende Modelle vor oder
  fasst auf Wunsch zusammen: Das **Ausgangsmodell** fasst die älteren Nachrichten zusammen, die letzte Runde bleibt
  wörtlich, im Chat bleibt alles sichtbar (aufklappbare Zeile „Verlauf für … zusammengefasst“). Die Zusammenfassung gilt
  nur, solange der ganze Verlauf nicht passt – zurück auf ein großes Modell heißt wieder voller Verlauf. Sie entsteht aus
  der Sicht des strengeren Modells: Ist eines der beiden extern, fehlt, was externe Modelle nicht sehen dürfen
  (`modelswitch.py`, ADR 0010). Automatische Wechsel (Überlast, einfache Ansicht) nehmen lieber ein Modell, das den
  Verlauf fasst; sonst fasst LLMitMir ebenso zusammen. Wächst ein Chat ohne Wechsel, wird wie bisher gekürzt. Die
  Kontextanzeige rechnet sofort mit der Größe des gewählten Modells. Teilaufgaben haben eigenes Modell und eigenen
  Verlauf: Sie fassen nur ihren Verlauf zusammen, ihr Auftrag bleibt wörtlich. Im Hauptchat bleiben Meldungen von
  Teilaufgaben direkt vor der letzten Nachricht der Person wörtlich (etwa eine Rückfrage, auf die sie antwortet).
- **Abgelehnte Parameter je Modell**: Lehnt ein Modell einen Parameter ab (etwa `temperature` bei GPT-Modellen mit
  Denkphase, HTTP 400 „Unsupported value“), liest LLMitMir aus der Fehlermeldung, welcher gemeint ist, fragt sofort ohne
  ihn noch einmal und lässt ihn für dieses Modell 30 Tage weg (`params.py`; `max_tokens` zieht zu
  `max_completion_tokens` um). Nachrichten, Werkzeuge und Modell fasst LLMitMir dabei nie an. Kommt eine Ablehnung
  mitten im Stream statt als HTTP-Status, endet der Lauf gleich, statt minutenlang neu zu versuchen.
- **Fehler enden sauber**: Scheitert eine Anfrage endgültig, steht die Meldung sofort im Chat („Das hat nicht
  geklappt.“), der Lauf ist beendet und die nächste Nachricht wird ganz normal beantwortet. Das gilt auch, wenn ein
  Modell nur nachdenkt und keine Antwort schreibt (eigene Meldung, wenn sein Token-Limit dabei voll war), wenn es nach
  den ersten Tokens 5 Minuten nichts mehr sendet (`STALL_AFTER`) und wenn die Verbindung mitten in der Antwort abreißt
  (kein stiller Neuversuch, der alles doppelt zeigen würde).
- **Dashboards**: farbige Übersichten aus Kacheln auf einem Raster wie ein Handy-Startbildschirm (12 Spalten, auf dem
  Tablet 6, auf dem Handy 4 – das rechnet die Oberfläche selbst um). Kacheltypen: Kennzahl mit Verlauf, Diagramm (Linie,
  Fläche, Balken, Donut), Warnungen, Tabelle, Liste mit Status, Fortschritt, 5×5-Risikomatrix, Messuhr, 3D-Szene aus
  Grundkörpern und Notiz – alles selbst gezeichnet (SVG und WebGL), ohne Diagramm-Bibliothek. Eine Kachel wird einmal
  angelegt und lässt sich auf beliebig vielen Dashboards wiederverwenden; Farbwelten je Dashboard, Ziehen, Größe
  ändern, Tastaturbedienung und lange Drücken auf dem Handy im Bearbeitenmodus.
  - **Daten aus Home Assistant, ohne Modell**: Zustand, Verlauf, Langzeitstatistik, Kalender und To-do-Listen kommen live
    im Browser der anschauenden Person an – keine KI-Aufrufe, keine Kosten. Regeln setzen den Status („unter 20 % →
    Warnung“), Muster wie `sensor.*_battery` sammeln Entitäten ein. HA-Admins können zusätzlich Jinja-Vorlagen nutzen.
  - **Daten von einem geplanten Lauf**: Was Home Assistant nicht weiß (etwa Aufgaben aus Mails), holt eine Kachel-Aufgabe.
    Ihre Beschreibung ist der Auftrag; Datenformat, letzter Stand und „am Ende `dashboard_update`“ fügt LLMitMir selbst
    hinzu. Kachel-Läufe haben eine eigene Warteschlange (normale Aufgaben warten nie auf sie), ein Tagesbudget je Person
    (Admin, Standard 96), höchstens einen Lauf alle 15 Minuten, 30 Modellaufrufe, kein Nachholen nach einem Neustart und
    pausieren, solange die Kachel nirgends liegt. „Nur bei Änderung“ überspringt Läufe, wenn sich gewählte Entitäten
    nicht geändert haben. Ein Lauf ohne gültige Daten gilt als Fehler; Verlauf und Delta führt der Server, alte Läufe
    werden aufgeräumt (die letzten 10 bleiben). Unter *Geplant* erscheinen sie nur mit dem Schalter „Kachel-Aufgaben“.
  - **Tabellen**: Spalten mit Text, Datum, Zahl (rechtsbündig) oder Chip, sortierbar per Klick auf die Kopfzeile. Je
    Spalte lassen sich Zellen **fett** setzen (`strong`) und **einfärben** (`color`, `#rrggbb`). Eine optionale
    **Fußzeile** (`footer`) zeigt eine Summenzeile: abgesetzt wie die Kopfzeile, fett, mit oberer Trennlinie, und beim
    Scrollen langer Tabellen unten stehen bleibend. Fett und Farbe gelten dort genauso; die Fußzeile wird nicht
    mitsortiert.
  - **Teilen**: Dashboards und Kacheln je Person mit *ansehen*, *bearbeiten* oder *bearbeiten und weiter teilen*, oder
    für alle (auch künftige Personen). Weitergegeben wird nie mehr, als man selbst darf; wer ein Recht verliert, nimmt
    alles mit, was er weitergegeben hat. Auf einem geteilten Dashboard sieht jede Person nur die Kacheln, die für sie
    freigegeben sind. Modell-Kacheln laufen mit den Zugängen der Eigentümer*in – „für alle“ geht bei ihnen nur als
    *ansehen*, und ändert jemand anderes die Beschreibung, läuft die Kachel erst wieder, wenn die Eigentümer*in bestätigt.
- **Projekte**: Anweisungen, Dateien, Zugänge (dem Projekt zugeordnete Zugänge sind darin vorab erlaubt), Skills, Modelle und Freigaben als Kontext für Chats, Code-Sessions und Aufgaben.
  Die Projektseite zeigt links das Eingabefeld und die Chats des Projekts (angeheftete zuerst, dann die zuletzt benutzten), rechts drei
  Karten: *Anweisungen* (Vorschau, Bearbeiten im Dialog), *Dateien* (die zuletzt geänderten, Hochladen) und *Einstellungen* (nur, was vom
  Standard abweicht). Alles Weitere steht im Dialog *Projekt-Einstellungen* (Zahnrad) mit den Bereichen *Allgemein*, *Zugänge & Skills*,
  *Werkzeuge & Freigaben* und *Datenschutz*; Änderungen speichern sofort.
  In Chats und Code-Sessions eines Projekts sind die **Werkzeuge seiner Zugänge gleich eingeschaltet** (z. B. „Nextcloud / WebDAV / CalDAV“ für
  einen Nextcloud-Zugang, „HTTP-Anfragen“ für einen Token, „E-Mail“ und „Exchange (EWS)“ je nach Dienst, „Konnektoren (MCP)“ für einen
  MCP-Konnektor) – kein neuer Chat fragt dafür erneut. **„Immer erlauben“** für eine Werkzeuggruppe gilt in einem Projekt-Chat für das
  ganze Projekt (Teilaufgaben: nur für sich); die Projekt-Einstellungen zeigen diese Gruppen unter *Werkzeuge & Freigaben* und nehmen sie mit einem
  Klick zurück. Was das Projekt dort ausgeschaltet hat, bleibt aus; schreibende Aktionen fragen weiter wie eingestellt.
- **Auto-Modus** (Expertenansicht, ADR 0012): Unten neben dem Modell wählt man je Chat oder Code-Session *Fragen* oder *Auto*,
  wenn der Admin es der Person erlaubt hat (*Admin → Personen → Auto-Modus*, Standard: niemand; Erlauben fragt nach).
  Beim ersten Einschalten erklärt LLMitMir, was das heißt; *Einstellungen → Funktionen* startet neue Code-Sessions auf Wunsch
  gleich im Auto-Modus. Ein MCP-Werkzeug fragt im Auto-Modus nur dann nicht, wenn der Admin am Konnektor *Auto* anhakt.
  Im Auto-Modus fragt eine schreibende Aktion, die sonst eine Karte bekäme, nicht mehr – ein **Wächter** (Modell des
  Hauptanbieters, wie bei den Datenregeln) prüft, ob sie zum Auftrag passt. Er sieht nur die Nachrichten der Person und
  den geplanten Aufruf, nie Inhalte von Webseiten, Mails oder Dateien. **Immer gefragt** wird weiter bei allem, was
  als Nachricht an Menschen geht: Mails senden, Matrix- und andere Chatnachrichten (auch Benachrichtigungen über Home
  Assistant), Termine mit Einladungen oder Absagen. Ebenso Änderungen an Skills, Aufgaben, Zugängen, Dashboards und
  Kacheln, in der Werkbank Force-Push und Historie umschreiben (ein normales `git push` geht über den Wächter),
  MCP-Werkzeuge ohne Freigabe des Admins für Auto, neue Zugänge und fremde
  Server – und **alles, was etwas löscht oder überschreibt, das sich nicht zurückholen lässt**. Zurückholbar heißt:
  Papierkorb (Mail, Exchange, Nextcloud mit Papierkorb) oder Version (Nextcloud mit Versionen); was LLMitMir im selben
  Chat selbst in der Nextcloud angelegt hat, darf es ohne Frage wieder löschen. Die Werkbank-Sandbox gilt als
  unversioniert: Befehle, die löschen oder überschreiben könnten (`rm`, `mv`, `> datei`, `sed -i` …), fragen.
  **Harmlose Werkbank-Befehle** (`cd`, `ls`, Schleifen, `grep`, `pdftotext`, `tesseract` … – nur lesen, rechnen,
  umwandeln) laufen ohne Wächter und ohne Karte; Skripte, Netz und Platzhalter für Zugänge gehen über den Wächter.
  Zugänge fragen wie überall einmal je Art der Nutzung. Werkzeuggruppen, die im Chat nicht eingeschaltet sind, fragen
  im Auto-Modus nicht mehr („Werkzeuge nutzen?“ entfällt); Schreibendes prüft trotzdem der Wächter.
  Die Werkzeuge von LLMitMir Code richten sich nach der Umgebung: im GitLab-Ordner gilt jede Änderung als versioniert
  (sie wird ein Commit, Gelöschtes bleibt in der Historie), im Nextcloud-Ordner wie bei `dav_write` nach Versionen und
  Papierkorb (Verschieben überschreibt nie); ohne bekannte Umgebung fragen sie.
  Am Schritt steht ein kleines *Auto* mit der Begründung des Wächters; fragt Auto doch, sagt die Karte warum.
  **Notbremse:** Nach 3 Rückfragen in Folge oder 20 in einem Chat pausiert Auto, bis man es wieder wählt. Teilaufgaben
  folgen ihrem Hauptchat (auch im Hintergrund und auf zwei Ebenen); geplante Aufgaben und die einfache Ansicht kennen den Modus nicht. Im Zugriffsprotokoll steht
  „vom Auto-Modus erlaubt“ bzw. „Auto-Modus fragte nach“ und, ob das Ergebnis zurückholbar ist.
- **Lebensdauer**: Chats und Code-Sessions können sich nach einer Frist selbst löschen – je Projekt eine eigene Frist, für
  alles außerhalb eines Projekts eine Frist in den Einstellungen der Person. Standardmäßig ist das aus; wer es
  einschaltet, bekommt 30 Tage vorgeschlagen, jede andere Zahl (bis 3650) geht auch. Gezählt ab der letzten Benutzung,
  geprüft stündlich und beim Start; gelöscht werden Chat, Anhänge, Arbeitsbereich und Sandbox. Angeheftete Chats und
  die Läufe geplanter Aufgaben bleiben. Das automatisch angelegte Projekt „Gespräche“ bringt seine Frist (14 Tage) mit.
- **Skills** im Format von `SKILL.md` (Name, Beschreibung, Anleitung, Dateien) – das Modell lädt sie bei Bedarf. Mit
  **„Nur für interne Modelle“** sehen externe Modelle einen Skill gar nicht, und ein Chat, der ihn geladen hat, nimmt kein
  externes Modell mehr an (siehe „Chats mit internen Daten für externe Modelle sperren“).
- **Standard-Skills** (ADR-0022): Unter *Einstellungen → Plugins → Skills* ist ein Skill mit *Bei jedem Chat laden* in jedem
  neuen Chat und jeder neuen Code-Session schon geladen. Am Projekt gibt es zwei Abschnitte: *Verfügbar* (stehen im
  Skill-Verzeichnis des Modells oben, mit „für dieses Projekt“; mit *Nur diese Skills anbieten* sind es die einzigen) und
  *Bei jedem neuen Chat geladen*. Geladene Skills merkt sich der Chat (`skills_loaded`); ihr Text steht bei jeder Anfrage
  im Systemprompt unter „Geladene Skills“ – höchstens 5 Skills und 30 000 Zeichen, der Rest bleibt im Verzeichnis
  (`skillsauto.py`). Was der Lauf nicht nutzen darf (Projekt, „Nur für interne Modelle“, gesperrte oder ungeprüfte Skills,
  Verbindungen), fällt still heraus. Antwortet ein internes Modell mit einem Skill „Nur für interne Modelle“, nimmt der Chat
  danach kein externes Modell mehr an. Die Session Rail zeigt sie unter *Fest geladen* (entfernen mit ×), das Kontext-Popup
  zählt sie zum Teil „Skills“. Teilaufgaben erben sie nicht. Vor der ersten Nachricht zeigt das Eingabefeld sie als Chips
  (Herkunft im Tooltip); × wählt einen Standard-Skill nur für diesen Chat ab.
- **Slash-Befehle im Chat** (ADR-0022, `frontend/src/slash.ts`): Ein „/“ am Anfang des Eingabefelds öffnet eine Liste
  (Pfeile, Tab ergänzt, Enter führt aus, Esc schließt). `/skill <Name>` lädt einen Skill in diesen Chat (auf der Startseite
  für den neuen Chat; ein schon geladener wird entfernt), `/compact` fasst den älteren Verlauf zusammen, `/ordner` fügt in
  Code einen weiteren Ordner hinzu, `/modell <Name>` wechselt das Modell, `/neu` beginnt einen neuen Chat, `/usage` öffnet
  die Nutzung, `/hilfe` zeigt alle Befehle; angezeigt werden die Namen in der Sprache der Oberfläche (englisch `/model`, `/folder`, `/new`, `/help`), beide gehen immer. Befehle
  führt die Oberfläche aus, nichts geht ans Modell. Text, der zu keinem Befehl passt (etwa ein Pfad), wird normal gesendet.
- **Zentrale Skills** (*Admin → Zentrale Skills*): gelten für alle Personen, erscheinen in deren Oberfläche nicht (die
  Inhalte sind nicht geheim). *Immer aktiv* steht als „Verbindliche Vorgaben dieser Installation“ im Systemprompt jedes
  Laufs, vor persönlichen Hinweisen und Projekt-Anweisungen und mit Vorrang vor ihnen, vor eigenen Skills und vor Bitten im
  Chat (Stilrichtlinien, Gebote und Verbote). *Bei Bedarf* steht mit „(zentral)“ in der Skill-Liste des Modells und wird mit
  `skill_load` geladen. Eigene Skills mit dem Namen eines zentralen Skills lassen sich weder anlegen noch importieren.
  Die Übersicht zeigt die zentralen Skills als Kacheln; ein Klick öffnet einen Skill zum Bearbeiten.
- **Geplante Aufgaben vorschlagen:** Am zentralen Skill legt der Admin mit *Als geplante Aufgabe vorschlagen* einen
  Vorschlag an – Titel, Kurzbeschreibung, vorgeschlagener Auftrag, Hinweise für die Einrichtung (was erfragt und angepasst
  werden soll), Zeitplan und Benachrichtigung. Der Vorschlag steht bei allen Personen unter *Geplant → Vorschläge* (jede
  kann ihn für sich ausblenden). **Einrichten** öffnet einen geführten Chat: Das Modell lädt den Skill, erklärt die Aufgabe
  und fragt Schritt für Schritt nach Anpassungen, Zugängen, Freigaben, Zeitplan und Benachrichtigung; am Ende legt es die
  Aufgabe mit `task_save` (`zentraler_skill`) an, und die Person bestätigt die Änderungskarte. So eingerichtete Aufgaben
  tragen den zentralen Skill (Chip unter *Geplant*, Hinweis auf der Aufgabe), jeder Lauf lädt ihn zuerst. Die Person sieht
  den Skill dann unter *Skills → Zentrale Skills* – nur lesend, mit ihren Aufgaben dazu. Die Verknüpfung entsteht nur im
  Einrichtungs-Chat und nur zu einem Skill mit aktivem Vorschlag; zieht der Admin den Vorschlag zurück, laufen bestehende
  Aufgaben weiter; schaltet er den Skill aus oder löscht ihn, meldet der Lauf das im Bericht.
- **Rollen & Teams** (*Admin → Rollen & Teams*, Vorgabe: aus): Der Admin legt die Organisation als Baum an –
  Teams unter Gruppen (eine Ebene *Geschäftsführung* ist vorbereitet). Jede Einheit hat Mitglieder und eine oder mehrere
  **Leitungen**, je als *Leitung* oder *Stellvertretung* (gleichberechtigt; auch Doppelspitzen und fusionierte Gruppen).
  Jede Person hat höchstens eine Stammeinheit; weitere Zugehörigkeiten gehen über **freie Rollen**. Die festen Rollen
  *Teammitglied*, *Teamleitung*, *Gruppenleitung* ergeben sich aus dem Baum, freie Rollen füllt der Admin von Hand; Rollen
  lassen sich umbenennen und beschreiben, erben aber nichts voneinander. Berichtet wird an eine **Einheit**, nicht an eine
  Person: Alle ihre Leitungen lesen mit; hat sie keine Leitung, geht es eine Ebene höher. **Eine Leitungsrolle gibt keinen
  Zugriff** auf Chats, Projekte, Dateien, Aufgaben oder Kosten anderer. Jede Person sieht ihre Einheit, deren Leitungen
  und Mitglieder, wohin sie berichtet, ihre Rollen und alle Vorgaben für sie. Datenblatt: [ROLLEN.md](ROLLEN.md).
- **Rollenbasierte Skills:** Ein zentraler Skill gilt für alle oder nur für bestimmte Rollen. Die Person sieht ihn unter
  *Skills* mit dem Hinweis, für welche Rolle er gilt, und kann ihn weder ändern noch ausschalten oder überschreiben.
- **Pflichtaufgaben:** geplante Aufgaben, die der Admin Rollen vorgibt (Auftrag, Zeitplan, Modell, Werkzeuge,
  Schreibfreigaben, gebrauchte Zugangsarten). Sie stehen bei jeder Person der Rolle unter *Geplant*, laufen **als sie**
  (ihr Schlüssel, ihre Zugänge, ihre Rechte) und melden das Ergebnis nur ihr. Ändern, pausieren oder löschen kann sie nur
  der Admin; die Person ordnet nur ihre eigenen Zugänge zu – bis dahin wartet die Aufgabe auf Einrichtung. Eine Änderung
  des Admins gilt beim nächsten Lauf bei allen. Pflichtaufgaben laufen nur mit Modellen des Hauptanbieters, nie extern.
  Sie zählen auf das Tageskontingent der Person (eigens ausgewiesen); ist es aufgebraucht, laufen sie bis zu ihrem eigenen
  Tagesbudget weiter (Vorgabe 0 = kein Budget darüber hinaus).
- **Skill-Richtlinien** (*Admin → Skill-Richtlinien*): Prüfungen für alle eigenen Skills – Muster (regulärer Ausdruck),
  Höchstlänge, verbotene Server, Geheimnisse im Klartext oder ein Prüfauftrag in Worten an ein Modell des Hauptanbieters
  (nie extern; der Skill gilt dabei als zu prüfender Text). Je Richtlinie eine Aktion: **sperren** (kein Modell sieht den
  Skill, auch nicht in der Werkbank; die Person sieht den Grund in Liste und Skill und bekommt eine Karte auf der
  Startseite), **Person benachrichtigen** oder **nur protokollieren**. Vorlagen: Widerspruch zu zentralen Vorgaben,
  Geheimnisse, Effizienz, Länge. Geprüft wird beim Speichern (auch im Chat), beim Import, sofort nach jeder Änderung der
  Richtlinien oder zentralen Skills und nachts um 3:17 alles Fällige. Solange eine sperrende Modell-Prüfung aussteht oder
  scheitert, bleibt der Skill gesperrt. Befunde stehen im Monitoring (`skill_check`) und in einer Übersicht auf der
  Admin-Seite (Person, Skill, Befund – ohne den Text des Skills).
- **Zugänge** getrennt von Skills: Das Modell sieht **nie** ein Geheimnis; Werkzeuge setzen Passwörter und Tokens
  serverseitig ein (`zugang`-Parameter oder Platzhalter `{{cred:Name:feld}}`), Ergebnisse werden geschwärzt. Ein Zugang
  geht nur an **seine Server** (aus seinen Adressen plus der Liste *Erlaubte Server*); für jeden anderen Server fragt
  LLMitMir vorher, geplante Aufgaben lehnen ab. Weiterleitungen auf fremde Server bekommen keine Zugangsdaten.
  Alle erlaubten Server auf einen Blick, nach Zugang, mit Entfernen und Hinzufügen: *Einstellungen → Datenschutz & Freigaben → Erlaubte Server*.
- **Plugins** (Hauptmenü und *Einstellungen → Plugins*, wie in der Claude-Desktop-App): eine Seite mit den Reitern
  *Konnektoren*, *Skills* und *Zugänge*. Zugänge, die zu einer Konnektor-Verbindung gehören, stehen in der Liste ausgegraut
  unter „… von Konnektoren“; öffnen, ändern oder löschen lassen sie sich nur über den Reiter *Konnektoren* (Backend:
  `via_connector`, im Chat lehnen `credential_*` sie ab). **Skills und Verbindungen sind frei zugeordnet (n:n, ADR-0021):**
  Ein Skill kann an mehreren Konnektor-Verbindungen hängen, eine Verbindung mehrere Skills haben (z. B. ein Kontext-Skill und
  ein Schreib-Skill). Zugeordnete Skills sind normale Skills: Sie stehen in der Liste *Skills* (Chip mit dem Konnektor, bei
  mehreren „n Konnektoren“) und lassen sich dort und im Chat ändern. Zuordnen geht von der Verbindung aus (*Plugins →
  Konnektoren → Skill hinzufügen*: vorhandene Skills mit Mehrfachauswahl oder ein neuer Skill, der gleich zugeordnet ist;
  *Lösen* nimmt den Skill von der Verbindung, er bleibt unter *Skills*), vom Skill aus (Verbindungen unter „Zugänge, die
  dieser Skill nutzt“ anhaken) und im Chat (`skill_save` mit `zugaenge`). Das Modell sieht einen Skill mit Verbindungen nur,
  solange mindestens eine davon nutzbar ist; sonst steht an ihm „gesperrt“. *Trennen* einer Verbindung löscht nur den Zugang,
  ihre Skills bleiben (nur die Zuordnung fällt weg). Die alten Adressen `/skills`, `/credentials` und `/connectors` führen auf
  die passenden Reiter.
- **Menü ⋯ je Zugang** (Reiter *Zugänge*, beide Ansichten): ganz rechts in jeder Kachel drei Punkte (`lm-menu`) mit
  *Umbenennen* (direkt in der Kachel, Enter speichert, Escape bricht ab), *Duplizieren* und *Löschen*. Ein Klick auf die Kachel
  selbst öffnet wie bisher den ganzen Zugang. *Duplizieren* kopiert Typ, Adresse, Benutzer, Art, Dienste, erlaubte Server,
  Notiz, Ablaufdatum und die Freigabe für externe Modelle, aber **keine Passwörter und Tokens** und keine Verknüpfungen
  (Skills, Projekte, Aufgaben); der Name wird „X (Kopie)“, die Kopie öffnet sich zum Eintragen der Geheimnisse. Bei
  *Löschen* fragt LLMitMir nach und nennt, wenn der Zugang noch benutzt wird, die Skills, Projekte und Aufgaben, die den
  Verweis verlieren (nicht rückgängig zu machen). Die Kopie eines GitLab-Zugangs bleibt GitLab (ohne das „Gültig bis“ des alten Tokens, das die Prüfung des neuen liest). Zugänge von Konnektoren haben kein Menü. Server: `credential/rename`,
  `credential/duplicate` (`credentials.py`: `clean_name`, `copy_name`, `duplicate`), Liste der Nutzer: `credmenu.ts`.
- **Konnektoren** (Reiter *Konnektoren*, eingerichtet unter *Admin → Zugänge & Konnektoren*, dort als Kacheln – ein
  Klick öffnet den Konnektor zum Bearbeiten, *Reihenfolge ändern* sortiert sie per Ziehen oder Pfeilen; in dieser
  Reihenfolge sehen alle Personen sie): vom Admin vorbereitete Anbindungen nach dem Vorbild von Claude und Copilot.
  Der Admin legt Typ, feste Felder (z. B. die Adresse der Nextcloud), weitere erlaubte Server, bei GWDG/EWS die Dienste,
  die Anmeldeart, eine **Einrichtungsanleitung für den geführten Chat** und optional eine Anleitung für das Modell fest.
  Jede Person verbindet nur ihr eigenes Konto – **auch mehrfach** (z. B. GitLab mit je einem Token für verschiedene
  Projekte, beliebig viele Verbindungen je Konnektor); jede Verbindung ist ein eigener Zugang mit eigenem Namen.
  Ab fünf Verbindungen zeigt die Karte die ersten drei und *Alle N anzeigen* (Warnungen und offene Formulare bleiben
  sichtbar, der Browser merkt sich den Zustand); unter *Zugänge* stehen Konnektor-Zugänge je Konnektor als Gruppe
  (`conngroups.ts`, `conngroupview.ts`).
  - **Felder je Konnektor:** Jedes Feld des Typs hat im Admin-Editor eine Kachel mit Schalter. *Fester Wert* gilt für
    alle, *leer* trägt jede Person selbst ein, *ausgeschaltet* heißt „wird nicht gebraucht“: Die Person sieht das Feld
    nicht, ein vorhandener Wert fliegt aus ihrem Zugang, und die automatische Prüfung verlangt es nicht (fehlt ihr dadurch
    ein nötiges Feld, etwa die Adresse beim Bearer-Token, prüft sie nicht, statt „Feld fehlt“ zu melden). Mindestens ein
    Feld bleibt an; der Nextcloud Login Flow braucht Benutzername und Passwort, ein MCP-Server sein geheimes Feld.
  - **Typ Sonstiges:** Der Admin legt die Felder selbst an – Feldname (Buchstaben, Ziffern, `_`; das Modell nutzt ihn als
    `{{cred:Zugang:feldname}}`), Beschriftung für die Personen, *geheim* ja/nein und optional einen festen Wert (nicht bei
    geheimen Feldern). Ohne mindestens ein Feld lässt sich der Konnektor nicht speichern. Ältere Konnektoren dieses Typs
    übernehmen ihre festen Felder als Felder. Heißt ein Feld `url`, ist sein Server automatisch erlaubt; sonst gehören die
    Server unter *Weitere erlaubte Server*. Eine automatische Prüfung gibt es für diesen Typ nicht.
  - **Geführte Einrichtung:** „Konnektor einrichten“ öffnet einen eigenen Chat. Das Modell folgt der Einrichtungsanleitung
    des Admins, stellt immer nur eine Frage und hilft bei Problemen. Sobald die Anmeldedaten bereit sind, zeigt es mit
    `konnektor_verbinden` ein **Formular im Chat**: Passwort oder Token gehen direkt an LLMitMir, das Modell sieht sie nie.
    LLMitMir prüft die Verbindung sofort; schlägt das fehl, bleibt das Formular offen. Danach folgt der zweite Schritt
    **„Wofür darf der Zugang verwendet werden?“**: bei GWDG/EWS je Dienst „nur lesen“ oder „lesen und schreiben“, bei
    anderen Typen „nur lesen“ (empfohlen) oder „lesen und schreiben“, dazu die Freigabe für externe Modelle und ein
    Ablaufdatum. Anschließend fragt das Modell, ob ein **Skill** hinterlegt werden soll, und legt ihn mit
    `konnektor_skill` an (mit Bestätigung) – er wird dieser Verbindung zugeordnet; mit `name` entstehen weitere Skills, ein
    vorhandener lässt sich mit `skill_save` zuordnen. Dasselbe Formular gibt es auf der Seite
    ohne Chat („Ohne Chat“) und für bestehende Verbindungen („Anmeldedaten“, „Rechte“, „Im Chat ändern“).
  - Bei Nextcloud geht die Anmeldung per **Login Flow v2**: Die Person meldet sich im Browser bei der Nextcloud an und
    erlaubt den Zugriff, LLMitMir bekommt ein eigenes App-Passwort in ihrem Nutzerkontext (das eigentliche Passwort sieht es
    nie; die Anmeldeseite muss auf der Nextcloud selbst liegen).
  - Daraus entsteht ein Zugang der Art „eigener Zugang“ mit Verweis auf den Konnektor; die festen Felder setzt LLMitMir bei
    jedem Speichern und nach jeder Änderung des Admins neu. Trennen löscht Zugang und Skill der Verbindung. Ist ein
    Konnektor ausgeschaltet oder gelöscht, sind seine Zugänge und deren Skills gesperrt. Die Anleitung für das Modell steht
    im Systemprompt, sobald der Zugang im Lauf sichtbar ist. Mit dem Schalter *Eigene Zugänge ohne Konnektor erlauben*
    (Vorgabe an) kann der Admin freie Zugänge abschalten – vorhandene bleiben nutzbar, neue gehen nur noch über
    Konnektoren. Freigabe je Agent gilt für Konnektor-Zugänge genauso.
  - **Im Chat sichtbar:** Läuft ein Werkzeugaufruf (z. B. `http_request`) über den Zugang eines Konnektors, trägt der
    Schritt im Chat ein Kennzeichen mit dem Namen des Konnektors (bei mehreren Verbindungen auch den der Verbindung) –
    ebenso die Frage nach der Freigabe des Zugangs.
- **„Nur lesen“ für alle Zugänge:** Zugänge ohne Dienste (Nextcloud, Token, API-Key, Basic Auth …) lassen sich auf „nur
  lesen“ stellen (beim Verbinden eines Konnektors oder auf der Seite des Zugangs). Schreibende Werkzeugaufrufe mit ihnen
  (z. B. `http_request` mit POST, `dav_write`, schreibende MCP-Werkzeuge) und Werkbank-Befehle mit ihren Platzhaltern
  lehnt LLMitMir ab. Exchange-Zugänge regeln das wie bisher je Dienst.
- **MCP-Server als Konnektor** (*Admin → Konnektoren*, Typ Bearer-Token, API-Key oder Basic Auth, Haken „MCP-Server“):
  Die feste Adresse ist der MCP-Endpunkt (Streamable HTTP, nur https). Der Admin ruft die Werkzeuge einmal ab (mit
  seinem Token, nur für den Abruf) und gibt sie einzeln frei, je Werkzeug „schreibt“ ja/nein (Vorschlag aus
  `readOnlyHint`). Die Liste ist **eingefroren**: Beschreibungen und Parameter stammen aus der Freigabe, nicht vom Server –
  neue oder veränderte Werkzeuge gelten erst nach erneutem Abrufen und Freigeben (Schutz vor eingeschleusten Texten).
  Jede Person verbindet den Konnektor mit ihrem eigenen Token. Die Werkzeuge heißen `mcp_<Konnektor>_<Werkzeug>`, stehen
  in der Werkzeuggruppe „Konnektoren (MCP)“ (im Chat und in Code nach Rückfrage einschalten, in einem Projekt mit dem
  Zugang des Konnektors gleich eingeschaltet, in Aufgaben über deren Werkzeuge) und laufen durch Freigabe je Agent (der Zugang des Konnektors), Schreib-Freigaben, Datenregeln und
  Zugriffsprotokoll; an den Server gehen nur Argumente aus dem eingefrorenen Schema. Anmeldung per OAuth folgt später.
- **Datenregeln je Konnektor** (*Admin → Konnektoren → Datenregeln*): Regel = Geltungsbereich (Pfad oder Ordner mit `*`
  und `**`, z. B. `/Gruppen/Finanzen/**`; leer = ganzer Konnektor; Pfade werden vor dem Vergleich vereinheitlicht – dekodiert, ohne `.`/`..`, mit und ohne WebDAV-Präfix wie `files/<Name>/` – und lässt sich ein Pfad nicht sicher bestimmen, gilt die Regel) + **Anweisung in Worten** + für welche Modelle (nur
  externe oder alle). Beispiel: „Nur Dateien mit Tag public oder internal dürfen an externe Modelle, nie restricted;
  ungelabelte Dateien sind für alle Modelle gesperrt.“ Bevor ein Werkzeug Inhalte aus dem Bereich abruft, entscheidet ein
  **Wächter** – ein Modell des Hauptanbieters, nie extern – anhand der **Metadaten** (bei Nextcloud per PROPFIND: Tags,
  Systemtags, Typ, Größe, Besitzer; sonst Pfad und Ordner), nie anhand der Inhalte. Gesperrt heißt: Das Werkzeug läuft gar
  nicht, das Modell bekommt nur den Grund; scheitert die Prüfung, ist ebenfalls gesperrt. Entscheidungen gelten im Lauf
  weiter (Zwischenspeicher) und stehen im Monitoring (`data_rule`). Gilt eine Regel nur für externe Modelle und läuft ein
  Modell des Hauptanbieters, prüft der Wächter nicht – das Ergebnis wird markiert und beim Wechsel auf ein externes Modell
  aus dem Verlauf entfernt, und der Chat nimmt danach kein externes Modell mehr an (siehe „Chats mit internen Daten“); Dateien, die ein Abruf im Arbeitsbereich ablegt (`speichern_als`), prüft er dagegen immer wie
  für ein externes Modell. Werkbank-Befehle und freie HTTP-Anfragen mit Zugängen eines Konnektors mit Datenregeln sind
  gesperrt. Ordnerlisten (`dav_list`, `mail_folders`) gelten als Metadaten und werden nicht geprüft. Das Modell kennt die
  Regeln aus der Anleitung des Konnektors (Labels setzt es nie selbst), verlassen wird sich darauf nicht.
- **Datenklasse** (`datenklasse.py`): öffentlich, intern oder vertraulich+, dazu das Merkmal „personenbezogen“. Der
  Admin setzt sie am Konnektor (*Admin → Konnektoren*); dessen Zugänge erben sie, die Personen können sie dort nicht
  ändern. Eigene Zugänge und Projekte bekommen sie in ihrem Formular; ein neues Projekt beginnt mit „intern“, seine
  geplanten Aufgaben erben die Klasse. Ohne Angabe gilt „intern“. Die Klasse ist die Grundlage für spätere
  Regeln der Gruppen-Policy; sie sperrt selbst noch nichts.
- **Quellen ohne eigene Datenklasse** (`quellenklasse.py`, nur bei aktiver Gruppen-Policy): Es zählt, woher die Daten kommen.
  Seiten und HTTP-Adressen im eigenen Netz, Home Assistant und Kacheln ohne Projekt gelten als „intern“, Kacheln mit Projekt
  haben dessen Klasse. Websuche, öffentliche Seiten und Werkbank heben nichts an. Den Grund nennt ein
  Klick auf die Datenklasse im Chatkopf.
  Fragt jemand „Welche Projekte habe ich?“, bleibt der Chat, wie er ist: Interne Einträge stehen in der Liste nur mit Namen,
  vertrauliche nur als Anzahl. Einzelheiten eines Eintrags bringen dessen Klasse mit.
  Ein Admin kann die drei internen Quellen unter *Admin → Gruppen-Policy* für alle lockern. **Bekannte Lücke:** Ein Befehl in der
  Werkbank kann selbst etwas aus dem eigenen Netz holen, ohne dass der Chat intern wird
  ([ADR-0032](adr/0032-datenklasse-eingebauter-quellen.md)).
- **Datenklasse lockern** (`klassenantrag.py`, nur bei aktiver Gruppen-Policy): Strenger stellt jede Person selbst, eine
  niedrigere Klasse legt nur ein Admin fest. Die Person wählt sie am Projekt oder eigenen Zugang aus, begründet kurz und
  sieht dort den Stand des Antrags. Der Admin entscheidet unter *Admin → Gruppen-Policy* und sieht dabei keine Inhalte.
  Kopie, Import und ein neuer Server am Zugang beginnen wieder mindestens bei „intern“. Ein Chat behält die Klasse, die
  er in einem Projekt hatte, auch nach Verschieben, Löschen des Projekts oder einer Genehmigung.
- **Rechte-Rollen** (`rechte.py`, Admin-Oberfläche folgt): Nutzung, Erweitert, Freigabe, Admin, Datenschutz/Audit – je
  Person, Einheit oder als Standard. Sie wirken nur bei eingeschalteter Gruppen-Policy: Ohne „Erweitert“ sind dann
  Code-Sessions, geplante Aufgaben und die Werkbank gesperrt (mit Hinweis). Die Rolle Datenschutz/Audit kann sich
  niemand selbst geben; jede Änderung steht im Zugriffsprotokoll.
- **Freigabe je Agent**: Ein Zugang ist in einem Chat oder einer Code-Session erst nutzbar, wenn die Person ihn freigibt. Beim
  ersten Gebrauch erscheint eine Karte „Zugang „X“ verwenden?“ (auch als Push und im Sprachgespräch): **Einmal
  erlauben** (nur dieser Aufruf), **Für diesen Chat/diese Code-Session erlauben** (gilt für alle weiteren Läufe darin) oder
  **Nicht erlauben** (der Lauf macht ohne den Zugang weiter und fragt in diesem Lauf nicht wieder). Teilaufgaben nutzen
  die Freigaben ihres Hauptchats, eine Freigabe aus einer Teilaufgabe gilt für den Hauptchat. **Vorab erlaubt** sind die
  Zugänge, die einem Projekt zugeordnet sind – für alle Chats, Code-Sessions und Aufgaben darin. **Geplante Aufgaben und
  Kacheln** fragen nie: Sie nutzen nur die Zugänge, die in der Aufgabe bzw. Kachel (Abschnitt „Zugänge“) oder in ihrem
  Projekt erlaubt sind, und nennen jeden abgelehnten im Bericht. Beim Update auf diese Version bekamen vorhandene
  Aufgaben alle damals vorhandenen Zugänge (markiert zur Durchsicht). Jede Entscheidung steht im Zugriffsprotokoll.
- **Art des Zugangs** (Pflicht beim Anlegen, im Formular und wenn das Modell einen Zugang vorschlägt): *eigener
  LLMitMir-Zugang in meinem Nutzerkontext* (empfohlen – App-Passwort oder eigener Token mit minimalen Rechten, Tipps je
  Typ im Formular), *meine persönlichen Zugangsdaten* (abgeraten) oder *zentraler Systemzugang* (nur im Notfall und nur,
  wenn der Admin es unter *Admin → Zugänge* erlaubt; ohne Erlaubnis sind zentrale Zugänge gesperrt – kein Modell sieht
  oder nutzt sie). Zugänge ohne Art (von früher oder aus dem Import) zeigt die Liste mit „Art fehlt“. Der Admin sieht je
  Person, wie viele Zugänge welcher Art es gibt.
- **Exchange über EWS** (Typ „Exchange (EWS)“ und GWDG-Exchange): Kalender und Kontakte laufen über Exchange Web
  Services statt über CalDAV. Der Server beantwortet die Zeitraumabfrage selbst (`FindItem` mit `CalendarView`), es
  kommt also kein Archiv mit; jeder Eintrag hat eine stabile ItemId samt `ChangeKey`, und Ändern wie Löschen
  adressieren genau diesen Eintrag – unabhängig von Dateinamen oder href. Werkzeuge: `ews_events` (Zeitraum),
  `ews_save` (anlegen, ändern, löschen, optional Einladungen an Teilnehmer), `ews_contacts` (Adressbuch). `caldav_events`
  bleibt für Nextcloud und leitet bei einem Exchange-Zugang an `ews_events` weiter, damit bestehende Skills gültig
  bleiben. Beim Typ „Exchange (EWS)“ trägt die Person EWS-Adresse (`…/EWS/Exchange.asmx`), Benutzername und Passwort
  selbst ein; beim GWDG-Exchange genügen E-Mail-Adresse und Passwort, den Endpunkt setzt LLMitMir
  (`https://email.gwdg.de/EWS/Exchange.asmx`).
- **NTLM-Anmeldung:** Der GWDG-Exchange bietet kein Basic Auth an – auf eine einfache Anmeldung antwortet er mit
  `401` und nur `WWW-Authenticate: Negotiate, NTLM`. LLMitMir meldet sich deshalb mit NTLMv2 an (`ntlm.py`, ohne
  Fremdbibliothek, MD4 nach RFC 1320 selbst mitgebracht): erst Basic, und wenn der Server nur NTLM anbietet, derselbe
  Aufruf mit NTLMv2. Die Zugangsdaten sind die, die die GWDG dokumentiert: **Benutzername `gwdg\userid`** – also die
  Benutzerkennung (z. B. `emuste1`, nicht die Adresse `erika.mustermann@gwdg.de`) mit der Domäne `gwdg` – und das
  Passwort. Die Kennung steht im GWDG-Zugang im eigenen Feld „Benutzerkennung“; fehlt sie, gilt der Teil der Adresse
  vor dem @. Gesendete Nachrichten tragen weiter die E-Mail-Adresse als Absender. Genau diese Form probiert LLMitMir
  zuerst; weitere
  Schreibweisen (volle Adresse, ohne Domäne) folgen nur, wenn der Server die erste ablehnt. Jeder Versuch bekommt
  einen **eigenen** Handschlag – eine Challenge ist nach einem 401 verbraucht, ein zweiter Type 3 darauf scheitert
  zwangsläufig. Bietet der Server `NEGOTIATE_VERSION` an, enthält die dritte Nachricht wie bei Windows ein
  Versionsfeld. Bleibt es beim 401, nennt die Fehlermeldung alle probierten Schreibweisen – dann stimmen Kennwort
  oder Benutzername nicht.
  Für Postfach und Kontakte gilt `BaseShape=Default` (bei `IdOnly` kennt Exchange `IsRead`, `From` und die
  Empfängerlisten nicht und antwortet mit HTTP 500). Ein reines Datum ist immer der lokale Kalendertag – auch bei
  ganztägigen Terminen, deren Ende genau einen Tag nach dem Start liegt. Den `ChangeKey` zum Ändern und Löschen holt
  LLMitMir selbst.
- **Kurze Kennungen statt langer Exchange-IDs** (`ewsids.py`): Eine EWS-ItemId ist rund 150 Zeichen Base64. Kleinere
  Modelle schreiben sie nicht zuverlässig ab – sie lassen den sich wiederholenden Mittelteil weg, und Exchange
  antwortet mit „Id is malformed“. Deshalb sieht das Modell bei `mail_list`, `mail_read`, `mail_folders`,
  `ews_events` und `ews_contacts` nur kurze Kennungen (`uid`, `ordner_id`, `item_id`, z. B. `m4k2q7xa`; erster
  Buchstabe: **m**ail, **o**rdner, **t**ermin, **k**ontakt). Sie entstehen aus einem Hash von ID und Konto, sind also
  stabil; die Zuordnung zur echten ID liegt nur im Arbeitsspeicher (ADR-0019) und entsteht nach einem Neustart beim
  nächsten Auflisten neu. Eingaben dürfen die kurze Kennung oder die volle ID sein. Eine unbekannte Kennung oder eine
  volle ID, deren Längenangaben nicht zum Inhalt passen, geht nicht an Exchange; das Modell bekommt „Kennung …
  unbekannt – mail_list erneut aufrufen …“. Eine Antwort über das Popup „Nachricht schreiben“ geht auch dann raus,
  nur ohne Bezug auf die Ursprungsnachricht. IMAP bleibt bei seinen UIDs (Zahlen).
- **Postfach über EWS:** Bei einem Exchange-Zugang laufen auch die `mail_*`-Werkzeuge über EWS – so beschreibt die
  GWDG den Zugang für Exchange-Konten (Apple Mail, „manuell konfigurieren“); IMAP nennt sie nur als eingeschränkte
  Alternative. Ordner, Nachrichten, Senden, Zustände und Verschieben sind dieselben Werkzeuge wie bei IMAP; der
  MIME-Inhalt kommt als base64 und geht durch denselben Parser, Text und Anhänge verhalten sich also gleich. Gesendet
  wird eine MIME-Datei mit CRLF-Zeilenenden (Exchange liest nackte LF falsch). Anhänge in signierten oder verschachtelten
  Nachrichten werden gefunden, angehängte Nachrichten als `.eml` gespeichert. Gmail,
  Posteo und Co. bleiben bei IMAP/SMTP.
- **Ordner über den ganzen Baum:** `mail_folders` listet jeden Ordner mit vollem Pfad, Trennzeichen, Ordner-ID und
  Zählern – bei IMAP über `LIST "" "*"`, bei Exchange aus der `ParentFolderId`-Kette. Optional `baum: true` für eine
  eingerückte Ansicht, `tiefe` begrenzt die Ausgabe. `mail_list`, `mail_read` und `mail_change` lösen den Ordnernamen
  über den ganzen Baum auf: Ordner-ID, voller Pfad oder ein eindeutiges letztes Segment, unabhängig von der
  Schreibweise der Trennzeichen („Microsoft 365 > MPG“ = „Microsoft 365/MPG“). Gibt es denselben Namen zweimal (etwa
  „MPG“ oben und unter „Microsoft 365“), wird **nicht** stillschweigend geraten: Die Meldung nennt beide Pfade und
  verlangt Pfad oder ID. Ist nichts zu finden, schlägt sie die nächsten ähnlichen Pfade vor. Mit `alle_ordner: true`
  durchsucht `mail_list` den ganzen Baum und gibt zu jedem Treffer den Ordnerpfad aus – das greift auch, wenn eine
  Mail inzwischen woanders einsortiert ist.
- **GWDG-Exchange als eigener Zugangstyp** (unten in der Typ-Liste): E-Mail-Adresse, Benutzerkennung und Passwort eintragen (ohne @
  wird `@gwdg.de` ergänzt) und anhaken, wofür der Zugang gilt – **E-Mail-Postfach, Kalender und/oder Kontakte**.
  Postfach, Kalender und Kontakte laufen über EWS. Geprüft wird jeder angehakte Dienst einzeln (EWS-`GetFolder` auf
  Posteingang, Kalender bzw. Kontakte).
  **Je Dienst „nur lesen“ (Standard) oder „lesen und schreiben“**, durchgesetzt vor jeder Anfrage: Bei „nur lesen“
  brechen `mail_send` und `mail_change` ab, bevor eine SOAP-Anfrage rausgeht, `mail_read` markiert nichts als gelesen,
  und `ews_save` lehnt Anlegen, Ändern und Löschen ab. (Bei einem IMAP-Zugang öffnet `mailbox.Mailbox` Ordner nur mit
  EXAMINE und holt Nachrichten mit BODY.PEEK.) Damit sich das nicht umgehen lässt, gibt
  LLMitMir das Passwort eines Exchange-Zugangs nie heraus: kein Platzhalter {{cred:…:password}} (Werkbank, HTTP, DAV) und kein
  `http_request` mit diesem Zugang.
  Ältere WebDAV-Zugänge mit DavMail-URL behandelt LLMitMir weiter als GWDG-Kalender (DavMail, `dav_request`).
- **Matrix (Element) mit dem eigenen Konto** (ADR-0014), auch in **verschlüsselten Räumen**:
  - **Nur über einen Konnektor des Admins** (Typ Matrix, feste https-Adresse des Servers; optional nur für bestimmte
    Personen). Ein freier Zugang dieses Typs lässt sich nicht im Formular anlegen.
  - **Anmeldung im Browser** über den Anmeldedienst des Servers (OAuth 2.0, Geräte-Code, wie bei Element): LLMitMir
    wird ein eigenes Gerät im Konto. Kein Passwort geht durch LLMitMir. Das Gerät lässt sich in der Kontoverwaltung des
    Servers jederzeit abmelden; Löschen des Zugangs meldet es auch ab.
  - **Sicherheitsschlüssel einmal**: Damit kreuzsigniert LLMitMir sein Gerät (Element schickt Schlüssel nur an
    bestätigte Geräte) und liest die alten Raumschlüssel aus der Schlüsselsicherung. Gespeichert wird er nicht. Statt des
    Schlüssels geht auch die Sicherheitsphrase.
  - **Entsperr-Kennwort**: Tokens und der Schlüssel des Schlüsselspeichers liegen nur verschlüsselt auf der Platte
    (scrypt, AES-256-GCM, `matrix_vault.py`); matrix-nio verschlüsselt sein Olm-Konto und die Raumschlüssel damit.
    **Nach jedem Neustart** von Home Assistant und mit „Sperren“ ist der Zugang gesperrt – dann liest und sendet
    LLMitMir nichts, auch geplante Aufgaben nicht. Wer nur die Dateien hat, kommt an keinen Schlüssel heran; wer den
    laufenden Server übernimmt, schon.
  - **Räume opt-in**: Am Anfang ist kein Raum freigegeben; die Person wählt Räume und Direktchats einzeln.
  - **Oberfläche** (*Plugins → Konnektoren*, einfache und Expertenansicht, `frontend/src/matrix.ts`): „Mit <Konnektor>
    anmelden“ → Code und Link → Sicherheitsschlüssel und Entsperr-Kennwort → Räume → Rechte (nur lesen empfohlen,
    externe Modelle). An jeder Verbindung: gesperrt/entsperrt, Entsperren mit dem Kennwort, Sperren, Räume ändern
    (speichert sofort, mit „Rückgängig“), „Jetzt prüfen“. Im Admin legt der Schalter „Wer darf verbinden?“ fest, wer den
    Konnektor sieht und nutzt (gilt für alle Konnektoren): *Nur diese Personen* (leer = niemand, Voreinstellung für neue)
    oder *Alle Personen* (fragt nach). Der Server prüft das auch bei bestehenden Verbindungen; ältere Konnektoren ohne
    Liste stehen auf *Alle Personen*. Menü ⋯ an der Verbindung: Umbenennen, „Weiteres Gerät
    verbinden“ und Trennen. Kopieren lässt sich ein Matrix-Zugang nie – Konto, Gerät und Tresor gehören zusammen.
  - Werkzeuge `matrix_rooms`, `matrix_read`, `matrix_search` (durchsucht je Raum die letzten Nachrichten, auch
    verschlüsselte), `matrix_members` (Mitglieder eines Raums mit Anzeigename, Matrix-ID und Rolle: Admin, Moderator,
    Mitglied aus den Power-Levels) und `matrix_send`* (Freigabe, bei „nur lesen“ gesperrt). Lesen setzt keine Lesebestätigung und keine
    Anwesenheit. Entschlüsselte Nachrichten werden nicht zwischengespeichert. Anhänge erscheinen nur als Dateiname.
  - Standardmäßig für externe Modelle gesperrt (wie jeder Zugang). Nachrichten Dritter gehen nur an erlaubte Modelle.
  - Bekannte Grenzen: matrix-nio prüft die Kreuzsignierung anderer Personen nicht – beim Senden bekommen alle Geräte
    der Mitglieder die Schlüssel (wie Element ohne „nur an bestätigte Geräte“). Server ohne OAuth-Anmeldedienst (MAS)
    werden nicht unterstützt. Die Matrix-Integration von Home Assistant 2025.x schreibt `matrix-nio` 0.25.2 fest –
    wer sie dort parallel nutzt, bekommt einen Versionskonflikt (ab HA 2026.10 nicht mehr).
  - Die Pakete für die Verschlüsselung (`vodozemac`, `peewee`, `cachetools`, `atomicwrites`) stehen einzeln im Manifest,
    weil Home Assistant die Extras von `matrix-nio[e2e]` weglässt, wenn `matrix-nio` schon installiert ist (offizielles
    Docker-Image). Fehlen sie, meldet LLMitMir das schon beim Verbinden und auf der Seite „Zugänge“ statt „Unknown error“.
- **Zugänge werden geprüft**: Nach dem Speichern, auf Knopfdruck (einzeln oder „Alle prüfen“) und automatisch, wenn ein
  Werkzeug mit abgelehnter Anmeldung scheitert, meldet sich LLMitMir mit einer harmlosen Leseanfrage an (PROPFIND bei
  WebDAV, GET bei HTTP-APIs, `getMe` bei Telegram, LOGIN bei IMAP). Schlägt das fehl, steht der Zugang in der Liste rot
  mit der Meldung, ein Warnbanner nennt die betroffenen Namen, und das Modell bekommt den Fehler genannt, statt es
  weiter zu versuchen (`credcheck.py`). Beim Postfach nennt die Meldung die Stufe, an der es hängt (DNS, Port, TLS oder
  Anmeldung), statt nur „TimeoutError“; ist Port 993 gesperrt, versucht LLMitMir 143 mit STARTTLS – beim Prüfen wie
  beim Abrufen der Mails.
  - **Popup mit dem Ergebnis:** Nach dem Anlegen eines Zugangs, nach „Übernehmen“ eines neuen Passworts oder Tokens und bei „Jetzt prüfen“ öffnet sich ein Fenster (Auto-Save von Name, Notiz oder Adresse zeigt keins – die Liste zeigt den neuen Stand): grün und kurz
    bei Erfolg, gelb bei bald ablaufendem Zugang, rot mit Grund und nächstem Schritt bei einem Fehler. Es schließt mit
    „Schließen“, Escape oder Klick daneben. „Alle prüfen“ zeigt kein Fenster, nur die Liste (`frontend/src/checkdialog.ts`).
  - **GitLab-Tokens** (am einfachsten der Typ **GitLab** in der Typ-Auswahl, in beiden Ansichten: nur Adresse und Token. Beim Typ Bearer-Token
    erkennt LLMitMir sie am Vorsatz `glpat-`, an einem Servernamen mit „gitlab“ oder am Haken *GitLab-Token*, den nur bereits vorhandene Bearer-Zugänge in der Expertenansicht zeigen; neue wählen den Typ GitLab):
    Die Prüfung fragt `GET /api/v4/personal_access_tokens/self` (Personal-, Project- und Group-Access-Tokens, GitLab ab
    15.5; bei älteren Instanzen genügt `/api/v4/user` für die Gültigkeit) und liest **Ablaufdatum und Rechte** aus. Das
    Ablaufdatum wird als *Gültig bis* übernommen – die Liste warnt dann zwei Wochen vorher; die Meldung nennt auch die Rechte
    und sagt verständlich, wenn *read_api* (oder *api*) fehlt, ein Token zurückgezogen oder abgelaufen ist. Die Adresse der
    GitLab-Instanz ist frei (Feld *URL*, auch mit Unterpfad); der Token geht nur an diese Adresse, Weiterleitungen folgt die
    Prüfung nicht, jede Anfrage hat eine Zeitgrenze von 20 Sekunden.
- **Miniaturen verarbeiteter Bilder**: Hängt die Person ein Foto oder einen Screenshot an, steht rechts neben ihrer
  Nachricht eine kleine Miniatur (statt des Datei-Knopfs). Liest ein Werkzeug ein Bild (Datei lesen, Nextcloud,
  Code-Ordner, Webseite …), stehen die Miniaturen rechts neben der Antwort dieses Schritts (in der einfachen Ansicht
  neben der Antwortblase). Ein Klick zeigt das Bild groß mit dem Hinweis, wo es verarbeitet wurde. Liegt es im
  Arbeitsbereich oder Projekt, öffnet sich das Original; sonst eine kleine Vorschau (höchstens 480 px), die der
  Werkzeugschritt beim Lesen festgehalten hat (`imagethumbs.py`). Geladen wird nie eine fremde Adresse, und die
  Vorschau geht nie an ein Modell.
- **Split-Screen mit Session Rail** (Expertenansicht): Das Icon oben rechts im Chat (oder **Strg+.**, am Mac ⌘.) öffnet
  rechts einen Seitenbereich; die Breite lässt sich mit der Maus oder den Pfeiltasten am Griff ändern, ein Doppelklick
  setzt sie zurück. Auf dem Handy und in schmalen Fenstern liegt er als Vollbild über dem Chat. Der erste Reiter, die
  *Session Rail*, zeigt aufklappbar: den **Kontext nach Gruppe**, absteigend – *Nachrichten*, *Werkzeugergebnisse*,
  *Zusammenfassung*, *Anhänge und Bilder*, *System-Werkzeuge* (je Gruppe, „nach Rückfrage“ markiert), *MCP-Werkzeuge*
  (einzeln mit Konnektor), *Systemprompt*, *Anweisungen* (Vorgaben des Admins je Skill, persönliche Hinweise, Projekt),
  *Skills* (Verzeichnis und geladene), *Zugänge und Konnektoren*; Gruppen mit Einzelheiten lassen sich aufklappen. Dazu
  *Freier Platz* bis zur Schwelle, ab der zusammengefasst wird (sonst gekürzt), der *Puffer* darüber, was bei der letzten
  Anfrage gekürzt wurde, und der Knopf **Session verdichten** (englisch *Compact session*): Er fasst den älteren
  Verlauf sofort zusammen (wie bei einem langen Chat, ADR 0017), die letzte Runde bleibt wörtlich, die Nachrichten
  bleiben sichtbar. Die Zusammenfassung gilt danach immer, auch nach einem Wechsel auf ein größeres Modell; Kontext-Ring
  und Rail zeigen die neue Füllung sofort (geschätzt, bis die nächste Anfrage wieder misst); die
  **geladenen Skills** (vom Admin immer aktiv / in diesem Chat geladen, gekürzt oder herausgefallen); bei Code-Sessions
  *Fortschritt* und *Dateien* (früher die feste rechte Spalte); *Info*. Gemessen wird bei jeder Modellanfrage, hochgerechnet
  auf die Tokens, die der Anbieter meldet – nur Mengen, keine Inhalte (`ctxparts.py`). Nach einem Modellwechsel rechnet
  die Anzeige mit der Größe des neuen Modells. Artifacts hängen sich später an denselben Rahmen.
  - **Code-Sessions** haben drei Reiter mehr: *Umgebung* (Art, Zugang, Projekt, Branch, Ordner, Link nach GitLab, letzter
    Commit; Ordner wechseln), *Dateien* (Dateibrowser des GitLab- oder Nextcloud-Ordners, im Arbeitsbereich die Dateien
    des Chats) und *Editor* (Textdatei bis 2 MB ändern; *Committen* bzw. *Speichern*, auch mit Strg+S). Gespeichert wird
    nur auf den Stand, der geöffnet wurde: Hat sich die Datei inzwischen geändert, bietet der Editor *Neu laden* oder
    *Überschreiben* an. Bei GitLab wird jedes Speichern ein eigener Commit „Bearbeitet in LLMitMir: …“. Am Schritt eines
    Code-Werkzeugs im Chat öffnet ein Stift die Datei im Editor. Läufe von Aufgaben mit Ordner zeigen die Reiter ebenfalls.
- **Nutzungslimits in Prozent** (wie in der Claude-Desktop-App): Das Menü am Ring neben dem Eingabefeld und
  *Einstellungen → Nutzung* zeigen je Limit einen Balken mit „23 % verbraucht“ und wann es zurücksetzt – *Diese Stunde*
  und *Heute* (das, was zuerst ausgeht: persönliches Tageskontingent oder die Rate-Limits des Schlüssels aus den
  `x-ratelimit-*`-Headern), *Externe Modelle · diesen Monat* und, während eine Antwort läuft, die *Modellaufrufe dieser
  Antwort*; dazu die Kontextfüllung des Chats. Ab 80 % erscheint über dem Eingabefeld ein Hinweis (auch in der einfachen
  Ansicht). Genaue Zahlen (Anfragen, Tokens, Euro, diese Woche und diesen Monat) gibt es auf Wunsch mit dem Schalter
  *Einstellungen → Nutzung → Genaue Zahlen anzeigen*. In der Expertenansicht zeigt ein Hover über *Diese Stunde* und
  *Heute* sie auch ohne den Schalter („120 von 1.000 Anfragen“). Oben rechts im Popup führt *Alle anzeigen ›* zur Seite
  *Nutzung*.
- **Nutzung je Modell** (*Einstellungen → Nutzung → Nach Modell*): Anteil, Anfragen, Tokens und Kosten je Modell, nach
  Modellgruppen oder einzeln, für heute, 7, 30 oder 90 Tage. Dazu Kontextgröße und Anteil am Tageskontingent. Nur die
  eigenen Werte der Person, gezählt je Tag und Modell ohne Inhalte (`usagemodels.py`).
- **Limit der Modellaufrufe je Antwort**: Ein Chat hat 30 (einfache Ansicht 40), eine Code-Session 60, eine Teilaufgabe 40.
  Kurz vor dem Limit erscheint über dem Eingabefeld eine gelbe Meldung mit *Weitermachen* (100 weitere), *Zum Ende kommen*
  (noch 15, das Modell fasst dann zusammen) und *Stopp* (noch 2: der Bericht) – die Zahlen sieht die Person nicht. Ohne
  Antwort bringt LLMitMir die Arbeit in den letzten Aufrufen zu Ende. Endet eine Antwort am Limit, bietet eine rote
  Meldung *Weitermachen* an. Im Sprachgespräch heißt Ja „Weitermachen“, Nein „Zum Ende kommen“.
- **Schleifenschutz** (`loopguard.py`): Ruft ein Modell dasselbe Werkzeug mit denselben Argumenten immer wieder auf,
  führt LLMitMir den Aufruf ab dem dritten gleichen Schritt hintereinander nicht mehr aus und antwortet dem Modell
  „Du wiederholst dich …“. Beim fünften endet die Antwort mit einer verständlichen Meldung und *Erneut versuchen*.
  Derselbe Aufruf zählt auch über den ganzen Lauf, wenn er abwechselnd mit anderen kommt (Hinweis ab 6, Abbruch bei
  10). Steht derselbe Aufruf mehrfach in einem Schritt, läuft nur der erste; die Kopien bekommen „Nicht ausgeführt:
  steht in diesem Schritt schon“. Bei Abfragen, auf deren Änderung man wartet (z. B. `ha_states`, `shell`, `unterchat_warten`), sind die Grenzen
  doppelt so hoch. Gilt für Chats, Code-Sessions, Teilaufgaben, geplante Aufgaben und den Auto-Modus.
- **Ablaufdatum bei Zugängen** (optional): LLMitMir warnt zwei Wochen vorher in der Liste und nennt den Grund, wenn ein
  Werkzeug scheitert, weil der Token abgelaufen ist. Ohne Ablaufdatum ändert sich nichts.
- **Freigaben ohne Warten**: Bleibt eine Freigabe unbeantwortet, lässt sich einstellen, dass LLMitMir nach 5, 15 oder 60
  Minuten *ohne diese Aktion weitermacht* – sie auslässt, den Rest erledigt und im Ergebnis nennt, was fehlt.
- **Weiterschreiben statt antworten**: Schreibt die Person eine neue Nachricht, während Freigaben oder Rückfragen offen
  sind, gelten diese als *Ohne sie weitermachen*. Das gilt für alle offenen Karten dieses Chats, in jedem offenen Tab –
  in der einfachen Ansicht im Hauptchat auch für die seiner Teilaufgaben. In der Expertenansicht ist der Hauptchat frei,
  während seine Teilaufgaben arbeiten; deren Karten bleiben dort offen. Die neue Nachricht kommt danach wie gewohnt dran.
- **Freigaben aufs Handy**: Wartet eine Freigabe, kommt eine Push-Nachricht mit Chat, Werkzeug und – bei einem Befehl –
  dessen ersten Zeilen. Sie kommt auch dann, wenn das Panel gerade offen ist: Ein offenes Panel heißt nicht, dass die
  Person hinsieht (Tablet zu Hause, Handy unterwegs), und eine veraltete Verbindung darf die Meldung nicht dauerhaft
  verschlucken. Abschaltbar in den Einstellungen; fehlt ein Benachrichtigungsgerät oder scheitert das Senden, steht das
  als Warnung im Protokoll, statt still zu bleiben.
- **Benachrichtigungen an das eigene Gerät**: Welches Handy eine Push-Nachricht bekommt, ist keine freie Auswahl mehr.
  Home Assistant weiß, welche Person die App auf einem Gerät eingerichtet hat; jede Person wählt in den Einstellungen nur
  noch unter **ihren eigenen Geräten** (mit ihren lesbaren Namen, nie mit Kennungen). Unter *Admin → Benachrichtigungsgeräte*
  sieht der Admin, welches Gerät mit welcher Person verknüpft ist, und kann es korrigieren.
- **Meldestelle für Admins** (*Admin → Meldungen*, `meldestelle.py`, [ADR-0029](adr/0029-meldestelle-fuer-admins.md)): Offene
  Meldungen sehen alle Admins, bis jemand sie abhakt; die Zahl steht an „Admin“ in der Seitenleiste. Gleiches wird
  zusammengefasst, Erledigtes bleibt 30 Tage sichtbar und lässt sich wieder öffnen.
  - **Auslöser:** neues Modell beim Hauptanbieter (gesammelt), bei aktiver Gruppen-Policy auch bei externen Anbietern und mit
    Link zur Modellzulassung; vorhandene Modelle sind nach einem Update noch einzustufen; Anbieter lehnt den Schlüssel ab oder ist nicht erreichbar
    (dringend, erst nach drei gleichen Befunden über mindestens zehn Minuten). Ist der Anbieter wieder da, steht das dabei.
  - **Versand per E-Mail**, Standard aus: Ein Admin trägt Mailserver, Port, Verschlüsselung, Absender (ein Funktionspostfach),
    Benutzer, Passwort, Basisadresse und je Admin einen Empfänger ein und prüft das mit „Testnachricht an mich“. Dringendes geht
    sofort hinaus (höchstens eine Nachricht je Person in 15 Minuten), alles andere einmal am Tag zur eingestellten Uhrzeit.
    Wer kein Admin mehr ist, bekommt nichts mehr.
  - **Nach außen gehen nur ein fester Text und der Link.** Welcher Anbieter oder welches Modell gemeint ist, steht nur im
    Admin-Bereich. Kein KI-Modell schreibt den Text.
  - **Störungen des Versands** stehen über der Liste. LLMitMir versucht es höchstens fünfmal und dann erst wieder zur nächsten
    Sammelzeit; die Meldungen bleiben erhalten.
  - **Push über Home Assistant** ist ein Zusatz mit demselben festen Text, an das Gerät, das dem Admin zugeordnet ist.
  - Einstellungen, Testnachricht und Abhaken stehen ohne Werte im Zugriffsprotokoll. Passwort: nie in der Oberfläche oder im Log.
- **Benachrichtigungen auf der Startseite** (für Umgebungen ohne Push): Ergebnisse geplanter Aufgaben erscheinen als
  Karten auf der Startseite – im Stil der Benachrichtigungen eines Smartphones, mit kurzem Ton, wenn die Startseite
  gerade offen ist. Kurz tippen öffnet den Quellchat, lange drücken schaltet dessen Benachrichtigungen stumm, „×“ oder
  Wischen entfernt die Karte. In den Einstellungen wählt jede Person, ob die Karten erscheinen (*automatisch*: an,
  solange kein Push-Gerät gewählt ist; *immer*; *aus*) und wie lange sie stehen bleiben (5 Minuten bis 1 Tag oder bis
  sie von Hand entfernt werden).
- **Mehrere Personen**: Alles ist pro HA-Nutzer*in getrennt. Admins legen fest, wer LLMitMir nutzen darf, und wählen,
  ob es **einen gemeinsamen Schlüssel**, **einen Schlüssel je Person (vom Admin eingetragen)** oder **eigene Schlüssel** gibt.
- **Eigener Schlüssel für geplante Aufgaben** (optional), damit Aufgaben nicht das Kontingent für spontane Chats aufbrauchen.
  Der Admin wählt: derselbe Schlüssel wie für alles andere, ein **zentraler Aufgaben-Schlüssel für alle**, **jede Person
  entscheidet selbst** (ein Schlüssel für alles, eigener Aufgaben-Schlüssel oder zentraler Aufgaben-Schlüssel) oder
  **eigene Schlüssel verpflichtend** – dann gibt es keinen zentralen Aufgaben-Schlüssel, und wer Aufgaben anlegt, trägt in den
  Einstellungen einen eigenen ein; wer bereits einen eigenen Schlüssel für Chats und Code-Sessions hat, darf denselben für alles
  nutzen. Fehlt der Schlüssel, startet kein Lauf, und das Ergebnis nennt den Grund. Unter *Geplant* steht, wie viele Anfragen
  und Tokens alle Aufgaben auf diesem Schlüssel je Tag verbrauchen; Läufe auf einem eigenen Aufgaben-Schlüssel zählen nicht zum
  persönlichen Tageskontingent.
- **Lange Chats verdichten** (ADR 0017): Liegt die nächste Anfrage über der Schwelle des Admins (Standard 80 %,
  60–85 %; mindestens 5 Prozentpunkte vor der Kürzungsgrenze, ein 8k-Modell also ab 70 %), fasst das Modell des Chats den älteren Verlauf zusammen; danach gehen Zusammenfassung und neuere Runden
  mit, die Originale bleiben im Chat. Gleiche Technik wie beim Modellwechsel (Nachricht `summary`, `why: "auto"`).
  Scheitert es oder ist es ausgeschaltet, kürzt LLMitMir wie bisher.
- **Kontextauslastung** (*Admin → Kontextauslastung*, nur für Admins, `ctxstats.py`): Bei jedem
  Modellaufruf in Chats, Code, geplanten Aufgaben und Teilaufgaben zählt LLMitMir, wie voll der Kontext war (Tokens der
  Anfrage und Antwort im Verhältnis zur Kontextgröße des Modells), ob gekürzt wurde, ob der Server „zu lang“ meldete und
  ob eine Zusammenfassung mitging; am Ende jedes Laufs dessen höchsten Stand. Die Übersicht zeigt je Modell die
  Verteilung in 10-%-Stufen und die Anteile ab der Schwelle „wird dümmer“ (50/60/70 %, Standard 60) und ab 80 %, lokale
  Modelle des Hauptanbieters getrennt von externen. Gespeichert werden nur Zähler je Tag, Modell und Art – keine
  Personen, keine Chats, keine Inhalte; 400 Tage, abschaltbar, löschbar.
- **Tempo der Spracherkennung** (*Admin → Monitoring*, nur für Admins): je Abschrift Gesamtzeit in Home Assistant,
  Zeit beim Anbieter, Wartezeit in der eigenen Drossel und auf ein Limit des Anbieters, Empfang der Aufnahme, Aufbereiten
  im Browser, Länge und Größe; als Median und 95-%-Wert, filterbar nach Art (Diktat, Zwischenabschrift, Lauschen, Teil
  eines langen Diktats), mit Einschätzung, ob die Zeit beim Anbieter oder bei LLMitMir bleibt. Nur Zahlen der letzten
  200 Abschriften, nur im Arbeitsspeicher; im Log auf Stufe „debug“ eine Zeile je Abschrift (ohne Text).
- **Agenten-Identitäten und Zugriffsprotokoll** (*Admin → Monitoring*, nur für Admins): Jeder Lauf gehört zu einem
  Agenten mit fester ID – ein Chat, eine Code-Session, ein Sprachgespräch oder eine Teilaufgabe ist `agt-<Chat-ID>`, eine geplante
  Aufgabe oder Kachel ist über alle ihre Läufe derselbe Agent `agt-<Aufgaben-ID>`; Teilaufgaben nennen ihren Eltern-Agenten.
  Protokolliert wird jeder Werkzeugaufruf, der andere Systeme erreicht (Home Assistant, Web, Nextcloud/WebDAV, Exchange,
  E-Mail, HTTP, Werkbank, Benachrichtigungen, Änderungen an Skills, Aufgaben, Zugängen und Dashboards), jede Rückfrage wegen
  eines nicht erlaubten Servers und jeder Laufbeginn – mit Werkzeug, Zugang, Server und Pfad (ohne Abfrage), Ordner,
  Dienst und Entitäten, Modell und Modellklasse (Hauptanbieter, extern, kostenpflichtig), Ergebnis und wer entschieden hat
  (ohne Rückfrage, dauerhaft erlaubt, einmal/immer erlaubt, von der Person abgelehnt, durch Regel gesperrt). **Inhalte
  kommen nie hinein**: keine Texte, Suchbegriffe, Abfrageparameter, Dateiinhalte, Empfänger (nur ihre Anzahl), Befehle oder
  Chat-Titel – das Ziel wird aus einer festen Liste von Argumenten gebildet. Interne Schritte (Fortschritt, eigene Dateien,
  Skills lesen, Teilaufgaben) bleiben draußen. Die Seite zeigt eine Übersicht (Aufrufe, mit Zugang, schreibend, abgelehnt,
  Fehler, extern, Agenten, Personen), filtert nach Zeitraum, Person, Ergebnis, Modellklasse, Agenten-Art, Zugang, Server,
  „nur mit Zugang“ und „nur schreibend“, führt per Klick auf einen Agenten zu allen seinen Zugriffen (mit Teilaufgaben) und
  lädt die Liste als CSV herunter. Der Reiter *Agenten* listet alle Agenten mit erster und letzter Aktivität, Läufen,
  Aufrufen, benutzten Zugängen und ob sie gerade laufen. Ablage: `.storage/llmitmir_audit/` (eine Datei je Tag);
  Aufbewahrung einstellbar (7 bis 3650 Tage, Vorgabe 180), ältere Tage löscht LLMitMir stündlich.
- **Nutzerverwaltung mit Active Directory/LDAP** (*Admin → Nutzerverwaltung*, optional, Vorgabe aus): LLMitMir liest
  Personen per LDAPS (Bind-Konto mit Leserechten, Basis-DN, Filter, Attribut für den Anmeldenamen) und gleicht die
  Home-Assistant-Benutzer nach **Gruppen-Zuordnungen** ab – je Gruppe „Admin“ und „LLMitMir“ (Zugriff aufs Panel). Wer in
  einer zugeordneten Gruppe ist, bekommt einen Benutzer, verknüpft mit dem gewählten Anmeldeanbieter; Admin-Recht, Name
  und LLMitMir-Zugriff folgen den Gruppen; wer aus allen Gruppen fällt, im Verzeichnis gesperrt ist oder fehlt, wird
  **deaktiviert, nie gelöscht** (kommt er zurück, wieder aktiviert). Von Hand angelegte Benutzer bleiben unberührt (auch
  bei gleichem Anmeldenamen), der letzte aktive Admin wird nie deaktiviert oder herabgestuft. Erst der **Probelauf** zeigt
  alle Änderungen, dann führt „Abgleich ausführen“ sie aus (frisch geplant); auf Wunsch jede Nacht um 4:23. Jeder
  Abgleich steht im Monitoring (`admin_action`). **Anmeldung** mit dem Verzeichnis-Passwort über den HA-Anmeldeanbieter
  `command_line`, z. B. in `configuration.yaml`:

  ```yaml
  homeassistant:
    auth_providers:
      - type: homeassistant          # bisherige Benutzer
      - type: command_line
        command: /config/ldap-auth.sh   # prüft Benutzer/Passwort per ldapwhoami gegen LDAPS, Exit-Code 0 = gültig
        meta: true
  ```

  MFA richten die Personen wie bisher selbst ein. Python-Paket: `ldap3`.
- **Wartungsmodus vor Neustarts** (Dienste `llmitmir.prepare_restart` und `llmitmir.cancel_restart`, Sensor
  `sensor.llmitmir_laufende_agenten`): `prepare_restart` (Ankündigung `minutes`, Vorgabe 10; höchste Wartezeit
  `max_wait`, Vorgabe 30; `restart`, Vorgabe aus; `reason`) kündigt den Neustart allen Personen mit Zugang an – Karte auf
  der Startseite, Push an ihr Gerät und ein Hinweis über jeder Seite des Panels. Nach der Ankündigungszeit startet nichts
  Neues mehr (neue Nachrichten werden mit dem Hinweis abgelehnt, geplante Aufgaben warten in der Schlange; nach dem
  Neustart holt LLMitMir Fälliges nach), laufende Agenten dürfen bis zur Frist fertig werden. Dann ist die Wartung
  „bereit“ – mit `restart: true` startet LLMitMir Home Assistant selbst neu, sonst wartet ein Playbook oder eine
  Automation darauf: Zustand des Sensors = laufende Agenten, Attribut `wartung` = off/announced/draining/ready. Beispiel
  für ein Update von außen: `prepare_restart` mit `minutes: 5`, warten bis `wartung` = `ready`, dann neu starten.
  Beide Dienste sind Admin-Dienste (wie `homeassistant.restart`): Personen ohne Admin-Rechte werden abgewiesen,
  Automationen ohne Person dürfen sie aufrufen.
- **Trusted-AI-Zentrale** (*Admin → Monitoring → Zentrale*): **laufende Agenten** mit „Anhalten“ (alle Läufe samt
  Teilaufgaben); **Auffälligkeiten** der letzten 24 Stunden gegenüber den 14 Tagen davor (ungewöhnlich viele Aufrufe,
  viele Sperren, neue Server, Zugriffe aus Chats/Code-Sessions zwischen 0 und 5 Uhr) – jeden Morgen um 6:07 als Karte für alle
  Admins; **Freigaben entziehen** für einen Zugang oder alle Zugänge einer Person („für diesen Chat erlaubt“ in allen
  Chats, Zugangslisten der Aufgaben und Kacheln, auf Wunsch die Vorab-Freigabe in Projekten); **Export** jedes Ereignisses
  an einen Webhook (JSON per POST, https, optional Token im Header) und/oder Syslog (RFC 5424 über UDP, TCP oder TLS,
  Octet-Counting), gefiltert nach Ereignisart, mit Testknopf und letztem Zustand. Admin-Eingriffe und jede Änderung
  der Admin-Einstellungen (welcher Bereich, nie Werte) stehen selbst im Protokoll (`admin_action`). Einen Konnektor sperrt der Admin unter *Konnektoren* (aus), externe Modelle je Person unter
  *Modelle*.
- **Externe Modelle als Notfall (optional, kostenpflichtig)**: Claude über eine eigene **Microsoft-Foundry-Ressource** (Azure) und/oder
  einen **Anthropic-API-Schlüssel**. Die verfügbaren Modelle fragt LLMitMir mit dem Schlüssel selbst ab (Foundry: jedes bekannte
  Claude-Modell und eigene Deployment-Namen per kostenloser Token-Zählung). Der Admin bringt die Anbieter in eine **Reihenfolge**
  und stellt je Anbieter ein, ob seine Modelle **immer** oder **nur im Notfall** wählbar sind – „Notfall“ heißt: alle eingeschalteten
  Anbieter davor sind für die Person gerade nicht nutzbar (Limit erreicht, Schlüssel abgelehnt, Monatslimit verbraucht). Externe
  Modelle wählt LLMitMir **nie von selbst**: nur im Modellmenü (vom günstigsten zum teuersten sortiert), über ein Ersatz-Angebot im
  Chat, wenn der Hauptanbieter ausfällt, oder bei geplanten Aufgaben mit „Im Notfall auf externe Modelle ausweichen“. Vor der ersten
  Nutzung erklärt ein Dialog verständlich, was dorthin geht und dass keine sensiblen Daten eingegeben werden sollen.
  **Zugänge** sind für externe Modelle gesperrt, bis die Person sie einzeln freigibt (gesperrte Zugänge und ihre Ergebnisse sieht das
  Modell gar nicht), Passwörter gehen nie hinaus (jede Anfrage wird zusätzlich geschwärzt), **Projekte** lassen sich ganz sperren.
  **Abrechnung**: Jede Anfrage wird dauerhaft mit Tokens und Euro-Kosten je Person und Modell gebucht (Anthropic-Listenpreise mit
  einstellbarem Dollarkurs oder eigene Preise); der Admin setzt je Person ein **Monatslimit in Euro** und sieht die Kosten aller Personen
  über die letzten zwölf Monate. Claude wird mit adaptivem Denken, Prompt-Caching und unverändert zurückgespielten Denkblöcken genutzt.
- **Externe Modelle des Hauptanbieters**: Auch Open-Weight-Anbieter bieten Modelle an, die gar nicht bei ihnen laufen – SAIA leitet
  sie an kommerzielle Anbieter weiter und kennzeichnet sie als „External“ (im Namen; erkannt werden außerdem ein Feld
  `external: true` und Kennungen wie bei SAIA: `claude-…` sowie `openai-…` außer den offenen `openai-gpt-oss-…`). LLMitMir behandelt sie
  **genauso wie die externen Modelle oben**: nie automatisch gewählt (auch nicht als Vorgabe, im Gespräch oder als Ausweichmodell bei
  Last), nur für Personen, die der Admin unter *Admin → Modelle → Externe Modelle des Hauptanbieters* anhakt, erst nach der
  Zustimmung, Zugänge nur mit Freigabe für externe Modelle (Ergebnisse gesperrter Zugänge werden aus dem Verlauf entfernt, jede
  Anfrage geschwärzt), Zugänge lassen sich mit ihnen nicht bearbeiten, Projektsperre, Teilaufgaben nur, wenn das Modell für den
  Hauptchat ausdrücklich gewählt ist. Im Modellmenü stehen sie in der Gruppe, die der Admin ihnen gibt (Start: „Extern“), mit
  automatischem Hinweis „keine sensiblen Daten“. **Nur die Kosten
  entfallen:** Wie und zu welchem Preis der Anbieter diese Modelle einkauft, ist nicht bekannt – sie werden nicht in Euro gebucht, haben
  kein Monatslimit und zählen wie alle Modelle des Hauptanbieters zum normalen Kontingent.
- **Chats mit internen Daten für externe Modelle sperren** (`datalock.py`): Beim Wechsel auf ein externes Modell geht der
  ganze Verlauf mit. Ergebnisse gesperrter Zugänge nimmt LLMitMir zwar heraus, aber was ein Modell daraus gemacht hat
  (Zusammenfassungen in seinen Antworten, Argumente späterer Aufrufe, Dateien im Arbeitsbereich, Ergebnisse von
  Teilaufgaben), lässt sich nicht zuverlässig herauslösen. Deshalb bekommt ein Chat eine **dauerhafte Markierung**, sobald
  darin erfolgreich ein Werkzeug mit einem Zugang ohne Freigabe für externe Modelle lief (auch MCP-Werkzeuge eines
  Konnektors), der Wächter eine Datenregel nur für externe Modelle nicht geprüft hat, weil ein internes Modell lief, oder
  ein eigener Skill **„Nur für interne Modelle“** gelesen wurde. Ist so ein Skill fest geladen (Standard-Skill, `/skill`),
  zählt die erste Antwort eines internen Modells, bei der er im Systemprompt stand. Die Markierung bleibt, auch wenn der Zugang später
  freigegeben wird, und gilt für die ganze Familie: Eine Teilaufgabe markiert ihren Hauptchat mit (gemeinsamer
  Arbeitsbereich, Ergebnisse fließen zurück) und ist gesperrt, solange ihr Hauptchat es ist. Ein markierter Chat nimmt
  **kein externes Modell** mehr an – nicht von Hand (im Modellmenü ausgegraut, mit Schloss und Grund), nicht als
  Ersatz-Angebot oder Notfall-Ausweichmodell, nicht bei geplanten Aufgaben; als letzte Schranke baut der Lauf keine
  Anfrage an ein externes Modell. Für ein externes Modell beginnt man einen neuen Chat. Chats von vor dieser Version
  durchsucht LLMitMir beim Öffnen oder beim nächsten Lauf einmal nach denselben Spuren. Der Admin kann die Sperre unter
  *Admin → Zugänge* abschalten (Standard: an); dann gilt nur das Herausfiltern. Unabhängig davon merkt sich jeder
  Werkzeug-Aufruf die IDs der benutzten Zugänge (`cred_ids`), damit das Herausfiltern auch nach dem Umbenennen oder Löschen
  eines Zugangs greift, und die IDs gelesener Skills (`skill_ids`), nach denen sich die Markierung richtet. Skills „nur für interne Modelle“ sehen externe Modelle nicht (weder in der Liste noch über
  `skill_load`, `skill_file` oder `llmitmir_info`), können sie nicht ändern, und ihre Dateien kommen erst in die Sandbox,
  wenn der Chat markiert ist. **Nicht abgedeckt:** was die Person selbst in den Chat schreibt oder hochlädt, und
  Home-Assistant-Daten (Zustände, Verlauf), die nicht über Zugänge laufen.
- **Import aus Claude**: Ein Prompt, den man in Claude einfügt, überträgt Skills (mit herausgelösten Zugangsdaten),
  geplante Aufgaben, Projekte und Erinnerungen über einen Einmal-Link (Freigaben importierter Aufgaben legt man beim Einschalten selbst fest). Chatverläufe kommen aus dem offiziellen
  Datenexport von claude.ai (ZIP hochladen).
- Läuft auf Desktop, Tablet und Smartphone; hell und dunkel nach HA-Theme; Deutsch und Englisch.

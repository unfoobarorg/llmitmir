# Werkzeuge

*Was die Modelle in Chats, Code-Sessions und geplanten Aufgaben benutzen können. Zurück zur [README](../README.md).*

| Gruppe | Werkzeuge |
|---|---|
| Web | `web_search` (SearXNG mit Recherchestufen oder DuckDuckGo), `web_fetch` (Seiten, PDFs, Bilder) |
| Home Assistant | `ha_states`, `ha_history`, `ha_service`*, `ha_ws` (Websocket-Befehle, lesend frei, sonst*) – mit den Rechten der Person |
| Nextcloud / WebDAV | `dav_list`, `dav_read`, `dav_write`*, `dav_request` (PROPFIND/REPORT frei, sonst*), `caldav_events`, `caldav_entry` (Termin über UID lesen; ändern/löschen*), `caldav_changes` (nur Änderungen seit dem letzten Abruf) |
| Exchange (EWS) | `ews_events`, `ews_contacts`, `ews_save`* |
| E-Mail (Exchange über EWS, sonst IMAP/SMTP) | `mail_folders`, `mail_list`, `mail_read` (markiert nichts als gelesen; Exchange: mehrere auf einmal, nur der neue Teil, `verlauf` = ganzer Mailverlauf), `mail_send`*, `mail_change`* (gelesen/markiert, verschieben, in den Papierkorb) |
| Matrix (Element, auch verschlüsselte Räume) | `matrix_rooms`, `matrix_read` (setzt keine Lesebestätigung; mit `seit`/`bis`/`tage` ein ganzer Zeitraum in einem Aufruf), `matrix_search` (auch im Zeitraum), `matrix_members` (Mitglieder mit Anzeigename, Matrix-ID und Rolle aus den Power-Levels), `matrix_send`* (Text und Dateien aus dem Arbeitsbereich) – nur freigegebene Räume, nur entsperrt (nach jedem Neustart gesperrt) |
| HTTP | `http_request` (GET frei, sonst*; Zugänge nur an ihre Server, sonst Rückfrage) |
| Dateien | `file_list`, `file_read` (Textebene oder Bildmodell), `file_write` |
| Sonstiges | `notify`*, `skill_load`, `skill_file`, `progress_update`, `credentials_list`; in geplanten Aufgaben `task_result` (was die Benachrichtigung meldet) |
| LLMitMir (immer an) | `llmitmir_info`, `dashboard_list`, `dashboard_get`; mit Bestätigung jeder einzelnen Änderung: `skill_save`, `skill_delete`, `task_save` (mit `zentraler_skill` nur im Einrichtungs-Chat eines Vorschlags), `task_delete`, `credential_save`, `credential_delete`, `dashboard_save`, `dashboard_delete`, `tile_save`, `tile_delete`; `dashboard_update`* (im Kachel-Lauf ohne Rückfrage, nur in die eigene Kachel) |
| Schreibstil (nur interne Modelle, nicht in geplanten Aufgaben) | `style_collect` (eigene Texte sammeln: gesendete Mails eines Zugangs, eigene Matrix-Nachrichten, Dateien, Nextcloud-Ordner, eingefügter Text – das Modell sieht nur Menge und Aufwand), `style_analyze` (in Stufen auswerten, Profil und drei Probetexte), `style_profile_save` (persönlicher Skill „Mein Schreibstil“, mit Bestätigung) |
| Werkbank (optional) | `shell`*, `werkbank_files`, `werkbank_fetch`, `werkbank_push` |
| Code-Ordner (nur Code-Sessions mit GitLab- oder Nextcloud-Ordner) | `code_list`, `code_read`, `code_write`*, `code_edit`* (eine Textstelle ersetzen), `code_move`*, `code_delete`*, `code_status` (zeigt `Kurzname@Branch`, prüft, ob der Branch eines Ordners gelöscht oder geschützt ist, und markiert gelöschte), `code_branch`* (Ordner mit Schreibrecht auf einen anderen oder neuen Branch umstellen; nie auf einen geschützten, das Recht bleibt dasselbe), `code_ordner_anfragen` (Zugriff auf einen Ordner außerhalb der Session erbitten – Karte: lesen, lesen und schreiben, ablehnen; nie in geplanten Aufgaben; ein anderer Branch eines vorhandenen Ordners wird kein weiterer Ordner), `code_ordner_zurueckgeben` (einen selbst angefragten Ordner wieder abgeben – nur weniger Rechte); Pfade relativ zum gewählten Ordner, weitere Ordner der Session mit `ordner` (Kurzname), `CLAUDE.md` des Ordners und der Ordner darüber gelten von selbst; bei GitLab ein Commit je Projekt und Antwort; Nextcloud- und HTTP-Werkzeuge mit dem Zugang eines Ordners bleiben in den Ordnern der Session (ADR 0018); eine Freigabe für `code_write` gilt auch für Ändern, Verschieben und `code_branch` |
| Konnektor einrichten (nur im geführten Einrichtungs-Chat) | `konnektor_verbinden` (Formular für die Anmeldedaten im Chat – das Modell sieht sie nie –, danach Prüfung und Wahl, wofür der Zugang verwendet werden darf), `konnektor_skill` (Skill der Verbindung anlegen oder ändern, mit Bestätigung; mehrere je Verbindung über `name`; vorhandene Skills ordnet `skill_save` mit `zugaenge` zu) |
| Teilaufgaben | `unterchat_starten`, `unterchat_nachricht`, `unterchat_ergebnis`, `unterchat_warten` (nicht in geplanten Aufgaben; in der Expertenansicht auch in Teilaufgaben der ersten Ebene); in einer Teilaufgabe `ergebnis_melden`, im Hintergrund auch `rueckfrage_stellen` |
| Zwischenprompts (Expertenansicht) | `zwischenprompt_einordnen` (nur, wenn während eines Laufs etwas dazukam) |

\* schreibend – braucht eine Freigabe (bei geplanten Aufgaben beim Anlegen festgelegt). Ausnahme: `mail_send` und
`matrix_send` senden nie selbst. Der Aufruf öffnet das Popup „Nachricht schreiben“, die Person sendet dort; keine
Dauerfreigabe, geplante Aufgaben legen nur einen Entwurf ab (ADR 0020).

**Auto-Modus** (`automode.py`, ADR 0012): Für jedes schreibende Werkzeug ohne Änderungskarte steht dort, was verloren gehen
kann – nichts, als Version, im Papierkorb, nicht zurückzuholen oder unklar. Nur „nichts“, „Version“ und „Papierkorb“
erreichen den Wächter; alles andere fragt. Ein neues Schreibwerkzeug braucht dort einen Eintrag (getestet).

**Datenklasse** (`quellenklasse.py`, ADR 0032): Bei aktiver Gruppen-Policy legt dort eine Regel fest, ob ein Werkzeug den Chat
intern macht. Jedes neue Werkzeug braucht einen Eintrag (getestet); ohne gilt sein Ergebnis als intern.
`llmitmir_info` ohne `teil` hebt nichts an: Die Liste zeigt Internes nur mit Namen und Vertrauliches nur als Anzahl, solange der
Chat nicht so eingestuft ist.

Zugangsdaten setzt LLMitMir serverseitig ein (`zugang` oder `{{cred:Name:feld}}`) und schwärzt sie in jedem Ergebnis.
Ein Zugang geht nur an seine Server; für einen anderen fragt LLMitMir vorher, geplante Aufgaben lehnen ab.
Ein Zugang auf „nur lesen“ (Typen ohne Dienste, z. B. Nextcloud oder Token) lässt keine schreibenden Aufrufe zu – auch
keine Werkbank-Befehle mit seinen Platzhaltern. Läuft ein Aufruf über einen Konnektor, zeigt der Chat dessen Namen am Schritt.

# Änderungen · Changelog

Versionen nach [Semver](https://semver.org/lang/de/). Ältere Versionen: siehe Git-Historie.

## 2.11.0 – Lange Läufe mitlesen, Datenklassen für eingebaute Quellen, große Dateien vollständig, Fenster bleiben an ihrem Platz

### Interne Skills sperren den Chat jetzt auf jedem Weg
- Fragte das Modell über das Handbuch von LLMitMir (`llmitmir_info`) nach einem Skill „Nur für interne Modelle“, blieb der
  Chat je nach Schreibweise für externe Modelle offen, zum Beispiel bei einem Teil des Namens. Jetzt ist er danach immer
  gesperrt, wie nach dem Laden des Skills.
- Fest geladene Skills „Nur für interne Modelle“ (Standard-Skills und `/skill`) sperren den Chat jetzt auch, sobald ein
  internes Modell damit geantwortet hat. Auswählen allein sperrt nicht. Mit einem externen Modell bleibt der Skill wie bisher
  außen vor, dann wird nichts gesperrt.
- **Folge:** Ist ein interner Skill Standard-Skill, betrifft die Sperre jeden Chat, in dem ein internes Modell damit antwortet.
  Wer dort externe Modelle nutzen will, wählt den Skill vor der ersten Nachricht ab.
- Ältere Chats werden beim nächsten Öffnen einmal darauf geprüft und bei einem Treffer nachträglich gesperrt. Bei fest
  geladenen Skills lässt sich nur die letzte Antwort beurteilen; ohne sicheren Beleg bleibt der Chat offen.

### Eingebaute Quellen zählen danach, woher ihre Daten kommen (nur bei aktiver Gruppen-Policy)
- Daten aus Home Assistant, von Seiten im eigenen Netz und aus Kacheln ohne Projekt gelten als „intern“. Danach antworten in
  dem Chat nur noch lokale Modelle, und der Chatkopf nennt die Quelle.
- Ein Klick auf die Datenklasse im Chatkopf sagt in einem Satz, warum der Chat sie hat. Das geht auch auf dem Handy und mit
  der Tastatur.
- Gehört eine Kachel zu einem Projekt, gilt dessen Datenklasse. Schreibt ein interner Chat in eine Kachel, bleiben ihre Daten
  intern, bis sie gelöscht werden.
- Die Liste der eigenen Projekte, Aufgaben und Kacheln macht einen Chat nicht intern. Interne Einträge stehen darin nur mit
  Namen, vertrauliche nur als Anzahl. Wer nach einem Eintrag fragt, bekommt die Einzelheiten, und der Chat dessen Datenklasse.
- Websuche, öffentliche Seiten und Werkbank heben die Datenklasse nicht an. Bekannte Lücke: Ein Befehl in der Werkbank kann
  selbst etwas aus dem eigenen Netz holen.
- Ein Admin kann die drei internen Quellen unter *Admin → Gruppen-Policy* für alle lockern, mit Rückfrage und Eintrag im
  Zugriffsprotokoll.
- Die Rückfrage beim Einschalten der Zulassungsliste ist jetzt ein richtiger Satz.
- **Nach dem Update bei schon eingeschalteter Gruppen-Policy** gilt das sofort. Wer Home Assistant oder Dashboards weiter mit
  externen Modellen nutzen will, muss die Quelle lockern.
- Ohne Gruppen-Policy bleibt alles, wie es ist.

### Behoben: Große Dateien kommen vollständig an oder gar nicht
- In Code-Ordnern las LLMitMir höchstens 30 MB je Datei und schnitt den Rest ohne Meldung ab. Eine größere Datei aus der
  Nextcloud lag dann unvollständig im Chat, und beim Bearbeiten einer großen Textdatei ging der Rest in der Nextcloud verloren.
- Jetzt liest LLMitMir jede Datei bis zur Grenze unter *Admin → Code* vollständig, mindestens bis 30 MB und auch ohne
  Grenze höchstens bis 300 MB. Größere Dateien lehnt es ab und nennt Datei, Größe und Grenze.
- Auch außerhalb von Code speichert LLMitMir keine abgeschnittenen Nextcloud-Dateien mehr (`dav_read`, Grenze 30 MB).
  Kürzt `dav_request` eine Antwort beim Speichern, steht das jetzt dabei.

### Chat: lange Läufe mitlesen (Expertenansicht)
- Das Modell sagt vor einem neuen Arbeitsabschnitt in ein, zwei Sätzen, was es gefunden hat und was es als Nächstes tut.
  Einfache Ansicht, Kachel-Läufe und Sprachgespräche bleiben, wie sie sind.
- Alle Werkzeugaufrufe zwischen zwei Texten stehen als eine aufklappbare Zeile da („3 Dateien gelesen, 2-mal im Web
  gesucht“), auch verschiedene; bisher nur gleiche ab dem dritten. Auch Befehle der Werkbank, die ohne Freigabe liefen und
  mit Exit-Code 0 endeten. Schreibendes, neu entstandene Dateien, Freigaben,
  Rückfragen, Abgelehntes und Fehler bleiben einzeln sichtbar. Aufgeklappt stehen die bekannten Schrittkarten da.
- Gedanken klappen während des Laufs nicht mehr von selbst auf; die aus Zwischenrunden stehen im aufgeklappten Abschnitt.
- Eine Linie „Neu“ zeigt, was seit dem letzten Blick dazukam. Passt das nicht auf den Bildschirm, geht der Chat dort auf
  statt ganz unten.

### Behoben: Punkt „Neu“ in der Seitenleiste trotz gelesener Antwort
- Wer einer Antwort bis zum Ende zusah und dann den Chat wechselte, bekam ihn als ungelesen angezeigt. Verlassen zählt
  jetzt wie Öffnen als gelesen.

### Behoben: Fenster verrutschen nicht mehr und stehen nicht mehr doppelt da
- Ein Prüf-Ergebnis, eine Rückfrage oder ein Popup konnte unter die Seite rutschen: Die Seite wurde länger, scrollte weg, und
  beim nächsten Klick stand ein zweites Fenster darüber. Das geschah, wenn der Browser das offene Fenster umhängen musste,
  etwa weil ein Passwortmanager sein Menü einfügt oder Home Assistant das Panel in einem länger verborgenen Tab pausiert.
  Alle Fenster kommen danach an ihren Platz zurück; eine Rückfrage bleibt über dem Popup, aus dem sie kam.
- Je Zugang gibt es nur ein Prüf-Fenster. Läuft eine zweite Prüfung, zeigt das offene Fenster das neue Ergebnis.
- Wechselt man während einer Prüfung zu einem anderen Zugang, landet das Ergebnis nicht mehr bei diesem.
- Auswahl-Dialog: Angehakte Einträge bleiben erhalten, wenn das Fenster umgehängt wird.

## 2.10.0 – Gruppen-Policy und Modellfreigabe, Meldestelle, lesbare Werkzeugkarten, Branch-Wechsel in Code, bessere Websuche

### Nachfrage auch vor Tondateien (nur bei aktiver Gruppen-Policy)
- Soll in einem Chat ohne Projekt eine Tondatei aus dem Arbeitsbereich an eine externe Spracherkennung gehen, fragt LLMitMir
  zuerst: „Enthält diese Datei interne Daten?“ Das gilt auch mit lokalem Chatmodell.
- Bei „Ja“ oder „Unsicher“ gilt der Chat dauerhaft als „intern“, und die Aufnahme wird nicht gesendet. Bei „Nein“ wird sie
  abgeschrieben. Ohne Antwort geht nichts hinaus.
- Eine Antwort gilt für die Spracherkennung und für externe Chatmodelle, gefragt wird je Datei nur einmal. Diktat und
  Sprachgespräch fragen nicht.

### Interne Chats liest nur noch eine Stimme des Geräts vor (nur bei aktiver Gruppen-Policy)
- Aus Chats mit internen Daten geht kein Text mehr an die eingebaute Stimme, die bei Microsoft läuft. Der Server lehnt das ab.
- Im Gespräch liest dort eine Stimme vor, die auf dem Gerät selbst läuft. Gibt es keine, steht der Text nur im Bild, und das
  Gespräch läuft weiter.
- Wird ein Chat mitten im Gespräch intern, gilt das ab dem nächsten Textstück.
- Neue Gespräche liegen im Projekt „Gespräche“ und gelten ohne Angabe als intern. Wer dort die eingebaute Stimme möchte, lässt
  das Projekt als öffentlich einstufen.
- In anderen Chats und ohne Gruppen-Policy bleibt das Vorlesen, wie es ist.

### Spracherkennung und strengere Regeln für die Modellfreigabe (nur bei aktiver Gruppen-Policy)
- Das Modell für die Spracherkennung steht jetzt unter *Admin → Modellzulassung* und braucht Einstufung und Freigabe. Trägt
  ein Admin ein anderes ein, ist es bis zur Freigabe gesperrt, und die Admins bekommen eine Meldung.
- Läuft die Spracherkennung extern, geht sie nicht in Chats mit internen Daten: weder Diktat noch Sprachgespräch noch
  Tonaufnahmen als Anhang. Der Hinweis kommt schon vor der Aufnahme, übertragen wird nichts.
- Auf die Spracherkennung des Browsers weicht LLMitMir dann nicht mehr aus.
- Die Gruppen-Policy lässt sich erst einschalten, wenn mindestens ein Chatmodell freigegeben ist. Das letzte freigegebene
  Chatmodell lässt sich danach nicht mehr sperren.
- Eine Freigabe geht nur noch mit der Klasse „lokal“ oder „extern“, nicht mit „unklar“.
- **Nach dem Update bei schon eingeschalteter Gruppen-Policy:** Das eingetragene Modell der Spracherkennung und Freigaben mit
  „unklar“ laufen weiter, bis ein Admin entscheidet. Die Admins bekommen eine Meldung.
- Liste „Modelle einstufen“: Titel und Knöpfe bleiben beim Scrollen stehen, die Fußzeile zählt alle angebotenen Modelle.
  Erledigte Meldungen heißen auf Englisch „resolved“.
- Ohne Gruppen-Policy bleiben Spracheingabe und Freigaben, wie sie sind.

### Behoben: Spracheingabe lässt sich fortsetzen
- Steht schon Text im Eingabefeld oder hängt eine Datei an, bleibt das Mikrofon neben „Senden“ stehen. Ein weiteres Diktat
  hängt seinen Text hinten an. Bisher verschwand der Knopf nach dem ersten Diktat, es ging nur noch Senden.

### Behoben: Daten einer Person wurden manchmal doppelt geladen
- Kamen nach einem Neustart zwei erste Zugriffe auf dieselbe Person fast gleichzeitig, lud LLMitMir ihre Daten zweimal.
  Der überzählige Stand konnte Sekunden später gespeichert werden und eine gerade gemachte Änderung überschreiben. Der
  zweite Zugriff wartet jetzt auf den ersten; beim Entladen wird ein noch laufendes Laden abgewartet.

### Werkzeuge: unbekannte Parameter werden abgelehnt
- Schickt das Modell einen Parameter, den ein Werkzeug nicht kennt (z. B. `speicher_als` statt `speichern_als`), wird der
  Aufruf abgelehnt, bevor etwas passiert. Die Meldung nennt die gültigen Felder mit Typ, markiert die Pflichtfelder und
  schlägt den gemeinten Namen vor. Fehlt zugleich ein Pflichtfeld, steht beides in einer Meldung. Bisher wurde der Name
  still ignoriert – so landete ein großes CI-Log ganz im Kontext. Gilt für alle eingebauten Werkzeuge; Werkzeuge von
  MCP-Servern prüft weiterhin ihr Server.

### Websuche: warum SearXNG nicht antwortet
- Test im Admin-Bereich, Websuche und Rückfall-Hinweis unterscheiden jetzt: DNS-Auflösung fehlgeschlagen, Zeitüberschreitung,
  Verbindung abgelehnt, TLS-Fehler, ungültige Adresse, HTTP-Status, Antwort kein JSON und HTTP 403 (beide mit Hinweis auf
  `search.formats: json`). Bisher hieß es oft nur „nicht erreichbar oder ungültige Antwort“.
- Der Test nennt beim DNS-Fehler den Hostnamen; in Chats bleibt die Adresse weiterhin ungenannt. Die Meldung des Tests
  kommt in der Sprache der Person (Deutsch oder Englisch).

### Code: Ordner wechseln den Branch, statt sich zu vervielfachen
- Neues Werkzeug `code_branch`: Ein GitLab-Ordner mit Schreibrecht wechselt auf einen anderen Branch, mit `neu` auf einen
  neu angelegten (abgezweigt vom aktuellen Branch oder von `von`). Der Weg, wenn der Ordner auf einem geschützten Branch
  wie `master` steht – bisher fragte das Modell dafür je Feature-Branch einen weiteren Ordner an (`homeassistant`,
  `homeassistant-2`). Das Recht bleibt dasselbe, es kommt keine Freigabe dazu: Eine Freigabe „Im Ordner schreiben“ gilt
  auch hierfür. Geschützte Branches (laut GitLab, auch über Muster wie `release-*`) sind als Ziel gesperrt. Was vor dem
  Wechsel geschrieben wurde, wird am Ende der Antwort noch auf den alten Branch committet.
- `code_ordner_anfragen` für denselben Pfad im selben Projekt mit anderem Branch zeigt keine Karte mehr, sondern verweist
  auf `code_branch`. War der Ordner nur zum Lesen freigegeben, bleibt es nach der Freigabe ein Eintrag (kein `name-2`).
- `code_status` prüft, ob es den Branch jedes Ordners noch gibt. Ist er gelöscht (z. B. nach dem Merge), wird der Ordner
  markiert – im Reiter *Umgebung*, an den Ordner-Chips im Eingabefeld und in der Kopfzeile – und das Modell bekommt den
  Hinweis, ihn umzustellen oder zurückzugeben. Geschützte Branches meldet es ebenfalls.
- Neues Werkzeug `code_ordner_zurueckgeben`: Das Modell gibt einen Ordner, den es selbst angefragt hat, wieder ab. Nutzt
  danach kein Ordner der Session mehr dessen Zugang, entfällt auch die Freigabe des Zugangs für den Chat.
- Werkzeugausgaben, Systemprompt und Oberfläche zeigen Ordner als `Kurzname@Branch` (z. B. `homeassistant@feature/searxng`);
  `ordner` nimmt beide Schreibweisen an, der Kurzname bleibt beim Wechsel derselbe.
- Mit der Maus über einem Ordner (Chip im Eingabefeld, Hauptordner, Kopfzeile, Reiter *Umgebung*) stehen Projekt, Pfad,
  Branch, Recht, Zugang und ggf. „Branch gelöscht“. Auf Touch-Geräten zeigt Tippen auf den Ordner-Chip dasselbe als
  Hinweis; im Menü „+N“ der weiteren Ordner stehen die Angaben ausgeschrieben.
- Pfade mit „..“ bleiben gesperrt, die Meldung an das Modell zeigt aber den Weg: Wurzel des Ordners, wohin der Pfad
  zeigen würde (ab der Wurzel des Repos), und der Ausweg – der Ordner der Session, der das umfasst (mit `code_branch`, wenn
  er auf einem geschützten Branch steht und geschrieben werden soll), sonst `code_ordner_anfragen` mit passendem Pfad.
  Bisher kam nur „Pfade mit „..“ sind nicht erlaubt“. Gleiche Linie bei Nextcloud- und HTTP-Werkzeugen (nennen die
  Ordner der Session); `code_status` nennt je Ordner die Wurzel, der Systemprompt sagt, dass „..“ gesperrt ist.

### Gleiche Werkzeugaufrufe als eine Zeile
- Ruft ein Modell dasselbe Werkzeug ab dreimal hintereinander auf (z. B. 16 HTTP-Anfragen an eine Suche), steht im
  Chat eine Zeile statt vieler Karten: Werkzeug, Anzahl, Ziel oder Ziele, Ergebnis („14 ok, 2 Fehler“) und
  Gesamtdauer. Wiederholt es Anfragen, steht dort auch, wie viele verschieden waren. Ein laufender Aufruf steht live
  in der Zeile.
- Aufgeklappt zeigt die Gruppe je Aufruf eine kurze Zeile mit Ziel, Dauer und Status. Ein Klick darauf öffnet Eingabe
  und Ergebnis wie bisher.
- Ein anderes Werkzeug, ein anderer Zugang oder Konnektor und Text des Modells dazwischen beginnen eine neue Zeile.
  Schreibende Aufrufe und Aufrufe mit Freigabe bleiben immer einzeln. Gilt in der Expertenansicht.

### Werkzeugkarten lesbar statt rohem JSON
- Unter jeder Werkzeugzeile steht schon zugeklappt, was herauskam: „200 · 20 Einträge: 16 success, 2 failed …“,
  „Exit 1 · 1 failed | 345 passed (346)“, „6 Treffer · Gründlich · 3 Engines, google ausgefallen (CAPTCHA)“ oder rot
  die Fehlermeldung. Gilt für HTTP, Websuche, Seite abrufen, Befehl, Datei lesen/schreiben und Home Assistant; in einer
  Werkzeuggruppe steht der Satz hinter jedem Aufruf. Die Zeile ersetzt den bisherigen Chip der Websuche.
- Aufgeklappt stehen Eingabe und Ergebnis untereinander als Liste aus Schlüssel und Wert. Listen gleichartiger Objekte
  werden eine Tabelle (5 Zeilen, dann „Alle n Einträge“), Listen mit Titel und Adresse eine Trefferliste, lange Texte
  werden nach 8 Zeilen gekürzt. Datum, ja/nein, Hashes und Adressen sind lesbar, der volle Wert steht im Tooltip.
- Eigene Ansichten nur für drei Fälle: Befehl als Terminal mit Exit-Code und getrenntem stderr, Fehler mit dem
  fehlenden Pflichtfeld rot in der Eingabe, und beim Diff ist der lange Inhalt in der Eingabe eingeklappt.
- Endet ein Befehl mit Exit-Code ≠ 0, ist der Haken gelb statt grün. Rot bleibt für echte Werkzeugfehler.
- „Roh“ zeigt Eingabe und Ergebnis unverändert, „Kopieren“ kopiert sie. Nur Expertenansicht, die einfache Ansicht
  bleibt, wie sie ist.

### Websuche: sauberere Treffer, Fachsuchmaschinen, Zustand der Suchmaschinen
- Das Modell soll Stichwörter statt ganzer Fragen suchen.
- Auf Wunsch kürzt LLMitMir Fragen auf die tragenden Wörter („Wie sind die Öffnungszeiten der Stadtbibliothek Göttingen?“ →
  „Öffnungszeiten Stadtbibliothek Göttingen“). Nur bei Text mit Fragezeichen am Ende, nie in Anführungszeichen; Titel wie
  „Wer wird Millionär“ bleiben. Standard aus: Gemessen brachte es bei Yahoo nichts.
- Treffer, in denen kein Wort der Suche vorkommt, rutschen nach hinten und fallen weg, wenn genug passende bleiben. Nie alle.
- Beides stellt der Admin unter *Weitere Dienste → Websuche* ein (Kürzen Standard aus, Filter Standard an).
- *Fachsuchmaschinen*: Für IT, Wissenschaft sowie Lexikon und Fakten trägt der Admin Zusatz-Suchmaschinen ein, Vorschläge per
  Klick. Das Modell wählt den Bereich je Suche. Ohne Eintrag ist ein Bereich aus; neue Suchmaschinen fragen wie bisher nach.
- *Zustand der Suchmaschinen* (Websuche und *Monitoring → Kontrolle*): je Suchmaschine „antwortet“, „gesperrt“ mit Restzeit
  oder „zuletzt Fehler“, dazu Grund und Fehler in 24 Stunden. Gilt seit dem letzten Neustart.
- Für Entwickler und Admins: `tests/websuche_messen.py` misst mit einem Testsatz aus 22 Fragen, wie gut die Websuche trifft.

### Neue Modelle erst nach Freigabe (nur bei aktiver Gruppen-Policy)
- Ein neues Modell ist für alle gesperrt, bis ein Admin es als lokal oder extern einstuft und freigibt. Das gilt für
  Auswahl, Chat, Code, geplante Aufgaben, Kacheln, Teilaufgaben, Automatik und Notfallmodell. LLMitMir lehnt mit Grund ab,
  schreibt es ins Zugriffsprotokoll und wechselt nie still auf ein anderes Modell.
- Admins bekommen dazu eine Meldung, auch bei neuen Modellen externer Anbieter. Sie führt zu *Admin → Modellzulassung*.
  Nach der Freigabe ist das Modell ohne Neuladen nutzbar.
- „Modelle einstufen“ zeigt alle offenen Modelle in einer Liste, mit Vorschlägen und Sammelauswahl. Dieselbe Liste kommt
  vor dem Einschalten der Gruppen-Policy. Die Rückfrage nennt die Zahl der gesperrten Modelle und warnt, wenn Personen
  ohne nutzbares lokales Modell dastünden.
- **Nach dem Update bei schon eingeschalteter Gruppen-Policy:** Vorhandene Modelle laufen weiter, bis ein Admin
  entscheidet. Die Admins bekommen eine Meldung.
- Wird die Einstufung als extern entfernt oder ein Modell neu als extern eingestuft, verfällt seine Freigabe je Person.
- Ohne Gruppen-Policy ändert sich nichts.

### Meldestelle für Admins, mit Versand per E-Mail
- Neuer Bereich *Admin → Meldungen*: Was Admins wissen müssen, steht dort für alle Admins, bis jemand es abhakt. Die Zahl
  der offenen Meldungen steht an „Admin“ in der Seitenleiste und am Bereich.
- Gemeldet wird ein neues Modell beim Hauptanbieter und ein Anbieter, der den Schlüssel dauerhaft ablehnt oder nicht erreichbar
  ist (erst nach drei gleichen Befunden über mindestens zehn Minuten). Freigaben von Modellen ändern sich dadurch nicht.
- Auf Wunsch verschickt LLMitMir die Meldungen per E-Mail über einen eigenen Absender: Dringendes sofort, den Rest einmal am
  Tag gesammelt. Standard ist aus. Nach außen gehen nur ein fester Text und ein Link, keine Namen, Modelle oder Fehlertexte.
- Klappt der Versand nicht, versucht LLMitMir es begrenzt weiter und zeigt die Störung im Admin-Bereich.
- Zusätzlich möglich: Push über Home Assistant an das Gerät des Admins, mit demselben festen Text.

### Datenklasse lockern nur noch über einen Admin (nur bei aktiver Gruppen-Policy)
- Strenger stellt jede Person ihre Projekte und eigenen Zugänge selbst. Eine niedrigere Datenklasse beantragt sie mit
  kurzer Begründung und sieht dort, ob der Antrag offen, genehmigt oder abgelehnt ist. Bis dahin gilt die bisherige
  Klasse. Ohne Angabe gilt „intern“, auch bei neuen Projekten und Zugängen.
- *Admin → Gruppen-Policy* zeigt die offenen Anträge mit Name, Person, Klassen und Begründung, keine Inhalte. Die Zahl
  steht auch in der Navigation. Anträge, Entscheidungen und Änderungen stehen im Zugriffsprotokoll, ohne Begründung.
- Kopien, Importe und ein neuer Server am Zugang heben die Klasse auf mindestens „intern“. Verlässt ein Chat sein
  Projekt, behält er dessen Klasse. Eine Genehmigung hebt die Markierung bestehender Chats nicht auf.
- Ohne Gruppen-Policy ändert sich nichts.

### Behoben
- *Admin → Modelle* zeigt die Freigabe je Person und Gruppe jetzt nach der wirksamen Einstufung. Ein Modell des
  Hauptanbieters, das ein Admin als extern oder unklar eingestuft hat, war schon gesperrt, der Schalter stand aber
  weiter auf „an“. Es steht jetzt auch unter „Externe Modelle des Hauptanbieters“. Gruppen und Rechte ändern sich nicht.
- Englische Oberfläche: Rückfragen mit mehreren Punkten und der Hinweis auf den Betreiber eines externen Modells
  mischen nicht mehr Deutsch und Englisch.
- Fehlt für eine Code-Session oder geplante Aufgabe die Rolle „Erweitert“, steht die Ablehnung jetzt im
  Zugriffsprotokoll, ohne Inhalte.

### Datenklasse: ab „intern“ nur lokale Modelle (nur bei aktiver Gruppen-Policy)
- Ein Chat merkt sich dauerhaft die höchste Datenklasse, die er berührt hat: durch sein Projekt, durch Zugänge, die ein
  Werkzeug benutzt hat, und durch die Ordner einer Code-Session. Teilaufgaben und Hauptchat teilen sich die Klasse.
- Ab der Klasse „intern“ lehnt LLMitMir externe Modelle ab, mit Grund („Datenklasse intern erfordert ein lokales
  Modell“). Modelle mit der Klasse „unklar“ zählen wie externe. Das gilt für Chat, Code, geplante Aufgaben, Kacheln und
  Teilaufgaben, auch beim Wechsel von Hand und beim Notfallmodell. LLMitMir wechselt dabei nie von selbst.
- Jeder abgelehnte Versuch steht im Zugriffsprotokoll, ohne Inhalte.
- Bei aktiver Policy wählt die Automatik keine Modelle mehr, die der Admin als extern oder unklar eingestuft hat.
- Ohne Gruppen-Policy ändert sich nichts.

### Datenklasse und Ort des Modells im Chat sichtbar (nur bei aktiver Gruppen-Policy)
- Der Chatkopf zeigt in der Expertenansicht die Datenklasse mit Symbol und Text, der Tooltip nennt ihre Herkunft. Das
  laufende Modell ist als lokal, extern oder unklar gekennzeichnet, ebenso die Modelle im Modellmenü.
- Sind externe Modelle gesperrt, steht der Grund im Modellmenü, auch schon vor der ersten Nachricht in einem Projekt.
- Nach einer Ablehnung bietet der Chat den Wechsel auf ein lokales Modell an. Gewechselt wird erst beim Klick.

### Nachfrage, bevor eine Datei an ein externes Modell geht (nur bei aktiver Gruppen-Policy)
- Soll in einem Chat ohne Projekt eine hochgeladene Datei an ein externes oder „unklar“ eingestuftes Modell gehen, fragt
  LLMitMir: „Enthält diese Datei interne Daten?“ Mehrere Dateien ergeben eine Frage, später hochgeladene eine neue.
- Bei „Ja“ oder „Unsicher“ gilt der Chat dauerhaft als „intern“, und LLMitMir bietet ein lokales Modell an. Bei „Nein“
  geht es normal weiter. Ohne Antwort geht nichts an das externe Modell.
- Das gilt auch, wenn die Datei zuerst mit einem lokalen Modell genutzt wurde, und für Teilaufgaben. Mit lokalem Modell
  und in Projekten gibt es keine Frage.
- Die Antwort steht im Zugriffsprotokoll, ohne Inhalt und ohne Dateinamen.

### Admin: Gruppen-Policy pflegen
- Neuer Bereich *Admin → Gruppen-Policy*: Hauptschalter, Standard-Policy und eine Policy je Team oder Gruppe (erlaubte
  Modelle, Werkzeuggruppen und Ziel-Domains, „nur lesen“, längste Dauerfreigabe, Lebensdauer von Chats, Modellaufrufe
  je Chat). Standard bleibt aus; ohne Einschalten ändert sich nichts.
- Ein- und Ausschalten fragt nach und nennt die Folgen: nur noch lokale Modelle ab der Datenklasse „intern“ (mit
  Warnung, wenn Personen kein lokales Modell haben), wie viele Personen ohne die Rechte-Rolle „Erweitert“ keine
  Code-Sessions, geplanten Aufgaben und Werkbank mehr haben, die Datenklasse als Pflicht an neuen Konnektoren und wie
  viele Konnektoren, Zugänge und Projekte noch keine Klasse haben. Auch Lockern und Entfernen einer Policy fragt nach.
- Rechte-Rollen („Erweitert“, „Freigabe“, „Datenschutz/Audit“) lassen sich dort für alle, je Einheit und je Person
  vergeben.
- **Die einzelnen Vorgaben sind noch ohne Wirkung** und in der Oberfläche so gekennzeichnet; die Durchsetzung folgt je
  Feld. Heute wirken bei eingeschalteter Policy die lokalen Modelle ab „intern“, die Sperre ohne „Erweitert“ und die
  Pflicht zur Datenklasse an neuen Konnektoren.
- Nach einer Änderung der Policy erscheinen oder verschwinden Modellsperre und Abzeichen in offenen Chats ohne Neuladen.
- Gespeichert wird automatisch, mit Versionsprüfung und „Rückgängig“. Jede Änderung steht im Zugriffsprotokoll, ohne
  Werte. Policies für gelöschte Einheiten werden gemeldet und lassen sich entfernen.
- *Einstellungen → Datenschutz & Freigaben* zeigt jeder Person bei aktiver Policy, welche Vorgaben und Rechte-Rollen für
  sie gelten und woher sie kommen.

## 2.9.0 – Dateien im Chat, Code-Diffs und eigene Code-Optik, Projektansicht, bessere Chat-Titel

### Chat: Kopierknopf schon während der Ausgabe
- Der Kopierknopf eines Codeblocks lässt sich schon während der Ausgabe anklicken. Bisher wurde der Text der Antwort bei
  jedem neuen Stück komplett neu aufgebaut: der Knopf flackerte und Klicks gingen verloren. Jetzt wird nur geändert, was
  sich wirklich ändert – fertige Absätze und Codeblöcke bleiben unberührt, beim wachsenden Block bleiben Kopfzeile und
  Knopf stehen. Aufgeklappt bleibt aufgeklappt, „Kopiert“ bleibt sichtbar, markierter Text bleibt markiert. Kopieren
  liefert beim noch wachsenden Block den bisherigen Inhalt.

### Code: eigene Anmutung, Ort als erster Schritt, Einführung
- Code hebt sich vom Chat ab: eigener ruhiger Farbton (`--lm-code`, hell und dunkel), die Seitenleiste nimmt ihn im
  Modus Code leicht an, „Neue Code-Session“ und der Schalter tragen ihn, die Liste ist etwas dichter.
- Startseite von Code: statt der Begrüßung „Woran arbeiten wir?“, darunter als Schritt 1 die Ortszeile (Art, Repo bzw.
  Zugang, Ordner und Branch in Monospace; Klick öffnet die Ordnerwahl), Schritt 2 ist das Eingabefeld.
- Kopfzeile einer Code-Session nennt den Ort wie eine Entwicklungsumgebung: „Code · notizen/llmm ⎇ main“.
- Einführung beim ersten Öffnen von Code (nur, wer noch keine Code-Session hat): was Code ist → Ort wählen → optional
  GitLab verbinden. Überspringbar, je Person und Gerät gemerkt, erneut über „Einführung in Code“ auf der Startseite.
  Der GitLab-Schritt entfällt, wenn der Admin GitLab sperrt (`code/options` markiert gesperrte Arten mit `gesperrt`).
  Nur in der Expertenansicht (die einfache Ansicht hat kein Code).

### Chat: bessere automatische Titel
- Das Titelmodell bekommt eine neue Anleitung mit guten und schlechten Beispielen, auch für diktierte, klein
  geschriebene Nachrichten mit Füllwörtern: konkreter Gegenstand statt Gattung, Überschrift statt Satz, das Anliegen
  der Person statt Einzelheiten der Antwort.
- Die Antwort des Modells wird gründlicher bereinigt: Vorspann („Hier ist ein Titel:“, „Klar!“), Aufzählungszeichen,
  Emojis, „Titel auf Deutsch:“, Angaben wie „(3 Wörter)“ und unvollständige Denkphasen fallen weg. Beschreibungen
  („Die Person möchte …“) und Titel ohne Gegenstand („Allgemeine Frage“) werden verworfen. Zu lange Titel werden an
  einer Wortgrenze ohne „…“ und ohne „und“/„nach“ am Ende gekürzt.
- Liefert das Modell nichts Brauchbares, versucht es LLMitMir beim nächsten Lauf noch einmal (höchstens zweimal je
  Stufe). Bisher blieb nach einer einzigen unbrauchbaren Antwort der Textanfang stehen.
- Der vorläufige Titel (und Rückfall ohne Modell) beginnt nicht mehr mit „ja also ähm kannst du mir mal …“, sondern
  mit dem Anliegen, groß geschrieben und an einer Wortgrenze gekürzt.
- Titel stehen in der Sprache, in der die Person schreibt, nicht mehr in der Sprache der Oberfläche (eine deutsche
  Frage bei englischer Oberfläche bekam bisher einen übersetzten englischen Titel). Die Oberflächensprache gilt nur
  noch, wenn die Nachrichten keine Sprache erkennen lassen.
- Als Vorbild für den Stil dienen nur noch richtige Titel anderer Chats, keine vorläufigen Textanfänge.
- Selbst umbenannte Chats bleiben unverändert.

### Code: Änderungen als Diff je Schritt und Antwort
- In Code-Sessions (und für Textdateien im Arbeitsbereich jedes Chats) zeigt der Verlauf jetzt, was das Modell an Dateien
  geändert hat: unter dem Werkzeugschritt je Datei Pfad und Zeilen +/−, aufklappbar zum Diff mit Zeilennummern; an der
  Antwort eine Karte „3 Dateien geändert +12 −4“ mit allen Dateien der Antwort (erste gegen letzte Fassung). Nur in
  der Expertenansicht.
- Erfasst: `code_write`, `code_edit`, `code_move`, `code_delete` (GitLab und Nextcloud, auch Konfliktkopien) und
  `chatfiles.save`. Scheitert der GitLab-Commit, sagt die Karte das.
- Grenzen: Text bis 300 KB je Fassung, 400 Diff-Zeilen je Datei, 2000 je Schritt bzw. Antwort, 60 Dateien; Binärdateien
  nur mit Größe. Neue Felder `diff` (Werkzeugschritt) und `changes` (Antwort) liegen an der Nachricht und gehen nie an
  ein Modell; keine eigene Ablage.

### Session Rail: Abschnitt „Dateien“ im Chat
- Im normalen Chat zeigt die Session Rail (rechts) jetzt alle Dateien des Chats: hochgeladene, vom Modell erstellte und
  geänderte, neueste oben, je Eintrag Name, Art, Zeit und Größe. Ein Klick öffnet die Datei im Betrachter (mit
  Herunterladen). Die Liste entsteht aus den Anhängen und den Dateischritten im Verlauf und der Dateiliste des
  Arbeitsbereichs; was dort inzwischen fehlt, steht nicht mehr da. Der Code-Modus behält seinen bisherigen Abschnitt.

### Chat: vom Modell erstellte Dateien sind im Verlauf anklickbar
- Legt das Modell eine Datei an (`file_write`, `werkbank_fetch`, Download per `speichern_als` bei Nextcloud, HTTP und
  Code-Ordner, Mail-Anhänge), zeigt der Werkzeugschritt jetzt eine Dateikarte mit Name und „erstellt“ oder „geändert“.
  Ein Klick öffnet die Datei im Betrachter (wie bei hochgeladenen Dateien), mit Herunterladen. In der einfachen Ansicht
  stehen die Karten unter der Antwort.
- Bisher stand im Verlauf nur ein JSON-Text im aufklappbaren Schritt; der Name war weder Link noch Karte.
- Nennt die Antwort eine Datei dieses Chats im Text (`bericht.md`, `/workspace/daten/zahlen.csv`), wird der Name zum Link.
  Code, Codeblöcke und vorhandene Links bleiben unverändert; verlinkt werden nur Dateien, die im Arbeitsbereich dieses
  Chats liegen.
- Neu im Werkzeugschritt: Feld `files` (Name, Art, Größe; nur im Chat des Nutzers, geht nie an ein Modell) und `aktion`
  im Ergebnis von `file_write`/`werkbank_fetch`. Ältere Chats zeigen die Karten ebenfalls (Name aus dem Ergebnis).

### Spracherkennung: schneller fertig im Gespräch und beim Diktat
- Sprachgespräch: Seit dem Sparen von Zwischenabschriften (2.4.0, Limits des Anbieters) fiel oft gerade die an der letzten
  Sprechpause weg. Dann wartete LLMitMir die volle Pause ab und schickte erst danach die Aufnahme – und ein fertig
  klingender Satz konnte die Pause nicht mehr abkürzen. Jetzt bietet das Mikrofon eine abgelehnte Zwischenabschrift
  nach 0,7 s Stille noch einmal an. Sie ersetzt die Abschrift am Ende (keine zusätzliche Anfrage, wenn danach nichts
  mehr gesagt wird) und liegt meist schon vor, wenn die Pause vorbei ist.
- Diktat: Stille am Anfang und Ende der Aufnahme wird abgeschnitten (0,4 s Rand bleiben; nur wenn deutlich leiser
  als die Sprache). Weniger Upload und weniger Audio für den Anbieter.
- Lange Diktate (über 4 Minuten): zwei Teile gleichzeitig statt nacheinander.

### Spracherkennung: Zeitmessung (Admin → Monitoring)
- Je Abschrift misst LLMitMir, wo die Zeit bleibt: Empfang der Aufnahme, eigene Drossel, Warten auf ein Limit des
  Anbieters, Zeit beim Anbieter (Übertragung, Erkennung, Antwort), Anzahl der Versuche und Gesamtzeit; der Browser
  meldet dazu, wie lange er die Aufnahme aufbereitet hat. Im Log eine Zeile je Abschrift auf Stufe „debug“, ohne Text.
- *Admin → Monitoring* zeigt „Tempo der Spracherkennung“: Median und 95-%-Wert der letzten 200 Abschriften, Anteil
  des Anbieters, Anbieterzeit je Minute Audio und eine Einschätzung, ob der Anbieter oder LLMitMir bremst. Nur
  Zahlen, nur im Arbeitsspeicher (nach einem Neustart leer), keine Texte, keine Personen.
- Getrennt nach „Sprache fest“ und „automatisch“: Seit „Sprache beim Sprechen“ (Standard „Automatisch“) bekommt die
  Spracherkennung keine Sprache mehr vorgegeben und muss sie selbst erkennen. Die Übersicht zeigt, ob das Zeit kostet.

### GitLab: Projekte des Tokens auswählen
- Bei einem GitLab-Zugang wählt man jetzt die Projekte aus, die LLMitMir nutzen darf: unter *Plugins → Konnektoren* auf der
  Karte des Zugangs („Projekte wählen“) und im Einrichten-Schritt „Wofür darf der Zugang verwendet werden?“. Der Dialog lädt
  die Projekte des Tokens seitenweise, hat eine Suche und Mehrfachauswahl; Fehler (Token abgelehnt, Adresse falsch, Zeitlimit)
  stehen im Dialog mit „Erneut versuchen“.
- Gewählt = freigegeben: Die Code-Werkzeuge, die Ordnerwahl und der Seitenbereich lehnen ein anderes Projekt dieses
  Zugangs mit einer klaren Meldung ab. **Nichts gewählt = alle Projekte des Tokens** – bestehende Zugänge verhalten sich
  unverändert. Ein im Ordnerdialog neu angelegtes Projekt kommt bei aktiver Auswahl automatisch dazu.
- Der Auswahl-Dialog (`pickdialog.ts`) ist allgemein gebaut (Liste, Suche, Laden, Fehler, leer, Speichern) und schließt mit
  seinem Besitzer und bei Adresswechsel; spätere Konnektor-Vorlagen können ihn für andere Listen nutzen.
- Hinweis: Die Auswahl gilt für die Code-Werkzeuge. Ein allgemeiner HTTP-Aufruf mit demselben Token bleibt davon unberührt.

### Projekte: aufgeräumte Projektansicht
- Rechts standen bisher alle Einstellungen eines Projekts untereinander (Ordner, Farbe, Dateien, Lebensdauer, Datenklasse,
  Zugänge, externe Modelle, Skills, Modelle, Werkzeuge, Löschen). Jetzt zeigt die Seite rechts nur drei Karten:
  *Anweisungen* mit Vorschau (bearbeitet wird in einem eigenen Dialog), *Dateien* mit den zuletzt geänderten und
  *Einstellungen* mit dem, was vom Standard abweicht (z. B. „2 Zugänge, nur diese“, „Löscht nach 30 Tagen“).
- Alle übrigen Einstellungen stehen im Dialog *Projekt-Einstellungen* (Zahnrad im Kopf oder in der Karte), gegliedert wie
  die persönlichen Einstellungen: *Allgemein* (Farbe, Modelle, Standard-Ordner, Lebensdauer, Projekt löschen),
  *Zugänge & Skills*, *Werkzeuge & Freigaben*, *Datenschutz* (Datenklasse, externe Modelle). Nichts ist weggefallen.
- Links: Eingabefeld und die Chats des Projekts als ruhige Liste, angeheftete zuerst, dann die zuletzt benutzten; ab
  zehn Einträgen gekürzt. Die Anweisungen stehen nicht mehr als großes Textfeld unter der Liste.
- Name und Kurzbeschreibung sehen im Kopf aus wie Text und werden beim Anklicken zum Feld; die Projektfarbe erscheint
  als schmaler Streifen am Namen.
- Schmale Fenster (auch mit offener Seitenleiste): Eingabefeld, Karten, Chats untereinander.

### Konnektoren: neue Verbindung erscheint nur einmal, Namen zählen weiter
- Nach „Verbinden und prüfen“ stand eine neue Verbindung bis „Fertig“ doppelt auf der Seite: als Karte in der Liste
  (der Server legt sie schon an und meldet die Änderung) und als offenes Formular darunter. Die Liste lässt sie jetzt
  weg, solange das Formular offen ist.
- Der vorgeschlagene Name war „Name (Anzahl + 1)“ und konnte schon vergeben sein; der Server machte dann
  „GitLab (2) (2)“ daraus, und „Fertig“ schickte den alten Namen zurück. Jetzt schlägt die Seite den ersten freien
  Namen vor, der Server zählt eine vorhandene Nummer weiter („GitLab (3)“), und das Formular übernimmt den Namen des
  Servers. Die Grenze bei „(99)“ ist weg.

### Konnektoren: Verbindungen gruppiert, „Alle N anzeigen“
- Hat ein Konnektor mehr als vier Verbindungen, zeigt seine Karte unter *Plugins → Konnektoren* die ersten drei
  (nach Name, „GitLab (2)“ vor „GitLab (10)“) und darunter *Alle N anzeigen*. Verbindungen mit Warnung und solche mit
  offenem Formular bleiben immer sichtbar. Der Browser merkt sich, welche Gruppen ganz aufgeklappt sind.
- *Plugins → Zugänge → Zugänge von Konnektoren* zeigt die Zugänge nicht mehr als lange Liste, sondern je Konnektor als
  Gruppe: Kopf mit Name, Anzahl und *Zum Konnektor*, darunter dieselbe Kürzung.

### Konnektoren: beliebig viele Verbindungen je Konnektor
- Eine Person konnte einen Konnektor höchstens zehnmal verbinden. Die Grenze ist weg: Eigene Zugänge hatten nie eine,
  und weder Speicher noch Werkzeugliste des Modells wachsen davon nennenswert (die Werkzeuge gehören zum Konnektor, nicht
  zur Verbindung).

### Oberfläche: Unterfenster bleiben nicht mehr offen stehen
- Die Raumauswahl der Matrix-Verbindung (Plugins → Matrix → „Wählen“) hängt an `document.body` und gehörte zu keinem
  Popup: Verschwand die Karte oder das Einstellungs-Popup (Seitenwechsel, Zurück-Taste, Schließen), blieb sie über dem
  Chat stehen. Jetzt schließt sie mit ihrer Karte und bei jedem Adresswechsel, ein zweiter Klick öffnet keine zweite
  Instanz, und schließt der Browser sie von sich aus, räumt sie sich auf.
- Dasselbe gilt für das Prüf-Ergebnis eines Zugangs und für Rückfragen („… löschen?“, zählt als Abbrechen).

### Admin: Chatsuche verständlicher beschriftet
- Die Zahl unter *Weitere Dienste → Chatsuche* (Standard 5000) ist jetzt als Höchstzahl der **Chats** im Arbeitsspeicher
  beschriftet (Einheit „Chats“) und erklärt, was bei zu kleinem Wert passiert und welcher Bereich sinnvoll ist.
  Das Verhalten ist unverändert.

### Admin: Anbieter löschen
- Unter „Anbieter & Schlüssel“ hat jeder externe Anbieter (Foundry, Claude API) einen Löschen-Knopf mit Rückfrage. Er leert Endpunkt, Schlüssel und Modellliste, schaltet den Anbieter aus und entfernt, was an seinen Modellen hängt: Freigaben je Person, Preise, ein als Notfall gewähltes Modell, Modellgruppen-Zuordnungen und Einträge der Zulassungsliste. Der Anbieter selbst bleibt als leere Vorlage stehen und lässt sich neu einrichten; der Hauptanbieter ist nicht löschbar.

### Admin: Kontextauslastung leichter zu finden
- Die Seite „Kontextauslastung“ ist weiter ein eigener Punkt in der Admin-Seitenleiste (unter „Monitoring“); auf der Monitoring-Seite steht jetzt ein Verweis dorthin.
- Der Leerzustand erklärt, was zu tun ist: Zählung einschalten bzw. einen Chat mit einem lokalen Modell schreiben und aktualisieren.

### Doku und CI: Zielbild, ADR-0028, schnellere und stabile HA-Tests
- Neu `docs/ZIELBILD.md` (Vision, Prioritäten, Grundregeln) und ADR-0028 „Konnektor-Vorlagen statt fester Zugangsarten“
  (Status `vorgeschlagen`).
- CI: `habluetooth` ist für die HA-Tests unter Version 10 begrenzt; die HA-Tests bekommen je Test einen eigenen
  Konfigurationsordner und laufen parallel (`-n auto`).

## 2.8.2 – Korrekturen

### Seitenabruf: bei 404/410 Hilfe statt nur „HTTP 404“
- `web_fetch` meldete bei einer nicht vorhandenen Seite nur „Fehler: HTTP 404“; das Modell hatte die Adresse vorher
  geraten (die Websuche war gesperrt). Jetzt sagt die Meldung, dass es die Seite nicht gibt und Adressen nicht geraten
  werden sollen.
- Dazu ruft LLMitMir höchstens zwei Zusatzseiten derselben Website ab (nächsthöherer Pfad, dann Startseite; 8 Sekunden,
  höchstens 1 MB, gleiche Prüfungen wie jeder Abruf, kein anderer Server) und nennt bis zu zehn Links, deren Text oder
  Pfad zu Frage und Adresse passt. Die `sitemap.xml` wird nicht gelesen.

### Websuche: DuckDuckGo-Bot-Schutz (HTTP 202) wird abgefangen
- DuckDuckGo weist automatische Anfragen oft mit HTTP 202 oder einer Bestätigungsseite ab. Die Suche versucht es jetzt
  nach 1–3 Sekunden (zufällig) über die schlichte Seite `lite.duckduckgo.com/lite/` (eigener Parser, keine neue
  Abhängigkeit). Hilft auch das nicht, merkt sich LLMitMir die Sperre im Arbeitsspeicher und meldet in der folgenden
  Minute sofort, ohne weitere Anfragen an DuckDuckGo zu schicken.
- Die Meldung an das Modell sagt jetzt, was passiert ist, dass es nicht erneut oder umformuliert suchen und keine
  Adressen raten soll, und dass es der Person die Sperre nennen kann.
- Admin-Bereich „Weitere Dienste“ → Websuche: Hat DuckDuckGo in den letzten sechs Stunden blockiert, steht dort ein
  Hinweis mit Anzahl und Empfehlung SearXNG.

### Doku: Architekturentscheidungen 0023–0027
- Neu `docs/adr/` mit Übersicht (`README.md`) und fünf ADRs zur KI-Strategie: Geltungsbereich der Richtlinien und
  Bestandsdaten (0023), Datenklassen und Modellwahl (0024), Gruppen-Policy und Rechte-Rollen (0025), Protokoll –
  Integrität, Fristen, Löschung (0026), Vertrauensgrenze und Vier-Augen-Freigabe (0027).
- Alle fünf stehen auf `vorgeschlagen`; sie werden mit der Freigabe dieses Merge Requests angenommen. Offen bleiben
  laut Protokoll vom 16.12.2026 die Bestandsdaten (0023) und der Vier-Augen-Weg (0027).

## 2.8.1 – Korrekturen

### Modellzulassung: Wechsel im laufenden Lauf
- Die Zulassungsliste gilt jetzt auch, wenn das Modell mitten im Lauf wechselt (von Hand, bei Last oder durch einen
  Prüfpunkt): Ein nicht zugelassenes Modell wird abgelehnt, der Lauf bleibt beim bisherigen Modell.

### Sprachen: Rechte-Rollen und Datenklasse auf Englisch
- Die Hinweise „… brauchen die Rechte-Rolle „Erweitert““ und die Meldungen der Datenklasse haben eine englische Fassung;
  der i18n-Test prüft jetzt auch `modellzulassung.py`, `datenklasse.py` und `rechte.HINWEIS`.

### Doku
- Modellzulassung, Datenklasse und Rechte-Rollen stehen in `docs/FUNKTIONEN.md`.

### Exchange: unbekannte Mail-Kennung nach einem Neustart
- Kennungen wie „mwpvfliu“ liegen nur im Arbeitsspeicher (ADR-0019). Nach einem Neustart oder Neuladen von LLMitMir
  zwischen `mail_list` und `mail_read` kannte das Werkzeug sie nicht mehr und meldete nur „unbekannt“; das Modell
  wich daraufhin auf ein eigenes Skript mit Zugangsdaten aus.
- Jetzt lädt das Werkzeug die Ansicht selbst neu (zuletzt gelistete Ordner, Posteingang, Gesendete, übrige Mailordner,
  höchstens sechs Ordner mit je 50 Mails, einmal je Minute und Konto) und löst die Kennung dann auf. Nichts kommt auf
  die Platte. Gilt für `mail_read` (auch mit Anhängen), `mail_change` und Ordner-Kennungen.
- Bleibt die Kennung unbekannt, sagt die Meldung warum (z. B. „seit der Liste vermutlich neu gestartet“) und dass das
  Modell nicht auf eigene Skripte oder die Werkbank mit Zugangsdaten ausweichen soll.

### Code-Ordner (GitLab): selbst angelegte Dateien lassen sich überschreiben
- `code_write` auf eine Datei, die das Modell in einer früheren Antwort desselben Chats selbst angelegt hatte, endete mit
  „gibt es schon. Erst mit code_read lesen …“: Nach dem eigenen Commit vergaß der Chat den Stand der Datei.
- Jetzt gilt der Stand nach dem eigenen Commit (volle Commit-ID) als gelesen. Ändert jemand anders die Datei, stimmt er
  nicht mehr und die Konfliktkarte greift wie bisher. Gelöschte, verschobene und als Konfliktkopie gesicherte Dateien
  bleiben „unbekannt“. Die Fehlermeldung nennt jetzt auch, dass die Datei in diesem Chat noch nicht gelesen ist.
- Nextcloud war nicht betroffen (der ETag wird direkt nach dem Schreiben gemerkt).

### Werkzeugaufrufe: fehlende Pflichtfelder werden benannt
- Neu `toolargs.py`: Vor jedem Werkzeug prüft der Agentenlauf die Pflichtfelder aus dem Schema. Fehlt eins, kommt
  „Pflichtfeld „befehl“ fehlt. Gesendet: command, timeout_s. …“ statt einer irreführenden Meldung wie „leerer Befehl“
  (Werkbank mit `command` statt `befehl`).
- Ein kleiner fester Satz englischer Namen für deutsche Pflichtfelder (`command`/`cmd` → `befehl`, `path` → `pfad`,
  `source` → `quelle`, `question` → `frage`) wird übernommen, aber nur eindeutig: Ziel ist ein fehlendes
  Pflichtfeld, der englische Name steht nicht im Schema, und es wurde nur ein solcher Name gesendet.

### Mail: Ordnernamen großzügiger auflösen
- „Gesendete“ statt „Gesendete Elemente“ ließ `mail_search` scheitern, obwohl der Ordner eindeutig war. Ordnernamen werden jetzt
  auch über bekannte Spezialordner (Gesendet/Sent, Posteingang/Inbox, Entwürfe/Drafts, Papierkorb/Gelöschte Elemente/Trash,
  Junk/Spam, Archiv – Deutsch und Englisch, Einzahl und Mehrzahl; bei IMAP zuerst über das Flag) und über ein eindeutiges
  Wortpräfix des letzten Segments gefunden. Bei mehreren Treffern bleibt es bei „mehrdeutig“, es wird nie geraten.
- Die Antwort nennt bei Exchange jetzt den tatsächlich verwendeten Ordnerpfad. Die Fehlermeldung sortiert „Ähnliche Pfade“
  (Präfix- und Teilwort-Treffer zuerst) und verweist auf `mail_folders`.
- Die Alias-Listen stehen gebündelt in `mailbox.SPECIAL`.

### Session Rail: Icons nicht mehr doppelt
- Bei offener Session Rail standen ihre Reiter (Session, Umgebung, Dateien, Editor) zweimal da: in der Kopfzeile der Rail
  und links daneben in der Kopfzeile des Chats. Links steht jetzt nur noch, was es in der Rail nicht gibt (⋯-Menü);
  bei geschlossener Rail wie bisher der Knopf zum Öffnen.

## 2.8.0 – Rechte-Rollen

KI-Strategie P0.23 (#11). Für Nutzer ändert sich nichts, solange die Gruppen-Policy aus ist (Standard).

### Governance: Rollen, die Funktionen freischalten
- Neu `rechte.py`: Rechte-Rollen „Nutzung“, „Erweitert“, „Freigabe“, „Admin“ und „Datenschutz/Audit“. Sie sind getrennt
  von den Rollen im Organisationsbaum, die weiterhin keine Rechte geben (ADR-0013, ADR-0025).
- „Nutzung“ hat jede Person mit Zugriff, „Admin“ kommt aus Home Assistant. Admins vergeben „Erweitert“, „Freigabe“ und
  „Datenschutz/Audit“ je Person, je Einheit oder für alle. Leitungen bekommen keine Rollen ihrer Einheit. Jede Änderung
  steht im Zugriffsprotokoll; „Datenschutz/Audit“ kann man sich nicht selbst geben.
- Ist die Gruppen-Policy eingeschaltet, sind ohne „Erweitert“ Code-Sessions, geplante Aufgaben und die Werkbank gesperrt,
  mit einem Hinweis, wer helfen kann.
- WS-Befehle `governance/rechte/get`, `governance/rechte/save` und `governance/rechte/meine`. Die Admin-Oberfläche folgt.
- „Freigabe“ ist vorerst nur eine Rolle; der Vier-Augen-Weg kommt mit einem eigenen Paket.

## 2.7.0 – Gruppen-Policy: Datenmodell und Berechnung

KI-Strategie P0.21 (#9). Für Nutzer ändert sich nichts: Die Policy ist standardmäßig aus, und noch setzt kein Paket
ihre Werte durch.

### Governance: wirksame Policy je Person, Projekt und Aufgabe
- Neu `gruppenpolicy.py`: eine Policy je Einheit des Organisationsbaums (Team, Gruppe) und eine Standard-Policy für
  Personen ohne Einheit. Felder: erlaubte Modelle, erlaubte Werkzeuggruppen, Pflicht „nur lesen“ je Werkzeuggruppe,
  erlaubte Ziel-Domains, maximale Freigabedauer, Standard-Lebensdauer und maximale Modellaufrufe je Chat.
- `wirksam(cfg, person, projekt, aufgabe)` rechnet die geltende Policy. Gehört eine Person mehreren Einheiten an
  (Team und Gruppe darüber, geleitete Einheiten), gilt je Feld die strengste Regel. Projekt und Aufgabe können nur
  verschärfen; lockern geht nur über eine Ausnahme des Admins je Projekt, mit Grund und optional befristet.
- Ohne eingeschaltete Policy gibt es keine Vorgaben (ADR-0023). Die Einstellungen liegen in der Admin-Konfiguration
  unter `governance` → `gruppenpolicy`; die Admin-Ansicht folgt mit P0.22.

## 2.6.0 – Datenklasse an Konnektor, Zugang und Projekt

Teil der KI-Strategie (#5). Ohne Gruppen-Policy ändert sich am Verhalten nichts.

### Datenklasse: Konnektoren, Zugänge und Projekte tragen eine Klasse
- Neu `datenklasse.py` mit drei Klassen (öffentlich, intern, vertraulich+) und dem Merkmal „personenbezogen“.
- Der Admin legt Klasse und Merkmal am Konnektor fest; Zugänge eines Konnektors erben sie. Eigene Zugänge wählen ihre
  Klasse selbst. Neue Projekte beginnen mit „intern“, geplante Aufgaben erben die Klasse ihres Projekts.
- Was noch keine Klasse hat, gilt vorerst als „intern“ (Annahme, noch nicht abgestimmt). Gespeicherte Daten werden
  dafür nicht umgeschrieben.
- Ist die Gruppen-Policy aktiv, braucht ein neuer Konnektor eine Klasse. Die Klasse wirkt noch nicht auf die
  Modellwahl; das kommt mit P0.4.

### Oberfläche: Feld „Datenklasse“
- Admin → Zugänge & Konnektoren: Im Konnektor wählt der Admin Datenklasse und „personenbezogen“; die Kachel zeigt
  die Klasse.
- Zugang: Eigene Zugänge haben eine Karte „Datenklasse“ mit Auswahl und Schalter „personenbezogen“. Zugänge eines
  Konnektors zeigen die geerbte Klasse ohne Auswahl.
- Projekt: Karte „Datenklasse“ in den Projekteinstellungen; „nicht festgelegt“ gibt es nur, solange nichts gewählt ist.
- Englische Texte für die Felder und die Meldungen der Datenklasse.

## 2.5.0 – Modellklasse von Hand und Zulassungsliste

KI-Strategie (#4). Solange der Admin nichts einträgt und die Liste aus ist, ändert sich nichts.

### Modelle: Klasse lokal, extern oder unklar, vom Admin festgelegt
- Neu `modellzulassung.py`: Für jedes Modell legt der Admin fest, ob es lokal läuft, extern oder ob das unklar ist.
  Geraten wird nichts; `unklar` gilt wie `extern` (Freigabe je Person, Zustimmung, gesperrte Zugänge und Projekte).
  Meldet der Anbieter ein Modell als extern, bleibt es extern, auch wenn der Admin „lokal“ eingetragen hat.
- Zulassungsliste, abschaltbar und standardmäßig aus: Eingeschaltet sind nur zugelassene Modelle wählbar, auch für die
  automatische Wahl, geplante Aufgaben und den Notfall-Wechsel. Neue Modelle sind bis zur Freigabe nicht zugelassen.
  Ein Lauf mit einem nicht zugelassenen Modell bricht mit Grund ab. Zur Freigabe gehören Klasse, Herkunft und
  Hosting-Ort, dazu optional Lizenz und Link zur Modellkarte. Einschalten geht erst, wenn mindestens ein angebotenes
  Modell zugelassen ist, und nur mit Bestätigung.
- Admin-Befehle `governance/modellzulassung/get`, `…/modell`, `…/entfernen` und `…/schalten`; jede Änderung steht
  im Zugriffsprotokoll. `…/entfernen` setzt ein Modell wieder auf „nicht festgelegt“; bei eingeschalteter Liste
  bleibt mindestens ein angebotenes Modell zugelassen.

### Admin: Bereich „Modellzulassung“
- Neu im Admin-Bereich: alle Modelle mit wirksamer Klasse (lokal, extern, unklar), Zulassung und Hinweis, wenn der
  Anbieter ein als lokal eingetragenes Modell als extern meldet. Ein Klick öffnet Klasse, Herkunft, Hosting-Ort,
  Lizenz, Modellkarte und Zulassung; gespeichert wird mit „Speichern“. „Eintrag entfernen“ setzt alles zurück.
- Schalter „Nur zugelassene Modelle wählbar“ mit Rückfrage beim Ein- und Ausschalten; beim Einschalten nennt die
  Rückfrage, wie viele Modelle danach gesperrt sind.
- Englische Texte für den Bereich und die Meldungen der Modellzulassung.

## 2.4.1 – Prüfpunkte im Agentenlauf

Grundlage für die KI-Strategie (#3). Für Nutzer ändert sich nichts.

### Governance: Prüfungen lassen sich einhängen, ohne den Agentenlauf zu ändern
- Neu `governance.py` mit vier Prüfpunkten: `vor_modell` (vor jedem Modellaufruf), `vor_werkzeug`, `vor_ausgang`
  (Werkzeuge mit Ziel im Netz) und `nach_werkzeug` (Ergebnis vor dem Kürzen). Prüfungen melden sich dort an und
  entscheiden erlaubt, fragen, gesperrt oder umleiten, jeweils mit Grund. Die strengste Entscheidung gewinnt. Eine
  fehlerhafte Prüfung sperrt (fail closed).
- Chat, Code/Cowork, Gespräch, geplante Aufgaben, Kachel-Läufe und Teilaufgaben laufen über dieselben Punkte.
  Ablehnungen erscheinen wie bisher als „abgelehnt“ mit Grund und stehen im Zugriffsprotokoll.
- Noch ist keine Prüfung angemeldet. Das Verhalten bleibt gleich. Wie man eine Prüfung einhängt, steht in
  `docs/ENTWICKLUNG.md` („Prüfung einhängen“). Admin-Einstellungen der Prüfungen kommen unter den Schlüssel
  `governance`, ihre Websocket-Befehle in `ws_governance.py`.

## 2.4.0 – LLMitMir Code, Matrix, Nachricht schreiben, lange Chats verdichtet

Aus Cowork wird **LLMitMir Code**: Code-Sessions arbeiten direkt in GitLab- oder Nextcloud-Ordnern, auch in mehreren
zugleich, und laufen auf Wunsch im **Auto-Modus**, in dem ein Wächter Heikles weiter nachfragen lässt. **Matrix** kommt
als Konnektor dazu (lesen, suchen, nach Freigabe senden, auch in verschlüsselten Räumen). **Nachricht schreiben** lernt
den eigenen Schreibstil und sendet nur noch über das Popup. Lange Chats werden **verdichtet** statt still gekürzt, und
die Session Rail im Split-Screen zeigt, was im Kontext steckt. Neu sind außerdem Rollen & Teams mit rollenbasierten
Skills und Pflichtaufgaben, Standard-Skills und Slash-Befehle, Modellgruppen, Sektionen und Hintergründe in der
Seitenleiste, die globale Suche, Auto-Save mit „Rückgängig“ und Einstellungen und Admin als Popup. Uploads zeigen ihren
Fortschritt und sind bei großen Dateien schneller. Exchange kommt mit weniger Anfragen aus und gibt dem Modell kurze
Kennungen statt langer IDs („Id is malformed“ ist behoben). Die Werkbank kopiert nur noch neue oder geänderte Dateien;
der Werkbank-Dienst selbst ist unverändert.

### Werkbank: Chatdateien werden nicht mehr bei jeder Antwort neu kopiert
- Bisher ging bei jeder Antwort, die die Werkbank nutzt, jede Datei des Chats (und der Skills und des Projekts) erneut
  nach `/workspace/` – eine 187-MB-Datei also jedes Mal, und dabei komplett in den Arbeitsspeicher gelesen.
- Jetzt merkt sich LLMitMir je Chat, was schon in der Sandbox liegt (Größe und Änderungszeit der Quelle), und kopiert
  nur Neues oder Geändertes (`wbsync.py`). Löscht ein Befehl eine Datei oder startet der Container neu, wird sie
  wieder kopiert; ist die Auflistung der Sandbox nicht lesbar, wird im Zweifel alles kopiert.
- Dateien gehen in Stücken von 1 MB an die Werkbank statt ganz im Arbeitsspeicher (`werkbank_push` ebenso). Der
  Werkbank-Dienst selbst ist unverändert.

### Abhängigkeit: DOMPurify 3.5.1
- Das Frontend nutzt jetzt DOMPurify 3.5.1 statt 3.4.17. Die Sicherheitshinweise GHSA-qm7q-q8h9-jg8q und
  GHSA-hrxw-jjj6-2g2j betreffen Versionen bis 3.4.18 mit der Option `SAFE_FOR_TEMPLATES`. LLMitMir nutzt diese Option
  nicht, die Aktualisierung schließt die Lücke trotzdem vorsorglich.

### Exchange: kurze Kennungen statt langer IDs – kein „Id is malformed“ mehr
- Kleinere Modelle schrieben die rund 150 Zeichen langen EWS-ItemIds aus `mail_list` ab und ließen dabei den sich
  wiederholenden Mittelteil weg. Exchange antwortete auf `mail_read` dann oft mit „Nachricht lesen fehlgeschlagen:
  Id is malformed“.
- Das Modell sieht jetzt kurze Kennungen (`uid`, `ordner_id`, `item_id`, z. B. `m4k2q7xa`) bei `mail_list`,
  `mail_read`, `mail_folders`, `ews_events` und `ews_contacts` (`ewsids.py`). LLMitMir bildet sie je Konto auf die
  echte ID ab, nur im Arbeitsspeicher; sie sind stabil und entstehen nach einem Neustart beim nächsten Auflisten neu.
- Eingaben dürfen kurze Kennung oder volle ID sein. Unbekannte Kennungen und verstümmelte IDs (Längenangabe passt
  nicht zum Inhalt) gehen nicht mehr an Exchange; stattdessen kommt „Kennung … unbekannt – mail_list erneut aufrufen“.
  `ews_save` holt den ChangeKey immer selbst. IMAP bleibt unverändert.

### Hochladen: Fortschritt, Abbrechen, schneller bei großen Dateien
- **Fortschritt sichtbar**: Am Eingabefeld (auch in der einfachen Ansicht) und bei Projekt- und Skill-Dateien steht
  während des Uploads Dateiname, Balken und „Lädt hoch … 42 % (78 von 187 MB)“ mit *Abbrechen*. Senden ist so lange
  gesperrt. Bisher lief ein Upload von 187 MB minutenlang ohne jede Anzeige.
- **Fehler bleiben stehen**: Zu groß, Netz weg oder ein Serverfehler erscheinen am Eingabefeld, bis man sie schließt;
  Text und Anhänge stehen danach wieder im Eingabefeld. Scheitert der Upload für einen neuen Chat, wird der leere Chat
  wieder entfernt. Dateien über 400 MB meldet die Oberfläche sofort beim Anhängen, nicht erst nach dem Hochladen.
- **Schneller**: Große Dateien gehen weiter in Teilen von 768 KB (Proxys mit 1-MB-Grenze), aber bis zu vier Teile
  gleichzeitig. Der Server legt jedes Teil einzeln ab und setzt die Datei beim letzten Teil nach Index zusammen
  (`uploadparts.py`). Fehlt ein Teil, gibt es einen Fehler statt einer kaputten Datei; ein wiederholtes Teil wird nicht
  mehr doppelt angehängt. Liegengebliebene Teile abgebrochener Uploads räumt der Server nach einem Tag weg. Ältere
  Oberflächen (alles nacheinander) funktionieren weiter.
- **Zu groß für einen Ordner**: Überschreitet eine Datei die Grenze je Datei in einem GitLab- oder Nextcloud-Ordner
  (Admin → Code, Standard 50 MB), nennt die Meldung die Grenze und sagt, dass die Datei im Chat zum Herunterladen
  bleibt – ohne Verweis auf die Nextcloud (dort gilt dieselbe Grenze) und ohne Vorschlag, lokal zu klonen. Mit
  Werkbank erfährt das Modell zusätzlich, dass die Datei unter `/workspace/` liegt: dort entpacken oder umwandeln und
  nur Ergebnisse unter der Grenze in den Ordner schreiben.

### Seitenleiste und Layout: Rückmeldungen aus Safari
- **Eingabefeld** (Chat, Projekte): lässt sich leer nicht mehr seitlich oder senkrecht schieben; es scrollt nur, wenn
  der Text höher als 40 % des Fensters ist, und passt seine Höhe schon beim ersten Zeichnen an.
- **Eingeklappte Seitenleiste**: Der Einklapp-Knopf in der Leiste ist weg (aufgeklappt wird über den Menü-Knopf im
  Hauptbereich). Profilbild, Admin und Einstellungen bleiben unten. Ein Sammelpunkt zeigt, ob ein Chat läuft, wartet
  oder Neues hat.
- **Menüs aus der Seitenleiste** (Farbe, Hintergrund einer Sektion) liegen über dem Chatbereich statt darunter.
- **Status-Punkte** etwas kleiner (7 px) und mit fest reservierter Spalte, auch in einer schmalen Leiste.
- **Schmale Leiste**: Der Schalter Chat | Code rutscht in eine zweite Zeile, statt über dem Schriftzug zu liegen.
- **Farbmarke eines Chats**: dünner senkrechter Balken am linken Rand der Zeile statt Punkt vor dem Titel.
- **„Nachricht schreiben“** steht nicht mehr in der Seitenleiste; das Popup gibt es weiter an Chat-Antworten und Mails.
- **Schalter Chat | Code** schaltet beim ersten Klick um, auch aus einer offenen Code-Session heraus (vorher stellte
  er sich zurück, und man landete erst auf der Startseite).
- **Code-Session**: Bei geschlossenem Seitenbereich zeigt die Kopfzeile nur das Symbol der Session Rail; Umgebung,
  Dateien und Editor erst bei offenem Bereich.
- **Englisch**: amerikanische Schreibweise (*Color*, *Gray*, *center*, *organization*, *analyze*, *canceled* …).

### Kontext-Popup schlanker, Nutzung ausführlicher, Dateiansicht mit Escape und endlosen PDFs
- Das Popup am Eingabefeld ist schmaler und ohne die beschreibenden Sätze unter „Kontext“ und „Modellaufrufe“. Oben rechts
  führt „Nutzung ›“ in jedem Chat zu Einstellungen → Nutzung.
- Neuer Schalter „Mehr Zahlen“ / „Weniger Zahlen“ im Popup (dieselbe Einstellung wie „Genaue Zahlen anzeigen“). Mit mehr
  Zahlen steht auch der Verbrauch des ganzen Chats (Anfragen, Tokens) darin.
- Einstellungen → Nutzung zeigt Limits, Anfragen und Tokens immer genau. Neu: „Limit deines Anbieters“ – LLMitMir zeigt
  das Limit des Schlüssels (z. B. bei SAIA), wenn der Anbieter es in den Antwort-Kopfzeilen `x-ratelimit-*` mitschickt,
  und sagt sonst klar, woher es käme (nichts wird geraten).
- Dateiansicht: Escape schließt sie. PDFs zeigen alle Seiten untereinander (endloses Scrollen); eine Seite lädt erst, wenn
  sie fast sichtbar ist.

### Popup „Nachricht schreiben“: größer, nebeneinander, Stände, Signaturen
- **Größer:** Das Textfeld ist höher; zieht man es größer, wächst das Popup mit, bis es an den Fensterrand stößt – das
  Textfeld ragt nie mehr über das Popup hinaus.
- **Nebeneinander** (ab 1000 px Breite, Knopf oben): links Felder, Prompt und Stände, rechts der Text, der gesendet wird.
  Der Browser merkt sich die Wahl; auf dem Handy bleibt es untereinander.
- **Überarbeiten:** Steht schon ein Text da, verbessert das Modell ihn mit dem Prompt (auch im freien Popup; der Knopf
  heißt dann „Überarbeiten“). Es bekommt dafür den Verlauf des Ursprungschats (nur Text, höchstens 6000 Zeichen). Das
  bleibt ein einzelner Modellaufruf im Hintergrund – kein Chat wird angelegt oder gespeichert.
- **Stände:** *Vorheriger/Nächster Stand* gehen mehrstufig durch die Entwürfe; eigene Änderungen dazwischen werden selbst
  zu einem Stand und gehen nicht verloren.
- **Signaturen (nur E-Mail):** wählen, anlegen, bearbeiten, löschen; je Person gespeichert, auf Wunsch Standard je
  Mail-Zugang (`message/signatures`). Die Signatur steht sichtbar unter dem Text und wird beim Senden angehängt; das
  Modell sieht sie nicht und schreibt dann keinen eigenen Gruß; Platzhalter wie „[Vorname]“ vermeidet es.
  Outlook-Signaturen liefert EWS nicht verlässlich, daher keine Übernahme.
- **Rückgängig nach dem Senden:** 5 statt 10 Sekunden.

### Standard-Skills und Slash-Befehle (ADR-0022)
- **Befund:** Die Skill-Auswahl am Projekt wirkte nur zusammen mit „Nur diese Skills anbieten“ und filterte dann nur das
  Skill-Verzeichnis; geladen wurde nie etwas von selbst.
- **Standard-Skills:** *Einstellungen → Plugins → Skills* hat je Skill den Schalter *Bei jedem Chat laden*. Die Projektkarte
  „Skills“ hat zwei Abschnitte: *Verfügbar* (oben im Verzeichnis, „für dieses Projekt“) und *Bei jedem neuen Chat geladen*.
- Geladene Skills merkt sich der Chat; ihr Text steht bei jeder Anfrage im Systemprompt (höchstens 5 Skills und
  30 000 Zeichen), übersteht das Zusammenfassen und erscheint in der Session Rail unter *Fest geladen* (mit Entfernen) und
  im Kontext-Popup unter „Skills“. Rechte wie bisher (Projekt, intern/extern, Prüfung, Verbindungen).
- **Slash-Befehle im Eingabefeld** mit Vorschlagsliste beim Tippen von „/“: `/skill`, `/compact`, `/ordner` (Code),
  `/modell`, `/neu`, `/usage`, `/hilfe` (auch englisch). Sie laufen nur in der Oberfläche; anderer Text mit „/“ geht normal.
  Angezeigt wird der Name in der Sprache der Oberfläche (englisch `/model`, `/new`, `/help` …).
- Im neuen Chat stehen die Standard-Skills als Chips am Eingabefeld und lassen sich für diesen Chat abwählen.

### Chat-Logik: Verdichten wirkt sichtbar, Grenzen der Teilaufgaben, Titel, Ordner während eines Laufs
- **Session verdichten** (vorher „Session zusammenfassen“, englisch *Compact session*): Kontext-Ring und Session Rail
  zeigen die neue Füllung sofort – vorher stand bis zur nächsten Antwort die alte Messung da, als hätte es nichts
  gespart. Eine von Hand verdichtete Fassung gilt jetzt immer, auch wenn das Modell später einen größeren Kontext meldet
  oder auf ein größeres gewechselt wird. Einstellung und Popups sprechen einheitlich vom Verdichten.
- **Gleichzeitige Teilaufgaben**: Eine höhere Grenze (z. B. 3 → 10) gilt sofort – vorher liefen weiter nur so viele wie
  zuvor, weil ein frei werdender Platz nur an die nächste Wartende weiterging.
- **Teilaufgaben je Lauf**: Die Grenze (Standard 8) zählt je Nachricht der Person, auch bei Zwischenprompts. Das Modell
  kennt sie vorab, und die Meldung an der Grenze sagt, was zählt und wie es weitergeht.
- **Chat-Titel**: Auch Chats mit externen Modellen (z. B. nur DeepSeek oder Gemini) bekommen einen Titel vom Modell
  statt des abgeschnittenen Textanfangs. Interne Titelmodelle orientieren sich an den Titeln ähnlicher Chats;
  zusammengehörige Teilaufgaben bekommen einen gemeinsamen Anfang („Welle 1 – …“).
- **Code**: Ordner wählen, hinzufügen und entfernen geht auch, während eine Antwort oder Teilaufgaben laufen.

### Matrix: Verschlüsselungspakete einzeln, klare Meldung, wenn sie fehlen
- Im offiziellen Home-Assistant-Docker-Image ist `matrix-nio` schon ohne Extras installiert. Home Assistant prüft dann
  nur den Paketnamen und installiert die Pakete aus `matrix-nio[e2e]` nie – die Einrichtung brach mit „Unknown error“ ab.
  Das Manifest nennt sie jetzt einzeln: `vodozemac`, `peewee`, `cachetools`, `atomicwrites`.
- Fehlen sie trotzdem, sagt LLMitMir das klar („… fehlen die Pakete für verschlüsselte Matrix-Räume …“), und zwar schon
  beim Start der Anmeldung, bevor man sich im Browser anmeldet und Kennwort und Sicherheitsschlüssel eingibt. Ebenso
  beim Einrichten (eine bestehende Verbindung bleibt dann erhalten), Entsperren, in den Werkzeugen und bei der Prüfung
  auf der Seite „Zugänge“ (`matrix_client.require_encryption`).
- Die Meldung hat eine englische Fassung (`locales/en.json`); ein Test hält sie aktuell (nächtliche Prüfung 04.12.2026).

### Code statt Cowork: letzte alte Texte (ADR-0016)
- Sichtbare Texte sagen jetzt überall *Code* bzw. *Code-Session*: Hinweis vor einem Neustart, Nachtzugriffe im
  Protokoll-Bericht, Denkaufwand „Wie bisher“, ältere Einträge im Zugriffsprotokoll, Werkzeugbeschreibungen für die
  Modelle, Werkbank-Anleitung und Doku. Veraltete englische Übersetzungen mit „Cowork“ sind entfernt.
- Interne Schlüssel bleiben (`cowork` als frühere Art, `KIND_COWORK`, `COWORK_GROUPS`), damit alte Chats und
  Protokolleinträge weiter gelten. „Claude Cowork“ (Produkt von Anthropic) in der Anleitung für den Claude-Prompt bleibt.
- Neuer Test `tests/test_cowork_texte.py` meldet neue sichtbare „Cowork“-Texte.

### Exchange: Takt schon vor der ersten Bremse, 0 Treffer sind eine Antwort
- **Startbudget je Konto**: Bis Exchange zum ersten Mal bremst, gelten 105 s Serverzeit je 5 Minuten (aus den Werten
  eines gemessenen Servers: Vorrat 300 s, Aufladung 0,5 s je Sekunde, 30 % Puffer). Normale Aufgaben brauchen 5–10 s
  und merken nichts; eine Schleife wird gebremst, bevor der Vorrat leer ist und Exchange das Konto sperrt. Gelerntes
  Budget bleibt darunter und tastet sich höchstens bis zum Startbudget wieder hoch.
- **0 Treffer in der Volltextsuche**: Das Ergebnis sagt dem Modell, dass das belastbar ist und es nicht mit anderen
  Schreibweisen weitersuchen soll (auch im Systemprompt). ADR 0019 ist um die Werte und die Rechnung ergänzt.
- **Zusammenfassungen vieler Mails** haben eine feste Form: oben zwei, drei Sätze zum Stand, dann eine Zeile je
  Ereignis (Datum – wer – was), am Ende Offenes und nächste Schritte.

### Matrix: Einrichtung schneller, mit Fortschritt
- **Schlüssel aus der Sicherung in einem Rutsch**: LLMitMir speichert die Raumschlüssel jetzt in einer Transaktion statt
  jeden einzeln. Ohne Netz gemessen: 3000 Schlüssel brauchen 1 s statt 35 s. Das läuft in einem eigenen Thread,
  Home Assistant bleibt währenddessen bedienbar. Schlägt das Speichern fehl, bleibt nichts halb übernommen.
- **Fortschritt statt nur „Richte ein …“**: Die Einrichtung zeigt ihre Schritte (Tresor anlegen, Gerät bestätigen,
  Schlüsselsicherung laden, Schlüssel übernehmen mit „n von N“).

### Nachrichten nur über das Popup senden (ADR 0020)
- **„Sende … an …“ öffnet das Popup**: Ruft das Modell `mail_send` oder `matrix_send` auf, öffnet sich „Nachricht
  schreiben“ von selbst mit seinem Entwurf (auf dem Gerät, das den Chat zeigt). Gesendet wird nur, wenn die Person dort
  *Annehmen + Versenden* drückt (10 s *Rückgängig*); das Modell erfährt, ob gesendet, bearbeitet gesendet oder verworfen.
- Die Karte im Chat hat nur *Nachricht öffnen* und *Verwerfen*; mit ✕ geschlossen, wartet die Nachricht dort. Anhänge des
  Modells stehen fest im Popup und gehen mit.
- **Keine Dauerfreigabe mehr für Nachrichten**: kein „Immer erlauben“, keine Freigabe in Einstellungen, Projekt oder
  Teilaufgabe, keine Übernahme im Sprachgespräch („Ja“ zeigt die Nachricht im Chat). Vorhandene Dauerfreigaben für
  `mail_send`/`matrix_send` gelten nicht mehr.
- **Geplante Aufgaben senden nie**: Sie legen einen Entwurf in ihren Verlauf; *Entwurf öffnen und selbst senden* öffnet
  ihn im Popup.
- Das Modell ruft bei „schreib/sende eine Nachricht an …“ gleich das Werkzeug auf, statt den Entwurf in den Chat zu
  schreiben. Gilt in beiden Ansichten und für Teilaufgaben.

### Freigabe „Bearbeiten“ nachgebessert, Hinweis nach einem Neustart
- **Popup im Freigabe-Modus**: Kanal und Zugang (bei Matrix das Konto) stehen als feste Werte mit Schloss und „fest“
  da statt als graue Auswahl, darunter der Grund („gehören zu dieser Freigabe“).
- Englisch: Der Hinweis im Popup nennt den Knopf jetzt wie Karte und Popup „Deny“ statt „Reject“.
- **Neustart mitten im Auftrag**: Bricht ein Neustart von Home Assistant (oder das Neuladen von LLMitMir) einen
  laufenden Auftrag ab – auch einen, der auf eine Freigabe wartet –, steht im Chat „Durch einen Neustart von Home
  Assistant abgebrochen. Bitte die Nachricht noch einmal senden.“ Kam der Lauf nicht mehr zum Aufräumen (Absturz), trägt
  LLMitMir den Hinweis beim nächsten Laden nach, genau einmal (`interrupted.py`).

### Auto-Modus: normales `git push` ohne Rückfrage, Nachrichten immer abnehmen
- **`git push` in der Werkbank** fällt im Auto-Modus aus der Sperrliste und geht über den Wächter (Nutzer, 01.12.2026).
  Force-Push und Historie umschreiben fragen weiter.
- **Nachrichten an Menschen fragen immer:** neben Mail, Matrix und Einladungen jetzt auch Benachrichtigungs- und
  Messenger-Dienste über Home Assistant (`notify`, `telegram_bot` …); der Wächter fragt bei Nachrichten an andere
  Menschen grundsätzlich nach. Die Push-Nachricht an die Person selbst (`notify`) bleibt erlaubt.

### Zugangsprobleme im Chat sichtbar
- **Hinweisleiste über dem Eingabefeld**: Scheitert ein Werkzeug an einem Zugang, sagt eine Leiste, welcher Zugang
  betroffen ist und was los ist, mit einem Knopf zur Lösung. Das gilt für vier Fälle:
  - Matrix gesperrt: „Entsperren“ direkt in der Leiste
  - Anmeldung abgelaufen oder abgelehnt: „Anmeldung prüfen“ führt zu Konnektoren bzw. Zugängen
  - Server drosselt: „wieder ab etwa …“
  - Zugang oder Konnektor vom Admin gesperrt

  Die Leiste lässt sich schließen und verschwindet von selbst, wenn das Problem gelöst ist (entsperrt, Prüfung
  erfolgreich, Wartezeit vorbei). Das gilt in beiden Ansichten.
- **Eingeklappte Schritte zeigen den Grund** („gesperrt“, „gedrosselt“ …) statt nur des roten Ausrufezeichens.
- Technik: Fehlgeschlagene Schritte tragen das Feld `problem` mit Art und Zugang (neues Modul `credproblem.py`).
  Tresor, Token-Erneuerung und Exchange-Drosselung melden die Ursache direkt. Die Fehlertexte für das Modell bleiben
  unverändert.

### Matrix: Wer ist im Raum?
- Neues Lesewerkzeug **`matrix_members`**: Mitglieder eines freigegebenen Raums mit Anzeigename, Matrix-ID und Rolle
  (Admin, Moderator, Mitglied – aus den Power-Levels des Raums; eigene Stufen stehen als Zahl dabei, das eigene Konto
  ist markiert). Vollständig auch in großen Räumen, die der Abgleich nur teilweise kennt (bis 1000, Admins zuerst).
  Nur lesen, es gelten dieselben Regeln wie für `matrix_read`.

### Lange Chats: Zusammenfassen ab 80 % statt 70 %, Platz für die Antwort in Tokens
- **Standard 80 %** (vorher 70 %), im Admin 60–85 % oder *Standard*. Wer bisher nichts gewählt hatte (gespeichert war
  dann 70 %), bekommt den neuen Standard; andere gewählte Werte bleiben. *Standard* folgt künftigen Änderungen.
- **Kürzungsgrenze je Modell**: Frei bleiben 15 % des Kontexts für Antwort und Werkzeugergebnis, mindestens 2.048 und
  höchstens 16.384 Tokens. Ein 8k-Modell kürzt wie bisher ab 75 %, 32k ab 85 %, 128k ab 88 %, ganz große ab 90 %.
- Zusammengefasst wird mindestens 5 Prozentpunkte vor der Kürzungsgrenze. Kleine Modelle fassen deshalb früher
  zusammen (8k ab 70 %), statt erst zu kürzen.
- Session Rail und Modellmenü (*zu klein für diesen Chat*) rechnen mit denselben Grenzen.

### Skills und Konnektor-Verbindungen frei zuordnen (n:n, ADR-0021)
- **Ein Skill an mehreren Konnektoren, ein Konnektor mit mehreren Skills:** z. B. ein Kontext-Skill, ein Schreib-Skill und ein Skill je Aufgabe
  an derselben Verbindung. Bisher gab es höchstens einen Skill je Verbindung, fest verbunden und gesperrt.
- **Plugins → Konnektoren:** Jede Verbindung zeigt ihre Skills mit *Bearbeiten* und *Lösen* (der Skill bleibt unter *Skills*). *Skill hinzufügen* ordnet
  vorhandene Skills zu (Mehrfachauswahl) oder legt einen neuen an, der gleich zugeordnet ist. Bei Matrix steht dafür *Verwalten* in der Karte.
- **Plugins → Skills:** Zugeordnete Skills sind normale Skills (änderbar, löschbar) mit einem Chip für den Konnektor; „gesperrt“, wenn keine ihrer
  Verbindungen nutzbar ist. Die Verbindungen stehen bei „Zugänge, die dieser Skill nutzt“ und lassen sich dort anhaken.
- **Trennen löscht keine Skills mehr:** Der Zugang geht, die Skills bleiben, nur die Zuordnung fällt weg. Die Rückfrage nennt sie.
- **Im Chat:** `skill_save` mit `zugaenge` (auch Namen von Verbindungen) ordnet zu oder löst, mit Änderungskarte; `konnektor_skill` kennt `name` für
  mehrere Skills je Verbindung.
- **Sichtbarkeit:** Das Modell sieht einen Skill mit Verbindungen, solange mindestens eine davon nutzbar ist. Bestehende Skills werden beim Laden
  umgestellt (`connection_id` entfällt), nichts geht verloren.

### Plugins → Konnektoren: eingerichtete Konnektoren eingeklappt
- **Standardmäßig zu:** Konnektoren mit Verbindungen (z. B. „Matrix GWDG“, „Exchange GWDG“) zeigen nur die Kopfzeile mit Name und „1 Verbindung“.
  Ein Klick darauf (oder Enter/Leertaste) klappt die Karte auf, ein zweiter zu; ein Pfeil zeigt den Zustand (für Bildschirmleser `aria-expanded`).
  Aufgeklappt sieht alles aus wie bisher. Der Zustand wird nicht gespeichert: Beim nächsten Öffnen der Seite sind die Karten wieder zu.
- **Bleibt offen, wo es nötig ist:** Ein Konnektor ohne Verbindung ist immer aufgeklappt (dort steht „Verbinden“). Wer ein Formular öffnet
  (verbinden, Anmeldedaten, Rechte), hat die Karte offen, und sie bleibt es danach. Gibt es bei einer zugeklappten Karte ein Problem
  („Anmeldung prüfen“, Einrichtung nicht abgeschlossen), steht der Hinweis in der Kopfzeile.

### Exchange: Kontext in wenigen Schritten – Volltextsuche, ganze Verläufe, mehrere Mails auf einmal, Takt je Konto
- **Volltextsuche**: `mail_list` mit `suche` oder `absender` sucht über den Suchindex des Servers in Betreff, Text,
  Anhängen und Absender – über alle Mailordner (ohne Papierkorb, Junk, Entwürfe). Kann der Server das nur je Ordner
  (GWDG-Exchange), sucht LLMitMir Posteingang, Gesendete und die größten Ordner einzeln im Volltext und den Rest in einem
  Aufruf über den Betreff; kann er es gar nicht, gilt der alte Weg (Betreff).
- **`mail_read` liest bis zu 20 Mails auf einmal** (`uids`), standardmäßig nur den neuen Teil jeder Mail ohne zitierte
  Vorgeschichte (höchstens 8.000 Zeichen); `vollstaendig: true` liefert alles. **`verlauf: true`** holt den ganzen
  Mailverlauf über alle Ordner, auch Gesendetes, in einem Aufruf.
- **Takt je Konto**: eine Exchange-Anfrage nach der anderen; LLMitMir lernt aus jeder Bremse, wie viel der Server
  verträgt, bleibt 30 % darunter und tastet sich langsam wieder hoch. Gelerntes und „gesperrt bis“ überdauern einen
  Neustart (nur Zahlen und Zeiten). Eigene Verbindung je Konto, damit nicht jede Anfrage neu angemeldet werden muss.
- **Zwischenspeicher nur im Arbeitsspeicher**, je Person und Konto: Ordnerliste und gelesene Mails 15 Minuten,
  Suchen 2 Minuten. Senden, Verschieben oder Markieren leert ihn.
- **Expertenansicht**: Jeder Werkzeugschritt zeigt, wie viele Exchange-Anfragen er gebraucht und wie lange er gewartet
  hat; während des Wartens steht „Exchange bremst – warte 12 s“ in der Karte.
- Anleitung für das Modell: erst den Verlauf lesen, mehrere Mails auf einmal, wenige gezielte Suchen. Das Stilprofil
  liest gesendete Mails ebenfalls zu zehnt und nur den selbst geschriebenen Teil. ADR 0019.

### Schnellere Oberfläche
- **Panel-Skript wird zwischengespeichert und komprimiert**: Die Adresse trägt einen Hash des Inhalts, der Browser behält
  das Skript deshalb, bis es sich ändert. Beim Start legt LLMitMir eine gzip- (und, wenn vorhanden, Brotli-)Fassung
  daneben: rund 0,45 MB bzw. 0,32 MB statt 1,4 MB über die Leitung.
- **Keine doppelten Abrufe**: Mehrere Änderungen kurz hintereinander laden die Oberfläche nicht mehr mehrfach
  gleichzeitig neu, sondern höchstens einmal danach; derselbe Chat wird nicht zweimal gleichzeitig geholt.
- **Seitenleiste ruhiger beim Schreiben**: Neue Textstücke einer Antwort zeichnen nur noch den Chat (und das Gespräch)
  neu, nicht mehr die ganze Seitenleiste rund zwölfmal je Sekunde. „Zuletzt“ zeigt erst die 50 neuesten Einträge
  (der offene Chat immer), „Alle anzeigen“ klappt den Rest auf.
- **Platzhalter beim Laden**: Beim Start zeigt LLMitMir schon Seitenleiste und Chat als graue Platzhalter statt nur des
  Roboters; ein Chat, der noch lädt, zeigt angedeutete Nachrichten statt „Laden …“.
- **Chat öffnen ohne erneuten Download**: Hat das Fenster einen Chat schon im aktuellen Stand, schickt der Server den
  Verlauf nicht noch einmal (Kennung je gespeichertem Stand, nie während eines Laufs).
- **Schnellerer Start**: Abo und Startdaten werden gleichzeitig angefragt; Ereignisse dazwischen gehen nicht verloren.
- **Speichern hält Home Assistant kürzer an**: Chats und Einstellungen werden einmal statt zweimal in JSON umgewandelt.
- **Langsame Befehle im Log**: Braucht ein Befehl der Oberfläche länger als 0,5 s, steht er mit Dauer im Debug-Log
  (`custom_components.llmitmir.ws`).

### Exchange: weniger Anfragen, Drosselung wird abgewartet
- **Mailsuche ohne Probe-Anfragen**: Die Feld-Schreibweise des Servers wurde vor jeder Suche neu geprüft (11 zusätzliche
  Anfragen je `mail_list`, 3 je `ews_contacts`). Jetzt nur noch, wenn nichts gemerkt ist oder der Server die gemerkte
  Belegung ablehnt – dann einmal neu aushandeln und wiederholen.
- **NTLM direkt**: Lehnt der Server Basic ab und bietet NTLM an (GWDG), geht es danach gleich mit NTLM los – 2 statt
  3 HTTP-Anfragen je Exchange-Aufruf.
- **Drosselung** (`ErrorServerBusy`, HTTP 503): Kurze Wartezeiten (bis 30 s) wartet LLMitMir selbst ab und versucht es
  einmal neu. Längere sperren das Konto bis zum Ende der Wartezeit; Anfragen in dieser Zeit gehen nicht mehr an den
  Server, das Modell bekommt eine klare Meldung („nicht erneut versuchen“). Die Aushandlung merkt sich unter
  Drosselung keine falsche Schreibweise mehr, die Suche über alle Ordner bricht ab statt weiterzufragen.
- `mail_change`: der ChangeKey wird nur noch neu geholt, wenn die Aushandlung die Nachricht tatsächlich angefasst hat.
- **Suche mit `suche`, `von`, `bis` oder `ungelesen`**: Filter und Sortierung standen in der falschen Reihenfolge –
  Exchange verlangt laut Schema erst die Bedingung, dann die Sortierung.

### Antworten in der Sprache der Frage
- Mit englischer Oberfläche antworteten kleine Modelle (z. B. DeepSeek V4.1 Flash) auf deutsche Fragen oft auf
  Englisch. Jetzt steht gleich nach der Einleitung des Systemprompts: Antworte immer in der Sprache der letzten
  Nachricht der Person, mit Beispiel. Das gilt auch für Code-Sessions, Teilaufgaben (Sprache des Auftrags, auch im
  Ergebnis) und nach einem Modellwechsel.
- Die Sprache der Oberfläche gilt nur, wo es keine Nachricht gibt, auf die geantwortet wird: Chat-Titel, Berichte
  geplanter Aufgaben und Benachrichtigungen.

### Schleifenschutz: kein endloses Wiederholen desselben Werkzeugaufrufs
- Ein kleines Modell rief in einer Messung über 100-mal hintereinander dasselbe Werkzeug mit denselben Argumenten auf.
  Jetzt führt LLMitMir den Aufruf ab dem dritten gleichen Schritt nicht mehr aus und sagt dem Modell „Du wiederholst
  dich …“. Beim fünften endet die Antwort mit einer Meldung, die erklärt, was passiert ist.
- Schickt ein Modell denselben Aufruf mehrfach in einem Schritt, läuft nur der erste.
- Abwechselnde Wiederholungen zählen über den ganzen Lauf. Abfragen, bei denen Warten normal ist (Zustände, Befehle,
  Teilaufgaben), haben doppelt so viel Spielraum. Gilt auch für Teilaufgaben, geplante Aufgaben und den Auto-Modus.

### Skills, Aufgaben und Zugänge: erst prüfen, dann vorschlagen
- Bat die Person, vor einem neuen Skill erst etwas auszulesen und gegenzuprüfen, schlug das Modell den Skill trotzdem
  sofort vor. Jetzt steht im Grundprompt und in den Beschreibungen von `skill_save`, `task_save` und `credential_save`:
  Was die Person prüfen, recherchieren, auslesen oder gegenchecken lassen will, zuerst tun, Ergebnis und Offenes zeigen,
  Fragen stellen und die Antwort abwarten – erst dann die fertige Änderung vorschlagen. Um Erlaubnis bitten muss das
  Modell weiterhin nicht.
- Schreibt die Person weiter, statt eine Änderungskarte zu bestätigen, hört das Modell nicht mehr „Die Person möchte
  diese Aktion nicht“, sondern: Nachricht aufgreifen, Offenes klären und die Änderung danach angepasst neu vorschlagen.
  Der Knopf „Ohne sie weitermachen“ bleibt, wie er ist.
- Scheitert eine Quelle, die dafür gebraucht wird (Zugang gesperrt, Anmeldung abgelaufen, gedrosselt, keine Rechte),
  hält das Modell an: Es sagt, was fehlt und was die Person tun kann, und schlägt nichts vor, was auf dem fehlenden
  Inhalt aufbaut. Anlass: Matrix war nach einem Neustart gesperrt, und das Modell legte den Skill trotzdem an. Die
  Matrix-Meldung sagte bisher „Ohne Entsperren weiterarbeiten“; jetzt hängen die Matrix-Werkzeuge bei Sperre und
  abgelaufener Anmeldung „Halt hier an …“ an.

### Seitenleiste: breiter ziehen, Chat | Code als Symbole
- **Breite per Ziehen**: Am rechten Rand der Seitenleiste lässt sich die Breite ziehen (220 bis 480 Pixel, Pfeiltasten
  gehen auch, Doppelklick setzt zurück). Sie wird je Gerät im Browser gespeichert. Auf dem Handy und eingeklappt gibt es den Griff nicht.
- **Chat | Code als Symbole**, mit farbigem Punkt oben rechts, wenn im jeweiligen Modus eine Freigabe auf dich wartet.
- **Behoben:** Die Untermenüs „In Projekt verschieben“ und „In Sektion verschieben“ stehen nicht mehr kurz beide
  übereinander (ein Untermenü schließt das andere sofort, das Schließen dauert kürzer).
- **Der Knopf „Gespräch“ oben rechts im Chat entfällt**: Er doppelte den Eintrag im ⋯-Menü, der jetzt einfach „Gespräch“ heißt (vorher „Im Gespräch sprechen“).
- **Hintergrund-Wähler**: Wechselt man oben die Farbe, bleibt die gewählte Art (z. B. Verlauf); eine andere Art gilt erst nach Klick darauf.
- **Ein Muster hat seine eigene Farbe** (`bg.color`) und setzt die Farbmarke des Eintrags nicht mehr mit. Ältere Muster ohne eigene Farbe nutzen weiter die Farbmarke.
- **Farbe im Menü** auch für Projekte (setzen und entfernen); Chats, Projekte und Sektionen haben dieselbe Reihenfolge der Einträge
  (Anheften · Umbenennen · Farbe · Hintergrund · Verschieben · Löschen). „Hintergrund“ ohne Punkte, „In Projekt“ und „In Sektion verschieben“ haben verschiedene Symbole.
- **„Gespräch“ steht nicht mehr im ⋯-Menü der Seitenleiste**, nur noch im ⋯-Menü oben rechts im Chat.
- **Projekte und Sektionen per Ziehen ordnen** (nicht mehr nach zuletzt benutzt): Sektion auf eine andere Sektion ziehen, Projekt auf ein anderes Projekt oder in eine Sektion.
  „Sektion nach oben/unten“ im Menü gibt es nur noch auf Geräten ohne Maus (dort mit „Projekt nach oben/unten“).
- **Projekte und Sektionen gehören genau einem Modus (Chat oder Code).** Die Seitenleiste, die Projektseite und die Auswahl im
  Eingabefeld zeigen nur die des aktiven Modus; neue Einträge bekommen den Modus des Schalters. Im ⋯-Menü steht
  „In Code verschieben“ bzw. „In Chat verschieben“ (der Inhalt zieht mit). Beim ersten Laden werden bestehende Einträge einmal
  zugeordnet: Projekte mit nur Code-Sessions nach Code, alles andere nach Chat; Sektionen folgen ihrem Inhalt. Nichts wird
  gelöscht oder umgehängt. Ein Chat, dessen Projekt in einem anderen Modus liegt, steht lose in der Liste „Zuletzt“.
- **Status-Punkte** in einer senkrechten Linie ganz rechts jeder Zeile (Chat, Projekt, Sektion; Projekt und Sektion fassen
  zusammen): grau blinkend = arbeitet, blau = Antwort ungelesen, gelb = wartet auf deine Eingabe, rot = Fehler. Beim Überfahren wird der Punkt zum ⋯.
- **Gestaltung**: Sektionen sind leicht hinterlegte Gruppen mit 16 px Abstand; die Zeilenhöhen fallen von groß nach klein
  (Sektion 40, Projekt 36, Chat 32, Teilaufgabe 28 px).
- **Rechtsklick** auf Chats, Projekte und Sektionen öffnet das ⋯-Menü an der Mauszeigerstelle (Umschalt+Rechtsklick: Menü des Browsers).
- Technik: `frontend/src/sidebarwidth.ts` (Breite), `status.ts` (Punkte), `modeWaiting()` und `itemMode()` in `codemode.ts`,
  WebSocket `project/order` und `mode/set`, Felder `order` und `mode` am Projekt, `mode` an der Sektion, `bg.color` am Muster.

### Freigabe-Karte für Nachrichten: „Bearbeiten“
- Will das Modell im Chat selbst eine Mail oder Matrix-Nachricht senden, hat die Freigabe-Karte (Expertenansicht) den Knopf
  **Bearbeiten**. Er öffnet das Popup *Nachricht schreiben* mit dem Entwurf des Modells – Kanal und Zugang fest,
  Empfänger bzw. Raum, Betreff und Text änderbar, *Neu generieren* mit Prompt.
- **Annehmen + Versenden** (10 s *Rückgängig*) beantwortet die Karte: Das Werkzeug sendet genau einmal mit den geänderten
  Feldern, das Modell bekommt zurück, was wirklich gesendet wurde. **Ablehnen** lehnt ab. Starke Änderungen fließen ins
  Lernen aus Korrekturen.
- Gilt auch im Auto-Modus und für Karten aus Teilaufgaben; mit Anhängen bleibt es bei Erlauben/Ablehnen.
- Technik: Entscheidung `edit` in `permission/answer` (mit `edit`, `draft`), `messages.edit_form` / `apply_edit` /
  `edit_note`, `Run.last_edit`.

### „Erstelle einen Unterchat“ wird verstanden
- Teilaufgabe, Unterchat und Subagent (englisch subtask, subchat, sub-agent) gelten als dasselbe. Bittet die Person
  darum, startet das Modell eine Teilaufgabe, statt nachzufragen, was gemeint ist. Ebenso versteht es „Routine“ oder
  „scheduled task“ für eine geplante Aufgabe und „Zugangsdaten“, „Konto“ oder „credential“ für einen Zugang.

### Session Rail: Kontext neu gegliedert, Einzelheiten, „Session zusammenfassen“
- **Neue Gliederung des Kontexts:** *Nachrichten* (statt „Verlauf“), *Werkzeugergebnisse*, *Zusammenfassung*, *Anhänge
  und Bilder*, *System-Werkzeuge*, *MCP-Werkzeuge*, *Systemprompt*, *Anweisungen* (Vorgaben des Admins, persönliche
  Hinweise, Projekt), *Skills* (Verzeichnis und geladene), *Zugänge und Konnektoren*. Unten *Freier Platz* (bis zur
  Schwelle fürs Zusammenfassen) und *Puffer bis zum Zusammenfassen* (bzw. bis zum Kürzen, wenn es aus ist).
- **Aufklappbar:** welche Werkzeuggruppen (erst nach Rückfrage eingeschaltete sind markiert), welche MCP-Werkzeuge welches
  Konnektors, welche Vorgaben des Admins, Hinweise und Projektanweisungen und welche Skills genau im Kontext stehen.
- **Knopf „Session zusammenfassen“:** fasst den älteren Verlauf sofort zusammen (gleicher Weg wie bei langen Chats,
  ADR 0017), die letzte Runde bleibt wörtlich; die Zeile im Chat heißt „Verlauf auf Wunsch zusammengefasst“.
- Behoben: Die Zeile „Frei“ hieß in der englischen Oberfläche „On“ (jetzt *Freier Platz* / *Free space*).
- Technik: WS `chat/compact` (`Manager.compact_now`, nicht während einer laufenden Antwort), Zusammenfassung mit
  `why: "manual"` (gilt wie „auto“), `ctxparts.snapshot` liefert Gruppen mit `items`, `overhead` und `compact_at`;
  ältere Messungen werden weiter angezeigt.

### Nutzung je Modell, „Alle anzeigen ›“ und genaue Zahlen per Hover
- **Einstellungen → Nutzung** (vorher „Verbrauch“): neuer Abschnitt *Nach Modell*. Er zeigt Anteil, Anfragen, Tokens und
  Kosten je Modell, gegliedert nach den Modellgruppen des Admins oder für jedes Modell einzeln. Zeitraum: heute, 7, 30 oder
  90 Tage. Dazu je Modell die Kontextgröße, bei *Heute* der Anteil am Tageskontingent, Anfragen aus Aufgaben und ob es
  extern bzw. kostenpflichtig ist. Ohne *Genaue Zahlen anzeigen* stehen dort Anteile, die Zahlen kommen per Hover.
- Ab dieser Version zählt LLMitMir je Person, Tag und Modell, nur Zahlen. Die Zähler bleiben 120 Tage wie die übrigen
  Tageszähler. Ältere Anfragen erscheinen als „keinem Modell zugeordnet“. Die Kosten kommen aus der bestehenden
  Abrechnung externer Modelle.
- **Kontext-Popup am Eingabefeld**: Oben rechts öffnet *Alle anzeigen ›* die Seite *Einstellungen → Nutzung* (wie in der
  Claude-App). Der Verweis unten entfällt.
- **Expertenansicht**: Bei *Diese Stunde* und *Heute* zeigt ein Hover, wie viele Anfragen von wie vielen verbraucht sind
  (Schlüssel und Tageskontingent). Das gilt im Popup, auf der Seite *Nutzung* und am Ring neben dem Eingabefeld.

### Miniaturen verarbeiteter Bilder im Chat
- **Neben dem Prompt:** Angehängte Fotos und Screenshots stehen als kleine Miniatur rechts neben der Nachricht.
- **Neben der Antwort:** Bilder, die ein Werkzeug in diesem Schritt gelesen hat (Datei lesen, Nextcloud, Code-Ordner,
  Webseite …), stehen als Miniaturen rechts neben der Antwort – auch in der einfachen Ansicht.
- **Klick:** Großansicht mit „Mit deiner Nachricht geschickt“ bzw. „Gelesen bei „Schritt“ · Uhrzeit“; liegt das Bild im
  Arbeitsbereich oder Projekt, das Original, sonst eine kleine Vorschau.
- Datenschutz: Die Vorschau (höchstens 480 px, JPEG) entsteht aus dem Bild, das das Werkzeug ohnehin gelesen hat, liegt
  nur im Chat der Person und geht nie an ein Modell; fremde Adressen lädt das Panel nicht (nur `data:`-Bilder).
- Technik: neues HA-freies Modul `imagethumbs.py`, Feld `images` am Werkzeugschritt; `thumbs.ts`, `thumblogic.ts`.

### Zugänge einmal je Art, Auto-Modus ohne Gruppenkarte, harmlose Werkbank-Befehle ohne Rückfrage
- **Zugänge, Konnektoren, Plugins (mit und ohne Auto-Modus):** Die Zugangskarte fragt einmal je Art der Nutzung („Darf
  ich mit „Exchange“: Kontakte suchen?“). *Nur „Kontakte suchen“ erlauben* gilt für diese Art im ganzen Chat samt
  Unterchats, nicht dauerhaft; Mails lesen, Kalender lesen, Kontakte suchen, Dateien schreiben usw. sind getrennt,
  Konnektor- und MCP-Werkzeuge je Werkzeug. *Alles mit „Exchange“ erlauben* gilt für jede Art, ebenfalls für Chat und
  Unterchats. Die Knöpfe nennen seit Fix-Runde 5 (01.12.2026) das *Was* statt des *Wo*. Schreibende Aktionen fragen außerhalb des
  Auto-Modus weiter einzeln. Neue Antwort `category` an `permission/answer`, Protokoll „für diese Art erlaubt“;
  *Freigaben entziehen* im Admin nimmt auch diese zurück.
- **Anführungszeichen je Sprache:** Namen von Zugängen, Konnektoren und Änderungen auf den Freigabe-Karten stehen im
  Englischen in “…”, im Deutschen in „…“ (vorher immer „…“).
- **Keine Gruppenkarte mehr im Auto-Modus:** Werkzeuge, die im Chat nicht eingeschaltet sind, laufen ohne „Werkzeuge
  nutzen?“; Schreibendes prüft weiter der Auto-Modus.
- **Harmlose Werkbank-Befehle** (`cd`, `ls`, Schleifen, `grep`, `pdftotext`, `tesseract` …) laufen ohne Wächter. Löschen,
  Überschreiben, Git-Push, Skripte und Netz bleiben wie bisher.

### Karten aus Teilaufgaben zeigen, woher sie kommen
- Ergebnisse, Rückfragen, Meldungen in der Warteschlange und Freigaben aus einer Teilaufgabe nennen im Hauptchat
  den Namen der Teilaufgabe. Ein Klick auf den Namen öffnet sie. Bei zwei Ebenen führt jeder Name zu seiner eigenen
  Teilaufgabe (›Reise‹ › ›Preise‹).
- Neu auch in der einfachen Ansicht bei Freigaben und in der Zeile „Teilaufgabe … wartet auf dich“.

### Modellmenü im Chat: meistgenutzte Modelle oben, Gruppen als Untermenü
- **Oben die vier meistgenutzten Modelle** der Person (Chats und Code-Sessions, jüngere Nutzung zählt mehr), nur solche, die sie
  gerade wählen kann. Neue Personen sehen aktives Modell, Standard und Empfehlung.
- **Gruppen als Zeilen mit ›:** Überfahren, Tippen oder Pfeil rechts öffnet rechts daneben (ohne Platz links) ein Untermenü
  mit den Modellen der Gruppe. Abschnitte trennen eingerückte Linien.
- **Schlanker:** schmaler, kompaktere Zeilen, kein Scrollen, solange Platz ist. Monatsbudget und lange Erklärungen sind
  raus (Budget steht im Verbrauchsmenü), Erklärungen zu Auslastung, „Nur im Notfall“ und „Schnell antworten“ als Tooltip.
- Admin: Der Schalter „eingeklappt“ an einer Gruppe entfällt, im Chat hat jede Gruppe ihr Untermenü.
- **Effort je Chat:** Unter den meistgenutzten Modellen steht „Effort“ mit Untermenü (Standard des Modells, niedrig,
  mittel, hoch) – nur bei Modellen, die ihn kennen: Claude ab 4.6 sowie GPT-OSS, GPT-5 und o3 beim Hauptanbieter (`reasoning_effort`).
  Lehnt der Server den Parameter ab, lernt LLMitMir das je Modell und bietet ihn dort nicht mehr an. Den Standard je Modell
  setzt der Admin im Modell-Popup; bei Claude bleiben ohne Wahl Chat mittel, Code und Aufgaben hoch.

### Admin → Modelle und Auto-Save: Rückmeldungen vom 30.11.2026
- **Modelle in der Gruppe sortieren:** Ein Modell auf ein anderes gezogen landet davor, auf den freien Platz der Gruppe am
  Ende. Die Reihenfolge gilt auch im Modellmenü des Chats; noch nie gezogene Modelle stehen dahinter nach Preis und Eignung.
- **Modell-Popup mit „Speichern“:** Freigabe, Gruppe, Kontextgröße, Preise und „Wer darf es nutzen?“ speichern erst mit dem
  Knopf, nicht mehr automatisch. Schließen mit ungespeicherten Änderungen fragt nach. Der Rest des Admins bleibt bei Auto-Save.
- **Regler „Wie gern aufteilen?“:** „kaum“ und „sehr oft“ stehen links und rechts neben dem Regler, statt verrutscht
  daneben zu stehen.
- **„Gespeichert · …“ blieb stehen:** Wurde ein Popup geschlossen, während gerade gespeichert wurde (z. B. nach „Übernehmen“
  eines neuen Passworts), verschwand die Leiste nicht mehr. Außerdem blendet das Ende eines Speichervorgangs nicht mehr die
  Leiste eines anderen Bereichs aus.
- **Getipptes Passwort ging still verloren:** Ein auf der Seite eines Zugangs getipptes, nicht übernommenes Passwort oder Token
  löst beim Schließen der Einstellungen jetzt die Rückfrage „Ungespeicherte Änderungen verwerfen?“ aus.

### Nachricht schreiben: Matrix als Kanal, Matrix-Nachrichten für den Schreibstil
- **Kanal Matrix (Element)** im Popup *Nachricht schreiben* (Expertenansicht): Konto und Raum statt Empfänger und Betreff,
  nur freigegebene Räume (auch bestehende Direktnachrichten, keine neuen), der zuletzt genutzte Raum ist vorgewählt.
  Gesendet wird nach 10 Sekunden mit *Rückgängig* über das persönliche Konto – im Zugriffsprotokoll mit Zugang und Raum,
  nie mit Text.
- **Gesperrt nach einem Neustart:** Das Popup zeigt „Matrix ist gesperrt“ mit Feld für das Entsperr-Kennwort; der Entwurf
  bleibt. Wird der Zugang erst beim Senden gesperrt gemeldet, geht nichts raus und das Entsperren erscheint.
- **Schreibstil aus Matrix:** `style_collect` mit `quelle=matrix` sammelt eigene Nachrichten aus freigegebenen Räumen (bis
  500, Zeitraum in Monaten, nur entsperrt); kurze Chatnachrichten zählen mit.
- Technik: `messages.matrix_accounts`, `check_room`, `remember_room`; `message/options` liefert `matrix`, `message/send`
  mit `channel=matrix` und `raum`; `styleprofile.own_matrix_texts`. ADR 0015 ergänzt.

### Mehrere Ordner je Code-Session, weitere Ordner nur nach Freigabe (ADR 0018)
- **Weitere Ordner:** „+“ → *Weiteren Ordner hinzufügen* gibt einer Code-Session bis zu fünf weitere GitLab- oder
  Nextcloud-Ordner, auch schon vor dem Start. Sie sind gleichwertig mit dem Hauptordner und stehen als Chips neben dem
  Ordner-Chip (dort entfernen). Die Code-Werkzeuge wählen sie mit `ordner`; bei GitLab gibt es einen Commit je Projekt
  und Antwort.
- **Rückfrage für andere Ordner:** Neues Werkzeug `code_ordner_anfragen`. Die Person entscheidet per Karte: *Lesen
  erlauben*, *Lesen und schreiben* oder *Ablehnen* – immer, auch im Auto-Modus. Geplante Aufgaben fragen nie.
- **Ordnergrenze auch für Nextcloud und HTTP:** In einer Code-Session mit Ordner bleiben `dav_*` und `http_request` mit
  dem Zugang eines Ordners in den Ordnern der Session (GitLab: in deren Projekten). Bisher reichte die Freigabe des
  Zugangs für alles, was der Token darf.

### Eingabefeld: „+“-Menü und Mikrofon während einer Antwort
- **„+“ statt Büroklammer** links unten: *Dateien oder Fotos hinzufügen*. In Code steht dort zusätzlich *Ordner wählen
  oder anlegen* (dieselbe Ordnerwahl wie der Chip), im Chat das Untermenü *Werkzeuge im Chat* (die Werkzeuggruppen
  dieses Chats ein- und ausschalten, wie bisher über das eigene Werkzeug-Symbol). Dazu der Weg zu *Konnektoren und
  Zugänge*. Die einfache Ansicht hat kein Menü: Das „+“ öffnet gleich die Dateiauswahl.
- **Mikrofon bleibt sichtbar**, während eine Antwort läuft – rechts neben dem Stopp- bzw. Senden-Knopf. So lässt sich
  die nächste Nachricht schon diktieren.

### Matrix (Element) als Konnektor – lesen, suchen und nach Freigabe senden, auch verschlüsselt
- **Neuer Zugangstyp Matrix**, nur über einen Konnektor des Admins (optional nur für bestimmte Personen). Anmeldung im
  Browser als eigenes Gerät „LLMitMir“ (OAuth-Geräte-Code über den Anmeldedienst des Servers), kein Passwort.
- **Verschlüsselte Räume**: Sicherheitsschlüssel (oder -phrase) einmal eingeben – LLMitMir kreuzsigniert sein Gerät
  und holt die alten Raumschlüssel aus der Sicherung. Der Schlüssel wird nicht gespeichert.
- **Gesperrt nach jedem Neustart**: Tokens und Schlüssel liegen nur verschlüsselt auf der Platte, entsperrt wird mit
  einem eigenen Kennwort. Räume sind opt-in.
- Werkzeuge `matrix_rooms`, `matrix_read`, `matrix_search`, `matrix_send` (Freigabe). Lesen setzt keine Lesebestätigung.
  Zeitraum (`seit`/`bis`/`tage`, z. B. „Juli bis August“): LLMitMir blättert selbst, ein Aufruf statt vieler. Texte werden
  nie gekürzt. `matrix_send` schickt auch Bilder und Dateien aus dem Arbeitsbereich (in verschlüsselten Räumen verschlüsselt).
- **Oberfläche** (Plugins → Konnektoren, in beiden Ansichten; Gestaltung „Variante B“, entstanden mit dem Skill unslop):
  Die Verbindung ist ein Schlüsselanhänger mit Schloss (offen/zu), Konto und Gerät; Räume als Chips, Rechte und Skill
  darunter; eine Hauptaktion je Zustand, der Rest im Menü ⋯. Räume wählen im Popup: Gewählte als Chips (× wählt ab,
  verlassene gelb), darunter nur die übrigen. Einrichtung mit Schrittliste, Anmeldecode als Tasten, Entsperren als
  echtes Formular (Passwortmanager). „Mit <Konnektor> anmelden“ zeigt Code und Link, danach
  Sicherheitsschlüssel und Entsperr-Kennwort, dann die Räume (jeder Haken speichert sofort, mit „Rückgängig“). An der
  Verbindung: gesperrt/entsperrt, Entsperren, Sperren, Räume, „Jetzt prüfen“ mit dem Prüf-Popup. Im Admin: Anmeldeart
  fest. Im Formular für freie Zugänge gibt es den Typ Matrix nicht.
- **Wer darf einen Konnektor nutzen?** Schalter je Konnektor (alle Typen): *Nur diese Personen* (Liste, leer = niemand;
  Voreinstellung für neue Konnektoren) oder *Alle Personen* (keine Liste; Umstellen fragt nach). Der Server prüft das beim
  Verbinden und bei jeder Nutzung – wer nicht (mehr) auf der Liste steht, dessen Verbindung ist gesperrt. Bestehende
  Konnektoren ohne Liste stehen auf *Alle Personen*, es ändert sich für sie nichts.
- **Menü ⋯ an der Matrix-Verbindung**: Umbenennen, „Weiteres Gerät verbinden“ (statt Duplizieren – eine Kopie wäre
  dasselbe Gerät ohne Schlüssel, das Backend lehnt sie ab) und Trennen (meldet das Gerät ab).
- Neue Abhängigkeit `matrix-nio[e2e]` 0.26 (mit `vodozemac`).

### Lange Chats werden zusammengefasst statt still gekürzt (ADR 0017)
- Wird ein Chat zu lang für den Kontext seines Modells (Standard ab 70 %, im Admin 50–75 % einstellbar), fasst das
  Modell des Chats den älteren Verlauf zusammen, bevor es antwortet. Danach bekommt es die Zusammenfassung und die
  neueren Runden wörtlich; die Originalnachrichten bleiben im Chat (aufklappbare Zeile *Älterer Verlauf
  zusammengefasst*). Wird es wieder zu lang, arbeitet die neue Zusammenfassung die alte ein.
- Vorher ließ LLMitMir ab 75 % still die ältesten Nachrichten weg. Das passiert jetzt nur noch, wenn das Zusammenfassen
  scheitert oder der Admin es ausschaltet (*Admin → Kontextauslastung → Lange Chats*).
- Der Aufruf zählt zum Kontingent der Person; mit einem kostenpflichtigen Modell kostet er Geld. Gilt auch in der
  einfachen Ansicht und für Teilaufgaben (ihr Auftrag bleibt wörtlich).
- Technik: Nachricht `summary` mit `why` (`switch`/`auto`) und `ctx`, `modelswitch.use_summary`/`should_compact`,
  Einstellung `ctx_monitor.compact`/`compact_at`.

### Kontextauslastung im Admin
- **Admin → Kontextauslastung** zeigt, wie voll der Kontext der Modelle im Alltag ist: je Modell die Verteilung in
  10-%-Stufen, der Anteil der Aufrufe ab der Schwelle „wird dümmer“ (Standard 60 %, einstellbar 50/60/70 %) und ab
  80 %, wie oft gekürzt wurde, wie viele Läufe ab 80 % kamen und wie oft zusammengefasst wurde. Lokale Modelle des
  Hauptanbieters oben, externe getrennt darunter. Zeitraum 24 Stunden bis 1 Jahr; ein Modell antippen öffnet die
  Einzelheiten (Stufen, Arten – Chats, Code, geplante Aufgaben, Teilaufgaben – und Verlauf je Tag).
- Gezählt werden **nur Zahlen** je Tag, Modell und Art des Laufs – keine Personen, keine Chats, keine Inhalte. Schalter
  zum Abschalten, Zähler löschen, Aufbewahrung 400 Tage.
- Technik: neues Modul `ctxstats.py`, Speicher `llmitmir.ctxstats`, WebSocket-Befehle `admin/ctx_stats` und
  `admin/ctx_stats_reset`, Einstellung `ctx_monitor`.

### Modell mitten im Chat wechseln: Hinweis, Vorschläge, Zusammenfassung
- **Hinweis vor dem Wechsel** (Expertenansicht): Wählt man im Chat ein anderes Modell, prüft LLMitMir den Verlauf. Bei
  viel Verlauf (ab 20.000 Tokens) oder einem kostenpflichtigen Modell erscheint ein Popup mit der Token-Zahl und den
  Kosten je Modellaufruf. Bei kostenlosen Modellen lässt es sich mit *Nicht mehr nachfragen* abschalten (je Person;
  wieder einschalten unter *Einstellungen → Allgemein → Bedienung*). Das Popup sagt auch, wenn das neue Modell keine
  Bilder sieht oder keine Werkzeuge kann. Bei externen Modellen ist der bisherige Hinweis darin enthalten, es kommt nur
  ein Popup.
- **Zu klein für den Chat:** Passt der Verlauf nicht in den Kontext des neuen Modells, schlägt das Popup bis zu drei
  Modelle vor, die ihn fassen. Oder *Trotzdem – Verlauf zusammenfassen*: Das bisherige Modell fasst die älteren
  Nachrichten zusammen, die letzte Runde bleibt wörtlich, im Chat bleibt alles sichtbar (aufklappbare Zeile). Wechselt
  man zurück auf ein großes Modell, bekommt es wieder den ganzen Verlauf. Ist das neue oder das alte Modell extern,
  fehlt in der Zusammenfassung, was externe Modelle nicht sehen dürfen (ADR 0010). Schon im Modellmenü steht bei
  solchen Modellen *zu klein für diesen Chat*.
- **Automatische Wechsel** (Überlast, einfache Ansicht) nehmen lieber ein Modell, das den Verlauf fasst; sonst fasst
  LLMitMir ebenso zusammen. Die einfache Ansicht zeigt nur die Zeile *Bisheriger Verlauf zusammengefasst*.
- **Teilaufgaben** fassen nur ihren eigenen Verlauf zusammen; ihr Auftrag bleibt wörtlich. Meldungen von Teilaufgaben
  direkt vor der letzten Nachricht der Person (etwa eine Rückfrage) bleiben ebenfalls wörtlich.
- Eine Nachricht, die man während einer laufenden Antwort mit einem anderen Modell schickt, behält dieses Modell, wenn
  sie drankommt (vorher ging die Wahl verloren).
- Technik: neues Modul `modelswitch.py`, WebSocket-Befehl `chat/switch_check`, Nachrichtenart `summary`, Laufstatus
  `summarizing`, Einstellung `switch_quiet`, `ctxlimit.source` (woher die Kontextgröße stammt). In der Session Rail
  steht eine genutzte Zusammenfassung als eigene Art *Zusammenfassung* (`modelswitch.measure_parts`).

### Hintergründe für Chats, Projekte und Sektionen (nur Expertenansicht)
- **Hintergründe** machen die Seitenleiste persönlicher: Das Menü eines Chats, Projekts oder einer Sektion hat jetzt
  *Hintergrund …*. Im Dialog wählst du ein **Muster** (Einfarbig, Punkte, Streifen, Karo, Raster, Wellen, Zickzack,
  Farbverlauf) in einer der **zwölf Farben**, ein **Emoji** (24 Vorschläge oder ein eigenes) oder ein **eigenes Bild**.
  Er erscheint hinter der Zeile in der Seitenleiste (mit runden Ecken) und auf der Projektkarte, nicht im Chatfenster.
- **Farbe:** Ein Muster nutzt die Farbmarke des Eintrags; wer es wählt, setzt damit auch die Farbmarke (Punkt, Filter
  `/farbe` und Sortierung der Suche bleiben stimmig).
- **Lesbar in Hell und Dunkel:** Der Text behält seine Farbe, die Muster liegen schwach darunter, Emoji und Bilder unter
  einer Deckschicht. Ein Test prüft für alle zwölf Farben in Hell und Dunkel, dass der Text mindestens 4,5 : 1 Kontrast
  behält, auch bei vollem Muster. Bei „mehr Kontrast“ im System entfallen die Hintergründe.
- **Eigene Bilder** (ADR 0011): JPEG, PNG oder WebP bis 2 MB, der Server prüft sie, verkleinert auf 1024 Pixel und
  kodiert neu – **Ortsangaben und andere Metadaten fallen weg**. Sie sind privat (nur du siehst sie), höchstens 20 je Person;
  der Admin stellt die Höchstzahl ein (*Admin → Weitere Dienste → Hintergrundbilder*, 0 = aus). Hochladen und Löschen im Hintergrund-Dialog und unter *Einstellungen → Allgemein → Hintergrundbilder*.
- Technik: neues HA-freies Modul `backgrounds.py`; WebSocket `background/set`, `background/add`, `background/delete`;
  Feld `bg` an Chat, Projekt und Sektion; Bilder unter `files/background/img/`; `frontend/src/backgrounds.ts` (Logik,
  Kontrast), `bgstyle.ts`, `bgimages.ts`, `bgimageslist.ts`, `bgpicker.ts`. Die einfache Ansicht zeigt noch keine Hintergründe.
- **Behoben (Test im lokalen HA):** Der Hintergrund-Wähler ist im Dunkelmodus lesbar, Nebentext auf Zeilen mit
  Muster hat genug Kontrast, und ein offenes Menü liegt nicht mehr unter der nächsten Zeile mit Hintergrund.

### LLMitMir Code im Split-Screen (Paket 15d)
- **Drei Reiter für Code-Sessions** im Seitenbereich: *Umgebung* (wo gearbeitet wird, Link nach GitLab, letzter Commit,
  Ordner wechseln), *Dateien* (Dateibrowser des Ordners) und *Editor* (Textdateien ändern und speichern – bei GitLab ein
  eigener Commit, bei Nextcloud mit ETag-Prüfung; hat sich die Datei geändert, *Neu laden* oder *Überschreiben*).
- **Aus dem Chat in den Editor:** Am Schritt von `code_read`, `code_write`, `code_edit` und `code_move` öffnet ein Stift
  die Datei.
- **Auto-Modus für Code:** Im GitLab-Ordner gelten Code-Werkzeuge als versioniert, im Nextcloud-Ordner je nach Versionen
  und Papierkorb; vorher fragten sie im Auto-Modus immer.
- **Behoben – Nextcloud überschrieb fremde Änderungen:** Das ETag kam als „Etag“ an und wurde nicht gelesen; ohne
  Kennung galt eine zwischendurch geänderte Datei als unverändert. Header werden jetzt ohne Rücksicht auf Groß- und
  Kleinschreibung gelesen, und ohne Versionskennung erscheint die Konfliktkarte statt stillem Überschreiben.
- **Behoben – Englisch:** Der Schalter heißt *Code* statt *code*; die Hinweise der Ordnerwahl sind übersetzt.
- **Behoben – GitLab-Zugänge vom Typ „GitLab“ fehlten in der Ordnerwahl:** Code kannte nur Bearer-Tokens. Jetzt stehen
  alle GitLab-Zugänge da, gruppiert und sortiert nach Server (z. B. Projekt-GitLab und GitLab der Arbeit).
- **Fehlendes Recht „api“ wird gleich gemeldet:** Code liest und schreibt über die GitLab-API; read_repository und
  write_repository gelten nur für git selbst. Kennt die Prüfung des Zugangs die Rechte und fehlt „api“, steht der Zugang
  in der Ordnerwahl als *nur lesen*, und Schreiben wird sofort mit Erklärung abgelehnt – nicht erst beim Commit am Ende
  der Antwort. Ein abgelehnter Commit (HTTP 403) nennt den Grund im Klartext; der Hinweis beim Anlegen eines
  GitLab-Zugangs erwähnt „api“.
- **Neuer Ordner und neues Projekt direkt aus der Ordnerwahl:** *Neues Projekt* legt ein privates GitLab-Projekt mit
  README im eigenen Namensraum an, *Neuer Ordner* einen Unterordner (Nextcloud sofort, GitLab beim ersten Schreiben);
  beides ist gleich der Ordner der Session.

### Zugänge: Menü ⋯ in jeder Kachel
- **Drei Punkte ganz rechts in jeder Kachel** der Zugangsliste (beide Ansichten) öffnen ein kleines Menü: *Umbenennen*
  (direkt in der Kachel), *Duplizieren* und *Löschen*. Ein Klick auf die Kachel öffnet wie bisher den ganzen Zugang.
- **Duplizieren** übernimmt alle Einstellungen samt Freigabe für externe Modelle, aber keine Passwörter und Tokens und keine
  Verknüpfungen; die Kopie heißt „… (Kopie)“ und öffnet sich zum Eintragen der neuen Geheimnisse.
- **Löschen mit Rückfrage:** Wird der Zugang noch benutzt, nennt sie die Skills, Projekte und Aufgaben, die den Verweis verlieren.
- Zugänge von Konnektoren haben kein Menü (sie ändert man über den Konnektor).
- Das ⋯ bleibt in jeder Kachel oben rechts, auch wenn Fehlerzeile und Chips umbrechen.
- **Passt zu GitLab-Prüfung und Popups:** Die Kopie eines GitLab-Zugangs bleibt ein GitLab-Zugang, ihr „Gültig bis“ (aus dem alten Token gelesen) bleibt weg;
  trägst du den neuen Token mit „Übernehmen“ ein, erscheint das Prüf-Popup wie gewohnt. In den Einstellungen als Popup schließt Escape bei offenem ⋯-Menü
  oder beim Umbenennen nur das Menü bzw. das Feld, nicht das ganze Popup.
- **Behoben – Dialoge im Dunkelmodus:** Rückfragen (z. B. „Zugang löschen?“), die Zustimmung zu externen Modellen, die Rückgängig-Leiste und
  der Dateibetrachter erschienen nach dem ersten Neuladen der Daten hell, auch wenn Home Assistant dunkel war. Der Zustand geht beim Neuladen nicht mehr verloren.
- **Behoben – Plugins-Seite:** Rechts neben den Reitern *Konnektoren / Skills / Zugänge* erschien ein überflüssiger senkrechter Scrollbalken
  mit Pfeilen (der Reiter ragte 1 px aus dem Kasten). Die Reiterleiste scrollt nur noch waagerecht, wenn der Platz fehlt. Zwischen den Knöpfen
  *Alle prüfen / Neuer Zugang* und dem Hinweis darunter ist wieder Abstand.

### Einstellungen und Admin als Popup
- **Fenster statt eigener Seite:** *Einstellungen* und *Admin* öffnen sich wie in der Claude-Desktop-App als Popup über dem
  Chat, in beiden Ansichten. Schließen mit dem X oben rechts, mit Escape, mit einem Klick daneben oder mit der Zurück-Taste;
  der Chat dahinter bleibt stehen. Am Desktop mittig mit fester Höhe und den Bereichen links, auf dem Handy bildschirmfüllend.
- **Auto-Save im Popup:** Was noch aussteht, speichert das Schließen mit; „Gespeichert · Rückgängig“ erscheint im Popup. Nur
  wenn in einem Schlüssel- oder Passwortfeld etwas getippt, aber nicht übernommen ist, fragt LLMitMir „Ungespeicherte
  Änderungen verwerfen?“. Escape im Feld verwirft erst die Eingabe.
- **Adressen bleiben:** `/llmitmir/settings/…` und `/llmitmir/admin/…` öffnen das Popup; ein Wechsel der Bereiche legt
  keinen neuen Eintrag im Verlauf an, Zurück schließt das Popup.
- **Rückfragen und Meldungen über dem Popup:** Bestätigungen und die Zustimmung zu externen Modellen sind jetzt native
  Dialoge im Top-Layer (Escape bricht ab und schließt nur sie); Meldungen erscheinen im obersten offenen Popup.
- Technik: `lm-popup` kann ein X, mittige Lage und eine eigene Höhe; neues Modul `popuproute.ts` mit Test.
- Ein Popup im Popup (z. B. später das Modell-Popup im Admin) schließt mit X oder Klick daneben nur sich selbst.

### GitLab-Zugänge werden geprüft
- **Ablaufdatum und Rechte aus GitLab:** Die Prüfung eines Bearer-Tokens, der mit `glpat-` beginnt, dessen Servername „gitlab“ enthält (oder der in der
  Expertenansicht als *GitLab-Token* markiert ist), fragt bei der GitLab-Instanz nach Gültigkeit, Ablaufdatum und Rechten
  (`/api/v4/personal_access_tokens/self`; ältere Instanzen: `/api/v4/user`). Das Ablaufdatum wird als *Gültig bis*
  übernommen, sodass die Liste zwei Wochen vorher warnt. Fehlt dem Token *read_api* (oder *api*), ist er abgelaufen oder
  zurückgezogen, steht das verständlich in der Meldung.
- **Eigener Typ „GitLab“** in der Typ-Auswahl der Zugänge (einfache und Expertenansicht): nur Adresse des GitLab-Servers und Token,
  dazu der Hinweis, wo man den Token erzeugt. Er wird immer als GitLab geprüft – ohne Haken, Vorsatz oder Servernamen. Bearer-Tokens
  mit Haken bleiben unverändert; neue Bearer-Zugänge zeigen den Haken nicht mehr (dafür gibt es den Typ GitLab).
- **Neuer Zugang ohne Adresse oder Token** wird nicht angelegt (Hinweis „Bitte … ausfüllen“); Ablaufdaten stehen als TT.MM.JJJJ.
- Die Prüfung läuft wie bei den anderen Zugängen nach dem Speichern, auf Knopfdruck und wenn ein Werkzeug abgelehnt wird.
  Die GitLab-Adresse ist frei einstellbar (auch mit Unterpfad); Weiterleitungen folgt die Prüfung nicht, jede Anfrage hat
  eine Zeitgrenze.
- **Ergebnis als Popup:** Nach dem Anlegen eines Zugangs, nach „Übernehmen“ eines neuen Passworts oder Tokens (nach der Rückfrage)
  und bei „Jetzt prüfen“ öffnet sich ein Fenster mit dem Ergebnis (nicht bei Name oder Notiz, nicht beim Tippen der Adresse – dann zeigt
  die Liste den neuen Stand): grün und kurz, wenn alles stimmt; gelb, wenn der Zugang bald abläuft; rot mit Grund und nächstem Schritt, wenn er
  nicht funktioniert (z. B. fehlendes Recht, abgelehnter Token, Adresse falsch). Es liegt über allen Popups, schließt mit „Schließen“,
  Escape oder Klick daneben. „Alle prüfen“ bleibt bei der Liste, damit nicht mehrere Fenster aufgehen.
  Solange die Prüfung läuft, steht dort „Bitte kurz warten“; das Fenster geht nie von selbst zu, auch nicht durch einen Rest-Klick oder eine Taste von vorher.

### Websuche mit Recherchestufen
- **Drei Stufen:** `web_search` kennt jetzt die Tiefe *schnell* (1–2 Suchmaschinen), *normal* (2–3, Standard) und *gründlich*
  (4 und mehr). Das Modell wählt je Suche, bei dünnen Treffern oder auf Wunsch der Person höher. Bisher fragte SearXNG
  immer alle eingeschalteten Suchmaschinen, auch gesperrte. Die Engine-Listen sind Startwerte, bis ein Lauf auf dem
  Zielserver vorliegt (ADR-0009).
- **Grenzen vom Admin:** *Admin → Weitere Dienste → Websuche*: Standard- und Höchststufe, Engine-Listen je Stufe (mit
  „Zurücksetzen“) und der Rückfall auf DuckDuckGo. Höchstens drei gründliche Suchen je Antwort, danach „normal“.
- **Weniger Sperren:** Meldet SearXNG eine Engine als gesperrt (CAPTCHA, „too many requests“, „access denied“), lässt
  LLMitMir sie eine Weile aus und nimmt eine Ersatz-Engine aus der nächsthöheren Stufe (nur aus den Listen des Admins).
  Gleiche Suchen kommen zehn Minuten aus dem Speicher, höchstens drei Suchen laufen gleichzeitig.
- **Mehr für das Modell:** Treffer nennen, von wie vielen Engines sie kamen; dazu Antworten und Infoboxen (z. B. Wikipedia),
  bis zu 20 Treffer in der gründlichen Stufe und der Parameter `zeitraum` (nicht jede Engine kann ihn). Das Ergebnis nennt
  ausgefallene Engines.
- **Ehrliche Fehler:** Antwortet SearXNG nicht oder mit HTTP-Fehler (z. B. 403 ohne JSON-Format), gibt es eine verständliche
  Meldung statt eines Absturzes; Zeitlimit 10 statt 30 Sekunden.
- **Rückfall auf DuckDuckGo** bei Ausfall von SearXNG, standardmäßig an, mit Schalter im Admin-Bereich. Dann geht der
  Suchtext von der Server-IP an DuckDuckGo.
- **Test-Knopf** im Admin-Bereich (*Websuche testen*): eine Suche über alle Engines, Antwort je Engine.
- **Auto-Save mit Rückfrage:** Die Websuche speichert wie die anderen Admin-Bereiche sofort, mit „Rückgängig“. Fragt LLMitMir
  danach mehr Suchmaschinen (höhere Höchststufe, längere Listen) oder schaltet den DuckDuckGo-Rückfall ein, fragt der
  Admin-Bereich vorher nach, denn dann sehen mehr Anbieter den Suchtext. Engine-Listen speichern beim Verlassen des Feldes.
- **Anzeige im Chat (Expertenansicht):** Der Schritt „Websuche“ nennt Stufe und Engines („Gründlich · 4 Engines, 1 ausgefallen“,
  Tooltip mit Namen und Gründen). Die einfache Ansicht zeigt nichts davon.
  Der Name des Schritts bleibt dabei lesbar: Bei schmaler Spalte kürzt sich der Eingabetext zuerst (bisher schrumpfte der
  Name auf einen Buchstaben, sobald ein Chip daneben stand – auch beim Konnektor-Hinweis).

### Auto-Modus: handeln ohne zu fragen, Heikles fragt weiter
- **Moduswahl „Fragen / Auto“** unten neben dem Modell, je Chat oder Cowork (auch beim Start auf der Startseite), nur in der
  Expertenansicht und nur, wenn der Admin es der Person erlaubt. Einschalten braucht eine Bestätigung; im Kopf des Chats
  steht dann *Auto*.
- **Admin → Personen → Auto-Modus:** Hauptschalter, „Für alle erlauben“ und Ausnahme je Person; in der MCP-Tabelle eines
  Konnektors die neue Spalte *Auto* je schreibendem Werkzeug. Wer den Schutz lockert (jemand bekommt Auto, ein
  MCP-Werkzeug wird für Auto freigegeben), bestätigt das beim Auto-Save.
- **Einstellungen → Funktionen → Auto-Modus:** „Neue Code-Sessions im Auto-Modus starten“ (mit Rückfrage beim Einschalten;
  Platzhalter für den späteren Standard neuer Code-Sessions).
- **Wächter:** Statt der Karte „LLMitMir möchte …“ prüft ein Modell des Hauptanbieters, ob die Aktion zum Auftrag passt.
  Er sieht nur die Nachrichten der Person und den geplanten Aufruf – keine Werkzeug-Ergebnisse. Keine Antwort heißt fragen.
- **Immer gefragt:** Mails, Termine mit Einladungen/Absagen, Änderungen an LLMitMir selbst, Force-Push und Historie
  umschreiben, MCP-Werkzeuge ohne Freigabe für Auto (neues Feld `auto` am Werkzeug des Konnektors), neue Zugänge,
  fremde Server, Regeln (nur lesen, Datenregeln) – und alles, was nicht Zurückholbares löscht oder überschreibt.
  Nextcloud: Papierkorb und Versionen werden beim Server abgefragt; selbst Angelegtes darf Auto wieder löschen.
- **Notbremse:** nach 3 Rückfragen in Folge oder 20 je Chat pausiert Auto.
- **Teilaufgaben** (auch im Hintergrund, beide Ebenen) folgen dem Hauptchat: Ausschalten wirkt sofort, die Notbremse zählt
  den ganzen Baum, der Wächter sieht die Nachrichten der Person aus A, B und C.
- **Protokoll:** Entscheidung `automode`, dazu `auto` (erlaubt/nachgefragt) und `rv` (Rückholbarkeit), auch im CSV.
- Technik: neues HA-freies Modul `automode.py`, WebSocket-Befehl `chat/automode`, Ereignis `automode`.

### Rollen & Teams, rollenbasierte Skills und Pflichtaufgaben (Grundlage, ADR-0013)
- **Organisation:** Teams unter Gruppen (Ebene *Geschäftsführung* vorbereitet), je Einheit Mitglieder und eine oder
  mehrere Leitungen als *Leitung* oder *Stellvertretung* – auch Doppelspitzen und fusionierte Gruppen. Feste Rollen
  (Teammitglied, Teamleitung, Gruppenleitung) ergeben sich aus dem Baum, freie Rollen füllt der Admin von Hand. Berichtet
  wird an die Einheit, alle ihre Leitungen lesen mit; ohne Leitung eine Ebene höher. Standardmäßig aus.
- **Keine Rechte durch Leitung:** Eine Leitungsrolle gibt keinen Zugriff auf Chats, Projekte, Dateien, Aufgaben oder Kosten
  anderer. Jede Person sieht ihre Einheit, ihre Leitungen, ihre Rollen und alle Vorgaben für sie (`org/mine`, `bootstrap`).
- **Rollenbasierte Skills:** Zentrale Skills gelten für alle oder für bestimmte Rollen; die Person sieht sie nur lesend.
- **Pflichtaufgaben:** geplante Aufgaben je Rolle, zentral definiert, bei der Person nicht änderbar; sie laufen als die Person,
  nur mit Modellen des Hauptanbieters, und warten auf Einrichtung, bis die Person ihren eigenen Zugang zuordnet
  (`task/role_credentials`). Eigenes Tagesbudget über ein aufgebrauchtes Kontingent hinaus.
- **Admin → Rollen & Teams** (Expertenansicht): Teams und Gruppen mit Leitungen und Mitgliedern, Rollen umbenennen und
  beschreiben, freie Rollen, Pflichtaufgaben; an zentralen Skills „Gilt für“. Speichert automatisch mit „Rückgängig“;
  Einschalten, Einheit löschen, Leitung ändern und Schreibrechte einer Pflichtaufgabe fragen nach.
- **Für die Person** (beide Ansichten): *Einstellungen → Allgemein → Meine Organisation*, Pflichtaufgaben mit Schloss unter
  *Geplant* (nur lesen, eigenen Zugang zuordnen), rollenbasierte Skills unter *Skills*.
- Technik: `org.py`, `roletasks.py` (HA-frei, getestet), Bereiche `org` und `role_tasks` von `admin/save` (Version,
  Rückfrage), `orgadmin.ts`, `roletask.ts`, Datenblatt `docs/ROLLEN.md`.

### Nachricht schreiben und Schreibstil lernen (Expertenansicht)
- **Nachricht schreiben:** Ein Popup entwirft aus einem Prompt eine Mail oder lässt sie selbst schreiben. Das Promptfeld
  bleibt offen, der Entwurf ist bearbeitbar; Knöpfe *Ablehnen*, *Neu generieren*, *Kopieren* und *Annehmen + Versenden*.
  Gesendet wird erst nach 10 Sekunden mit *Rückgängig*; der Entwurf übersteht ein Neuladen. Zu öffnen an jeder Antwort im
  Chat, an gelesenen Mails (*Antworten* mit Absender und „Re:“) und in der Seitenleiste.
- **Sicher senden:** Das Modell schreibt nur den Entwurf (ohne Werkzeuge, internes Modell) und sendet nie. Beim Senden
  gelten dieselben Regeln wie beim Werkzeug `mail_send` (Zugang mit Schreibrecht, „nur lesen“ sperrt), dazu ein Eintrag
  im Zugriffsprotokoll ohne Inhalt.
- **Schreibstil lernen:** Im Chat „Lerne meinen Schreibstil“ – LLMitMir sammelt eigene Texte (gesendete Mails mehrerer
  Zugänge, Dateien, Nextcloud-Ordner, eingefügte Texte), entfernt Zitate, Signaturen und Kontaktdaten, nennt Menge und
  Aufwand, wertet in Stufen je Textart aus und zeigt drei Probetexte. Gespeichert wird nach Bestätigung ein persönlicher
  Skill „Mein Schreibstil“, nur für interne Modelle. Rohtexte werden nie gespeichert.
- **Lernen aus Korrekturen** (an, abschaltbar): Ändert man einen Entwurf stark, merkt sich LLMitMir die Beobachtung (nicht
  den Text) am Stilprofil; die nächsten Entwürfe berücksichtigen sie.
- Technik: `styleprofile.py`, `messages.py`, Werkzeuge `style_collect`, `style_analyze`, `style_profile_save`,
  WebSocket `message/options`, `message/generate`, `message/send`, `style/get`, `style/observation_delete`,
  `style/learn`; Bauteil `lm-message`; ADR 0015.
- **Einstellungen → Funktionen → Schreibstil** (Expertenansicht): Stilprofil ansehen oder lernen lassen, „Aus meinen
  Korrekturen lernen“ an/aus (Auto-Save mit Rückgängig), Beobachtungen einzeln löschen; ab zehn Beobachtungen *Nachschärfen*
  (Chat mit Änderungskarte, ohne neue Texte).
- **Admin → Weitere Dienste → Nachrichten:** Schalter „Nachrichten generieren“ (blendet Popup und Einstiege aus) und
  „Schreibstil lernen“ (sperrt Analyse und Beobachtungen; vorhandene Profile bleiben nutzbar), beide standardmäßig an.

### LLMitMir Code statt Cowork (ADR-0016)
- **Code ersetzt Cowork:** Oben in der Seitenleiste schaltet **Chat | Code** um. Unter *Code* stehen die Code-Sessions,
  neu unter *Neue Code-Session* (`/code`; der alte Weg `/cowork` führt dorthin). Vorhandene Coworks werden beim Laden zu
  Code-Sessions mit Umgebung *Arbeitsbereich* – Verlauf, Dateien, Freigaben und Projekt bleiben. Nur Expertenansicht.
- **In einem Ordner arbeiten:** Ein Chip im Eingabefeld wählt die Umgebung – *Arbeitsbereich*, ein **GitLab-Ordner**
  (über die GitLab-API, ohne Klon und Werkbank; alle Änderungen einer Antwort werden **ein Commit**, unter der Antwort mit
  Link) oder ein **Nextcloud-Ordner** (WebDAV mit ETag-Prüfung). Neue Werkzeuge `code_list`, `code_read`, `code_write`,
  `code_edit`, `code_move`, `code_delete`, `code_status`.
- **Wie Claude Code:** Die `CLAUDE.md` des Ordners und der Ordner darüber gelten von selbst, die eines Unterordners bei
  Bedarf. Geschrieben wird nur im gewählten Ordner, höchstens 50 MB je Datei.
- **Konflikte:** Hat sich eine Datei seit dem Lesen geändert, fragt eine Karte (neu anwenden, Kopie, überschreiben);
  geplante Aufgaben legen immer eine Kopie an.
- **Aufgaben und Projekte:** Eine geplante Aufgabe kann in einem Ordner arbeiten (`task_save` mit `ordner`, Freigabe
  `code_write`, ein Commit je Lauf), ein Projekt einen Standard-Ordner haben – Felder *Ordner (Code)* und
  *Standard-Ordner für Code* auf den Seiten, mit Auto-Save.
- **Admin → Code:** Grenze je Datei (0–300 MB) und je Person Code, GitLab und Nextcloud ein oder aus, mit Auto-Save.
  Texte in Einstellungen und Admin sagen jetzt „Code“ bzw. „Code-Session“ statt „Cowork“.

### Auto-Save mit „Rückgängig“ im Admin-Portal und auf allen Seiten
- **Kein Speichern-Knopf mehr:** Schalter und Auswahl speichern sofort, Text- und Zahlenfelder nach einer Sekunde Pause oder beim
  Verlassen des Feldes. Unten steht acht Sekunden lang „Gespeichert · … [Rückgängig]“, mit Zähler bei mehreren Änderungen.
- **Schlüssel, Passwörter und Tokens** speichert erst „Übernehmen“ am Feld.
- **Heikle Änderungen fragen nach** (Schlüssel, Basis-URL, Konnektor oder Werkbank entfernen, Schutz lockern, sich selbst aussperren).
  Der Server nimmt sie nur mit Bestätigung an.
- **Zwei Admins überschreiben sich nicht mehr:** Jeder Bereich hat eine Versionsnummer; bei einem Konflikt lädt die Seite neu.
- **Zugriffsprotokoll:** Auto-Saves innerhalb einer Minute ergeben einen Eintrag mit Zähler, „Rückgängig“ einen eigenen.
  Skills werden nach Änderungen an Richtlinien erst nach 30 Sekunden Ruhe neu geprüft.
- **Auch für alle Personen:** persönliche Einstellungen, Projekte, Aufgaben, Skills, Zugänge, Dashboards und Kacheln speichern
  automatisch, auch in der einfachen Ansicht. Neu angelegt wird weiter mit „Anlegen“. Rückfrage bei Löschen (neu auch für
  einzelne Dateien), neuen Passwörtern und Schlüsseln, kürzerer Aufbewahrung und gelockertem Schutz (Schreibrechte,
  externe Modelle). Zwei Geräte oder zwei Personen überschreiben sich nicht mehr (Versionsnummer je Objekt).

### Modellgruppen
- **Admin → Modelle** ordnet alle Modelle aller Anbieter in Gruppen. Beim Update entstehen „{Hauptanbieter} lokal“ (bei SAIA
  „GWDG lokal“) und „Extern“; neue Modelle stehen unter „Nicht zugeordnet“ (mit „!“ am Menüpunkt). Gruppen anlegen, umbenennen,
  umsortieren, mit Hinweistext versehen, eingeklappt starten lassen, löschen (mit Rückfrage); Modelle per Ziehen verschieben.
- **Modell-Popup** statt der Tabelle „Verfügbare Modelle“: freigegeben, Gruppe, Kontext bzw. Preise, wer es nutzen darf, Eignung
  und Auslastung an einer Stelle. „Wer darf?“ schaltet eine ganze Gruppe für eine Person.
- **Modellmenü im Chat:** oben das aktive Modell, darunter die Gruppen in der Reihenfolge des Admins, Modelle ohne Gruppe unter
  „Weitere“. Sicherheitshinweise bleiben automatisch. Freigaben, Automatik, Notfall und Limits ändern sich nicht.

### Kontextanzeige nach einem Modellwechsel
- **Richtige Größe sofort:** Wechselt man im Chat das Modell, rechnet die Kontextanzeige im Eingabefeld gleich mit der
  Größe des neuen Modells. Vorher stand bis zur nächsten Antwort noch die Größe des alten Modells da. Der Server merkt
  sich dazu, für welches Modell er die Größe zuletzt gemeldet hat (`usage.context_model`).

### Sektionen in der Seitenleiste (nur Expertenansicht)
- **Sektionen** ordnen die Seitenleiste: Eine Sektion fasst **Projekte** und **Chats ohne Projekt** zusammen, sonst nichts
  (keine Anweisungen, Rechte oder Kosten). Sie sind nur für dich sichtbar, nicht verschachtelt, und ob sie **auf- oder
  zugeklappt** sind, wird gespeichert und gilt auf allen deinen Geräten.
- **Aufbau:** Angeheftet → Sektionen → Projekte (ohne Sektion) → Zuletzt. Das „+“ neben *Sektionen* legt eine an und öffnet
  gleich den Namen. Das Menü einer Sektion (drei Punkte) bietet *Umbenennen*, *Farbe*, *Sektion nach oben/unten* und *Löschen*
  (Projekte und Chats darin bleiben erhalten).
- **Einsortieren:** Projekte und Chats lassen sich mit der Maus auf eine Sektion ziehen oder über ihr Menü (*In Sektion
  verschieben*) einsortieren; Projektzeilen haben dafür jetzt ein Menü. Auf dem Handy öffnet langes Halten die Auswahl.
  Chats **in** einem Projekt stehen in der Sektion ihres Projekts und lassen sich nicht einzeln in eine Sektion ziehen
  (sonst würden sie das Projekt mit seinen Zugängen und Rechten verlassen).
- In der einfachen Ansicht erscheinen Sektionen noch nicht; alles steht dort wie bisher lose in der Liste.
- Technik: neues HA-freies Modul `sections.py`; WebSocket-Befehle `section/save`, `section/move`, `section/delete`,
  `section/assign`; neues Feld `section_id` an Projekten und Hauptchats; `frontend/src/sections.ts` (Einteilung, getestet).

### Split-Screen mit Session Rail
- **Seitenbereich am Chat** (Expertenansicht): Icon oben rechts oder **Strg+.** (⌘.) öffnet rechts einen Bereich, in der
  Breite verschiebbar (Maus, Pfeiltasten am Griff, Doppelklick = Startbreite). Breite und offen/zu merkt sich jedes Gerät;
  Coworks starten offen, Chats geschlossen. Auf dem Handy und in schmalen Fenstern liegt er als Vollbild über dem Chat.
  Die feste rechte Spalte der Coworks geht darin auf.
- **Session Rail:** Abschnitte *Kontext*, *Geladene Skills*, bei Coworks *Fortschritt* und *Dateien*, dann *Info*.
  Der Kontext erscheint nach Art aufgeschlüsselt und absteigend (Werkzeuge auch je Gruppe), mit freiem Platz, der
  Kürzungsgrenze von 75 % und dem, was bei der letzten Anfrage gekürzt wurde. Skills getrennt nach *immer aktiv (vom
  Admin)* und *in diesem Chat geladen*, mit Größe und Hinweis, wenn sie gekürzt wurden oder herausgefallen sind.
- **Menü am Kontext-Ring:** neuer Eintrag *Kontext im Detail* öffnet die Rail.
- Technik: neues HA-freies Modul `ctxparts.py` (Messung je Anfrage, gespeichert als `chat.ctx`, mitgeschickt im Ereignis
  `usage`); `_fit_context` zählt Kürzungen mit; Erweiterungspunkt `registerSideTab`/`openSide` für weitere Reiter.

### Globale Suche statt Seite „Chats“, Farbmarken
- **Suchen per Popup:** Der Eintrag *Chats* in der Seitenleiste wird zu *Suchen* (dazu **Strg+K**, am Mac ⌘K). Das Popup
  sucht in allem – Chats mit ihrem **Inhalt**, Projekte, geplante Aufgaben – und zeigt die **relevantesten** Treffer zuerst,
  mit markierten Ausschnitten. Reiter *Alles*, *Chats*, *Code* (Coworks, Expertenansicht), *Geplant*, *Projekte*;
  Pfeil links/rechts wechselt den Reiter, Escape schließt, unten steht eine Legende der Tasten. Die Seite *Chats* entfällt,
  die alte Adresse öffnet das Popup. Gilt in beiden Ansichten (einfach: ohne *Code*, kürzere Legende und Hilfe).
- **Filter mit „/“:** `/projekt`, `/zeit`, `/modell`, `/farbe` mit Vorschlägen beim Tippen; ein Filter steht als Chip im
  Suchfeld. Sortierung nach Relevanz, Neueste oder Farbe.
- **Bessere Treffer:** alle Wörter statt eines zusammenhängenden Textes, ü = ue, Titel und Wortanfang zählen mehr, neue Chats
  bekommen einen kleinen Bonus. Für Erfahrene: `"Wortfolge"`, `rech*`, `me?er`, `-wort`, `a OR b`, `titel:wort` (Hilfe
  hinter „?“). Ausschnitte aus Werkzeugergebnissen zeigen lesbaren Text statt JSON.
- **Suchindex im Arbeitsspeicher:** Die Grenze von 400 Chats fällt weg; geänderte Chats werden beim nächsten Suchen neu
  gelesen, und die Suche leert den Zwischenspeicher offener Chats nicht mehr. Der Admin stellt unter *Weitere Dienste →
  Chatsuche* die Höchstzahl ein (Standard 5000, 0 = aus) und kann *Jetzt aufräumen*.
- **Farbmarken:** zwölf Grundfarben für Chats (Menü → *Farbe*) und Projekte (Projektseite), als Punkt in Seitenleiste und
  Suche. Grundlage für spätere Hintergründe.
- Technik: neuer WebSocket-Befehl `search` (ersetzt `chat/search`), `admin/search_index_trim`; neues Bauteil `lm-popup`
  (natives `<dialog>`, Escape, Fokus) für weitere Popups.

### Seitenleiste: Chat-Menü mit Untermenü, Umbenennen, Ziehen
- **„In Projekt verschieben“ ist ein Untermenü:** Im Menü eines Chats (die drei Punkte) steht der Eintrag in einer Zeile. Fährt man
  mit der Maus darüber, klappt rechts die Liste der Projekte auf (bei Platzmangel links); liegt der Chat schon in einem
  Projekt, steht dort zusätzlich *Aus Projekt entfernen*. Auf dem Handy öffnet ein Tippen das Untermenü, ein zweites schließt es.
  Mit der Tastatur: Pfeil hoch/runter geht durch die Einträge, Pfeil rechts öffnet das Untermenü, Pfeil links und
  Escape schließen es, Escape schließt auch das ganze Menü. Das Untermenü ist ein neues, wiederverwendbares Bauteil (`lm-submenu`).
- **Umbenennen im Menü:** Der Eintrag *Umbenennen* schreibt den Titel direkt in der Seitenleiste um (Enter speichert, Escape verwirft).
- **Menüs werden nicht mehr abgeschnitten:** Menüs (Chat-Menü in der Seitenleiste, Menüs am Eingabefeld) klappen nach oben
  auf, wenn unten kein Platz ist, und umgekehrt; scrollt man die Liste, geht das Menü zu.
- **Ziehen auf ein Projekt funktioniert wieder:** Das Ziehen eines Chats auf ein Projekt in der Seitenleiste fand wegen der
  Shadow-DOM-Kapselung des Panels nie ein Ziel. Jetzt leuchten Projekte beim Ziehen als mögliche Ziele auf, auch der
  aufgeklappte Bereich eines Projekts gilt als Ziel, und die Liste scrollt am Rand mit. Auf dem Handy bleibt es beim langen Halten mit
  Projektauswahl, damit Scrollen und Tippen nichts verschieben.

### Schalter, Herkunft der Modelle, Versionsanzeige
- **Schalter statt Häkchen:** Alle Ein/Aus-Einstellungen im Admin-Portal (Freigaben je Person und Modell, Dienste eines Konnektors,
  Werkzeug-Freigaben) und in den Einstellungen der Personen (Projekte, Aufgaben, Skills, Sprache, Protokoll) sind jetzt Schalter. Eine
  gemeinsame Komponente (`frontend/src/switch.ts`) sorgt für gleiches Aussehen in Hell und Dunkel und für Bedienung per Tastatur und
  Bildschirmleser. Häkchen bleiben bei Mehrfachauswahlen und Bestätigungen.
- **Herkunft der Modelle:** *Admin → Modelle* zeigt bei jedem Modell, von welchem Anbieter es kommt.
- **Version immer sichtbar:** Die Versionsnummer steht in jeder Ansicht unten links im Hauptfenster, dezent grau.

### Chat hängt nicht mehr nach einem Fehler des Anbieters
- **Fehlermeldung kommt an:** Lehnte der Anbieter eine Anfrage ab, stand die Meldung nur im gespeicherten Verlauf. Die
  offene Ansicht zeigte kurz „Denkt nach …“ und dann nichts, als nähme der Chat keine Nachricht mehr an. Jetzt erscheint
  die Meldung sofort, und der Lauf wird auch dann freigegeben, wenn beim Abschluss etwas schiefgeht.
- **Abgelehnte Parameter:** GPT-Modelle mit Denkphase lehnen `temperature` ab (HTTP 400). LLMitMir erkennt solche
  Parameter in der Fehlermeldung, fragt ohne sie neu und merkt sich das je Modell 30 Tage (`params.py`).
- **Ablehnung im Stream:** Meldet der Server einen Fehler wie 400 oder 422 mitten im Stream, wiederholt LLMitMir die
  Anfrage nicht mehr bis zum Ende der Wartezeit (bisher bis zu 4 Minuten im Chat, 6 Stunden in Aufgaben).
- **Nur Gedanken, keine Antwort:** Lieferte ein Modell nur seine Denkphase (oder war sein Token-Limit dabei schon
  voll), endete der Lauf still, und im Chat stand nur „Gedanken“. Jetzt steht eine Meldung mit „Erneut versuchen“ da.
- **Stillstand mitten in der Antwort:** Sendet ein Modell nach den ersten Tokens 5 Minuten lang nichts mehr, endet der
  Lauf mit einer Meldung (bisher erst nach 15 Minuten oder gar nicht). Reißt die Verbindung mitten in der Antwort ab,
  fragt LLMitMir nicht mehr still von vorn – vorher standen Text und Gedanken dann doppelt da.

### Zwischenprompts und Teilaufgaben auf zwei Ebenen (Expertenansicht)
- **Zwischenprompts:** Eine Nachricht, die während einer Antwort kommt, sieht das Modell schon an der nächsten
  Schrittgrenze und ordnet sie ein: eingebaut, Aufgabe geändert oder kommt danach dran. Eine graue Zeile mit Icon zeigt
  die Entscheidung. Ohne Einordnung gilt „danach“, am Ende der Aufgabe kommt sie dran.
- **Hauptchat sofort frei:** Teilaufgaben laufen im Hintergrund, ihr Ergebnis kommt als Meldung in dieselbe
  Warteschlange und startet den Chat von selbst. `unterchat_warten`, wenn das Modell die Ergebnisse gleich braucht.
- **Zweite Ebene:** Eine Teilaufgabe darf selbst noch einmal aufteilen (höchstens 3 je Antwort). Meldungen und
  Rückfragen (`rueckfrage_stellen`) gehen nur an den direkten Elternchat; Freigaben erscheinen in allen Chats darüber.
- **Stopp und Alle anhalten:** Stopp hält nur den eigenen Lauf an, *Alle anhalten* im Hauptchat den ganzen Baum.
- **Admin → Modelle → Teilaufgaben:** Grenzen als Standard und je Person, Regler *Wie gern aufteilen?* und eine Stufe
  mehr bei kleinem Kontextfenster (abschaltbar).
- **Weiterschreiben und Freigaben:** Eine neue Nachricht beantwortet nur die offenen Karten des eigenen Chats, nicht
  die von laufenden Teilaufgaben.
- Die einfache Ansicht bleibt vorerst, wie sie war.

### Freigaben
- **Weiterschreiben beantwortet offene Karten:** Schreibt die Person eine neue Nachricht, während Freigaben oder
  Rückfragen offen sind, gelten sie als „Ohne sie weitermachen“. Danach kommt die neue Nachricht wie gewohnt dran.

### Sprache beim Sprechen
- **Eigene Einstellung, unabhängig von der Oberfläche:** *Einstellungen → Allgemein → Sprache → Sprache beim
  Sprechen*, Standard „Automatisch erkennen“, oder eine feste Sprache. Bisher bekam die Spracherkennung die Sprache der
  Oberfläche vorgegeben; bei englischer Oberfläche übersetzte Whisper deutsch Gesprochenes ins Englische (im Test:
  3:47 Minuten deutsch gesprochen, fast alles kam englisch zurück; mit automatischer Erkennung vollständig deutsch).
  Gilt für Spracheingabe, Sprachgespräch und Tonaufnahmen als Anhang.

### Behoben
- **Code: Ordnergrenze vollständiger geprüft.** Mit dem Zugang eines Ordners erreichen Nextcloud- und HTTP-Werkzeuge auch über den alten
  WebDAV-Endpunkt, als Ziel von Verschieben/Kopieren sowie über Papierkorb und Versionen nur noch die Ordner der Code-Session.
- **Auto-Modus: Force-Push fragt auch mit globalen Git-Optionen.** `git -C <ordner> push --force` und ähnliche Aufrufe
  gelten wie `git push --force` und fragen immer.
- **Auto-Modus: harmlose Werkbank-Befehle strenger erkannt.** Befehle, die über eine Umleitung oder eine Option in eine
  Datei schreiben, gelten nicht mehr als harmlos und gehen wieder über den Wächter.
- **„Nur diese Personen“ gilt auch für LLMitMir Code und „Nachricht schreiben“.** Wer aus der Liste eines Konnektors
  genommen wird, kann seinen Zugang dort nicht mehr nutzen.
- **Entladen wartet nicht mehr auf offene Fragen.** Eine unbeantwortete Freigabe hielt das Neuladen oder Entfernen der
  Integration bis zu einer Stunde auf. Jetzt werden offene Fragen dabei abgelehnt. Im Einrichtungs-Chat öffnet sich das
  Formular nur noch für Konnektoren, die die Person nutzen darf.
- **Popups: Die linke Leiste scrollt nicht mehr mit.** In *Einstellungen* und *Admin* scrollte die ganze Seite und die
  Leiste klebte nur – sie wanderte mit dem Titel nach oben und scrollte mit, sobald sie höher als das Fenster war. Jetzt
  stehen Titel und Leiste, Leiste und Inhalt scrollen getrennt (auch auf dem Handy: Titel und Reiterleiste bleiben oben),
  und ein neuer Bereich beginnt oben. Im Modell-Popup des Admins bleibt der Kopf stehen. Rückfragen und das Prüf-Popup
  scrollen bei sehr langem Text in sich. Auf der Seite „Kein Zugriff“ ist der eingebettete Admin wieder bis unten erreichbar.
- **Spracherkennung brach bei Last mit „HTTP 429“ ab.** SAIA begrenzt die Abschriften auf 10 je 10 Sekunden *pro
  Konto* (nicht pro Schlüssel); laufen mehrere Instanzen oder Personen auf demselben Konto, half die eigene Drosselung
  nicht. Die Spracherkennung wartet ein kurzes Limit jetzt ab (bis 15 Sekunden) und versucht es neu, Serverfehler
  (5xx) zweimal. Am Limit sagt die Ansicht, wann es wieder geht, statt den Fehlertext des Anbieters zu zeigen.
- **Ein als 403 gemeldetes Limit sperrt den Schlüssel nicht mehr.** Bisher galt jede 403 im Chat als „Schlüssel
  abgelehnt“ und legte ihn 15 Minuten still; steht im Text ein Limit, wird jetzt gewartet und neu versucht.
- **Lange Diktate:** Ab etwa 8,5 Minuten lehnte Home Assistant die Aufnahme ab (mehr als 16 MB, „HTTP 413“). Lange
  Aufnahmen gehen jetzt in Stücken von höchstens 4 Minuten an die Spracherkennung, geteilt an einer leisen Stelle.
- **Sprachgespräch spart Abschriften:** Höchstens eine Zwischenabschrift ist unterwegs, bei langen Äußerungen kommen
  sie seltener (jede schickt die ganze bisherige Aufnahme), und ist der Schlüssel ausgelastet, wird sie ausgelassen
  statt angestellt – vorher konnte die eigentliche Abschrift dahinter 20 Sekunden warten. Eine Äußerung von 60
  Sekunden braucht jetzt etwa 8 statt bis zu 50 Anfragen. In Bereitschaft prüft der Roboter seltener (bis alle 8
  Sekunden), solange niemand seinen Namen sagt, damit ein laufender Fernseher nicht das Tageslimit verbraucht.

## 2.3.0 – Chat-Titel aus dem Inhalt, Aufgaben nach Vorschlag des Admins, freiere Konnektoren

Chats bekommen einen kurzen Titel, der ihr Thema benennt. Der Admin kann geplante Aufgaben vorschlagen, die jede Person
in einem geführten Chat für sich einrichtet. Konnektoren fragen nur noch die Felder ab, die sie wirklich brauchen, und
der Typ Sonstiges hat eigene Felder. Projekte schalten die Werkzeuge ihrer vorab erlaubten Zugänge gleich ein, und
Mail-Anhänge kommen wieder vollständig an.

### Chat-Titel aus dem Inhalt
- Chats heißen nicht mehr nach den ersten Wörtern der Nachricht: Nach der ersten Antwort schreibt ein sparsames Modell
  im Hintergrund einen kurzen Titel (2 bis 5 Wörter), der das Thema benennt; nach der vierten Nachricht wird er einmal
  nachgeschärft. Selbst umbenannte Chats behalten ihren Namen, ältere automatisch benannte Chats bekommen beim
  nächsten Lauf einen besseren Titel.

### Geplante Aufgaben nach Vorschlag des Admins
- **Vorschlag am zentralen Skill:** *Admin → Zentrale Skills → Als geplante Aufgabe vorschlagen* legt Titel,
  Kurzbeschreibung, vorgeschlagenen Auftrag, Einrichtungshinweise, Zeitplan und Benachrichtigung fest.
- **Unter „Geplant → Vorschläge“** sehen alle Personen den Vorschlag (für sich ausblendbar). **Einrichten** öffnet einen
  geführten Chat, der Schritt für Schritt durch die Einrichtung führt und die Aufgabe nach den Wünschen der Person mit
  `task_save` anlegt – die Person bestätigt die Änderungskarte.
- **Zentraler Skill sichtbar, aber nicht änderbar:** Wer eine solche Aufgabe hat, sieht den Skill unter *Skills →
  Zentrale Skills* (nur lesen). Jeder Lauf lädt ihn zuerst; fehlt er, steht das im Bericht.
- **Admin-Übersicht der zentralen Skills als Kacheln** wie bei den Konnektoren; ein Klick öffnet den Skill zum Bearbeiten.

### Konnektoren: Felder abschalten, Typ Sonstiges nutzbar
- **Nicht gebrauchte Felder abschalten:** Im Admin-Editor eines Konnektors hat jedes Feld einen Schalter. Ausgeschaltete
  Felder sieht die Person beim Verbinden nicht, und die automatische Prüfung verlangt sie nicht mehr – vorher musste sie
  leer gelassene Felder ausfüllen oder bekam „Feld fehlt“.
- **Typ Sonstiges (Schlüssel/Wert):** Der Admin legt die Felder jetzt selbst an (Name, Beschriftung, geheim, optional
  fester Wert). Vorher hatte die Person beim Verbinden kein einziges Feld zum Eintragen.
- Ohne automatische Prüfung zeigt das Formular „Gespeichert“ statt „Die Anmeldung funktioniert“; sind alle Felder fest
  vorgegeben, sagt es, dass nichts einzutragen ist.

### Behoben
- **Projekt-Chats fragten trotz vorab erlaubter Konnektoren erneut nach:** Ein Projekt erlaubte den Zugang eines
  Konnektors zwar vorab, seine Werkzeuggruppe (Nextcloud, E-Mail, Exchange, HTTP, MCP) war in neuen Chats aber aus –
  jeder neue Chat fragte „Werkzeuggruppe nutzen?“, und „Immer erlauben“ galt nur für diesen einen Chat. Jetzt schaltet
  ein Projekt die Werkzeuge seiner Zugänge in seinen Chats und Coworks gleich ein, und „Immer erlauben“ für eine
  Werkzeuggruppe gilt im ganzen Projekt (auf der Projektseite unter *Werkzeuge & Freigaben* zurücknehmbar).
  Ausgeschaltete Werkzeuge des Projekts und die Rückfragen für schreibende Aktionen bleiben, wie sie sind.
- **Mail-Anhänge mit 0 Byte** (Exchange und IMAP):
  - *Senden über Exchange (EWS):* Die MIME-Datei ging mit Pythons nackten LF-Zeilenenden an Exchange; Exchange liest
    MIME nur mit CRLF richtig, Anhänge kamen leer an. Gesendet wird jetzt mit CRLF (auch die Kopie in „Gesendet“
    über IMAP).
  - *Lesen signierter Mails:* Bei S/MIME-signierten oder verschachtelten Nachrichten erschien ein namenloser Anhang
    „anhang-1“ mit 0 Byte, die eigentlichen Dateien fehlten. Container werden jetzt aufgeklappt, die Signatur
    (`smime.p7s`) erscheint nicht mehr als Anhang.
  - *Angehängte Nachrichten* („als Anlage weiterleiten“, Outlook-Elemente) kamen mit 0 Byte; sie werden jetzt als
    `.eml`-Datei gespeichert.
- Menü am Ring neben dem Eingabefeld mit eingeschalteten genauen Zahlen: Beim Kontext lagen Hinweis und Tokenzahl
  übereinander, und unter *Genaue Zahlen* brachen Zeitraum und Werte wild um. Jetzt stehen die Zahlen sauber unter dem
  Balken, Anfragen und Tokens rechts untereinander, das Menü ist etwas breiter.
- Anfragen erscheinen als ganze Zahl mit Tausenderpunkt („4.000“ statt „4,0k“), sehr große Tokenzahlen als „1,2 Mrd.“.
- „Diese Stunde“ zeigt höchstens „Setzt in 1 Std. zurück“, auch wenn der Anbieter eine längere Rücksetzzeit meldet.

## 2.2.0 – Sprachauswahl, Limits in Prozent, neue Meldung zu Modellaufrufen

LLMitMir spricht jetzt durchgängig Englisch oder Deutsch, je nach Wahl in den Einstellungen. Die Limits zeigt es wie die
Claude-Desktop-App als Prozent mit Rücksetzzeit statt als Rohzahlen, und wird eine Antwort lang, fragt eine Meldung über dem
Eingabefeld, wie es weitergehen soll – mit „Weitermachen“, „Zum Ende kommen“ oder „Stopp“. Lange Codeblöcke stehen
eingeklappt da und haben einen Kopierknopf, und der Admin kann die Reihenfolge der Konnektoren festlegen.

### Sprachauswahl und durchgängig Englisch
- **Sprachauswahl** unter *Einstellungen → Allgemein → Sprache*: Deutsch, English oder „Automatisch“ (folgt dem Profil
  in Home Assistant). Weitere Sprachen brauchen nur eine Datei `locales/<code>.json` (siehe docs/ENTWICKLUNG.md).
- **Englisch durchgängig:** Bisher waren viele Texte trotz englischer Oberfläche deutsch. Jetzt sind alle Seiten,
  Dialoge, Karten und Hinweise übersetzt, ebenso Fehlermeldungen und Hinweise des Servers (Zeitpläne, Prüfungen der
  Zugänge, Werkzeugnamen, Kontingente), Push-Nachrichten, Datum und Zahlen, der Prompt für den Import aus Claude und die
  Anleitung zur Werkbank (docs/WERKBANK.en.md).
- Die Modelle antworten in der gewählten Sprache; Spracheingabe und Sprachgespräch folgen ihr.
- Neue Tests verhindern deutsche Texte ohne Übersetzung im Panel und in den Meldungen des Servers.

### Limits verständlich in Prozent (wie in der Claude-Desktop-App)
- **Nutzungslimits nur noch in Prozent:** Das Menü am Ring neben dem Eingabefeld und *Einstellungen → Verbrauch*
  zeigen je Limit einen Balken mit „23 % verbraucht“ und „Setzt in 3 Std. 12 Min. zurück“: *Diese Stunde*, *Heute*
  (es zählt, was zuerst ausgeht – Tageskontingent oder Schlüssel) und *Externe Modelle · diesen Monat*. Statt Rohzahlen wie
  „380 / 1000“ steht dort, wie viel verbraucht ist und wann es weitergeht.
- **Genaue Zahlen auf Wunsch:** *Einstellungen → Verbrauch → Genaue Zahlen anzeigen* blendet Anfragen, Tokens und Euro
  wieder ein – unter den Balken, im Menü am Eingabefeld, im Verlauf und bei den geplanten Aufgaben.
- **Hinweis ab 80 %** über dem Eingabefeld, auch in der einfachen Ansicht („Du hast 85 % deines Limits für heute
  verbraucht · Setzt in 3 Std. zurück“); bei 100 % in Rot.
- Meldungen bei erreichtem Tageskontingent oder Monatslimit nennen keine Rohzahlen mehr, sondern wann es weitergeht.

### Limit der Modellaufrufe: neue Meldung über dem Eingabefeld
- Aus „Schritten“ werden überall **Modellaufrufe** – im Panel, in Meldungen, Push-Nachrichten und auf der Seite *Geplant*.
- Wird das Limit einer Antwort knapp, erscheint statt der Karte im Verlauf eine **gelbe Meldung direkt über dem
  Eingabefeld** (mit Animation) und drei klaren Möglichkeiten: **Weitermachen**, **Zum Ende kommen** und **Stopp**. Die
  genauen Zahlen bleiben verborgen. Die Frage kommt jetzt **auch in der einfachen Ansicht**.
- Endet eine Antwort am Limit, bietet eine **rote Meldung** an, mit einem Klick weiterzumachen.
- Das Menü am Eingabefeld zeigt während einer Antwort, wie viel von ihren Modellaufrufen verbraucht ist.

### Codeblöcke im Chat
- Jeder Codeblock hat eine Kopfzeile mit Sprache und **Kopieren** oben rechts – der ganze Inhalt landet mit einem Klick in
  der Zwischenablage.
- **Lange Codeblöcke** (mehr als 15 Zeilen) stehen eingeklappt da und lassen sich mit „Alle … Zeilen anzeigen“ weich
  aufklappen. Mehrere Blöcke hintereinander bleiben so übersichtlich.

### Konnektoren umsortieren
- Unter *Admin → Zugänge & Konnektoren* gibt es **Reihenfolge ändern**: Kacheln ziehen oder mit Pfeilen verschieben. In
  dieser Reihenfolge sehen alle Personen die Konnektoren (bisher nach dem Anlegedatum).

## 2.1.0 – Plugins-Seite, geführte Einrichtung von Konnektoren, richtige Kontextgröße

Skills, Konnektoren und Zugänge liegen jetzt zusammen auf der neuen Seite *Plugins*. Konnektoren lassen sich in einem
geführten Chat einrichten und mehrfach verbinden, ohne dass das Modell Anmeldedaten sieht. Außerdem rechnet LLMitMir mit
den richtigen Kontextgrößen der SAIA-Modelle, deshalb werden lange Chats nicht mehr zu früh gekürzt.

### Plugins
- **Neue Seite „Plugins“** im Hauptmenü und unter *Einstellungen → Plugins* (wie in der Claude-Desktop-App) mit den Reitern
  Konnektoren, Skills und Zugänge. Die bisherigen Menüpunkte Skills, Konnektoren und Zugänge sind darin aufgegangen.
- **Zugänge und Skills von Konnektoren** stehen ausgegraut unter „… von Konnektoren“ mit dem Namen des Konnektors und
  lassen sich nur über den Konnektor öffnen, ändern oder löschen – auch nicht mehr versehentlich im Chat.

### Konnektoren
- **Geführte Einrichtung im Chat:** „Konnektor einrichten“ öffnet einen eigenen Chat, der nach einer
  Einrichtungsanleitung des Admins Frage für Frage durchführt. Anmeldedaten trägt die Person in ein Formular im Chat ein –
  das Modell sieht sie nie. LLMitMir prüft die Verbindung sofort.
- **Direkt nach dem Verbinden festlegen, wofür der Zugang verwendet werden darf:** je Dienst „nur lesen“ oder „lesen
  und schreiben“ (GWDG/EWS), sonst „nur lesen“ oder „lesen und schreiben“, dazu Freigabe für externe Modelle und
  Ablaufdatum. Danach kann ein **Skill der Verbindung** hinterlegt werden.
- **Konnektoren mehrfach verbinden**, z. B. GitLab mit je einem Token für mehrere Projekte (bis zu 10 je Konnektor).
- **Im Chat sichtbar, wenn ein Konnektor verwendet wird:** Der Schritt trägt den Namen des Konnektors (bei mehreren
  Verbindungen auch den der Verbindung), statt nur „HTTP-Anfrage“.
- **Admin:** Konnektoren als Kacheln; ein Klick öffnet den Konnektor zum Bearbeiten. Neues Feld
  *Einrichtungsanleitung für den geführten Chat*.
- **GWDG-Exchange:** Die Felder heißen E-Mail-Adresse, Benutzerkennung und Passwort (auch auf der Seite der Konnektoren).

### Zugänge
- **„Nur lesen“ für alle Zugänge ohne Dienste** (Nextcloud, Token, API-Key …): schreibende Aufrufe und Werkbank-Befehle mit
  dem Zugang lehnt LLMitMir ab.

### Modelle
- **Kontextgrößen nach der GWDG-Liste:** Die eingebaute Tabelle stammte aus der ersten Version und war für mehrere
  SAIA-Modelle viel zu klein (DeepSeek V4 Flash und GLM 5.3 Flash 128.000 statt 1 Mio. Tokens, Gemma 4, Qwen 3 30B
  und Qwen 3 Omni 128.000 bzw. 64.000 statt 256.000). LLMitMir hat lange Chats deshalb viel zu früh gekürzt, die
  Modelle „vergaßen“ ältere Nachrichten und Werkzeug-Ergebnisse.
- **Grenze vom Server:** Lehnt der Server eine Anfrage als zu lang ab, liest LLMitMir die echte Grenze aus der
  Fehlermeldung, merkt sie sich 30 Tage, kürzt den Verlauf und fragt noch einmal (bis zu dreimal je Lauf) – statt mit
  einem Fehler abzubrechen. Die gelernte Grenze gilt auch, wenn der Admin einen größeren Wert eingetragen hat, und steht
  unter *Admin → Modelle* beim Modell.
- Eine zu lange Anfrage schaltet den Schalter „ohne Denkphase“ nicht mehr fälschlich ab.

## 2.0.0 – Trusted AI: Kontrolle für Admins, neue Einstellungen

Große Version: LLMitMir bekommt alles, was Admins brauchen, um KI-Agenten nachvollziehbar und kontrolliert laufen zu
lassen – Zugriffsprotokoll, Freigabe jedes Zugangs je Agent, Konnektoren mit Datenregeln, MCP-Server, zentrale Skills,
Wartungsmodus und Nutzerverwaltung mit AD/LDAP. Dazu sind die Einstellungen neu geordnet.

### Beim Update beachten
- **Zugänge brauchen jetzt in jedem Chat und Cowork eine Freigabe:** Beim ersten Gebrauch fragt LLMitMir einmal nach
  (einmal, für diesen Chat oder nicht). Zugänge, die einem Projekt zugeordnet sind, sind dort vorab erlaubt.
- **Geplante Aufgaben fragen nie:** Sie nutzen nur die Zugänge, die bei der Aufgabe oder im Projekt erlaubt sind.
  Damit nach dem Update nichts stehen bleibt, bekommen vorhandene Aufgaben einmalig alle Zugänge, die es gerade gibt,
  und sind zur Durchsicht markiert – bitte dort nur die anhaken, die die Aufgabe wirklich braucht.
- **Art jedes Zugangs:** Neue Zugänge brauchen eine Art (eigener Zugang im Nutzerkontext, persönliche Zugangsdaten oder
  zentraler Systemzugang). Vorhandene Zugänge ohne Art laufen weiter und tragen den Hinweis „Art fehlt“. **Zentrale
  Systemzugänge sind ohne Erlaubnis des Admins gesperrt** (*Admin → Zugänge & Konnektoren*, Vorgabe aus).
- **Chats mit internen Daten nehmen kein externes Modell mehr an** (Vorgabe an, abschaltbar unter *Admin → Zugänge &
  Konnektoren*).
- **Neue Python-Abhängigkeit `ldap3`** (für die Nutzerverwaltung): Home Assistant installiert sie beim Neustart.
- Die Dienste `llmitmir.prepare_restart` und `llmitmir.cancel_restart` dürfen nur Admins und Automationen aufrufen.
- Die Werkbank ist unverändert; sie braucht kein Update.

### Zugriffsprotokoll und Monitoring
- **Agenten mit fester Identität:** Jeder Chat, jedes Cowork und jede Teilaufgabe ist ein Agent; eine geplante Aufgabe
  oder Kachel ist über alle Läufe derselbe Agent. Protokolliert werden Laufbeginn, jeder Werkzeugaufruf, Rückfragen und
  Entscheidungen – nur Metadaten (Werkzeug, Zugang, Server und Pfad, Entitäten, Modellklasse, Ergebnis, wer freigegeben
  hat), nie Texte, Suchbegriffe, Empfänger, Befehle oder Chat-Titel. Aufbewahrung 7 bis 3650 Tage (Vorgabe 180).
- **Admin → Monitoring:** Übersicht mit Filtern, Agenten-Verzeichnis und CSV-Export. In der **Zentrale** hält der Admin
  laufende Agenten an, entzieht Freigaben für einen oder alle Zugänge einer Person und sieht Auffälligkeiten der letzten
  24 Stunden (viele Aufrufe oder Sperren, neue Server, nächtliche Aktivität; morgens als Karte für alle Admins).
- **Export** jedes Ereignisses an einen Webhook (JSON über https) oder an Syslog (RFC 5424, UDP/TCP/TLS).
- Änderungen der Admin-Einstellungen (welcher Bereich, nie Werte), Admin-Eingriffe und jeder LDAP-Abgleich stehen selbst
  im Protokoll.

### Zugänge, Konnektoren und Datenregeln
- **Konnektoren:** Der Admin bereitet Anbindungen vor (Typ, feste Felder wie die Nextcloud-Adresse, erlaubte Server,
  Anleitung für das Modell); jede Person verbindet nur ihr eigenes Konto – per Formular oder über den **Nextcloud Login
  Flow** (eigenes App-Passwort, nur über https). Ausgeschaltete Konnektoren sperren ihre Zugänge. Eigene Zugänge ohne
  Konnektor lassen sich abschalten.
- **Datenregeln je Konnektor:** Für einen Bereich (z. B. `/Gruppen/Finanzen/**`) prüft ein Wächter auf dem Hauptanbieter
  eine Anweisung in Worten anhand der Metadaten (bei Nextcloud: Tags, Typ, Größe, Besitzer) – nie anhand der Inhalte –,
  bevor ein Werkzeug Inhalte abruft. Im Zweifel gesperrt. Pfade werden vor dem Vergleich vereinheitlicht.
- **MCP-Server als Konnektor:** Der Admin ruft die Werkzeuge eines entfernten MCP-Servers einmal ab und gibt sie einzeln
  frei (schreibend ja/nein); Beschreibung und Parameter sind eingefroren. Jede Person nutzt ihren eigenen Token; es
  gelten Freigabe je Agent, Schreib-Freigaben, Datenregeln und Protokoll.
- **Interne Daten bleiben intern:** Hat ein Chat einen Zugang ohne Freigabe für externe Modelle benutzt, eine Datenregel
  nur für interne Modelle durchgelassen oder einen Skill „nur für interne Modelle“ gelesen, nimmt er samt Teilaufgaben
  kein externes Modell mehr an – auch nicht als Notfall-Ausweichmodell. Schloss im Modellmenü mit Grund.
- Platzhalter `{{cred:…}}` werden auch in der Markierung interner Daten und im Zugriffsprotokoll so erkannt wie beim
  Einsetzen (Ergänzung zu 1.1.1).

### Skills
- **Zentrale Skills:** Vorgaben des Admins für alle Personen, in deren Oberfläche unsichtbar. „Immer aktiv“ steht mit
  Vorrang im Systemprompt jedes Laufs, „bei Bedarf“ lädt das Modell wie einen eigenen Skill.
- **Skill-Richtlinien:** Muster, Höchstlänge, verbotene Server, Geheimnisse im Klartext oder ein Prüfauftrag an ein
  Modell des Hauptanbieters; Aktion sperren, Person benachrichtigen oder protokollieren. Geprüft wird beim Speichern,
  beim Import und nachts; eine ausstehende sperrende Prüfung sperrt den Skill.

### Betrieb
- **Wartungsmodus:** `llmitmir.prepare_restart` kündigt einen Neustart an (Startseite, Push, Hinweis über jeder Seite),
  startet nichts Neues mehr, lässt laufende Agenten bis zur Frist fertig werden und startet Home Assistant auf Wunsch
  selbst neu; `llmitmir.cancel_restart` bricht ab. Sensor `sensor.llmitmir_laufende_agenten` für Automationen.
- **Nutzerverwaltung mit Active Directory / LDAP** (optional): legt Home-Assistant-Benutzer nach Gruppen an, passt
  Admin-Rechte und den Zugriff auf LLMitMir an und deaktiviert, wer aus allen Gruppen fällt – nie löschen. Probelauf,
  Abgleich von Hand oder nachts. Von Hand angelegte Benutzer und der letzte aktive Admin bleiben unberührt.

### Oberfläche
- **Einstellungen wie bei Claude:** Persönliche und Admin-Einstellungen sind in Bereiche geteilt – links die Liste,
  rechts Gruppen aus Zeilen mit kurzer Erklärung und Schalter, Auswahl oder Eingabe; lange Erklärungen hinter „Mehr
  dazu“. Persönlich: Allgemein, Modelle, Funktionen, Benachrichtigungen, Datenschutz & Freigaben, Verbrauch,
  API-Schlüssel (nur wenn nötig) und Import aus Claude. Admin: Personen, Anbieter & Schlüssel, Modelle, Externe Modelle &
  Kosten, Zugänge & Konnektoren, Skills, Werkbank, Benachrichtigungen, Weitere Dienste und Monitoring.
- Jeder Bereich hat eine eigene Adresse (`/llmitmir/settings/privacy`, `/llmitmir/admin/models` …); auf dem Handy wird die
  Liste zur waagerechten Leiste. Ungespeicherte Änderungen bleiben beim Wechsel der Bereiche erhalten.

### Behoben
- Home Assistant meldete beim Öffnen des Panels einen blockierenden Aufruf: `edge_tts` wird nicht mehr im Event-Loop
  importiert.

## 1.1.1 – Sicherheitskorrektur Zugänge

### Zugänge
- **Platzhalter werden überall gleich erkannt:** Die Prüfungen rund um Platzhalter `{{cred:Name:feld}}` (nur an die
  Server des Zugangs, Herausfiltern gesperrter Zugänge für externe Modelle) erkennen einen Zugang jetzt genau so, wie
  er beim Einsetzen gefunden wird. Empfohlenes Update für alle Installationen.

## 1.1.0 – Tabellen mit Fußzeile, Freigaben melden sich immer

### Dashboards
- **Fußzeile für Tabellen:** Eine Tabellen-Kachel nimmt jetzt ein optionales `footer` an – ein Objekt mit denselben
  Schlüsseln wie eine Zeile, gerendert als Summenzeile unter der Tabelle. Sie wird wie eine Zeile bereinigt (nur
  bekannte Spalten, Text auf 200 Zeichen gekürzt, Zahlen bleiben Zahlen), ist abgesetzt wie die Kopfzeile (fett, obere
  Trennlinie, Hintergrund der Kachel) und bleibt beim Scrollen langer Tabellen unten stehen. Sortiert wird sie nicht.
- **Spalten fett und farbig:** Jede Spalte kann `strong: true` (Zellen fett) und `color: "#rrggbb"` (Textfarbe)
  tragen; beides gilt im Body und in der Fußzeile. Eine unbrauchbare Farbangabe wird verworfen, statt die Kachel
  scheitern zu lassen. Der Schema-Text im Kachel-Lauf nennt die neuen Felder, das Modell kennt sie also.

### Freigaben
- **Push-Nachricht kommt immer, wenn die Person gebraucht wird:** Bisher blieb sie aus, sobald für die Person
  irgendein Panel verbunden war – wer LLMitMir auf dem Tablet offen hatte, aber am Handy unterwegs war, erfuhr nichts,
  und der Lauf stand bis zu einer Stunde. Diese Unterdrückung ist entfernt: Jede wartende Freigabe meldet sich
  (schreibendes Werkzeug, Änderung bestätigen, „mehr Schritte?“, Freigaben aus Teilaufgaben). Abgeschaltet wird sie nur
  noch ausdrücklich in den Einstellungen.
- **Sendefehler werden sichtbar:** Fehlt ein Benachrichtigungsgerät oder scheitert das Senden, steht das als Warnung im
  Protokoll statt nur als Debug-Zeile. Die Freigabe scheitert dadurch weiterhin nie.

**Beim Update beachten:** Wer die Meldung nicht will, schaltet sie unter *Einstellungen → Darstellung & Bedienung* ab
(„Aufs Handy melden, wenn eine Freigabe auf Antwort wartet“). Ohne Benachrichtigungsgerät bleibt sie aus – das steht
jetzt im Protokoll.

## 1.0.2 – externe Modelle des Hauptanbieters

### Datenschutz
- **Externe Modelle des Hauptanbieters:** Modelle, die SAIA an kommerzielle Anbieter weiterleitet (im Namen als
  „External“ gekennzeichnet), gelten jetzt als extern – mit denselben Regeln wie Claude über Foundry oder die
  Anthropic-API: nie automatisch gewählt (auch nicht als Vorgabe, im Gespräch oder bei Last), nur für Personen, die der
  Admin freigibt, erst nach der Zustimmung, nur für externe Modelle freigegebene Zugänge (Ergebnisse gesperrter Zugänge
  aus dem Verlauf entfernt, Anfragen geschwärzt), Projektsperre, Teilaufgaben nur auf ausdrücklichen Wunsch. Kosten bucht
  LLMitMir für sie nicht, weil der Einkaufsweg und -preis unbekannt sind.

**Beim Update beachten:** Solche Modelle sind zunächst für niemanden freigegeben. Wer sie nutzen soll, hakt der Admin
unter *Admin → Modelle → Externe Modelle des Hauptanbieters* an; die Person stimmt beim ersten Mal zu.

## 1.0.1 – gleiche Dateinamen bleiben erhalten

- **Mehrere Screenshots mit demselben Namen** in einem Chat überschrieben sich: der zweite Upload landete auf dem
  ersten, das Modell las beim zweiten Mal wieder die alte Datei. Jetzt legt LLMitMir den zweiten als `image (2).png`
  an, den dritten als `image (3).png` – im Chat und bei gespeicherten Mail-Anhängen. In Projekten und Skills ersetzt
  ein Upload gleichen Namens weiterhin die Datei, dort ist das die Absicht.

## 1.0.0 – erste stabile Version

LLMitMir ist stabil: geprüft auf Sicherheit, Datenschutz und Technik, mit Tests gegen Home Assistant 2025.1 bis
2026.10. Enthält alle Änderungen aus 0.42.0 (unten). Installation über HACS aus dem Spiegel
[github.com/unfoobarorg/llmitmir](https://github.com/unfoobarorg/llmitmir).

**Beim Update beachten**
- Zugänge gehen nur noch an ihre Server. Geplante Aufgaben, die einen Zugang an einen anderen Server schicken, lehnen
  das ab, bis er unter *Einstellungen → Erlaubte Server* (oder auf der Seite des Zugangs) steht – die Meldung nennt ihn.
- Wer eine geteilte Aufgabe bearbeiten darf, kann Freigaben, Werkzeuge, Modell und Projekt nicht mehr ändern; ein neuer
  Auftrag läuft erst nach Bestätigung.
- Werkbank 0.2.0: Sandboxen erreichen das Heimnetz nicht mehr. Nach dem Update `install.sh` erneut ausführen, damit
  die Firewall eingerichtet wird (bei eigener Ausrollung: `werkbank/firewall.sh` als Dienst nach Docker).
- Import-Links gelten einmal; HTML-Dateien aus Arbeitsbereichen gibt es nur noch als Download.

## 0.42.0 – Prüfung vor 1.0.0

### Sicherheit
- **Home-Assistant-Befehle:** `ha_ws` hielt Befehle wie `config/auth/delete` oder `lovelace/config/save` für lesend und
  führte sie ohne Freigabe aus. Jetzt gilt ein Befehl nur noch als lesend, wenn nichts in seinem Namen auf eine Änderung
  hindeutet. `ha_service` prüft für Nicht-Admins jedes Ziel; Bereiche, Geräte und Labels bleiben Admins vorbehalten.
- **Zugänge nur an ihre Server:** Zugangsdaten gehen nur an die Server des Zugangs (aus seinen Adressen und der neuen
  Liste *Erlaubte Server*). Für einen anderen Server fragt LLMitMir vorher, geplante Aufgaben lehnen ab. Weiterleitungen
  auf fremde Server bekommen keine Zugangsdaten mit. Übersicht und Verwaltung aller erlaubten Server unter
  *Einstellungen → Erlaubte Server* (je Zugang, wie die Domain-Freigaben in Claude Desktop).
- **Geteilte Aufgaben und Kacheln:** Wer sie bearbeiten darf, ändert keine Freigaben, Werkzeuge, Werkbank, Modell oder
  Projekt mehr. Ein geänderter Auftrag läuft erst, wenn die Eigentümerin oder der Eigentümer ihn bestätigt.
- **Bilder in Antworten** laden nicht mehr von selbst von fremden Servern (Schutz vor Datenabfluss), sondern erscheinen
  als Link.
- **Werkbank 0.2.0:** Sandboxen erreichen nur noch das Internet, nicht das Heimnetz oder die VM (eigenes Docker-Netz
  und `firewall.sh`). Jede Sandbox hat ihren eigenen Cache. Pfade in Shell-Befehlen sind sicher gequotet.
- **Import:** Importierte Aufgaben bringen keine Freigaben mehr mit, der Import-Link ist wirklich einmalig, und
  ZIP-Inhalte werden vor dem Entpacken auf ihre Größe geprüft.
- **Dateien** aus Arbeitsbereichen werden nie als Webseite ausgeliefert (HTML/SVG nur als Download, `nosniff`, Sandbox-CSP).
- Die Sperre auf die eigene Home-Assistant-Instanz gilt auch für IP-Adressen und Weiterleitungen.

### Datenschutz
- **Admin-Schalter für die Roboterstimme:** Sie spricht über den Vorlesedienst von Microsoft Edge. Ausgeschaltet liest
  die Sprachausgabe von Home Assistant oder des Browsers vor. README und Admin-Seite nennen, wohin der Text geht.
- Benachrichtigungen zu geteilten Aufgaben und Kacheln erreichen nur noch Personen, die LLMitMir nutzen dürfen.
- Der API-Schlüssel aus dem Einrichtungsdialog bleibt nicht mehr im Config Entry liegen.
- Persönliche Beispieldaten aus Code, Tests und Dokumentation entfernt.

### Behoben
- „Ohne sie weitermachen“ bei einer Freigabe führte immer zu einem Fehler.
- „Projekt löschen samt Chats“ hielt laufende Antworten nicht an und ließ Sandboxen und Startseiten-Karten stehen.
- Speicherungen konnten sich überholen (älterer Stand über neuerem); verzögerte Speicherungen gingen beim
  Herunterfahren verloren.
- Ein Import, der kein JSON-Objekt ist, endete in einem Serverfehler.
- Nach dem Entladen antworten Websocket und HTTP verständlich; die eigene Client-Session wird geschlossen.

### Tests, CI, Dokumentation
- Neue Test-Pipeline: Unit-Tests mit Python 3.13 und 3.14, Integrationstests gegen ein echtes Home Assistant (Mindest-
  und aktuelle Version), Frontend-Tests, ruff, Release-Tor für `main` und Tags.
- README neu gegliedert, kurz und zweisprachig, mit Installation über HACS aus dem GitHub-Spiegel; Details in `docs/FUNKTIONEN.md`, `docs/WERKZEUGE.md` und
  `docs/ENTWICKLUNG.md`. `pillow` steht jetzt in den Abhängigkeiten.

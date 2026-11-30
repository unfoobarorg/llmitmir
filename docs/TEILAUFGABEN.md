# Teilaufgaben (Unterchats)

Ein Hauptchat kann Arbeit in **Teilaufgaben** auslagern: eigene Chats mit eigenem Verlauf, die nur eine
Zusammenfassung zurückmelden. So bleibt der Hauptchat kurz, token-sparsam und aufgeräumt. In der Oberfläche heißt das
„Teilaufgabe“, im Code „Unterchat“ (`parent_id`, `sub`). Das Modell versteht alle üblichen Namen als dasselbe:
Teilaufgabe, Unterchat, Subagent, englisch subtask, subchat oder sub-agent (`SC.BEGRIFFE` im Systemprompt, dazu in der
Beschreibung von `unterchat_starten`). Bittet die Person ausdrücklich darum, startet es eine.

## Was eine Teilaufgabe ist

- Ein normaler Chat (bzw. eine Code-Session) mit dem Feld `parent_id` – Verlauf, Modellwechsel, Warteschlange und Dateiansicht
  funktionieren wie überall. In der einfachen Ansicht gibt es eine Ebene; in der Expertenansicht darf eine Teilaufgabe
  selbst noch einmal aufteilen (zwei Ebenen, siehe unten).
- Sie übernimmt Art, Projekt, Werkzeugauswahl und die im Hauptchat eingeschalteten Werkzeuge.
- Sie arbeitet im **Dateibereich und in der Sandbox des Hauptchats**: Was sie erzeugt, ist dort sofort sichtbar.
  Eigene Dateien legt sie unter `sub-<id>/` ab, damit sich parallele Teilaufgaben nicht in die Quere kommen.
- Der Hauptchat liest **nie den Verlauf** einer Teilaufgabe, nur deren Zusammenfassung. Rückmeldungen stehen in seinem
  Verlauf als kleine Karte („Ergebnis aus Teilaufgabe ›Titel‹“); das Modell bekommt daraus eine kurze Nachricht.

## Seitenleiste

Teilaufgaben stehen direkt unter ihrem Hauptchat, eingerückt, mit eigenem Symbol und einem Status-Punkt:

| Punkt | Bedeutung |
|---|---|
| blau, pulsierend | läuft |
| gelb | wartet (auf eine Freigabe oder einen freien Platz) oder hat eine Grenze erreicht |
| grün | fertig |
| rot | Fehler |

Der Pfeil am Hauptchat klappt die Teilaufgaben ein und aus; ausgeklappt sind sie außerdem, solange eine läuft oder
wartet und solange man in einer davon ist. Wartet in einem Chat oder einer seiner Teilaufgaben eine Freigabe, trägt
der Chat einen gelben Punkt.

## Von Hand abzweigen

Unter jeder Antwort legt *Als Teilaufgabe weiterarbeiten* eine Teilaufgabe an. Der Text der Antwort wird zum
Ausgangspunkt; er steht eingeklappt oben in der Teilaufgabe und geht dem Modell als Hintergrund mit. Oben führt
„← Hauptchat“ zurück.

## Delegation durch das Modell

Der Hauptchat hat drei Werkzeuge:

| Werkzeug | Argumente | Wirkung |
|---|---|---|
| `unterchat_starten` | `titel`, `auftrag` (eigenständig, mit allem Nötigen), `modell` (`sparsam` \| `stark` \| `wie_hauptchat` \| Modell-ID), optional `werkzeuge`, `dateien` | legt die Teilaufgabe an, startet sie und wartet auf ihre Zusammenfassung |
| `unterchat_nachricht` | `id`, `text` | Folgeaufgabe an eine vorhandene Teilaufgabe, wartet wieder |
| `unterchat_ergebnis` | `id` | liest nur die letzte Zusammenfassung, nie den Verlauf |

- Wie das Task-Werkzeug in Claude Code wartet der Hauptchat im selben Schritt. Mehrere `unterchat_*`-Aufrufe in einem
  Schritt laufen parallel (`asyncio.gather`), alle anderen Werkzeuge weiter nacheinander.
- Die Teilaufgabe bekommt den Auftrag als erste Nachricht, die Skills und Zugänge des Hauptchats (oder nur die
  Werkzeuggruppen aus `werkzeuge`) und die im Hauptchat eingeschalteten Werkzeuggruppen. Sie kann keine weiteren
  Teilaufgaben starten.
- Zum Schluss ruft sie `ergebnis_melden(zusammenfassung, dateien)` auf. Fehlt das, bleibt eine kurze letzte Antwort
  unverändert; eine lange fasst ein sparsames Modell zusammen.
- Läufe geplanter Aufgaben starten keine Teilaufgaben.

### Modelle

`sparsam` ist die beste Wahl der neuen Rolle `sub` (Werkzeugaufrufe zuverlässig, Tempo und geringe Größe zählen mehr als
bei `agent`), `stark` die beste `agent`-Wahl, `wie_hauptchat` das Modell des Hauptchats. Das Modell für Teilaufgaben
lässt sich unter *Einstellungen → Modelle* (persönlich) und *Admin → Modelle* festlegen. Externe Modelle (kostenpflichtig
oder vom Hauptanbieter als extern gekennzeichnet) nimmt eine Teilaufgabe nur, wenn die Person sie für den Hauptchat
ausdrücklich gewählt hat; die Sperre externer Modelle im Projekt und das Monatslimit gelten wie überall.

### Grenzen

| Grenze | Wert |
|---|---|
| gleichzeitig je Person | 3 (weitere warten auf einen freien Platz, das steht an ihrer Karte; alle Ebenen zusammen) |
| je Lauf des Hauptchats | 8 (eine neunte wird mit klarer Meldung abgelehnt) |
| je Lauf einer Teilaufgabe (zweite Ebene, Expertenansicht) | 3 |
| Modellaufrufe je Teilaufgabe | 40 |

Die Werte sind der Standard. Unter *Admin → Modelle → Teilaufgaben* lassen sie sich für alle und je Person ändern
(z. B. für jemanden mit höherem Rate-Limit beim Anbieter) – wie beim Monatslimit: Wer nicht in der Liste steht, bekommt
den Standard.

Erreicht eine Teilaufgabe eine Grenze (Modellaufrufe, Kontingent, Monatslimit, Anbieter dauerhaft ausgelastet) oder scheitert
sie, endet sie mit Stand `grenze` bzw. `fehler` und meldet sofort ein Teilergebnis samt Grund. Der Hauptchat entscheidet
dann: mit `unterchat_nachricht` weitermachen lassen, selbst übernehmen oder die Person fragen. Er wartet nie ohne Ende.
„Stopp“ im Hauptchat hält alle laufenden Teilaufgaben mit an.

### Karten im Hauptchat

Jede Teilaufgabe, die der Hauptchat startet, erscheint als Karte statt als Werkzeugzeile: Titel, Modell, Stand (läuft,
wartet auf einen freien Platz, wartet auf deine Freigabe, fertig, Grenze erreicht, Fehler), Laufzeit, Verbrauch und
*Öffnen*; die Zusammenfassung lässt sich aufklappen.

## Freigaben zentral im Hauptchat

Alles aus einer Teilaufgabe, was eine Eingabe der Person braucht – Freigaben, Änderungskarten (z. B. eine geplante
Aufgabe anlegen) und die Frage nach mehr Modellaufrufen (über dem Eingabefeld) –, erscheint **auch im Hauptchat**:

- Die Karte zeigt oben „aus Teilaufgabe ›Titel‹“; ein Klick auf den Namen öffnet die Teilaufgabe (auch in der
  einfachen Ansicht). Bei zwei Ebenen steht dort „›B‹ › ›C‹“, und jeder Name führt zu seiner eigenen Teilaufgabe
  (`frontend/src/subpath.ts`). In der Teilaufgabe selbst steht dieselbe Karte; die Antwort gilt einmal für alle.
- Der Hauptchat zeigt währenddessen „Teilaufgabe ›Titel‹ wartet auf dich“ (Name mit Rücklink), die Karte der
  Teilaufgabe „wartet auf deine Freigabe“, und in der Seitenleiste tragen Teilaufgabe und Hauptchat einen gelben Punkt.
- Ergebnisse, Rückfragen und Meldungen, die noch in der Warteschlange stehen, nennen den Namen der Teilaufgabe
  ebenfalls mit Rücklink.
- **„Immer erlauben“** auf einer Karte aus einer Teilaufgabe gilt nur für diese Teilaufgabe – auch wenn im Hauptchat
  geantwortet wird; die Karte sagt das. Freigaben, die im Hauptchat (Projekt, Einstellungen) schon gelten, gelten in
  der Teilaufgabe von Anfang an.
- **Push**: wie bei jeder Freigabe nur, wenn kein Panel offen ist und die Person es nicht abgeschaltet hat; Titel
  „LLMitMir: Teilaufgabe braucht dich“, der Text nennt Teilaufgabe und Hauptchat, der Link führt in den Hauptchat.
- **Wartezeit**: wie eingestellt (`permission_timeout_min`, sonst eine Stunde). Läuft sie ab, macht die Teilaufgabe
  ohne die Aktion weiter und nennt die Lücke in ihrem Ergebnis.
- **Gespräch**: Im Sprachgespräch mit dem Hauptchat lassen sich auch Freigaben seiner Teilaufgaben beantworten.

## Wann aufgeteilt wird

Unter *Einstellungen → Teilaufgaben* wählt jede Person:

| Einstellung | Wirkung |
|---|---|
| Automatisch (Standard in der Expertenansicht) | Ein fester Abschnitt im Systemprompt sagt dem Modell, wann es aufteilt: mehrere unabhängige Teile, viel Material (lange PDFs, viele Mails, Webrecherche je Eintrag), lange Werkbank-Arbeit – nicht bei kurzen Fragen und bei Schritten, die aufeinander aufbauen. |
| Nur auf Wunsch (Standard in der einfachen Ansicht) | Die Werkzeuge sind da, das Modell teilt aber nur auf, wenn die Person ausdrücklich darum bittet. |
| Aus | Keine Werkzeuge für Teilaufgaben; von Hand abzweigen geht weiterhin. |

Liegt der Kontext des Hauptchats über der Hälfte des Kontextfensters, kommt bei „Automatisch“ ein Hinweis dazu:
weitere größere Arbeit lieber in Teilaufgaben.

## Weiterarbeiten in einer Teilaufgabe

In jeder Teilaufgabe funktioniert der Composer normal. Oben steuert *Ergebnisse an den Hauptchat melden*
(`sub.melden`, Standard: an), ob ein neues Ergebnis nach eigener Arbeit darin automatisch als **Nachtrag** im Hauptchat
erscheint; *Jetzt melden* schickt die aktuelle Zusammenfassung sofort. Der Hauptchat startet deswegen nicht von selbst –
er liest den Nachtrag beim nächsten Zug. Läuft im Hauptchat gerade ein Lauf, kommt der Nachtrag an dessen Ende in den
Verlauf.

## Expertenansicht: im Hintergrund, zwei Ebenen, Zwischenprompts

Begriffe: **A** = Hauptchat, **B** = Teilaufgabe von A, **C** = Teilaufgabe von B.

- **Sofort wieder frei:** `unterchat_starten` und `unterchat_nachricht` warten nicht. Die Karte zeigt „läuft“, der
  Lauf von A endet, und die Person kann in A gleich weiterschreiben. Ist B fertig, kommt das Ergebnis als Meldung in
  die Warteschlange von A und startet dort einen Lauf (nur bei Teilaufgaben, die das Modell gestartet hat – von Hand
  abgezweigte melden wie bisher nur einen Nachtrag). Braucht das Modell die Ergebnisse für seinen nächsten Schritt,
  ruft es `unterchat_warten` auf. Schreibt A einer arbeitenden Teilaufgabe, kommt das dort als Zwischenprompt an.
- **Warteschlange:** Zwischenprompts der Person und Meldungen von Teilaufgaben stehen in derselben Reihe und kommen an
  der nächsten Schrittgrenze in den Lauf (Rückfragen zuerst, sonst nach Eingang). Das Modell ordnet jeden Eintrag mit
  `zwischenprompt_einordnen` ein – *eingebaut*, *Aufgabe geändert* oder *kommt danach dran* –, eine graue Zeile mit
  Icon zeigt das. Ohne Einordnung gilt „danach“; ist die Aufgabe fertig, erinnert LLMitMir daran.
- **Zwei Ebenen:** B darf selbst Teilaufgaben starten (höchstens 3 je Antwort), C nicht. Gesprochen wird nur zwischen
  direkt verbundenen Ebenen: A gibt B Aufträge, B meldet A Ergebnisse und Rückfragen, B kann A keine Aufträge geben; A
  und C sprechen nie miteinander – A erfährt von C nur über das Ergebnis von B. B meldet erst, wenn seine eigenen
  Teilaufgaben fertig sind. C arbeitet im Dateibereich und in der Sandbox von A.
- **Pflichtmeldungen:** *erstellt* ist die Karte im Elternchat (für die Person), *braucht eine Aktion* ist eine
  Rückfrage (`rueckfrage_stellen`) oder eine Freigabe, *fertig* ist das Ergebnis.
- **Freigaben:** Die Karte von C steht in C, B und A, überall mit Knöpfen; eine Antwort gilt für alle. Die Herkunft
  heißt „aus ›B‹ › ›C‹“. Freigeben kann nur die Person. Eine neue Nachricht in A überspringt nur die eigenen Karten
  von A, nicht die seiner Teilaufgaben.
- **Auto-Modus** (ADR 0012): B und C folgen A, auch im Hintergrund; sie schalten ihn nicht selbst ein. Schaltet die
  Person Auto in A aus, gilt das beim nächsten Aufruf der laufenden Teilaufgaben. Die Notbremse zählt Rückfragen des
  ganzen Baums an A. Der Wächter sieht die Nachrichten der Person in A, B und C, den Auftrag der Teilaufgabe nur als
  „vom Modell geschrieben“. Fragt Auto nach, steht der Grund auf der Karte in A, B und C.
- **Stopp:** hält nur den eigenen Lauf an; Teilaufgaben arbeiten weiter. *Alle anhalten* im Kopf von A hält den ganzen
  Baum an, auch Teilaufgaben, die noch auf einen Platz warten. Angehaltene melden einen Nachtrag, ohne A neu zu starten.
- **Plätze:** Wartet B mit `unterchat_warten` auf C, gibt B seinen Platz frei, sonst blockierten sich beide.
- **Wie gern aufteilen?** Ein Regler unter *Admin → Modelle → Teilaufgaben* (kaum, selten, normal, oft, sehr oft)
  steuert, wie deutlich der Systemprompt zum Aufteilen rät und ab welcher Kontextfüllung der Hinweis „lieber
  auslagern“ kommt (80 %, 65 %, 50 %, 35 %, 25 %). Optional eine Stufe höher bei Modellen des Hauptanbieters mit
  kleinem Kontextfenster (Standard: unter 32.000 Tokens). Gilt für Personen mit *Automatisch*.

## Einfache Ansicht

Teilaufgaben laufen auch hier, die Seitenleiste zeigt sie aber nicht. Im Chat steht nur „Arbeitet an 3 Teilaufgaben …“;
Freigaben erscheinen wie gewohnt im Chat.

## Verbrauch

Jede Teilaufgabe zählt ihren Verbrauch selbst (Karte im Hauptchat). Die Kopfzeile des Hauptchats zeigt, wie viele
Teilaufgaben er hat (und wie viele gerade arbeiten) und die Summe der Tokens samt Teilaufgaben; bei einer Code-Session steht
sie auch unter *Info*.

## Lebensdauer, Projekte, Löschen

- Teilaufgaben folgen ihrem Hauptchat: Löschen, Aufräumfrist und Projektwechsel wirken auf den ganzen Baum.
- Arbeit in einer Teilaufgabe zählt für die Aufräumfrist als Benutzung des Hauptchats.
- Anheften und Verschieben gibt es nur für Hauptchats.

## Datenmodell

| Feld | Wo | Bedeutung |
|---|---|---|
| `parent_id` | Teilaufgabe | ID des direkten Elternchats |
| `root_id` | Teilaufgabe der zweiten Ebene | ID des Hauptchats (Dateien, Sperre, Freigaben) |
| `sub.ebene` | Teilaufgabe | 1 (B) oder 2 (C) |
| `sub.hintergrund` | Teilaufgabe | im Hintergrund gestartet (Expertenansicht): Ergebnis als Meldung |
| `queued` | jeder Chat | Warteschlange: Zwischenprompts (`role: "user"`) und Meldungen (`role: "sub_result"`) |
| `zwischen` | Nachricht | Entscheidung zum Eintrag: `art` (`eingebaut`, `geaendert`, `danach`), `satz`, `offen`, `auto` |
| `sub.auftrag` | Teilaufgabe | Auftrag bzw. Ausgangspunkt |
| `sub.status` | Teilaufgabe | `neu`, `laeuft`, `wartet`, `grenze`, `fertig`, `fehler`, `abgebrochen` |
| `sub.ergebnis` | Teilaufgabe | letzte Zusammenfassung für den Hauptchat (höchstens ca. 1.500 Tokens) plus Dateiliste |
| `sub.von` | Teilaufgabe | `agent` (vom Hauptchat angelegt) oder `person` (von Hand abgezweigt) |
| `sub.melden` | Teilaufgabe | ob neue Ergebnisse automatisch zurückgemeldet werden (Standard: ja) |
| `subs` | Hauptchat | IDs der Teilaufgaben in Reihenfolge |
| `role: "sub_result"` | Hauptchat | Rückmeldung im Verlauf: Teilaufgabe, Titel, Zusammenfassung, Dateien, Stand |

Die Logik ohne Home Assistant steckt in `custom_components/llmitmir/subchats.py` (getestet in `tests/test_pure.py`).

---
status: vorgeschlagen
datum: 2026-11-29
entscheidung: Projektinhaber
---

# 0009: Recherchestufen in der Websuche: wer den Suchtext sieht, wer die Stufe wählt, was bei Ausfall passiert

## Ausgangslage

`web_search` schickte den Suchtext an SearXNG ohne Engine-Angabe. SearXNG fragt dann **alle** eingeschalteten
Suchmaschinen. Die Modelle suchen oft mehrmals je Antwort (im Test rund sechsmal). Das hat zwei Folgen:

- **Datenschutz:** Jeder Suchtext geht von der IP des Servers an jeden Anbieter der Liste. Mehr Engines heißen mehr
  Anbieter, die den Text sehen. Was der Admin dafür freigibt, war nicht steuerbar.
- **Verlässlichkeit:** Von der Server-IP aus sperren Suchmaschinen schnell (im Test Brave nach zwei Anfragen, Google nach
  einer, DuckDuckGo mit CAPTCHA). Unnötige Anfragen provozieren Sperren, die Tage dauern können.

Gewünscht sind drei Recherchestufen: schnell (1–2 Engines), normal (2–3) und gründlich (4 und mehr).

## Entscheidungstreiber

- Der Admin bestimmt, welche Anbieter den Suchtext sehen. Das Modell darf das nicht ausweiten.
- Sperren vermeiden: so wenige Anfragen und Engines wie nötig, gesperrte Engines nicht erneut bedrängen.
- Welche Engines von der Server-IP aus laufen, hängt von der IP ab und ändert sich. Die Listen müssen ohne Release
  änderbar sein.
- Bedienung: In der einfachen Ansicht entscheidet die Person nichts darüber.

## Optionen

Wer wählt die Stufe:

1. Der Admin legt Standard und Höchststufe fest, das Modell wählt je Suche darunter.
2. Nur der Admin, ein fester Wert.
3. Zusätzlich eine Einstellung je Person.

Wo liegen die Engine-Listen:

1. Im Code (`engines=` je Anfrage), vom Admin überschreibbar.
2. In der SearXNG-Konfiguration als Kategorien (Änderung braucht Ansible und Neustart).

Verhalten, wenn SearXNG nicht liefert:

1. Fehlertext, kein Wechsel.
2. Automatisch auf DuckDuckGo (HTML) zurückfallen, mit Schalter und Hinweis.

## Entscheidung

Gewählt: **Option 1 (Admin setzt Grenzen, Modell wählt darunter)**, **Engine-Listen im Code mit Überschreibung im
Admin-Bereich** und **automatischer Rückfall auf DuckDuckGo mit Schalter**.

- **Stufen** `schnell`, `normal`, `gruendlich` mit den Startwerten bing, startpage / zusätzlich yahoo / zusätzlich mojeek,
  brave, duckduckgo. Die Listen sind **Startwerte**, bis ein Lauf auf dem Zielserver vorliegt.
- **Standard `normal`, Höchststufe `gruendlich`.** Das Modell wählt je Aufruf `tiefe`; Wünsche über der Höchststufe werden
  gekappt. Die Person kann im Chat „gründlich“ sagen, hat aber keine eigene Einstellung.
- **Deckel:** höchstens drei gründliche Suchen je Antwort, danach automatisch `normal`. Gleiche Suchen (Text, Stufe,
  Sprache, Zeitraum, Engines) kommen zehn Minuten aus dem Speicher. Höchstens drei Suchen gleichzeitig.
- **Gesperrte Engines** (CAPTCHA, „too many requests“, „access denied“) lässt LLMitMir im Speicher eine Zeit aus (3 Minuten,
  bei CAPTCHA 30 Minuten, sonst 1 Minute) und zieht für jede ausgelassene eine Ersatz-Engine aus der nächsthöheren Stufe
  nach – nur aus den Listen bis zur Höchststufe des Admins, nie eine Engine, die in keiner Liste steht.
- **Engine-Listen je Stufe** sind im Admin-Bereich änderbar (mit „Zurücksetzen“). Eine Engine außerhalb der Listen wird nie
  abgefragt. Listen, die der Vorgabe entsprechen, werden nicht gespeichert, damit spätere Änderungen der Vorgabe wirken.
- **Rückfall auf DuckDuckGo (HTML)** bei Ausfall oder Nichterreichbarkeit von SearXNG, **standardmäßig an**, mit
  Admin-Schalter „Bei Ausfall DuckDuckGo versuchen“ und Hinweis im Admin-Bereich: Fällt SearXNG aus, geht der Suchtext von
  der Server-IP an DuckDuckGo. Das Ergebnis meldet dem Modell, dass der Rückfall genutzt wurde.
- Ist der Suchdienst DuckDuckGo (ohne SearXNG), gelten keine Stufen; `tiefe` wird ignoriert, das Ergebnis sagt es.
- **Rückfrage:** Der Admin-Bereich speichert automatisch (Auto-Save). Eine Änderung, die den Suchtext an mehr Anbieter
  schickt (weitere Engines durch höhere Höchststufe oder längere Listen, Rückfall auf DuckDuckGo einschalten), nimmt der
  Server bei bestehender SearXNG-Einrichtung nur mit Bestätigung an. Weniger Anbieter und die erste Einrichtung fragen nicht.
- **Anzeige:** Die Expertenansicht zeigt Stufe und Engines an der Werkzeugkarte. Die einfache Ansicht zeigt nichts außer
  einem Alltagssatz des Modells bei eingeschränkter Suche.

### Folgen

- Gut, weil der Admin steuert, wer den Suchtext sieht, weniger unnötige Anfragen anfallen (weniger Sperren) und die Listen
  ohne Release änderbar sind.
- Schlecht, weil der Rückfall auf DuckDuckGo das Ziel des Suchtexts ändert, ohne dass die Person neu zustimmt. Das ist mit
  Schalter und Hinweis abgefedert. Der Rückfall trägt nur, wenn DuckDuckGo von der Server-IP aus antwortet; im Test kam
  dort ab der ersten Anfrage ein CAPTCHA. Ein Rückfall, der meist scheitert, bringt nur zusätzliche Sperren.
- Schlecht, weil die gründliche Stufe den Suchtext an bis zu sechs Anbieter schickt. Rechtlich (DSGVO,
  Auftragsverarbeitung) ist das nicht bewertet.
- Schlecht, weil die Sperr-Pausen nur im Speicher liegen; nach einem Neustart von Home Assistant sind sie leer.

### Überprüfung

- `tests/test_websearch.py` prüft Stufenwahl, Kappung, Deckel, Pausen, Ersatz, Rückfall und die Einstellung ohne Netz.
- Nach dem Lauf auf dem Zielserver Listen, Standard und Höchststufe neu beurteilen.

## Vor- und Nachteile der Optionen

### Admin setzt Grenzen, Modell wählt darunter

- Pro: Der Admin behält die Kontrolle, das Modell kann bei dünnen Treffern nachlegen, keine neue Oberfläche je Person.
- Contra: Die Person kann die Stufe nicht fest vorgeben, nur im Satz wünschen.

### Nur der Admin

- Pro: einfach und vorhersehbar.
- Contra: Das Modell kann bei schwierigen Fragen nicht gründlicher suchen.

### Einstellung je Person

- Pro: Jede Person entscheidet selbst.
- Contra: mehr Oberfläche, und die Person kann mehr Anbieter einbeziehen, als der Admin vorgesehen hat.

### Engine-Listen im Code

- Pro: Änderbar ohne Eingriff am Server; LLMitMir kann bei Ausfall selbst ausweichen.
- Contra: Die Zuordnung liegt nicht an einer Stelle mit der Serverkonfiguration.

### Engine-Listen als SearXNG-Kategorien

- Pro: Zuordnung zentral beim Server.
- Contra: Jede Änderung braucht Ansible und einen Neustart; LLMitMir kann nicht selbst ausweichen.

### Kein Rückfall

- Pro: Der Suchtext geht nie an einen Anbieter, den der Admin für SearXNG nicht gewählt hat.
- Contra: Fällt SearXNG aus, gibt es keine Websuche.

### Automatischer Rückfall

- Pro: Die Suche funktioniert auch bei Ausfall.
- Contra: Der Suchtext geht an einen weiteren Anbieter (abgefedert durch Schalter und Hinweis).

## Offene Fragen

- Ob der Rückfall auf DuckDuckGo auch für sensible Installationen als Standard „an“ bleiben soll.
- Die endgültigen Engine-Listen: erst nach einem Lauf auf dem Zielserver.

## Weitere Informationen

- Setzt die Websuche über eine eigene SearXNG-Instanz voraus (Einrichtung außerhalb dieses Repositorys).
- Neu bewerten, wenn die Engine-Listen nach dem Serverlauf feststehen oder sich die Sperrlage ändert.

---
status: vorgeschlagen
datum: 2026-12-29
entscheidung: Grundsatz am 29.12.2026 festgelegt; Umsetzung und Einzelheiten mit dem Merge Request
---

# 0031: Interne Chats liest nur eine Stimme des Geräts vor

## Ausgangslage

Die eingebaute Stimme des Sprachgesprächs nutzt den Vorlesedienst von Microsoft Edge (`edge-tts`). Jeder vorgelesene Satz
geht dorthin, auch aus Chats, für die sonst nur lokale Modelle erlaubt sind
([ADR-0024](0024-datenklassen-und-modellwahl.md)).

## Optionen

1. In internen Chats liest eine Stimme vor, die auf dem Gerät läuft.
2. In internen Chats wird gar nicht vorgelesen.
3. Eine eigene Stimme auf dem Server betreiben.

## Entscheidung

Option 1, nur bei eingeschalteter Gruppen-Policy. Option 3 bleibt später möglich.

## Umsetzung

- **Server**: `/api/llmitmir/speak` bekommt den Chat mit und lehnt ab der Datenklasse „intern“ ab, bevor etwas hinausgeht. Ort
  und Regeln sind dieselben wie bei einer externen Spracherkennung
  ([ADR-0030](0030-neue-modelle-erst-nach-freigabe.md)): Fehlt die Angabe oder gehört der Chat jemand anderem, zählt er
  als intern. Die Ablehnung steht im Zugriffsprotokoll, ohne Text.
- **Oberfläche**: Sie nimmt dort nur Stimmen, die der Browser als „läuft auf dem Gerät“ meldet (`localService`) und die zur
  Sprache passen. Das gilt auch, wenn eine andere Stimme eingestellt ist oder ausfällt. Die Sprachausgabe von Home Assistant
  ist dort ebenfalls aus, weil LLMitMir nicht weiß, ob sie lokal läuft.
- **Keine Gerätestimme**: Der Text steht nur im Bild, dazu kommt einmal ein Hinweis. Das Gespräch läuft weiter.
- **Wechsel mittendrin**: Entschieden wird je Textstück. Wird ein Chat im Gespräch intern, gilt es ab dem nächsten.
- **Stimmprobe**: Ihr Text steht auf dem Server fest, sie geht deshalb überall.

## Folgen

- Gut: Aus internen Chats geht beim Vorlesen kein Text an die eingebaute Stimme.
- Schlecht: Dort klingt der Roboter je nach Gerät anders, auf manchen Geräten bleibt er stumm.
- Schlecht: Neue Gespräche landen im Projekt „Gespräche“, das ohne Angabe als intern gilt. Mit Gruppen-Policy liest dort also
  meistens die Gerätestimme.
- Schlecht: Ob eine Stimme wirklich auf dem Gerät läuft, sagt nur der Browser. Prüfen kann LLMitMir das nicht.

---
# Vorlage nach MADR (Markdown Architectural Decision Records), deutsch.
status: vorgeschlagen   # vorgeschlagen | angenommen | abgelehnt | ersetzt durch ADR-NNNN | veraltet
datum: 2026-11-29       # letzte Statusänderung (Europe/Berlin)
entscheidung: Projektinhaber
---

# 0011: Eigene Hintergrundbilder – Upload, Prüfung, Ablage und Grenzen

## Ausgangslage

Chats, Projekte und Sektionen in der Seitenleiste bekommen Hintergründe (Muster in den zwölf Farbmarken, Emoji, eigene
Bilder). Muster und Emoji sind reiner Code. **Eigene Bilder** sind ein neuer Upload-Weg auf den Home-Assistant-Server und
berühren Sicherheit (Dateien von außen), Datenschutz (Fotos können Ortsangaben enthalten) und Speicher/Backup.

## Entscheidungstreiber

- Keine aktiven Inhalte: SVG, HTML und Ähnliches dürfen nie als „Bild“ durchgehen (Skript im Origin von Home Assistant).
- Datenschutz: Bilder sind privat; Metadaten (EXIF, GPS) sollen nicht gespeichert werden.
- Speicher und Backup: `.storage` und Backups dürfen nicht unbemerkt wachsen.
- Wenig neue Technik: vorhandene Wege (Dateiablage je Person, `FileView`, Pillow – steht schon im Manifest) nutzen.

## Optionen

1. **Nur Muster und Emoji**, keine eigenen Bilder.
2. **Bilder unverändert speichern.**
3. **Bilder prüfen und neu kodieren** (Browser verkleinert vorab, Server prüft und kodiert mit Pillow neu).
4. **Externe Bild-Adressen erlauben.**

## Entscheidung

Gewählt: **Option 3: prüfen und neu kodieren**, weil sie die Treiber erfüllt und nichts Neues an Technik braucht.

- **Erlaubt:** JPEG, PNG, WebP; Typ am Inhalt erkannt, nicht am Dateinamen. Nicht: SVG, GIF, HEIC.
- **Größen:** Upload höchstens 2 MB; Mindestkante 64 px; Breite × Höhe höchstens 40 Millionen Pixel (Schutz vor
  „Dekompressionsbomben“); der Server skaliert auf höchstens 1024 px Kante und speichert als WebP (Qualität 80). Drehung nach
  EXIF wird angewendet, Transparenz kommt auf Weiß, **alle Metadaten fallen weg**.
- **Menge:** höchstens 20 Bilder je Person (rund 6 MB). Der Admin stellt die Höchstzahl ein (`backgrounds.limit`, 0 = eigene
  Bilder aus; bis 100). Vorhandene Bilder bleiben, wenn die Höchstzahl sinkt.
- **Ablage:** `<config>/.storage/llmitmir/<user_id>/files/background/img/<id>.webp`; Index in der Person-Datei
  (`meta["backgrounds"]`). Die ID ist eine zufällige 12-stellige Hexfolge.
- **Zugriff:** nur die Person selbst (`FileView`, Ablage je Person); Auslieferung als `image/webp` mit `nosniff` und der
  sperrenden Content-Security-Policy der übrigen Dateien. Ein Hintergrund darf nur auf ein Bild der eigenen Ablage zeigen.
- **Löschen:** entfernt Datei und Index; wo das Bild Hintergrund war, fällt er weg (Chats, Projekte, Sektionen).
- Fehlt Pillow, lehnt der Server Bilder mit klarer Meldung ab, statt sie unverändert zu speichern.
- Ein fehlendes oder defektes Bild stört die Seitenleiste nie: dann wird einfach kein Hintergrund gezeichnet.

### Folgen

- Gut, weil: keine aktiven Inhalte, keine Metadaten, begrenzter Speicher, privat je Person, ohne neue Abhängigkeit.
- Schlecht, weil: Rechenzeit beim Upload (im Hintergrund-Thread, selten), WebP-Encoder in Pillow nötig (in den Wheels enthalten),
  Backups wachsen um bis zu etwa 6 MB je Person.

### Überprüfung

- `tests/test_backgrounds.py` (Beschreibung, Höchstzahl, Emoji-Prüfung, Aufräumen) und `tests_ha/test_backgrounds_images.py`
  (falscher Typ, SVG-Tarnung, GIF, zu klein/groß, Metadaten weg, Transparenz, Verkleinerung); `tests_ha/test_integration.py`
  (`test_backgrounds_patterns_emoji_and_own_images_stay_private`: privat je Person, Löschen räumt auf, Admin-Aus).

## Vor- und Nachteile der Optionen

### Option 1: Nur Muster und Emoji

- Pro: kein Risiko, kein Speicher.
- Contra: der Wunsch nach eigenen Bildern bleibt offen.

### Option 2: Bilder unverändert speichern

- Pro: einfach.
- Contra: EXIF/GPS bleiben, beliebig große Dateien, Format-Tricks (Polyglot-Dateien) möglich.

### Option 4: Externe Adressen

- Pro: kein Speicher.
- Contra: Abruf fremder Server ohne Zustimmung, Verfolgung, das Bild kann sich unbemerkt ändern. Verworfen.

## Offene Fragen

- Passen 2 MB, 1024 px und 20 Bilder? (Richtwerte; ändern lässt sich das über Konstanten in `backgrounds.py` und die Admin-Höchstzahl.)
- Erledigt: Die Verwaltung der Bilder steht auch unter *Einstellungen → Allgemein → Hintergrundbilder* (Expertenansicht), die
  Höchstzahl im Admin unter *Weitere Dienste → Hintergrundbilder* (Auto-Save).

## Weitere Informationen

- Gehört zu Paket 12 (Hintergründe); baut auf Paket 11 (Sektionen) und den Farbmarken auf.
- Entwurf der Unterchats: `C:\claude\LLMM\_vorbereitung\konzepte\adr-entwurf-hintergrundbilder.md`.

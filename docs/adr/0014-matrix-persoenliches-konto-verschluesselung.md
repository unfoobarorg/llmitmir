---
status: vorgeschlagen
datum: 2026-11-29
entscheidung: Projektinhaber
---

# 0014: Matrix mit persönlichem Konto, Ende-zu-Ende-Verschlüsselung und gesperrtem Schlüsselspeicher

## Ausgangslage

LLMitMir soll Matrix-Räume (Element) lesen und nach Freigabe Nachrichten senden – Voraussetzung für „Nachrichten
generieren“ (Kanal Chat) und Wochenberichte aus Chats. Auf typischen Homeservern ist fast alles Ende-zu-Ende-verschlüsselt,
die Anmeldung läuft über OAuth 2.0 (Matrix Authentication Service, kein Passwort-Login), und Element schickt Raumschlüssel
nur an kreuzsignierte Geräte (MSC4153). Ein persönliches Konto sieht alle Chats der Person und schreibt in ihrem Namen;
die Schlüssel, die LLMitMir dafür hält, öffnen den Verlauf.

## Entscheidungstreiber

- Funktioniert in verschlüsselten Räumen.
- Schlüssel liegen nicht offen auf dem Server; wer nur die Dateien hat, liest nichts.
- Keine Nachricht geht ohne Zustimmung raus; geringste Sicht (nur freigegebene Räume).
- Wartbare Abhängigkeit mit Wheels für Python 3.13/3.14, glibc und musl.

## Optionen

1. `matrix-nio[e2e]` 0.26 (vodozemac) im HA-Prozess; Kreuzsignierung, Secret Storage und Schlüsselsicherung selbst ergänzt.
2. Eigene Matrix-Kryptoschicht direkt auf vodozemac.
3. Entschlüsseln nur im Browser (matrix-js-sdk mit Rust-Krypto als WASM), Schlüssel nur im Browser.
4. Eigener Dienst mit dem Rust-SDK (`matrix-sdk-python`, nur glibc-Wheels) neben HA, z. B. in der Werkbank.
5. Ohne Verschlüsselung, Bot-Konto.

## Entscheidung

Gewählt: **Option 1**, weil sie verschlüsselte Räume ohne eigene Olm/Megolm-Implementierung abdeckt, auf allen HA-Plattformen
installierbar ist und geplante Aufgaben weiter lesen können (solange entsperrt).

- **Konto:** das persönliche Konto der Person, nur über einen Konnektor des Admins (Typ Matrix, feste Adresse). Wer ihn
  nutzen darf, legt ein Schalter am Konnektor fest: *Nur diese Personen* (leer = niemand, Voreinstellung) oder *Alle
  Personen* (mit Rückfrage). Der Schalter gilt für **alle Konnektoren**, nicht nur für Matrix (vom Projektinhaber
  bestätigt am 29.11.2026). Ältere Konnektoren ohne Liste stehen auf *Alle Personen*. Der Server prüft ihn beim
  Verbinden und bei jeder Nutzung. Kein freier Zugang dieses Typs.
- **Anmeldung:** eigenes Gerät „LLMitMir“ über den Device-Code-Ablauf des Anmeldedienstes. Gespeichert werden Refresh-Token
  und Gerät, kein Passwort. Abmelden in der Kontoverwaltung sperrt LLMitMir sofort aus; Löschen des Zugangs meldet ab.
- **Bestätigung des Geräts:** Die Person gibt den Sicherheitsschlüssel (oder die -phrase) einmal ein. LLMitMir entschlüsselt
  damit Self-Signing- und Sicherungsschlüssel, signiert sein eigenes Gerät (nachdem es geprüft hat, dass der Server genau
  die selbst erzeugten Geräteschlüssel meldet) und liest die Schlüsselsicherung ein. Danach wird der Schlüssel verworfen.
- **Schlüsselspeicher:** Tokens und der `pickle_key` von matrix-nio liegen in einem Tresor (scrypt aus einem
  Entsperr-Kennwort der Person, AES-256-GCM, an Person und Zugang gebunden). Der Schlüssel lebt nur im Arbeitsspeicher;
  nach jedem Neustart und mit „Sperren“ ist der Zugang gesperrt. Geplante Aufgaben lesen nur, solange entsperrt.
- **Rechte:** Räume opt-in. `matrix_send` ist ein Schreibwerkzeug (Freigabe-Karte, bei „nur lesen“ gesperrt). Lesen setzt
  keine Lesebestätigung, entschlüsselte Nachrichten werden nicht zwischengespeichert. Für externe Modelle gesperrt, bis
  die Person den Zugang freigibt.

### Folgen

- Gut, weil Lesen und Senden auch verschlüsselt gehen, auf der Platte kein Schlüssel im Klartext liegt und kein Passwort
  gespeichert wird.
- Schlecht, weil eine neue Abhängigkeit mit rund zehn Unterpaketen dazukommt (u. a. das nicht mehr gepflegte
  `atomicwrites`), nach jedem Neustart entsperrt werden muss und wer den laufenden Server übernimmt, an die Schlüssel im
  Arbeitsspeicher kommt.
- Kreuzsignierung, Secret Storage und Sicherung sind eigener Code (`matrix_keys.py`) – mit Tests gegen vodozemac und nio.
- matrix-nio prüft die Kreuzsignierung anderer Personen nicht: Beim Senden bekommen alle Geräte der Mitglieder die
  Schlüssel (wie Element ohne „nur an bestätigte Geräte“).
- Datenschutz: In den Räumen stehen Nachrichten Dritter. Ob ein automatisierter Zugriff erlaubt ist, klärt die Person mit
  ihrem Betreiber bzw. Arbeitgeber.

### Überprüfung

`tests/test_matrix_keys.py`, `tests/test_matrix_auth.py`, `tests/test_matrix_client.py`: Sicherheitsschlüssel und -phrase,
manipulierte Geheimnisse, Signatur nur des eigenen Geräts, Import aus der Sicherung in den nio-Speicher, kein Token und
kein Raumschlüssel im Klartext auf der Platte, Sperre, Raumauswahl, Schreibwerkzeug. Danach Test mit einem lokalen
Homeserver und ein Endtest der Person mit eigenem Testraum.

## Vor- und Nachteile der Optionen

### Option 2: Eigene Kryptoschicht

- Gut, weil keine große Abhängigkeit.
- Schlecht, weil Olm-Sitzungen, Schlüsselverteilung und Geräteverwaltung selbst gebaut werden müssten – zu viel
  sicherheitskritischer Code.

### Option 3: Nur im Browser

- Gut, weil die Schlüssel nie auf dem Server liegen.
- Schlecht, weil nur bei offenem Panel gelesen werden kann, geplante Aufgaben gar nicht, und ein großes npm-Paket dazukommt.

### Option 4: Rust-SDK als eigener Dienst

- Gut, weil vollständig (Kreuzsignierung, Wiederherstellung) und von Element gepflegt.
- Schlecht, weil auf dem HA-Image (musl) nicht installierbar und eigene Infrastruktur nötig.

### Option 5: Ohne Verschlüsselung

- Gut, weil einfach und ohne Abhängigkeit.
- Schlecht, weil Direktnachrichten und private Räume standardmäßig verschlüsselt sind – damit wäre kaum etwas lesbar.

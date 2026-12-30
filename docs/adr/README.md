# Architekturentscheidungen (ADRs)

Jede schwer umkehrbare Entscheidung zu Sicherheit, Rechten, Datenschutz, Kosten oder Ablauf steht als ADR (Format
nach MADR, deutsch). Angenommene ADRs werden nicht umgeschrieben; eine neue Entscheidung bekommt ein neues ADR.
Neue ADRs beginnen mit dem Status `vorgeschlagen` und werden erst nach Freigabe `angenommen`.

Diese Übersicht führt die ADRs, die in diesem Ordner liegen.

| Nr. | Titel | Status |
|-----|-------|--------|
| [0007](0007-auto-save.md) | Auto-Save überall, mit Versionsprüfung und Rückfrage nur bei heiklen Änderungen | angenommen |
| [0008](0008-zwischenprompts-unterchats.md) | Gemeinsame Warteschlange je Chat, Teilaufgaben im Hintergrund auf zwei Ebenen | angenommen |
| [0009](0009-recherchestufen-websuche.md) | Recherchestufen in der Websuche: wer den Suchtext sieht, wer die Stufe wählt, was bei Ausfall passiert | angenommen |
| [0010](0010-modellwechsel-zusammenfassung.md) | Verlauf beim Modellwechsel zusammenfassen: wer fasst zusammen, was darf hinein, wann gilt es | angenommen |
| [0011](0011-hintergrundbilder.md) | Eigene Hintergrundbilder – Upload, Prüfung, Ablage und Grenzen | angenommen |
| [0012](0012-auto-modus.md) | Auto-Modus – Schreibaufrufe ohne Rückfrage, mit Sperrliste, Rückholbarkeit und Wächter | angenommen |
| [0013](0013-rollen-und-teams.md) | Organisation, Rollen und Pflichtvorgaben – eine Leitung bekommt keinen automatischen Zugriff | angenommen |
| [0014](0014-matrix-persoenliches-konto-verschluesselung.md) | Matrix mit persönlichem Konto, Ende-zu-Ende-Verschlüsselung und gesperrtem Schlüsselspeicher | angenommen |
| [0015](0015-nachrichten-und-stilprofil.md) | Nachrichten per Knopf senden und Schreibstil als persönlicher Skill | angenommen |
| [0016](0016-code-statt-cowork.md) | LLMitMir Code ersetzt Cowork – Arbeit in GitLab- und Nextcloud-Ordnern | angenommen |
| [0017](0017-lange-chats-zusammenfassen.md) | Lange Chats automatisch zusammenfassen statt still zu kürzen | angenommen |
| [0018](0018-mehrere-ordner-je-code-session.md) | Mehrere Ordner je Code-Session, weitere Ordner nur nach Freigabe | angenommen |
| [0019](0019-exchange-takt-zwischenspeicher.md) | Exchange schneller und sparsamer – Takt je Konto, Zwischenspeicher im Arbeitsspeicher, keine harte Grenze | angenommen |
| [0020](0020-senden-nur-ueber-popup.md) | Nachrichten im Namen der Person nur über das Popup senden | angenommen |
| [0021](0021-skills-und-konnektoren-n-zu-n.md) | Skills und Konnektor-Verbindungen sind frei zugeordnet (n:n) | angenommen |
| [0022](0022-standard-skills-und-slash-befehle.md) | Standard-Skills (global und je Projekt) und Slash-Befehle im Chat | angenommen |
| [0023](0023-geltungsbereich-gruppen-richtlinie.md) | Geltungsbereich der Richtlinien-Funktionen und Umgang mit Bestandsdaten | vorgeschlagen |
| [0024](0024-datenklassen-und-modellwahl.md) | Datenklassen und Modellwahl – ablehnen statt still wechseln | vorgeschlagen |
| [0025](0025-gruppen-policy-und-rechte-rollen.md) | Gruppen-Policy und Rechte-Rollen – getrennt von den Organisations-Rollen | vorgeschlagen |
| [0026](0026-protokoll-integritaet-fristen-loeschung.md) | Protokoll – Integrität, Fristen, Löschung und Auswertung über Personen | vorgeschlagen |
| [0027](0027-vertrauensgrenze-und-vier-augen.md) | Vertrauensgrenze für fremde Inhalte und Vier-Augen-Freigabe | vorgeschlagen |
| [0028](0028-konnektor-vorlagen.md) | Konnektor-Vorlagen statt vieler fest eingebauter Zugangsarten | vorgeschlagen |
| [0029](0029-meldestelle-fuer-admins.md) | Meldestelle für Admins – fester Text und Link nach außen, eigener Absender | vorgeschlagen |
| [0030](0030-neue-modelle-erst-nach-freigabe.md) | Neue Modelle erst nach Einstufung und Freigabe (bei aktiver Gruppen-Policy) | vorgeschlagen |
| [0031](0031-vorlesen-in-internen-chats.md) | Interne Chats liest nur eine Stimme des Geräts vor (bei aktiver Gruppen-Policy) | vorgeschlagen |
| [0032](0032-datenklasse-eingebauter-quellen.md) | Eingebaute Quellen zählen danach, woher ihre Daten kommen (bei aktiver Gruppen-Policy) | vorgeschlagen |

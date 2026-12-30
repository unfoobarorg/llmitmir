"""Zwischenansagen: Das Modell sagt vor einem neuen Arbeitsabschnitt kurz, was es gefunden hat und was es als Nächstes tut.

Der Chat zeigt die Werkzeugaufrufe dazwischen als eine Zeile (frontend/src/toolgroups.ts); mit den Ansagen lässt sich ein
langer Lauf mitlesen, ohne Werkzeugkarten oder Gedanken zu öffnen. Ohne Home Assistant, damit tests/ es prüfen kann.
"""
from __future__ import annotations

# Steht in jedem Lauf der Expertenansicht im Kontext – kurz halten (Grenze in tests/test_ansagen.py). „Im selben Zug“ ist
# wichtig: Eine Antwort nur mit der Ansage, ohne Werkzeugaufruf, würde den Lauf beenden.
PROMPT = (
    "## Zwischenansagen\nBeginnst du bei der Arbeit mit Werkzeugen einen neuen Abschnitt, schreibe vorher ein, zwei kurze "
    "Sätze: was du herausgefunden hast und was du als Nächstes tust – im selben Zug wie die Werkzeugaufrufe. Nicht vor "
    "jedem Aufruf, keine Floskeln. Die Person liest so mit; die Aufrufe selbst sieht sie nur zusammengefasst.")


def prompt(*, simple: bool, tile: bool, voice: bool) -> str:
    """Anweisung für den Systemprompt; leer in der einfachen Ansicht (dort sind Ansagen ausdrücklich verboten), bei
    Kachel-Läufen (liest niemand mit) und im Sprachgespräch (jede Ansage würde vorgelesen)."""
    return "" if simple or tile or voice else PROMPT

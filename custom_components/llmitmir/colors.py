"""Farbmarken für Chats und Projekte (rein, unit-getestet).

Zwölf feste Grundfarben. Gespeichert wird nur der Schlüssel (``"blue"``), nie ein Farbwert: Wie die Farbe
im hellen und dunklen Modus aussieht, entscheidet die Oberfläche (``frontend/src/colors.ts``). Spätere
Hintergründe (Muster, Bilder) hängen sich an diese Grundfarbe; sie bleibt die Marke, nach der man sucht,
filtert und sortiert.
"""
from __future__ import annotations

# Reihenfolge = Reihenfolge im Farbkreis; danach wird auch sortiert
COLORS = ("red", "orange", "yellow", "green", "teal", "cyan", "blue", "indigo", "purple", "pink", "brown", "gray")

# Deutsche Namen (Quelle der Oberfläche) – auch für den Filter „/farbe:grün“
NAMES_DE = {"red": "Rot", "orange": "Orange", "yellow": "Gelb", "green": "Grün", "teal": "Türkis", "cyan": "Hellblau",
            "blue": "Blau", "indigo": "Indigo", "purple": "Lila", "pink": "Pink", "brown": "Braun", "gray": "Grau"}


def clean(value) -> str:
    """Eine gültige Farbmarke oder ``""`` (keine Farbe). Alte Werte wie ``#4f9cf9`` fallen weg."""
    v = str(value or "").strip().lower()
    return v if v in COLORS else ""


def order(value) -> int:
    """Platz im Farbkreis; ohne Farbe ganz hinten."""
    v = clean(value)
    return COLORS.index(v) if v else len(COLORS)

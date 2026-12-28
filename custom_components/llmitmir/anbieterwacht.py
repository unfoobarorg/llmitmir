"""Ab wann ein Anbieter „dauerhaft“ gestört ist – ohne Home Assistant, unit-getestet.

LLMitMir fragt die Modellliste des Hauptanbieters alle paar Minuten ab. Ein einzelner Fehler ist normal (Neustart,
kurze Netzstörung). Gemeldet wird erst, wenn derselbe Befund ``MINDESTENS`` Mal hintereinander und über ``DAUER``
Sekunden besteht, und dann einmal je Störung. Ein Limit (HTTP 429) ist keine Störung und zählt gar nicht.
"""
from __future__ import annotations

OK = "ok"
ABGELEHNT = "anbieter_abgelehnt"                 # zugleich die Kennungen in meldestelle.ARTEN
NICHT_ERREICHBAR = "anbieter_nicht_erreichbar"
ARTEN = (ABGELEHNT, NICHT_ERREICHBAR)

MINDESTENS = 3
DAUER = 10 * 60
NACHSEHEN = 5 * 60            # externe Anbieter: so oft bei einer beginnenden Störung nachsehen …
NACHSEHEN_GEMELDET = 60 * 60  # … und so oft, wenn sie schon gemeldet ist


def befund(status: int) -> str | None:
    """Befund zu einem fehlgeschlagenen Abruf; ``status`` 0 = keine Antwort. ``None`` zählt nicht."""
    if status == 429:
        return None
    return ABGELEHNT if status in (401, 402, 403) else NICHT_ERREICHBAR


class Wacht:
    def __init__(self) -> None:
        self._serien: dict[str, dict] = {}

    def beobachten(self, anbieter: str, was: str | None, jetzt: float) -> str | None:
        """Einen Befund festhalten. Rückgabe: ``OK`` (Störungen dieses Anbieters sind behoben), die Art, die jetzt zu
        melden ist, oder ``None``."""
        if was is None:
            return None
        if was == OK:
            self._serien.pop(anbieter, None)
            return OK
        s = self._serien.get(anbieter)
        if s is None or s["art"] != was:
            s = self._serien[anbieter] = {"art": was, "seit": jetzt, "zahl": 0, "gemeldet": False}
        s["zahl"] += 1
        if s["gemeldet"] or s["zahl"] < MINDESTENS or jetzt - s["seit"] < DAUER:
            return None
        s["gemeldet"] = True
        return was

    def abstand(self, anbieter: str) -> int | None:
        """Wann bei einem gestörten Anbieter wieder nachzusehen ist (Sekunden), ``None`` ohne Störung."""
        s = self._serien.get(anbieter)
        return None if s is None else NACHSEHEN_GEMELDET if s["gemeldet"] else NACHSEHEN

"""Schleifenschutz für die Agentenschleife (HA-frei, testbar).

Kleine Modelle bleiben manchmal hängen und rufen dasselbe Werkzeug mit denselben Argumenten immer wieder auf (in der
Exchange-Messung vom 30.11.2026 über 100-mal hintereinander). Der Schutz zählt gleiche Schritte hintereinander und
gleiche Aufrufe im ganzen Lauf:

- ab ``WARN_AT`` gleichen Schritten hintereinander (bzw. ``TOTAL_WARN`` gleichen Aufrufen im Lauf) führt LLMitMir die
  Aufrufe nicht mehr aus, sondern antwortet dem Modell „Du wiederholst dich …“,
- ab ``STOP_AT`` (bzw. ``TOTAL_STOP``) endet der Lauf mit einer verständlichen Meldung.

Werkzeuge, mit denen man sinnvoll auf etwas wartet (Zustand abfragen, Befehl erneut ausführen), haben großzügigere
Grenzen. Gilt für Chats, Code-Sessions, Teilaufgaben, geplante Aufgaben und den Auto-Modus – alle laufen durch
dieselbe Schleife (agent.py, ``_run``).
"""
from __future__ import annotations

import json
from collections import Counter
from typing import Any

OK, WARN, STOP = "ok", "warn", "stop"

WARN_AT, STOP_AT = 3, 5              # gleiche Schritte hintereinander
TOTAL_WARN, TOTAL_STOP = 6, 10       # derselbe Aufruf im ganzen Lauf (auch abwechselnd oder viele in einem Schritt)
POLL_WARN_AT, POLL_STOP_AT = 6, 10   # Abfragen, bei denen Warten auf eine Änderung normal ist
POLL_TOTAL_WARN, POLL_TOTAL_STOP = 12, 20

# Wiederholen ist hier oft gewollt: auf einen Zustand, einen Befehl oder eine Teilaufgabe warten
POLL_TOOLS = frozenset({"ha_states", "ha_history", "shell", "code_status", "unterchat_ergebnis", "unterchat_warten",
                        "caldav_changes", "werkbank_files", "http_request"})
# zählen nicht mit: Nebenbei-Meldungen, deren Argumente sich ohnehin ändern
IGNORED = frozenset({"progress_update", "zwischenprompt_einordnen"})


def call_key(call: dict) -> tuple[str, str]:
    """Werkzeugname und Argumente in fester Form (Reihenfolge der Schlüssel und Leerraum egal)."""
    fn = (call or {}).get("function") or {}
    raw = fn.get("arguments") or ""
    try:
        args: Any = json.loads(raw) if str(raw).strip() else {}
        text = json.dumps(args, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    except (TypeError, ValueError):
        text = " ".join(str(raw).split())
    return str(fn.get("name") or ""), text


class LoopGuard:
    """Zählt gleiche Schritte und Aufrufe eines Laufs. ``check`` einmal je Schritt mit dessen Werkzeugaufrufen."""

    def __init__(self) -> None:
        self.last: tuple | None = None
        self.streak = 0
        self.total: Counter = Counter()
        self.skipped = 0  # wie viele Aufrufe nicht ausgeführt wurden (für das Protokoll)

    def check(self, calls: list[dict]) -> tuple[str, str, int]:
        """Urteil für diesen Schritt: ``(OK|WARN|STOP, Werkzeugname, wie oft)``.

        Derselbe Aufruf mehrfach im selben Schritt zählt einmal – die Kopien führt die Schleife nicht aus
        (``duplicates``), der erste läuft normal."""
        keys = list(dict.fromkeys(k for k in (call_key(c) for c in calls or []) if k[0] not in IGNORED))
        if not keys:
            self.last, self.streak = None, 0
            return OK, "", 0
        step = tuple(keys)
        self.streak = self.streak + 1 if step == self.last else 1
        self.last = step
        for k in keys:
            self.total[k] += 1
        top = max(keys, key=lambda k: self.total[k])
        name, count = top[0], self.total[top]
        poll = all(k[0] in POLL_TOOLS for k in keys)
        warn_at, stop_at = (POLL_WARN_AT, POLL_STOP_AT) if poll else (WARN_AT, STOP_AT)
        total_warn, total_stop = (POLL_TOTAL_WARN, POLL_TOTAL_STOP) if poll else (TOTAL_WARN, TOTAL_STOP)
        n = max(self.streak, count)
        if self.streak >= stop_at or count >= total_stop:
            return STOP, name, n
        if self.streak >= warn_at or count >= total_warn:
            return WARN, name, n
        return OK, name, n


def duplicates(calls: list[dict]) -> set[int]:
    """Stellen in ``calls``, die einen Aufruf desselben Schritts wiederholen (Qwen-30B schickte im lokalen HA sechs
    gleiche Aufrufe auf einmal). Nebenbei-Meldungen bleiben außen vor."""
    seen: set[tuple[str, str]] = set()
    out: set[int] = set()
    for i, c in enumerate(calls or []):
        k = call_key(c)
        if k[0] in IGNORED:
            continue
        if k in seen:
            out.add(i)
        seen.add(k)
    return out


DUPLICATE_NOTE = ("Nicht ausgeführt: Derselbe Aufruf mit denselben Argumenten steht in diesem Schritt schon einmal – das "
                  "Ergebnis steht dort. Rufe ihn nicht mehrfach auf.")


def hint(name: str, n: int) -> str:
    """Antwort an das Modell statt des Ergebnisses: nicht ausgeführt, weil es sich wiederholt."""
    return (f"Nicht ausgeführt: Du wiederholst dich – `{name}` mit denselben Argumenten kam schon {n}-mal, das Ergebnis "
            "steht weiter oben und ändert sich nicht. Rufe es nicht noch einmal auf. Antworte jetzt mit dem, was du "
            "hast, oder versuche etwas anderes (andere Argumente, anderes Werkzeug). Sonst wird die Antwort abgebrochen.")


def stop_message(name: str, n: int) -> str:
    """Meldung für die Person, wenn der Lauf deshalb endet."""
    return (f"Abgebrochen: Das Modell hat {n}-mal denselben Werkzeugaufruf ({name}) gemacht und kam nicht weiter. "
            "Versuch es noch einmal, formuliere die Frage genauer oder nimm ein stärkeres Modell.")

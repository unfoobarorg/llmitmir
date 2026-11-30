"""Takt je Exchange-Konto: eine Anfrage nach der anderen, ein gelerntes Budget an Serverzeit, Sperren.

Exchange drosselt je Konto über die **verbrauchte Serverzeit** (ein Budget, das sich mit der Zeit wieder auflädt),
nicht über die Zahl der Anfragen. Die Werte nennt Microsoft nicht, und ein Client kann sie nicht abfragen. Deshalb
lernt LLMitMir sie selbst (ADR-0019):

- Jede Anfrage wird mit ihrer Dauer (Antwortzeit als Näherung der Serverzeit) im Fenster der letzten ``WINDOW``
  Sekunden gemerkt.
- Bremst Exchange, war das, was im Fenster lag, zu viel: Das Budget wird auf ``1 - BUFFER`` davon gesetzt.
- Vor jeder Anfrage wird gewartet, bis das Fenster wieder unter dem Budget liegt.
- Ohne Bremse seit ``RELAX`` Sekunden wächst das Budget um ``GROW`` (vorsichtig wieder hochtasten).
- „Gesperrt bis“ und das Budget überdauern einen Neustart (``dump``/``load``, gespeichert im EwsStore) –
  es sind nur Zahlen und Zeiten, keine Inhalte.

Ohne Home Assistant testbar: Die Uhr kommt als Argument.
"""
from __future__ import annotations

import asyncio
from collections import deque
from typing import Any, Callable

WINDOW = 300.0      # Sekunden, über die die Serverzeit zusammengezählt wird
BUFFER = 0.3        # so viel unter dem Stand bleiben, bei dem Exchange gebremst hat
RELAX = 900.0       # nach so vielen Sekunden ohne Bremse ...
GROW = 1.1          # ... wächst das Budget um 10 %
MIN_BUDGET = 3.0    # nie weniger als so viele Sekunden Serverzeit je Fenster (sonst stünde alles still)


class Takt:
    """Zustand eines Kontos (Schlüssel „endpoint|benutzer“)."""

    def __init__(self) -> None:
        self.budget: float | None = None    # Sekunden Serverzeit je Fenster; None = noch nichts gelernt
        self.busy_at = 0.0                  # letzte Bremse (time.time())
        self.grown_at = 0.0                 # letztes Hochtasten
        self.blocked_until = 0.0            # bis dahin keine Anfrage
        self.calls: deque[tuple[float, float]] = deque()   # (Zeitpunkt, Dauer)
        self._lock: asyncio.Lock | None = None

    @property
    def lock(self) -> asyncio.Lock:
        """Eine Anfrage nach der anderen je Konto (Exchange zählt auch Gleichzeitigkeit)."""
        if self._lock is None:
            self._lock = asyncio.Lock()
        return self._lock

    def _trim(self, now: float) -> None:
        while self.calls and self.calls[0][0] < now - WINDOW:
            self.calls.popleft()

    def used(self, now: float) -> float:
        """Serverzeit (Sekunden) im laufenden Fenster."""
        self._trim(now)
        return sum(d for _, d in self.calls)

    def blocked_for(self, now: float) -> float:
        return max(0.0, self.blocked_until - now)

    def wait_needed(self, now: float) -> float:
        """So lange warten, bis die nächste Anfrage ins Budget passt (0 = sofort)."""
        if self.budget is None:
            return 0.0
        self._trim(now)
        total = sum(d for _, d in self.calls)
        if total < self.budget:
            return 0.0
        # Die ältesten Einträge laufen aus dem Fenster, bis wieder Platz ist
        for t, d in self.calls:
            total -= d
            if total < self.budget:
                return max(0.0, t + WINDOW - now)
        return 0.0

    def record(self, now: float, duration: float) -> None:
        self._trim(now)
        self.calls.append((now, max(0.0, duration)))

    def busy(self, now: float, wait: float | None) -> None:
        """Exchange hat gebremst: Budget unter den jetzigen Stand setzen, ggf. sperren."""
        used = self.used(now)
        learned = max(MIN_BUDGET, used * (1 - BUFFER)) if used > 0 else MIN_BUDGET
        self.budget = learned if self.budget is None else min(self.budget, learned)
        self.busy_at = now
        if wait:
            self.blocked_until = max(self.blocked_until, now + wait)

    def relax(self, now: float) -> bool:
        """Lange keine Bremse: Budget vorsichtig erhöhen. True, wenn sich etwas geändert hat."""
        if self.budget is None:
            return False
        if now - max(self.busy_at, self.grown_at) < RELAX:
            return False
        self.budget *= GROW
        self.grown_at = now
        return True

    def dump(self) -> dict[str, Any]:
        return {"budget": self.budget, "busy_at": self.busy_at, "grown_at": self.grown_at,
                "blocked_until": self.blocked_until}

    @classmethod
    def load(cls, data: dict | None) -> Takt:
        t = cls()
        data = data or {}
        try:
            b = data.get("budget")
            t.budget = max(MIN_BUDGET, float(b)) if b is not None else None
            t.busy_at = float(data.get("busy_at") or 0)
            t.grown_at = float(data.get("grown_at") or 0)
            t.blocked_until = float(data.get("blocked_until") or 0)
        except (TypeError, ValueError):
            return cls()
        return t


_ACCOUNTS: dict[str, Takt] = {}
_on_change: Callable[[], None] | None = None


def get(key: str) -> Takt:
    if key not in _ACCOUNTS:
        _ACCOUNTS[key] = Takt()
    return _ACCOUNTS[key]


def changed() -> None:
    """Gelerntes hat sich geändert – der EwsStore speichert es (verzögert)."""
    if _on_change is not None:
        try:
            _on_change()
        except Exception:  # noqa: BLE001 - Speichern darf keinen Exchange-Aufruf scheitern lassen
            pass


def set_on_change(fn: Callable[[], None] | None) -> None:
    global _on_change
    _on_change = fn


def dump_all() -> dict[str, dict]:
    """Nur Konten mit Gelerntem oder Sperre – der Rest ist der Ausgangszustand."""
    return {k: t.dump() for k, t in _ACCOUNTS.items() if t.budget is not None or t.blocked_until}


def load_all(data: dict | None) -> None:
    for key, value in (data or {}).items():
        _ACCOUNTS[str(key)] = Takt.load(value)


def reset() -> None:
    """Für Tests."""
    _ACCOUNTS.clear()

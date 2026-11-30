"""Meistgenutzte Modelle einer Person: oberster Abschnitt im Modellmenü des Chats (composer.ts).

Gezählt wird je Person, Tag und Modell, wie oft sie ein Modell in einem Chat oder Cowork benutzt hat – ein Lauf (eine
Antwort) zählt einmal, egal wie viele Modellaufrufe er braucht. Geplante Aufgaben und Teilaufgaben zählen nicht: Die
wählt die Person nicht im Menü. Gespeichert unter ``model_use`` in den Daten der Person::

    {"2026-11-30": {"qwen3-235b": 4, "foundry:claude-sonnet": 1}, …}

Gewichtet wird mit einer Halbwertszeit von 14 Tagen über die letzten 42 Tage: Was diese Woche oft lief, steht vor dem,
was vor einem Monat oft lief. Das Modul kennt Home Assistant nicht, damit ``tests/`` es prüfen kann.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

KEY = "model_use"
KEEP_DAYS = 42          # so lange bleiben die Tageszähler
HALF_LIFE = 14.0        # nach so vielen Tagen zählt ein Lauf nur noch halb
TOP = 4                 # so viele Modelle stehen oben im Menü
MAX_MODELS_PER_DAY = 50


def count(meta: dict, model: str, today: date | None = None) -> None:
    """Einen Lauf mit ``model`` zählen und alte Tage löschen."""
    model = str(model or "")[:200]
    if not model:
        return
    today = today or date.today()
    use = meta.setdefault(KEY, {})
    day = use.setdefault(today.isoformat(), {})
    if model in day or len(day) < MAX_MODELS_PER_DAY:
        day[model] = int(day.get(model) or 0) + 1
    cutoff = (today - timedelta(days=KEEP_DAYS)).isoformat()
    for d in [d for d in use if d < cutoff]:
        use.pop(d, None)


def scores(meta: dict, today: date | None = None) -> dict[str, float]:
    """Gewichtete Nutzung je Modell (jüngere Tage zählen mehr)."""
    today = today or date.today()
    out: dict[str, float] = {}
    for day, per in (meta.get(KEY) or {}).items():
        try:
            age = (today - date.fromisoformat(day)).days
        except (TypeError, ValueError):
            continue
        if age < 0 or age > KEEP_DAYS:
            continue
        w = 0.5 ** (age / HALF_LIFE)
        for model, n in (per or {}).items():
            try:
                out[model] = out.get(model, 0.0) + float(n) * w
            except (TypeError, ValueError):
                continue
    return out


def top(meta: dict, allowed, n: int = TOP, today: date | None = None) -> list[str]:
    """Die ``n`` meistgenutzten Modelle, die die Person jetzt nutzen darf (``allowed``), das meistgenutzte zuerst."""
    ok = set(allowed or [])
    s = scores(meta, today)
    return sorted((m for m in s if m in ok and s[m] > 0), key=lambda m: (-s[m], m))[:n]

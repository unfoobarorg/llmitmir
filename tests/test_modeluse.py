"""Meistgenutzte Modelle (modeluse.py): zählen, gewichten, nur erlaubte, alte Tage weg."""
from __future__ import annotations

from datetime import date, timedelta

from _lm import load

MU = load("modeluse")
TODAY = date(2026, 11, 30)


def _days(n: int) -> date:
    return TODAY - timedelta(days=n)


def test_counts_and_ranks_with_recent_use_first():
    meta: dict = {}
    for _ in range(3):
        MU.count(meta, "alt", _days(30))   # vor einem Monat oft
    for _ in range(2):
        MU.count(meta, "neu", _days(1))    # diese Woche etwas weniger oft
    MU.count(meta, "selten", TODAY)
    assert MU.top(meta, ["alt", "neu", "selten"], today=TODAY) == ["neu", "selten", "alt"]


def test_only_allowed_models_and_at_most_four():
    meta: dict = {}
    for i, k in enumerate("abcdef"):
        for _ in range(i + 1):
            MU.count(meta, k, TODAY)
    assert MU.top(meta, list("abcdf"), today=TODAY) == ["f", "d", "c", "b"]  # e ist nicht mehr erlaubt
    assert MU.top({}, ["a"], today=TODAY) == []


def test_old_days_are_dropped():
    meta: dict = {}
    MU.count(meta, "a", _days(MU.KEEP_DAYS + 5))
    MU.count(meta, "b", TODAY)
    assert list(meta[MU.KEY]) == [TODAY.isoformat()]
    MU.count(meta, "", TODAY)  # ohne Modell: nichts
    assert meta[MU.KEY][TODAY.isoformat()] == {"b": 1}

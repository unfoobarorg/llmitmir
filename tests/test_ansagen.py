"""Zwischenansagen: wann die Anweisung im Systemprompt steht, und dass sie kurz bleibt."""
from __future__ import annotations

import pytest

from _lm import load

A = load("ansagen")


def test_nur_expertenansicht():
    assert A.prompt(simple=False, tile=False, voice=False) == A.PROMPT


@pytest.mark.parametrize("wer", ["simple", "tile", "voice"])
def test_einfache_ansicht_kachel_und_sprache_bleiben_ohne(wer):
    assert A.prompt(**{"simple": False, "tile": False, "voice": False, wer: True}) == ""


def test_kurz_und_im_selben_zug():
    assert len(A.PROMPT) < 450   # kostet in jedem Lauf Kontext
    assert "im selben Zug" in A.PROMPT   # sonst endet der Lauf nach der Ansage

"""Erst prüfen, dann vorschlagen: Bittet die Person, vorher etwas zu prüfen, zu recherchieren, auszulesen oder
gegenzuchecken, darf das Modell nicht sofort einen Skill, eine Aufgabe oder einen Zugang vorschlagen. Die Regel steht im
Grundprompt und – für kleine Modelle – in den drei Werkzeugbeschreibungen zum Anlegen und Ändern."""
from __future__ import annotations

import importlib
import sys
import types
from pathlib import Path

BASE = Path(__file__).resolve().parents[1] / "custom_components" / "llmitmir"


def _pkg(mod: str):
    """Ein Modul des Pakets mit relativen Importen laden – ohne das Home-Assistant-__init__ auszuführen."""
    if "lmpkg" not in sys.modules:
        pkg = types.ModuleType("lmpkg")
        pkg.__path__ = [str(BASE)]
        sys.modules["lmpkg"] = pkg
    return importlib.import_module(f"lmpkg.{mod}")


SD = _pkg("selfdoc")
SC = _pkg("subchats")


def test_rule_names_checking_first_and_keeps_the_intent():
    rule = SD.CHECK_FIRST
    for word in ("prüfen", "recherchieren", "auszulesen", "gegenzuchecken", "zuerst", "offen", "Fragen", "erst dann"):
        assert word in rule, word
    # im Grundprompt, direkt bei der bisherigen Absicht: nicht um Erlaubnis bitten, sondern die fertige Änderung zeigen
    assert SD.CHECK_FIRST in SD.ABOUT
    assert "nicht vorher um Erlaubnis bitten, sondern die fertige Änderung vorschlagen" in SD.ABOUT
    assert SD.ABOUT.index("fertige Änderung vorschlagen") < SD.ABOUT.index(SD.CHECK_FIRST)


def test_save_tools_carry_the_rule():
    """tools/manage.py braucht Home Assistant, deshalb hier als Quelltext-Prüfung (das echte Register prüft
    tests_ha/test_erst_pruefen.py)."""
    src = (BASE / "tools" / "manage.py").read_text(encoding="utf-8")
    assert '_SAVE = " Erst aufrufen, wenn nichts mehr offen ist: " + SD.CHECK_FIRST + " " + SD.SOURCE_FAILED + _ASK' in src

    def description(name: str) -> str:  # Quelltext vom Registrieren bis zum Parameterschema
        start = src.index(f'register(Tool("{name}", "llmitmir",')
        return src[start:src.index("obj(", start)]

    for name in ("skill_save", "task_save", "credential_save"):
        assert description(name).rstrip().endswith("+ _SAVE,"), name
    # Löschen bleibt knapp: dort gibt es nichts zu recherchieren
    for name in ("skill_delete", "task_delete", "credential_delete"):
        assert description(name).rstrip().endswith("+ _ASK,"), name


def test_failed_source_means_stop_and_say_what_is_missing():
    rule = SD.SOURCE_FAILED
    for word in ("gesperrt", "abgelaufen", "gedrosselt", "Rechte", "halt an", "was sie tun kann", "entsperren",
                 "nichts vor", "Skill, Aufgabe, Zugang, Nachricht", "nach ihrer Antwort"):
        assert word in rule, word
    assert rule in SD.ABOUT and SD.ABOUT.index(SD.CHECK_FIRST) < SD.ABOUT.index(rule)


def test_matrix_lock_no_longer_says_carry_on():
    """Die Sperrmeldung sagte „Ohne Entsperren weiterarbeiten“ – das Modell tat genau das. Das Werkzeug hängt jetzt
    einen Halt-Satz an (Sperre und abgelaufene Anmeldung); andere Matrix-Fehler bleiben, wie sie sind."""
    vault = (BASE / "matrix_vault.py").read_text(encoding="utf-8")
    assert "Ohne Entsperren weiterarbeiten" not in vault and "ist gesperrt. Entsperren:" in vault
    src = (BASE / "tools" / "matrix.py").read_text(encoding="utf-8")
    assert 'except (MV.Locked, MA.AuthError) as e:\n            return f"Fehler: {e}{STOP}"' in src
    assert "Halt hier an" in src and "nichts vor, was auf diesem Inhalt aufbaut" in src


def test_superseded_change_text_asks_to_clarify_not_to_drop():
    t = SC.CHANGE_SUPERSEDED
    assert t.startswith("Nicht übernommen:") and "neue Nachricht" in t and "neu vor" in t
    assert "möchte diese Aktion nicht" not in t  # die Person hat nicht abgelehnt

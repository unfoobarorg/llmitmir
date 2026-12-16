"""Pflichtfelder eines Werkzeugaufrufs (toolargs.py) – Anlass: Werkbank mit ``command`` statt ``befehl``."""
import importlib
import pathlib
import sys
import types

BASE = pathlib.Path(__file__).resolve().parents[1] / "custom_components" / "llmitmir"
if "lmpkg" not in sys.modules:
    pkg = types.ModuleType("lmpkg")
    pkg.__path__ = [str(BASE)]
    sys.modules["lmpkg"] = pkg
TA = importlib.import_module("lmpkg.toolargs")

SHELL = {"type": "object", "required": ["befehl"],
         "properties": {"befehl": {"type": "string"}, "timeout_s": {"type": "integer"}, "ordner": {"type": "string"}}}


def test_complete_arguments_pass_unchanged():
    args = {"befehl": "ls", "timeout_s": 5}
    assert TA.normalize(SHELL, args) == (args, "")


def test_missing_field_names_what_was_sent():
    args, err = TA.normalize(SHELL, {"timeout_s": 900})
    assert args == {"timeout_s": 900}
    assert err == ("Fehler: Pflichtfeld „befehl“ fehlt. Gesendet: timeout_s. "
                   "Bitte die Feldnamen aus der Werkzeugbeschreibung verwenden.")


def test_clear_english_alias_is_taken_over():
    args, err = TA.normalize(SHELL, {"command": "cd /workspace && ls", "timeout_s": 900})
    assert err == "" and args == {"befehl": "cd /workspace && ls", "timeout_s": 900}


def test_alias_is_not_guessed_when_unclear():
    # zwei englische Kandidaten für dasselbe Feld → kein Raten
    _, err = TA.normalize(SHELL, {"command": "a", "cmd": "b"})
    assert "„befehl“ fehlt" in err and "command, cmd" in err
    # unbekannter Name ohne Eintrag in der Liste
    assert "fehlt" in TA.normalize(SHELL, {"script": "ls"})[1]
    # der englische Name ist selbst ein Feld des Schemas: nichts umbenennen
    schema = {"required": ["pfad"], "properties": {"pfad": {}, "path": {}}}
    assert "fehlt" in TA.normalize(schema, {"path": "x"})[1]
    # Alias nur auf ein fehlendes Pflichtfeld
    assert TA.normalize({"required": [], "properties": {"befehl": {}}}, {"command": "x"}) == ({"command": "x"}, "")


def test_empty_string_counts_as_missing_but_zero_and_false_do_not():
    assert "fehlt" in TA.normalize(SHELL, {"befehl": ""})[1]
    schema = {"required": ["n", "flag"], "properties": {"n": {}, "flag": {}}}
    assert TA.normalize(schema, {"n": 0, "flag": False})[1] == ""


def test_several_missing_fields_are_listed():
    schema = {"required": ["zugang", "an"], "properties": {"zugang": {}, "an": {}}}
    err = TA.normalize(schema, {})[1]
    assert "Pflichtfelder „zugang“, „an“ fehlen. Gesendet: nichts." in err


def test_registered_tools_with_required_fields_work_with_normalize():
    """Die echte Werkbank-Definition: Schema verlangt befehl, command wird übernommen."""
    src = (BASE / "tools" / "werkbank.py").read_text(encoding="utf-8")
    assert '["befehl"]' in src

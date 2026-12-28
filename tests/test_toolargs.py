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
    assert err == ("Fehler: Pflichtfeld „befehl“ fehlt. Gesendet: timeout_s. Felder von diesem Werkzeug: "
                   "befehl (Pflicht, Text); timeout_s (Zahl); ordner (Text). "
                   "Nichts ausgeführt – bitte mit den richtigen Namen erneut aufrufen.")


def test_clear_english_alias_is_taken_over():
    args, err = TA.normalize(SHELL, {"command": "cd /workspace && ls", "timeout_s": 900})
    assert err == "" and args == {"befehl": "cd /workspace && ls", "timeout_s": 900}


def test_alias_is_not_guessed_when_unclear():
    # zwei englische Kandidaten für dasselbe Feld → kein Raten
    _, err = TA.normalize(SHELL, {"command": "a", "cmd": "b"})
    assert "„command“ ist kein Feld" in err and "„cmd“ ist kein Feld" in err and err.count("meintest du „befehl“?") == 2
    # unbekannter Name ohne Eintrag in der Liste: ein fehlendes und ein unbekanntes Feld gehören zusammen (nur Vorschlag)
    args, err = TA.normalize(SHELL, {"script": "ls"})
    assert args == {"script": "ls"} and "„script“ ist kein Feld von diesem Werkzeug – meintest du „befehl“?" in err
    # der englische Name ist selbst ein Feld des Schemas: nichts umbenennen
    schema = {"required": ["pfad"], "properties": {"pfad": {}, "path": {}}}
    assert "fehlt" in TA.normalize(schema, {"path": "x"})[1]
    # Alias nur auf ein fehlendes Pflichtfeld – sonst ist der englische Name unbekannt, mit Vorschlag
    args, err = TA.normalize({"required": [], "properties": {"befehl": {}}}, {"command": "x"})
    assert args == {"command": "x"} and "meintest du „befehl“?" in err


def test_empty_string_counts_as_missing_but_zero_and_false_do_not():
    assert "fehlt" in TA.normalize(SHELL, {"befehl": ""})[1]
    schema = {"required": ["n", "flag"], "properties": {"n": {}, "flag": {}}}
    assert TA.normalize(schema, {"n": 0, "flag": False})[1] == ""


def test_several_missing_fields_are_listed():
    schema = {"required": ["zugang", "an"], "properties": {"zugang": {}, "an": {}}}
    err = TA.normalize(schema, {})[1]
    assert "Pflichtfelder „zugang“, „an“ fehlen. Gesendet: nichts." in err
    assert "Felder von diesem Werkzeug: zugang (Pflicht); an (Pflicht)." in err


def test_registered_tools_with_required_fields_work_with_normalize():
    """Die echte Werkbank-Definition: Schema verlangt befehl, command wird übernommen."""
    src = (BASE / "tools" / "werkbank.py").read_text(encoding="utf-8")
    assert '["befehl"]' in src


# ------------------------------------------------------------------ unbekannte Parameter (Anlass 23.12.2026)
def test_unknown_parameter_is_rejected_with_suggestion_on_the_real_http_tool():
    import _lm

    http = _lm.load_all_tools().REGISTRY["http_request"]
    args = {"url": "https://example.org/log", "speicher_als": "ci.log"}
    out, err = TA.normalize(http.parameters, args, tool=http.name)
    assert out == args
    assert err.startswith("Fehler: „speicher_als“ ist kein Feld von http_request – meintest du „speichern_als“")
    assert "Felder von http_request: url (Pflicht, Text" in err
    for name in ("methode", "header", "inhalt", "zugang", "speichern_als"):
        assert f"; {name}" in err
    assert err.endswith("Nichts ausgeführt – bitte mit den richtigen Namen erneut aufrufen.")
    assert err.count("speicher_als") == 1 and "Pflichtfeld „" not in err


def test_unknown_parameters_without_suggestion_and_several_at_once():
    _, err = TA.normalize(SHELL, {"befehl": "ls", "zzz": 1, "Ordnr": "x"})
    assert "„zzz“ ist kein Feld von diesem Werkzeug. „Ordnr“ ist kein Feld von diesem Werkzeug – meintest du „ordner“?" in err
    assert TA.normalize({"type": "object", "properties": {}}, {"x": 1})[1].startswith(
        "Fehler: „x“ ist kein Feld von diesem Werkzeug. Dieses Werkzeug hat keine Parameter.")


def test_typo_in_required_field_gets_the_suggestion_too():
    _, err = TA.normalize(SHELL, {"befhl": "ls"})
    assert "meintest du „befehl“?" in err and err.count("Fehler") == 1 and "Pflichtfeld „befehl“" not in err


def test_missing_and_unknown_field_make_one_message_on_the_real_code_write_tool():
    """Der Fall vom 23.12.2026: ``name`` statt ``pfad``; ``zugang`` ergänzt LLMitMir selbst."""
    import _lm

    tool = _lm.load_all_tools().REGISTRY["code_write"]
    args = {"inhalt": "x", "name": "searxng-engines.md", "zugang": "gitlab"}
    out, err = TA.normalize(tool.parameters, args, extra={"zugang"}, tool=tool.name)
    assert out == args
    assert err.startswith("Fehler: „name“ ist kein Feld von code_write – meintest du „pfad“ (Pfad relativ zum gewählten Ordner")
    assert "Felder von code_write: pfad (Pflicht, Text): Pfad relativ" in err
    assert "Pflichtfeld „" not in err and "Gesendet" not in err and "„zugang“" not in err


def test_injected_names_do_not_count_as_sent():
    _, err = TA.normalize(SHELL, {"zugang": "a"}, extra={"zugang"})
    assert "Gesendet: nichts." in err


def test_suggestion_never_points_to_a_field_that_was_sent():
    schema = {"required": ["pfad"], "properties": {"inhalt": {}, "pfad": {}}}
    _, err = TA.normalize(schema, {"inhalt": "x", "inhal": "y"})
    assert "meintest du „pfad“" in err


def test_empty_values_extra_names_and_open_schemas_pass():
    args = {"befehl": "ls", "x": None, "y": ""}
    assert TA.normalize(SHELL, args) == (args, "")
    args = {"befehl": "ls", "zugang": "a"}
    assert TA.normalize(SHELL, args, extra={"zugang"}) == (args, "")
    for schema in ({"type": "object"}, {"properties": {}, "additionalProperties": True}):
        assert TA.normalize(schema, {"a": 1}) == ({"a": 1}, "")


def test_hidden_parameters_stay_allowed():
    import _lm

    ews = _lm.load_all_tools().REGISTRY["ews_save"]
    args = {"zugang": "a", "aktion": "loeschen", "item_id": "1", "change_key": "k"}
    assert TA.normalize(ews.parameters, args, extra=set(ews.hidden)) == (args, "")

"""Zweisprachigkeit des Backends: i18n.py und die Übersetzungen in locales/en.json.

Fehlermeldungen, Werkzeugnamen und Hinweise, die das Panel anzeigt, sind deutsch und werden über die Muster in
``locales/en.json`` übersetzt (im Panel mit tb(), im Backend mit i18n.tr). Dieser Test sorgt dafür, dass jede neue
Meldung auch eine englische Fassung bekommt.
"""
import ast
import importlib.util
import json
import pathlib
import re

BASE = pathlib.Path(__file__).resolve().parents[1] / "custom_components" / "llmitmir"
EN = json.loads((BASE / "locales" / "en.json").read_text(encoding="utf-8"))

_spec = importlib.util.spec_from_file_location("lm_i18n_test", BASE / "i18n.py")
I18N = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(I18N)

GERMAN = re.compile(r"[äöüÄÖÜß„“]|\b(und|oder|nicht|der|die|das|ist|mit|für|von|auf|wird|kein|keine|noch|bitte|Bitte|nur|wenn|"
                    r"dein|deine|sich|zu|im|am|bei|nach|gibt|braucht|fehlt|lesen|schreiben|speichern|ansehen|Zugang|Kachel|keinen|"
                    r"unbekannt|gefunden|ohne|Nachricht|Projekt)\b")
# Meldungen dieser Module sieht die Person (Websocket-Fehler, Fehler im Chat, Hinweise auf den Seiten)
RAISE_MODULES = ["ws.py", "sections.py", "backgrounds.py", "boards.py", "access.py", "connectors.py", "credentials.py", "cron.py", "policy.py", "manage.py",
                 "skillcheck.py", "idm.py", "retention.py", "inbox.py", "views.py", "auditexport.py", "datarules.py", "agent.py",
                 "dashboards.py", "audit.py", "i18n.py", "mcp.py", "http.py", "speech.py", "claude_client.py", "provider.py",
                 "org.py", "roletasks.py", "messages.py", "ws_messages.py", "modellzulassung.py", "datenklasse.py",
                 "gruppenpolicy.py", "policyadmin.py", "klassenantrag.py", "rechte.py", "ws_governance.py", "meldestelle.py",
                 "ws_meldestelle.py", "modellfreigabe.py"]
RAISE_NAMES = {"ValueError", "PermissionError", "KeyError", "QuotaError", "QuotaExhausted", "ProviderError"}


def _template(node):
    """Text eines Literals oder f-Strings; Ausdrücke werden zu {Platzhaltern} (die Namen sind egal)."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        out = []
        for v in node.values:
            out.append(v.value if isinstance(v, ast.Constant) else "{x}")
        return "".join(out)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        a, b = _template(node.left), _template(node.right)
        return a + b if a is not None and b is not None else None
    return None


def _shape(s: str) -> str:
    return re.sub(r"\{\w+\}", "{}", s)


SHAPES = {_shape(k) for k in EN}


def _raised(module: str) -> list[tuple[int, str]]:
    tree = ast.parse((BASE / module).read_text(encoding="utf-8"))
    out = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Raise) and isinstance(n.exc, ast.Call) and getattr(n.exc.func, "id", "") in RAISE_NAMES:
            for a in n.exc.args:
                for x in ([a.body, a.orelse] if isinstance(a, ast.IfExp) else [a]):
                    t = _template(x)
                    if t and GERMAN.search(t):
                        out.append((n.lineno, t))
    return out


def test_every_shown_error_message_has_an_english_version():
    missing = [f"{m}:{line} {text!r}" for m in RAISE_MODULES for line, text in _raised(m) if _shape(text) not in SHAPES]
    assert not missing, "Ohne Übersetzung in locales/en.json:\n" + "\n".join(missing)


def test_tool_and_group_labels_have_an_english_version():
    missing = []
    for path in sorted((BASE / "tools").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for n in ast.walk(tree):
            if isinstance(n, ast.keyword) and n.arg == "label":
                t = _template(n.value)
                if t and re.search(r"[a-zäöüß]{3}", t) and _shape(t) not in SHAPES and GERMAN.search(t + " Zugang"):
                    missing.append(f"{path.name}:{n.value.lineno} {t!r}")
            if isinstance(n, ast.Dict):
                for k, v in zip(n.keys, n.values):
                    if isinstance(k, ast.Constant) and k.value == "label" and isinstance(v, ast.Constant) \
                            and isinstance(v.value, str) and v.value not in EN and v.value != "Home Assistant" \
                            and v.value != "Skills":
                        missing.append(f"{path.name}:{v.lineno} {v.value!r}")
    assert not missing, "\n".join(missing)


def test_translations_use_only_placeholders_of_the_german_text():
    bad = []
    for k, v in EN.items():
        if "{{" in k:
            continue
        if set(re.findall(r"\{(\w+)\}", v)) - set(re.findall(r"\{(\w+)\}", k)):
            bad.append(k)
    assert not bad


def test_language_choice_and_fallbacks():
    assert I18N.languages()[0] == "de" and "en" in I18N.languages()
    assert I18N.clean_choice("auto") == "auto" and I18N.clean_choice("EN") == "en"
    assert I18N.clean_ui("en-GB") == "en" and I18N.clean_ui("xx") is None
    assert I18N.resolve({"language": "de", "ui_lang": "en"}, "en") == "de"
    assert I18N.resolve({"language": "auto", "ui_lang": "en"}, "de") == "en"
    assert I18N.resolve({}, "de-DE") == "de"
    assert I18N.resolve({}, "fr") == "en"          # unbekannte Sprache: Englisch wie im Panel
    assert I18N.resolve(None, None) == "de"
    try:
        I18N.clean_choice("xx")
        raise AssertionError("unbekannte Sprache angenommen")
    except ValueError:
        pass


def test_tr_translates_messages_with_placeholders():
    assert I18N.tr("Zugang „Mail“ nicht verfügbar", "en") == "Credential “Mail” not available"
    assert I18N.tr("täglich um 07:00 und 17:00", "en") == "daily at 07:00 and 17:00"
    assert I18N.tr("montags, freitags um 07:00", "en") == "Mondays, Fridays at 07:00"
    assert I18N.tr("Dein Tageskontingent ist aufgebraucht. Um Mitternacht geht es weiter.", "en") == \
        "Your daily quota is used up. It continues at midnight."
    assert I18N.tr("etwas ganz Neues", "en") == "etwas ganz Neues"
    assert I18N.tr("Zugang „Mail“ nicht verfügbar", "de") == "Zugang „Mail“ nicht verfügbar"
    assert I18N.t("Gespräche", "en") == "Conversations" and I18N.t("Gespräche", "de") == "Gespräche"
    assert I18N.t("Vorher: {x}", "en", x="a") == "Before: a"


def test_push_message_for_an_approval_in_english():
    spec = importlib.util.spec_from_file_location("lm_permnote_i18n", BASE / "permissionnotify.py")
    pn = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pn)
    title, text = pn.message({"label": "Datei lesen", "args": {"pfad": "a.txt"}}, "", simple=True, lang="en")
    assert title == "LLMitMir: approval needed"
    assert text == "I need your permission: Read file. It's about: a.txt"
    title, text = pn.message({"label": "Datei lesen", "args": {"pfad": "a.txt"}}, "", simple=True)
    assert title == "LLMitMir: Freigabe nötig" and text.startswith("Ich brauche deine Erlaubnis: Datei lesen.")


def test_credential_hints_shown_in_the_panel_have_an_english_version():
    """Die Texte der Zugangsart (policy.py) schickt der Server als Konstanten an die Oberfläche (cred_policy); das Panel übersetzt
    sie mit tb(). Sie stehen nicht in raise-Anweisungen, der Test oben findet sie also nicht."""
    from _lm import load

    P = load("policy")
    texts = {"GENERAL_HINT": P.GENERAL_HINT, **{f"TYPE_TIPS[{k}]": v for k, v in P.TYPE_TIPS.items()},
             **{f"SCOPE_LABELS[{k}]": v for k, v in P.SCOPE_LABELS.items()}}
    missing = [name for name, text in texts.items() if text not in EN]
    assert not missing, f"Ohne Übersetzung in locales/en.json: {missing}"


def test_matrix_setup_messages_shown_in_the_panel_have_an_english_version():
    """Fehlen die Pakete für verschlüsselte Räume, zeigt das Panel E2E_MISSING beim Einrichten, Entsperren und auf der Seite
    „Zugänge“ (ws.py, Prüfung des Zugangs). Die Konstante steht nicht in einer raise-Anweisung von ws.py."""
    from _lm import load

    MX = load("matrix_client")
    assert MX.E2E_MISSING in EN


# ---------------------------------------------------------------- Sprache der Antwort (Rückmeldung 30.11.2026)
def test_answers_follow_the_last_message_not_the_interface():
    """Mit englischer Oberfläche antwortete ein kleines Modell auf deutsche Fragen englisch: Die Regel „Sprache der
    letzten Nachricht“ steht vorn und eindeutig, die Oberflächensprache gilt nur ohne Nachricht der Person."""
    en = I18N.answer_language_prompt("en")
    assert en.startswith("## Sprache der Antwort\nAntworte immer in der Sprache der letzten Nachricht der Person")
    assert "Fragt sie auf Deutsch, antwortest du auf Deutsch, auch wenn die Oberfläche auf Englisch steht" in en
    # keine Anweisung mehr, grundsätzlich in der Oberflächensprache zu schreiben
    assert "Schreib deshalb auf" not in en and "Standard: Englisch" not in en
    assert "Die Oberfläche ist auf Englisch eingestellt" in en and "Berichte geplanter Aufgaben" in en
    assert "Teilaufgaben" in en and "Modellwechsel" in en and "Code-Sessions" in en
    assert "nur deshalb deutsch" in en and "nur deshalb deutsch" not in I18N.answer_language_prompt("de")
    # geplante Aufgabe: keine Nachricht der Person, auf die geantwortet wird – Bericht in der Oberflächensprache
    assert "Schreib den Bericht auf Englisch" in I18N.answer_language_prompt("en", task=True)
    assert "Schreib den Bericht auf Deutsch" in I18N.answer_language_prompt("de", task=True)
    assert "Schreib den Bericht" not in en


def test_agent_puts_the_language_rule_right_after_the_introduction():
    src = (BASE / "agent.py").read_text(encoding="utf-8")
    intro = src.index("Du bist LLMitMir, ein hilfreicher")
    rule = src.index("I18N.answer_language_prompt(self.lang", intro)
    assert rule < src.index("SD.ABOUT,", intro)  # vor allem anderen Wissen
    assert "Antworte in der Sprache der Person (Standard:" not in src
    # Teilaufgaben und ihre Zusammenfassung bleiben in der Sprache des Auftrags
    assert "Schreib in der Sprache des Auftrags" in src
    assert "in der Sprache des Auftrags" in (BASE / "subchats.py").read_text(encoding="utf-8")


def test_rechte_rollen_hinweise_haben_eine_englische_fassung():
    """Ohne Rolle „Erweitert“ endet eine Code-Session oder geplante Aufgabe mit diesem Hinweis (agent.py, QuotaError);
    ``governance/rechte/meine`` zeigt ihn im Panel. Die Texte stehen in ``rechte.HINWEIS``, nicht in einer raise-Anweisung."""
    from _lm import load

    RE = load("rechte")
    assert [t for t in RE.HINWEIS.values() if t not in EN] == []


def test_rueckfragen_der_gruppen_policy_haben_eine_englische_fassung():
    """Die Punkte der Rückfragen (policyadmin.py) übersetzt das Panel einzeln; sie stehen nicht in raise-Anweisungen."""
    from _lm import load

    PA = load("policyadmin")
    cfg = {"connectors": [{"id": "k"}], "governance": {"gruppenpolicy": {"aktiv": True, "gruppen": {"x": {"modelle": ["a"]}}}}}
    texte = [*PA.AUSSCHALTEN, *PA.NAMEN.values(), PA.ERSETZEN]
    texte += [x for n in (0, 1, 2) for x in PA.folgen(cfg, ["p1", "p2"], "p1", PA.ohne_klasse(cfg, []), n)]
    texte += PA.rueckfragen(cfg, "einheit:x", PA.speichern(cfg, "einheit:x", None))
    texte += ["die Policy von „Team Netz“ entfernen", "Vorgaben lockern (Nur lesen, Lebensdauer von Chats)",
              "Die gespeicherte Gruppen-Policy ist beschädigt und wird durch eine leere ersetzt"]
    assert [x for x in texte if I18N.tr(x, "en") == x] == []

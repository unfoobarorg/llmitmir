"""Push-Nachricht, wenn eine Freigabe auf Antwort wartet (rein, unit-getestet).

Ein Lauf bleibt stehen, bis die Person eine Freigabe beantwortet – bis zu einer Stunde. Deshalb meldet
LLMitMir jede wartende Freigabe aufs Handy, auch wenn irgendwo ein Panel offen ist: Ein offenes Panel heißt
nicht, dass die Person gerade hinsieht (Tablet zu Hause, Handy unterwegs), und eine veraltete Verbindung
darf die Meldung nicht dauerhaft verschlucken. Abgeschaltet wird sie nur ausdrücklich in den Einstellungen.

Der Text nennt, was gefragt wird, und – bei einem Befehl – die ersten Zeilen davon, damit die Entscheidung
ohne Öffnen des Chats möglich ist. Fragt eine Teilaufgabe (Unterchat), heißt die Meldung „Teilaufgabe braucht dich“,
nennt Teilaufgabe und Hauptchat und führt in den Hauptchat, wo die Frage zentral beantwortet wird. Geheimnisse stehen nicht darin: die Argumente sind bereits geschwärzt.
"""
from __future__ import annotations

import re

try:
    from . import i18n as I18N
except ImportError:  # einzeln geladen wie in tests/test_pure.py: i18n.py liegt daneben
    import importlib.util as _ilu
    import os as _os

    _spec = _ilu.spec_from_file_location("lm_i18n", _os.path.join(_os.path.dirname(__file__), "i18n.py"))
    I18N = _ilu.module_from_spec(_spec)
    _spec.loader.exec_module(I18N)

MAX_PREVIEW = 160      # so viel der Eingabe steht in der Nachricht
MAX_LINES = 2          # bei einem Befehl: die ersten beiden Zeilen
TITLE = "LLMitMir: Freigabe nötig"
SUB_TITLE = "LLMitMir: Teilaufgabe braucht dich"

# Reihenfolge wie im Panel (chat.ts, stepRow): das aussagekräftigste Argument zuerst
ARGS = ("anfrage", "url", "pfad", "name", "entity_id", "filter", "typ")


def enabled(settings: dict) -> bool:
    """Standard: an. Nur ein ausdrückliches Nein schaltet die Meldung ab."""
    return (settings or {}).get("permission_push") is not False


def _one_line(text) -> str:
    return " ".join(str(text or "").split())


def preview(info: dict) -> str:
    """Die ersten Zeilen der Eingabe – bei einem Befehl der Befehl, sonst das wichtigste Argument."""
    args = info.get("args") or {}
    if not isinstance(args, dict):
        return ""
    cmd = args.get("befehl")
    if cmd:
        lines = [_one_line(x) for x in str(cmd).splitlines() if x.strip()]
        return " · ".join(lines[:MAX_LINES])[:MAX_PREVIEW]
    for key in ARGS:
        if args.get(key):
            return _one_line(args[key])[:MAX_PREVIEW]
    if args.get("domain") and args.get("service"):
        return f"{args['domain']}.{args['service']}"
    return ""


def message(info: dict, chat_title: str = "", simple: bool = False, lang: str | None = None) -> tuple[str, str]:
    """Titel und Text der Push-Nachricht in der Sprache der Person (i18n.py).

    Einfache Ansicht: ein Satz in Alltagssprache. Expertenansicht: Chat, Werkzeug und Eingabe.
    """
    def _(text: str, **kw) -> str:
        return I18N.t(text, lang, **kw)

    label = I18N.tr(_one_line(info.get("label") or info.get("group_label") or info.get("tool") or "eine Aktion"), lang)
    if info.get("cred"):
        label = _("Zugang ›{name}‹ verwenden ({label})", name=_one_line(info["cred"]), label=label)
    elif info.get("change"):
        label = _("Änderung: {label}", label=label)
    elif info.get("tool") == "more_steps":
        label = _("Mehr Modellaufrufe erlauben?")
    what = preview(info)
    title = _one_line(chat_title) or _(TITLE)
    if info.get("tool") == "datei_frage":  # keine Erlaubnis, sondern eine Frage (dateifrage.py); ohne Dateinamen
        return title[:100], f"{label}\n" + _("Antworten im Chat – ohne Antwort geht die Datei an kein externes Modell.")
    if info.get("root_chat_id"):
        # aus einer Teilaufgabe: Titel fest, der Text nennt Teilaufgabe und Hauptchat (Link führt in den Hauptchat)
        sub = _one_line(info.get("sub_title")) or _("Teilaufgabe")
        root = _one_line(info.get("root_title"))
        where = _("Teilaufgabe ›{sub}‹ im Chat ›{root}‹", sub=sub, root=root) if root else _("Teilaufgabe ›{sub}‹", sub=sub)
        if simple:
            text = _("{where}: Ich brauche deine Erlaubnis – {label}.", where=where, label=label)
            return _(SUB_TITLE), text + (" " + _("Es geht um: {what}", what=what) if what else "")
        text = f"{where}\n{label}" + (f"\n{what}" if what else "")
        return _(SUB_TITLE), text + "\n" + _("Antworten im Hauptchat – ohne Antwort macht die Teilaufgabe ohne die Aktion weiter.")
    if simple:
        text = _("Ich brauche deine Erlaubnis: {label}.", label=label)
        if what:
            text += " " + _("Es geht um: {what}", what=what)
        return title[:100], text
    text = f"{label}"
    if what:
        text += f"\n{what}"
    text += "\n" + _("Antworten im Chat – ohne Antwort läuft die Frage ab.")
    return title[:100], text


def should_notify(settings: dict, info: dict | None = None) -> bool:
    """Ob diese Freigabe eine Push-Nachricht bekommt.

    Immer, wenn eine Freigabe auf Antwort wartet – ein verbundenes Panel unterdrueckt die Meldung nicht mehr.
    Nur ein ausdrueckliches ``permission_push: false`` schaltet sie ab.
    """
    if not enabled(settings):
        return False
    return bool(info)


def tag(chat_id: str) -> str:
    """Kennung der Nachricht: eine neue Freigabe im selben Chat ersetzt die alte Meldung."""
    return "llmitmir-permission-" + re.sub(r"[^A-Za-z0-9_-]+", "", str(chat_id or ""))[:40]

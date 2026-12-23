"""Parameter eines Werkzeugaufrufs prüfen – bevor das Werkzeug läuft.

Anlass (16.12.2026): Das Modell rief die Werkbank mit ``command`` statt ``befehl`` auf. Das Werkzeug las nur
``befehl``, fand nichts und meldete „leerer Befehl“ – ohne zu sagen, dass der Feldname falsch war. Das Modell
wich daraufhin auf eigene Wege aus. Hier wird das Schema (``required``) vor dem Aufruf geprüft:

- Fehlt ein Pflichtfeld, geht eine klare Meldung ans Modell: was fehlt, was gesendet wurde, was zu tun ist.
- Ein kleiner, fester Satz englischer Namen für deutsche Pflichtfelder (``command`` → ``befehl``) wird stillschweigend
  übernommen – aber nur, wenn das Ziel ein fehlendes Pflichtfeld ist, der englische Name im Schema selbst nicht
  vorkommt und das Ziel eindeutig ist (nur ein englischer Name dafür gesendet). Alles andere bleibt ein Fehler:
  geraten wird nicht.

Anlass (23.12.2026): Beim HTTP-Werkzeug stand ``speicher_als`` statt ``speichern_als``. Der unbekannte Name wurde still
ignoriert, und ein 2,2 MB großes CI-Log landete zweimal ganz im Kontext. Deshalb:

- Ein Parameter, den das Schema nicht kennt, wird abgelehnt – mit den gültigen Namen und, wenn es passt, „meintest du …?“.
  Leere Werte (``null``, ``""``) schaden nicht und bleiben ohne Meldung.
- Nicht geprüft wird, wo das Schema keine Liste der Felder hat (``properties`` fehlt) oder weitere ausdrücklich erlaubt.

Ohne Home Assistant testbar.
"""
from __future__ import annotations

import difflib

# englischer Name → deutsches Pflichtfeld. Nur Namen, die in diesen Werkzeugen sonst nirgends vorkommen.
ALIASES: dict[str, str] = {
    "command": "befehl", "cmd": "befehl",
    "path": "pfad", "file_path": "pfad", "filepath": "pfad",
    "source": "quelle",
    "question": "frage",
}


def _missing(schema: dict, args: dict) -> list[str]:
    return [k for k in (schema.get("required") or []) if args.get(k) in (None, "")]


def _unknown(schema: dict, args: dict, extra) -> list[str]:
    if "properties" not in schema or schema.get("additionalProperties") not in (None, False):
        return []
    props = schema["properties"] or {}
    return [k for k in args if k not in props and k not in extra and args[k] not in (None, "")]


def _guess(key: str, props: dict) -> str:
    """Der wahrscheinlich gemeinte Name – nur als Vorschlag in der Meldung, nie übernommen."""
    if ALIASES.get(key) in props:
        return ALIASES[key]
    hit = difflib.get_close_matches(key.lower(), list(props), n=1, cutoff=0.6)
    return hit[0] if hit else ""


def _unknown_text(unknown: list[str], props: dict) -> str:
    parts = []
    for k in unknown:
        g = _guess(k, props)
        parts.append(f"„{k[:60]}“" + (f" (meintest du „{g}“?)" if g else ""))
    word = "Unbekannter Parameter" if len(unknown) == 1 else "Unbekannte Parameter"
    valid = f"Gültige Parameter: {', '.join(props)}." if props else "Dieses Werkzeug hat keine Parameter."
    return f"{word} {', '.join(parts)}. {valid}"


def normalize(schema: dict, args: dict, extra=()) -> tuple[dict, str]:
    """(Argumente, Fehlertext). Fehlertext leer = alles in Ordnung. Die Argumente sind ggf. um Aliase ergänzt.

    ``extra``: Namen, die außerhalb des Schemas erlaubt sind (von LLMitMir selbst ergänzt oder ``Tool.hidden``)."""
    schema = schema or {}
    missing = _missing(schema, args)
    props = schema.get("properties") or {}
    fixed = dict(args)
    for target in missing:
        sent = [k for k in args if ALIASES.get(k) == target and k not in props and args.get(k) not in (None, "")]
        if len(sent) == 1:
            fixed[target] = fixed.pop(sent[0])
    missing = _missing(schema, fixed)
    unknown = _unknown(schema, fixed, extra)
    if not missing:
        if not unknown:
            return fixed, ""
        return args, (f"Fehler: {_unknown_text(unknown, props)} Nichts ausgeführt – bitte mit den richtigen Namen "
                      "erneut aufrufen.")
    names = ", ".join(f"„{k}“" for k in missing)
    word = "Pflichtfeld" if len(missing) == 1 else "Pflichtfelder"
    verb = "fehlt" if len(missing) == 1 else "fehlen"
    sent = ", ".join(args) or "nichts"
    hint = " " + _unknown_text(unknown, props) if unknown else ""
    return args, (f"Fehler: {word} {names} {verb}. Gesendet: {sent}. "
                  f"Bitte die Feldnamen aus der Werkzeugbeschreibung verwenden.{hint}")

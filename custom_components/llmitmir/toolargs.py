"""Pflichtfelder eines Werkzeugaufrufs prüfen – bevor das Werkzeug läuft.

Anlass (16.12.2026): Das Modell rief die Werkbank mit ``command`` statt ``befehl`` auf. Das Werkzeug las nur
``befehl``, fand nichts und meldete „leerer Befehl“ – ohne zu sagen, dass der Feldname falsch war. Das Modell
wich daraufhin auf eigene Wege aus. Hier wird das Schema (``required``) vor dem Aufruf geprüft:

- Fehlt ein Pflichtfeld, geht eine klare Meldung ans Modell: was fehlt, was gesendet wurde, was zu tun ist.
- Ein kleiner, fester Satz englischer Namen für deutsche Pflichtfelder (``command`` → ``befehl``) wird stillschweigend
  übernommen – aber nur, wenn das Ziel ein fehlendes Pflichtfeld ist, der englische Name im Schema selbst nicht
  vorkommt und das Ziel eindeutig ist (nur ein englischer Name dafür gesendet). Alles andere bleibt ein Fehler:
  geraten wird nicht.

Ohne Home Assistant testbar.
"""
from __future__ import annotations

# englischer Name → deutsches Pflichtfeld. Nur Namen, die in diesen Werkzeugen sonst nirgends vorkommen.
ALIASES: dict[str, str] = {
    "command": "befehl", "cmd": "befehl",
    "path": "pfad", "file_path": "pfad", "filepath": "pfad",
    "source": "quelle",
    "question": "frage",
}


def _missing(schema: dict, args: dict) -> list[str]:
    return [k for k in (schema.get("required") or []) if args.get(k) in (None, "")]


def normalize(schema: dict, args: dict) -> tuple[dict, str]:
    """(Argumente, Fehlertext). Fehlertext leer = alles da. Die Argumente sind ggf. um Aliase ergänzt."""
    schema = schema or {}
    missing = _missing(schema, args)
    if not missing:
        return args, ""
    props = schema.get("properties") or {}
    fixed = dict(args)
    for target in missing:
        sent = [k for k in args if ALIASES.get(k) == target and k not in props and args.get(k) not in (None, "")]
        if len(sent) == 1:
            fixed[target] = fixed.pop(sent[0])
    missing = _missing(schema, fixed)
    if not missing:
        return fixed, ""
    names = ", ".join(f"„{k}“" for k in missing)
    word = "Pflichtfeld" if len(missing) == 1 else "Pflichtfelder"
    verb = "fehlt" if len(missing) == 1 else "fehlen"
    sent = ", ".join(args) or "nichts"
    return args, (f"Fehler: {word} {names} {verb}. Gesendet: {sent}. "
                  "Bitte die Feldnamen aus der Werkzeugbeschreibung verwenden.")

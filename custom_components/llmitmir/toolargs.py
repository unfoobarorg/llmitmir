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

- Ein Parameter, den das Schema nicht kennt, wird abgelehnt – mit den gültigen Feldern (Typ, Kurzbeschreibung, Pflicht)
  und, wenn es passt, „meintest du …?“. Leere Werte (``null``, ``""``) schaden nicht und bleiben ohne Meldung.
- Nicht geprüft wird, wo das Schema keine Liste der Felder hat (``properties`` fehlt) oder weitere ausdrücklich erlaubt.

Anlass (23.12.2026): ``code_write`` mit ``name`` statt ``pfad`` meldete nur „Pflichtfeld „pfad“ fehlt“. Unbekanntes und
fehlendes Feld stehen jetzt in **einer** Meldung, mit Zuordnung: nach Ähnlichkeit, sonst wenn genau ein Pflichtfeld fehlt
und genau ein unbekanntes Feld da ist. Die Zuordnung ist nur ein Vorschlag, übernommen wird sie nie.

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

_TYPES = {"string": "Text", "integer": "Zahl", "number": "Zahl", "boolean": "ja/nein", "array": "Liste", "object": "Objekt"}


def _missing(schema: dict, args: dict) -> list[str]:
    return [k for k in (schema.get("required") or []) if args.get(k) in (None, "")]


def _unknown(schema: dict, args: dict, extra) -> list[str]:
    if "properties" not in schema or schema.get("additionalProperties") not in (None, False):
        return []
    props = schema["properties"] or {}
    return [k for k in args if k not in props and k not in extra and args[k] not in (None, "")]


def _guess(key: str, props: dict, sent: dict) -> str:
    """Der nach Schreibweise gemeinte, noch nicht gesendete Name – nur als Vorschlag, nie übernommen."""
    free = [p for p in props if sent.get(p) in (None, "")]
    if ALIASES.get(key) in free:
        return ALIASES[key]
    hit = difflib.get_close_matches(key.lower(), free, n=1, cutoff=0.6)
    return hit[0] if hit else ""


def _short(spec: dict) -> str:
    text = " ".join(str((spec or {}).get("description") or "").split())
    return text if len(text) <= 90 else text[:89].rstrip() + "…"


def _type(spec: dict) -> str:
    spec = spec or {}
    if spec.get("enum"):
        return "eines von " + "|".join(str(v) for v in spec["enum"])
    kind = spec.get("type")
    return _TYPES.get(kind, "") if isinstance(kind, str) else ""


def _fields(schema: dict, tool: str) -> str:
    """Alle gültigen Felder, Pflichtfelder zuerst und markiert, je mit Typ und Kurzbeschreibung aus dem Schema."""
    props = schema.get("properties") or {}
    if not props:
        return "Dieses Werkzeug hat keine Parameter."
    required = schema.get("required") or []
    parts = []
    for name in sorted(props, key=lambda p: p not in required):
        info = ", ".join(x for x in ("Pflicht" if name in required else "", _type(props[name])) if x)
        text = _short(props[name])
        parts.append(name + (f" ({info})" if info else "") + (f": {text}" if text else ""))
    return f"Felder von {tool}: " + "; ".join(parts).rstrip(".") + "."


def normalize(schema: dict, args: dict, extra=(), tool: str = "") -> tuple[dict, str]:
    """(Argumente, Fehlertext). Fehlertext leer = alles in Ordnung. Die Argumente sind ggf. um Aliase ergänzt.

    ``extra``: Namen, die außerhalb des Schemas erlaubt sind (von LLMitMir selbst ergänzt oder ``Tool.hidden``);
    sie zählen in der Meldung nicht als gesendet. ``tool``: Name des Werkzeugs für die Meldung."""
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
    if not missing and not unknown:
        return fixed, ""

    tool = tool or "diesem Werkzeug"
    out, suggested = [], set()
    for key in unknown:
        guess = _guess(key, props, fixed)
        if not guess and len(missing) == 1 and len(unknown) == 1:
            guess = missing[0]
        text = f"„{key[:60]}“ ist kein Feld von {tool}"
        if guess:
            suggested.add(guess)
            hint = _short(props.get(guess))
            text += f" – meintest du „{guess}“" + (f" ({hint.rstrip('.')})" if hint else "") + "?"
        else:
            text += "."
        out.append(text)
    rest = [k for k in missing if k not in suggested]
    if rest:
        names = ", ".join(f"„{k}“" for k in rest)
        out.append(f"Pflichtfeld {names} fehlt." if len(rest) == 1 else f"Pflichtfelder {names} fehlen.")
    if not unknown:
        out.append(f"Gesendet: {', '.join(k for k in args if k not in extra) or 'nichts'}.")
    out.append(_fields(schema, tool) if "properties" in schema
               else "Bitte die Feldnamen aus der Werkzeugbeschreibung verwenden.")
    out.append("Nichts ausgeführt – bitte mit den richtigen Namen erneut aufrufen.")
    return args, "Fehler: " + " ".join(out)

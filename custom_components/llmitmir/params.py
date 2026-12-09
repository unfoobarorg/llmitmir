"""Parameter, die ein Modell ablehnt: aus der Fehlermeldung lernen, weglassen und je Modell merken.

LLMitMir schickt dem Hauptanbieter einige Feinheiten mit, etwa ``temperature``. Nicht jedes Modell nimmt sie an:
GPT-Modelle mit Denkphase antworten auf ``temperature`` mit HTTP 400 („Unsupported value“), manche Server kennen
``max_tokens`` nicht mehr und wollen ``max_completion_tokens``. Vorher scheiterte daran jede Anfrage an so ein
Modell. Jetzt liest LLMitMir aus der Fehlermeldung, welcher Parameter gemeint ist, fragt ohne ihn noch einmal und
lässt ihn für dieses Modell eine Zeit lang weg – wie ``ctxlimit.py`` die Kontextgrenze lernt.

Weggelassen werden nur Parameter, ohne die die Anfrage dasselbe bedeutet (``DROPPABLE``). ``messages``, ``tools``
oder ``model`` fasst LLMitMir nie an. Ohne Home Assistant (getestet).
"""
from __future__ import annotations

import json
import re
from typing import Any

LEARN_DAYS = 30   # so lange bleibt ein Parameter für ein Modell weg; danach wird er wieder versucht
MAX_DROPS = 4     # so viele Parameter lässt eine einzelne Anfrage höchstens nacheinander weg

# Parameter, die LLMitMir ohne Bedeutungsverlust weglassen darf
DROPPABLE = ("temperature", "top_p", "presence_penalty", "frequency_penalty", "seed", "parallel_tool_calls",
             "tool_choice", "stream_options", "max_tokens", "max_completion_tokens", "reasoning_effort")
# … und solche, die unter neuem Namen weiterleben (OpenAI: „Use 'max_completion_tokens' instead“)
RENAME = {"max_tokens": "max_completion_tokens"}

_NEG = (r"(?:unsupported|not supported|isn't supported|is not supported|are not supported|does not support|"
        r"doesn't support|don't support|do not support|not permitted|not allowed|unknown|unrecognized|"
        r"unrecognised|not recognized|extra inputs?|extra fields?|invalid (?:parameter|argument|field))")


def _json_param(text: str) -> str:
    """``"param": "temperature"`` aus einer OpenAI-Fehlermeldung (auch hinter „HTTP 400: “)."""
    start = text.find("{")
    if start < 0:
        return ""
    try:
        data = json.loads(text[start:])
    except ValueError:
        m = re.search(r'"param"\s*:\s*"([a-z_]+)"', text)
        return m.group(1) if m else ""
    err = data.get("error") if isinstance(data, dict) else None
    err = err if isinstance(err, dict) else data if isinstance(data, dict) else {}
    p = err.get("param")
    return p if isinstance(p, str) else ""


def parse(text: Any, body: dict) -> str | None:
    """Welchen Parameter aus ``body`` lehnt der Server laut Fehlermeldung ab? None, wenn keiner erkennbar ist."""
    t = str(text or "")
    if not t:
        return None
    sent = [p for p in DROPPABLE if p in body]
    if not sent:
        return None
    p = _json_param(t)
    if p in sent and re.search(_NEG + r"|unsupported_(?:value|parameter)", t, re.I):
        return p
    for p in sent:
        name = r"(?<![a-z_])['\"`]?" + re.escape(p) + r"['\"`]?(?![a-z_])"
        if (re.search(_NEG + r"[^.\n]{0,80}?" + name, t, re.I)
                or re.search(name + r"[^.\n]{0,60}?" + _NEG, t, re.I)):
            return p
    return None


def learned(store: Any, model: str, now: float) -> set[str]:
    """Parameter, die für dieses Modell gerade weggelassen werden."""
    entry = (store or {}).get(model) if isinstance(store, dict) else None
    if not isinstance(entry, dict):
        return set()
    out = set()
    for p, at in entry.items():
        try:
            if p in DROPPABLE and now - float(at) < LEARN_DAYS * 86400:
                out.add(p)
        except (TypeError, ValueError):
            continue
    return out


def learn(store: dict, model: str, param: str, now: float) -> bool:
    """Merken, dass ``model`` den Parameter ablehnt. True, wenn gespeichert werden sollte."""
    if not model or param not in DROPPABLE:
        return False
    entry = store.get(model)
    if not isinstance(entry, dict):
        entry = store[model] = {}
    entry[param] = now
    return True


def apply(body: dict, drop: set[str]) -> dict:
    """``body`` ohne die abgelehnten Parameter. Ein umbenennbarer Parameter zieht unter neuem Namen um, solange der
    neue Name nicht selbst abgelehnt ist."""
    if not drop or not any(p in body for p in drop):
        return body
    out = dict(body)
    for p in drop:
        if p not in out:
            continue
        val = out.pop(p)
        new = RENAME.get(p)
        if new and new not in drop and new not in out:
            out[new] = val
    return out


def view(store: Any, now: float) -> dict[str, list[str]]:
    """Nur die noch gültigen Einträge, je Modell sortiert (Admin-Ansicht, Diagnose)."""
    return {m: sorted(ps) for m in (store or {}) if (ps := learned(store, m, now))}

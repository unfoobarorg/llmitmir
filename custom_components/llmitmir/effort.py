"""Effort (Denkaufwand) je Modell und je Chat – ohne Home Assistant testbar.

Effort gibt es nur dort, wo er wirkt:

* **Claude** über Anthropic oder Microsoft Foundry ab Claude 4.6 (``output_config.effort``). Claude Haiku 4.5 kennt
  ihn nicht (``claude_client.LEGACY``).
* **Denkende OpenAI-Modelle beim Hauptanbieter** (OpenAI-kompatibel, ``reasoning_effort``): GPT-OSS, GPT-5 und
  o1/o3/o4 – SAIA leitet GPT-5 und o3 an OpenAI weiter, das den Parameter dokumentiert. Die GWDG dokumentiert ihn für
  SAIA selbst nicht; im Test (30.11.2026, GPT-5 nano über SAIA) nahm SAIA ihn an und er wirkte: dieselbe Frage brauchte
  bei „low“ 394, bei „high“ 1482 Antwort-Tokens. Lehnt der Server ihn ab, lernt ``params.py`` das je Modell, und der Eintrag verschwindet
  (``dropped``). GPT-4o und GPT-4.1 denken nicht und bekommen keinen Effort.
* Andere Modelle (Qwen3, Llama, Mistral …) kennen nur „Denken an/aus“ – das ist „Schnell antworten“, kein Effort.

Welcher Wert gilt: der des Chats (Modellmenü), sonst der Standard des Admins für das Modell (Modell-Popup), sonst der
bisher feste Wert je Art bei Claude (Chat mittel, Cowork und Aufgabe hoch). Für GPT-OSS ohne Wahl wird nichts
geschickt – der Server nimmt dann seinen eigenen Standard.
"""
from __future__ import annotations

import re
from typing import Any

LEVELS = ("low", "medium", "high")
PARAM = "reasoning_effort"   # Name beim Hauptanbieter (OpenAI-kompatibel)
# GPT-OSS, GPT-5 (auch gpt5.1, gpt-5-mini …) und o1/o3/o4 (auch -mini); nicht gpt4o/gpt41
_REASONING = re.compile(r"gpt[-_]?oss|gpt[-_]?5|(?:^|[-_/])o[134](?:[-_.]|$)", re.I)


def clean(v: Any) -> str:
    """Gültige Stufe oder "" (= Standard)."""
    v = str(v or "").strip().lower()
    return v if v in LEVELS else ""


def levels(model_id: str, *, claude: bool, legacy: bool = False, dropped=frozenset()) -> list[str]:
    """Stufen, die ``model_id`` annimmt (leer = kein Effort). ``claude``: kostenpflichtiges Claude-Modell;
    ``legacy``: Claude ohne Effort; ``dropped``: Parameter, die der Hauptanbieter für dieses Modell abgelehnt hat."""
    if claude:
        return [] if legacy else list(LEVELS)
    if _REASONING.search(str(model_id or "")) and PARAM not in (dropped or ()):
        return list(LEVELS)
    return []


def pick(chat: Any, admin: Any, fallback: str, allowed: list[str]) -> str:
    """Stufe für einen Lauf: Chat, sonst Admin-Standard des Modells, sonst ``fallback`` – nur, was das Modell kann."""
    for v in (clean(chat), clean(admin), clean(fallback)):
        if v and v in allowed:
            return v
    return ""


def clean_defaults(v: Any) -> dict[str, str]:
    """Admin → Modelle: Standard je Modell (Modell-Popup). Leere Werte fallen weg."""
    out: dict[str, str] = {}
    for k, lv in (v or {}).items() if isinstance(v, dict) else ():
        lv = clean(lv)
        if k and lv and len(out) < 500:
            out[str(k)[:200]] = lv
    return out

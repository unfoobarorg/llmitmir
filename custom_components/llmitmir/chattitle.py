"""Chat-Titel aus dem Inhalt des Gesprächs (ohne Home Assistant, testbar).

Beim ersten Absenden bekommt ein Chat sofort einen vorläufigen Titel aus dem Anfang der Nachricht
(``provisional``), damit die Seitenleiste nicht leer ist. Ist die erste Antwort fertig, schreibt ein
sparsames Modell einen kurzen Titel, der das Thema benennt (``request`` → ``clean``). Hat sich das
Gespräch weiterentwickelt (``REFRESH_AT`` Nachrichten der Person), wird der Titel einmal nachgeschärft.

Nur automatische Titel werden ersetzt: Benennt die Person einen Chat um oder bekommt er einen festen
Titel (Aufgaben, Einrichtungen, Teilaufgaben), bleibt der Titel stehen (``is_auto``).
"""
from __future__ import annotations

import re
from typing import Any

FALLBACK = "Neuer Chat"
# Nach so vielen Nachrichten der Person wird ein Titel (neu) geschrieben: nach der ersten Antwort und
# einmal, wenn das Gespräch Fahrt aufgenommen hat.
REFRESH_AT = (1, 4)
MAX_CHARS = 50
MAX_WORDS = 8
# Wie viel vom Verlauf das Titelmodell sieht (Zeichen): genug fürs Thema, billig genug für jeden Chat.
_USER_CLIP = 700
_ASSISTANT_CLIP = 500
_TOTAL_CLIP = 5000

_LEAD = re.compile(r"^(bitte|kannst du( mir)?|könntest du( mir)?|hey|hallo|hi|moin|servus|guten (morgen|tag|abend))[\s,!.:]+",
                   re.I)
# Floskeln, mit denen Modelle gern anfangen, obwohl sie nichts über das Thema sagen
_FILLER = re.compile(r"^(titel|title|chat-?titel|überschrift|thema|topic)\s*[:：\-–]\s*|"
                     r"^(frage|fragen|hilfe|unterstützung|chat|gespräch|diskussion|anfrage|question|help|"
                     r"conversation|discussion)\s+(zu[mr]?|bei|über|mit|nach|about|on|with|regarding|for)\s+",
                     re.I)
_QUOTES = "\"'„“”‚‘’«»‹›`"


def _text(content: Any) -> str:
    """Text einer Nachricht – auch, wenn der Inhalt als Liste von Teilen (Text, Bild) vorliegt."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(str(p.get("text") or "") for p in content if isinstance(p, dict) and p.get("type") == "text")
    return ""


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _clip(text: str, n: int) -> str:
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def provisional(text: str) -> str:
    """Vorläufiger Titel aus dem Anfang der ersten Nachricht, bis das Modell einen besseren schreibt."""
    t = _squash(re.sub(r"[#*_`>]+", "", str(text or "")))
    t = _LEAD.sub("", t)
    return (t[:57] + "…") if len(t) > 58 else (t or FALLBACK)


def _user_turns(chat: dict) -> list[dict]:
    return [m for m in chat.get("messages") or [] if m.get("role") == "user" and _text(m.get("content")).strip()]


def is_auto(chat: dict) -> bool:
    """Darf LLMitMir den Titel dieses Chats selbst (neu) schreiben?

    Neue Chats tragen ``title_auto``. Ältere Chats ohne diese Angabe gelten als automatisch benannt, solange ihr
    Titel noch der alte Anfang der ersten Nachricht ist – so bekommen auch sie beim nächsten Lauf einen guten Titel.
    """
    if chat.get("parent_id") or chat.get("task_id"):
        return False
    if "title_auto" in chat:
        return bool(chat["title_auto"])
    title = chat.get("title") or ""
    users = _user_turns(chat)
    if not title or title == FALLBACK:
        return True
    return bool(users) and title == provisional(_text(users[0].get("content")))


def stage(chat: dict) -> int:
    """Wie viele Stufen aus ``REFRESH_AT`` das Gespräch erreicht hat (0 = noch keine Nachricht der Person)."""
    turns = len(_user_turns(chat))
    return sum(1 for n in REFRESH_AT if turns >= n)


def wanted(chat: dict, finished: str) -> bool:
    """Soll nach diesem Lauf ein Titel geschrieben werden?"""
    if finished != "done" or not is_auto(chat):
        return False
    if not any(m.get("role") == "assistant" and _text(m.get("content")).strip() for m in chat.get("messages") or []):
        return False  # nur Werkzeugaufrufe oder Fehler: noch nichts, woraus sich ein Thema ablesen ließe
    return stage(chat) > int(chat.get("title_gen") or 0)


def _transcript(chat: dict) -> str:
    """Kurzfassung des Verlaufs: der Anfang (worum es ging) und das Ende (wo das Gespräch steht)."""
    lines: list[str] = []
    for m in chat.get("messages") or []:
        role = m.get("role")
        text = _squash(_text(m.get("content")))
        if role not in ("user", "assistant") or not text or m.get("error"):
            continue
        text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
        if not text:
            continue
        lines.append(("Person: " + _clip(text, _USER_CLIP)) if role == "user" else ("Assistent: " + _clip(text, _ASSISTANT_CLIP)))
    if sum(len(x) for x in lines) <= _TOTAL_CLIP:
        return "\n".join(lines)
    head, tail, size = lines[:2], [], sum(len(x) for x in lines[:2])
    for line in reversed(lines[2:]):
        if size + len(line) > _TOTAL_CLIP:
            break
        tail.insert(0, line)
        size += len(line)
    return "\n".join(head + ["[…]"] + tail)


# Die Sprachvorgabe zusätzlich in der Zielsprache (Schlüssel: Name wie in i18n.PROMPT_NAMES)
TARGET_LINE = {"Englisch": "Write the title in English. If the conversation is in German or another language, "
                           "translate the title into English (e.g. „Brandenburger Tor Baujahr“ → "
                           "„Brandenburg Gate construction date“).\n"}
TARGET_ASK = {"Englisch": "Title in English:"}


def request(chat: dict, lang_name: str | None = None) -> list[dict]:
    """Bitte an ein sparsames Modell, einen kurzen, aussagekräftigen Titel für den Chat zu schreiben.

    ``lang_name`` ist die Sprache der Oberfläche (i18n.PROMPT_NAMES): Titel stehen in der Seitenleiste und folgen ihr,
    auch wenn das Gespräch eine andere Sprache hat. Ohne Angabe die Sprache des Gesprächs.
    """
    # Vorn und am Ende genannt, für andere Sprachen auch in der Zielsprache selbst: Kleine Modelle (DeepSeek V4.1
    # Flash) folgten sonst dem deutschen Gespräch und den deutschen Beispielen
    where = f"auf {lang_name}" if lang_name else "in der Sprache des Gesprächs"
    first = (f"Schreib den Titel auf {lang_name} – das ist die Sprache der Oberfläche. Ist das Gespräch in einer "
             "anderen Sprache, übersetze den Titel.\n" + TARGET_LINE.get(lang_name, "")) if lang_name else ""
    ask = TARGET_ASK.get(lang_name or "", f"Titel auf {lang_name}:" if lang_name else "Titel:")
    return [{"role": "system", "content": first + (
        "Du benennst Chats für eine Seitenleiste. Lies den Verlauf und schreib einen Titel, an dem man später sofort "
        "erkennt, worum es ging: das konkrete Thema oder Ergebnis, nicht die Form der Frage.\n"
        f"Regeln: 2 bis 5 Wörter, höchstens {MAX_CHARS} Zeichen, {where}. Substantivisch wie eine "
        "Überschrift (z. B. „Heizungsautomation Wohnzimmer“, „Kündigung Fitnessstudio“, „Python: CSV nach Excel“, "
        "„Urlaubsplanung Südtirol Juli“). Eigennamen, Geräte, Orte und Fachbegriffe aus dem Gespräch übernehmen. "
        "Keine Floskeln wie „Frage zu“, „Hilfe bei“, „Gespräch über“, keine Anführungszeichen, kein Punkt am Ende, "
        "keine Emojis. Antworte nur mit dem Titel.")},
        {"role": "user", "content": f"Verlauf:\n{_transcript(chat)}\n\n{ask}"}]


def clean(answer: Any) -> str:
    """Titel aus der Antwort des Modells – leer, wenn sie nicht nach einem Titel aussieht (dann bleibt der alte)."""
    t = re.sub(r"<think>.*?</think>", "", str(answer or ""), flags=re.S)
    line = next((x for x in (s.strip() for s in t.splitlines()) if x), "")
    line = re.sub(r"[#*_`]+", "", line)
    line = _squash(line)
    for _ in range(3):  # „Titel: „…““ – Präfix und Anführungszeichen können verschachtelt sein
        before = line
        line = _FILLER.sub("", line).strip().rstrip(" .:;,!-–—").strip(_QUOTES).strip()
        if line == before:
            break
    if not line or len(line.split()) > MAX_WORDS:
        return ""
    if len(line) > MAX_CHARS:
        cut = line[: MAX_CHARS - 1]
        line = (cut.rsplit(" ", 1)[0] if " " in cut else cut).rstrip(" ,:;-–") + "…"
    return line

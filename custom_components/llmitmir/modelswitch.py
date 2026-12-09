"""Modell mitten im Chat wechseln: Passt der Verlauf ins neue Modell, was schlägt LLMitMir vor, was wird zusammengefasst.

Der Verlauf gehört keinem Modell. ``agent.py: api_messages()`` baut ihn bei jedem Aufruf neu für das aktuelle Modell
und kürzt ihn auf 75 % von dessen Kontext. Wechselt die Person auf ein Modell mit kleinerem Kontext, fielen dabei bisher
still die ältesten Nachrichten weg. Jetzt gilt (Konzept Paket 6, ADR 0010):

- Vor dem Wechsel prüft das Panel mit ``chat/switch_check``, ob der Verlauf passt, und schlägt passende Modelle vor.
- Passt er nicht, fasst das **Ausgangsmodell** den älteren Teil zusammen. Die letzte Runde bleibt wörtlich, die
  Originalnachrichten bleiben im Chat. Die Zusammenfassung ist eine eigene Nachricht ``role: "summary"``.
- Sie wird nur genutzt, wenn der volle Verlauf nicht passt. Zurück auf ein großes Modell heißt also wieder voller Verlauf.
- Sie entsteht aus der Sicht des strengeren der beiden Modelle (Filter für externe Modelle). Eine Zusammenfassung aus
  der internen Sicht geht nie an ein externes Modell.

Die Zahlen sind Schätzungen: Die Kontextgröße trägt der Admin ein oder sie stammt aus einer Liste, und Tokenizer
unterscheiden sich. Deshalb rechnet LLMitMir mit Abstand (``MARGIN``) und warnt nur, statt zu sperren. Ohne Home
Assistant (getestet in ``tests/test_modelswitch.py``).
"""
from __future__ import annotations

from typing import Any

BUDGET = 0.75          # Kürzungsgrenze mindestens (kleine Modelle; agent._fit_context über budget())
BUDGET_MAX = 0.90      # … und höchstens: ganz voll wird der Kontext nie
RESERVE_SHARE = 0.15   # frei für Antwort und nächstes Werkzeugergebnis: 15 % des Kontexts, …
RESERVE_MIN = 2_048    # … aber mindestens so viele Tokens (8k-Modell: ein Viertel bleibt frei) …
RESERVE_MAX = 16_384   # … und höchstens so viele (ein 128k-Fenster muss nicht 32k freihalten)
COMPACT_GAP = 5        # lange Chats werden mindestens so viele Prozentpunkte vor der Kürzungsgrenze zusammengefasst
MARGIN = 1.15          # Abstand für andere Tokenizer: geschätzte Tokens × 1,15
WARN_TOKENS = 20_000   # ab so vielen Tokens Verlauf sagt das Panel, dass das neue Modell alles mitliest (Q11)
SUMMARY_SHARE = 0.25   # die Zusammenfassung belegt höchstens ein Viertel des Kontexts des neuen Modells …
SUMMARY_MAX_TOKENS = 6_000  # … und höchstens so viel (längere Antworten liefern viele Modelle nicht)
TAIL_SHARE = 0.25      # so viel vom Kontext darf der wörtlich behaltene Rest belegen (mindestens die letzte Runde)
TOOL_CHARS = 4_000     # ein Werkzeugergebnis geht höchstens so lang in die Bitte zum Zusammenfassen
CHARS_PER_TOKEN = 3.2  # grobe Schätzung wie bisher in agent.py
IMAGE_CHARS = 3_000    # ein Bild zählt wie so viele Zeichen
SUGGEST = 3            # so viele passende Modelle schlägt das Popup höchstens vor
IMAGE_EXT = ("png", "jpg", "jpeg", "webp")

ROLE = "summary"
END_MARK = "--- Ende des Verlaufs. Schreibe jetzt nur die Zusammenfassung; setze den Verlauf nicht fort und antworte nicht darauf."
WHY_SWITCH, WHY_AUTO = "switch", "auto"   # Modellwechsel (ADR 0010) bzw. langer Chat (ADR 0017)
WHY_MANUAL = "manual"                     # „Session verdichten“ in der Session Rail (wirkt wie ein langer Chat, gilt immer)
LENGTH_WHYS = (WHY_AUTO, WHY_MANUAL)
# Bausteine einer Anfrage, die nicht zum Verlauf gehören: Systemprompt und Werkzeugbeschreibungen. Neue Messungen
# bringen die Summe selbst mit (ctxparts.snapshot, Feld „overhead“); diese Arten gelten für ältere.
OVERHEAD_KINDS = ("system", "admin", "skills_index", "memory", "project", "creds", "tools")
INTERN, EXTERN = "intern", "extern"


# ------------------------------------------------------------------ schätzen
def _is_image(name: Any) -> bool:
    return str(name or "").lower().rsplit(".", 1)[-1] in IMAGE_EXT


def estimate(msgs: list[dict]) -> int:
    """Grobe Token-Zahl für Nachrichten im API-Format oder so, wie sie im Chat gespeichert sind."""
    n = 0
    for m in msgs or []:
        c = m.get("content")
        if isinstance(c, list):
            n += sum(len(p.get("text", "")) if p.get("type") == "text" else IMAGE_CHARS for p in c)
        else:
            n += len(c or "")
        if m.get("tool_calls"):
            n += len(str(m["tool_calls"]))
        n += IMAGE_CHARS * sum(1 for a in m.get("attachments") or [] if _is_image(a))
    return int(n / CHARS_PER_TOKEN)


def needed(estimated: int, reported: int = 0) -> int:
    """Tokens, mit denen LLMitMir für das neue Modell rechnet: die größere Zahl aus Schätzung und dem, was der Server
    beim letzten Aufruf gemeldet hat, plus Abstand für einen anderen Tokenizer."""
    return int(max(int(estimated or 0), int(reported or 0)) * MARGIN)


def budget_share(ctx_size: int) -> float:
    """Kürzungsgrenze als Anteil des Kontexts: frei bleibt Platz für Antwort und nächstes Werkzeugergebnis
    (``RESERVE_*``, in Tokens). Bei kleinen Modellen ist das ein Viertel (wie bisher), bei großen Fenstern weniger
    als ein Fünftel – nie unter ``BUDGET`` und nie über ``BUDGET_MAX``."""
    size = int(ctx_size or 0)
    if size <= 0:
        return BUDGET
    reserve = min(RESERVE_MAX, max(RESERVE_MIN, size * RESERVE_SHARE))
    return max(BUDGET, min(BUDGET_MAX, 1 - reserve / size))


def budget(ctx_size: int, factor: float = 1.0) -> int:
    """Tokens, die der Verlauf füllen darf, bevor gekürzt wird (``factor`` < 1 nach „zu lang“ vom Server)."""
    return int(int(ctx_size or 0) * budget_share(ctx_size) * factor)


def trim_pct(ctx_size: int) -> int:
    """Kürzungsgrenze in ganzen Prozent (für die Session Rail)."""
    return int(round(budget_share(ctx_size) * 100))


def compact_pct(ctx_size: int, pct: int) -> int:
    """Schwelle für lange Chats bei diesem Modell (ADR 0017): die des Admins, aber mindestens ``COMPACT_GAP``
    Prozentpunkte vor der Kürzungsgrenze – sonst würde gekürzt, bevor zusammengefasst wird (kleine Modelle)."""
    return max(1, min(int(pct or 0), int(budget_share(ctx_size) * 100 + 1e-6) - COMPACT_GAP))  # 1e-6: Rundung (0,85 → 85)


def fits(tokens: int, ctx_size: int) -> bool:
    return int(tokens or 0) <= budget(ctx_size)


# ------------------------------------------------------------------ was das neue Modell nicht kann
def has_images(messages: list[dict]) -> bool:
    return any(_is_image(a) for m in messages or [] for a in m.get("attachments") or [])


def uses_tools(messages: list[dict]) -> bool:
    return any(m.get("role") == "tool" or m.get("tool_calls") for m in messages or [])


def lacks(info: dict, messages: list[dict]) -> list[str]:
    """Was der Chat braucht und das Modell nicht kann: ``images`` (sieht keine Bilder), ``tools`` (keine Werkzeuge)."""
    out = []
    if has_images(messages) and "image" not in (info.get("input") or ["text"]):
        out.append("images")
    if uses_tools(messages) and info.get("tools") is False:
        out.append("tools")
    return out


def suggest(models: list[dict], tokens: int, exclude: set[str], need_image: bool, need_tools: bool,
            allow_external: bool, role: str, limit: int = SUGGEST) -> list[dict]:
    """Modelle, die den Verlauf fassen und können, was der Chat braucht – kostenlose zuerst, dann die stärksten."""
    out = []
    for m in models or []:
        if m.get("id") in exclude or not fits(tokens, int(m.get("context") or 0)):
            continue
        if m.get("status") not in (None, "ready") or m.get("busy"):
            continue
        if m.get("billed") and (m.get("locked") or not m.get("usable", True) or m.get("why")):
            continue
        if m.get("external") and not allow_external:
            continue
        if need_image and "image" not in (m.get("input") or ["text"]):
            continue
        if need_tools and m.get("tools") is False:
            continue
        out.append(m)
    out.sort(key=lambda m: (float(m.get("blended") or 0), -float((m.get("quality") or {}).get(role) or 0)))
    return out[:limit]


# ------------------------------------------------------------------ Zusammenfassung im Verlauf
def _index(messages: list[dict], mid: str) -> int:
    for i, m in enumerate(messages):
        if m.get("id") == mid:
            return i
    return -1


def active_summary(messages: list[dict], external: bool) -> tuple[int, dict] | None:
    """Die jüngste Zusammenfassung, die dieses Modell bekommen darf: (Index der letzten zusammengefassten Nachricht,
    Zusammenfassung). Eine aus der internen Sicht geht nie an ein externes Modell."""
    for m in reversed(messages or []):
        if m.get("role") != ROLE or not m.get("content"):
            continue
        if external and m.get("view") != EXTERN:
            continue
        i = _index(messages, m.get("upto") or "")
        if i >= 0:
            return i, m
    return None


def after_summary(messages: list[dict], found: tuple[int, dict], keep: int = 0) -> list[dict]:
    """Die Nachrichten, die neben der Zusammenfassung wörtlich mitgehen: der feste Anfang (``head``) und alles nach der
    letzten zusammengefassten Nachricht."""
    i = found[0]
    return [m for m in [*messages[:min(keep, i + 1)], *messages[i + 1:]] if m.get("role") != ROLE]


def with_summary(messages: list[dict], found: tuple[int, dict] | None, keep: int = 0) -> int:
    """Geschätzte Tokens, wenn die Zusammenfassung die älteren Nachrichten ersetzt."""
    if not found:
        return estimate(messages)
    return estimate([{"content": found[1].get("content") or ""}]) + estimate(after_summary(messages, found, keep))


def tail_start(messages: list[dict], ctx_size: int) -> int | None:
    """Ab welchem Index der Verlauf wörtlich bleibt: an einer Nachricht der Person, so viel wie in ``TAIL_SHARE``
    passt, mindestens die letzte Runde. None, wenn davor nichts zum Zusammenfassen liegt."""
    starts = []
    for i, m in enumerate(messages or []):
        if m.get("role") != "user":
            continue
        # Meldungen von Teilaufgaben direkt davor (Rückfrage, Nachtrag) gehören zur Runde, auf die die Person antwortet
        while i > 0 and messages[i - 1].get("role") == "sub_result":
            i -= 1
        starts.append(i)
    if not starts:
        return None
    room = int(int(ctx_size or 0) * TAIL_SHARE)
    best = starts[-1]
    for i in reversed(starts[:-1]):
        if needed(estimate(messages[i:])) > room:
            break
        best = i
    return best if best > 0 else None


def head(messages: list[dict], is_sub: bool) -> int:
    """Wie viele Nachrichten am Anfang immer wörtlich bleiben: in einer Teilaufgabe der Auftrag (ihre erste Nachricht),
    damit ein kleineres Modell genau weiß, was zu tun ist. Sonst keine."""
    return 1 if is_sub and messages and messages[0].get("role") == "user" else 0


def summary_tokens(ctx_size: int) -> int:
    return max(500, min(SUMMARY_MAX_TOKENS, int(int(ctx_size or 0) * SUMMARY_SHARE)))


def summary_words(ctx_size: int) -> int:
    """Wortzahl für die Bitte ans Modell (Deutsch: rund 1,6 Tokens je Wort)."""
    return max(300, int(summary_tokens(ctx_size) / 1.6) // 50 * 50)


def _clip(text: str, n: int) -> str:
    return text if len(text) <= n else text[:n] + " … (gekürzt)"


def transcript(view: list[dict]) -> list[dict]:
    """Den Verlauf (API-Format, schon gefiltert) als Text für das zusammenfassende Modell. Bilder bleiben als Bild
    erhalten, damit ein Modell mit Bildverarbeitung sie beschreiben kann."""
    parts: list[dict] = []
    buf: list[str] = []
    names = {"user": "Person", "assistant": "Assistent", "tool": "Werkzeugergebnis"}

    def flush() -> None:
        if buf:
            parts.append({"type": "text", "text": "\n\n".join(buf)})
            buf.clear()

    for m in view:
        role = m.get("role")
        if role == "system":
            continue
        c = m.get("content")
        head = f"### {names.get(role, role)}"
        if isinstance(c, list):
            text = " ".join(p.get("text", "") for p in c if p.get("type") == "text")
            buf.append(f"{head}\n{text}")
            for p in c:
                if p.get("type") == "image_url":
                    flush()
                    parts.append(p)
            continue
        text = str(c or "")
        if role == "tool":
            text = _clip(text, TOOL_CHARS)
        if m.get("tool_calls"):
            calls = ", ".join(str((tc.get("function") or {}).get("name") or "?") for tc in m["tool_calls"])
            text = (text + "\n" if text else "") + f"(ruft auf: {calls})"
        if text:
            buf.append(f"{head}\n{text}")
    flush()
    return parts


def summary_request(view: list[dict], old: str, words: int, model_name: str, why: str = WHY_SWITCH) -> list[dict]:
    """Bitte, den älteren Verlauf zusammenzufassen: für ein neues Modell (Wechsel) oder weil der Chat zu lang wird."""
    situation = (
        f"Ab jetzt antwortet ein anderes Modell ({model_name}) mit kleinerem Kontext; es sieht statt der älteren "
        "Nachrichten nur deine Zusammenfassung und danach die letzte Runde wörtlich." if why not in LENGTH_WHYS else
        f"Die Person möchte den bisherigen Verlauf zusammenfassen ({model_name}); das Modell sieht künftig statt der "
        "älteren Nachrichten nur deine Zusammenfassung und danach die letzte Runde wörtlich." if why == WHY_MANUAL else
        f"Der Chat wird zu lang für den Kontext des Modells ({model_name}); es sieht künftig statt der älteren "
        "Nachrichten nur deine Zusammenfassung und danach die neueren Runden wörtlich.")
    system = (
        f"Fasse den bisherigen Verlauf eines Chats zusammen. {situation} Behalte alles, was es zum Weitermachen braucht: Ziel und Wünsche der Person, Entscheidungen, "
        "Fakten, Zahlen, Namen, Dateinamen, Ergebnisse von Werkzeugen (nur das Wesentliche), offene Punkte und "
        "Rückfragen. Beschreibe Bilder kurz, wenn du sie sehen kannst. Erfinde nichts. "
        f"Höchstens {words} Wörter, Markdown, keine Einleitung, in der Sprache des Chats.")
    parts = transcript(view)
    if old:
        parts.insert(0, {"type": "text", "text": "## Frühere Zusammenfassung (gilt weiter, bitte einarbeiten)\n" + old})
    parts.insert(0, {"type": "text", "text": "Verlauf bis hierher:"})
    # Kleine Modelle setzten sonst den Verlauf fort („### Person …“) statt zusammenzufassen (lokaler Test 30.11.2026)
    parts.append({"type": "text", "text": END_MARK})
    content: Any = parts if any(p.get("type") != "text" for p in parts) else "\n\n".join(p["text"] for p in parts)
    return [{"role": "system", "content": system}, {"role": "user", "content": content}]


def summary_message(text: str, upto: str, by: str, for_model: str, external_view: bool, mid: str, created: str,
                    covered: int = 0, why: str = WHY_SWITCH, ctx_size: int = 0) -> dict:
    """Die Zusammenfassung als Nachricht im Chat (``upto``: letzte zusammengefasste Nachricht). ``why``: Wechsel oder
    langer Chat, ``ctx``: Kontextgröße des Modells, für das sie entstand (ab ihr gilt sie bei einem langen Chat immer)."""
    return {"id": mid, "role": ROLE, "content": text.strip(), "created": created, "upto": upto, "by": by,
            "for": for_model, "view": EXTERN if external_view else INTERN, "covered": int(covered),
            "why": why if why in LENGTH_WHYS else WHY_SWITCH, "ctx": int(ctx_size or 0)}


def system_block(text: str) -> str:
    """So steht die Zusammenfassung im Systemprompt (dort vertragen sie alle Server, auch vor Werkzeugaufrufen)."""
    return ("\n\n## Bisheriger Verlauf (zusammengefasst)\nDie älteren Nachrichten dieses Chats sind hier "
            "zusammengefasst; danach folgen die neueren wörtlich.\n\n" + text.strip())


def measure_parts(text: str) -> list[dict]:
    """Für die Session Rail (``ctxparts.measure``): Die Zusammenfassung steht im Systemprompt, zählt dort aber als
    eigene Art „Zusammenfassung“. Deshalb geht sie beim Messen als eigene Nachricht ``role: "summary"`` mit."""
    return [{"role": ROLE, "content": text}] if text else []


def should_summarize(prev_model: str, model: str, prev_ctx: int, ctx: int, tokens: int,
                     summarized_tokens: int | None) -> bool:
    """Automatisch zusammenfassen (Q9, Q14): nur direkt nach einem Wechsel auf ein Modell mit kleinerem Kontext, wenn
    der Verlauf nicht passt und auch eine vorhandene Zusammenfassung nicht reicht. Wächst ein Chat ohne Wechsel,
    kürzt LLMitMir wie bisher (Q13)."""
    if not prev_model or prev_model == model or int(prev_ctx or 0) <= int(ctx or 0):
        return False
    if fits(tokens, ctx):
        return False
    return summarized_tokens is None or not fits(needed(summarized_tokens), ctx)


# ------------------------------------------------------------------ lange Chats (ADR 0017)
def use_summary(summary: dict, ctx_size: int, tokens: int, budget_tokens: int) -> bool:
    """Geht die Zusammenfassung statt der älteren Nachrichten mit? Beim Wechsel nur, wenn der volle Verlauf nicht passt
    (Rückweg auf ein großes Modell = voller Verlauf). Eine Zusammenfassung wegen Länge gilt für jedes Modell, dessen
    Kontext nicht größer ist als der, für den sie entstand – sonst würde sie gleich wieder fällig."""
    if int(tokens or 0) > int(budget_tokens or 0):
        return True
    if summary.get("why") == WHY_MANUAL:
        return True  # von Hand verdichtet: gilt immer, auch nach einem Wechsel auf ein größeres Modell
    return summary.get("why") in LENGTH_WHYS and 0 < int(ctx_size or 0) <= int(summary.get("ctx") or 0)


def compacted_parts(messages: list[dict], found: tuple[int, dict], keep: int = 0) -> tuple[int, int, int]:
    """Geschätzte Tokens nach dem Verdichten, für die Anzeige bis zur nächsten Messung (ctxparts.compacted):
    (Nachrichten, Werkzeugergebnisse, Zusammenfassung)."""
    rest = after_summary(messages, found, keep)
    tools = [m for m in rest if m.get("role") == "tool"]
    others = [m for m in rest if m.get("role") != "tool"]
    return estimate(others), estimate(tools), estimate([{"content": found[1].get("content") or ""}])


def overhead(snapshot: Any) -> int:
    """Tokens für Systemprompt und Werkzeuge beim letzten Aufruf (aus der Session Rail, ``ctxparts.snapshot``)."""
    if not isinstance(snapshot, dict):
        return 0
    if isinstance(snapshot.get("overhead"), int):
        return int(snapshot["overhead"])
    return sum(int(p.get("tokens") or 0) for p in snapshot.get("parts") or [] if p.get("kind") in OVERHEAD_KINDS)


def compact_tokens(messages: list[dict], found: tuple[int, dict] | None, keep: int, snapshot: Any) -> int:
    """Geschätzte Füllung der nächsten Anfrage: Verlauf (mit vorhandener Zusammenfassung) plus Systemprompt und Werkzeuge."""
    return with_summary(messages, found, keep) + overhead(snapshot)


def verbatim_tokens(messages: list[dict], found: tuple[int, dict] | None, keep: int = 0) -> int:
    """Geschätzte Tokens des Verlaufs, der wörtlich mitgeht (alles nach der letzten Zusammenfassung)."""
    return estimate(after_summary(messages, found, keep) if found else [m for m in messages or [] if m.get("role") != ROLE])


def should_compact(tokens: int, ctx_size: int, pct: int, verbatim: int | None = None) -> bool:
    """Langer Chat (ADR 0017): zusammenfassen, sobald die Füllung über ``pct`` Prozent des Kontexts liegt (bei kleinen
    Modellen früher, siehe ``compact_pct``) – aber nur, wenn der wörtliche Verlauf mehr ist als das, was ohnehin
    wörtlich bleibt (``TAIL_SHARE``). Sonst brächte es nichts: Systemprompt und Werkzeuge füllen ein kleines Modell dann
    allein, und jeder Lauf fasste erneut zusammen."""
    size = int(ctx_size or 0)
    if size <= 0 or int(tokens or 0) <= size * compact_pct(size, pct) / 100:
        return False
    return verbatim is None or int(verbatim) > size * TAIL_SHARE

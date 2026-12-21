"""Chat-Titel aus dem Inhalt des Gesprächs (ohne Home Assistant, testbar).

Beim ersten Absenden bekommt ein Chat sofort einen vorläufigen Titel aus dem Anfang der Nachricht
(``provisional``), damit die Seitenleiste nicht leer ist. Ist die erste Antwort fertig, schreibt ein
sparsames Modell einen kurzen Titel, der das Thema benennt (``request`` → ``clean`` → ``settle``). Hat sich das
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
# So oft je Stufe neu versuchen, wenn das Modell zwar antwortet, aber nichts Brauchbares liefert (je ein Lauf)
RETRIES = 2
# Vorläufiger Titel: so lang höchstens, an einer Wortgrenze gekürzt
_PROVISIONAL_CHARS = 48
# Wie viel vom Verlauf das Titelmodell sieht (Zeichen): genug fürs Thema, billig genug für jeden Chat.
_USER_CLIP = 700
_ASSISTANT_CLIP = 500
_TOTAL_CLIP = 5000

_LEAD = re.compile(r"^(bitte|kannst du( mir)?|könntest du( mir)?|hey|hallo|hi|moin|servus|guten (morgen|tag|abend))[\s,!.:]+",
                   re.I)
# Anfänge diktierter oder lockerer Nachrichten, die nichts über das Thema sagen („ja also ähm kannst du mal …“)
_LEAD_WORDS = re.compile(
    r"^(?:ja|jo|also|äh+m?|ähm|hm+|ok(?:ay)?|so|na|nun|gut|und zwar|hey|hallo|hi|moin|servus|"
    r"guten (?:morgen|tag|abend)|bitte|mal|kurze frage|eine frage|frage|hello|well|so+)(?=[\s,!.:;?-]|$)[\s,!.:;?-]*",
    re.I)
_LEAD_ASK = re.compile(
    r"^(?:kannst du|könntest du|würdest du|magst du|kann man|ich (?:hab|habe|hätte) (?:da )?(?:mal )?(?:eine |ne |'ne )?"
    r"frage(?: zu| wegen| zum| zur)?|ich (?:möchte|will|würde gern|würde gerne|wollte|brauche|bräuchte|suche)|"
    r"hilf mir(?:\s+mal)?(?:\s+(?:bei|mit))?|can you|could you|would you|please|i need|i want to|i'd like to|help me(?: with)?)"
    r"(?:\s+(?:mir|mich|mal|bitte|gern|gerne|kurz|eben|schnell|uns))*(?=[\s,:]|$)[\s,:]*",
    re.I)
# Verb oder Artikel nach einer Bitte („kannst du mir mal sagen, wie …“, „hilf mir bei der …“): sagt nichts übers Thema
_ASK_VERB = re.compile(r"^(?:sagen|erklären|zeigen|helfen|schauen|nachschauen|gucken|checken|prüfen|tell me|explain|"
                       r"show me|der|die|das|dem|den|meiner|meinem|meinen|meine|mein|unserer|unserem|unsere|unser)"
                       r"(?=[\s,:?!.]|$)[\s,:?!.]*", re.I)
# Floskeln, mit denen Modelle gern anfangen, obwohl sie nichts über das Thema sagen
_FILLER = re.compile(r"^(chat-?)?(titel|title|überschrift|thema|topic)(\s+(auf|in)\s+\w+)?\s*[:：\-–]\s*|"
                     r"^(frage|fragen|hilfe|unterstützung|chat|gespräch|diskussion|anfrage|question|help|"
                     r"conversation|discussion)\s+(zu[mr]?|bei|über|mit|nach|about|on|with|regarding|for)\s+"
                     r"((der|die|das|dem|den|einem|einer|ein|eine|meiner|meinem|meine|mein|the|a|an)\s+)?",
                     re.I)
# Vorspann vor dem eigentlichen Titel („Hier ist ein Titel: …“, „Klar!“)
_PREAMBLE = re.compile(r"^(?:hier (?:ist|wäre|kommt)|here(?:'s| is)|sure|klar|gerne?|okay|ok|natürlich|certainly|"
                       r"of course|mein vorschlag|vorschlag|titelvorschlag|ein passender titel|passender titel|"
                       r"a (?:good|fitting|short) title|suggested title)\b[^:]*:\s*", re.I)
_ONLY_PREAMBLE = re.compile(r"^(?:sure|klar|gerne?|okay|ok|natürlich|certainly|of course|alles klar)[!.,]*$", re.I)
# Kein Titel, sondern eine Beschreibung des Gesprächs („Die Person fragt …“)
_META = re.compile(r"^(?:die person|der nutzer|die nutzerin|nutzer|benutzer|der benutzer|the user|user|der chat|"
                   r"dieser chat|this chat|in diesem chat|ich|du|sie fragt|er fragt|es geht um)\b", re.I)
# Titel ohne Gegenstand: dann lieber der vorläufige Titel
_GENERIC = {"neuer chat", "new chat", "chat", "frage", "fragen", "question", "titel", "title", "allgemeine frage",
            "general question", "unbekannt", "unknown", "kein titel", "no title", "hilfe", "help", "anfrage",
            "gespräch", "conversation", "thema", "topic", "allgemein", "general", "sonstiges", "misc", "test"}
# Am Ende eines gekürzten Titels sinnlos („Umzug nach“)
_TAIL = {"und", "oder", "mit", "für", "von", "vom", "zu", "zum", "zur", "der", "die", "das", "den", "dem", "des", "ein",
         "eine", "einen", "im", "in", "am", "an", "auf", "bei", "nach", "über", "–", "-", ":", "the", "a", "an", "of",
         "and", "or", "for", "to", "with", "on", "at", "by", "vs", "vs."}
_QUOTES = "\"'„“”‚‘’«»‹›`"
_EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D\u2B00-\u2BFF]")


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


def _upper_first(t: str) -> str:
    """Erster Buchstabe groß – außer bei Schreibweisen wie „iPhone“ oder „eBay“."""
    if t and t[0].islower() and not (len(t) > 1 and t[1].isupper()):
        return t[0].upper() + t[1:]
    return t


def _cut_words(t: str, n: int) -> str:
    """Auf höchstens ``n`` Zeichen an einer Wortgrenze kürzen, ohne Wort wie „und“ oder „nach“ am Ende."""
    if len(t) <= n:
        return t
    words = t[: n + 1].split(" ")
    if len(words) == 1:
        return t[:n]  # ein einziges langes Wort
    words = words[:-1]  # das letzte, angeschnittene Wort fällt weg
    while len(words) > 1 and words[-1].lower().strip(",;:") in _TAIL:
        words.pop()
    return " ".join(words).rstrip(" ,:;-–—") or t[:n]


def _legacy_provisional(text: str) -> str:
    """Vorläufiger Titel bis Version 2.4 – nur, um ältere Chats ohne ``title_auto`` zu erkennen (``is_auto``)."""
    t = _squash(re.sub(r"[#*_`>]+", "", str(text or "")))
    t = _LEAD.sub("", t)
    return (t[:57] + "…") if len(t) > 58 else (t or FALLBACK)


def provisional(text: str) -> str:
    """Vorläufiger Titel aus dem Anfang der ersten Nachricht, bis das Modell einen besseren schreibt.

    Bleibt stehen, wenn kein Modell einen Titel liefert – deshalb ohne Grüße, Füllwörter und Bitten am Anfang
    („ja also ähm kannst du mir mal …“), an einer Wortgrenze gekürzt und mit großem Anfangsbuchstaben.
    """
    t = _squash(re.sub(r"[#*_`>]+", "", str(text or "")))
    t = re.sub(r"https?://\S+", "", t).strip()
    line = t
    for _ in range(6):
        before = line
        line = _LEAD_WORDS.sub("", line)
        asked = _LEAD_ASK.match(line)
        if asked and asked.end():
            line = _ASK_VERB.sub("", _ASK_VERB.sub("", line[asked.end():]))
        line = line.strip()
        if line == before:
            break
    if len(line) > _PROVISIONAL_CHARS:
        sentence = re.split(r"(?<=[.!?])\s", line, maxsplit=1)[0]
        if len(sentence.split()) >= 3:
            line = sentence  # der erste Satz trägt meist das Thema
    line = line.strip(" ,;:-–—").rstrip("?!.").strip()
    if not line:
        line = t.strip(" ,;:-–—").rstrip("?!.").strip()  # nur ein Gruß („Hallo!“): dann eben der
    if not line:
        return FALLBACK
    short = _cut_words(line, _PROVISIONAL_CHARS)
    return _upper_first(short) + ("…" if short != line else "")


def _messages(chat: dict) -> list[dict]:
    """Nachrichten eines vollen Chats. Im Index (``meta["chats"]``, storage.chat_summary) ist ``messages`` nur die
    Anzahl – dann keine."""
    msgs = chat.get("messages") if isinstance(chat, dict) else None
    return [m for m in msgs if isinstance(m, dict)] if isinstance(msgs, list) else []


def _user_turns(chat: dict) -> list[dict]:
    return [m for m in _messages(chat) if m.get("role") == "user" and _text(m.get("content")).strip()]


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
    if not users:
        return False
    first = _text(users[0].get("content"))
    return title in (provisional(first), _legacy_provisional(first))


def stage(chat: dict) -> int:
    """Wie viele Stufen aus ``REFRESH_AT`` das Gespräch erreicht hat (0 = noch keine Nachricht der Person)."""
    turns = len(_user_turns(chat))
    return sum(1 for n in REFRESH_AT if turns >= n)


def wanted(chat: dict, finished: str) -> bool:
    """Soll nach diesem Lauf ein Titel geschrieben werden?"""
    if finished != "done" or not is_auto(chat):
        return False
    if not any(m.get("role") == "assistant" and _text(m.get("content")).strip() for m in _messages(chat)):
        return False  # nur Werkzeugaufrufe oder Fehler: noch nichts, woraus sich ein Thema ablesen ließe
    return stage(chat) > int(chat.get("title_gen") or 0)


def settle(chat: dict, at_stage: int, title: str) -> bool:
    """Ergebnis eines Versuchs im Chat vermerken; ``True``, wenn ``title`` jetzt der Titel ist.

    Ein brauchbarer Titel schließt die Stufe ab. Ohne brauchbaren Titel bleibt die Stufe offen, damit der nächste Lauf
    es noch einmal versucht – höchstens ``RETRIES`` Mal, danach bleibt der bisherige Titel (kein Versuch bei jedem
    Lauf). Vorher galt schon eine einzige unbrauchbare Antwort als erledigt, und der Textanfang blieb für immer.
    """
    gen = int(chat.get("title_gen") or 0)
    chat["title_auto"] = True
    if title:
        chat["title"] = title
        chat["title_gen"] = max(gen, at_stage)
        chat.pop("title_miss", None)
        return True
    miss = int(chat.get("title_miss") or 0) + 1
    if miss >= RETRIES:
        chat["title_gen"] = max(gen, at_stage)
        chat.pop("title_miss", None)
    else:
        chat["title_miss"] = miss
    return False


def _transcript(chat: dict) -> str:
    """Kurzfassung des Verlaufs: der Anfang (worum es ging) und das Ende (wo das Gespräch steht)."""
    lines: list[str] = []
    for m in _messages(chat):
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


# Die Sprachregel zusätzlich auf Englisch: Kleine Modelle folgen sonst der Sprache der Anweisungen und Beispiele (Deutsch)
# oder übersetzen in die Sprache der Oberfläche (Befund 21.12.2026: deutsche Frage → „Bathroom radiator not heating up“)
LANG_LINE_EN = ("Write the title in the language the person writes in, never translated: German message → German "
                "title, English message → English title – whatever language the interface, these instructions or the "
                "answers use.\n")
ASK = "Titel in der Sprache der Person / Title in the person's language:"


SIMILAR_MAX = 8  # so viele Titel anderer Chats sieht das Titelmodell zur Orientierung


def _settled_title(c: dict) -> bool:
    """Hat der Chat einen richtigen Titel (vom Modell oder von der Person) – nicht nur den vorläufigen Textanfang?
    Nur solche Titel taugen als Vorbild; sonst ahmt das Modell abgeschnittene Nachrichtenanfänge nach.

    ``c`` ist ein Eintrag aus dem Index (``meta["chats"]``): ohne Nachrichten, ``title_auto``/``title_gen`` erst seit
    storage.chat_summary sie mitführt. Fehlt die Kennzeichnung (alter Eintrag, ``None``), bleibt der Titel weg –
    lieber ein Vorbild zu wenig als einen Textanfang nachahmen."""
    auto = c.get("title_auto")
    if auto is False:
        return True  # selbst benannt
    return auto is True and bool(c.get("title_gen"))  # vom Modell geschrieben


def similar_titles(chats: dict | list, chat: dict, limit: int = SIMILAR_MAX) -> list[str]:
    """Titel anderer Chats der Person, an denen sich ein neuer Titel orientiert (gleiche Begriffe, gleicher Stil):
    zuerst aus demselben Projekt, dann die zuletzt geänderten. Ohne Teilaufgaben, Aufgabenläufe, Platzhalter und
    vorläufige Titel."""
    items = list(chats.values()) if isinstance(chats, dict) else list(chats or [])
    pid = chat.get("project_id") or ""
    kind = chat.get("kind") or "chat"
    pool = [c for c in items if isinstance(c, dict) and c.get("id") != chat.get("id") and not c.get("parent_id")
            and not c.get("task_id") and (c.get("kind") or "chat") == kind
            and _squash(c.get("title")) and c.get("title") != FALLBACK and _settled_title(c)]
    pool.sort(key=lambda c: str(c.get("updated") or c.get("created") or ""), reverse=True)
    if pid:
        pool.sort(key=lambda c: c.get("project_id") != pid)  # stabil: dasselbe Projekt zuerst, sonst neueste zuerst
    out: list[str] = []
    for c in pool:
        t = _clip(_squash(c.get("title")), MAX_CHARS + 10)
        if t not in out:
            out.append(t)
        if len(out) >= limit:
            break
    return out


def pick_models(sub_model: str, chat_model: str, is_external: Any, external_ok: bool) -> list[str]:
    """Welche Modelle den Titel schreiben dürfen, in dieser Reihenfolge (das zweite nur, wenn das erste scheitert):
    das sparsame Modell für Teilaufgaben, sonst das Modell des Chats. Ein externes Modell nur, wenn der Chat ohnehin
    extern läuft und nicht für externe Modelle gesperrt ist (``external_ok``) – dann sieht der Anbieter nichts Neues.
    Vorher gab es ohne internes Modell (etwa nur DeepSeek oder Gemini) nie einen Titel, nur den Textanfang."""
    out: list[str] = []
    for m in (sub_model, chat_model):
        if m and m not in out and (external_ok or not is_external(m)):
            out.append(m)
    return out


# Gute und schlechte Beispiele im Prompt: Kleine Modelle lernen daraus mehr als aus Regeln. Bewusst auch diktierte,
# klein geschriebene Nachrichten mit Füllwörtern, weil viele Chats per Sprache beginnen.
_EXAMPLES = (
    "Beispiele (Nachricht → Titel, jeweils in der Sprache der Nachricht):\n"
    "- „ja also ähm kannst du mal schauen warum mein wohnzimmer licht abends nicht mehr angeht“ → "
    "Wohnzimmerlicht geht abends nicht an\n"
    "- „Wie lange muss ein 5-kg-Truthahn in den Ofen?“ → Garzeit Truthahn 5 kg\n"
    "- „schreib mir ne kündigung für mein fitnessstudio zum monatsende“ → Kündigung Fitnessstudio\n"
    "- „python skript das ne csv in excel umwandelt“ → Python: CSV nach Excel\n"
    "- „wir wollen im juli nach südtirol was kann man da mit kindern machen“ → Südtirol mit Kindern im Juli\n"
    "- „can you help me write a cover letter for a data analyst job“ → Cover letter data analyst job\n"
    "Schlecht: „Frage zur Beleuchtung“ (Floskel, zu allgemein), „Hilfe bei einem Python-Problem“ (kein Gegenstand), "
    "„Die Person möchte kündigen“ (Satz über das Gespräch), „Smart Home“ (nur die Gattung), "
    "„Ja also kannst du mal schauen“ (Anfang der Nachricht).\n")


def request(chat: dict, lang_name: str | None = None, others: list[str] | None = None) -> list[dict]:
    """Bitte an ein sparsames Modell, einen kurzen, aussagekräftigen Titel für den Chat zu schreiben.

    ``others``: Titel anderer Chats (``similar_titles``) – nur für interne Modelle, Titel können Internes verraten.

    Der Titel steht in der Sprache, in der die Person schreibt – wie die Antworten (i18n.answer_language_prompt), nicht
    in der Sprache der Oberfläche (Nutzer, 21.12.2026). ``lang_name`` (i18n.PROMPT_NAMES, Sprache der Oberfläche) gilt
    nur, wenn die Nachrichten keine Sprache erkennen lassen (nur Code, Zahlen, ein Link).
    """
    # Vorn, in der Liste und am Ende genannt, auch auf Englisch: siehe LANG_LINE_EN
    where = "in der Sprache, in der die Person schreibt"
    fallback = (f" Nur wenn ihre Nachrichten keine Sprache erkennen lassen (etwa nur Code, Zahlen oder ein Link), "
                f"schreib ihn auf {lang_name}." if lang_name else "")
    first = ("Schreib den Titel in der Sprache, in der die Person schreibt – auch wenn die Oberfläche, diese Anweisungen "
             "oder die Antworten eine andere Sprache haben. Deutsche Nachricht → deutscher Titel, englische → "
             "englischer. Nie übersetzen." + fallback + "\n" + LANG_LINE_EN)
    ask = ASK
    return [{"role": "system", "content": first + (
        "Du benennst Chats für eine Seitenleiste. Am Titel soll man später auf einen Blick erkennen, worum es ging.\n"
        "Ein guter Titel:\n"
        f"- hat 2 bis 5 Wörter, höchstens {MAX_CHARS} Zeichen, {where};\n"
        "- nennt den konkreten Gegenstand so genau, wie das Gespräch ihn nennt: Gerät, Raum, Ort, Programm, Person, "
        "Vorhaben. Nicht die Gattung und nicht die Form der Frage;\n"
        "- richtet sich nach dem, was die Person will, nicht nach Einzelheiten der Antwort. Hat sich das Thema im "
        "Verlauf verschoben, nennt er das Hauptthema;\n"
        "- ist eine Überschrift, kein Satz: kein „Ich“, „Du“, „Die Person fragt …“, keine Floskeln wie „Frage zu“, "
        "„Hilfe bei“, „Gespräch über“;\n"
        "- bringt diktierte oder lose Nachrichten (Füllwörter, Tippfehler, falsch erkannte Wörter) auf ihr Thema und "
        "schreibt Begriffe richtig;\n"
        "- hat keine Anführungszeichen, keinen Punkt am Ende, keine Emojis, kein Markdown.\n"
        + _EXAMPLES +
        "Antworte nur mit dem Titel, ohne Vorspann und ohne Erklärung." + (
            "\nUnten stehen Titel anderer Chats der Person. Übernimm ihre Begriffe, wenn es um dieselbe Sache geht. "
            "Nur wenn es eindeutig dasselbe Vorhaben ist, nimm denselben Anfang (z. B. „Umzug Berlin – Kisten“, "
            "„Umzug Berlin – Ummeldung“); sonst schreib einen eigenen Titel. Den Titel eines anderen Chats nie genau "
            "übernehmen." if others else ""))},
        {"role": "user", "content": (("Titel anderer Chats:\n" + "\n".join(f"- {t}" for t in others) + "\n\n") if others else "")
         + f"Verlauf:\n{_transcript(chat)}\n\n{ask}"}]


def _normalize(line: str) -> str:
    """Eine Zeile der Modellantwort zum Titel machen: Markdown, Aufzählung, Emojis, Vorspann, Floskeln, Anführungs-
    zeichen und Satzzeichen am Ende weg."""
    line = re.sub(r"[#*_`]+", "", line)
    line = re.sub(r"^\s*(?:\d+[.)]|[-•–])\s+", "", line)
    line = _squash(_EMOJI.sub("", line))
    for _ in range(4):  # „Titel: „…““ – Präfix und Anführungszeichen können verschachtelt sein
        before = line
        line = _PREAMBLE.sub("", line)
        line = _FILLER.sub("", line).strip()
        line = re.sub(r"\s*\((?:\d+\s+)?(?:wörter|words|zeichen|characters)[^)]*\)$", "", line, flags=re.I)
        line = line.rstrip(" .:;,!-–—").strip(_QUOTES).strip()
        if line == before:
            break
    return line


def clean(answer: Any) -> str:
    """Titel aus der Antwort des Modells – leer, wenn sie nicht nach einem Titel aussieht (dann bleibt der alte)."""
    t = re.sub(r"<think>.*?</think>", "", str(answer or ""), flags=re.S)
    if "</think>" in t:
        t = t.rsplit("</think>", 1)[1]  # Denkphase ohne Anfangsmarke
    elif "<think>" in t:
        return ""  # Denkphase nicht zu Ende: kein Titel darin
    lines = [x.strip() for x in t.splitlines() if x.strip()]
    line = ""
    for raw in lines[:3]:  # Vorspann („Hier ist ein Titel:“, „Klar!“) überspringen, aber keine Erklärungen lesen
        if _ONLY_PREAMBLE.match(_squash(_EMOJI.sub("", raw))):
            continue
        line = _normalize(raw)
        if line:
            break
    if not line or len(line.split()) > MAX_WORDS or _META.match(line):
        return ""
    if line.lower().rstrip("?") in _GENERIC:
        return ""
    line = _cut_words(line, MAX_CHARS)
    return _upper_first(line)

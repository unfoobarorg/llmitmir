"""Globale Suche über Chats, Projekte und geplante Aufgaben (rein, unit-getestet).

Die Suche soll für alle einfach funktionieren und Erfahrenen trotzdem das bieten, was ein gutes Suchfeld kann:

- Mehrere Wörter: **alle** müssen vorkommen – irgendwo im Chat, nicht als zusammenhängender Text.
- ``"genaue Wortfolge"`` sucht genau diese Wörter in dieser Reihenfolge (ganze Wörter).
- Platzhalter: ``rech*`` (beliebig viele Zeichen), ``me?er`` (genau ein Zeichen).
- ``-wort`` schließt aus, ``a OR b`` (auch ``ODER``, ``|``) lässt eins von beiden genügen.
- ``titel:wort`` sucht nur im Titel.

Kaputte Syntax führt nie zu „keine Treffer“: ein offenes Anführungszeichen, ein einzelnes ``-`` oder ``OR`` am
Rand werden einfach als Text gelesen oder übergangen.

Verglichen wird „gefaltet“: Groß- und Kleinschreibung egal, ä = ae, ö = oe, ü = ue, ß = ss, andere Akzente
fallen weg (é = e). Wer „Mueller“ tippt, findet „Müller“ und umgekehrt.

Bewertung: Ein Treffer im Titel zählt deutlich mehr als einer im Inhalt, ein Treffer am Wortanfang mehr als
mitten im Wort, mehr Treffer zählen mehr (gedämpft). Neue Einträge bekommen einen kleinen Bonus (höchstens
50 %, halbiert sich alle 30 Tage) – ein alter, sehr passender Chat schlägt so trotzdem einen neuen, schwach
passenden.

Der Index (``ChatIndex``) hält die gefalteten Chattexte im Arbeitsspeicher, je Person, mit einer Höchstzahl für
alle zusammen (Admin, *Weitere Dienste → Chatsuche*). Geänderte Chats werden beim nächsten Suchen neu gelesen;
eine Person, die 30 Minuten nicht gesucht hat, fällt heraus. Höchstzahl 0 heißt: kein Index, jede Suche liest
die jüngsten ``FALLBACK_CHATS`` Chats von der Platte.
"""
from __future__ import annotations

import json
import math
import re
import sys
import time
import unicodedata
from collections import OrderedDict
from dataclasses import dataclass, field

from . import colors as CO

MAX_QUERY = 200          # längere Suchtexte werden abgeschnitten
MAX_TERMS = 12           # mehr Suchbegriffe werden ignoriert
SNIPPET = 60             # Zeichen links und rechts eines Treffers
PER_CHAT = 3             # höchstens so viele Ausschnitte je Chat
FALLBACK_CHATS = 400     # ohne Index: so viele Chats (die jüngsten) werden je Suche gelesen
DEFAULT_LIMIT = 5000     # Index: höchstens so viele Chats im Speicher, für alle Personen zusammen
MAX_LIMIT = 100_000
IDLE_SECONDS = 30 * 60   # so lange ohne Suche, dann fällt der Index einer Person heraus
MSG_CHARS = 20_000       # so viel Text je Nachricht kommt in den Index (lange Werkzeugergebnisse werden gekürzt)
CHAT_CHARS = 300_000     # so viel Text je Chat
COUNT_CAP = 20           # mehr Treffer je Begriff zählen nicht mehr
HALF_LIFE_DAYS = 30
MAX_RESULTS = 50

TABS = ("all", "sessions", "code", "scheduled", "projects", "artifacts")
SORTS = ("relevance", "newest", "color")

_UML = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss", "æ": "ae", "œ": "oe", "ø": "o", "ł": "l", "đ": "d"})
_COMB = re.compile(r"[̀-ͯ]")
_WS = re.compile(r"\s+")
_TOKEN = re.compile(r'(-?)(?:(titel|title):)?(?:"([^"]*)"|(\S+))', re.IGNORECASE)
_OR = {"OR", "ODER", "|"}


# ---------------------------------------------------------------- Falten
def fold(text) -> str:
    """Text für den Vergleich: klein, Umlaute ausgeschrieben, ohne Akzente, Leerraum zu einem Leerzeichen."""
    s = unicodedata.normalize("NFC", str(text or "")).casefold().translate(_UML)
    if not s.isascii():
        s = _COMB.sub("", unicodedata.normalize("NFKD", s))
    return _WS.sub(" ", s).strip()


def _fold_char(ch: str) -> str:
    f = ch.casefold().translate(_UML)
    if not f.isascii():
        f = _COMB.sub("", unicodedata.normalize("NFKD", f))
    return f


def fold_map(text) -> tuple[str, list[int], str]:
    """Wie ``fold``, dazu für jedes Zeichen die Stelle im (NFC-)Original – für Ausschnitte mit Markierung.

    Zurück: gefalteter Text, Stellen, Original (NFC). Langsamer als ``fold``, nur für wenige Nachrichten gedacht.
    """
    src = unicodedata.normalize("NFC", str(text or ""))
    out: list[str] = []
    pos: list[int] = []
    space = True   # führender Leerraum fällt weg
    for i, ch in enumerate(src):
        f = _fold_char(ch)
        if not f or f.isspace():
            if f and not space:
                out.append(" ")
                pos.append(i)
                space = True
            continue
        for c in f:
            out.append(c)
            pos.append(i)
        space = False
    if out and out[-1] == " ":
        out.pop()
        pos.pop()
    return "".join(out), pos, src


# ---------------------------------------------------------------- Abfrage
@dataclass(frozen=True)
class Term:
    """Ein Suchbegriff, schon gefaltet. ``mode``: word (Teilstring), phrase (ganze Wörter), wild (Platzhalter)."""
    text: str
    mode: str = "word"
    title_only: bool = False
    rx: re.Pattern | None = field(default=None, compare=False)
    start: re.Pattern | None = field(default=None, compare=False)
    lit: str = ""   # längstes festes Stück – schneller Vorfilter vor dem regulären Ausdruck


@dataclass
class Query:
    text: str = ""
    clauses: list[list[Term]] = field(default_factory=list)   # alle müssen passen, je Klausel eine der Varianten
    exclude: list[Term] = field(default_factory=list)

    @property
    def empty(self) -> bool:
        return not self.clauses

    def positive(self) -> list[Term]:
        return [t for c in self.clauses for t in c]


def clean_query(text) -> str:
    """Suchtext normalisieren; leer heißt: keine Suche."""
    return " ".join(str(text or "").split())[:MAX_QUERY]


_LEAD = "([{\"'„“‚‘«»"
_TRAIL = ".,;:!?)]}\"'“”‘’«»"


def _term(raw: str, quoted: bool, title_only: bool) -> Term | None:
    if quoted:
        f = fold(raw)          # in Anführungszeichen gilt alles wörtlich, auch * und ?
        if not re.search(r"\w", f):
            return None
        return Term(f, "phrase", title_only, re.compile(r"(?<!\w)" + re.escape(f) + r"(?!\w)"), lit=f)
    # Satzzeichen am Rand gehören nicht zum Wort: „Rechnung?“ ist eine Frage, kein Platzhalter
    f = fold(raw.lstrip(_LEAD).rstrip(_TRAIL))
    if not re.search(r"\w", f):
        return None
    if "*" in f or "?" in f:
        core = f.replace("*", "").replace("?", "")
        if not re.search(r"\w", core):
            return None                       # nur Platzhalter: ignorieren
        f = re.sub(r"\*+", "*", f)
        body = "".join(r"\w*" if c == "*" else r"\w" if c == "?" else re.escape(c) for c in f)
        pre = "" if f.startswith("*") else r"(?<!\w)"
        post = "" if f.endswith("*") else r"(?!\w)"
        lit = max(re.split(r"[*?]", f), key=len)
        return Term(f, "wild", title_only, re.compile(pre + body + post), lit=lit)
    return Term(f, "word", title_only, None, re.compile(r"(?<!\w)" + re.escape(f)))


def parse(text) -> Query:
    """Suchtext in Klauseln zerlegen (siehe Moduldoku)."""
    q = Query(clean_query(text))
    pending_or = False
    count = 0
    for m in _TOKEN.finditer(q.text):
        neg, field_, quoted, word = m.group(1), m.group(2), m.group(3), m.group(4)
        if quoted is None and not neg and not field_ and word in _OR:
            pending_or = bool(q.clauses)
            continue
        if quoted is None and word is None:
            continue
        term = _term(quoted if quoted is not None else word, quoted is not None, bool(field_))
        if term is None:
            pending_or = False
            continue
        count += 1
        if count > MAX_TERMS:
            break
        if neg:
            q.exclude.append(term)
            pending_or = False
        elif pending_or and q.clauses:
            q.clauses[-1].append(term)
            pending_or = False
        else:
            q.clauses.append([term])
    return q


# ---------------------------------------------------------------- Treffer und Bewertung
def _find(term: Term, hay: str) -> tuple[int, bool]:
    """Wie oft ``term`` vorkommt (gedeckelt) und ob einmal am Wortanfang."""
    if not hay:
        return 0, False
    if term.mode == "word":
        if term.text not in hay:
            return 0, False
        return min(hay.count(term.text), COUNT_CAP), bool(term.start.search(hay))
    if term.lit and term.lit not in hay:
        return 0, False
    n = 0
    for _ in term.rx.finditer(hay):
        n += 1
        if n >= COUNT_CAP:
            break
    return n, n > 0 and not term.text.startswith("*")


def _hit(term: Term, hay: str) -> bool:
    if term.mode == "word":
        return term.text in hay
    if term.lit and term.lit not in hay:
        return False
    return term.rx.search(hay) is not None


def term_score(term: Term, title: str, body: str) -> tuple[float, bool]:
    """Punkte für einen Begriff in einem Eintrag und ob er im Titel steht."""
    s = 0.0
    n, start = _find(term, title)
    in_title = n > 0
    if in_title:
        s += 10 + (4 if start else 0) + (4 if title == term.text else 0)
    if not term.title_only:
        n, start = _find(term, body)
        if n:
            s += 1 + 1.5 * math.log2(1 + n) + (1 if start else 0)
    return s, in_title


def recency(updated, now: float) -> float:
    """Faktor 1 … 1,5 – je neuer, desto mehr."""
    try:
        age = max(0.0, float(now) - float(updated or 0)) / 86400
    except (TypeError, ValueError):
        return 1.0
    return 1 + 0.5 * 0.5 ** (age / HALF_LIFE_DAYS)


def score(q: Query, title: str, body: str, updated, now: float) -> tuple[float, bool] | None:
    """Punkte eines Eintrags (gefaltete Texte) oder ``None``, wenn er nicht passt. Leere Abfrage: 0 Punkte."""
    for ex in q.exclude:
        if _hit(ex, title) or (not ex.title_only and _hit(ex, body)):
            return None
    total, title_hit = 0.0, False
    for clause in q.clauses:
        best, best_title = 0.0, False
        for term in clause:
            s, t = term_score(term, title, body)
            if s > best:
                best, best_title = s, t
        if best <= 0:
            return None
        total += best
        title_hit = title_hit or best_title
    return total * recency(updated, now), title_hit


# ---------------------------------------------------------------- Texte eines Chats
_JSON_KEY = re.compile(r'"(?:[^"\\]|\\.){1,60}"\s*:\s*')
_JSON_PUNCT = re.compile(r'[{}\[\]"]+')
_JSON_SEP = re.compile(r"\s*,\s*(?=\S)")
READABLE_VALUES = 400    # so viele Einzelwerte aus einem Werkzeugergebnis


def readable(text: str) -> str:
    """Werkzeugergebnisse (oft JSON) als lesbarer Text: nur die Werte, ohne Schlüssel und Klammern, mit „ · “.

    So zeigt ein Ausschnitt „Home Assistant 2026.11 Release Notes · https://…“ statt ``{"titel": "Home …``, und
    Schlüsselwörter wie „ergebnisse“ finden nicht jeden Websuche-Chat. Gekürztes, nicht mehr gültiges JSON wird
    grob bereinigt. Anderer Text bleibt unverändert.
    """
    s = text.strip()
    if not s or s[0] not in "{[":
        return text
    try:
        data = json.loads(s)
    except ValueError:
        s = s.replace("\\n", " ").replace('\\"', "'")
        s = _JSON_PUNCT.sub(" ", _JSON_KEY.sub(" ", s))
        return _WS.sub(" ", _JSON_SEP.sub(" · ", s)).strip(" ,·")
    out: list[str] = []

    def walk(v) -> None:
        if len(out) >= READABLE_VALUES:
            return
        if isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
        elif isinstance(v, str):
            if v := _WS.sub(" ", v).strip():
                out.append(v)
        elif isinstance(v, (int, float)) and not isinstance(v, bool):
            out.append(str(v))

    walk(data)
    return " · ".join(out)


def message_text(message: dict) -> str:
    """Der durchsuchbare Text einer Nachricht: Inhalt, Fehler und bei Werkzeugen die Eingaben.

    Werkzeugergebnisse werden mit :func:`readable` von JSON in lesbaren Text verwandelt – für Index und Ausschnitt
    gleich, damit Markierungen und Bewertung zusammenpassen.
    """
    parts = []
    tool = message.get("role") == "tool"
    for key in ("content", "error"):
        v = message.get(key)
        if isinstance(v, str) and v:
            parts.append((readable(v[:MSG_CHARS * 2]) if tool else v)[:MSG_CHARS])
    args = message.get("args")
    if isinstance(args, dict):
        # Werkzeug-Eingaben nennen oft das Entscheidende (Dateiname, Entität, Suchbegriff)
        parts += [str(v)[:500] for v in args.values() if isinstance(v, (str, int, float)) and str(v).strip()]
    return "\n".join(parts)


@dataclass(frozen=True)
class Doc:
    """Ein Chat im Index: gefalteter Titel und Inhalt (Nachrichten durch Zeilenumbruch getrennt)."""
    id: str
    sig: tuple
    title: str
    body: str
    updated: float = 0

    @property
    def size(self) -> int:
        return sys.getsizeof(self.title) + sys.getsizeof(self.body)


def signature(meta: dict) -> tuple:
    """Woran der Index merkt, dass ein Chat neu gelesen werden muss (auch Umbenennen ohne neue Zeit)."""
    n = meta.get("messages")
    return (meta.get("updated") or 0, meta.get("title") or "", len(n) if isinstance(n, list) else (n or 0))


def make_doc(chat: dict, meta: dict | None = None) -> Doc:
    parts, size = [], 0
    for m in chat.get("messages") or []:
        if not isinstance(m, dict):
            continue
        f = fold(message_text(m))
        if not f:
            continue
        if size + len(f) > CHAT_CHARS:
            parts.append(f[:max(0, CHAT_CHARS - size)])
            break
        parts.append(f)
        size += len(f) + 1
    meta = meta or chat
    return Doc(str(chat.get("id") or ""), signature(meta), fold(chat.get("title")), "\n".join(parts),
               meta.get("updated") or 0)


# ---------------------------------------------------------------- Ausschnitte
def snippet(text: str, q: Query, width: int = SNIPPET) -> dict | None:
    """Ausschnitt um den ersten Treffer mit Markierungen ``[[von, bis], …]`` im Ausschnitt (Originalzeichen)."""
    folded, pos, src = fold_map(text)
    spans = []
    for term in q.positive():
        if term.title_only:
            continue
        if term.mode == "word":
            i = folded.find(term.text)
            while i >= 0 and len(spans) < 40:
                spans.append((i, i + len(term.text)))
                i = folded.find(term.text, i + len(term.text))
        else:
            for m in term.rx.finditer(folded):
                if m.end() > m.start():
                    spans.append((m.start(), m.end()))
                if len(spans) >= 40:
                    break
    if not spans:
        return None
    spans.sort()
    a, b = spans[0]
    o_start, o_end = pos[a], pos[b - 1] + 1
    start = max(0, o_start - width)
    end = min(len(src), o_end + width)
    # nicht mitten im Wort anfangen oder aufhören
    while start > 0 and src[start - 1].isalnum() and o_start - start < width + 15:
        start -= 1
    while end < len(src) and src[end].isalnum() and end - o_end < width + 15:
        end += 1
    pre = "… " if start > 0 else ""
    out = pre + src[start:end] + (" …" if end < len(src) else "")
    marks = []
    for x, y in spans:
        ox, oy = pos[x], pos[y - 1] + 1
        if ox >= start and oy <= end:
            mark = [ox - start + len(pre), oy - start + len(pre)]
            if not marks or mark[0] >= marks[-1][1]:
                marks.append(mark)
    return {"text": out, "marks": marks}


def chat_hits(chat: dict, q: Query, limit: int = PER_CHAT) -> list[dict]:
    """Bis zu ``limit`` Stellen im Chat: zuerst Nachrichten, die die meisten Begriffe enthalten."""
    terms = [t for t in q.positive() if not t.title_only]
    if not terms:
        return []
    found = []
    for i, m in enumerate(chat.get("messages") or []):
        if not isinstance(m, dict):
            continue
        text = message_text(m)
        f = fold(text)
        n = sum(1 for t in terms if _hit(t, f))
        if n:
            found.append((-n, i, m, text))
    found.sort(key=lambda x: (x[0], x[1]))
    out = []
    for _n, i, m, text in sorted(found[:limit], key=lambda x: x[1]):
        sn = snippet(text, q)
        if sn:
            out.append({"created": m.get("created"), "role": m.get("role") or "", "message_id": m.get("id") or "",
                        "text": sn["text"], "marks": sn["marks"]})
    return out


# ---------------------------------------------------------------- Filter und Reiter
def clean_filters(raw) -> dict:
    """Filter aus dem Popup: project (Kennung oder ``none``), since (Zeitstempel), model, color."""
    raw = raw if isinstance(raw, dict) else {}
    out: dict = {}
    p = str(raw.get("project") or "").strip()
    if p:
        out["project"] = p[:64]
    try:
        since = float(raw.get("since") or 0)
    except (TypeError, ValueError):
        since = 0
    if since > 0:
        out["since"] = since
    mdl = str(raw.get("model") or "").strip()
    if mdl:
        out["model"] = mdl[:200]
    c = CO.clean(raw.get("color"))
    if c:
        out["color"] = c
    return out


def chat_tab(meta: dict) -> str:
    """In welchem Reiter ein Chat steht: Sessions (normale Chats), Code (heute: Coworks) oder Scheduled."""
    if meta.get("tile_id") or meta.get("kind") == "task_run":
        return "scheduled"
    if meta.get("kind") in ("cowork", "code"):
        return "code"
    return "sessions"


def chat_passes(meta: dict, tab: str, filters: dict) -> bool:
    """Ob ein Chat zum Reiter und zu den Filtern passt. Kachel-Läufe stehen nur unter Scheduled."""
    ct = chat_tab(meta)
    if tab == "all":
        if meta.get("tile_id"):
            return False
    elif tab != ct:
        return False
    if "project" in filters:
        want = filters["project"]
        have = meta.get("project_id") or ""
        if (want == "none" and have) or (want != "none" and have != want):
            return False
    if "since" in filters and float(meta.get("updated") or 0) < filters["since"]:
        return False
    if "model" in filters and (meta.get("model") or "") != filters["model"]:
        return False
    if "color" in filters and CO.clean(meta.get("color")) != filters["color"]:
        return False
    return True


def item_passes(item: dict, kind: str, tab: str, filters: dict) -> bool:
    """Projekte und Aufgaben: Reiter, Zeit, Farbe (Projekte), Modell (Aufgaben), Projekt (Aufgaben)."""
    if tab not in ("all", "projects" if kind == "project" else "scheduled"):
        return False
    if "since" in filters and float(item.get("updated") or 0) < filters["since"]:
        return False
    if "color" in filters and (kind != "project" or CO.clean(item.get("color")) != filters["color"]):
        return False
    if "model" in filters and (kind != "task" or (item.get("model") or "") != filters["model"]):
        return False
    if "project" in filters:
        if kind == "project":
            return filters["project"] == item.get("id")
        want, have = filters["project"], item.get("project_id") or ""
        if (want == "none" and have) or (want != "none" and have != want):
            return False
    return True


def project_doc(p: dict) -> Doc:
    body = "\n".join(fold(p.get(k)) for k in ("description", "instructions") if p.get(k))
    return Doc(str(p.get("id") or ""), (), fold(p.get("name")), body, p.get("updated") or p.get("created") or 0)


def task_doc(t: dict) -> Doc:
    body = "\n".join(fold(t.get(k)) for k in ("prompt", "schedule_text", "owner_name") if t.get(k))
    return Doc(str(t.get("id") or ""), (), fold(t.get("name")), body, t.get("updated") or t.get("created") or 0)


def rank(q: Query, docs, now: float | None = None) -> list[tuple[float, bool, Doc]]:
    """Passende Einträge mit Punkten, die besten zuerst (bei Gleichstand der neuere)."""
    now = time.time() if now is None else now
    out = []
    for d in docs:
        r = score(q, d.title, d.body, d.updated, now)
        if r is not None:
            out.append((r[0], r[1], d))
    out.sort(key=lambda x: (x[0], x[2].updated or 0), reverse=True)
    return out


def sort_items(items: list[dict], how: str) -> list[dict]:
    """Ergebnisliste sortieren: nach Relevanz (Punkte), Neueste oder Farbe (Farbkreis, dann Punkte)."""
    if how == "newest":
        return sorted(items, key=lambda x: x.get("updated") or 0, reverse=True)
    if how == "color":
        return sorted(items, key=lambda x: (CO.order(x.get("color")), -(x.get("score") or 0), -(x.get("updated") or 0)))
    return sorted(items, key=lambda x: (x.get("score") or 0, x.get("updated") or 0), reverse=True)


# ---------------------------------------------------------------- Index im Arbeitsspeicher
def clean_limit(value, default: int = DEFAULT_LIMIT) -> int:
    """Höchstzahl der Chats im Index (0 = kein Index)."""
    try:
        n = int(value)
    except (TypeError, ValueError):
        return default
    return max(0, min(n, MAX_LIMIT))


class ChatIndex:
    """Gefaltete Chattexte im Arbeitsspeicher, je Person; Höchstzahl für alle zusammen.

    Ablauf je Suche: ``plan`` (was fehlt oder sich geändert hat, macht Platz), dann die fehlenden Chats lesen und
    mit ``put`` ablegen, dann ``docs`` – eine Momentaufnahme, die man ohne Sperre in einem Thread durchsuchen kann.
    Voll wird der Platz von der Person, die gerade sucht: Andere Personen fallen heraus, die am längsten nicht
    gesucht haben zuerst. Mehr Chats als die Höchstzahl hat eine Person, kommen nur ihre jüngsten hinein.
    """

    def __init__(self, limit: int = DEFAULT_LIMIT, clock=time.monotonic):
        self.limit = clean_limit(limit)
        self.clock = clock
        self._users: OrderedDict[str, dict[str, Doc]] = OrderedDict()   # zuletzt genutzt hinten
        self._used: dict[str, float] = {}

    @property
    def enabled(self) -> bool:
        return self.limit > 0

    def _count(self, skip: str | None = None) -> int:
        return sum(len(d) for uid, d in self._users.items() if uid != skip)

    def plan(self, uid: str, metas: list[dict]) -> tuple[list[str], int]:
        """Welche Chats gelesen werden müssen; dazu, wie viele die Person im Index hat (ihre jüngsten).

        ``metas`` sind die Kurzfassungen aller Chats der Person. Chats, die es nicht mehr gibt oder die aus der
        Höchstzahl gefallen sind, fliegen hier heraus.
        """
        self.expire()
        if not self.enabled:
            self.drop(uid)
            return [], 0
        newest = sorted(metas, key=lambda c: c.get("updated") or 0, reverse=True)[:self.limit]
        want = {str(c.get("id")): c for c in newest if c.get("id")}
        docs = self._users.pop(uid, {})
        docs = {cid: d for cid, d in docs.items() if cid in want}
        self._users[uid] = docs
        self._used[uid] = self.clock()
        # Platz machen: andere Personen, die am längsten nicht gesucht haben, zuerst
        while self._count(skip=uid) + len(want) > self.limit:
            other = next((u for u in self._users if u != uid), None)
            if other is None:
                break
            self.drop(other)
        todo = [cid for cid, meta in want.items() if cid not in docs or docs[cid].sig != signature(meta)]
        return todo, len(want)

    def put(self, uid: str, chat: dict, meta: dict | None = None) -> None:
        self.put_doc(uid, make_doc(chat, meta))

    def put_doc(self, uid: str, doc: Doc) -> None:
        """Einen fertigen Eintrag ablegen (``make_doc`` läuft meist schon im Thread)."""
        if self.enabled and uid in self._users and doc.id:
            self._users[uid][doc.id] = doc

    def docs(self, uid: str, ids=None) -> list[Doc]:
        """Momentaufnahme der Einträge einer Person (optional nur diese Kennungen)."""
        d = self._users.get(uid) or {}
        if ids is None:
            return list(d.values())
        return [d[i] for i in ids if i in d]

    def drop(self, uid: str) -> None:
        self._users.pop(uid, None)
        self._used.pop(uid, None)

    def expire(self, now: float | None = None) -> int:
        """Personen ohne Suche seit ``IDLE_SECONDS`` herausnehmen. Zurück: so viele Chats fielen heraus."""
        now = self.clock() if now is None else now
        old = [u for u, t in self._used.items() if now - t > IDLE_SECONDS]
        n = 0
        for u in old:
            n += len(self._users.get(u) or {})
            self.drop(u)
        return n

    def trim(self) -> int:
        """Auf die Höchstzahl kürzen (Knopf „Jetzt aufräumen“): erst Leerlauf, dann die am längsten
        nicht Suchenden, zuletzt die ältesten Chats der zuletzt suchenden Person. Zurück: so viele fielen heraus."""
        n = self.expire()
        while self._users and self._count() > self.limit and len(self._users) > 1:
            u = next(iter(self._users))
            n += len(self._users[u])
            self.drop(u)
        if self._users and self._count() > self.limit:
            u = next(iter(self._users))
            docs = self._users[u]
            keep = sorted(docs.values(), key=lambda d: d.updated or 0, reverse=True)[:self.limit]
            n += len(docs) - len(keep)
            if keep:
                self._users[u] = {d.id: d for d in keep}
            else:
                self.drop(u)
        return n

    def clear(self) -> int:
        n = self._count()
        self._users.clear()
        self._used.clear()
        return n

    def stats(self) -> dict:
        """Belegung für den Admin: Chats, Personen, ungefähre Größe in Bytes, Höchstzahl."""
        self.expire()
        size = sum(d.size for docs in self._users.values() for d in docs.values())
        return {"chats": self._count(), "people": len(self._users), "bytes": size, "limit": self.limit,
                "idle_minutes": IDLE_SECONDS // 60}

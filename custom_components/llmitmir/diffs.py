"""Code-Änderungen als Diff: welche Dateien ein Werkzeugschritt und eine Antwort geändert haben (ohne Home Assistant).

Erfasst werden die ``code_*``-Werkzeuge (GitLab, Nextcloud; auch Konfliktkopien und Verschieben) und Textdateien, die
ein Werkzeug im Arbeitsbereich des Chats ablegt (``chatfiles.save``). Je Datei merkt sich ein ``Collector`` die Fassung
vor der ersten und nach der letzten Änderung – einer je Werkzeugaufruf, einer je Lauf.

Daraus entstehen zwei Felder, die nur das Panel liest und die nie an ein Modell gehen:

- ``diff`` am Werkzeugschritt: was dieser Schritt geändert hat,
- ``changes`` an der Antwort: was die ganze Antwort geändert hat (erste gegen letzte Fassung je Datei).

Beide haben dieselbe Form (``entries``): ``{"dateien": [...], "plus", "minus"}``, je Datei Status, Zeilen +/− und die
Diff-Zeilen im Format der Änderungskarten (``[op, text]``, ``"…"`` = ausgelassene unveränderte Zeilen). Es gibt keine
eigene Ablage: Die Felder liegen an der Nachricht und verschwinden mit dem Chat. Die Grenzen unten halten sie klein.
"""
from __future__ import annotations

import difflib
from typing import Any

from .codeenv import is_text

TEXT_MAX = 300_000     # Bytes je Fassung, die als Text verglichen wird
LINES_MAX = 20_000     # mehr Zeilen je Fassung: kein Zeilenvergleich (Laufzeit), nur „zu groß“
ROWS_FILE = 400        # Diff-Zeilen je Datei, darüber gekürzt (die Zahlen +/− bleiben vollständig)
ROWS_TOTAL = 2000      # Diff-Zeilen je Schritt bzw. Antwort
FILES_MAX = 60         # Dateien je Schritt bzw. Antwort, der Rest zählt nur in der Summe
CONTEXT = 3            # unveränderte Zeilen um jede Änderung

WORKSPACE = "Arbeitsbereich"
NEW, CHANGED, DELETED, MOVED = "neu", "geaendert", "geloescht", "verschoben"


def textual(data: bytes) -> bool:
    """Als Text vergleichbar: UTF-8 und nicht größer als ``TEXT_MAX``."""
    return len(data) <= TEXT_MAX and is_text(data)


def snapshot(data: bytes | int | None) -> dict | None:
    """Eine Fassung: ``{"text"}``, ``{"size"}`` (binär oder zu groß) oder None (die Datei gibt es nicht).

    Eine Zahl statt Bytes heißt: Die Datei gibt es mit dieser Größe, gelesen wurde sie nicht."""
    if data is None:
        return None
    if isinstance(data, int) and not isinstance(data, bool):
        return {"size": data}
    data = bytes(data)
    if textual(data):
        return {"text": data.decode("utf-8", "replace")}
    return {"size": len(data), "bin": True}


def _same(a: dict | None, b: dict | None) -> bool:
    if a is None or b is None:
        return a is b
    return "text" in a and "text" in b and a["text"] == b["text"]


class Collector:
    """Je Datei die Fassung vor der ersten und nach der letzten Änderung."""

    def __init__(self) -> None:
        self.files: dict[tuple[str, str], dict] = {}

    def add(self, ordner: str, pfad: str, before: bytes | int | None, after: bytes | int | None) -> None:
        cur = self.files.get((ordner, pfad))
        if cur is None:
            self.files[(ordner, pfad)] = {"ordner": ordner, "pfad": pfad, "vorher": snapshot(before), "nachher": snapshot(after)}
            return
        if cur.pop("nur_verschoben", False):  # erst verschoben, dann geändert: vorher = Inhalt beim Verschieben
            cur["vorher"] = snapshot(before)
        cur["nachher"] = snapshot(after)

    def moved(self, ordner: str, von: str, nach: str) -> None:
        """Im selben Lauf schon geändert: unter dem neuen Namen weiterführen, sonst eine reine Umbenennung."""
        old = self.files.pop((ordner, von), None)
        if old is None:
            old = {"ordner": ordner, "pfad": nach, "vorher": None, "nachher": None, "nur_verschoben": True}
        elif old["vorher"] is None and not old.get("nur_verschoben"):  # im selben Lauf angelegt: bleibt eine neue Datei, nur woanders
            old["pfad"] = nach
            self.files[(ordner, nach)] = old
            return
        old["pfad"] = nach
        old.setdefault("von", von)
        self.files[(ordner, nach)] = old

    def records(self) -> list[dict]:
        """Was sich wirklich geändert hat: Hin und zurück, angelegt und wieder gelöscht fallen weg."""
        return [dict(r) for r in self.files.values() if r.get("von") or r.get("nur_verschoben") or not _same(r["vorher"], r["nachher"])]


def status(rec: dict) -> str:
    if rec.get("nur_verschoben"):
        return MOVED
    if rec.get("vorher") is None:
        return NEW
    if rec.get("nachher") is None:
        return DELETED
    return MOVED if rec.get("von") and _same(rec["vorher"], rec["nachher"]) else CHANGED


def _lines(snap: dict | None) -> list[str] | None:
    if snap is None:
        return []
    return snap["text"].splitlines() if "text" in snap else None


def line_diff(a: list[str], b: list[str], context: int = CONTEXT) -> tuple[list[list], int, int]:
    """Diff-Zeilen und die Zahl der hinzugefügten und entfernten Zeilen.

    Zeilen: ``[" ", text]`` gleich, ``["-", text]`` entfernt, ``["+", text]`` neu, ``["…", n]`` n unveränderte Zeilen
    ausgelassen – dasselbe Format wie die Änderungskarten (``changes.line_diff``)."""
    out: list[list] = []
    plus = minus = 0
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            same = a[i1:i2]
            head = context if out else 0
            tail = context if i2 < len(a) or j2 < len(b) else 0
            if len(same) > head + tail + 1:  # eine einzelne Zeile zeigen statt „1 ausgelassen“
                out += [[" ", x] for x in same[:head]]
                out.append(["…", len(same) - head - tail])
                out += [[" ", x] for x in same[len(same) - tail:]] if tail else []
            else:
                out += [[" ", x] for x in same]
            continue
        minus += i2 - i1
        plus += j2 - j1
        out += [["-", x] for x in a[i1:i2]]
        out += [["+", x] for x in b[j1:j2]]
    return out, plus, minus


def entry(rec: dict, rows_max: int = ROWS_FILE) -> dict:
    """Eine Datei für die Ansicht: Status, +/−, Diff-Zeilen – oder ``grund`` (``bin``, ``gross``), warum es keine gibt."""
    out: dict[str, Any] = {"ordner": rec["ordner"], "pfad": rec["pfad"], "status": status(rec), "plus": 0, "minus": 0}
    if rec.get("von"):
        out["von"] = rec["von"]
    if rec.get("nur_verschoben"):
        return out
    a, b = rec.get("vorher"), rec.get("nachher")
    la, lb = _lines(a), _lines(b)
    if la is None or lb is None:
        out["grund"] = "bin" if any(s and s.get("bin") for s in (a, b)) else "gross"
        out["groesse"] = [None if s is None else s.get("size", len(s.get("text", "").encode())) for s in (a, b)]
        return out
    if len(la) > LINES_MAX or len(lb) > LINES_MAX:
        out.update(grund="gross", plus=max(0, len(lb) - len(la)), minus=max(0, len(la) - len(lb)))
        return out
    rows, out["plus"], out["minus"] = line_diff(la, lb)
    if len(rows) > rows_max:
        rows, out["gekuerzt"] = rows[:rows_max], True
    if rows:
        out["rows"] = rows
    return out


def entries(records: list[dict]) -> dict | None:
    """Übersicht für einen Schritt oder eine Antwort; None = nichts geändert."""
    if not records:
        return None
    files: list[dict] = []
    plus = minus = 0
    budget = ROWS_TOTAL
    for rec in records:
        e = entry(rec, min(ROWS_FILE, budget))
        plus, minus = plus + e["plus"], minus + e["minus"]
        if len(files) >= FILES_MAX:
            continue
        budget -= len(e.get("rows") or [])
        files.append(e)
    out: dict[str, Any] = {"dateien": files, "plus": plus, "minus": minus}
    if len(records) > len(files):
        out["mehr"] = len(records) - len(files)
    return out


# ------------------------------------------------------------------ Anbindung an den Werkzeugaufruf
def note(ctx: Any, ordner: str, pfad: str, before: bytes | int | None, after: bytes | int | None) -> None:
    """Änderung einer Datei vormerken – im Schritt (``ctx.diff_step``) und im Lauf (``ctx.diffs``)."""
    for col in (getattr(ctx, "diff_step", None), getattr(ctx, "diffs", None)):
        if isinstance(col, Collector):
            col.add(ordner, pfad, before, after)


def note_moved(ctx: Any, ordner: str, von: str, nach: str) -> None:
    for col in (getattr(ctx, "diff_step", None), getattr(ctx, "diffs", None)):
        if isinstance(col, Collector):
            col.moved(ordner, von, nach)

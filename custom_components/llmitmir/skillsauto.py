"""Standard-Skills und fest geladene Skills eines Chats (ADR-0022, ohne Home Assistant, getestet).

Skills lädt das Modell sonst selbst bei Bedarf (``skill_load``). Zusätzlich gibt es:

- **global** ``settings["skills_auto"]``: Skills, die in jedem neuen Chat geladen sind (Einstellungen → Plugins → Skills),
- **je Projekt** ``project["skills"]`` (verfügbar – stehen im Verzeichnis oben, mit ``skills_only`` als einzige) und
  ``project["skills_auto"]`` (bei jedem neuen Chat des Projekts geladen),
- **je Chat** ``chat["skills_loaded"]``: beim Anlegen aus global und Projekt gefüllt, mit ``/skill`` erweiterbar. Der Text
  dieser Skills steht bei jeder Anfrage im Systemprompt – begrenzt auf ``MAX_SKILLS`` Skills und ``MAX_CHARS`` Zeichen.

Welche Skills ein Lauf überhaupt nutzen darf (Projekt, intern/extern, Verbindungen, Prüfung), entscheidet weiter der Lauf
(``Agent.allowed_skills``, ``skillcheck.usable``); dieses Modul bekommt das Ergebnis als ``ok``.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable

MAX_SKILLS = 5
MAX_CHARS = 30_000
MAX_IDS = 50  # so viele Ids merkt sich ein Chat, ein Projekt oder die Einstellung höchstens


def clean_ids(raw: object, skills: dict) -> list[str]:
    """Ids bekannter Skills, ohne Doppelte, in der gegebenen Reihenfolge (Eingaben aus dem Panel)."""
    out: list[str] = []
    for x in raw if isinstance(raw, list | tuple) else []:
        sid = str(x or "")
        if sid in skills and sid not in out:
            out.append(sid)
    return out[:MAX_IDS]


def initial(settings: dict | None, project: dict | None, skills: dict) -> list[str]:
    """Geladene Skills eines neuen Chats: erst die des Projekts, dann die globalen (ohne Doppelte)."""
    ids = list((project or {}).get("skills_auto") or []) + list((settings or {}).get("skills_auto") or [])
    return clean_ids(ids, skills)


def toggle(loaded: Iterable[str], sid: str, on: bool) -> list[str]:
    """Einen Skill in die Liste aufnehmen (hinten) oder herausnehmen."""
    cur = [x for x in loaded if x != sid]
    return (cur + [sid])[:MAX_IDS] if on else cur


def pick(loaded: Iterable[str], skills: dict, ok: Callable[[dict], bool]) -> tuple[list[dict], list[dict]]:
    """(geladen, übersprungen): Skills in Reihenfolge, solange ``MAX_SKILLS`` und ``MAX_CHARS`` reichen.

    Nicht erlaubte oder unbekannte Skills fallen still heraus (``ok`` = darf dieser Lauf ihn nutzen); was die Grenzen
    sprengt, kommt in ``übersprungen`` und bleibt für das Modell im Verzeichnis (``skill_load``)."""
    got: list[dict] = []
    skipped: list[dict] = []
    used = 0
    for sid in dict.fromkeys(loaded):
        s = skills.get(sid)
        if not s or not ok(s):
            continue
        n = len(text(s))
        if len(got) >= MAX_SKILLS or used + n > MAX_CHARS:
            skipped.append(s)
            continue
        got.append(s)
        used += n
    return got, skipped


def text(s: dict) -> str:
    """Ein geladener Skill im Systemprompt: Name, Beschreibung, Anleitung."""
    desc = str(s.get("description") or "").strip()
    return f"### {s.get('name', '')}\n" + (f"{desc}\n\n" if desc else "") + str(s.get("body") or "").strip()


def block(got: list[dict], skipped: list[dict]) -> str:
    """Abschnitt „Geladene Skills“ des Systemprompts (leer, wenn nichts geladen ist)."""
    if not got:
        return ""
    head = ("## Geladene Skills\nDiese Skills sind für diesen Chat schon geladen – du musst sie nicht mit `skill_load` "
            "holen. Halte dich an sie, wenn es um ihr Thema geht. Ihre Dateien liest du mit `skill_file`.")
    tail = ("\n\nNicht mehr hineingepasst (bei Bedarf mit `skill_load` laden): "
            + ", ".join(f"„{s.get('name', '')}“" for s in skipped)) if skipped else ""
    return head + "\n\n" + "\n\n".join(text(s) for s in got) + tail


def index_order(skills: list[dict], project: dict | None) -> list[tuple[dict, bool]]:
    """Skill-Verzeichnis: (Skill, für dieses Projekt) – die Skills des Projekts zuerst, sonst in der gegebenen Reihenfolge."""
    mine = set((project or {}).get("skills") or [])
    return [(s, True) for s in skills if s.get("id") in mine] + [(s, False) for s in skills if s.get("id") not in mine]

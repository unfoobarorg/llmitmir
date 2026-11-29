"""Warteschlange eines Chats: was während eines Laufs ankommt (rein, unit-getestet).

In einen Chat, der gerade arbeitet, kommen zwei Arten von Einträgen:

- **Zwischenprompts** der Person (``role: "user"``),
- **Meldungen** seiner Unterchats (``role: "sub_result"``): fertig, Grenze, Fehler, Rückfrage oder ein Nachtrag
  aus einem von Hand abgezweigten Unterchat.

Beide stehen in derselben Reihe (``chat["queued"]``, der Name bleibt für ältere Chats und die Oberfläche) und werden
gleich behandelt: In der Expertenansicht kommen sie **zwischen zwei Schritten** in den Lauf (nach einem
Werkzeugergebnis, vor dem nächsten Modellaufruf). Das laufende Modell ordnet jeden Eintrag mit dem Werkzeug
``zwischenprompt_einordnen`` ein:

- ``eingebaut``: passt in die laufende Aufgabe,
- ``geaendert``: ändert die Aufgabe, das Modell richtet sich neu aus,
- ``danach``: eigene Sache, kommt nach der laufenden Aufgabe dran. Bei Unsicherheit immer ``danach``.

Die Entscheidung steht an der Nachricht (``zwischen``) und erscheint in der Oberfläche als graue Zeile mit Icon.
Ordnet das Modell einen Eintrag nicht ein, gilt er als ``danach``.

Dieses Modul kennt Home Assistant nicht, damit es sich direkt testen lässt.
"""
from __future__ import annotations

from typing import Any, Iterable

EINGEBAUT = "eingebaut"
GEAENDERT = "geaendert"
DANACH = "danach"
ARTEN = (EINGEBAUT, GEAENDERT, DANACH)

PERSON = "person"      # Zwischenprompt der Person
MELDUNG = "meldung"    # Meldung eines Unterchats, den das Modell gestartet hat
NACHTRAG = "nachtrag"  # Nachtrag aus einem von Hand abgezweigten Unterchat

SATZ_MAX = 240
FALLBACK_SATZ = "Zurückgestellt (keine Einordnung)."
TOOL = "zwischenprompt_einordnen"


def kind(entry: dict | None) -> str:
    """Art eines Eintrags: Zwischenprompt, Meldung oder Nachtrag."""
    e = entry or {}
    if e.get("role") == "sub_result":
        return NACHTRAG if e.get("nachtrag") else MELDUNG
    return PERSON


def needs_action(entry: dict | None) -> bool:
    """„Braucht Aktion“: eine Rückfrage eines Unterchats – dort steht die Arbeit still, bis jemand antwortet."""
    e = entry or {}
    return kind(e) == MELDUNG and bool(e.get("rueckfrage"))


def ordered(entries: Iterable[dict] | None) -> list[dict]:
    """Reihenfolge, in der das Modell die Einträge sieht: erst Rückfragen von Unterchats, dann alles nach Eingang."""
    items = list(entries or [])
    return sorted(items, key=lambda e: (0 if needs_action(e) else 1, float(e.get("created") or 0)))


def needs_run(entries: Iterable[dict] | None) -> bool:
    """Startet der Eintrag einen Lauf, wenn der Chat ruht? Nachträge von Hand abgezweigter Unterchats nicht."""
    return any(kind(e) != NACHTRAG for e in entries or [])


def split_leading_nachtraege(entries: list[dict] | None) -> tuple[list[dict], list[dict]]:
    """Nachträge am Anfang der Reihe gehören einfach in den Verlauf (kein Lauf); ab dem ersten anderen Eintrag bleibt
    die Reihenfolge, wie sie ist."""
    items = list(entries or [])
    n = 0
    while n < len(items) and kind(items[n]) == NACHTRAG:
        n += 1
    return items[:n], items[n:]


def _label(entry: dict) -> str:
    k = kind(entry)
    if k == PERSON:
        return "Nachricht der Person"
    title = entry.get("title") or "Unterchat"
    if needs_action(entry):
        return f"Rückfrage aus Unterchat ›{title}‹ (id {entry.get('sub_id')})"
    return f"{'Nachtrag' if k == NACHTRAG else 'Meldung'} aus Unterchat ›{title}‹ (id {entry.get('sub_id')})"


def hint(entries: Iterable[dict] | None) -> str:
    """Hinweis an das Modell, wenn an einer Schrittgrenze Einträge dazukommen (sie stehen dann schon im Verlauf)."""
    items = list(entries or [])
    if not items:
        return ""
    lines = "\n".join(f"- `{e.get('id')}`: {_label(e)}" for e in items)
    return ("[LLMitMir] Während du gearbeitet hast, kam Neues dazu (steht jetzt oben im Verlauf):\n" + lines + "\n"
            f"Ordne jeden Eintrag mit `{TOOL}` ein – zusammen mit deinem nächsten Werkzeug, nicht als eigener Schritt: "
            "`eingebaut` (passt in die laufende Aufgabe, du berücksichtigst es jetzt), `geaendert` (ändert die Aufgabe, "
            "du richtest dich neu aus) oder `danach` (eigene Sache, du erledigst sie nach der laufenden Aufgabe). "
            "Unsicher → `danach`. Der Satz ist für die Person: kurz, in ihrer Sprache, z. B. „Ich nehme Berlin statt "
            "Hamburg.“ Rückfragen von Unterchats beantwortest du mit `unterchat_nachricht`.")


def decision(art: Any, satz: Any, at: float = 0, auto: bool = False) -> dict | None:
    """Die Entscheidung zu einem Eintrag (``msg["zwischen"]``), oder None bei ungültiger Art."""
    a = str(art or "").strip().lower().replace("ä", "ae")
    if a not in ARTEN:
        return None
    s = " ".join(str(satz or "").split())
    if len(s) > SATZ_MAX:
        s = s[:SATZ_MAX].rstrip() + " …"
    out = {"art": a, "satz": s, "offen": a == DANACH}
    if at:
        out["at"] = at
    if auto:
        out["auto"] = True
    return out


def fallback(at: float = 0) -> dict:
    """Das Modell hat einen Eintrag nicht eingeordnet: zurückstellen."""
    return decision(DANACH, FALLBACK_SATZ, at, auto=True) or {}


def undecided(messages: list[dict] | None, ids: Iterable[str]) -> list[dict]:
    """Die Nachrichten mit diesen IDs, die noch keine Entscheidung haben."""
    want = set(ids)
    return [m for m in messages or [] if m.get("id") in want and not m.get("zwischen")]


def open_later(messages: list[dict] | None) -> list[dict]:
    """Zurückgestellte Einträge, die noch nicht drangekommen sind."""
    return [m for m in messages or [] if (m.get("zwischen") or {}).get("offen")]


def later_hint(messages: list[dict]) -> str:
    """Erinnerung am Ende der Aufgabe: jetzt die zurückgestellten Einträge erledigen."""
    if not messages:
        return ""
    lines = "\n".join(f"- `{m.get('id')}`: {_label(m)}" for m in messages)
    return ("[LLMitMir] Die laufende Aufgabe ist erledigt. Jetzt kommen die zurückgestellten Einträge dran (sie stehen "
            "oben im Verlauf):\n" + lines + "\nErledige sie der Reihe nach und antworte der Person darauf.")

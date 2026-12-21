"""GitLab-Projektauswahl eines Zugangs (HA-frei, getestet in tests/test_gitlabprojects.py).

Die Person wählt aus den Projekten ihres Tokens die aus, die LLMitMir nutzen darf. Die Auswahl steht am Zugang
(``cred["projects"]``, Liste aus ``{"id", "path", "name"}``). **Leere Auswahl = alle Projekte des Tokens** (so verhalten
sich bestehende Zugänge unverändert); sobald mindestens ein Projekt gewählt ist, gilt nur noch die Auswahl.
Durchgesetzt wird sie in den Code-Werkzeugen (``tools/code.py``) und in ``codeenv.clean_env``.
"""
from __future__ import annotations

import json
import re
from typing import Any

MAX_PROJECTS = 200  # wie bei den Matrix-Räumen: Obergrenze der Auswahl
PER_PAGE = 50
MAX_PAGE = 1000
MAX_BODY = 2_000_000  # Antwort einer Seite, größer wird nicht gelesen

_PATH = re.compile(r"[A-Za-z0-9_.\-/]{1,255}")


def selection(cred: dict) -> list[dict]:
    """Die gespeicherte Auswahl eines Zugangs (leer = keine Einschränkung)."""
    return [p for p in (cred.get("projects") or []) if isinstance(p, dict) and p.get("path")]


def restricted(cred: dict) -> bool:
    return bool(selection(cred))


def clean_selection(items: Any) -> list[dict]:
    """Auswahl aus der Oberfläche prüfen und kürzen: je Projekt Nummer und Pfad, ohne Doppelte, höchstens MAX_PROJECTS."""
    if not isinstance(items, list):
        raise ValueError("Die Auswahl muss eine Liste sein.")
    out: dict[str, dict] = {}
    for it in items:
        if not isinstance(it, dict):
            raise ValueError("Ungültiger Eintrag in der Auswahl.")
        path = str(it.get("path") or "").strip().strip("/")
        if not _PATH.fullmatch(path):
            raise ValueError("Ungültiger Projektpfad in der Auswahl.")
        try:
            pid = int(it.get("id"))
        except (TypeError, ValueError):
            raise ValueError("Ungültige Projektnummer in der Auswahl.") from None
        out.setdefault(path.casefold(), {"id": pid, "path": path, "name": str(it.get("name") or path)[:200]})
    if len(out) > MAX_PROJECTS:
        raise ValueError(f"Höchstens {MAX_PROJECTS} Projekte auswählen.")
    return list(out.values())


def allows(cred: dict, projekt: str) -> bool:
    """Darf LLMitMir dieses Projekt (Pfad ``gruppe/repo`` oder Nummer) mit dem Zugang nutzen?"""
    sel = selection(cred)
    if not sel:
        return True
    p = str(projekt or "").strip().strip("/")
    if p.isdigit():
        return any(str(x.get("id")) == p for x in sel)
    return any(str(x["path"]).casefold() == p.casefold() for x in sel)


def denied_message(cred: dict, projekt: str) -> str:
    return (f"Das GitLab-Projekt „{projekt}“ ist für den Zugang „{cred.get('name')}“ nicht freigegeben. Die Person wählt die "
            "freigegebenen Projekte unter Plugins → Konnektoren (Karte des Zugangs → Projekte).")


def check(cred: dict, projekt: str) -> None:
    if not allows(cred, projekt):
        raise PermissionError(denied_message(cred, projekt))


def query(page: int, search: str) -> dict:
    """Parameter der API-Anfrage ``GET /projects``: nur Projekte, in denen das Token Mitglied ist."""
    page = max(1, min(int(page or 1), MAX_PAGE))
    q = {"membership": "true", "simple": "true", "per_page": PER_PAGE, "page": page, "order_by": "last_activity_at"}
    s = str(search or "").strip()[:100]
    if s:
        q["search"] = s
    return q


def parse_page(body: bytes, headers: Any, page: int, selected: list[dict] | None = None) -> dict:
    """Eine Seite der Projektliste für die Oberfläche: ``items`` und ``next`` (nächste Seite oder None)."""
    try:
        data = json.loads(body or b"[]")
    except ValueError as e:
        raise ValueError("GitLab hat keine lesbare Projektliste geschickt.") from e
    if not isinstance(data, list):
        raise ValueError("GitLab hat keine Projektliste geschickt – ist die Adresse die einer GitLab-Instanz?")
    sel = {str(x["path"]).casefold() for x in selected or []}
    items = [{"id": p.get("id"), "path": p.get("path_with_namespace"),
              "name": p.get("name_with_namespace") or p.get("name") or p.get("path_with_namespace"),
              "selected": str(p.get("path_with_namespace") or "").casefold() in sel}
             for p in data if isinstance(p, dict) and p.get("id") is not None and p.get("path_with_namespace")]
    nxt = None
    try:
        h = (headers or {}).get("X-Next-Page") if hasattr(headers, "get") else None
        if h and str(h).isdigit():
            nxt = int(h)
    except (TypeError, ValueError):
        nxt = None
    if nxt is None and len(data) >= PER_PAGE and not (headers and hasattr(headers, "get") and headers.get("X-Next-Page") is not None):
        nxt = page + 1  # Instanz ohne Kopfzeile: volle Seite heißt vielleicht mehr
    return {"items": items, "next": nxt}


def http_message(status: int) -> str:
    return {401: "GitLab hat den Token abgelehnt (abgelaufen, zurückgezogen oder falsch kopiert?).",
            403: "Der Token darf die Projektliste nicht lesen (er braucht mindestens „read_api“).",
            404: "Die Adresse antwortet nicht wie ein GitLab – bitte die Adresse des Zugangs prüfen."}.get(
        status, f"GitLab antwortet mit HTTP {status}.")

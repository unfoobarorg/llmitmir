"""Grundlegende Zugangsprobleme eines Werkzeugaufrufs – typisiert, damit die Oberfläche nicht am Text raten muss.

Scheitert ein Werkzeug, weil ein Zugang gesperrt ist (Matrix nach einem Neustart), die Anmeldung abgelaufen oder ungültig
ist, der Server drosselt oder der Admin den Zugang bzw. Konnektor gesperrt hat, bekommt der Schritt im Chat ein Feld
``problem``: ``{"kind", "cred_id", "cred", "cred_type", "connector_id", "at"}``, bei Drosselung dazu ``wait``/``until``.
Die Oberfläche zeigt daraus eine Hinweisleiste über dem Eingabefeld und den Grund in der Kopfzeile des Schritts.

Wer den Grund kennt, meldet ihn mit :func:`report` – tief im Aufruf (Tresor, Token-Erneuerung, Exchange-Drosselung),
ohne den Fehlertext für das Modell zu ändern. agent.py öffnet je Werkzeugaufruf mit :func:`start` einen Meldeplatz
(wie ``ews.STATS``) und entscheidet am Ende mit :func:`classify`. Ohne offenen Meldeplatz ist :func:`report` wirkungslos
(z. B. bei der Geräte-Anmeldung auf der Konnektorseite). Ohne Home Assistant testbar (tests/test_credproblem.py).
"""
from __future__ import annotations

import contextvars
from typing import Any, Iterable

LOCKED, AUTH, THROTTLED, BLOCKED = "locked", "auth", "throttled", "blocked"
KINDS = (LOCKED, AUTH, THROTTLED, BLOCKED)

_SLOT: contextvars.ContextVar[dict | None] = contextvars.ContextVar("llmitmir_cred_problem", default=None)


def start() -> contextvars.Token:
    """Meldeplatz für einen Werkzeugaufruf öffnen. Rückgabe an :func:`finish` geben."""
    return _SLOT.set({})


def finish(token: contextvars.Token) -> dict | None:
    """Meldeplatz schließen; liefert die zuletzt gemeldete Ursache (oder None)."""
    slot = _SLOT.get()
    _SLOT.reset(token)
    return (slot or {}).get("problem")


def report(kind: str, cred_id: str | None = None, wait: float | None = None) -> None:
    """Ursache melden. ``cred_id`` fehlt, wo der Code den Zugang nicht kennt (Exchange) – dann nimmt :func:`classify`
    den Zugang aus den Argumenten des Aufrufs. Die letzte Meldung gilt."""
    slot = _SLOT.get()
    if slot is None or kind not in KINDS:
        return
    slot["problem"] = {"kind": kind, "cred_id": cred_id, "wait": wait}


def build(kind: str, cred: dict, at: float, wait: float | None = None) -> dict:
    out: dict[str, Any] = {"kind": kind, "cred_id": cred.get("id"), "cred": cred.get("name") or "",
                           "cred_type": cred.get("type") or "", "connector_id": cred.get("connector_id") or None,
                           "at": at}
    if kind == THROTTLED and wait:
        out["wait"] = round(float(wait))
        out["until"] = round(at + float(wait), 3)
    return out


def _find(creds: dict[str, dict], name_or_id: str) -> dict | None:
    if not name_or_id:
        return None
    if name_or_id in creds:
        return creds[name_or_id]
    low = str(name_or_id).strip().casefold()
    return next((c for c in creds.values() if str(c.get("name", "")).casefold() == low), None)


def classify(reported: dict | None, *, status: str, names: Iterable[str], all_creds: dict[str, dict],
             blocked_ids: Iterable[str], auth_error: bool, at: float) -> dict | None:
    """Das Problem eines fehlgeschlagenen Aufrufs – oder None, wenn es kein grundlegendes Zugangsproblem ist.

    Reihenfolge: gemeldete Ursache (der Code wusste es) → Zugang aus den Argumenten, den der Admin sperrt (Konnektor aus,
    Person nicht freigegeben, zentrale Zugänge nicht erlaubt) → abgelehnte Anmeldung (``auth_error``, erkannt wie bisher
    für die rote Markierung in der Zugangsliste). Ohne zuordenbaren Zugang: None – der Hinweis braucht einen Zugang.
    """
    if status != "error":
        return None
    named = [c for n in sorted(set(names)) if (c := _find(all_creds, n))]
    if reported:
        cred = all_creds.get(reported.get("cred_id") or "") or (named[0] if named else None)
        return build(reported["kind"], cred, at, reported.get("wait")) if cred else None
    blocked = set(blocked_ids)
    if hit := next((c for c in named if c.get("id") in blocked), None):
        return build(BLOCKED, hit, at)
    if auth_error and named:
        return build(AUTH, named[0], at)
    return None

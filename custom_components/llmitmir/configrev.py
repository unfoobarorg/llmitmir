"""Auto-Save: Versionen je Bereich bzw. Objekt und heikle Änderungen erkennen – ohne Home Assistant testbar.

Seit Auto-Save speichert jede Seite oft und in kleinen Teilen. Damit sich zwei Admins (oder zwei Geräte derselben
Person) nicht still überschreiben, trägt jeder Bereich der Admin-Einstellungen und jedes gespeicherte Objekt eine
Versionsnummer. Wer mit einer veralteten Nummer speichert, bekommt einen Konflikt statt eines stillen Überschreibens.

Heikle Änderungen (Schlüssel, Löschen, gelockerter Schutz …) nimmt der Server nur mit ``confirmed`` an. Die Liste
steht nur hier; die Oberfläche fragt nach, wenn der Server „bitte bestätigen“ meldet.
"""

from __future__ import annotations

import time
from typing import Any

from . import automode as AM
from . import modelgroups as MG

REVISIONS = "revisions"  # Schlüssel in der Admin-Konfiguration: {Bereich: {"rev", "by", "at"}}
MASK = "•••"


class Conflict(ValueError):
    """Ein anderer Admin (oder ein anderes Gerät) hat den Stand inzwischen geändert."""

    def __init__(self, section: str, by: str = "", message: str = "", me: bool = False) -> None:
        self.section = section
        self.by = by
        if message:
            super().__init__(message)
            return
        if me:  # dieselbe Person in einem anderen Fenster oder auf einem anderen Gerät
            message = "Das wurde gerade in einem anderen Fenster geändert – neu geladen. Deine letzte Änderung ist nicht gespeichert."
        elif by:
            message = f"{by} hat das gerade geändert – neu geladen. Deine letzte Änderung ist nicht gespeichert."
        else:
            message = "Jemand hat das gerade geändert – neu geladen. Deine letzte Änderung ist nicht gespeichert."
        super().__init__(message)


class NeedsConfirm(ValueError):
    """Eine heikle Änderung kam ohne Bestätigung."""

    def __init__(self, what: list[str]) -> None:
        self.what = list(what)
        super().__init__("Bitte bestätigen: " + "; ".join(self.what))


# ----------------------------------------------------------------- Versionen

def rev(revs: dict | None, key: str) -> int:
    try:
        return int(((revs or {}).get(key) or {}).get("rev") or 0)
    except (TypeError, ValueError, AttributeError):
        return 0


def stale(revs: dict | None, base: dict | None, keys) -> list[str]:
    """Bereiche, deren Stand im Browser (``base``) nicht mehr der aktuelle ist. Ohne ``base`` (alte Oberfläche,
    Skripte) wird nicht geprüft – dann gilt wie bisher: der Letzte gewinnt."""
    if not isinstance(base, dict):
        return []
    out = []
    for k in keys:
        if k in base:
            try:
                b = int(base[k] or 0)
            except (TypeError, ValueError):
                b = -1
            if b != rev(revs, k):
                out.append(k)
    return out


def bump(revs: dict | None, keys, user_id: str, now: float | None = None) -> dict:
    """Neue Versionen für die geänderten Bereiche (gibt das neue Wörterbuch zurück)."""
    out = {k: dict(v) for k, v in (revs or {}).items() if isinstance(v, dict)}
    t = round(now if now is not None else time.time(), 3)
    for k in keys:
        out[k] = {"rev": rev(out, k) + 1, "by": user_id, "at": t}
    return out


def obj_stale(old: dict | None, base) -> bool:
    """Für einzelne Objekte (Projekt, Aufgabe, Skill, Zugang, Kachel): ``base`` ist die Version, die der Browser kennt.
    ``None`` = nicht prüfen (wie bisher)."""
    if base is None or old is None:
        return False
    try:
        return int(base) != int(old.get("rev") or 0)
    except (TypeError, ValueError):
        return True


def obj_bump(new: dict, old: dict | None, user_id: str) -> dict:
    new["rev"] = int((old or {}).get("rev") or 0) + 1
    new["changed_by"] = user_id
    return new


# ----------------------------------------------------------------- Zusammenfassen im Zugriffsprotokoll

class Coalescer:
    """Viele Auto-Saves desselben Admins im selben Bereich ergeben nicht je einen Eintrag: Der erste wird sofort
    protokolliert, weitere innerhalb von ``window`` Sekunden nur gezählt und am Ende als ein Eintrag mit Zähler."""

    def __init__(self, window: float = 60.0) -> None:
        self.window = window
        self._open: dict[Any, dict] = {}

    def hit(self, key, now: float) -> bool:
        """True = jetzt protokollieren (erster Eintrag), False = nur mitgezählt."""
        cur = self._open.get(key)
        if cur and now - cur["start"] < self.window:
            cur["count"] += 1
            return False
        self._open[key] = {"start": now, "count": 0}
        return True

    def due(self, now: float) -> list[tuple[Any, int]]:
        """Abgelaufene Fenster: (Schlüssel, Anzahl der nur gezählten Speichervorgänge) – nur die mit Zähler > 0."""
        out = []
        for key, cur in list(self._open.items()):
            if now - cur["start"] >= self.window:
                del self._open[key]
                if cur["count"]:
                    out.append((key, cur["count"]))
        return out


# ----------------------------------------------------------------- heikle Änderungen im Admin

def _secret_changed(new, old) -> bool:
    return new is not None and new != MASK and str(new or "").strip() != str(old or "")


def admin_sensitive(cfg: dict, c: dict, user_id: str) -> list[str]:
    """Welche der Änderungen in ``c`` (Teil von admin/save) eine Bestätigung brauchen (ADR „Auto-Save“).

    Heikel: Schlüssel ändern oder entfernen, Schlüsselmodus wechseln, Basis-URL des Hauptanbieters ändern, Löschen
    (Konnektor, Werkbank), Schutz lockern (interne Daten nicht mehr sperren, zentrale Systemzugänge erlauben) und sich
    selbst den Zugriff auf LLMitMir entziehen."""
    out: list[str] = []
    if "shared_key" in c and _secret_changed(c["shared_key"], cfg.get("shared_key")):
        out.append("gemeinsamen Schlüssel ersetzen" if c["shared_key"] else "gemeinsamen Schlüssel entfernen")
    if "shared_task_key" in c and _secret_changed(c["shared_task_key"], cfg.get("shared_task_key")):
        out.append("zentralen Aufgaben-Schlüssel ändern")
    if "user_keys" in c:
        old = cfg.get("user_keys") or {}
        if any(_secret_changed(v, old.get(uid)) for uid, v in (c["user_keys"] or {}).items()):
            out.append("Schlüssel einer Person ändern")
    if "key_mode" in c and c["key_mode"] != cfg.get("key_mode"):
        out.append("Art der API-Schlüssel wechseln")
    if "task_key_mode" in c and c["task_key_mode"] != cfg.get("task_key_mode"):
        if c["task_key_mode"] == "own" and cfg.get("shared_task_key"):
            out.append("zentralen Aufgaben-Schlüssel entfernen")
    if "provider" in c:
        nb = str((c["provider"] or {}).get("base_url") or "").rstrip("/")
        if nb != str((cfg.get("provider") or {}).get("base_url") or "").rstrip("/"):
            out.append("Basis-URL des Hauptanbieters ändern")
    if "providers" in c:
        old = {p.get("id"): p for p in cfg.get("providers") or []}
        if any(_secret_changed(p.get("key"), (old.get(p.get("id")) or {}).get("key")) for p in c["providers"] or []
               if "key" in p):
            out.append("Schlüssel eines Notfall-Anbieters ändern")
    if "code" in c:
        # LLMitMir Code: die Grenze je Datei ganz aufheben lockert den Schutz (große Dateien in Git, ADR-0016)
        nm, om = (c["code"] or {}).get("max_file_mb"), (cfg.get("code") or {}).get("max_file_mb", 50)
        if nm not in (None, "") and float(nm or 0) == 0 and float(om or 0) != 0:
            out.append("Grenze je Datei für Code aufheben")
    if "werkbank" in c:
        nw, ow = c["werkbank"] or {}, cfg.get("werkbank") or {}
        if ow.get("url") and not str(nw.get("url") or "").strip():
            out.append("die Werkbank entfernen")
        elif "token" in nw and _secret_changed(nw.get("token"), ow.get("token")):
            out.append("Token der Werkbank ändern")
    if "idm" in c and "bind_password" in (c["idm"] or {}):
        if _secret_changed(c["idm"]["bind_password"], (cfg.get("idm") or {}).get("bind_password")):
            out.append("Passwort des Verzeichnis-Kontos ändern")
    if "model_groups" in c:
        for name in MG.removed(cfg.get(MG.KEY), c["model_groups"]):
            out.append(f"Modellgruppe „{name}“ löschen")
    if "connectors" in c:
        new_ids = {k.get("id") for k in c["connectors"] or [] if isinstance(k, dict)}
        if any(k.get("id") not in new_ids for k in cfg.get("connectors") or []):
            out.append("Konnektor entfernen")
        from .connectors import AUD_ALL, audience

        old = {k.get("id"): k for k in cfg.get("connectors") or []}
        for k in c["connectors"] or []:
            if not isinstance(k, dict):
                continue
            before = old.get(k.get("id"))
            # neu angelegt: Voreinstellung „Nur diese Personen“ (connectors.new_audience) – „Alle“ nur ausdrücklich
            now_all = k.get("audience") == AUD_ALL if before is None else audience(k) == AUD_ALL
            if now_all and (before is None or audience(before) != AUD_ALL):
                out.append(f"Konnektor „{k.get('name') or '?'}“ für alle Personen freigeben")
    if "automode" in c and AM.loosened(cfg.get("automode"), c["automode"]):
        out.append("den Auto-Modus für weitere Personen erlauben")  # Schutz lockern (ADR 0012)
    if "connectors" in c and AM.mcp_auto_added(cfg.get("connectors"), c["connectors"]):
        out.append("MCP-Werkzeuge für den Auto-Modus freigeben")
    if "credentials_policy" in c:
        np_, op = c["credentials_policy"] or {}, cfg.get("credentials_policy") or {}
        if op.get("lock_chats", True) is not False and np_.get("lock_chats", True) is False:
            out.append("Chats mit internen Daten nicht mehr für externe Modelle sperren")
        if not op.get("allow_central") and np_.get("allow_central"):
            out.append("zentrale Systemzugänge erlauben")
    if "search" in c:
        from . import websearch as _ws  # erst hier: configrev bleibt ohne Abhängigkeit beim Import

        out += _ws.widened(cfg.get("search"), c["search"])
    if "allowed_users" in c:
        new = [str(u) for u in c["allowed_users"] or []]
        if new and user_id not in new and (not cfg.get("allowed_users") or user_id in cfg.get("allowed_users")):
            out.append("dir selbst den Zugriff auf LLMitMir entziehen")
    return out


# ----------------------------------------------------------------- heikle Änderungen der Personen (Paket 7b)

def _days(v) -> int:
    try:
        return max(0, int(v or 0))
    except (TypeError, ValueError):
        return 0


def shorter_retention(new, old) -> bool:
    """Aufbewahrung verkürzt (0 = unbegrenzt): ältere Chats würden dann gelöscht."""
    n, o = _days(new), _days(old)
    return n > 0 and (o == 0 or n < o)


RETENTION = "Chats früher löschen (kürzere Aufbewahrung)"


def settings_sensitive(cur: dict, s: dict) -> list[str]:
    """Persönliche Einstellungen: eigene Schlüssel ersetzen, Aufbewahrung verkürzen."""
    out = []
    if "own_key" in s and _secret_changed(s["own_key"], cur.get("own_key")):
        out.append("deinen API-Schlüssel ändern")
    if "own_task_key" in s and _secret_changed(s["own_task_key"], cur.get("own_task_key")):
        out.append("deinen Schlüssel für geplante Aufgaben ändern")
    if "retention_days" in s and shorter_retention(s["retention_days"], cur.get("retention_days")):
        out.append(RETENTION)
    if s.get("automode_new") is True and not cur.get("automode_new"):
        out.append("neue Code-Sessions im Auto-Modus starten")  # Schutz lockern (ADR 0012)
    return out


def project_sensitive(old: dict | None, p: dict) -> list[str]:
    """Projekt: Schutz lockern (externe Modelle, schreibende Aktionen ohne Nachfrage), Aufbewahrung verkürzen.
    Ein neues Projekt legt die Person ausdrücklich an – dafür keine Rückfrage."""
    if not old:
        return []
    out = []
    if old.get("no_external") and "no_external" in p and not p["no_external"]:
        out.append("„Nie an externe Modelle senden“ ausschalten")
    before = old.get("permissions") or {}
    if any(v == "allow" and before.get(k) != "allow" for k, v in (p.get("permissions") or {}).items()):
        out.append("eine schreibende Aktion ohne Nachfrage erlauben")
    if "retention_days" in p and shorter_retention(p["retention_days"], old.get("retention_days")):
        out.append(RETENTION)
    return out


def task_sensitive(old: dict | None, t: dict) -> list[str]:
    """Geplante Aufgabe: mehr Schreibrechte, im Notfall extern laufen. Neue Aufgaben nicht (ausdrücklich angelegt)."""
    if not old:
        return []
    out = []
    if "allow_write" in t and set(t.get("allow_write") or []) - set(old.get("allow_write") or []):
        out.append("der Aufgabe Schreibrechte geben")
    if t.get("external_fallback") and not old.get("external_fallback"):
        out.append("die Aufgabe im Notfall extern laufen lassen")
    return out


def credential_sensitive(old: dict | None, c: dict, secret_fields) -> list[str]:
    """Zugang: Passwort oder Token ersetzen, für externe Modelle freigeben. Neue Zugänge nicht (ausdrücklich angelegt)."""
    if not old:
        return []
    out = []
    secret = set(secret_fields or [])
    before = old.get("fields") or {}
    if any(k in secret and _secret_changed(v, before.get(k)) for k, v in (c.get("fields") or {}).items()):
        out.append("Passwort oder Token des Zugangs ersetzen")
    if c.get("external") and not old.get("external"):
        out.append("den Zugang für externe Modelle freigeben")
    return out

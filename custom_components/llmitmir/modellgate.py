"""Modellwahl nach Datenklasse (KI-Strategie P0.4, ADR-0024) – HA-frei.

Ab der Klasse ``intern`` läuft ein Chat nur mit einem lokalen Modell. ``extern`` und ``unklar`` (modellzulassung.py)
gelten gleich. Bei einem Verstoß wird **abgelehnt**, mit Grund; die Oberfläche bietet den Wechsel auf ein lokales Modell an.
Von selbst gewechselt wird nie, auch nicht, wenn ein Anbieter ausfällt.

**Klasse eines Chats** = die höchste berührte Klasse, aus

- der dauerhaften Marke am Chat und an seinem Hauptchat (``datalock.klasse_merken``, Teilaufgaben geben sie nach oben weiter),
- dem Projekt, in dem er gerade liegt,
- den Zugängen der Ordner einer Code-Session (deren ``CLAUDE.md`` liest der Lauf schon vor dem ersten Schritt),
- bei Läufen geplanter Aufgaben und Kacheln: der Klasse der Aufgabe (vom Projekt; ohne Projekt ``OHNE_KLASSE``),
- den Zugängen, die ein Werkzeug erfolgreich benutzt hat (Prüfpunkt ``nach_werkzeug``),
- eingebauten Quellen ohne eigene Klasse nach der Regel in quellenklasse.py (derselbe Prüfpunkt; Seitenabruf, Dashboards und
  das Nachschlagen melden sich über ``beruehrt``, noch bevor sie etwas zurückgeben),
- bei Läufen von Aufgaben und Kacheln: dem Ergebnis früherer Läufe, das im Auftrag steht (``aus_frueheren_laeufen``).

Ein Chat **ohne Projekt**, der noch nichts davon berührt hat, trägt
keine Klasse und ist frei. Die Regel steht nur in ``_live``. Hochgeladene Dateien fragt der Lauf vorher ab (dateifrage.py).

**Geltungsbereich** (ADR-0023): nur bei aktiver Gruppen-Policy. Ohne sie wird weder geprüft noch markiert. Bestehende
Chats bekommen ihre Klasse ab dem nächsten Lauf bzw. Werkzeugaufruf; alte Verläufe werden nicht durchsucht.

Angebunden über ``governance.PAKETE``. Weil Zusammenfassung, Titel, Notfallmodell und Wechsel von Hand nicht durch den
Prüfpunkt gehen, fragt ``Manager.chat_lock`` zusätzlich ``gruende``; so gelten dort dieselben Regeln.
"""
from __future__ import annotations

import time
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any

from . import codeenv as CE
from . import credentials as C
from . import datalock as DL
from . import datenklasse as DK
from . import quellenklasse as QK
from . import subchats as SC
from .const import KIND_TASK_RUN

NAME = "datenklasse"      # Name der Prüfung (Zugriffsprotokoll)
GRENZE = DK.INTERN        # ab dieser Klasse nur lokale Modelle

# Laufender Werkzeugaufruf {"werkzeug", "args", "ordner", "gemeldet"}: ``nach_werkzeug`` bekommt die Argumente nicht. Parallele
# Aufrufe laufen in eigenen asyncio-Tasks und damit in eigenen Kontexten, sie überschreiben sich also nicht.
_AUFRUF: ContextVar[dict | None] = ContextVar("llmitmir_modellgate_aufruf", default=None)


@dataclass(frozen=True)
class Stand:
    """Klasse eines Chats mit den Quellen (``art``, ``name``, ``klasse``). ``klasse`` None: noch nichts berührt."""

    klasse: str | None = None
    personenbezogen: bool = False
    quellen: list[dict] = field(default_factory=list)

    @property
    def nur_lokal(self) -> bool:
        return self.klasse is not None and DK.mindestens(self.klasse, GRENZE)


def _quelle(art: str, name: Any, klasse: str, pb: bool = False) -> dict:
    return {"art": art, "name": str(name or ""), "klasse": klasse, "personenbezogen": bool(pb)}


def _zugang(cred: dict, cfg: dict) -> dict:
    return _quelle(DL.Q_ZUGANG, cred.get("name") or cred.get("id"), DK.zugang_klasse(cred, cfg),
                   DK.zugang_personenbezogen(cred, cfg))


def _live(cfg: dict, meta: dict, chat: dict, root: dict | None) -> list[dict]:
    """Was ein Chat schon durch seinen Ort berührt: Projekt, Aufgabe, Ordner der Code-Session."""
    projekte = meta.get("projects") or {}
    out: list[dict] = []
    p = projekte.get(chat.get("project_id") or "")
    if p:
        out.append(_quelle(DL.Q_PROJEKT, p.get("name"), DK.projekt_klasse(p)))
    elif chat.get("kind") == KIND_TASK_RUN:
        out.append(_quelle(DL.Q_AUFGABE, chat.get("title"), DK.aufgabe_klasse({}, projekte)))
    return out + aus_ordnern(cfg, meta, chat, root)


def aus_ordnern(cfg: dict, meta: dict, chat: dict, root: dict | None) -> list[dict]:
    """Klassen der Ordner einer Code-Session; eine Teilaufgabe arbeitet in denen ihres Hauptchats."""
    ordner = [CE.env_of(chat, root), *CE.extras_of(chat, root)]
    return aus_zugaengen(cfg, meta, [str((e or {}).get("zugang") or "") for e in ordner])


def aus_argumenten(cfg: dict, meta: dict, args: dict | None) -> list[dict]:
    """Klassen der Zugänge, die ein Werkzeugaufruf nennt (``zugang`` und Platzhalter)."""
    creds = meta.get("credentials") or {}
    gefunden = [C.find(creds, n) for n in sorted(DL.creds_in_args(args))]
    return [_zugang(c, cfg) for c in gefunden if c]


def aus_projekt(p: dict) -> dict:
    """Klasse eines Projekts als Quelle, auch bevor es angelegt ist."""
    return _quelle(DL.Q_PROJEKT, p.get("name"), DK.projekt_klasse(p))


def aus_zugaengen(cfg: dict, meta: dict, ids: Any) -> list[dict]:
    """Klassen von Zugängen nach Kennung: für die Ordner einer Code-Session, die noch nicht gespeichert ist."""
    creds = meta.get("credentials") or {}
    return [_zugang(creds[i], cfg) for i in dict.fromkeys(ids or ()) if i in creds]


def wurzel(st: Any, chat: dict) -> dict | None:
    """Der Hauptchat einer Teilaufgabe: der geladene Stand, sonst seine Zusammenfassung aus dem Index."""
    if not chat.get("parent_id"):
        return None
    rid = SC.root_id(chat)
    return st.cached_chat(rid) or st.meta["chats"].get(rid)


def stand(cfg: dict, st: Any, chat: dict, zusatz: list[dict] | None = None) -> Stand:
    """Höchste Klasse eines Chats. ``zusatz``: weitere Quellen, z. B. der gerade laufende Aufruf."""
    root = wurzel(st, chat)
    quellen = [*DL.klasse_quellen(chat), *DL.klasse_quellen(root), *_live(cfg, st.meta, chat, root), *(zusatz or [])]
    klassen = [DL.klasse_von(c) for c in (chat, root) if DL.klasse_von(c)] + [q["klasse"] for q in quellen]
    pb = DL.klasse_personenbezogen(chat) or DL.klasse_personenbezogen(root) or any(q.get("personenbezogen") for q in quellen)
    eindeutig = {(q["art"], q["name"], q["klasse"]): q for q in quellen}
    return Stand(DK.hoechste(klassen), pb, list(eindeutig.values()))


def gruende(cfg: dict, st: Any, chat: dict, zusatz: list[dict] | None = None) -> list[dict]:
    """Grund im Format von ``datalock``, aus dem dieser Chat nur lokale Modelle annimmt. Leer: frei oder Policy aus."""
    if not DK.policy_aktiv(cfg):
        return []
    s = stand(cfg, st, chat, zusatz)
    return [DL.klasse_grund(s.klasse, s.quellen)] if s.nur_lokal else []


async def merken(m: Any, st: Any, chat: dict, quellen: list[dict]) -> None:
    """Quellen dauerhaft am Chat und an allen Chats darüber festhalten (wie ``Manager.mark_internal``). Den Chat selbst
    speichert der Lauf, die darüber speichert diese Funktion."""
    ts = time.time()

    def setzen(c: dict) -> bool:
        return any([DL.klasse_merken(c, q["klasse"], q["art"], q["name"], ts, q["personenbezogen"]) for q in quellen])

    if setzen(chat):
        m.emit(st.user_id, {"type": "chat", "chat": st.chat_summary(chat)})
    if not chat.get("parent_id"):
        return
    oben = [await st.async_get_chat(cid) for cid in SC.chain(st.meta["chats"], chat["id"])]
    # erst alle markieren, dann speichern: Die Sperre gilt sofort, auch während noch geschrieben wird
    for c in [c for c in oben if c is not None and DL.klasse_uebernehmen(c, chat, ts)]:
        await st.async_save_chat(c, keep_updated=True)
        m.emit(st.user_id, {"type": "chat", "chat": st.chat_summary(c)})


async def datei_ist_intern(m: Any, st: Any, chat: dict) -> None:
    """Die Person hat „Ja“ oder „Unsicher“ geantwortet (dateifrage.py): Der Chat gilt dauerhaft als ``intern``."""
    await merken(m, st, chat, [_quelle(DL.Q_DATEI, "", DK.INTERN)])


# ---------------------------------------------------------------------------------------------------------------------
# Eingebaute Quellen (quellenklasse.py)


def aus_aufruf(cfg: dict, meta: dict, werkzeug: str, args: dict | None, gemeldet: bool = True,
               ordner: list[dict] | None = None) -> list[dict]:
    """Klassen, die ein Aufruf berührt: benutzte Zugänge und die Regel des Werkzeugs. ``gemeldet``: Ein Werkzeug, das seine
    Quelle selbst nennt, hat das getan (sonst zählt es als ``intern``). ``ordner``: Ordner der Code-Session vor dem Aufruf."""
    zugaenge = aus_argumenten(cfg, meta, args)
    r = QK.regel(werkzeug)
    if r.art == QK.ORDNER and ordner:
        return [*zugaenge, *ordner]
    if r.art == QK.FREI or (r.art == QK.ZUGANG and zugaenge) or (r.art == QK.SELBST and gemeldet):
        return zugaenge
    if r.art == QK.INTERN and r.quelle:
        klasse = QK.klasse(cfg, r.quelle)
        return [*zugaenge, _quelle(DL.Q_HA, "", klasse)] if klasse else zugaenge
    return [*zugaenge, _quelle(DL.Q_WERKZEUG, werkzeug, DK.INTERN)]


def laufender_aufruf(ctx: Any) -> list[dict]:
    """Klassen des gerade laufenden Werkzeugaufrufs – für Modellaufrufe mitten im Werkzeug (Bild lesen)."""
    cfg, a = _cfg(ctx), _AUFRUF.get()
    return aus_aufruf(cfg, ctx.store.meta, a["werkzeug"], a["args"], ordner=a["ordner"]) if a and DK.policy_aktiv(cfg) else []


async def beruehrt(ctx: Any, quellen: list[dict]) -> None:
    """Ein Werkzeug meldet, was es gleich zurückgibt (leer: nichts Eingestuftes). Der Chat trägt die Klasse damit schon,
    bevor das Ergebnis irgendein Modell erreicht, auch wenn der Aufruf danach mit einem Fehler endet."""
    if a := _AUFRUF.get():
        a["gemeldet"] = True
    if quellen and DK.policy_aktiv(_cfg(ctx)):
        await merken(ctx.manager, ctx.store, ctx.chat, quellen)


def netz_zaehlt(ctx: Any) -> bool:
    """Muss der Seitenabruf klären, wo ein Server steht? Ohne Policy oder gelockert nicht."""
    cfg = _cfg(ctx)
    return DK.policy_aktiv(cfg) and QK.klasse(cfg, QK.NETZ) is not None


async def netz_beruehrt(ctx: Any, host: str | None) -> None:
    """Ein Server hat geantwortet. ``host``: Er steht im eigenen Netz (oder seine Lage ist unklar)."""
    await beruehrt(ctx, [_quelle(DL.Q_NETZ, host, DK.INTERN)] if host else [])


async def kacheln_beruehrt(ctx: Any, kacheln: list[tuple[dict, dict, dict | None]]) -> None:
    """Gelesene Kacheln: (Kachel, Daten ihrer Eigentümerin oder ihres Eigentümers, Datensatz)."""
    cfg = _cfg(ctx)
    out = []
    for t, meta, satz in kacheln:
        aufgabe = (meta.get("tasks") or {}).get((t.get("source") or {}).get("task_id") or "")
        if klasse := QK.kachel_klasse(cfg, t, aufgabe, meta.get("projects") or {}, satz):
            out.append(_quelle(DL.Q_KACHEL, t.get("name"), klasse))
    await beruehrt(ctx, out)


async def eintraege_beruehrt(ctx: Any, projekte: Any, aufgaben: Any) -> None:
    """Nachgeschlagene Projekte und Aufgaben der Person (``llmitmir_info``)."""
    alle = ctx.store.meta.get("projects") or {}
    await beruehrt(ctx, [aus_projekt(p) for p in projekte]
                   + [_quelle(DL.Q_AUFGABE, a.get("name"), DK.aufgabe_klasse(a, alle)) for a in aufgaben])


async def sicht(ctx: Any) -> QK.Sicht | None:
    """Was die Bestandsliste in diesem Chat zeigen darf. ``None`` ohne Gruppen-Policy: alles wie immer."""
    cfg = _cfg(ctx)
    if not DK.policy_aktiv(cfg):
        return None
    meta, b = ctx.store.meta, getattr(ctx.manager, "boards", None)
    stores = await b.stores() if b else {}
    orte = {(ctx.user_id, tid) for tid in meta.get("tiles") or {}}
    orte |= {(p.get("tile_owner") or "", p.get("tile_id") or "")
             for d in (meta.get("dashboards") or {}).values() for p in d.get("placements") or []}
    kacheln = {}
    for wem, tid in orte:
        m = stores[wem].meta if wem in stores else {}
        if t := (m.get("tiles") or {}).get(tid):
            aufgabe = (m.get("tasks") or {}).get((t.get("source") or {}).get("task_id") or "")
            kacheln[wem, tid] = QK.kachel_klasse(cfg, t, aufgabe, m.get("projects") or {}, await b.record(wem, tid))
    # zuletzt: Beim Laden der Kacheln kann ein anderer Aufruf den Chat schon eingestuft haben
    return QK.Sicht(cfg, meta, stand(cfg, ctx.store, ctx.chat).klasse, ctx.user_id, kacheln)


def klasse_zum_merken(cfg: dict, st: Any, chat: dict) -> str | None:
    """Klasse, die ein Ergebnis dieses Chats behält, wenn es ihn verlässt (Kachel, Meldung einer Aufgabe). Nur ab der Grenze."""
    if not DK.policy_aktiv(cfg):
        return None
    s = stand(cfg, st, chat)
    return s.klasse if s.nur_lokal else None


async def aus_frueheren_laeufen(ctx: Any) -> None:
    """Vor dem ersten Schritt: Der Auftrag enthält den letzten Datensatz der Kachel bzw. die letzte Meldung der Aufgabe."""
    if ctx.task is None:
        return
    vorher = ctx.tile_record if ctx.is_tile_run else ctx.task.get("_prev_result")
    if klasse := (vorher or {}).get("klasse"):
        await beruehrt(ctx, [_quelle(DL.Q_KACHEL if ctx.is_tile_run else DL.Q_AUFGABE, ctx.task.get("name"), klasse)])


# ---------------------------------------------------------------------------------------------------------------------
# Prüfpunkte


def _cfg(ctx: Any) -> dict:
    """Admin-Konfiguration. Fehlt sie, wirft das, und der Prüfpunkt sperrt (fail closed)."""
    data = ctx.manager.config.data
    if not isinstance(data, dict):
        raise TypeError("Admin-Konfiguration fehlt")
    return data


async def _vor_modell(lauf, modell: str, nachrichten: list[dict]):
    from . import governance as GV

    ctx = lauf.kontext
    cfg = _cfg(ctx)
    if not DK.policy_aktiv(cfg):
        return None
    # auch bei einem lokalen Modell merken: Der Chat behält die Klasse, wenn er das Projekt später verlässt
    await merken(ctx.manager, ctx.store, ctx.chat, _live(cfg, ctx.store.meta, ctx.chat, wurzel(ctx.store, ctx.chat)))
    if ctx.manager.is_external(modell) and (rs := gruende(cfg, ctx.store, ctx.chat)):
        return GV.gesperrt(DL.why(rs))
    return None


def _vor_werkzeug(lauf, werkzeug: str, argumente: dict):
    ordner: list[dict] = []
    if QK.regel(werkzeug).art == QK.ORDNER and lauf is not None and DK.policy_aktiv(cfg := _cfg(ctx := lauf.kontext)):
        # jetzt festhalten: ``code_ordner_zurueckgeben`` nimmt den Ordner aus der Session
        ordner = aus_ordnern(cfg, ctx.store.meta, ctx.chat, wurzel(ctx.store, ctx.chat))
    _AUFRUF.set({"werkzeug": werkzeug, "args": argumente, "ordner": ordner, "gemeldet": False})
    return None


async def _nach_werkzeug(lauf, werkzeug: str, ergebnis: str):
    ctx = lauf.kontext
    cfg = _cfg(ctx)
    if DK.policy_aktiv(cfg):
        a = _AUFRUF.get() or {}
        if quellen := aus_aufruf(cfg, ctx.store.meta, werkzeug, a.get("args"), bool(a.get("gemeldet")), a.get("ordner")):
            await merken(ctx.manager, ctx.store, ctx.chat, quellen)
    return None


def governance_anmelden() -> None:
    from . import governance as GV

    GV.anmelden(GV.VOR_MODELL, NAME, _vor_modell, reihenfolge=10, liest_inhalt=False)
    # zuletzt: nur merken, was die anderen Prüfungen durchgelassen haben
    GV.anmelden(GV.VOR_WERKZEUG, NAME, _vor_werkzeug, reihenfolge=900)
    GV.anmelden(GV.NACH_WERKZEUG, NAME, _nach_werkzeug, reihenfolge=10)

"""Teilaufgaben (Unterchats): ein Hauptchat verteilt Arbeit auf eigene Chats (rein, unit-getestet).

Ein Unterchat ist ein normaler Chat (``kind`` bleibt ``chat`` oder ``cowork``) mit ein paar Feldern mehr:

- ``parent_id``: der direkte Elternchat, ``root_id``: der Hauptchat. Höchstens zwei Ebenen (A → B → C): Unterchats
  der ersten Ebene dürfen in der Expertenansicht selbst Unterchats starten, die der zweiten nicht.
- ``sub``: Auftrag, Stand, letztes Ergebnis, Ebene, wer ihn angelegt hat und ob neue Ergebnisse zurückgemeldet werden.
- am Elternchat ``subs``: die Unterchats in der Reihenfolge, in der sie entstanden sind.

Gesprochen wird nur zwischen direkt verbundenen Ebenen: A gibt B Aufträge, B meldet A Ergebnisse und Rückfragen; A
und C sprechen nie miteinander. Ein Elternchat liest nie den Verlauf eines Unterchats, nur dessen Zusammenfassung
(``sub.ergebnis``). Rückmeldungen
stehen im Verlauf des Hauptchats als Nachricht ``role: "sub_result"``; für das Modell wird daraus eine kurze
Nachricht der Person (``api_text``).

In der Oberfläche heißt das „Teilaufgabe“; im Code bleibt es beim Unterchat.

Dieses Modul kennt Home Assistant nicht, damit es sich direkt testen lässt.
"""
from __future__ import annotations

import asyncio
import re
from typing import Any, Awaitable, Callable, Iterable

# Stand eines Unterchats (sub.status)
LAEUFT = "laeuft"          # arbeitet gerade
WARTET = "wartet"          # wartet auf eine Freigabe oder auf einen freien Platz
GRENZE = "grenze"          # eine Grenze erreicht (Schritte, Kontingent, Monatslimit), Teilergebnis gemeldet
FERTIG = "fertig"
FEHLER = "fehler"
ABGEBROCHEN = "abgebrochen"
NEU = "neu"                # von Hand abgezweigt, noch nichts passiert
STATUSES = (NEU, LAEUFT, WARTET, GRENZE, FERTIG, FEHLER, ABGEBROCHEN)
ACTIVE = (LAEUFT, WARTET)  # Stände, in denen die Teilaufgabe noch arbeitet

# Wer den Unterchat angelegt hat
VON_AGENT = "agent"        # der Hauptchat (Werkzeug unterchat_starten)
VON_PERSON = "person"      # von Hand abgezweigt („Als Teilaufgabe weiterarbeiten“)

# Zusammenfassung für den Hauptchat: höchstens etwa 1.500 Tokens (rund 3,5 Zeichen je Token)
RESULT_MAX_CHARS = 5200
AUFTRAG_MAX_CHARS = 20000
TITLE_MAX = 80
MAX_FILES = 40


MAX_LEVEL = 2  # A → B → C: höchstens zwei Ebenen unter dem Hauptchat (fest, kein Schalter)


def is_sub(chat: dict | None) -> bool:
    return bool((chat or {}).get("parent_id"))


def root_id(chat: dict | None) -> str:
    """Der Hauptchat eines Baums: bei einem Unterchat sein Hauptchat (auch über zwei Ebenen), sonst der Chat selbst.
    Ältere Unterchats ohne ``root_id`` hängen direkt am Hauptchat."""
    c = chat or {}
    return str(c.get("root_id") or c.get("parent_id") or c.get("id") or "")


def level(chat: dict | None) -> int:
    """Ebene eines Chats: 0 = Hauptchat, 1 = Unterchat (B), 2 = Unterchat eines Unterchats (C)."""
    c = chat or {}
    if not c.get("parent_id"):
        return 0
    try:
        lv = int((c.get("sub") or {}).get("ebene") or 1)
    except (TypeError, ValueError):
        lv = 1
    return min(max(lv, 1), MAX_LEVEL)


def can_delegate(chat: dict | None, simple: bool) -> bool:
    """Darf dieser Chat Unterchats starten? Der Hauptchat immer; ein Unterchat der ersten Ebene nur in der
    Expertenansicht (die zweite Ebene ist dort neu); die zweite Ebene nie."""
    lv = level(chat)
    return lv == 0 or (lv < MAX_LEVEL and not simple)


def children(chats: dict | None, parent_id: str) -> list[str]:
    """Ids der direkten Unterchats eines Chats aus dem Index (meta.json), älteste zuerst."""
    subs = [(float(c.get("created") or 0), cid) for cid, c in (chats or {}).items()
            if c.get("parent_id") == parent_id and cid != parent_id]
    return [cid for _t, cid in sorted(subs)]


def descendants(chats: dict | None, chat_id: str) -> list[str]:
    """Alle Unterchats unter einem Chat, über alle Ebenen; die tiefsten zuerst (zum Löschen)."""
    out: list[str] = []
    seen = {chat_id}

    def walk(cid: str, depth: int) -> None:
        for kid in children(chats, cid):
            if kid in seen or depth > MAX_LEVEL + 1:  # kaputte Daten (Kreis): nicht endlos laufen
                continue
            seen.add(kid)
            walk(kid, depth + 1)
            out.append(kid)

    walk(chat_id, 1)
    return out


def tree(chats: dict | None, chat_id: str) -> list[str]:
    """Der Chat und alle seine Unterchats (Unterchats zuerst, damit beim Löschen nichts verwaist)."""
    return descendants(chats, chat_id) + [chat_id]


def chain(chats: dict | None, chat_id: str) -> list[str]:
    """Die Chats über einem Chat, Hauptchat zuerst: bei C ``[A, B]``, bei B ``[A]``, beim Hauptchat ``[]``."""
    idx = chats or {}
    out: list[str] = []
    cur = (idx.get(chat_id) or {}).get("parent_id")
    while cur and cur not in out and len(out) <= MAX_LEVEL:
        out.insert(0, cur)
        cur = (idx.get(cur) or {}).get("parent_id")
    return out


def last_used(chats: dict | None, chat_id: str) -> float:
    """Letzte Benutzung eines Baums: Arbeit in einem Unterchat zählt auch für den Hauptchat."""
    idx = chats or {}
    times = [float((idx.get(cid) or {}).get("updated") or (idx.get(cid) or {}).get("created") or 0)
             for cid in tree(idx, chat_id)]
    return max(times or [0.0])


def clip(text: Any, limit: int) -> str:
    t = str(text or "").strip()
    if len(t) <= limit:
        return t
    return t[:limit].rstrip() + " …"


def clean_title(title: Any, fallback: str = "Teilaufgabe") -> str:
    t = re.sub(r"\s+", " ", str(title or "")).strip()
    return clip(t, TITLE_MAX) if t else fallback


def clean_files(files: Any) -> list[str]:
    """Dateinamen aus einer Rückmeldung: Text oder Liste, ohne Leeres und Doppeltes."""
    if isinstance(files, str):
        files = re.split(r"[,\n]", files)
    out: list[str] = []
    for f in files or []:
        name = str(f or "").strip().lstrip("/")
        if name.startswith("workspace/"):
            name = name[len("workspace/"):]
        if name and name not in out:
            out.append(name[:200])
    return out[:MAX_FILES]


def new_sub(auftrag: str, von: str = VON_AGENT, status: str = NEU, call_id: str | None = None,
            model_choice: str | None = None, ebene: int = 1, hintergrund: bool = False) -> dict:
    """Das Feld ``sub`` eines neuen Unterchats. ``hintergrund``: asynchron gestartet (Expertenansicht) – der
    Elternchat wartet nicht im selben Schritt, das Ergebnis kommt als Meldung in seine Warteschlange."""
    out = {"auftrag": clip(auftrag, AUFTRAG_MAX_CHARS), "status": status if status in STATUSES else NEU,
           "ergebnis": None, "von": von if von in (VON_AGENT, VON_PERSON) else VON_AGENT, "melden": True,
           "ebene": min(max(int(ebene or 1), 1), MAX_LEVEL)}
    if hintergrund:
        out["hintergrund"] = True
    if call_id:
        out["call_id"] = call_id   # der Werkzeugaufruf im Hauptchat, zu dem die Karte gehört
    if model_choice:
        out["modell"] = model_choice
    return out


def result(summary: Any, files: Any = None, status: str = FERTIG, reason: str = "", at: float = 0,
           rueckfrage: bool = False) -> dict:
    """Ein Ergebnis für den Hauptchat (``sub.ergebnis``): Zusammenfassung, Dateien, Stand und ggf. der Grund.
    ``rueckfrage``: kein Ergebnis, sondern eine Frage an den Elternchat (Stand „wartet“)."""
    out = {"zusammenfassung": clip(summary, RESULT_MAX_CHARS) or "(keine Zusammenfassung)",
           "dateien": clean_files(files), "stand": status if status in STATUSES else FERTIG}
    if reason:
        out["grund"] = clip(reason, 600)
    if at:
        out["at"] = at
    if rueckfrage:
        out["rueckfrage"] = True
    return out


def result_message(sub_chat: dict, res: dict, msg_id: str, created: float, nachtrag: bool = False) -> dict:
    """Die Rückmeldung im Verlauf des Hauptchats (``role: "sub_result"``)."""
    out = {"id": msg_id, "role": "sub_result", "created": created, "sub_id": sub_chat.get("id"),
           "title": sub_chat.get("title") or "Teilaufgabe", "summary": res.get("zusammenfassung") or "",
           "files": list(res.get("dateien") or []), "status": res.get("stand") or FERTIG,
           "reason": res.get("grund") or "", "nachtrag": bool(nachtrag)}
    if res.get("rueckfrage"):
        out["rueckfrage"] = True  # der Unterchat wartet auf eine Antwort (unterchat_nachricht)
    return out


STATUS_TEXT = {NEU: "neu", LAEUFT: "läuft", WARTET: "wartet", GRENZE: "Grenze erreicht", FERTIG: "fertig",
               FEHLER: "Fehler", ABGEBROCHEN: "abgebrochen"}


def api_text(msg: dict) -> str:
    """Eine Rückmeldung als kurze Nachricht für das Modell des Hauptchats – nie der Verlauf des Unterchats."""
    title = msg.get("title") or "Teilaufgabe"
    if msg.get("rueckfrage"):
        return (f"[LLMitMir] Rückfrage aus Unterchat ›{title}‹ (id {msg.get('sub_id')}). Er wartet, bis du mit "
                f"`unterchat_nachricht` antwortest (weißt du es nicht, frag weiter nach oben bzw. die Person):\n"
                f"{msg.get('summary') or '(keine Frage)'}")
    head = ("Nachtrag aus" if msg.get("nachtrag") else "Ergebnis aus") + f" Unterchat ›{title}‹ (id {msg.get('sub_id')}"
    head += f", Stand: {STATUS_TEXT.get(msg.get('status'), msg.get('status') or 'fertig')})"
    text = f"[LLMitMir] {head}:\n{msg.get('summary') or '(keine Zusammenfassung)'}"
    if msg.get("reason"):
        text += f"\nGrund: {msg['reason']}"
    if msg.get("files"):
        text += "\nDateien im Arbeitsbereich: " + ", ".join(msg["files"])
    return text


def summary_fields(chat: dict) -> dict:
    """Was die Seitenleiste je Chat zusätzlich braucht (chat_summary), ohne den Verlauf zu laden."""
    sub = chat.get("sub") or {}
    is_s = bool(chat.get("parent_id"))
    return {"parent_id": chat.get("parent_id"), "sub_status": sub.get("status") if is_s else None,
            "sub_call": sub.get("call_id") if is_s else None, "sub_von": sub.get("von") if is_s else None,
            "sub_wait": sub.get("wartet_auf") if is_s else None,
            "root_id": chat.get("root_id") if is_s else None, "sub_level": level(chat) if is_s else 0}


def message_text(msg: dict | None) -> str:
    """Der Text einer Nachricht als Auftrag (beim Abzweigen von Hand)."""
    m = msg or {}
    if m.get("role") == "sub_result":
        return str(m.get("summary") or "")
    c = m.get("content")
    if isinstance(c, list):
        return "\n".join(str(p.get("text") or "") for p in c if isinstance(p, dict))
    return str(c or "")


def title_from(text: str) -> str:
    t = re.sub(r"[#*_`>]+", "", str(text or ""))
    t = re.sub(r"\s+", " ", t).strip()
    return clean_title(t[:60] + ("…" if len(t) > 60 else ""))


def ordered(ids: Iterable[str], subs: list[str] | None) -> list[str]:
    """Reihenfolge am Hauptchat nachziehen: bekannte zuerst in ihrer Reihenfolge, neue hinten."""
    have = [s for s in subs or [] if s in set(ids)]
    return have + [s for s in ids if s not in have]


# ---------------------------------------------------------------- Delegation (Werkzeuge des Hauptchats)
MODEL_CHOICES = ("sparsam", "stark", "wie_hauptchat")


def pick_model(choice: Any, main_model: str, main_auto: bool, sparsam: str, stark: str,
               is_external: Callable[[str], bool], usable: Callable[[str], bool]) -> tuple[str, bool, str]:
    """Modell einer neuen Teilaufgabe: (Modell, automatisch, Hinweis für den Hauptchat).

    ``sparsam`` nimmt die beste Wahl der Rolle „sub“, ``stark`` die der Rolle „agent“, ``wie_hauptchat`` das Modell
    des Hauptchats; sonst eine Modell-ID. Externe Modelle (kostenpflichtig oder vom Hauptanbieter als extern
    gekennzeichnet) nur, wenn die Person sie für den Hauptchat ausdrücklich gewählt hat – sonst geht es sparsam weiter."""
    c = str(choice or "sparsam").strip()
    key = c.lower().replace("-", "_").replace(" ", "_")
    main_ext_chosen = is_external(main_model or "") and not main_auto
    note = ""
    if key in ("", "sparsam"):
        model, auto = sparsam, True
    elif key == "stark":
        model, auto = stark, True
    elif key in ("wie_hauptchat", "hauptchat"):
        model, auto = main_model, bool(main_auto)
    elif usable(c):
        model, auto = c, False
    else:
        model, auto, note = sparsam, True, f"Modell „{c}“ ist nicht verfügbar – die Teilaufgabe läuft sparsam."
    if model and is_external(model) and not main_ext_chosen:
        model, auto, note = sparsam, True, ("Externe Modelle nur, wenn die Person sie für den Hauptchat "
                                            "gewählt hat – die Teilaufgabe läuft sparsam.")
    return model or sparsam, auto, note


def final_status(run_status: str, error: str | None = None, limit_hit: bool = False, limit_error: bool = False) -> str:
    """Stand einer Teilaufgabe nach ihrem Lauf. Eine Grenze (Schritte, Kontingent, Monatslimit, Modell dauerhaft
    ausgelastet) heißt „grenze“, alles Unerwartete „fehler“."""
    if run_status == "stopped":
        return ABGEBROCHEN
    if run_status == "error" or error:
        return GRENZE if limit_error else FEHLER
    if limit_hit:
        return GRENZE
    return FERTIG


def last_answer(messages: list[dict] | None) -> str:
    """Der Text der letzten Antwort (für die Zusammenfassung, wenn ergebnis_melden fehlt)."""
    for m in reversed(messages or []):
        if m.get("role") == "assistant" and str(m.get("content") or "").strip() and not m.get("error"):
            return str(m["content"]).strip()
    return ""


def summary_request(auftrag: str, answer: str) -> list[dict]:
    """Bitte an ein sparsames Modell, die letzte Antwort einer Teilaufgabe für den Hauptchat zusammenzufassen."""
    return [{"role": "system", "content": (
        "Fasse das Ergebnis einer Teilaufgabe für den Hauptchat zusammen, der den Verlauf nicht kennt: alle Fakten, "
        "Zahlen, Namen und Dateinamen, die er braucht, offene Punkte und Rückfragen. Höchstens 1.000 Wörter, Markdown, "
        "keine Einleitung, in der Sprache des Auftrags.")},
        {"role": "user", "content": f"Auftrag:\n{clip(auftrag, 4000)}\n\nLetzte Antwort der Teilaufgabe:\n{clip(answer, 30000)}"}]


def tool_result(sub_chat: dict, res: dict, note: str = "") -> dict:
    """Werkzeug-Ergebnis für den Hauptchat: nur die Zusammenfassung, nie der Verlauf."""
    out = {"id": sub_chat.get("id"), "titel": sub_chat.get("title"), "stand": res.get("stand") or FERTIG,
           "zusammenfassung": res.get("zusammenfassung") or "", "dateien": list(res.get("dateien") or [])}
    if res.get("grund"):
        out["grund"] = res["grund"]
    if out["stand"] in (GRENZE, FEHLER, ABGEBROCHEN):
        out["hinweis"] = ("Die Teilaufgabe ist nicht fertig geworden. Entscheide: mit unterchat_nachricht weitermachen "
                          "lassen, den Rest selbst übernehmen oder die Person fragen.")
    if note:
        out["hinweis_modell"] = note
    if res.get("rueckfrage"):
        out["rueckfrage"] = True
        out["hinweis"] = "Rückfrage der Teilaufgabe: antworte mit unterchat_nachricht (sie wartet so lange)."
    return out


def started_result(sub_chat: dict, waiting: bool, note: str = "") -> dict:
    """Werkzeug-Ergebnis beim Start im Hintergrund: Der Elternchat wartet nicht, das Ergebnis kommt als Meldung."""
    out = {"id": sub_chat.get("id"), "titel": sub_chat.get("title"), "stand": "wartet_platz" if waiting else LAEUFT,
           "hinweis": ("Läuft im Hintergrund. Das Ergebnis kommt als Meldung in diesen Chat, auch wenn du deine Antwort "
                       "vorher beendest. Brauchst du es für deinen nächsten Schritt, rufe unterchat_warten auf; sonst "
                       "arbeite weiter oder beende deine Antwort.")}
    if note:
        out["hinweis_modell"] = note
    return out


def reports_up(active_children: int) -> bool:
    """Meldet ein Unterchat nach seinem Lauf ein Ergebnis nach oben? Erst, wenn keiner seiner eigenen Unterchats mehr
    arbeitet – sonst wäre das Ergebnis unvollständig. Deren Meldungen starten ihn wieder."""
    return active_children <= 0


def clean_groups(groups: Any, allowed: Iterable[str]) -> list[str] | None:
    """Werkzeuggruppen aus ``werkzeuge`` (None = wie der Hauptchat)."""
    if not groups:
        return None
    if isinstance(groups, str):
        groups = re.split(r"[,\s]+", groups)
    ok = set(allowed)
    out = [g for g in dict.fromkeys(str(x).strip() for x in groups) if g in ok]
    return out or None


class Slots:
    """Plätze für gleichzeitig laufende Teilaufgaben je Person, der Reihe nach vergeben.

    ``acquire`` wartet, bis ein Platz frei ist (oder ``cancel`` gesetzt wird – dann False); ``release`` gibt den Platz
    an die nächste wartende Teilaufgabe weiter."""

    def __init__(self, limit: int, limit_for: Callable[[str], int] | None = None) -> None:
        self.limit = max(1, int(limit))
        self.limit_for = limit_for  # Grenze je Person (Admin → Teilaufgaben), sonst ``limit``
        self.used: dict[str, int] = {}
        self.queue: dict[str, list[asyncio.Future]] = {}

    def limit_of(self, user: str) -> int:
        if self.limit_for is None:
            return self.limit
        try:
            return max(1, int(self.limit_for(user)))
        except Exception:  # noqa: BLE001 - eine kaputte Einstellung darf nichts blockieren
            return self.limit

    def busy(self, user: str) -> int:
        return self.used.get(user, 0)

    def waiting(self, user: str) -> int:
        return len([f for f in self.queue.get(user, []) if not f.done()])

    async def acquire(self, user: str, cancel: asyncio.Event | None = None,
                      on_wait: Callable[[], Awaitable[None]] | None = None) -> bool:
        if self.used.get(user, 0) < self.limit_of(user) and not self.waiting(user):
            self.used[user] = self.used.get(user, 0) + 1
            return True
        fut: asyncio.Future = asyncio.get_running_loop().create_future()
        self.queue.setdefault(user, []).append(fut)
        self.refill(user)  # die Grenze kann seit dem letzten Freigeben gestiegen sein
        if on_wait and not fut.done():
            await on_wait()
        waiters = {fut}
        stop = asyncio.ensure_future(cancel.wait()) if cancel else None
        if stop:
            waiters.add(stop)
        try:
            await asyncio.wait(waiters, return_when=asyncio.FIRST_COMPLETED)
        finally:
            if stop and not stop.done():
                stop.cancel()
        if fut.done():
            if cancel and cancel.is_set():
                self.release(user)  # Platz bekommen, aber schon abgebrochen: gleich weitergeben
                return False
            return True
        fut.cancel()
        self.queue[user] = [f for f in self.queue.get(user, []) if f is not fut]
        return False

    def release(self, user: str) -> None:
        if self.used.get(user, 0) <= self.limit_of(user):
            for f in self.queue.get(user, []):
                if not f.done():
                    self.queue[user].remove(f)
                    f.set_result(True)  # der Platz geht direkt weiter, die Zahl bleibt gleich
                    self.refill(user)
                    return
        # mehr belegt als erlaubt (Grenze gesenkt): der Platz verfällt, bis es wieder passt
        self.used[user] = max(0, self.used.get(user, 0) - 1)
        self.refill(user)

    def refill(self, user: str | None = None) -> int:
        """Wartende nachrücken lassen, solange die (inzwischen vielleicht höhere) Grenze Platz hat. Vorher gab
        ``release`` nur den eigenen Platz weiter: Nach dem Erhöhen von 3 auf 10 liefen weiter nur 3 (Rückmeldung
        04.12.2026). Ohne ``user`` für alle Personen, etwa nachdem der Admin die Grenzen geändert hat."""
        started = 0
        for u in [user] if user is not None else list(self.queue):
            for f in list(self.queue.get(u, [])):
                if self.used.get(u, 0) >= self.limit_of(u):
                    break
                self.queue[u].remove(f)
                if f.done():
                    continue
                self.used[u] = self.used.get(u, 0) + 1
                f.set_result(True)
                started += 1
        return started


# ---------------------------------------------------------------- Freigaben zentral im Hauptchat
def with_origin(info: dict, root: str, sub_title: str, root_title: str = "", chain: list[str] | None = None,
                path: list[str] | None = None) -> dict:
    """Eine Freigabe aus einer Teilaufgabe: Herkunft dazu, damit der Hauptchat sie zeigt und die Push-Nachricht dorthin
    führt. ``chain``: alle Chats über der Teilaufgabe (Hauptchat zuerst) – dort erscheint die Karte ebenfalls;
    ``path``: die Titel der Teilaufgaben auf dem Weg (für „aus ›B‹ › ›C‹“)."""
    out = dict(info, root_chat_id=root, sub_title=sub_title or "Teilaufgabe", root_title=root_title or "")
    if chain:
        out["chain"] = list(chain)
    if path:
        out["sub_path"] = list(path)
    return out


def belongs_to(perm: dict, chat_id: str) -> bool:
    """Gehört die Freigabe in diesen Chat? Sie erscheint im Chat selbst und in allen Chats darüber (Hauptchat und, bei
    der zweiten Ebene, die Teilaufgabe dazwischen)."""
    return (perm.get("chat_id") == chat_id or perm.get("root_chat_id") == chat_id
            or chat_id in (perm.get("chain") or []))


NEW_MESSAGE_ANSWER = "skip"  # Antwort auf offene Freigaben, wenn die Person stattdessen eine neue Nachricht schreibt

# Ergebnis einer Änderungskarte (Skill, Aufgabe, Zugang …), die die Person übergangen hat. Sie hat die Änderung nicht
# abgelehnt, sondern meist etwas zu ergänzen oder zu klären – „möchte diese Aktion nicht“ wäre hier irreführend.
CHANGE_SUPERSEDED = ("Nicht übernommen: Statt zu bestätigen, hat die Person eine neue Nachricht geschrieben. Geh auf diese "
                     "Nachricht ein und klär, was offen ist; schlag die Änderung erst danach angepasst neu vor, statt sie "
                     "unverändert zu wiederholen.")


def open_for_message(permissions: dict, user_id: str, chat_id: str, with_subs: bool = True) -> list[str]:
    """Die Person schreibt in diesem Chat eine neue Nachricht, während Freigaben oder Rückfragen offen sind: diese
    werden mit „Ohne sie weitermachen“ beantwortet (``NEW_MESSAGE_ANSWER``), damit der Lauf nicht auf eine Karte
    wartet, die die Person übergangen hat.

    ``with_subs``: auch die Freigaben der Teilaufgaben, die dieser Chat zeigt. So bleibt es in der einfachen Ansicht,
    wo der Hauptchat auf seine Teilaufgaben wartet. In der Expertenansicht ist der Hauptchat sofort wieder frei: Wer
    dort weiterschreibt, hat die Karte einer Teilaufgabe nicht übergangen – nur die eigenen Freigaben des Chats zählen.

    ``permissions``: ``{id: (Person, Future, Angaben)}`` wie ``Manager.permissions``. Liefert die IDs."""
    out = []
    for pid, (uid, fut, info) in list(permissions.items()):
        if uid != user_id or fut.done():
            continue
        if (info or {}).get("chat_id") == chat_id or (with_subs and belongs_to(info or {}, chat_id)):
            out.append(pid)
    return out


def timeout_answer(custom_wait: bool, is_sub: bool) -> str:
    """Antwort, wenn niemand reagiert: mit eigener Wartezeit oder in einer Teilaufgabe ohne die Aktion weiter, sonst
    nach einer Stunde ablehnen."""
    return "skip" if custom_wait or is_sub else "deny"


def sub_allows(chat: dict, tool: str) -> bool:
    """„Immer erlauben“ aus dieser Teilaufgabe (gilt nur in ihr selbst)."""
    return bool(chat.get("parent_id")) and (chat.get("permissions") or {}).get(tool) == "allow"


def remember_allow(chat: dict, tool: str) -> bool:
    """„Immer erlauben“ in einer Teilaufgabe merken (True); bei einem normalen Chat False – dann gilt es wie bisher
    für das Projekt bzw. alle Chats ohne Projekt."""
    if not chat.get("parent_id"):
        return False
    chat.setdefault("permissions", {})[tool] = "allow"
    return True


# ---------------------------------------------------------------- Automatik: wann aufgeteilt wird
MODE_OFF, MODE_ASK, MODE_AUTO = "off", "ask", "auto"
MODES = (MODE_OFF, MODE_ASK, MODE_AUTO)
CONTEXT_SHARE = 0.5   # ab diesem Anteil am Kontextfenster: weitere größere Arbeit lieber in Teilaufgaben


def mode(value: Any, simple: bool) -> str:
    """Einstellung der Person: aus, nur auf Wunsch oder automatisch. Ohne Angabe: automatisch in der Expertenansicht,
    in der einfachen Ansicht nur auf Wunsch."""
    v = str(value or "").strip().lower()
    if v in MODES:
        return v
    return MODE_ASK if simple else MODE_AUTO


# Dieselbe Sache hat viele Namen – die Person sagt „Unterchat“, „Subagent“ oder englisch „subtask“ und meint immer
# eine Teilaufgabe (`unterchat_starten`). Steht im Systemprompt und in der Werkzeugbeschreibung.
BEGRIFFE_KURZ = ("auch „Unterchat“, „Subagent“ oder „Sub-Agent“ genannt, englisch „subtask“, „subchat“ oder "
                 "„sub-agent“")
BEGRIFFE = (
    "Teilaufgabe, Unterchat, Subagent und Sub-Agent (englisch subtask, subchat, subagent, sub-agent) meinen dasselbe. "
    "Bittet die Person ausdrücklich darum („erstelle einen Unterchat“, „mach das mit einem Subagenten“, „start a "
    "subagent“), starte sie mit `unterchat_starten`.")

PROMPT_AUTO = (
    "## Teilaufgaben\nGrößere Arbeit teilst du selbst in Teilaufgaben auf (`unterchat_starten`): Jede läuft als eigener "
    "Chat mit eigenem Kontext und gibt dir nur eine Zusammenfassung zurück – so bleibt dieser Chat kurz, sparsam und "
    "übersichtlich. Aufteilen, wenn\n"
    "- die Aufgabe aus mehreren unabhängigen Teilen besteht (dann alle Teilaufgaben im selben Schritt starten, sie laufen "
    "parallel),\n"
    "- viel Material zu lesen ist (lange PDFs, viele Mails, Webrecherche je Eintrag),\n"
    "- lange Werkbank-Arbeit ansteht.\n"
    "Nicht aufteilen bei kurzen Fragen, bei wenigen Werkzeugaufrufen und bei Schritten, die aufeinander aufbauen. "
    "Schreibe jeden Auftrag so, dass er ohne diesen Chat verständlich ist: Ziel, Material (Dateinamen, Links, Zeiträume), "
    "gewünschte Form des Ergebnisses; längere Ergebnisse als Datei. Modell „sparsam“ genügt meist, „stark“ nur für "
    "schwierige Teile. Erreicht eine Teilaufgabe eine Grenze, entscheide selbst: mit `unterchat_nachricht` weitermachen "
    "lassen, den Rest übernehmen oder die Person fragen.")

PROMPT_ASK = (
    "## Teilaufgaben\nMit `unterchat_starten` kannst du Arbeit in Teilaufgaben mit eigenem Kontext auslagern. Die Person "
    "möchte das nur auf Wunsch: Teile nur auf, wenn sie ausdrücklich darum bittet (z. B. „als Teilaufgabe“, „parallel“, "
    "„in Unterchats“).")

CONTEXT_HINT = (
    "## Kontext fast halb voll\nDieser Chat nutzt schon über die Hälfte seines Kontextfensters. Weitere größere Arbeit "
    "lieber in Teilaufgaben (`unterchat_starten`) auslagern, damit hier nur die Ergebnisse ankommen.")

CONTEXT_HINT_AT = (
    "## Kontext füllt sich\nDieser Chat nutzt schon über {p} % seines Kontextfensters. Weitere größere Arbeit "
    "lieber in Teilaufgaben (`unterchat_starten`) auslagern, damit hier nur die Ergebnisse ankommen.")

# ---------------------------------------------------------------- Regler „Wie gern aufteilen?“ (Admin)
# Fünf Stufen, zentral im Admin. „normal“ ist das bisherige Verhalten. Die Stufe steuert, wie deutlich der
# Systemprompt zum Aufteilen rät und ab welcher Kontextfüllung der Hinweis „lieber auslagern“ kommt. Sie wirkt nur,
# wenn die Person „Automatisch“ eingestellt hat.
NEIGUNG = ("kaum", "selten", "normal", "oft", "sehr_oft")
NEIGUNG_NORMAL = 2
NEIGUNG_SHARE = (0.8, 0.65, CONTEXT_SHARE, 0.35, 0.25)  # Startwerte, mit lokalen Modellen nachstellen
NEIGUNG_TEXT = (
    "Teile nur auf, wenn es wirklich nötig ist: sehr viel Material oder klar getrennte, große Teile.",
    "Teile eher zurückhaltend auf – lieber selbst erledigen, solange der Kontext reicht.",
    "",
    "Teile lieber früh auf: Sobald ein Teil viele Werkzeugaufrufe oder viel Lesematerial braucht, gehört er in eine "
    "Teilaufgabe. So bleibt dieser Chat klein.",
    "Teile grundsätzlich auf: Alles, was mehr als ein paar Werkzeugaufrufe braucht, gehört in eine Teilaufgabe. Dieser "
    "Chat soll nur planen, verteilen und zusammenführen – sein Kontextfenster ist knapp.",
)
SMALL_CONTEXT = 32000  # darunter gilt ein Kontextfenster als klein (Startwert, im Admin einstellbar)


def clean_neigung(value: Any) -> int:
    """Stufe als Zahl 0–4 (auch aus dem Namen); ohne Angabe „normal“."""
    if isinstance(value, str) and value.strip().lower().replace(" ", "_") in NEIGUNG:
        return NEIGUNG.index(value.strip().lower().replace(" ", "_"))
    try:
        v = int(value)
    except (TypeError, ValueError):
        return NEIGUNG_NORMAL
    return min(max(v, 0), len(NEIGUNG) - 1)


def effective_neigung(value: Any, size: int, small_auto: bool, small_below: int = SMALL_CONTEXT,
                      external: bool = False) -> int:
    """Stufe für einen Chat: bei kleinem Kontextfenster eine höher, wenn der Admin das eingeschaltet hat (nur Modelle
    des Hauptanbieters – externe Modelle haben große Kontexte und eigene Grenzen)."""
    lv = clean_neigung(value)
    if small_auto and not external and 0 < int(size or 0) < int(small_below or SMALL_CONTEXT):
        lv = min(lv + 1, len(NEIGUNG) - 1)
    return lv


def context_full(usage: dict | None, size: int, share: float = CONTEXT_SHARE) -> bool:
    """Liegt der Kontext des Chats über der Schwelle? (letzte Anfrage: Eingabe plus Ausgabe)"""
    used = int((usage or {}).get("context") or 0)
    return size > 0 and used > size * share


def prompt(mode_value: str, usage: dict | None = None, size: int = 0, neigung: int = NEIGUNG_NORMAL) -> str:
    """Der Abschnitt im Systemprompt des Hauptchats (leer, wenn Teilaufgaben aus sind)."""
    if mode_value == MODE_OFF:
        return ""
    if mode_value == MODE_ASK:
        return PROMPT_ASK + " " + BEGRIFFE
    lv = clean_neigung(neigung)
    out = PROMPT_AUTO + (" " + NEIGUNG_TEXT[lv] if NEIGUNG_TEXT[lv] else "") + " " + BEGRIFFE
    share = NEIGUNG_SHARE[lv]
    if context_full(usage, size, share):
        out += "\n\n" + (CONTEXT_HINT if lv == NEIGUNG_NORMAL else CONTEXT_HINT_AT.format(p=round(share * 100)))
    return out


PROMPT_LEVEL1 = (
    "## Eigene Teilaufgaben\nDu bist selbst eine Teilaufgabe. Ist dein Auftrag groß, darfst du ihn mit "
    "`unterchat_starten` weiter aufteilen (höchstens {n} je Auftrag bzw. Folgeauftrag; deine Teilaufgaben können nicht weiter "
    "aufteilen). Sie laufen im Hintergrund; brauchst du ihre Ergebnisse, rufe `unterchat_warten` auf, bevor du "
    "`ergebnis_melden` schreibst. Kleine Aufträge erledigst du selbst.")

PROMPT_CAP = ("Grenze: Je Nachricht der Person startest du höchstens {n} Teilaufgaben (`unterchat_starten`). "
              "Plane größere Vorhaben in Wellen und gib zusammengehörigen Teilaufgaben Titel mit gemeinsamem Anfang, "
              "z. B. „Welle 1 – Anbieter recherchieren“, „Welle 1 – Preise vergleichen“.")


def cap_error(cap: int, started: int) -> str:
    """Meldung ans Modell, wenn ein Lauf seine Grenze für Teilaufgaben erreicht hat (Admin → Teilaufgaben,
    „je Lauf“). Vorher hieß es nur „je Antwort“ – unklar, was eine Antwort ist und wie es weitergeht."""
    return (f"Fehler: Grenze erreicht – diese Teilaufgabe wurde nicht gestartet. Seit der letzten Nachricht der Person "
            f"hast du schon {started} Teilaufgaben gestartet; erlaubt sind höchstens {cap} (Einstellung des Admins). "
            "Laufende Teilaufgaben arbeiten weiter. So geht es weiter: mehrere Teile in einer Teilaufgabe bündeln, "
            "einer vorhandenen Teilaufgabe mit unterchat_nachricht einen Folgeauftrag geben, den Rest selbst erledigen "
            "oder der Person sagen, was noch offen ist – mit ihrer nächsten Nachricht gilt die Grenze neu.")


PROMPT_ASYNC = (
    "## Teilaufgaben im Hintergrund\n`unterchat_starten` und `unterchat_nachricht` warten nicht: Die Teilaufgabe läuft "
    "im Hintergrund, du kannst weiterarbeiten oder deine Antwort beenden – dieser Chat ist für die Person sofort wieder "
    "frei. Ergebnisse und Rückfragen kommen als Meldung in diesen Chat. Brauchst du Ergebnisse für deinen nächsten "
    "Schritt (z. B. zum Vergleichen), rufe `unterchat_warten` auf.")

PROMPT_RUECKFRAGE = (
    "## Rückfragen\nFehlt dir für deinen Auftrag eine Angabe, die du nicht selbst herausfinden kannst, stelle mit "
    "`rueckfrage_stellen` eine kurze Frage an den Chat, der dich gestartet hat, statt zu raten. Danach endet deine "
    "Antwort; die Antwort kommt als neue Nachricht.")


# ---------------------------------------------------------------- Grenzen (Admin → Teilaufgaben, je Person)
LIMIT_KEYS = ("parallel", "per_run_root", "per_run_sub", "steps")
LIMIT_RANGE = {"parallel": (1, 20), "per_run_root": (1, 50), "per_run_sub": (0, 20), "steps": (5, 400)}


def default_limits(parallel: int, per_run_root: int, steps: int, per_run_sub: int = 3) -> dict:
    return {"parallel": parallel, "per_run_root": per_run_root, "per_run_sub": per_run_sub, "steps": steps}


def clean_limits(value: Any, keep_empty: bool = False) -> dict:
    """Grenzen aus der Einstellung: nur bekannte Schlüssel, ganze Zahlen im erlaubten Bereich. Leere Felder fallen weg
    (bei einer Person heißt das: Standard)."""
    out: dict[str, int] = {}
    for k, v in (value or {}).items() if isinstance(value, dict) else []:
        if k not in LIMIT_KEYS or v in (None, ""):
            continue
        try:
            n = int(v)
        except (TypeError, ValueError):
            continue
        lo, hi = LIMIT_RANGE[k]
        out[k] = min(max(n, lo), hi)
    return out


def limits_for(cfg: dict | None, user_id: str, defaults: dict) -> dict:
    """Die Grenzen einer Person: Standard aus dem Code, darüber der Standard aus dem Admin, darüber die Ausnahme für
    die Person (wie beim Monatslimit)."""
    c = cfg or {}
    out = dict(defaults)
    out.update(clean_limits(c.get("defaults")))
    out.update(clean_limits((c.get("users") or {}).get(user_id)))
    return out


def per_run_limit(limits: dict, chat_level: int) -> int:
    """Wie viele Teilaufgaben ein Lauf starten darf: der Hauptchat mehr, ein Unterchat der ersten Ebene weniger."""
    return int(limits.get("per_run_root") or 0) if chat_level == 0 else int(limits.get("per_run_sub") or 0)


def clean_config(value: Any, defaults: dict) -> dict:
    """Einstellung *Admin → Teilaufgaben* prüfen: Standardgrenzen, Ausnahmen je Person, Regler, kleiner Kontext."""
    v = value if isinstance(value, dict) else {}
    users = {}
    for uid, lim in (v.get("users") or {}).items() if isinstance(v.get("users"), dict) else []:
        c = clean_limits(lim)
        if c and isinstance(uid, str) and uid:
            users[uid] = c
    try:
        small = int(v.get("small_below") or SMALL_CONTEXT)
    except (TypeError, ValueError):
        small = SMALL_CONTEXT
    return {"defaults": dict(defaults, **clean_limits(v.get("defaults"))), "users": users,
            "neigung": clean_neigung(v.get("neigung")), "small_auto": bool(v.get("small_auto", True)),
            "small_below": min(max(small, 1000), 1_000_000)}


def tree_usage(chats: dict | None, chat_id: str) -> dict:
    """Verbrauch eines Chats samt aller Teilaufgaben darunter (für die Summe in der Oberfläche): im Hauptchat der ganze
    Baum, an einer Teilaufgabe sie selbst plus ihre eigenen Teilaufgaben."""
    out = {"prompt": 0, "completion": 0, "requests": 0, "subs": 0}
    idx = chats or {}
    for cid in tree(idx, chat_id):
        u = (idx.get(cid) or {}).get("usage") or {}
        for k in ("prompt", "completion", "requests"):
            out[k] += int(u.get(k) or 0)
        if cid != chat_id:
            out["subs"] += 1
    return out

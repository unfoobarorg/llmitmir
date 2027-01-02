"""Chats mit internen Daten für externe Modelle sperren.

Beim Wechsel auf ein externes Modell geht der ganze Verlauf mit. Werkzeug-Ergebnisse aus gesperrten Zugängen nimmt
LLMitMir zwar heraus (``agent.Run._tool_content``), aber was ein Modell daraus gemacht hat – Zusammenfassungen in
seinen Antworten, Argumente späterer Aufrufe, Dateien im Arbeitsbereich, Ergebnisse von Teilaufgaben – lässt sich
nicht zuverlässig wieder herauslösen. Deshalb bekommt ein Chat eine **dauerhafte Markierung**, sobald interne Daten
hineinkommen:

- ein Werkzeug lief erfolgreich mit einem Zugang, der nicht für externe Modelle freigegeben ist (auch MCP-Werkzeuge
  eines Konnektors),
- der Wächter einer Datenregel, die nur für externe Modelle gilt, hat nicht geprüft, weil ein internes Modell lief
  (``ext_block``),
- ein eigener Skill mit „Nur für interne Modelle“ wurde gelesen (``skill_load``, ``skill_file``, ``llmitmir_info``) oder
  stand fest geladen im Systemprompt, als ein internes Modell geantwortet hat (``ToolContext.mark_prompt_skills``).

Die Markierung bleibt, auch wenn ein Zugang später freigegeben wird. Sie gilt für die ganze Familie eines Chats:
Hauptchat und Teilaufgaben teilen Arbeitsbereich und Sandbox, und Ergebnisse von Teilaufgaben fließen in den Hauptchat.
Markiert wird deshalb immer auch der Hauptchat, und eine Teilaufgabe ist gesperrt, sobald ihr Hauptchat es ist.

Ist die Sperre eingeschaltet (Admin → Zugänge & Konnektoren, Standard: an), nimmt ein markierter Chat kein externes Modell mehr an:
nicht von Hand, nicht als Notfall-Ausweichmodell, nicht bei geplanten Aufgaben – und als letzte Schranke baut der Lauf
keine Anfrage an ein externes Modell. Für ein externes Modell beginnt die Person einen neuen Chat. Abgeschaltet gilt
nur das Herausfiltern wie bisher.

Chats von vor dieser Version tragen keine Markierung; ``scan`` sucht in ihrem Verlauf nach denselben Spuren.

**Datenklasse** (KI-Strategie P0.4, ADR-0024): Daneben merkt sich ein Chat dauerhaft die höchste berührte Datenklasse
(``KLASSE_KEY``), ebenfalls für die ganze Familie. Ob und wie sie wirkt, entscheidet ``modellgate.py``; die Markierung
oben und ihr Schalter bleiben davon unberührt. Die Klasse steigt nur, sie sinkt nie.
"""
from __future__ import annotations

from typing import Any, Iterable

from . import credentials as C
from . import datenklasse as DK
from . import selfdoc

KEY = "internal_only"
KIND_CRED, KIND_RULE, KIND_SKILL, KIND_SUB = "cred", "rule", "skill", "sub"
KINDS = (KIND_CRED, KIND_RULE, KIND_SKILL, KIND_SUB)
MAX_REASONS = 20
# Werkzeuge, die den Inhalt eines eigenen Skills liefern
SKILL_TOOLS = {"skill_load", "skill_file"}
# Version der Prüfung alter Verläufe: steigt sie, werden Chats ohne Markierung noch einmal durchsucht.
# 2: ``llmitmir_info`` lieferte Skills auch über „skills“ und Teilnamen, ohne den Chat zu markieren; fest geladene Skills
SCAN_VERSION = 2

# Dauerhafte Datenklasse eines Chats: {"klasse", "personenbezogen", "seit", "quellen": [{"art", "name", "klasse"}]}
KLASSE_KEY = "klassenmarke"
KIND_KLASSE = "klasse"   # Grund aus modellgate.py; steht nie in den gespeicherten Gründen (KINDS)
Q_PROJEKT, Q_ZUGANG, Q_AUFGABE, Q_DATEI = "projekt", "zugang", "aufgabe", "datei"  # datei: ohne Namen (dateifrage.py)
Q_NETZ, Q_KACHEL, Q_HA, Q_WERKZEUG = "netz", "kachel", "homeassistant", "werkzeug"  # eingebaute Quellen (quellenklasse.py)
_Q_LABELS = {Q_PROJEKT: "Projekt", Q_ZUGANG: "Zugang", Q_AUFGABE: "Aufgabe", Q_DATEI: "hochgeladene Datei",
             Q_NETZ: "Seite im eigenen Netz", Q_KACHEL: "Kachel", Q_HA: "Home Assistant", Q_WERKZEUG: "Werkzeug"}

_LABELS = {KIND_CRED: "Zugang", KIND_RULE: "Datenregel", KIND_SKILL: "Skill", KIND_SUB: "Teilaufgabe"}


def enabled(cfg: dict) -> bool:
    """Sperrt LLMitMir markierte Chats für externe Modelle? (Admin → Zugänge & Konnektoren, Standard: ja)"""
    return (cfg.get("credentials_policy") or {}).get("lock_chats", True) is not False


def locked(chat: dict | None) -> bool:
    """Trägt dieser Chat (oder diese Zusammenfassung eines Chats) die Markierung?"""
    return bool(((chat or {}).get(KEY) or {}).get("since"))


def reasons(chat: dict | None) -> list[dict]:
    return list(((chat or {}).get(KEY) or {}).get("reasons") or [])


def mark(chat: dict, kind: str, name: str, ts: float) -> bool:
    """Markierung setzen oder um einen Grund ergänzen. True, wenn sich etwas geändert hat."""
    if kind not in KINDS:
        raise ValueError(f"unbekannte Art {kind!r}")
    name = " ".join(str(name or "").split())[:100]
    cur = chat.get(KEY) if isinstance(chat.get(KEY), dict) else {}
    rs = [r for r in cur.get("reasons") or [] if isinstance(r, dict)]
    added = False
    if not any(r.get("kind") == kind and r.get("name") == name for r in rs) and len(rs) < MAX_REASONS:
        rs.append({"kind": kind, "name": name, "ts": ts})
        added = True
    if cur.get("since") and not added:
        return False
    chat[KEY] = {"since": cur.get("since") or ts, "reasons": rs}
    return True


def merge(target: dict, source: dict | None, ts: float) -> bool:
    """Die Gründe eines Chats in einen anderen übernehmen (Teilaufgabe → Hauptchat). True bei einer Änderung."""
    changed = False
    for r in reasons(source):
        if r.get("kind") in KINDS:
            changed = mark(target, r["kind"], r.get("name") or "", ts) or changed
    if locked(source) and not locked(target):
        changed = mark(target, KIND_SUB, (source or {}).get("title") or "", ts) or changed
    return changed


def effective(chat: dict | None, root: dict | None) -> list[dict]:
    """Gründe, aus denen ein Chat gesperrt ist: eigene und die seines Hauptchats. Leer = nicht gesperrt."""
    out = reasons(chat) if locked(chat) else []
    if root is not None and root is not chat and locked(root):
        out += [r for r in reasons(root) if r not in out]
        if not out:
            out = [{"kind": KIND_SUB, "name": root.get("title") or ""}]
    return out


def describe(rs: Iterable[dict], limit: int = 3) -> str:
    """„Zugang „Nextcloud“, Skill „Personalakte““ – höchstens ``limit`` Gründe, der Rest als Anzahl."""
    rs = [r for r in rs if r.get("kind") != KIND_SUB] or list(rs)
    parts = [f"{_LABELS.get(r.get('kind'), 'Quelle')} „{r.get('name')}“" if r.get("name") else _LABELS.get(r.get("kind"), "Quelle")
             for r in rs[:limit]]
    if len(rs) > limit:
        parts.append(f"{len(rs) - limit} weitere")
    return ", ".join(parts)


def why(rs: list[dict]) -> str:
    """Satz für die Person, wenn ein externes Modell hier nicht geht. Die Datenklasse geht vor: Sie gilt auch dann, wenn
    die Sperre für interne Daten abgeschaltet ist."""
    if k := next((r for r in rs if r.get("kind") == KIND_KLASSE), None):
        return (f"Datenklasse {DK.label(k['klasse'])} erfordert ein lokales Modell"
                + (f" ({k['name']})" if k.get("name") else "") + ".")
    src = describe(rs)
    return ("Dieser Chat enthält Daten, die nicht an externe Modelle dürfen"
            + (f" ({src})" if src else "") + ". Für ein externes Modell bitte einen neuen Chat beginnen.")


def creds_in_args(args: Any) -> set[str]:
    """Namen der Zugänge, die ein Aufruf benutzt hat (``zugang`` und Platzhalter ``{{cred:Name:feld}}``)."""
    if not isinstance(args, dict):
        return set()
    names = set()
    if isinstance(args.get("zugang"), str) and args["zugang"].strip():
        names.add(args["zugang"].strip())
    names |= set(C.placeholder_names(args))  # in den Texten selbst, wie beim Auflösen (nicht in der JSON-Form)
    return names


def _find(items: dict[str, dict], name_or_id: str) -> dict | None:
    if not name_or_id:
        return None
    if name_or_id in items:
        return items[name_or_id]
    low = str(name_or_id).strip().casefold()
    return next((x for x in items.values() if str(x.get("name") or "").casefold() == low), None)


def closed_creds(msg: dict, creds: dict[str, dict]) -> list[dict]:
    """Die für externe Modelle gesperrten Zugänge, die ein Werkzeug-Aufruf benutzt hat.

    Bevorzugt die beim Aufruf festgehaltenen IDs (``cred_ids``, übersteht Umbenennen); ältere Aufrufe über die Namen
    in den Argumenten. Ein gelöschter Zugang ist nicht mehr zu erkennen – er zählt nur über die IDs."""
    out: list[dict] = []
    ids = msg.get("cred_ids")
    found = [creds.get(i) or {"id": i, "name": i} for i in ids] if isinstance(ids, list) else [
        c for c in (_find(creds, n) for n in sorted(creds_in_args(msg.get("args")))) if c]
    for c in found:
        if not c.get("external") and c not in out:
            out.append(c)
    return out


def internal_skill(msg: dict, skills: dict[str, dict]) -> dict | None:
    """Der eigene Skill „nur für interne Modelle“, dessen Inhalt ein Aufruf geliefert hat (oder None).

    Bevorzugt die beim Aufruf festgehaltenen IDs (``skill_ids``). Ältere Aufrufe über den Namen in den Argumenten,
    gesucht wie im Werkzeug; passen mehrere, entscheidet die Überschrift des Ergebnisses, im Zweifel gilt der interne."""
    ids = msg.get("skill_ids")
    if isinstance(ids, list):
        found = [skills[i] for i in ids if i in skills]
    else:
        tool = msg.get("name") or ""
        args = msg.get("args") if isinstance(msg.get("args"), dict) else {}
        want = str(args.get("name") or "")
        if tool in SKILL_TOOLS:  # nur genauer Name oder ID
            low = want.strip().casefold()
            found = [s for s in skills.values() if low and (str(s.get("name") or "").casefold() == low or s.get("id") == want)]
        elif tool == "llmitmir_info" and selfdoc.section_of(args.get("teil")) == "skills":
            found = selfdoc.matches(skills.values(), want)
            text = str(msg.get("content") or "")
            found = [s for s in found if text.startswith(f"# Skill: {s.get('name')} (")] or found
        else:
            found = []
    return next((s for s in found if s.get("internal_only")), None)


def pinned_skills(chat: dict, skills: dict[str, dict]) -> list[str]:
    """Namen interner Skills, die bei der letzten Antwort nachweislich fest geladen im Systemprompt standen.

    Beleg ist der gespeicherte Kontext dieser Anfrage (``chat["ctx"]``, ctxparts.snapshot). ``skills_loaded`` allein
    zählt nicht: Das ist nur die Auswahl. Frühere Antworten lassen sich so nicht beurteilen."""
    ctx = chat.get("ctx") if isinstance(chat.get("ctx"), dict) else {}
    found = [skills.get(s.get("id") or "") for s in ctx.get("skills") or []
             if isinstance(s, dict) and s.get("source") == "pinned"]
    return [str(s.get("name") or "") for s in found if s and s.get("internal_only")]


def hits(msg: dict, creds: dict[str, dict], skills: dict[str, dict]) -> list[tuple[str, str]]:
    """Gründe (Art, Name), aus denen ein erfolgreicher Werkzeug-Aufruf einen Chat markiert."""
    if msg.get("role") != "tool" or msg.get("status") != "ok":
        return []
    out = [(KIND_CRED, str(c.get("name") or c.get("id") or "")) for c in closed_creds(msg, creds)]
    if msg.get("ext_block"):
        out.append((KIND_RULE, str(msg["ext_block"])))
    s = internal_skill(msg, skills)
    if s:
        out.append((KIND_SKILL, str(s.get("name") or "")))
    return out


def scanned(chat: dict) -> bool:
    """Ist an diesem Chat nichts mehr zu suchen (schon markiert oder mit der aktuellen Version durchsucht)?"""
    return locked(chat) or (chat.get(KEY) or {}).get("scanned", 0) >= SCAN_VERSION


def scan(chat: dict, creds: dict[str, dict], skills: dict[str, dict], ts: float) -> bool:
    """Einen alten Verlauf (ohne Markierung) nach internen Daten durchsuchen und den Chat markieren.

    Läuft je Chat und ``SCAN_VERSION`` einmal. Wurde der Chat schon von einer älteren Version durchsucht, zählen nur noch
    Skills: Zugänge und Datenregeln waren da schon bewertet, und ein seither gelöschter oder geschlossener Zugang soll
    nicht nachträglich sperren. True, wenn sich am Chat etwas geändert hat."""
    if scanned(chat):
        return False
    again = bool((chat.get(KEY) or {}).get("scanned"))
    changed = False
    for m in chat.get("messages") or []:
        for kind, name in hits(m, creds, skills):
            if kind == KIND_SKILL or not again:
                changed = mark(chat, kind, name, ts) or changed
    for name in pinned_skills(chat, skills):
        changed = mark(chat, KIND_SKILL, name, ts) or changed
    if not changed:
        chat[KEY] = fresh()
    return True


def fresh() -> dict:
    """Markierung eines neuen Chats: frei, und kein alter Verlauf zu durchsuchen."""
    return {"scanned": SCAN_VERSION}


def summary(chat: dict) -> dict | None:
    """Was die Seitenleiste und das Modellmenü brauchen (in ``chat_summary``)."""
    return {"since": chat[KEY]["since"], "reasons": reasons(chat)} if locked(chat) else None


# ------------------------------------------------------------------ Datenklasse des Chats (KI-Strategie P0.4)

def _marke(chat: dict | None) -> dict:
    m = (chat or {}).get(KLASSE_KEY)
    return m if isinstance(m, dict) else {}


def klasse_von(chat: dict | None) -> str | None:
    """Höchste gemerkte Klasse. None: noch nichts berührt. Eine unlesbare Marke gilt als höchste Klasse (fail closed)."""
    if not (chat or {}).get(KLASSE_KEY):
        return None
    return DK.normal(_marke(chat).get("klasse") or "unlesbar")


def klasse_personenbezogen(chat: dict | None) -> bool:
    return bool(_marke(chat).get("personenbezogen"))


def klasse_quellen(chat: dict | None) -> list[dict]:
    return [q for q in _marke(chat).get("quellen") or [] if isinstance(q, dict) and {"art", "name", "klasse"} <= q.keys()]


def klasse_merken(chat: dict, klasse: str, art: str, name: str, ts: float, personenbezogen: bool = False) -> bool:
    """Eine berührte Klasse am Chat festhalten. Sie steigt nur. True bei einer Änderung."""
    if art not in _Q_LABELS:
        raise ValueError(f"unbekannte Quelle {art!r}")
    alt, neu = klasse_von(chat), DK.normal(klasse)
    quellen = klasse_quellen(chat)
    q = {"art": art, "name": " ".join(str(name or "").split())[:100], "klasse": neu}
    dazu = q not in quellen and len(quellen) < MAX_REASONS
    hoch = DK.hoechste([neu] if alt is None else [alt, neu])
    pb = klasse_personenbezogen(chat) or bool(personenbezogen)
    if not dazu and hoch == alt and pb == klasse_personenbezogen(chat):
        return False
    chat[KLASSE_KEY] = {"klasse": hoch, "personenbezogen": pb, "seit": _marke(chat).get("seit") or ts,
                        "quellen": [*quellen, q] if dazu else quellen}
    return True


def klasse_uebernehmen(ziel: dict, quelle: dict | None, ts: float) -> bool:
    """Klasse und Quellen einer Teilaufgabe in den Chat darüber übernehmen. True bei einer Änderung."""
    if klasse_von(quelle) is None:
        return False
    geaendert = False
    for q in klasse_quellen(quelle):
        if q["art"] in _Q_LABELS:
            geaendert = klasse_merken(ziel, q["klasse"], q["art"], q["name"], ts) or geaendert
    # die Klasse selbst zählt auch, wenn ihre Quelle nicht (mehr) in der gekürzten Liste steht
    hoch = DK.hoechste([k for k in (klasse_von(ziel), klasse_von(quelle)) if k])
    pb = klasse_personenbezogen(ziel) or klasse_personenbezogen(quelle)
    if hoch != klasse_von(ziel) or pb != klasse_personenbezogen(ziel):
        ziel[KLASSE_KEY] = {"klasse": hoch, "personenbezogen": pb, "seit": _marke(ziel).get("seit") or ts,
                            "quellen": klasse_quellen(ziel)}
        geaendert = True
    return geaendert


def klasse_grund(klasse: str, quellen: Iterable[dict], limit: int = 3) -> dict:
    """Grund für ``why``: die Klasse und bis zu ``limit`` Quellen, die sie verursacht haben."""
    namen = list(dict.fromkeys(f"{_Q_LABELS[q['art']]} „{q['name']}“" if q.get("name") else _Q_LABELS[q["art"]]
                               for q in quellen if q.get("art") in _Q_LABELS and DK.normal(q.get("klasse")) == klasse))
    mehr = [f"{len(namen) - limit} weitere"] if len(namen) > limit else []
    return {"kind": KIND_KLASSE, "klasse": klasse, "name": ", ".join(namen[:limit] + mehr)}


def klasse_summary(chat: dict) -> dict:
    """Feld für ``chat_summary``. Ohne Marke leer, damit sich ohne Gruppen-Policy nichts ändert."""
    return {KLASSE_KEY: chat[KLASSE_KEY]} if chat.get(KLASSE_KEY) else {}

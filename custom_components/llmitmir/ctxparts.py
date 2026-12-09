"""Kontext aufgeschlüsselt: woraus eine Modellanfrage besteht (Session Rail im Split-Screen).

Beim Bauen jeder Anfrage misst LLMitMir die Teile in Zeichen: Bausteine des Systemprompts (Grundregeln, Vorgaben des
Admins, Skill-Verzeichnis, persönliche Hinweise, Projekt, Zugänge, Konnektoren), Werkzeugbeschreibungen (je Gruppe,
MCP-Werkzeuge einzeln) und den Verlauf (Nachrichten, Werkzeugergebnisse, geladene Skills, Anhänge und Bilder,
Zusammenfassung). Nach der Antwort rechnet ``snapshot`` die Zeichen anteilig auf die echte Zahl der ``prompt_tokens``
hoch, die der Anbieter meldet. Die Teile sind damit eine Schätzung, ihre Summe stimmt aber mit der echten Zahl überein.

Die Oberfläche zeigt zehn Gruppen (``GROUPS``); Gruppen mit Einzelheiten (Werkzeuge je Gruppe, MCP-Werkzeuge,
Anweisungen, Skills, Zugänge) lassen sich aufklappen.

Gespeichert werden nur Mengen und Namen, nie Inhalte. Das Modul kennt Home Assistant nicht, damit ``tests/`` es
prüfen kann.
"""
from __future__ import annotations

import json
from typing import Any

CHARS_PER_TOKEN = 3.2      # wie die Schätzung beim Kürzen (agent._estimate)
IMAGE_CHARS = 3000         # ein Bild zählt beim Kürzen so viel wie 3000 Zeichen
SKILL_TOOLS = {"skill_load", "skill_file"}
SHORTENED_MARK = "(älteres Ergebnis gekürzt)"

# Feine Arten (beim Messen). Bausteine des Systemprompts:
PROMPT_KINDS = ("system", "admin", "skills_index", "memory", "project", "creds", "connectors")
KINDS = PROMPT_KINDS + ("tools", "mcp", "messages", "tool_results", "skills", "files", "summary")

# Gruppen für die Anzeige (Rückmeldung C3, 30.11.2026), in der Reihenfolge bei gleichem Anteil:
GROUPS: dict[str, tuple[str, ...]] = {
    "messages": ("messages",),                 # Nachrichten der Person und des Modells, Werkzeugaufrufe
    "tool_results": ("tool_results",),
    "summary": ("summary",),                   # älterer Verlauf zusammengefasst (ADR 0010/0017)
    "files": ("files",),
    "tools": ("tools",),                       # eingebaute Werkzeuge, je Gruppe
    "mcp": ("mcp",),                           # Werkzeuge der MCP-Server, einzeln
    "system": ("system",),                     # Grundregeln von LLMitMir
    "instructions": ("admin", "memory", "project"),  # Vorgaben des Admins, persönliche Hinweise, Projekt
    "skills": ("skills_index", "skills"),      # Verzeichnis und geladene Skills
    "creds": ("creds", "connectors"),          # Zugänge und Konnektor-Anweisungen
}
# Was nicht zum Verlauf gehört (Systemprompt und Werkzeuge): fürs Zusammenfassen langer Chats (modelswitch.overhead)
OVERHEAD = ("system", "admin", "skills_index", "memory", "project", "creds", "connectors", "tools", "mcp")


def prompt_sizes(total: int, sizes: dict[str, int]) -> dict[str, int]:
    """Bausteine des Systemprompts in Zeichen. Was keinem Baustein gehört, sind die Grundregeln („system“)."""
    # „skills“: fest geladene Skills im Systemprompt (ADR-0022) – zählen zum Teil „Skills“, nicht zu den Grundregeln
    known = {k: int(v) for k, v in sizes.items() if (k in PROMPT_KINDS or k == "skills") and k != "system" and v}
    return {"system": max(0, int(total) - sum(known.values())), **known}


def tool_chars(specs_by_group: dict[str, list[dict]]) -> dict[str, int]:
    """Werkzeugbeschreibungen je Gruppe in Zeichen (so, wie sie in der Anfrage stehen)."""
    out: dict[str, int] = {}
    for g, specs in specs_by_group.items():
        n = sum(len(json.dumps(s, ensure_ascii=False)) for s in specs)
        if n:
            out[g] = out.get(g, 0) + n
    return out


def _text_len(content: Any) -> tuple[int, int]:
    """(Zeichen Text, Zeichen für Bilder) eines Nachrichteninhalts."""
    if isinstance(content, list):
        text = sum(len(str(p.get("text") or "")) for p in content if isinstance(p, dict) and p.get("type") == "text")
        imgs = sum(1 for p in content if isinstance(p, dict) and p.get("type") != "text")
        return text, imgs * IMAGE_CHARS
    return len(str(content or "")), 0


def _attachment_note(content: Any) -> int:
    """Länge des Hinweises auf Anhänge („[Anhänge im Arbeitsbereich: …]“) – zählt zu „Anhänge und Bilder“."""
    text = content if isinstance(content, str) else " ".join(
        str(p.get("text") or "") for p in content or [] if isinstance(p, dict) and p.get("type") == "text")
    i = text.rfind("\n\n[Anhänge im Arbeitsbereich: ")
    return len(text) - i if i >= 0 else 0


def skill_name(content: str) -> str:
    """Name eines geladenen Skills aus dem Ergebnis von ``skill_load`` („# Skill: Name …“), sonst leer."""
    first = str(content or "").split("\n", 1)[0]
    if not first.startswith("# Skill: "):
        return ""
    name = first[len("# Skill: "):]
    return name.split(" (zentrale Vorgabe", 1)[0].strip()


def measure(sent: list[dict], prompt: dict[str, int], tools: dict[str, int], chat_messages: list[dict],
            always: list[dict] | None = None, stats: dict | None = None, mcp: list[dict] | None = None,
            deferred: list[str] | None = None, project: str = "", pinned: list[dict] | None = None) -> dict:
    """Teile einer Anfrage in Zeichen.

    ``sent``: die Nachrichten, wie sie (nach dem Kürzen) an das Modell gehen; die erste ist der Systemprompt.
    ``prompt``: Bausteine des Systemprompts (``prompt_sizes``). ``tools``: Zeichen je Werkzeuggruppe (ohne MCP).
    ``chat_messages``: der gespeicherte Verlauf (für Werkzeugnamen und Skills). ``always``: Skills „immer aktiv“ des
    Admins mit ``name``, ``id`` und ``chars``. ``stats``: was ``_fit_context`` gekürzt hat. ``mcp``: MCP-Werkzeuge
    einzeln (``name``, ``connector``, ``chars``). ``deferred``: Werkzeuggruppen, die erst nach Rückfrage gelten.
    ``project``: Name des Projekts (Anweisungen). ``pinned``: fest geladene Skills im Systemprompt (ADR-0022) mit
    ``name``, ``id`` und ``chars``.
    """
    stats = stats or {}
    chars = {k: 0 for k in KINDS}
    for k, v in prompt.items():
        if k in chars:
            chars[k] += int(v)
    tools = {g: int(v) for g, v in tools.items() if g != "mcp" and v}
    mcp = [dict(x, chars=int(x.get("chars") or 0)) for x in mcp or [] if x.get("chars")]
    chars["tools"] = sum(tools.values())
    chars["mcp"] = sum(x["chars"] for x in mcp)
    names = {m.get("tool_call_id"): m for m in chat_messages if m.get("role") == "tool" and m.get("tool_call_id")}
    loaded: dict[str, dict] = {}
    for m in sent[1:] if sent and sent[0].get("role") == "system" else sent:
        role = m.get("role")
        text, img = _text_len(m.get("content"))
        if role == "tool":
            src = names.get(m.get("tool_call_id")) or {}
            if src.get("name") in SKILL_TOOLS and not str(src.get("content") or "").startswith("Fehler"):
                chars["skills"] += text
                nm = skill_name(src.get("content") or "") if src.get("name") == "skill_load" else ""
                nm = nm or str((src.get("args") or {}).get("name") or "")
                if nm:
                    e = loaded.setdefault(nm.casefold(), {"name": nm, "chars": 0, "shortened": False})
                    e["chars"] += text
                    e["shortened"] = e["shortened"] or SHORTENED_MARK in str(m.get("content") or "")
            else:
                chars["tool_results"] += text
            continue
        if role == "summary":
            chars["summary"] += text + img
            continue
        note = _attachment_note(m.get("content")) if role == "user" else 0
        chars["files"] += note + img
        chars["messages"] += text - note
        if m.get("tool_calls"):
            chars["messages"] += len(json.dumps(m["tool_calls"], ensure_ascii=False))
    # geladene Skills, die beim Kürzen ganz herausgefallen sind
    gone: dict[str, dict] = {}
    for m in chat_messages:
        if m.get("role") != "tool" or m.get("name") not in SKILL_TOOLS or str(m.get("content") or "").startswith("Fehler"):
            continue
        nm = (skill_name(m.get("content") or "") if m.get("name") == "skill_load" else "") or str((m.get("args") or {}).get("name") or "")
        if nm and nm.casefold() not in loaded:
            gone.setdefault(nm.casefold(), {"name": nm, "chars": 0, "gone": True})
    skills = [{"name": s["name"], "id": s.get("id"), "central": True, "source": "always", "chars": int(s.get("chars") or 0)}
              for s in always or []]
    skills += [{"name": s["name"], "id": s.get("id"), "source": "pinned", "chars": int(s.get("chars") or 0)}
               for s in pinned or []]
    skills += [{"name": e["name"], "source": "loaded", "chars": e["chars"],
                "state": "gekuerzt" if e["shortened"] else "ok"} for e in loaded.values()]
    skills += [{"name": e["name"], "source": "loaded", "chars": 0, "state": "weg"} for e in gone.values()]
    return {"chars": chars, "tools": tools, "mcp": mcp, "deferred": sorted(set(deferred or []) & set(tools)),
            "project": str(project or ""), "skills": skills,
            "trimmed": {"shortened": int(stats.get("shortened") or 0), "dropped": int(stats.get("dropped") or 0)}}


def _apportion(values: dict[str, int], total: int) -> dict[str, int]:
    """Ganze Zahlen im Verhältnis von ``values``, die zusammen genau ``total`` ergeben (größter Rest zuerst)."""
    s = sum(v for v in values.values() if v > 0)
    if s <= 0 or total <= 0:
        return {k: 0 for k in values}
    raw = {k: max(0, v) * total / s for k, v in values.items()}
    out = {k: int(x) for k, x in raw.items()}
    rest = total - sum(out.values())
    for k in sorted(raw, key=lambda k: (raw[k] - out[k], raw[k]), reverse=True)[:rest]:
        out[k] += 1
    return out


def _items(entries: list[tuple[str, dict, int]], total: int) -> list[dict]:
    """Einzelheiten einer Gruppe: ``(Schlüssel, Angaben, Zeichen)`` anteilig auf ``total`` Tokens, absteigend."""
    entries = [e for e in entries if e[2] > 0]
    tok = _apportion({k: c for k, _a, c in entries}, total)
    out = [dict(a, key=k, tokens=tok.get(k, 0)) for k, a, _c in entries]
    return sorted([x for x in out if x["tokens"] > 0], key=lambda x: -x["tokens"])


def snapshot(m: dict, prompt_tokens: int, completion_tokens: int, model: str, at: float,
             resolve: Any = None, compact_at: int | None = None, trim_at: int | None = None) -> dict:
    """Ergebnis für die Oberfläche: Tokens je Gruppe (absteigend) mit Einzelheiten, Skills und Kürzungen.

    Die Zeichen werden auf ``prompt_tokens`` hochgerechnet; meldet der Anbieter keine, gilt die Schätzung
    (Zeichen / 3,2). Die Antwort des Modells (``completion_tokens``) steht ab der nächsten Anfrage im Verlauf und
    zählt deshalb schon jetzt zu den Nachrichten. ``resolve(name)`` liefert zu einem geladenen Skill ``(id, zentral)``.
    ``compact_at``: ab wie viel Prozent lange Chats bei diesem Modell zusammengefasst werden (None = aus; die Rail zeigt
    den Puffer). ``trim_at``: ab wie viel Prozent gekürzt wird (modelswitch.trim_pct).
    """
    chars = {k: int(v) for k, v in (m.get("chars") or {}).items()}
    if "history" in chars:  # Messung von vor der Gliederung C3
        chars["messages"] = chars.get("messages", 0) + chars.pop("history")
    total_chars = sum(v for v in chars.values() if v > 0)
    est = int(total_chars / CHARS_PER_TOKEN)
    prompt_tokens = int(prompt_tokens or 0)
    tokens_total = prompt_tokens if prompt_tokens > 0 else est
    per = _apportion(chars, tokens_total)
    per["messages"] = per.get("messages", 0) + max(0, int(completion_tokens or 0))
    factor = tokens_total / total_chars if total_chars else 1 / CHARS_PER_TOKEN

    skills = []
    for s in m.get("skills") or []:
        e = {"name": s["name"], "source": s["source"], "tokens": round(int(s.get("chars") or 0) * factor),
             "state": s.get("state") or "ok"}
        if s["source"] == "always":
            e.update(id=s.get("id"), central=True)
        elif resolve is not None:
            sid, central = resolve(s["name"])
            e.update(id=sid, central=central)
        skills.append(e)

    tools = {g: int(v) for g, v in (m.get("tools") or {}).items() if v}
    deferred = set(m.get("deferred") or [])
    always = [s for s in m.get("skills") or [] if s.get("source") == "always"]
    loaded = [s for s in m.get("skills") or [] if s.get("source") != "always" and s.get("chars")]
    details: dict[str, list[tuple[str, dict, int]]] = {
        "tools": [(f"group:{g}", {"group": g, **({"deferred": True} if g in deferred else {})}, c) for g, c in tools.items()],
        "mcp": [(f"mcp:{x.get('name')}", {"name": x.get("name"), "connector": x.get("connector") or ""}, x["chars"])
                for x in m.get("mcp") or []],
        "instructions": [(f"admin:{s['name']}", {"part": "admin", "name": s["name"], "id": s.get("id")},
                          int(s.get("chars") or 0)) for s in always]
                        # ohne Einzelangaben (ältere Messung): eine Zeile; die Einleitung verteilt sich auf die Vorgaben
                        + ([] if always else [("admin", {"part": "admin"}, chars.get("admin", 0))])
                        + [("memory", {"part": "memory"}, chars.get("memory", 0)),
                           ("project", {"part": "project", "name": m.get("project") or ""}, chars.get("project", 0))],
        "skills": [("index", {"part": "index"}, chars.get("skills_index", 0))]
                  + [(f"skill:{s['name']}", {"part": "loaded", "name": s["name"], "state": s.get("state") or "ok"},
                      int(s.get("chars") or 0)) for s in loaded],
        "creds": [("creds", {"part": "creds"}, chars.get("creds", 0)), ("connectors", {"part": "connectors"}, chars.get("connectors", 0))],
    }
    order = {k: i for i, k in enumerate(GROUPS)}
    parts = []
    for g, fine in GROUPS.items():
        n = sum(per.get(k, 0) for k in fine)
        if n <= 0:
            continue
        p: dict[str, Any] = {"kind": g, "tokens": n}
        if g in details:
            items = _items(details[g], n)
            if len(items) > 1 or g in ("tools", "mcp", "instructions"):
                p["items"] = items
        parts.append(p)
    parts.sort(key=lambda p: (-p["tokens"], order.get(p["kind"], 99)))
    return {
        "at": at, "model": model, "estimated": prompt_tokens <= 0,
        "prompt": tokens_total, "completion": max(0, int(completion_tokens or 0)),
        "parts": parts,
        "overhead": sum(per.get(k, 0) for k in OVERHEAD),
        "compact_at": int(compact_at) if compact_at else None,
        "trim_at": int(trim_at) if trim_at else None,
        "skills": skills,
        "trimmed": dict(m.get("trimmed") or {"shortened": 0, "dropped": 0}),
    }


def compacted(snapshot: Any, messages_tokens: int, tool_tokens: int, summary_tokens: int, at: float) -> dict | None:
    """Anzeige direkt nach dem Verdichten (Session Rail, Kontext-Ring): Bis zur nächsten Anfrage gibt es keine neue
    Messung. Systemprompt und Werkzeuge bleiben wie gemessen, Verlauf und Zusammenfassung werden neu geschätzt.
    None ohne frühere Messung (dann zeigt die Oberfläche bis zur nächsten Antwort nichts Neues)."""
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get("parts"), list):
        return None
    order = {k: i for i, k in enumerate(GROUPS)}
    keep = [dict(p) for p in snapshot["parts"] if p.get("kind") not in ("messages", "tool_results", "summary")]
    fresh = [{"kind": k, "tokens": int(n)} for k, n in (("messages", messages_tokens), ("tool_results", tool_tokens),
                                                         ("summary", summary_tokens)) if int(n or 0) > 0]
    parts = keep + fresh
    parts.sort(key=lambda p: (-int(p.get("tokens") or 0), order.get(p.get("kind"), 99)))
    out = dict(snapshot)
    out.update(at=at, estimated=True, compacted=True, parts=parts, completion=0,
               prompt=sum(int(p.get("tokens") or 0) for p in parts),
               trimmed={"shortened": 0, "dropped": 0})
    return out

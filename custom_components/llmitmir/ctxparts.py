"""Kontext aufgeschlüsselt: woraus eine Modellanfrage besteht (Session Rail im Split-Screen).

Beim Bauen jeder Anfrage misst LLMitMir die Teile in Zeichen: Bausteine des Systemprompts (Grundregeln, Vorgaben des
Admins, Skill-Verzeichnis, persönliche Hinweise, Projekt, Zugänge), Werkzeugbeschreibungen je Gruppe und den Verlauf
(Nachrichten, Werkzeugergebnisse, geladene Skills, Anhänge und Bilder). Nach der Antwort rechnet ``snapshot`` die
Zeichen anteilig auf die echte Zahl der ``prompt_tokens`` hoch, die der Anbieter meldet. Die Teile sind damit eine
Schätzung, ihre Summe stimmt aber mit der echten Zahl überein.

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

# Arten in der Reihenfolge, in der sie bei gleichem Anteil erscheinen. „summary“ kommt mit dem Modellwechsel
# (Paket 6): Nachrichten mit der Rolle „summary“ zählen dann hier statt im Verlauf.
PROMPT_KINDS = ("system", "admin", "skills_index", "memory", "project", "creds")
KINDS = PROMPT_KINDS + ("tools", "history", "tool_results", "skills", "files", "summary")


def prompt_sizes(total: int, sizes: dict[str, int]) -> dict[str, int]:
    """Bausteine des Systemprompts in Zeichen. Was keinem Baustein gehört, sind die Grundregeln („system“)."""
    known = {k: int(v) for k, v in sizes.items() if k in PROMPT_KINDS and k != "system" and v}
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
            always: list[dict] | None = None, stats: dict | None = None) -> dict:
    """Teile einer Anfrage in Zeichen.

    ``sent``: die Nachrichten, wie sie (nach dem Kürzen) an das Modell gehen; die erste ist der Systemprompt.
    ``prompt``: Bausteine des Systemprompts (``prompt_sizes``). ``tools``: Zeichen je Werkzeuggruppe.
    ``chat_messages``: der gespeicherte Verlauf (für Werkzeugnamen und Skills). ``always``: Skills „immer aktiv“ des
    Admins mit ``name``, ``id`` und ``chars``. ``stats``: was ``_fit_context`` gekürzt hat.
    """
    stats = stats or {}
    chars = {k: 0 for k in KINDS}
    for k, v in prompt.items():
        if k in chars:
            chars[k] += int(v)
    chars["tools"] = sum(tools.values())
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
        chars["history"] += text - note
        if m.get("tool_calls"):
            chars["history"] += len(json.dumps(m["tool_calls"], ensure_ascii=False))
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
    skills += [{"name": e["name"], "source": "loaded", "chars": e["chars"],
                "state": "gekuerzt" if e["shortened"] else "ok"} for e in loaded.values()]
    skills += [{"name": e["name"], "source": "loaded", "chars": 0, "state": "weg"} for e in gone.values()]
    return {"chars": chars, "tools": dict(tools), "skills": skills,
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


def snapshot(m: dict, prompt_tokens: int, completion_tokens: int, model: str, at: float,
             resolve: Any = None) -> dict:
    """Ergebnis für die Oberfläche: Tokens je Art (absteigend), je Werkzeuggruppe, Skills und Kürzungen.

    Die Zeichen werden auf ``prompt_tokens`` hochgerechnet; meldet der Anbieter keine, gilt die Schätzung
    (Zeichen / 3,2). Die Antwort des Modells (``completion_tokens``) steht ab der nächsten Anfrage im Verlauf und
    zählt deshalb schon jetzt dazu. ``resolve(name)`` liefert zu einem geladenen Skill ``(id, zentral)``.
    """
    chars = dict(m.get("chars") or {})
    tools = {g: int(v) for g, v in (m.get("tools") or {}).items() if v}
    total_chars = sum(v for v in chars.values() if v > 0)
    est = int(total_chars / CHARS_PER_TOKEN)
    prompt_tokens = int(prompt_tokens or 0)
    tokens_total = prompt_tokens if prompt_tokens > 0 else est
    per = _apportion(chars, tokens_total)
    per["history"] = per.get("history", 0) + max(0, int(completion_tokens or 0))
    tool_tok = _apportion(tools, per.get("tools", 0))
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
    order = {k: i for i, k in enumerate(KINDS)}
    return {
        "at": at, "model": model, "estimated": prompt_tokens <= 0,
        "prompt": tokens_total, "completion": max(0, int(completion_tokens or 0)),
        "parts": [{"kind": k, "tokens": v} for k, v in sorted(per.items(), key=lambda kv: (-kv[1], order.get(kv[0], 99))) if v > 0],
        "tools": [{"group": g, "tokens": v} for g, v in sorted(tool_tok.items(), key=lambda kv: (-kv[1], kv[0])) if v > 0],
        "skills": skills,
        "trimmed": dict(m.get("trimmed") or {"shortened": 0, "dropped": 0}),
    }

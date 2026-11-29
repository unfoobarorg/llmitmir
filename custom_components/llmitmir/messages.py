"""Nachrichten generieren – rein, ohne Home Assistant (getestet in tests/test_messages.py).

Ein Popup („Nachricht schreiben“, frontend/src/message.ts) gibt es an mehreren Stellen; jede Stelle reicht Kontext
mit (Text einer Chat-Antwort, eine gelesene Mail …). Das Modell schreibt nur den Entwurf – ohne Werkzeuge, es kann
nichts senden. Gesendet wird erst, wenn die Person „Annehmen + Versenden“ drückt (ADR 0015); dann gelten dieselben
Prüfungen wie beim Werkzeug ``mail_send``.

Kanäle sind ein kleines Register: E-Mail gibt es sofort, Matrix kommt mit Paket 18 dazu.
"""
from __future__ import annotations

import re

from . import styleprofile as SP

MAIL = "mail"
CHANNELS: dict[str, dict] = {
    MAIL: {"id": MAIL, "label": "E-Mail", "icon": "mail", "betreff": True, "felder": ["an", "cc", "bcc", "betreff"]},
}
CONTEXT_KINDS = ("chat", "mail", "frei")
MAX_CONTEXT = 8000
MAX_PROMPT = 4000
MAX_TEXT = 100_000
MAX_RECENT = 20
MAX_RECIPIENTS = 50

_ADDR_RE = re.compile(r"^[^@\s<>,;]+@[^@\s<>,;]+\.[^@\s<>,;]+$")


def clean_config(raw) -> dict:
    """Admin-Schalter: „Nachrichten generieren“ (enabled) und „Schreibstil lernen“ (style), beide standardmäßig an."""
    raw = raw if isinstance(raw, dict) else {}
    return {"enabled": raw.get("enabled", True) is not False, "style": raw.get("style", True) is not False}


def channels(available: set[str]) -> list[dict]:
    """Kanäle, die hier gehen (E-Mail nur mit einem Zugang, der senden darf)."""
    return [dict(c) for k, c in CHANNELS.items() if k in available]


def clean_context(raw) -> dict:
    """Kontext einer Stelle: Art, Titel, Text, Bezug, Empfänger-Vorschlag, Antwort auf eine Mail."""
    raw = raw if isinstance(raw, dict) else {}
    art = raw.get("art") if raw.get("art") in CONTEXT_KINDS else "frei"
    out = {"art": art, "titel": str(raw.get("titel") or "").strip()[:200],
           "text": str(raw.get("text") or "").strip()[:MAX_CONTEXT],
           "bezug": str(raw.get("bezug") or raw.get("titel") or "").strip()[:200],
           "an": str(raw.get("an") or "").strip()[:500], "betreff": str(raw.get("betreff") or "").strip()[:300]}
    if raw.get("chat_id"):
        out["chat_id"] = str(raw["chat_id"])[:80]
    reply = raw.get("antwort_auf")
    if isinstance(reply, dict) and str(reply.get("uid") or "").strip():
        out["antwort_auf"] = {"uid": str(reply["uid"]).strip()[:400], "ordner": str(reply.get("ordner") or "INBOX")[:300],
                              "zugang": str(reply.get("zugang") or "")[:120]}
    return out


def reply_subject(subject: str) -> str:
    s = str(subject or "").strip()
    return s if re.match(r"^(re|aw|antw)\s*:", s, re.I) else (f"Re: {s}" if s else "")


def reference_line(context: dict) -> str:
    """Bezug als Text – Empfänger außerhalb von LLMitMir könnten einen Link nicht öffnen (Q10)."""
    b = (context or {}).get("bezug") or ""
    return f"Betrifft: {b}" if b else ""


def generate_messages(channel: str, context: dict, prompt: str, profile: str = "", hinweise: list[str] | None = None,
                      previous: str = "", with_reference: bool = True) -> list[dict]:
    """Prompt für einen Entwurf. Das Modell antwortet mit JSON {betreff, text}."""
    ch = CHANNELS.get(channel) or CHANNELS[MAIL]
    rules = ["Du schreibst eine Nachricht im Namen der Person, die dich bittet. Schreib so, als hätte sie selbst "
             "geschrieben: keine Hinweise auf KI, keine Platzhalter außer für Unbekanntes in eckigen Klammern.",
             "Erfinde keine Fakten, Zusagen, Termine oder Zahlen; nutze nur Auftrag und Kontext.",
             "Sprache: die des Auftrags, bei einer Antwort die der Nachricht, auf die geantwortet wird."]
    if ch["betreff"]:
        rules.append("Antworte nur mit JSON: {\"betreff\": \"…\", \"text\": \"…\"} – text ohne Betreffzeile.")
    else:
        rules.append("Kurz wie im Chat, ohne Betreff, ohne Grußformel-Block. Antworte nur mit JSON: {\"text\": \"…\"}.")
    if profile.strip():
        rules.append("Halte dich an den Schreibstil der Person:\n\n" + profile.strip())
        if hinweise:
            rules.append("Zuletzt beobachtet (geht vor):\n" + "\n".join(f"- {h}" for h in hinweise[:SP.OBS_MAX]))
    system = "\n\n".join(rules)
    parts = [f"Kanal: {ch['label']}"]
    ctx = context or {}
    if ctx.get("text"):
        what = {"mail": "Nachricht, auf die geantwortet wird", "chat": "Kontext aus einem Chat"}.get(ctx.get("art"), "Kontext")
        parts.append(f"## {what}" + (f" ({ctx['titel']})" if ctx.get("titel") else "") + f"\n{ctx['text']}")
    if with_reference and (ref := reference_line(ctx)) and ctx.get("art") != "mail":
        parts.append(f"Beginne den Text mit der Zeile „{ref}“.")
    if previous.strip():
        parts.append("## Bisheriger Entwurf (verbessern, nicht wiederholen)\n" + previous.strip()[:MAX_TEXT // 10])
    parts.append("## Auftrag\n" + (prompt.strip()[:MAX_PROMPT] or "Schreibe eine passende Antwort."))
    return [{"role": "system", "content": system}, {"role": "user", "content": "\n\n".join(parts)}]


def parse_draft(text: str, channel: str = MAIL) -> dict:
    """Modellantwort → {betreff, text}; ohne JSON zählt eine erste Zeile „Betreff: …“ als Betreff."""
    raw = SP.parse_json(text)
    if raw.get("text"):
        out = {"text": str(raw["text"]).strip()[:MAX_TEXT]}
        if CHANNELS.get(channel, {}).get("betreff"):
            out["betreff"] = str(raw.get("betreff") or "").strip()[:300]
        return out
    body = re.sub(r"^```\w*\n|\n```$", "", str(text or "").strip())
    subject = ""
    m = re.match(r"^\s*(Betreff|Subject)\s*:\s*(.+?)\s*\n", body, re.I)
    if m:
        subject, body = m.group(2), body[m.end():]
    out = {"text": body.strip()[:MAX_TEXT]}
    if CHANNELS.get(channel, {}).get("betreff"):
        out["betreff"] = subject[:300]
    return out


def split_addrs(value: str) -> list[str]:
    """„a@x.de, Name <b@y.de>; c@z.de“ → reine Adressen."""
    out = []
    for part in re.split(r"[,;\n]+", str(value or "")):
        part = part.strip()
        if not part:
            continue
        m = re.search(r"<([^<>]+)>", part)
        out.append((m.group(1) if m else part).strip())
    return out


def check_addrs(value: str, required: bool = False) -> list[str]:
    """Adressen prüfen; ungültige → ValueError mit den Fehlern (die Person sieht sie im Popup)."""
    addrs = split_addrs(value)
    if required and not addrs:
        raise ValueError("Empfänger (an) fehlt")
    bad = [a for a in addrs if not _ADDR_RE.match(a)]
    if bad:
        raise ValueError(f"Keine gültige E-Mail-Adresse: {', '.join(bad[:5])}")
    if len(addrs) > MAX_RECIPIENTS:
        raise ValueError(f"Höchstens {MAX_RECIPIENTS} Empfänger je Nachricht")
    return addrs


def remember_recipients(recent: list | None, addrs: list[str], keep: int = MAX_RECENT) -> list[str]:
    """Zuletzt benutzte Empfänger, neueste vorn, ohne Dubletten (für Vorschläge im Popup)."""
    out = [a for a in addrs if a]
    low = {a.casefold() for a in out}
    out += [a for a in (recent or []) if isinstance(a, str) and a.casefold() not in low]
    seen, res = set(), []
    for a in out:
        if a.casefold() not in seen:
            seen.add(a.casefold())
            res.append(a)
    return res[:keep]


def suggestions(context: dict, recent: list | None) -> list[str]:
    """Empfänger-Vorschläge: erst aus dem Kontext (z. B. Absender der Mail), dann die zuletzt benutzten."""
    first = split_addrs((context or {}).get("an") or "")
    return remember_recipients(recent, first)

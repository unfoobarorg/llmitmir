"""Schreibstil lernen und als Profil festhalten – rein, ohne Home Assistant (getestet in tests/test_style.py).

Der Stil-Analyser liest eigene Texte der Person (gesendete Mails, Dokumente, eingefügte Texte), bereinigt sie und
lässt ein internes Modell den Stil in Stufen beschreiben: erst je Stapel einer Textart, dann zusammengeführt zu einem
Profil. Das Profil ist ein persönlicher Skill („Mein Schreibstil“, ``style_profile``), standardmäßig „Nur für
interne Modelle“ (ADR 0015).

Datensparsamkeit:
- Rohtexte werden nie gespeichert. Sie liegen nur im Arbeitsspeicher, solange die Analyse läuft (tools/style.py).
- Vor der Analyse fallen Zitate, Weiterleitungen und Signaturen weg; Mail-Adressen, Telefonnummern, Links und IBANs
  werden durch Platzhalter ersetzt.
- Das Profil enthält Regeln und höchstens ``MAX_EXAMPLES`` kurze Beispiele je Abschnitt – ohne Daten Dritter, die
  Person sieht alles auf der Änderungskarte, bevor es gespeichert wird.

Lernen aus Korrekturen: Ändert die Person einen generierten Entwurf vor dem Senden stark, hält LLMitMir eine
Beobachtung auf Regelebene fest (z. B. „kürzt Grußformeln“), nie den Text. Ab ``OBS_SUGGEST`` Beobachtungen schlägt
es eine Änderung am Profil vor; von selbst ändert sich das Profil nie.
"""
from __future__ import annotations

import difflib
import hashlib
import json
import re
import time
import uuid

MARK = "style_profile"             # Kennzeichen am Skill
OBS_KEY = "style_observations"     # Beobachtungen aus Korrekturen, am Skill gespeichert (verschwinden mit ihm)
PROFILE_NAME = "Mein Schreibstil"
PROFILE_DESCRIPTION = ("Schreibstil der Person. Vor jedem Text, den du in ihrem Namen schreibst (Mail, Chatnachricht, "
                       "Antwort), laden und dich daran halten.")

# Textarten = Abschnitte des Profils
FORMAL, COLLEAGUE, CHAT, DOC = "foermlich", "kollegial", "chat", "doku"
KINDS = (FORMAL, COLLEAGUE, CHAT, DOC)
KIND_LABELS = {FORMAL: "Förmlich", COLLEAGUE: "Kollegial", CHAT: "Kurz (Chat)", DOC: "Dokumentation und längere Texte"}

SOURCES = ("mail", "matrix", "datei", "nextcloud", "text")
MAX_MATRIX = 500          # eigene Matrix-Nachrichten je Zugang

MAX_MAILS = 300           # höchstens so viele gesendete Mails je Zugang
DEFAULT_MONTHS = 12
MAX_MONTHS = 24
MIN_CHARS = 40            # kürzere Texte sagen über den Stil nichts
MIN_CHAT_CHARS = 12       # im Chat sind kurze Nachrichten gerade der Stil
MAX_ITEM_CHARS = 4000     # je Text, Rest abgeschnitten (lange Dokumente: der Anfang reicht für den Stil)
MAX_TOTAL_CHARS = 1_500_000
BATCH_CHARS = 24_000      # je Analyse-Stapel (passt auch in kleine Kontextfenster)
MAX_BATCHES = 40          # Obergrenze für einen Lauf (Kosten)
MAX_EXAMPLES = 5          # Beispiele je Abschnitt
MAX_EXAMPLE_CHARS = 300
MAX_RULES = 20
MAX_RULE_CHARS = 240
OBS_SUGGEST = 10          # ab so vielen Beobachtungen einen Vorschlag machen
OBS_MAX = 50
CHARS_PER_TOKEN = 3.2
STRONG_CHANGE = 0.8       # Ähnlichkeit darunter = starke Korrektur

# ------------------------------------------------------------------ Bereinigen

_QUOTE_HEADERS = [
    r"^\s*Am .{3,120}(schrieb|wrote).{0,80}:\s*$",
    r"^\s*On .{3,120}wrote:\s*$",
    r"^\s*-{2,}\s*(Original Message|Ursprüngliche Nachricht|Originalnachricht)\s*-{2,}\s*$",
    r"^\s*-{2,}\s*(Forwarded message|Weitergeleitete Nachricht)\s*-{2,}\s*$",
    r"^\s*(Von|From)\s*:.*$\n^\s*(Gesendet|Sent|Datum|Date)\s*:",
    r"^\s*_{10,}\s*$",
]
_QUOTE_RE = re.compile("|".join(f"(?:{p})" for p in _QUOTE_HEADERS), re.M | re.I)
_SIG_RE = re.compile(r"^(-- ?|—)\s*$", re.M)
_MOBILE_RE = re.compile(r"^\s*(Gesendet (von|mit) (meinem|meiner) .{2,40}|Sent from my .{2,40}|Von meinem .{2,30} gesendet)\s*$",
                        re.M | re.I)
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
_URL_RE = re.compile(r"\b(https?://|www\.)\S+", re.I)
_IBAN_RE = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}(?: ?[A-Z0-9]{1,3})?\b")
_PHONE_RE = re.compile(r"(?<![\w/])(\+|00)?\d[\d ()/.-]{6,}\d(?![\w/])")


def strip_mail(text: str) -> str:
    """Nur der eigene Text einer gesendeten Mail: ohne Zitat, Weiterleitung, Signatur und „Gesendet von …“."""
    text = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    m = _QUOTE_RE.search(text)
    if m:
        text = text[:m.start()]
    m = _SIG_RE.search(text)
    if m:
        text = text[:m.start()]
    text = _MOBILE_RE.sub("", text)
    lines = [ln for ln in text.split("\n") if not ln.lstrip().startswith(">")]
    return _squeeze("\n".join(lines))


def _squeeze(text: str) -> str:
    text = re.sub(r"[ \t\xa0]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def scrub(text: str) -> str:
    """Kontaktdaten durch Platzhalter ersetzen – sie sagen nichts über den Stil, wohl aber über Dritte."""
    text = _EMAIL_RE.sub("[E-Mail]", str(text or ""))
    text = _URL_RE.sub("[Link]", text)
    text = _IBAN_RE.sub("[IBAN]", text)
    return _PHONE_RE.sub(_phone, text)


def _phone(m: re.Match) -> str:
    """Telefonnummern ersetzen, Datumsangaben und kurze Zahlen stehen lassen."""
    s = m.group(0)
    if _DATE_RE.fullmatch(s.strip()) or sum(c.isdigit() for c in s) < 7:
        return s
    return "[Telefon]"


_DATE_RE = re.compile(r"\d{1,4}[./-]\d{1,2}[./-]\d{1,4}")


_FORMAL_RE = re.compile(r"\b(sehr geehrte[rn]?|mit freundlichen grüßen|freundliche grüße|hochachtungsvoll|dear (mr|ms|mrs|dr|"
                        r"prof)|kind regards|best regards|yours sincerely)\b", re.I)
_SIE_RE = re.compile(r"\b(Sie|Ihnen|Ihre[mnrs]?)\b")
_DU_RE = re.compile(r"\b(du|dir|dich|dein[emnrs]?|ihr|euch|euer|hallo|hi|hey|moin|liebe[rs]?|lg|vg|viele grüße|cheers)\b", re.I)


def classify(text: str, source: str) -> str:
    """Textart: Chat und Dokumente nach Quelle, Mails und eingefügte Texte nach Anrede und Ton."""
    if source in ("chat", "matrix"):
        return CHAT
    if source in ("datei", "nextcloud"):
        return DOC
    formal = len(_FORMAL_RE.findall(text)) * 2 + len(_SIE_RE.findall(text))
    casual = len(_DU_RE.findall(text))
    if source == "text" and len(text) > 1500 and not formal and not casual:
        return DOC
    if source == "text" and len(text) < 280 and not _FORMAL_RE.search(text):
        return CHAT
    return FORMAL if formal > casual else COLLEAGUE


def prepare(items: list[dict]) -> list[dict]:
    """Rohtexte [{text, quelle}] → bereinigte Proben [{art, text, quelle}] ohne Dubletten und Kurztexte."""
    out, seen, total = [], set(), 0
    for it in items or []:
        source = str(it.get("quelle") or "text")
        raw = str(it.get("text") or "")
        text = strip_mail(raw) if source == "mail" else _squeeze(raw.replace("\r\n", "\n"))
        text = scrub(text)
        if len(text) < (MIN_CHAT_CHARS if source == "matrix" else MIN_CHARS):
            continue
        text = text[:MAX_ITEM_CHARS]
        key = hashlib.sha1(re.sub(r"\W+", "", text.casefold()).encode()).hexdigest()
        if key in seen:
            continue
        if total + len(text) > MAX_TOTAL_CHARS:
            break
        seen.add(key)
        total += len(text)
        out.append({"art": it.get("art") if it.get("art") in KINDS else classify(text, source), "text": text,
                    "quelle": source})
    return out


def own_matrix_texts(events: list[dict], own_id: str) -> list[str]:
    """Eigene Textnachrichten aus Matrix-Ereignissen (Quelle der Ereignisse): ohne Bearbeitungen, Dateien und das
    Zitat einer Antwort. Fremde Nachrichten fallen weg – gelernt wird nur, wie die Person selbst schreibt."""
    out = []
    for ev in events or []:
        if not isinstance(ev, dict) or ev.get("type") != "m.room.message" or ev.get("sender") != own_id:
            continue
        c = ev.get("content") or {}
        if c.get("msgtype") not in ("m.text", "m.notice", "m.emote"):
            continue
        if (c.get("m.relates_to") or {}).get("rel_type") == "m.replace":
            continue
        body = str(c.get("body") or "")
        if body.startswith("> "):  # Antwort: das Zitat steht vorn, durch eine Leerzeile getrennt
            body = body.split("\n\n", 1)[1] if "\n\n" in body else ""
        if body.strip():
            out.append(body.strip())
    return out


def batches(samples: list[dict], limit: int = BATCH_CHARS) -> list[tuple[str, list[str]]]:
    """Proben je Textart in Stapel bis ``limit`` Zeichen (höchstens ``MAX_BATCHES``, gleichmäßig über die Arten)."""
    per: dict[str, list[list[str]]] = {}
    for kind in KINDS:
        cur: list[str] = []
        size = 0
        for s in (x for x in samples if x["art"] == kind):
            if cur and size + len(s["text"]) > limit:
                per.setdefault(kind, []).append(cur)
                cur, size = [], 0
            cur.append(s["text"])
            size += len(s["text"])
        if cur:
            per.setdefault(kind, []).append(cur)
    out: list[tuple[str, list[str]]] = []
    # reihum je Art, damit bei der Obergrenze keine Art ganz fehlt
    while len(out) < MAX_BATCHES and any(per.values()):
        for kind in KINDS:
            if per.get(kind) and len(out) < MAX_BATCHES:
                out.append((kind, per[kind].pop(0)))
    return out


def stats(samples: list[dict]) -> dict:
    """Menge und geschätzter Aufwand: je Art Anzahl, Zeichen, Modellaufrufe und Token (Schätzung)."""
    arten = {k: {"texte": 0, "zeichen": 0} for k in KINDS}
    for s in samples:
        arten[s["art"]]["texte"] += 1
        arten[s["art"]]["zeichen"] += len(s["text"])
    plan = batches(samples)
    chars = sum(sum(len(t) for t in b) for _k, b in plan)
    calls = len(plan) + (1 if plan else 0) + (1 if plan else 0)  # Stapel + Zusammenführen + Probetexte
    tokens_in = int(chars / CHARS_PER_TOKEN) + calls * 900
    tokens_out = calls * 700
    used = sum(len(b) for _k, b in plan)
    return {"texte": len(samples), "arten": {KIND_LABELS[k]: v for k, v in arten.items() if v["texte"]},
            "modellaufrufe": calls, "token_geschaetzt": tokens_in + tokens_out,
            "genutzt": used, "ausgelassen": len(samples) - used}


# ------------------------------------------------------------------ Prompts

_NO_FACTS = ("Beschreibe nur das WIE (Ton, Anrede, Satzbau, Länge, Wortwahl, Aufbau, Zeichensetzung, Emojis), nie das "
             "WAS. Keine Namen, Firmen, Adressen, Projekte, Termine oder Inhalte aus den Texten – auch nicht in Beispielen.")


def batch_messages(kind: str, texts: list[str], hinweise: str = "") -> list[dict]:
    """Ein Stapel einer Textart → Stilmerkmale als JSON."""
    system = ("Du analysierst den Schreibstil einer Person anhand ihrer eigenen Texte. " + _NO_FACTS +
              " Antworte nur mit JSON: {\"regeln\": [kurze Regeln im Imperativ, z. B. \"Duzt Kolleginnen und Kollegen\"], "
              "\"wendungen\": [typische Formulierungen ohne Namen], \"beispiele\": [höchstens 5 kurze typische Sätze, "
              "neutralisiert, ohne Namen und Inhalte]}.")
    head = f"Textart: {KIND_LABELS.get(kind, kind)}. {len(texts)} Texte."
    if hinweise.strip():
        head += f"\nHinweise der Person: {hinweise.strip()[:1000]}"
    body = "\n\n".join(f"### Text {i + 1}\n{t}" for i, t in enumerate(texts))
    return [{"role": "system", "content": system}, {"role": "user", "content": f"{head}\n\n{body}"}]


def merge_messages(partials: list[tuple[str, dict]], hinweise: str = "", beobachtungen: list[str] | None = None) -> list[dict]:
    """Ergebnisse aller Stapel → ein Profil mit Abschnitten."""
    system = ("Du fasst Stilanalysen einer Person zu einem Stilprofil zusammen. Widersprüche löst die Mehrheit; was nur "
              "einmal vorkommt, lässt du weg. " + _NO_FACTS +
              " Antworte nur mit JSON: {\"allgemein\": [Regeln, die überall gelten], \"abschnitte\": {\"foermlich\": "
              "{\"regeln\": [...], \"beispiele\": [...]}, \"kollegial\": {...}, \"chat\": {...}, \"doku\": {...}}}. "
              f"Je Abschnitt höchstens {MAX_RULES} Regeln und {MAX_EXAMPLES} kurze Beispiele; Abschnitte ohne Grundlage weglassen.")
    parts = [f"## {KIND_LABELS.get(k, k)}\n{json.dumps(p, ensure_ascii=False)}" for k, p in partials]
    user = "\n\n".join(parts)
    if hinweise.strip():
        user += f"\n\nHinweise der Person (gehen vor): {hinweise.strip()[:1000]}"
    if beobachtungen:
        user += "\n\nBeobachtungen aus Korrekturen der Person (gehen vor):\n" + "\n".join(f"- {b}" for b in beobachtungen)
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


SAMPLE_TASKS = ("Eine freundliche Absage auf eine Terminanfrage (Mail)",
                "Eine kurze Rückfrage zu einem Dokument an eine Kollegin (Mail)",
                "Eine kurze Antwort im Team-Chat, dass etwas erledigt ist")


def samples_messages(profile: dict) -> list[dict]:
    """Drei Probetexte im gelernten Stil, damit die Person das Profil bewerten kann."""
    system = ("Du schreibst Texte im Namen einer Person, genau in ihrem Stil (Profil unten). Erfinde neutrale Inhalte, "
              "keine echten Namen (Platzhalter wie [Name]). Antworte nur mit JSON: {\"probetexte\": [{\"aufgabe\": …, "
              "\"text\": …}]}.")
    user = render(profile) + "\n\nAufgaben:\n" + "\n".join(f"- {t}" for t in SAMPLE_TASKS)
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def observation_messages(draft: str, final: str) -> list[dict]:
    """Was hat die Person an einem Entwurf geändert – als eine Regel, ohne Inhalt."""
    system = ("Vergleiche einen Entwurf mit der Fassung, die die Person tatsächlich gesendet hat. Formuliere in einem "
              "kurzen Satz, was sie am STIL geändert hat (z. B. \"Kürzt die Grußformel\", \"Schreibt kürzere Sätze\"). "
              "Keine Namen, Inhalte oder Zitate. Ist die Änderung nur inhaltlich, antworte genau mit: -")
    return [{"role": "system", "content": system},
            {"role": "user", "content": f"## Entwurf\n{draft[:4000]}\n\n## Gesendet\n{final[:4000]}"}]


# ------------------------------------------------------------------ Antworten des Modells

def parse_json(text: str) -> dict:
    """Erstes JSON-Objekt aus einer Modellantwort (auch in ```json … ``` oder mit Text davor)."""
    s = str(text or "")
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", s, re.S)
    if m:
        s = m.group(1)
    start = s.find("{")
    if start < 0:
        return {}
    depth, in_str, esc = 0, False, False
    for i in range(start, len(s)):
        c = s[i]
        if in_str:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
        elif c == '"':
            in_str = True
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                try:
                    out = json.loads(s[start:i + 1])
                except ValueError:
                    return {}
                return out if isinstance(out, dict) else {}
    return {}


def _strings(v, limit: int, chars: int) -> list[str]:
    out, seen = [], set()
    for x in v if isinstance(v, list) else []:
        t = re.sub(r"\s+", " ", str(x if not isinstance(x, dict) else x.get("text") or "")).strip()
        if t and t.casefold() not in seen:
            seen.add(t.casefold())
            out.append(t[:chars])
        if len(out) >= limit:
            break
    return out


def clean_partial(raw: dict) -> dict:
    return {"regeln": _strings(raw.get("regeln"), MAX_RULES, MAX_RULE_CHARS),
            "wendungen": _strings(raw.get("wendungen"), MAX_RULES, 120),
            "beispiele": [scrub(b) for b in _strings(raw.get("beispiele"), MAX_EXAMPLES, MAX_EXAMPLE_CHARS)]}


def clean_profile(raw) -> dict:
    """Profil aus Modell oder Chat prüfen: nur bekannte Abschnitte, Grenzen, Beispiele ohne Kontaktdaten."""
    raw = raw if isinstance(raw, dict) else {}
    secs = raw.get("abschnitte") if isinstance(raw.get("abschnitte"), dict) else {}
    out = {"allgemein": _strings(raw.get("allgemein"), MAX_RULES, MAX_RULE_CHARS), "abschnitte": {}}
    for kind in KINDS:
        s = secs.get(kind) if isinstance(secs.get(kind), dict) else {}
        rules = _strings(s.get("regeln"), MAX_RULES, MAX_RULE_CHARS)
        ex = [scrub(b) for b in _strings(s.get("beispiele"), MAX_EXAMPLES, MAX_EXAMPLE_CHARS)]
        if rules or ex:
            out["abschnitte"][kind] = {"regeln": rules, "beispiele": ex}
    return out


def empty(profile: dict) -> bool:
    return not profile.get("allgemein") and not profile.get("abschnitte")


def clean_samples(raw: dict) -> list[dict]:
    out = []
    for x in (raw.get("probetexte") if isinstance(raw.get("probetexte"), list) else [])[:len(SAMPLE_TASKS)]:
        if isinstance(x, dict) and str(x.get("text") or "").strip():
            out.append({"aufgabe": str(x.get("aufgabe") or "")[:200], "text": scrub(str(x["text"]))[:2000]})
    return out


def clean_observation(text: str) -> str | None:
    t = re.sub(r"\s+", " ", str(text or "")).strip().strip('"„“').strip()
    if not t or t in ("-", "–") or len(t) < 6:
        return None
    return scrub(t)[:160]


# ------------------------------------------------------------------ Profil als Skill

def render(profile: dict) -> str:
    """Profil → Anleitung des Skills (Markdown). Das ist alles, was gespeichert wird."""
    lines = [f"# {PROFILE_NAME}", "",
             "So schreibt die Person. Halte dich an diese Regeln, wenn du in ihrem Namen schreibst. Wähle den Abschnitt "
             "nach Empfänger und Anlass. Erfinde keine Fakten, Zusagen oder Termine; Inhalte kommen nur aus dem Auftrag.",
             ""]
    if profile.get("allgemein"):
        lines += ["## Allgemein", *[f"- {r}" for r in profile["allgemein"]], ""]
    for kind in KINDS:
        s = (profile.get("abschnitte") or {}).get(kind)
        if not s:
            continue
        lines.append(f"## {KIND_LABELS[kind]}")
        lines += [f"- {r}" for r in s.get("regeln") or []]
        if s.get("beispiele"):
            lines += ["", "Beispiele:", *[f"> {b}" for b in s["beispiele"]]]
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def find_profile(skills: dict) -> dict | None:
    """Das Stilprofil der Person (es gibt höchstens eines)."""
    return next((s for s in (skills or {}).values() if s.get(MARK)), None)


def skill_record(profile: dict, old: dict | None) -> dict:
    """Was ``manage.save_skill`` bekommt: neuer oder geänderter Skill, immer nur für interne Modelle."""
    return {"id": (old or {}).get("id"), "name": (old or {}).get("name") or PROFILE_NAME,
            "description": PROFILE_DESCRIPTION, "body": render(profile),
            "credentials": list((old or {}).get("credentials") or []), "enabled": True, "internal_only": True, MARK: True}


# ------------------------------------------------------------------ Lernen aus Korrekturen

def similarity(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, str(a or ""), str(b or ""), autojunk=False).ratio()


def strong_change(draft: str, final: str) -> bool:
    """Hat die Person den Entwurf deutlich umgeschrieben (nicht nur einen Tippfehler)?"""
    draft, final = str(draft or "").strip(), str(final or "").strip()
    if len(draft) < MIN_CHARS or not final or draft == final:
        return False
    return similarity(draft, final) < STRONG_CHANGE


def observations(skill: dict | None) -> list[dict]:
    return [o for o in ((skill or {}).get(OBS_KEY) or []) if isinstance(o, dict) and o.get("text")]


def add_observation(items: list[dict], text: str, ts: float | None = None) -> list[dict]:
    """Neue Beobachtung vorn; dieselbe Aussage zählt nur einmal (zählt dann hoch)."""
    out = [dict(o) for o in items or [] if isinstance(o, dict) and o.get("text")]
    for o in out:
        if o["text"].casefold() == text.casefold():
            o["anzahl"] = int(o.get("anzahl") or 1) + 1
            o["ts"] = ts or time.time()
            return out
    out.insert(0, {"id": uuid.uuid4().hex[:10], "text": text, "ts": ts or time.time(), "anzahl": 1})
    return out[:OBS_MAX]


def remove_observation(items: list[dict], oid: str) -> list[dict]:
    return [o for o in items or [] if o.get("id") != oid]


def suggest_due(items: list[dict]) -> bool:
    return sum(int(o.get("anzahl") or 1) for o in items or []) >= OBS_SUGGEST


def learn_enabled(settings: dict) -> bool:
    """Lernen aus Korrekturen: standardmäßig an (Nutzer, 29.11.2026), die Person kann es ausschalten."""
    return (settings or {}).get("style_learn", True) is not False

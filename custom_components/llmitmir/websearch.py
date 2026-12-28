"""Recherchestufen der Websuche über SearXNG – Logik ohne Home Assistant (ADR-0009).

Drei Stufen legen fest, wie viele Suchmaschinen eine Suche befragt: ``schnell`` (1–2), ``normal`` (2–3) und
``gruendlich`` (4 und mehr). Der Admin bestimmt Standard und Höchststufe und kann die Engine-Listen je Stufe ändern;
das Modell wählt je Aufruf eine Stufe darunter. Die Engine-Listen sind Startwerte: Welche Suchmaschinen von der
Server-IP aus nicht sperren, zeigt erst ein Lauf auf dem Zielserver.

Dieses Modul rechnet nur (Stufe wählen, Engines planen, Sperr-Pausen, Antwort lesen, Zwischenspeicher, Einstellung
prüfen). Die Anfrage selbst stellt ``tools/web.py``.
"""
from __future__ import annotations

import asyncio
import errno
import re
import socket
import urllib.parse
from html import unescape
import time

import aiohttp

STAGES = ("schnell", "normal", "gruendlich")
LABELS = {"schnell": "Schnell", "normal": "Normal", "gruendlich": "Gründlich"}

# Startwerte aus dem Heimtest (27.11.2026, Wohn-IP): bing, startpage, yahoo und mojeek liefen, brave nur kurz, duckduckgo
# (CAPTCHA), google und qwant (access denied) nicht. Auf dem Server neu prüfen.
DEFAULT_ENGINES: dict[str, list[str]] = {
    "schnell": ["bing", "startpage"],
    "normal": ["bing", "startpage", "yahoo"],
    "gruendlich": ["bing", "startpage", "yahoo", "mojeek", "brave", "duckduckgo"],
}
HITS = {"schnell": 8, "normal": 12, "gruendlich": 20}
EXCERPT = 300

DEEP_LIMIT = 3          # gründliche Suchen je Antwort, danach automatisch „normal“
CACHE_SECONDS = 600     # gleiche Suche (Text, Stufe, Sprache, Zeitraum, Engines) 10 Minuten merken
CACHE_MAX = 64
PARALLEL = 3            # gleichzeitige Suchen insgesamt
TIMEOUT = 10            # Sekunden je Anfrage an SearXNG (eine Suche dauert 0,2–1,5 s)
PAUSE_CAPTCHA = 1800.0  # Engine nach CAPTCHA 30 Minuten auslassen
PAUSE_BLOCKED = 180.0   # nach „too many requests“ oder „access denied“ 3 Minuten (wie SearXNG)
PAUSE_OTHER = 60.0      # nach Zeitüberschreitung oder anderem Fehler 1 Minute

MAX_ENGINES = 12
_ENGINE_RE = re.compile(r"^[\w .+\-]{1,40}$")

PROVIDERS = ("duckduckgo", "searxng")
DEFAULT: dict = {"provider": "duckduckgo", "searxng_url": "", "depth_default": "normal", "depth_max": "gruendlich",
                 "ddg_fallback": True, "engines": {}}

RANGES = {"day": "day", "tag": "day", "week": "week", "woche": "week", "month": "month", "monat": "month",
          "year": "year", "jahr": "year"}


# ------------------------------------------------------------------------------------------- Einstellung
def parse_engines(value) -> list[str]:
    """Engine-Namen aus Text (Komma oder Zeilenumbruch) oder Liste: Kleinschreibung, ohne Doppelte und ungültige."""
    if isinstance(value, str):
        value = re.split(r"[,\n;]", value)
    out: list[str] = []
    for v in value if isinstance(value, (list, tuple)) else []:
        name = str(v or "").strip().lower()
        if name and _ENGINE_RE.match(name) and name not in out:
            out.append(name)
    return out[:MAX_ENGINES]


def stage_of(value, default: str | None = None) -> str | None:
    """Stufe aus einer Angabe des Modells oder des Admins: Name (auch „gründlich“, „tief“), Ziffer 1–3."""
    v = str(value or "").strip().lower().replace("ü", "ue")
    v = {"1": "schnell", "2": "normal", "3": "gruendlich", "tief": "gruendlich", "einfach": "schnell",
         "standard": "normal", "gruendlich": "gruendlich"}.get(v, v)
    return v if v in STAGES else default


def clean(cfg) -> dict:
    """Einstellung des Admins prüfen und auf die gespeicherte Form bringen.

    Bewusst nachsichtig: Der Admin-Bereich speichert beim Tippen (Auto-Save), halbe Eingaben dürfen nicht ablehnen.
    Ungültige Werte fallen auf die Vorgabe zurück, ungültige Engine-Namen entfallen. Listen, die der Vorgabe
    entsprechen, werden nicht gespeichert – so gelten spätere Änderungen der Vorgabe im Code weiter."""
    cfg = cfg if isinstance(cfg, dict) else {}
    provider = cfg.get("provider") if cfg.get("provider") in PROVIDERS else DEFAULT["provider"]
    mx = stage_of(cfg.get("depth_max"), DEFAULT["depth_max"])
    df = stage_of(cfg.get("depth_default"), DEFAULT["depth_default"])
    if STAGES.index(df) > STAGES.index(mx):
        df = mx
    engines = {}
    raw = cfg.get("engines") if isinstance(cfg.get("engines"), dict) else {}
    for st in STAGES:
        lst = parse_engines(raw.get(st))
        if lst and lst != DEFAULT_ENGINES[st]:
            engines[st] = lst
    return {"provider": provider, "searxng_url": str(cfg.get("searxng_url") or "").strip(),
            "depth_default": df, "depth_max": mx,
            "ddg_fallback": bool(cfg.get("ddg_fallback", DEFAULT["ddg_fallback"])), "engines": engines}


def engine_lists(cfg) -> dict[str, list[str]]:
    """Die Engine-Liste je Stufe: Vorgabe, wo der Admin nichts geändert hat."""
    own = clean(cfg)["engines"]
    return {st: list(own.get(st) or DEFAULT_ENGINES[st]) for st in STAGES}


def view(cfg) -> dict:
    """Einstellung für den Admin-Bereich: alle Werte gesetzt, Listen ausgefüllt, dazu die Vorgabe zum Zurücksetzen."""
    c = clean(cfg)
    return {**c, "engines": engine_lists(cfg), "engine_defaults": {k: list(v) for k, v in DEFAULT_ENGINES.items()},
            "stages": list(STAGES), "ddg_block": DDG.report()}


def reachable(cfg) -> list[str]:
    """Alle Engines, die diese Einstellung befragen darf: die Listen der Stufen bis zur Höchststufe (in dieser Reihenfolge)."""
    c = clean(cfg)
    lists = engine_lists(cfg)
    out: list[str] = []
    for st in STAGES[: STAGES.index(c["depth_max"]) + 1]:
        out += [e for e in lists[st] if e not in out]
    return out


def widened(old, new) -> list[str]:
    """Änderungen, die den Suchtext an mehr Anbieter schicken – dafür fragt der Admin-Bereich nach (ADR-0009).

    Gemeint ist: bei einer bestehenden SearXNG-Einrichtung weitere Engines zulassen (höhere Höchststufe oder längere Listen)
    und der Rückfall auf DuckDuckGo, wenn er vorher aus war. Die erste Einrichtung (vorher kein SearXNG) fragt nicht."""
    o, n = clean(old), clean(new)
    out: list[str] = []
    if n["provider"] == "searxng" and n["searxng_url"] and not o["ddg_fallback"] and n["ddg_fallback"]:
        out.append("bei Ausfall von SearXNG den Suchtext an DuckDuckGo schicken")
    if o["provider"] == "searxng" and o["searxng_url"] and n["provider"] == "searxng":
        more = [e for e in reachable(new) if e not in reachable(old)]
        if more:
            out.append("die Websuche auf weitere Suchmaschinen ausdehnen: " + ", ".join(more))
    return out


# ------------------------------------------------------------------------------------------- Warum es nicht ging
FORBIDDEN_TEXT = "HTTP 403: SearXNG lehnt die Anfrage ab – meist fehlt „json“ unter search.formats in der settings.yml"
NO_JSON_TEXT = ("Antwort ist kein JSON – unter search.formats in der settings.yml muss „json“ stehen, und die Adresse "
                "muss auf SearXNG zeigen")


def http_error(status: int) -> str:
    return FORBIDDEN_TEXT if status == 403 else f"HTTP {status}"


def _chain(exc: BaseException) -> list[BaseException]:
    """Die Ausnahme und ihre Ursachen (aiohttp verpackt den Fehler des Betriebssystems)."""
    out: list[BaseException] = []
    todo = [exc]
    while todo:
        e = todo.pop(0)
        if not isinstance(e, BaseException) or e in out:
            continue
        out.append(e)
        todo += [getattr(e, "os_error", None), e.__cause__, e.__context__]
    return out


def connect_error(exc: BaseException, host: str = "") -> str:
    """Fehlertext zu einer Anfrage, die gar keine Antwort bekam. ``host`` nur dort mitgeben, wo ihn die Person sehen
    darf (Test im Admin-Bereich) – im Chat bleibt die Adresse geheim."""
    chain = _chain(exc)
    names = {type(e).__name__ for e in chain}
    if isinstance(exc, asyncio.TimeoutError):
        return f"Zeitüberschreitung – SearXNG hat nicht innerhalb von {TIMEOUT} s geantwortet"
    if "ClientConnectorDNSError" in names or any(isinstance(e, socket.gaierror) for e in chain):
        return (f"DNS-Auflösung fehlgeschlagen: Der Hostname „{host}“ ist nicht bekannt" if host
                else "DNS-Auflösung des SearXNG-Hostnamens fehlgeschlagen")
    if isinstance(exc, (aiohttp.InvalidURL, UnicodeError)):
        return "Ungültige Adresse"
    if isinstance(exc, aiohttp.ClientSSLError):
        return "TLS-Fehler – das Zertifikat oder die verschlüsselte Verbindung wurde nicht akzeptiert"
    # bei mehreren Adressen (IPv4 und IPv6) fasst asyncio die Fehler zu einem OSError ohne errno zusammen
    if any(isinstance(e, ConnectionRefusedError) or getattr(e, "errno", None) == errno.ECONNREFUSED
           or "Connect call failed" in str(e) and f"[Errno {errno.ECONNREFUSED}]" in str(e) for e in chain):
        return "Verbindung abgelehnt – unter der Adresse nimmt kein Dienst an (läuft SearXNG, stimmt der Port?)"
    return f"Nicht erreichbar ({type(exc).__name__})"


# ------------------------------------------------------------------------------------------- Stufe wählen
def resolve_stage(cfg, requested) -> tuple[str, str]:
    """(Stufe, Hinweis): Wunsch des Modells, gekappt auf die Höchststufe; ohne Wunsch der Standard."""
    c = clean(cfg)
    mx = c["depth_max"]
    note = ""
    want = stage_of(requested)
    if requested not in (None, "") and want is None:
        note = f"Unbekannte Tiefe „{requested}“ – es gilt „{c['depth_default']}“ (möglich: {', '.join(STAGES)})."
    want = want or c["depth_default"]
    if STAGES.index(want) > STAGES.index(mx):
        want, note = mx, f"Tiefe auf „{mx}“ begrenzt (Einstellung des Admins)."
    return want, note


def apply_deep_limit(stage: str, deep_used: int, depth_max: str = "gruendlich") -> tuple[str, str]:
    """Höchstens DEEP_LIMIT gründliche Suchen je Antwort, danach „normal“ (Brave sperrt schon nach zwei Anfragen)."""
    if stage == "gruendlich" and deep_used >= DEEP_LIMIT:
        return "normal", (f"Schon {DEEP_LIMIT} gründliche Suchen in dieser Antwort – diese lief mit „normal“, um die "
                          "Suchmaschinen nicht zu sperren.")
    return stage, ""


# ------------------------------------------------------------------------------------------- Sperr-Pausen
def pause_seconds(reason: str) -> float:
    """Wie lange eine Engine nach dieser Meldung aus `unresponsive_engines` ausgelassen wird."""
    r = (reason or "").lower()
    if "captcha" in r:
        return PAUSE_CAPTCHA
    if "too many" in r or "429" in r or "access denied" in r or "suspended" in r or "blocked" in r:
        return PAUSE_BLOCKED
    return PAUSE_OTHER


class Pauses:
    """Engines, die gerade gesperrt melden. Nur im Speicher: Nach einem Neustart von Home Assistant ist die Liste leer."""

    def __init__(self) -> None:
        self._until: dict[str, float] = {}

    def mark(self, engine: str, reason: str, now: float | None = None) -> None:
        now = time.monotonic() if now is None else now
        self._until[engine] = max(self._until.get(engine, 0.0), now + pause_seconds(reason))

    def active(self, now: float | None = None) -> set[str]:
        now = time.monotonic() if now is None else now
        self._until = {e: t for e, t in self._until.items() if t > now}
        return set(self._until)

    def clear(self) -> None:
        self._until.clear()


def plan_engines(cfg, stage: str, paused: set[str]) -> dict:
    """Welche Engines diese Suche befragt: die Liste der Stufe ohne gesperrte; für jede ausgelassene ein Ersatz aus
    höheren Stufen – nur aus Listen bis zur Höchststufe des Admins, nie eine Engine, die in keiner Liste steht."""
    lists = engine_lists(cfg)
    mx = clean(cfg)["depth_max"]
    base = lists[stage]
    use = [e for e in base if e not in paused]
    skipped = [e for e in base if e in paused]
    spare: list[str] = []
    for st in STAGES[STAGES.index(stage) + 1: STAGES.index(mx) + 1]:
        for e in lists[st]:
            if len(spare) >= len(skipped):
                break
            if e not in use and e not in paused and e not in base and e not in spare:
                spare.append(e)
    return {"engines": use + spare, "paused": skipped, "spare": spare}


# ------------------------------------------------------------------------------------------- Antwort lesen
def _names(x) -> list[str]:
    e = x.get("engines")
    if isinstance(e, (list, tuple)):
        return [str(i) for i in e if i]
    return [str(x["engine"])] if x.get("engine") else []


def _items(v) -> list:
    return v if isinstance(v, list) else []


def parse_response(data, limit: int = 8) -> dict:
    """Antwort von SearXNG (JSON) lesen: Treffer, Antworten, Infoboxen und ausgefallene Engines."""
    data = data if isinstance(data, dict) else {}
    results, seen = [], []
    for x in _items(data.get("results")):
        if not isinstance(x, dict) or not x.get("url"):
            continue
        names = _names(x)
        seen += [n for n in names if n not in seen]
        if len(results) < limit:
            r = {"titel": str(x.get("title") or ""), "url": str(x["url"]),
                 "auszug": str(x.get("content") or "")[:EXCERPT]}
            if names:
                r["engines"] = names
            if x.get("publishedDate"):
                r["datum"] = str(x["publishedDate"])[:10]
            results.append(r)
    answers = []
    for a in _items(data.get("answers"))[:3]:
        t = str(a.get("answer") or a.get("content") or "") if isinstance(a, dict) else (a if isinstance(a, str) else "")
        if t.strip():
            answers.append(t.strip()[:300])
    boxes = []
    for b in _items(data.get("infoboxes"))[:2]:
        if not isinstance(b, dict):
            continue
        urls = [u.get("url") for u in _items(b.get("urls")) if isinstance(u, dict) and u.get("url")]
        box = {"titel": str(b.get("infobox") or ""), "text": str(b.get("content") or "")[:600]}
        if urls:
            box["url"] = urls[0]
        if box["titel"] or box["text"]:
            boxes.append(box)
    failed: dict[str, str] = {}
    for u in _items(data.get("unresponsive_engines")):
        if isinstance(u, (list, tuple)) and u:
            failed[str(u[0])] = str(u[1]) if len(u) > 1 else "ausgefallen"
    return {"results": results, "answers": answers, "infoboxes": boxes, "failed": failed, "seen": seen}


def build_result(q: str, stage: str, parsed: dict, asked: list[str], notes: list[str]) -> dict:
    """Ergebnis für das Modell: Treffer, dazu Stufe und welche Engines geantwortet haben oder ausfielen."""
    out: dict = {"anfrage": q, "tiefe": stage, "ergebnisse": parsed["results"]}
    if parsed["answers"]:
        out["antworten"] = parsed["answers"]
    if parsed["infoboxes"]:
        out["infoboxen"] = parsed["infoboxes"]
    failed = {e: r for e, r in parsed["failed"].items() if e in asked or not asked}
    ok = [e for e in asked if e not in failed]
    out["engines_ok"] = ok
    if failed:
        out["engines_ausgefallen"] = failed
    if text := " ".join(n for n in notes if n):
        out["hinweis"] = text
    return out


def summary(result) -> str:
    """Eine Zeile für die Anzeige (Expertenansicht): „Gründlich · 4 Engines, 1 ausgefallen“."""
    if not isinstance(result, dict):
        return ""
    if "tiefe" not in result:
        return "Rückfall DuckDuckGo" if result.get("rueckfall") else ""
    ok, bad = len(result.get("engines_ok") or []), len(result.get("engines_ausgefallen") or {})
    s = f"{LABELS.get(result['tiefe'], result['tiefe'])} · {ok} {'Engine' if ok == 1 else 'Engines'}"
    if bad:
        s += f", {bad} ausgefallen"
    if result.get("rueckfall"):
        s += ", Rückfall DuckDuckGo"
    return s


def probe_report(asked: list[str], parsed: dict) -> list[dict]:
    """Ergebnis des Tests im Admin-Bereich: je Engine „ok“, „keine Treffer“ oder die Meldung von SearXNG."""
    rows = []
    for e in asked:
        if e in parsed["failed"]:
            rows.append({"engine": e, "status": parsed["failed"][e]})
        elif e in parsed["seen"]:
            rows.append({"engine": e, "status": "ok"})
        else:
            rows.append({"engine": e, "status": "keine Treffer"})
    return rows


# ------------------------------------------------------------------------------------------- Zwischenspeicher
class Cache:
    """Gleiche Suchen kurz merken (Speicher, nicht gespeichert). Schont die Suchmaschinen."""

    def __init__(self, seconds: float = CACHE_SECONDS, size: int = CACHE_MAX) -> None:
        self.seconds, self.size = seconds, size
        self._d: dict[tuple, tuple[float, dict]] = {}

    def get(self, key: tuple, now: float | None = None):
        now = time.monotonic() if now is None else now
        hit = self._d.get(key)
        if hit and now - hit[0] < self.seconds:
            return hit[1]
        self._d.pop(key, None)
        return None

    def put(self, key: tuple, value: dict, now: float | None = None) -> None:
        now = time.monotonic() if now is None else now
        self._d[key] = (now, value)
        if len(self._d) > self.size:
            for k in sorted(self._d, key=lambda k: self._d[k][0])[: len(self._d) - self.size]:
                self._d.pop(k, None)


def cache_key(url: str, q: str, stage: str, lang: str, time_range: str, engines: list[str]) -> tuple:
    return (url, " ".join(q.lower().split()), stage, lang, time_range, tuple(engines))


def time_range_of(value) -> str:
    """`zeitraum` des Modells (Tag, Woche, Monat, Jahr – deutsch oder englisch) für SearXNG; sonst leer."""
    return RANGES.get(str(value or "").strip().lower(), "")


# ------------------------------------------------------------------------------------------- DuckDuckGo sperrt
DDG_COOLDOWN = 60.0  # nach einer Sperre so lange gar nicht erneut anfragen (Sekunden)
DDG_REPORT_HOURS = 6  # so lange zeigt der Admin-Bereich „DuckDuckGo hat blockiert“


class DdgGuard:
    """Merkt (nur im Arbeitsspeicher, je Instanz), wann DuckDuckGo zuletzt blockiert hat: kurze Sperrzeit gegen
    Wiederholungen und eine Zahl für den Hinweis an den Admin. Nach einem Neustart ist alles leer."""

    def __init__(self) -> None:
        self._mono = 0.0
        self._wall: list[float] = []

    def mark(self, now: float | None = None, wall: float | None = None) -> None:
        self._mono = time.monotonic() if now is None else now
        self._wall = (self._wall + [time.time() if wall is None else wall])[-50:]

    def cooling(self, now: float | None = None) -> float:
        """Restliche Sperrzeit in Sekunden (0 = anfragen erlaubt)."""
        now = time.monotonic() if now is None else now
        return max(0.0, self._mono + DDG_COOLDOWN - now) if self._mono else 0.0

    def clear(self) -> None:
        self._mono = 0.0
        self._wall = []

    def report(self, wall: float | None = None) -> dict | None:
        """Für den Admin: Minuten seit der letzten Sperre und Zahl der Sperren in den letzten Stunden, sonst None."""
        wall = time.time() if wall is None else wall
        recent = [w for w in self._wall if wall - w <= DDG_REPORT_HOURS * 3600]
        if not recent:
            return None
        return {"minuten": int((wall - recent[-1]) // 60), "anzahl": len(recent), "stunden": DDG_REPORT_HOURS}


DDG = DdgGuard()

DDG_BLOCKED_TEXT = (
    "DuckDuckGo hat die automatische Suche gerade gesperrt (HTTP 202, Bot-Schutz) – das liegt an der Server-IP und "
    "nicht an der Suchanfrage. Nicht erneut suchen: Auch ein anderer Wortlaut hilft in den nächsten Minuten nicht. "
    "Keine Adressen raten oder aus dem Gedächtnis abrufen (eine geratene Seite gibt meist 404). Der Person sagen, dass die "
    "Websuche gerade gesperrt ist; sie kann es später noch einmal versuchen, oder ihr Admin richtet SearXNG ein (stabiler). "
    "Nur wenn die Person eine genaue Adresse nennt, diese mit web_fetch abrufen.")


def is_ddg_block(status: int, html: str = "") -> bool:
    """Antwort von DuckDuckGo, die „Bot-Schutz“ bedeutet: 202/403/418/429 oder die Anomalie-Seite."""
    return status in (202, 403, 418, 429) or "anomaly" in (html or "").lower()


def _plain(t: str) -> str:
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", "", t or ""))).strip()


def parse_ddg_lite(html: str, limit: int = 8) -> list[dict]:
    """Treffer der schlichten Seite lite.duckduckgo.com/lite/: Links mit class result-link, Auszug in result-snippet."""
    out: list[dict] = []
    links = list(re.finditer(r"<a\b([^>]*)>(.*?)</a>", html, re.S | re.I))
    for i, m in enumerate(links):
        attrs = m.group(1)
        if not re.search(r"class\s*=\s*['\"][^'\"]*result-link", attrs):
            continue
        h = re.search(r"href\s*=\s*['\"]([^'\"]+)['\"]", attrs)
        if not h:
            continue
        href = unescape(h.group(1))
        if "uddg=" in href:
            href = urllib.parse.unquote(re.search(r"uddg=([^&]+)", href).group(1))
        if href.startswith("//"):
            href = "https:" + href
        if not href.startswith(("http://", "https://")) or "duckduckgo.com/y.js" in href or "ad_provider" in href:
            continue
        end = next((n.start() for n in links[i + 1:] if "result-link" in n.group(1)), len(html))
        sn = re.search(r"class\s*=\s*['\"][^'\"]*result-snippet[^'\"]*['\"][^>]*>(.*?)</td>", html[m.end():end], re.S | re.I)
        out.append({"titel": _plain(m.group(2)), "url": href, "auszug": _plain(sn.group(1)) if sn else ""})
        if len(out) >= limit:
            break
    return out


# ------------------------------------------------------------------------------------------- Seite nicht gefunden
_STOP = {"the", "und", "der", "die", "das", "wie", "was", "ein", "eine", "mit", "für", "fuer", "von", "nach", "ist", "zum",
         "zur", "how", "for", "and", "with", "https", "http", "www", "html", "htm", "php"}


def question_words(*texts: str) -> list[str]:
    """Suchwörter aus Frage und Adresse: klein, mindestens 3 Zeichen, ohne Füllwörter, ohne Doppelte."""
    out: list[str] = []
    for t in texts:
        for w in re.split(r"[^0-9a-zäöüß]+", str(t or "").lower()):
            if len(w) >= 3 and w not in _STOP and w not in out:
                out.append(w)
    return out


def suggest_links(links: list[tuple[str, str]], base_url: str, words: list[str], skip: str = "",
                  limit: int = 10) -> list[tuple[str, str]]:
    """Aus den Links einer Seite die, deren Text oder Pfad zu den Wörtern passt: nur http(s) und gleicher Host wie
    `base_url`, ohne `skip` (die nicht gefundene Adresse), nach Trefferzahl geordnet, höchstens `limit`."""
    host = (urllib.parse.urlparse(base_url).hostname or "").lower()
    best: dict[str, tuple[int, int, str]] = {}

    for n, (text, href) in enumerate(links):
        u = urllib.parse.urldefrag(urllib.parse.urljoin(base_url, str(href or "").strip()))[0]
        pu = urllib.parse.urlparse(u)
        if pu.scheme not in ("http", "https") or (pu.hostname or "").lower() != host:
            continue
        if u.rstrip("/") in (skip.rstrip("/"), base_url.rstrip("/")):
            continue
        hay = (str(text) + " " + urllib.parse.unquote(pu.path)).lower()
        score = sum(1 for w in words if w in hay)
        if score:
            if u not in best or best[u][0] > -score:
                best[u] = (-score, n, str(text).strip()[:80])
    scored = sorted((s, n, t, u) for u, (s, n, t) in best.items())
    return [(t, u) for _s, _n, t, u in scored[:limit]]


def parent_urls(url: str) -> list[str]:
    """Die nächsthöhere Adresse und die Startseite (ohne Doppelte), höchstens zwei – in dieser Reihenfolge."""
    pu = urllib.parse.urlparse(url)
    segs = [s for s in pu.path.split("/") if s]
    root = f"{pu.scheme}://{pu.netloc}/"
    out: list[str] = []
    if len(segs) > 1:
        out.append(root + "/".join(segs[:-1]) + "/")
    if root != url:
        out.append(root)
    return out


def not_found_text(status: int, url: str, found: list[tuple[str, str]]) -> str:
    what = "gibt es nicht" if status in (404, 410) else "ist nicht abrufbar"
    s = (f"Fehler: HTTP {status} – diese Seite {what} ({url}). Adressen nicht raten oder aus dem Gedächtnis bilden: "
         "erst web_search nutzen oder eine Adresse nehmen, die die Person genannt hat oder die in einem Treffer steht.")
    if found:
        s += "\nPassende Seiten derselben Website:\n" + "\n".join(f"- {t or u}: {u}" for t, u in found)
    else:
        s += "\nAuf der Website fand sich kein Link, der zur Frage passt."
    return s

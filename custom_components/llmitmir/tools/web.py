"""Web search (DuckDuckGo HTML or SearXNG with research stages, see websearch.py) and page fetching."""
from __future__ import annotations

import asyncio
import ipaddress
import random
import re
import time
import urllib.parse
from html import unescape
from html.parser import HTMLParser

import aiohttp
import yarl

from .. import modellgate as KG
from .. import netzlage as NL
from .. import websearch as WS
from . import Tool, obj, read_body, register

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36 LLMitMir"


class _Text(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "head", "template", "iframe"}
    BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "header",
             "footer", "table", "ul", "ol", "pre", "blockquote"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.skip = 0
        self.title = ""
        self._in_title = False
        self.links: list[tuple[str, str]] = []
        self._href: str | None = None
        self._link_text = ""

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        if tag == "title":
            self._in_title = True
        if tag in self.BLOCK:
            self.out.append("\n")
        if tag in ("h1", "h2", "h3"):
            self.out.append("#" * int(tag[1]) + " ")
        if tag == "li":
            self.out.append("- ")
        if tag == "a":
            self._href = dict(attrs).get("href")
            self._link_text = ""

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip:
            self.skip -= 1
        if tag == "title":
            self._in_title = False
        if tag in self.BLOCK:
            self.out.append("\n")
        if tag == "a" and self._href:
            if self._link_text.strip() and len(self.links) < 60:
                self.links.append((self._link_text.strip()[:80], self._href))
            self._href = None

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if self.skip:
            return
        self.out.append(data)
        if self._href is not None:
            self._link_text += data

    def text(self) -> str:
        t = "".join(self.out)
        t = re.sub(r"[ \t\r\f\v]+", " ", t)
        t = re.sub(r"\n\s*\n\s*\n+", "\n\n", t)
        return t.strip()


def html_to_text(html: str) -> tuple[str, str, list]:
    p = _Text()
    try:
        p.feed(html)
    except Exception:  # noqa: BLE001 - broken HTML should not kill the tool
        pass
    return p.title.strip(), p.text(), p.links


def parse_ddg(html: str, limit: int = 8) -> list[dict]:
    """Parse DuckDuckGo HTML results."""
    results = []
    for m in re.finditer(r'<a[^>]+class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>(.*?)(?=<a[^>]+class="result__a"|$)',
                         html, re.S):
        href, title, rest = m.groups()
        if "uddg=" in href:
            href = urllib.parse.unquote(re.search(r"uddg=([^&]+)", href).group(1))
        if href.startswith("//"):
            href = "https:" + href
        if "duckduckgo.com/y.js" in href or "ad_provider" in href:
            continue  # ads
        snip = re.search(r'class="result__snippet"[^>]*>(.*?)</a>', rest, re.S)
        clean = lambda s: unescape(re.sub(r"<[^>]+>", "", s or "")).strip()  # noqa: E731
        results.append({"titel": clean(title), "url": href, "auszug": clean(snip.group(1) if snip else "")})
        if len(results) >= limit:
            break
    return results


def own_ha_hosts(hass) -> set[str]:
    """Hostnames under which this Home Assistant is reachable (HTTP access to it is blocked for the model)."""
    hosts = {"localhost", "127.0.0.1", "homeassistant", "homeassistant.local"}
    for u in (hass.config.internal_url, hass.config.external_url):
        if u:
            hosts.add(urllib.parse.urlparse(u).hostname or "")
    try:
        from homeassistant.helpers.network import get_url

        for kw in ({"prefer_external": True}, {"prefer_external": False}):
            try:
                hosts.add(urllib.parse.urlparse(get_url(hass, **kw)).hostname or "")
            except Exception:  # noqa: BLE001
                pass
    except ImportError:
        pass
    hosts.discard("")
    return hosts


HA_BLOCK = ("Fehler: Diese Home-Assistant-Instanz nicht per HTTP ansprechen – nutze die Werkzeuge ha_states, ha_history, "
            "ha_service und ha_ws (sie laufen mit den Rechten der Person, ohne Token). Fehlversuche per HTTP gelten in HA als "
            "Login-Angriffe und können zur Sperre führen.")


def blocked_url(ctx, url: str) -> str | None:
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    if host in own_ha_hosts(ctx.hass):
        return HA_BLOCK
    return None


def _ip(host: str):
    try:
        return ipaddress.ip_address(str(host or "").strip("[]"))
    except ValueError:
        return None


_OWN_IPS: dict = {"at": 0.0, "key": None, "ips": frozenset()}


async def _own_ips(hosts: set[str]) -> frozenset:
    """Die IP-Adressen, unter denen diese Home-Assistant-Instanz erreichbar ist (zehn Minuten gemerkt)."""
    key = tuple(sorted(hosts))
    if _OWN_IPS["key"] == key and time.monotonic() - _OWN_IPS["at"] < 600:
        return _OWN_IPS["ips"]
    loop = asyncio.get_running_loop()
    ips = set()
    for h in hosts:
        if (ip := _ip(h)) is not None:
            ips.add(ip)
            continue
        try:
            infos = await asyncio.wait_for(loop.getaddrinfo(h, None), timeout=2)
        except (OSError, asyncio.TimeoutError, UnicodeError):
            continue
        ips |= {ip for *_x, sa in infos if (ip := _ip(sa[0])) is not None}
    _OWN_IPS.update(at=time.monotonic(), key=key, ips=frozenset(ips))
    return _OWN_IPS["ips"]


async def blocked(ctx, url: str) -> str | None:
    """Wie blocked_url, zusätzlich für IP-Adressen: Loopback und die Adressen dieser Instanz selbst."""
    if (b := blocked_url(ctx, url)):
        return b
    ip = _ip(urllib.parse.urlparse(url).hostname or "")
    if ip is None:
        return None
    if ip.is_loopback or ip.is_unspecified or ip in await _own_ips(own_ha_hosts(ctx.hass)):
        return HA_BLOCK
    return None


REDIRECTS = (301, 302, 303, 307, 308)


async def _aufloesen(host: str) -> list[str]:
    infos = await asyncio.wait_for(asyncio.get_running_loop().getaddrinfo(host, None), timeout=5)
    return [sa[0] for *_x, sa in infos]


async def _eigenes_netz(url: str) -> bool:
    """Steht der Server im eigenen Netz (netzlage.py)? Unklar heißt ja. Der Name zählt in beiden Lesarten: der von
    urllib (Sperren) und der von yarl (damit verbindet aiohttp)."""
    try:
        hosts = {urllib.parse.urlparse(url).hostname, yarl.URL(url).raw_host}
    except ValueError:
        return True
    return await NL.eigenes_netz(hosts, _aufloesen)


def _gegenstelle_intern(r) -> bool:
    """Die Adresse, mit der wirklich verbunden wurde: Zwischen Auflösen und Verbinden kann sich ein Name ändern. Ist die
    Antwort schon ganz da, kennt aiohttp sie nicht mehr; dann zählt nur die Auflösung."""
    transport = getattr(getattr(r, "connection", None), "transport", None)
    peer = transport.get_extra_info("peername") if transport is not None else None
    ip = NL.adresse(peer[0]) if isinstance(peer, tuple) and peer else None
    return ip is not None and not NL.oeffentlich(ip)


async def fetch(ctx, method: str, url: str, *, limit: int, credentialed: bool = False, max_redirects: int = 8,
                eigene_klasse: bool = False, **kw) -> dict:
    """Eine Anfrage, Weiterleitungen Schritt für Schritt: jedes Ziel wird geprüft (diese Instanz bleibt gesperrt),
    und mit Zugangsdaten wird keiner Weiterleitung auf einen anderen Server gefolgt – sonst gingen eigene Header
    (API-Schlüssel) dorthin mit. Ergebnis: status, data, cut, ctype, charset, url – oder error.

    Mit Gruppen-Policy gilt der Chat als intern, sobald ein Server im eigenen Netz antwortet, auch als Station einer
    Weiterleitung und bevor der Inhalt gelesen ist. ``eigene_klasse``: Es zählt der Zugang, zu dem der Server gehört."""
    lage = not eigene_klasse and KG.netz_zaehlt(ctx)
    for _hop in range(max_redirects + 1):
        if (b := await blocked(ctx, url)):
            return {"error": b}
        innen = lage and await _eigenes_netz(url)
        async with ctx.session.request(method, url, allow_redirects=False, **kw) as r:
            innen = innen or (lage and _gegenstelle_intern(r))
            await KG.netz_beruehrt(ctx, (urllib.parse.urlparse(url).hostname or "?") if innen else None)
            loc = r.headers.get("Location") or r.headers.get("location")
            if r.status in REDIRECTS and loc:
                nxt = urllib.parse.urljoin(url, loc)
                if credentialed and (urllib.parse.urlparse(nxt).hostname or "").lower() != \
                        (urllib.parse.urlparse(url).hostname or "").lower():
                    data, cut = await read_body(r, limit)
                    return {"status": r.status, "data": data, "cut": cut, "ctype": r.headers.get("content-type", ""),
                            "charset": getattr(r, "charset", None), "url": url, "redirect_not_followed": nxt}
                if r.status == 303 or (r.status in (301, 302) and method.upper() not in ("GET", "HEAD")):
                    method = "GET"
                    kw.pop("data", None)
                url = nxt
                continue
            data, cut = await read_body(r, limit)
            return {"status": r.status, "data": data, "cut": cut, "ctype": r.headers.get("content-type", ""),
                    "charset": getattr(r, "charset", None), "url": url}
    return {"error": f"Fehler: mehr als {max_redirects} Weiterleitungen"}


PAUSES = WS.Pauses()
CACHE = WS.Cache()
_SEM: asyncio.Semaphore | None = None


def _sem() -> asyncio.Semaphore:
    """Höchstens WS.PARALLEL Suchen gleichzeitig (Brave sperrt nach 2 Anfragen, Google nach 1)."""
    global _SEM
    if _SEM is None:
        _SEM = asyncio.Semaphore(WS.PARALLEL)
    return _SEM


async def _searxng(session, base: str, params: dict, *, name_host: bool = False) -> tuple[dict | None, str]:
    """Eine Suche bei SearXNG: (Antwort, Fehlertext). Der Fehlertext nennt nie die Adresse (nur der Admin kennt sie);
    ``name_host`` (Test im Admin-Bereich) nennt bei einem DNS-Fehler den Hostnamen."""
    try:
        async with _sem():
            async with session.get(base.rstrip("/") + "/search", params=params,
                                   timeout=aiohttp.ClientTimeout(total=WS.TIMEOUT)) as r:
                if r.status != 200:
                    return None, WS.http_error(r.status)
                try:
                    data = await r.json(content_type=None)
                except ValueError:  # HTML-Seite, leere oder kaputte Antwort
                    return None, WS.NO_JSON_TEXT
    except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError) as e:
        host = urllib.parse.urlparse(base).hostname or "" if name_host else ""
        return None, WS.connect_error(e, host)
    if not isinstance(data, dict):
        return None, WS.NO_JSON_TEXT
    return data, ""


async def _ddg_post(session, url: str, q: str) -> tuple[str | None, int, str]:
    """Eine Anfrage an DuckDuckGo: (HTML, Status, Fehlertext)."""
    try:
        async with session.post(url, data={"q": q, "kl": "de-de"}, headers={"User-Agent": UA, "Referer": url},
                                timeout=aiohttp.ClientTimeout(total=30)) as r:
            if r.status != 200:
                return None, r.status, ""
            return await r.text(), 200, ""
    except (aiohttp.ClientError, asyncio.TimeoutError):
        return None, 0, "nicht erreichbar"


DDG_HTML = "https://html.duckduckgo.com/html/"
DDG_LITE = "https://lite.duckduckgo.com/lite/"


async def _pause(sec: float) -> None:
    await asyncio.sleep(sec)


async def _ddg(session, q: str, *, pause=None) -> tuple[list | None, str]:
    """DuckDuckGo: (Treffer, Fehlertext). Blockt der Bot-Schutz (202 …), kommt nach 1–3 s die schlichte Lite-Seite;
    hilft das nicht, merkt sich WS.DDG eine Sperrzeit, in der gar nicht erst angefragt wird."""
    pause = pause or _pause
    if (left := WS.DDG.cooling()) > 0:
        return None, WS.DDG_BLOCKED_TEXT + f" (Sperrzeit: noch etwa {int(left) + 1} s.)"
    blocked = False
    for n, (url, parse) in enumerate(((DDG_HTML, parse_ddg), (DDG_LITE, WS.parse_ddg_lite))):
        if n:
            await pause(1 + random.random() * 2)
        html, status, err = await _ddg_post(session, url, q)
        if html is None:
            if err:
                return None, err
            blocked = blocked or WS.is_ddg_block(status)
            if not WS.is_ddg_block(status):
                return None, f"HTTP {status}"
            continue
        res = parse(html)
        if res:
            return res, ""
        if WS.is_ddg_block(200, html):
            blocked = True
            continue
        return res, ""
    if blocked:
        WS.DDG.mark()
    return None, WS.DDG_BLOCKED_TEXT


def _deep_used(ctx) -> int:
    """Gründliche Suchen in dieser Antwort bisher (am Lauf gemerkt)."""
    return getattr(getattr(ctx, "run", None), "_deep_searches", 0)


def _count_deep(ctx) -> None:
    run = getattr(ctx, "run", None)
    if run is not None:
        try:
            run._deep_searches = _deep_used(ctx) + 1
        except AttributeError:
            pass


async def _via_searxng(ctx, c: dict, q: str, lang: str, a: dict) -> tuple[dict | str | None, str]:
    """Suche mit Stufe: (Ergebnis, Fehlertext). Ergebnis None heißt: SearXNG hat nicht geliefert (Rückfall prüfen)."""
    stage, note = WS.resolve_stage(c, a.get("tiefe"))
    notes = [note]
    stage, note = WS.apply_deep_limit(stage, _deep_used(ctx))
    notes.append(note)
    tr = WS.time_range_of(a.get("zeitraum"))
    if a.get("zeitraum") and not tr:
        notes.append("Zeitraum unbekannt, ohne Einschränkung gesucht (möglich: tag, woche, monat, jahr).")
    elif tr:
        notes.append("Nicht jede Suchmaschine kann den Zeitraum einschränken.")
    area = WS.area_of(a.get("bereich"))
    sent, changed = WS.clean_query(q) if c["query_clean"] else (q, False)
    parsed, engines, plan, key = {}, [], {}, ()
    for _attempt in range(2):
        paused = PAUSES.active()
        plan, anote = WS.add_area(c, WS.plan_engines(c, stage, paused), area, paused)
        engines = plan["engines"]
        if not engines:
            return None, "alle Suchmaschinen dieser Stufe sind gerade gesperrt (CAPTCHA oder zu viele Anfragen)"
        key = WS.cache_key(c["searxng_url"], sent, stage, lang, tr, engines) + (c["relevance"],)
        if (hit := CACHE.get(key)) is not None:
            return hit, ""
        params = {"q": sent, "format": "json", "language": lang, "engines": ",".join(engines)}
        if tr:
            params["time_range"] = tr
        data, err = await _searxng(ctx.session, c["searxng_url"], params)
        if data is None:
            return None, err
        if stage == "gruendlich":
            _count_deep(ctx)
        parsed = WS.parse_response(data, 2 * WS.HITS[stage])  # mehr lesen: der Relevanzfilter sortiert noch aus
        for e, reason in parsed["failed"].items():
            PAUSES.mark(e, reason)
        WS.HEALTH.record(engines, parsed["failed"])
        if parsed["results"] or parsed["answers"] or parsed["infoboxes"] or not parsed["failed"]:
            break  # sonst einmal mit Ersatz für die gerade ausgefallenen Engines wiederholen
    notes.append(anote)
    if plan["paused"]:
        notes.append(f"Gesperrte Engines ausgelassen: {', '.join(plan['paused'])}.")
    if plan["spare"]:
        notes.append(f"Ersatz aus höherer Stufe: {', '.join(plan['spare'])}.")
    if not (parsed["results"] or parsed["answers"] or parsed["infoboxes"]):
        if parsed["failed"] and all(e in parsed["failed"] for e in engines):
            why = ", ".join(f"{e} ({r})" for e, r in parsed["failed"].items())
            return None, f"alle befragten Suchmaschinen sind ausgefallen: {why}"
        return f"Keine Ergebnisse für „{sent}“.", ""
    dropped = 0
    if c["relevance"]:
        parsed["results"], dropped = WS.rank_relevant(parsed["results"], q)
    parsed["results"] = parsed["results"][: WS.HITS[stage]]
    res = WS.build_result(q, stage, parsed, engines, notes)
    if changed:
        res["suchtext"] = sent
    if area and plan.get("area"):
        res["bereich"] = area
    if dropped:
        res["ohne_bezug_ausgelassen"] = dropped
    CACHE.put(key, res)
    return res, ""


async def web_search(ctx, a: dict):
    q = str(a.get("anfrage") or a.get("query") or "").strip()
    if not q:
        return "Fehler: leere Suchanfrage"
    c = WS.clean(ctx.manager.config.data.get("search"))
    lang = str(a.get("sprache") or "de")
    err = ""
    if c["provider"] == "searxng" and c["searxng_url"]:
        res, err = await _via_searxng(ctx, c, q, lang, a)
        if res is not None:
            return res
        if not c["ddg_fallback"]:
            return f"Fehler: Suche nicht möglich – SearXNG: {err}."
    hits, derr = await _ddg(ctx.session, q)
    if hits is None:
        return (f"Fehler: Suche nicht möglich – SearXNG: {err}; DuckDuckGo: {derr}" if err
                else f"Fehler: Suche nicht möglich ({derr})")
    if not hits:
        return f"Keine Ergebnisse für „{q}“."
    if c["relevance"]:
        hits, _n = WS.rank_relevant(hits, q)
    out: dict = {"anfrage": q, "ergebnisse": hits}
    if err:
        out["rueckfall"] = "duckduckgo"
        out["hinweis"] = f"SearXNG hat nicht geliefert ({err}); die Treffer stammen aus dem Rückfall DuckDuckGo (keine Stufen)."
    elif a.get("tiefe"):
        out["hinweis"] = "Die Suche über DuckDuckGo kennt keine Tiefe; sie wurde ignoriert."
    return out


async def search_probe(session, cfg) -> dict:
    """Test im Admin-Bereich: eine Suche über alle Engines bis zur Höchststufe, Antwort je Engine (ok, CAPTCHA, 429 …)."""
    c = WS.clean(cfg)
    if c["provider"] != "searxng" or not c["searxng_url"]:
        return {"ok": False, "error": "Kein SearXNG eingestellt.", "engines": []}
    engines = WS.reachable(cfg)  # alle Stufen bis zur Höchststufe, dazu die Engines der Fachbereiche
    data, err = await _searxng(session, c["searxng_url"], {"q": "Home Assistant", "format": "json", "language": "de",
                                                            "engines": ",".join(engines)}, name_host=True)
    if data is None:
        return {"ok": False, "error": err, "engines": []}
    parsed = WS.parse_response(data, WS.HITS["gruendlich"])
    for e, reason in parsed["failed"].items():
        PAUSES.mark(e, reason)
    WS.HEALTH.record(engines, parsed["failed"])
    rows = WS.probe_report(engines, parsed)
    return {"ok": any(r["status"] == "ok" for r in rows), "error": "", "engines": rows, "hits": len(parsed["results"])}


async def _suggest_pages(ctx, url: str, final: str, frage: str) -> list[tuple[str, str]]:
    """Nach 404/410: höchstens zwei Zusatzabrufe (nächsthöherer Pfad, dann Startseite) derselben Website, kurze Zeitgrenze,
    kleines Größenlimit. Sie laufen über `fetch` – gleiche Sperre für die eigene HA-Instanz, jedes Ziel geprüft –
    und nur auf dem Host, den die Person/das Modell schon angefragt hat (Freigabe und Prüfpunkt vor_ausgang des
    ursprünglichen Aufrufs gelten damit auch hier). Fehler bleiben still: dann gibt es eben keine Vorschläge."""
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    if (urllib.parse.urlparse(final).hostname or "").lower() != host:
        return []  # Weiterleitung auf einen anderen Server: dafür gibt es keine Freigabe
    words = WS.question_words(frage, urllib.parse.unquote(urllib.parse.urlparse(final).path))
    for cand in WS.parent_urls(final)[:2]:
        try:
            res = await fetch(ctx, "GET", cand, limit=1_000_000, headers={"User-Agent": UA, "Accept-Language": "de,en;q=0.8"},
                              timeout=aiohttp.ClientTimeout(total=8))
        except (aiohttp.ClientError, asyncio.TimeoutError, UnicodeError):
            continue
        if res.get("error") or res.get("status", 0) >= 400 or "html" not in res.get("ctype", ""):
            continue
        if (urllib.parse.urlparse(res["url"]).hostname or "").lower() != host:
            continue
        _t, _x, links = html_to_text(res["data"].decode(res.get("charset") or "utf-8", "ignore"))
        if found := WS.suggest_links(links, res["url"], words, skip=final):
            return found
    return []


async def web_fetch(ctx, a: dict):
    url = str(a.get("url") or "").strip()
    if not re.match(r"^https?://", url):
        return "Fehler: nur http(s)-Adressen"
    if "{{cred:" in url:
        return "Fehler: web_fetch setzt keine Zugänge ein – für Adressen mit Zugangsdaten http_request mit „zugang“ oder Platzhalter verwenden."
    res = await fetch(ctx, "GET", url, limit=15_000_000, headers={"User-Agent": UA, "Accept-Language": "de,en;q=0.8"},
                      timeout=aiohttp.ClientTimeout(total=45))
    if res.get("error"):
        return res["error"]
    ctype, data, status, url = res["ctype"], res["data"], res["status"], res["url"]
    if status >= 400:
        if status in (404, 410):
            return WS.not_found_text(status, url, await _suggest_pages(ctx, str(a.get("url") or "").strip(), url, str(a.get("frage") or "")))
        return f"Fehler: HTTP {status}"
    from .files import extract_document

    if "html" in ctype or data[:200].lstrip().lower().startswith((b"<!doctype html", b"<html")):
        title, text, links = html_to_text(data.decode(res.get("charset") or "utf-8", "ignore"))
        out = f"# {title}\nURL: {url}\n\n{text}"
        if a.get("links"):
            out += "\n\nLinks:\n" + "\n".join(f"- {t}: {urllib.parse.urljoin(url, h)}" for t, h in links)
        return out
    name = url.rsplit("/", 1)[-1].split("?")[0] or "download"
    return await extract_document(ctx, name, data, ctype, frage=a.get("frage"))


register(Tool("web_search", "web",
              "Sucht im Web (SearXNG oder DuckDuckGo) und liefert Titel, URL und Auszug der Treffer, bei Faktenfragen auch "
              "Antworten und Infoboxen. Suchtext als Stichwörter wie in einer Suchmaschine, keine ganze Frage: "
              "„Stadtbibliothek Göttingen Öffnungszeiten“ statt „Wie sind die Öffnungszeiten der Stadtbibliothek Göttingen?“. "
              "Tiefe: „schnell“ (1–2 Suchmaschinen), „normal“ (Standard) oder „gruendlich“ (4 und mehr, "
              "langsamer, höchstens 3 je Antwort) – nur bei dünnen oder widersprüchlichen Treffern oder auf Wunsch der Person "
              "höher wählen. Die Ergebnisse schwanken je Suchmaschine: „engines_ausgefallen“ im Ergebnis nennt gesperrte, "
              "„engines“ je Treffer, von wie vielen Suchmaschinen er kam. Kein Datum bei den Treffern: für Aktuelles die Seite "
              "mit web_fetch öffnen.",
              obj({"anfrage": {"type": "string", "description":
                               "2–6 Stichwörter: Eigennamen, Orte, Fachbegriffe, Fehlermeldung wörtlich; ohne Frage- und "
                               "Füllwörter (wie, was, ist, the, how …). Sprache der gesuchten Seiten."},
                   "sprache": {"type": "string", "description": "z. B. de oder en"},
                   "tiefe": {"type": "string", "enum": list(WS.STAGES)},
                   "bereich": {"type": "string", "enum": ["allgemein", *WS.AREAS],
                               "description": "Fachsuchmaschinen dazunehmen, wenn eingerichtet: it (Programmieren, Software, "
                                              "Fehlermeldungen), wissenschaft (Studien, Naturwissenschaft), wissen "
                                              "(Lexikon, Fakten). Sonst weglassen."},
                   "zeitraum": {"type": "string", "enum": ["tag", "woche", "monat", "jahr"],
                                "description": "nur Neueres; nicht jede Suchmaschine kann das"}}, ["anfrage"]),
              web_search, label="Websuche", icon="mdi:magnify"))
register(Tool("web_fetch", "web", "Ruft eine Webseite oder Datei (PDF, Bild, Text) ab und liefert den lesbaren Inhalt. Nur Adressen nehmen, die die Person "
              "genannt hat oder die in einem Suchtreffer stehen – nie raten.",
              obj({"url": {"type": "string"}, "links": {"type": "boolean", "description": "Links mit ausgeben"},
                   "frage": {"type": "string", "description": "Bei Bildern/Scans: worauf achten"}}, ["url"]),
              web_fetch, label="Seite abrufen", icon="mdi:web"))

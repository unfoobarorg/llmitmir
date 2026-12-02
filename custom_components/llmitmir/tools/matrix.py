"""Matrix-Werkzeuge (Element): Räume auflisten, lesen, suchen – und nach Freigabe senden.

Es gelten nur die Räume, die die Person am Zugang freigegeben hat (opt-in). Gesperrte Zugänge (nach einem Neustart oder
mit „Sperren“) lesen und senden nichts – die Meldung sagt, wo die Person entsperrt. Lesen verändert nichts beim Server
(keine Lesebestätigung, kein „schreibt gerade“). ``matrix_send`` sendet nur über das Popup „Nachricht schreiben“ (ADR 0020):
die Person sendet dort selbst, geplante Aufgaben legen nur einen Entwurf ab; bei „nur lesen“ am Zugang immer gesperrt.
"""
from __future__ import annotations

import asyncio

import aiohttp

from .. import credentials as C
from .. import matrix_auth as MA
from .. import matrix_client as MX
from .. import matrix_keys as MK
from .. import matrix_vault as MV
from . import Tool, obj, register
from .dav import _cred


# Zugang gesperrt oder Anmeldung abgelaufen: Der Inhalt fehlt, bis die Person etwas tut. Ohne diesen Satz las ein Modell
# „weiterarbeiten“ und legte einen Skill ohne den Kontext an, den es auslesen sollte (selfdoc.SOURCE_FAILED).
STOP = " Halt hier an: Sag der Person, was fehlt und was sie tun kann, und schlag nichts vor, was auf diesem Inhalt aufbaut."


def _safe(fn):
    """Fehler als Klartext für das Modell statt als Ausnahme."""
    async def run(ctx, a: dict):
        try:
            return await fn(ctx, a)
        except (MV.Locked, MA.AuthError) as e:
            return f"Fehler: {e}{STOP}"
        except PermissionError as e:
            # z. B. Zugang „…“ ist hier nicht verfügbar (falscher Name): Text weitergeben. PermissionError ist ein
            # OSError und landete sonst unten als „Keine Verbindung zum Matrix-Server“ – das Modell riet dann weiter.
            return f"Fehler: {e}"
        except (MX.MatrixError, MK.MatrixKeyError) as e:
            return f"Fehler: {e}"
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as e:
            return f"Fehler: Keine Verbindung zum Matrix-Server ({type(e).__name__})"
        except Exception as e:  # noqa: BLE001 – Fehler aus matrix-nio (LocalProtocolError, SendRetryError …)
            if type(e).__module__.startswith("nio"):
                return f"Fehler: {type(e).__name__}: {str(e)[:300]}"
            raise

    run.__name__ = fn.__name__
    return run


async def _open(ctx, name: str, write: bool = False):
    cred = _cred(ctx, name)
    if cred.get("type") != "matrix":
        raise MX.MatrixError(f"„{cred.get('name')}“ ist kein Matrix-Zugang.")
    if write and C.read_only(cred):
        raise MX.MatrixError(f"Der Matrix-Zugang „{cred.get('name')}“ ist auf „nur lesen“ gestellt – senden ist gesperrt. "
                             "Die Person kann das auf der Seite „Plugins → Zugänge“ ändern.")
    client = await ctx.manager.matrix.client(ctx.user_id, cred, ctx.session, ctx.store.base, ctx.store.async_save_meta)
    return cred, client


def _names(client) -> dict[str, str]:
    return {rid: r.display_name for rid, r in (client.rooms or {}).items()}


def _room(client, cred: dict, wanted: str):
    r = MX.resolve_room(wanted, cred, _names(client))
    room = (client.rooms or {}).get(r["id"])
    if room is None:
        raise MX.MatrixError(f"LLMitMir ist im Raum „{r.get('name') or r['id']}“ nicht (mehr) Mitglied.")
    return room


async def _page(client, room, start: str, limit: int) -> tuple[list[dict], str]:
    """Eine Seite Nachrichten rückwärts ab ``start`` (leer = ab der neuesten) → (aufbereitet, älteres Token)."""
    from nio import MegolmEvent, RoomMessagesResponse

    resp = await client.room_messages(room.room_id, start=start or "", limit=limit)
    if not isinstance(resp, RoomMessagesResponse):
        raise MX.MatrixError(f"Nachrichten nicht abrufbar: {getattr(resp, 'message', resp)}")
    out = []
    for ev in resp.chunk:
        src = dict(getattr(ev, "source", None) or {})
        src.setdefault("event_id", getattr(ev, "event_id", None))
        src.setdefault("sender", getattr(ev, "sender", None))
        src.setdefault("origin_server_ts", getattr(ev, "server_timestamp", None))
        item = MX.format_event(src, room.user_name(src.get("sender") or "") or "", isinstance(ev, MegolmEvent))
        if item:
            item["_ts"] = int(src.get("origin_server_ts") or 0)  # nur intern (Zeitraum), geht nicht ans Modell
            out.append(item)
    return out, resp.end or ""


def _public(items: list[dict]) -> list[dict]:
    return [{k: v for k, v in i.items() if not k.startswith("_")} for i in items]


async def _start_at(ctx, client, room, until: int | None, weiter: str) -> tuple[str, list[dict]]:
    """Startpunkt fürs Rückwärtsblättern: ``weiter``, sonst bei „bis“ direkt dorthin springen (spart Seiten), sonst neueste."""
    if weiter or until is None:
        return weiter, []
    from nio import RoomContextResponse

    ev = await MX.Api(ctx.session, client.homeserver, client.access_token).event_before(room.room_id, until)
    if not ev:
        return "", []  # Server kann es nicht: von der neuesten Nachricht an blättern und filtern
    resp = await client.room_context(room.room_id, ev, limit=0)
    if not isinstance(resp, RoomContextResponse):
        return "", []
    first, _ = await _page_from_events(room, [resp.event] if getattr(resp, "event", None) else [])
    return resp.start or "", first


async def _page_from_events(room, events) -> tuple[list[dict], str]:
    from nio import MegolmEvent

    out = []
    for ev in events:
        src = dict(getattr(ev, "source", None) or {})
        src.setdefault("event_id", getattr(ev, "event_id", None))
        src.setdefault("sender", getattr(ev, "sender", None))
        src.setdefault("origin_server_ts", getattr(ev, "server_timestamp", None))
        item = MX.format_event(src, room.user_name(src.get("sender") or "") or "", isinstance(ev, MegolmEvent))
        if item:
            item["_ts"] = int(src.get("origin_server_ts") or 0)
            out.append(item)
    return out, ""


async def _collect(ctx, client, room, a: dict, limit: int, keep=None, scan: int | None = None) -> tuple[list[dict], str, bool]:
    """Rückwärts blättern (neueste zuerst). Mit Zeitraum (seit/bis/tage) bis zu seinem Anfang, sonst ``limit`` Nachrichten.
    ``keep``: nur passende behalten (Suche). Ergebnis: (Nachrichten, Token für ältere, an der Obergrenze abgebrochen)."""
    since, until = MX.time_range(a)
    ranged = since is not None or until is not None
    cap = MX.RANGE_MAX if ranged and not a.get("anzahl") else limit
    start, items = await _start_at(ctx, client, room, until, str(a.get("weiter") or ""))
    items = [i for i in items if (until is None or i["_ts"] <= until) and (keep is None or keep(i))]
    seen, pages, stop = 0, 0, False
    max_pages = 60 if ranged else 10   # Seiten mit nur Zustandsänderungen: weiterblättern, aber nicht endlos
    while len(items) < cap and pages < max_pages:
        page, start = await _page(client, room, start, min(100, max(1, cap - len(items))) if keep is None else 100)
        pages += 1
        seen += len(page)
        for i in page:
            if until is not None and i["_ts"] > until:
                continue
            if since is not None and i["_ts"] < since:
                stop = True
                break
            if keep is None or keep(i):
                items.append(i)
        if stop or not start or (keep is not None and seen >= (MX.RANGE_MAX if ranged else (scan or limit))):
            break
    full = len(items) >= cap and not stop and bool(start)
    return items[:cap], ("" if stop else start), full


async def matrix_rooms(ctx, a: dict):
    cred, client = await _open(ctx, a.get("zugang", ""))
    allowed = {r["id"] for r in MX.allowed_rooms(cred)}
    rows = []
    for rid in allowed:
        room = (client.rooms or {}).get(rid)
        if room is None:
            rows.append({"id": rid, "name": next((r.get("name") for r in MX.allowed_rooms(cred) if r["id"] == rid), rid),
                         "hinweis": "nicht mehr Mitglied"})
            continue
        rows.append({"id": rid, "name": room.display_name, "adresse": room.canonical_alias or "",
                     "verschluesselt": bool(room.encrypted), "mitglieder": room.member_count,
                     "direktchat": room.member_count <= 2 and not room.name})
    others = len([rid for rid in client.rooms or {} if rid not in allowed])
    return {"zugang": cred["name"], "konto": cred["fields"].get("user_id"), "raeume": sorted(rows, key=lambda r: r["name"]),
            "nicht_freigegeben": others,
            **({"hinweis": "Weitere Räume gibt die Person auf der Seite „Plugins → Zugänge“ frei."} if others else {})}


async def matrix_read(ctx, a: dict):
    cred, client = await _open(ctx, a.get("zugang", ""))
    room = _room(client, cred, a.get("raum", ""))
    n = MX.clamp(a.get("anzahl"), MX.READ_DEFAULT, MX.RANGE_MAX)
    items, start, full = await _collect(ctx, client, room, a, n)
    out = {"raum": room.display_name, "id": room.room_id, "verschluesselt": bool(room.encrypted),
           "anzahl": len(items), "nachrichten": _public(list(reversed(items)))}  # älteste zuerst, Text nie gekürzt
    if start:
        out["weiter"] = start
        out["hinweis"] = (f"Obergrenze von {len(items)} Nachrichten erreicht – es gibt ältere im Zeitraum. Kleineren "
                          "Zeitraum wählen oder mit weiter=… fortsetzen." if full else
                          "Ältere Nachrichten: dasselbe mit weiter=…")
    return out


async def matrix_members(ctx, a: dict):
    """Wer ist im Raum, mit welcher Rolle – nur lesen (zwei GET-Anfragen, nichts am Server ändern)."""
    cred, client = await _open(ctx, a.get("zugang", ""))
    room = _room(client, cred, a.get("raum", ""))
    api = MX.Api(ctx.session, client.homeserver, client.access_token)
    joined = await api.joined_members(room.room_id)
    power = await api.power_levels(room.room_id)
    rows = MX.member_rows(joined, power, client.user_id)
    out = {"raum": room.display_name, "id": room.room_id, "anzahl": len(rows), "mitglieder": rows[:MX.MEMBERS_MAX]}
    if len(rows) > MX.MEMBERS_MAX:
        out["hinweis"] = f"Nur die ersten {MX.MEMBERS_MAX} (Admins und Moderatoren zuerst) – der Raum hat {len(rows)}."
    return out


async def matrix_search(ctx, a: dict):
    cred, client = await _open(ctx, a.get("zugang", ""))
    words = MX.search_words(a.get("suche", ""))
    depth = MX.clamp(a.get("tiefe"), MX.SEARCH_DEFAULT, MX.READ_MAX)
    if a.get("raum"):
        rooms = [_room(client, cred, a["raum"])]
    else:
        rooms = [client.rooms[r["id"]] for r in MX.allowed_rooms(cred) if r["id"] in (client.rooms or {})]
        if not rooms:
            raise MX.MatrixError(f"Im Matrix-Zugang „{cred['name']}“ ist noch kein Raum freigegeben.")
    since, until = MX.time_range(a)
    ranged = since is not None or until is not None
    hits: list[dict] = []
    capped = []
    for room in rooms:
        found, more, _ = await _collect(ctx, client, room, a, MX.SEARCH_HITS - len(hits),
                                        keep=lambda i: MX.match(i, words), scan=depth)
        hits += [{**i, "raum": room.display_name, "raum_id": room.room_id} for i in found]
        if more and ranged:
            capped.append(room.display_name)
        if len(hits) >= MX.SEARCH_HITS:
            break
    hint = ("Im angegebenen Zeitraum durchsucht." if ranged else
            f"Je Raum die letzten {depth} Nachrichten durchsucht (tiefe bis {MX.READ_MAX}; mit seit/bis/tage ein Zeitraum).")
    if capped:
        hint += f" Obergrenze erreicht in: {', '.join(capped)} – Zeitraum verkleinern."
    if len(hits) >= MX.SEARCH_HITS:
        hint += f" Höchstens {MX.SEARCH_HITS} Treffer – Suche genauer fassen."
    return {"suche": a.get("suche"), "treffer": _public(hits[:MX.SEARCH_HITS]), "hinweis": hint}


UPLOAD_FALLBACK = 50_000_000   # wenn der Server keine Grenze nennt
UPLOAD_CAP = 200_000_000       # mehr lädt LLMitMir nie in den Speicher, egal was der Server erlaubt
_LIMITS: dict[str, int] = {}


async def upload_limit(ctx, client) -> int:
    """Größte Datei, die der Server annimmt (m.upload.size, z. B. 52 MB bei der GWDG) – gedeckelt, je Server gemerkt."""
    base = client.homeserver
    if base not in _LIMITS:
        api = MX.Api(ctx.session, base, client.access_token)
        size = 0
        for path in ("/_matrix/client/v1/media/config", "/_matrix/media/v3/config"):
            try:
                size = int((await api.get(path)).get("m.upload.size") or 0)
            except (MX.MatrixError, OSError, asyncio.TimeoutError, TypeError, ValueError):
                continue
            if size:
                break
        _LIMITS[base] = min(size or UPLOAD_FALLBACK, UPLOAD_CAP)
    return _LIMITS[base]


def _mb(n: int) -> str:
    return f"{n / 1_000_000:.0f} MB"


async def _upload(ctx, client, room, name: str) -> dict:
    """Datei aus dem Arbeitsbereich hochladen – in verschlüsselten Räumen verschlüsselt (wie Element) → Inhalt der Nachricht."""
    import io
    import mimetypes

    from nio import UploadResponse

    fname = str(name).rsplit("/", 1)[-1]
    data = await ctx.store.async_read_file("chat", ctx.files_id, str(name))
    limit = await upload_limit(ctx, client)
    if len(data) > limit:
        raise MX.MatrixError(f"„{fname}“ ist {_mb(len(data))} groß – der Matrix-Server nimmt höchstens {_mb(limit)} je Datei an.")
    mime = mimetypes.guess_type(fname)[0] or "application/octet-stream"
    resp, keys = await client.upload(io.BytesIO(data), content_type=mime if not room.encrypted else "application/octet-stream",
                                     filename=fname, encrypt=bool(room.encrypted), filesize=len(data))
    if not isinstance(resp, UploadResponse):
        raise MX.MatrixError(f"Hochladen von „{fname}“ fehlgeschlagen: {getattr(resp, 'message', resp)}")
    info: dict = {"mimetype": mime, "size": len(data)}
    kind = "m.image" if mime.startswith("image/") else "m.video" if mime.startswith("video/") \
        else "m.audio" if mime.startswith("audio/") else "m.file"
    if kind == "m.image":
        try:
            from PIL import Image

            with Image.open(io.BytesIO(data)) as im:
                info["w"], info["h"] = im.size
        except Exception:  # noqa: BLE001 – ohne Maße zeigt Element das Bild trotzdem
            pass
    content = {"msgtype": kind, "body": fname, "filename": fname, "info": info}
    if room.encrypted:
        content["file"] = {**keys, "url": resp.content_uri}
    else:
        content["url"] = resp.content_uri
    return content


async def matrix_send(ctx, a: dict):
    cred, client = await _open(ctx, a.get("zugang", ""), write=True)
    room = _room(client, cred, a.get("raum", ""))
    files = [str(x) for x in a.get("anhaenge") or [] if str(x).strip()]
    if not files and not str(a.get("text") or "").strip():
        raise MX.MatrixError("Der Nachrichtentext fehlt.")
    from nio import RoomSendResponse

    contents = [MX.message_content(a.get("text", ""), a.get("antwort_auf"))] if str(a.get("text") or "").strip() else []
    for name in files[:10]:
        contents.append(await _upload(ctx, client, room, name))
    sent = []
    for content in contents:
        # Nur senden, wenn die Schlüssel für alle Geräte der Mitglieder verteilt werden können; Geräte ohne Bestätigung
        # bekommen sie wie bei Element auch (nio kann die Kreuzsignierung anderer nicht prüfen).
        resp = await client.room_send(room.room_id, "m.room.message", content, ignore_unverified_devices=True)
        if not isinstance(resp, RoomSendResponse):
            raise MX.MatrixError(f"Senden fehlgeschlagen: {getattr(resp, 'message', resp)}"
                                 + (f" (schon gesendet: {len(sent)})" if sent else ""))
        sent.append(resp.event_id)
    return {"ok": True, "raum": room.display_name, "event_id": sent[0] if len(sent) == 1 else sent,
            "anhaenge": len(files[:10]), "verschluesselt": bool(room.encrypted)}


Z = {"type": "string", "description": "Name des Matrix-Zugangs"}
R = {"type": "string", "description": "Raum: Name, Adresse (#…) oder Raum-ID (!…) aus matrix_rooms"}
register(Tool("matrix_rooms", "matrix",
              "Listet die freigegebenen Matrix-Räume (Element) eines Zugangs: Name, ID, verschlüsselt, Mitglieder. Ändert nichts.",
              obj({"zugang": Z}, ["zugang"]), _safe(matrix_rooms), label="Matrix-Räume", icon="mdi:forum-outline"))
SEIT = {"type": "string", "description": "ab JJJJ-MM-TT (oder JJJJ-MM-TT HH:MM)"}
BIS = {"type": "string", "description": "bis einschließlich JJJJ-MM-TT (oder JJJJ-MM-TT HH:MM)"}
TAGE = {"type": "number", "description": "die letzten n Tage (statt seit)"}
register(Tool("matrix_read", "matrix",
              "Liest Nachrichten eines freigegebenen Matrix-Raums (älteste zuerst, Text vollständig; auch verschlüsselte). "
              "Ohne Zeitraum die letzten Nachrichten (anzahl), mit weiter=… ältere. Für einen Zeitraum („letzte 7 Tage“, "
              f"„Juli bis August“) seit/bis/tage angeben – dann blättert LLMitMir selbst, bis zu {MX.RANGE_MAX} Nachrichten "
              "in einem Aufruf; das spart viele Einzelaufrufe. Setzt keine Lesebestätigung.",
              obj({"zugang": Z, "raum": R, "seit": SEIT, "bis": BIS, "tage": TAGE,
                   "anzahl": {"type": "integer", "description": f"ohne Zeitraum 1–{MX.RANGE_MAX}, Standard {MX.READ_DEFAULT}"},
                   "weiter": {"type": "string", "description": "Token aus dem letzten Ergebnis für ältere Nachrichten"}},
                  ["zugang", "raum"]), _safe(matrix_read), label="Matrix lesen", icon="mdi:message-text-outline"))
register(Tool("matrix_members", "matrix",
              "Listet die Mitglieder eines freigegebenen Matrix-Raums: Anzeigename, Matrix-ID und Rolle (Admin, Moderator, "
              "Mitglied – aus den Power-Levels des Raums; „ich“ markiert das eigene Konto). Ändert nichts.",
              obj({"zugang": Z, "raum": R}, ["zugang", "raum"]), _safe(matrix_members), label="Matrix-Mitglieder",
              icon="mdi:account-group-outline"))
register(Tool("matrix_search", "matrix",
              "Sucht Text in den freigegebenen Matrix-Räumen (alle Wörter müssen vorkommen; auch in verschlüsselten "
              "Räumen). Ohne Zeitraum je Raum die letzten Nachrichten (tiefe), mit seit/bis/tage im ganzen Zeitraum. "
              "Ändert nichts.",
              obj({"zugang": Z, "suche": {"type": "string"}, "raum": R, "seit": SEIT, "bis": BIS, "tage": TAGE,
                   "tiefe": {"type": "integer", "description": f"ohne Zeitraum: Nachrichten je Raum, Standard "
                                                              f"{MX.SEARCH_DEFAULT}, höchstens {MX.READ_MAX}"}},
                  ["zugang", "suche"]), _safe(matrix_search), label="Matrix durchsuchen", icon="mdi:text-search"))
register(Tool("matrix_send", "matrix",
              "Bereitet eine Nachricht und/oder Dateien (Bilder, PDFs … aus dem Arbeitsbereich, höchstens 10) für "
              "einen freigegebenen Matrix-Raum vor: öffnet bei der Person das Popup „Nachricht schreiben“, gesendet wird erst, "
              "wenn sie dort sendet – im Namen der Person, in verschlüsselten Räumen verschlüsselt. Die Größe je Datei "
              "bestimmt der Server (bei vielen 50 MB). Optional als "
              "Antwort auf eine Nachricht (id aus matrix_read).",
              obj({"zugang": Z, "raum": R, "text": {"type": "string"},
                   "anhaenge": {"type": "array", "items": {"type": "string"}, "description": "Dateien aus dem Arbeitsbereich"},
                   "antwort_auf": {"type": "string", "description": "id der Nachricht, auf die geantwortet wird"}},
                  ["zugang", "raum"]), _safe(matrix_send), write=True, label="Matrix senden",
              icon="mdi:send-outline"))

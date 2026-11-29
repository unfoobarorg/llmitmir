"""Matrix-Werkzeuge (Element): Räume auflisten, lesen, suchen – und nach Freigabe senden.

Es gelten nur die Räume, die die Person am Zugang freigegeben hat (opt-in). Gesperrte Zugänge (nach einem Neustart oder
mit „Sperren“) lesen und senden nichts – die Meldung sagt, wo die Person entsperrt. Lesen verändert nichts beim Server
(keine Lesebestätigung, kein „schreibt gerade“). ``matrix_send`` ist ein Schreibwerkzeug: Freigabe-Karte im Chat,
unbeaufsichtigt nur, wenn die Aufgabe es erlaubt; bei „nur lesen“ am Zugang immer gesperrt.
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


def _safe(fn):
    """Fehler als Klartext für das Modell statt als Ausnahme."""
    async def run(ctx, a: dict):
        try:
            return await fn(ctx, a)
        except (MX.MatrixError, MV.Locked, MA.AuthError, MK.MatrixKeyError) as e:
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
            out.append(item)
    return out, resp.end or ""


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
    n = MX.clamp(a.get("anzahl"), MX.READ_DEFAULT, MX.READ_MAX)
    items, start, pages = [], str(a.get("weiter") or ""), 0
    # Seiten mit nur Zustandsänderungen zählen nicht – deshalb blättern, aber höchstens zehn Seiten je Aufruf
    while len(items) < n and pages < 10:
        page, start = await _page(client, room, start, min(100, n - len(items)))
        items += page
        pages += 1
        if not start:
            break
    items = items[:n]
    return {"raum": room.display_name, "id": room.room_id, "verschluesselt": bool(room.encrypted),
            "nachrichten": list(reversed(items)),  # älteste zuerst
            **({"weiter": start, "hinweis": "Ältere Nachrichten: dasselbe mit weiter=…"} if start else {})}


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
    hits, scanned = [], 0
    for room in rooms:
        start, seen = "", 0
        while seen < depth and len(hits) < MX.SEARCH_HITS:
            page, start = await _page(client, room, start, min(100, depth - seen))
            seen += len(page) or 1
            for item in page:
                if MX.match(item, words):
                    hits.append({**item, "raum": room.display_name, "raum_id": room.room_id})
            if not start:
                break
        scanned += seen
    return {"suche": a.get("suche"), "treffer": hits[:MX.SEARCH_HITS], "durchsucht": scanned,
            "hinweis": f"Je Raum die letzten {depth} Nachrichten durchsucht (tiefe bis {MX.READ_MAX})."}


async def matrix_send(ctx, a: dict):
    cred, client = await _open(ctx, a.get("zugang", ""), write=True)
    room = _room(client, cred, a.get("raum", ""))
    content = MX.message_content(a.get("text", ""), a.get("antwort_auf"))
    from nio import RoomSendResponse

    # Nur senden, wenn die Schlüssel für alle Geräte der Mitglieder verteilt werden können; Geräte ohne Bestätigung
    # bekommen sie wie bei Element auch (nio kann die Kreuzsignierung anderer nicht prüfen).
    resp = await client.room_send(room.room_id, "m.room.message", content, ignore_unverified_devices=True)
    if not isinstance(resp, RoomSendResponse):
        raise MX.MatrixError(f"Senden fehlgeschlagen: {getattr(resp, 'message', resp)}")
    return {"ok": True, "raum": room.display_name, "event_id": resp.event_id,
            "verschluesselt": bool(room.encrypted)}


Z = {"type": "string", "description": "Name des Matrix-Zugangs"}
R = {"type": "string", "description": "Raum: Name, Adresse (#…) oder Raum-ID (!…) aus matrix_rooms"}
register(Tool("matrix_rooms", "matrix",
              "Listet die freigegebenen Matrix-Räume (Element) eines Zugangs: Name, ID, verschlüsselt, Mitglieder. Ändert nichts.",
              obj({"zugang": Z}, ["zugang"]), _safe(matrix_rooms), label="Matrix-Räume", icon="mdi:forum-outline"))
register(Tool("matrix_read", "matrix",
              "Liest die letzten Nachrichten eines freigegebenen Matrix-Raums (älteste zuerst; auch verschlüsselte). "
              "Setzt keine Lesebestätigung. Mit weiter=… ältere Nachrichten.",
              obj({"zugang": Z, "raum": R,
                   "anzahl": {"type": "integer", "description": f"1–{MX.READ_MAX}, Standard {MX.READ_DEFAULT}"},
                   "weiter": {"type": "string", "description": "Token aus dem letzten Ergebnis für ältere Nachrichten"}},
                  ["zugang", "raum"]), _safe(matrix_read), label="Matrix lesen", icon="mdi:message-text-outline"))
register(Tool("matrix_search", "matrix",
              "Sucht Text in den freigegebenen Matrix-Räumen (alle Wörter müssen vorkommen; auch in verschlüsselten "
              "Räumen, je Raum die letzten Nachrichten). Ändert nichts.",
              obj({"zugang": Z, "suche": {"type": "string"}, "raum": R,
                   "tiefe": {"type": "integer", "description": f"Nachrichten je Raum, Standard {MX.SEARCH_DEFAULT}, "
                                                              f"höchstens {MX.READ_MAX}"}},
                  ["zugang", "suche"]), _safe(matrix_search), label="Matrix durchsuchen", icon="mdi:text-search"))
register(Tool("matrix_send", "matrix",
              "Sendet eine Nachricht in einen freigegebenen Matrix-Raum – im Namen der Person, in verschlüsselten Räumen "
              "verschlüsselt. Optional als Antwort auf eine Nachricht (event_id aus matrix_read).",
              obj({"zugang": Z, "raum": R, "text": {"type": "string"},
                   "antwort_auf": {"type": "string", "description": "event_id der Nachricht, auf die geantwortet wird"}},
                  ["zugang", "raum", "text"]), _safe(matrix_send), write=True, label="Matrix senden",
              icon="mdi:send-outline"))

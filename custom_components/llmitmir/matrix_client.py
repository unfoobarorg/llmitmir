"""Matrix: Verbindung je Zugang (matrix-nio), Einrichtung, Sperre und Aufbereitung der Nachrichten.

``Hub`` hält pro Person und Zugang höchstens einen nio-Client – und nur, solange der Zugang entsperrt ist. Gesperrt heißt:
kein Token, kein ``pickle_key`` im Arbeitsspeicher, kein Lesen, kein Senden. matrix-nio wird erst beim ersten Gebrauch
geladen, damit Home Assistant auch ohne das Paket startet.

Lesen verändert nichts beim Server: keine Lesebestätigung, kein „schreibt gerade“, Anwesenheit „offline“.
Die Aufbereitung der Ereignisse (``format_event``, ``resolve_room``, ``match``) arbeitet auf einfachen Daten und ist
ohne Netz testbar.
"""
from __future__ import annotations

import asyncio
import importlib
import os
import shutil
import urllib.parse
from datetime import datetime
from typing import Any, Awaitable, Callable

from . import credproblem as CP
from . import matrix_auth as MA
from . import matrix_keys as MK
from . import matrix_vault as MV

TIMEOUT = 30
READ_DEFAULT, READ_MAX = 50, 500
RANGE_MAX = 2000          # Nachrichten je Aufruf mit Zeitraum (seit/bis/tage) – darüber ein Hinweis, nichts still weg
DEVICE_NAME = "LLMitMir (Home Assistant)"
SEARCH_DEFAULT, SEARCH_HITS = 200, 50
# Erster Abgleich: je Raum nur das Neueste, Mitglieder erst bei Bedarf, keine Anwesenheit
SYNC_FILTER = {"room": {"timeline": {"limit": 1}, "state": {"lazy_load_members": True}},
               "presence": {"not_types": ["*"]}, "account_data": {"not_types": ["*"]}}
UNDECRYPTABLE = "🔒 nicht entschlüsselbar (Schlüssel fehlt – kam die Nachricht vor der Einrichtung, ohne Sicherung?)"


class MatrixError(ValueError):
    """Fehler, der so wie er ist an das Modell bzw. die Person geht."""


# Das offizielle HA-Docker-Image bringt matrix-nio ohne Extras mit; Home Assistant prüft beim Installieren nur den
# Paketnamen und lässt die Extras weg. Dann fehlt vodozemac, und matrix-nio wirft beim Aufbau des Clients eine
# ImportWarning – in der Oberfläche nur „Unknown error“ (Befund 02.12.2026). Deshalb stehen die Pakete einzeln im Manifest,
# und diese Prüfung sagt vorher klar, was fehlt.
E2E_MISSING = ("Auf diesem Home Assistant fehlen die Pakete für verschlüsselte Matrix-Räume (vodozemac u. a.). "
               "Home Assistant einmal neu starten; hilft das nicht, den Admin fragen.")


def encryption_available() -> bool:
    """Kann matrix-nio verschlüsseln? Fehlt eines der E2E-Pakete, schlägt der Import fehl oder das Flag ist aus."""
    try:
        crypto = importlib.import_module("nio.crypto")
    except ImportError:
        return False
    return bool(getattr(crypto, "ENCRYPTION_ENABLED", False))


def require_encryption() -> None:
    """``MatrixError`` mit verständlichem Text statt der ImportWarning von matrix-nio. Importiert – im Hilfs-Thread aufrufen."""
    if not encryption_available():
        raise MatrixError(E2E_MISSING)


def bind(user_id: str, cred_id: str) -> str:
    return f"{user_id}/{cred_id}"


def store_dir(base: str, cred_id: str) -> str:
    return os.path.join(base, "matrix", cred_id)


# ------------------------------------------------------------------ Aufbereitung (ohne Netz testbar)
def allowed_rooms(cred: dict) -> list[dict]:
    """Die freigegebenen Räume des Zugangs ([{id, name}]). Leer = nichts freigegeben (opt-in)."""
    return [r for r in cred.get("rooms") or [] if isinstance(r, dict) and r.get("id")]


def resolve_room(wanted: str, cred: dict, names: dict[str, str] | None = None) -> dict:
    """Raum aus der Angabe des Modells: Raum-ID, Adresse (#…) oder Name – nur unter den freigegebenen Räumen."""
    rooms = allowed_rooms(cred)
    if not rooms:
        raise MatrixError(f"Im Matrix-Zugang „{cred.get('name')}“ ist noch kein Raum freigegeben. Die Person wählt die "
                          "Räume auf der Seite „Plugins → Zugänge“ aus.")
    w = str(wanted or "").strip()
    names = names or {}
    for r in rooms:
        if w == r["id"] or (r.get("alias") and w == r["alias"]):
            return r
    low = w.casefold()
    hits = [r for r in rooms if low in {str(r.get("name") or "").casefold(), str(names.get(r["id"]) or "").casefold()}]
    if len(hits) == 1:
        return hits[0]
    listed = ", ".join(f"„{names.get(r['id']) or r.get('name') or r['id']}“" for r in rooms)
    if len(hits) > 1:
        raise MatrixError(f"Mehrere Räume heißen „{w}“ – bitte die Raum-ID angeben. Freigegeben: {listed}")
    raise MatrixError(f"Der Raum „{w}“ ist nicht freigegeben oder unbekannt. Freigegeben: {listed}")


def _local_time(ts_ms: Any) -> str:
    """Ortszeit kurz: „2026-11-30 10:45“ (spart Tokens gegenüber ISO mit Sekunden und Zeitzone)."""
    try:
        return datetime.fromtimestamp(int(ts_ms) / 1000).strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError, OSError):
        return ""


def parse_when(value: Any, end: bool = False) -> int | None:
    """Zeitangabe des Modells → Millisekunden (Ortszeit). „JJJJ-MM-TT“ (bei end bis Tagesende) oder mit Uhrzeit."""
    v = str(value or "").strip().replace("T", " ")
    if not v:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            d = datetime.strptime(v[:19], fmt)
        except ValueError:
            continue
        ms = int(d.timestamp() * 1000)
        return ms + 86_400_000 - 1 if end and fmt == "%Y-%m-%d" else ms
    raise MatrixError(f"Zeitangabe „{value}“ bitte als JJJJ-MM-TT (oder JJJJ-MM-TT HH:MM).")


def time_range(a: dict, now_ms: int | None = None) -> tuple[int | None, int | None]:
    """(seit, bis) in Millisekunden aus seit/bis/tage. tage: die letzten n Tage bis jetzt."""
    import time

    since, until = parse_when(a.get("seit")), parse_when(a.get("bis"), end=True)
    if a.get("tage") not in (None, "") and since is None:
        try:
            days = max(0, float(a["tage"]))
        except (TypeError, ValueError) as e:
            raise MatrixError("tage bitte als Zahl.") from e
        since = int((now_ms if now_ms is not None else time.time() * 1000) - days * 86_400_000)
    if since is not None and until is not None and since > until:
        raise MatrixError("„seit“ liegt nach „bis“.")
    return since, until


def strip_reply_fallback(body: str) -> str:
    """Zitat der beantworteten Nachricht („> <@a:b> …“ und Leerzeile) vorn abschneiden."""
    lines = str(body or "").split("\n")
    i = 0
    while i < len(lines) and lines[i].startswith(">"):
        i += 1
    if i and i < len(lines) and lines[i] == "":
        return "\n".join(lines[i + 1:])
    return str(body or "")


def format_event(source: dict, sender_name: str = "", encrypted_unreadable: bool = False) -> dict | None:
    """Ein Raumereignis für das Modell. Nur Nachrichten; Zustandsänderungen und Reaktionen fallen weg (None)."""
    typ = source.get("type")
    # kompakt, aber ohne den Text zu kürzen (Nutzer, 30.11.2026): Name statt langer Matrix-ID, Uhrzeit ohne Sekunden
    out = {"id": source.get("event_id"), "zeit": _local_time(source.get("origin_server_ts")),
           "von": sender_name or str(source.get("sender") or "")}
    if encrypted_unreadable or typ == "m.room.encrypted":
        return {**out, "text": UNDECRYPTABLE}
    if typ not in ("m.room.message", "m.sticker"):
        return None
    content = source.get("content") or {}
    if not content:
        return {**out, "text": "(gelöscht)"}
    rel = content.get("m.relates_to") or {}
    if rel.get("rel_type") == "m.replace":
        new = content.get("m.new_content") or {}
        return {**out, "text": str(new.get("body") or strip_reply_fallback(content.get("body", "")).lstrip("* ")),
                "bearbeitet": rel.get("event_id")}
    msgtype = content.get("msgtype") or ("m.sticker" if typ == "m.sticker" else "")
    body = str(content.get("body") or "")
    if msgtype in ("m.file", "m.image", "m.video", "m.audio", "m.sticker"):
        out["datei"] = {"name": str(content.get("filename") or body)[:200], "art": msgtype.split(".")[-1],
                        "groesse": (content.get("info") or {}).get("size")}
        out["text"] = str(content.get("body") or "") if content.get("filename") and body != content.get("filename") else ""
    else:
        out["text"] = strip_reply_fallback(body) if (rel.get("m.in_reply_to") or {}).get("event_id") else body
    if msgtype == "m.emote":
        out["text"] = f"* {out['text']}"
    if (rel.get("m.in_reply_to") or {}).get("event_id"):
        out["antwort_auf"] = rel["m.in_reply_to"]["event_id"]
    if rel.get("rel_type") == "m.thread":
        out["thread"] = rel.get("event_id")
    return out


def match(item: dict, words: list[str]) -> bool:
    text = " ".join(str(x) for x in (item.get("text"), item.get("von"), (item.get("datei") or {}).get("name")) if x)
    low = text.casefold()
    return all(w in low for w in words)


def search_words(query: str) -> list[str]:
    words = [w.casefold() for w in str(query or "").split() if w.strip()]
    if not words:
        raise MatrixError("Suchbegriff fehlt.")
    return words


MEMBERS_MAX = 1000        # Mitglieder je Aufruf (große öffentliche Räume) – darüber ein Hinweis
ROLE_ADMIN, ROLE_MOD = 100, 50   # Power-Level wie in Element: ab 100 Admin, ab 50 Moderator


def role(level: int) -> str:
    return "Admin" if level >= ROLE_ADMIN else "Moderator" if level >= ROLE_MOD else "Mitglied"


def member_rows(joined: dict, power: dict, me: str = "") -> list[dict]:
    """Mitglieder eines Raums aus ``GET …/joined_members`` und dem Zustand ``m.room.power_levels`` → je Mitglied
    Anzeigename, Matrix-ID und Rolle. Sortiert: Admins, Moderatoren, Mitglieder, je nach Name. ``stufe`` nur, wenn sie
    von 0/50/100 abweicht (eigene Stufen mancher Räume)."""
    users = (power or {}).get("users") or {}
    try:
        default = int((power or {}).get("users_default") or 0)
    except (TypeError, ValueError):
        default = 0
    rows = []
    for uid, info in (joined or {}).items():
        try:
            level = int(users.get(uid, default))
        except (TypeError, ValueError):
            level = default
        name = str((info or {}).get("display_name") or "").strip() or uid
        row = {"name": name, "id": uid, "rolle": role(level)}
        if level not in (0, ROLE_MOD, ROLE_ADMIN):
            row["stufe"] = level
        if uid == me:
            row["ich"] = True
        rows.append((-level, name.casefold(), row))
    return [r for *_, r in sorted(rows, key=lambda x: (x[0], x[1]))]


def clamp(value: Any, default: int, maximum: int) -> int:
    try:
        n = int(value)
    except (TypeError, ValueError):
        return default
    return max(1, min(n, maximum))


def message_content(text: str, reply_to: str | None = None) -> dict:
    body = str(text or "").strip()
    if not body:
        raise MatrixError("Der Nachrichtentext fehlt.")
    content: dict = {"msgtype": "m.text", "body": body}
    if reply_to:
        content["m.relates_to"] = {"m.in_reply_to": {"event_id": str(reply_to)}}
    return content


# ------------------------------------------------------------------ Verbindung
SaveFn = Callable[[], Awaitable[None]]
# Fortschritt der Einrichtung: (Schritt, erledigt, gesamt). Schritte in dieser Reihenfolge; die Oberfläche zeigt sie an.
ProgressFn = Callable[[str, int, int], None]
SETUP_STEPS = ("vault", "device", "backup", "keys")
PROGRESS_EVERY = 100      # Schlüssel – so oft meldet die Übernahme aus der Sicherung ihren Stand


def _no_progress(step: str, done: int = 0, total: int = 0) -> None:
    pass


def import_sessions(store, olm, sessions: list[dict], progress: ProgressFn = _no_progress) -> tuple[int, int]:
    """Entschlüsselte Einträge der Sicherung in nio übernehmen – alle in **einer** Transaktion.

    nio speichert jeden Raumschlüssel sonst mit zwei eigenen Commits (je ein fsync): bei 3000 Schlüsseln 35 s statt
    1 s (Messung 01.12.2026, ohne Netz). Läuft in einem Hilfs-Thread (``asyncio.to_thread``), damit Home Assistant
    währenddessen weiterläuft; dessen Datenbankverbindung wird am Ende geschlossen. Schlägt das Speichern fehl, rollt
    die Transaktion zurück – halb übernommen gibt es nicht. Ergebnis: (übernommen, kaputt).
    """
    from nio.crypto.sessions import InboundGroupSession

    imported = failed = 0
    total = len(sessions)
    db = store.database
    try:
        with db.bind_ctx(store.models), db.atomic():
            for i, s in enumerate(sessions, 1):
                try:
                    ses = InboundGroupSession.import_session(
                        s["session_key"], (s.get("sender_claimed_keys") or {}).get("ed25519", ""), s["sender_key"],
                        s["room_id"], s.get("forwarding_curve25519_key_chain") or [])
                except Exception:  # noqa: BLE001 – ein kaputter Eintrag hält die anderen nicht auf
                    failed += 1
                else:
                    if olm.inbound_group_store.add(ses):
                        olm.save_inbound_group_session(ses)
                    imported += 1
                if i % PROGRESS_EVERY == 0:
                    progress("keys", i, total)
    finally:
        db.close()  # nur die Verbindung dieses Threads (peewee hält je Thread eine eigene)
    progress("keys", total, total)
    return imported, failed


class Hub:
    """Entsperrte Matrix-Zugänge und ihre nio-Clients (im Arbeitsspeicher)."""

    def __init__(self) -> None:
        self.vaults = MV.Vaults()
        self._clients: dict[tuple[str, str], Any] = {}
        self._locks: dict[tuple[str, str], asyncio.Lock] = {}
        self._meta: dict[str, dict] = {}  # Anmeldedienst je Homeserver (auth_metadata), nur zwischengespeichert
        self.flows: dict[str, dict] = {}  # laufende Geräte-Anmeldungen (ws.py)

    def lock_of(self, user_id: str, cred_id: str) -> asyncio.Lock:
        return self._locks.setdefault((user_id, cred_id), asyncio.Lock())

    def unlocked(self, user_id: str, cred_id: str) -> bool:
        return self.vaults.unlocked(user_id, cred_id)

    def left_rooms(self, user_id: str, cred: dict) -> list[str]:
        """Freigegebene Räume, in denen das Konto nicht mehr Mitglied ist – nur aus dem schon abgeglichenen Client, ohne Netz."""
        client = self._clients.get((user_id, cred["id"]))
        if client is None or not client.next_batch:
            return []
        return [r["id"] for r in cred.get("rooms") or [] if isinstance(r, dict) and r.get("id") not in (client.rooms or {})]

    async def auth_meta(self, session, base: str) -> dict:
        if base not in self._meta:
            self._meta[base] = await MA.discover(session, base)
        return self._meta[base]

    # -------------------------------------------------------------- Sperre
    async def unlock(self, user_id: str, cred: dict, passphrase: str) -> None:
        vault = (cred.get("fields") or {}).get("vault")
        if not vault:
            raise MatrixError("Dieser Matrix-Zugang ist noch nicht eingerichtet.")
        await asyncio.to_thread(require_encryption)  # entsperrt nützt ohne Verschlüsselung nichts – vorher sagen, warum
        salt, params = MV.salt_of(vault)
        key = await asyncio.to_thread(MV.derive, passphrase, salt, params)
        data = MV.open_(key, vault, bind(user_id, cred["id"]))
        self.vaults.put(user_id, cred["id"], key, data)

    async def lock(self, user_id: str, cred_id: str) -> None:
        client = self._clients.pop((user_id, cred_id), None)
        if client is not None:
            try:
                await client.close()
            except Exception:  # noqa: BLE001 – Sperren muss immer gehen
                pass
        self.vaults.drop(user_id, cred_id)

    async def lock_all(self, session=None) -> None:
        for user_id, cred_id in list(self._clients):
            await self.lock(user_id, cred_id)
        self.vaults = MV.Vaults()
        for fid in list(self.flows):
            await self.drop_flow(fid, session)

    async def drop_flow(self, fid: str, session) -> None:
        """Anmeldung verwerfen. Hat die Person sie im Browser schon bestätigt, aber nicht eingerichtet, existiert das Gerät
        im Konto bereits – dann abmelden, sonst bleibt ein unbestätigtes Gerät zurück (Test 30.11.2026)."""
        flow = self.flows.pop(fid, None)
        if flow and flow.get("tokens") and session is not None:
            try:
                await MA.revoke(session, flow["meta"], flow["client_id"], flow["tokens"])
            except Exception:  # noqa: BLE001 – Aufräumen darf nichts aufhalten
                pass

    async def room_list(self, client, session) -> list[dict]:
        """Alle Räume des Kontos für die Auswahl: Name (auch bei Direktchats ohne Namen), Direktchat laut m.direct."""
        api = Api(session, client.homeserver, client.access_token)
        try:
            direct = await api.direct_rooms(client.user_id)
        except (MatrixError, OSError, asyncio.TimeoutError):
            direct = set()
        unnamed = [rid for rid, r in (client.rooms or {}).items() if not r.name and not r.canonical_alias][:40]
        for rid in unnamed:  # ohne Mitglieder kennt nio nur „Empty Room“ – die Namen der anderen holen
            try:
                await client.joined_members(rid)
            except Exception:  # noqa: BLE001 – dann bleibt der vorläufige Name
                pass
        return [{"id": rid, "name": r.display_name, "alias": r.canonical_alias or "", "encrypted": bool(r.encrypted),
                 "members": r.member_count, "direct": rid in direct} for rid, r in (client.rooms or {}).items()]

    async def forget(self, user_id: str, cred: dict, session, base: str) -> None:
        """Zugang wird gelöscht: Gerät abmelden (wenn entsperrt), Client schließen, Schlüsselspeicher löschen."""
        if self.unlocked(user_id, cred["id"]):
            try:
                f = cred.get("fields") or {}
                meta = await self.auth_meta(session, f.get("url") or "")
                await MA.revoke(session, meta, f.get("client_id") or "", self.vaults.get(user_id, cred["id"])["data"])
            except Exception:  # noqa: BLE001 – Löschen geht auch ohne Abmelden
                pass
        await self.lock(user_id, cred["id"])
        await asyncio.to_thread(shutil.rmtree, store_dir(base, cred["id"]), True)

    # -------------------------------------------------------------- Tokens
    async def _tokens(self, user_id: str, cred: dict, session, save: SaveFn, force: bool = False) -> str:
        v = self.vaults.get(user_id, cred["id"], cred.get("name", ""))
        data = v["data"]
        if force or MA.needs_refresh(data):
            f = cred.get("fields") or {}
            meta = await self.auth_meta(session, f["url"])
            try:
                new = await MA.refresh(session, meta, f.get("client_id") or "", data)
            except MA.AuthError:
                CP.report(CP.AUTH, cred["id"])  # Anmeldung abgelaufen oder widerrufen: Hinweis im Chat
                raise
            data.update(new)
            salt, params = MV.salt_of(f["vault"])
            f["vault"] = MV.seal(v["key"], salt, data, bind(user_id, cred["id"]), params)
            await save()  # der alte Refresh-Token gilt nicht mehr – der neue muss sofort auf die Platte
            client = self._clients.get((user_id, cred["id"]))
            if client is not None:
                client.access_token = data["access_token"]
        return data["access_token"]

    # -------------------------------------------------------------- Client
    def _new_client(self, user_id: str, cred: dict, base: str, data: dict):
        import logging

        require_encryption()  # sonst ImportWarning aus AsyncClientConfig („Unknown error“)
        from nio import AsyncClient, AsyncClientConfig

        # matrix-nio schreibt bei Warnungen Teile von Ereignissen ins Log (Test 30.11.2026) – nur Fehler, keine Inhalte
        logging.getLogger("nio").setLevel(logging.ERROR)

        f = cred.get("fields") or {}
        path = store_dir(base, cred["id"])
        os.makedirs(path, exist_ok=True)
        cfg = AsyncClientConfig(store_sync_tokens=True, encryption_enabled=True, pickle_key=data["pickle_key"],
                                request_timeout=TIMEOUT)
        client = AsyncClient(f["url"], f["user_id"], device_id=f["device_id"], store_path=path, config=cfg)
        client.restore_login(f["user_id"], f["device_id"], data["access_token"])
        return client

    async def client(self, user_id: str, cred: dict, session, base: str, save: SaveFn):
        """Fertiger nio-Client: entsperrt, Token frisch, einmal abgeglichen. Gesperrt → ``matrix_vault.Locked``."""
        if cred.get("type") != "matrix":
            raise MatrixError(f"„{cred.get('name')}“ ist kein Matrix-Zugang.")
        key = (user_id, cred["id"])
        async with self.lock_of(user_id, cred["id"]):
            token = await self._tokens(user_id, cred, session, save)
            client = self._clients.get(key)
            if client is None:
                data = self.vaults.get(user_id, cred["id"], cred.get("name", ""))["data"]
                client = await asyncio.to_thread(self._new_client, user_id, cred, base, data)
                self._clients[key] = client
            client.access_token = token
            await self._sync(user_id, cred, client, session, save)
            return client

    async def _sync(self, user_id: str, cred: dict, client, session, save: SaveFn) -> None:
        from nio import SyncResponse

        for attempt in (1, 2):
            resp = await client.sync(timeout=0, sync_filter=SYNC_FILTER, set_presence="offline",
                                     full_state=not client.next_batch)
            if isinstance(resp, SyncResponse):
                break
            if attempt == 1 and getattr(resp, "status_code", "") in ("M_UNKNOWN_TOKEN", "M_MISSING_TOKEN"):
                client.access_token = await self._tokens(user_id, cred, session, save, force=True)
                continue
            raise MatrixError(f"Abgleich mit dem Matrix-Server fehlgeschlagen: {getattr(resp, 'message', resp)}")
        await self._keys(client)

    @staticmethod
    async def _keys(client) -> None:
        """Was matrix-nio sonst in ``sync_forever`` erledigt: Schlüssel hochladen, abfragen, anfordern, verschicken."""
        if client.should_upload_keys:
            await client.keys_upload()
        if client.should_query_keys:
            await client.keys_query()
        if client.should_claim_keys:
            await client.keys_claim(client.get_users_for_key_claiming())
        await client.send_to_device_messages()

    # -------------------------------------------------------------- Einrichtung
    async def setup(self, user_id: str, cred: dict, session, base: str, tokens: dict, passphrase: str,
                    recovery: str, progress: ProgressFn = _no_progress) -> dict:
        """Nach der Geräte-Anmeldung: Tresor anlegen, Schlüssel hochladen, Gerät kreuzsignieren, Sicherung einlesen.

        ``cred`` hat schon url, user_id, device_id, client_id. Der Sicherheitsschlüssel (``recovery``) bleibt nur in
        dieser Funktion. Ergebnis: {"verified": bool, "imported": n, "failed": n}; ``cred["fields"]["vault"]`` ist gesetzt.
        ``progress`` meldet die Schritte (``SETUP_STEPS``) – die Oberfläche zeigt sie statt nur „Wird eingerichtet“.
        """
        await asyncio.to_thread(require_encryption)  # vor dem Tresor: sonst bliebe ein halb eingerichteter Zugang
        MV.check_passphrase(passphrase)
        progress("vault", 0, 0)
        salt, pickle_key = MV.new_secrets()
        key = await asyncio.to_thread(MV.derive, passphrase, salt)
        data = {**tokens, "pickle_key": pickle_key}
        cred.setdefault("fields", {})["vault"] = MV.seal(key, salt, data, bind(user_id, cred["id"]))
        self.vaults.put(user_id, cred["id"], key, data)
        try:
            client = await asyncio.to_thread(self._new_client, user_id, cred, base, data)
            self._clients[(user_id, cred["id"])] = client
            progress("device", 0, 0)
            await self._keys(client)
            api = Api(session, cred["fields"]["url"], data["access_token"])
            uid, did = cred["fields"]["user_id"], cred["fields"]["device_id"]
            ad = await api.account_data(uid)
            secrets_ = MK.open_secrets(recovery, ad)
            recovery = ""  # noqa: F841 – ab hier nicht mehr gebraucht
            query = await api.keys_query(uid)
            body = MK.sign_device(secrets_[MK.SECRET_SELF_SIGNING], query, uid, did, client.olm.account.identity_keys)
            await api.upload_signatures(body)
            imported = failed = 0
            if secrets_.get(MK.SECRET_BACKUP):
                progress("backup", 0, 0)
                imported, failed = await self._import_backup(client, api, secrets_[MK.SECRET_BACKUP], progress)
            verified = MK.device_cross_signed(await api.keys_query(uid), uid, did)
            await api.set_device_name(did, DEVICE_NAME)  # sonst „… auf unbekanntem Gerät“ in Element
            return {"verified": verified, "imported": imported, "failed": failed}
        except Exception:
            await self.lock(user_id, cred["id"])
            await asyncio.to_thread(shutil.rmtree, store_dir(base, cred["id"]), True)
            raise

    @staticmethod
    async def _import_backup(client, api: "Api", private_b64: str,
                             progress: ProgressFn = _no_progress) -> tuple[int, int]:
        version = await api.get("/_matrix/client/v3/room_keys/version")
        MK.backup_check(private_b64, version)
        keys = await api.get("/_matrix/client/v3/room_keys/keys?version=" + urllib.parse.quote(str(version["version"])))
        sessions, bad = await asyncio.to_thread(MK.backup_sessions, private_b64, keys)
        progress("keys", 0, len(sessions))
        imported, failed = await asyncio.to_thread(import_sessions, client.olm.store, client.olm, sessions, progress)
        return imported, failed + bad

    async def check(self, user_id: str, cred: dict, session, save: SaveFn) -> dict:
        """Prüfung für die Seite „Zugänge“: gesperrt (kein Fehler) oder ``whoami`` mit frischem Token.

        Fehlen die Pakete für die Verschlüsselung, ist das der Befund – auch gesperrt, denn Entsperren hilft dann nicht."""
        if not await asyncio.to_thread(encryption_available):
            return {"ok": False, "message": E2E_MISSING}
        if not self.unlocked(user_id, cred["id"]):
            return {"ok": True, "message": "Gesperrt – zum Prüfen entsperren", "locked": True}
        token = await self._tokens(user_id, cred, session, save)
        who = await Api(session, cred["fields"]["url"], token).get("/_matrix/client/v3/account/whoami")
        f = cred.get("fields") or {}
        if who.get("user_id") != f.get("user_id") or who.get("device_id") not in (None, f.get("device_id")):
            return {"ok": False, "message": "Der Server meldet ein anderes Konto oder Gerät – bitte neu verbinden."}
        return {"ok": True, "message": f"Angemeldet als {who.get('user_id')}, Gerät {f.get('device_id')}"}


class Api:
    """Die wenigen Client-Server-Aufrufe, die matrix-nio nicht hat. Token im Header, keine Weiterleitungen."""

    def __init__(self, session, base: str, token: str) -> None:
        self.session, self.base, self.token = session, base.rstrip("/"), token

    async def _call(self, method: str, path: str, body: dict | None = None, ok404: bool = False) -> dict:
        async with self.session.request(method, self.base + path, json=body, allow_redirects=False, timeout=TIMEOUT,
                                        headers={"Authorization": f"Bearer {self.token}"}) as r:
            try:
                data = await r.json(content_type=None)
            except ValueError:
                data = {}
            if r.status == 404 and ok404:
                return {}
            if r.status != 200:
                err = (data or {}).get("error") or (data or {}).get("errcode") or ""
                raise MatrixError(f"Matrix-Server: HTTP {r.status}{' – ' + str(err)[:200] if err else ''}")
            return data if isinstance(data, dict) else {}

    async def get(self, path: str, ok404: bool = False) -> dict:
        return await self._call("GET", path, ok404=ok404)

    async def account_data(self, user_id: str) -> dict:
        """Die Account-Data-Einträge für Secret Storage (fehlende bleiben weg)."""
        u = urllib.parse.quote(user_id)
        out: dict = {}
        for typ in ("m.secret_storage.default_key", MK.SECRET_SELF_SIGNING, MK.SECRET_BACKUP):
            out[typ] = await self.get(f"/_matrix/client/v3/user/{u}/account_data/{typ}", ok404=True)
        kid = (out.get("m.secret_storage.default_key") or {}).get("key")
        if kid:
            out[f"m.secret_storage.key.{kid}"] = await self.get(
                f"/_matrix/client/v3/user/{u}/account_data/m.secret_storage.key.{urllib.parse.quote(str(kid))}", ok404=True)
        return {k: v for k, v in out.items() if v}

    async def set_device_name(self, device_id: str, name: str) -> bool:
        """Anzeigename des Geräts (Element: Sitzungen). Nur Zugabe – Fehler werden nicht gemeldet."""
        try:
            await self._call("PUT", f"/_matrix/client/v3/devices/{urllib.parse.quote(device_id)}", {"display_name": name})
            return True
        except (MatrixError, OSError, asyncio.TimeoutError):
            return False

    async def joined_members(self, room_id: str) -> dict:
        """Mitglieder (beigetreten) mit Anzeigename – vollständig, auch wenn der Abgleich nur einen Teil kennt."""
        return (await self.get(f"/_matrix/client/v3/rooms/{urllib.parse.quote(room_id)}/joined_members")).get("joined") or {}

    async def power_levels(self, room_id: str) -> dict:
        return await self.get(f"/_matrix/client/v3/rooms/{urllib.parse.quote(room_id)}/state/m.room.power_levels/",
                              ok404=True)

    async def direct_rooms(self, user_id: str) -> set[str]:
        """Räume, die das Konto als Direktchat führt (Account-Data m.direct)."""
        d = await self.get(f"/_matrix/client/v3/user/{urllib.parse.quote(user_id)}/account_data/m.direct", ok404=True)
        return {r for rooms in d.values() if isinstance(rooms, list) for r in rooms if isinstance(r, str)}

    async def event_before(self, room_id: str, ts_ms: int) -> str | None:
        """Letztes Ereignis vor einem Zeitpunkt (Matrix 1.6, timestamp_to_event) – None, wenn der Server es nicht kann."""
        try:
            d = await self.get(f"/_matrix/client/v1/rooms/{urllib.parse.quote(room_id)}/timestamp_to_event?ts={int(ts_ms)}&dir=b")
        except MatrixError:
            return None
        return d.get("event_id") or None

    async def keys_query(self, user_id: str) -> dict:
        return await self._call("POST", "/_matrix/client/v3/keys/query", {"device_keys": {user_id: []}})

    async def upload_signatures(self, body: dict) -> None:
        res = await self._call("POST", "/_matrix/client/v3/keys/signatures/upload", body)
        if res.get("failures"):
            raise MatrixError("Der Server hat die Kreuzsignierung des LLMitMir-Geräts abgelehnt.")



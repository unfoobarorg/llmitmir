"""Schreibstil lernen: Texte sammeln, in Stufen auswerten, Profil als Skill speichern (ADR 0015).

Ablauf im Chat (geführt durch die Beschreibungen der Werkzeuge):
1. ``style_collect`` – je Quelle einmal (gesendete Mails eines Zugangs, Dateien, Nextcloud-Ordner, eingefügter Text).
   Die Rohtexte bleiben im Arbeitsspeicher dieses Chats (nie auf der Platte, nie beim Modell); das Modell bekommt
   nur Menge und geschätzten Aufwand.
2. Das Modell nennt der Person Menge und Kosten und fragt, ob es losgehen soll.
3. ``style_analyze`` – wertet die Texte stapelweise je Textart aus und führt sie zu einem Profil zusammen, dazu drei
   Probetexte. Die Person bewertet sie, das Modell schärft das Profil nach.
4. ``style_profile_save`` – Änderungskarte, nach Bestätigung persönlicher Skill „Mein Schreibstil“, nur für interne
   Modelle. Danach sind die gesammelten Rohtexte weg.

Alles nur mit internen Modellen und nicht in geplanten Aufgaben.
"""
from __future__ import annotations

import asyncio
import time
from datetime import datetime, timedelta

from .. import changes as CH
from .. import datalock as DL
from .. import mailbox as MB
from .. import manage as M
from .. import styleprofile as SP
from . import Tool, obj, register
from . import mail as ML
from . import mail_ews as EW

BUFFER_TTL = 2 * 3600       # gesammelte Texte verfallen nach zwei Stunden
CONCURRENCY = 3             # gleichzeitige Modellaufrufe beim Auswerten

# (Person, Chat) -> {"items": [{text, quelle}], "ts": …, "draft": Profil}; nur im Arbeitsspeicher
_BUFFER: dict[tuple[str, str], dict] = {}


def enabled(cfg: dict) -> bool:
    """Admin-Schalter „Schreibstil lernen“ (Standard an)."""
    return (cfg.get("messages") or {}).get("style", True) is not False


def _key(ctx) -> tuple[str, str]:
    return ctx.user_id, ctx.files_id


def _buffer(ctx) -> dict:
    now = time.time()
    for k in [k for k, v in _BUFFER.items() if now - v["ts"] > BUFFER_TTL]:
        _BUFFER.pop(k, None)
    return _BUFFER.setdefault(_key(ctx), {"items": [], "ts": now, "draft": None})


def drop(user_id: str, chat_id: str) -> None:
    """Gesammelte Texte eines Chats verwerfen (nach dem Speichern, beim Löschen des Chats)."""
    _BUFFER.pop((user_id, chat_id), None)


def _guard(ctx) -> None:
    if not enabled(ctx.manager.config.data):
        raise ValueError("Der Admin hat „Schreibstil lernen“ in dieser Installation ausgeschaltet.")
    if ctx.task is not None:
        raise ValueError("Den Schreibstil lernt LLMitMir nur im Chat mit der Person, nicht in geplanten Aufgaben.")
    if ctx.external:
        raise ValueError("Den Schreibstil lernt LLMitMir nur mit internen Modellen – bitte im Chat ein internes Modell "
                         "wählen.")


def _model(ctx) -> str:
    """Das Modell des Chats, wenn es intern ist, sonst das interne Standardmodell."""
    m = ctx.manager
    cur = ctx.chat.get("model") or ""
    if cur and not m.is_external(cur):
        return cur
    return m.default_model(ctx.user_id, "chat")


# ------------------------------------------------------------------ Sammeln

async def _mails_imap(acc: dict, since: str, limit: int) -> list[str]:
    def work():
        with ML._box(acc) as box:
            sent = MB.find_special(box.folders(), "\\Sent", MB.SENT_NAMES)
            if not sent:
                raise ML.MailError("Kein Ordner für gesendete Mails gefunden.")
            crit, literal = MB.search_criteria(None, None, since, None, False)
            _total, rows = box.search(sent, crit, literal, limit)
            out = []
            for r in rows:
                try:
                    out.append(MB.parse_message(box.fetch(sent, str(r["uid"])))["text"])
                except Exception:  # noqa: BLE001 – eine kaputte Mail soll das Sammeln nicht abbrechen
                    continue
            return out

    return await asyncio.to_thread(work)


async def _mails_ews(ctx, cred: dict, since: str, limit: int) -> list[str]:
    folder = await EW._folder_id(ctx, cred, "gesendet")
    _out, rows = await EW._find_fresh(ctx, cred, folder, {"von": since}, limit)
    # Je 10 Mails ein Aufruf, und nur der neue Teil – also genau das, was die Person selbst geschrieben hat
    texts = []
    uids = [r["uid"] for r in rows[:limit] if r.get("uid")]
    for i in range(0, len(uids), 10):
        try:
            got = await EW._texts(ctx, cred, uids[i:i + 10])
        except EW.MailEwsBusy:
            break  # Exchange bremst: mit den schon gelesenen Mails weiterarbeiten
        except Exception:  # noqa: BLE001
            continue
        texts += [str(r.get("text") or "") for r in got if not r.get("fehler") and r.get("text")]
    return texts


async def _collect_mail(ctx, a: dict) -> list[dict]:
    acc = ML._account(ctx, a.get("zugang", ""))
    limit = max(1, min(int(a.get("anzahl") or SP.MAX_MAILS), SP.MAX_MAILS))
    months = max(1, min(int(a.get("monate") or SP.DEFAULT_MONTHS), SP.MAX_MONTHS))
    since = (datetime.now() - timedelta(days=round(months * 30.4))).strftime("%Y-%m-%d")
    texts = await (_mails_ews(ctx, acc["cred"], since, limit) if acc["ews"] else _mails_imap(acc, since, limit))
    return [{"text": t, "quelle": "mail"} for t in texts]


async def _collect_files(ctx, a: dict) -> list[dict]:
    from .files import extract_document

    out = []
    for name in (a.get("dateien") or [])[:200]:
        data = await ctx.store.async_read_file("chat", ctx.files_id, str(name))
        text = await extract_document(ctx, str(name).rsplit("/", 1)[-1], data, bild=False,
                                      source={"scope": "chat", "owner": ctx.files_id, "name": str(name)})
        if not str(text).startswith("Fehler"):
            out.append({"text": str(text), "quelle": "datei"})
    return out


async def _collect_nextcloud(ctx, a: dict) -> list[dict]:
    from .dav import dav_list, dav_read

    listing = await dav_list(ctx, {"zugang": a.get("zugang"), "pfad": a.get("pfad") or "", "tiefe": a.get("tiefe") or 2})
    if isinstance(listing, str):
        raise ValueError(listing.removeprefix("Fehler: "))
    files = [e for e in listing.get("eintraege") or [] if not e.get("ordner")
             and e["pfad"].lower().rsplit(".", 1)[-1] in ("txt", "md", "docx", "pdf", "html", "htm", "rtf", "odt")]
    out = []
    for e in files[:100]:
        text = await dav_read(ctx, {"zugang": a.get("zugang"), "pfad": e["pfad"], "bild": False})
        if isinstance(text, str) and not text.startswith("Fehler"):
            out.append({"text": text, "quelle": "nextcloud"})
    return out


async def _collect_matrix(ctx, a: dict) -> list[dict]:
    """Eigene Nachrichten aus den freigegebenen Räumen eines Matrix-Zugangs (Q23): nur entsperrt, nur was die Person selbst
    geschrieben hat, rückwärts bis zum Anfang des Zeitraums. Ältere verschlüsselte Nachrichten liest LLMitMir nur, wenn
    beim Einrichten der Sicherheitsschlüssel eingegeben wurde (Schlüsselsicherung)."""
    from .. import matrix_client as MX
    from . import matrix as MT

    cred, client = await MT._open(ctx, a.get("zugang", ""))  # prüft zuerst die Verschlüsselungspakete (matrix_client)
    from nio import RoomMessagesResponse
    rooms = [r for r in MX.allowed_rooms(cred) if r["id"] in (client.rooms or {})]
    if a.get("raum"):
        rooms = [MX.resolve_room(str(a["raum"]), cred, MT._names(client))]
    if not rooms:
        raise ValueError(f"Im Matrix-Zugang „{cred['name']}“ ist noch kein Raum freigegeben.")
    months = max(1, min(int(a.get("monate") or SP.DEFAULT_MONTHS), SP.MAX_MONTHS))
    since_ms = int((time.time() - months * 30.4 * 86400) * 1000)
    limit = max(1, min(int(a.get("anzahl") or SP.MAX_MATRIX), SP.MAX_MATRIX))
    texts: list[str] = []
    for r in rooms:
        start, pages = "", 0
        while len(texts) < limit and pages < 30:
            resp = await client.room_messages(r["id"], start=start, limit=100)
            if not isinstance(resp, RoomMessagesResponse):
                break
            pages += 1
            events = [dict(getattr(ev, "source", None) or {}) for ev in resp.chunk]
            texts += SP.own_matrix_texts(events, client.user_id)
            old = any(int(e.get("origin_server_ts") or 0) < since_ms for e in events)
            start = resp.end or ""
            if old or not start or not resp.chunk:
                break
    return [{"text": tx, "quelle": "matrix"} for tx in texts[:limit]]


async def style_collect(ctx, a: dict):
    try:
        _guard(ctx)
        quelle = str(a.get("quelle") or "")
        if quelle == "mail":
            items = await _collect_mail(ctx, a)
        elif quelle == "matrix":
            items = await _collect_matrix(ctx, a)
        elif quelle == "datei":
            items = await _collect_files(ctx, a)
        elif quelle == "nextcloud":
            items = await _collect_nextcloud(ctx, a)
        elif quelle == "text":
            items = [{"text": str(a.get("text") or ""), "quelle": "text"}]
        else:
            return f"Fehler: quelle muss eine von {', '.join(SP.SOURCES)} sein"
    except (ValueError, LookupError, ML.MailError, MB.ReadOnly, EW.MailEwsError, PermissionError) as e:
        return f"Fehler: {e}"
    except OSError as e:
        return f"Fehler: Keine Verbindung ({type(e).__name__}: {e})"
    except Exception as e:  # noqa: BLE001 – Matrix: gesperrt, kein Mitglied, Fehler aus matrix-nio
        mod = type(e).__module__
        if mod.split(".")[-1] in ("matrix_client", "matrix_vault", "matrix_auth", "matrix_keys") or mod.startswith("nio"):
            return f"Fehler: {e}"
        raise
    buf = _buffer(ctx)
    buf["items"] += items
    buf["ts"] = time.time()
    samples = SP.prepare(buf["items"])
    return {"neu_gelesen": len(items), "gesamt": SP.stats(samples),
            "hinweis": "Die Texte selbst bekommst du nicht zu sehen. Nenne der Person Menge, Modellaufrufe und "
                       "geschätzte Token und frage, ob du mit style_analyze auswerten sollst."}


# ------------------------------------------------------------------ Auswerten

async def style_analyze(ctx, a: dict):
    try:
        _guard(ctx)
    except ValueError as e:
        return f"Fehler: {e}"
    buf = _buffer(ctx)
    samples = SP.prepare(buf["items"])
    plan = SP.batches(samples)
    old = SP.find_profile(ctx.store.meta["skills"])
    obs = [o["text"] for o in SP.observations(old)]
    model, hint = _model(ctx), str(a.get("hinweise") or "")
    if not plan:
        if old is None or not (obs or hint.strip()):
            return "Fehler: Noch keine brauchbaren Texte – zuerst mit style_collect Quellen sammeln."
        # Nachschärfen ohne neue Texte: vorhandenes Profil plus Beobachtungen aus Korrekturen bzw. Hinweise der Person
        return await _finish(ctx, buf, model, [("bestehendes Profil", {"profil": old.get("body") or ""})], hint, obs, 0)
    sem = asyncio.Semaphore(CONCURRENCY)
    done = 0

    async def one(kind: str, texts: list[str]):
        nonlocal done
        async with sem:
            text = await ctx.manager.complete(ctx.user_id, model, SP.batch_messages(kind, texts, hint))
        done += 1
        await ctx.manager._status(ctx.run, "tool", {"tool": "style_analyze", "icon": "mdi:draw-pen", "args": {},
                                                    "label": f"Schreibstil lernen ({done}/{len(plan)})"})
        return kind, SP.clean_partial(SP.parse_json(text))

    partials = [p for p in await asyncio.gather(*(one(k, t) for k, t in plan)) if any(p[1].values())]
    if not partials:
        return "Fehler: Das Modell hat keine verwertbare Stilbeschreibung geliefert – bitte noch einmal versuchen."
    return await _finish(ctx, buf, model, partials, hint, obs, sum(len(t) for _k, t in plan))


async def _finish(ctx, buf: dict, model: str, partials: list, hint: str, obs: list[str], count: int):
    """Zusammenführen, Probetexte schreiben, Chat sperren – gemeinsam für Lernen und Nachschärfen."""
    profile = SP.clean_profile(SP.parse_json(await ctx.manager.complete(ctx.user_id, model,
                                                                       SP.merge_messages(partials, hint, obs))))
    if SP.empty(profile):
        return "Fehler: Zusammenführen hat kein Profil ergeben – bitte noch einmal versuchen."
    samples_out = SP.clean_samples(SP.parse_json(await ctx.manager.complete(ctx.user_id, model,
                                                                           SP.samples_messages(profile))))
    buf["draft"] = profile
    # Profil und Probetexte stehen jetzt im Verlauf: der Chat ist für externe Modelle gesperrt wie nach skill_load
    await ctx.manager.mark_internal(ctx.store, ctx.chat, [(DL.KIND_SKILL, SP.PROFILE_NAME)])
    return {"profil": profile, "probetexte": samples_out, "texte_ausgewertet": count,
            "hinweis": "Zeige der Person die Probetexte und frage, was passt und was nicht (z. B. zu förmlich, zu lang). "
                       "Schärfe das Profil danach selbst nach und speichere es mit style_profile_save – sie bestätigt "
                       "die Änderungskarte."}


# ------------------------------------------------------------------ Speichern

def _plan(ctx, a: dict) -> tuple[dict | None, dict]:
    _guard(ctx)
    raw = a.get("profil") if isinstance(a.get("profil"), dict) else (_buffer(ctx).get("draft") or {})
    profile = SP.clean_profile(raw)
    if SP.empty(profile):
        raise ValueError("Kein Profil – zuerst style_analyze ausführen oder profil angeben.")
    old = SP.find_profile(ctx.store.meta["skills"])
    return old, SP.skill_record(profile, old)


async def style_profile_save_preview(ctx, a: dict) -> dict:
    old, new = _plan(ctx, a)
    ch = CH.build("skill", new["name"], CH.skill_fields(old, ctx.store.meta), CH.skill_fields(new, ctx.store.meta))
    if not ch["felder"]:
        raise ValueError("Keine Änderung – das Stilprofil ist schon so.")
    return ch


async def style_profile_save(ctx, a: dict):
    ch = await style_profile_save_preview(ctx, a)
    old, new = _plan(ctx, a)
    skill = await M.save_skill(ctx.manager, ctx.user_id, ctx.store, new)
    if old is not None and SP.observations(old):  # die Beobachtungen stecken jetzt im Profil
        skill[SP.OBS_KEY] = []
        await ctx.store.async_save_meta()
    drop(ctx.user_id, ctx.files_id)
    return CH.summary(ch) + " Die gesammelten Texte sind verworfen."


_INTERNAL = (" Nur mit internen Modellen, nicht in geplanten Aufgaben.")
register(Tool("style_collect", "llmitmir",
              "Schreibstil lernen, Schritt 1: Sammelt eigene Texte der Person aus einer Quelle (je Aufruf eine): "
              "quelle=mail (gesendete Mails eines Zugangs, nur der eigene Text, bis 300 Mails aus 12 Monaten), matrix "
              "(eigene Nachrichten aus den freigegebenen Räumen eines Matrix-Zugangs, bis 500, nur entsperrt), datei "
              "(Dateien aus dem Arbeitsbereich), nextcloud (Ordner eines Nextcloud-Zugangs), text (eingefügter Text). "
              "Die Texte bleiben bei LLMitMir; du bekommst Menge und geschätzten Aufwand. Eigene Prompts an LLMitMir "
              "sind keine Quelle." + _INTERNAL,
              obj({"quelle": {"type": "string", "enum": list(SP.SOURCES)},
                   "zugang": {"type": "string", "description": "bei mail, matrix und nextcloud: Name des Zugangs"},
                   "raum": {"type": "string", "description": "matrix: nur dieser freigegebene Raum (sonst alle)"},
                   "anzahl": {"type": "integer", "description": "mail: höchstens so viele (1–300, Standard 300); matrix: 1–500"},
                   "monate": {"type": "integer", "description": "mail, matrix: Zeitraum in Monaten (1–24, Standard 12)"},
                   "dateien": {"type": "array", "items": {"type": "string"}, "description": "datei: Dateinamen"},
                   "pfad": {"type": "string", "description": "nextcloud: Ordner"},
                   "tiefe": {"type": "integer", "description": "nextcloud: Unterordner-Tiefe (1–4, Standard 2)"},
                   "text": {"type": "string", "description": "text: der eingefügte Text"}}, ["quelle"]),
              style_collect, label="Texte für den Schreibstil sammeln", icon="mdi:text-box-search-outline"))
register(Tool("style_analyze", "llmitmir",
              "Schreibstil lernen, Schritt 2: Wertet die gesammelten Texte in Stufen aus (je Textart, dann "
              "zusammengeführt) und liefert ein Profil und drei Probetexte. Vorher Menge und Kosten nennen und die "
              "Person fragen. Ohne gesammelte Texte schärft es das vorhandene Profil mit den Beobachtungen aus "
              "Korrekturen und den hinweise nach." + _INTERNAL,
              obj({"hinweise": {"type": "string", "description": "was die Person selbst über ihren Stil sagt"}}),
              style_analyze, label="Schreibstil auswerten", icon="mdi:draw-pen"))
register(Tool("style_profile_save", "llmitmir",
              "Schreibstil lernen, Schritt 3: Speichert das Profil als persönlichen Skill „Mein Schreibstil“ (nur für "
              "interne Modelle). Die Person bestätigt die Änderungskarte. Ohne profil gilt das Ergebnis von "
              "style_analyze; mit profil deine nachgeschärfte Fassung {allgemein: [...], abschnitte: {foermlich|"
              "kollegial|chat|doku: {regeln: [...], beispiele: [...]}}} – ohne Namen und Inhalte Dritter." + _INTERNAL,
              obj({"profil": {"type": "object"}}),
              style_profile_save, write=True, preview=style_profile_save_preview, label="Schreibstil speichern",
              icon="mdi:account-edit-outline"))


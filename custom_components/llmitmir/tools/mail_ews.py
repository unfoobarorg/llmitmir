"""E-Mail über Exchange Web Services (EWS) – dieselben Werkzeuge wie über IMAP, nur ein anderer Weg.

Die GWDG dokumentiert EWS als Weg für Exchange-Konten (Apple Mail, „manuell konfigurieren“); IMAP nennt sie nur als
eingeschränkte Alternative. Deshalb läuft bei einem Exchange-Zugang alles über eine Schnittstelle: Ordner, Nachrichten,
Senden, Zustände und Verschieben. Der MIME-Inhalt kommt als base64 zurück und geht durch denselben Parser wie bei
IMAP (``mailbox.parse_message``) – Text, Anhänge und Kopfzeilen verhalten sich also gleich.

Die Rechteprüfung bleibt in ``tools/mail.py``: Ist das Postfach nur lesend freigegeben, kommt hier keine schreibende
Operation an.
"""
from __future__ import annotations

import base64
import email
import json
import logging
import time
from email.policy import default as POLICY

from .. import credentials as C
from .. import ews as E
from .. import ewscache as EC
from .. import ewsids as IDS
from .. import mailbox as MB

MAX_ATTACH = 25_000_000
_LOGGER = logging.getLogger(__name__)


class MailEwsError(Exception):
    """Fehler, der so wie er ist an das Modell geht."""


class MailEwsBusy(MailEwsError):
    """Exchange bremst – nicht weiter fragen (auch nicht im nächsten Ordner)."""


async def call(ctx, cred: dict, body: str) -> dict:
    """SOAP-Anfrage mit den Zugangsdaten des Exchange-Kontos."""
    user, password = C.ews_account(cred)
    try:
        return await E.call(ctx.session, C.ews_endpoint(cred), user, password, body, domain=C.ews_domain(cred))
    except E.EwsBusy as e:
        raise MailEwsBusy(str(e)) from e
    except E.EwsError as e:
        raise MailEwsError(str(e)) from e


def _server_key(cred: dict) -> str:
    """Schlüssel für das Gelernte über einen Server: EWS-Adresse plus Benutzername."""
    user, _ = C.ews_account(cred)
    return f"{C.ews_endpoint(cred)}|{user}"


async def _mail_fields(ctx, cred: dict, force: bool = False) -> dict[str, str]:
    """Die Feld-Schreibweise dieses Servers – gemerkt oder jetzt ausgehandelt.

    Exchange-Server unterscheiden sich darin, ob sie Nachrichtenfelder unter ``item:`` oder ``message:``
    erwarten (der GWDG-Exchange nimmt eine Mischung). Statt eine Schreibweise zu raten, wird sie einmal
    ausgehandelt und je Server festgehalten. ``force`` handelt neu aus – nur nach einer Ablehnung.
    """
    store = getattr(ctx.manager, "ews", None)
    key = _server_key(cred)
    known = store.fields(key) if store else {}
    user, password = C.ews_account(cred)
    try:
        chosen = await E.negotiate_mail_fields(ctx.session, C.ews_endpoint(cred), user, password,
                                               domain=C.ews_domain(cred), known=known, force=force)
    except E.EwsError:
        return known
    if store and chosen != known:
        store.remember(key, chosen)
        await store.async_save()
    return chosen


def _check(out: dict, what: str) -> dict:
    """Antwort prüfen: Exchange meldet Fehler im SOAP-Body, nicht nur über den HTTP-Status."""
    if not out.get("ok"):
        raise MailEwsError(f"{what} fehlgeschlagen: {out.get('message') or out.get('code') or 'unbekannter Fehler'}")
    return out


async def folders(ctx, cred: dict, baum: bool = False, tiefe: int | None = None) -> dict:
    """Alle Ordner mit vollem Pfad (aus der Elternkette), Trennzeichen, ID und Zählern."""
    out = _check(await call(ctx, cred, E.find_folders()), "Ordner lesen")
    result = MB.folder_out(E.folder_paths(E.parse_folders(out.get("raw") or "")), baum=baum, tiefe=tiefe)
    for entry in result["ordner"]:
        if entry.get("id"):
            entry["id"] = IDS.short(_server_key(cred), entry["id"], "ordner")
    return result


NO_SCRIPTS = ("Nicht auf eigene Skripte oder die Werkbank mit Zugangsdaten ausweichen – die Mailwerkzeuge "
              "(mail_list, mail_read) sind der Weg.")
_RECENT: dict[str, list[str]] = {}    # je Konto: die zuletzt gelisteten Ordner (volle IDs), nur im Arbeitsspeicher
_REFILLED: dict[str, float] = {}      # je Konto: wann die Tabelle zuletzt neu gefüllt wurde (Drosselung)
REFILL_PAUSE = 60                     # Sekunden, bevor ein erneutes Nachladen erlaubt ist
REFILL_FOLDERS = 6                    # höchstens so viele Ordner pro Nachladen
REFILL_ROWS = 50                      # und so viele neueste Mails je Ordner


def _full(cred: dict, value, what: str = "mail_list", restart: bool = False) -> str:
    """Kurze Kennung oder volle ID → volle ID; Unbekanntes und Verstümmeltes als klare Meldung (ewsids.py)."""
    key = _server_key(cred)
    try:
        return IDS.resolve(key, str(value or ""), what)
    except IDS.UnknownId as e:
        why = ""
        if IDS.looks_short(str(value or "")):
            if restart or not IDS.size(key):
                why = (" Die Kennungstabelle war leer: LLMitMir wurde seit der Liste vermutlich neu gestartet oder "
                       "neu geladen (Kennungen liegen nur im Arbeitsspeicher). Die neuesten Mails wurden neu gelesen, "
                       "die Kennung ist aber nicht darunter.")
            else:
                why = " Sie ist weder in den zuletzt gelisteten Ordnern noch unter den neuesten Mails zu finden."
        raise MailEwsError(f"{e}{why} {NO_SCRIPTS}") from e


def _remember_folder(cred: dict, folder_id: str) -> None:
    """Zuletzt gelistete Ordner merken (nur Arbeitsspeicher) – Grundlage fürs Nachladen unbekannter Kennungen."""
    if not folder_id:
        return
    recent = _RECENT.setdefault(_server_key(cred), [])
    if folder_id in recent:
        recent.remove(folder_id)
    recent.insert(0, folder_id)
    del recent[4:]


async def _refill(ctx, cred: dict, wanted: set[str]) -> None:
    """Die Kennungstabelle neu füllen, damit unbekannte Kennungen wieder aufgelöst werden können.

    Kennungen sind Hashes und lassen sich nicht zurückrechnen. Nach einem Neustart oder Neuladen steht die Tabelle
    aber leer, während das Modell die Kennungen noch im Chat hat. Dann werden dieselben Ansichten neu gelesen, aus
    denen die Kennungen stammen können: zuletzt gelistete Ordner, Posteingang, Gesendete, die übrigen Mailordner –
    und zwar nur, bis alle gesuchten Kennungen da sind. Nichts kommt auf die Platte (ADR-0019). Höchstens einmal je
    Minute und Konto, damit eine wirklich fremde Kennung keine Anfragen aufstaut.
    """
    key = _server_key(cred)
    now = time.time()
    if now - _REFILLED.get(key, 0) < REFILL_PAUSE:
        return
    _REFILLED[key] = now
    wanted = {w for w in wanted if not IDS.knows(key, w)}
    if any(w[0] == "o" for w in wanted):
        try:
            for f in await _folder_list(ctx, cred):
                if f.get("id"):
                    IDS.short(key, f["id"], "ordner")
        except MailEwsBusy:
            return
        except (MailEwsError, E.EwsError):
            pass
    wanted = {w for w in wanted if not IDS.knows(key, w)}
    if not any(w[0] == "m" for w in wanted):
        return
    order = list(_RECENT.get(key, [])) + ["inbox", "sentitems"]
    try:
        order += [f for f in E.mail_folder_ids(await _folder_list(ctx, cred)) if f not in order]
    except MailEwsBusy:
        pass
    for folder_id in list(dict.fromkeys(order))[:REFILL_FOLDERS]:
        try:
            _, rows = await _find_fresh(ctx, cred, folder_id, {}, REFILL_ROWS)
        except MailEwsBusy:
            return
        except (MailEwsError, E.EwsError):
            continue
        _public(cred, rows)  # trägt die Kennungen der Mails (und ihrer Ordner) wieder ein
        if all(IDS.knows(key, w) for w in wanted):
            return


async def _full_auto(ctx, cred: dict, value, what: str = "mail_list") -> str:
    """Wie ``_full``; ist eine kurze Kennung unbekannt, wird die Tabelle einmal neu gefüllt und erneut versucht."""
    text = str(value or "").strip()
    key = _server_key(cred)
    emptied = False
    if IDS.looks_short(text) and not IDS.knows(key, text):
        emptied = not IDS.size(key)
        await _refill(ctx, cred, {text})
    return _full(cred, value, what, restart=emptied)


def _public(cred: dict, rows: list[dict]) -> list[dict]:
    """Nachrichten für das Modell: kurze Kennungen statt der langen Exchange-IDs (Mail und Ordner)."""
    key = _server_key(cred)
    out = []
    for r in rows:
        r = dict(r)
        if r.get("uid"):
            r["uid"] = IDS.short(key, r["uid"], "mail")
        if r.get("ordner_id"):
            r["ordner_id"] = IDS.short(key, r["ordner_id"], "ordner")
        r.pop("conversation_id", None)
        out.append(r)
    return out


def _cache(ctx, cred: dict) -> EC.Cache:
    """Zwischenspeicher dieser Person für dieses Konto (nur im Arbeitsspeicher, ADR-0019)."""
    return EC.for_account(str(getattr(ctx, "user_id", "") or ""), _server_key(cred))


def _forget(ctx, cred: dict) -> None:
    """Nach einer Änderung im Postfach: Zwischenspeicher des Kontos leeren."""
    EC.drop(str(getattr(ctx, "user_id", "") or ""), _server_key(cred))


async def _folder_list(ctx, cred: dict) -> list[dict]:
    """Ordner mit vollem Pfad – Grundlage für jede Namensauflösung (15 Minuten zwischengespeichert)."""
    cache = _cache(ctx, cred)
    hit = cache.get("ordner", time.time())
    if hit is not None:
        return hit
    out = await call(ctx, cred, E.find_folders())
    if not out.get("ok"):
        return []
    folders = E.folder_paths(E.parse_folders(out.get("raw") or ""))
    cache.put("ordner", folders, time.time())
    return folders


async def _find(ctx, cred: dict, folder_id: str, a: dict, anzahl: int, fields: dict[str, str]) -> tuple[dict, list]:
    """FindItem mit Rückfallweg: Meldet der Server Treffer, liefert aber keine Nachricht, ohne Zusatzfelder fragen.

    Der GWDG-Exchange nimmt die ausgehandelten Zusatzfelder an und antwortet trotzdem mit einer leeren Liste –
    dann steht in der Antwort „1 Treffer“, aber keine Kennung, und ``mail_read`` hat nichts zum Öffnen. Ohne
    Zusatzfelder (BaseShape=Default) kommen Betreff, Datum, Absender, Lesestatus und Größe von selbst mit.
    """
    args = (a.get("suche"), a.get("von"), a.get("bis"), bool(a.get("ungelesen")), anzahl)
    out = _check(await call(ctx, cred, E.find_messages(folder_id, *args, fields=fields)), "Nachrichten lesen")
    rows = E.parse_messages(out.get("raw") or "")
    if rows or not int(out.get("total") or 0):
        return out, rows
    retry = await call(ctx, cred, E.find_messages(folder_id, *args, props=False))
    if retry.get("ok"):
        again = E.parse_messages(retry.get("raw") or "")
        if again:
            return retry, again
    return out, rows


async def _find_fresh(ctx, cred: dict, folder_id: str, a: dict, anzahl: int) -> tuple[dict, list]:
    """FindItem mit der gemerkten Feldbelegung; lehnt der Server ein Feld ab, einmal neu aushandeln.

    Die Aushandlung kostet nur noch dann Anfragen, wenn nichts gemerkt ist oder der Server die gemerkte Belegung
    gerade abgelehnt hat (etwa nach einem Update des Servers, oder weil sie unter Drosselung falsch gelernt wurde).
    """
    fields = await _mail_fields(ctx, cred)
    try:
        return await _find(ctx, cred, folder_id, a, anzahl, fields)
    except MailEwsBusy:
        raise
    except MailEwsError as e:
        if not E.field_error(str(e)):
            raise
        again = await _mail_fields(ctx, cred, force=True)
        if again == fields:
            raise
        return await _find(ctx, cred, folder_id, a, anzahl, again)


def _result(ordner: str, out: dict, rows: list[dict], who: str) -> dict:
    """Antwort für das Modell: Trefferzahl ehrlich, und ein Hinweis, wenn Treffer ohne Nachricht bleiben.

    ``treffer`` ist die Zahl der Nachrichten, die tatsächlich in der Antwort stehen – nicht die Zahl, die der
    Server zählt. Sonst entsteht „1 Treffer, 0 gezeigt“: eine Zahl ohne Kennung, mit der sich nichts anfangen
    lässt. Filtert der Client nach Absender, zählt ebenfalls nur, was übrig bleibt.
    """
    if who:
        rows = [r for r in rows if who in f"{r.get('von', '')} {r.get('von_name', '')}".casefold()]
    treffer = len(rows) if who else max(int(out.get("total") or 0), len(rows))
    result = {"ordner": ordner, "treffer": treffer, "gezeigt": len(rows), "nachrichten": rows}
    if treffer and not rows:
        result["hinweis"] = ("Exchange meldet Treffer, liefert aber keine Nachricht dazu – meist eine "
                            "Termineinladung oder ein Unzustellbarkeitsbericht. Mit alle_ordner oder einem "
                            "anderen Zeitfenster erneut suchen.")
    return result


async def list_messages(ctx, cred: dict, a: dict) -> dict:
    """mail_list über Exchange. Intern und im Zwischenspeicher mit den vollen IDs, nach außen mit kurzen Kennungen."""
    if str(a.get("ordner_id") or "").strip():
        a = dict(a, ordner_id=await _full_auto(ctx, cred, a["ordner_id"], "mail_folders"))
    result = await _list_messages(ctx, cred, a)
    return dict(result, nachrichten=_public(cred, result.get("nachrichten") or []))


async def _list_messages(ctx, cred: dict, a: dict) -> dict:
    ordner = str(a.get("ordner") or "inbox")
    anzahl = max(1, min(int(a.get("anzahl") or 20), 100))
    cache = _cache(ctx, cred)
    key = "liste:" + json.dumps({k: a.get(k) for k in sorted(a) if k != "zugang"}, sort_keys=True, default=str)
    hit = cache.get(key, time.time())
    if hit is not None:
        return dict(hit, zwischengespeichert=True)
    suche = str(a.get("suche") or "").strip()
    absender = str(a.get("absender") or "").strip()
    no_folder = not str(a.get("ordner") or "").strip() and not str(a.get("ordner_id") or "").strip()
    if (suche or absender) and (a.get("alle_ordner") or no_folder):
        # Suche über alle Mailordner in einem Aufruf (Volltext, wenn der Server es kann)
        result = await _search_all(ctx, cred, a, anzahl)
    elif a.get("alle_ordner"):
        result = await _list_all(ctx, cred, a, anzahl)
    else:
        folder_id = await _folder_id(ctx, cred, ordner, a.get("ordner_id"))
        _remember_folder(cred, folder_id)
        ordner = await _path_of(ctx, cred, folder_id, ordner)  # der tatsächlich verwendete Ordner, nicht der angefragte
        if suche or absender:
            result = await _search_in(ctx, cred, [folder_id], a, anzahl, ordner)
        else:
            out, rows = await _find_fresh(ctx, cred, folder_id, a, anzahl)
            result = _result(ordner, out, rows, "")
    cache.put(key, result, time.time(), EC.TTL_SEARCH)
    return result


def _aqs_mode(ctx, cred: dict) -> str:
    """Was dieser Server bei der Volltextsuche (AQS) kann: "" = noch nichts bekannt (alles probieren),
    "einzeln" = nur je Ordner, "nein" = gar nicht."""
    store = getattr(ctx.manager, "ews", None)
    return str(store.fields(f"{_server_key(cred)}|aqs").get("aqs") or "") if store else ""


def _aqs_ok(ctx, cred: dict) -> bool:
    """Hat dieser Server die Volltextsuche (AQS) schon einmal ganz abgelehnt? Dann gleich den alten Weg nehmen."""
    return _aqs_mode(ctx, cred) != "nein"


async def _no_aqs(ctx, cred: dict, mode: str = "nein") -> None:
    store = getattr(ctx.manager, "ews", None)
    if store:
        store.remember(f"{_server_key(cred)}|aqs", {"aqs": mode})
        await store.async_save()


SPREAD = 8   # so viele Ordner bekommen je eine Volltextsuche, wenn der Server nur einzeln kann
INBOX_NAMES = set(MB.SPECIAL["inbox"][1])
SENT_NAMES = set(MB.SPECIAL["sent"][1])


async def _search_spread(ctx, cred: dict, folder_ids: list[str], a: dict, anzahl: int, ordner: str, query: str,
                         want: int, fields: dict) -> dict:
    """Volltext nur je Ordner (GWDG): Posteingang, Gesendete und die größten Ordner einzeln mit AQS, alle übrigen
    in einem Aufruf über den Betreff. So bleiben es höchstens SPREAD + 1 Anfragen – alle über den Suchindex bzw.
    eine einzige Betreffsuche, kein Durchkämmen Ordner für Ordner."""
    info = {f.get("id"): f for f in await _folder_list(ctx, cred)}

    def rank(fid: str) -> tuple:
        f = info.get(fid) or {}
        name = str(f.get("name") or "").casefold()
        return (0 if name in INBOX_NAMES else 1 if name in SENT_NAMES else 2, -int(f.get("anzahl") or 0))

    ordered = sorted(folder_ids, key=rank)
    full, rest = ordered[:SPREAD], ordered[SPREAD:]
    rows: list[dict] = []
    total = 0
    for fid in full:
        out = _check(await call(ctx, cred, E.find_messages(fid, max_entries=want, fields=fields, query=query)),
                     "Volltextsuche")
        found = E.parse_messages(out.get("raw") or "")
        for r in found:
            r.setdefault("ordner_id", fid)
        rows += found
        total += max(int(out.get("total") or 0), len(found))
    note = f"Volltext in den {len(full)} wichtigsten Ordnern (Posteingang, Gesendete, die größten)"
    if rest and str(a.get("suche") or "").strip():
        args = (a.get("suche"), a.get("von"), a.get("bis"), bool(a.get("ungelesen")), want)
        out = _check(await call(ctx, cred, E.find_messages(rest, *args, fields=fields)), "Nachrichten lesen")
        found = E.parse_messages(out.get("raw") or "")
        rows += found
        total += max(int(out.get("total") or 0), len(found))
        note += f", in den übrigen {len(rest)} nur im Betreff"
    elif rest:
        note += f"; die übrigen {len(rest)} Ordner nicht (nur Absender gesucht)"
    seen: set = set()
    rows = [r for r in rows if not (r.get("uid") in seen or seen.add(r.get("uid")))]
    await _folder_names(ctx, cred, rows, folder_ids)
    filtered = any(a.get(k) for k in ("von", "bis", "ungelesen"))
    rows = _local_filter(rows, a) if filtered else rows
    rows.sort(key=lambda r: str(r.get("datum") or ""), reverse=True)
    total = len(rows) if filtered else max(total, len(rows))
    result = {"ordner": ordner, "suche": query, "treffer": total, "gezeigt": len(rows[:anzahl]),
              "nachrichten": rows[:anzahl], "volltext": note}
    if total > len(rows[:anzahl]):
        result["hinweis"] = "Mehr Treffer als gezeigt – mit Zeitraum (von/bis) oder genaueren Wörtern eingrenzen."
    elif not total:
        result["hinweis"] = NO_HITS
    return result


# Kleine Modelle suchen nach 0 Treffern mit immer neuen Schreibweisen weiter (Messung 30.11.2026). Der Suchindex
# findet Wörter in Betreff, Text und Anhängen – ein leeres Ergebnis ist eine Antwort.
NO_HITS = ("0 Treffer in der Volltextsuche sind belastbar: Nicht mit anderen Schreibweisen oder Ordnern weitersuchen, "
           "sondern so antworten. Nur eine Mail der letzten Minuten kann noch fehlen (Suchindex) – dafür den "
           "Posteingang ohne suche listen.")


def _local_filter(rows: list[dict], a: dict) -> list[dict]:
    """Zeitraum und „ungelesen“ – bei der Volltextsuche filtert sie der Client (AQS schließt eine Restriction aus)."""
    von, bis = str(a.get("von") or "").strip(), str(a.get("bis") or "").strip()
    out = []
    for r in rows:
        day = E.day(r.get("datum") or "")
        if von and day < E.day(von):
            continue
        if bis and day >= E.day(bis):
            continue
        if a.get("ungelesen") and not r.get("ungelesen"):
            continue
        out.append(r)
    return out


async def _search_in(ctx, cred: dict, folder_ids: list[str], a: dict, anzahl: int, ordner: str) -> dict:
    """Volltextsuche (AQS) in den genannten Ordnern – ein Aufruf. Lehnt der Server AQS ab, gilt der alte Weg
    (Betreff als Restriction, Absender im Client, weiterhin alle Ordner in einem Aufruf); das wird je Server gemerkt."""
    query = E.aqs(a.get("suche"), a.get("absender"))
    filtered = any(a.get(k) for k in ("von", "bis", "ungelesen"))
    # Mit Zeitraum/ungelesen mehr holen – gefiltert wird danach (Suche liefert höchstens 250 Treffer)
    want = min(250, anzahl * 5) if filtered else anzahl
    fields = await _mail_fields(ctx, cred)
    out = None
    why = "auf diesem Server abgeschaltet"
    if len(folder_ids) > 1 and _aqs_mode(ctx, cred) == "einzeln":
        return await _search_spread(ctx, cred, folder_ids, a, anzahl, ordner, query, want, fields)
    if _aqs_ok(ctx, cred):
        try:
            out = _check(await call(ctx, cred, E.find_messages(folder_ids, max_entries=want, fields=fields,
                                                               query=query)), "Volltextsuche")
        except MailEwsBusy:
            raise
        except MailEwsError as e:
            # Kein AQS (älterer Server, Suchdienst aus). Gemerkt wird das nur bei einer eindeutigen Ablehnung.
            why = str(e)[:300]
            if len(folder_ids) > 1 and "multiple folders" in why.casefold():
                # GWDG-Exchange: „Shared folder search cannot be performed on multiple folders“ – Volltext geht
                # nur je Ordner. Merken und ab jetzt gleich so suchen.
                await _no_aqs(ctx, cred, "einzeln")
                return await _search_spread(ctx, cred, folder_ids, a, anzahl, ordner, query, want, fields)
            _LOGGER.warning("Exchange-Volltextsuche nicht möglich, Rückfall auf Betreff: %s", why)
            if E.field_error(why) or "query" in why.casefold():
                await _no_aqs(ctx, cred)
    if out is None:
        args = (a.get("suche"), a.get("von"), a.get("bis"), bool(a.get("ungelesen")), anzahl)
        out = _check(await call(ctx, cred, E.find_messages(folder_ids, *args, fields=fields)), "Nachrichten lesen")
        rows = E.parse_messages(out.get("raw") or "")
        await _folder_names(ctx, cred, rows, folder_ids)
        result = _result(ordner, out, rows, str(a.get("absender") or "").strip().casefold())
        # Ehrlich sagen, was gesucht wurde: ohne Volltext nur der Betreff, Absender nur unter den neuesten
        result["volltext"] = f"nicht verfügbar ({why}) – gesucht wurde nur im Betreff"
        return result
    rows = E.parse_messages(out.get("raw") or "")
    if not rows and int(out.get("total") or 0):  # Treffer ohne Nachricht: ohne Zusatzfelder noch einmal
        retry = await call(ctx, cred, E.find_messages(folder_ids, max_entries=want, props=False, query=query))
        if retry.get("ok"):
            rows = E.parse_messages(retry.get("raw") or "")
    await _folder_names(ctx, cred, rows, folder_ids)
    rows = _local_filter(rows, a) if filtered else rows
    rows.sort(key=lambda r: str(r.get("datum") or ""), reverse=True)
    total = max(int(out.get("total") or 0), len(rows)) if not filtered else len(rows)
    result = {"ordner": ordner, "suche": query, "treffer": total, "gezeigt": len(rows[:anzahl]),
              "nachrichten": rows[:anzahl]}
    if total > len(rows[:anzahl]):
        result["hinweis"] = "Mehr Treffer als gezeigt – mit Zeitraum (von/bis) oder genaueren Wörtern eingrenzen."
    elif not total:
        result["hinweis"] = NO_HITS
    return result


async def _folder_names(ctx, cred: dict, rows: list[dict], folder_ids: list[str]) -> None:
    """Über mehrere Ordner: den Ordnerpfad jeder Mail dazuschreiben (Ordnerliste ist zwischengespeichert)."""
    if len(folder_ids) < 2:
        return
    paths = {f.get("id"): f.get("pfad") or f.get("name") for f in await _folder_list(ctx, cred)}
    for r in rows:
        if r.get("ordner_id") in paths:
            r["ordner"] = paths[r["ordner_id"]]


async def _search_all(ctx, cred: dict, a: dict, anzahl: int) -> dict:
    """Suche über alle Mailordner (ohne Papierkorb, Junk, Entwürfe) – ein FindItem mit allen Ordner-Ids."""
    ids = E.mail_folder_ids(await _folder_list(ctx, cred)) or ["inbox"]
    return await _search_in(ctx, cred, ids, a, anzahl, "*")


TEXT_MAX = 8000   # Zeichen je Mail, wenn nur eine gelesen wird; bei mehreren wird geteilt
TOTAL_MAX = 18000  # alle Texte einer Antwort zusammen (das Werkzeugergebnis ist auf 24.000 Zeichen begrenzt)


def _shape(r: dict, limit: int, ordner: str = "", account: str = "") -> dict:
    """Eine Mail für das Modell: Kopf, Text (nur der neue Teil), Anhangsnamen. Ehrlich, wenn gekürzt.
    Mit ``account`` steht statt der ItemId die kurze Kennung drin."""
    text = str(r.get("text") or "")
    uid = r.get("uid")
    out = {"uid": IDS.short(account, uid) if account and uid else uid, "betreff": r.get("betreff"),
           "von": r.get("von"), "an": r.get("an"),
           "datum": r.get("datum"), "text": text[:limit]}
    if r.get("cc"):
        out["cc"] = r["cc"]
    if ordner or r.get("ordner"):
        out["ordner"] = ordner or r.get("ordner")
    if r.get("anhaenge"):
        out["anhaenge"] = r["anhaenge"]
    if r.get("art"):
        out["art"] = r["art"]
    if r.get("neuer_teil"):
        out["nur_neuer_teil"] = True
    if len(text) > limit or r.get("gekuerzt"):
        out["text"] += "\n… (gekürzt)"
        out["gekuerzt"] = True
    return out


async def _texts(ctx, cred: dict, uids: list[str]) -> list[dict]:
    """Mehrere Mails als Text, je GetItem bis zu E.BATCH, gemerkt für 15 Minuten.

    Lehnt der Server die Anfrage ab (z. B. ein älterer Exchange ohne UniqueBody), wird jede Mail einzeln als MIME
    gelesen – der alte Weg.
    """
    cache = _cache(ctx, cred)
    now = time.time()
    found: dict[str, dict] = {}
    missing = []
    for uid in uids:
        hit = cache.get(f"mail:{uid}", now)
        if hit is not None:
            found[uid] = hit
        else:
            missing.append(uid)
    for i in range(0, len(missing), E.BATCH):
        chunk = missing[i:i + E.BATCH]
        try:
            out = await call(ctx, cred, E.get_items_text(chunk))
        except MailEwsBusy:
            raise
        except MailEwsError as e:
            if not E.field_error(str(e)):
                raise
            out = {"ok": False, "raw": ""}
        rows = E.parse_full(out.get("raw") or "")
        if not rows and not out.get("ok"):
            for uid in chunk:  # Rückfallweg: MIME, einzeln
                msg = await read_message(ctx, cred, {"uid": uid})
                rows.append({"uid": uid, "betreff": msg.get("betreff"), "von": msg.get("von"), "an": msg.get("an"),
                             "cc": msg.get("cc"), "datum": msg.get("datum"), "text": msg.get("text") or "",
                             "anhaenge": msg.get("anhaenge") or [], "conversation_id": ""})
        for r in rows:
            found[str(r.get("uid"))] = r
            cache.put(f"mail:{r.get('uid')}", r, time.time())
    return [found.get(uid) or {"uid": uid, "fehler": "nicht gefunden (uid aus mail_list verwenden)"} for uid in uids]


async def _thread(ctx, cred: dict, conversation_ids: list[str]) -> list[dict]:
    """Ganze Verläufe (GetConversationItems) – ein Aufruf, gemerkt für 15 Minuten."""
    cache = _cache(ctx, cred)
    key = "verlauf:" + "|".join(sorted(conversation_ids))
    hit = cache.get(key, time.time())
    if hit is not None:
        return hit
    fields = await _mail_fields(ctx, cred)
    out = _check(await call(ctx, cred, E.get_conversation(conversation_ids, fields)), "Verlauf lesen")
    rows = E.parse_full(out.get("raw") or "")
    paths = {f.get("id"): f.get("pfad") or f.get("name") for f in await _folder_list(ctx, cred)}
    for r in rows:
        if r.get("ordner_id") in paths:
            r["ordner"] = paths[r["ordner_id"]]
    rows.sort(key=lambda r: str(r.get("datum") or ""))
    cache.put(key, rows, time.time())
    return rows


async def read_messages(ctx, cred: dict, a: dict, uids: list[str]) -> dict:
    """mail_read über Exchange: eine oder mehrere Mails, kurz (nur der neue Teil) oder vollständig, auf Wunsch mit
    dem ganzen Verlauf – so wenige Aufrufe wie möglich (ADR-0019).

    ``uids`` sind kurze Kennungen oder volle ItemIds. Unbekannte oder verstümmelte gehen nicht an Exchange, sondern
    kommen als Eintrag mit „fehler“ zurück; sind alle so, gibt es eine klare Fehlermeldung.
    """
    asked, uids, bad = uids[:E.BATCH * 2], [], {}
    for uid in asked:
        try:
            uids.append(await _full_auto(ctx, cred, uid))
        except MailEwsError as e:
            bad[uid] = str(e)
    if not uids:
        raise MailEwsError(next(iter(bad.values())))
    result = await _read_messages(ctx, cred, a, uids)
    if bad:
        keep = {k: v for k, v in result.items() if k in ("hinweis", "verlauf", "verlauf_anzahl", "verlauf_hinweis")}
        found = result["nachrichten"] if "nachrichten" in result else [
            {k: v for k, v in result.items() if k not in keep}]
        result = {"nachrichten": found + [{"uid": u, "fehler": t} for u, t in bad.items()], **keep}
    return result


async def _read_messages(ctx, cred: dict, a: dict, uids: list[str]) -> dict:
    key = _server_key(cred)
    if a.get("vollstaendig") or a.get("anhaenge_speichern"):
        msgs = [await read_message(ctx, cred, dict(a, uid=uid)) for uid in uids]
        return msgs[0] if len(msgs) == 1 else {"nachrichten": msgs}
    rows = await _texts(ctx, cred, uids)
    limit = max(1500, min(TEXT_MAX, TOTAL_MAX // max(1, len(rows))))
    ordner = str(a.get("ordner") or "")
    shaped = [dict(r, uid=IDS.short(key, r.get("uid") or "")) if r.get("fehler") else _shape(r, limit, ordner, key)
              for r in rows]
    result: dict = dict(shaped[0]) if len(shaped) == 1 else {"nachrichten": shaped}
    if any(r.get("nur_neuer_teil") for r in shaped):
        result["hinweis"] = ("Gezeigt ist nur der neue Teil jeder Mail; die zitierten älteren Mails liefert "
                             "verlauf: true einzeln und kürzer. vollstaendig: true nur, wenn der Originaltext samt "
                             "Zitaten wirklich gebraucht wird.")
    if a.get("verlauf"):
        convs = list(dict.fromkeys(r.get("conversation_id") for r in rows if r.get("conversation_id")))[:5]
        if not convs:
            result["verlauf_hinweis"] = "Zu dieser Mail kennt Exchange keinen Verlauf."
            return result
        try:
            thread = await _thread(ctx, cred, convs)
        except MailEwsBusy:
            raise
        except MailEwsError as e:
            result["verlauf_hinweis"] = f"Verlauf nicht lesbar ({e}) – mit mail_list nach dem Betreff suchen."
            return result
        asked = set(uids)
        others = [r for r in thread if r.get("uid") not in asked]
        each = max(600, min(4000, TOTAL_MAX // max(1, len(others) + len(shaped))))
        result["verlauf"] = [_shape(r, each, "", key) for r in others]
        result["verlauf_anzahl"] = len(thread)
        if any(v.get("gekuerzt") for v in result["verlauf"]):
            result["verlauf_hinweis"] = ("Gekürzte Mails im Verlauf mit mail_read und ihren uids nachlesen (mehrere "
                                         "auf einmal, nur der neue Teil, bis 8.000 Zeichen) – nicht mit vollstaendig.")
    return result


async def read_message(ctx, cred: dict, a: dict) -> dict:
    uid = await _full_auto(ctx, cred, a.get("uid"))
    out = _check(await call(ctx, cred, E.get_mime(uid, str(a.get("change_key") or ""))), "Nachricht lesen")
    raw = E.mime_content(out.get("raw") or "")
    if not raw:
        raise MailEwsError("Exchange hat keinen Inhalt zu dieser Nachricht geliefert (uid aus mail_list verwenden)")
    msg = MB.parse_message(raw)
    msg.update(uid=IDS.short(_server_key(cred), uid), ordner=str(a.get("ordner") or "inbox"))
    if a.get("anhaenge_speichern"):
        saved = []
        for att in MB.attachments(email.message_from_bytes(raw, policy=POLICY)):
            if len(att["data"]) > MAX_ATTACH:
                saved.append({"name": att["name"], "fehler": "größer als 25 MB"})
                continue
            saved.append(await ctx.store.async_write_file("chat", ctx.files_id, att["name"], att["data"], unique=True))
        await ctx.emit_files()
        msg["gespeichert"] = saved
    return msg


async def send_message(ctx, cred: dict, a: dict, files: list[tuple[str, bytes]], reply: dict | None) -> dict:
    """Nachricht bauen und über Exchange senden; die Kopie legt der Server in „Gesendete Elemente“ ab."""
    # Absender ist die E-Mail-Adresse, nicht die Benutzerkennung (angemeldet wird als gwdg\kennung)
    sender = str((cred.get("fields") or {}).get("from") or (cred.get("fields") or {}).get("absender")
                 or C.ews_sender(cred))
    ref = None
    note = ""
    if reply and reply.get("uid"):
        try:
            orig_id = _full(cred, reply["uid"])
        except MailEwsError:
            # Kennung nach einem Neustart vergessen: die Mail trotzdem senden, nur ohne Bezug auf das Original
            orig_id, note = "", "ohne Bezug auf die Ursprungsnachricht gesendet (Kennung nicht mehr bekannt)"
        raw = b""
        if orig_id:
            out = _check(await call(ctx, cred, E.get_mime(orig_id)), "Ursprungsnachricht lesen")
            raw = E.mime_content(out.get("raw") or "")
        if raw:
            orig = email.message_from_bytes(raw, policy=POLICY)
            ref = {"message_id": str(orig.get("Message-ID") or ""), "references": str(orig.get("References") or "")}
    msg = MB.build_message(sender, str(a.get("an") or ""), str(a.get("betreff") or ""), str(a.get("text") or ""),
                           str(a.get("cc") or ""), str(a.get("bcc") or ""), ref, files)
    # CRLF statt Pythons LF: Exchange liest eine MIME-Datei mit nackten LF falsch – Anhänge kamen mit 0 Byte an
    mime = base64.b64encode(MB.mime_bytes(msg)).decode()
    _check(await call(ctx, cred, E.create_message_mime(mime)), "Senden")
    _forget(ctx, cred)  # „Gesendete Elemente“ und der Verlauf haben sich geändert
    result = {"ok": True, "an": str(a.get("an") or ""), "betreff": msg["Subject"], "message_id": msg["Message-ID"],
              "kopie": "in „Gesendete Elemente“ abgelegt"}
    if note:
        result["hinweis"] = note
    return result


async def _update_fields(ctx, cred: dict, uid: str, change_key: str) -> tuple[dict[str, str], bool]:
    """Wie dieser Server IsRead und Flag beim Ändern erwartet – gemerkt oder jetzt ausgehandelt.

    Gibt zusätzlich zurück, ob dafür die Nachricht angefasst wurde (dann ist ihr ChangeKey veraltet).
    """
    store = getattr(ctx.manager, "ews", None)
    key = f"{_server_key(cred)}|update"
    known = store.fields(key) if store else {}
    if E.complete(known, E.UPDATE_FIELD_VARIANTS):
        return known, False
    user, password = C.ews_account(cred)
    try:
        chosen = await E.negotiate_update_fields(ctx.session, C.ews_endpoint(cred), user, password, uid,
                                                 change_key, domain=C.ews_domain(cred), known=known)
    except E.EwsBusy as e:
        raise MailEwsBusy(str(e)) from e
    except E.EwsError:
        return known, True
    if store and chosen != known:
        store.remember(key, chosen)
        await store.async_save()
    return chosen, True


async def _folder_id(ctx, cred: dict, ziel: str, ordner_id: str | None = None) -> str:
    """Ordner in eine FolderId auflösen – über die ID, den vollen Pfad oder ein eindeutiges letztes Segment.

    Exchange kennt nur wenige Standardordner (Posteingang, Gesendet, Papierkorb …). Alle anderen – etwa
    „Archiv“ oder „Microsoft 365/MPG“ – haben eine eigene FolderId; der Name allein führt zu „Id is malformed“.
    Deshalb wird der Ordner über die Ordnerliste gesucht, und zwar über den ganzen Baum: Ein Ordner, der unter
    „Microsoft 365“ hängt, ist über seinen Namen allein nicht eindeutig.
    """
    if str(ordner_id or "").strip():
        return await _full_auto(ctx, cred, ordner_id, "mail_folders")
    if ziel.casefold() in E.DISTINGUISHED:
        return ziel
    if IDS.looks_short(ziel):  # kurze Ordner-Kennung als „ordner“ – ein Name, der nur so aussieht, bleibt ein Name
        try:
            return IDS.resolve(_server_key(cred), ziel, "mail_folders")
        except IDS.UnknownId:
            pass
    folders = await _folder_list(ctx, cred)
    if not folders:
        return ziel
    try:
        found = MB.resolve_folder(ziel, folders)
    except MB.FolderNotFound as e:
        raise MailEwsError(e.text()) from e
    return str(found.get("id") or ziel)


async def _path_of(ctx, cred: dict, folder_id: str, fallback: str) -> str:
    """Voller Pfad zu einer FolderId (aus der Ordnerliste) – damit die Antwort den echten Ordner nennt."""
    if folder_id.casefold() in E.DISTINGUISHED:  # Standardordner brauchen keine Ordnerliste
        return fallback
    for f in await _folder_list(ctx, cred):
        if f.get("id") == folder_id:
            return str(f.get("pfad") or f.get("name") or fallback)
    return fallback


async def _list_all(ctx, cred: dict, a: dict, anzahl: int) -> dict:
    """Suche über alle Ordner: je Ordner eine Anfrage, Treffer mit Ordnerpfad.

    Robuster als jede Pfadauflösung – greift auch, wenn die Mail inzwischen woanders einsortiert ist. Kalender,
    Kontakte und Aufgaben bleiben außen vor; nicht lesbare Ordner werden übersprungen.
    """
    # Nur Mail-Ordner: Kalender, Kontakte und Aufgaben tragen eine eigene FolderClass (IPF.Appointment …)
    folders = [f for f in await _folder_list(ctx, cred)
               if str(f.get("art") or "IPF.Note") in ("", "IPF.Note")]
    fields = await _mail_fields(ctx, cred)
    who = str(a.get("absender") or "").strip().casefold()
    rows = []
    for folder in folders[:80]:
        try:
            out, found = await _find(ctx, cred, str(folder.get("id") or ""), a, anzahl, fields)
        except MailEwsBusy:
            raise  # Exchange bremst: nicht noch 79 weitere Ordner anfragen
        except (MailEwsError, E.EwsError):
            continue
        if not out.get("ok"):
            continue
        if who:
            found = [r for r in found if who in f"{r.get('von', '')} {r.get('von_name', '')}".casefold()]
        rows += [{**r, "ordner": folder.get("pfad") or folder.get("name")} for r in found]
    rows.sort(key=lambda r: str(r.get("datum") or ""), reverse=True)
    return {"ordner": "*", "treffer": len(rows), "gezeigt": len(rows[:anzahl]), "nachrichten": rows[:anzahl]}


async def _change_key(ctx, cred: dict, uid: str) -> str:
    """ChangeKey einer Nachricht holen – nötig für UpdateItem, sonst antwortet Exchange mit einem Fehler."""
    out = await call(ctx, cred, E.get_item(uid, shape="IdOnly"))
    if not out.get("ok"):
        return ""
    found = E.item_ids(out.get("raw") or "")
    return (found[0].get("change_key") or "") if found else ""


async def change_messages(ctx, cred: dict, a: dict, uids: list[str]) -> dict:
    shown = list(uids)
    uids = [await _full_auto(ctx, cred, u) for u in uids]  # alles oder nichts: keine halbe Änderung wegen einer falschen Kennung
    _forget(ctx, cred)  # das Postfach ändert sich – Zwischengespeichertes gilt nicht mehr
    aktion = str(a.get("aktion") or "")
    flags = {"gelesen": {"gelesen": True}, "ungelesen": {"gelesen": False},
             "markieren": {"markiert": True}, "entmarkieren": {"markiert": False}}
    if aktion in flags:
        for uid in uids:
            # Exchange verlangt beim Aendern einen ChangeKey (ErrorChangeKeyRequiredForWriteOperations).
            # Er wird mit einem GetItem geholt, damit die Person ihn nicht selbst mitliefern muss.
            key = await _change_key(ctx, cred, uid)
            fields, touched = await _update_fields(ctx, cred, uid, key)
            # Die Aushandlung ändert die Nachricht selbst (sie probiert IsRead und Flag aus) und macht damit den
            # ChangeKey ungültig. Deshalb ihn danach neu holen – sonst antwortet Exchange mit
            # ErrorIrresolvableConflict („change key does not match“). Ist die Belegung gemerkt, entfällt das.
            if touched:
                key = await _change_key(ctx, cred, uid) or key
            _check(await call(ctx, cred, E.update_message(uid, key, fields=fields, **flags[aktion])),
                   f"„{aktion}“")
        return {"ok": True, "aktion": aktion, "uids": shown}
    if aktion == "verschieben":
        ziel = str(a.get("ziel") or "").strip()
        if not ziel and not str(a.get("ziel_id") or "").strip():
            raise MailEwsError("ziel (Ordnername aus mail_folders) fehlt")
        folder_id = await _folder_id(ctx, cred, ziel, a.get("ziel_id"))
        _check(await call(ctx, cred, E.move_items(uids, folder_id)), "Verschieben")
        return {"ok": True, "aktion": "verschoben", "ziel": await _path_of(ctx, cred, folder_id, ziel), "uids": shown}
    if aktion == "loeschen":  # in den Papierkorb, nicht endgültig
        _check(await call(ctx, cred, E.delete_messages(uids)), "Löschen")
        return {"ok": True, "aktion": "in den Papierkorb verschoben", "uids": shown}
    raise MailEwsError(f"Unbekannte aktion „{aktion}“")

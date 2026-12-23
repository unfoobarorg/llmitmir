"""E-Mail über IMAP/SMTP für die mail_*-Werkzeuge – ohne Home Assistant testbar.

Lesen und Schreiben sind schon hier getrennt: Ein ``Mailbox``-Objekt ohne Schreibrecht öffnet Ordner nur mit
EXAMINE (der Server selbst verweigert dann jede Änderung), holt Nachrichten mit BODY.PEEK (nichts wird als gelesen
markiert) und lehnt STORE, MOVE, COPY, EXPUNGE und APPEND ab, bevor etwas an den Server geht.
"""
from __future__ import annotations

import base64
import difflib
import email
import html
import imaplib
import re
import smtplib
import ssl
import time
from datetime import date
from email.message import EmailMessage
from email.policy import default as POLICY
from email.utils import formatdate, make_msgid, parsedate_to_datetime

TIMEOUT = 30
MAX_TEXT = 50_000
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
# Bekannte Spezialordner an einer Stelle: Art → (IMAP-Flag, Namen casefold; Einzahl/Mehrzahl, Deutsch/Englisch).
# Das Modell schreibt „Gesendete“, „Sent“ oder „Gesendete Objekte“ und meint denselben Ordner.
SPECIAL = {
    "inbox": ("\\Inbox", ("inbox", "posteingang", "eingang")),
    "sent": ("\\Sent", ("sent items", "sent", "sent mail", "gesendete elemente", "gesendete objekte", "gesendete",
                        "gesendet", "gesendete nachrichten", "gesendete e-mails")),
    "drafts": ("\\Drafts", ("drafts", "draft", "entwürfe", "entwuerfe", "entwurf")),
    "trash": ("\\Trash", ("deleted items", "deleted", "trash", "bin", "gelöschte elemente", "gelöschte objekte",
                          "geloeschte elemente", "gelöschte", "gelöscht", "papierkorb")),
    "junk": ("\\Junk", ("junk", "junk email", "junk e-mail", "junk-e-mail", "spam")),
    "archive": ("\\Archive", ("archive", "archiv")),
}
SENT_NAMES = SPECIAL["sent"][1]
TRASH_NAMES = SPECIAL["trash"][1]


class ReadOnly(PermissionError):
    """Schreibender Zugriff auf ein Postfach, das nur lesend freigegeben ist."""


def hostport(value: str, default_port: int) -> tuple[str, int]:
    v = str(value or "").strip()
    if ":" in v:
        host, _, port = v.rpartition(":")
        if port.isdigit():
            return host, int(port)
    return v, default_port


# ------------------------------------------------------------------ IMAP-Ordnernamen (modified UTF-7, RFC 3501)
def mutf7_encode(text: str) -> str:
    out: list[str] = []
    buf: list[str] = []

    def flush() -> None:
        if buf:
            b64 = base64.b64encode("".join(buf).encode("utf-16-be")).decode().rstrip("=").replace("/", ",")
            out.append(f"&{b64}-")
            buf.clear()

    for ch in text:
        if 0x20 <= ord(ch) <= 0x7E:
            flush()
            out.append("&-" if ch == "&" else ch)
        else:
            buf.append(ch)
    flush()
    return "".join(out)


def mutf7_decode(text: str) -> str:
    def rep(m: re.Match) -> str:
        x = m.group(1)
        if not x:
            return "&"
        x = x.replace(",", "/") + "=" * (-len(x) % 4)
        return base64.b64decode(x).decode("utf-16-be", "replace")

    return re.sub(r"&([A-Za-z0-9+,]*)-", rep, text)


def quote(text: str) -> str:
    return '"' + str(text).replace("\\", "\\\\").replace('"', '\\"') + '"'


def mailbox_arg(folder: str) -> str:
    return quote(mutf7_encode(folder or "INBOX"))


LIST_RE = re.compile(r'^\((?P<flags>[^)]*)\)\s+(?P<delim>"(?:[^"\\]|\\.)*"|NIL)\s+(?P<name>.+)$')


def parse_list(data: list) -> list[dict]:
    """Antwort von LIST → [{"name", "flags", "trennzeichen", "tiefe"}].

    ``name`` ist der volle Pfad, wie ihn der Server fuehrt – bei ``LIST "" "*"`` also auch verschachtelte
    Ordner ("Microsoft 365/MPG"). ``trennzeichen`` ist das Hierarchiezeichen des Postfachs (bei NIL leer).
    """
    out = []
    for item in data or []:
        if item is None:
            continue
        if isinstance(item, tuple):  # Ordnername als Literal
            head = item[0].decode("utf-8", "ignore")
            line = re.sub(r"\{\d+\}\s*$", "", head) + quote(item[1].decode("utf-8", "ignore"))
        else:
            line = item.decode("utf-8", "ignore") if isinstance(item, bytes) else str(item)
        m = LIST_RE.match(line.strip())
        if not m:
            continue
        name = m.group("name").strip()
        if name.startswith('"') and name.endswith('"'):
            name = name[1:-1].replace('\\"', '"').replace("\\\\", "\\")
        delim = m.group("delim")
        if delim.startswith('"'):
            delim = delim[1:-1].replace('\\"', '"').replace("\\\\", "\\")
        else:
            delim = ""  # NIL: flache Hierarchie
        name = mutf7_decode(name)
        out.append({"name": name, "flags": m.group("flags").split(), "trennzeichen": delim,
                    "tiefe": name.count(delim) if delim else 0})
    return out


def special_kind(name: str) -> str | None:
    """Art des Spezialordners, den dieser Name meint („Gesendete“ → „sent“) – oder None."""
    n = re.sub(r"\s+", " ", str(name or "").strip().strip('"')).casefold()
    return next((k for k, (_f, names) in SPECIAL.items() if n in names), None)


def find_special(folders: list[dict], flag: str, names: tuple[str, ...]) -> str | None:
    for f in folders:
        if flag.lower() in (x.lower() for x in f["flags"]):
            return f["name"]
    for f in folders:
        delim = f.get("trennzeichen") or "/"
        if f["name"].rsplit(delim, 1)[-1].casefold() in names:
            return f["name"]
    return None


# ------------------------------------------------------------------ Ordnerbaum und Auflösung
class FolderNotFound(LookupError):
    """Ordner nicht gefunden oder mehrdeutig – mit Kandidaten, damit die Antwort brauchbar ist."""

    def __init__(self, name: str, kandidaten: list[str] | None = None, mehrdeutig: list[str] | None = None):
        self.name = name
        self.kandidaten = kandidaten or []
        self.mehrdeutig = mehrdeutig or []
        super().__init__(self.text())

    def text(self) -> str:
        if self.mehrdeutig:
            return (f"Ordner „{self.name}“ ist mehrdeutig – gemeint ist vermutlich "
                    + " oder ".join(f"„{x}“" for x in self.mehrdeutig[:4])
                    + ". Bitte den vollen Pfad oder die Ordner-ID angeben.")
        msg = f"Ordner „{self.name}“ nicht gefunden."
        if self.kandidaten:
            msg += " Ähnliche Pfade: " + ", ".join(f"„{x}“" for x in self.kandidaten) + "."
        return (msg + " Die Ordnerliste mit mail_folders abrufen; verschachtelte Ordner brauchen den vollen Pfad "
                "(Trennzeichen wie dort).")


def delimiter_of(folders: list[dict]) -> str:
    """Das Hierarchie-Trennzeichen des Postfachs (aus der Ordnerliste, sonst „/“)."""
    for f in folders:
        if f.get("trennzeichen"):
            return f["trennzeichen"]
    return "/"


def _forms(name: str, delimiter: str) -> list[str]:
    """Schreibweisen eines Ordnernamens: roh und mit normalisierten Trennzeichen.

    Menschen schreiben „Microsoft 365 > MPG“, „Microsoft 365/MPG“ oder „Microsoft 365 :: MPG“ – gemeint ist
    derselbe Pfad. Jede Folge von Trennzeichen (``/ \\ : >``) samt umgebenden Leerzeichen wird deshalb durch
    das Trennzeichen des Postfachs ersetzt. Der rohe Name bleibt die erste Variante, damit ein Ordnername, der
    selbst ein solches Zeichen enthält, weiter exakt gefunden wird.
    """
    raw = str(name or "").strip().strip('"')
    forms = [raw]
    if delimiter:
        norm = re.sub(r"\s*[/\\:>]+\s*", delimiter, raw).strip(delimiter) if raw else raw
        if norm and norm not in forms:
            forms.append(norm)
    return forms


def _suffix(path: str, form: str, delimiter: str) -> bool:
    """Endet der Pfad auf dieses Segment? („Microsoft 365/MPG“ auf „MPG“)"""
    return bool(delimiter) and path.casefold().endswith(delimiter + form.casefold())


def _path(f: dict) -> str:
    """Voller Pfad eines Ordners (Exchange führt ihn als ``pfad``, IMAP als ``name``)."""
    return str(f.get("pfad") or f.get("name") or "")


def _leaf(path: str, delimiter: str) -> str:
    return path.rsplit(delimiter, 1)[-1] if delimiter else path


def _word_prefix(leaf: str, form: str) -> bool:
    """Beginnt das Segment mit dem Suchbegriff als ganzem Wort? („Gesendete Elemente“ mit „Gesendete“)"""
    leaf, form = leaf.casefold().strip(), form.casefold().strip()
    return bool(form) and (leaf == form or leaf.startswith(form + " "))


def _special_hits(kind: str, folders: list[dict], delimiter: str) -> list[dict]:
    """Ordner dieser Art: zuerst über das IMAP-Flag, sonst über die Namensliste (nur letzte Segmente)."""
    flag, names = SPECIAL[kind]
    flagged = [f for f in folders if flag.lower() in (x.lower() for x in f.get("flags") or [])]
    if flagged:
        return flagged
    return [f for f in folders if _leaf(_path(f), f.get("trennzeichen") or delimiter).casefold() in names]


def similar_paths(raw: str, folders: list[dict], delimiter: str, n: int = 5) -> list[str]:
    """Vorschläge für einen unbekannten Ordnernamen: Präfix- und Teilwort-Treffer zuerst, dann ähnliche Schreibweise."""
    want = raw.casefold().strip()
    paths = [_path(f) for f in folders]
    words = set(re.findall(r"\w+", want))
    first = [p for p in paths if want and _leaf(p, delimiter).casefold().startswith(want)]
    second = [p for p in paths if p not in first and (
        (want and want in p.casefold()) or (words and words & set(re.findall(r"\w+", _leaf(p, delimiter).casefold()))))]
    third = [p for p in difflib.get_close_matches(raw, paths, n=n, cutoff=0.6) if p not in first + second]
    return (first + second + third)[:n]


def resolve_folder(name: str, folders: list[dict], delimiter: str | None = None) -> dict:
    """Ordnername → Ordner: ID, voller Pfad, letztes Segment, bekannter Spezialordner, eindeutiges Wortpräfix.

    Mehrdeutigkeit wird nicht stillschweigend aufgelöst: Gibt es „MPG“ sowohl oben als auch unter
    „Microsoft 365“, kommt ein ``FolderNotFound`` mit beiden Pfaden zurück – dann muss der Pfad oder die ID
    genannt werden, statt im falschen Ordner zu suchen. Ohne ``delimiter`` gilt das Trennzeichen des Postfachs.
    Reihenfolge: 1. ID, 2. voller Pfad, 3. eindeutiges letztes Segment, 4. Spezialordner über einen Alias
    („Gesendete“, „Sent“, „Papierkorb“ …; bei IMAP zuerst über das Flag), 5. letztes Segment, das mit dem Namen
    als ganzem Wort beginnt („Gesendete“ → „Gesendete Elemente“).
    """
    delimiter = delimiter or delimiter_of(folders)
    raw = str(name or "").strip()
    if not raw:
        raise FolderNotFound(raw)
    for f in folders:  # 1. Ordner-ID
        if f.get("id") and raw == str(f["id"]):
            return f
    for form in _forms(raw, delimiter):  # 2. voller Pfad, Schreibweise normalisiert
        hits = [f for f in folders if _path(f).casefold() == form.casefold()]
        if len(hits) > 1:
            raise FolderNotFound(raw, mehrdeutig=[_path(f) for f in hits])
        if hits:
            nested = [_path(f) for f in folders if f is not hits[0] and _suffix(_path(f), form, delimiter)]
            if nested:
                raise FolderNotFound(raw, mehrdeutig=[_path(hits[0]), *nested])
            return hits[0]
    for form in _forms(raw, delimiter):  # 3. eindeutiges letztes Segment
        hits = [f for f in folders if _suffix(_path(f), form, delimiter)]
        if len(hits) > 1:
            raise FolderNotFound(raw, mehrdeutig=[_path(f) for f in hits])
        if hits:
            return hits[0]
    kind = special_kind(raw)  # 4. bekannter Spezialordner unter anderem Namen
    if kind:
        hits = _special_hits(kind, folders, delimiter)
        if len(hits) > 1:
            raise FolderNotFound(raw, mehrdeutig=[_path(f) for f in hits])
        if hits:
            return hits[0]
    if not any(c in raw for c in "/\\:>") and not (delimiter and delimiter in raw):  # 5. Wortpräfix des letzten Segments
        hits = [f for f in folders if _word_prefix(_leaf(_path(f), delimiter), raw)]
        if len(hits) > 1:
            raise FolderNotFound(raw, mehrdeutig=[_path(f) for f in hits])
        if hits:
            return hits[0]
    raise FolderNotFound(raw, kandidaten=similar_paths(raw, folders, delimiter))  # 6. nichts gefunden


def folder_out(folders: list[dict], baum: bool = False, tiefe: int | None = None) -> dict:
    """Ordnerliste für mail_folders: voller Pfad, Trennzeichen, ID, Zähler – optional als eingerückter Baum."""
    delim = delimiter_of(folders)
    out, lines = [], []
    for f in folders:
        path = f.get("pfad") or f.get("name") or ""
        depth = f.get("tiefe")
        if depth is None:
            depth = path.count(delim) if delim else 0
        if tiefe is not None and depth > int(tiefe):
            continue
        entry = {"name": path, "trennzeichen": delim, "tiefe": depth}
        if f.get("id"):
            entry["id"] = f["id"]
        for key in ("anzahl", "ungelesen"):
            if key in f:
                entry[key] = f[key]
        art = f.get("art") or " ".join(x for x in f.get("flags") or [] if x.lower() in (
            "\\sent", "\\trash", "\\drafts", "\\junk", "\\archive", "\\inbox"))
        if art and not str(art).startswith("IPF."):  # FolderClass von Exchange sagt dem Modell nichts
            entry["art"] = art
        out.append(entry)
        if baum:
            lines.append("  " * depth + (path.rsplit(delim, 1)[-1] if delim else path))
    result = {"ordner": out, "trennzeichen": delim, "anzahl": len(out)}
    if baum:
        result["baum"] = lines
    return result


# ------------------------------------------------------------------ Suche
def imap_date(value: str) -> str:
    d = date.fromisoformat(str(value)[:10])
    return f"{d.day:02d}-{MONTHS[d.month - 1]}-{d.year}"


def search_criteria(suche: str | None = None, absender: str | None = None, von: str | None = None,
                    bis: str | None = None, ungelesen: bool = False) -> tuple[list[str], bytes | None]:
    """IMAP-SEARCH-Kriterien und (bei Umlauten) das Literal, das als letztes Argument gesendet wird."""
    crit: list[str] = []
    if ungelesen:
        crit.append("UNSEEN")
    if von:
        crit += ["SINCE", imap_date(von)]
    if bis:
        crit += ["BEFORE", imap_date(bis)]
    literal, lit_key = None, None
    for key, val in (("FROM", absender), ("TEXT", suche)):
        v = str(val or "").strip()
        if not v:
            continue
        if v.isascii():
            crit += [key, quote(v)]
        elif literal is None:
            literal, lit_key = v.encode("utf-8"), key
        else:
            raise ValueError("Nur ein Suchbegriff mit Umlauten auf einmal – den zweiten bitte ohne Umlaute angeben.")
    if lit_key:
        crit = ["CHARSET", "UTF-8", *crit, lit_key]  # das Literal hängt imaplib hinten an
    return (crit or ["ALL"]), literal


# ------------------------------------------------------------------ Nachrichten
def _hdr(msg, name: str) -> str:
    try:
        return str(msg.get(name, "") or "")
    except Exception:  # noqa: BLE001 – kaputte Kopfzeilen sollen keine Liste verhindern
        return str(msg.get_all(name, [""])[0] if hasattr(msg, "get_all") else "")


def _date(value: str) -> str:
    try:
        return parsedate_to_datetime(value).isoformat()
    except (TypeError, ValueError, IndexError):
        return value or ""


def header_summary(raw: bytes) -> dict:
    msg = email.message_from_bytes(raw or b"", policy=POLICY)
    return {"datum": _date(_hdr(msg, "Date")), "von": _hdr(msg, "From"), "an": _hdr(msg, "To"),
            "cc": _hdr(msg, "Cc"), "betreff": _hdr(msg, "Subject")}


def parse_fetch(data: list) -> list[dict]:
    """Antwort von UID FETCH → [{"uid", "flags", "size", "body"}] (body = das angeforderte Literal)."""
    out = []
    items = list(data or [])
    for i, item in enumerate(items):
        if not isinstance(item, tuple):
            continue
        meta = item[0].decode("utf-8", "ignore")
        nxt = items[i + 1] if i + 1 < len(items) and isinstance(items[i + 1], bytes) else b""
        meta += " " + nxt.decode("utf-8", "ignore")  # FLAGS kann hinter dem Literal stehen
        uid = re.search(r"UID (\d+)", meta)
        if not uid:
            continue
        flags = re.search(r"FLAGS \(([^)]*)\)", meta)
        size = re.search(r"RFC822\.SIZE (\d+)", meta)
        out.append({"uid": uid.group(1), "flags": flags.group(1).split() if flags else [],
                    "size": int(size.group(1)) if size else None, "body": item[1]})
    return out


def html_to_text(text: str) -> str:
    text = re.sub(r"(?is)<(script|style|head).*?</\1>", " ", text)
    text = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>|</h\d>|</li>", "\n", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    text = re.sub(r"[ \t\xa0]+", " ", text)
    return re.sub(r"\n\s*\n\s*\n+", "\n\n", text).strip()


def parse_message(raw: bytes) -> dict:
    """Ganze Nachricht → Kopf, Text (Klartext bevorzugt) und Liste der Anhänge."""
    msg = email.message_from_bytes(raw, policy=POLICY)
    out = header_summary(raw)
    out["message_id"] = _hdr(msg, "Message-ID")
    body = msg.get_body(preferencelist=("plain", "html"))
    text = ""
    if body is not None:
        try:
            text = body.get_content()
        except (LookupError, ValueError):
            text = (body.get_payload(decode=True) or b"").decode("utf-8", "replace")
        if body.get_content_subtype() == "html":
            text = html_to_text(text)
    out["text"] = text[:MAX_TEXT] + ("\n… (gekürzt)" if len(text) > MAX_TEXT else "")
    out["anhaenge"] = [{"name": a["name"], "typ": a["type"], "groesse": len(a["data"])} for a in attachments(msg)]
    return out


# Signaturen signierter Mails (S/MIME, PGP) sind keine Dateien für die Person – sie bleiben aus der Anhangsliste.
SIGNATURE_TYPES = {"application/pkcs7-signature", "application/x-pkcs7-signature", "application/pgp-signature"}
# RFC 5322 verlangt CRLF. Pythons Standard-Policy schreibt nur LF – Exchange liest so eine MIME-Datei falsch
# (weiche Zeilenumbrüche von quoted-printable blieben stehen, Anhänge kamen mit 0 Byte an).
CRLF_POLICY = POLICY.clone(linesep="\r\n")


def mime_bytes(msg) -> bytes:
    """Nachricht als MIME-Datei mit CRLF-Zeilenenden – so, wie sie über die Leitung geht (SMTP, IMAP, EWS)."""
    return msg.as_bytes(policy=CRLF_POLICY)


def _attachment_parts(msg):
    """Alle Anhänge, auch die in Containern.

    ``iter_attachments`` schaut nur eine Ebene tief. Bei einer signierten Mail (``multipart/signed``) oder einer
    verschachtelten ``multipart/mixed`` liefert es den Container selbst – der hat keinen eigenen Inhalt (0 Byte),
    und die Dateien darin blieben unsichtbar. Container werden deshalb aufgeklappt.
    """
    for part in msg.iter_attachments():
        if part.get_content_maintype() == "multipart":
            yield from _attachment_parts(part)
        elif part.get_content_type() not in SIGNATURE_TYPES:
            yield part


def _attachment_data(part) -> bytes:
    """Inhalt eines Anhangs. Eine angehängte Nachricht (``message/rfc822``, z. B. „als Anlage weiterleiten“ oder ein
    Outlook-Element) hat keinen dekodierbaren Inhalt – ``get_payload(decode=True)`` gibt dort None, also 0 Byte.
    Sie wird als .eml-Datei geschrieben."""
    if part.get_content_type() == "message/rfc822" or part.is_multipart():
        inner = part.get_payload()
        if isinstance(inner, list) and inner:
            inner = inner[0]
        if hasattr(inner, "as_bytes"):
            return inner.as_bytes(policy=CRLF_POLICY)
        return b""
    return part.get_payload(decode=True) or b""


def _attachment_name(part, i: int) -> str:
    name = part.get_filename() or ""
    if part.get_content_type() == "message/rfc822":
        if not name:
            inner = part.get_payload()
            inner = inner[0] if isinstance(inner, list) and inner else inner
            subject = str(inner.get("Subject") or "").strip() if hasattr(inner, "get") else ""
            name = (subject[:80] or f"anhang-{i}")
        if not name.lower().endswith(".eml"):
            name += ".eml"
    return re.sub(r"[\\/\r\n\t]+", "_", name or f"anhang-{i}").strip() or f"anhang-{i}"


def attachments(msg) -> list[dict]:
    out = []
    for i, part in enumerate(_attachment_parts(msg), 1):
        out.append({"name": _attachment_name(part, i), "type": part.get_content_type(), "data": _attachment_data(part)})
    return out


def build_message(sender: str, an: str, betreff: str, text: str, cc: str = "", bcc: str = "",
                  reply_to: dict | None = None, files: list[tuple[str, bytes]] | None = None) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = an
    if cc:
        msg["Cc"] = cc
    if bcc:
        msg["Bcc"] = bcc
    msg["Subject"] = betreff
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain=sender.rsplit("@", 1)[-1] if "@" in sender else None)
    if reply_to and reply_to.get("message_id"):
        msg["In-Reply-To"] = reply_to["message_id"]
        msg["References"] = " ".join(x for x in (reply_to.get("references"), reply_to["message_id"]) if x)
    # base64 statt 8bit oder quoted-printable: Exchange zerlegt beim Speichern die weichen Zeilenumbrüche von
    # quoted-printable („ausschließlich“ kam als „ausschließli=h“ an) und rohe 8bit-Bytes ebenso. base64 ist
    # davon unabhängig – die Zeilenumbrüche sind Teil des Verfahrens und werden beim Lesen verworfen.
    # Auf die Leitung (EWS, IMAP) geht die Nachricht über mime_bytes() mit CRLF – nie über bytes(msg) mit nackten LF.
    msg.set_content(text or "", cte="base64")
    import mimetypes

    for name, data in files or []:
        ctype = mimetypes.guess_type(name)[0] or "application/octet-stream"
        main, sub = ctype.split("/", 1)
        msg.add_attachment(data, maintype=main, subtype=sub, filename=name)
    return msg


# ------------------------------------------------------------------ Verbindung
def _imap_oeffnen(host: str, port: int):
    """IMAP-Verbindung: Port 993 mit TLS, sonst (und wenn 993 nicht erreichbar ist) STARTTLS.

    Manche Netze sperren ausgehend Port 993, waehrend 143 offen ist – dann lieber STARTTLS als gar kein Postfach.
    """
    ctx = ssl.create_default_context()
    if port != 143:
        try:
            return imaplib.IMAP4_SSL(host, port, ssl_context=ctx, timeout=TIMEOUT)
        except (OSError, ssl.SSLError):
            if port != 993:
                raise
    M = imaplib.IMAP4(host, 143, timeout=TIMEOUT)
    try:
        M.starttls(ssl_context=ctx)
    except Exception:
        try:
            M.shutdown()
        except Exception:  # noqa: BLE001
            pass
        raise
    return M


class Mailbox:
    """Eine IMAP-Sitzung. Ohne ``writable`` geht nichts, was das Postfach verändert."""

    def __init__(self, host: str, user: str, password: str, writable: bool, connect=None):
        self.writable = bool(writable)
        h, p = hostport(host, 993)
        self.M = connect(h, p) if connect else _imap_oeffnen(h, p)
        try:
            self.M.login(user, password)
        except Exception:
            self.close()
            raise

    def close(self) -> None:
        try:
            self.M.logout()
        except Exception:  # noqa: BLE001
            pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False

    def _need_write(self) -> None:
        if not self.writable:
            raise ReadOnly("Das Postfach ist für diesen Zugang nur lesend freigegeben.")

    def _ok(self, typ, data, what: str):
        if typ != "OK":
            detail = (data[0].decode("utf-8", "ignore") if data and isinstance(data[0], bytes) else str(data))[:200]
            raise imaplib.IMAP4.error(f"{what}: {detail}")
        return data

    def open(self, folder: str, write: bool = False) -> None:
        if write:
            self._need_write()
        # readonly=True schickt EXAMINE: der Server lässt dann keine Änderung zu
        self._ok(*self.M.select(mailbox_arg(folder), readonly=not write), f"Ordner „{folder}“ nicht gefunden")

    def folders(self) -> list[dict]:
        """Alle Ordner mit vollem Pfad (LIST "" "*"), nicht nur die oberste Ebene."""
        return parse_list(self._ok(*self.M.list('""', "*"), "Ordnerliste"))

    def search(self, folder: str, crit: list[str], literal: bytes | None, limit: int) -> tuple[int, list[dict]]:
        self.open(folder)
        if literal is not None:
            self.M.literal = literal
        data = self._ok(*self.M.uid("SEARCH", *crit), "Suche")
        uids = data[0].split() if data and data[0] else []
        pick = uids[-max(1, limit):]
        if not pick:
            return len(uids), []
        data = self._ok(*self.M.uid("FETCH", b",".join(pick).decode(),
                                    "(UID FLAGS RFC822.SIZE BODY.PEEK[HEADER.FIELDS (FROM TO CC SUBJECT DATE)])"),
                        "Abruf")
        rows = []
        for r in parse_fetch(data):
            rows.append({"uid": r["uid"], **header_summary(r["body"]), "gelesen": "\\Seen" in r["flags"],
                         "markiert": "\\Flagged" in r["flags"], "groesse": r["size"]})
        rows.sort(key=lambda x: int(x["uid"]), reverse=True)
        return len(uids), rows

    def search_all(self, folders: list[dict], crit: list[str], literal: bytes | None,
                   limit: int) -> tuple[int, list[dict]]:
        """Suche über den ganzen Baum: je Ordner eine Suche, Treffer mit Ordnerpfad, neueste zuerst.

        Nicht wählbare Ordner (\\Noselect) und Ordner, die der Server nicht öffnet, werden übersprungen –
        eine Suche soll nicht an einem einzelnen Ordner scheitern.
        """
        total, rows = 0, []
        for f in folders:
            if "\\noselect" in (x.lower() for x in f.get("flags") or []):
                continue
            try:
                n, found = self.search(f["name"], crit, literal, limit)
            except (imaplib.IMAP4.error, OSError):
                continue
            total += n
            rows += [{**r, "ordner": f["name"]} for r in found]
        rows.sort(key=lambda r: str(r.get("datum") or ""), reverse=True)
        return total, rows[:max(1, limit)]

    def fetch(self, folder: str, uid: str) -> bytes:
        self.open(folder)
        rows = parse_fetch(self._ok(*self.M.uid("FETCH", str(uid), "(UID BODY.PEEK[])"), "Abruf"))
        if not rows:
            raise LookupError(f"Keine Nachricht mit UID {uid} in „{folder}“")
        return rows[0]["body"]

    def store(self, folder: str, uids: list[str], op: str, flag: str) -> None:
        self._need_write()
        self.open(folder, write=True)
        self._ok(*self.M.uid("STORE", ",".join(uids), op, f"({flag})"), "Markieren")

    def move(self, folder: str, uids: list[str], target: str) -> str:
        self._need_write()
        self.open(folder, write=True)
        caps = {c.upper() for c in getattr(self.M, "capabilities", ())}
        ids = ",".join(uids)
        if "MOVE" in caps:
            self._ok(*self.M.uid("MOVE", ids, mailbox_arg(target)), "Verschieben")
            return "verschoben"
        self._ok(*self.M.uid("COPY", ids, mailbox_arg(target)), "Kopieren")
        self._ok(*self.M.uid("STORE", ids, "+FLAGS", "(\\Deleted)"), "Markieren")
        if "UIDPLUS" in caps:
            self._ok(*self.M.uid("EXPUNGE", ids), "Entfernen")
            return "verschoben"
        return "kopiert und im Ursprungsordner als gelöscht markiert"

    def append(self, folder: str, raw: bytes) -> None:
        self._need_write()
        self._ok(*self.M.append(mailbox_arg(folder), "(\\Seen)", imaplib.Time2Internaldate(time.time()), raw),
                 "Ablegen")


def smtp_send(host: str, user: str, password: str, msg: EmailMessage, connect=None, modus: str = "") -> dict:
    """Sendet über SMTP (Port 465 mit SSL, sonst STARTTLS). Rückgabe: abgelehnte Empfänger.

    ``modus`` (Meldestelle) legt die Verschlüsselung fest statt sie am Port zu erkennen: ``tls``, ``starttls`` oder
    ``keine``. Dann entfällt ohne Benutzer auch die Anmeldung (Mailserver im eigenen Netz)."""
    h, p = hostport(host, 587)
    tls = modus == "tls" if modus else p == 465
    ctx = ssl.create_default_context()
    if connect:
        s = connect(h, p)
    elif tls:
        s = smtplib.SMTP_SSL(h, p, context=ctx, timeout=TIMEOUT)
    else:
        s = smtplib.SMTP(h, p, timeout=TIMEOUT)
    try:
        if not tls and modus != "keine" and (modus or not connect):
            s.starttls(context=ctx)
        if user or not modus:
            s.login(user, password)
        return s.send_message(msg) or {}
    finally:
        try:
            s.quit()
        except Exception:  # noqa: BLE001
            pass

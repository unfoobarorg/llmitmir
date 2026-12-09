"""Matrix: Anmeldung als eigenes Gerät über OAuth 2.0 (Device Authorization Grant) – ohne Home Assistant testbar.

Homeserver mit „next-gen auth“ (Matrix Authentication Service, Spezifikation ab v1.15) kennen keinen Passwort-Login mehr.
LLMitMir meldet sich deshalb wie ein neues Element-Gerät an: Es registriert sich als Client, bekommt einen Code und einen
Link, die Person bestätigt im Browser mit ihrem eigenen Konto (z. B. Academic ID), LLMitMir erhält Access- und
Refresh-Token für ein eigenes Gerät. Kein Passwort geht durch LLMitMir.

Sicherheit wie bei der GitLab-Prüfung und dem Nextcloud Login Flow: nur https, keine Weiterleitungen, Zeitgrenze je
Anfrage, und alle Endpunkte müssen auf dem Server des Anmeldedienstes liegen, den der Homeserver nennt.
Die HTTP-Sitzung kommt von außen (aiohttp).
"""
from __future__ import annotations

import secrets
import string
import time
import urllib.parse

TIMEOUT = 20
DEVICE_GRANT = "urn:ietf:params:oauth:grant-type:device_code"
SCOPE_API = "urn:matrix:client:api:*"
SCOPE_DEVICE = "urn:matrix:client:device:"
# vor der Aufnahme in die Spezifikation (MSC2967) – manche Anmeldedienste kennen nur diese Form
SCOPE_API_OLD = "urn:matrix:org.matrix.msc2967.client:api:*"
SCOPE_DEVICE_OLD = "urn:matrix:org.matrix.msc2967.client:device:"
REFRESH_MARGIN = 60  # so viele Sekunden vor Ablauf wird der Access-Token erneuert
CLIENT_NAME = "LLMitMir"


def _client_uri() -> str:
    """Öffentliche Projektseite aus dem Manifest – der Anmeldedienst zeigt sie der Person bei der Bestätigung."""
    import json
    import pathlib

    try:
        doc = json.loads(pathlib.Path(__file__).with_name("manifest.json").read_text("utf-8")).get("documentation")
    except (OSError, ValueError):
        doc = ""
    return str(doc or "https://www.home-assistant.io")


CLIENT_URI = _client_uri()  # beim Import gelesen (nicht in der Ereignisschleife)


class AuthError(ValueError):
    """Fehler mit Klartext für die Person."""


class Pending(Exception):
    """Die Person hat die Anmeldung noch nicht bestätigt (weiter warten)."""

    def __init__(self, slow_down: bool = False) -> None:
        super().__init__("authorization_pending")
        self.slow_down = slow_down


def _https(url: str, what: str) -> str:
    u = str(url or "").strip()
    parts = urllib.parse.urlsplit(u)
    if parts.scheme != "https" or not parts.hostname:
        raise AuthError(f"{what} muss eine https-Adresse sein.")
    return u


def host(url: str) -> str:
    return (urllib.parse.urlsplit(str(url or "")).hostname or "").lower()


def homeserver_base(value: str) -> str:
    """Eingabe der Person oder des Admins (Servername oder Adresse) → https-Basisadresse ohne Schrägstrich am Ende."""
    v = str(value or "").strip().rstrip("/")
    if not v:
        raise AuthError("Die Adresse des Matrix-Servers fehlt.")
    if "://" not in v:
        v = "https://" + v
    i = v.find("/_matrix")
    if i >= 0:
        v = v[:i]
    return _https(v, "Die Adresse des Matrix-Servers")


def new_device_id() -> str:
    """Geräte-ID für LLMitMir (wie Element: zehn Großbuchstaben)."""
    return "".join(secrets.choice(string.ascii_uppercase) for _ in range(10))


def scope(device_id: str, old: bool = False) -> str:
    return (f"{SCOPE_API_OLD} {SCOPE_DEVICE_OLD}{device_id}" if old else f"{SCOPE_API} {SCOPE_DEVICE}{device_id}")


async def _json(session, method: str, url: str, **kw) -> tuple[int, dict]:
    async with session.request(method, url, allow_redirects=False, timeout=TIMEOUT, **kw) as r:
        if 300 <= r.status < 400:
            raise AuthError(f"Der Server leitet weiter ({r.status}) – aus Sicherheitsgründen abgebrochen.")
        try:
            data = await r.json(content_type=None)
        except ValueError:
            data = {}
        return r.status, data if isinstance(data, dict) else {}


def check_metadata(meta: dict, base: str) -> dict:
    """Antwort von ``auth_metadata`` prüfen: Geräte-Anmeldung möglich, alle Endpunkte https auf dem Server des Ausstellers."""
    issuer = _https(meta.get("issuer"), "Der Anmeldedienst")
    allowed = {host(issuer), host(base)}
    need = ("device_authorization_endpoint", "token_endpoint", "registration_endpoint")
    for k in need + ("revocation_endpoint",):
        if not meta.get(k):
            if k in need:
                raise AuthError("Der Anmeldedienst dieses Servers bietet keine Geräte-Anmeldung an.")
            continue
        _https(meta[k], "Ein Endpunkt des Anmeldedienstes")
        if host(meta[k]) not in allowed:
            raise AuthError("Der Anmeldedienst verweist auf einen fremden Server – abgebrochen.")
    if DEVICE_GRANT not in (meta.get("grant_types_supported") or [DEVICE_GRANT]):
        raise AuthError("Der Anmeldedienst dieses Servers bietet keine Geräte-Anmeldung an.")
    return {k: meta.get(k) for k in ("issuer", "account_management_uri", *need, "revocation_endpoint")}


async def discover(session, base: str) -> dict:
    """Anmeldedienst des Homeservers ermitteln (``/_matrix/client/v1/auth_metadata``, sonst die ältere MSC2965-Form)."""
    for path in ("/_matrix/client/v1/auth_metadata", "/_matrix/client/unstable/org.matrix.msc2965/auth_metadata"):
        status, data = await _json(session, "GET", base + path)
        if status == 200 and data.get("issuer"):
            return check_metadata(data, base)
    raise AuthError("Dieser Matrix-Server nutzt keinen Anmeldedienst mit OAuth (MAS). LLMitMir unterstützt nur diesen Weg.")


async def register(session, meta: dict, client_uri: str) -> str:
    """LLMitMir als Client beim Anmeldedienst registrieren (dynamisch, ohne Geheimnis) → client_id."""
    body = {"client_name": CLIENT_NAME, "client_uri": client_uri, "application_type": "native",
            "grant_types": [DEVICE_GRANT, "refresh_token"], "response_types": [],
            "token_endpoint_auth_method": "none"}
    status, data = await _json(session, "POST", meta["registration_endpoint"], json=body)
    if status not in (200, 201) or not data.get("client_id"):
        raise AuthError(f"Der Anmeldedienst nimmt LLMitMir nicht als Client an (HTTP {status}"
                        + (f": {data.get('error_description') or data.get('error')}" if data.get("error") else "") + ").")
    return str(data["client_id"])


async def device_start(session, meta: dict, client_id: str, device_id: str) -> dict:
    """Geräte-Anmeldung beginnen → {device_code, user_code, verification_uri, verification_uri_complete, expires_at, interval}."""
    data: dict = {}
    for old in (False, True):
        status, data = await _json(session, "POST", meta["device_authorization_endpoint"],
                                   data={"client_id": client_id, "scope": scope(device_id, old)})
        if status == 200 and data.get("device_code"):
            break
        if data.get("error") != "invalid_scope":
            raise AuthError(f"Der Anmeldedienst lehnt die Geräte-Anmeldung ab (HTTP {status}).")
    else:
        raise AuthError("Der Anmeldedienst kennt die Matrix-Rechte (scope) nicht.")
    for k in ("verification_uri", "verification_uri_complete"):
        if data.get(k):
            _https(data[k], "Die Anmeldeseite")
            if host(data[k]) != host(meta["issuer"]):
                raise AuthError("Die Anmeldeseite liegt auf einem fremden Server – abgebrochen.")
    if not data.get("verification_uri") or not data.get("user_code"):
        raise AuthError("Unerwartete Antwort des Anmeldedienstes.")
    now = time.time()
    return {"device_code": data["device_code"], "user_code": data["user_code"],
            "verification_uri": data["verification_uri"],
            "verification_uri_complete": data.get("verification_uri_complete") or "",
            "expires_at": now + min(int(data.get("expires_in") or 600), 1800),
            "interval": max(int(data.get("interval") or 5), 2)}


def tokens_from(data: dict, now: float | None = None) -> dict:
    if not data.get("access_token"):
        raise AuthError("Der Anmeldedienst hat keinen Zugangstoken geliefert.")
    now = time.time() if now is None else now
    return {"access_token": data["access_token"], "refresh_token": data.get("refresh_token") or "",
            "expires_at": now + int(data.get("expires_in") or 300)}


async def device_poll(session, meta: dict, client_id: str, device_code: str) -> dict:
    """Einmal nachfragen. Bestätigt → Tokens; noch nicht → ``Pending``; abgelehnt oder abgelaufen → ``AuthError``."""
    status, data = await _json(session, "POST", meta["token_endpoint"],
                               data={"grant_type": DEVICE_GRANT, "device_code": device_code, "client_id": client_id})
    if status == 200:
        return tokens_from(data)
    err = data.get("error")
    if err in ("authorization_pending", "slow_down"):
        raise Pending(slow_down=err == "slow_down")
    if err == "access_denied":
        raise AuthError("Die Anmeldung wurde im Browser abgelehnt.")
    if err == "expired_token":
        raise AuthError("Der Anmeldecode ist abgelaufen – bitte neu beginnen.")
    raise AuthError(f"Anmeldung fehlgeschlagen (HTTP {status}{': ' + err if err else ''}).")


def needs_refresh(tokens: dict, now: float | None = None) -> bool:
    now = time.time() if now is None else now
    return float(tokens.get("expires_at") or 0) - REFRESH_MARGIN <= now


async def refresh(session, meta: dict, client_id: str, tokens: dict) -> dict:
    """Access-Token erneuern. Der Anmeldedienst gibt dabei meist auch einen neuen Refresh-Token aus – sofort speichern."""
    if not tokens.get("refresh_token"):
        raise AuthError("Die Anmeldung ist abgelaufen – bitte den Matrix-Zugang neu verbinden.")
    status, data = await _json(session, "POST", meta["token_endpoint"],
                               data={"grant_type": "refresh_token", "refresh_token": tokens["refresh_token"],
                                     "client_id": client_id})
    if status != 200:
        if data.get("error") == "invalid_grant":
            raise AuthError("Die Anmeldung wurde beendet (Gerät abgemeldet oder abgelaufen) – bitte den Matrix-Zugang "
                            "neu verbinden.")
        raise AuthError(f"Token-Erneuerung fehlgeschlagen (HTTP {status}).")
    new = tokens_from(data)
    new["refresh_token"] = new["refresh_token"] or tokens["refresh_token"]
    return new


async def revoke(session, meta: dict, client_id: str, tokens: dict) -> bool:
    """Anmeldung beenden (Gerät abmelden). Fehler werden geschluckt – der Zugang wird ohnehin gelöscht."""
    url = meta.get("revocation_endpoint")
    if not url:
        return False
    ok = False
    for kind in ("refresh_token", "access_token"):
        if tokens.get(kind):
            try:
                status, _ = await _json(session, "POST", url, data={"token": tokens[kind], "token_type_hint": kind,
                                                                    "client_id": client_id})
                ok = ok or status == 200
            except Exception:  # noqa: BLE001 – Abmelden ist Zugabe
                pass
    return ok

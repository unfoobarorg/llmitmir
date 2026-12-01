"""Matrix: Tresor für Tokens und den Schlüssel des Schlüsselspeichers – ohne Home Assistant testbar.

Auf der Platte liegt nur Geheimtext (``fields["vault"]`` am Zugang). Der Schlüssel dazu entsteht aus einem Entsperr-Kennwort,
das nur die Person kennt (scrypt), und lebt nur im Arbeitsspeicher. Nach einem Neustart von Home Assistant oder mit
„Sperren“ ist er weg: Dann kann LLMitMir Matrix weder lesen noch senden, bis die Person wieder entsperrt.

Im Tresor stehen Access- und Refresh-Token und der ``pickle_key``, mit dem matrix-nio seinen Schlüsselspeicher
(Olm-Konto, Raumschlüssel) verschlüsselt. Wer nur die Dateien hat, kommt damit an nichts heran.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
from typing import Any

VERSION = 1
SCRYPT = {"n": 2 ** 15, "r": 8, "p": 1}
MIN_PASSPHRASE = 10


def _report_locked(cred_id: str) -> None:
    try:
        from . import credproblem as CP
    except ImportError:  # ohne Paket geladen (einzelne Tests)
        return
    CP.report(CP.LOCKED, cred_id)


class Locked(PermissionError):
    """Der Matrix-Zugang ist gesperrt (nach Neustart oder mit „Sperren“)."""


class WrongPassphrase(ValueError):
    """Das Entsperr-Kennwort passt nicht."""


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode()


def _unb64(text: str) -> bytes:
    return base64.b64decode(str(text))


def check_passphrase(passphrase: str) -> str:
    p = str(passphrase or "")
    if len(p) < MIN_PASSPHRASE:
        raise ValueError(f"Das Entsperr-Kennwort braucht mindestens {MIN_PASSPHRASE} Zeichen.")
    return p


def derive(passphrase: str, salt: bytes, params: dict | None = None) -> bytes:
    """scrypt (Standardbibliothek). Absichtlich langsam (~0,1 s) – im Thread aufrufen."""
    p = {**SCRYPT, **(params or {})}
    return hashlib.scrypt(str(passphrase).encode(), salt=salt, n=int(p["n"]), r=int(p["r"]), p=int(p["p"]),
                          maxmem=128 * 1024 * 1024, dklen=32)


def _aad(bind: str) -> bytes:
    return f"llmitmir-matrix-vault-v{VERSION}:{bind}".encode()


def seal(key: bytes, salt: bytes, data: dict, bind: str, params: dict | None = None) -> str:
    """Tresor verschlüsseln (AES-256-GCM). ``bind`` (Person und Zugang) geht als Zusatzdaten ein: Ein Tresor lässt sich
    nicht an einen anderen Zugang hängen."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    nonce = os.urandom(12)
    ct = AESGCM(key).encrypt(nonce, json.dumps(data, separators=(",", ":")).encode(), _aad(bind))
    return json.dumps({"v": VERSION, "kdf": {"alg": "scrypt", **(params or SCRYPT), "salt": _b64(salt)},
                       "nonce": _b64(nonce), "ct": _b64(ct)}, separators=(",", ":"))


def header(vault: str) -> dict:
    try:
        h = json.loads(vault)
    except (TypeError, ValueError) as e:
        raise ValueError("Der Matrix-Tresor ist beschädigt – bitte den Zugang neu verbinden.") from e
    if not isinstance(h, dict) or h.get("v") != VERSION or (h.get("kdf") or {}).get("alg") != "scrypt":
        raise ValueError("Unbekanntes Format des Matrix-Tresors – bitte den Zugang neu verbinden.")
    return h


def salt_of(vault: str) -> tuple[bytes, dict]:
    kdf = header(vault)["kdf"]
    return _unb64(kdf["salt"]), {k: kdf[k] for k in ("n", "r", "p")}


def open_(key: bytes, vault: str, bind: str) -> dict:
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    h = header(vault)
    try:
        raw = AESGCM(key).decrypt(_unb64(h["nonce"]), _unb64(h["ct"]), _aad(bind))
    except InvalidTag as e:
        raise WrongPassphrase("Das Entsperr-Kennwort passt nicht.") from e
    return json.loads(raw)


def new_secrets() -> tuple[bytes, str]:
    """(Salz für scrypt, pickle_key für den Schlüsselspeicher von matrix-nio)."""
    return os.urandom(16), secrets.token_urlsafe(32)


class Vaults:
    """Entsperrte Tresore im Arbeitsspeicher: (Person, Zugang) → {"key": …, "data": …}. Nichts davon wird gespeichert."""

    def __init__(self) -> None:
        self._open: dict[tuple[str, str], dict[str, Any]] = {}

    def put(self, user_id: str, cred_id: str, key: bytes, data: dict) -> None:
        self._open[(user_id, cred_id)] = {"key": key, "data": dict(data)}

    def unlocked(self, user_id: str, cred_id: str) -> bool:
        return (user_id, cred_id) in self._open

    def get(self, user_id: str, cred_id: str, name: str = "") -> dict:
        v = self._open.get((user_id, cred_id))
        if v is None:
            _report_locked(cred_id)  # für den Hinweis im Chat (credproblem.py) – der Text bleibt, wie er ist
            raise Locked(f"Der Matrix-Zugang „{name or cred_id}“ ist gesperrt. Entsperren: Seite „Plugins → Zugänge“ "
                         "(nach jedem Neustart von Home Assistant nötig). Ohne Entsperren weiterarbeiten.")
        return v

    def drop(self, user_id: str, cred_id: str) -> bool:
        return self._open.pop((user_id, cred_id), None) is not None

    def drop_user(self, user_id: str) -> int:
        keys = [k for k in self._open if k[0] == user_id]
        for k in keys:
            self._open.pop(k, None)
        return len(keys)

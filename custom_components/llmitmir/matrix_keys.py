"""Matrix: Sicherheitsschlüssel, Secret Storage, Kreuzsignierung und Schlüsselsicherung – ohne Home Assistant testbar.

matrix-nio kann Nachrichten ver- und entschlüsseln, aber weder das eigene Gerät kreuzsignieren noch alte Schlüssel aus der
Sicherung holen. Element schickt Raumschlüssel nur an kreuzsignierte Geräte (MSC4153). Deshalb steckt hier, was dafür fehlt –
nach der Matrix-Spezifikation (Client-Server-API, „Secret Storage“, „Cross-signing“, „Server-side key backups“):

- ``recovery_key_bytes``: Sicherheitsschlüssel (Base58, Vorsatz 0x8B01, Paritätsbyte) oder Sicherheitsphrase (PBKDF2).
- ``check_key`` / ``decrypt_secret``: Secret Storage ``m.secret_storage.v1.aes-hmac-sha2`` (HKDF, AES-256-CTR, HMAC-SHA-256).
- ``sign_device``: das eigene Gerät mit dem Self-Signing-Schlüssel signieren (Ed25519 über kanonisches JSON).
- ``decrypt_backup_session``: Raumschlüssel aus ``m.megolm_backup.v1.curve25519-aes-sha2`` (über vodozemac).

Der Sicherheitsschlüssel bleibt nur im Arbeitsspeicher und wird nach der Einrichtung verworfen; nichts davon wird gespeichert.
Die Kryptografie kommt aus ``cryptography`` (bringt Home Assistant mit) und ``vodozemac`` (über matrix-nio).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
from typing import Any

SSSS_ALGORITHM = "m.secret_storage.v1.aes-hmac-sha2"
BACKUP_ALGORITHM = "m.megolm_backup.v1.curve25519-aes-sha2"
MEGOLM_ALGORITHM = "m.megolm.v1.aes-sha2"
SECRET_SELF_SIGNING = "m.cross_signing.self_signing"
SECRET_BACKUP = "m.megolm_backup.v1"
RECOVERY_PREFIX = b"\x8b\x01"
_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


class MatrixKeyError(ValueError):
    """Fehler mit Klartext für die Person (falscher Schlüssel, unerwartete Daten vom Server)."""


# ------------------------------------------------------------------ Kodierungen
def b64decode(value: str) -> bytes:
    """Base64 mit oder ohne Auffüllung (Matrix nutzt ungepolstertes Base64)."""
    v = str(value or "").strip()
    try:
        return base64.b64decode(v + "=" * (-len(v) % 4), validate=True)
    except (ValueError, TypeError) as e:
        raise MatrixKeyError("Ungültige Base64-Daten vom Server.") from e


def b64encode(raw: bytes) -> str:
    return base64.b64encode(raw).decode().rstrip("=")


def canonical_json(obj: Any) -> bytes:
    """Kanonisches JSON der Matrix-Spezifikation: sortierte Schlüssel, keine Leerzeichen, UTF-8."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def base58_decode(text: str) -> bytes:
    num = 0
    for ch in text:
        i = _B58.find(ch)
        if i < 0:
            raise MatrixKeyError("Der Sicherheitsschlüssel enthält ein Zeichen, das dort nicht vorkommt.")
        num = num * 58 + i
    raw = num.to_bytes((num.bit_length() + 7) // 8, "big") if num else b""
    lead = len(text) - len(text.lstrip("1"))
    return b"\x00" * lead + raw


def base58_encode(raw: bytes) -> str:
    num = int.from_bytes(raw, "big")
    out = ""
    while num:
        num, r = divmod(num, 58)
        out = _B58[r] + out
    lead = len(raw) - len(raw.lstrip(b"\x00"))
    return "1" * lead + out


def encode_recovery_key(key: bytes) -> str:
    """Gegenstück zu ``decode_recovery_key`` (für Tests und zur Anzeige): Vierergruppen mit Leerzeichen."""
    raw = RECOVERY_PREFIX + key
    parity = 0
    for b in raw:
        parity ^= b
    text = base58_encode(raw + bytes([parity]))
    return " ".join(text[i:i + 4] for i in range(0, len(text), 4))


def decode_recovery_key(text: str) -> bytes:
    """Sicherheitsschlüssel aus Element (48 Zeichen in Vierergruppen) → 32 Byte."""
    compact = "".join(str(text or "").split())
    if not compact:
        raise MatrixKeyError("Der Sicherheitsschlüssel fehlt.")
    raw = base58_decode(compact)
    if len(raw) != 35 or raw[:2] != RECOVERY_PREFIX:
        raise MatrixKeyError("Das ist kein Sicherheitsschlüssel von Element (falsche Länge oder falscher Anfang).")
    parity = 0
    for b in raw:
        parity ^= b
    if parity:
        raise MatrixKeyError("Der Sicherheitsschlüssel ist nicht vollständig oder hat einen Tippfehler (Prüfsumme stimmt nicht).")
    return raw[2:34]


def passphrase_key(passphrase: str, info: dict) -> bytes:
    """Sicherheitsphrase statt Sicherheitsschlüssel: PBKDF2-SHA-512 mit Salz und Runden aus der Schlüsselbeschreibung."""
    pp = (info or {}).get("passphrase") or {}
    if pp.get("algorithm") != "m.pbkdf2":
        raise MatrixKeyError("Für diesen Schlüssel gibt es keine Sicherheitsphrase – bitte den Sicherheitsschlüssel eingeben.")
    bits = int(pp.get("bits") or 256)
    iterations = int(pp.get("iterations") or 0)
    if bits != 256 or iterations < 1 or iterations > 10_000_000:
        raise MatrixKeyError("Unerwartete Angaben zur Sicherheitsphrase.")
    return hashlib.pbkdf2_hmac("sha512", str(passphrase).encode(), str(pp.get("salt") or "").encode(), iterations, 32)


def recovery_key_bytes(text: str, info: dict) -> bytes:
    """Eingabe der Person → Schlüssel für Secret Storage: erst als Sicherheitsschlüssel, sonst als Sicherheitsphrase."""
    try:
        return decode_recovery_key(text)
    except MatrixKeyError:
        if (info or {}).get("passphrase"):
            return passphrase_key(text, info)
        raise


# ------------------------------------------------------------------ Secret Storage
def _derive(key: bytes, name: str) -> tuple[bytes, bytes]:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF

    out = HKDF(algorithm=hashes.SHA256(), length=64, salt=b"\x00" * 32, info=name.encode()).derive(key)
    return out[:32], out[32:]


def _aes_ctr(key: bytes, iv: bytes, data: bytes) -> bytes:
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

    c = Cipher(algorithms.AES(key), modes.CTR(iv)).encryptor()
    return c.update(data) + c.finalize()


def encrypt_secret(key: bytes, name: str, plaintext: str, iv: bytes) -> dict:
    """Gegenstück zu ``decrypt_secret`` (für Tests und die Schlüsselprüfung)."""
    aes, mac = _derive(key, name)
    iv = bytearray(iv)
    iv[8] &= 0x7F  # Bit 63 löschen, wie die Spezifikation verlangt
    ct = _aes_ctr(aes, bytes(iv), plaintext.encode())
    return {"iv": base64.b64encode(bytes(iv)).decode(), "ciphertext": base64.b64encode(ct).decode(),
            "mac": base64.b64encode(hmac.new(mac, ct, hashlib.sha256).digest()).decode()}


def check_key(key: bytes, info: dict) -> bool:
    """Passt der Schlüssel zur Beschreibung ``m.secret_storage.key.<id>``? (32 Nullbytes mit leerem Namen verschlüsseln)."""
    if (info or {}).get("algorithm") != SSSS_ALGORITHM:
        raise MatrixKeyError("Der Schlüsselspeicher nutzt ein Verfahren, das LLMitMir nicht kennt.")
    if not info.get("iv") or not info.get("mac"):
        return True  # ältere Beschreibungen ohne Prüfwert: erst beim Entschlüsseln zeigt sich, ob er passt
    aes, mac = _derive(key, "")
    ct = _aes_ctr(aes, b64decode(info["iv"]), b"\x00" * 32)
    return hmac.compare_digest(hmac.new(mac, ct, hashlib.sha256).digest(), b64decode(info["mac"]))


def decrypt_secret(key: bytes, name: str, encrypted: dict) -> str:
    """Ein Geheimnis aus dem Account-Data-Eintrag ``name`` entschlüsseln (Ergebnis: der gespeicherte Text, meist Base64)."""
    try:
        iv, ct, tag = b64decode(encrypted["iv"]), b64decode(encrypted["ciphertext"]), b64decode(encrypted["mac"])
    except (KeyError, TypeError) as e:
        raise MatrixKeyError(f"Das Geheimnis „{name}“ ist unvollständig gespeichert.") from e
    aes, mac = _derive(key, name)
    if not hmac.compare_digest(hmac.new(mac, ct, hashlib.sha256).digest(), tag):
        raise MatrixKeyError("Der Sicherheitsschlüssel passt nicht zu diesem Konto.")
    return _aes_ctr(aes, iv, ct).decode()


def default_key_id(account_data: dict) -> str:
    kid = ((account_data or {}).get("m.secret_storage.default_key") or {}).get("key")
    if not kid:
        raise MatrixKeyError("Für dieses Konto ist keine Schlüsselsicherung eingerichtet (in Element: Einstellungen → "
                        "Sicherheit → Sicherung einrichten).")
    return str(kid)


def open_secrets(user_input: str, account_data: dict) -> dict[str, str]:
    """Sicherheitsschlüssel prüfen und die Geheimnisse für Kreuzsignierung und Sicherung entschlüsseln.

    ``account_data``: die Einträge ``m.secret_storage.default_key``, ``m.secret_storage.key.<id>``,
    ``m.cross_signing.self_signing`` und ``m.megolm_backup.v1`` (fehlende werden übersprungen).
    Ergebnis: {Name: Klartext}. Die Eingabe der Person wird nicht aufbewahrt."""
    kid = default_key_id(account_data)
    info = account_data.get(f"m.secret_storage.key.{kid}") or {}
    key = recovery_key_bytes(user_input, info)
    if not check_key(key, info):
        raise MatrixKeyError("Der Sicherheitsschlüssel passt nicht zu diesem Konto.")
    out = {}
    for name in (SECRET_SELF_SIGNING, SECRET_BACKUP):
        enc = ((account_data.get(name) or {}).get("encrypted") or {}).get(kid)
        if enc:
            out[name] = decrypt_secret(key, name, enc)
    if SECRET_SELF_SIGNING not in out:
        raise MatrixKeyError("Im Schlüsselspeicher fehlt der Schlüssel für die Kreuzsignierung – in Element einmal "
                        "„Kreuzsignierung einrichten“ bzw. „Sicherung einrichten“.")
    return out


# ------------------------------------------------------------------ Kreuzsignierung
def ed25519_public(seed_b64: str) -> str:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

    key = Ed25519PrivateKey.from_private_bytes(b64decode(seed_b64))
    return b64encode(key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw))


def signable(obj: dict) -> dict:
    return {k: v for k, v in obj.items() if k not in ("signatures", "unsigned")}


def sign_json(seed_b64: str, obj: dict) -> str:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    key = Ed25519PrivateKey.from_private_bytes(b64decode(seed_b64))
    return b64encode(key.sign(canonical_json(signable(obj))))


def verify_json(public_b64: str, obj: dict, signature_b64: str) -> bool:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    try:
        Ed25519PublicKey.from_public_bytes(b64decode(public_b64)).verify(b64decode(signature_b64),
                                                                        canonical_json(signable(obj)))
        return True
    except (InvalidSignature, ValueError, MatrixKeyError):
        return False


def self_signing_public(query: dict, user_id: str) -> str:
    """Öffentlicher Self-Signing-Schlüssel der Person aus ``/keys/query``."""
    ssk = ((query or {}).get("self_signing_keys") or {}).get(user_id) or {}
    keys = list((ssk.get("keys") or {}).values())
    if "self_signing" not in (ssk.get("usage") or []) or len(keys) != 1:
        raise MatrixKeyError("Der Server kennt für dieses Konto keine Kreuzsignierung.")
    return str(keys[0])


def sign_device(seed_b64: str, query: dict, user_id: str, device_id: str, local_keys: dict[str, str]) -> dict:
    """Signatur-Upload für ``/keys/signatures/upload``: das eigene Gerät, signiert mit dem Self-Signing-Schlüssel.

    Prüft vorher, dass der entschlüsselte Schlüssel zum veröffentlichten passt und dass der Server das Gerät mit genau
    den Schlüsseln meldet, die LLMitMir selbst erzeugt hat (``local_keys``: {"ed25519": …, "curve25519": …}) – sonst
    würde ein fremd eingeschobenes Gerät signiert."""
    pub = self_signing_public(query, user_id)
    if ed25519_public(seed_b64) != pub:
        raise MatrixKeyError("Der entschlüsselte Kreuzsignierungs-Schlüssel passt nicht zum Konto – abgebrochen.")
    dev = (((query or {}).get("device_keys") or {}).get(user_id) or {}).get(device_id)
    if not dev:
        raise MatrixKeyError("Der Server kennt das LLMitMir-Gerät noch nicht – Schlüssel erst hochladen.")
    keys = dev.get("keys") or {}
    for alg in ("ed25519", "curve25519"):
        if keys.get(f"{alg}:{device_id}") != local_keys.get(alg):
            raise MatrixKeyError("Der Server meldet für das LLMitMir-Gerät andere Schlüssel als die eigenen – abgebrochen.")
    if dev.get("user_id") != user_id or dev.get("device_id") != device_id:
        raise MatrixKeyError("Unerwartete Geräteangaben vom Server – abgebrochen.")
    body = signable(dev)
    body["signatures"] = {user_id: {f"ed25519:{pub}": sign_json(seed_b64, dev)}}
    return {user_id: {device_id: body}}


def device_cross_signed(query: dict, user_id: str, device_id: str) -> bool:
    """Ist das Gerät laut ``/keys/query`` mit dem Self-Signing-Schlüssel der Person signiert (und stimmt die Signatur)?"""
    try:
        pub = self_signing_public(query, user_id)
    except MatrixKeyError:
        return False
    dev = (((query or {}).get("device_keys") or {}).get(user_id) or {}).get(device_id) or {}
    sig = ((dev.get("signatures") or {}).get(user_id) or {}).get(f"ed25519:{pub}")
    return bool(sig) and verify_json(pub, dev, sig)


# ------------------------------------------------------------------ Schlüsselsicherung
def backup_check(private_b64: str, version: dict) -> None:
    """Passt der Sicherungsschlüssel zur aktuellen Sicherung auf dem Server?"""
    import vodozemac

    if (version or {}).get("algorithm") != BACKUP_ALGORITHM:
        raise MatrixKeyError("Die Schlüsselsicherung nutzt ein Verfahren, das LLMitMir nicht kennt.")
    pub = ((version or {}).get("auth_data") or {}).get("public_key")
    mine = vodozemac.PkDecryption.from_key(vodozemac.Curve25519SecretKey.from_bytes(b64decode(private_b64))).public_key
    if not pub or mine.to_base64() != str(pub).rstrip("="):
        raise MatrixKeyError("Der Sicherungsschlüssel passt nicht zur Sicherung auf dem Server (neue Sicherung angelegt?).")


def decrypt_backup_session(private_b64: str, session_data: dict) -> dict:
    """Einen Raumschlüssel aus der Sicherung entschlüsseln → {algorithm, sender_key, session_key, sender_claimed_keys, …}."""
    import vodozemac

    dec = vodozemac.PkDecryption.from_key(vodozemac.Curve25519SecretKey.from_bytes(b64decode(private_b64)))
    try:
        msg = vodozemac.Message.from_base64(str(session_data["ciphertext"]).rstrip("="),
                                            str(session_data["mac"]).rstrip("="),
                                            str(session_data["ephemeral"]).rstrip("="))
        data = json.loads(dec.decrypt(msg))
    except (KeyError, TypeError, ValueError, vodozemac.PkDecodeException) as e:
        raise MatrixKeyError("Ein Eintrag der Schlüsselsicherung lässt sich nicht entschlüsseln.") from e
    if data.get("algorithm") != MEGOLM_ALGORITHM or not data.get("session_key") or not data.get("sender_key"):
        raise MatrixKeyError("Unerwarteter Eintrag in der Schlüsselsicherung.")
    return data


def backup_sessions(private_b64: str, keys: dict) -> tuple[list[dict], int]:
    """Alle Einträge aus ``GET /room_keys/keys`` entschlüsseln → ([{room_id, session_id, …Schlüsseldaten}], Fehler)."""
    out, bad = [], 0
    for room_id, room in ((keys or {}).get("rooms") or {}).items():
        for session_id, entry in ((room or {}).get("sessions") or {}).items():
            try:
                data = decrypt_backup_session(private_b64, (entry or {}).get("session_data") or {})
            except MatrixKeyError:
                bad += 1
                continue
            out.append({**data, "room_id": room_id, "session_id": session_id})
    return out, bad

"""Matrix (matrix_keys.py, matrix_vault.py): Sicherheitsschlüssel, Secret Storage, Kreuzsignierung, Sicherung, Tresor.

Alles mit selbst erzeugten Testschlüsseln – kein Server, kein echtes Konto."""
from __future__ import annotations

import base64
import json
import os

import pytest
from _lm import load

K = load("matrix_keys")
V = load("matrix_vault")

USER, DEVICE = "@test:example.org", "LLMITMIRAB"


def _account_data(key: bytes, secrets: dict[str, str], kid: str = "k1", passphrase: dict | None = None) -> dict:
    check = K.encrypt_secret(key, "", "\x00" * 32, os.urandom(16))
    info = {"algorithm": K.SSSS_ALGORITHM, "iv": check["iv"], "mac": check["mac"]}
    if passphrase:
        info["passphrase"] = passphrase
    out = {"m.secret_storage.default_key": {"key": kid}, f"m.secret_storage.key.{kid}": info}
    for name, value in secrets.items():
        out[name] = {"encrypted": {kid: K.encrypt_secret(key, name, value, os.urandom(16))}}
    return out


def test_recovery_key_roundtrip_and_typos():
    key = os.urandom(32)
    text = K.encode_recovery_key(key)
    assert len(text.replace(" ", "")) == 48 and K.decode_recovery_key(text) == key
    assert K.decode_recovery_key(text.replace(" ", "") + "\n") == key  # Leerzeichen und Zeilenumbrüche egal
    broken = text[:-1] + ("a" if text[-1] != "a" else "b")
    with pytest.raises(K.MatrixKeyError, match="Prüfsumme|Länge"):
        K.decode_recovery_key(broken)
    with pytest.raises(K.MatrixKeyError, match="Zeichen"):
        K.decode_recovery_key("0OIl" * 12)  # Zeichen, die Base58 nicht kennt
    with pytest.raises(K.MatrixKeyError):
        K.decode_recovery_key(K.base58_encode(b"\x00\x01" + key + b"\x00"))  # falscher Vorsatz


def test_open_secrets_with_recovery_key():
    key, seed, backup = os.urandom(32), K.b64encode(os.urandom(32)), K.b64encode(os.urandom(32))
    ad = _account_data(key, {K.SECRET_SELF_SIGNING: seed, K.SECRET_BACKUP: backup})
    out = K.open_secrets(K.encode_recovery_key(key), ad)
    assert out == {K.SECRET_SELF_SIGNING: seed, K.SECRET_BACKUP: backup}
    with pytest.raises(K.MatrixKeyError, match="passt nicht"):
        K.open_secrets(K.encode_recovery_key(os.urandom(32)), ad)
    with pytest.raises(K.MatrixKeyError, match="keine Schlüsselsicherung"):
        K.open_secrets(K.encode_recovery_key(key), {})


def test_open_secrets_with_passphrase():
    pp = {"algorithm": "m.pbkdf2", "salt": "salz-1234", "iterations": 1000, "bits": 256}
    key = K.passphrase_key("korrekt pferd batterie", {"passphrase": pp})
    seed = K.b64encode(os.urandom(32))
    ad = _account_data(key, {K.SECRET_SELF_SIGNING: seed}, passphrase=pp)
    assert K.open_secrets("korrekt pferd batterie", ad)[K.SECRET_SELF_SIGNING] == seed
    with pytest.raises(K.MatrixKeyError, match="passt nicht"):
        K.open_secrets("falsche phrase", ad)


def test_tampered_secret_is_rejected():
    key = os.urandom(32)
    ad = _account_data(key, {K.SECRET_SELF_SIGNING: K.b64encode(os.urandom(32))})
    enc = ad[K.SECRET_SELF_SIGNING]["encrypted"]["k1"]
    ct = bytearray(base64.b64decode(enc["ciphertext"]))
    ct[0] ^= 1
    enc["ciphertext"] = base64.b64encode(bytes(ct)).decode()
    with pytest.raises(K.MatrixKeyError, match="passt nicht"):
        K.open_secrets(K.encode_recovery_key(key), ad)


def _query(seed: str, device_keys: dict) -> dict:
    pub = K.ed25519_public(seed)
    return {"device_keys": {USER: {DEVICE: device_keys}},
            "self_signing_keys": {USER: {"user_id": USER, "usage": ["self_signing"], "keys": {f"ed25519:{pub}": pub}}}}


def _device(ed: str = "EDKEY", cu: str = "CUKEY") -> dict:
    return {"user_id": USER, "device_id": DEVICE, "algorithms": ["m.olm.v1.curve25519-aes-sha2", K.MEGOLM_ALGORITHM],
            "keys": {f"ed25519:{DEVICE}": ed, f"curve25519:{DEVICE}": cu},
            "signatures": {USER: {f"ed25519:{DEVICE}": "selbst"}}, "unsigned": {"device_display_name": "LLMitMir"}}


def test_sign_own_device():
    seed = K.b64encode(os.urandom(32))
    q = _query(seed, _device())
    body = K.sign_device(seed, q, USER, DEVICE, {"ed25519": "EDKEY", "curve25519": "CUKEY"})
    dev = body[USER][DEVICE]
    assert "unsigned" not in dev and list(dev["signatures"]) == [USER]
    pub = K.ed25519_public(seed)
    assert K.verify_json(pub, dev, dev["signatures"][USER][f"ed25519:{pub}"])
    # Gerät mit der neuen Signatur gilt als kreuzsigniert, vorher nicht
    assert not K.device_cross_signed(q, USER, DEVICE)
    q["device_keys"][USER][DEVICE]["signatures"][USER].update(dev["signatures"][USER])
    assert K.device_cross_signed(q, USER, DEVICE)


def test_sign_device_refuses_foreign_keys():
    seed = K.b64encode(os.urandom(32))
    with pytest.raises(K.MatrixKeyError, match="andere Schlüssel"):
        K.sign_device(seed, _query(seed, _device(ed="FREMD")), USER, DEVICE, {"ed25519": "EDKEY", "curve25519": "CUKEY"})
    other = K.b64encode(os.urandom(32))
    with pytest.raises(K.MatrixKeyError, match="passt nicht zum Konto"):
        K.sign_device(other, _query(seed, _device()), USER, DEVICE, {"ed25519": "EDKEY", "curve25519": "CUKEY"})
    with pytest.raises(K.MatrixKeyError, match="noch nicht"):
        K.sign_device(seed, {**_query(seed, _device()), "device_keys": {}}, USER, DEVICE, {})


def test_canonical_json():
    assert K.canonical_json({"b": 1, "a": {"ü": [1, 2]}}) == '{"a":{"ü":[1,2]},"b":1}'.encode()


def _backup_entry(pub, payload: dict) -> dict:
    import vodozemac

    m = vodozemac.PkEncryption.from_key(pub).encrypt(json.dumps(payload).encode())
    return {"first_message_index": 0, "forwarded_count": 0, "is_verified": True,
            "session_data": {"ephemeral": K.b64encode(m.ephemeral_key), "ciphertext": K.b64encode(m.ciphertext),
                             "mac": K.b64encode(m.mac)}}


def test_backup_decrypt_and_import_into_nio():
    import vodozemac
    from nio.crypto.sessions import InboundGroupSession

    secret = vodozemac.Curve25519SecretKey()
    priv = K.b64encode(secret.to_bytes())
    dec = vodozemac.PkDecryption.from_key(secret)
    K.backup_check(priv, {"algorithm": K.BACKUP_ALGORITHM, "auth_data": {"public_key": dec.public_key.to_base64()}})
    with pytest.raises(K.MatrixKeyError, match="passt nicht"):
        K.backup_check(priv, {"algorithm": K.BACKUP_ALGORITHM, "auth_data": {"public_key": "AAAA"}})
    outbound = vodozemac.GroupSession()
    exported = vodozemac.InboundGroupSession(outbound.session_key).export_at(0).to_base64()
    payload = {"algorithm": K.MEGOLM_ALGORITHM, "sender_key": "SENDERCURVE", "session_key": exported,
               "sender_claimed_keys": {"ed25519": "SENDERED"}, "forwarding_curve25519_key_chain": []}
    keys = {"rooms": {"!raum:example.org": {"sessions": {
        outbound.session_id: _backup_entry(dec.public_key, payload),
        "kaputt": {"session_data": {"ephemeral": "AAAA", "ciphertext": "AAAA", "mac": "AAAA"}}}}}}
    sessions, bad = K.backup_sessions(priv, keys)
    assert bad == 1 and len(sessions) == 1 and sessions[0]["room_id"] == "!raum:example.org"
    s = sessions[0]
    imported = InboundGroupSession.import_session(s["session_key"], s["sender_claimed_keys"]["ed25519"],
                                                  s["sender_key"], s["room_id"], s["forwarding_curve25519_key_chain"])
    assert imported.id == outbound.session_id
    # der importierte Schlüssel entschlüsselt wirklich, was die Gegenseite schickt
    msg = outbound.encrypt(b"hallo")
    assert imported._session.decrypt(msg).plaintext == b"hallo"


# ------------------------------------------------------------------ Tresor
def test_vault_roundtrip_and_wrong_passphrase():
    salt, pickle_key = V.new_secrets()
    params = {"n": 2 ** 10, "r": 8, "p": 1}  # klein, damit der Test schnell ist
    key = V.derive("richtig-und-lang", salt, params)
    data = {"access_token": "a", "refresh_token": "r", "pickle_key": pickle_key}
    vault = V.seal(key, salt, data, "user1/kmx", params)
    assert "refresh_token" not in vault and pickle_key not in vault  # nur Geheimtext
    s2, p2 = V.salt_of(vault)
    assert s2 == salt and p2 == params
    assert V.open_(V.derive("richtig-und-lang", s2, p2), vault, "user1/kmx") == data
    with pytest.raises(V.WrongPassphrase):
        V.open_(V.derive("falsch-und-lang", s2, p2), vault, "user1/kmx")
    with pytest.raises(V.WrongPassphrase):  # an einen anderen Zugang gehängt
        V.open_(key, vault, "user1/anderer")
    with pytest.raises(ValueError, match="mindestens"):
        V.check_passphrase("kurz")


def test_vaults_registry_locks():
    reg = V.Vaults()
    with pytest.raises(V.Locked, match="gesperrt"):
        reg.get("u", "k", "Matrix Arbeit")
    reg.put("u", "k", b"x" * 32, {"a": 1})
    assert reg.unlocked("u", "k") and reg.get("u", "k")["data"] == {"a": 1}
    assert reg.drop("u", "k") and not reg.unlocked("u", "k")
    reg.put("u", "k1", b"x", {})
    reg.put("u", "k2", b"x", {})
    reg.put("w", "k3", b"x", {})
    assert reg.drop_user("u") == 2 and reg.unlocked("w", "k3")

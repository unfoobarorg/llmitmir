"""Matrix (matrix_client.py, tools/matrix.py): Aufbereitung, Raumauswahl, Sperre, Einrichtung und Werkzeuge.

Ohne Server und ohne echtes Konto: Die Einrichtung läuft mit echtem matrix-nio-Speicher (Olm-Konto, Raumschlüssel) in
einem Testordner, die Antworten des Servers kommen aus Attrappen."""
from __future__ import annotations

import asyncio
import os
import pathlib
import sys
import types

import pytest
from _lm import load, load_all_tools

K = load("matrix_keys")
V = load("matrix_vault")
MX = load("matrix_client")
load_all_tools()
T = load("tools.matrix")

USER = "@test:example.org"
FAST = {"n": 2 ** 10, "r": 8, "p": 1}


def _ev(body="hallo", **extra):
    content = {"msgtype": "m.text", "body": body, **extra}
    return {"type": "m.room.message", "event_id": "$e1", "sender": "@anna:example.org", "origin_server_ts": 1764400000000,
            "content": content}


# ------------------------------------------------------------------ Aufbereitung
def test_format_event_variants():
    out = MX.format_event(_ev(), "Anna")
    assert out["text"] == "hallo" and out["von"] == "Anna" and out["zeit"].startswith("2025-11-29 ") and len(out["zeit"]) == 16
    assert MX.format_event(_ev())["von"] == "@anna:example.org"  # ohne Anzeigenamen die Matrix-ID
    reply = MX.format_event(_ev("> <@bob:example.org> alt\n> zweite\n\nneu",
                                **{"m.relates_to": {"m.in_reply_to": {"event_id": "$alt"}}}))
    assert reply["text"] == "neu" and reply["antwort_auf"] == "$alt"
    edit = MX.format_event(_ev("* neu", **{"m.new_content": {"msgtype": "m.text", "body": "neu"},
                                           "m.relates_to": {"rel_type": "m.replace", "event_id": "$e0"}}))
    assert edit == {**edit, "text": "neu", "bearbeitet": "$e0"}
    f = MX.format_event({**_ev(), "content": {"msgtype": "m.file", "body": "plan.pdf", "info": {"size": 1234}}})
    assert f["datei"] == {"name": "plan.pdf", "art": "file", "groesse": 1234} and f["text"] == ""
    assert MX.format_event(_ev("winkt", msgtype="m.emote"))["text"] == "* winkt"
    assert MX.format_event(_ev(**{"m.relates_to": {"rel_type": "m.thread", "event_id": "$root"}}))["thread"] == "$root"
    assert MX.format_event({**_ev(), "content": {}})["text"] == "(gelöscht)"
    assert MX.format_event({**_ev(), "type": "m.room.encrypted"})["text"] == MX.UNDECRYPTABLE
    assert MX.format_event({**_ev(), "type": "m.room.member"}) is None


def test_resolve_room_only_among_allowed():
    cred = {"name": "Matrix", "rooms": [{"id": "!a:example.org", "name": "Team"}, {"id": "!b:example.org", "name": "Kaffee"},
                                         {"id": "!c:example.org", "name": "team"}]}
    assert MX.resolve_room("!b:example.org", cred)["name"] == "Kaffee"
    assert MX.resolve_room("kaffee", cred)["id"] == "!b:example.org"
    assert MX.resolve_room("Neuer Name", cred, {"!b:example.org": "Neuer Name"})["id"] == "!b:example.org"
    with pytest.raises(MX.MatrixError, match="Mehrere"):
        MX.resolve_room("Team", cred)
    with pytest.raises(MX.MatrixError, match="nicht freigegeben"):
        MX.resolve_room("!geheim:example.org", cred)
    with pytest.raises(MX.MatrixError, match="noch kein Raum"):
        MX.resolve_room("Team", {"name": "Matrix", "rooms": []})


def test_helpers():
    assert MX.clamp("7", 50, 500) == 7 and MX.clamp(None, 50, 500) == 50 and MX.clamp(9999, 50, 500) == 500
    assert MX.search_words(" Plan  B ") == ["plan", "b"]
    assert MX.match({"text": "Der Plan B steht", "von": "Anna"}, ["plan", "anna"])
    assert MX.message_content("hi", "$x") == {"msgtype": "m.text", "body": "hi",
                                               "m.relates_to": {"m.in_reply_to": {"event_id": "$x"}}}
    with pytest.raises(MX.MatrixError):
        MX.message_content("  ")


# ------------------------------------------------------------------ Sperre und Einrichtung
def _cred(**fields):
    return {"id": "kmx", "name": "Matrix Arbeit", "type": "matrix", "rooms": [],
            "fields": {"url": "https://matrix.example.org", "auth_url": "https://auth.example.org/", "user_id": USER,
                       "device_id": "LLMITMIRAB", "client_id": "C1", **fields}}


def test_unlock_and_lock(monkeypatch):
    monkeypatch.setattr(V, "SCRYPT", FAST)
    hub = MX.Hub()
    salt, pk = V.new_secrets()
    key = V.derive("richtig-und-lang", salt, FAST)
    cred = _cred(vault=V.seal(key, salt, {"access_token": "a", "refresh_token": "r", "expires_at": 9e12,
                                          "pickle_key": pk}, MX.bind("u1", "kmx"), FAST))
    with pytest.raises(V.WrongPassphrase):
        asyncio.run(hub.unlock("u1", cred, "falsch-und-lang"))
    with pytest.raises(V.WrongPassphrase):  # anderer Person gehört der Tresor nicht
        asyncio.run(hub.unlock("u2", cred, "richtig-und-lang"))
    asyncio.run(hub.unlock("u1", cred, "richtig-und-lang"))
    assert hub.unlocked("u1", "kmx") and not hub.unlocked("u2", "kmx")
    asyncio.run(hub.lock("u1", "kmx"))
    assert not hub.unlocked("u1", "kmx")

    async def save():
        pass

    with pytest.raises(V.Locked, match="gesperrt"):
        asyncio.run(hub.client("u1", cred, None, "/nirgends", save))


class _FakeApi:
    """Antworten des Homeservers für die Einrichtung (Account-Data, Geräte, Signaturen, Sicherung)."""

    state: dict = {}

    def __init__(self, session, base, token):
        self.s = _FakeApi.state

    async def account_data(self, user_id):
        return self.s["account_data"]

    async def keys_query(self, user_id):
        dev = dict(self.s["device"])
        if self.s.get("uploaded"):
            sig = self.s["uploaded"][USER]["LLMITMIRAB"]["signatures"][USER]
            dev["signatures"] = {USER: {**dev.get("signatures", {}).get(USER, {}), **sig}}
        pub = K.ed25519_public(self.s["ssk"])
        return {"device_keys": {USER: {"LLMITMIRAB": dev}},
                "self_signing_keys": {USER: {"usage": ["self_signing"], "keys": {f"ed25519:{pub}": pub}}}}

    async def upload_signatures(self, body):
        self.s["uploaded"] = body

    async def set_device_name(self, device_id, name):
        self.s["device_name"] = name
        return True

    async def get(self, path, ok404=False):
        if path.endswith("/room_keys/version"):
            return {"algorithm": K.BACKUP_ALGORITHM, "version": "3", "auth_data": {"public_key": self.s["backup_pub"]}}
        assert "version=3" in path
        return self.s["backup_keys"]


def test_setup_cross_signs_imports_backup_and_encrypts_store(monkeypatch, tmp_path: pathlib.Path):
    import vodozemac

    monkeypatch.setattr(V, "SCRYPT", FAST)
    monkeypatch.setattr(MX, "Api", _FakeApi)

    async def no_keys(client):
        pass

    monkeypatch.setattr(MX.Hub, "_keys", staticmethod(no_keys))
    hub = MX.Hub()
    cred = _cred()

    # Testkonto: Schlüsselspeicher, Kreuzsignierung und Sicherung mit einem Raumschlüssel
    ssss, ssk = os.urandom(32), K.b64encode(os.urandom(32))
    backup = vodozemac.Curve25519SecretKey()
    dec = vodozemac.PkDecryption.from_key(backup)
    check = K.encrypt_secret(ssss, "", "\x00" * 32, os.urandom(16))
    outbound = vodozemac.GroupSession()
    exported = vodozemac.InboundGroupSession(outbound.session_key).export_at(0).to_base64()
    payload = {"algorithm": K.MEGOLM_ALGORITHM, "sender_key": "SENDERCURVE", "session_key": exported,
               "sender_claimed_keys": {"ed25519": "SENDERED"}, "forwarding_curve25519_key_chain": []}
    m = vodozemac.PkEncryption.from_key(dec.public_key).encrypt(__import__("json").dumps(payload).encode())
    _FakeApi.state = {
        "ssk": ssk, "backup_pub": dec.public_key.to_base64(),
        "account_data": {
            "m.secret_storage.default_key": {"key": "k1"},
            "m.secret_storage.key.k1": {"algorithm": K.SSSS_ALGORITHM, "iv": check["iv"], "mac": check["mac"]},
            K.SECRET_SELF_SIGNING: {"encrypted": {"k1": K.encrypt_secret(ssss, K.SECRET_SELF_SIGNING, ssk, os.urandom(16))}},
            K.SECRET_BACKUP: {"encrypted": {"k1": K.encrypt_secret(ssss, K.SECRET_BACKUP, K.b64encode(backup.to_bytes()),
                                                                     os.urandom(16))}}},
        "backup_keys": {"rooms": {"!raum:example.org": {"sessions": {outbound.session_id: {"session_data": {
            "ephemeral": K.b64encode(m.ephemeral_key), "ciphertext": K.b64encode(m.ciphertext), "mac": K.b64encode(m.mac)}}}}}},
    }

    # Die Geräteschlüssel meldet der „Server“ so, wie nio sie erzeugt (erst nach dem Anlegen des Clients bekannt)
    real_new = MX.Hub._new_client

    def new_client(self, user_id, cred_, base, data):
        client = real_new(self, user_id, cred_, base, data)
        ik = client.olm.account.identity_keys
        _FakeApi.state["device"] = {"user_id": USER, "device_id": "LLMITMIRAB", "algorithms": [K.MEGOLM_ALGORITHM],
                                    "keys": {"ed25519:LLMITMIRAB": ik["ed25519"], "curve25519:LLMITMIRAB": ik["curve25519"]}}
        return client

    monkeypatch.setattr(MX.Hub, "_new_client", new_client)
    tokens = {"access_token": "ACCESS-TEST-4711", "refresh_token": "REFRESH-TEST-4711", "expires_at": 9e12}
    steps = []
    res = asyncio.run(hub.setup("u1", cred, None, str(tmp_path), tokens, "richtig-und-lang",
                                K.encode_recovery_key(ssss), lambda *p: steps.append(p)))
    assert res == {"verified": True, "imported": 1, "failed": 0}
    # Fortschritt für die Oberfläche: alle Schritte in Reihenfolge, die Schlüssel mit Zähler
    assert [p[0] for p in steps] == ["vault", "device", "backup", "keys", "keys"]
    assert steps[-1] == ("keys", 1, 1) and tuple(dict.fromkeys(p[0] for p in steps)) == MX.SETUP_STEPS
    assert _FakeApi.state["device_name"] == MX.DEVICE_NAME
    assert "ACCESS-TEST" not in cred["fields"]["vault"] and "REFRESH-TEST" not in cred["fields"]["vault"]

    # Auf der Platte: kein Raumschlüssel und kein Token im Klartext
    raw = b"".join(p.read_bytes() for p in tmp_path.rglob("*") if p.is_file())
    assert b"REFRESH-TEST" not in raw and b"ACCESS-TEST" not in raw
    assert exported.encode() not in raw and exported[:40].encode() not in raw

    # Nach Sperren und Entsperren lädt nio den Speicher mit dem Schlüssel aus dem Tresor – der Raumschlüssel ist da
    asyncio.run(hub.lock("u1", "kmx"))
    asyncio.run(hub.unlock("u1", cred, "richtig-und-lang"))
    client = real_new(hub, "u1", cred, str(tmp_path), hub.vaults.get("u1", "kmx")["data"])
    assert client.olm.inbound_group_store.get("!raum:example.org", "SENDERCURVE", outbound.session_id) is not None
    asyncio.run(client.close())

    # Falscher Sicherheitsschlüssel: nichts bleibt zurück (kein Tresor offen, kein Speicher)
    hub2, cred2 = MX.Hub(), dict(_cred(), id="kmy")
    with pytest.raises(K.MatrixKeyError, match="passt nicht"):
        asyncio.run(hub2.setup("u1", cred2, None, str(tmp_path), tokens, "richtig-und-lang",
                               K.encode_recovery_key(os.urandom(32))))
    assert not hub2.unlocked("u1", "kmy") and not (tmp_path / "matrix" / "kmy").exists()


def _backup_entries(n: int) -> list[dict]:
    """n entschlüsselte Einträge, wie sie ``matrix_keys.backup_sessions`` liefert."""
    import vodozemac

    out = []
    for i in range(n):
        g = vodozemac.GroupSession()
        out.append({"session_key": vodozemac.InboundGroupSession(g.session_key).export_at(0).to_base64(),
                    "sender_key": f"SENDER{i % 7}", "sender_claimed_keys": {"ed25519": "SENDERED"},
                    "room_id": f"!raum{i % 5}:example.org", "session_id": g.session_id})
    return out


def _store_client(tmp_path, cid="kmx"):
    return MX.Hub()._new_client("u1", dict(_cred(), id=cid), str(tmp_path), {"access_token": "x", "pickle_key": "p" * 32})


def _stored(tmp_path, cid="kmx") -> int:
    c = _store_client(tmp_path, cid)
    try:
        return sum(len(v) for r in c.olm.inbound_group_store._entries.values() for v in r.values())
    finally:
        asyncio.run(c.close())


def test_backup_import_saves_all_keys_in_one_transaction_off_the_event_loop(tmp_path: pathlib.Path):
    """Messung 01.12.2026: einzeln gespeichert brauchten 3000 Schlüssel 35 s (zwei Commits je Schlüssel), gesammelt 1 s."""
    client = _store_client(tmp_path)
    db, real_save = client.olm.store.database, client.olm.save_inbound_group_session
    inside = []

    def save(ses):
        inside.append(db.in_transaction())
        real_save(ses)

    client.olm.save_inbound_group_session = save
    entries = _backup_entries(250) + [{"session_key": "kaputt", "sender_key": "S", "room_id": "!x:example.org"}]
    progress = []
    res = asyncio.run(asyncio.to_thread(MX.import_sessions, client.olm.store, client.olm, entries,
                                        lambda *p: progress.append(p)))
    assert res == (250, 1)
    assert len(inside) == 250 and all(inside)              # alles in einer Transaktion
    assert progress == [("keys", 100, 251), ("keys", 200, 251), ("keys", 251, 251)]
    asyncio.run(client.close())
    assert _stored(tmp_path) == 250                        # nach dem Entsperren sind alle da


def test_backup_import_rolls_back_instead_of_keeping_half(tmp_path: pathlib.Path):
    client = _store_client(tmp_path)
    real_save, n = client.olm.save_inbound_group_session, [0]

    def save(ses):
        n[0] += 1
        if n[0] == 30:
            raise OSError("Platte voll")
        real_save(ses)

    client.olm.save_inbound_group_session = save
    with pytest.raises(OSError):
        MX.import_sessions(client.olm.store, client.olm, _backup_entries(60))
    asyncio.run(client.close())
    assert _stored(tmp_path) == 0


# ------------------------------------------------------------------ Werkzeuge
class _Client:
    def __init__(self, rooms, chunk=None):
        self.rooms, self.chunk, self.sent = rooms, chunk or [], []

    async def room_messages(self, room_id, start="", limit=10):
        from nio import RoomMessagesResponse

        return RoomMessagesResponse(room_id=room_id, chunk=self.chunk, start=start or "s0", end="")

    async def room_send(self, room_id, typ, content, ignore_unverified_devices=False):
        from nio import RoomSendResponse

        self.sent.append((room_id, content, ignore_unverified_devices))
        return RoomSendResponse("$neu", room_id)


class _Ctx:
    def __init__(self, cred, client):
        self.creds, self.allowed_creds, self.user_id = {cred["id"]: cred}, None, "u1"
        self.session = None
        hub = type("H", (), {})()

        async def get(user_id, cred_, session, base, save):
            return client

        hub.client = get
        self.manager = type("M", (), {"matrix": hub})()
        self.store = type("S", (), {"base": "/x", "async_save_meta": None})()


def _rooms():
    from nio.rooms import MatrixRoom

    team = MatrixRoom("!a:example.org", USER, encrypted=True)
    team.name = "Team"
    other = MatrixRoom("!b:example.org", USER)
    other.name = "Privat"
    return {"!a:example.org": team, "!b:example.org": other}


def test_tools_read_search_send():
    from nio import Event

    cred = {**_cred(), "rooms": [{"id": "!a:example.org", "name": "Team"}]}
    chunk = [Event.parse_event({**_ev("Plan B steht"), "room_id": "!a:example.org"}),
             Event.parse_event({**_ev("Mittag?"), "event_id": "$e2", "room_id": "!a:example.org"})]
    client = _Client(_rooms(), chunk)
    ctx = _Ctx(cred, client)
    rooms = asyncio.run(T.matrix_rooms(ctx, {"zugang": "Matrix Arbeit"}))
    assert [r["name"] for r in rooms["raeume"]] == ["Team"] and rooms["nicht_freigegeben"] == 1
    assert rooms["raeume"][0]["verschluesselt"] is True
    read = asyncio.run(T.matrix_read(ctx, {"zugang": "Matrix Arbeit", "raum": "Team", "anzahl": 5}))
    assert [n["text"] for n in read["nachrichten"]] == ["Mittag?", "Plan B steht"]  # älteste zuerst
    hits = asyncio.run(T.matrix_search(ctx, {"zugang": "Matrix Arbeit", "suche": "plan"}))
    assert [h["text"] for h in hits["treffer"]] == ["Plan B steht"]
    assert "nicht freigegeben" in asyncio.run(T._safe(T.matrix_read)(ctx, {"zugang": "Matrix Arbeit", "raum": "Privat"}))
    sent = asyncio.run(T.matrix_send(ctx, {"zugang": "Matrix Arbeit", "raum": "!a:example.org", "text": "Danke!"}))
    assert sent["event_id"] == "$neu" and client.sent[0][1]["body"] == "Danke!"
    ro = _Ctx({**cred, "readonly": True}, client)
    assert "nur lesen" in asyncio.run(T._safe(T.matrix_send)(ro, {"zugang": "Matrix Arbeit", "raum": "Team", "text": "x"}))
    assert T.matrix_send.__name__ == "matrix_send"
    tools = load("tools")
    assert tools.REGISTRY["matrix_send"].write is True and not tools.REGISTRY["matrix_read"].write


def test_member_rows_roles_from_power_levels():
    joined = {"@a:x": {"display_name": "Anna"}, "@b:x": {"display_name": "bert"}, "@c:x": {}, "@d:x": {"display_name": "Dora"},
              "@me:x": {"display_name": "Ich"}}
    power = {"users": {"@a:x": 100, "@d:x": 50, "@c:x": 20, "@me:x": "kaputt"}, "users_default": 0}
    rows = MX.member_rows(joined, power, "@me:x")
    assert [(r["name"], r["rolle"]) for r in rows] == [("Anna", "Admin"), ("Dora", "Moderator"), ("@c:x", "Mitglied"),
                                                       ("bert", "Mitglied"), ("Ich", "Mitglied")]
    assert rows[2]["stufe"] == 20 and "stufe" not in rows[0] and rows[4]["ich"] is True
    # ohne Power-Levels (404): alle Mitglied; users_default zählt
    assert {r["rolle"] for r in MX.member_rows(joined, {})} == {"Mitglied"}
    assert MX.member_rows({"@e:x": {}}, {"users_default": 50})[0]["rolle"] == "Moderator"


def test_matrix_members_tool_only_reads_allowed_rooms(monkeypatch):
    calls = []

    class FakeApi:
        def __init__(self, session, base, token):
            pass

        async def joined_members(self, room_id):
            calls.append(("joined", room_id))
            return {"@a:x": {"display_name": "Anna"}, USER: {"display_name": "Test"}}

        async def power_levels(self, room_id):
            calls.append(("power", room_id))
            return {"users": {"@a:x": 100}}

    monkeypatch.setattr(MX, "Api", FakeApi)
    cred = {**_cred(), "rooms": [{"id": "!a:example.org", "name": "Team"}]}
    client = _Client(_rooms())
    client.homeserver, client.access_token, client.user_id = "https://matrix.example.org", "tok", USER
    ctx = _Ctx(cred, client)
    out = asyncio.run(T.matrix_members(ctx, {"zugang": "Matrix Arbeit", "raum": "Team"}))
    assert out["anzahl"] == 2 and out["mitglieder"][0] == {"name": "Anna", "id": "@a:x", "rolle": "Admin"}
    assert out["mitglieder"][1].get("ich") is True and calls == [("joined", "!a:example.org"), ("power", "!a:example.org")]
    assert "nicht freigegeben" in asyncio.run(T._safe(T.matrix_members)(ctx, {"zugang": "Matrix Arbeit", "raum": "Privat"}))
    assert len(calls) == 2  # nicht freigegebener Raum: keine Anfrage
    assert not load("tools").REGISTRY["matrix_members"].write


# ------------------------------------------------------------------ Konnektor, Zugangstyp, Formular
def test_matrix_connector_and_credential_rules():
    CN = load("connectors")
    C = load("credentials")
    M = load("manage")
    k = CN.clean([{"name": "Matrix Arbeit", "type": "matrix", "fixed": {"url": "https://matrix.example.org/"},
                   "login": "form", "users": ["u1", "u1", " "]}])[0]
    assert k["login"] == CN.LOGIN_MATRIX and k["fixed"] == {"url": "https://matrix.example.org"} and k["users"] == ["u1"]
    assert CN.user_fields(k) == []  # die Person trägt nichts ein – Anmeldung im Browser
    assert CN.allowed_for(k, "u1") and not CN.allowed_for(k, "u2")
    assert k["audience"] == CN.AUD_LIST  # mit Liste und ohne Schalter: „Nur diese Personen“
    with pytest.raises(ValueError, match="https"):
        CN.clean([{"name": "M", "type": "matrix", "fixed": {"url": "http://matrix.example.org"}}])
    with pytest.raises(ValueError, match="nur beim Typ Matrix"):
        CN.clean([{"name": "W", "type": "bearer", "fixed": {"url": "https://x.example"}, "login": CN.LOGIN_MATRIX}])
    cred = {**_cred(vault="GEHEIMTEXT"), "connector_id": k["id"]}
    CN.enforce(cred, k)
    assert cred["scope"] == "personal" and cred["fields"]["user_id"] == USER
    assert set(C.auto_hosts(cred)) == {"matrix.example.org", "auth.example.org"}
    assert "vault" in C.secret_fields(cred) and "GEHEIMTEXT" in C.secret_values({"kmx": cred})
    with pytest.raises(PermissionError, match="matrix_"):
        C.resolve_placeholders("{{cred:Matrix Arbeit:vault}}", {"kmx": cred})
    seen = C.describe_for_model({"kmx": {**cred, "rooms": [{"id": "!a:example.org", "name": "Team"}]}})[0]
    assert seen["raeume"] == ["Team"] and set(seen["felder"]) <= {"url", "user_id"} and "matrix_send" in seen["nutzung"]
    # Formular: kein neuer Matrix-Zugang, bestehender behält Konto, Gerät und Tresor
    with pytest.raises(ValueError, match="Konnektor"):
        M.matrix_guard(None, {"type": "matrix", "name": "x", "fields": {"url": "https://evil.example"}})
    kept = M.matrix_guard(cred, {"id": "kmx", "type": "matrix", "name": "Neu", "fields": {"user_id": "@x:evil"}})
    assert "fields" not in kept and kept["name"] == "Neu"
    with pytest.raises(ValueError, match="anderen Typ"):
        M.matrix_guard(cred, {"id": "kmx", "type": "bearer"})
    assert M.matrix_guard(None, {"type": "bearer"}) == {"type": "bearer"}


def test_matrix_credential_is_never_copied():
    """Menü ⋯ „Duplizieren“: Ein Matrix-Zugang wird nie kopiert – auch nicht ohne Konnektor (Gerät und Tresor gehören zusammen)."""
    C = load("credentials")
    cred = {**_cred(vault="GEHEIMTEXT"), "connector_id": "kmx", "rooms": [{"id": "!a:example.org", "name": "Team"}]}
    with pytest.raises(ValueError, match="Matrix-Zugang kann man nicht kopieren"):
        C.duplicate(cred, "k2", "Kopie", 1.0)
    loose = {k: v for k, v in cred.items() if k != "connector_id"}
    with pytest.raises(ValueError, match="Matrix-Zugang kann man nicht kopieren"):
        C.duplicate(loose, "k2", "Kopie", 1.0)
    # andere Typen werden weiter ohne Geheimnis kopiert
    copy = C.duplicate({"id": "b1", "name": "API", "type": "bearer", "fields": {"url": "https://x.example", "token": "geheim-123"}},
                       "k3", "API (Kopie)", 1.0)
    assert copy["fields"] == {"url": "https://x.example"}


# ------------------------------------------------------------------ Wer darf verbinden? (Schalter, Nutzer 29.11.2026)
def test_connector_audience_switch():
    CN = load("connectors")
    base = {"name": "Nextcloud", "type": "webdav", "fixed": {"url": "https://cloud.example.org"}}
    # ältere Konnektoren ohne Schalter: ohne Liste „Alle Personen“ (so bleibt alles, wie es war), mit Liste „Nur diese“
    old_all, old_list = CN.clean([base, {**base, "name": "N2", "users": ["u1"]}])
    assert old_all["audience"] == CN.AUD_ALL and old_all["users"] == [] and CN.allowed_for(old_all, "irgendwer")
    assert old_list["audience"] == CN.AUD_LIST and CN.allowed_for(old_list, "u1") and not CN.allowed_for(old_list, "u2")
    # „Nur diese Personen“ mit leerer Liste: niemand
    nobody = CN.clean([{**base, "audience": "list", "users": []}])[0]
    assert not CN.allowed_for(nobody, "u1") and not CN.allowed_for(nobody, "admin")
    # „Alle Personen“: keine Liste (auch wenn eine mitkommt)
    everyone = CN.clean([{**base, "audience": "all", "users": ["u1"]}])[0]
    assert everyone["users"] == [] and CN.allowed_for(everyone, "u2")
    # unbekannte Stellung: wie ohne Schalter
    assert CN.clean([{**base, "audience": "blacklist", "users": ["u1"]}])[0]["audience"] == CN.AUD_LIST


def test_connector_audience_locks_existing_connections():
    """Steht eine Person nicht (mehr) auf der Liste, ist ihre bestehende Verbindung gesperrt – der Server prüft das."""
    CN = load("connectors")
    k = CN.clean([{"id": "kn1", "name": "Matrix", "type": "matrix", "fixed": {"url": "https://matrix.example.org"},
                   "audience": "list", "users": ["u1"]}])[0]
    cfg = {"connectors": [k]}
    cred = {"id": "c1", "connector_id": "kn1"}
    assert not CN.locked(cred, cfg, "u1") and CN.locked(cred, cfg, "u2")
    assert not CN.locked(cred, cfg)  # ohne Person (z. B. Anzeige der Liste): nur Konnektor da und an
    assert CN.locked(cred, {"connectors": [{**k, "users": []}]}, "u1")
    assert not CN.locked(cred, {"connectors": [{**k, "audience": "all", "users": []}]}, "u2")


def test_switching_to_all_people_needs_confirmation():
    CR = load("configrev")
    k_list = {"id": "kn1", "name": "Matrix", "type": "matrix", "audience": "list", "users": ["u1"]}
    k_all = {**k_list, "audience": "all", "users": []}
    cfg = {"connectors": [k_list]}
    assert CR.admin_sensitive(cfg, {"connectors": [k_all]}, "u1") == ["Konnektor „Matrix“ für alle Personen freigeben"]
    assert CR.admin_sensitive(cfg, {"connectors": [{**k_list, "users": ["u1", "u2"]}]}, "u1") == []  # Liste ändern: frei
    assert CR.admin_sensitive({"connectors": [k_all]}, {"connectors": [k_list]}, "u1") == []        # einschränken: frei
    # schon bisher (ohne Schalter, leere Liste) für alle: keine Rückfrage, es ändert sich nichts
    legacy = {"id": "kn1", "name": "Matrix", "type": "matrix", "users": []}
    assert CR.admin_sensitive({"connectors": [legacy]}, {"connectors": [k_all]}, "u1") == []
    # neu angelegt und gleich „Alle“: Rückfrage
    assert CR.admin_sensitive({"connectors": []}, {"connectors": [k_all]}, "u1") == ["Konnektor „Matrix“ für alle Personen freigeben"]


def test_new_connectors_start_for_nobody():
    CN = load("connectors")
    old = [{"id": "kn1", "name": "Alt", "type": "webdav"}]
    raw = [{"id": "kn1", "name": "Alt", "type": "webdav"}, {"name": "Neu", "type": "webdav"}, {"id": "kx", "name": "Neu2", "audience": "all"}]
    out = CN.new_audience(raw, old)
    assert "audience" not in out[0]                     # bestehend: bleibt wie bisher (ohne Liste = alle)
    assert out[1]["audience"] == CN.AUD_LIST            # neu ohne Schalter: nur diese Personen (niemand)
    assert out[2]["audience"] == CN.AUD_ALL             # ausdrücklich gewählt bleibt


def test_matrix_send_always_asks_in_auto_mode():
    """Auto-Modus (ADR-0012): Eine Matrix-Nachricht geht an andere Menschen – wie eine Mail fragt sie immer."""
    AM = load("automode")
    assert AM.blocked("matrix_send", {"zugang": "Matrix", "raum": "Team", "text": "Hallo"}) == AM.WHY_OUTWARD_MATRIX
    assert AM.reversibility("matrix_send", {}) == AM.RV_SAFE
    assert "matrix_send" in AM.KNOWN_TOOLS


# ------------------------------------------------------------------ Zeitraum und Anhänge (Test mit echtem Server, 30.11.2026)
def test_time_range():
    from datetime import datetime

    ms = lambda s: int(datetime.strptime(s, "%Y-%m-%d %H:%M").timestamp() * 1000)  # noqa: E731
    since, until = MX.time_range({"seit": "2026-07-01", "bis": "2026-08-31"})
    assert since == ms("2026-07-01 00:00") and until == ms("2026-09-01 00:00") - 1  # bis einschließlich
    assert MX.time_range({"tage": 7}, now_ms=ms("2026-11-30 12:00"))[0] == ms("2026-11-23 12:00")
    assert MX.time_range({}) == (None, None)
    with pytest.raises(MX.MatrixError, match="JJJJ-MM-TT"):
        MX.time_range({"seit": "letzten Juli"})
    with pytest.raises(MX.MatrixError, match="nach"):
        MX.time_range({"seit": "2026-09-01", "bis": "2026-08-01"})


class _PagedClient(_Client):
    """Raum mit 250 Nachrichten, eine je Stunde ab 2026-11-01 – blättert rückwärts wie ein Homeserver."""

    homeserver, access_token = "https://matrix.example.org", "x"

    def __init__(self, rooms):
        from datetime import datetime

        super().__init__(rooms)
        base = int(datetime(2026, 11, 1).timestamp() * 1000)
        self.ts = [base + i * 3_600_000 for i in range(250)]
        self.calls = 0

    async def room_messages(self, room_id, start="", limit=10):
        from nio import Event, RoomMessagesResponse

        self.calls += 1
        end_idx = int(start) if start else len(self.ts)
        lo = max(0, end_idx - limit)
        chunk = [Event.parse_event({**_ev(f"Nachricht {i}"), "event_id": f"$e{i}", "origin_server_ts": self.ts[i],
                                    "room_id": room_id}) for i in range(end_idx - 1, lo - 1, -1)]
        return RoomMessagesResponse(room_id=room_id, chunk=chunk, start=start or "s", end=str(lo) if lo else "")


def test_read_with_time_range_pages_by_itself(monkeypatch):
    from datetime import datetime

    cred = {**_cred(), "rooms": [{"id": "!a:example.org", "name": "Team"}]}
    client = _PagedClient(_rooms())
    ctx = _Ctx(cred, client)

    async def no_jump(self, room_id, ts):
        return None  # Server ohne timestamp_to_event: von der neuesten an blättern und filtern

    monkeypatch.setattr(MX.Api, "event_before", no_jump)
    # ohne Zeitraum: die letzten 50
    out = asyncio.run(T.matrix_read(ctx, {"zugang": "Matrix Arbeit", "raum": "Team"}))
    assert out["anzahl"] == 50 and out["nachrichten"][-1]["text"] == "Nachricht 249" and "weiter" in out
    assert all("_ts" not in n for n in out["nachrichten"])
    # Zeitraum: ein Aufruf holt alle Nachrichten des 2. November (24 Stück), auch über mehrere Seiten
    client.calls = 0
    out = asyncio.run(T.matrix_read(ctx, {"zugang": "Matrix Arbeit", "raum": "Team", "seit": "2026-11-02", "bis": "2026-11-02"}))
    assert [n["text"] for n in out["nachrichten"]] == [f"Nachricht {i}" for i in range(24, 48)]
    assert "weiter" not in out and client.calls >= 2
    # Zeitraum größer als die Obergrenze: Hinweis statt still abschneiden
    monkeypatch.setattr(MX, "RANGE_MAX", 30)
    out = asyncio.run(T.matrix_read(ctx, {"zugang": "Matrix Arbeit", "raum": "Team", "tage": 365}))
    assert out["anzahl"] == 30 and "Obergrenze" in out["hinweis"] and out["weiter"]
    # Suche im Zeitraum
    monkeypatch.setattr(MX, "RANGE_MAX", 2000)
    hits = asyncio.run(T.matrix_search(ctx, {"zugang": "Matrix Arbeit", "suche": "Nachricht 3", "seit": "2026-11-02",
                                             "bis": "2026-11-02"}))
    # Teilwort-Suche: „3“ steckt in 30–39 und 43 (nur der 2. November zählt)
    assert sorted(h["text"] for h in hits["treffer"]) == sorted([f"Nachricht {i}" for i in range(30, 40)] + ["Nachricht 43"])
    assert datetime  # nur für die Typprüfung


def test_send_attachment_encrypted_and_plain():
    cred = {**_cred(), "rooms": [{"id": "!a:example.org", "name": "Team"}, {"id": "!b:example.org", "name": "Privat"}]}

    class _Up(_Client):
        homeserver, access_token = "https://matrix.example.org", "x"

        async def upload(self, data, content_type="", filename=None, encrypt=False, filesize=None):
            from nio import UploadResponse

            self.up = (data.read(), content_type, filename, encrypt, filesize)
            return UploadResponse("mxc://example.org/abc"), ({"key": {"k": "K"}, "iv": "IV", "hashes": {"sha256": "H"},
                                                             "v": "v2"} if encrypt else None)

    client = _Up(_rooms())
    ctx = _Ctx(cred, client)
    T._LIMITS["https://matrix.example.org"] = 52_000_000  # wie bei der GWDG (sonst fragt es den Server)

    async def read_file(scope, owner, name):
        return b"\x89PNG-nicht-echt"

    ctx.files_id = "c1"
    ctx.store.async_read_file = read_file
    out = asyncio.run(T.matrix_send(ctx, {"zugang": "Matrix Arbeit", "raum": "Team", "text": "Schau mal",
                                          "anhaenge": ["katze.png"]}))
    assert out["anhaenge"] == 1 and len(client.sent) == 2
    img = client.sent[1][1]
    assert img["msgtype"] == "m.image" and img["file"]["url"] == "mxc://example.org/abc" and "url" not in img
    assert client.up[3] is True and client.up[1] == "application/octet-stream"  # verschlüsselt hochgeladen
    client.sent.clear()
    asyncio.run(T.matrix_send(ctx, {"zugang": "Matrix Arbeit", "raum": "Privat", "anhaenge": ["katze.png"]}))
    plain = client.sent[0][1]
    assert plain["url"] == "mxc://example.org/abc" and "file" not in plain and client.up[3] is False
    assert "fehlt" in asyncio.run(T._safe(T.matrix_send)(ctx, {"zugang": "Matrix Arbeit", "raum": "Team"}))


def test_dropped_flow_signs_the_device_out(monkeypatch):
    """Bestätigte, aber nicht eingerichtete Anmeldung (abgebrochen, abgelaufen, HA entladen): Gerät wird abgemeldet."""
    A = load("matrix_auth")
    revoked = []

    async def revoke(session, meta, client_id, tokens):
        revoked.append(tokens["refresh_token"])
        return True

    monkeypatch.setattr(A, "revoke", revoke)
    hub = MX.Hub()
    hub.flows = {"f1": {"meta": {}, "client_id": "C", "tokens": {"refresh_token": "R1"}},
                 "f2": {"meta": {}, "client_id": "C", "tokens": None}}
    asyncio.run(hub.drop_flow("f1", object()))
    assert revoked == ["R1"] and "f1" not in hub.flows
    asyncio.run(hub.lock_all(object()))
    assert revoked == ["R1"] and hub.flows == {}  # ohne Tokens: nichts abzumelden


def test_upload_limit_comes_from_the_server(monkeypatch):
    class _C:
        homeserver, access_token = "https://limits.example.org", "x"

    async def get(self, path, ok404=False):
        return {"m.upload.size": 52428800} if path.endswith("/v1/media/config") else {}

    monkeypatch.setattr(MX.Api, "get", get)
    T._LIMITS.clear()
    ctx = type("X", (), {"session": None})()
    assert asyncio.run(T.upload_limit(ctx, _C())) == 52428800

    async def nothing(self, path, ok404=False):
        raise MX.MatrixError("HTTP 404")

    monkeypatch.setattr(MX.Api, "get", nothing)
    T._LIMITS.clear()
    assert asyncio.run(T.upload_limit(ctx, _C())) == T.UPLOAD_FALLBACK


def test_left_rooms_from_the_synced_client():
    """Karte: freigegebene Räume, die das Konto verlassen hat, kommen ohne Netz aus dem letzten Abgleich."""
    hub = MX.Hub()
    cred = {**_cred(), "rooms": [{"id": "!a:example.org", "name": "Team"}, {"id": "!weg:example.org", "name": "Alt"}]}
    assert hub.left_rooms("u1", cred) == []  # noch kein Client: nichts behaupten
    client = type("C", (), {"next_batch": "s1", "rooms": _rooms()})()
    hub._clients[("u1", "kmx")] = client
    assert hub.left_rooms("u1", cred) == ["!weg:example.org"]


# ------------------------------------------------------------------ Verschlüsselungspakete fehlen (Befund 02.12.2026)
def test_encryption_check_reads_the_nio_flag(monkeypatch):
    assert MX.encryption_available()  # die Testumgebung hat matrix-nio[e2e]
    MX.require_encryption()
    monkeypatch.setitem(sys.modules, "nio.crypto", types.SimpleNamespace(ENCRYPTION_ENABLED=False))  # vodozemac fehlt
    assert not MX.encryption_available()
    monkeypatch.setitem(sys.modules, "nio.crypto", None)  # Import scheitert (z. B. peewee fehlt)
    assert not MX.encryption_available()
    with pytest.raises(MX.MatrixError, match="vodozemac"):
        MX.require_encryption()


def test_missing_encryption_gives_a_clear_message_instead_of_unknown_error(monkeypatch, tmp_path: pathlib.Path):
    """Offizielles HA-Docker-Image: matrix-nio ohne Extras – statt ImportWarning („Unknown error“) ein klarer Text."""
    monkeypatch.setattr(MX, "encryption_available", lambda: False)
    missing = "fehlen die Pakete für verschlüsselte Matrix-Räume"
    hub = MX.Hub()

    async def save():
        pass

    with pytest.raises(MX.MatrixError, match=missing):  # Entsperren
        asyncio.run(hub.unlock("u1", _cred(vault="egal"), "richtig-und-lang"))
    blank = _cred()
    with pytest.raises(MX.MatrixError, match=missing):  # Einrichten: kein Tresor, kein Speicher bleibt zurück
        asyncio.run(hub.setup("u1", blank, None, str(tmp_path), {"access_token": "a"}, "richtig-und-lang", "EsTr"))
    assert "vault" not in blank["fields"] and not hub.unlocked("u1", "kmx") and not list(tmp_path.iterdir())
    with pytest.raises(MX.MatrixError, match=missing):  # Aufbau des Clients
        hub._new_client("u1", _cred(), str(tmp_path), {"access_token": "a", "pickle_key": "p"})
    assert not list(tmp_path.iterdir())
    res = asyncio.run(hub.check("u1", _cred(vault="egal"), None, save))  # Seite „Zugänge“: auch gesperrt rot
    assert res == {"ok": False, "message": MX.E2E_MISSING}
    assert "neu starten" in MX.E2E_MISSING and "Admin" in MX.E2E_MISSING

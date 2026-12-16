"""Kurze Kennungen statt langer Exchange-IDs (ewsids.py) – und verstümmelte IDs gehen nicht mehr an Exchange.

Anlass: Kleinere Modelle schrieben die rund 150 Zeichen langen ItemIds aus mail_list ab und ließen den sich
wiederholenden Mittelteil weg; Exchange antwortete mit „Id is malformed“. Alle IDs hier sind erfunden, haben aber
denselben Aufbau wie echte EWS-IDs (Kopf, Postfachkennung, Länge, Eintrags-ID).
"""
import asyncio
import base64
import importlib
import pathlib
import sys
import types

import pytest

BASE = pathlib.Path(__file__).resolve().parents[1] / "custom_components" / "llmitmir"


def _pkg(mod: str):
    if "lmpkg" not in sys.modules:
        pkg = types.ModuleType("lmpkg")
        pkg.__path__ = [str(BASE)]
        sys.modules["lmpkg"] = pkg
    return importlib.import_module(f"lmpkg.{mod}")


E = _pkg("ews")
EC = _pkg("ewscache")
IDS = _pkg("ewsids")
EW = _pkg("tools.mail_ews")
ML = _pkg("tools.mail")
TE = _pkg("tools.ews")

NS = ('xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" xmlns:m="http://schemas.microsoft.com/exchange/services/2006/messages" '
      'xmlns:t="http://schemas.microsoft.com/exchange/services/2006/types"')
CRED = {"type": "ews", "fields": {"url": "https://x/EWS/Exchange.asmx", "username": "u", "password": "p"}}
KEY = "https://x/EWS/Exchange.asmx|u"
BOX = b"00000000-1111-2222-3333-444444444444"  # erfundene Postfachkennung, 36 Zeichen wie im Original


def _ews_id(entry: bytes) -> str:
    """Erfundene EWS-ID im echten Aufbau: 0, Art, Länge + Postfachkennung, Hinweis, Länge + Eintrags-ID."""
    raw = b"\x00\x03" + len(BOX).to_bytes(2, "little") + BOX + b"\x00" + len(entry).to_bytes(2, "little") + entry
    return base64.b64encode(raw).decode()


# Eine Eintrags-ID mit zwei fast gleichen Blöcken – genau der Teil, den Modelle beim Abschreiben weglassen
BLOCK = bytes(range(0x10, 0x27))  # 23 Bytes
MAIL_ENTRY = b"\x00\x00\x00\x00" + BLOCK + b"\x07\x00" + BLOCK + bytes(range(1, 19))  # 70 Bytes
MAIL_ID = _ews_id(MAIL_ENTRY)
MAIL_ID_2 = _ews_id(MAIL_ENTRY[:-1] + b"\x7f")
FOLDER_ID = _ews_id(b"\x00\x00\x00\x00" + BLOCK + b"\x01\x00" + bytes(17))
# Verstümmelt wie am 04.12.2026 beobachtet: Kopf kündigt 70 Bytes an, der mittlere Block (23 Bytes) fehlt
HEAD = 4 + len(BOX) + 3  # bis zum Beginn der Eintrags-ID
DAMAGED = base64.b64encode(base64.b64decode(MAIL_ID)[:HEAD + 29] + base64.b64decode(MAIL_ID)[HEAD + 52:]).decode()

FOUND = f"""<s:Envelope {NS}><s:Body><m:FindItemResponse><m:ResponseMessages><m:FindItemResponseMessage
ResponseClass="Success"><m:ResponseCode>NoError</m:ResponseCode><m:RootFolder TotalItemsInView="2"><t:Items>
<t:Message><t:ItemId Id="{MAIL_ID}"/><t:ParentFolderId Id="{FOLDER_ID}"/><t:Subject>Haushalt</t:Subject>
<t:DateTimeReceived>2026-11-30T09:00:00Z</t:DateTimeReceived><t:IsRead>false</t:IsRead></t:Message>
<t:Message><t:ItemId Id="{MAIL_ID_2}"/><t:ParentFolderId Id="{FOLDER_ID}"/><t:Subject>Antrag</t:Subject>
<t:DateTimeReceived>2026-11-29T09:00:00Z</t:DateTimeReceived><t:IsRead>true</t:IsRead></t:Message>
</t:Items></m:RootFolder></m:FindItemResponseMessage></m:ResponseMessages></m:FindItemResponse></s:Body></s:Envelope>"""
FOLDERS = f"""<s:Envelope {NS}><s:Body><m:FindFolderResponse><m:ResponseMessages><m:FindFolderResponseMessage
ResponseClass="Success"><m:ResponseCode>NoError</m:ResponseCode><m:RootFolder><t:Folders>
<t:Folder><t:FolderId Id="{FOLDER_ID}"/><t:ParentFolderId Id="R"/><t:DisplayName>Projekte</t:DisplayName>
<t:FolderClass>IPF.Note</t:FolderClass></t:Folder>
</t:Folders></m:RootFolder></m:FindFolderResponseMessage></m:ResponseMessages></m:FindFolderResponse></s:Body></s:Envelope>"""


@pytest.fixture(autouse=True)
def _clean():
    EC.reset()
    IDS.reset()
    EW._RECENT.clear()
    EW._REFILLED.clear()
    yield
    EC.reset()
    IDS.reset()
    EW._RECENT.clear()
    EW._REFILLED.clear()


class _Store:
    def __init__(self):
        self.data = {KEY: {g: v[0] for g, v in E.MAIL_FIELD_GROUPS.items()}}

    def fields(self, key):
        return dict(self.data.get(key) or {})

    def remember(self, key, fields):
        self.data[key] = dict(fields)

    async def async_save(self):
        pass


def _ctx():
    return types.SimpleNamespace(session=None, user_id="p1", manager=types.SimpleNamespace(ews=_Store()))


def _fake(monkeypatch):
    bodies = []

    async def fake_call(ctx, cred, body):
        bodies.append(body)
        if "<m:FindFolder" in body:
            return {"ok": True, "raw": FOLDERS}
        if "<m:FindItem" in body:
            return {"ok": True, "total": 2, "raw": FOUND}
        return {"ok": True, "raw": ""}

    monkeypatch.setattr(EW, "call", fake_call)
    return bodies


# ------------------------------------------------------------------ Kennungen selbst
def test_test_ids_have_the_real_shape():
    assert 140 <= len(MAIL_ID) <= 160 and len(base64.b64decode(MAIL_ID)) == 113
    assert len(MAIL_ENTRY) == 70 and base64.b64decode(MAIL_ID)[HEAD - 2] == 70, "Kopf der Eintrags-ID: 70 Bytes"
    assert len(base64.b64decode(DAMAGED)) == HEAD + 47 and DAMAGED[:40] == MAIL_ID[:40], "Mitte fehlt, 47 statt 70"


def test_short_ids_are_short_stable_and_per_account():
    code = IDS.short(KEY, MAIL_ID, "mail")
    assert len(code) == IDS.LENGTH and code[0] == "m" and IDS.looks_short(code)
    assert IDS.short(KEY, MAIL_ID, "mail") == code
    assert IDS.short(KEY, FOLDER_ID, "ordner")[0] == "o"
    assert IDS.short("anderes|konto", MAIL_ID, "mail") != code, "je Konto eigene Kennungen"
    assert IDS.resolve(KEY, code) == MAIL_ID
    IDS.reset()  # wie nach einem Neustart: dieselbe Mail bekommt wieder dieselbe Kennung
    with pytest.raises(IDS.UnknownId, match="mail_list erneut aufrufen"):
        IDS.resolve(KEY, code)
    assert IDS.short(KEY, MAIL_ID, "mail") == code


def test_damaged_ids_are_recognised_and_full_ids_pass():
    assert IDS.damaged(DAMAGED)
    assert not IDS.damaged(MAIL_ID) and not IDS.damaged(FOLDER_ID)
    for other in ("U1", "AAMk=", "inbox", "12345", "nicht base64 !"):
        assert not IDS.damaged(other)
    assert IDS.resolve(KEY, MAIL_ID) == MAIL_ID, "volle ID wird weiter angenommen"
    with pytest.raises(IDS.UnknownId, match="unbekannt"):
        IDS.resolve(KEY, DAMAGED)


# ------------------------------------------------------------------ Mailwerkzeuge über EWS
def test_mail_list_gives_short_ids_and_read_sends_the_real_item_id(monkeypatch):
    bodies = _fake(monkeypatch)
    ctx = _ctx()
    out = asyncio.run(EW.list_messages(ctx, CRED, {"ordner": "inbox"}))
    uids = [r["uid"] for r in out["nachrichten"]]
    assert all(len(u) == IDS.LENGTH and u[0] == "m" for u in uids)
    assert all(r["ordner_id"][0] == "o" and len(r["ordner_id"]) == IDS.LENGTH for r in out["nachrichten"])
    assert MAIL_ID not in str(out) and FOLDER_ID not in str(out), "keine lange ID beim Modell"
    bodies.clear()
    asyncio.run(EW.read_messages(ctx, CRED, {}, uids))
    assert len(bodies) == 1 and f'Id="{MAIL_ID}"' in bodies[0] and f'Id="{MAIL_ID_2}"' in bodies[0]


def test_mail_read_with_a_damaged_id_explains_instead_of_asking_exchange(monkeypatch):
    bodies = _fake(monkeypatch)
    with pytest.raises(EW.MailEwsError, match="unbekannt – mail_list erneut aufrufen"):
        asyncio.run(EW.read_messages(_ctx(), CRED, {}, [DAMAGED]))
    with pytest.raises(EW.MailEwsError, match="unbekannt"):
        asyncio.run(EW.read_message(_ctx(), CRED, {"uid": DAMAGED}))
    assert bodies == [], "nichts Verstümmeltes an Exchange"
    with pytest.raises(EW.MailEwsError, match="unbekannt"):
        asyncio.run(EW.read_messages(_ctx(), CRED, {}, ["mzzzzzzz"]))  # kurze Kennung: darf nachladen, bleibt unbekannt


def test_mail_read_keeps_good_ids_when_one_is_damaged(monkeypatch):
    bodies = _fake(monkeypatch)
    ctx = _ctx()
    good = asyncio.run(EW.list_messages(ctx, CRED, {"ordner": "inbox"}))["nachrichten"][0]["uid"]
    bodies.clear()
    out = asyncio.run(EW.read_messages(ctx, CRED, {}, [good, DAMAGED]))
    assert len(bodies) == 1 and f'Id="{MAIL_ID}"' in bodies[0] and DAMAGED not in bodies[0]
    rows = out["nachrichten"]
    assert rows[0]["uid"] == good and "unbekannt" in rows[-1]["fehler"]


def test_the_tool_answers_with_the_hint(monkeypatch):
    """Über das Werkzeug mail_read kommt die Meldung als Klartext beim Modell an."""
    _fake(monkeypatch)
    monkeypatch.setattr(ML, "_account", lambda ctx, name, write=False: {"cred": CRED, "ews": True,
                                                                         "writable": False})
    out = asyncio.run(ML.mail_read(_ctx(), {"zugang": "Exchange", "uid": DAMAGED}))
    assert out.startswith("Fehler: Kennung") and "mail_list erneut aufrufen" in out
    assert "malformed" not in out


def test_mail_change_resolves_short_ids_and_folder_ids(monkeypatch):
    bodies = _fake(monkeypatch)
    ctx = _ctx()
    rows = asyncio.run(EW.list_messages(ctx, CRED, {"ordner": "inbox"}))["nachrichten"]
    folders = asyncio.run(EW.folders(ctx, CRED))
    ziel = folders["ordner"][0]["id"]
    assert ziel[0] == "o" and FOLDER_ID not in str(folders)
    bodies.clear()
    out = asyncio.run(EW.change_messages(ctx, CRED, {"aktion": "verschieben", "ziel_id": ziel}, [rows[0]["uid"]]))
    move = [b for b in bodies if "<m:MoveItem" in b][0]
    assert f'Id="{MAIL_ID}"' in move and f'Id="{FOLDER_ID}"' in move and out["uids"] == [rows[0]["uid"]]
    # auch als „ordner“ statt „ordner_id“ angegeben
    bodies.clear()
    asyncio.run(EW.list_messages(ctx, CRED, {"ordner": ziel}))
    assert f'Id="{FOLDER_ID}"' in [b for b in bodies if "<m:FindItem" in b][0]
    # eine falsche Kennung: nichts wird geändert
    bodies.clear()
    with pytest.raises(EW.MailEwsError, match="unbekannt"):
        asyncio.run(EW.change_messages(ctx, CRED, {"aktion": "loeschen"}, [rows[0]["uid"], DAMAGED]))
    assert bodies == []


def test_reply_with_a_forgotten_id_still_sends(monkeypatch):
    bodies = _fake(monkeypatch)
    out = asyncio.run(EW.send_message(_ctx(), CRED, {"an": "b@example.org", "betreff": "Re: Antrag", "text": "Ja."},
                                      [], {"uid": "mzzzzzzz", "ordner": "inbox"}))
    assert out["ok"] and "ohne Bezug" in out["hinweis"]
    assert len(bodies) == 1 and "<m:CreateItem" in bodies[0], "kein GetItem mit einer unbekannten Kennung"


# ------------------------------------------------------------------ Termine
CAL = f"""<s:Envelope {NS}><s:Body><m:FindItemResponse><m:ResponseMessages><m:FindItemResponseMessage
ResponseClass="Success"><m:ResponseCode>NoError</m:ResponseCode><m:RootFolder TotalItemsInView="1"><t:Items>
<t:CalendarItem><t:ItemId Id="{MAIL_ID}" ChangeKey="DwAAABYAAAB"/><t:Subject>Jour fixe</t:Subject>
<t:Start>2026-12-07T09:00:00Z</t:Start><t:End>2026-12-07T10:00:00Z</t:End></t:CalendarItem>
</t:Items></m:RootFolder></m:FindItemResponseMessage></m:ResponseMessages></m:FindItemResponse></s:Body></s:Envelope>"""


def test_calendar_uses_short_item_ids(monkeypatch):
    bodies = []

    async def fake_call(ctx, cred, body):
        bodies.append(body)
        return E.parse(CAL) if "<m:FindItem" in body else {"ok": True, "raw": "", "items": []}

    monkeypatch.setattr(TE, "_call", fake_call)
    monkeypatch.setattr(TE, "_account", lambda ctx, name, service, write=False: CRED)
    out = asyncio.run(TE.ews_events(_ctx(), {"zugang": "Exchange"}))
    ev = out["termine"][0]
    assert ev["item_id"][0] == "t" and len(ev["item_id"]) == IDS.LENGTH and "change_key" not in ev
    out = asyncio.run(TE.ews_save(_ctx(), {"zugang": "Exchange", "aktion": "aendern", "item_id": ev["item_id"],
                                           "betreff": "Jour fixe (verschoben)"}))
    assert out["ok"] and out["item_id"] == ev["item_id"]
    assert any("<m:UpdateItem" in b and f'Id="{MAIL_ID}"' in b for b in bodies)
    bad = asyncio.run(TE.ews_save(_ctx(), {"zugang": "Exchange", "aktion": "loeschen", "item_id": DAMAGED}))
    assert bad.startswith("Fehler: Kennung") and "ews_events" in bad


# ------------------------------------------------------------------ IMAP unverändert
def test_imap_uids_stay_numbers():
    assert ML._uids({"uids": ["12", "13"]}) == ["12", "13"]
    with pytest.raises(ML.MailError, match="Zahlen"):
        ML._uids({"uid": "mabcdefg"})
    assert ML._uids({"uid": "mabcdefg"}, ews=True) == ["mabcdefg"]


# ------------------------------------------------------------------ Kennung unbekannt (Neustart zwischen Liste und Lesen)
def test_unknown_short_id_after_restart_refills_the_table_and_reads(monkeypatch):
    """Fehler vom 16.12.2026: Kennung aus der Liste, dazwischen Neustart – mail_read lädt die Ansicht selbst neu."""
    bodies = _fake(monkeypatch)
    ctx = _ctx()
    uid = asyncio.run(EW.list_messages(ctx, CRED, {"ordner": "inbox"}))["nachrichten"][0]["uid"]
    IDS.reset()  # Neustart: Tabelle leer, die Kennung steht noch im Chat
    EC.reset()
    bodies.clear()
    asyncio.run(EW.read_messages(ctx, CRED, {}, [uid]))
    assert any("<m:FindItem" in b for b in bodies), "Posteingang neu geladen"
    assert f'Id="{MAIL_ID}"' in bodies[-1], "danach mit der echten ItemId gelesen"


def test_refill_also_serves_attachment_read_and_change(monkeypatch):
    bodies = _fake(monkeypatch)
    ctx = _ctx()
    uid = asyncio.run(EW.list_messages(ctx, CRED, {"ordner": "inbox"}))["nachrichten"][0]["uid"]
    IDS.reset()
    EW._REFILLED.clear()
    bodies.clear()
    with pytest.raises(EW.MailEwsError) as e:  # Fake liefert kein MIME – wichtig ist: die Kennung wurde aufgelöst
        asyncio.run(EW.read_message(ctx, CRED, {"uid": uid, "anhaenge_speichern": True}))
    assert "unbekannt" not in str(e.value) and any(f'Id="{MAIL_ID}"' in b for b in bodies)


def test_refill_looks_in_the_recently_listed_folder_first(monkeypatch):
    bodies = _fake(monkeypatch)
    ctx = _ctx()
    asyncio.run(EW.list_messages(ctx, CRED, {"ordner_id": IDS.short(KEY, FOLDER_ID, "ordner")}))
    assert EW._RECENT[KEY] == [FOLDER_ID]
    uid = IDS.short(KEY, MAIL_ID, "mail")
    IDS.reset()
    bodies.clear()
    asyncio.run(EW._refill(ctx, CRED, {uid}))
    find = [b for b in bodies if "<m:FindItem" in b]
    assert find and FOLDER_ID in find[0] and len(find) == 1, "zuletzt gelisteter Ordner zuerst, dann ist Schluss"
    assert IDS.knows(KEY, uid)


def test_truly_unknown_id_explains_why_and_refills_only_once_a_minute(monkeypatch):
    bodies = _fake(monkeypatch)
    ctx = _ctx()
    with pytest.raises(EW.MailEwsError) as e:
        asyncio.run(EW.read_messages(ctx, CRED, {}, ["mzzzzzzz"]))
    text = str(e.value)
    assert "unbekannt – mail_list erneut aufrufen" in text and "neu gestartet" in text
    assert "Nicht auf eigene Skripte" in text and "Zugangsdaten" in text
    count = len(bodies)
    assert count > 0
    with pytest.raises(EW.MailEwsError):
        asyncio.run(EW.read_messages(ctx, CRED, {}, ["mzzzzzzy"]))
    assert len(bodies) == count, "keine zweite Suche innerhalb einer Minute"


def test_refill_stops_quietly_when_exchange_is_busy(monkeypatch):
    async def busy(ctx, cred, body):
        raise EW.MailEwsBusy("Exchange bremst")

    monkeypatch.setattr(EW, "call", busy)
    with pytest.raises(EW.MailEwsError, match="unbekannt"):
        asyncio.run(EW.read_messages(_ctx(), CRED, {}, ["mzzzzzzz"]))


def test_folder_id_unknown_refills_folders(monkeypatch):
    _fake(monkeypatch)
    ctx = _ctx()
    code = IDS.short(KEY, FOLDER_ID, "ordner")
    IDS.reset()
    out = asyncio.run(EW.list_messages(ctx, CRED, {"ordner_id": code}))
    assert out["nachrichten"], "Ordner-Kennung nach Neustart wieder aufgelöst"

"""Exchange schneller und sparsamer (ADR-0019): Takt je Konto, Zwischenspeicher, Volltextsuche, Sammel-Lesen, Verlauf.

Alles ohne Home Assistant und ohne Server: Die SOAP-Aufrufe werden durch Ersatzfunktionen beantwortet, die zählen,
wie oft gefragt wird – darum geht es hier.
"""
import asyncio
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
T = _pkg("ewstakt")
EC = _pkg("ewscache")
EW = _pkg("tools.mail_ews")
IDS = _pkg("ewsids")

NS = ('xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" xmlns:m="http://schemas.microsoft.com/exchange/services/2006/messages" '
      'xmlns:t="http://schemas.microsoft.com/exchange/services/2006/types"')
OK = "<ok><ResponseCode>NoError</ResponseCode></ok>"


@pytest.fixture(autouse=True)
def _clean():
    T.reset()
    EC.reset()
    E._NTLM_ONLY.clear()
    E._NO_REUSE.clear()
    E._LAST_OK.clear()
    IDS.reset()
    yield
    T.reset()
    EC.reset()
    IDS.reset()


# ------------------------------------------------------------------ Takt
def test_takt_learns_a_budget_below_the_throttle_point():
    t = T.Takt()
    assert t.wait_needed(1000) == 0  # nichts gelernt, Fenster leer: kein Warten
    for i in range(10):
        t.record(1000 + i, 2.0)          # 20 s Serverzeit im Fenster
    t.busy(1010, None)
    assert t.budget == pytest.approx(14.0)   # 30 % darunter
    assert t.wait_needed(1011) > 0           # Fenster ist voll
    # sobald genug Einträge aus dem Fenster gelaufen sind, geht es weiter
    assert t.wait_needed(1000 + T.WINDOW + 4) == 0


def test_takt_blocks_relaxes_and_survives_a_restart():
    t = T.Takt()
    t.record(100, 1.0)
    t.busy(100, 240)
    assert t.blocked_for(150) == pytest.approx(190)
    budget = t.budget
    assert not t.relax(100 + T.RELAX - 1)
    assert t.relax(100 + T.RELAX + 1) and t.budget == pytest.approx(budget * T.GROW)
    again = T.Takt.load(t.dump())
    assert again.budget == pytest.approx(t.budget) and again.blocked_until == t.blocked_until
    assert T.Takt.load({"budget": "kaputt"}).budget is None   # Unsinn auf der Platte: Ausgangszustand
    assert T.Takt.load({"budget": 0.1}).budget == T.MIN_BUDGET


def test_takt_start_budget_paces_before_the_first_throttle():
    """Ohne gelerntes Budget gilt das Startbudget: normale Aufgaben laufen durch, eine Schleife wird gebremst."""
    t = T.Takt()
    for i in range(40):
        t.record(1000 + i, 0.25)          # eine normale Aufgabe: 40 Anfragen, 10 s Serverzeit
    assert t.budget is None and t.wait_needed(1040) == 0
    for i in range(100):
        t.record(1040 + i, 1.0)           # Schleife: 100 s Serverzeit dazu, über dem Startbudget
    assert t.limit == T.START_BUDGET
    assert t.wait_needed(1140) > 0
    assert t.wait_needed(1140 + T.WINDOW) == 0   # nach dem Fenster wieder frei


def test_takt_never_paces_above_the_start_budget():
    t = T.Takt()
    for i in range(200):
        t.record(1000 + i, 1.0)           # 200 s im Fenster – der Server bremst erst hier
    t.busy(1200, None)
    assert t.budget == T.START_BUDGET     # 140 s gelernt, aber nicht mehr als das Startbudget
    assert T.Takt.load({"budget": 500}).limit == T.START_BUDGET   # alter, größerer Wert auf der Platte
    # Hochtasten endet beim Startbudget und kehrt in den Ausgangszustand zurück (nichts mehr zu speichern)
    t.budget = T.START_BUDGET / T.GROW + 1
    assert t.relax(1200 + T.RELAX + 1) and t.budget is None


def test_takt_store_roundtrip_keeps_only_learned_accounts():
    T.get("a|u").record(1, 1)
    T.get("b|u").busy(1, 60)
    data = T.dump_all()
    assert list(data) == ["b|u"]
    T.reset()
    T.load_all(data)
    assert T.get("b|u").blocked_until == 61


def _server(replies):
    seen = []

    async def fake_post(session, endpoint, payload, headers, auth, timeout):
        seen.append(headers.get("Authorization", "basic" if auth else ""))
        status, body = replies[min(len(seen), len(replies)) - 1]
        return status, body.encode(), {}

    return fake_post, seen


def test_call_paces_counts_and_notes(monkeypatch):
    """Mit gelerntem Budget wartet call(), zählt die Aufrufe und schreibt einen Hinweis in die Karte."""
    waits, notes = [], []

    async def fake_sleep(s):
        waits.append(s)

    fake_post, seen = _server([(200, OK)])
    monkeypatch.setattr(E, "_post", fake_post)
    monkeypatch.setattr(E, "_sleep", fake_sleep)
    import time
    takt = T.get("https://x/EWS|")
    takt.budget = 3.0
    takt.record(time.time() - 10, 5.0)   # Fenster voll
    stats = {"aufrufe": 0, "note": notes.append}
    token = E.STATS.set(stats)
    try:
        asyncio.run(E.call(None, "https://x/EWS", "", "", "<x/>"))
    finally:
        E.STATS.reset(token)
    assert waits and waits[0] > 0
    assert stats["aufrufe"] == 1 and stats["wartezeit"] == pytest.approx(waits[0])
    assert notes and "Takt" in notes[0]


def test_call_reuses_the_authenticated_connection(monkeypatch):
    """Eigene Verbindung je Konto: kurz nach einer erfolgreichen Anfrage genügt eine Anfrage ohne Handschlag."""
    endpoint = "https://reuse/EWS"
    E._NTLM_ONLY.add(endpoint)
    monkeypatch.setattr(E, "_own_session", lambda key, session: ("eigen", True))
    calls = []

    async def fake_ntlm(session, ep, payload, headers, user, pw, domain, timeout):
        calls.append(("ntlm", session))
        return 200, OK.encode(), {}

    fake_post, seen = _server([(200, OK)])
    monkeypatch.setattr(E, "_ntlm_post", fake_ntlm)
    monkeypatch.setattr(E, "_post", fake_post)
    asyncio.run(E.call(None, endpoint, "u", "p", "<x/>"))
    assert calls == [("ntlm", "eigen")] and seen == []      # erste Anfrage: Handschlag
    asyncio.run(E.call(None, endpoint, "u", "p", "<x/>"))
    assert len(calls) == 1 and seen == [""]                  # zweite: ohne Anmeldung, angenommen

    # Server hält die Anmeldung nicht: zweimal in Folge abgelehnt → nicht mehr probieren
    fake_post, seen = _server([(401, "")])
    monkeypatch.setattr(E, "_post", fake_post)
    for _ in range(3):
        asyncio.run(E.call(None, endpoint, "u", "p", "<x/>"))
    assert len(seen) == E.REUSE_GIVE_UP


# ------------------------------------------------------------------ Zwischenspeicher
def test_cache_expires_evicts_and_drops_per_account():
    c = EC.for_account("p1", "srv|u")
    c.put("a", 1, now=0, ttl=10)
    assert c.get("a", 5) == 1 and c.get("a", 11) is None
    for i in range(EC.MAX_ENTRIES + 5):
        c.put(f"k{i}", i, now=0)
    assert len(c) == EC.MAX_ENTRIES and c.get("k0", 1) is None
    other = EC.for_account("p2", "srv|u")
    other.put("x", 1, now=0)
    EC.drop("p1", "srv|u")
    assert len(c) == 0 and len(other) == 0   # dasselbe Postfach: für alle vergessen


# ------------------------------------------------------------------ SOAP-Bausteine
def test_find_messages_many_folders_and_fulltext_in_schema_order():
    body = E.find_messages(["AAA", "BBB"], max_entries=50, query='bericht from:"Erika M"')
    assert body.count("<t:FolderId") == 2 and "<m:Restriction>" not in body
    assert body.index("<m:SortOrder>") < body.index("<m:ParentFolderIds>") < body.index("<m:QueryString>")
    assert "item:ParentFolderId" in body and "&quot;Erika M&quot;" in body
    plain = E.find_messages("inbox", suche="x", von="2026-11-01")
    assert plain.index("<m:Restriction>") < plain.index("<m:SortOrder>")   # Reihenfolge laut Schema
    assert "item:ParentFolderId" not in plain and "QueryString" not in plain
    assert "AdditionalProperties" not in E.find_messages(["A", "B"], props=False, query="x")


def test_aqs_and_mail_folder_selection():
    assert E.aqs("Haushalt 2027", "Erika Muster") == 'Haushalt 2027 from:"Erika Muster"'
    assert E.aqs(None, "erika@x.de") == "from:erika@x.de"
    assert E.aqs("  a   b ", "") == "a b"
    folders = [{"id": "1", "name": "Posteingang", "art": "IPF.Note", "parent": "r"},
               {"id": "2", "name": "Gelöschte Elemente", "art": "IPF.Note", "parent": "r"},
               {"id": "3", "name": "Alt", "art": "IPF.Note", "parent": "2"},
               {"id": "4", "name": "Kalender", "art": "IPF.Appointment", "parent": "r"},
               {"id": "5", "name": "Projekt", "art": "", "parent": "1"}]
    assert E.mail_folder_ids(folders) == ["1", "5"]


def test_get_items_text_and_conversation_requests():
    body = E.get_items_text(["A", "B"])
    assert body.count("<t:ItemId") == 2
    order = [body.index(x) for x in ("<t:BaseShape>Default", "<t:BodyType>Text", "<t:UniqueBodyType>Text",
                                     "<t:MaximumBodySize>", "<t:AdditionalProperties>")]
    assert order == sorted(order)
    assert "item:UniqueBody" in body and "item:ConversationId" in body and "IncludeMimeContent" not in body
    assert "<t:MaximumBodySize>65536<" in body, "Bytes, nicht KB – der GWDG-Exchange liest Bytes"
    conv = E.get_conversation(["C1"], {"from": "message:From"})
    assert 'FieldURI="message:From"' in conv and "<m:MaxItemsToReturn>" in conv
    assert conv.index("<m:FoldersToIgnore>") < conv.index("<m:MaxItemsToReturn>") < conv.index("<m:SortOrder>") \
        < conv.index("<m:Conversations>")


GET_ITEM = f"""<s:Envelope {NS}><s:Body><m:GetItemResponse><m:ResponseMessages>
<m:GetItemResponseMessage ResponseClass="Success"><m:ResponseCode>NoError</m:ResponseCode><m:Items>
<t:Message><t:ItemId Id="U1" ChangeKey="K1"/><t:ParentFolderId Id="F1"/><t:Subject>Re: Haushalt</t:Subject>
<t:Body BodyType="Text" IsTruncated="true">Passt so.\n\n-----Ursprüngliche Nachricht-----\nAlter Text</t:Body>
<t:Attachments><t:FileAttachment><t:AttachmentId Id="X"/><t:Name>plan.pdf</t:Name><t:Size>1200</t:Size></t:FileAttachment>
<t:ItemAttachment><t:AttachmentId Id="Y"/><t:Name>weitergeleitet</t:Name></t:ItemAttachment></t:Attachments>
<t:DateTimeReceived>2026-11-30T09:00:00Z</t:DateTimeReceived>
<t:ToRecipients><t:Mailbox><t:Name>Ich</t:Name><t:EmailAddress>ich@x.de</t:EmailAddress></t:Mailbox></t:ToRecipients>
<t:ConversationId Id="C1"/><t:UniqueBody BodyType="Text">Passt so.</t:UniqueBody>
<t:From><t:Mailbox><t:Name>Erika</t:Name><t:EmailAddress>erika@x.de</t:EmailAddress></t:Mailbox></t:From>
</t:Message></m:Items></m:GetItemResponseMessage>
<m:GetItemResponseMessage ResponseClass="Success"><m:ResponseCode>NoError</m:ResponseCode><m:Items>
<t:Message><t:ItemId Id="U2" ChangeKey="K2"/><t:Subject>Haushalt</t:Subject>
<t:Body BodyType="Text" IsTruncated="true">Erster Text</t:Body><t:ConversationId Id="C1"/>
<t:DateTimeReceived>2026-11-29T09:00:00Z</t:DateTimeReceived></t:Message></m:Items></m:GetItemResponseMessage>
</m:ResponseMessages></m:GetItemResponse></s:Body></s:Envelope>"""

CONV = f"""<s:Envelope {NS}><s:Body><m:GetConversationItemsResponse><m:ResponseMessages>
<m:GetConversationItemsResponseMessage ResponseClass="Success"><m:ResponseCode>NoError</m:ResponseCode>
<m:Conversation><t:ConversationId Id="C1"/><t:ConversationNodes>
<t:ConversationNode><t:Items><t:Message><t:ItemId Id="U2"/><t:Subject>Haushalt</t:Subject>
<t:DateTimeReceived>2026-11-29T09:00:00Z</t:DateTimeReceived><t:UniqueBody>Erster Text</t:UniqueBody></t:Message></t:Items></t:ConversationNode>
<t:ConversationNode><t:Items><t:Message><t:ItemId Id="U0"/><t:ParentFolderId Id="FS1"/><t:Subject>Haushalt?</t:Subject>
<t:DateTimeReceived>2026-11-28T09:00:00Z</t:DateTimeReceived><t:UniqueBody>Wie steht es?</t:UniqueBody></t:Message></t:Items></t:ConversationNode>
<t:ConversationNode><t:Items><t:Message><t:ItemId Id="U1"/><t:Subject>Re: Haushalt</t:Subject>
<t:DateTimeReceived>2026-11-30T09:00:00Z</t:DateTimeReceived><t:UniqueBody>Passt so.</t:UniqueBody></t:Message></t:Items></t:ConversationNode>
</t:ConversationNodes></m:Conversation></m:GetConversationItemsResponseMessage></m:ResponseMessages>
</m:GetConversationItemsResponse></s:Body></s:Envelope>"""


def test_parse_full_new_part_attachments_and_truncation():
    rows = E.parse_full(GET_ITEM)
    assert [r["uid"] for r in rows] == ["U1", "U2"], "angehängte Nachrichten zählen nicht als Mail"
    first = rows[0]
    assert first["text"] == "Passt so." and first["neuer_teil"] and "Alter Text" in first["text_voll"]
    assert first["von"] == "Erika <erika@x.de>" and first["an"] == "Ich <ich@x.de>"
    assert [a["name"] for a in first["anhaenge"]] == ["plan.pdf", "weitergeleitet"]
    assert not first["gekuerzt"], "der ganze Text ist abgeschnitten, der gezeigte neue Teil nicht"
    assert first["conversation_id"] == "C1" and first["ordner_id"] == "F1"
    assert rows[1]["gekuerzt"] and rows[1]["text"] == "Erster Text" and not rows[1]["neuer_teil"]
    assert [r["uid"] for r in E.parse_full(CONV)] == ["U2", "U0", "U1"]


# ------------------------------------------------------------------ Werkzeuge
class _Store:
    def __init__(self):
        self.data = {}

    def fields(self, key):
        return dict(self.data.get(key) or {})

    def remember(self, key, fields):
        self.data[key] = dict(fields)

    async def async_save(self):
        pass


CRED = {"type": "ews", "fields": {"url": "https://x/EWS/Exchange.asmx", "username": "u", "password": "p"}}
KEY = "https://x/EWS/Exchange.asmx|u"


def _long(rows: list[dict]) -> list[str]:
    """Die Ausgabe trägt kurze Kennungen – für den Vergleich zurück auf die ItemIds der Testantworten."""
    return [IDS.resolve(KEY, r["uid"]) for r in rows]


FOLDERS = f"""<s:Envelope {NS}><s:Body><m:FindFolderResponse><m:ResponseMessages><m:FindFolderResponseMessage
ResponseClass="Success"><m:ResponseCode>NoError</m:ResponseCode><m:RootFolder><t:Folders>
<t:Folder><t:FolderId Id="F1"/><t:ParentFolderId Id="R"/><t:DisplayName>Posteingang</t:DisplayName><t:FolderClass>IPF.Note</t:FolderClass></t:Folder>
<t:Folder><t:FolderId Id="FS1"/><t:ParentFolderId Id="R"/><t:DisplayName>Gesendete Elemente</t:DisplayName><t:FolderClass>IPF.Note</t:FolderClass></t:Folder>
<t:Folder><t:FolderId Id="DEL"/><t:ParentFolderId Id="R"/><t:DisplayName>Gelöschte Elemente</t:DisplayName><t:FolderClass>IPF.Note</t:FolderClass></t:Folder>
</t:Folders></m:RootFolder></m:FindFolderResponseMessage></m:ResponseMessages></m:FindFolderResponse></s:Body></s:Envelope>"""
FOUND = f"""<s:Envelope {NS}><s:Body><m:FindItemResponse><m:ResponseMessages><m:FindItemResponseMessage
ResponseClass="Success"><m:ResponseCode>NoError</m:ResponseCode><m:RootFolder TotalItemsInView="2"><t:Items>
<t:Message><t:ItemId Id="U1"/><t:ParentFolderId Id="F1"/><t:Subject>Re: Haushalt</t:Subject>
<t:DateTimeReceived>2026-11-30T09:00:00Z</t:DateTimeReceived><t:IsRead>false</t:IsRead></t:Message>
<t:Message><t:ItemId Id="U0"/><t:ParentFolderId Id="FS1"/><t:Subject>Haushalt?</t:Subject>
<t:DateTimeReceived>2026-10-01T09:00:00Z</t:DateTimeReceived><t:IsRead>true</t:IsRead></t:Message>
</t:Items></m:RootFolder></m:FindItemResponseMessage></m:ResponseMessages></m:FindItemResponse></s:Body></s:Envelope>"""


def _ctx():
    store = _Store()
    store.remember("https://x/EWS/Exchange.asmx|u", {g: v[0] for g, v in E.MAIL_FIELD_GROUPS.items()})
    return types.SimpleNamespace(session=None, user_id="p1", manager=types.SimpleNamespace(ews=store))


def _fake(monkeypatch, answer):
    bodies = []

    async def fake_call(ctx, cred, body):
        bodies.append(body)
        return answer(body)

    monkeypatch.setattr(EW, "call", fake_call)
    return bodies


def _answer(body):
    if "<m:FindFolder" in body:
        return {"ok": True, "raw": FOLDERS}
    if "<m:FindItem" in body:
        return {"ok": True, "total": 2, "raw": FOUND}
    if "<m:GetConversationItems" in body:
        return {"ok": True, "raw": CONV}
    if "<m:GetItem" in body:
        return {"ok": True, "raw": GET_ITEM}
    raise AssertionError(body[:200])


def test_mail_list_fulltext_over_all_folders_in_one_call(monkeypatch):
    bodies = _fake(monkeypatch, _answer)
    ctx = _ctx()
    out = asyncio.run(EW.list_messages(ctx, CRED, {"suche": "Haushalt", "absender": "Erika"}))
    finds = [b for b in bodies if "<m:FindItem" in b]
    assert len(finds) == 1 and "<m:QueryString>Haushalt from:Erika</m:QueryString>" in finds[0]
    assert finds[0].count("<t:FolderId") == 2, "Posteingang und Gesendet, nicht der Papierkorb"
    assert [r["ordner"] for r in out["nachrichten"]] == ["Posteingang", "Gesendete Elemente"]
    # dieselbe Suche noch einmal: aus dem Zwischenspeicher, keine Anfrage
    n = len(bodies)
    again = asyncio.run(EW.list_messages(ctx, CRED, {"suche": "Haushalt", "absender": "Erika"}))
    assert len(bodies) == n and again["zwischengespeichert"]
    # Zeitraum und „ungelesen“ filtert der Client
    out = asyncio.run(EW.list_messages(ctx, CRED, {"suche": "Haushalt", "von": "2026-11-01", "ungelesen": True}))
    assert _long(out["nachrichten"]) == ["U1"]


def test_mail_list_falls_back_when_the_server_has_no_fulltext(monkeypatch):
    def answer(body):
        if "<m:QueryString>" in body:
            raise EW.MailEwsError("HTTP 500: Exchange meldet einen Serverfehler – The request is invalid.")
        return _answer(body)

    bodies = _fake(monkeypatch, answer)
    ctx = _ctx()
    out = asyncio.run(EW.list_messages(ctx, CRED, {"suche": "Haushalt"}))
    finds = [b for b in bodies if "<m:FindItem" in b]
    assert len(finds) == 2 and "<m:Restriction>" in finds[1] and finds[1].count("<t:FolderId") == 2
    assert out["gezeigt"] == 2 and "nur im Betreff" in out["volltext"]
    EC.reset()
    bodies.clear()
    asyncio.run(EW.list_messages(ctx, CRED, {"suche": "Haushalt"}))
    assert not any("<m:QueryString>" in b for b in bodies), "gemerkt: dieser Server kann kein AQS"


def test_mail_list_fulltext_per_folder_when_the_server_cannot_do_many(monkeypatch):
    """GWDG: „Shared folder search cannot be performed on multiple folders“ – dann Volltext je Ordner für die
    wichtigsten, Betreff für den Rest; einmal gemerkt, ohne erneuten Fehlversuch."""
    def answer(body):
        if "<m:QueryString>" in body and body.count("<t:FolderId") > 1:
            raise EW.MailEwsError("Volltextsuche fehlgeschlagen: Shared folder search cannot be performed on "
                                  "multiple folders.")
        return _answer(body)

    bodies = _fake(monkeypatch, answer)
    monkeypatch.setattr(EW, "SPREAD", 1)
    ctx = _ctx()
    out = asyncio.run(EW.list_messages(ctx, CRED, {"suche": "Haushalt"}))
    finds = [b for b in bodies if "<m:FindItem" in b]
    # 1 Fehlversuch über alle, dann Posteingang mit Volltext, Gesendete (Rest) über den Betreff
    assert len(finds) == 3 and "<m:QueryString>" in finds[1] and finds[1].count("<t:FolderId") == 1
    assert "<m:Restriction>" in finds[2] and "<m:QueryString>" not in finds[2]
    assert "Volltext in den 1 wichtigsten" in out["volltext"] and out["gezeigt"] == 2
    assert ctx.manager.ews.fields("https://x/EWS/Exchange.asmx|u|aqs") == {"aqs": "einzeln"}
    EC.reset()
    bodies.clear()
    asyncio.run(EW.list_messages(ctx, CRED, {"suche": "Haushalt"}))
    finds = [b for b in bodies if "<m:FindItem" in b]
    assert len(finds) == 2, "kein erneuter Fehlversuch über alle Ordner"


def test_manual_tells_how_to_search_and_summarise_mails():
    """Die versteckte Anleitung für Exchange: 0 Treffer sind belastbar, lange Zusammenfassungen haben eine feste Form."""
    text = " ".join(_pkg("selfdoc").MANUAL.split())
    assert "0 Treffer der Volltextsuche sind belastbar" in text
    assert "Zusammenfassungen vieler Mails: oben zwei, drei Sätze zum Stand" in text
    assert "eine Zeile je Ereignis (Datum – wer – was)" in text and "Offenes und nächste Schritte" in text


EMPTY = FOUND.replace('TotalItemsInView="2"', 'TotalItemsInView="0"').split("<t:Items>")[0] + \
    "<t:Items></t:Items>" + FOUND.split("</t:Items>")[1]


@pytest.mark.parametrize("spread", [False, True])
def test_mail_list_zero_fulltext_hits_say_stop_searching(monkeypatch, spread):
    """0 Treffer im Volltext: das Ergebnis sagt dem Modell, dass es nicht weitersuchen soll (auch je Ordner)."""
    def answer(body):
        if "<m:FindItem" in body:
            if spread and "<m:QueryString>" in body and body.count("<t:FolderId") > 1:
                raise EW.MailEwsError("Shared folder search cannot be performed on multiple folders.")
            return {"ok": True, "total": 0, "raw": EMPTY}
        return _answer(body)

    _fake(monkeypatch, answer)
    out = asyncio.run(EW.list_messages(_ctx(), CRED, {"suche": "Gibtsnicht"}))
    assert out["treffer"] == 0 and out["nachrichten"] == []
    assert out["hinweis"] == EW.NO_HITS and "belastbar" in out["hinweis"]
    assert ("volltext" in out) == spread


def test_mail_read_batch_cache_and_thread(monkeypatch):
    bodies = _fake(monkeypatch, _answer)
    ctx = _ctx()
    out = asyncio.run(EW.read_messages(ctx, CRED, {}, ["U1", "U2"]))
    assert len(bodies) == 1 and _long(out["nachrichten"]) == ["U1", "U2"]
    assert out["nachrichten"][0]["text"] == "Passt so." and out["nachrichten"][0]["nur_neuer_teil"]
    assert out["nachrichten"][1]["gekuerzt"] and "hinweis" in out
    # gelesen ist gelesen: kein zweiter Aufruf
    single = asyncio.run(EW.read_messages(ctx, CRED, {"ordner": "inbox"}, ["U1"]))
    assert len(bodies) == 1 and _long([single]) == ["U1"] and single["ordner"] == "inbox"
    # mit Verlauf: ein Aufruf für den ganzen Verlauf (+ Ordnerliste), ohne die schon gelesene Mail
    out = asyncio.run(EW.read_messages(ctx, CRED, {"verlauf": True}, ["U1"]))
    assert sum("<m:GetConversationItems" in b for b in bodies) == 1
    assert _long(out["verlauf"]) == ["U0", "U2"] and out["verlauf_anzahl"] == 3
    assert out["verlauf"][0]["ordner"] == "Gesendete Elemente"


def test_mail_read_full_uses_mime_and_writes_clear_the_cache(monkeypatch):
    calls = []

    async def fake_read(ctx, cred, a):
        calls.append(a["uid"])
        return {"uid": a["uid"], "text": "ganz"}

    monkeypatch.setattr(EW, "read_message", fake_read)
    ctx = _ctx()
    out = asyncio.run(EW.read_messages(ctx, CRED, {"vollstaendig": True}, ["U1", "U2"]))
    assert calls == ["U1", "U2"] and len(out["nachrichten"]) == 2
    cache = EW._cache(ctx, CRED)
    cache.put("mail:U1", {"uid": "U1"}, now=__import__("time").time())
    EW._forget(ctx, CRED)
    assert len(cache) == 0


def test_mail_read_falls_back_to_mime_when_text_shape_is_rejected(monkeypatch):
    def answer(body):
        if "UniqueBodyType" in body:
            raise EW.MailEwsError("HTTP 500: Exchange meldet einen Serverfehler – The request is invalid.")
        return _answer(body)

    _fake(monkeypatch, answer)

    async def fake_read(ctx, cred, a):
        return {"uid": a["uid"], "betreff": "B", "von": "v", "an": "a", "datum": "d", "text": "MIME-Text"}

    monkeypatch.setattr(EW, "read_message", fake_read)
    out = asyncio.run(EW.read_messages(_ctx(), CRED, {}, ["U9"]))
    assert _long([out]) == ["U9"] and out["text"] == "MIME-Text"


def test_busy_stops_the_thread_and_keeps_the_mail(monkeypatch):
    def answer(body):
        if "<m:GetConversationItems" in body:
            raise EW.MailEwsBusy("ErrorServerBusy: Exchange bremst gerade")
        return _answer(body)

    _fake(monkeypatch, answer)
    with pytest.raises(EW.MailEwsBusy):
        asyncio.run(EW.read_messages(_ctx(), CRED, {"verlauf": True}, ["U1"]))

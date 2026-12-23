"""Meldestelle (ADR-0029) in Home Assistant: Auslöser, Rechte, Geheimnisse, Protokoll und Neustart. Kein echter Versand."""
from __future__ import annotations

import json

import pytest

DOMAIN = "llmitmir"
PASSWORT = "nur-im-test"  # secret-scan:ignore


async def _ws(client, typ: str, **kw):
    await client.send_json_auto_id({"type": f"{DOMAIN}/{typ}", **kw})
    while (msg := await client.receive_json()).get("type") != "result":
        pass
    return msg


async def _ok(client, typ: str, **kw):
    msg = await _ws(client, typ, **kw)
    assert msg["success"], msg
    return msg["result"]


@pytest.fixture
def post(llmitmir):
    """Fängt jede E-Mail ab, bevor eine Verbindung entsteht."""
    raus = []
    kanal = next(k for k in llmitmir["manager"].meldestelle.kanaele if k.name == "email")
    kanal._smtp = lambda host, user, pw, msg, connect, modus: raus.append((host, user, pw, msg, modus)) or {}
    return raus


def _einstellungen(uid: str, **email) -> dict:
    return {"email": {"an": True, "host": "mail.example.org", "port": 587, "verschluesselung": "starttls",
                      "absender": "bot@example.org", "benutzer": "bot", "passwort": PASSWORT, **email},
            "push": False, "basis": "https://ha.example.org/llmitmir", "uhrzeit": "08:00", "empfaenger": {uid: "admin@example.org"}}


async def test_einrichten_testen_erledigen(hass, llmitmir, hass_ws_client, hass_admin_user, post):
    m, uid = llmitmir["manager"], hass_admin_user.id
    admin = await hass_ws_client(hass)
    m.audit._buffer.clear()
    v = await _ok(admin, "meldestelle/get")
    assert v["einstellungen"]["email"]["an"] is False and v["meldungen"] == []
    v = await _ok(admin, "meldestelle/save", einstellungen=_einstellungen(uid), base=v["rev"])
    assert v["einstellungen"]["email"]["passwort"] == "•••" and PASSWORT not in json.dumps(v)
    assert PASSWORT not in json.dumps(await _ok(admin, "admin/get"))
    assert PASSWORT not in json.dumps(await _ok(admin, "bootstrap"), default=str)
    assert (await _ws(admin, "meldestelle/save", einstellungen=v["einstellungen"], base=0))["error"]["code"] == "conflict"
    # Unverändert mit Maske gespeichert: das Passwort bleibt
    await _ok(admin, "meldestelle/save", einstellungen={**v["einstellungen"], "uhrzeit": "09:00"}, base=v["rev"])
    assert m.config.data["meldestelle"]["email"]["passwort"] == PASSWORT
    r = await _ok(admin, "meldestelle/test")
    assert r["ok"] and post[0][:3] == ("mail.example.org:587", "bot", PASSWORT) and post[0][4] == "starttls"
    await m.meldestelle.melden("anbieter_abgelehnt", "main", ["Geheimer Anbieter"])
    await m.meldestelle.versenden()   # wartet auf den Versand, den melden() schon angestoßen hat
    assert len(post) == 2 and "Geheimer Anbieter" not in post[1][3].as_string()
    assert (await _ok(admin, "bootstrap"))["meldungen"] == {"offen": 1, "stoerung": False}
    mid = (await _ok(admin, "meldestelle/get"))["meldungen"][0]["id"]
    v = await _ok(admin, "meldestelle/erledigt", meldung=mid)
    assert v["meldungen"][0]["erledigt_von"] == hass_admin_user.name and m.meldestelle.kurz()["offen"] == 0
    eintraege = [e for e in m.audit._buffer if str(e.get("tool") or "").startswith("meldestelle")]
    assert [e["tool"] for e in eintraege] == ["meldestelle_save", "meldestelle_save", "meldestelle_test", "meldestelle_erledigt"]
    text = json.dumps(eintraege)
    assert not [w for w in (PASSWORT, "example.org", "Geheimer Anbieter", "09:00") if w in text]


async def test_nur_fuer_admins(hass, llmitmir, hass_ws_client, hass_read_only_access_token, hass_read_only_user):
    m = llmitmir["manager"]
    m.config.data["allowed_users"] = [hass_read_only_user.id]
    person = await hass_ws_client(hass, hass_read_only_access_token)
    for typ, kw in (("get", {}), ("save", {"einstellungen": {}}), ("erledigt", {"meldung": "x"}), ("test", {})):
        assert (await _ws(person, f"meldestelle/{typ}", **kw))["error"]["code"] == "unauthorized"
    assert (await _ok(person, "bootstrap"))["meldungen"] is None


class Anbieter:
    """Ersetzt nur den Abruf der Modellliste."""

    def __init__(self, m, monkeypatch):
        self.modelle, self.status = ["a"], 200
        monkeypatch.setattr(m.provider, "list_models", self.liste)

    async def liste(self, _key):
        from custom_components.llmitmir.provider import ProviderError

        if self.status != 200:
            raise ProviderError("HTTP: geheimer Fehlertext", status=self.status)
        return [{"id": x, "status": "ready"} for x in self.modelle]


async def test_neues_modell_wird_gemeldet_ohne_freigaben_zu_aendern(hass, llmitmir, hass_admin_user, monkeypatch):
    m = llmitmir["manager"]
    m.config.data["shared_key"] = "zentral"
    a = Anbieter(m, monkeypatch)
    m.config.data["models"]["known"] = []
    await m.refresh_models(max_age=0)
    assert m.meldestelle.offene() == []                  # erste Liste: nichts ist „neu“
    a.modelle.append("b")
    await m.refresh_models(max_age=0)
    await m.refresh_models(max_age=0)
    x, = m.meldestelle.offene()
    assert (x["art"], x["angaben"], x["anzahl"]) == ("neues_modell", ["b"], 1)
    assert "b" in m.config.data["models"]["enabled"]     # wie bisher


async def test_anbieter_dauerhaft_gestoert_und_wieder_gut(hass, llmitmir, monkeypatch, freezer):
    m = llmitmir["manager"]
    m.config.data["shared_key"] = "zentral"
    a = Anbieter(m, monkeypatch)
    a.status = 401
    for i in range(5):
        assert m.meldestelle.offene() == [], i
        await m.refresh_models(max_age=0)
        freezer.tick(180)
    x, = m.meldestelle.offene()
    assert x["art"] == "anbieter_abgelehnt" and "geheimer Fehlertext" not in json.dumps(m.meldestelle.stand)
    a.status = 200
    await m.refresh_models(max_age=0)
    assert m.meldestelle.offene()[0]["behoben"]
    # Der Anbieter prüft den Schlüssel bei der Liste nicht, lehnt ihn im Chat aber ab
    m.provider.key_state("zentral").refused = 3
    assert m._befund_haupt("zentral", 200) == "anbieter_abgelehnt"
    # Der Schlüssel einer einzelnen Person zählt nicht als abgelehnt, ein Ausfall schon
    assert m._befund_haupt("person", 401) is None and m._befund_haupt("person", 0) == "anbieter_nicht_erreichbar"


async def test_stand_uebersteht_neuladen(hass, llmitmir, hass_admin_user, post):
    from custom_components.llmitmir import meldekanaele as MK

    m = llmitmir["manager"]
    m.config.data["meldestelle"] = _einstellungen(hass_admin_user.id)
    await m.config.async_save()
    await m.meldestelle.melden("anbieter_nicht_erreichbar", "main")
    await m.meldestelle.versenden()
    assert len(post) == 1
    await m.meldestelle.versenden()
    neu = MK.einrichten(m, m._meldungen)                 # wie beim Start: leer, dann von der Platte
    neu.kanaele[0]._smtp = m.meldestelle.kanaele[0]._smtp
    neu.laden(await m._meldungen.async_load())
    await neu.versenden()
    assert len(post) == 1 and neu.kurz()["offen"] == 1


async def test_push_nutzt_das_geraet_der_person(hass, llmitmir, hass_admin_user, monkeypatch):
    from custom_components.llmitmir import notifydevices as ND

    m, gesendet = llmitmir["manager"], []

    async def geraete(_hass):
        return [{"key": "g1", "name": "Handy", "service": "notify.mobile_app_x", "entity_id": "", "user_id": hass_admin_user.id}]

    async def senden(_hass, geraet, titel, text, url="", tag="", context=None):
        gesendet.append((geraet["key"], titel, text, url))

    monkeypatch.setattr(ND, "async_devices", geraete)
    monkeypatch.setattr(ND, "async_send", senden)
    m.config.data["meldestelle"] = {"push": True}
    await m.meldestelle.melden("anbieter_abgelehnt", "main", ["Geheimer Anbieter"])
    await m.meldestelle.versenden()
    (g, titel, text, url), = gesendet
    assert g == "g1" and url == "/llmitmir/admin/meldungen" and "Geheimer Anbieter" not in titel + text

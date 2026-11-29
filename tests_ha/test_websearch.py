"""Recherchestufen der Websuche in einem echten Home Assistant (ADR-0009): Einstellung speichern und laden, Test-Befehl
nur für Admins, `web_search` mit der gespeicherten Einstellung und einem echten Lauf (Zähler für gründliche Suchen).

SearXNG selbst wird nicht angesprochen: `tools.web._searxng` und `_ddg` liefern vorbereitete Antworten.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

DOMAIN = "llmitmir"
WEB = "custom_components.llmitmir.tools.web"

OK = {"results": [{"title": "Eins", "url": "https://a.example/1", "content": "Auszug", "engines": ["bing", "yahoo"]},
                  {"title": "Zwei", "url": "https://b.example/2", "content": "Auszug", "engines": ["startpage"]}],
      "unresponsive_engines": [["duckduckgo", "CAPTCHA"]]}


async def _ws(client, typ: str, **kw) -> dict:
    await client.send_json_auto_id({"type": f"{DOMAIN}/{typ}", **kw})
    return await client.receive_json()


async def _ok(client, typ: str, **kw):
    msg = await _ws(client, typ, **kw)
    assert msg["success"], msg
    return msg["result"]


def _ctx(hass, m, user, st, run_id="rs1"):
    from custom_components.llmitmir.agent import Run, ToolContext

    chat = {"id": run_id, "kind": "chat", "model": "glm-5.3", "title": "Suche", "messages": []}
    return ToolContext(m, user, st, chat, Run(id=run_id, user_id=user.id, chat_id=run_id, kind="chat"), None)


async def test_admin_view_has_filled_settings_and_defaults(hass, llmitmir, hass_ws_client):
    admin = await hass_ws_client(hass)
    s = (await _ok(admin, "admin/get"))["search"]
    assert s["provider"] == "duckduckgo" and s["depth_default"] == "normal" and s["depth_max"] == "gruendlich"
    assert s["ddg_fallback"] is True and s["stages"] == ["schnell", "normal", "gruendlich"]
    assert s["engines"]["schnell"] == ["bing", "startpage"] and s["engine_defaults"]["gruendlich"][:2] == ["bing", "startpage"]


async def test_old_stored_setting_without_new_keys_still_works(hass, llmitmir, hass_ws_client):
    llmitmir["manager"].config.data["search"] = {"provider": "searxng", "searxng_url": "http://searxng:8080"}
    admin = await hass_ws_client(hass)
    s = (await _ok(admin, "admin/get"))["search"]
    assert s["provider"] == "searxng" and s["depth_max"] == "gruendlich" and s["ddg_fallback"] is True


async def test_saving_cleans_and_keeps_only_changed_lists(hass, llmitmir, hass_ws_client):
    m = llmitmir["manager"]
    admin = await hass_ws_client(hass)
    view = await _ok(admin, "admin/save", config={"search": {
        "provider": "searxng", "searxng_url": " http://searxng:8080 ", "depth_default": "gruendlich", "depth_max": "normal",
        "ddg_fallback": False,
        "engines": {"schnell": ["bing", "startpage"], "normal": "Bing, mojeek\nbing", "gruendlich": ["x" * 80]}}})
    stored = m.config.data["search"]
    assert stored["searxng_url"] == "http://searxng:8080" and stored["depth_default"] == "normal"  # auf die Höchststufe gekappt
    assert stored["depth_max"] == "normal" and stored["ddg_fallback"] is False
    assert stored["engines"] == {"normal": ["bing", "mojeek"]}  # „schnell“ = Vorgabe, ungültiger Name entfällt
    assert view["search"]["engines"]["normal"] == ["bing", "mojeek"] and view["search"]["engines"]["gruendlich"] == [
        "bing", "startpage", "yahoo", "mojeek", "brave", "duckduckgo"]
    # was die Oberfläche zurückschickt (alle Listen, Vorgaben), ändert nichts
    again = await _ok(admin, "admin/save", config={"search": view["search"]})
    assert m.config.data["search"] == stored and again["search"] == view["search"]


async def test_saving_half_typed_input_is_not_rejected(hass, llmitmir, hass_ws_client):
    """Auto-Save speichert beim Tippen: eine halbe Adresse oder ein kaputter Wert darf nie abgelehnt werden."""
    admin = await hass_ws_client(hass)
    msg = await _ws(admin, "admin/save", config={"search": {"provider": "searxng", "searxng_url": "htt", "depth_max": 5,
                                                              "engines": {"normal": 7}}})
    assert msg["success"], msg
    assert llmitmir["manager"].config.data["search"]["searxng_url"] == "htt"


async def test_search_test_is_for_admins_only(hass, llmitmir, hass_ws_client, hass_admin_user, hass_read_only_user,
                                              hass_read_only_access_token):
    admin = await hass_ws_client(hass)
    await _ok(admin, "admin/save", config={"allowed_users": [hass_admin_user.id, hass_read_only_user.id]})
    user = await hass_ws_client(hass, hass_read_only_access_token)
    msg = await _ws(user, "admin/search_test")
    assert not msg["success"] and msg["error"]["code"] == "unauthorized"


async def test_search_test_reports_each_engine(hass, llmitmir, hass_ws_client):
    admin = await hass_ws_client(hass)
    res = await _ok(admin, "admin/search_test")  # Standard ist DuckDuckGo: kein SearXNG zum Testen
    assert res["ok"] is False and "SearXNG" in res["error"]
    await _ok(admin, "admin/save", config={"search": {"provider": "searxng", "searxng_url": "http://searxng:8080"}})
    with patch(f"{WEB}._searxng", AsyncMock(return_value=(OK, ""))) as call:
        res = await _ok(admin, "admin/search_test")
    status = {r["engine"]: r["status"] for r in res["engines"]}
    assert res["ok"] and status["bing"] == "ok" and status["duckduckgo"] == "CAPTCHA" and status["mojeek"] == "keine Treffer"
    assert call.await_args.args[2]["engines"] == "bing,startpage,yahoo,mojeek,brave,duckduckgo"
    # ungespeicherte Eingaben aus der Oberfläche gelten für den Test, ohne zu speichern
    with patch(f"{WEB}._searxng", AsyncMock(return_value=(None, "HTTP 403"))):
        res = await _ok(admin, "admin/search_test", search={"provider": "searxng", "searxng_url": "http://anders:1"})
    assert res == {"ok": False, "error": "HTTP 403", "engines": []}
    assert llmitmir["manager"].config.data["search"]["searxng_url"] == "http://searxng:8080"


async def test_web_search_uses_the_saved_setting_and_counts_deep_searches_per_run(hass, llmitmir, hass_ws_client,
                                                                                   hass_admin_user):
    from custom_components.llmitmir.tools import REGISTRY
    from custom_components.llmitmir.tools import web as W

    m = llmitmir["manager"]
    admin = await hass_ws_client(hass)
    await _ok(admin, "admin/save", config={"search": {"provider": "searxng", "searxng_url": "http://searxng:8080",
                                                       "engines": {"schnell": ["mojeek"]}}})
    W.PAUSES.clear()
    W.CACHE._d.clear()
    st = await m.user_store(hass_admin_user.id)
    ctx = _ctx(hass, m, hass_admin_user, st)
    tool = REGISTRY["web_search"]
    mock = AsyncMock(return_value=(OK, ""))
    with patch(f"{WEB}._searxng", mock):
        quick = await tool.handler(ctx, {"anfrage": "a", "tiefe": "schnell"})
        stages = [(await tool.handler(ctx, {"anfrage": f"frage {i}", "tiefe": "gruendlich"}))["tiefe"] for i in range(4)]
    assert mock.await_args_list[0].args[2]["engines"] == "mojeek" and quick["tiefe"] == "schnell"
    assert stages == ["gruendlich"] * 3 + ["normal"]
    assert quick["ergebnisse"][0]["engines"] == ["bing", "yahoo"]
    assert "duckduckgo" in W.PAUSES.active()          # CAPTCHA gemerkt
    # ein anderer Lauf fängt wieder bei null an
    ctx2 = _ctx(hass, m, hass_admin_user, st, "rs2")
    with patch(f"{WEB}._searxng", AsyncMock(return_value=(OK, ""))):
        assert (await tool.handler(ctx2, {"anfrage": "neu", "tiefe": "gruendlich"}))["tiefe"] == "gruendlich"
    W.PAUSES.clear()
    W.CACHE._d.clear()


async def test_web_search_falls_back_to_duckduckgo_unless_switched_off(hass, llmitmir, hass_ws_client, hass_admin_user):
    from custom_components.llmitmir.tools import REGISTRY
    from custom_components.llmitmir.tools import web as W

    m = llmitmir["manager"]
    admin = await hass_ws_client(hass)
    cfg = {"provider": "searxng", "searxng_url": "http://searxng:8080"}
    st = await m.user_store(hass_admin_user.id)
    tool = REGISTRY["web_search"]
    W.PAUSES.clear()
    W.CACHE._d.clear()
    hits = [{"titel": "DDG", "url": "https://d.example", "auszug": ""}]
    with patch(f"{WEB}._searxng", AsyncMock(return_value=(None, "nicht erreichbar oder ungültige Antwort"))), \
            patch(f"{WEB}._ddg", AsyncMock(return_value=(hits, ""))) as ddg:
        await _ok(admin, "admin/save", config={"search": cfg})
        res = await tool.handler(_ctx(hass, m, hass_admin_user, st), {"anfrage": "x"})
        assert res["rueckfall"] == "duckduckgo" and ddg.await_count == 1
        await _ok(admin, "admin/save", config={"search": {**cfg, "ddg_fallback": False}})
        res = await tool.handler(_ctx(hass, m, hass_admin_user, st), {"anfrage": "y"})
        assert isinstance(res, str) and res.startswith("Fehler: Suche nicht möglich") and ddg.await_count == 1


async def test_widening_the_web_search_needs_a_confirmation(hass, llmitmir, hass_ws_client):
    """Auto-Save: Mehr Suchmaschinen oder der Rückfall auf DuckDuckGo sind heikel (mehr Anbieter sehen den Suchtext)."""
    m = llmitmir["manager"]
    admin = await hass_ws_client(hass)
    cfg = {"provider": "searxng", "searxng_url": "http://searxng:8080", "depth_max": "normal", "ddg_fallback": False}
    await _ok(admin, "admin/save", config={"search": cfg})        # erste Einrichtung: keine Rückfrage
    base = {"search": (await _ok(admin, "admin/get"))["revisions"].get("search", 0)}
    msg = await _ws(admin, "admin/save", config={"search": {**cfg, "depth_max": "gruendlich", "ddg_fallback": True}}, base=base)
    assert not msg["success"] and msg["error"]["code"] == "confirm"
    assert "DuckDuckGo" in msg["error"]["message"] and "mojeek" in msg["error"]["message"]
    assert m.config.data["search"]["depth_max"] == "normal" and m.config.data["search"]["ddg_fallback"] is False
    ok = await _ws(admin, "admin/save", config={"search": {**cfg, "depth_max": "gruendlich", "ddg_fallback": True}},
                   base=base, confirmed=True)
    assert ok["success"] and m.config.data["search"]["depth_max"] == "gruendlich"
    # weniger ist nie heikel (auch nicht als „Rückgängig“)
    base = {"search": ok["result"]["revisions"]["search"]}
    back = await _ws(admin, "admin/save", config={"search": {**cfg, "depth_max": "schnell", "ddg_fallback": False}}, base=base)
    assert back["success"], back

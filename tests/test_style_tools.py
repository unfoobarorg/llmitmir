"""Werkzeuge zum Schreibstil (tools/style.py) mit Attrappen statt Home Assistant und Modell."""
from __future__ import annotations

import asyncio
import json

from _lm import load, load_all_tools

TOOLS = load_all_tools()
STY = load("tools.style")
SP = load("styleprofile")

PARTIAL = {"regeln": ["Duzt im Team"], "wendungen": ["Passt so"], "beispiele": ["Danke dir, passt so!"]}
PROFILE = {"allgemein": ["Kurze Sätze"], "abschnitte": {"kollegial": {"regeln": ["Duzt"], "beispiele": ["Passt, danke!"]}}}
SAMPLES = {"probetexte": [{"aufgabe": "Absage", "text": "Hi, klappt leider nicht."}]}


class Store:
    def __init__(self):
        self.meta = {"skills": {}, "credentials": {}, "settings": {}}
        self.saved = 0

    async def async_save_meta(self):
        self.saved += 1


class Manager:
    def __init__(self, cfg=None):
        self.config = type("Cfg", (), {"data": cfg or {}})()
        self.calls: list[list[dict]] = []
        self.status: list[str] = []

    def is_external(self, key):
        return key.startswith("ext:")

    def default_model(self, user_id, role):
        return "intern-1"

    async def complete(self, user_id, model, messages, **kw):
        assert not self.is_external(model)
        self.calls.append(messages)
        system = messages[0]["content"]
        if "fasst Stilanalysen" in system:
            return json.dumps(PROFILE)
        if "Texte im Namen" in system:
            return json.dumps(SAMPLES)
        return "```json\n" + json.dumps(PARTIAL) + "\n```"

    async def _status(self, run, phase, detail):
        self.status.append(detail["label"])

    def emit(self, user_id, ev):
        pass

    async def mark_internal(self, store, chat, found):
        chat.setdefault("internal", []).extend(found)


class Ctx:
    def __init__(self, cfg=None, external=False, task=None, model="intern-1"):
        self.manager, self.store = Manager(cfg), Store()
        self.user_id, self.files_id, self.chat = "u1", "c1", {"id": "c1", "model": model}
        self.external, self.task, self.run = external, task, None


TEXT = ("Hallo Kim,\n\ndanke dir für die schnelle Antwort! Ich schau mir das morgen an und melde mich dann.\n\n"
        "Viele Grüße\nJo")


def _run(coro):
    return asyncio.run(coro)


def test_collect_analyze_and_save_flow():
    ctx = Ctx(model="ext:claude")  # externes Chat-Modell: ausgewertet wird trotzdem nur intern …
    ctx.external = False            # … aber nur, wenn der Lauf selbst intern ist (siehe unten)
    out = _run(STY.style_collect(ctx, {"quelle": "text", "text": TEXT}))
    assert out["neu_gelesen"] == 1 and out["gesamt"]["texte"] == 1 and "Texte selbst" in out["hinweis"]
    assert TEXT not in json.dumps(out, ensure_ascii=False)  # das Modell sieht die Texte nicht
    res = _run(STY.style_analyze(ctx, {"hinweise": "Ich duze Kollegen"}))
    assert res["profil"]["allgemein"] == ["Kurze Sätze"] and res["probetexte"][0]["aufgabe"] == "Absage"
    assert len(ctx.manager.calls) == 3 and "Ich duze Kollegen" in ctx.manager.calls[0][1]["content"]
    assert ctx.manager.status == ["Schreibstil lernen (1/1)"]
    assert ctx.chat["internal"] == [("skill", SP.PROFILE_NAME)]  # Chat für externe Modelle gesperrt
    ch = _run(STY.style_profile_save_preview(ctx, {}))
    assert ch["aktion"] == "anlegen" and ch["name"] == SP.PROFILE_NAME
    _run(STY.style_profile_save(ctx, {}))
    prof = SP.find_profile(ctx.store.meta["skills"])
    assert prof["internal_only"] is True and prof[SP.MARK] is True and "Kurze Sätze" in prof["body"]
    assert ("u1", "c1") not in STY._BUFFER  # Rohtexte nach dem Speichern verworfen


def test_save_updates_the_one_profile_and_folds_observations():
    ctx = Ctx()
    _run(STY.style_profile_save(ctx, {"profil": PROFILE}))
    prof = SP.find_profile(ctx.store.meta["skills"])
    prof[SP.OBS_KEY] = SP.add_observation([], "Kürzt Grüße")
    changed = {"allgemein": ["Sehr kurze Sätze"], "abschnitte": {}}
    _run(STY.style_profile_save(ctx, {"profil": changed}))
    assert len(ctx.store.meta["skills"]) == 1
    prof = SP.find_profile(ctx.store.meta["skills"])
    assert "Sehr kurze Sätze" in prof["body"] and prof[SP.OBS_KEY] == []


def test_guards_external_tasks_and_admin_switch():
    assert "internen Modellen" in _run(STY.style_collect(Ctx(external=True), {"quelle": "text", "text": TEXT}))
    assert "geplanten Aufgaben" in _run(STY.style_analyze(Ctx(task={"id": "t"}), {}))
    off = Ctx(cfg={"messages": {"style": False}})
    assert "ausgeschaltet" in _run(STY.style_collect(off, {"quelle": "text", "text": TEXT}))
    assert "quelle" in _run(STY.style_collect(Ctx(), {"quelle": "fax"}))
    assert "style_collect" in _run(STY.style_analyze(Ctx(), {}))


def test_save_needs_a_profile_and_is_a_confirmed_write():
    try:
        _run(STY.style_profile_save_preview(Ctx(), {"profil": {}}))
    except ValueError as e:
        assert "Kein Profil" in str(e)
    else:
        raise AssertionError("ohne Profil darf nichts gespeichert werden")
    tool = TOOLS.REGISTRY["style_profile_save"]
    assert tool.write is True and tool.preview is not None and tool.group == "llmitmir"
    assert not TOOLS.REGISTRY["style_collect"].is_write({}) and not TOOLS.REGISTRY["style_analyze"].is_write({})


def test_refine_without_new_texts_uses_profile_and_observations():
    ctx = Ctx()
    _run(STY.style_profile_save(ctx, {"profil": PROFILE}))
    assert "style_collect" in _run(STY.style_analyze(ctx, {}))  # Profil ohne Beobachtungen: nichts zum Nachschärfen
    prof = SP.find_profile(ctx.store.meta["skills"])
    prof[SP.OBS_KEY] = SP.add_observation([], "Kürzt die Grußformel")
    ctx.manager.calls.clear()
    res = _run(STY.style_analyze(ctx, {}))
    assert res["profil"]["allgemein"] == ["Kurze Sätze"] and res["texte_ausgewertet"] == 0
    merge = ctx.manager.calls[0][1]["content"]
    assert "Mein Schreibstil" in merge and "Kürzt die Grußformel" in merge

"""Warteschlange (Zwischenprompts, Meldungen) und Unterchats auf zwei Ebenen – ohne Home Assistant."""
import asyncio
import importlib.util
import pathlib
import sys

BASE = pathlib.Path(__file__).resolve().parents[1] / "custom_components" / "llmitmir"


def load(name):
    spec = importlib.util.spec_from_file_location(f"lmq_{name}", BASE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


WQ = load("warteschlange")
SC = load("subchats")

DEFAULTS = SC.default_limits(3, 8, 40)


# ---------------------------------------------------------------- Warteschlange
def test_kind_and_order():
    person = {"id": "m1", "role": "user", "content": "auch Berlin", "created": 3}
    fertig = {"id": "m2", "role": "sub_result", "sub_id": "s1", "title": "Hotels", "created": 2}
    frage = {"id": "m3", "role": "sub_result", "sub_id": "s2", "title": "Preise", "rueckfrage": True, "created": 5}
    nach = {"id": "m4", "role": "sub_result", "sub_id": "s3", "nachtrag": True, "created": 1}
    assert [WQ.kind(x) for x in (person, fertig, frage, nach)] == [WQ.PERSON, WQ.MELDUNG, WQ.MELDUNG, WQ.NACHTRAG]
    assert WQ.needs_action(frage) and not WQ.needs_action(fertig) and not WQ.needs_action(person)
    # Rückfragen zuerst, dann nach Eingang – egal ob Person oder Unterchat
    assert [x["id"] for x in WQ.ordered([person, fertig, frage, nach])] == ["m3", "m4", "m2", "m1"]
    assert WQ.needs_run([nach]) is False and WQ.needs_run([nach, person]) is True
    lead, rest = WQ.split_leading_nachtraege([nach, person, {**nach, "id": "m5"}])
    assert [x["id"] for x in lead] == ["m4"] and [x["id"] for x in rest] == ["m1", "m5"]


def test_hint_names_every_entry_and_the_tool():
    text = WQ.hint([{"id": "m1", "role": "user"}, {"id": "m3", "role": "sub_result", "sub_id": "s2", "title": "Preise",
                                                   "rueckfrage": True}])
    assert "`m1`" in text and "`m3`" in text and "Rückfrage aus Unterchat ›Preise‹" in text
    assert WQ.TOOL in text and "Unsicher → `danach`" in text
    assert WQ.hint([]) == ""


def test_decision_and_fallback():
    d = WQ.decision("Eingebaut", "  Ich nehme   Berlin statt Hamburg. ", at=7)
    assert d == {"art": "eingebaut", "satz": "Ich nehme Berlin statt Hamburg.", "offen": False, "at": 7}
    assert WQ.decision("geändert", "x")["art"] == "geaendert"
    assert WQ.decision("vielleicht", "x") is None
    assert WQ.decision("danach", "y" * 500)["satz"].endswith(" …")
    fb = WQ.fallback(9)
    assert fb["art"] == WQ.DANACH and fb["offen"] and fb["auto"] and fb["satz"] == WQ.FALLBACK_SATZ


def test_undecided_and_later():
    msgs = [{"id": "a"}, {"id": "b", "zwischen": {"art": "danach", "offen": True}},
            {"id": "c", "zwischen": {"art": "eingebaut", "offen": False}}]
    assert [m["id"] for m in WQ.undecided(msgs, ["a", "b", "x"])] == ["a"]
    later = WQ.open_later(msgs)
    assert [m["id"] for m in later] == ["b"]
    assert "`b`" in WQ.later_hint(later) and WQ.later_hint([]) == ""


# ---------------------------------------------------------------- Ebenen und Baum
IDX = {
    "a": {"id": "a", "created": 1, "updated": 10},
    "b1": {"id": "b1", "parent_id": "a", "created": 2, "updated": 20, "usage": {"prompt": 5, "completion": 1, "requests": 1}},
    "b2": {"id": "b2", "parent_id": "a", "created": 3, "updated": 30},
    "c1": {"id": "c1", "parent_id": "b1", "root_id": "a", "created": 4, "updated": 400,
           "usage": {"prompt": 7, "completion": 2, "requests": 3}},
}


def test_levels_and_delegation_rights():
    a, b, c = {"id": "a"}, {"id": "b", "parent_id": "a", "sub": {"ebene": 1}}, \
        {"id": "c", "parent_id": "b", "root_id": "a", "sub": {"ebene": 2}}
    assert [SC.level(x) for x in (a, b, c)] == [0, 1, 2]
    assert SC.level({"id": "old", "parent_id": "a", "sub": {}}) == 1  # ältere Unterchats: erste Ebene
    assert SC.can_delegate(a, simple=True) and SC.can_delegate(b, simple=False)
    assert not SC.can_delegate(b, simple=True) and not SC.can_delegate(c, simple=False)
    assert SC.root_id(c) == "a" and SC.root_id(b) == "a" and SC.root_id(a) == "a"
    assert SC.new_sub("x", ebene=5)["ebene"] == SC.MAX_LEVEL and SC.new_sub("x", hintergrund=True)["hintergrund"]


def test_tree_is_recursive():
    assert SC.children(IDX, "a") == ["b1", "b2"]
    assert SC.descendants(IDX, "a") == ["c1", "b1", "b2"]  # tiefste zuerst: beim Löschen verwaist nichts
    assert SC.tree(IDX, "a") == ["c1", "b1", "b2", "a"] and SC.tree(IDX, "b1") == ["c1", "b1"]
    assert SC.chain(IDX, "c1") == ["a", "b1"] and SC.chain(IDX, "b1") == ["a"] and SC.chain(IDX, "a") == []
    assert SC.last_used(IDX, "a") == 400  # Arbeit in C zählt für den ganzen Baum
    u = SC.tree_usage(IDX, "a")
    assert u == {"prompt": 12, "completion": 3, "requests": 4, "subs": 3}
    assert SC.tree_usage(IDX, "b1")["requests"] == 4  # Karte von B: B samt C


def test_tree_survives_cycles():
    idx = {"x": {"id": "x", "parent_id": "y"}, "y": {"id": "y", "parent_id": "x"}}
    assert set(SC.descendants(idx, "x")) <= {"x", "y"}
    assert len(SC.chain(idx, "x")) <= SC.MAX_LEVEL + 1


# ---------------------------------------------------------------- Freigaben über die Kette
def test_permission_card_in_every_chat_of_the_chain():
    info = SC.with_origin({"chat_id": "c1"}, "a", "Preise", "Reise", chain=["a", "b1"], path=["Hotels", "Preise"])
    assert all(SC.belongs_to(info, x) for x in ("a", "b1", "c1"))
    assert not SC.belongs_to(info, "b2")
    assert info["sub_path"] == ["Hotels", "Preise"]
    # ältere Angaben ohne chain: wie bisher Chat + Hauptchat
    assert SC.belongs_to({"chat_id": "b1", "root_chat_id": "a"}, "a")


class _Fut:
    def __init__(self, done=False):
        self._d = done

    def done(self):
        return self._d


def test_new_message_skips_only_own_permissions_in_expert_view():
    perms = {"p1": ("u", _Fut(), {"chat_id": "a"}),
             "p2": ("u", _Fut(), {"chat_id": "c1", "root_chat_id": "a", "chain": ["a", "b1"]}),
             "p3": ("u", _Fut(done=True), {"chat_id": "a"}),
             "p4": ("v", _Fut(), {"chat_id": "a"})}
    assert SC.open_for_message(perms, "u", "a", with_subs=False) == ["p1"]
    assert SC.open_for_message(perms, "u", "a") == ["p1", "p2"]  # einfache Ansicht: wie bisher
    assert SC.open_for_message(perms, "u", "b1", with_subs=False) == []


# ---------------------------------------------------------------- Meldungen
def test_rueckfrage_message_and_tool_result():
    res = SC.result("Welcher Zeitraum?", None, SC.WARTET, "Rückfrage", 3, rueckfrage=True)
    msg = SC.result_message({"id": "c1", "title": "Preise"}, res, "m9", 4)
    assert msg["rueckfrage"] is True and msg["status"] == SC.WARTET
    text = SC.api_text(msg)
    assert text.startswith("[LLMitMir] Rückfrage aus Unterchat ›Preise‹") and "unterchat_nachricht" in text
    assert "Welcher Zeitraum?" in text
    tr = SC.tool_result({"id": "c1", "title": "Preise"}, res)
    assert tr["rueckfrage"] and "unterchat_nachricht" in tr["hinweis"]
    st = SC.started_result({"id": "c1", "title": "Preise"}, waiting=True)
    assert st["stand"] == "wartet_platz" and "unterchat_warten" in st["hinweis"]
    assert SC.reports_up(0) and not SC.reports_up(2)


# ---------------------------------------------------------------- Grenzen je Person
def test_limits_default_admin_and_person():
    assert SC.limits_for(None, "u", DEFAULTS) == {"parallel": 3, "per_run_root": 8, "per_run_sub": 3, "steps": 40}
    cfg = {"defaults": {"parallel": 4, "steps": "60", "unknown": 9},
           "users": {"u": {"parallel": 10, "per_run_sub": ""}, "v": {"parallel": 999}}}
    assert SC.limits_for(cfg, "u", DEFAULTS) == {"parallel": 10, "per_run_root": 8, "per_run_sub": 3, "steps": 60}
    assert SC.limits_for(cfg, "v", DEFAULTS)["parallel"] == SC.LIMIT_RANGE["parallel"][1]
    assert SC.limits_for(cfg, "w", DEFAULTS)["parallel"] == 4
    lim = SC.limits_for(None, "u", DEFAULTS)
    assert SC.per_run_limit(lim, 0) == 8 and SC.per_run_limit(lim, 1) == 3


def test_clean_config():
    c = SC.clean_config({"users": {"u": {"steps": 2}, "": {"steps": 9}, "v": {}}, "neigung": "oft",
                         "small_auto": False, "small_below": "x"}, DEFAULTS)
    assert c["users"] == {"u": {"steps": SC.LIMIT_RANGE["steps"][0]}}
    assert c["neigung"] == 3 and c["small_auto"] is False and c["small_below"] == SC.SMALL_CONTEXT
    assert c["defaults"] == DEFAULTS
    assert SC.clean_config(None, DEFAULTS)["small_auto"] is True


# ---------------------------------------------------------------- Regler „Wie gern aufteilen?“
def test_neigung_prompt_and_threshold():
    assert [SC.clean_neigung(x) for x in ("kaum", "sehr oft", 9, -1, None, "x")] == [0, 4, 4, 0, 2, 2]
    usage = {"context": 40000}
    # normal = bisheriges Verhalten (50 %)
    auto = SC.PROMPT_AUTO + " " + SC.BEGRIFFE
    assert SC.prompt(SC.MODE_AUTO, usage, 100000) == auto
    assert SC.prompt(SC.MODE_AUTO, {"context": 60000}, 100000) == auto + "\n\n" + SC.CONTEXT_HINT
    # sehr oft: Hinweis schon ab 25 %, deutlicher Text
    p = SC.prompt(SC.MODE_AUTO, usage, 100000, neigung=4)
    assert SC.NEIGUNG_TEXT[4] in p and "über 25 %" in p
    # kaum: erst ab 80 %
    assert "Kontext füllt sich" not in SC.prompt(SC.MODE_AUTO, {"context": 70000}, 100000, neigung=0)
    assert "über 80 %" in SC.prompt(SC.MODE_AUTO, {"context": 85000}, 100000, neigung=0)
    assert SC.prompt(SC.MODE_ASK, usage, 100000, neigung=4) == SC.PROMPT_ASK + " " + SC.BEGRIFFE
    assert SC.prompt(SC.MODE_OFF, usage, 100000, neigung=4) == ""


def test_other_names_for_subtasks_are_understood():
    """„Unterchat“, „Subagent“ und englische Begriffe meinen eine Teilaufgabe (Rückmeldung 30.11.2026)."""
    from _lm import load_all_tools

    REGISTRY = load_all_tools().REGISTRY
    for mode in (SC.MODE_AUTO, SC.MODE_ASK):
        p = SC.prompt(mode)
        for word in ("Unterchat", "Subagent", "subtask", "sub-agent", "`unterchat_starten`"):
            assert word in p, (mode, word)
    assert SC.prompt(SC.MODE_OFF) == ""  # ausgeschaltet: kein Werkzeug, also auch kein Hinweis
    desc = REGISTRY["unterchat_starten"].description
    assert all(w in desc for w in ("Unterchat", "Subagent", "subtask"))
    assert "scheduled task" in REGISTRY["task_save"].description
    assert "credential" in REGISTRY["credential_save"].description


def test_small_context_raises_one_step():
    assert SC.effective_neigung(2, 16000, True) == 3
    assert SC.effective_neigung(2, 16000, False) == 2            # Schalter im Admin aus
    assert SC.effective_neigung(2, 16000, True, external=True) == 2  # externe Modelle nicht
    assert SC.effective_neigung(4, 16000, True) == 4
    assert SC.effective_neigung(2, 128000, True) == 2 and SC.effective_neigung(2, 0, True) == 2
    assert SC.effective_neigung(1, 50000, True, small_below=64000) == 2


# ---------------------------------------------------------------- Plätze: Grenze je Person, kein Stillstand
def test_slots_limit_per_person():
    async def go():
        slots = SC.Slots(3, limit_for=lambda u: 1 if u == "u" else 2)
        assert await slots.acquire("u")
        waiter = asyncio.ensure_future(slots.acquire("u"))
        await asyncio.sleep(0)
        assert not waiter.done() and slots.waiting("u") == 1
        assert await slots.acquire("v") and await slots.acquire("v")
        slots.release("u")
        assert await waiter
        assert slots.busy("u") == 1
    asyncio.run(go())


def test_slots_no_deadlock_when_parents_give_their_place_back():
    """3 B mit je 2 C bei 3 Plätzen: B gibt seinen Platz ab, während es auf seine C wartet."""
    async def go():
        slots = SC.Slots(3)
        done = []

        async def c(name):
            assert await slots.acquire("u")
            await asyncio.sleep(0.001)
            done.append(name)
            slots.release("u")

        async def b(name):
            assert await slots.acquire("u")
            kids = [asyncio.ensure_future(c(f"{name}.{i}")) for i in range(2)]
            slots.release("u")          # unterchat_warten: Platz freigeben
            await asyncio.gather(*kids)
            assert await slots.acquire("u")  # danach wieder holen
            done.append(name)
            slots.release("u")

        await asyncio.wait_for(asyncio.gather(*(b(f"b{i}") for i in range(3))), 5)
        assert len(done) == 9 and slots.busy("u") == 0
    asyncio.run(go())


def test_slots_follow_a_raised_limit_at_once():
    """Rückmeldung 04.12.2026: Grenze von 3 auf 10 erhöht, es liefen weiter nur 3 – Plätze gingen nur 1:1 weiter."""
    async def go():
        limit = {"n": 3}
        slots = SC.Slots(3, limit_for=lambda u: limit["n"])
        for _ in range(3):
            assert await slots.acquire("u")
        waiters = [asyncio.ensure_future(slots.acquire("u")) for _ in range(7)]
        await asyncio.sleep(0)
        assert slots.waiting("u") == 7 and slots.busy("u") == 3
        limit["n"] = 10
        assert slots.refill() == 7                # Admin speichert: alle Wartenden starten sofort
        assert all(await asyncio.gather(*waiters)) and slots.busy("u") == 10 and slots.waiting("u") == 0
        # ohne refill(): Eine neue Teilaufgabe holt die Wartenden mit nach vorn, ein Freigeben ebenfalls
        limit["n"] = 12
        assert await slots.acquire("u") and slots.busy("u") == 11
    asyncio.run(go())


def test_slots_follow_a_lowered_limit_without_stopping_anything():
    async def go():
        limit = {"n": 4}
        slots = SC.Slots(4, limit_for=lambda u: limit["n"])
        for _ in range(4):
            assert await slots.acquire("u")
        waiter = asyncio.ensure_future(slots.acquire("u"))
        await asyncio.sleep(0)
        limit["n"] = 2
        slots.release("u")                        # 3 belegt, Grenze 2: der Platz verfällt
        slots.release("u")                        # 2 belegt: noch kein Platz frei
        await asyncio.sleep(0)
        assert not waiter.done() and slots.busy("u") == 2
        slots.release("u")                        # 1 belegt: der Wartende rückt nach
        assert await waiter and slots.busy("u") == 2
    asyncio.run(go())


def test_cap_message_says_what_counts_and_how_to_go_on():
    """Rückmeldung 04.12.2026: „höchstens 8 Teile je Antwort“ – was ist eine Antwort, wie geht es weiter?"""
    msg = SC.cap_error(8, 8)
    assert msg.startswith("Fehler: Grenze erreicht") and "Seit der letzten Nachricht der Person" in msg
    assert "schon 8 Teilaufgaben" in msg and "höchstens 8" in msg and "unterchat_nachricht" in msg
    assert "Laufende Teilaufgaben arbeiten weiter" in msg and "je Antwort" not in msg
    cap = SC.PROMPT_CAP.format(n=8)
    assert "höchstens 8 Teilaufgaben" in cap and "Welle 1 –" in cap
    assert "je Antwort" not in SC.PROMPT_LEVEL1

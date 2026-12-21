"""Unit tests for the parts that do not need a running Home Assistant."""
import importlib.util
import inspect
import pathlib
import sys
from datetime import datetime, timedelta, timezone

import pytest

BASE = pathlib.Path(__file__).resolve().parents[1] / "custom_components" / "llmitmir"


def load(name):
    spec = importlib.util.spec_from_file_location(f"lm_{name}", BASE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod  # dataclasses look the module up there
    spec.loader.exec_module(mod)
    return mod


cron = load("cron")
creds = load("credentials")
ck = load("credcheck")
tk = load("taskkeys")
views = load("views")
retention = load("retention")
inbox = load("inbox")
permnote = load("permissionnotify")
docpreview = load("docpreview")
subchats = load("subchats")
TZ = timezone(timedelta(hours=1))


def test_daily_next_run():
    after = datetime(2026, 11, 5, 19, 0, tzinfo=TZ)
    assert cron.next_cron(cron.schedule_to_cron({"type": "daily", "time": "18:30"}), after) == datetime(2026, 11, 6, 18, 30, tzinfo=TZ)
    assert cron.next_cron(cron.schedule_to_cron({"type": "daily", "time": "19:30"}), after) == datetime(2026, 11, 5, 19, 30, tzinfo=TZ)


def test_weekdays_and_weekly():
    fri = datetime(2026, 11, 6, 12, 0, tzinfo=TZ)  # Friday
    assert cron.next_cron(cron.schedule_to_cron({"type": "weekdays", "time": "08:00"}), fri).weekday() == 0  # Monday
    sat = cron.next_cron(cron.schedule_to_cron({"type": "weekly", "time": "08:39", "days": [6]}), fri)
    assert (sat.weekday(), sat.hour, sat.minute) == (5, 8, 39)


def test_claude_cron_expressions():
    after = datetime(2026, 11, 5, 6, 0, tzinfo=TZ)
    assert cron.next_cron("3 10,21 * * *", after) == datetime(2026, 11, 5, 10, 3, tzinfo=TZ)
    assert cron.next_cron("0 7,10,13,16 * * *", datetime(2026, 11, 5, 16, 1, tzinfo=TZ)) == datetime(2026, 11, 6, 7, 0, tzinfo=TZ)
    assert cron.next_cron("39 8 * * 6", after).weekday() == 5


def test_interval_monthly_and_errors():
    assert cron.schedule_to_cron({"type": "interval", "hours": 3, "time": "00:15"}) == "15 */3 * * *"
    assert cron.schedule_to_cron({"type": "monthly", "day": 31, "time": "07:00"}) == "0 7 31 * *"
    nxt = cron.next_cron("0 7 31 * *", datetime(2026, 11, 1, tzinfo=TZ))
    assert nxt.month == 12 and nxt.day == 31
    with pytest.raises(ValueError):
        cron.schedule_to_cron({"type": "cron", "cron": "61 * * * *"})
    with pytest.raises(ValueError):
        cron.parse_cron("* * *")
    assert cron.schedule_to_cron({"type": "once", "at": "2026-12-24T18:00"}) is None


def test_describe():
    assert cron.describe({"type": "weekly", "days": [1, 3], "time": "19:30"}) == "Mo, Mi um 19:30"


def test_voice_project_is_created_once_and_expires():
    """Neue Gespräche landen im Projekt „Gespräche“ (14 Tage); es entsteht einmal und wird wiedergefunden."""
    projects: dict = {}
    assert retention.voice_project(projects) is None
    rec = retention.voice_project_record("p1", 1000.0)
    projects["p1"] = rec
    assert retention.voice_project(projects)["id"] == "p1"
    assert retention.project_days(rec) == 14
    # ein Gespräch darin verschwindet nach 14 Tagen, ein angeheftetes bleibt
    chats = {"c1": {"kind": "chat", "project_id": "p1", "updated": 1000.0},
             "c2": {"kind": "chat", "project_id": "p1", "updated": 1000.0, "pinned": True}}
    assert retention.expired(chats, projects, {}, 1000.0 + 14 * 86400) == ["c1"]
    # ein von Hand angelegtes Projekt heißt nicht „Gespräche“
    assert retention.voice_project({"p2": {"id": "p2", "name": "Gespräche"}}) is None


def test_credentials_placeholders_and_scrub():
    store = {"k1": {"id": "k1", "name": "Hof Nextcloud", "type": "webdav",
                    "fields": {"url": "https://files.example.org", "username": "hof", "password": "geheim-123"}},
             "k2": {"id": "k2", "name": "Bot", "type": "telegram", "fields": {"token": "123:ABC"}}}
    assert creds.resolve_placeholders("https://api.telegram.org/bot{{cred:Bot:token}}/getMe", store) == \
        "https://api.telegram.org/bot123:ABC/getMe"
    with pytest.raises(PermissionError):
        creds.resolve_placeholders("{{cred:Bot:token}}", store, allowed={"k1"})
    with pytest.raises(KeyError):
        creds.resolve_placeholders("{{cred:Hof Nextcloud:token}}", store)
    secrets = creds.secret_values(store)
    assert creds.scrub("Antwort mit geheim-123 und 123:ABC", secrets) == "Antwort mit ••• und •••"
    desc = creds.describe_for_model(store)
    assert all("geheim-123" not in str(d) and "123:ABC" not in str(d) for d in desc)


def test_provider_parsing():
    pytest.importorskip("aiohttp")
    prov = load("provider")
    lim = prov.parse_rate_headers({"x-ratelimit-limit-requests-day": "800", "x-ratelimit-remaining-requests-day": "241",
                                   "x-ratelimit-reset-requests-day": "17158", "x-ratelimit-reset-tokens": "6m0s", "content-type": "x"})
    assert lim["limit_requests_day"] == 800 and lim["remaining_requests_day"] == 241 and lim["reset_tokens"] == 360
    acc = prov.StreamAccumulator()
    acc.feed({"choices": [{"delta": {"reasoning": "17*23"}}]})
    acc.feed({"choices": [{"delta": {"content": "391", "tool_calls": [{"index": 0, "id": "c1", "function": {"name": "wetter", "arguments": "{\"ort\": "}}]}}]})
    acc.feed({"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"arguments": "\"Duderstadt\"}"}}]}, "finish_reason": "tool_calls"}]})
    acc.feed({"choices": [], "usage": {"prompt_tokens": 10, "completion_tokens": 5}})
    assert acc.content == "391" and acc.reasoning == "17*23" and acc.usage["prompt_tokens"] == 10
    assert acc.calls() == [{"id": "c1", "type": "function", "function": {"name": "wetter", "arguments": "{\"ort\": \"Duderstadt\"}"}}]


def test_describe_cron():
    assert cron.describe({"type": "cron", "cron": "23 6 * * *"}) == "täglich um 06:23"
    assert cron.describe({"type": "cron", "cron": "3 10,21 * * *"}) == "täglich um 10:03 und 21:03"
    assert cron.describe({"type": "cron", "cron": "39 8 * * 6"}) == "samstags um 08:39"
    assert cron.describe({"type": "cron", "cron": "*/5 * * * *"}) == "Cron „*/5 * * * *“"


def test_task_key_resolve():
    # admin: same key for everything
    r = tk.resolve("same", "own", "CENTRAL", "OWN", "MAIN")
    assert (r["key"], r["source"], r["separate"]) == ("MAIN", "same", False)
    # admin: central task key for all, user choice ignored
    r = tk.resolve("shared", "own", "CENTRAL", "OWN", "MAIN")
    assert (r["key"], r["source"], r["separate"]) == ("CENTRAL", "shared", True)
    # central key missing -> normal key, marked as fallback
    r = tk.resolve("shared", None, "", "OWN", "MAIN")
    assert (r["key"], r["source"], r["fallback"]) == ("MAIN", "same", True)
    # each user chooses
    assert tk.resolve("user", "own", "CENTRAL", "OWN", "MAIN")["key"] == "OWN"
    assert tk.resolve("user", "shared", "CENTRAL", "OWN", "MAIN")["key"] == "CENTRAL"
    assert tk.resolve("user", None, "CENTRAL", "OWN", "MAIN")["key"] == "MAIN"
    assert tk.resolve("user", "own", "CENTRAL", "", "MAIN")["fallback"] is True
    # same key entered twice is not "separate"
    assert tk.resolve("user", "own", "", "MAIN", "MAIN")["separate"] is False


def test_task_key_own_mode():
    # Admin verlangt eigene Schluessel: kein zentraler, kein gemeinsamer
    assert tk.choices("own", "CENTRAL", "MAIN", False) == ["own"]
    assert tk.choices("own", "CENTRAL", "MAIN", True) == ["same", "own"]
    # ohne eigenen Schluessel laeuft nichts – auch nicht ueber den gemeinsamen
    r = tk.resolve("own", None, "CENTRAL", "", "MAIN")
    assert (r["key"], r["missing"], r["fallback"]) == ("", True, False)
    # ein eigener Schluessel fuer alles ist erlaubt
    r = tk.resolve("own", "same", "CENTRAL", "", "MAIN", main_is_own=True)
    assert (r["key"], r["source"], r["separate"], r["missing"]) == ("MAIN", "same", False, False)
    # eigener Aufgaben-Schluessel
    r = tk.resolve("own", "own", "CENTRAL", "OWN", "MAIN")
    assert (r["key"], r["source"], r["separate"]) == ("OWN", "own", True)
    # ein gespeicherter zentraler Schluessel gilt im Modus "own" nicht mehr
    r = tk.resolve("own", "shared", "CENTRAL", "OWN", "MAIN")
    assert (r["key"], r["source"]) == ("OWN", "own")
    # Modus "user" bietet den zentralen Schluessel nur an, wenn es einen gibt
    assert tk.choices("user", "", "MAIN", True) == ["same", "own"]
    assert tk.choices("user", "CENTRAL", "MAIN", True) == ["same", "own", "shared"]


def test_task_key_usage_per_day():
    from datetime import date
    usage = {}
    fp = tk.fingerprint("sk-geheim")
    assert len(fp) == 16 and "geheim" not in fp
    d1, d2 = date(2026, 11, 5), date(2026, 11, 6)
    tk.add_day(usage, fp, 100, 20, today=d1)
    tk.add_day(usage, fp, 50, 10, today=d2)
    tk.add_day(usage, fp, 5, 5, today=d2)
    ku = tk.key_usage(usage, fp, days=3, today=d2)
    assert ku["today"] == {"requests": 2, "prompt": 55, "completion": 15}
    assert [x["requests"] for x in ku["days"]] == [0, 1, 2]
    # old days are dropped, empty keys removed
    tk.add_day(usage, "other", 1, 1, today=date(2027, 3, 1), keep_days=60)
    assert fp not in usage and "other" in usage


def test_quota_ignores_separate_task_key():
    u = {"requests": 10, "prompt": 1000, "completion": 500, "task_requests": 6, "task_prompt": 600,
         "task_completion": 300, "sep_requests": 4, "sep_tokens": 700}
    assert tk.quota_usage(u) == (6, 800)
    assert tk.task_part(u) == {"requests": 6, "prompt": 600, "completion": 300}
    assert tk.quota_usage({"requests": 3, "prompt": 1, "completion": 2}) == (3, 3)


def test_limit_resets_for_the_percent_view():
    """„Setzt in … zurück“: Mitternacht, nächster Montag, Monatserster – auch über eine Zeitumstellung hinweg."""
    from zoneinfo import ZoneInfo
    berlin = ZoneInfo("Europe/Berlin")
    # Freitag, 27.11.2026, 21:30 → Mitternacht in 2,5 h, Montag in 2 Tagen 2,5 h, 1.12. in 3 Tagen 2,5 h
    r = tk.resets(datetime(2026, 11, 27, 21, 30, tzinfo=berlin))
    assert r == {"day": 9000, "week": 2 * 86400 + 9000, "month": 3 * 86400 + 9000}
    # Sonntag vor Montag: die Woche beginnt um Mitternacht neu, nicht erst in einer Woche
    assert tk.resets(datetime(2026, 11, 29, 23, 0, tzinfo=berlin))["week"] == 3600
    # Samstag, 24.10.2026, 23:00; in der Nacht zum Sonntag wird die Uhr zurückgestellt (25 h bis Montag 0 Uhr)
    r = tk.resets(datetime(2026, 10, 24, 23, 0, tzinfo=berlin))
    assert r["day"] == 3600 and r["week"] == 3600 + 25 * 3600
    # Dezember: der nächste Monat ist der Januar des Folgejahres
    assert tk.resets(datetime(2026, 12, 31, 12, 0, tzinfo=berlin))["month"] == 12 * 3600


def test_read_body_reads_all_chunks():
    """resp.content.read(n) stopped after the first packet; read_body must collect every chunk."""
    import asyncio

    spec = importlib.util.spec_from_file_location("lm_tools", BASE / "tools" / "__init__.py")
    tools = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = tools  # dataclasses look the module up there
    spec.loader.exec_module(tools)

    class Content:
        def __init__(self, chunks):
            self.chunks = chunks

        async def iter_chunked(self, _size):
            for c in self.chunks:
                yield c

    class Resp:
        def __init__(self, chunks):
            self.content = Content(chunks)

    chunks = [b"BEGIN:VCALENDAR\r\n", b"x" * 70000, b"END:VCALENDAR\r\n"]
    data, cut = asyncio.run(tools.read_body(Resp(chunks), 1_000_000))
    assert data == b"".join(chunks) and not cut
    data, cut = asyncio.run(tools.read_body(Resp(chunks), 100))
    assert len(data) == 100 and cut


def test_progress_short_form():
    spec = importlib.util.spec_from_file_location("lm_tools2", BASE / "tools" / "__init__.py")
    tools = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = tools
    spec.loader.exec_module(tools)
    items = [{"text": t, "status": s} for t, s in (("a", "erledigt"), ("b", "laeuft"), ("c", "fehler"), ("d", "offen"))]
    assert [x["status"] for x in tools.advance_progress(items, 4)] == ["erledigt", "erledigt", "fehler", "laeuft"]
    assert [x["status"] for x in tools.advance_progress(items, 2)] == ["erledigt", "laeuft", "fehler", "offen"]
    assert all(x["status"] in ("erledigt", "fehler") for x in tools.advance_progress(items, 5))
    # a finished run closes the list: nothing keeps running, unreached and failed steps stay as they are
    assert [x["status"] for x in tools.finish_progress(items)] == ["erledigt", "erledigt", "fehler", "offen"]
    assert [x["status"] for x in tools.finish_progress([{"text": "a", "status": "laeuft"}])] == ["erledigt"]


selfdoc = load("selfdoc")


def test_more_steps_answers():
    """The "more steps?" question offers a little more (15) and a lot more (100); anything else wraps up."""
    const = load("const")
    assert const.MORE_STEPS == {"once": 15, "lots": 100}
    assert const.MORE_STEPS.get("deny", 0) == 0 and const.MORE_STEPS.get("always", 0) == 0
    assert const.MAX_STEPS_MORE_LOTS > const.MAX_STEPS_MORE
    # Meldung über dem Eingabefeld: „Weitermachen“ = lots; „Zum Ende kommen“ und „Stopp“ lassen nur noch wenige
    # Modellaufrufe übrig (Stopp: einer mit Werkzeugen, dann der Bericht) und gehören nicht zu den Verlängerungen
    assert const.STEPS_LEFT == {"wrap": 15, "stop": 2}
    assert not set(const.STEPS_LEFT) & set(const.MORE_STEPS)
    assert const.STEPS_LEFT["stop"] < const.WRAPUP_STEPS < const.STEPS_LEFT["wrap"]


def test_selfdoc_tool_names_exist():
    """Every tool the self-knowledge texts mention must really be registered."""
    import re

    registered = set()
    for f in (BASE / "tools").glob("*.py"):
        registered |= set(re.findall(r'register\(Tool\("(\w+)"', f.read_text()))
    text = selfdoc.ABOUT + selfdoc.HA + selfdoc.MANUAL
    mentioned = set(re.findall(r"\b((?:ha|dav|caldav|file|skill|web|werkbank|http|progress|credentials|llmitmir)_\w+|notify|shell)\b", text))
    assert "llmitmir_info" in registered
    assert mentioned - registered == set()


def test_selfdoc_overview_and_detail():
    meta = {
        "projects": {"p1": {"id": "p1", "name": "Hof", "description": "Hofladen", "instructions": "Sei nett",
                            "skills": ["s1"], "skills_only": True}},
        "skills": {"s1": {"id": "s1", "name": "team-gmail", "description": "Mails lesen", "body": "So geht es",
                          "credentials": ["k1"]},
                   "s2": {"id": "s2", "name": "geheim", "description": "x", "enabled": False}},
        "tasks": {"t1": {"id": "t1", "name": "Mails prüfen", "prompt": "Prüfe die Mails " * 50, "project_id": "p1",
                         "schedule": {"type": "daily", "time": "07:30"}, "allow_write": ["notify"], "notify": "error",
                         "last_run": {"status": "error", "error": "Zeitüberschreitung", "started": 1_700_000_000}}},
        "credentials": {"k1": {"id": "k1", "name": "Gmail", "type": "imap", "fields": {"password": "pw"}}},
    }
    o = selfdoc.overview(meta)
    assert "team-gmail [Zugänge: Gmail]" in o and "geheim (deaktiviert)" in o
    assert "Mails prüfen (täglich um 07:30; aktiv; Projekt Hof" in o and "Gmail (imap)" in o and "pw" not in o
    assert "geheim" not in selfdoc.overview(meta, allowed_skills={"s1"})

    sec, t = selfdoc.find(meta, "Aufgabe", "mails")
    d = selfdoc.detail(meta, sec, t)
    assert sec == "tasks" and d.count("Prüfe die Mails") == 50 and "Freigaben: notify" in d
    assert "nur bei Fehlern" in d and "Zeitüberschreitung" in d and "Projekt: Hof" in d
    sec, s = selfdoc.find(meta, "skills", "TEAM-GMAIL")
    d = selfdoc.detail(meta, sec, s, ["a.py"])
    assert "So geht es" in d and "Gmail" in d and "a.py" in d and "pw" not in d
    sec, p = selfdoc.find(meta, "projekt", "p1")
    assert "Sei nett" in selfdoc.detail(meta, sec, p) and "team-gmail (nur diese)" in selfdoc.detail(meta, sec, p)
    assert selfdoc.find(meta, "skill", "geheim", allowed_skills={"s1"}) is None
    assert selfdoc.find(meta, "zugang", "Gmail") is None


changes = load("changes")


def test_line_diff_folds_unchanged_lines():
    old = "\n".join(f"Zeile {i}" for i in range(1, 21))
    new = old.replace("Zeile 10", "Zeile zehn")
    d = changes.line_diff(old, new)
    assert ["-", "Zeile 10"] in d and ["+", "Zeile zehn"] in d
    assert d[0] == ["…", 7] and d[-1] == ["…", 8]  # 2 lines of context around the change
    assert [r for r in d if r[0] == " "] == [[" ", "Zeile 8"], [" ", "Zeile 9"], [" ", "Zeile 11"], [" ", "Zeile 12"]]
    assert changes.line_diff("a", "a\nb") == [[" ", "a"], ["+", "b"]]


def test_change_sets():
    meta = {"credentials": {"k1": {"id": "k1", "name": "Gmail"}}, "projects": {"p1": {"id": "p1", "name": "Hof"}}}
    new = {"name": "mail", "description": "Mails", "body": "Schritt 1\nSchritt 2", "credentials": ["k1"]}
    ch = changes.build("skill", "mail", [], changes.skill_fields(new, meta))
    assert ch["aktion"] == "anlegen" and {f["feld"] for f in ch["felder"]} == {"Name", "Beschreibung", "Anleitung", "Zugänge", "Aktiv"}
    upd = dict(new, body="Schritt 1\nSchritt 2b", enabled=False)
    ch = changes.build("skill", "mail", changes.skill_fields(new, meta), changes.skill_fields(upd, meta))
    assert ch["aktion"] == "aendern" and [f["feld"] for f in ch["felder"]] == ["Anleitung", "Aktiv"]
    assert ch["felder"][0]["diff"] == [[" ", "Schritt 1"], ["-", "Schritt 2"], ["+", "Schritt 2b"]]
    assert changes.summary(ch) == "Skill „mail“ geändert (geändert: Anleitung, Aktiv)."
    task = {"name": "Post", "prompt": "Prüfe", "schedule": {"type": "weekdays", "time": "07:00"}, "project_id": "p1"}
    ch = changes.build("aufgabe", "Post", changes.task_fields(task, meta), [])
    assert ch["aktion"] == "loeschen" and {"feld": "Zeitplan", "alt": "werktags um 07:00", "neu": None} in ch["felder"]


def test_task_heavy_flag_in_change_set():
    meta = {}
    task = {"name": "Post", "prompt": "Prüfe", "schedule": {"type": "daily", "time": "07:00"}}
    rows = dict((r[0], r[1]) for r in changes.task_fields(task, meta))
    assert rows["Besonders aufwändig"] == "nein"
    heavy = dict(task, heavy=True)
    ch = changes.build("aufgabe", "Post", changes.task_fields(task, meta), changes.task_fields(heavy, meta))
    assert ch["felder"] == [{"feld": "Besonders aufwändig", "alt": "nein", "neu": "ja"}]


def test_credential_change_never_shows_secrets():
    old = {"name": "Mail", "type": "imap", "fields": {"imap_host": "a", "password": "alt-geheim"}}
    same = dict(old, fields=dict(old["fields"], imap_host="b"))
    ch = changes.build("zugang", "Mail", changes.credential_fields(old, {"password"}),
                       changes.credential_fields(same, {"password"}, old))
    assert [f["feld"] for f in ch["felder"]] == ["imap_host"]
    new = dict(old, fields=dict(old["fields"], password="neu-geheim"))
    ch = changes.build("zugang", "Mail", changes.credential_fields(old, {"password"}),
                       changes.credential_fields(new, {"password"}, old))
    assert ch["felder"] == [{"feld": "password", "alt": "•••", "neu": "••• (neu)"}]
    assert "geheim" not in str(changes.build("zugang", "Mail", [], changes.credential_fields(new, {"password"})))


# ---------------------------------------------------------------- model choice (models.py) and stream guard
ms = load("models")

# SAIA's /models answer on 06.11.2026, 09:36 – GLM 5.3 and Qwen 3.8 27B did not send a token within 150 s
SAIA = [
    {"id": "deepseek-v4-flash-0731", "name": "DeepSeek V4 Flash 0731", "status": "ready", "demand": 0, "created": 1782907438, "input": ["text"], "output": ["text", "thought"]},
    {"id": "deepseek-v4.1-flash-1017", "name": "DeepSeek V4.1 Flash 1017", "status": "ready", "demand": 0, "created": 1793036378, "input": ["text"], "output": ["text", "thought"]},
    {"id": "eurollm-22b-instruct-2512", "name": "EuroLLM 22B", "status": "ready", "demand": 0, "created": 1785482424, "input": ["text"], "output": ["text"]},
    {"id": "gemma-4-31b-it", "name": "Gemma 4 31B", "status": "ready", "demand": 0, "created": 1777986871, "input": ["text", "image"], "output": ["text", "thought"]},
    {"id": "glm-5.3", "name": "GLM 5.3", "status": "ready", "demand": 5, "created": 1793031766, "input": ["text"], "output": ["text", "thought"]},
    {"id": "glm-5.3-flash", "name": "GLM 5.3 Flash", "status": "ready", "demand": 0, "created": 1787908914, "input": ["text", "image", "video"], "output": ["text", "thought"]},
    {"id": "meta-llama-3.1-8b-instruct", "name": "Llama 3.1 8B", "status": "ready", "demand": 0, "created": 1772676421, "input": ["text"], "output": ["text"]},
    {"id": "mistral-large-4-1t-a52b", "name": "Mistral Large 4", "status": "ready", "demand": 0, "created": 1793371638, "input": ["text", "image"], "output": ["text", "thought"]},
    {"id": "qwen3.5-397b-a17b", "name": "Qwen 3.5 397B", "status": "ready", "demand": 3, "created": 1776865347, "input": ["text", "image"], "output": ["text", "thought"]},
    {"id": "qwen3.8-27b", "name": "Qwen 3.8 27B", "status": "ready", "demand": 5, "created": 1787844341, "input": ["text", "image", "video"], "output": ["text", "thought"]},
]


def test_parse_model_ids():
    p = ms.parse("qwen3.5-397b-a17b")
    assert (p["family"], p["version"], p["total_b"], p["active_b"], p["light"]) == ("qwen", 3.5, 397, 17, False)
    p = ms.parse("deepseek-v4.1-flash-1017")
    assert (p["family"], p["version"], p["light"]) == ("deepseek", 4.1, True)
    p = ms.parse("mistral-large-4-1t-a52b")
    assert (p["family"], p["version"], p["total_b"]) == ("mistral", 4, 1000)
    assert ms.parse("meta-llama-3.1-8b-instruct")["family"] == "llama"
    assert ms.parse("qwen3-30b-a3b-instruct-2507")["version"] == 3
    assert ms.parse("eurollm-22b-instruct-2512")["version"] == 0


def test_pick_avoids_overloaded_models():
    idle = [dict(m, demand=0) for m in SAIA]
    assert ms.pick(idle, "chat") == "glm-5.3"            # strongest when nobody else is on it
    assert ms.pick(SAIA, "chat") == "mistral-large-4-1t-a52b"  # GLM at demand 5 → the free, similarly strong one
    assert ms.pick(SAIA, "agent") == "deepseek-v4.1-flash-1017"
    assert ms.pick(SAIA, "vision") in ("mistral-large-4-1t-a52b", "qwen3.5-397b-a17b")
    assert ms.pick(SAIA, "chat", load_aware=False) == "glm-5.3"
    # LLMitMir's own observation counts like high demand …
    slow = [dict(m, demand=0, slow=m["id"] == "glm-5.3") for m in SAIA]
    assert ms.pick(slow, "chat") == "mistral-large-4-1t-a52b"
    # … and a model that just answered quickly is not "busy", whatever the reported demand
    fast = [dict(m, fast=m["id"] == "glm-5.3") for m in SAIA]
    assert not ms.busy(next(m for m in fast if m["id"] == "glm-5.3"))
    assert ms.busy(next(m for m in SAIA if m["id"] == "glm-5.3"))
    # demand 6 (never answered in the measurement) is out, 3 barely matters
    assert ms.demand_penalty(6) >= 50 and ms.demand_penalty(3) <= 3
    # gone or not ready models are never picked
    assert ms.pick([dict(m, demand=0, status="loading" if m["id"] == "glm-5.3" else "ready") for m in SAIA], "chat") != "glm-5.3"


def test_alternative_recommendation():
    alt = ms.alternative(SAIA, "glm-5.3", "chat")
    assert alt["id"] == "mistral-large-4-1t-a52b" and alt["similar"] and alt["demand"] == 0
    # images in the chat: only models that can see them
    assert "image" in next(m for m in SAIA if m["id"] == ms.alternative(SAIA, "qwen3.8-27b", "chat", need_image=True)["id"])["input"]
    # never recommend something far weaker
    only_weak = [m for m in SAIA if m["id"] in ("glm-5.3", "meta-llama-3.1-8b-instruct")]
    assert ms.alternative(only_weak, "glm-5.3", "chat") is None
    # nothing to recommend when all good ones are busy
    assert ms.alternative([dict(m, demand=5) for m in SAIA], "glm-5.3", "chat") is None


def test_new_releases_are_estimated_and_preferred():
    new = {"id": "glm-5.4", "name": "GLM 5.4", "status": "ready", "demand": 0, "created": 1800000000, "input": ["text"], "output": ["text", "thought"]}
    assert ms.quality("glm-5.4", "chat", new) > ms.quality("glm-5.3", "chat")
    assert ms.pick([dict(m, demand=0) for m in SAIA] + [new], "chat") == "glm-5.4"
    # a new flash model is compared with the flash line, not with the big model
    fl = {"id": "glm-5.4-flash", "input": ["text"], "output": ["text"]}
    assert ms.quality("glm-5.4-flash", "chat", fl) < ms.quality("glm-5.3", "chat")
    # unknown family: estimated from size, never 0 for chat
    other = {"id": "kimi-k3-1t-a32b", "input": ["text"], "output": ["text", "thought"]}
    assert 60 <= ms.quality(other["id"], "chat", other) <= 83
    assert ms.quality("bge-m3-embedding", "chat", {"id": "bge-m3-embedding"}) > 0
    assert not ms.candidates([{"id": "bge-m3-embedding", "status": "ready"}], "chat")


def test_models_the_provider_marks_external_are_recognised_and_never_picked():
    # SAIA kennzeichnet weitergeleitete Modelle im Namen (so prueft es auch die Oberflaeche von Chat AI)
    assert ms.marked_external({"id": "openai-gpt-5.2", "name": "GPT-5.2 (External)"})
    assert ms.marked_external({"id": "irgendwas", "name": "Irgendwas (external)"})
    assert ms.marked_external({"id": "x", "external": True})
    assert ms.marked_external({"id": "claude-sonnet-5-5", "name": "Claude Sonnet 5.5"})  # Kennung wie im SAIA-Backend
    assert not ms.marked_external({"id": "openai-gpt-oss-120b", "name": "GPT OSS 120B"})  # offenes Modell
    assert not ms.marked_external({"id": "glm-5.3", "name": "GLM 5.3"})
    ext = {"id": "openai-gpt-5.2", "name": "GPT-5.2 (External)", "status": "ready", "demand": 0, "created": 1799999999,
           "input": ["text", "image"], "output": ["text", "thought"]}
    known, _ = ms.merge_known([], SAIA + [ext], 1000.0)
    assert next(m for m in known if m["id"] == "openai-gpt-5.2")["external"]
    assert not next(m for m in known if m["id"] == "glm-5.3")["external"]
    # LLMitMir waehlt es nie selbst – auch nicht als Ausweichmodell oder im Gespraech, selbst wenn es frei und stark waere
    strong = [dict(m, demand=5) for m in known if not m["external"]] + [dict(ext, external=True)]
    assert all(ms.pick(strong, r) != "openai-gpt-5.2" for r in ms.ROLES)
    alt = ms.alternative(strong, "glm-5.3", "chat")
    assert alt is None or alt["id"] != "openai-gpt-5.2"
    assert ms.pick_voice(strong) != "openai-gpt-5.2"


def test_merge_known_marks_new_and_gone():
    old, _ = ms.merge_known([], SAIA, 1000.0)
    assert all(m["first_seen"] == 0 for m in old)  # the first list is not "new"
    fresh = [m for m in SAIA if m["id"] != "deepseek-v4-flash-0731"] + [{"id": "glm-5.4", "status": "ready", "demand": 1}]
    known, new = ms.merge_known(old, fresh, 2000.0)
    assert new == ["glm-5.4"]
    assert next(m for m in known if m["id"] == "glm-5.4")["first_seen"] == 2000.0
    gone = next(m for m in known if m["id"] == "deepseek-v4-flash-0731")
    assert gone["gone"] and not ms.usable(gone)
    # lists stored before 0.4 have no first_seen: those models are not "new" after the update
    upgraded, _ = ms.merge_known([{"id": m["id"]} for m in SAIA], SAIA, 3000.0)
    assert all(m["first_seen"] == 0 for m in upgraded)
    later, _ = ms.merge_known(known, fresh, 2000.0 + 31 * 86400)
    assert not any(m["id"] == "deepseek-v4-flash-0731" for m in later)


prov = load("provider")


def _run(coro):
    import asyncio
    return asyncio.run(coro)


async def _hanging(chunks, hang_first=1000.0):
    import asyncio
    await asyncio.sleep(hang_first)
    for c in chunks:
        yield c


CHUNK = {"choices": [{"delta": {"content": "Hallo"}}]}


def test_guard_stream_recommends_and_switches():
    import asyncio

    async def main():
        stop, switch = asyncio.Event(), asyncio.Event()
        slow_calls, first = [], []

        async def on_slow(w):
            slow_calls.append(w)
            return False

        async def on_first(w):
            first.append(w)

        # slow model that answers after a while: one warning, then the chunks still arrive
        out = [c async for c in prov.guard_stream(_hanging([CHUNK, CHUNK], 0.15), stop, switch, first_timeout=0.05,
                                                  on_slow=on_slow, on_first=on_first)]
        assert len(out) == 2 and len(slow_calls) == 1 and first and first[0] >= 0.15

        # on_slow decides to switch (scheduled task) → ModelSwitch, the hanging request is abandoned
        async def switch_now(w):
            return True
        with pytest.raises(prov.ModelSwitch):
            async for _ in prov.guard_stream(_hanging([CHUNK]), stop, switch, first_timeout=0.05, on_slow=switch_now, on_first=on_first):
                pass

        # the person clicks "switch" while waiting
        asyncio.get_running_loop().call_later(0.05, switch.set)
        with pytest.raises(prov.ModelSwitch):
            async for _ in prov.guard_stream(_hanging([CHUNK]), stop, switch, first_timeout=10, on_slow=on_slow, on_first=on_first):
                pass
        switch.clear()

        # stop ends the wait at once (before: up to 15 minutes)
        asyncio.get_running_loop().call_later(0.05, stop.set)
        t = asyncio.get_running_loop().time()
        out = [c async for c in prov.guard_stream(_hanging([CHUNK]), stop, switch, first_timeout=10, on_slow=on_slow, on_first=on_first)]
        assert out == [] and asyncio.get_running_loop().time() - t < 1

    _run(main())


def test_real_output_ignores_role_header():
    assert not prov.real_output({"choices": [{"delta": {"role": "assistant"}}]})
    assert prov.real_output({"choices": [{"delta": {"reasoning_content": "hm"}}]})
    assert prov.real_output({"choices": [{"delta": {}, "finish_reason": "stop"}]})


def test_views_resolve_and_clean():
    # nobody configured anything: everybody starts in the simple view and may switch
    assert views.resolve(None, "u1", None) == {"view": "simple", "locked": False, "policy": "choice"}
    assert views.resolve({}, "u1", "expert")["view"] == "expert"
    assert views.resolve({}, "u1", "kaputt")["view"] == "simple"
    cfg = {"default": "choice", "users": {"u2": "expert", "u3": "simple"}}
    # a rule for the person wins over the own choice and locks it
    assert views.resolve(cfg, "u2", "simple") == {"view": "expert", "locked": True, "policy": "expert"}
    assert views.resolve(cfg, "u3", "expert") == {"view": "simple", "locked": True, "policy": "simple"}
    assert views.resolve(cfg, "u1", "expert") == {"view": "expert", "locked": False, "policy": "choice"}
    # a rule for everybody applies to people without their own rule
    assert views.resolve({"default": "simple", "users": {"u2": "choice"}}, "u1", "expert")["view"] == "simple"
    assert views.resolve({"default": "simple", "users": {"u2": "choice"}}, "u2", "expert")["view"] == "expert"
    # cleaning drops "as for everybody" entries and rejects unknown values
    assert views.clean({"default": "expert", "users": {"a": "", "b": "simple"}}) == {"default": "expert", "users": {"b": "simple"}}
    assert views.clean(None) == {"default": "choice", "users": {}}
    with pytest.raises(ValueError):
        views.clean({"default": "laie"})
    with pytest.raises(ValueError):
        views.clean({"users": {"a": "laie"}})


nd = load("notifydevices")


def _dev(key, name, user, service="", available=True):
    return {"key": key, "name": name, "service": service, "entity_id": "", "user_id": user,
            "source": "mobile_app", "available": available}


def test_notify_devices_only_own_and_readable_names():
    devs = [_dev("d1", "Pixel 8", "anna", "notify.mobile_app_pixel_8"), _dev("d2", "Tablet", "anna", "notify.mobile_app_tablet"),
            _dev("d3", "Galaxy S24", "carla", "notify.mobile_app_galaxy_s24"), _dev("d4", "Lautsprecher", None)]
    # only the person's own devices, and never an identifier instead of the name
    assert [d["name"] for d in nd.for_user(devs, "anna")] == ["Pixel 8", "Tablet"]
    assert nd.for_user(devs, "ben") == []
    # own choice wins
    assert nd.resolve(nd.for_user(devs, "anna"), "anna", {"notify_device": "d2"})["name"] == "Tablet"
    # a device of somebody else is never used
    assert nd.resolve(nd.for_user(devs, "anna"), "anna", {"notify_device": "d3"}) is None
    # exactly one device: no choice needed
    assert nd.resolve(nd.for_user(devs, "carla"), "carla", {})["name"] == "Galaxy S24"
    # several devices and nothing chosen: ask instead of guessing
    assert nd.resolve(nd.for_user(devs, "anna"), "anna", {}) is None
    # setting from before the change (a notify service) still resolves to the device
    assert nd.resolve(nd.for_user(devs, "anna"), "anna", {"notify_service": "notify.mobile_app_tablet"})["name"] == "Tablet"


def test_notify_device_links_by_admin():
    devs = [_dev("d1", "Pixel 8", "anna"), _dev("d2", "Galaxy S24", "carla"), _dev("d3", "Altes Handy", None)]
    linked = nd.apply_links(devs, {"overrides": {"d2": "anna", "d3": "ben"}})
    assert [d["name"] for d in nd.for_user(linked, "anna")] == ["Pixel 8", "Galaxy S24"]
    assert [d["name"] for d in nd.for_user(linked, "ben")] == ["Altes Handy"]
    assert nd.for_user(linked, "carla") == []
    assert all(d.get("linked_by_admin") for d in linked if d["key"] in ("d2", "d3"))
    # an empty value means "as Home Assistant says"
    assert nd.clean_links({"overrides": {"d2": "", "d3": "ben"}}) == {"overrides": {"d3": "ben"}}
    assert nd.clean_links(None) == {"overrides": {}}
    assert nd.clean_name("  Tablet \n") == "Tablet"


# ---------------------------------------------------------------- external providers, prices, Claude format
pr = load("pricing")
pv = load("providers")
cc = load("claude_convert")


def test_prices_and_cost():
    p = pr.price_eur("claude-sonnet-5-5", None, 1.0)
    assert (p["in"], p["out"], p["source"]) == (2.0, 10.0, "list")
    assert pr.price_eur("my-claude-opus-5-5", None, 1.0)["in"] == 4.0  # deployment names with a prefix
    assert pr.price_eur("kimi-k3", None, 1.0) is None  # unknown → never offered
    own = pr.price_eur("kimi-k3", {"in": "1,5", "out": 6}, 0.9)
    assert (own["in"], own["out"], own["cache_read"], own["source"]) == (1.5, 6.0, 0.15, "admin")
    # 1 M input + 100 k output on Sonnet 5.5 at 0.86 €/$: 1.72 + 0.86
    eur = pr.cost({"input": 1_000_000, "output": 100_000}, pr.price_eur("claude-sonnet-5-5", None, 0.86))
    assert round(eur, 4) == 2.58
    # Haiku 5.5 is dearer above 100 k prompt tokens
    h = pr.price_eur("claude-haiku-5-5", None, 1.0)
    assert pr.cost({"input": 50_000}, h) == 50_000 * 0.10 / 1e6
    assert pr.cost({"input": 150_000}, h) == 150_000 * 0.50 / 1e6
    assert pr.blended(pr.price_eur("claude-haiku-5-5", None, 1)) < pr.blended(pr.price_eur("claude-opus-5-5", None, 1))


def test_ledger_months_and_limits():
    from datetime import date
    led = {}
    pr.book(led, "u1", "foundry:claude-sonnet-5-5", {"input": 1000, "output": 10}, 0.5, day=date(2026, 10, 30))
    pr.book(led, "u1", "foundry:claude-sonnet-5-5", {"input": 1000, "output": 10}, 0.25, day=date(2026, 11, 2), task=True)
    pr.book(led, "u1", "anthropic:claude-opus-5-5", {"input": 10}, 1.0, day=date(2026, 11, 3))
    assert pr.month_cost(led, "u1", "2026-11") == 1.25
    assert pr.month_cost(led, "u1", "2026-10") == 0.5
    ms = pr.months(led, "u1", 3, today=date(2026, 11, 8))
    assert [x["month"] for x in ms] == ["2026-09", "2026-10", "2026-11"]
    assert ms[2]["eur"] == 1.25 and ms[2]["task_eur"] == 0.25 and ms[2]["requests"] == 2
    assert set(ms[2]["models"]) == {"foundry:claude-sonnet-5-5", "anthropic:claude-opus-5-5"}
    assert pr.limit_for({"u1": "12,5"}, 5, "u1") == 12.5
    assert pr.limit_for({}, 5, "u2") == 5 and pr.limit_for({}, None, "u2") == 0


def test_provider_order_and_emergency():
    order = pv.normalize([{"id": "main"}, {"id": "foundry", "enabled": True, "mode": "fallback"},
                          {"id": "anthropic", "enabled": True, "mode": "fallback"}])
    st = pv.unlocked(order, {"main": True, "foundry": True, "anthropic": True})
    assert st["foundry"]["unlocked"] is False and st["anthropic"]["unlocked"] is False and not pv.emergency(st)
    st = pv.unlocked(order, {"main": False, "foundry": True, "anthropic": True})
    assert st["foundry"] == {"unlocked": True, "why": "fallback"} and st["anthropic"]["unlocked"] is False
    st = pv.unlocked(order, {"main": False, "foundry": False, "anthropic": True})
    assert st["anthropic"]["unlocked"] and pv.emergency(st)
    # "always" providers can be picked any time; a disabled one does not count in the chain
    order2 = pv.normalize([{"id": "foundry", "enabled": True, "mode": "always"}, {"id": "main"},
                           {"id": "anthropic", "enabled": False}])
    st = pv.unlocked(order2, {"main": True, "foundry": True})
    assert st["foundry"]["unlocked"] and st["main"]["unlocked"] and st["anthropic"]["why"] == "disabled"
    assert [p["id"] for p in pv.normalize([{"id": "anthropic"}, {"id": "bogus"}])] == ["anthropic", "main", "foundry"]
    assert pv.split("foundry:claude-sonnet-5-5") == ("foundry", "claude-sonnet-5-5")
    assert pv.split("llama3:8b") == ("main", "llama3:8b") and not pv.is_external("glm-5.3")
    models = [{"key": "foundry:claude-opus-5-5", "provider": "foundry", "blended": 8},
              {"key": "foundry:claude-haiku-5-5", "provider": "foundry", "blended": 0.2},
              {"key": "anthropic:claude-sonnet-5-5", "provider": "anthropic", "blended": 4}]
    st = pv.unlocked(order, {"main": False, "foundry": True, "anthropic": True})
    usable = {"main": False, "foundry": True, "anthropic": True}
    assert pv.pick_fallback(order, st, usable, models) == "foundry:claude-haiku-5-5"
    assert pv.pick_fallback(order, st, usable, models, "foundry:claude-opus-5-5") == "foundry:claude-opus-5-5"
    assert pv.pick_fallback(order, st, usable, models, "anthropic:claude-sonnet-5-5") == "foundry:claude-haiku-5-5"  # locked


def test_foundry_endpoint_forms():
    assert pv.foundry_base("https://res.services.ai.azure.com/anthropic/v1/messages") == ("https://res.services.ai.azure.com/anthropic", "")
    assert pv.foundry_base("https://res.services.ai.azure.com/") == ("https://res.services.ai.azure.com/anthropic", "")
    assert pv.foundry_base("res.services.ai.azure.com/anthropic") == ("https://res.services.ai.azure.com/anthropic", "")
    assert pv.foundry_base("myresource") == ("", "myresource")
    # the Azure OpenAI address of the same resource works too
    assert pv.foundry_base("https://my-resource.openai.azure.com/openai/v1") == ("https://my-resource.services.ai.azure.com/anthropic", "")
    assert pv.foundry_base("https://Res.cognitiveservices.azure.com/") == ("https://res.services.ai.azure.com/anthropic", "")


def test_claude_messages_from_chat():
    chat = [
        {"role": "user", "content": "Hallo", "notes": None},
        {"role": "assistant", "content": "Ich schaue nach.", "tool_calls": [
            {"id": "chatcmpl-tool:1", "function": {"name": "ha_states", "arguments": '{"filter": "sensor."}'}},
            {"id": "call_2", "function": {"name": "web_search", "arguments": "kaputt"}}]},
        {"role": "tool", "tool_call_id": "chatcmpl-tool:1", "content": "21 °C", "notes": ["[LLMitMir] Nur noch 3 Schritte"]},
        {"role": "tool", "tool_call_id": "unbekannt", "content": "verwaist"},
        {"role": "user", "content": [{"type": "text", "text": "Und das Bild?"},
                                     {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,QUJD"}}]},
        {"role": "assistant", "content": "", "claude_blocks": [
            {"type": "thinking", "thinking": "hm", "signature": "sig", "extra": 1},
            {"type": "text", "text": "Ein Hund.", "citations": None}, {"type": "text", "text": ""}]},
    ]
    out = cc.to_messages(chat)
    assert [m["role"] for m in out] == ["user", "assistant", "user", "assistant"]
    a = out[1]["content"]
    assert a[1] == {"type": "tool_use", "id": "chatcmpl-tool_1", "name": "ha_states", "input": {"filter": "sensor."}}
    assert a[2]["input"] == {}  # invalid JSON arguments
    u = out[2]["content"]
    # results first (the missing one marked as aborted), the orphan dropped, then the reminder and the next message
    assert [b["type"] for b in u] == ["tool_result", "tool_result", "text", "text", "image"]
    assert u[0]["tool_use_id"] == "chatcmpl-tool_1" and u[1]["tool_use_id"] == "call_2" and u[1]["content"] == cc.ABORTED
    assert u[4]["source"] == {"type": "base64", "media_type": "image/jpeg", "data": "QUJD"}
    assert out[3]["content"] == [{"type": "thinking", "thinking": "hm", "signature": "sig"}, {"type": "text", "text": "Ein Hund."}]
    assert cc.to_messages(chat) == out  # deterministic
    assert all(b["type"] != "thinking" for m in cc.strip_thinking(out) for b in m["content"])
    assert cc.to_messages([{"role": "assistant", "content": "x"}])[0]["role"] == "user"
    t = cc.to_tools([{"type": "function", "function": {"name": "f", "description": "d", "parameters": {"properties": {"a": {}}}}}])
    assert t == [{"name": "f", "description": "d", "input_schema": {"properties": {"a": {}}, "type": "object"}}]


def test_claude_stream_translation():
    tr = cc.StreamTranslator()
    evs = [
        {"type": "message_start", "message": {"model": "claude-sonnet-5-5", "usage": {"input_tokens": 100, "cache_read_input_tokens": 900, "output_tokens": 1}}},
        {"type": "content_block_start", "index": 0, "content_block": {"type": "thinking"}},
        {"type": "content_block_delta", "index": 0, "delta": {"type": "thinking_delta", "thinking": "Denke"}},
        {"type": "content_block_delta", "index": 1, "delta": {"type": "text_delta", "text": "Hallo"}},
        {"type": "content_block_start", "index": 2, "content_block": {"type": "tool_use", "id": "toolu_1", "name": "ha_states"}},
        {"type": "content_block_delta", "index": 2, "delta": {"type": "input_json_delta", "partial_json": '{"a":'}},
        {"type": "content_block_delta", "index": 2, "delta": {"type": "input_json_delta", "partial_json": '1}'}},
        {"type": "message_delta", "delta": {"stop_reason": "tool_use"}, "usage": {"output_tokens": 42}},
        {"type": "text", "text": "Hallo"},  # SDK helper events are ignored
    ]
    chunks = [c for c in (tr.feed(e) for e in evs) if c]
    assert tr.started and tr.usage == {"input": 100, "output": 42, "cache_read": 900, "cache_write": 0}
    assert chunks[0]["choices"][0]["delta"] == {"reasoning": "Denke"}
    assert chunks[-1]["choices"][0]["finish_reason"] == "tool_calls"
    args = "".join(tc["function"]["arguments"] for c in chunks for ch in c["choices"] for tc in ch["delta"].get("tool_calls") or [])
    assert args == '{"a":1}'
    assert tr.usage_chunk()["usage"]["prompt_tokens"] == 1000


def test_scrub_variants_and_rotation():
    import base64, urllib.parse
    store = {"k1": {"id": "k1", "name": "NC", "type": "webdav", "fields": {"url": "https://x", "username": "anna", "password": "p@ss w/rd+1"}}}
    sec = creds.secret_values(store)
    pw = "p@ss w/rd+1"
    for leaked in (pw, urllib.parse.quote(pw, safe=""), urllib.parse.quote_plus(pw), base64.b64encode(pw.encode()).decode(),
                   base64.b64encode(b"anna:" + pw.encode()).decode()):
        assert leaked not in creds.scrub(f"Fehler: {leaked} abgelehnt", sec), leaked
    assert creds.scrub("Authorization: Basic " + base64.b64encode(b"anna:" + pw.encode()).decode(), sec) == "Authorization: Basic •••"
    old = store["k1"]
    assert creds.secret_changes(old, {"type": "webdav", "fields": dict(old["fields"], password="neu")})
    assert not creds.secret_changes(old, {"type": "webdav", "fields": dict(old["fields"], url="https://y")})
    assert creds.secret_changes(old, {"type": "webdav", "fields": {"url": "https://x", "username": "anna"}})  # removed


def test_scrub_nested():
    req = {"system": "pw geheim123", "messages": [{"content": [{"type": "text", "text": "x geheim123"},
                                                              {"type": "thinking", "signature": "geheim123"}]}]}
    out = creds.scrub_obj(req, ["geheim123"])
    assert out["system"] == "pw •••" and out["messages"][0]["content"][0]["text"] == "x •••"
    assert out["messages"][0]["content"][1]["signature"] == "geheim123"  # signatures stay untouched

def test_task_notify_decision():
    """Only what the run itself declares reaches the phone: nothing, a new result, or a question."""
    tn = load("tasknotify")
    # "nur bei neuem Ergebnis oder Fehler": a run without news stays silent, however long its report is
    assert not tn.should_notify("on_change", "done", "nichts", "", "")
    assert tn.should_notify("on_change", "done", "ergebnis", "Neue Rechnung 85,16 €", "")
    assert not tn.should_notify("on_change", "done", "ergebnis", "Neue Rechnung 85,16 €", "Neue Rechnung 85,16 €")
    assert tn.should_notify("on_change", "done", "frage", "Wem gehört der OBI-Bon?", "")
    assert tn.should_notify("on_change", "error", "nichts", "", "")
    # "nur bei Fehlern": questions and results stay silent, a stopped run is no error
    assert tn.should_notify("error", "error", "nichts", "", "")
    assert not tn.should_notify("error", "done", "frage", "Wem gehört der OBI-Bon?", "")
    assert not tn.should_notify("error", "stopped", "frage", "", "")
    # "nach jedem Lauf" and "nie"
    assert tn.should_notify("always", "done", "nichts", "", "")
    assert not tn.should_notify("never", "error", "frage", "", "")
    # an unknown declaration counts as "nothing to report"
    assert not tn.should_notify("on_change", "done", "", "", "")


def test_task_notify_same_news():
    """A standing state the person already knows is no news, a changed number always is."""
    tn = load("tasknotify")
    mail = "Postfach: keine neuen Mails, kein Spam. Offen: Google Play – Händlerstatus bis 01.02.2027 angeben."
    mail2 = "Postfach: keine neuen Mails, keine Werbung. Offen: Google Play – Händlerstatus bis 01.02.2027 angeben (sonst App-Entfernung)."
    assert tn.same_news(mail, mail2)
    assert not tn.same_news("Neue Rechnung OBI 85,16 €", "Neue Rechnung OBI 85,17 €")
    assert not tn.same_news("Keine neuen Belege.", "Neuer Beleg: Stadtwerke 120,00 €.")
    assert not tn.same_news("", "irgendwas")
    # the same question does not ring every run – but comes back as a reminder after a week
    day = 86400.0
    assert not tn.should_notify("on_change", "done", "frage", "Vault-Passwörter neu setzen?",
                                "Vault-Passwörter neu setzen?", 1000.0, 1000.0 + 2 * day)
    assert tn.should_notify("on_change", "done", "frage", "Vault-Passwörter neu setzen?",
                            "Vault-Passwörter neu setzen?", 1000.0, 1000.0 + 8 * day)
    assert not tn.should_notify("on_change", "done", "ergebnis", mail, mail2)
    assert not tn.should_notify("on_change", "done", "ergebnis", mail2, mail)
    assert tn.should_notify("on_change", "done", "ergebnis", "Neue Mail von Google Play: Händlerstatus prüfen.", mail2)

def test_credential_use_counter():
    """Every tool call that got through counts, external models additionally in their own counter."""
    c = {"id": "k1", "name": "Hof Nextcloud", "type": "webdav", "fields": {"password": "pw"}}
    creds.note_use(c, model="glm-5.3", external=False, ts=100.0)
    assert (c["uses"], c["last_used"], c["last_model"]) == (1, 100.0, "glm-5.3")
    assert "ext_uses" not in c
    creds.note_use(c, model="claude-sonnet-4-5", external=True, ts=200.0)
    assert (c["uses"], c["last_used"], c["last_model"]) == (2, 200.0, "claude-sonnet-4-5")
    assert (c["ext_uses"], c["ext_uses_since"], c["ext_last"]) == (1, 1, 200.0)
    # after a new secret the external counter starts again, the general one keeps counting
    c.update(ext_uses_since=0)
    creds.note_use(c, model="claude-sonnet-4-5", external=True, ts=300.0)
    assert (c["uses"], c["ext_uses"], c["ext_uses_since"]) == (3, 2, 1)


sharing = load("sharing")


def test_share_clean_and_rights():
    """Sharing keeps one entry per person, drops the owner and never invents rights."""
    users = sharing.clean([{"user_id": "u1", "edit": True, "notify": False},
                           {"user_id": "u1", "edit": False, "notify": True},
                           {"id": "u2", "notify": True},
                           {"user_id": ""}, "quatsch"])
    assert users == {"u1": {"edit": True, "notify": False}, "u2": {"edit": False, "notify": True}}
    assert sharing.clean(None) == {}
    assert sharing.users({"users": users}) == ["u1", "u2"]
    assert sharing.recipients({"users": users}) == ["u2"]
    assert sharing.rights({"users": users}, "u1") == {"owner": False, "edit": True, "notify": False}
    assert sharing.rights({"users": users}, "u2") == {"owner": False, "edit": False, "notify": True}
    assert sharing.rights({"users": users}, "fremd") == {"owner": False, "edit": False, "notify": False}
    assert sharing.rights(None, "u1") == {"owner": False, "edit": False, "notify": False}


def test_share_summary():
    """The one-line summary names every person and what they may do."""
    share = {"users": {"u1": {"edit": True, "notify": True}, "u2": {"edit": False, "notify": False},
                       "u3": {"edit": True, "notify": False}}}
    names = {"u1": "Doro", "u2": "Hannes", "u3": "Niko"}
    assert sharing.summary(share, names) == "Doro (bearbeiten und Benachrichtigung), Hannes (nur ansehen), Niko (bearbeiten)"
    assert sharing.summary(None) == "niemand"
    assert sharing.summary({"users": {"u9": {"edit": False, "notify": True}}}) == "u9 (Benachrichtigung)"


def test_credential_check_verdict():
    # abgelehnte Anmeldung ist der Fall, der in der Liste rot werden muss
    assert ck.verdict(401) == (False, "HTTP 401: Benutzername, Passwort oder Token wurde abgelehnt")
    assert ck.verdict(403)[0] is False
    assert ck.verdict(404)[0] is False
    assert ck.verdict(404, reachable_404=True)[0] is True
    assert ck.verdict(200) == (True, "HTTP 200: erreichbar")
    assert ck.verdict(429)[0] is True  # erreichbar, nur gerade ausgelastet
    assert ck.verdict(503)[0] is False
    assert ck.verdict(None, "Keine Verbindung: ClientConnectorError")[0] is False


def test_credential_check_state():
    broken = {"check": {"ok": False, "message": "HTTP 401: abgelehnt"}}
    good = {"check": {"ok": True, "message": "HTTP 200: erreichbar"}}
    assert ck.failed(broken) and not ck.failed(good) and not ck.failed({})
    assert ck.summary(broken) == "HTTP 401: abgelehnt"
    assert ck.summary(good) == "" and ck.summary({}) == ""


def test_credential_check_auth_errors():
    assert ck.looks_like_auth_error("Fehler: HTTP 401 bei Hof Share")
    assert ck.looks_like_auth_error("Anmeldung abgelehnt: [AUTHENTICATIONFAILED] Invalid credentials")
    assert not ck.looks_like_auth_error("Fehler: HTTP 500")
    assert not ck.looks_like_auth_error("")


def test_credential_check_missing_fields():
    assert ck._missing({"type": "bearer", "fields": {"url": "https://x", "token": ""}}) == "token"
    assert ck._missing({"type": "bearer", "fields": {"url": "https://x", "token": "abc"}}) == ""
    assert ck._missing({"type": "other", "fields": {}}) == ""

def test_credential_expiry():
    from datetime import date
    today = date(2026, 11, 11)
    assert creds.expiry({"valid_until": ""}, today) == {"date": "", "days": None, "expired": False, "soon": False}
    assert creds.expiry({}, today)["date"] == ""
    soon = creds.expiry({"valid_until": "2026-11-20"}, today)
    assert (soon["days"], soon["expired"], soon["soon"]) == (9, False, True)
    far = creds.expiry({"valid_until": "2027-11-05"}, today)
    assert (far["days"], far["expired"], far["soon"]) == (359, False, False)
    gone = creds.expiry({"valid_until": "2026-11-01"}, today)
    assert (gone["days"], gone["expired"], gone["soon"]) == (-10, True, False)
    # heute ist noch nicht abgelaufen, aber gewarnt
    assert creds.expiry({"valid_until": "2026-11-11"}, today)["soon"] is True
    # Unsinn im Feld darf nichts kaputt machen
    assert creds.expiry({"valid_until": "bald"}, today)["days"] is None


def test_retention_days():
    # Standard ist aus (0), beim Einschalten schlägt die Oberfläche 30 Tage vor
    assert retention.clean_days(None) == 0 and retention.clean_days("") == 0
    assert retention.DEFAULT_DAYS == 0 and retention.SUGGEST_DAYS == 30
    assert retention.clean_days(0) == 0 and retention.clean_days("30") == 30
    with pytest.raises(ValueError):
        retention.clean_days(-1)
    with pytest.raises(ValueError):
        retention.clean_days(retention.MAX_DAYS + 1)
    with pytest.raises(ValueError):
        retention.clean_days("sieben")
    assert retention.describe(30) == "30 Tage" and retention.describe(1) == "1 Tag"
    assert retention.describe(0) == "aus"


def test_retention_expiry():
    day = 86400
    chats = {"a": {"kind": "chat", "updated": 1000},
             "b": {"kind": "cowork", "updated": 1000, "project_id": "p1"},
             "c": {"kind": "task_run", "updated": 1000},          # Lauf einer Aufgabe: bleibt
             "d": {"kind": "chat", "updated": 1000, "pinned": True},  # angeheftet: bleibt
             "e": {"kind": "chat", "updated": 1000, "project_id": "weg"}}  # Projekt gelöscht: Frist der Person
    projects = {"p1": {"retention_days": 30}}
    # ohne eigene Frist ist das Löschen aus: nichts verschwindet
    assert retention.expired(chats, {}, {}, 1000 + 8 * day) == []
    # Frist der Person für alles außerhalb von Projekten
    assert retention.expired(chats, projects, {"retention_days": 7}, 1000 + 8 * day) == ["a", "e"]
    # Projektfrist greift, sobald sie abgelaufen ist – ohne Frist der Person bleibt der Rest
    assert retention.expired(chats, projects, {}, 1000 + 31 * day) == ["b"]
    assert retention.expired(chats, projects, {"retention_days": 7}, 1000 + 31 * day) == ["a", "b", "e"]
    # 0 = unbegrenzt, auch im Projekt
    assert retention.expired(chats, {"p1": {"retention_days": 0}}, {"retention_days": 0}, 1000 + 999 * day) == []
    # eigene Frist der Person für alles außerhalb von Projekten
    assert retention.expired(chats, projects, {"retention_days": 2}, 1000 + 3 * day) == ["a", "e"]
    # gerade eben benutzt: nichts abgelaufen
    assert retention.expired({"x": {"kind": "chat", "updated": 1000}}, {}, {}, 1000 + 6 * day) == []


def _pkg(mod: str):
    """Ein Modul des Pakets mit relativen Importen laden – ohne das Home-Assistant-__init__ auszuführen."""
    import types

    if "lmpkg" not in sys.modules:
        pkg = types.ModuleType("lmpkg")
        pkg.__path__ = [str(BASE)]
        sys.modules["lmpkg"] = pkg
    return importlib.import_module(f"lmpkg.{mod}")


ICS = """BEGIN:VCALENDAR\r
BEGIN:VEVENT\r
UID:1\r
SUMMARY:Teamrunde\r
DTSTART;TZID=Europe/Berlin:20261116T100000\r
DTEND;TZID=Europe/Berlin:20261116T110000\r
END:VEVENT\r
BEGIN:VEVENT\r
UID:2\r
SUMMARY:Alt\r
DTSTART:20250101T100000Z\r
DTEND:20250101T110000Z\r
END:VEVENT\r
BEGIN:VEVENT\r
UID:3\r
SUMMARY:Jour fixe\r
DTSTART:20260105T080000Z\r
RRULE:FREQ=WEEKLY;BYDAY=MO\r
END:VEVENT\r
BEGIN:VEVENT\r
UID:4\r
SUMMARY:Serie vorbei\r
DTSTART:20260105T080000Z\r
RRULE:FREQ=WEEKLY;UNTIL=20260301T000000Z\r
END:VEVENT\r
BEGIN:VEVENT\r
UID:5\r
SUMMARY:Urlaub\r
DTSTART;VALUE=DATE:20261110\r
DTEND;VALUE=DATE:20261114\r
END:VEVENT\r
END:VCALENDAR\r
"""


def test_gwdg_account_like_calmerge():
    # wie calmerge: ohne @ wird @gwdg.de ergänzt, alles klein; Kalender und Kontakte laufen über EWS
    assert creds.gwdg_email(" Max.Muster ") == "max.muster@gwdg.de"
    assert creds.gwdg_email("Max.Muster@Uni-Goettingen.de") == "max.muster@uni-goettingen.de"
    assert creds.gwdg_email("") == ""
    f = creds.normalize_fields("gwdg", {"username": "Max.Muster", "password": "pw", "share_token": ""}, ["calendar"])
    assert f == {"username": "max.muster@gwdg.de", "login": "max.muster", "password": "pw",
                 "ews_url": creds.GWDG_EWS}
    # eine abweichende Kennung bleibt erhalten
    f2 = creds.normalize_fields("gwdg", {"username": "erika.mustermann@gwdg.de", "login": "emuste1", "password": "pw"},
                                ["calendar"])
    assert f2["login"] == "emuste1" and f2["username"] == "erika.mustermann@gwdg.de"
    # alle Dienste: Postfach kommt dazu, abgewählte Adressen verschwinden wieder
    f = creds.normalize_fields("gwdg", dict(f, username="max.muster"), ["mail", "contacts"])
    assert f["ews_url"] == creds.GWDG_EWS  # Postfach, Kalender und Kontakte: derselbe Endpunkt
    assert "imap_host" not in f and "smtp_host" not in f  # kein IMAP/SMTP mehr nötig
    f = creds.normalize_fields("gwdg", dict(f, username="max.muster"), ["mail"])
    assert f["ews_url"] == creds.GWDG_EWS  # auch das Postfach läuft über EWS
    assert creds.normalize_fields("webdav", {"url": "x"}) == {"url": "x"}
    # gwdg steht unten in der Liste der Typen, ews direkt davor
    assert list(creds.TYPES)[-2:] == ["ews", "gwdg"]


def test_gwdg_form_shows_only_what_the_person_fills_in():
    """Die Adressen setzt LLMitMir – im Formular stehen nur E-Mail-Adresse und Passwort."""
    t = creds.TYPES["gwdg"]
    auto = {k for ks in t["service_fields"].values() for k in ks}
    assert auto == {"ews_url"}  # eine Adresse für Postfach, Kalender und Kontakte
    assert set(t["hidden"]) == auto  # nicht als Feld anzeigen
    assert set(t["readonly"]) == auto  # und nicht von Hand ändern
    assert t["fields"] == ["username", "login", "password"]
    # DavMail-Adressen und IMAP/SMTP früherer Versionen verschwinden beim Speichern
    assert set(t["obsolete"]) == {"url", "contacts_url", "imap_host", "smtp_host"}
    old = {"username": "a@gwdg.de", "password": "pw", "url": "https://davmail.gwdg.de:1080/users/a@gwdg.de/calendar/",
           "contacts_url": "https://davmail.gwdg.de:1080/users/a@gwdg.de/contacts/"}
    f = creds.normalize_fields("gwdg", old, ["calendar"])
    assert f == {"username": "a@gwdg.de", "login": "a", "password": "pw", "ews_url": creds.GWDG_EWS}
    # der eigene Exchange-Typ hat keine automatischen Felder
    assert not creds.TYPES["ews"].get("hidden") and not creds.TYPES["ews"].get("obsolete")


def test_gwdg_services_and_legacy():
    new = {"type": "gwdg", "fields": {"username": "a@gwdg.de", "password": "pw"}}
    assert creds.services(new) == ["calendar"]  # Standard wie in calmerge: der Kalender
    assert creds.services(dict(new, services=["contacts", "mail"])) == ["mail", "contacts"]
    # ältere WebDAV-Zugänge mit DavMail-URL: GWDG-Kalender, E-Mail-Adresse aus der URL
    legacy = {"type": "webdav", "fields": {"url": "https://davmail.gwdg.de:1080/users/Max@gwdg.de/calendar", "password": "pw"}}
    assert creds.is_gwdg(legacy) and creds.services(legacy) == ["calendar"]
    assert creds.gwdg_account(legacy) == ("max@gwdg.de", "https://davmail.gwdg.de:1080/users/max@gwdg.de/")
    assert not creds.is_gwdg({"type": "webdav", "fields": {"url": "https://cloud.example.org"}})
    d = creds.describe_for_model({"k": dict(new, id="k", name="Uni", services=["mail", "calendar"])})[0]
    assert d["dienste"] == {"E-Mail-Postfach": "nur lesen", "Kalender": "nur lesen"} and "pw" not in str(d)


def test_gwdg_secrets_scrubbed():
    import base64
    store = {"k": {"id": "k", "name": "Uni", "type": "gwdg", "fields": {"username": "a@gwdg.de", "password": "geheim-42"}}}
    sec = creds.secret_values(store)
    pair = base64.b64encode(b"a@gwdg.de:geheim-42").decode()
    assert creds.scrub(f"Basic {pair} geheim-42", sec) == "Basic ••• •••"


def test_gwdg_dav_paths_and_range():
    D = _pkg("tools.dav")
    # älterer Zugang mit DavMail-Adresse: bleibt bei DavMail
    cal = {"name": "Uni", "type": "webdav",
           "fields": {"url": "https://davmail.gwdg.de:1080/users/a@gwdg.de/calendar/", "password": "pw"}}
    assert D.dav_root(cal) == "https://davmail.gwdg.de:1080/users/a@gwdg.de"
    # der neue GWDG-Zugang läuft über EWS – dav_request erklärt das, statt ins Leere zu greifen
    with pytest.raises(ValueError, match="Exchange Web Services"):
        D.dav_root({"name": "Uni", "type": "gwdg", "services": ["calendar"],
                    "fields": {"username": "a@gwdg.de", "password": "pw"}})
    assert D._auth(cal).login == "a@gwdg.de"
    with pytest.raises(ValueError):
        D.files_base(cal)  # keine Dateiablage
    root = D.dav_root(cal)
    assert D.gwdg_allowed(cal, root + "/calendar/") == ""
    assert "nicht für Kontakte freigegeben" in D.gwdg_allowed(cal, root + "/contacts/")
    assert D.gwdg_allowed(cal, root + "/inbox/").startswith("Fehler")
    assert D.gwdg_allowed(cal, root + "/calendar/../inbox/").startswith("Fehler")
    assert D.gwdg_allowed(cal, root + "/calendar/%2E%2E/inbox/").startswith("Fehler")
    assert D.gwdg_allowed(cal, "https://davmail.gwdg.de:1080/users/b@gwdg.de/calendar/").startswith("Fehler")
    evs = {e["uid"]: e for e in D._ics_events(ICS)}
    keep = [u for u, e in evs.items() if D.in_range(e, "2026-11-12", "2026-11-26")]
    assert keep == ["1", "3", "5"]  # Termin im Zeitraum, laufende Serie, mehrtägig über den Anfang hinweg
    assert not D.in_range(evs["5"], "2026-11-14", "2026-11-20")  # DTEND bei ganztägig ist exklusiv


def test_gwdg_caldav_events_uses_get_like_calmerge():
    import asyncio

    D = _pkg("tools.dav")
    calls = []

    class Resp:
        status = 200
        headers = {}

        def __init__(self):
            async def chunks(_n):
                yield ICS.encode()
            self.content = type("C", (), {"iter_chunked": staticmethod(chunks)})()

        async def read(self):  # EWS: leere, aber gültige Antwort ohne Termine
            return (b'<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
                    b'xmlns:m="http://schemas.microsoft.com/exchange/services/2006/messages"><s:Body>'
                    b'<m:FindItemResponse><m:ResponseMessages><m:FindItemResponseMessage ResponseClass="Success">'
                    b'<m:ResponseCode>NoError</m:ResponseCode><m:RootFolder TotalItemsInView="0">'
                    b'<m:Items/></m:RootFolder></m:FindItemResponseMessage></m:ResponseMessages>'
                    b'</m:FindItemResponse></s:Body></s:Envelope>')

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

    class Session:
        def get(self, url, **kw):
            calls.append(("GET", url, kw["auth"].login))
            return Resp()

        def request(self, method, url, **kw):
            calls.append((method, url))
            return Resp()

        def post(self, url, **kw):  # EWS: SOAP per POST, hier eine leere, gültige Antwort
            calls.append(("POST", url, kw["data"].decode()))
            return Resp()

    cred = {"id": "k", "name": "Uni", "type": "webdav",
            "fields": {"url": "https://davmail.gwdg.de:1080/users/a@gwdg.de/calendar/", "password": "pw"}}
    ctx = type("Ctx", (), {"creds": {"k": cred}, "allowed_creds": None, "session": Session()})()
    out = asyncio.run(D.caldav_events(ctx, {"zugang": "Uni", "von": "2026-11-12", "bis": "2026-11-26"}))
    assert calls == [("GET", "https://davmail.gwdg.de:1080/users/a@gwdg.de/calendar/", "a@gwdg.de")]
    assert [e["summary"] for e in out["termine"]] == ["Jour fixe", "Urlaub", "Teamrunde"]
    # der neue GWDG-Zugang geht denselben Weg über EWS (caldav_events bleibt für bestehende Skills gültig)
    ews_cred = {"id": "e", "name": "GWDG", "type": "gwdg", "services": ["calendar"],
                "fields": {"username": "a@gwdg.de", "password": "pw"}}
    ctx2 = type("Ctx", (), {"creds": {"e": ews_cred}, "allowed_creds": None, "session": Session()})()
    out = asyncio.run(D.caldav_events(ctx2, {"zugang": "GWDG", "von": "2026-11-12", "bis": "2026-11-26"}))
    assert calls[-1][0] == "POST" and "FindItem" in calls[-1][2]
    assert out["anzahl"] == 0  # die Fake-Antwort enthält keine Termine
    # ohne angehakten Kalender lehnt das Werkzeug ab, ohne den Server zu fragen
    ews_cred["services"] = ["mail"]
    calls.clear()
    assert "nicht für Kalender freigegeben" in asyncio.run(D.caldav_events(ctx2, {"zugang": "GWDG"}))
    assert calls == []


def test_gwdg_check_each_service(monkeypatch):
    import asyncio

    K = _pkg("credcheck")
    seen = []

    async def fake_http(session, method, url, **kw):
        seen.append((method, url, kw["headers"]["Depth"]))
        return 207

    async def fake_imap(cred):
        seen.append(("IMAP", cred["fields"]["imap_host"]))
        return K._result(False, "Anmeldung abgelehnt: NO LOGIN failed")

    async def fake_ews(session, cred, folder="calendar"):
        seen.append(("EWS", folder))
        return K._result(True, "EWS antwortet", 200)

    # ueber monkeypatch, damit die echten Funktionen danach wieder gelten
    monkeypatch.setattr(K, "_http", fake_http)
    monkeypatch.setattr(K, "_check_imap", fake_imap)
    monkeypatch.setattr(K, "_check_ews", fake_ews)
    cred = {"type": "gwdg", "services": ["mail", "calendar", "contacts"],
            "fields": {"username": "a@gwdg.de", "password": "pw"}}
    r = asyncio.run(K.check_credential(None, cred))
    # Postfach, Kalender und Kontakte über dieselbe Schnittstelle – kein IMAP, kein DavMail
    assert seen == [("EWS", "inbox"), ("EWS", "calendar"), ("EWS", "contacts")]
    assert r["ok"] and "E-Mail-Postfach: ok" in r["message"] and "Kalender: ok" in r["message"]
    assert K._missing({"type": "gwdg", "fields": {"username": "a@gwdg.de"}}) == "password"
    # älterer Zugang mit DavMail-Adresse: weiterhin PROPFIND auf die DavMail-Ordner
    seen.clear()
    legacy = {"type": "gwdg", "services": ["calendar", "contacts"],
              "fields": {"username": "a@gwdg.de", "password": "pw",
                         "url": "https://davmail.gwdg.de:1080/users/a@gwdg.de/calendar/"}}
    r = asyncio.run(K.check_credential(None, legacy))
    base = "https://davmail.gwdg.de:1080/users/a@gwdg.de/"
    assert seen == [("PROPFIND", base + "calendar/", "0"), ("PROPFIND", base + "contacts/", "0")] and r["ok"]
    # der neue Typ ews: Pflichtfelder und Prüfung über EWS
    assert K._missing({"type": "ews", "fields": {"url": "https://x/EWS/Exchange.asmx", "username": "u"}}) == "password"
    seen.clear()
    r = asyncio.run(K.check_credential(None, {"type": "ews", "services": ["calendar"],
                                              "fields": {"url": "https://x/EWS/Exchange.asmx", "username": "u",
                                                         "password": "p"}}))
    assert seen == [("EWS", "calendar")] and r["ok"]


class FakeIMAP:
    """Nimmt IMAP-Befehle entgegen wie imaplib und merkt sich, was geschickt wurde."""

    def __init__(self, caps=("IMAP4REV1", "UIDPLUS")):
        self.calls, self.capabilities, self.literal = [], caps, None
        self.msg = (b"From: Anna <anna@example.org>\r\nTo: a@gwdg.de\r\nSubject: =?utf-8?q?Gr=C3=BC=C3=9Fe?=\r\n"
                    b"Date: Thu, 12 Nov 2026 09:00:00 +0100\r\nMessage-ID: <m1@example.org>\r\n\r\nHallo!\r\n")

    def login(self, u, p):
        self.calls.append(("LOGIN", u))
        return "OK", [b"ok"]

    def logout(self):
        self.calls.append(("LOGOUT",))

    def select(self, mb, readonly=False):
        self.calls.append(("EXAMINE" if readonly else "SELECT", mb))
        return "OK", [b"3"]

    def list(self, *args):
        self.calls.append(("LIST", *args))
        return "OK", [b'(\\HasNoChildren) "/" INBOX', b'(\\HasNoChildren \\Sent) "/" "Gesendete Elemente"',
                      b'(\\HasNoChildren \\Trash) "/" "Gel&APY-schte Elemente"']

    def uid(self, cmd, *args):
        self.calls.append(("UID", cmd, *args) + ((("LITERAL", self.literal),) if self.literal else ()))
        self.literal = None
        if cmd == "SEARCH":
            return "OK", [b"7 9"]
        if cmd == "FETCH":
            return "OK", [(f"1 (UID {args[0].split(',')[0]} FLAGS (\\Seen) RFC822.SIZE 120 BODY[] {{{len(self.msg)}}}".encode(), self.msg), b")"]
        return "OK", [b"done"]

    def append(self, mb, flags, when, raw):
        self.calls.append(("APPEND", mb))
        return "OK", [b"ok"]


class NestedIMAP(FakeIMAP):
    """Postfach mit zwei Ordnern namens „MPG“ – einer oben, einer unter „Microsoft 365“."""

    def list(self, *args):
        self.calls.append(("LIST", *args))
        return "OK", [*FakeIMAP.list(self)[1],
                      b'(\\HasChildren) "/" "Microsoft 365"',
                      b'(\\HasNoChildren) "/" "Microsoft 365/MPG"', b'(\\HasNoChildren) "/" MPG']


def test_mailbox_names_and_search():
    MB = load("mailbox")
    assert MB.mutf7_encode("Gelöschte Elemente") == "Gel&APY-schte Elemente"
    assert MB.mutf7_decode("Gel&APY-schte Elemente") == "Gelöschte Elemente"
    assert MB.mutf7_decode(MB.mutf7_encode("A&B – Ü")) == "A&B – Ü"
    folders = MB.parse_list(FakeIMAP().list()[1])
    assert [f["name"] for f in folders] == ["INBOX", "Gesendete Elemente", "Gelöschte Elemente"]
    assert MB.find_special(folders, "\\Trash", MB.TRASH_NAMES) == "Gelöschte Elemente"
    assert MB.search_criteria() == (["ALL"], None)
    crit, lit = MB.search_criteria(suche="Rechnung", von="2026-11-01", ungelesen=True)
    assert crit == ["UNSEEN", "SINCE", "01-Nov-2026", "TEXT", '"Rechnung"'] and lit is None
    crit, lit = MB.search_criteria(suche="Grüße", absender="anna")
    assert crit == ["CHARSET", "UTF-8", "FROM", '"anna"', "TEXT"] and lit == "Grüße".encode()
    with pytest.raises(ValueError):
        MB.search_criteria(suche="Grüße", absender="Jürgen")


def test_folder_tree_and_resolution():
    """Verschachtelte Ordner: voller Pfad, Trennzeichen, Auflösung – und Mehrdeutigkeit als Fehler."""
    MB = load("mailbox")
    folders = MB.parse_list(NestedIMAP().list('""', "*")[1])
    assert [f["name"] for f in folders] == ["INBOX", "Gesendete Elemente", "Gelöschte Elemente", "Microsoft 365",
                                            "Microsoft 365/MPG", "MPG"]
    assert MB.delimiter_of(folders) == "/"
    assert folders[4]["tiefe"] == 1 and folders[5]["tiefe"] == 0
    # voller Pfad, Schreibweise mit anderen Trennzeichen, eindeutiges letztes Segment
    assert MB.resolve_folder("Microsoft 365/MPG", folders)["name"] == "Microsoft 365/MPG"
    assert MB.resolve_folder("Microsoft 365 > MPG", folders)["name"] == "Microsoft 365/MPG"
    assert MB.resolve_folder("microsoft 365/mpg", folders)["name"] == "Microsoft 365/MPG"
    assert MB.resolve_folder("Gesendete Elemente", folders)["name"] == "Gesendete Elemente"
    assert MB.resolve_folder("Microsoft 365", folders)["name"] == "Microsoft 365"
    # „MPG“ gibt es zweimal – das darf nicht stillschweigend aufgelöst werden
    with pytest.raises(MB.FolderNotFound) as e:
        MB.resolve_folder("MPG", folders)
    assert "mehrdeutig" in str(e.value) and "Microsoft 365/MPG" in str(e.value)
    # unbekannt: Kandidaten statt nur „nicht gefunden“
    with pytest.raises(MB.FolderNotFound) as e:
        MB.resolve_folder("Gesendete Element", folders)
    assert "nicht gefunden" in str(e.value) and "vollen Pfad" in str(e.value)
    # Baumansicht und Tiefenbegrenzung
    out = MB.folder_out(folders, baum=True)
    assert out["baum"][4] == "  MPG" and out["ordner"][4]["tiefe"] == 1
    assert [f["name"] for f in MB.folder_out(folders, tiefe=0)["ordner"]] == [
        "INBOX", "Gesendete Elemente", "Gelöschte Elemente", "Microsoft 365", "MPG"]


def test_mailbox_message_parsing():
    MB = load("mailbox")
    msg = MB.build_message("a@gwdg.de", "b@example.org", "Bericht", "Hallo", reply_to={"message_id": "<m1@x>"},
                           files=[("bericht.pdf", b"%PDF-1.4")])
    raw = bytes(msg)
    out = MB.parse_message(raw)
    assert out["betreff"] == "Bericht" and out["text"].strip() == "Hallo"
    assert out["anhaenge"] == [{"name": "bericht.pdf", "typ": "application/pdf", "groesse": 8}]
    assert msg["In-Reply-To"] == "<m1@x>"
    html_only = b"Subject: x\r\nContent-Type: text/html; charset=utf-8\r\n\r\n<p>Hallo&nbsp;<b>Welt</b></p><script>x()</script>"
    assert MB.parse_message(html_only)["text"] == "Hallo Welt"
    assert MB.header_summary(FakeIMAP().msg)["betreff"] == "Grüße"



SIGNED_WITH_PDF = (
    b'From: a@gwdg.de\r\nSubject: signiert\r\nMIME-Version: 1.0\r\n'
    b'Content-Type: multipart/signed; protocol="application/pkcs7-signature"; micalg=sha-256; boundary="S"\r\n\r\n'
    b'--S\r\nContent-Type: multipart/mixed; boundary="M"\r\n\r\n'
    b'--M\r\nContent-Type: text/plain; charset=utf-8\r\n\r\nHallo\r\n'
    b'--M\r\nContent-Type: application/pdf; name="a.pdf"\r\nContent-Disposition: attachment; filename="a.pdf"\r\n'
    b'Content-Transfer-Encoding: base64\r\n\r\nJVBERi0xLjQgdGVzdA==\r\n--M--\r\n\r\n'
    b'--S\r\nContent-Type: application/pkcs7-signature; name="smime.p7s"\r\n'
    b'Content-Disposition: attachment; filename="smime.p7s"\r\nContent-Transfer-Encoding: base64\r\n\r\nAAAA\r\n--S--\r\n')


def test_mail_attachments_in_containers_are_not_empty():
    """Signierte Mails, verschachtelte Teile und angehängte Nachrichten: kein Anhang mit 0 Byte, keiner verschwindet.

    Vorher lieferte eine S/MIME-signierte Mail einen namenlosen Anhang „anhang-1“ mit 0 Byte (den Container) und die
    eigentliche PDF fehlte; eine als Anlage weitergeleitete Nachricht (message/rfc822) kam ebenfalls mit 0 Byte.
    """
    import email
    from email.policy import default as POLICY

    MB = _pkg("mailbox")
    att = MB.attachments(email.message_from_bytes(SIGNED_WITH_PDF, policy=POLICY))
    assert [(a["name"], a["type"], a["data"]) for a in att] == [("a.pdf", "application/pdf", b"%PDF-1.4 test")]
    out = MB.parse_message(SIGNED_WITH_PDF)
    assert out["text"].strip() == "Hallo" and out["anhaenge"] == [{"name": "a.pdf", "typ": "application/pdf", "groesse": 13}]

    forwarded = (b'From: a@gwdg.de\r\nSubject: Fwd\r\nMIME-Version: 1.0\r\nContent-Type: multipart/mixed; boundary="B"\r\n\r\n'
                 b'--B\r\nContent-Type: text/plain\r\n\r\nsiehe Anlage\r\n'
                 b'--B\r\nContent-Type: message/rfc822\r\nContent-Disposition: attachment\r\n\r\n'
                 b'From: c@example.org\r\nSubject: Rechnung November\r\n\r\nInnen\r\n'
                 b'--B\r\nContent-Type: message/rfc822; name="alt.eml"\r\nContent-Disposition: attachment; filename="alt.eml"\r\n\r\n'
                 b'Subject: alt\r\n\r\nalt\r\n--B--\r\n')
    att = MB.attachments(email.message_from_bytes(forwarded, policy=POLICY))
    assert [a["name"] for a in att] == ["Rechnung November.eml", "alt.eml"]
    assert all(a["data"] for a in att)
    inner = email.message_from_bytes(att[0]["data"], policy=POLICY)
    assert inner["Subject"] == "Rechnung November" and inner.get_content().strip() == "Innen"


def test_ews_send_uses_crlf_mime_with_full_attachments():
    """Exchange liest MIME nur mit CRLF richtig – mit Pythons nackten LF kamen gesendete Anhänge mit 0 Byte an."""
    import asyncio
    import base64
    import email
    import re
    import types
    from email.policy import default as POLICY

    MB = _pkg("mailbox")
    EW = _pkg("tools.mail_ews")
    pdf = bytes(range(256)) * 40
    bodies = []

    async def fake_call(ctx, cred, body):
        bodies.append(body)
        return {"ok": True, "raw": ""}

    original = EW.call
    EW.call = fake_call
    try:
        cred = {"type": "gwdg", "fields": {"username": "a", "password": "pw", "from": "a@gwdg.de"}}
        out = asyncio.run(EW.send_message(types.SimpleNamespace(), cred, {"an": "b@example.org", "betreff": "Bericht",
                                                                          "text": "Hallo\nzweite Zeile"},
                                          [("bericht.pdf", pdf)], None))
    finally:
        EW.call = original
    assert out["ok"] is True and len(bodies) == 1
    mime = base64.b64decode(re.search(r"<t:MimeContent[^>]*>([^<]+)</t:MimeContent>", bodies[0]).group(1))
    assert b"\r\n" in mime and not re.search(rb"(?<!\r)\n", mime), "nackte LF in der MIME-Datei"
    back = email.message_from_bytes(mime, policy=POLICY)
    assert [(a["name"], a["data"]) for a in MB.attachments(back)] == [("bericht.pdf", pdf)]
    assert MB.mime_bytes(back) == mime  # stabil: noch einmal geschrieben bleibt es dieselbe Datei

def test_mailbox_read_only_never_changes_anything():
    MB = load("mailbox")
    imap = FakeIMAP()
    box = MB.Mailbox("email.gwdg.de:993", "a@gwdg.de", "pw", writable=False, connect=lambda h, p: imap)
    total, rows = box.search("Gelöschte Elemente", *MB.search_criteria(suche="Grüße"), 20)
    assert total == 2 and rows[0]["betreff"] == "Grüße" and rows[0]["gelesen"]
    assert box.fetch("INBOX", "9").startswith(b"From:")
    for call in (lambda: box.store("INBOX", ["9"], "+FLAGS", "\\Seen"), lambda: box.move("INBOX", ["9"], "Archiv"),
                 lambda: box.append("INBOX", b"x"), lambda: box.open("INBOX", write=True)):
        with pytest.raises(MB.ReadOnly):
            call()
    cmds = [c for c in imap.calls if c[0] in ("EXAMINE", "SELECT", "UID", "APPEND")]
    assert {c[0] for c in cmds} == {"EXAMINE", "UID"}  # nur EXAMINE, nie SELECT oder APPEND
    assert cmds[0] == ("EXAMINE", '"Gel&APY-schte Elemente"')
    assert all(c[1] in ("SEARCH", "FETCH") for c in cmds if c[0] == "UID")
    assert all("PEEK" in c[3] for c in cmds if c[:2] == ("UID", "FETCH"))
    assert ("LITERAL", "Grüße".encode()) in cmds[1]
    # mit Schreibrecht: SELECT, und ohne MOVE wird kopiert, markiert und per UID EXPUNGE entfernt
    imap = FakeIMAP()
    box = MB.Mailbox("email.gwdg.de", "a@gwdg.de", "pw", writable=True, connect=lambda h, p: imap)
    assert box.move("INBOX", ["9"], "Archiv") == "verschoben"
    assert [c[:2] for c in imap.calls[1:]] == [("SELECT", '"INBOX"'), ("UID", "COPY"), ("UID", "STORE"), ("UID", "EXPUNGE")]


def _mail_ctx(access):
    import types

    # älterer GWDG-Zugang mit DavMail-Adresse: läuft weiter über IMAP/SMTP (neue Zugänge nutzen EWS)
    cred = {"id": "k", "name": "Uni", "type": "gwdg", "services": ["mail", "calendar"], "access": access,
            "fields": {"username": "a@gwdg.de", "password": "pw", "imap_host": "email.gwdg.de:993",
                       "smtp_host": "email.gwdg.de:587",
                       "url": "https://davmail.gwdg.de:1080/users/a@gwdg.de/calendar/"}}
    saved = {}

    async def write_file(scope, owner, name, data):
        saved[name] = data
        return {"name": name}

    async def emit():
        return None

    store = types.SimpleNamespace(async_write_file=write_file)
    return types.SimpleNamespace(creds={"k": cred}, allowed_creds=None, store=store, chat_id="c", files_id="c", emit_files=emit), saved


def test_mail_tools_follow_access():
    import asyncio

    M = _pkg("tools.mail")
    imaps, smtps = [], []

    def imap(h, p):
        imaps.append(FakeIMAP())
        return imaps[-1]

    class FakeSMTP:
        def __init__(self):
            self.sent = []

        def login(self, u, p):
            pass

        def send_message(self, msg):
            self.sent.append(msg)
            return {}

        def quit(self):
            pass

    def smtp(h, p):
        smtps.append(FakeSMTP())
        return smtps[-1]

    M._CONNECT.update(imap=imap, smtp=smtp)
    try:
        ctx, _ = _mail_ctx({"mail": "read", "calendar": "read"})
        reg = _pkg("tools").REGISTRY
        run = lambda name, a: asyncio.run(reg[name].handler(ctx, a))  # noqa: E731
        out = run("mail_list", {"zugang": "Uni"})
        assert out["treffer"] == 2 and out["recht"] == "nur lesen"
        assert run("mail_read", {"zugang": "Uni", "uid": "9"})["betreff"] == "Grüße"
        n = len(imaps)
        assert "nur lesen" in run("mail_send", {"zugang": "Uni", "an": "x@y.de", "betreff": "b", "text": "t"})
        assert "nur lesen" in run("mail_change", {"zugang": "Uni", "uids": ["9"], "aktion": "loeschen"})
        assert len(imaps) == n and smtps == []  # gar nicht erst verbunden
        assert all(c[0] != "SELECT" for i in imaps for c in i.calls)
        # Postfach nicht angehakt
        ctx.creds["k"]["services"] = ["calendar"]
        assert "nicht für das E-Mail-Postfach freigegeben" in run("mail_list", {"zugang": "Uni"})
        # lesen und schreiben: senden (mit Kopie in Gesendet) und löschen = in den Papierkorb
        ctx.creds["k"].update(services=["mail"], access={"mail": "write"})
        out = run("mail_send", {"zugang": "Uni", "an": "x@y.de", "betreff": "b", "text": "t"})
        assert out["ok"] and smtps[-1].sent[0]["From"] == "a@gwdg.de" and "Gesendete Elemente" in out["kopie"]
        out = run("mail_change", {"zugang": "Uni", "uids": ["9"], "aktion": "loeschen"})
        assert "Gelöschte Elemente" in out["aktion"]
        assert ("UID", "COPY", "9", '"Gel&APY-schte Elemente"') in imaps[-1].calls
    finally:
        M._CONNECT.clear()


def test_gwdg_access_and_secrets():
    cred = {"id": "k", "name": "Uni", "type": "gwdg", "services": ["mail", "calendar", "contacts"],
            "access": {"calendar": "write"}, "fields": {"username": "a@gwdg.de", "password": "geheim-42"}}
    assert [creds.access(cred, s) for s in ("mail", "calendar", "contacts")] == ["read", "write", "read"]
    assert creds.access(dict(cred, services=["mail"]), "calendar") == ""
    assert creds.access({"type": "imap", "fields": {}}, "mail") == "write"  # gewöhnlicher IMAP-Zugang wie bisher
    legacy = {"type": "webdav", "fields": {"url": "https://davmail.gwdg.de:1080/users/a@gwdg.de/calendar/"}}
    assert creds.access(legacy, "calendar") == "read"
    store = {"k": cred}
    # das Passwort gibt es über keinen Platzhalter – sonst ließe sich „nur lesen“ in Werkbank oder HTTP umgehen
    with pytest.raises(PermissionError):
        creds.resolve_placeholders("curl -u a:{{cred:Uni:password}} https://davmail.gwdg.de:1080/", store)
    assert creds.resolve_placeholders("{{cred:Uni:username}}", store) == "a@gwdg.de"


def test_gwdg_dav_write_needs_write_access():
    import asyncio
    import types

    D = _pkg("tools.dav")
    sent = []

    class Resp:
        status, headers = 201, {}
        content = types.SimpleNamespace(iter_chunked=lambda n: _agen())

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

    async def _agen():
        yield b""

    class Session:
        def request(self, method, url, **kw):
            sent.append((method, url))
            return Resp()

    cred = {"id": "k", "name": "Uni", "type": "gwdg", "services": ["calendar", "contacts"],
            "access": {"calendar": "read", "contacts": "write"},
            "fields": {"username": "a@gwdg.de", "password": "pw",
                       "url": "https://davmail.gwdg.de:1080/users/a@gwdg.de/calendar/"}}
    ctx = types.SimpleNamespace(creds={"k": cred}, allowed_creds=None, session=Session())
    run = lambda a: asyncio.run(D.dav_request(ctx, a))  # noqa: E731
    assert run({"zugang": "Uni", "methode": "REPORT", "pfad": "calendar/"})["status"] == 201
    for m in ("PUT", "DELETE", "PROPPATCH", "MOVE", "POST"):
        assert "nur lesen" in run({"zugang": "Uni", "methode": m, "pfad": "calendar/x.ics"}), m
    assert run({"zugang": "Uni", "methode": "PUT", "pfad": "contacts/x.vcf", "inhalt": "BEGIN:VCARD"})["status"] == 201
    # MOVE aus den Kontakten (schreibbar) in den Kalender (nur lesen): das Ziel zählt mit
    assert "nur lesen" in run({"zugang": "Uni", "methode": "MOVE", "pfad": "contacts/x.vcf",
                                "header": {"Destination": "/users/a@gwdg.de/calendar/x.vcf"}})
    assert "nur lesen" in run({"zugang": "Uni", "methode": "COPY", "pfad": "contacts/x.vcf",
                                "header": {"Destination": "calendar/x.vcf"}})
    assert [m for m, _ in sent] == ["REPORT", "PUT"]


def test_gwdg_no_free_http_request():
    import asyncio
    import types

    H = _pkg("tools.http")
    cred = {"id": "k", "name": "Uni", "type": "gwdg", "services": ["calendar"], "access": {"calendar": "write"},
            "fields": {"username": "a@gwdg.de", "password": "pw"}}
    ctx = types.SimpleNamespace(creds={"k": cred}, allowed_creds=None, session=None, external=False)
    import importlib
    W = importlib.import_module("lmpkg.tools.web")
    W.blocked_url = lambda ctx, url: None
    out = asyncio.run(H.http_request(ctx, {"methode": "DELETE", "url": "https://davmail.gwdg.de:1080/users/a@gwdg.de/calendar/x.ics",
                                           "zugang": "Uni"}))
    assert out.startswith("Fehler: Das Passwort eines Exchange-Zugangs")


def test_imap_check_names_the_stage(monkeypatch):
    """Die Pruefung sagt, WO es haengt: DNS, Port oder Anmeldung – nicht nur „TimeoutError“."""
    import asyncio
    import socket

    K = _pkg("credcheck")
    cred = {"type": "imap", "fields": {"imap_host": "email.gwdg.de:993", "username": "a@gwdg.de", "password": "pw"}}

    # DNS scheitert
    async def kein_dns(host, port):
        raise socket.gaierror(-2, "Name or service not known")

    monkeypatch.setattr(K, "_dns", kein_dns)
    r = asyncio.run(K._check_imap(cred))
    assert not r["ok"] and "DNS" in r["message"] and "nicht aufloesen" in r["message"]

    # DNS geht, Port antwortet nicht
    async def dns_ok(host, port):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", port))]

    async def kein_tcp(*a, **kw):
        raise asyncio.TimeoutError

    monkeypatch.setattr(K, "_dns", dns_ok)
    monkeypatch.setattr(K.asyncio, "open_connection", kein_tcp)
    r = asyncio.run(K._check_imap(cred))
    assert not r["ok"] and "Port 993 antwortet nicht" in r["message"] and "Firewall" in r["message"]


def test_imap_falls_back_to_starttls(monkeypatch):
    """Ist 993 gesperrt, wird 143 mit STARTTLS versucht – und die Meldung nennt den Weg."""
    import asyncio
    import socket

    K = _pkg("credcheck")
    cred = {"type": "imap", "fields": {"imap_host": "email.gwdg.de:993", "username": "a@gwdg.de", "password": "pw"}}
    gesehen = []

    async def dns_ok(host, port):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", port))]

    class Leser:
        def __init__(self):
            self.zeilen = [b"* OK Exchange IMAP4 ready\r\n", b"s1 OK Begin TLS\r\n", b"a1 OK LOGIN completed\r\n"]

        async def readline(self):
            return self.zeilen.pop(0)

    class Schreiber:
        def write(self, data):
            gesehen.append(data)

        async def drain(self):
            pass

        async def start_tls(self, ctx, server_hostname=None):
            gesehen.append(b"<tls>")

        def close(self):
            pass

        async def wait_closed(self):
            pass

    async def verbinden(host, port, ssl=None, server_hostname=None):
        gesehen.append((port, bool(ssl)))
        if ssl:  # 993 ist gesperrt
            raise asyncio.TimeoutError
        return Leser(), Schreiber()

    monkeypatch.setattr(K, "_dns", dns_ok)
    monkeypatch.setattr(K.asyncio, "open_connection", verbinden)
    r = asyncio.run(K._check_imap(cred))
    assert r["ok"], r["message"]
    assert "STARTTLS auf Port 143" in r["message"]
    assert (993, True) in gesehen and (143, False) in gesehen and b"<tls>" in gesehen


# ---------------------------------------------------------------- Benachrichtigungen auf der Startseite
def test_inbox_mode_and_device():
    assert inbox.clean_mode(None) == "auto"
    assert inbox.clean_mode("quatsch") == "auto"
    # automatisch: nur ohne Push-Gerät
    assert inbox.enabled({}, has_device=False) is True
    assert inbox.enabled({}, has_device=True) is False
    assert inbox.enabled({"inbox_mode": "on"}, has_device=True) is True
    assert inbox.enabled({"inbox_mode": "off"}, has_device=False) is False


def test_inbox_minutes():
    assert inbox.clean_minutes(None) == inbox.DEFAULT_MINUTES
    assert inbox.clean_minutes(0) == 0
    assert inbox.minutes({}) == inbox.DEFAULT_MINUTES
    assert inbox.minutes({"inbox_minutes": 0}) == 0
    assert inbox.minutes({"inbox_minutes": "kaputt"}) == inbox.DEFAULT_MINUTES
    with pytest.raises(ValueError):
        inbox.clean_minutes(-1)
    with pytest.raises(ValueError):
        inbox.clean_minutes(inbox.MAX_MINUTES + 1)


def test_inbox_add_replaces_same_text_and_keeps_order():
    items = inbox.add([], {"id": "a", "chat_id": "c1", "text": "3 neue Mails"}, 100.0)
    items = inbox.add(items, {"id": "b", "chat_id": "c2", "text": "Fertig"}, 101.0)
    assert [e["id"] for e in items] == ["b", "a"]
    # derselbe Chat mit demselben Text ersetzt die alte Karte, statt sie zu verdoppeln
    items = inbox.add(items, {"id": "c", "chat_id": "c1", "text": "3 neue Mails"}, 102.0)
    assert [e["id"] for e in items] == ["c", "b"]
    assert len(inbox.add(items, {"id": "d", "chat_id": "c3", "text": "x"}, 103.0, keep=2)) == 2


def test_inbox_prune_and_mute():
    now = 1_000_000.0
    items = [{"id": "alt", "chat_id": "c1", "at": now - 3600}, {"id": "neu", "chat_id": "c2", "at": now - 60}]
    assert [e["id"] for e in inbox.prune(items, now, 30)] == ["neu"]          # 30 Minuten Anzeigedauer
    assert [e["id"] for e in inbox.prune(items, now, 0)] == ["alt", "neu"]    # 0 = bleibt stehen
    assert [e["id"] for e in inbox.prune(items, now, 0, max_age_days=0)] == []  # Höchstfrist greift trotzdem
    assert inbox.muted({}) == []
    assert inbox.mute(["c1"], "c2") == ["c1", "c2"]
    assert inbox.mute(["c1", "c2"], "c1", False) == ["c2"]
    assert inbox.drop_chat(items, "c1") == [items[1]]


# ---------------------------------------------------------------- WebSocket-Schemata
def test_ws_schemas_do_not_use_protocol_fields():
    """Kein Befehl darf ein Feld „id“ oder „type“ im Schema führen.

    Home Assistant validiert die ganze Nachricht gegen das Schema – und setzt vorher „id“ auf die Befehlsnummer
    (int) und „type“ auf den Befehlsnamen. Ein eigenes Feld „id: str“ scheitert deshalb immer, und das Frontend
    sieht nur „expected str for dictionary value @ data['id']“. Genau daran ist das Wegwischen einer
    Benachrichtigung gescheitert (die Karte kam beim nächsten Laden zurück).
    """
    import ast

    src = (BASE / "ws.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    # Der Helfer _t() setzt „type“ bewusst (das ist der Befehlsname) – alles andere ist ein Fehler.
    helper = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "_t")
    inside = {id(n) for n in ast.walk(helper)}
    offenders = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Dict) or id(node) in inside:
            continue
        for key in node.keys:
            # Muster: vol.Optional("id") / vol.Required("type")
            if (isinstance(key, ast.Call) and isinstance(key.func, ast.Attribute)
                    and key.func.attr in ("Optional", "Required") and key.args
                    and isinstance(key.args[0], ast.Constant) and key.args[0].value in ("id", "type")):
                offenders.append((key.args[0].value, node.lineno))
    assert not offenders, f"Protokollfelder im Schema: {offenders}"


# ---------------------------------------------------------------- Exchange (EWS)
ews = load("ews")


def test_ews_window_and_times():
    start, end = ews.window("2026-11-20", "2026-11-27")
    # ein reines Datum ist der lokale Kalendertag: 00:00 Ortszeit = 23:00 UTC des Vortags
    assert start == "2026-11-19T23:00:00Z" and end == "2026-11-26T23:00:00Z"
    # ohne bis: 14 Tage; ohne von: heute
    s2, e2 = ews.window(None, None)
    assert s2.endswith("Z") and e2 > s2
    # Zeit mit Offset wird nach UTC gerechnet, Ortszeit ohne Offset bleibt Ortszeit
    assert ews.iso("2026-11-20T14:00:00+01:00") == "2026-11-20T13:00:00Z"
    assert ews.iso("2026-11-20T14:00:00") == "2026-11-20T13:00:00Z"  # Europe/Berlin im Winter = +01:00
    # verdrehter Zeitraum wird zu einem Tag
    s3, e3 = ews.window("2026-11-27", "2026-11-20")
    assert e3 == "2026-11-27T23:00:00Z"  # ein Tag nach dem lokalen 27.11.


def test_ews_find_calendar_escapes_and_limits():
    body = ews.find_calendar("2026-11-20", "2026-11-21", max_entries=5000)
    assert 'StartDate="2026-11-19T23:00:00Z"' in body and 'EndDate="2026-11-20T23:00:00Z"' in body
    assert f'MaxEntriesReturned="{ews.MAX_ENTRIES}"' in body  # Obergrenze greift
    assert 'DistinguishedFolderId Id="calendar"' in body
    assert "calendar:RequiredAttendees" in body
    assert '<t:DistinguishedFolderId Id="a&quot;b"/>' in ews.find_calendar(None, None, folder='a"b')


def test_ews_create_and_update_appointment():
    body = ews.create_appointment("Termin & Probe", "2026-11-20T14:00:00+0100", "2026-11-20T15:00:00+0100",
                                  body="Text <b>", location="Raum 1", required=["a@example.org"],
                                  optional=["b@example.org"], categories=["GWDG"])
    assert "<t:Subject>Termin &amp; Probe</t:Subject>" in body
    assert "<t:Body BodyType=\"Text\">Text &lt;b&gt;</t:Body>" in body
    assert "<t:Location>Raum 1</t:Location>" in body
    assert "<t:EmailAddress>a@example.org</t:EmailAddress>" in body
    assert "<t:OptionalAttendees>" in body and "<t:String>GWDG</t:String>" in body
    assert 'SendMeetingInvitations="SendToNone"' in body
    upd = ews.update_appointment("AAMk=", "CK1", {"betreff": "Neu", "start": "2026-11-20T16:00:00+0100"})
    assert 'ItemId Id="AAMk=" ChangeKey="CK1"' in upd
    assert '<t:FieldURI FieldURI="item:Subject"/>' in upd and "<t:Subject>Neu</t:Subject>" in upd
    assert upd.count("<t:SetItemField>") == 2
    with pytest.raises(ValueError):
        ews.update_appointment("AAMk=", "", {"unbekannt": "x"})


def test_ews_delete_and_folder():
    body = ews.delete_item("AAMk=", "CK1")
    assert 'DeleteType="MoveToDeletedItems"' in body and 'ItemId Id="AAMk=" ChangeKey="CK1"' in body
    assert 'DistinguishedFolderId Id="contacts"' in ews.get_folder("contacts")


def test_ews_parse_calendar_items():
    xml = """<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"
      xmlns:t="http://schemas.microsoft.com/exchange/services/2006/types"
      xmlns:m="http://schemas.microsoft.com/exchange/services/2006/messages"><s:Body>
      <m:FindItemResponse><m:ResponseMessages><m:FindItemResponseMessage ResponseClass="Success">
      <m:ResponseCode>NoError</m:ResponseCode><m:RootFolder TotalItemsInView="1"><m:Items>
      <t:CalendarItem><t:ItemId Id="AAMk=" ChangeKey="CK1"/><t:Subject>Jour fixe</t:Subject>
      <t:Start>2026-11-20T13:00:00Z</t:Start><t:End>2026-11-20T14:00:00Z</t:End>
      <t:Location>Videokonferenz</t:Location><t:IsAllDayEvent>false</t:IsAllDayEvent>
      <t:Organizer><t:Mailbox><t:Name>Niko</t:Name><t:EmailAddress>erika@gwdg.de</t:EmailAddress></t:Mailbox></t:Organizer>
      <t:RequiredAttendees><t:Attendee><t:Mailbox><t:EmailAddress>a@example.org</t:EmailAddress></t:Mailbox>
      <t:ResponseType>Accept</t:ResponseType></t:Attendee></t:RequiredAttendees>
      <t:Categories><t:String>GWDG</t:String></t:Categories>
      </t:CalendarItem></m:Items></m:RootFolder></m:FindItemResponseMessage></m:ResponseMessages></m:FindItemResponse>
      </s:Body></s:Envelope>"""
    out = ews.parse(xml)
    assert out["ok"] and out["total"] == 1
    ev = out["items"][0]
    assert ev["betreff"] == "Jour fixe" and ev["item_id"] == "AAMk=" and ev["change_key"] == "CK1"
    assert ev["start"] == "2026-11-20T13:00:00Z" and ev["ort"] == "Videokonferenz"
    assert ev["organisator"]["email"] == "erika@gwdg.de"
    assert ev["teilnehmer"][0]["email"] == "a@example.org" and ev["teilnehmer"][0]["art"] == "Accept"
    assert ev["kategorien"] == ["GWDG"]


def test_ews_parse_errors_and_contacts():
    denied = """<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"
      xmlns:m="http://schemas.microsoft.com/exchange/services/2006/messages"><s:Body><m:GetFolderResponse>
      <m:ResponseMessages><m:GetFolderResponseMessage ResponseClass="Error">
      <m:ResponseCode>ErrorAccessDenied</m:ResponseCode><m:MessageText>Access is denied.</m:MessageText>
      </m:GetFolderResponseMessage></m:ResponseMessages></m:GetFolderResponse></s:Body></s:Envelope>"""
    out = ews.parse(denied)
    assert not out["ok"] and out["code"] == "ErrorAccessDenied"
    assert "Access is denied" in ews.describe_error(out)
    fault = ('<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body><s:Fault>'
             '<faultcode>s:Client</faultcode><faultstring>Wrong server version</faultstring></s:Fault></s:Body></s:Envelope>')
    out = ews.parse(fault)
    assert not out["ok"] and out["code"] == "s:Client" and "Wrong server version" in out["message"]
    assert not ews.parse("kein xml")["ok"]
    contact = """<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"
      xmlns:t="http://schemas.microsoft.com/exchange/services/2006/types"
      xmlns:m="http://schemas.microsoft.com/exchange/services/2006/messages"><s:Body><m:FindItemResponse>
      <m:ResponseMessages><m:FindItemResponseMessage ResponseClass="Success"><m:ResponseCode>NoError</m:ResponseCode>
      <m:RootFolder><m:Items><t:Contact><t:ItemId Id="C1" ChangeKey="K"/><t:DisplayName>Doro Kopp</t:DisplayName>
      <t:GivenName>Dorothea</t:GivenName><t:Surname>Kopp</t:Surname><t:CompanyName>Hof Betzendorf</t:CompanyName>
      <t:EmailAddresses><t:Entry Key="EmailAddress1">doro@example.org</t:Entry></t:EmailAddresses>
      </t:Contact></m:Items></m:RootFolder></m:FindItemResponseMessage></m:ResponseMessages></m:FindItemResponse>
      </s:Body></s:Envelope>"""
    c = ews.parse(contact)["items"][0]
    assert c["name"] == "Doro Kopp" and c["firma"] == "Hof Betzendorf"
    assert c["adressen"] == [{"art": "EmailAddress1", "adresse": "doro@example.org"}]


def test_ews_item_ids_and_day():
    xml = ('<m:CreateItemResponse xmlns:m="http://schemas.microsoft.com/exchange/services/2006/messages" '
           'xmlns:t="http://schemas.microsoft.com/exchange/services/2006/types"><m:ResponseMessages>'
           '<m:CreateItemResponseMessage ResponseClass="Success"><m:ResponseCode>NoError</m:ResponseCode>'
           '<m:Items><t:CalendarItem><t:ItemId Id="NEU=" ChangeKey="CK9"/></t:CalendarItem></m:Items>'
           '</m:CreateItemResponseMessage></m:ResponseMessages></m:CreateItemResponse>')
    assert ews.item_ids(xml) == [{"item_id": "NEU=", "change_key": "CK9"}]
    assert ews.day("2026-11-20T13:00:00Z") == "2026-11-20"
    assert ews.day("") == ""


def test_ews_credentials_types():
    """Neuer Typ ews und GWDG über EWS: Endpunkte, Rechte, Dienste."""
    gwdg = {"type": "gwdg", "fields": {"username": "erika@gwdg.de", "password": "x"}, "services": ["calendar", "contacts"]}
    assert creds.is_ews(gwdg)
    assert creds.ews_endpoint(gwdg) == creds.GWDG_EWS
    # angemeldet wird mit der Kennung (gwdg\kennung), nicht mit der Adresse
    assert creds.ews_account(gwdg) == ("erika", "x")
    assert creds.ews_account({"type": "gwdg", "fields": {"username": "erika@gwdg.de", "login": "emuste1",
                                                         "password": "x"}}) == ("emuste1", "x")
    # der Absender bleibt die Adresse
    assert creds.ews_sender({"type": "gwdg", "fields": {"username": "erika@gwdg.de", "login": "emuste1"}}) == "erika@gwdg.de"
    assert creds.access(gwdg, "calendar") == "read" and creds.access(gwdg, "mail") == ""
    gwdg_write = dict(gwdg, access={"calendar": "write"})
    assert creds.access(gwdg_write, "calendar") == "write"
    # alter Zugang mit DavMail-Adresse bleibt bei DavMail
    old = {"type": "gwdg", "fields": {"username": "a@gwdg.de", "url": "https://davmail.gwdg.de:1080/users/a@gwdg.de/calendar/"}}
    assert not creds.is_ews(old)
    # eigener Exchange
    ex = {"type": "ews", "fields": {"url": "https://mail.example.org/EWS/Exchange.asmx", "username": "u", "password": "p"}}
    assert creds.is_ews(ex) and creds.ews_endpoint(ex).endswith("Exchange.asmx")
    assert creds.services(ex) == ["mail", "calendar", "contacts"]
    assert creds.access(ex, "contacts") == "read"
    assert creds.access_text(ex) == {"E-Mail-Postfach": "nur lesen", "Kalender": "nur lesen", "Kontakte": "nur lesen"}
    # Felder: GWDG erzeugt den EWS-Endpunkt, der eigene Typ behält seine Adresse
    norm = creds.normalize_fields("gwdg", {"username": "Erika", "password": "p"}, ["calendar"])
    assert norm["username"] == "erika@gwdg.de" and norm["ews_url"] == creds.GWDG_EWS and "url" not in norm
    norm = creds.normalize_fields("gwdg", {"username": "erika@gwdg.de", "password": "p"}, ["mail"])
    assert norm["ews_url"] == creds.GWDG_EWS and "imap_host" not in norm  # Postfach über EWS
    norm = creds.normalize_fields("ews", {"url": "https://x/EWS/Exchange.asmx", "username": "u", "password": "p", "alt": ""})
    assert norm == {"url": "https://x/EWS/Exchange.asmx", "username": "u", "password": "p"}


# ---------------------------------------------------------------- dav_request: Status, speichern_als
def _dav_ctx(status=200, body=b"", etag=None, calls=None):
    import types

    class Resp:
        def __init__(self):
            self.status = status
            self.headers = {"ETag": etag} if etag else {}

            async def chunks(_n):
                yield body

            self.content = type("C", (), {"iter_chunked": staticmethod(chunks)})()

        async def read(self):
            return body

        async def text(self):
            return body.decode()

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

    class Session:
        def request(self, method, url, **kw):
            if calls is not None:
                calls.append((method, url, kw.get("headers") or {}))
            return Resp()

    cred = {"id": "k", "name": "Cloud", "type": "webdav",
            "fields": {"url": "https://cloud.example.org", "username": "u", "password": "p"}}
    return types.SimpleNamespace(creds={"k": cred}, allowed_creds=None, session=Session())


def test_dav_request_reports_http_status_instead_of_connection_error():
    import asyncio

    D = _pkg("tools.dav")
    # 404 ist kein Verbindungsfehler: der Status kommt zurück, dazu ein Klartext-Hinweis
    out = asyncio.run(D.dav_request(_dav_ctx(404, b"nicht da"), {"zugang": "Cloud", "methode": "GET", "pfad": "x.ics"}))
    assert out["status"] == 404 and "404" in out["fehler"] and "Pfad nicht gefunden" in out["fehler"]
    # 412 nennt das ETag als Grund
    out = asyncio.run(D.dav_request(_dav_ctx(412, b""), {"zugang": "Cloud", "methode": "PUT", "pfad": "x.ics"}))
    assert "ETag" in out["fehler"]
    # 200 ohne Fehler, ETag wird durchgereicht
    out = asyncio.run(D.dav_request(_dav_ctx(200, b"ok", etag='"abc"'), {"zugang": "Cloud", "methode": "GET", "pfad": "x"}))
    assert out == {"status": 200, "etag": '"abc"', "antwort": "ok"}
    assert D.http_hint(500) .startswith("HTTP 500: Serverfehler")
    assert D.http_hint(418, "Tee") == "HTTP 418: Tee"


def test_dav_request_speichern_als_writes_to_workspace():
    import asyncio
    import types

    D = _pkg("tools.dav")
    written = []

    class Store:
        async def async_list_files(self, kind, chat_id):
            return []

        async def async_write_file(self, kind, chat_id, name, data, unique=False):
            written.append((kind, chat_id, name, data))
            return {"name": name, "size": len(data)}

    ctx = _dav_ctx(207, b"<multistatus/>" * 100)
    ctx.store = Store()
    ctx.chat_id = ctx.files_id = "c1"
    emitted = []

    async def emit():
        emitted.append(True)

    ctx.emit_files = emit
    out = asyncio.run(D.dav_request(ctx, {"zugang": "Cloud", "methode": "PROPFIND", "pfad": "calendars/u/",
                                          "speichern_als": "propfind.xml"}))
    assert written and written[0][2] == "propfind.xml" and written[0][3].startswith(b"<multistatus/>")
    assert out["status"] == 207 and out["gespeichert"]["name"] == "propfind.xml" and emitted == [True]
    assert "antwort" not in out  # nichts Großes in den Chat


# ---------------------------------------------------------------- Einträge über die UID
def test_caldav_entry_by_uid():
    import asyncio
    import types

    D = _pkg("tools.dav")
    calls = []
    ics = ("BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nUID:abc-1\r\nSUMMARY:Jour fixe\r\n"
           "DTSTART:20261120T130000Z\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")
    multistatus = ('<?xml version="1.0"?><d:multistatus xmlns:d="DAV:" xmlns:cal="urn:ietf:params:xml:ns:caldav">'
                   '<d:response><d:href>/remote.php/dav/calendars/u/personal/abc-1.ics</d:href>'
                   '<d:propstat><d:prop><d:getetag>"e1"</d:getetag>'
                   f'<cal:calendar-data>{ics}</cal:calendar-data></d:prop></d:propstat></d:response></d:multistatus>')

    class Resp:
        def __init__(self, status=207, body=b"", headers=None):
            self.status, self._body, self.headers = status, body, headers or {}

            async def chunks(_n):
                yield body

            self.content = type("C", (), {"iter_chunked": staticmethod(chunks)})()

        async def read(self):
            return self._body

        async def text(self):
            return self._body.decode()

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

    class Session:
        def request(self, method, url, **kw):
            calls.append((method, url, kw.get("headers") or {}, kw.get("data")))
            if method == "REPORT":
                return Resp(207, multistatus.encode())
            if method == "PUT":
                return Resp(204, b"", {"ETag": '"e2"'})
            return Resp(204)

        def put(self, url, **kw):
            calls.append(("PUT", url, kw.get("headers") or {}, kw.get("data")))
            return Resp(204, b"", {"ETag": '"e2"'})

        def delete(self, url, **kw):
            calls.append(("DELETE", url, kw.get("headers") or {}, None))
            return Resp(204)

        def get(self, url, **kw):  # Rückfall: ganzer Kalender, hier ohne den gesuchten Eintrag
            calls.append(("GET", url, kw.get("headers") or {}, None))
            return Resp(200, ics.encode())

    cred = {"id": "k", "name": "Cloud", "type": "webdav",
            "fields": {"url": "https://cloud.example.org", "username": "u", "password": "p"}}
    ctx = types.SimpleNamespace(creds={"k": cred}, allowed_creds=None, session=Session())
    run = lambda a: asyncio.run(D.caldav_entry(ctx, a))  # noqa: E731
    out = run({"zugang": "Cloud", "uid": "abc-1"})
    assert out["gefunden"] and out["href"].endswith("abc-1.ics") and out["etag"] == "e1"
    assert out["termin"]["summary"] == "Jour fixe"
    # ändern: If-Match auf das gefundene ETag, damit nichts Fremdes überschrieben wird
    calls.clear()
    out = run({"zugang": "Cloud", "uid": "abc-1", "aktion": "aendern", "inhalt": ics.replace("Jour fixe", "Neu")})
    assert out["ok"] and out["etag"] == "e2"
    put = [c for c in calls if c[0] == "PUT"][0]
    assert put[2]["If-Match"] == '"e1"' and b"Neu" in put[3]
    # Inhalt ohne die UID wird abgelehnt (sonst entstünde ein zweiter Eintrag)
    assert "UID" in run({"zugang": "Cloud", "uid": "abc-1", "aktion": "aendern", "inhalt": "BEGIN:VCALENDAR"})
    # löschen
    calls.clear()
    out = run({"zugang": "Cloud", "uid": "abc-1", "aktion": "loeschen"})
    assert out["ok"] and [c for c in calls if c[0] == "DELETE"][0][2]["If-Match"] == '"e1"'
    # unbekannte UID
    assert "Kein Eintrag" in run({"zugang": "Cloud", "uid": "gibt-es-nicht"})


def test_caldav_entry_falls_back_to_whole_calendar():
    """Server ohne UID-Abfrage (DavMail): der Kalender wird einmal geholt und lokal durchsucht."""
    import asyncio
    import types

    D = _pkg("tools.dav")
    ics = "BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nUID:abc-1\r\nSUMMARY:Jour fixe\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"

    class Resp:
        def __init__(self, status, body=b""):
            self.status, self._body, self.headers = status, body, {}

            async def chunks(_n):
                yield body

            self.content = type("C", (), {"iter_chunked": staticmethod(chunks)})()

        async def read(self):
            return self._body

        async def text(self):
            return self._body.decode()

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

    class Session:
        def request(self, method, url, **kw):
            return Resp(405)  # kann keine UID-Abfrage

        def get(self, url, **kw):
            return Resp(200, ics.encode())

    cred = {"id": "k", "name": "Uni", "type": "webdav",
            "fields": {"url": "https://davmail.gwdg.de:1080/users/a@gwdg.de/calendar/", "password": "p"}}
    ctx = types.SimpleNamespace(creds={"k": cred}, allowed_creds=None, session=Session())
    out = asyncio.run(D.caldav_entry(ctx, {"zugang": "Uni", "uid": "abc-1"}))
    assert out["gefunden"] and out["href"].endswith("abc-1.ics") and "UID-Abfrage" in out["hinweis"]


def test_caldav_changes_sync_and_ctag():
    import asyncio
    import types

    D = _pkg("tools.dav")
    sync = ('<?xml version="1.0"?><d:multistatus xmlns:d="DAV:">'
            '<d:response><d:href>/remote.php/dav/calendars/u/personal/a.ics</d:href>'
            '<d:propstat><d:prop><d:getetag>"1"</d:getetag></d:prop></d:propstat></d:response>'
            '<d:response><d:href>/remote.php/dav/calendars/u/personal/b.ics</d:href>'
            '<d:status>HTTP/1.1 404 Not Found</d:status></d:response>'
            '<d:sync-token>http://example.org/token/2</d:sync-token></d:multistatus>')
    ctag = ('<?xml version="1.0"?><d:multistatus xmlns:d="DAV:" xmlns:cs="http://calendarserver.org/ns/">'
            '<d:response><d:propstat><d:prop><cs:getctag>ctag-7</cs:getctag></d:prop></d:propstat></d:response>'
            '</d:multistatus>')

    class Resp:
        def __init__(self, status, body=b""):
            self.status, self._body, self.headers = status, body, {}

            async def chunks(_n):
                yield body

            self.content = type("C", (), {"iter_chunked": staticmethod(chunks)})()

        async def read(self):
            return self._body

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

    class Session:
        def __init__(self, sync_status):
            self.sync_status = sync_status

        def request(self, method, url, **kw):
            if method == "REPORT":
                return Resp(self.sync_status, sync.encode() if self.sync_status < 400 else b"")
            return Resp(207, ctag.encode())

    cred = {"id": "k", "name": "Cloud", "type": "webdav",
            "fields": {"url": "https://cloud.example.org", "username": "u", "password": "p"}}
    ctx = types.SimpleNamespace(creds={"k": cred}, allowed_creds=None, session=Session(207))
    out = asyncio.run(D.caldav_changes(ctx, {"zugang": "Cloud"}))
    assert out["verfahren"] == "sync-collection" and out["sync_token"].endswith("/token/2")
    assert [e["href"].rsplit("/", 1)[-1] for e in out["geaendert"]] == ["a.ics"]
    assert [h.rsplit("/", 1)[-1] for h in out["geloescht"]] == ["b.ics"]
    # Server ohne sync-collection: ctag als Rückfall
    ctx.session = Session(405)
    out = asyncio.run(D.caldav_changes(ctx, {"zugang": "Cloud"}))
    assert out["verfahren"] == "ctag" and out["ctag"] == "ctag-7"


# ---------------------------------------------------------------- skill_load
def test_skill_load_is_never_truncated_and_can_pick_a_section():
    import asyncio
    import types

    ST = _pkg("skilltext")
    body = "# Anleitung\n\n" + ("Zeile mit Inhalt\n" * 4000) + "\n## Adressen\nServer: files.example.org\n\n## Anderes\nx\n"
    # der Abschnitt wird gezielt ausgeschnitten …
    part = ST.section(body, "Adressen")
    assert part.startswith("## Adressen") and "files.example.org" in part and "## Anderes" not in part
    assert ST.section(body, "## adressen") == part  # Schreibweise und Rauten egal
    # … und wenn es ihn nicht gibt, kommt die vollständige Anleitung (lieber zu viel als nichts)
    assert ST.section(body, "gibt es nicht") == body
    assert ST.section(body, "") == body
    # Unterabschnitte bleiben beim Abschnitt
    deep = "# A\n## B\n### C\ntief\n## D\nnachbar\n"
    assert ST.section(deep, "B") == "## B\n### C\ntief"
    # das Werkzeug ist von der Kürzung ausgenommen (Anleitungen sind Arbeitsanweisungen, keine Vorschau) –
    # misc.py selbst braucht Home Assistant, deshalb steht die Registrierung hier als Quelltext-Prüfung
    src = (BASE / "tools" / "misc.py").read_text()
    assert 'label="Skill laden", icon="mdi:school-outline", max_chars=0' in src
    assert '"bereich": {"type": "string"' in src
    # die neuen DAV-Werkzeuge sind da und als schreibend markiert, wo sie schreiben
    import lmpkg.tools as T

    assert T.REGISTRY["caldav_entry"].is_write({"aktion": "loeschen"})
    assert not T.REGISTRY["caldav_entry"].is_write({"aktion": "suchen"})
    assert not T.REGISTRY["caldav_changes"].is_write({})
    assert T.REGISTRY["dav_request"].is_write({"methode": "PUT"})
    assert not T.REGISTRY["dav_request"].is_write({"methode": "PROPFIND"})
    # Exchange-Werkzeuge: lesen frei, schreiben nur mit Freigabe
    assert not T.REGISTRY["ews_events"].is_write({}) and not T.REGISTRY["ews_contacts"].is_write({})
    assert T.REGISTRY["ews_save"].is_write({"aktion": "anlegen"})
    assert T.REGISTRY["ews_events"].group == "ews" and T.GROUPS["ews"]["label"] == "Exchange (EWS)"


# ---------------------------------------------------------------- Postfach über EWS
def test_ews_mail_requests_are_well_formed():
    """Die SOAP-Anfragen fürs Postfach: Ordner, Suche, Inhalt, Senden, Zustand, Verschieben, Löschen."""
    E = _pkg("ews")
    # Ordnernamen: bekannte Namen werden zu DistinguishedFolderId, alles andere ist eine FolderId
    assert 'Id="inbox"' in E.folder_ref("INBOX") and 'Id="inbox"' in E.folder_ref("Posteingang")
    assert 'Id="sentitems"' in E.folder_ref("Gesendete Elemente") and 'Id="deleteditems"' in E.folder_ref("Papierkorb")
    assert '<t:FolderId Id="AAMkAD' in E.folder_ref("AAMkADxyz")
    # Suche: der Server filtert (Betreff, Zeitraum, ungelesen) und sortiert nach Eingang
    body = E.find_messages("inbox", "Rechnung", "2026-11-01", "2026-11-13", True, 5)
    assert 'ContainmentMode="Substring"' in body and "Rechnung" in body
    assert "item:DateTimeReceived" in body and 'Value="false"' in body
    assert 'Order="Descending"' in body and 'MaxEntriesReturned="5"' in body
    assert "<t:And>" in body  # mehrere Bedingungen werden verknüpft
    assert "Restriction" not in E.find_messages("inbox")  # ohne Filter keine Bedingung
    # Inhalt: MIME (base64) – derselbe Parser wie bei IMAP
    assert "<t:IncludeMimeContent>true</t:IncludeMimeContent>" in E.get_mime("ID1", "CK1")
    assert 'ChangeKey="CK1"' in E.get_mime("ID1", "CK1")
    # Senden: fertige MIME-Nachricht, Kopie in „Gesendete Elemente“
    send = E.create_message_mime("QUJD")
    assert 'MessageDisposition="SendAndSaveCopy"' in send and ">QUJD<" in send
    # Zustand und Verschieben
    assert "<t:IsRead>true</t:IsRead>" in E.update_message("ID1", gelesen=True)
    assert "Flagged" in E.update_message("ID1", markiert=True)
    with pytest.raises(ValueError):
        E.update_message("ID1")
    assert '<t:FolderId Id="AAMkZiel"' in E.move_items(["ID1", "ID2"], "AAMkZiel")
    assert 'DeleteType="MoveToDeletedItems"' in E.delete_messages(["ID1"])  # Papierkorb, nicht endgültig


def test_ews_mail_parsing():
    """Antworten auswerten: Ordner mit Zählern, Nachrichten mit Absender, Datum und Zustand, MIME-Inhalt."""
    import base64

    E = _pkg("ews")
    folders = """<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"
      xmlns:t="http://schemas.microsoft.com/exchange/services/2006/types"
      xmlns:m="http://schemas.microsoft.com/exchange/services/2006/messages"><s:Body>
      <m:FindFolderResponse><m:ResponseMessages><m:FindFolderResponseMessage ResponseClass="Success">
      <m:ResponseCode>NoError</m:ResponseCode><m:RootFolder>
      <t:Folders><t:Folder><t:FolderId Id="F1"/><t:DisplayName>Posteingang</t:DisplayName>
      <t:TotalCount>42</t:TotalCount><t:UnreadCount>3</t:UnreadCount></t:Folder>
      <t:Folder><t:FolderId Id="F2"/><t:DisplayName>Gesendete Elemente</t:DisplayName>
      <t:TotalCount>7</t:TotalCount><t:UnreadCount>0</t:UnreadCount></t:Folder>
      </t:Folders></m:RootFolder></m:FindFolderResponseMessage></m:ResponseMessages></m:FindFolderResponse>
      </s:Body></s:Envelope>"""
    got = E.parse_folders(folders)
    assert [f["name"] for f in got] == ["Posteingang", "Gesendete Elemente"]
    assert got[0]["id"] == "F1" and got[0]["anzahl"] == 42 and got[0]["ungelesen"] == 3

    msgs = """<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"
      xmlns:t="http://schemas.microsoft.com/exchange/services/2006/types"
      xmlns:m="http://schemas.microsoft.com/exchange/services/2006/messages"><s:Body>
      <m:FindItemResponse><m:ResponseMessages><m:FindItemResponseMessage ResponseClass="Success">
      <m:RootFolder><t:Items>
      <t:Message><t:ItemId Id="M1" ChangeKey="C1"/><t:Subject>Rechnung 4711</t:Subject>
      <t:DateTimeReceived>2026-11-13T09:15:00Z</t:DateTimeReceived><t:IsRead>false</t:IsRead>
      <t:HasAttachments>true</t:HasAttachments><t:Size>2048</t:Size>
      <t:From><t:Mailbox><t:Name>Buchhaltung</t:Name><t:EmailAddress>buch@example.org</t:EmailAddress></t:Mailbox></t:From>
      <t:ToRecipients><t:Mailbox><t:EmailAddress>erika@gwdg.de</t:EmailAddress></t:Mailbox></t:ToRecipients>
      <t:Flag><t:FlagStatus>Flagged</t:FlagStatus></t:Flag></t:Message>
      <t:Message><t:ItemId Id="M2" ChangeKey="C2"/><t:Subject>Termin</t:Subject>
      <t:DateTimeReceived>2026-11-12T08:00:00Z</t:DateTimeReceived><t:IsRead>true</t:IsRead>
      <t:HasAttachments>false</t:HasAttachments></t:Message>
      </t:Items></m:RootFolder></m:FindItemResponseMessage></m:ResponseMessages></m:FindItemResponse>
      </s:Body></s:Envelope>"""
    rows = E.parse_messages(msgs)
    assert [r["uid"] for r in rows] == ["M1", "M2"]  # ItemId ist die Kennung
    first = rows[0]
    assert first["betreff"] == "Rechnung 4711" and first["von"] == "buch@example.org"
    assert first["von_name"] == "Buchhaltung" and first["an"] == ["erika@gwdg.de"]
    assert first["ungelesen"] is True and first["anhaenge"] is True and first["markiert"] is True
    assert first["groesse"] == 2048 and first["change_key"] == "C1"
    assert first["datum"].startswith("2026-11-13T10:15")  # UTC → Europe/Berlin
    assert rows[1]["ungelesen"] is False and "markiert" not in rows[1]

    raw = b"Subject: Test\r\n\r\nHallo"
    xml = ('<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
           'xmlns:t="http://schemas.microsoft.com/exchange/services/2006/types"><s:Body><m:GetItemResponse '
           'xmlns:m="http://schemas.microsoft.com/exchange/services/2006/messages"><m:ResponseMessages>'
           '<m:GetItemResponseMessage><m:Items><t:Message><t:MimeContent CharacterSet="UTF-8">'
           + base64.b64encode(raw).decode() + "</t:MimeContent></t:Message></m:Items>"
           "</m:GetItemResponseMessage></m:ResponseMessages></m:GetItemResponse></s:Body></s:Envelope>")
    assert E.mime_content(xml) == raw
    assert E.mime_content("<x/>") == b""


def test_mail_tools_use_ews_for_exchange(monkeypatch):
    """Ein Exchange-Zugang läuft ohne IMAP/SMTP: die Werkzeuge gehen über EWS, das Recht gilt weiter."""
    import asyncio
    import types

    _pkg("tools.mail")  # registriert die Mail-Werkzeuge
    EW = _pkg("tools.mail_ews")
    calls = []

    async def fake_folders(ctx, cred, baum=False, tiefe=None):
        calls.append(("folders", cred["name"]))
        return {"ordner": [{"name": "Posteingang", "anzahl": 3, "ungelesen": 1}]}

    async def fake_list(ctx, cred, a):
        calls.append(("list", a.get("ordner")))
        return {"ordner": "inbox", "treffer": 1, "gezeigt": 1,
                "nachrichten": [{"uid": "AAMkAD1", "betreff": "Hi", "ungelesen": True}]}

    async def fake_change(ctx, cred, a, uids):
        calls.append(("change", a.get("aktion"), tuple(uids)))
        return {"ok": True, "aktion": a.get("aktion"), "uids": uids}

    async def fake_send(ctx, cred, a, files, reply):
        calls.append(("send", a.get("an")))
        return {"ok": True, "an": a.get("an")}

    for name, fn in (("folders", fake_folders), ("list_messages", fake_list),
                     ("change_messages", fake_change), ("send_message", fake_send)):
        monkeypatch.setattr(EW, name, fn)  # nur für diesen Test – spätere Tests brauchen die echten Funktionen

    cred = {"id": "k", "name": "GWDG", "type": "gwdg", "services": ["mail"], "access": {"mail": "write"},
            "fields": {"username": "a@gwdg.de", "password": "pw", "ews_url": "https://email.gwdg.de/EWS/Exchange.asmx"}}
    store = types.SimpleNamespace(async_read_file=lambda *a: b"", async_write_file=lambda *a: {"name": "x"})

    async def emit():
        return None

    ctx = types.SimpleNamespace(creds={"k": cred}, allowed_creds=None, store=store, chat_id="c", files_id="c", emit_files=emit)
    reg = _pkg("tools").REGISTRY
    run = lambda name, a: asyncio.run(reg[name].handler(ctx, a))  # noqa: E731

    assert run("mail_folders", {"zugang": "GWDG"})["ordner"][0]["name"] == "Posteingang"
    out = run("mail_list", {"zugang": "GWDG"})
    assert out["nachrichten"][0]["uid"] == "AAMkAD1" and out["recht"] == "lesen und schreiben"
    # Kennungen sind hier keine Zahlen – die Prüfung darf sie nicht abweisen
    assert run("mail_change", {"zugang": "GWDG", "uids": ["AAMkAD1"], "aktion": "gelesen"})["ok"] is True
    assert run("mail_send", {"zugang": "GWDG", "an": "x@y.de", "betreff": "b", "text": "t"})["ok"] is True
    assert calls == [("folders", "GWDG"), ("list", None), ("change", "gelesen", ("AAMkAD1",)), ("send", "x@y.de")]

    # nur lesen: senden und ändern wird abgelehnt, bevor eine Anfrage rausgeht
    cred["access"] = {"mail": "read"}
    before = len(calls)
    assert "nur lesen" in run("mail_send", {"zugang": "GWDG", "an": "x@y.de", "betreff": "b", "text": "t"})
    assert "nur lesen" in run("mail_change", {"zugang": "GWDG", "uids": ["AAMkAD1"], "aktion": "loeschen"})
    assert len(calls) == before


def test_ews_mail_list_never_reports_hits_without_messages():
    """„1 Treffer, 0 gezeigt“ darf nicht mehr entstehen: Trefferzahl ehrlich, Rückfall ohne Zusatzfelder."""
    import asyncio
    import types

    E = _pkg("ews")
    EW = _pkg("tools.mail_ews")

    # Eine Termineinladung ist ein Treffer im Postfach – sie muss in der Liste stehen, nicht verschwinden
    xml = """<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"
      xmlns:t="http://schemas.microsoft.com/exchange/services/2006/types"
      xmlns:m="http://schemas.microsoft.com/exchange/services/2006/messages"><s:Body>
      <m:FindItemResponse><m:ResponseMessages><m:FindItemResponseMessage ResponseClass="Success">
      <m:RootFolder TotalItemsInView="1"><t:Items>
      <t:MeetingRequest><t:ItemId Id="MR1" ChangeKey="C1"/><t:Subject>Einladung</t:Subject>
      <t:DateTimeReceived>2026-11-16T09:00:00Z</t:DateTimeReceived><t:IsRead>false</t:IsRead>
      </t:MeetingRequest></t:Items></m:RootFolder></m:FindItemResponseMessage></m:ResponseMessages>
      </m:FindItemResponse></s:Body></s:Envelope>"""
    rows = E.parse_messages(xml)
    assert [r["uid"] for r in rows] == ["MR1"] and rows[0]["art"] == "MeetingRequest"
    assert "art" not in E.parse_messages(xml.replace("MeetingRequest", "Message"))[0]

    # Ohne Zusatzfelder: BaseShape=Default allein
    plain = E.find_messages("inbox", props=False)
    assert "AdditionalProperties" not in plain and "<t:BaseShape>Default</t:BaseShape>" in plain
    assert "AdditionalProperties" in E.find_messages("inbox")

    # Der Server meldet einen Treffer und liefert nichts: der zweite Versuch ohne Zusatzfelder greift
    bodies = []

    async def fake_call(ctx, cred, body):
        bodies.append(body)
        if "AdditionalProperties" in body:
            return {"ok": True, "total": 1, "raw": "<x/>"}
        return {"ok": True, "total": 1, "raw": xml}

    original = EW.call
    EW.call = fake_call
    try:
        ctx = types.SimpleNamespace()
        out, found = asyncio.run(EW._find(ctx, {}, "inbox", {}, 20, {}))
        assert [r["uid"] for r in found] == ["MR1"] and len(bodies) == 2
    finally:
        EW.call = original

    # Bleibt es leer, sagt die Antwort warum – und zählt keine Treffer, die sie nicht zeigt
    result = EW._result("inbox", {"total": 1}, [], "")
    assert result["treffer"] == 1 and result["gezeigt"] == 0 and "hinweis" in result
    # Absenderfilter: nur was übrig bleibt, zählt
    kept = EW._result("inbox", {"total": 5}, [{"von": "anna@example.org", "von_name": "Anna"}], "anna")
    assert kept["treffer"] == 1 and kept["gezeigt"] == 1 and "hinweis" not in kept
    dropped = EW._result("inbox", {"total": 5}, [{"von": "bob@example.org", "von_name": "Bob"}], "anna")
    assert dropped["treffer"] == 0 and dropped["gezeigt"] == 0 and "hinweis" not in dropped


def test_imap_mail_list_explains_empty_result():
    """Auch über IMAP: Treffer ohne Nachricht bekommen einen Hinweis statt einer leeren Liste."""
    import asyncio
    import types

    M = _pkg("tools.mail")

    class EmptyIMAP(FakeIMAP):
        def uid(self, cmd, *args):
            self.calls.append(("UID", cmd, *args))
            if cmd == "SEARCH":
                return "OK", [b"7"]  # ein Treffer …
            return "OK", []  # … aber FETCH liefert nichts

    cred = {"id": "k", "name": "Gmail", "type": "imap", "services": ["mail"], "access": {"mail": "read"},
            "fields": {"username": "a@example.org", "password": "pw", "imap_host": "imap.example.org:993"}}
    ctx = types.SimpleNamespace(creds={"k": cred}, allowed_creds=None)
    original = M._CONNECT.get("imap")
    M._CONNECT["imap"] = lambda h, p: EmptyIMAP()
    try:
        reg = _pkg("tools").REGISTRY
        out = asyncio.run(reg["mail_list"].handler(ctx, {"zugang": "Gmail"}))
        assert out["treffer"] == 1 and out["gezeigt"] == 0 and "hinweis" in out
    finally:
        M._CONNECT.pop("imap", None)
        if original:
            M._CONNECT["imap"] = original


# ---------------------------------------------------------------- NTLM (GWDG-Exchange)
def test_ntlm_matches_the_specification():
    """MD4, NT-Hash und NTLMv2-Beweis gegen die Testvektoren aus MS-NLMP – ohne Fremdbibliothek."""
    import struct

    N = _pkg("ntlm")
    # MD4 (RFC 1320)
    assert N.md4(b"").hex() == "31d6cfe0d16ae931b73c59d7e0c089c0"
    assert N.md4(b"abc").hex() == "a448017aaf21d8525fc10ae87aa6729d"
    assert N.md4(b"message digest").hex() == "d9130a8164549fe818874806e1c7014b"
    # NT-Hash und NTLMv2-Hash (MS-NLMP 4.2.2 / 4.2.4)
    assert N.ntlm_hash("Password").hex() == "a4f49c406510bdcab6824ee7c30fd852"
    assert N.ntlmv2_hash("User", "Domain", "Password").hex() == "0c868a403bfd7a93a3001ef22ef02e3f"
    # NTProofStr (MS-NLMP 4.2.4.2.2): gleiche Eingaben, gleicher Beweis
    challenge = bytes.fromhex("0123456789abcdef")
    client = bytes.fromhex("aaaaaaaaaaaaaaaa")
    target_info = bytes.fromhex("02000c0044006f006d00610069006e0001000c0053006500720076006500720000000000")
    blob = (b"\x01\x01\x00\x00" + b"\x00\x00\x00\x00" + struct.pack("<Q", 0) + client + b"\x00\x00\x00\x00"
            + target_info + b"\x00\x00\x00\x00")
    import hashlib
    import hmac

    proof = hmac.new(N.ntlmv2_hash("User", "Domain", "Password"), challenge + blob, hashlib.md5).digest()
    assert proof.hex() == "68cd0ab851e51c96aabc927bebef6a1c"
    # Type 3 trägt genau diesen Beweis
    t3 = N.type3("User", "Password", "Domain", challenge, target_info, client_challenge=client,
                 timestamp=struct.pack("<Q", 0))
    assert t3.startswith(b"NTLMSSP\x00") and struct.unpack("<I", t3[8:12])[0] == 3
    nt_off = struct.unpack("<I", t3[24:28])[0]  # zweiter Puffer: Länge, Maximallänge, Offset
    assert t3[nt_off:nt_off + 16] == proof


def test_ntlm_handshake_messages():
    """Type 1 bietet NTLM an, Type 2 wird gelesen, der Benutzername darf die Domäne enthalten."""
    import struct

    N = _pkg("ntlm")
    t1 = N.type1("gwdg")
    assert t1.startswith(b"NTLMSSP\x00") and struct.unpack("<I", t1[8:12])[0] == 1
    flags = struct.unpack("<I", t1[12:16])[0]
    assert flags & N.NEGOTIATE_NTLM and flags & N.NEGOTIATE_UNICODE
    assert b"GWDG" in t1  # Domäne groß, wie im Protokoll üblich

    # Type 2 mit TargetInfo (wie der GWDG-Server: 210 Bytes, Unicode, NTLM2Key, TargetInfo)
    ti = bytes.fromhex("02000c0044006f006d00610069006e0000000000")
    t2 = (b"NTLMSSP\x00" + struct.pack("<I", 2) + struct.pack("<HHI", 0, 0, 48)
          + struct.pack("<I", 0xA2898205) + bytes.fromhex("1122334455667788") + b"\x00" * 8
          + struct.pack("<HHI", len(ti), len(ti), 48) + ti)
    info = N.parse_type2(t2)
    assert info["challenge"] == bytes.fromhex("1122334455667788")
    assert info["target_info"] == ti and info["flags"] == 0xA2898205
    with pytest.raises(ValueError):
        N.parse_type2(b"kein NTLM")

    assert N.split_user("gwdg\\erika.mustermann") == ("erika.mustermann", "gwdg")
    assert N.split_user("erika.mustermann", "gwdg") == ("erika.mustermann", "gwdg")
    assert N.split_user("DOMAIN\\user", "gwdg") == ("user", "DOMAIN")


def test_ews_domain_for_gwdg():
    """Der GWDG-Exchange nimmt nur NTLM: die Domäne ist gwdg, außer der Benutzername nennt eine."""
    creds = _pkg("credentials")
    assert creds.ews_domain({"type": "gwdg", "fields": {"username": "a@gwdg.de"}}) == "gwdg"
    assert creds.ews_domain({"type": "gwdg", "fields": {"username": "gwdg\\a"}}) == "gwdg"
    assert creds.ews_domain({"type": "ews", "fields": {"username": "FIRMA\\a",
                                                       "url": "https://mail.firma.de/EWS/Exchange.asmx"}}) == "FIRMA"
    assert creds.ews_domain({"type": "ews", "fields": {"username": "a@firma.de",
                                                       "url": "https://mail.firma.de/EWS/Exchange.asmx"}}) == ""


def test_ews_call_falls_back_to_ntlm(monkeypatch):
    """Antwortet der Server nur mit NTLM, wird derselbe Aufruf mit NTLMv2 wiederholt – nicht mit Basic aufgegeben."""
    import asyncio
    import base64
    import struct

    E = _pkg("ews")
    _pkg("ntlm")
    seen = []

    ti = bytes.fromhex("02000c0044006f006d00610069006e0000000000")
    t2 = (b"NTLMSSP\x00" + struct.pack("<I", 2) + struct.pack("<HHI", 0, 0, 48)
          + struct.pack("<I", 0xA2898205) + bytes.fromhex("1122334455667788") + b"\x00" * 8
          + struct.pack("<HHI", len(ti), len(ti), 48) + ti)

    class Headers(dict):
        """Wie die Kopfzeilen von aiohttp: ein Name, mehrere Werte."""

        def __init__(self, pairs):
            super().__init__()
            self._pairs = pairs

        def getall(self, key, default=None):
            return [v for k, v in self._pairs if k.lower() == key.lower()] or (default or [])

    async def fake_post(session, endpoint, payload, headers, auth, timeout):
        seen.append(headers.get("Authorization", "Basic" if auth else ""))
        if len(seen) == 1:  # Basic wird abgelehnt, der Server bietet nur NTLM an
            return 401, b"", Headers([("WWW-Authenticate", "Negotiate"), ("WWW-Authenticate", "NTLM")])
        if len(seen) == 2:  # Type 1 → Challenge
            return 401, b"", Headers([("WWW-Authenticate", "NTLM " + base64.b64encode(t2).decode())])
        return 200, b'<ok><ResponseCode>NoError</ResponseCode></ok>', Headers([])

    monkeypatch.setattr(E, "_post", fake_post)
    out = asyncio.run(E.call(None, "https://email.gwdg.de/EWS/Exchange.asmx", "a@gwdg.de", "pw", "<x/>",
                             domain="gwdg"))
    assert out["ok"] is True
    assert len(seen) == 3
    assert seen[1].startswith("NTLM ") and seen[2].startswith("NTLM ")
    # Type 3 nimmt die Domäne aus der Challenge des Servers ("Domain"), nicht die geratene "gwdg"
    t3 = base64.b64decode(seen[2][5:])
    assert struct.unpack("<I", t3[8:12])[0] == 3
    assert "a".encode("utf-16-le") in t3 and "Domain".encode("utf-16-le") in t3

    # ohne NTLM-Angebot bleibt es bei der klaren Meldung
    seen.clear()

    async def only_basic(session, endpoint, payload, headers, auth, timeout):
        seen.append(1)
        return 401, b"", Headers([("WWW-Authenticate", "Basic realm=x")])

    monkeypatch.setattr(E, "_post", only_basic)
    with pytest.raises(E.EwsError) as err:
        asyncio.run(E.call(None, "https://x/EWS/Exchange.asmx", "u", "p", "<x/>"))
    assert "abgelehnt" in str(err.value) and len(seen) == 1


def test_ntlm_tries_username_variants(monkeypatch):
    """Jeder Versuch bekommt einen frischen Handschlag; die dokumentierte Form gwdg\\userid steht vorn."""
    import asyncio
    import base64
    import struct

    E = _pkg("ews")
    seen = []
    handshakes = []

    # Challenge mit NbDomain = UM – die Domäne des Servers ist NICHT die, die in den Hash gehört
    ti = bytes.fromhex("0200040055004d0000000000")
    t2 = (b"NTLMSSP\x00" + struct.pack("<I", 2) + struct.pack("<HHI", 0, 0, 48)
          + struct.pack("<I", 0xA2898205) + bytes.fromhex("12471ad84001cd19") + b"\x00" * 8
          + struct.pack("<HHI", len(ti), len(ti), 48) + ti)

    class Headers(dict):
        def __init__(self, pairs):
            super().__init__()
            self._pairs = pairs

        def getall(self, key, default=None):
            return [v for k, v in self._pairs if k.lower() == key.lower()] or (default or [])

    def who(auth):
        msg = base64.b64decode(auth[5:])
        dom_len, _, dom_off = struct.unpack("<HHI", msg[28:36])
        usr_len, _, usr_off = struct.unpack("<HHI", msg[36:44])
        return (msg[usr_off:usr_off + usr_len].decode("utf-16-le"),
                msg[dom_off:dom_off + dom_len].decode("utf-16-le"))

    def make_post(accept):
        async def fake_post(session, endpoint, payload, headers, auth, timeout):
            if "Authorization" not in headers:  # Basic
                return 401, b"", Headers([("WWW-Authenticate", "Negotiate"), ("WWW-Authenticate", "NTLM")])
            msg = base64.b64decode(headers["Authorization"][5:])
            kind = struct.unpack("<I", msg[8:12])[0]
            if kind == 1:
                handshakes.append(1)
                return 401, b"", Headers([("WWW-Authenticate", "NTLM " + base64.b64encode(t2).decode())])
            seen.append(who(headers["Authorization"]))
            if seen[-1] == accept:
                return 200, b'<ok><ResponseCode>NoError</ResponseCode></ok>', Headers([])
            return 401, b"", Headers([("WWW-Authenticate", "NTLM")])
        return fake_post

    # 1) die dokumentierte Form wird angenommen: gwdg\erika.mustermann, also Kennung + Domäne gwdg
    monkeypatch.setattr(E, "_post", make_post(("erika.mustermann", "gwdg")))
    out = asyncio.run(E.call(None, "https://email.gwdg.de/EWS/Exchange.asmx", "erika.mustermann@gwdg.de", "pw",
                             "<x/>", domain="gwdg"))
    assert out["ok"] is True
    assert seen == [("erika.mustermann", "gwdg")]  # erster Versuch, ohne @gwdg.de, mit Domäne gwdg
    assert len(handshakes) == 1

    # 2) lehnt der Server die erste Form ab, kommt ein NEUER Handschlag – nicht derselbe verbrauchte
    seen.clear()
    handshakes.clear()
    monkeypatch.setattr(E, "_post", make_post(("erika.mustermann@gwdg.de", "")))
    out = asyncio.run(E.call(None, "https://email.gwdg.de/EWS/Exchange.asmx", "erika.mustermann@gwdg.de", "pw",
                             "<x/>", domain="gwdg"))
    assert out["ok"] is True
    assert seen[-1] == ("erika.mustermann@gwdg.de", "")
    assert len(seen) > 1
    assert len(handshakes) == len(seen)  # je Versuch ein eigener Type 1


def test_ews_contacts_folder_is_known():
    """contacts muss als bekannter Ordner gelten – sonst wird daraus eine ungültige FolderId (ErrorInvalidIdMalformed)."""
    E = _pkg("ews")
    assert "contacts" in E.DISTINGUISHED
    assert E.folder_ref("contacts") == '<t:DistinguishedFolderId Id="contacts"/>'
    assert E.folder_ref("kontakte") == '<t:DistinguishedFolderId Id="contacts"/>'


def test_ews_mail_and_contacts_use_default_shape():
    """IsRead, From und die Empfängerlisten gibt es bei BaseShape=IdOnly nicht – Exchange antwortet mit HTTP 500."""
    E = _pkg("ews")
    for body in (E.find_messages("inbox", None, None, None, False, 5), E.find_contacts(5)):
        assert "<t:BaseShape>Default</t:BaseShape>" in body
        assert "<t:BaseShape>IdOnly</t:BaseShape>" not in body


def test_ews_raw_is_not_truncated():
    """Die Antwort wird vollständig behalten – gekürzt fehlten bei vielen Ordnern die hinteren Einträge."""
    import pathlib as _p

    src = _p.Path("custom_components/llmitmir/ews.py").read_text()
    assert 'out["raw"] = text' in src
    assert 'text[:4000]' not in src


def test_ews_plain_date_is_local_midnight():
    """Ein reines Datum ist ein Kalendertag in der Ortszeit – sonst landet ein ganztägiger Termin einen Tag zu früh."""
    E = _pkg("ews")
    dt = E._utc("2026-11-24", None)
    assert (dt.year, dt.month, dt.day, dt.hour) == (2026, 11, 24, 0)
    assert dt.utcoffset().total_seconds() in (3600, 7200)  # Ortszeit, nicht UTC
    # in UTC ist das der Vortag 23:00 – genau das erwartet CalendarView
    assert E.iso("2026-11-24") == "2026-11-23T23:00:00Z"


def test_ews_all_day_span():
    """Ganztägig: Ende genau einen Tag nach dem Start."""
    import pathlib as _p
    from datetime import datetime, timedelta, timezone

    src = _p.Path("custom_components/llmitmir/tools/ews.py").read_text()
    start, end = src.index("def _all_day_span("), src.index("def _shape(")
    ns = {"datetime": datetime, "timedelta": timedelta, "timezone": timezone}
    exec(src[start:end], ns)
    span = ns["_all_day_span"]
    assert span("2026-11-24T00:00:00+01:00", "2026-11-25T00:00:00+01:00") == (
        "2026-11-24T00:00:00+01:00", "2026-11-25T00:00:00+01:00")
    # Ende am selben Tag wird auf den Folgetag gesetzt
    assert span("2026-11-24T00:00:00+01:00", "2026-11-24T00:00:00+01:00")[1] == "2026-11-25T00:00:00+01:00"
    # Ende vor dem Start ebenfalls
    assert span("2026-11-24T00:00:00+01:00", "2026-11-20T00:00:00+01:00")[1] == "2026-11-25T00:00:00+01:00"


def test_ews_when_has_colon_in_offset():
    """Exchange lehnt +0100 ab (ErrorInvalidValueForProperty) – der Offset braucht einen Doppelpunkt."""
    import pathlib as _p
    from datetime import datetime, timedelta, timezone

    src = _p.Path("custom_components/llmitmir/tools/ews.py").read_text()
    start, end = src.index("def _when("), src.index("def _all_day_span(")
    ns = {"datetime": datetime, "timedelta": timedelta, "timezone": timezone,
          "_tz": lambda: timezone(timedelta(hours=1))}
    exec(src[start:end], ns)
    out = ns["_when"]("2026-11-24T10:00")
    assert out == "2026-11-24T10:00:00+01:00"
    assert "+0100" not in out


def test_ews_mail_fields_use_the_names_the_server_accepts():
    """Der GWDG-Exchange nimmt Lesestatus, Absender und Empfaenger nur unter message:, den Rest unter item:."""
    E = _pkg("ews")
    for f in ("message:IsRead", "message:From", "message:ToRecipients", "message:CcRecipients"):
        assert f in E.MAIL_FIELDS
    for f in ("item:Subject", "item:Size", "item:ItemClass", "item:DateTimeReceived"):
        assert f in E.MAIL_FIELDS
    # die abgelehnten Schreibweisen duerfen nicht mehr vorkommen
    for f in ("item:IsRead", "item:From", "item:ToRecipients", "item:CcRecipients", "message:Subject"):
        assert f not in E.MAIL_FIELDS


def test_ews_contact_phones_are_indexed():
    """Telefonnummern sind indizierte Felder – contacts:BusinessPhoneNumber lehnt der Server ab."""
    E = _pkg("ews")
    body = E.find_contacts(5)
    assert 'FieldURI="contacts:PhoneNumber" FieldIndex="BusinessPhone"' in body
    assert 'FieldURI="contacts:PhoneNumber" FieldIndex="MobilePhone"' in body
    assert "contacts:BusinessPhoneNumber" not in body
    assert "contacts:MobilePhoneNumber" not in body


def test_ews_contact_parser_reads_indexed_phones():
    """Der Parser liest die Telefonnummern aus den indizierten Feldern."""
    E = _pkg("ews")
    xml = """<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"
      xmlns:m="http://schemas.microsoft.com/exchange/services/2006/messages"
      xmlns:t="http://schemas.microsoft.com/exchange/services/2006/types"><s:Body>
      <m:FindItemResponse><m:ResponseMessages><m:FindItemResponseMessage ResponseClass="Success">
      <m:ResponseCode>NoError</m:ResponseCode><m:RootFolder TotalItemsInView="1">
      <t:Items><t:Contact><t:ItemId Id="AAA=" ChangeKey="CQ=="/><t:DisplayName>Mustermann, Erika</t:DisplayName>
      <t:PhoneNumbers>
        <t:Entry FieldIndex="BusinessPhone">0551 201-1234</t:Entry>
        <t:Entry FieldIndex="MobilePhone">0170 1234567</t:Entry>
      </t:PhoneNumbers></t:Contact></t:Items></m:RootFolder>
      </m:FindItemResponseMessage></m:ResponseMessages></m:FindItemResponse></s:Body></s:Envelope>"""
    items = E.parse(xml)["items"]
    assert items[0]["name"] == "Mustermann, Erika"
    assert items[0]["telefon"] == "0551 201-1234"
    assert items[0]["mobil"] == "0170 1234567"


def test_ews_all_day_sends_time_zone():
    """Ganztägig braucht StartTimeZone/EndTimeZone – sonst liest Exchange die lokale Mitternacht als UTC-Datum."""
    E = _pkg("ews")
    body = E.create_appointment("Test", "2026-11-24T00:00:00+01:00", "2026-11-25T00:00:00+01:00",
                                all_day=True, time_zone="W. Europe Standard Time")
    assert '<t:StartTimeZone Id="W. Europe Standard Time"/>' in body
    assert '<t:EndTimeZone Id="W. Europe Standard Time"/>' in body
    # ohne Zeitzone bleibt der Aufbau wie bisher (keine leeren Elemente)
    plain = E.create_appointment("Test", "2026-11-24T10:00:00+01:00", "2026-11-24T11:00:00+01:00")
    assert "StartTimeZone" not in plain


def test_ews_windows_zone_mapping():
    """Die IANA-Zeitzone wird auf die Windows-ID abgebildet, die Exchange erwartet."""
    import pathlib as _p
    from datetime import datetime, timedelta, timezone
    from zoneinfo import ZoneInfo

    src = _p.Path("custom_components/llmitmir/tools/ews.py").read_text()
    start, end = src.index("_WINDOWS_ZONES = {"), src.index("def _fmt(")
    ns = {"datetime": datetime, "timedelta": timedelta, "timezone": timezone,
          "_tz": lambda: ZoneInfo("Europe/Berlin")}
    exec(src[start:end], ns)
    assert ns["_windows_zone"]() == "W. Europe Standard Time"
    # ein fester Offset hat keinen .key – dann gilt der Standard
    ns["_tz"] = lambda: timezone(timedelta(hours=1))
    assert ns["_windows_zone"]() == "W. Europe Standard Time"


def test_built_message_is_seven_bit_clean():
    """quoted-printable statt 8bit: Umlaute und Euro kamen ueber Exchange sonst zerstoert an."""
    import email
    from email import policy

    MB = _pkg("mailbox")
    text = "Sie ging ausschliesslich an dich.\nUmlaute: \u00e4\u00f6\u00fc\u00df \u00c4\u00d6\u00dc \u20ac \u2013 \u201eAnf\u00fchrung\"\n"
    msg = MB.build_message("erika.mustermann@gwdg.de", "erika.mustermann@gwdg.de", "Test", text)
    raw = bytes(msg)
    body = raw.split(b"\n\n", 1)[1]
    # der transportierte Text ist reines ASCII
    assert all(b < 128 for b in body), body[:200]
    assert b"base64" in raw.lower()
    # und kommt unveraendert wieder heraus
    back = email.message_from_bytes(raw, policy=policy.default)
    assert back.get_content().strip() == text.strip()


def test_ews_update_message_field_names():
    """Beim Schreiben: IsRead nur als message:IsRead, Flag nur als item:Flag (einzeln geprueft)."""
    E = _pkg("ews")
    gelesen = E.update_message("AAA=", "CQ==", gelesen=True)
    assert 'FieldURI="message:IsRead"' in gelesen
    assert 'FieldURI="item:IsRead"' not in gelesen
    markiert = E.update_message("AAA=", "CQ==", markiert=True)
    assert 'FieldURI="item:Flag"' in markiert
    assert 'FieldURI="message:Flag"' not in markiert


def test_ews_unread_filter_uses_message_namespace():
    """Der Ungelesen-Filter nutzt message:IsRead – item:IsRead lehnt der Server ab."""
    E = _pkg("ews")
    body = E.find_messages("inbox", None, None, None, True, 5)
    assert 'FieldURI="message:IsRead"' in body
    assert 'FieldURI="item:IsRead"' not in body


def test_ews_move_resolves_folder_names():
    """Eigene Ordner haben eine FolderId; der Name allein ergibt 'Id is malformed'."""
    E = _pkg("ews")
    # Standardordner bleiben DistinguishedFolderId
    assert E.folder_ref("inbox") == '<t:DistinguishedFolderId Id="inbox"/>'
    # ein eigener Ordner wird als FolderId behandelt
    assert E.folder_ref("AAMkADarchiv=") == '<t:FolderId Id="AAMkADarchiv="/>'
    assert "Archiv" not in E.DISTINGUISHED


def test_mail_fields_default_and_chosen():
    """Ohne Aushandlung gilt die Vorgabe; mit Aushandlung genau die gewaehlten Felder."""
    E = _pkg("ews")
    assert E.mail_fields(None) == E.MAIL_FIELDS
    assert E.mail_fields({}) == E.MAIL_FIELDS
    # eine andere Belegung: alles unter item:
    chosen = {g: v[1] for g, v in E.MAIL_FIELD_GROUPS.items()}
    fields = E.mail_fields(chosen)
    assert "item:IsRead" in fields and "message:IsRead" not in fields
    assert "item:From" in fields and "message:From" not in fields
    # jede Gruppe kommt genau einmal vor
    assert len(fields) == len(E.MAIL_FIELD_GROUPS)


def test_contact_props_phone_variants():
    """Telefonnummern: indiziertes Feld als Vorgabe, eigene Feldnamen als Alternative."""
    E = _pkg("ews")
    default = E.contact_props(None)
    assert 'FieldURI="contacts:PhoneNumber" FieldIndex="BusinessPhone"' in default
    assert 'FieldURI="contacts:PhoneNumber" FieldIndex="MobilePhone"' in default
    # Alternative: eigene Feldnamen
    alt = E.contact_props({"telefon": "contacts:BusinessPhoneNumber", "mobil": "contacts:MobilePhoneNumber",
                           "privat": "contacts:HomePhoneNumber"})
    assert "contacts:BusinessPhoneNumber" in alt
    assert 'FieldIndex="BusinessPhone"' not in alt
    # Anzeigename und E-Mail bleiben in beiden Faellen drin
    for props in (default, alt):
        assert "contacts:DisplayName" in props
        assert 'FieldURI="contacts:EmailAddress" FieldIndex="EmailAddress1"' in props


def test_update_message_accepts_field_choice():
    """UpdateItem nimmt die ausgehandelte Schreibweise an - Vorgabe bleibt message:IsRead / item:Flag."""
    E = _pkg("ews")
    default = E.update_message("AAA=", "CQ==", gelesen=True, markiert=True)
    assert 'FieldURI="message:IsRead"' in default
    assert 'FieldURI="item:Flag"' in default
    # umgekehrte Belegung
    other = E.update_message("AAA=", "CQ==", gelesen=True, markiert=True,
                             fields={"read": "item:IsRead", "flag": "message:Flag"})
    assert 'FieldURI="item:IsRead"' in other
    assert 'FieldURI="message:Flag"' in other


def test_negotiate_mail_fields_against_three_server_schemas():
    """Die Aushandlung findet jedes Schema: GWDG-gemischt, alles item:, alles message:."""
    import asyncio
    import re

    E = _pkg("ews")

    def make_server(accept):
        async def fake_call(session, endpoint, user, pw, body, timeout=30, domain=""):
            fields = [f for f in re.findall(r'FieldURI="([^"]+)"', body) if f.split(":")[0] in ("item", "message")]
            if [f for f in fields if not accept(f)]:
                return {"ok": False, "code": "ErrorInvalidPropertyRequest", "message": "The request is invalid."}
            return {"ok": True, "raw": "<x/>"}
        return fake_call

    def gwdg(f):
        name = f.split(":", 1)[1]
        return f.startswith("message:") if name in ("IsRead", "From", "ToRecipients", "CcRecipients") \
            else f.startswith("item:")

    schemas = {"gwdg": gwdg, "item": lambda f: f.startswith("item:"), "message": lambda f: f.startswith("message:")}
    original = E.call
    try:
        for name, accept in schemas.items():
            E.call = make_server(accept)
            chosen = asyncio.run(E.negotiate_mail_fields(None, "https://x/EWS.asmx", "u", "p"))
            fields = E.mail_fields(chosen)
            assert all(accept(f) for f in fields), (name, fields)
    finally:
        E.call = original


def test_probe_mail_field_has_exactly_one_extra_field():
    """Die Einzelprobe enthaelt genau ein Zusatzfeld - sonst verfaelscht ein zweiter Fehler das Ergebnis."""
    E = _pkg("ews")
    body = E.probe_mail_field("message:IsRead")
    assert body.count("<t:FieldURI") == 1
    assert 'FieldURI="message:IsRead"' in body
    assert "<t:BaseShape>Default</t:BaseShape>" in body


def test_negotiate_contact_phones_against_two_schemas():
    """Telefonnummern: indiziertes Feld und eigene Feldnamen werden beide erkannt."""
    import asyncio
    import re

    E = _pkg("ews")

    def make_server(accept):
        async def fake_call(session, endpoint, user, pw, body, timeout=30, domain=""):
            fields = re.findall(r'FieldURI="([^"]+)"', body)
            if [f for f in fields if not accept(f)]:
                return {"ok": False, "code": "ErrorInvalidPropertyRequest", "message": "invalid"}
            return {"ok": True, "raw": "<x/>"}
        return fake_call

    named = {"contacts:BusinessPhoneNumber", "contacts:MobilePhoneNumber", "contacts:HomePhoneNumber"}
    schemas = {"indiziert": lambda f: f not in named, "eigene Namen": lambda f: f != "contacts:PhoneNumber"}
    original = E.call
    try:
        for name, accept in schemas.items():
            E.call = make_server(accept)
            chosen = asyncio.run(E.negotiate_contact_phones(None, "https://x/EWS.asmx", "u", "p"))
            fields = re.findall(r'FieldURI="([^"]+)"', E.contact_props(chosen))
            assert all(accept(f) for f in fields), (name, fields)
    finally:
        E.call = original


def test_probe_contact_phone_has_exactly_one_extra_field():
    """Die Einzelprobe fuer Telefonfelder enthaelt genau ein Zusatzfeld."""
    E = _pkg("ews")
    indexed = E.probe_contact_phone("contacts:PhoneNumber#BusinessPhone")
    assert indexed.count("<t:IndexedFieldURI") == 1
    assert 'FieldIndex="BusinessPhone"' in indexed
    named = E.probe_contact_phone("contacts:BusinessPhoneNumber")
    assert named.count("<t:FieldURI") == 1
    assert "contacts:BusinessPhoneNumber" in named


def test_negotiate_update_fields_against_two_schemas():
    """Beim Aendern: IsRead/Flag werden in beiden Schreibweisen erkannt."""
    import asyncio
    import re

    E = _pkg("ews")

    def make_server(accept):
        async def fake_call(session, endpoint, user, pw, body, timeout=30, domain=""):
            fields = re.findall(r'FieldURI="([^"]+)"', body)
            if [f for f in fields if not accept(f)]:
                return {"ok": False, "code": "ErrorInvalidPropertyRequest", "message": "invalid"}
            return {"ok": True, "raw": "<x/>"}
        return fake_call

    schemas = {
        "gwdg": lambda f: f.startswith("message:") if f.endswith("IsRead") else f.startswith("item:"),
        "umgekehrt": lambda f: f.startswith("item:") if f.endswith("IsRead") else f.startswith("message:"),
    }
    original = E.call
    try:
        for name, accept in schemas.items():
            E.call = make_server(accept)
            chosen = asyncio.run(E.negotiate_update_fields(None, "https://x/EWS.asmx", "u", "p", "AAA=", "CQ=="))
            body = E.update_message("AAA=", "CQ==", gelesen=True, markiert=True, fields=chosen)
            fields = re.findall(r'FieldURI="([^"]+)"', body)
            assert all(accept(f) for f in fields), (name, fields)
    finally:
        E.call = original


def test_negotiate_update_fields_skips_when_known():
    """Ist die Belegung schon bekannt, wird die Nachricht nicht angefasst (ChangeKey bleibt gueltig)."""
    import asyncio

    E = _pkg("ews")
    calls = []

    async def fake_call(session, endpoint, user, pw, body, timeout=30, domain=""):
        calls.append(body)
        return {"ok": True, "raw": "<x/>"}

    original = E.call
    try:
        E.call = fake_call
        known = {"read": "message:IsRead", "flag": "item:Flag"}
        chosen = asyncio.run(E.negotiate_update_fields(None, "https://x/EWS.asmx", "u", "p", "AAA=", "CQ==",
                                                       known=known))
        assert chosen == known
        assert calls == [], "keine Anfrage noetig, wenn alles bekannt ist"
    finally:
        E.call = original


def test_negotiate_mail_fields_and_phones_skip_when_known():
    """Gemerkte Belegung = keine Probe-Anfrage (früher 11 bzw. 3 vor jeder Suche); force prüft neu."""
    import asyncio

    E = _pkg("ews")
    calls = []

    async def fake_call(session, endpoint, user, pw, body, timeout=30, domain=""):
        calls.append(body)
        return {"ok": True, "raw": "<x/>"}

    mail_known = {g: v[0] for g, v in E.MAIL_FIELD_GROUPS.items()}
    phone_known = {k: v[0] for k, v in E.CONTACT_PHONE_VARIANTS.items()}
    original = E.call
    try:
        E.call = fake_call
        assert asyncio.run(E.negotiate_mail_fields(None, "https://x/EWS.asmx", "u", "p", known=mail_known)) == mail_known
        assert asyncio.run(E.negotiate_contact_phones(None, "https://x/EWS.asmx", "u", "p", known=phone_known)) \
            == phone_known
        assert calls == []
        # unvollständig gemerkt (eine Gruppe fehlt) → Aushandlung läuft
        partial = dict(mail_known)
        partial.pop("cc")
        asyncio.run(E.negotiate_mail_fields(None, "https://x/EWS.asmx", "u", "p", known=partial))
        assert len(calls) == len(E.MAIL_FIELD_GROUPS)
        # force: trotz vollständiger Belegung neu prüfen
        calls.clear()
        asyncio.run(E.negotiate_mail_fields(None, "https://x/EWS.asmx", "u", "p", known=mail_known, force=True))
        assert len(calls) == len(E.MAIL_FIELD_GROUPS)
    finally:
        E.call = original


def test_negotiate_stops_when_exchange_is_busy():
    """Drosselung ist kein Hinweis auf eine falsche Schreibweise: abbrechen, nichts Falsches merken."""
    import asyncio

    E = _pkg("ews")
    calls = []

    async def busy(session, endpoint, user, pw, body, timeout=30, domain=""):
        calls.append(body)
        raise E.EwsBusy("ErrorServerBusy", wait=200)

    original = E.call
    try:
        E.call = busy
        for run in (lambda: E.negotiate_mail_fields(None, "https://x/EWS.asmx", "u", "p"),
                    lambda: E.negotiate_contact_phones(None, "https://x/EWS.asmx", "u", "p"),
                    lambda: E.negotiate_update_fields(None, "https://x/EWS.asmx", "u", "p", "AAA=", "CQ==")):
            calls.clear()
            with pytest.raises(E.EwsBusy):
                asyncio.run(run())
            assert len(calls) == 1, "nach der ersten Drosselung keine weitere Probe"
    finally:
        E.call = original


def test_find_messages_follows_the_schema_order():
    """FindItem: Restriction steht vor SortOrder – sonst lehnt Exchange die Suche als ungültig ab."""
    E = _pkg("ews")
    body = E.find_messages("inbox", suche="Haushalt", von="2026-11-01")
    assert body.index("<m:IndexedPageItemView") < body.index("<m:Restriction>") < body.index("<m:SortOrder>") \
        < body.index("<m:ParentFolderIds>")


def test_field_error_and_backoff_parsing():
    E = _pkg("ews")
    assert E.field_error("HTTP 500: Exchange meldet einen Serverfehler – The request is invalid.")
    assert E.field_error("Nachrichten lesen fehlgeschlagen: ErrorInvalidPropertyRequest")
    assert not E.field_error("ErrorServerBusy: Exchange bremst gerade")
    assert not E.field_error("HTTP 401: Exchange hat Benutzername oder Passwort abgelehnt")
    fault = ('<s:Fault><detail><e:ResponseCode>ErrorServerBusy</e:ResponseCode><t:MessageXml>'
             '<t:Value Name="BackOffMilliseconds">213631</t:Value></t:MessageXml></detail></s:Fault>')
    assert E.backoff_seconds(fault) == pytest.approx(213.631)
    assert E.backoff_seconds(fault.replace("213631", "0")) is None
    assert E.backoff_seconds("<x/>") is None


def _ews_fake_server(E, replies):
    """Ersatz für ews._post ohne Anmeldung: gibt der Reihe nach (status, body) zurück und zählt mit."""
    seen = []

    async def fake_post(session, endpoint, payload, headers, auth, timeout):
        seen.append(payload)
        status, body = replies[min(len(seen), len(replies)) - 1]
        return status, body.encode(), {}

    return fake_post, seen


BUSY_FAULT = ('<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body><s:Fault>'
              '<faultcode>a:ErrorServerBusy</faultcode><faultstring>The server cannot service this request right '
              'now. Try again later.</faultstring><detail><e:ResponseCode xmlns:e="x">ErrorServerBusy</e:ResponseCode>'
              '<t:MessageXml xmlns:t="y"><t:Value Name="BackOffMilliseconds">{ms}</t:Value></t:MessageXml>'
              '</detail></s:Fault></s:Body></s:Envelope>')
OK_REPLY = "<ok><ResponseCode>NoError</ResponseCode></ok>"


def test_ews_call_waits_on_short_backoff_and_retries(monkeypatch):
    """Kurze Wartezeit: abwarten, einmal neu – das Werkzeug merkt nichts davon."""
    import asyncio

    E = _pkg("ews")
    E._takt().reset()
    waits = []

    async def fake_sleep(seconds):
        waits.append(seconds)

    fake_post, seen = _ews_fake_server(E, [(500, BUSY_FAULT.format(ms=2000)), (200, OK_REPLY)])
    monkeypatch.setattr(E, "_post", fake_post)
    monkeypatch.setattr(E, "_sleep", fake_sleep)
    out = asyncio.run(E.call(None, "https://kurz/EWS/Exchange.asmx", "", "", "<x/>"))
    assert out["ok"] is True and len(seen) == 2 and waits == [2.0]
    assert E.blocked_for("https://kurz/EWS/Exchange.asmx", "") == 0


def test_ews_call_blocks_the_account_on_long_backoff(monkeypatch):
    """Lange Wartezeit: sofort melden und das Konto sperren – weitere Aufrufe gehen nicht an den Server."""
    import asyncio

    E = _pkg("ews")
    E._takt().reset()
    waits = []

    async def fake_sleep(seconds):
        waits.append(seconds)

    fake_post, seen = _ews_fake_server(E, [(500, BUSY_FAULT.format(ms=240000))])
    monkeypatch.setattr(E, "_post", fake_post)
    monkeypatch.setattr(E, "_sleep", fake_sleep)
    with pytest.raises(E.EwsBusy) as err:
        asyncio.run(E.call(None, "https://lang/EWS/Exchange.asmx", "", "", "<x/>"))
    assert "Nicht erneut versuchen" in str(err.value) and waits == [] and len(seen) == 1
    assert E.blocked_for("https://lang/EWS/Exchange.asmx", "") > 200
    with pytest.raises(E.EwsBusy):
        asyncio.run(E.call(None, "https://lang/EWS/Exchange.asmx", "", "", "<x/>"))
    assert len(seen) == 1, "während der Sperre keine Anfrage an den Server"
    # andere Konten bleiben frei
    fake_post2, seen2 = _ews_fake_server(E, [(200, OK_REPLY)])
    monkeypatch.setattr(E, "_post", fake_post2)
    assert asyncio.run(E.call(None, "https://lang/EWS/Exchange.asmx", "andere", "", "<x/>"))["ok"] is not None
    E._takt().reset()


def test_ews_call_busy_without_time_and_as_response_message(monkeypatch):
    """HTTP 503 ohne Zeitangabe und ErrorServerBusy in einer ResponseMessage (HTTP 200) gelten als Drosselung."""
    import asyncio

    E = _pkg("ews")
    E._takt().reset()
    waits = []

    async def fake_sleep(seconds):
        waits.append(seconds)

    monkeypatch.setattr(E, "_sleep", fake_sleep)
    fake_post, seen = _ews_fake_server(E, [(503, ""), (503, "")])
    monkeypatch.setattr(E, "_post", fake_post)
    with pytest.raises(E.EwsBusy):
        asyncio.run(E.call(None, "https://503/EWS/Exchange.asmx", "", "", "<x/>"))
    assert waits == [E.UNKNOWN_WAIT] and len(seen) == 2
    assert E.blocked_for("https://503/EWS/Exchange.asmx", "") > E.DEFAULT_BLOCK - 5

    msg = ('<m:FindItemResponseMessage xmlns:m="m" ResponseClass="Error"><m:MessageText>busy</m:MessageText>'
           '<m:ResponseCode>ErrorServerBusy</m:ResponseCode></m:FindItemResponseMessage>')
    fake_post, seen = _ews_fake_server(E, [(200, msg), (200, OK_REPLY)])
    monkeypatch.setattr(E, "_post", fake_post)
    assert asyncio.run(E.call(None, "https://200/EWS/Exchange.asmx", "", "", "<x/>"))["ok"] is True
    assert len(seen) == 2
    E._takt().reset()


def test_ews_call_remembers_that_the_server_wants_ntlm(monkeypatch):
    """Nach dem ersten Mal geht es gleich mit NTLM los: 2 statt 3 HTTP-Anfragen je Aufruf."""
    import asyncio
    import base64
    import struct

    E = _pkg("ews")
    endpoint = "https://ntlm-merken/EWS/Exchange.asmx"
    E._NTLM_ONLY.discard(endpoint)
    ti = bytes.fromhex("02000c0044006f006d00610069006e0000000000")
    t2 = (b"NTLMSSP\x00" + struct.pack("<I", 2) + struct.pack("<HHI", 0, 0, 48)
          + struct.pack("<I", 0xA2898205) + bytes.fromhex("1122334455667788") + b"\x00" * 8
          + struct.pack("<HHI", len(ti), len(ti), 48) + ti)

    class Headers(dict):
        def __init__(self, pairs):
            super().__init__()
            self._pairs = pairs

        def getall(self, key, default=None):
            return [v for k, v in self._pairs if k.lower() == key.lower()] or (default or [])

    seen = []

    async def fake_post(session, endpoint, payload, headers, auth, timeout):
        kind = "basic" if auth else headers.get("Authorization", "")[:4]
        seen.append(kind)
        if auth:
            return 401, b"", Headers([("WWW-Authenticate", "Negotiate"), ("WWW-Authenticate", "NTLM")])
        msg = base64.b64decode(headers["Authorization"][5:])
        if struct.unpack("<I", msg[8:12])[0] == 1:
            return 401, b"", Headers([("WWW-Authenticate", "NTLM " + base64.b64encode(t2).decode())])
        return 200, OK_REPLY.encode(), Headers([])

    monkeypatch.setattr(E, "_post", fake_post)
    asyncio.run(E.call(None, endpoint, "a@x.de", "pw", "<x/>"))
    assert seen == ["basic", "NTLM", "NTLM"]
    seen.clear()
    asyncio.run(E.call(None, endpoint, "a@x.de", "pw", "<x/>"))
    assert seen == ["NTLM", "NTLM"]
    E._NTLM_ONLY.discard(endpoint)


def test_mail_list_renegotiates_only_after_a_field_error():
    """mail_list: gemerkte Felder ohne Probe; lehnt der Server ein Feld ab, einmal neu aushandeln und wiederholen."""
    import asyncio
    import types

    E = _pkg("ews")
    EW = _pkg("tools.mail_ews")
    good = {g: v[0] for g, v in E.MAIL_FIELD_GROUPS.items()}
    stale = dict(good, read="item:IsRead")  # falsch gemerkt, z. B. unter Drosselung

    class Store:
        def __init__(self, fields):
            self.data = {"k": dict(fields)}

        def fields(self, key):
            return dict(self.data.get("k") or {})

        def remember(self, key, fields):
            self.data["k"] = dict(fields)

        async def async_save(self):
            pass

    probes, finds = [], []

    async def fake_e_call(session, endpoint, user, pw, body, timeout=30, domain=""):
        probes.append(body)
        return {"ok": "item:IsRead" not in body, "code": "ErrorInvalidPropertyRequest", "raw": "<x/>"}

    async def fake_call(ctx, cred, body):
        finds.append(body)
        if "item:IsRead" in body:
            raise EW.MailEwsError("HTTP 500: Exchange meldet einen Serverfehler – The request is invalid.")
        return {"ok": True, "total": 0, "raw": "<x/>"}

    cred = {"type": "ews", "fields": {"url": "https://x/EWS/Exchange.asmx", "username": "u", "password": "p"}}
    orig_e, orig_ew = E.call, EW.call
    try:
        E.call, EW.call = fake_e_call, fake_call
        _pkg("ewscache").reset()
        ctx = types.SimpleNamespace(session=None, manager=types.SimpleNamespace(ews=Store(good)))
        asyncio.run(EW.list_messages(ctx, cred, {"ordner": "inbox"}))
        assert probes == [] and len(finds) == 1, "gemerkte Felder: eine Anfrage, keine Probe"

        finds.clear()
        _pkg("ewscache").reset()  # sonst käme die zweite Liste aus dem Zwischenspeicher
        ctx.manager.ews = Store(stale)
        asyncio.run(EW.list_messages(ctx, cred, {"ordner": "inbox"}))
        assert len(finds) == 2 and probes, "abgelehnt → neu ausgehandelt → wiederholt"
        assert ctx.manager.ews.data["k"]["read"] == "message:IsRead"
    finally:
        E.call, EW.call = orig_e, orig_ew


# ------------------------------------------------------------------ Sprachgespräch (voice.py)
voice = load("voice")


def test_voice_turn_follows_last_user_message():
    """Der Sprach-Hinweis gilt, solange die letzte Nachricht der Person gesprochen war."""
    spoken = {"role": "user", "content": "Wie wird das Wetter?", "voice": True}
    typed = {"role": "user", "content": "Und morgen?"}
    assert not voice.is_voice_turn(None)
    assert not voice.is_voice_turn([])
    assert voice.is_voice_turn([spoken])
    # Werkzeug- und Modellnachrichten nach der gesprochenen Frage aendern nichts (mehrere Schritte eines Laufs)
    assert voice.is_voice_turn([typed, {"role": "assistant", "content": "…"}, spoken,
                                {"role": "assistant", "content": "", "tool_calls": [{"id": "t"}]},
                                {"role": "tool", "content": "sonnig"}])
    # tippt die Person im selben Chat weiter, gilt wieder die normale Schreibweise
    assert not voice.is_voice_turn([spoken, {"role": "assistant", "content": "Sonnig."}, typed])


def test_voice_remembers_permission_for_the_conversation():
    """Im Sprachgespraech gilt eine Erlaubnis fuer den Rest des Gespraechs – nicht fuer getippte Chats."""
    spoken = {"role": "user", "content": "Mach das Licht an.", "voice": True}
    typed = {"role": "user", "content": "Mach das Licht an."}
    chat = {"messages": [spoken]}
    assert not voice.allowed(chat, "ha_service")
    assert voice.remember(chat, "ha_service") is True
    assert voice.allowed(chat, "ha_service")
    assert voice.remember(chat, "ha_service") is False, "nur einmal merken"
    assert not voice.allowed(chat, "dav_write")
    # Werkzeuggruppen genauso
    assert voice.remember_group(chat, "dav") is True
    assert voice.group_allowed(chat, "dav")
    assert not voice.group_allowed(chat, "mail")
    # getippt: nichts gemerkt, also weiterhin jede Aktion einzeln fragen
    typed_chat = {"messages": [typed]}
    assert voice.remember(typed_chat, "ha_service") is False
    assert not voice.allowed(typed_chat, "ha_service")
    assert "voice_allowed" not in typed_chat


def test_voice_prompt_asks_for_speakable_answers():
    p = voice.VOICE_PROMPT
    assert p.startswith("## Sprachgespräch")
    for word in ("vorgelesen", "Kein Markdown", "Tabellen", "Links", "Hörfehler", "Freigabe", "ohne Ankündigung",
                 "vierzig", "frag kurz zurück", "skill_save", "Stopp", "kürzesten Weg"):
        assert word in p, word


def test_selfdoc_mentions_voice():
    """Die Ansicht heisst seit 0.28.0 „Gespraech“; der alte Name steht nur noch als Hinweis dabei."""
    assert "**Gespräch**" in selfdoc.ABOUT
    assert "**Sprechen**" not in selfdoc.ABOUT


speech = load("speech")


def test_speech_voices_are_german_and_fixed():
    """Drei feste Stimmen: Roboterstimme als Standard, die tiefere maennliche Stimme und eine weibliche."""
    assert speech.DEFAULT_VOICE == "robot"
    assert set(speech.VOICES) == {"robot", "conrad", "tanja"}
    robot, conrad, tanja = speech.VOICES["robot"], speech.VOICES["conrad"], speech.VOICES["tanja"]
    assert robot["voice"] == "de-DE-KillianNeural" and robot["effect"] is True
    assert conrad["voice"] == "de-DE-ConradNeural" and conrad["effect"] is False
    # die weibliche Stimme klingt natuerlich: keine Klangbearbeitung
    assert tanja["voice"] == "de-DE-TanjaNeural" and tanja["effect"] is False
    assert tanja["label"] == "Weibliche Stimme"
    assert conrad["label"] == "Männliche Stimme"
    # die Roboterstimme ist hoeher (neutraler) als die tiefe Erzaehlerstimme
    assert int(robot["pitch"].rstrip("Hz")) > int(conrad["pitch"].rstrip("Hz"))
    assert speech.supports("de") and speech.supports("de-DE") and speech.supports(None)
    assert not speech.supports("en")
    # unbekannte Namen fallen auf den Standard zurueck
    assert speech.voice_id(None) == "robot" and speech.voice_id("conrad") == "conrad"
    assert speech.voice_id("tanja") == "tanja"
    assert speech.voice_id("quatsch") == "robot"


def test_speech_info_and_cache():
    info = speech.info()
    assert info["default"] == "robot" and info["languages"] == ["de"]
    assert [v["id"] for v in info["voices"]] == ["robot", "conrad", "tanja"]
    assert set(info) >= {"available", "default", "voices", "languages"}
    speech.clear_cache()
    assert speech.cached("Hallo") is None
    speech._remember(speech._key("Hallo", "robot"), b"mp3")
    assert speech.cached("Hallo") == b"mp3"
    assert speech.cached("Hallo", "robot") == b"mp3"
    # je Stimme ein eigener Eintrag: Conrad klingt anders und wird nicht mitgeliefert
    assert speech.cached("Hallo", "conrad") is None
    assert speech.cached("Hallo!") is None
    # der Zwischenspeicher waechst nicht unbegrenzt
    for i in range(speech.CACHE_MAX + 20):
        speech._remember(speech._key(f"Satz {i}", "robot"), b"x")
    assert len(speech._cache) == speech.CACHE_MAX
    speech.clear_cache()


def test_speech_rejects_empty_and_foreign_language():
    import asyncio
    import pytest as _pytest
    with _pytest.raises(ValueError):
        asyncio.run(speech.synthesize("   "))
    with _pytest.raises(ValueError):
        asyncio.run(speech.synthesize("Hello", "en"))


def test_voice_amend_takes_back_only_what_nobody_heard():
    """Nachsatz im Sprachgespraech: erste Haelfte zuruecknehmen, solange noch kein Werkzeug lief."""
    typed = {"role": "user", "content": "Hallo"}
    spoken = {"role": "user", "content": "Wie wird das Wetter morgen?", "voice": True}
    answer = {"role": "assistant", "content": "Sonnig."}
    # direkt nach der gesprochenen Nachricht, auch mit angefangenem Antworttext
    assert voice.amend_cut([typed, answer, spoken]) == 2
    assert voice.amend_cut([typed, answer, spoken, {"role": "assistant", "content": "Morgen wird"}]) == 2
    # ein Werkzeug wurde schon benutzt: nichts zuruecknehmen, der Nachsatz wird eine eigene Nachricht
    assert voice.amend_cut([spoken, {"role": "assistant", "content": "", "tool_calls": [{"id": "t"}]},
                            {"role": "tool", "content": "sonnig"}]) is None
    assert voice.amend_cut([spoken, {"role": "assistant", "content": "", "error": "kaputt"}]) is None
    # getippte Nachrichten und solche mit Anhang bleiben, wie sie sind
    assert voice.amend_cut([typed]) is None
    assert voice.amend_cut([dict(spoken, attachments=["a.pdf"])]) is None
    assert voice.amend_cut([]) is None and voice.amend_cut(None) is None


def test_voice_merge_joins_both_halves():
    assert voice.merge("Wie wird das Wetter morgen?", "Und übermorgen?") == "Wie wird das Wetter morgen? Und übermorgen?"
    # mitten im Satz abgebrochen: das Abbruchzeichen faellt weg, Gross- und Kleinschreibung bleibt (Nomen!)
    assert voice.merge("Schalte das Licht im…", "Wohnzimmer aus.") == "Schalte das Licht im Wohnzimmer aus."
    assert voice.merge("Ich brauche einen Termin am,", "Dienstag um zehn.") == "Ich brauche einen Termin am Dienstag um zehn."
    assert voice.merge("Erinnere mich an...", "den Zahnarzt") == "Erinnere mich an den Zahnarzt"
    assert voice.merge("", "Hallo") == "Hallo" and voice.merge("Hallo", " ") == "Hallo"


def test_voice_name_and_prompt():
    assert voice.clean_name("  Robo! ") == "Robo"
    assert voice.clean_name("Herr Schmidt der Dritte") == "Herr Schmidt"
    assert voice.clean_name("123") == "" and voice.clean_name(None) == ""
    # Floskeln gehoeren nicht zum Namen – sonst hiesse der Roboter je nach Weg anders
    assert voice.clean_name("Nenn mich einfach Kalle") == "Kalle"
    assert voice.clean_name("Ich nenne dich Kalle.") == "Kalle"
    assert voice.clean_name("Du heißt jetzt Kalle") == "Kalle"
    assert voice.clean_name("Sag einfach Kalle") == "Kalle"
    assert voice.clean_name("egal") == "" and voice.clean_name("Weiß nicht") == ""
    assert voice.voice_prompt("") == voice.VOICE_PROMPT
    assert "„Robo“" in voice.voice_prompt("Robo") and voice.voice_prompt("Robo").startswith(voice.VOICE_PROMPT)


def test_voice_model_prefers_fast_models_that_can_use_tools():
    """Gespraech: Tempo vor Tiefe – aber nur Modelle, die Werkzeuge zuverlaessig bedienen."""
    ids = ["glm-5.3", "qwen3.6-35b-a3b", "meta-llama-3.1-8b-instruct", "qwen3.5-397b-a17b", "glm-5.3-flash"]
    lst = [{"id": i, "status": "ready", "demand": 0} for i in ids]
    # ohne Messung: kleine aktive Groesse schlaegt das grosse Modell; das 8B-Modell faellt wegen der Werkzeuge raus
    first = ms.pick_voice(lst)
    assert first in ("qwen3.6-35b-a3b", "glm-5.3-flash", "qwen3.5-397b-a17b") and first != "glm-5.3"
    assert "meta-llama-3.1-8b-instruct" not in [m["id"] for m in ms.voice_candidates(lst)]
    # Messungen entscheiden: ein Modell, das erst nach 9 s antwortet, verliert gegen eines mit 0,8 s
    slow_fast = {first: (9.0, 5), "glm-5.3": (0.8, 5)}
    assert ms.pick_voice(lst, slow_fast) != first
    # ausgeschlossene Modelle (gerade haengengeblieben) werden uebersprungen
    assert ms.pick_voice(lst, exclude=[first]) != first
    # Tempo aus der Messung faellt mit der Wartezeit; eine Denkphase kostet in der Schaetzung
    assert ms.speed_measured(0.5) > ms.speed_measured(2) > ms.speed_measured(8) > ms.speed_measured(30)
    plain = {"id": "qwen3.6-35b-a3b", "output": ["text"]}
    assert ms.speed_estimate(plain) > ms.speed_estimate(dict(plain, output=["text", "thought"]))
    # ueberlastet: ein sonst schnelles Modell faellt zurueck
    busy = [dict(m, demand=5) if m["id"] == first else m for m in lst]
    assert ms.pick_voice(busy) != first


# ---------------------------------------------------------------- Freigabe aufs Handy (F6)
def test_permission_push_always_when_needed():
    """Eine wartende Freigabe meldet sich immer – ein offenes Panel irgendwo unterdrueckt sie nicht mehr."""
    info = {"tool": "shell", "label": "Befehl ausführen", "args": {"befehl": "ls -la"}}
    assert permnote.should_notify({}, info) is True                 # Standard: an
    assert permnote.should_notify({"permission_push": True}, info) is True
    assert permnote.should_notify({"permission_push": False}, info) is False   # ausdrueckliche Abwahl
    assert permnote.should_notify({}, None) is False                # nichts zu melden
    # die Signatur kennt kein "watching" mehr: ein Panel-Zustand laesst sich gar nicht mehr uebergeben
    assert "watching" not in inspect.signature(permnote.should_notify).parameters


def test_permission_push_text_names_the_command():
    """Der Text nennt Chat und Befehl – ohne Öffnen des Chats entscheidbar."""
    info = {"tool": "shell", "label": "Befehl ausführen", "args": {"befehl": "cd /workspace\nrm -rf alt"}}
    title, text = permnote.message(info, "Nebenkosten")
    assert title == "Nebenkosten"
    assert "Befehl ausführen" in text and "cd /workspace" in text and "rm -rf alt" in text
    # einfache Ansicht: ein Satz in Alltagssprache
    _, simple = permnote.message(info, "Nebenkosten", simple=True)
    assert simple.startswith("Ich brauche deine Erlaubnis") and "cd /workspace" in simple
    # ohne Chat-Titel bleibt ein sprechender Titel
    assert permnote.message(info, "")[0] == permnote.TITLE
    # ein Dienst wird als domain.service genannt, wenn kein Argument passt
    _, svc = permnote.message({"label": "Dienst", "args": {"domain": "light", "service": "turn_on"}}, "Licht")
    assert "light.turn_on" in svc
    # Kennung je Chat: eine neue Freigabe ersetzt die alte Meldung
    assert permnote.tag("abc") == permnote.tag("abc") != permnote.tag("xyz")


# Volltextsuche (F8): jetzt globale Suche, siehe tests/test_search.py


# ---------------------------------------------------------------- Word und Excel im Betrachter (F10)
def _docx(paragraphs, table=None):
    import io
    import zipfile
    W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    body = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs)
    if table:
        rows = "".join("<w:tr>" + "".join(f"<w:tc><w:p><w:r><w:t>{c}</w:t></w:r></w:p></w:tc>" for c in row) + "</w:tr>"
                       for row in table)
        body += f"<w:tbl>{rows}</w:tbl>"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", f'<?xml version="1.0"?><w:document {W}><w:body>{body}</w:body></w:document>')
    return buf.getvalue()


def _xlsx(rows, shared):
    import io
    import zipfile
    S = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    R = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    wb = f'<workbook {S} {R}><sheets><sheet name="Belege" sheetId="1" r:id="rId1"/></sheets></workbook>'
    rels = ('<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>')
    sst = f'<sst {S}>' + "".join(f"<si><t>{t}</t></si>" for t in shared) + "</sst>"
    # Zeichenketten sind Verweise in die Tabelle der geteilten Zeichenketten, Zahlen stehen direkt in der Zelle
    cells = "".join(f'<row r="{i + 1}">' + "".join(
        f'<c r="{chr(65 + j)}{i + 1}"' + (' t="s"' if isinstance(v, str) else "") +
        f'><v>{shared.index(v) if isinstance(v, str) else v}</v></c>'
        for j, v in enumerate(row)) + "</row>" for i, row in enumerate(rows))
    sh = f'<worksheet {S}><sheetData>{cells}</sheetData></worksheet>'
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("xl/workbook.xml", wb)
        z.writestr("xl/_rels/workbook.xml.rels", rels)
        z.writestr("xl/sharedStrings.xml", sst)
        z.writestr("xl/worksheets/sheet1.xml", sh)
    return buf.getvalue()


def test_docx_preview_keeps_text_and_tables():
    """Word: Absätze und Tabellen werden lesbar, Markup aus der Datei wird maskiert."""
    html = docpreview.docx_html(_docx(["Anschreiben", "Betrag: 412,80 &amp; mehr"], [["Menge", "Preis"], ["2", "9,90"]]))
    assert "<p>Anschreiben</p>" in html and "412,80 &amp; mehr" in html
    assert "<table>" in html and "<td>Menge</td>" in html and "<td>9,90</td>" in html
    # ein Skript in der Datei wird zu Text, nicht zu Markup
    evil = docpreview.docx_html(_docx(["&lt;script&gt;alert(1)&lt;/script&gt;"]))
    assert "<script>" not in evil and "&lt;script&gt;" in evil


def test_xlsx_preview_reads_shared_strings_and_numbers():
    """Excel: geteilte Zeichenketten und Zahlen landen in der Tabelle, Blattname als Überschrift."""
    html = docpreview.xlsx_html(_xlsx([["Datum", "Betrag"], [45123, 412.8]], ["Datum", "Betrag"]))
    assert "<h3>Belege</h3>" in html
    assert "<td>Datum</td>" in html and "<td>Betrag</td>" in html
    assert "<td>45123</td>" in html and "<td>412.8</td>" in html


def test_doc_preview_only_for_word_and_excel():
    """Andere Dateitypen bleiben beim Herunterladen."""
    assert docpreview.to_html("a.pdf", b"x") is None
    assert docpreview.to_html("a.txt", b"x") is None
    assert docpreview.to_html("a.docx", _docx(["hallo"])) is not None


# ---------------------------------------------------------------- Teilaufgaben (Unterchats)
def _tree_index():
    return {
        "h": {"id": "h", "kind": "chat", "created": 10, "updated": 100},
        "s2": {"id": "s2", "kind": "chat", "parent_id": "h", "created": 30, "updated": 400},
        "s1": {"id": "s1", "kind": "chat", "parent_id": "h", "created": 20, "updated": 150},
        "x": {"id": "x", "kind": "cowork", "created": 5, "updated": 50},
    }


def test_subchats_tree_and_order():
    idx = _tree_index()
    assert subchats.children(idx, "h") == ["s1", "s2"]
    assert subchats.children(idx, "x") == []
    # Unterchats zuerst, damit beim Löschen nichts verwaist
    assert subchats.tree(idx, "h") == ["s1", "s2", "h"]
    assert subchats.last_used(idx, "h") == 400
    assert subchats.root_id(idx["s1"]) == "h" and subchats.root_id(idx["h"]) == "h"
    assert subchats.is_sub(idx["s1"]) and not subchats.is_sub(idx["h"])
    assert subchats.ordered(["a", "b", "c"], ["c", "a"]) == ["c", "a", "b"]


def test_subchats_retention_follows_main_chat():
    idx = _tree_index()
    day = 86400
    settings = {"retention_days": 1}
    # Hauptchat selbst seit langem unbenutzt, aber in einer Teilaufgabe wurde gerade gearbeitet: bleibt
    assert retention.expired(idx, {}, settings, 400 + day - 1) == ["x"]
    # alles alt: nur Hauptchats werden genannt, die Teilaufgaben gehen mit ihnen (delete_chat)
    assert retention.expired(idx, {}, settings, 400 + day + 1) == ["x", "h"]


def test_subchats_result_and_api_text():
    res = subchats.result("x" * 9000, ["/workspace/sub-a/b.csv", "b.csv", "", "c.md"], subchats.GRENZE, "Schrittgrenze")
    assert len(res["zusammenfassung"]) <= subchats.RESULT_MAX_CHARS + 2
    assert res["dateien"] == ["sub-a/b.csv", "b.csv", "c.md"]
    assert res["stand"] == "grenze" and res["grund"] == "Schrittgrenze"
    msg = subchats.result_message({"id": "s1", "title": "Recherche"}, res, "m1", 5.0, nachtrag=True)
    assert msg["role"] == "sub_result" and msg["sub_id"] == "s1" and msg["nachtrag"]
    text = subchats.api_text(msg)
    assert text.startswith("[LLMitMir] Nachtrag aus Unterchat ›Recherche‹ (id s1, Stand: Grenze erreicht)")
    assert "Grund: Schrittgrenze" in text and "sub-a/b.csv" in text
    assert subchats.clean_files("a.txt, b.txt\na.txt") == ["a.txt", "b.txt"]


def test_subchats_summary_fields_and_new_sub():
    sub = subchats.new_sub("Finde X", subchats.VON_PERSON, call_id="call1")
    assert sub["von"] == "person" and sub["melden"] is True and sub["status"] == "neu" and sub["call_id"] == "call1"
    f = subchats.summary_fields({"id": "s", "parent_id": "h", "sub": sub})
    assert f == {"parent_id": "h", "sub_status": "neu", "sub_call": "call1", "sub_von": "person", "sub_wait": None,
                 "root_id": None, "sub_level": 1}
    assert subchats.summary_fields({"id": "h"})["sub_status"] is None
    assert subchats.message_text({"role": "assistant", "content": "Antwort"}) == "Antwort"
    assert subchats.message_text({"role": "sub_result", "summary": "S"}) == "S"
    assert subchats.title_from("## **Plan** für den Umzug") == "Plan für den Umzug"



def test_subchats_pick_model():
    ext = lambda m: m.startswith("ext:")  # noqa: E731
    ok = lambda m: m in ("a", "b", "ext:claude")  # noqa: E731
    pick = subchats.pick_model
    assert pick("sparsam", "big", True, "small", "strong", ext, ok) == ("small", True, "")
    assert pick(None, "big", True, "small", "strong", ext, ok)[0] == "small"
    assert pick("stark", "big", True, "small", "strong", ext, ok)[:2] == ("strong", True)
    assert pick("wie_hauptchat", "big", False, "small", "strong", ext, ok)[:2] == ("big", False)
    assert pick("a", "big", True, "small", "strong", ext, ok)[:2] == ("a", False)
    model, auto, note = pick("gibtsnicht", "big", True, "small", "strong", ext, ok)
    assert model == "small" and auto and "nicht verfügbar" in note
    # externe Modelle nur, wenn die Person sie für den Hauptchat ausdrücklich gewählt hat
    assert pick("ext:claude", "big", True, "small", "strong", ext, ok)[0] == "small"
    assert "Externe Modelle nur" in pick("ext:claude", "big", True, "small", "strong", ext, ok)[2]
    assert pick("wie_hauptchat", "ext:claude", False, "small", "strong", ext, ok)[0] == "ext:claude"
    assert pick("ext:claude", "ext:claude", False, "small", "strong", ext, ok)[0] == "ext:claude"


def test_subchats_final_status_and_tool_result():
    fs = subchats.final_status
    assert fs("done") == "fertig"
    assert fs("done", limit_hit=True) == "grenze"
    assert fs("error", "Tageskontingent erreicht", limit_error=True) == "grenze"
    assert fs("error", "KeyError: x") == "fehler"
    assert fs("stopped") == "abgebrochen"
    res = subchats.result("Teil fertig", ["a.csv"], "grenze", "Höchstzahl von 40 Schritten erreicht")
    out = subchats.tool_result({"id": "s1", "title": "Recherche", "messages": [{"content": "geheim"}]}, res, "Hinweis")
    assert out["stand"] == "grenze" and "unterchat_nachricht" in out["hinweis"] and out["hinweis_modell"] == "Hinweis"
    assert "geheim" not in str(out)  # nie der Verlauf
    assert "hinweis" not in subchats.tool_result({"id": "s"}, subchats.result("ok"))
    assert subchats.last_answer([{"role": "assistant", "content": "A"}, {"role": "assistant", "content": "", "error": "x"}]) == "A"
    assert subchats.clean_groups(["web", "nix", "web", "files"], {"web", "files"}) == ["web", "files"]
    assert subchats.clean_groups([], {"web"}) is None


def test_subchats_slots_queue_and_cancel():
    import asyncio

    async def main():
        slots = subchats.Slots(3)
        got = [await slots.acquire("u") for _ in range(3)]
        assert got == [True, True, True] and slots.busy("u") == 3
        assert await slots.acquire("andere")  # je Person gezählt
        waited = []

        async def on_wait():
            waited.append(1)

        fourth = asyncio.ensure_future(slots.acquire("u", on_wait=on_wait))
        await asyncio.sleep(0)
        assert waited == [1] and slots.waiting("u") == 1 and not fourth.done()
        slots.release("u")  # der Platz geht direkt an die wartende Teilaufgabe
        assert await fourth is True and slots.busy("u") == 3
        cancel = asyncio.Event()
        fifth = asyncio.ensure_future(slots.acquire("u", cancel))
        await asyncio.sleep(0)
        cancel.set()  # Stopp im Hauptchat: wartet nicht weiter
        assert await fifth is False and slots.waiting("u") == 0
        for _ in range(3):
            slots.release("u")
        assert slots.busy("u") == 0

    asyncio.run(main())


def test_models_sub_role_prefers_fast_reliable_models():
    known = [{"id": m, "status": "ready", "input": ["text"], "output": ["text"]}
             for m in ("glm-5.3", "deepseek-v4.1-flash-1017", "mistral-large-4-1t-a52b", "eurollm-22b-instruct-2512")]
    assert ms.pick(known, "sub") == "deepseek-v4.1-flash-1017"
    assert ms.quality("mistral-large-4-1t-a52b", "sub") < ms.quality("mistral-large-4-1t-a52b", "agent")
    assert ms.quality("eurollm-22b-instruct-2512", "sub") < 10  # Werkzeuge zu unzuverlässig
    assert "sub" in ms.ROLES


def test_sub_tools_registered_but_not_in_tool_menu():
    import re

    text = (BASE / "tools" / "sub.py").read_text()
    names = re.findall(r'register\(Tool\(\s*"(\w+)"', text)
    assert names == ["unterchat_starten", "unterchat_nachricht", "unterchat_ergebnis", "unterchat_warten",
                     "rueckfrage_stellen", "ergebnis_melden"]
    init = (BASE / "tools" / "__init__.py").read_text()
    assert '"unterchat"' not in init and '"teilergebnis"' not in init  # keine Auswahl im Werkzeug-Menü



def test_permission_push_from_subtask_names_subtask_and_main_chat():
    base = {"root_chat_id": "h1", "sub_title": "Mails sichten", "root_title": "Wochenplanung"}
    title, text = permnote.message(dict(base, label="Befehl ausführen", args={"befehl": "ls -la"}), "Mails sichten")
    assert title == "LLMitMir: Teilaufgabe braucht dich"
    assert text.startswith("Teilaufgabe ›Mails sichten‹ im Chat ›Wochenplanung‹") and "ls -la" in text
    assert "ohne die Aktion weiter" in text
    # Änderungskarte und „mehr Schritte?“ laufen über denselben Weg
    title, text = permnote.message(dict(base, label="Aufgabe speichern", change={"art": "aufgabe"}), "")
    assert title.endswith("Teilaufgabe braucht dich") and "Änderung: Aufgabe speichern" in text
    title, text = permnote.message(dict(base, tool="more_steps", label="Mehr Modellaufrufe erlauben?"), "", simple=True)
    assert "Mehr Modellaufrufe erlauben?" in text and text.startswith("Teilaufgabe ›Mails sichten‹")
    # ohne Teilaufgabe bleibt alles wie bisher
    assert permnote.message({"label": "x"}, "Chat")[0] == "Chat"
    assert permnote.tag("h1") == "llmitmir-permission-h1"



def test_subtask_permissions_are_central_but_scoped():
    info = subchats.with_origin({"id": "p1", "chat_id": "s1", "tool": "shell"}, "h1", "Mails sichten", "Woche")
    assert info["root_chat_id"] == "h1" and info["sub_title"] == "Mails sichten" and info["chat_id"] == "s1"
    # die Karte erscheint im Hauptchat und in der Teilaufgabe, nirgends sonst
    assert subchats.belongs_to(info, "h1") and subchats.belongs_to(info, "s1") and not subchats.belongs_to(info, "s2")
    # ohne Antwort: die Teilaufgabe macht ohne die Aktion weiter
    assert subchats.timeout_answer(False, True) == "skip"
    assert subchats.timeout_answer(False, False) == "deny" and subchats.timeout_answer(True, False) == "skip"
    # „Immer erlauben“ wirkt nur in der eigenen Teilaufgabe
    s1, s2, main = {"id": "s1", "parent_id": "h1"}, {"id": "s2", "parent_id": "h1"}, {"id": "h1"}
    assert subchats.remember_allow(s1, "shell") is True
    assert subchats.sub_allows(s1, "shell") and not subchats.sub_allows(s2, "shell") and not subchats.sub_allows(main, "shell")
    assert subchats.remember_allow(main, "shell") is False and "permissions" not in main



def test_subtask_mode_prompt_and_context_threshold():
    assert subchats.mode(None, simple=False) == "auto" and subchats.mode("", simple=True) == "ask"
    assert subchats.mode("off", simple=False) == "off" and subchats.mode("quatsch", simple=False) == "auto"
    assert subchats.prompt("off") == ""
    assert "ausdrücklich" in subchats.prompt("ask")
    auto = subchats.prompt("auto", {"context": 1000}, 100_000)
    assert "Nicht aufteilen bei kurzen Fragen" in auto and "Kontext fast halb voll" not in auto
    assert "Kontext fast halb voll" in subchats.prompt("auto", {"context": 60_000}, 100_000)
    assert not subchats.context_full({"context": 50_000}, 100_000) and subchats.context_full({"context": 50_001}, 100_000)


def test_subtask_usage_sum_over_tree():
    idx = {"h": {"usage": {"prompt": 100, "completion": 10, "requests": 2}},
           "s1": {"parent_id": "h", "created": 1, "usage": {"prompt": 50, "completion": 5, "requests": 1}},
           "s2": {"parent_id": "h", "created": 2, "usage": {}}, "x": {"usage": {"prompt": 999}}}
    assert subchats.tree_usage(idx, "h") == {"prompt": 150, "completion": 15, "requests": 3, "subs": 2}



def test_ws_private_helpers_are_defined():
    """Jede private Hilfsfunktion, die ws.py aufruft, muss dort auch definiert sein (inbox/dismiss und inbox/mute
    scheiterten, weil _inbox_view versehentlich entfernt worden war)."""
    import re

    text = (BASE / "ws.py").read_text()
    called = set(re.findall(r"(?<![\w.])(_[a-z]\w*)\(", text))
    defined = set(re.findall(r"^(?:async )?def (_\w+)\(", text, re.M)) | set(re.findall(r"^(_\w+) = ", text, re.M))
    assert "_inbox_view" in called
    assert called - defined == set()


# ---------------------------------------------------------------- dashboards: rights (access.py)
acc = load("access")
dash = load("dashboards")


def test_access_levels_and_all():
    share = acc.update("own", acc.empty(), "own", [{"user_id": "a"}, {"user_id": "b", "edit": True}], None)
    assert acc.rights("own", share, "own")["owner"]
    assert acc.rights("own", share, "a") == {"owner": False, "view": True, "edit": False, "reshare": False}
    assert acc.rights("own", share, "b")["edit"] and not acc.rights("own", share, "b")["reshare"]
    assert not acc.rights("own", share, "c")["view"]
    # für alle: everybody sees, also people added later
    share = acc.update("own", share, "own", [{"user_id": "a"}, {"user_id": "b", "edit": True}], {"edit": False})
    assert acc.rights("own", share, "neu")["view"] and not acc.rights("own", share, "neu")["edit"]
    # a personal entry may give more than „für alle“
    assert acc.rights("own", share, "b")["edit"]
    assert acc.summary("own", share, {"a": "Anna", "b": "Ben"}).startswith("alle (ansehen)")


def test_access_reshare_never_escalates_and_only_own_entries():
    share = acc.update("own", acc.empty(), "own", [{"user_id": "a", "reshare": True}], None)
    # a may pass on, but has no edit right – so neither has whom a adds
    share = acc.update("own", share, "a", [{"user_id": "c", "edit": True, "reshare": True}])
    assert share["users"]["c"] == {"edit": False, "reshare": True, "by": "a"}
    # a cannot touch entries granted by the owner, nor set „für alle“
    share = acc.update("own", share, "own", [{"user_id": "a", "reshare": True}, {"user_id": "c", "reshare": True},
                                             {"user_id": "d"}])
    assert share["users"]["c"]["by"] == "a"
    share2 = acc.update("own", share, "a", [])  # a removes what a granted (c) – d stays
    assert "c" not in share2["users"] and "d" in share2["users"]
    with pytest.raises(PermissionError):
        acc.update("own", share, "a", [], {"edit": False})
    with pytest.raises(PermissionError):
        acc.update("own", share, "d", [{"user_id": "x"}])
    with pytest.raises(ValueError):
        acc.update("own", share, "own", [{"user_id": "x"}], allowed={"a", "c", "d"})


def test_access_revoke_cascades():
    share = acc.update("own", acc.empty(), "own", [{"user_id": "a", "edit": True, "reshare": True}], None)
    share = acc.update("own", share, "a", [{"user_id": "b", "edit": True, "reshare": True}])
    share = acc.update("own", share, "b", [{"user_id": "c", "edit": True}])
    assert set(share["users"]) == {"a", "b", "c"}
    share = acc.set_notify("own", share, "c", True)
    assert acc.notify_users("own", share) == ["c"]
    # the owner takes a away: b (granted by a) and c (granted by b) go too, and so does c's notification
    out = acc.update("own", share, "own", [])
    assert out["users"] == {} and acc.notify_users("own", out) == []
    # a only loses the right to pass on: b and c go, a stays
    out = acc.update("own", share, "own", [{"user_id": "a", "edit": True}])
    assert set(out["users"]) == {"a"}
    with pytest.raises(PermissionError):
        acc.set_notify("own", out, "zz", True)


def test_access_levels_from_words():
    assert acc.from_level("weiterteilen") == {"edit": True, "reshare": True}
    assert acc.from_level("Bearbeiten") == {"edit": True, "reshare": False}
    assert acc.from_level("ansehen") == {"edit": False, "reshare": False}
    with pytest.raises(ValueError):
        acc.from_level("besitzen")


# ---------------------------------------------------------------- dashboards: grid, tiles, data
def _ids():
    n = iter(range(1, 1000))
    return lambda p: f"{p}{next(n)}"


def test_grid_compacts_without_overlap():
    items = [{"pid": "a", "x": 0, "y": 5, "w": 4, "h": 3}, {"pid": "b", "x": 2, "y": 5, "w": 4, "h": 2},
             {"pid": "c", "x": 8, "y": 9, "w": 4, "h": 2}]
    out = {p["pid"]: p for p in dash.compact(items)}
    assert (out["a"]["x"], out["a"]["y"]) == (0, 0)       # floats up
    assert out["b"]["y"] == 3                              # pushed below a (they overlapped)
    assert out["c"]["y"] == 0                              # free column: all the way up
    pl = dash.clean_placements([{"tile_owner": "u1", "tile_id": "t1", "x": 11, "y": 0, "w": 1, "h": 99},
                                {"tile_owner": "u1", "tile_id": "../x"}], _ids())
    assert len(pl) == 1 and pl[0]["w"] == 2 and pl[0]["h"] == 8 and pl[0]["x"] == 10
    assert dash.free_spot([{"x": 0, "y": 0, "w": 12, "h": 2}], 4, 2) == (0, 2)
    with pytest.raises(ValueError):
        dash.clean_placements([{"tile_owner": "u", "tile_id": f"t{i}"} for i in range(61)], _ids())


def test_dashboard_and_tile_cleaning():
    d = dash.clean_dashboard({"name": "  Postfach ", "palette": "nope", "icon": "javascript:x"}, None, "u1", _ids())
    assert d["name"] == "Postfach" and d["palette"] == "aurora" and d["icon"].startswith("mdi:") and d["owner"] == "u1"
    with pytest.raises(ValueError):
        dash.clean_dashboard({"name": ""}, None, "u1", _ids())
    t = dash.clean_tile({"name": "Strom", "kind": "stat", "color": "red;background:url(x)",
                         "source": {"type": "ha", "mode": "history", "entities": ["sensor.strom", "bad id"]}},
                        None, "u1", False, _ids())
    assert t["color"] == "" and t["source"]["entities"] == ["sensor.strom"] and t["source"]["hours"] == 24
    with pytest.raises(ValueError):  # gauge cannot show a history
        dash.clean_tile({"name": "x", "kind": "gauge", "source": {"type": "ha", "mode": "history", "entities": ["sensor.a"]}},
                        None, "u1", False, _ids())
    with pytest.raises(PermissionError):  # templates: admins only
        dash.clean_tile({"name": "x", "kind": "text", "source": {"type": "ha", "mode": "template", "template": "{{ 1 }}"}},
                        None, "u1", False, _ids())
    with pytest.raises(ValueError):  # a model tile needs its description (= the prompt)
        dash.clean_tile({"name": "x", "kind": "list", "source": {"type": "model"}}, None, "u1", False, _ids())
    old = dash.clean_tile({"name": "x", "kind": "list", "description": "Mails", "source": {"type": "model"}}, None, "u1", False, _ids())
    with pytest.raises(ValueError):  # the source type cannot change afterwards
        dash.clean_tile({"source": {"type": "ha", "mode": "state", "entities": ["sensor.a"]}}, old, "u1", False, _ids())


def test_tile_data_validation_and_hardening():
    out = dash.validate("list", {"status": "warn", "headline": "3 offen", "data": {"items": [
        {"title": "A", "state": "offen", "url": "javascript:alert(1)"}, {"title": "B", "url": "https://x.org/a"}, {"title": ""}]}})
    assert out["status"] == "warn" and len(out["data"]["items"]) == 2
    assert out["data"]["items"][0]["url"] is None and out["data"]["items"][1]["url"] == "https://x.org/a"
    md = dash.validate("text", {"data": {"markdown": "Hallo ![x](https://t.example/p.gif) <img src=x>"}})
    assert "![" not in md["data"]["markdown"] and "<img" not in md["data"]["markdown"]
    with pytest.raises(ValueError):
        dash.validate("stat", {"data": {"value": "viele"}})
    with pytest.raises(ValueError):
        dash.validate("chart", {"data": {"series": []}})
    ch = dash.validate("chart", {"data": {"type": "bar", "series": [{"name": "E", "points": [["2026-11-17", 3], [1763400000, 4], ["x", 1]]}]}})
    assert len(ch["data"]["series"][0]["points"]) == 2
    mx = dash.validate("matrix", {"data": {"items": [{"title": "A", "x": 3, "y": 4}, {"title": "B", "x": 3, "y": 4}, {"x": 9}]}})
    assert mx["data"]["cells"] == [{"x": 3, "y": 4, "count": 2}]
    sc = dash.validate("scene", {"data": {"objects": [{"shape": "box", "pos": [1], "color": "#fff"}, {"shape": "teapot"}]}})
    assert sc["data"]["objects"][0]["pos"] == [1.0, 0.0, 0.0] and len(sc["data"]["objects"]) == 1
    with pytest.raises(ValueError):
        dash.validate("table", {"data": {"columns": [], "rows": []}})
    big = {"data": {"markdown": "x" * 70_000}}
    assert len(dash.validate("text", big)["data"]["markdown"]) == 4000


def test_table_footer_and_column_emphasis():
    """Fusszeile, Fettdruck und Spaltenfarbe: bereinigt wie eine Zeile, unbrauchbare Angaben fallen weg."""
    out = dash.validate("table", {"data": {
        "columns": [{"key": "posten", "label": "Posten", "type": "text", "strong": True},
                    {"key": "betrag", "label": "Betrag", "type": "number", "color": "#3f8f5b"},
                    {"key": "notiz", "label": "Notiz", "color": "rot"},
                    {"key": "falsch", "label": "Falsch", "strong": "ja"}],
        "rows": [{"posten": "Fenster", "betrag": 1234.5, "notiz": "x", "unbekannt": "weg"}],
        "footer": {"posten": "Summe", "betrag": 1234.5, "notiz": "  zu lang  ", "unbekannt": "weg"}}})
    cols = {c["key"]: c for c in out["data"]["columns"]}
    assert cols["posten"]["strong"] is True and "strong" not in cols["falsch"]   # nur ein echtes true zaehlt
    assert cols["betrag"]["color"] == "#3f8f5b" and cols["betrag"]["type"] == "number"
    assert "color" not in cols["notiz"]                                          # ungueltige Farbe verworfen
    # Fusszeile: gleiche Schluesselpruefung wie eine Zeile, Zahlen bleiben Zahlen, Text wird gekuerzt
    assert out["data"]["footer"] == {"posten": "Summe", "betrag": 1234.5, "notiz": "zu lang"}
    # die Fusszeile ist nicht sortierbar und wird von "sort" nicht erfasst
    assert out["data"]["sort"] is None
    # ohne Fusszeile bleibt alles wie bisher
    plain = dash.validate("table", {"data": {"columns": [{"key": "a", "label": "A"}], "rows": [{"a": "1"}]}})
    assert plain["data"]["footer"] is None and plain["data"]["rows"] == [{"a": "1"}]
    # kein Objekt als Fusszeile: einfach keine Fusszeile, die Kachel bleibt stehen
    assert dash.validate("table", {"data": {"columns": [{"key": "a"}], "rows": [], "footer": "Summe"}})["data"]["footer"] is None
    # die Spaltenfarbe braucht ein volles #rrggbb (kein Kurz-Hex, kein Name)
    assert "color" not in dash.validate("table", {"data": {"columns": [{"key": "a", "color": "#fff"}], "rows": []}})["data"]["columns"][0]


def test_tile_series_kept_by_server():
    r1 = dash.merge("stat", dash.validate("stat", {"data": {"value": 10}}), None, 100.0)
    assert "delta" not in r1["data"] and r1["series"]["value"] == [[100.0, 10.0]]
    r2 = dash.merge("stat", dash.validate("stat", {"data": {"value": 13}}), r1, 200.0)
    assert r2["data"]["delta"] == "+3" and r2["data"]["trend"] == [10.0, 13.0]
    c1 = dash.merge("chart", dash.validate("chart", {"data": {"series": [{"name": "E", "points": [[1, 1], [2, 2]]}]}}), None, 1.0)
    c2 = dash.merge("chart", dash.validate("chart", {"data": {"append": True, "series": [{"name": "E", "points": [[2, 5], [3, 3]]}]}}), c1, 2.0)
    assert c2["data"]["series"][0]["points"] == [[1.0, 1.0], [2.0, 5.0], [3.0, 3.0]]


def test_tile_schedules_and_queue():
    sched = dash.default_schedule("w9f8e7")
    assert sched["cron"].endswith(" 7-22 * * *") and sched == dash.default_schedule("w9f8e7")
    start = datetime(2026, 11, 16, 0, 0, tzinfo=TZ)
    assert dash.runs_per_day(sched, start) == 16.0
    dash.check_interval({"type": "hourly", "minute": 5}, start)
    with pytest.raises(ValueError):
        dash.check_interval({"type": "cron", "cron": "*/5 * * * *"}, start)
    assert dash.min_gap({"type": "once", "at": "2026-12-01T08:00"}, start) is None
    q = [("a", "t1", "geplant", None), ("a", "t2", "manuell", None), ("b", "t3", "geplant", None)]
    assert dash.pick_fair(q, None) == 1          # a first, manual run of a before its scheduled one
    assert dash.pick_fair(q, "a") == 2           # then it is b's turn
    assert dash.pick_fair([("a", "t1", "geplant", None)], "a") == 0
    assert dash.pick_fair([], None) == -1


def test_tile_prompt_section_carries_schema_and_last_data():
    tile = {"name": "Mails", "kind": "stat", "options": {"unit": "Mails"}}
    txt = dash.prompt_section(tile, {"status": "ok", "headline": "3 neu", "data": {"value": 3}, "updated": 1763400000})
    assert "dashboard_update" in txt and dash.SCHEMAS["stat"] in txt and "3 neu" in txt and "aktuellen Wert" in txt


def test_tile_data_rejects_wrong_types():
    with pytest.raises(ValueError, match="Liste"):
        dash.validate("list", {"data": {"items": "kaputt"}})
    with pytest.raises(ValueError, match="Liste"):
        dash.validate("table", {"data": {"columns": [{"key": "a"}], "rows": {"a": 1}}})
    assert dash.validate("list", {"data": {}})["data"]["items"] == []


# ------------------------------------------------------------------ Sprachausgabe: kein blockierender Import im Event-Loop
speech = load("speech")


def test_speech_available_does_not_import_edge_tts(monkeypatch):
    """``available()`` läuft im Event-Loop: nur nachsehen, nicht importieren (der Import lädt Zertifikate)."""
    monkeypatch.delitem(sys.modules, "edge_tts", raising=False)
    seen = []
    monkeypatch.setattr(speech.importlib.util, "find_spec", lambda name: seen.append(name) or object())
    monkeypatch.setattr(speech.importlib, "import_module", lambda name: pytest.fail("Import im Event-Loop"))
    assert speech.available() is True and seen == ["edge_tts"]
    monkeypatch.setattr(speech.importlib.util, "find_spec", lambda name: None)
    assert speech.available() is False


def test_speech_imports_edge_tts_in_executor(monkeypatch):
    import asyncio
    import threading
    import types

    monkeypatch.delitem(sys.modules, "edge_tts", raising=False)
    fake = types.ModuleType("edge_tts")
    where = []

    def import_module(name):
        where.append(threading.get_ident())
        return fake

    monkeypatch.setattr(speech.importlib, "import_module", import_module)

    async def run():
        return await speech._edge_tts(), threading.get_ident()

    mod, loop_thread = asyncio.run(run())
    assert mod is fake and where and where[0] != loop_thread

# ------------------------------------------------------------- Chat-Titel aus dem Inhalt (chattitle)
chattitle = load("chattitle")


def _tchat(*pairs, **extra):
    msgs = []
    for u, a in pairs:
        msgs.append({"role": "user", "content": u})
        if a is not None:
            msgs.append({"role": "assistant", "content": a})
    return {"id": "c1", "title": chattitle.provisional(pairs[0][0]), "title_auto": True, "messages": msgs, **extra}


def test_provisional_title_drops_greetings_and_markdown():
    assert chattitle.provisional("Hallo, kannst du mir helfen?") == "Hallo, kannst du mir helfen"
    assert chattitle.provisional("Bitte **erkläre** mir RAID 5") == "Erkläre mir RAID 5"
    assert chattitle.provisional("") == "Neuer Chat"
    assert chattitle.provisional("x" * 80).endswith("…") and len(chattitle.provisional("x" * 80)) == 49


@pytest.mark.parametrize("answer,expected", [
    ("Kündigung Fitnessstudio", "Kündigung Fitnessstudio"),
    ("Titel: „Heizungsautomation Wohnzimmer“", "Heizungsautomation Wohnzimmer"),
    ('**"Python: CSV nach Excel"**.', "Python: CSV nach Excel"),
    ("<think>hm, worum geht es</think>\nUrlaubsplanung Südtirol Juli\n\nErklärung: …", "Urlaubsplanung Südtirol Juli"),
    ("Frage zu iPhone-Backup in Nextcloud", "iPhone-Backup in Nextcloud"),
    ("Hilfe bei der Steuererklärung 2026", "Steuererklärung 2026"),
    ("", ""),
    ("Gerne! Der Chat dreht sich vor allem um die Frage, wie man am besten die Heizung im Haus steuert", ""),
])
def test_model_answer_becomes_a_clean_short_title(answer, expected):
    assert chattitle.clean(answer) == expected


def test_long_titles_are_cut_at_a_word():
    t = chattitle.clean("Vergleich Wärmepumpenhersteller Viessmann Vaillant Stiebel-Eltron Buderus")
    assert len(t) <= chattitle.MAX_CHARS and not t.endswith(("…", " ")) and t.startswith("Vergleich Wärmepumpenhersteller")


def test_title_is_written_after_the_first_answer_and_once_more_later():
    chat = _tchat(("Wie automatisiere ich meine Heizung?", "So geht es …"))
    assert chattitle.wanted(chat, "done")
    assert not chattitle.wanted(chat, "error") and not chattitle.wanted(chat, "stopped")
    chat["title_gen"] = chattitle.stage(chat)
    assert not chattitle.wanted(chat, "done")
    chat["messages"] += [{"role": "user", "content": "und?"}, {"role": "assistant", "content": "ja"}] * 3
    assert chattitle.stage(chat) == 2 and chattitle.wanted(chat, "done")
    chat["title_gen"] = 2
    chat["messages"] += [{"role": "user", "content": "noch was"}, {"role": "assistant", "content": "klar"}] * 5
    assert not chattitle.wanted(chat, "done")


def test_no_title_without_an_answer_text():
    chat = _tchat(("Schalte das Licht ein", None))
    chat["messages"].append({"role": "assistant", "content": "", "error": "Anbieter weg"})
    assert not chattitle.wanted(chat, "done")


def test_own_and_fixed_titles_stay():
    renamed = _tchat(("Hilfe beim Brief", "Klar"), title="Brief an Vermieter", title_auto=False)
    assert not chattitle.is_auto(renamed) and not chattitle.wanted(renamed, "done")
    task = _tchat(("Wetterbericht", "Sonnig"), task_id="t1")
    sub = _tchat(("Recherche", "Ergebnis"), parent_id="c0")
    assert not chattitle.is_auto(task) and not chattitle.is_auto(sub)


def test_older_chats_count_as_automatic_only_with_the_old_title():
    old = _tchat(("Hallo kannst du mir bei Ansible helfen", "Gern"))
    del old["title_auto"]
    assert chattitle.is_auto(old)
    old["title"] = "Ansible-Rollen"
    assert not chattitle.is_auto(old)
    setup = {"id": "c2", "title": "Einrichtung: Nextcloud", "messages": [{"role": "user", "content": "Los geht's"}]}
    assert not chattitle.is_auto(setup)


def test_title_request_follows_the_language_of_the_person():
    """Nutzer 21.12.2026: deutsche Nachricht → deutscher Titel, auch bei englischer Oberfläche (vorher übersetzt, etwa
    „Bathroom radiator not heating up“). Die Oberflächensprache gilt nur ohne erkennbare Sprache."""
    chat = _tchat(("hey ich hab da mal ne frage zu meiner heizung die wird im bad nicht warm", "Prüf das Ventil …"))
    for ui in ("Englisch", "Deutsch", None):
        sys_prompt, user = (m["content"] for m in chattitle.request(chat, ui))
        assert sys_prompt.startswith("Schreib den Titel in der Sprache, in der die Person schreibt")
        assert "Nie übersetzen" in sys_prompt and "Write the title in the language the person writes in" in sys_prompt
        assert "übersetze den Titel" not in sys_prompt and "Write the title in English" not in sys_prompt
        assert "Title in English" not in user and user.endswith(chattitle.ASK)
        assert ("keine Sprache erkennen lassen" in sys_prompt) == bool(ui)
        if ui:
            assert f"schreib ihn auf {ui}." in sys_prompt
    # Beispiele in beiden Sprachen, damit kleine Modelle nicht ins Deutsche der Anleitung kippen
    sys_prompt = chattitle.request(chat)[0]["content"]
    assert "→ Cover letter data analyst job" in sys_prompt and "→ Kündigung Fitnessstudio" in sys_prompt


def test_title_request_shows_start_and_end_of_long_chats():
    pairs = [(f"Frage {i} " + "x" * 600, f"Antwort {i} " + "y" * 600) for i in range(20)]
    msgs = chattitle.request(_tchat(*pairs))
    body = msgs[1]["content"]
    assert msgs[0]["role"] == "system" and "Antworte nur mit dem Titel" in msgs[0]["content"]
    assert "Frage 0" in body and "Antwort 0" in body and "Antwort 19" in body and "[…]" in body
    assert len(body) < 6000


def test_title_request_reads_text_parts_and_skips_errors():
    chat = _tchat(("Was ist auf dem Bild?", None))
    chat["messages"][0]["content"] = [{"type": "text", "text": "Was zeigt das Foto vom Zählerschrank?"},
                                      {"type": "image_url", "image_url": {"url": "data:…"}}]
    chat["messages"] += [{"role": "assistant", "content": "", "error": "Zeitüberschreitung"},
                         {"role": "assistant", "content": "<think>…</think>Einen Stromzähler."}]
    body = chattitle.request(chat)[1]["content"]
    assert "Zählerschrank" in body and "Zeitüberschreitung" not in body and "<think>" not in body


def _fl(*names, flags=None):
    flags = flags or {}
    return [{"name": n, "flags": flags.get(n, []), "trennzeichen": "/"} for n in names]


def test_resolve_folder_prefix_and_aliases():
    """„Gesendete“ meint „Gesendete Elemente“: Alias, Flag und eindeutiges Wortpräfix – nie raten."""
    MB = load("mailbox")
    ews = [{"name": n, "id": f"id{i}", "pfad": n} for i, n in enumerate(
        ["Posteingang", "Gesendete Elemente", "Gelöschte Elemente", "Entwürfe", "Geplant", "Feeds",
         "Wissensdatenbank OX"])]
    # der beobachtete Fall (Exchange): Alias und Wortpräfix führen zum selben Ordner
    for wish in ("Gesendete", "gesendet", "Sent", "Sent Items", "Gesendete Objekte", "GESENDETE"):
        assert MB.resolve_folder(wish, ews)["pfad"] == "Gesendete Elemente", wish
    assert MB.resolve_folder("Inbox", ews)["pfad"] == "Posteingang"
    assert MB.resolve_folder("Drafts", ews)["pfad"] == "Entwürfe"
    assert MB.resolve_folder("Papierkorb", ews)["pfad"] == "Gelöschte Elemente"
    assert MB.resolve_folder("Trash", ews)["pfad"] == "Gelöschte Elemente"
    assert MB.resolve_folder("Wissensdatenbank", ews)["pfad"] == "Wissensdatenbank OX"  # Wortpräfix
    # Teile eines Wortes zählen nicht, und unbekannte Spezialordner bleiben unbekannt
    for bad in ("Gesend", "Wissens", "Junk"):
        with pytest.raises(MB.FolderNotFound):
            MB.resolve_folder(bad, ews)
    # IMAP: das Flag gewinnt vor der Namensliste
    imap = _fl("INBOX", "Sent", "Mein Versand", "Trash", flags={"Mein Versand": ["\\Sent"]})
    assert MB.resolve_folder("Gesendete", imap)["name"] == "Mein Versand"
    assert MB.resolve_folder("Sent", imap)["name"] == "Sent"  # exakter Name bleibt exakt
    # ohne Flag über den Namen (englischer Server, deutscher Wunsch)
    assert MB.resolve_folder("Gesendete Elemente", _fl("INBOX", "Sent Items"))["name"] == "Sent Items"
    assert MB.resolve_folder("Papierkorb", _fl("INBOX", "Deleted Items"))["name"] == "Deleted Items"
    # Spezialordner unter anderem Ordner: mehrdeutig statt geraten
    with pytest.raises(MB.FolderNotFound) as e:
        MB.resolve_folder("Gesendete", _fl("Gesendete Elemente", "Archiv/Gesendete Elemente", "Archiv/Alt/Sent"))
    assert e.value.mehrdeutig
    with pytest.raises(MB.FolderNotFound) as e:  # zwei Wortpräfix-Treffer
        MB.resolve_folder("Projekt", _fl("Projekt Alpha", "Projekt Beta"))
    assert e.value.mehrdeutig == ["Projekt Alpha", "Projekt Beta"]


def test_resolve_folder_error_hints():
    MB = load("mailbox")
    ews = [{"name": n, "pfad": n} for n in ["Posteingang", "Gesendete Elemente", "Geplant", "Feeds", "Wissensdatenbank OX"]]
    with pytest.raises(MB.FolderNotFound) as e:
        MB.resolve_folder("Gesendete Mails", ews)
    assert "mail_folders" in str(e.value)
    sim = MB.similar_paths("Gesendete Mails", ews, "/")
    assert sim[0] == "Gesendete Elemente" and "Feeds" not in sim  # Teilwort-Treffer zuerst, Rauschen weg
    assert MB.similar_paths("Wissen", ews, "/")[0] == "Wissensdatenbank OX"
    assert MB.special_kind("Gesendete") == "sent" and MB.special_kind("Foo") is None

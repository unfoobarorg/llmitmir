"""LLMitMir Code (ADR-0016): Umgebung, Pfade, CLAUDE.md, Konflikte, Commit – ohne Home Assistant und ohne Netz."""
from __future__ import annotations

import asyncio
import base64
import json
from datetime import datetime

import pytest

from _lm import load

CE = load("codeenv")
P = load("policy")
TE = load("taskedit")
CODE = load("tools.code")
DF = load("diffs")

GL = {"id": "g1", "name": "GitLab privat", "type": "bearer", "gitlab": True,
      "fields": {"url": "https://git.example.org", "token": "t0k3n"}}   # secret-scan:ignore
GL_PREFIX = {"id": "g2", "name": "GL2", "type": "bearer", "fields": {"url": "https://git.example.org/api/v4",
                                                                       "token": "glpat-" + "x" * 20}}  # secret-scan:ignore
NC = {"id": "n1", "name": "Cloud", "type": "webdav", "fields": {"url": "https://cloud.example.org", "username": "u",
                                                                  "password": "p"}}  # secret-scan:ignore
TOKEN = {"id": "b1", "name": "API", "type": "bearer", "fields": {"url": "https://api.example.org", "token": "abc"}}
CREDS = {c["id"]: c for c in (GL, GL_PREFIX, NC, TOKEN)}


# ------------------------------------------------------------------ Art und Überführung
def test_cowork_becomes_code():
    chat = {"id": "c", "kind": "cowork", "messages": [1]}
    assert CE.migrate_kind(chat) is True
    assert chat["kind"] == "code" and chat["env"] == {"art": "arbeitsbereich"} and chat["messages"] == [1]
    assert CE.migrate_kind(chat) is False
    assert CE.migrate_kind({"kind": "chat"}) is False
    meta = {"chats": {"a": {"kind": "cowork"}, "b": {"kind": "chat"}, "c": {"kind": "task_run"}}}
    assert CE.migrate_meta(meta) == 1
    assert [v["kind"] for v in meta["chats"].values()] == ["code", "chat", "task_run"]
    assert CE.is_code_kind("code") and CE.is_code_kind("cowork") and not CE.is_code_kind("chat")


# ------------------------------------------------------------------ Umgebung
def test_clean_env():
    assert CE.clean_env(None) == {"art": "arbeitsbereich"}
    assert CE.clean_env({"art": "arbeitsbereich", "zugang": "x"}) == {"art": "arbeitsbereich"}
    env = CE.clean_env({"art": "gitlab", "zugang": "g1", "projekt": "/ich/notizen/", "ordner": "/llmitmir/",
                        "branch": "main", "egal": 1}, CREDS)
    assert env == {"art": "gitlab", "zugang": "g1", "ordner": "llmitmir", "projekt": "ich/notizen", "branch": "main"}
    assert CE.clean_env({"art": "nextcloud", "zugang": "n1", "ordner": "Projekte\\A"}, CREDS)["ordner"] == "Projekte/A"
    for bad in ({"art": "ftp"}, {"art": "gitlab"}, {"art": "gitlab", "zugang": "zz", "projekt": "a/b"},
                {"art": "gitlab", "zugang": "b1", "projekt": "a/b"}, {"art": "nextcloud", "zugang": "g1"},
                {"art": "gitlab", "zugang": "g1", "projekt": ""}, {"art": "gitlab", "zugang": "g1", "projekt": "a b"},
                {"art": "nextcloud", "zugang": "n1", "ordner": "a/../b"}, "text"):
        with pytest.raises(ValueError):
            CE.clean_env(bad, CREDS)
    assert CE.active({"art": "gitlab", "zugang": "g1"}) and not CE.active({"art": "arbeitsbereich"})
    assert not CE.active(None)


def test_gitlab_detection_and_api():
    assert CE.is_gitlab_cred(GL) and CE.is_gitlab_cred(GL_PREFIX)
    assert not CE.is_gitlab_cred(TOKEN) and not CE.is_gitlab_cred(NC)
    assert CE.gitlab_api(GL) == "https://git.example.org/api/v4"
    assert CE.gitlab_api(GL_PREFIX) == "https://git.example.org/api/v4"
    assert CE.gitlab_api({"fields": {"url": "https://h.example.org/gitlab/api/v4/projects"}}) == \
        "https://h.example.org/gitlab/api/v4"
    with pytest.raises(ValueError):
        CE.gitlab_api({"fields": {"url": ""}})
    assert CE.project_ref("ich/notizen") == "ich%2Fnotizen" and CE.project_ref("42") == "42"


def test_env_options_show_all_arts():
    opts = CE.env_options(CREDS, read_only=lambda c: c["id"] == "n1")
    assert [o["art"] for o in opts] == ["arbeitsbereich", "gitlab", "nextcloud"]
    assert [z["name"] for z in opts[1]["zugaenge"]] == ["GitLab privat", "GL2"]
    assert opts[2]["zugaenge"][0]["nur_lesen"] is True
    # nichts eingerichtet: trotzdem da, ausgegraut und unten, mit Grund
    opts = CE.env_options({"b1": TOKEN}, {"nextcloud"})
    assert [(o["art"], o["ok"]) for o in opts] == [("arbeitsbereich", True), ("gitlab", False), ("nextcloud", False)]
    assert "GitLab" in opts[1]["grund"] and "Admin" in opts[2]["grund"]
    # gesperrt (nicht nur fehlend) ist eigens markiert – die Einführung in Code lässt den GitLab-Schritt dann weg
    assert opts[2].get("gesperrt") is True and "gesperrt" not in opts[1]


def test_rules():
    cfg = {"code": {"max_file_mb": 10, "users": {"u1": {"off": True, "arts_off": ["gitlab", "ftp"]}}}}
    assert CE.rules(cfg, "u1") == {"off": True, "arts_off": {"gitlab"}, "max_file_mb": 10.0}
    assert CE.rules({}, "u1") == {"off": False, "arts_off": set(), "max_file_mb": 50.0}


# ------------------------------------------------------------------ Pfade und CLAUDE.md
def test_paths_stay_inside_folder():
    env = {"art": "gitlab", "ordner": "projekte/llmm"}
    assert CE.inner_path(env, "adr/0001.md") == "projekte/llmm/adr/0001.md"
    assert CE.inner_path(env, "/") == "projekte/llmm"
    assert CE.inner_path({"ordner": ""}, "a.md") == "a.md"
    with pytest.raises(ValueError):
        CE.inner_path(env, "../anderes/geheim.md")
    assert CE.outer_to_rel(env, "projekte/llmm/adr/0001.md") == "adr/0001.md"
    assert CE.outer_to_rel(env, "projekte/llmm") == ""


def test_md_chain_like_claude_code():
    # wie Claude Code: Ordner und alle darüber, Wurzel zuerst
    assert CE.md_chain("projekte/llmm") == ["CLAUDE.md", "projekte/CLAUDE.md", "projekte/llmm/CLAUDE.md"]
    assert CE.md_chain("") == ["CLAUDE.md"]
    env = {"ordner": "projekte/llmm"}
    # Unterordner erst bei Bedarf, und nur innerhalb des Ordners
    assert CE.sub_md(env, "projekte/llmm/adr/neu/x.md") == ["projekte/llmm/adr/CLAUDE.md", "projekte/llmm/adr/neu/CLAUDE.md"]
    assert CE.sub_md(env, "projekte/llmm/adr", is_dir=True) == ["projekte/llmm/adr/CLAUDE.md"]
    assert CE.sub_md(env, "projekte/llmm/x.md") == []
    assert CE.sub_md(env, "anderes/x.md") == []


def test_index_block_limits():
    block = CE.index_block([("CLAUDE.md", "Wurzel"), ("a/CLAUDE.md", "x" * (CE.INDEX_MAX_CHARS + 5)), ("b/CLAUDE.md", "")])
    assert block.startswith("### /CLAUDE.md\nWurzel") and "(gekürzt)" in block and "b/CLAUDE.md" not in block
    many = CE.index_block([(f"{i}/CLAUDE.md", "y" * 25_000) for i in range(4)])
    assert "nicht geladen – zu lang" in many


# ------------------------------------------------------------------ Hilfen
def test_conflict_copy_and_size():
    when = datetime(2026, 11, 29, 14, 3)
    assert CE.conflict_copy("a/notiz.md", when) == "a/notiz (Konflikt LLMitMir 2026-11-29 14-03).md"
    assert CE.conflict_copy("README", when) == "README (Konflikt LLMitMir 2026-11-29 14-03)"
    assert CE.conflict_copy(".env", when) == ".env (Konflikt LLMitMir 2026-11-29 14-03)"
    assert CE.too_big(10, 50) == ""
    why = CE.too_big(51 * 1024 * 1024, 50)
    assert "51.0 MB" in why and "50 MB" in why and "herunterladen" in why
    assert "Nextcloud" not in why   # gleiche Grenze dort – kein Verweis, der nicht hilft
    assert "lokalen Klon" in why and "nicht ins Repo" in why
    assert "/workspace/" not in why   # ohne Werkbank nur der Grundtext
    wb = CE.too_big(51 * 1024 * 1024, 50, werkbank=True)
    assert wb.startswith(why) and "/workspace/" in wb and "entpacken" in wb and "unter der Grenze" in wb
    assert CE.too_big(10 ** 9, 0) == ""   # 0 = keine Grenze


def test_text_lines_and_replace():
    assert CE.is_text("Grüße\n".encode()) and not CE.is_text(b"\x89PNG\0\0")
    body, n = CE.line_slice("a\nb\nc\nd", 2, 3)
    assert n == 4 and body == "2  b\n3  c"
    assert CE.replace_once("eins zwei", "zwei", "drei") == "eins drei"
    for text, alt in (("eins", ""), ("eins", "vier"), ("eins zwei eins", "eins")):
        with pytest.raises(ValueError):
            CE.replace_once(text, alt, "x")


def test_commit_message_and_actions():
    msg = CE.commit_message("Struktur anlegen", ["Index anlegen", "Index anlegen", "ADR 1"], "modell-x")
    assert msg.splitlines()[0] == "Struktur anlegen: Index anlegen"
    assert "- ADR 1" in msg and msg.endswith("Co-Authored-By: LLMitMir (modell-x)")
    assert CE.commit_message("", [], "", "Wochenbericht").startswith("Aufgabe Wochenbericht: Änderungen aus LLMitMir")
    acts = CE.commit_actions({
        "a.md": {"action": "create", "data": "Hallo".encode()},
        "b.png": {"action": "update", "data": b"\x89PNG\0", "last_commit_id": "abc"},
        "c.md": {"action": "delete", "last_commit_id": "def"},
        "d.md": {"action": "move", "von": "e.md", "data": None, "last_commit_id": "123"}})
    assert acts[0] == {"action": "create", "file_path": "a.md", "content": "Hallo", "encoding": "text"}
    assert acts[1]["encoding"] == "base64" and base64.b64decode(acts[1]["content"]) == b"\x89PNG\0"
    assert acts[1]["last_commit_id"] == "abc" and acts[2] == {"action": "delete", "file_path": "c.md", "last_commit_id": "def"}
    assert acts[3] == {"action": "move", "file_path": "d.md", "previous_path": "e.md", "last_commit_id": "123"}
    assert CE.looks_like_conflict(400, "You are attempting to update a file that has changed since you started editing it.")
    assert not CE.looks_like_conflict(403, "changed") and not CE.looks_like_conflict(400, "branch missing")
    assert CE.versioned({"art": "gitlab"}) and not CE.versioned({"art": "arbeitsbereich"})


# ------------------------------------------------------------------ Rechte
def test_task_env_is_owner_only_and_allows_its_credential():
    assert "env" in TE.OWNER_ONLY
    assert TE.owner_only_changes({"env": None}, {"env": {"art": "gitlab", "zugang": "g1"}}) == ["env"]
    task = {"cred_allow": [], "env": {"art": "gitlab", "zugang": "g1"}}
    assert P.cred_verdict("g1", task=task) == (P.ALLOW, "task")
    assert P.cred_verdict("n1", task=task) == (P.DENY, "task")


# ------------------------------------------------------------------ Anbindungen mit Attrappe
class _Content:
    def __init__(self, data: bytes) -> None:
        self.data = data

    async def iter_chunked(self, n):
        for i in range(0, len(self.data), n):
            yield self.data[i:i + n]


class _Resp:
    def __init__(self, status: int, body: bytes = b"", headers: dict | None = None) -> None:
        self.status, self.headers, self.content = status, headers or {}, _Content(body)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False


class _Session:
    """Antworten nach (Methode, Pfadteil) – die erste passende Regel gewinnt; Aufrufe werden mitgeschrieben."""

    def __init__(self, rules):
        self.rules, self.calls = rules, []

    def request(self, method, url, **kw):
        self.calls.append((method, url, kw))
        assert kw.get("allow_redirects") is False   # das Token geht nie an eine andere Adresse
        for m, part, resp in self.rules:
            if m == method and part in url:
                return resp(kw) if callable(resp) else resp
        return _Resp(404)


class _Store:
    def __init__(self, creds):
        self.meta = {"credentials": creds}
        self.files = {}

    async def async_write_file(self, scope, owner, name, data):
        self.files[name] = data
        return {"name": name}

    async def async_read_file(self, scope, owner, name):
        return self.files[name]


class _Mgr:
    def __init__(self, answer="overwrite"):
        self.config = type("Cfg", (), {"data": {}})()
        self.answer, self.asked = answer, []

    async def ask_permission(self, run, info):
        self.asked.append(info)
        return self.answer


class _Ctx:
    def __init__(self, env, session, task=None, answer="overwrite"):
        self.chat = {"id": "c1", "title": "Notizen", "model": "m1", "env": env}
        self.code_env = env
        self.task, self.session, self.run = task, session, None
        self.creds, self.allowed_creds = CREDS, None
        self.store, self.manager = _Store(CREDS), _Mgr(answer)
        self.user_id, self.files_id, self.root_chat = "u1", "c1", None

    async def emit_files(self):
        pass

    def _decided(self, d):
        self.decided = d


def _run(coro):
    return asyncio.run(coro)


GENV = {"art": "gitlab", "zugang": "g1", "projekt": "ich/notizen", "ordner": "llmm", "branch": "main"}


def _gl_file(text: str, last: str) -> _Resp:
    return _Resp(200, json.dumps({"content": base64.b64encode(text.encode()).decode(), "last_commit_id": last}).encode())


def test_gitlab_read_write_commit_once():
    commits = []

    def commit(kw):
        commits.append(kw["json"])
        return _Resp(201, json.dumps({"short_id": "abc123", "web_url": "https://git.example.org/c/abc123"}).encode())

    s = _Session([("POST", "/repository/commits", commit),
                  ("HEAD", "llmm%2Fidee.md", _Resp(200, headers={"X-Gitlab-Last-Commit-Id": "v1"})),
                  ("GET", "llmm%2Fidee.md", _gl_file("alt", "v1")),
                  ("GET", "llmm%2FCLAUDE.md", _gl_file("# Index llmm", "i1")),
                  ("GET", "files/CLAUDE.md", _gl_file("# Wurzel", "r1"))])
    ctx = _Ctx(GENV, s)
    index = _run(CODE.prepare(ctx))
    assert "# Wurzel" in index and "# Index llmm" in index and index.index("Wurzel") < index.index("llmm")
    assert _run(CODE.code_read(ctx, {"pfad": "idee.md"}))["inhalt"] == "alt"
    assert ctx.chat["code_seen"]["llmm/idee.md"] == "v1"
    assert _run(CODE.code_write(ctx, {"pfad": "idee.md", "inhalt": "neu", "zweck": "Idee ergänzt"}))["ok"]
    assert _run(CODE.code_write(ctx, {"pfad": "adr/0001.md", "inhalt": "# ADR", "zweck": "ADR 1"}))["ok"]
    # vor dem Commit liest LLMitMir die eigene Änderung
    assert _run(CODE.code_read(ctx, {"pfad": "idee.md"}))["inhalt"] == "neu"
    assert commits == []   # noch kein Commit während der Antwort
    res = _run(CODE.flush(ctx))
    assert res["ok"] and res["id"] == "abc123" and res["dateien"] == 2 and res["branch"] == "main"
    assert len(commits) == 1
    body = commits[0]
    assert body["branch"] == "main" and body["commit_message"].startswith("Notizen: Idee ergänzt")
    assert {a["file_path"]: a["action"] for a in body["actions"]} == {"llmm/idee.md": "update", "llmm/adr/0001.md": "create"}
    assert next(a for a in body["actions"] if a["action"] == "update")["last_commit_id"] == "v1"
    assert _run(CODE.flush(ctx)) is None   # nichts mehr offen
    # Token nur im Header, nur an die Adresse des Zugangs
    assert all(url.startswith("https://git.example.org/api/v4/") for _m, url, _kw in s.calls)
    assert all(kw["headers"]["Authorization"] == "Bearer t0k3n" for _m, _u, kw in s.calls)  # secret-scan:ignore


def test_gitlab_existing_file_must_be_read_first_and_conflict_card():
    s = _Session([("HEAD", "llmm%2Fidee.md", _Resp(200, headers={"X-Gitlab-Last-Commit-Id": "v2"}))])
    ctx = _Ctx(GENV, s)
    out = _run(CODE.code_write(ctx, {"pfad": "idee.md", "inhalt": "x"}))
    assert isinstance(out, str) and "Erst mit code_read lesen" in out
    # gelesen in v1, inzwischen v2: Karte – „neu anwenden“
    ctx.chat["code_seen"] = {"llmm/idee.md": "v1"}
    ctx.manager.answer = "reapply"
    out = _run(CODE.code_write(ctx, {"pfad": "idee.md", "inhalt": "x"}))
    assert "neu liest" in out and ctx.manager.asked[-1]["tool"] == CE.CONFLICT_TOOL
    assert "llmm/idee.md" not in ctx.chat["code_seen"]
    # „Kopie“
    ctx.chat["code_seen"] = {"llmm/idee.md": "v1"}
    ctx.manager.answer = "copy"
    out = _run(CODE.code_write(ctx, {"pfad": "idee.md", "inhalt": "x"}))
    assert "Konflikt LLMitMir" in out["pfad"] and "Kopie" in out["hinweis"]
    # „überschreiben“: auf den aktuellen Stand v2
    ctx.chat["code_seen"] = {"llmm/idee.md": "v1"}
    ctx.manager.answer = "overwrite"
    assert _run(CODE.code_write(ctx, {"pfad": "idee.md", "inhalt": "y"}))["ok"]
    assert CODE._state(ctx)["pending"]["llmm/idee.md"]["last_commit_id"] == "v2"


def test_gitlab_task_conflict_always_copy_and_commit_fallback():
    s = _Session([("HEAD", "llmm%2Fidee.md", _Resp(200, headers={"X-Gitlab-Last-Commit-Id": "v2"}))])
    ctx = _Ctx(GENV, s, task={"name": "Wochenbericht"})
    ctx.chat["code_seen"] = {"llmm/idee.md": "v1"}
    out = _run(CODE.code_write(ctx, {"pfad": "idee.md", "inhalt": "x"}))
    assert "Konflikt LLMitMir" in out["pfad"] and ctx.manager.asked == []   # unbeaufsichtigt: nie fragen

    # Konflikt erst beim Commit: geänderte Datei als Kopie, Rest normal
    tries = []

    def commit(kw):
        tries.append(kw["json"])
        if len(tries) == 1:
            return _Resp(400, json.dumps({"message": "A file has changed since you started editing it"}).encode())
        return _Resp(201, json.dumps({"short_id": "ok1"}).encode())

    s2 = _Session([("POST", "/repository/commits", commit),
                   ("HEAD", "llmm%2Fa.md", _Resp(200, headers={"X-Gitlab-Last-Commit-Id": "neu"}))])
    ctx2 = _Ctx(GENV, s2, task={"name": "Wochenbericht"})
    st = CODE._state(ctx2)
    st["pending"] = {"llmm/a.md": {"action": "update", "data": b"x", "last_commit_id": "alt"},
                     "llmm/b.md": {"action": "create", "data": b"y"}}
    res = _run(CODE.flush(ctx2))
    assert res["ok"] and res["kopien"] and res["kopien"][0].startswith("a (Konflikt LLMitMir")
    assert tries[0]["commit_message"].startswith("Aufgabe Wochenbericht:")
    assert sorted(a["file_path"] for a in tries[1]["actions"])[0] == "llmm/a (Konflikt LLMitMir " + \
        res["kopien"][0].split("(Konflikt LLMitMir ")[1].rsplit(")", 1)[0] + ").md"


def test_gitlab_edit_move_delete_and_limits():
    s = _Session([("GET", "llmm%2Fa.md", _gl_file("eins zwei", "v1")),
                  ("HEAD", "llmm%2Fa.md", _Resp(200, headers={"X-Gitlab-Last-Commit-Id": "v1"}))])
    ctx = _Ctx(GENV, s)
    assert _run(CODE.code_edit(ctx, {"pfad": "a.md", "alt": "zwei", "neu": "drei"}))["ok"]
    assert CODE._state(ctx)["pending"]["llmm/a.md"]["data"] == b"eins drei"
    assert "nicht vor" in _run(CODE.code_edit(ctx, {"pfad": "a.md", "alt": "vier", "neu": "x"}))
    assert _run(CODE.code_move(ctx, {"von": "a.md", "nach": "b.md"}))["ok"]
    pend = CODE._state(ctx)["pending"]
    assert pend["llmm/b.md"]["action"] == "move" and pend["llmm/b.md"]["data"] == b"eins drei"
    assert {a["file_path"] for a in CE.commit_actions({p: c for p, c in pend.items() if not c.get("intern")})} == {"llmm/b.md"}
    assert "Ordner selbst" in _run(CODE.code_delete(ctx, {"pfad": ""}))
    # „..“ bleibt gesperrt – jetzt als Meldung mit Ausweg statt als ValueError
    assert _run(CODE.code_read(ctx, {"pfad": "../x.md"})).startswith("Fehler: „../x.md“ geht nicht")
    ctx.manager.config.data = {"code": {"max_file_mb": 0.000001}}
    msg = _run(CODE.code_write(ctx, {"pfad": "neu.md", "inhalt": "zu groß"}))
    assert "MB je Datei erlaubt" in msg and "/workspace/" not in msg   # ohne Werkbank
    ctx.manager.werkbank = object()
    assert "/workspace/" in _run(CODE.code_write(ctx, {"pfad": "neu.md", "inhalt": "zu groß"}))
    ctx.manager.werkbank = None


def test_gitlab_changes_go_into_the_diff():
    s = _Session([("GET", "llmm%2Fa.md", _gl_file("eins\nzwei\n", "v1")),
                  ("HEAD", "llmm%2Fa.md", _Resp(200, headers={"X-Gitlab-Last-Commit-Id": "v1"})),
                  ("GET", "llmm%2Fweg.md", _gl_file("x\ny\n", "w1")),
                  ("HEAD", "llmm%2Fweg.md", _Resp(200, headers={"X-Gitlab-Last-Commit-Id": "w1"}))])
    ctx = _Ctx(GENV, s)
    ctx.diffs = DF.Collector()

    def step(coro):
        ctx.diff_step = DF.Collector()
        res = _run(coro)
        return res, DF.entries(ctx.diff_step.records())

    res, d = step(CODE.code_edit(ctx, {"pfad": "a.md", "alt": "zwei", "neu": "drei"}))
    assert res["ok"] and d["dateien"] == [{"ordner": "ich/notizen/llmm", "pfad": "a.md", "status": "geaendert", "plus": 1,
                                           "minus": 1, "rows": [[" ", "eins"], ["-", "zwei"], ["+", "drei"]]}]
    res, d = step(CODE.code_write(ctx, {"pfad": "neu.md", "inhalt": "hallo"}))
    assert d["dateien"][0]["status"] == "neu" and d["dateien"][0]["rows"] == [["+", "hallo"]]
    res, d = step(CODE.code_move(ctx, {"von": "a.md", "nach": "b.md"}))
    assert (d["dateien"][0]["status"], d["dateien"][0]["von"]) == ("verschoben", "a.md")
    res, d = step(CODE.code_delete(ctx, {"pfad": "weg.md"}))
    assert (d["dateien"][0]["status"], d["dateien"][0]["minus"]) == ("geloescht", 2)
    res, d = step(CODE.code_delete(ctx, {"pfad": "neu.md"}))    # im selben Lauf angelegt und wieder verworfen
    assert d["dateien"][0]["status"] == "geloescht"
    # die ganze Antwort: a.md geändert und verschoben, weg.md gelöscht, neu.md angelegt und verworfen = nicht da
    run = {f["pfad"]: (f["status"], f.get("von")) for f in DF.entries(ctx.diffs.records())["dateien"]}
    assert run == {"b.md": ("geaendert", "a.md"), "weg.md": ("geloescht", None)}
    # gescheitertes Löschen landet nicht im Diff
    ctx.diff_step = DF.Collector()
    assert "Ordner selbst" in _run(CODE.code_delete(ctx, {"pfad": ""}))
    assert ctx.diff_step.records() == []


NENV = {"art": "nextcloud", "zugang": "n1", "ordner": "Projekte"}


def test_nextcloud_etag_and_conflict():
    puts = []

    def put(kw):
        puts.append(kw.get("headers"))
        if kw["headers"].get("If-Match") == '"e1"':
            return _Resp(412)   # inzwischen geändert
        return _Resp(201, headers={"ETag": '"e3"'})

    s = _Session([("HEAD", "Projekte/a.md", _Resp(200, headers={"ETag": '"e1"'})),
                  ("GET", "Projekte/a.md", _Resp(200, b"alt", {"ETag": '"e1"'})),
                  ("PUT", "Konflikt", _Resp(201, headers={"ETag": '"c1"'})),
                  ("PUT", "Projekte/a.md", put)])
    ctx = _Ctx(NENV, s, answer="copy")
    assert _run(CODE.code_read(ctx, {"pfad": "a.md"}))["inhalt"] == "alt"
    assert ctx.chat["code_seen"]["Projekte/a.md"] == "e1"
    # PUT mit If-Match auf e1 scheitert (412) → Karte → Kopie (If-None-Match: *)
    out = _run(CODE.code_write(ctx, {"pfad": "a.md", "inhalt": "neu"}))
    assert puts[0] == {"If-Match": '"e1"'} and "Konflikt LLMitMir" in out["pfad"]
    assert s.calls[-1][0] == "PUT" and s.calls[-1][2]["headers"] == {"If-None-Match": "*"}
    # neue Datei: If-None-Match
    s.rules.insert(0, ("PUT", "neu.md", _Resp(201, headers={"ETag": '"n1"'})))
    assert _run(CODE.code_write(ctx, {"pfad": "unter/neu.md", "inhalt": "x"}))["ok"]
    assert ctx.chat["code_seen"]["Projekte/unter/neu.md"] == "n1"


def test_admin_config_and_sensitive_change():
    cfg = CE.clean_config({"max_file_mb": "20", "users": {"u1": {"off": True, "arts_off": ["gitlab", "x"]},
                                                          "u2": {"off": False, "arts_off": []}}})
    assert cfg == {"max_file_mb": 20.0, "users": {"u1": {"off": True, "arts_off": ["gitlab"]}}}
    assert CE.clean_config(None) == {"max_file_mb": 50.0, "users": {}}
    for bad in ({"max_file_mb": -1}, {"max_file_mb": 301}, {"max_file_mb": "viel"}):
        with pytest.raises(ValueError):
            CE.clean_config(bad)
    CR = load("configrev")
    assert "Grenze je Datei für Code aufheben" in CR.admin_sensitive({"code": {"max_file_mb": 50}}, {"code": {"max_file_mb": 0}}, "u")
    assert not CR.admin_sensitive({"code": {"max_file_mb": 50}}, {"code": {"max_file_mb": 80}}, "u")


def test_side_panel_list_read_and_write_with_conflict():
    """Paket 15d: Dateibrowser und Editor – die Person speichert selbst, nie über eine fremde Änderung."""
    commits = []

    def commit(kw):
        commits.append(kw["json"])
        return _Resp(201, json.dumps({"short_id": "e1", "web_url": "https://git.example.org/c/e1"}).encode())

    head = {"v": "v1"}
    tree = json.dumps([{"path": "llmm/adr", "type": "tree"}, {"path": "llmm/idee.md", "type": "blob"}]).encode()
    s = _Session([("GET", "/repository/tree", _Resp(200, tree)),
                  ("POST", "/repository/commits", commit),
                  ("HEAD", "llmm%2Fidee.md", lambda kw: _Resp(200, headers={"X-Gitlab-Last-Commit-Id": head["v"]})),
                  ("GET", "llmm%2Fidee.md", _gl_file("Hallo", "v1"))])
    listing = _run(CODE.ui_list(s, GL, GENV, ""))
    assert [e["name"] for e in listing["eintraege"]] == ["adr", "idee.md"] and listing["eintraege"][0]["ordner"]
    assert listing["web"] == "https://git.example.org/ich/notizen/-/tree/main/llmm"
    f = _run(CODE.ui_read(s, GL, GENV, "idee.md"))
    assert f["inhalt"] == "Hallo" and f["version"] == "v1" and f["text"] and f["web"].endswith("/-/blob/main/llmm/idee.md")
    res = _run(CODE.ui_write(s, GL, GENV, "idee.md", "Hallo Welt", "v1", 50))
    assert res["ok"] and res["commit"] == "e1"
    body = commits[0]
    assert body["commit_message"] == "Bearbeitet in LLMitMir: idee.md"
    assert body["actions"] == [{"action": "update", "file_path": "llmm/idee.md", "content": "Hallo Welt", "encoding": "text",
                                "last_commit_id": "v1"}]
    head["v"] = "v9"   # inzwischen anderswo geändert
    with pytest.raises(CODE.Conflict):
        _run(CODE.ui_write(s, GL, GENV, "idee.md", "x", "v1", 50))
    with pytest.raises(CODE.Conflict):   # „neu“, aber die Datei gibt es schon
        _run(CODE.ui_write(s, GL, GENV, "idee.md", "x", None, 50))
    with pytest.raises(CODE.CodeError):
        _run(CODE.ui_write(s, GL, GENV, "idee.md", "x" * 100, "v9", 0.00001))
    with pytest.raises(ValueError):
        _run(CODE.ui_read(s, GL, GENV, "../geheim.md"))
    assert len(commits) == 1


def test_side_panel_nextcloud_write_uses_etag():
    def put(kw):
        return _Resp(412) if kw["headers"].get("If-Match") == '"alt"' else _Resp(204, headers={"ETag": '"neu"'})

    s = _Session([("HEAD", "Projekte/a.md", _Resp(200, headers={"ETag": '"e1"'})), ("PUT", "Projekte/a.md", put)])
    assert _run(CODE.ui_write(s, NC, NENV, "a.md", "x", "e1", 50)) == {"ok": True, "version": "neu"}
    s.rules[0] = ("HEAD", "Projekte/a.md", _Resp(200, headers={"ETag": '"alt"'}))
    with pytest.raises(CODE.Conflict):  # Server meldet 412
        _run(CODE.ui_write(s, NC, NENV, "a.md", "x", "alt", 50))


def test_nextcloud_header_case_and_missing_etag():
    """Im lokalen HA gefunden: aiohttp liefert „Etag“ – nach dict() fand der Code das ETag nicht, und ohne ETag wurde
    eine fremde Änderung still überschrieben. Header jetzt ohne Rücksicht auf Groß-/Kleinschreibung; ohne Kennung fragt
    die Konfliktkarte."""
    head = {"h": {"Etag": '"e1"'}}
    s = _Session([("HEAD", "Projekte/a.md", lambda kw: _Resp(200, headers=head["h"])),
                  ("GET", "Projekte/a.md", _Resp(200, b"alt", {"Etag": '"e1"'})),
                  ("PUT", "Konflikt", _Resp(201, headers={"ETAG": '"c1"'})),
                  ("PUT", "Projekte/a.md", _Resp(204, headers={"Etag": '"e2"'}))])
    ctx = _Ctx(NENV, s, answer="copy")
    _run(CODE.code_read(ctx, {"pfad": "a.md"}))
    assert ctx.chat["code_seen"]["Projekte/a.md"] == "e1"
    head["h"] = {"Etag": '"fremd"'}   # inzwischen anderswo geändert → Karte → Kopie
    assert "Konflikt LLMitMir" in _run(CODE.code_write(ctx, {"pfad": "a.md", "inhalt": "neu"}))["pfad"]
    assert not [c for c in s.calls if c[0] == "PUT" and c[1].endswith("Projekte/a.md")]
    head["h"] = {}                    # Server ohne ETag: nicht prüfbar → ebenfalls Karte, nie still überschreiben
    ctx.chat["code_seen"]["Projekte/a.md"] = ""
    assert "Konflikt LLMitMir" in _run(CODE.code_write(ctx, {"pfad": "a.md", "inhalt": "neu"}))["pfad"]
    assert not [c for c in s.calls if c[0] == "PUT" and c[1].endswith("Projekte/a.md")]


# ------------------------------------------------------------------ mehrere Ordner (ADR 0018)
def test_extra_folders_model():
    main = {"art": "gitlab", "zugang": "g1", "projekt": "ich/notizen", "ordner": "llmm", "branch": "main"}
    extra: list = []
    a = CE.add_extra(main, extra, {"art": "nextcloud", "zugang": "n1", "ordner": "Projekte/Doku"}, CREDS)
    assert a["name"] == "Doku" and a["recht"] == "schreiben" and a["quelle"] == "person" and CE.can_write(a)
    b = CE.add_extra(main, extra, {"art": "nextcloud", "zugang": "n1", "ordner": "Archiv/Doku"}, CREDS)
    assert b["name"] == "Doku-2"
    # derselbe Ordner nicht doppelt, der Hauptordner nicht als weiterer
    assert CE.add_extra(main, extra, {"art": "nextcloud", "zugang": "n1", "ordner": "Projekte/Doku/"}, CREDS) is a
    with pytest.raises(ValueError, match="Hauptordner"):
        CE.add_extra(main, extra, dict(main), CREDS)
    with pytest.raises(ValueError):
        CE.add_extra(main, extra, {"art": "arbeitsbereich"}, CREDS)
    with pytest.raises(ValueError):   # Art passt nicht zum Zugang
        CE.add_extra(main, extra, {"art": "gitlab", "zugang": "n1", "projekt": "x/y"}, CREDS)
    # per Rückfrage freigegeben: nur lesen, bis „schreiben“ erlaubt wird
    g = CE.add_extra(main, extra, {"art": "gitlab", "zugang": "g2", "projekt": "ich/anderes"}, CREDS, CE.SOURCE_GRANT, CE.RIGHT_READ)
    assert not CE.can_write(g)
    CE.add_extra(main, extra, {"art": "gitlab", "zugang": "g2", "projekt": "ich/anderes"}, CREDS, CE.SOURCE_GRANT, CE.RIGHT_WRITE)
    assert CE.can_write(g)
    for i in range(2):
        CE.add_extra(main, extra, {"art": "nextcloud", "zugang": "n1", "ordner": f"f{i}"}, CREDS)
    with pytest.raises(ValueError, match="Höchstens"):
        CE.add_extra(main, extra, {"art": "nextcloud", "zugang": "n1", "ordner": "zuviel"}, CREDS)
    # Auswahl je Werkzeugaufruf
    assert CE.pick_folder(main, extra, "") is main and CE.pick_folder(main, extra, "Doku-2") is b
    with pytest.raises(ValueError, match="code_ordner_anfragen"):
        CE.pick_folder(main, extra, "gibtsnicht")
    # gespeicherte Liste prüfen, Teilaufgaben erben
    assert [x["name"] for x in CE.clean_extras(extra, CREDS)] == [x["name"] for x in extra]
    assert CE.extras_of({}, {"env_extra": extra}) == extra and CE.extras_of({"env_extra": []}, {"env_extra": extra}) == []


def test_folder_guard_limits_dav_and_http_to_the_folders():
    folders = [{"art": "nextcloud", "zugang": "n1", "ordner": "Projekte/Doku"},
               {"art": "gitlab", "zugang": "g1", "projekt": "ich/notizen", "ordner": "", "branch": ""}]
    ok = (("dav_list", {"pfad": "Projekte/Doku"}), ("dav_read", {"pfad": "Projekte/Doku/a.md"}),
          ("dav_request", {"pfad": "files/u/Projekte/Doku/x.md", "methode": "GET"}),
          ("dav_request", {"pfad": "calendars/u/personal/", "methode": "PROPFIND"}))   # Kalender: kein Ordner
    for tool, a in ok:
        assert CE.folder_guard(tool, a, "n1", folders) is None, (tool, a)
    for tool, a in (("dav_list", {"pfad": ""}), ("dav_read", {"pfad": "Privat/geheim.txt"}),
                    ("dav_write", {"pfad": "Projekte/Dokumente/x"}), ("dav_read", {"pfad": "Projekte/Doku/../../x"}),
                    ("dav_request", {"pfad": "https://cloud.example.org/remote.php/dav/files/u/Privat/x", "methode": "GET"})):
        assert CE.folder_guard(tool, a, "n1", folders), (tool, a)
    # GitLab-Token eines Ordners: nur dessen Projekt
    assert CE.folder_guard("http_request", {"url": "https://git.example.org/api/v4/projects/ich%2Fnotizen/issues"}, "g1", folders) is None
    assert "code_ordner_anfragen" in CE.folder_guard("http_request", {"url": "https://git.example.org/api/v4/projects/ich%2Fnotizen-alt"}, "g1", folders)
    assert CE.folder_guard("http_request", {"url": "https://git.example.org/api/v4/projects"}, "g1", folders)
    # Umwege: alter WebDAV-Endpunkt, ..-Segmente (auch kodiert), Ziel von MOVE/COPY, Papierkorb und Versionen
    for tool, a in (("http_request", {"url": "https://cloud.example.org/remote.php/webdav/Privat/x"}),
                    ("dav_request", {"pfad": "https://cloud.example.org/remote.php/webdav/Privat/x"}),
                    ("dav_request", {"pfad": "../webdav/Privat/x"}),
                    ("dav_request", {"pfad": "files/u/Projekte/Doku/%2E%2E/%2E%2E/Privat"}),
                    ("dav_request", {"pfad": "files/u/Projekte/Doku/a.md", "methode": "MOVE",
                                     "header": {"Destination": "/remote.php/dav/files/u/Privat/a.md"}}),
                    ("dav_request", {"pfad": "trashbin/u/trash/", "methode": "PROPFIND"}),
                    ("dav_request", {"pfad": "versions/u/versions/42", "methode": "PROPFIND"})):
        assert CE.folder_guard(tool, a, "n1", folders), (tool, a)
    assert CE.folder_guard("http_request", {"url": "https://cloud.example.org/remote.php/webdav/Projekte/Doku/a.md"}, "n1", folders) is None
    assert CE.folder_guard("dav_request", {"pfad": "files/u/Projekte/Doku/a.md", "methode": "COPY",
                                           "header": {"destination": "/remote.php/dav/files/u/Projekte/Doku/b.md"}}, "n1", folders) is None
    assert CE.folder_guard("http_request", {"url": "https://git.example.org/api/v4/projects/ich%2Fnotizen/../../projects/x%2Fy"}, "g1", folders)
    # Zugänge ohne Ordner und andere Werkzeuge: wie bisher
    assert CE.folder_guard("dav_read", {"pfad": "Privat/x"}, "b1", folders) is None
    assert CE.folder_guard("web_fetch", {"url": "https://example.org"}, "n1", folders) is None


def test_tools_work_in_extra_folder_and_commit_per_project():
    commits = []

    def commit(kw):
        commits.append(kw["json"])
        return _Resp(201, json.dumps({"short_id": f"c{len(commits)}"}).encode())

    s = _Session([("POST", "/repository/commits", commit),
                  ("HEAD", "/repository/files/", _Resp(404))])
    other = {"art": "gitlab", "zugang": "g2", "projekt": "ich/anderes", "ordner": "doku", "branch": "main",
             "name": "anderes", "recht": "schreiben", "quelle": "person"}
    ctx = _Ctx(GENV, s)
    ctx.code_extra = [other]
    assert _run(CODE.code_write(ctx, {"pfad": "a.md", "inhalt": "A"}))["ok"]
    assert _run(CODE.code_write(ctx, {"ordner": "anderes", "pfad": "b.md", "inhalt": "B"}))["ok"]
    assert "Keinen weiteren Ordner" in _run(CODE.code_write(ctx, {"ordner": "x", "pfad": "c.md", "inhalt": "C"}))
    res = _run(CODE.flush(ctx))
    assert len(commits) == 2 and res["ok"] and len(res["weitere"]) == 1
    paths = sorted(a["file_path"] for c in commits for a in c["actions"])
    assert paths == ["doku/b.md", "llmm/a.md"]
    urls = {u for _m, u, _kw in s.calls if _m == "POST"}
    assert any("ich%2Fnotizen" in u for u in urls) and any("ich%2Fanderes" in u for u in urls)
    # der zweite Ordner nutzt seinen eigenen Zugang (GL2-Token)
    assert any(kw["headers"]["Authorization"].startswith("Bearer glpat-") for m, u, kw in s.calls if "anderes" in u)


def test_request_folder_card_read_then_write():
    s = _Session([])   # CLAUDE.md des neuen Ordners: nicht erreichbar, egal
    ctx = _Ctx(GENV, s, answer="once")
    ctx.chat["env_extra"] = []
    res = _run(CODE.code_ordner_anfragen(ctx, {"mit_zugang": "GL2", "projekt": "ich/anderes", "pfad": "doku",
                                               "grund": "Doku nachlesen"}))
    assert res["ok"] and res["recht"] == "nur lesen" and ctx.manager.asked[0]["tool"] == "code_ordner"
    assert ctx.chat["env_extra"][0]["projekt"] == "ich/anderes" and "g2" in ctx.chat["cred_ok"]
    ctx.code_extra = ctx.chat["env_extra"]
    assert "nur lesen" in _run(CODE.code_write(ctx, {"ordner": res["ordner"], "pfad": "x.md", "inhalt": "x"}))
    ctx.manager.answer = "always"
    res2 = _run(CODE.code_ordner_anfragen(ctx, {"mit_zugang": "GL2", "projekt": "ich/anderes", "pfad": "doku",
                                                "recht": "schreiben", "grund": "Doku ergänzen"}))
    assert res2["recht"] == "lesen und schreiben" and len(ctx.chat["env_extra"]) == 1
    ctx.manager.answer = "deny"
    assert _run(CODE.code_ordner_anfragen(ctx, {"pfad": "woanders", "grund": "x"})).startswith("Abgelehnt")
    # geplante Aufgaben fragen nie
    task_ctx = _Ctx(GENV, s, task={"name": "Nacht"})
    assert "Geplante Aufgaben" in _run(CODE.code_ordner_anfragen(task_ctx, {"pfad": "woanders", "grund": "x"}))


# ------------------------------------------------------------------ GitLab-Zugänge vom Typ „GitLab“ (Rückmeldung G1–G3)
GL_TYPE = {"id": "g3", "name": "Gitlab Personal", "type": "gitlab",
           "fields": {"url": "https://gitlab.arbeit.example.org/", "token": "t0k3n"},   # secret-scan:ignore
           "check": {"ok": True, "scopes": ["read_api", "read_repository", "write_repository"]}}
GL_API = {"id": "g4", "name": "Arbeit Schreiben", "type": "gitlab",
          "fields": {"url": "https://gitlab.arbeit.example.org", "token": "t0k3n"},   # secret-scan:ignore
          "check": {"ok": True, "scopes": ["api"]}}


def test_gitlab_type_credentials_grouped_by_server():
    assert CE.is_gitlab_cred(GL_TYPE) and CE.is_gitlab_cred(GL_API)
    CE.clean_env({"art": "gitlab", "zugang": "g3", "projekt": "ich/x"}, {"g3": GL_TYPE})   # kein Fehler mehr
    assert CE.gitlab_server(GL_TYPE) == "gitlab.arbeit.example.org" and CE.gitlab_server(GL) == "git.example.org"
    opts = CE.env_options({c["id"]: c for c in (GL, GL_PREFIX, GL_TYPE, GL_API)})
    zs = next(o for o in opts if o["art"] == "gitlab")["zugaenge"]
    # nach Server sortiert, darin nach Name
    assert [(z["server"], z["name"]) for z in zs] == [
        ("git.example.org", "GitLab privat"), ("git.example.org", "GL2"),
        ("gitlab.arbeit.example.org", "Arbeit Schreiben"), ("gitlab.arbeit.example.org", "Gitlab Personal")]
    # read/write_repository reicht für die API nicht: nur lesen, mit Grund
    pers = next(z for z in zs if z["id"] == "g3")
    assert pers["nur_lesen"] is True and "api" in pers["hinweis"]
    assert next(z for z in zs if z["id"] == "g4")["nur_lesen"] is False
    # ungeprüft (keine Rechte bekannt): nicht vorab gesperrt
    assert not CE.gitlab_write_missing(GL) and CE.gitlab_write_missing(GL_TYPE) and not CE.gitlab_write_missing(GL_API)
    hint = CE.env_options({})[1]["grund"]
    assert "Typ „GitLab“" in hint and "Bearer" not in hint


def test_gitlab_without_api_scope_refuses_writes_early():
    creds = {**CREDS, "g3": GL_TYPE}
    env = {"art": "gitlab", "zugang": "g3", "projekt": "ich/notizen", "ordner": "", "branch": "main"}
    s = _Session([("HEAD", "text.txt", _Resp(404))])
    ctx = _Ctx(env, s)
    ctx.creds = ctx.store.meta["credentials"] = creds
    for fn, args in ((CODE.code_write, {"pfad": "text.txt", "inhalt": "Witz"}),
                     (CODE.code_edit, {"pfad": "a.md", "alt": "x", "neu": "y"}),
                     (CODE.code_move, {"von": "a.md", "nach": "b.md"}),
                     (CODE.code_delete, {"pfad": "a.md"})):
        res = _run(fn(ctx, args))
        assert isinstance(res, str) and "„api“" in res and "write_repository" in res
    assert s.calls == [] and _run(CODE.flush(ctx)) is None   # nichts gesammelt, kein Commit
    with pytest.raises(CODE.CodeError, match="api"):
        _run(CODE.ui_write(s, GL_TYPE, env, "text.txt", "Witz", None, 50))


def test_gitlab_commit_403_names_missing_scope():
    body = json.dumps({"error": "insufficient_scope", "scope": "api"}).encode()
    s = _Session([("POST", "/repository/commits", _Resp(403, body)), ("HEAD", "neu.md", _Resp(404))])
    ctx = _Ctx(GENV, s)   # Rechte unbekannt: Schreiben wird gesammelt, der Commit scheitert
    assert _run(CODE.code_write(ctx, {"pfad": "neu.md", "inhalt": "x"}))["ok"]
    res = _run(CODE.flush(ctx))
    assert "HTTP 403" in res["fehler"] and "„api“" in res["fehler"]


def test_new_project_and_nextcloud_folder():
    made = []

    def create(kw):
        made.append(kw["json"])
        return _Resp(201, json.dumps({"path_with_namespace": "ich/neu", "name_with_namespace": "Ich / neu",
                                      "default_branch": "main"}).encode())

    s = _Session([("POST", "/api/v4/projects", create)])
    assert _run(CODE.new_project(s, GL_API, "neu")) == {"pfad": "ich/neu", "name": "Ich / neu", "branch": "main", "id": None}
    assert made == [{"name": "neu", "visibility": "private", "initialize_with_readme": True}]
    assert s.calls[0][1] == "https://gitlab.arbeit.example.org/api/v4/projects"
    with pytest.raises(CODE.CodeError, match="api"):   # ohne „api“ gar nicht erst fragen
        _run(CODE.new_project(s, GL_TYPE, "neu"))
    taken = _Session([("POST", "/projects", _Resp(400, b'{"message":{"name":["has already been taken"]}}'))])
    with pytest.raises(CODE.CodeError, match="schon"):
        _run(CODE.new_project(taken, GL_API, "neu"))
    for bad in ("", "a/b", "..", "x" * 101):
        with pytest.raises(CODE.CodeError):
            _run(CODE.new_project(s, GL_API, bad))
    # Nextcloud: MKCOL im gewählten Ordner
    nc = _Session([("MKCOL", "/docs/Neu", _Resp(201)), ("MKCOL", "/docs/Alt", _Resp(405))])
    assert _run(CODE.mkdir(nc, NC, "docs", "Neu")) == {"ordner": "docs/Neu"}
    with pytest.raises(CODE.CodeError, match="schon"):
        _run(CODE.mkdir(nc, NC, "docs", "Alt"))
    with pytest.raises(CODE.CodeError):
        _run(CODE.mkdir(nc, NC, "docs", "../x"))


def test_gitlab_own_commit_counts_as_read_so_the_next_write_works():
    """Fehler vom 16.12.2026: Datei in einer Antwort angelegt, in der nächsten überschreiben → „gibt es schon, erst lesen“.
    Nach dem eigenen Commit kennt der Chat den Stand; ändert jemand anders die Datei, greift der Konfliktweg."""
    head = {"v": None}

    def head_rule(kw):
        return _Resp(404) if head["v"] is None else _Resp(200, headers={"X-Gitlab-Last-Commit-Id": head["v"]})

    commits = []

    def commit(kw):
        commits.append(kw["json"])
        head["v"] = f"c{len(commits)}full"
        return _Resp(201, json.dumps({"id": head["v"], "short_id": f"c{len(commits)}"}).encode())

    s = _Session([("HEAD", "llmm%2Fidee.md", head_rule), ("POST", "/repository/commits", commit)])
    ctx = _Ctx(GENV, s)
    assert _run(CODE.code_write(ctx, {"pfad": "idee.md", "inhalt": "eins"}))["ok"]
    assert _run(CODE.flush(ctx))["ok"]
    assert ctx.chat["code_seen"]["llmm/idee.md"] == "c1full", "volle Commit-ID, nicht short_id"
    # zweite Antwort: überschreiben ohne code_read – geht, und der Commit trägt die bekannte last_commit_id
    assert _run(CODE.code_write(ctx, {"pfad": "idee.md", "inhalt": "zwei"}))["ok"]
    assert CODE._state(ctx)["pending"]["llmm/idee.md"]["last_commit_id"] == "c1full"
    assert _run(CODE.flush(ctx))["ok"] and commits[1]["actions"][0]["action"] == "update"
    # jemand anderes ändert die Datei: der Konfliktweg greift wie bisher
    head["v"] = "fremd"
    ctx.manager.answer = "reapply"
    out = _run(CODE.code_write(ctx, {"pfad": "idee.md", "inhalt": "drei"}))
    assert "neu liest" in out and ctx.manager.asked[-1]["tool"] == CE.CONFLICT_TOOL


def test_gitlab_commit_without_id_asks_for_the_version_and_delete_forgets():
    head = {"v": "v9"}
    s = _Session([("HEAD", "llmm%2Fa.md", lambda kw: _Resp(200, headers={"X-Gitlab-Last-Commit-Id": head["v"]})),
                  ("POST", "/repository/commits", _Resp(201, json.dumps({"short_id": "k1"}).encode()))])
    ctx = _Ctx(GENV, s)
    st = CODE._state(ctx)
    st["pending"] = {"llmm/a.md": {"action": "create", "data": b"x"}, "llmm/b.md": {"action": "delete", "last_commit_id": "z"}}
    ctx.chat["code_seen"] = {"llmm/b.md": "z"}
    assert _run(CODE.flush(ctx))["ok"]
    assert ctx.chat["code_seen"] == {"llmm/a.md": "v9"}, "angelegt = bekannt (per Nachfrage), gelöscht = vergessen"


# ------------------------------------------------------------------ Branch eines Ordners (Entscheidung 23.12.2026)
def _branch_session(existing: dict, created: list | None = None):
    """GitLab-Attrappe: ``existing`` = Branch → Angaben (``protected`` …); POST legt an (ungeschützt)."""
    created = created if created is not None else []

    rules = []
    for name, info in existing.items():
        q = name.replace("/", "%2F")
        rules.append(("GET", f"/repository/branches/{q}", _Resp(200, json.dumps({"name": name, **info}).encode())))

    def post(kw):
        created.append(kw["params"])
        return _Resp(201, json.dumps({"name": kw["params"]["branch"], "protected": False, "can_push": True}).encode())

    rules.append(("POST", "/repository/branches", post))
    rules.append(("GET", "/repository/branches/", _Resp(404)))
    rules.append(("GET", "/projects/ich%2Fnotizen", _Resp(200, json.dumps({"default_branch": "master"}).encode())))
    return _Session(rules)


def test_branch_helpers():
    assert CE.clean_branch("feature/searxng") == "feature/searxng"
    for bad in ("", "a..b", "/x", "x/", "-x", "x.lock", "a b", "a//b"):
        with pytest.raises(ValueError):
            CE.clean_branch(bad)
    x = {"art": "gitlab", "name": "homeassistant", "branch": "feature/searxng"}
    assert CE.label(x) == "homeassistant@feature/searxng"
    assert CE.label({"art": "gitlab", "branch": "master"}) == "hauptordner@master"
    assert CE.label({"art": "nextcloud", "name": "Doku"}) == "Doku"
    assert CE.label({"art": "gitlab", "name": "a", "branch": ""}, "main") == "a@main"
    # die Anzeige name@branch wählt denselben Ordner
    assert CE.pick_folder({}, [x], "homeassistant@feature/searxng") is x
    a = {"art": "gitlab", "zugang": "g1", "projekt": "p", "ordner": "roles/ha", "branch": "master"}
    b = dict(a, branch="feature/x")
    assert CE.same_place(a, b) and not CE.same_folder(a, b)
    assert not CE.same_place(a, dict(a, ordner="roles"))
    nb = CE.with_branch(dict(a, branch_fehlt=True, name="ha"), "feature/y")
    assert nb["branch"] == "feature/y" and "branch_fehlt" not in nb and nb["name"] == "ha"
    with pytest.raises(ValueError):
        CE.with_branch({"art": "nextcloud"}, "x")
    assert "code_branch" in CE.WRITE_TOOLS   # eine Freigabe „Im Ordner schreiben“ gilt auch hierfür


def test_branch_switch_main_folder_new_branch_from_protected_master():
    """Der Fall aus dem Arbeits-HA: Hauptordner auf geschütztem master → eigenen Branch abzweigen, kein weiterer Ordner."""
    created = []
    s = _branch_session({"master": {"protected": True, "can_push": False}}, created)
    main = dict(GENV, branch="master", ordner="roles/homeassistant")
    ctx = _Ctx(main, s)
    ctx.chat["code_seen"] = {"roles/homeassistant/a.yml": "x"}
    assert "schon auf diesem Branch" in _run(CODE.code_branch(ctx, {"branch": "master"}))["hinweis"]
    res = _run(CODE.code_branch(ctx, {"branch": "feature/searxng"}))
    assert isinstance(res, str) and "neu=true" in res and not created
    res = _run(CODE.code_branch(ctx, {"branch": "feature/searxng", "neu": True}))
    assert res["ok"] and res["ordner"] == "hauptordner@feature/searxng" and res["angelegt_von"] == "master"
    assert created == [{"branch": "feature/searxng", "ref": "master"}]
    assert ctx.chat["env"]["branch"] == "feature/searxng" and ctx.chat["env"]["ordner"] == "roles/homeassistant"
    assert "code_seen" not in ctx.chat
    assert main["branch"] == "master"   # der alte Eintrag bleibt für den Commit am Ende der Antwort unverändert


def test_branch_switch_refuses_protected_and_readonly_and_nextcloud():
    s = _branch_session({"main": {"protected": True}, "feature/a": {"protected": False, "can_push": True}})
    ctx = _Ctx(dict(GENV, branch="feature/a"), s)
    res = _run(CODE.code_branch(ctx, {"branch": "main"}))
    assert res.startswith("Fehler") and "geschützt" in res
    # ein neu angelegter Branch, den eine Regel des Projekts schützt, wird nicht genommen
    s2 = _Session([("POST", "/repository/branches", _Resp(201, json.dumps({"name": "release-1", "protected": True}).encode())),
                   ("GET", "/repository/branches/", _Resp(404)), ("GET", "/projects/", _Resp(200, b'{"default_branch": "main"}'))])
    ctx2 = _Ctx(dict(GENV), s2)
    assert "geschützt" in _run(CODE.code_branch(ctx2, {"branch": "release-1", "neu": True}))
    assert ctx2.chat["env"]["branch"] == "main"
    # nur lesen freigegeben: kein Umstellen
    ro = {"art": "gitlab", "zugang": "g2", "projekt": "ich/anderes", "ordner": "doku", "branch": "main",
          "name": "anderes", "recht": "lesen", "quelle": "freigabe"}
    ctx3 = _Ctx(dict(GENV), s)
    ctx3.code_extra = [ro]
    assert "nur lesen" in _run(CODE.code_branch(ctx3, {"ordner": "anderes", "branch": "feature/a"}))
    nc = _Ctx({"art": "nextcloud", "zugang": "n1", "ordner": "Projekte"}, _Session([]))
    assert "nur bei GitLab" in _run(CODE.code_branch(nc, {"branch": "x"}))
    assert "Ungültiger Branch" in _run(CODE.code_branch(ctx, {"branch": "a..b"}))


def test_branch_switch_extra_keeps_name_and_pending_changes_go_to_old_branch():
    commits = []

    def commit(kw):
        commits.append(kw["json"])
        return _Resp(201, json.dumps({"short_id": "c1", "id": "abc"}).encode())

    s = _Session([("GET", "/repository/branches/feature%2Fb", _Resp(200, b'{"protected": false, "can_push": true}')),
                  ("POST", "/repository/commits", commit), ("HEAD", "/repository/files/", _Resp(404))])
    other = {"art": "gitlab", "zugang": "g2", "projekt": "ich/anderes", "ordner": "doku", "branch": "feature/a",
             "name": "anderes", "recht": "schreiben", "quelle": "freigabe"}
    ctx = _Ctx(dict(GENV), s)
    ctx.chat["env_extra"] = [other]
    ctx.code_extra = ctx.chat["env_extra"]
    assert _run(CODE.code_write(ctx, {"ordner": "anderes", "pfad": "a.md", "inhalt": "A"}))["ok"]
    res = _run(CODE.code_branch(ctx, {"ordner": "anderes@feature/a", "branch": "feature/b"}))
    assert res["ok"] and res["ordner"] == "anderes@feature/b" and "feature/a" in res["hinweis"]
    assert len(ctx.chat["env_extra"]) == 1 and ctx.chat["env_extra"][0]["name"] == "anderes"
    assert ctx.chat["env_extra"][0]["branch"] == "feature/b" and ctx.chat["env_extra"][0]["recht"] == "schreiben"
    _run(CODE.flush(ctx))
    assert commits and commits[0]["branch"] == "feature/a"   # Geschriebenes vor dem Umstellen: alter Branch
    # ein anderer Ordner der Session ist genau das schon: ablehnen
    main = dict(GENV, zugang="g2", projekt="ich/anderes", ordner="doku", branch="feature/c")
    x = ctx.chat["env_extra"][0]
    assert "hat die Session schon" in CE.branch_switch_check(CE.with_branch(x, "feature/c"), main, [x], x)
    assert CE.branch_switch_check(CE.with_branch(x, "feature/d"), main, [x], x) is None


def test_request_folder_same_path_other_branch_becomes_hint_not_new_folder():
    s = _Session([])
    ctx = _Ctx(dict(GENV, branch="master", ordner="roles/homeassistant"), s, answer="always")
    ctx.chat["env_extra"] = []
    res = _run(CODE.code_ordner_anfragen(ctx, {"pfad": "roles/homeassistant", "branch": "feature/searxng",
                                               "recht": "schreiben", "grund": "auf einem Feature-Branch committen"}))
    assert res["ok"] is False and "code_branch" in res["hinweis"] and "hauptordner" in res["hinweis"]
    assert ctx.manager.asked == [] and ctx.chat["env_extra"] == []
    # nur lesen freigegeben, dann anderer Branch mit Schreibrecht: derselbe Eintrag, kein name-2
    ro = {"art": "gitlab", "zugang": "g2", "projekt": "ich/anderes", "ordner": "doku", "branch": "main",
          "name": "doku", "recht": "lesen", "quelle": "freigabe"}
    ctx.chat["env_extra"] = [ro]
    ctx.code_extra = ctx.chat["env_extra"]
    res = _run(CODE.code_ordner_anfragen(ctx, {"mit_zugang": "GL2", "projekt": "ich/anderes", "pfad": "doku",
                                               "branch": "feature/x", "recht": "schreiben", "grund": "ändern"}))
    assert res["ok"] and res["ordner"] == "doku@feature/x" and res["recht"] == "lesen und schreiben"
    assert len(ctx.chat["env_extra"]) == 1 and ctx.chat["env_extra"][0]["branch"] == "feature/x"


def test_status_marks_deleted_branch_and_clears_it_again():
    emitted = []
    s = _Session([("GET", "/repository/branches/main", _Resp(200, b'{"protected": true}')),
                  ("GET", "/repository/branches/", _Resp(404)), ("GET", "/projects/", _Resp(200, b'{"default_branch": "main"}'))])
    gone = {"art": "gitlab", "zugang": "g2", "projekt": "ich/anderes", "ordner": "roles/homeassistant",
            "branch": "feature/searxng", "name": "homeassistant", "recht": "schreiben", "quelle": "freigabe"}
    ctx = _Ctx(dict(GENV), s)
    ctx.code_extra = [gone]
    ctx.store.chat_summary = lambda chat: {"id": chat["id"]}
    ctx.manager.emit = lambda uid, ev: emitted.append(ev)
    out = _run(CODE.code_status(ctx, {}))
    assert out["ordner"] == "hauptordner@main" and out["geschuetzt"] and "code_branch" in out["hinweis"]
    w = out["weitere_ordner"][0]
    assert w["ordner"] == "homeassistant@feature/searxng" and w["branch_geloescht"]
    assert "code_branch" in w["hinweis"] and "code_ordner_zurueckgeben" in w["hinweis"]
    assert gone["branch_fehlt"] is True and emitted
    # Branch wieder da (z. B. neu gepusht): Markierung fällt weg
    s.rules.insert(0, ("GET", "/repository/branches/feature%2Fsearxng", _Resp(200, b'{"protected": false}')))
    emitted.clear()
    _run(CODE.code_status(ctx, {}))
    assert "branch_fehlt" not in gone and emitted


def test_give_back_folder_only_own_and_drops_credential_grant():
    s = _Session([])
    granted = {"art": "gitlab", "zugang": "g2", "projekt": "ich/anderes", "ordner": "doku", "branch": "feature/a",
               "name": "anderes", "recht": "schreiben", "quelle": "freigabe"}
    person = {"art": "nextcloud", "zugang": "n1", "ordner": "Projekte", "name": "Projekte", "recht": "schreiben",
              "quelle": "person"}
    ctx = _Ctx(dict(GENV), s)
    ctx.chat["env_extra"] = [granted, person]
    ctx.chat["cred_ok"] = ["g1", "g2", "n1"]
    assert "Person selbst hinzugefügt" in _run(CODE.code_ordner_zurueckgeben(ctx, {"ordner": "Projekte"}))
    assert "Hauptordner" in _run(CODE.code_ordner_zurueckgeben(ctx, {"ordner": "hauptordner"}))
    assert "Keinen weiteren Ordner" in _run(CODE.code_ordner_zurueckgeben(ctx, {"ordner": "x"}))
    res = _run(CODE.code_ordner_zurueckgeben(ctx, {"ordner": "anderes@feature/a"}))
    assert res["ok"] and res["zurueckgegeben"] == "anderes@feature/a" and "zugang" in res
    assert [x["name"] for x in ctx.chat["env_extra"]] == ["Projekte"]
    assert ctx.chat["cred_ok"] == ["g1", "n1"]   # g2 nutzt kein Ordner mehr: Freigabe weg, Hauptordner-Zugang bleibt
    # Zugang, den noch ein Ordner nutzt, bleibt freigegeben
    ctx.chat["env_extra"] = [dict(granted, zugang="g1", projekt="ich/notizen", ordner="anderes", name="x")]
    assert "zugang" not in _run(CODE.code_ordner_zurueckgeben(ctx, {"ordner": "x"}))
    assert "g1" in ctx.chat["cred_ok"]


# ------------------------------------------------------------------ Pfade mit „..“: Meldung zeigt den Weg (23.12.2026)
def test_dotdot_target_computes_where_it_would_point():
    e = {"art": "gitlab", "ordner": "roles/homeassistant"}
    assert CE.dotdot_target(e, "ci/x.py") is None
    assert CE.dotdot_target(e, "../ci/x.py") == {"pfad": "roles/ci/x.py"}
    assert CE.dotdot_target(e, "../../README.md") == {"pfad": "README.md"}
    assert CE.dotdot_target(e, "..\\..\\..\\etc") == {"ausserhalb": True}
    with pytest.raises(ValueError):   # die Sperre selbst bleibt
        CE.inner_path(e, "../ci/x.py")


def _ha3_ctx(main_branch_protected: bool, main=None):
    rules = [("GET", "/repository/branches/master", _Resp(200, json.dumps({"protected": main_branch_protected}).encode()))]
    main = main or dict(GENV, ordner="", branch="master")
    ha3 = dict(GENV, ordner="roles/homeassistant", branch="feature/searxng", name="homeassistant-3", recht="schreiben",
               quelle="freigabe")
    ctx = _Ctx(main, _Session(rules))
    ctx.code_extra = [ha3]
    return ctx


def test_dotdot_in_code_tools_names_root_target_and_main_folder_with_code_branch():
    """Der Fall aus dem Arbeits-HA: homeassistant-3 = roles/homeassistant, das Modell schreibt „../ci/…“."""
    ctx = _ha3_ctx(True)
    res = _run(CODE.code_write(ctx, {"ordner": "homeassistant-3", "pfad": "../ci/searxng-engine-check.py", "inhalt": "x"}))
    assert res.startswith("Fehler:") and "relativ zum Ordner" in res
    assert "„homeassistant-3@feature/searxng“ umfasst nur /roles/homeassistant" in res
    assert "/roles/ci/searxng-engine-check.py" in res
    assert "ordner=„hauptordner“, pfad=„roles/ci/searxng-engine-check.py“" in res and "code_branch" in res
    assert not ctx.store.files and not any(m == "POST" for m, _u, _k in ctx.session.calls)   # nichts geschrieben
    # Lesen: derselbe Hinweis, ohne Branch-Rat und ohne Anfrage bei GitLab
    ctx = _ha3_ctx(True)
    res = _run(CODE.code_read(ctx, {"ordner": "homeassistant-3", "pfad": "../../README.md"}))
    assert "Gemeint ist wohl /README.md" in res and "pfad=„README.md“" in res and "code_branch" not in res
    assert ctx.session.calls == []
    # ungeschützter Branch: kein Branch-Rat
    res = _run(CODE.code_write(_ha3_ctx(False), {"ordner": "homeassistant-3", "pfad": "../x.md", "inhalt": "x"}))
    assert "code_branch" not in res and "pfad=„roles/x.md“" in res


def test_dotdot_without_covering_folder_suggests_request_and_outside_root():
    other = {"art": "gitlab", "zugang": "g2", "projekt": "ich/anderes", "ordner": "", "branch": "main"}
    ctx = _ha3_ctx(False, main=other)
    res = _run(CODE.code_read(ctx, {"ordner": "homeassistant-3", "pfad": "../ci/x.py"}))
    assert "Kein Ordner dieser Session" in res and "code_ordner_anfragen (pfad „roles/ci“, projekt „ich/notizen“, recht „lesen“" in res
    res = _run(CODE.code_write(ctx, {"ordner": "homeassistant-3", "pfad": "../../ci", "inhalt": "x"}))
    assert "pfad „ci“" in res and "recht „schreiben“" in res
    assert "über die Wurzel hinaus" in _run(CODE.code_list(ctx, {"ordner": "homeassistant-3", "pfad": "../../../x"}))
    # im eigenen Ordner geblieben (a/../b.md): ohne „..“ angeben
    assert "pfad=„b.md“ (ohne „..“)" in _run(CODE.code_read(ctx, {"ordner": "homeassistant-3", "pfad": "a/../b.md"}))
    # code_move prüft auch „nach“; code_ordner_anfragen erklärt, dass pfad dort ab der Wurzel gilt
    assert "/roles/y.md" in _run(CODE.code_move(ctx, {"ordner": "homeassistant-3", "von": "x.md", "nach": "../y.md"}))
    assert "ab der Wurzel" in _run(CODE.code_ordner_anfragen(ctx, {"pfad": "../ci", "grund": "x"}))


def test_dotdot_in_dav_and_http_lists_folder_roots():
    folders = [{"art": "nextcloud", "zugang": "n1", "ordner": "Projekte/Doku", "name": "Doku"},
               {"art": "gitlab", "zugang": "g1", "projekt": "ich/notizen", "ordner": "llmm", "branch": "main"}]
    why = CE.folder_guard("dav_read", {"pfad": "Projekte/Doku/../Privat/x"}, "n1", folders)
    assert why.startswith("Pfade mit „..“ sind nicht erlaubt") and "„Doku“ = /Projekte/Doku" in why
    why = CE.folder_guard("http_request", {"url": "https://git.example.org/api/v4/projects/ich%2Fnotizen/../x"}, "g1", folders)
    assert "„hauptordner@main“ = ich/notizen /llmm" in why and "code_ordner_anfragen" in why


def test_writing_code_tools_accept_zweck():
    """Der Systemprompt verlangt bei jeder Änderung `zweck`; unbekannte Felder lehnt LLMitMir ab (fix/http-werkzeug-searchtest)."""
    tools = load("tools")
    writing = [t for n, t in tools.REGISTRY.items() if n.startswith("code_") and t.is_write({})]
    assert {t.name for t in writing} >= {"code_write", "code_edit", "code_move", "code_delete", "code_branch"}
    for t in writing:
        assert "zweck" in t.parameters["properties"], t.name
        assert "zweck" not in (t.parameters.get("required") or []), t.name
    assert "Commit" not in tools.REGISTRY["code_branch"].parameters["properties"]["zweck"]["description"].split(";")[0]


def test_branch_404_counts_as_deleted_only_if_project_is_reachable():
    """GitLab sagt auch 404, wenn das Projekt fehlt oder das Token es nicht sieht – dann kein „Branch gelöscht“."""
    folder = {"art": "gitlab", "zugang": "g2", "projekt": "ich/weg", "ordner": "doku", "branch": "feature/a",
              "name": "weg", "recht": "schreiben", "quelle": "freigabe"}
    s = _Session([("GET", "/repository/branches/main", _Resp(200, b'{"protected": false}')),
                  ("GET", "/repository/branches/", _Resp(404)),
                  ("GET", "/projects/ich%2Fnotizen", _Resp(200, b'{"default_branch": "main"}')),
                  ("GET", "/projects/ich%2Fweg", _Resp(404, b'{"message": "404 Project Not Found"}'))])
    ctx = _Ctx(dict(GENV), s)
    ctx.code_extra = [folder]
    ctx.store.chat_summary = lambda chat: {"id": chat["id"]}
    ctx.manager.emit = lambda uid, ev: None
    out = _run(CODE.code_status(ctx, {}))
    w = out["weitere_ordner"][0]
    assert "Projekt oder Pfad nicht gefunden" in w["fehler"] and "branch_geloescht" not in w
    assert "branch_fehlt" not in folder
    # Hauptordner mit fehlendem Projekt: Fehler melden statt abzubrechen, nichts markieren
    main = dict(GENV, projekt="ich/weg", branch="feature/a")
    ctx2 = _Ctx(main, s)
    out2 = _run(CODE.code_status(ctx2, {}))
    assert "Projekt oder Pfad nicht gefunden" in out2["fehler"] and "branch_fehlt" not in main
    # code_branch: Projekt fehlt → Projektfehler, kein „neu=true“-Rat und kein Anlegen
    ctx3 = _Ctx(dict(GENV, projekt="ich/weg"), s)
    res = _run(CODE.code_branch(ctx3, {"branch": "feature/b", "neu": True}))
    assert isinstance(res, str) and "nicht gefunden" in res
    assert not any(m == "POST" for m, _u, _k in s.calls)
    # erreichbares Projekt, Branch fehlt: wie gehabt gelöscht
    ok = dict(folder, projekt="ich/notizen")
    ctx4 = _Ctx(dict(GENV), s)
    ctx4.code_extra = [ok]
    ctx4.store.chat_summary, ctx4.manager.emit = ctx.store.chat_summary, ctx.manager.emit
    assert _run(CODE.code_status(ctx4, {}))["weitere_ordner"][0]["branch_geloescht"] and ok["branch_fehlt"]

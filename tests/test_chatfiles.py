"""Dateien eines Werkzeugschritts (chatfiles.py): erstellt oder geändert, nur bekannte Felder, Grenzen."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

from _lm import load

CF = load("chatfiles")
DF = load("diffs")


class FakeStore:
    def __init__(self, files: dict[str, bytes] | None = None):
        self.files = dict(files or {})

    async def async_list_files(self, scope, owner):
        assert (scope, owner) == ("chat", "c1")
        return [{"name": n, "size": len(d)} for n, d in self.files.items()]

    async def async_read_file(self, scope, owner, name):
        return self.files[name]

    async def async_write_file(self, scope, owner, name, data, unique=False):
        assert (scope, owner) == ("chat", "c1")
        if unique and name in self.files:
            name = name.replace(".", " (2).", 1)
        self.files[name] = data
        return {"name": name, "size": len(data)}


def _ctx(files=None):
    return SimpleNamespace(store=FakeStore(files), files_id="c1", files_seen=[], diffs=DF.Collector(), diff_step=DF.Collector())


def test_action_new_or_overwritten():
    assert CF.action(["a.md"], "b.md") == "erstellt"
    assert CF.action(["a.md"], "a.md") == "geändert"
    assert CF.action([], "ordner/x.csv") == "erstellt"


def test_save_new_file_is_noted_as_created():
    ctx = _ctx()
    info = asyncio.run(CF.save(ctx, "bericht.md", b"hallo"))
    assert info == {"name": "bericht.md", "size": 5, "aktion": "erstellt"}
    assert ctx.files_seen == [{"name": "bericht.md", "aktion": "erstellt", "size": 5}]


def test_save_over_existing_file_is_changed():
    ctx = _ctx({"bericht.md": b"alt"})
    info = asyncio.run(CF.save(ctx, "bericht.md", b"neuer Text"))
    assert info["aktion"] == "geändert"
    assert ctx.files_seen[0]["aktion"] == "geändert" and ctx.files_seen[0]["size"] == 10


def test_unique_save_is_always_new():
    ctx = _ctx({"anhang.pdf": b"x"})
    info = asyncio.run(CF.save(ctx, "anhang.pdf", b"yy", unique=True))
    assert info["name"] == "anhang (2).pdf" and info["aktion"] == "erstellt"


def test_same_file_twice_in_one_step_stays_one_entry_and_keeps_created():
    found: list = []
    CF.note(found, "a.md", "erstellt", 1)
    CF.note(found, "a.md", "geändert", 7)
    assert found == [{"name": "a.md", "aktion": "erstellt", "size": 7}]


def test_note_ignores_missing_list_and_bad_input():
    CF.note(None, "a.md", "erstellt", 1)      # Kontext ohne Liste (Test, Unteragent): nichts passiert
    found: list = []
    CF.note(found, "", "erstellt")
    CF.note(found, "a.md", "gelöscht")
    assert found == []


def test_clean_keeps_known_fields_and_limits():
    raw = [{"name": f"f{i}.txt", "aktion": "erstellt", "size": i, "pfad": "/geheim"} for i in range(30)]
    raw += [{"name": "", "aktion": "erstellt"}, {"name": "x", "aktion": "?"}]
    out = CF.clean(raw)
    assert len(out) == CF.MAX_PER_STEP
    assert out[0] == {"name": "f0.txt", "aktion": "erstellt", "size": 0}
    assert CF.clean([{"name": "x", "aktion": "?"}, {"aktion": "erstellt"}]) == []


def test_save_text_file_goes_into_the_diff():
    ctx = _ctx({"bericht.md": b"eins\nzwei\n"})
    asyncio.run(CF.save(ctx, "bericht.md", b"eins\ndrei\n"))
    asyncio.run(CF.save(ctx, "neu.txt", b"hallo"))
    out = DF.entries(ctx.diff_step.records())
    assert [(f["ordner"], f["pfad"], f["status"], f["plus"], f["minus"]) for f in out["dateien"]] == [
        ("Arbeitsbereich", "bericht.md", "geaendert", 1, 1), ("Arbeitsbereich", "neu.txt", "neu", 1, 0)]
    assert DF.entries(ctx.diffs.records()) == out


def test_save_binary_file_stays_out_of_the_diff():
    ctx = _ctx()
    asyncio.run(CF.save(ctx, "bild.png", b"\x89PNG\0\0"))
    assert ctx.diff_step.records() == [] and ctx.files_seen[0]["name"] == "bild.png"

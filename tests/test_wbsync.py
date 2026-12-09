"""Werkbank: nur neue oder geänderte Dateien kopieren (wbsync.py und der Kopierweg in tools/werkbank.py)."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

from _lm import load

W = load("wbsync")
T = load("tools.werkbank")


def _e(name="a.bin", size=10, modified=1, scope="chat", owner="c1", target=None):
    return W.Entry(scope, owner, name, target or f"/workspace/{name}", size, modified)


def test_new_files_are_copied_and_unchanged_ones_are_not():
    st = W.SyncState()
    e = _e()
    assert W.plan([e], st, None) == [e]
    W.mark_sent(st, e)
    assert W.plan([e], st, {e.target}) == []


def test_changed_size_or_time_copies_again():
    st = W.SyncState()
    e = _e()
    W.mark_sent(st, e)
    assert W.plan([_e(size=11)], st, {e.target}) != []
    assert W.plan([_e(modified=2)], st, {e.target}) != []


def test_missing_in_sandbox_or_unknown_listing_copies_again():
    st = W.SyncState()
    e = _e()
    W.mark_sent(st, e)
    assert W.plan([e], st, set()) == [e]  # Befehl hat die Datei gelöscht
    assert W.plan([e], st, None) == [e]  # Auflistung nicht lesbar → im Zweifel kopieren


def test_remote_files_only_files_and_bad_input():
    r = W.remote_files({"items": [{"type": "file", "path": "/workspace/a"}, {"type": "dir", "path": "/workspace"}]})
    assert r == {"/workspace/a"}
    assert W.remote_files({}) is None and W.remote_files(None) is None


def test_forget_missing_drops_deleted_chat_files():
    st = W.SyncState()
    a, b = _e("a"), _e("b")
    W.mark_sent(st, a)
    W.mark_sent(st, b)
    W.forget_missing(st, [a])
    assert list(st.sent) == [a.target]


# --- ganzer Weg über tools/werkbank.py -------------------------------------------------------------------------
class FakeStore:
    def __init__(self, files):
        self.files = files  # name → (bytes, modified)
        self.meta = {"skills": {}}
        self.reads = []

    async def async_list_files(self, scope, owner):
        if scope != "chat":
            return []
        return [{"name": n, "size": len(d), "modified": m} for n, (d, m) in sorted(self.files.items())]

    async def async_iter_file(self, scope, owner, name, chunk=1):
        self.reads.append(name)
        data = self.files[name][0]
        for i in range(0, len(data), 4):
            yield data[i:i + 4]


class FakeWb:
    def __init__(self):
        self.created = True
        self.remote = {}
        self.puts = []

    async def session(self, key):
        c, self.created = self.created, False
        return {"created": c}

    async def list(self, key, path):
        return {"items": [{"type": "file", "path": p} for p in self.remote]}

    async def put(self, key, path, data):
        buf = b""
        async for part in data:
            buf += part
        self.remote[path] = buf
        self.puts.append(path)


def _ctx(store, wb, mgr):
    mgr.werkbank = wb
    return SimpleNamespace(manager=mgr, files_id="c1", store=store, allowed_skills=None, project_id=None,
                           has_internal=lambda: False)


def _run(store, wb, mgr):
    ctx = _ctx(store, wb, mgr)  # neuer Lauf = neuer Kontext, derselbe Manager
    asyncio.run(T._session(ctx))


def test_second_answer_copies_nothing_and_changed_file_only_it():
    store = FakeStore({"gross.bin": (b"x" * 20, 1), "klein.txt": (b"hallo", 1)})
    wb, mgr = FakeWb(), SimpleNamespace()
    _run(store, wb, mgr)
    assert sorted(wb.puts) == ["/workspace/gross.bin", "/workspace/klein.txt"]
    assert wb.remote["/workspace/gross.bin"] == b"x" * 20  # gestreamt und vollständig
    wb.puts.clear()
    _run(store, wb, mgr)
    assert wb.puts == []
    store.files["klein.txt"] = (b"hallo!", 2)
    _run(store, wb, mgr)
    assert wb.puts == ["/workspace/klein.txt"]


def test_new_sandbox_and_deleted_file_copy_again():
    store = FakeStore({"a.txt": (b"abc", 1)})
    wb, mgr = FakeWb(), SimpleNamespace()
    _run(store, wb, mgr)
    wb.puts.clear()
    wb.remote.clear()  # Befehl hat /workspace/a.txt gelöscht
    _run(store, wb, mgr)
    assert wb.puts == ["/workspace/a.txt"]
    wb.puts.clear()
    wb.created = True  # Container neu gestartet, /workspace leer
    wb.remote.clear()
    _run(store, wb, mgr)
    assert wb.puts == ["/workspace/a.txt"]


def test_failed_copy_is_retried_next_time():
    store = FakeStore({"a.txt": (b"abc", 1)})
    wb, mgr = FakeWb(), SimpleNamespace()
    orig = wb.put

    async def boom(key, path, data):
        raise RuntimeError("Netz weg")

    wb.put = boom
    try:
        _run(store, wb, mgr)
    except RuntimeError:
        pass
    wb.put = orig
    _run(store, wb, mgr)
    assert wb.puts == ["/workspace/a.txt"]

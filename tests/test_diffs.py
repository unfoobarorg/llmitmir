"""Code-Änderungen als Diff (diffs.py): Fassungen, Sammler je Schritt/Lauf, Zeilen-Diff, Grenzen."""
from __future__ import annotations

from types import SimpleNamespace

from _lm import load

DF = load("diffs")


def _one(col: "DF.Collector") -> dict:
    out = DF.entries(col.records())
    assert out is not None and len(out["dateien"]) == 1
    return out["dateien"][0]


def test_snapshot_text_binary_size_and_missing():
    assert DF.snapshot(None) is None
    assert DF.snapshot(b"hallo") == {"text": "hallo"}
    assert DF.snapshot(b"\x89PNG\0\0") == {"size": 6, "bin": True}
    assert DF.snapshot(1234) == {"size": 1234}
    assert DF.snapshot(b"x" * (DF.TEXT_MAX + 1)) == {"size": DF.TEXT_MAX + 1, "bin": True}


def test_line_diff_counts_and_context():
    a = [f"z{i}" for i in range(20)]
    b = list(a)
    b[10] = "neu"
    rows, plus, minus = DF.line_diff(a, b)
    assert (plus, minus) == (1, 1)
    assert rows[0] == ["…", 7]                      # Anfang: ohne Kontext davor
    assert rows[1:4] == [[" ", "z7"], [" ", "z8"], [" ", "z9"]]
    assert rows[4:6] == [["-", "z10"], ["+", "neu"]]
    assert rows[6:9] == [[" ", "z11"], [" ", "z12"], [" ", "z13"]]
    assert rows[9] == ["…", 6]


def test_line_diff_short_gap_is_shown_whole():
    rows, plus, minus = DF.line_diff(["a", "b"], ["a", "x"])
    assert rows == [[" ", "a"], ["-", "b"], ["+", "x"]] and (plus, minus) == (1, 1)


def test_new_changed_deleted():
    col = DF.Collector()
    col.add("repo", "neu.py", None, b"a\nb\n")
    col.add("repo", "alt.py", b"a\nb\n", b"a\nc\n")
    col.add("repo", "weg.py", b"x\ny\nz\n", None)
    got = {f["pfad"]: (f["status"], f["plus"], f["minus"]) for f in DF.entries(col.records())["dateien"]}
    assert got == {"neu.py": ("neu", 2, 0), "alt.py": ("geaendert", 1, 1), "weg.py": ("geloescht", 0, 3)}
    out = DF.entries(col.records())
    assert (out["plus"], out["minus"]) == (3, 4)


def test_first_before_last_after_and_back_and_forth_drops_out():
    col = DF.Collector()
    col.add("r", "a.py", b"1\n", b"2\n")
    col.add("r", "a.py", b"2\n", b"3\n")
    f = _one(col)
    assert f["rows"] == [["-", "1"], ["+", "3"]]
    col.add("r", "a.py", b"3\n", b"1\n")           # zurück zum Anfang: nichts geändert
    assert col.records() == []
    col.add("r", "b.py", None, b"x")               # angelegt und wieder gelöscht: nichts geändert
    col.add("r", "b.py", b"x", None)
    assert DF.entries(col.records()) is None


def test_same_path_in_two_folders_stays_apart():
    col = DF.Collector()
    col.add("eins", "README.md", b"a", b"b")
    col.add("zwei", "README.md", b"a", b"c")
    assert [f["ordner"] for f in DF.entries(col.records())["dateien"]] == ["eins", "zwei"]


def test_pure_move_and_move_then_change():
    col = DF.Collector()
    col.moved("r", "a.py", "b.py")
    f = _one(col)
    assert (f["status"], f["von"], f["pfad"], f["plus"], f["minus"]) == ("verschoben", "a.py", "b.py", 0, 0)
    assert "rows" not in f
    col.moved("r", "b.py", "c.py")                 # zweimal umbenannt: von bleibt der erste Name
    assert (_one(col)["von"], _one(col)["pfad"]) == ("a.py", "c.py")
    col.add("r", "c.py", b"x\n", b"y\n")
    f = _one(col)
    assert (f["status"], f["von"], f["plus"], f["minus"]) == ("geaendert", "a.py", 1, 1)


def test_change_then_move_and_new_then_move():
    col = DF.Collector()
    col.add("r", "a.py", b"x\n", b"y\n")
    col.moved("r", "a.py", "b.py")
    f = _one(col)
    assert (f["status"], f["von"], f["pfad"]) == ("geaendert", "a.py", "b.py")
    col2 = DF.Collector()
    col2.add("r", "neu.py", None, b"x\n")
    col2.moved("r", "neu.py", "da.py")
    f = _one(col2)
    assert (f["status"], f["pfad"]) == ("neu", "da.py") and "von" not in f


def test_binary_and_too_big_have_no_rows():
    col = DF.Collector()
    col.add("r", "bild.png", b"\x89PNG\0", b"\x89PNG\0\0\0")
    col.add("r", "gross.txt", 999_999, b"klein")
    got = {f["pfad"]: f for f in DF.entries(col.records())["dateien"]}
    assert got["bild.png"]["grund"] == "bin" and got["bild.png"]["groesse"] == [5, 7]
    assert got["gross.txt"]["grund"] == "gross" and got["gross.txt"]["groesse"] == [999_999, 5]
    assert "rows" not in got["bild.png"] and "rows" not in got["gross.txt"]


def test_too_many_lines_no_line_diff_but_counts():
    col = DF.Collector()
    big = "\n".join(str(i) for i in range(DF.LINES_MAX + 5)).encode()
    if len(big) > DF.TEXT_MAX:  # bei sehr großem LINES_MAX: dann gilt die Bytegrenze
        return
    col.add("r", "lang.txt", b"a\n", big)
    f = _one(col)
    assert f["grund"] == "gross" and f["plus"] == DF.LINES_MAX + 4 and "rows" not in f


def test_rows_are_capped_per_file_but_counts_stay_complete():
    col = DF.Collector()
    col.add("r", "neu.txt", None, "\n".join(f"z{i}" for i in range(DF.ROWS_FILE + 50)).encode())
    f = _one(col)
    assert len(f["rows"]) == DF.ROWS_FILE and f["gekuerzt"] and f["plus"] == DF.ROWS_FILE + 50


def test_rows_budget_and_file_limit_per_answer():
    col = DF.Collector()
    n = DF.ROWS_TOTAL // DF.ROWS_FILE + 2
    for i in range(n):
        col.add("r", f"f{i}.txt", None, "\n".join(f"z{k}" for k in range(DF.ROWS_FILE)).encode())
    files = DF.entries(col.records())["dateien"]
    assert sum(len(f.get("rows") or []) for f in files) == DF.ROWS_TOTAL
    assert files[-1].get("gekuerzt") and "rows" not in files[-1] and files[-1]["plus"] == DF.ROWS_FILE

    col = DF.Collector()
    for i in range(DF.FILES_MAX + 3):
        col.add("r", f"f{i}.txt", None, b"x")
    out = DF.entries(col.records())
    assert len(out["dateien"]) == DF.FILES_MAX and out["mehr"] == 3 and out["plus"] == DF.FILES_MAX + 3


def test_note_feeds_step_and_run_and_ignores_missing_collectors():
    ctx = SimpleNamespace(diffs=DF.Collector(), diff_step=DF.Collector())
    DF.note(ctx, "r", "a.py", None, b"x")
    DF.note_moved(ctx, "r", "b.py", "c.py")
    assert len(ctx.diffs.records()) == len(ctx.diff_step.records()) == 2
    DF.note(SimpleNamespace(), "r", "a.py", None, b"x")    # Kontext ohne Sammler (Tests, Kachel-Läufe): nichts passiert
    DF.note(SimpleNamespace(diffs=DF.Collector(), diff_step=None), "r", "a.py", None, b"x")

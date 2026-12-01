"""Code statt Cowork (ADR-0016): keine neuen sichtbaren „Cowork“-Texte.

Sichtbar sind die Texte der Oberfläche (Zeichenketten in ``frontend/src/*.ts``), die Meldungen, Werkzeugbeschreibungen
und Prompts des Backends (Zeichenketten in ``custom_components/llmitmir/**/*.py`` ohne Docstrings) und
``locales/en.json``. Intern bleibt „cowork“ (klein): die frühere Art in alten Chats, Audit-Einträgen und Schlüsseln.
Kommentare und Docstrings prüft der Test nicht.
"""
import ast
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
BASE = ROOT / "custom_components" / "llmitmir"
WORD = re.compile(r"cowork", re.IGNORECASE)
# Bewusst stehen gelassen: Anthropics Produkt „Claude Cowork“ und der Hinweis auf den früheren Namen (Selbstdoku)
ALLOWED = re.compile(r"Claude Cowork|früher „?Cowork")


def _visible(text: str) -> bool:
    return bool(WORD.search(ALLOWED.sub("", text)))


def _docstrings(tree) -> set[int]:
    ids = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                ids.add(id(first.value))
    return ids


def test_backend_ohne_cowork_texte():
    found = []
    for path in sorted(BASE.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        skip = _docstrings(tree)
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in skip:
                # kleingeschriebenes "cowork" allein ist die interne Art (Schlüssel, Audit, alte Chats)
                if node.value != "cowork" and _visible(node.value):
                    found.append(f"{path.relative_to(ROOT)}:{node.lineno}: {node.value[:80]!r}")
    assert not found, "Sichtbare „Cowork“-Texte (Code statt Cowork, ADR-0016):\n" + "\n".join(found)


_TS_STRING = re.compile(r'"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\'|`(?:[^`\\]|\\.)*`')


def _strip_ts_comments(src: str) -> str:
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    return "\n".join(re.sub(r"(^|\s)//.*$", "", line) for line in src.splitlines())


def test_frontend_ohne_cowork_texte():
    found = []
    for path in sorted((ROOT / "frontend" / "src").glob("*.ts")):
        for m in _TS_STRING.finditer(_strip_ts_comments(path.read_text(encoding="utf-8"))):
            s = m.group(0)[1:-1]
            if s != "cowork" and _visible(s):
                found.append(f"{path.relative_to(ROOT)}: {s[:80]!r}")
    assert not found, "Sichtbare „Cowork“-Texte (Code statt Cowork, ADR-0016):\n" + "\n".join(found)


def test_uebersetzungen_ohne_cowork():
    en = json.loads((BASE / "locales" / "en.json").read_text(encoding="utf-8"))
    found = [k for k, v in en.items() if _visible(k) or _visible(v)]
    for path in sorted((BASE / "translations").glob("*.json")) + [BASE / "strings.json"]:
        if path.exists() and _visible(path.read_text(encoding="utf-8")):
            found.append(str(path.relative_to(ROOT)))
    assert not found, "„Cowork“ in den Übersetzungen (Code statt Cowork, ADR-0016):\n" + "\n".join(found)

"""Große Dateien in Code-Ordnern: vollständig lesen oder klar ablehnen, nie abgeschnitten weitergeben.

Ohne Home Assistant und ohne Netz: Eine kleine Attrappe liefert die Antworten von Nextcloud und GitLab.
"""
from __future__ import annotations

import asyncio
import base64
import json
from types import SimpleNamespace

import pytest

from _lm import load

CE = load("codeenv")
CODE = load("tools.code")
DAV = load("tools.dav")

MB = 1024 * 1024
NC = {"id": "n1", "name": "Wolke", "type": "nextcloud",
      "fields": {"url": "https://wolke.example.org", "username": "kim", "password": "x"}}  # secret-scan:ignore
GL = {"id": "g1", "name": "GitLab", "type": "gitlab",
      "fields": {"url": "https://git.example.org", "token": "t0k3n"}}  # secret-scan:ignore
ENV_NC = {"art": "nextcloud", "zugang": "n1", "ordner": "ablage"}
ENV_GL = {"art": "gitlab", "zugang": "g1", "projekt": "ich/notizen", "branch": "arbeit", "ordner": ""}


class Antwort:
    def __init__(self, status: int, body: bytes = b"", headers: dict | None = None) -> None:
        self.status, self.headers, self.body = status, headers or {}, body
        self.content = self

    async def iter_chunked(self, n: int):
        for i in range(0, len(self.body), n):
            yield self.body[i:i + n]

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_a):
        return False


class Server:
    """Eine einzige Datei: ``daten``. Geschriebenes landet in ``puts``."""

    def __init__(self, daten: bytes, name: str) -> None:
        self.daten, self.name, self.puts = daten, name, []

    def get(self, url, **kw):
        return self.request("GET", url, **kw)

    def request(self, method, url, **kw):
        if not url.split("?")[0].endswith(self.name):
            return Antwort(404)
        if method == "PUT":
            self.puts.append(kw["data"])
            return Antwort(204, headers={"ETag": '"e2"'})
        if "/api/v4/" in url:
            head = {"X-Gitlab-Last-Commit-Id": "c1", "X-Gitlab-Size": str(len(self.daten))}
            body = b"" if method == "HEAD" else json.dumps(
                {"size": len(self.daten), "last_commit_id": "c1", "content": base64.b64encode(self.daten).decode()}).encode()
            return Antwort(200, body, head)
        return Antwort(200, b"" if method == "HEAD" else self.daten,
                       {"ETag": '"e1"', "Content-Length": str(len(self.daten))})


@pytest.fixture
def saved(monkeypatch):
    out = {}

    async def save(_ctx, name, data, unique=False):
        out[name] = data
        return {"name": name, "size": len(data)}

    monkeypatch.setattr(CODE.CF, "save", save)
    return out


def _ctx(server, env, max_mb=None):
    async def emit_files():
        return None

    config = {} if max_mb is None else {"code": {"max_file_mb": max_mb}}
    return SimpleNamespace(session=server, code_env=env, code_extra=[], creds={"n1": NC, "g1": GL}, allowed_creds=None,
                           chat={}, task=None, user_id="u1", emit_files=emit_files,
                           manager=SimpleNamespace(config=SimpleNamespace(data=config), werkbank=None))


@pytest.mark.parametrize("env", [ENV_NC, ENV_GL], ids=["nextcloud", "gitlab"])
def test_datei_unter_der_grenze_kommt_vollstaendig(env, saved):
    daten = b"\0" + b"x" * (40 * MB)
    ctx = _ctx(Server(daten, "film.bin"), env)
    res = asyncio.run(CODE.code_read(ctx, {"pfad": "film.bin", "speichern_als": "film.bin"}))
    assert res["ok"] and len(saved["film.bin"]) == len(daten)


@pytest.mark.parametrize("env", [ENV_NC, ENV_GL], ids=["nextcloud", "gitlab"])
def test_datei_ueber_der_grenze_wird_abgelehnt(env, saved):
    ctx = _ctx(Server(b"\0" * (51 * MB), "film.bin"), env)
    with pytest.raises(CODE.CodeError, match=r"„film.bin“ ist 51 MB groß.*höchstens 50 MB"):
        asyncio.run(CODE.code_read(ctx, {"pfad": "film.bin", "speichern_als": "film.bin"}))
    assert not saved and not ctx.chat.get("code_seen")


def test_bearbeiten_schreibt_nie_eine_gekuerzte_datei_zurueck():
    server = Server(b"alt\n" + b"zeile\n" * (9 * MB), "log.txt")  # 54 MB Text
    with pytest.raises(CODE.CodeError, match="höchstens 50 MB"):
        asyncio.run(CODE.code_edit(_ctx(server, ENV_NC), {"pfad": "log.txt", "alt": "alt", "neu": "neu"}))
    assert not server.puts


def test_bearbeiten_zwischen_alter_und_neuer_grenze_behaelt_alles():
    daten = b"alt\n" + b"zeile\n" * (6 * MB)  # 36 MB Text
    server = Server(daten, "log.txt")
    res = asyncio.run(CODE.code_edit(_ctx(server, ENV_NC), {"pfad": "log.txt", "alt": "alt", "neu": "neu"}))
    assert res["ok"] and len(server.puts[0]) == len(daten)


def test_dav_read_speichert_keine_gekuerzte_datei(saved):
    ctx = _ctx(Server(b"\0" * (40 * MB), "film.bin"), ENV_NC)
    res = asyncio.run(DAV.dav_read(ctx, {"zugang": "Wolke", "pfad": "film.bin", "speichern_als": "film.bin"}))
    assert isinstance(res, str) and "film.bin" in res and "30 MB" in res
    assert not saved


def test_zu_grosse_datei_ersetzen_zeigt_im_diff_die_alte_groesse():
    be = CODE.Nextcloud(_ctx(Server(b"\0" * (51 * MB), "film.bin"), ENV_NC), ENV_NC, NC)
    assert asyncio.run(CODE._before(be, "ablage/film.bin")) == 51 * MB   # nicht „neu angelegt“


def test_editor_nutzt_die_admin_grenze():
    server = Server(b"\0" * (51 * MB), "film.bin")
    assert asyncio.run(CODE.ui_read(server, NC, ENV_NC, "film.bin", 60))["groesse"] == 51 * MB
    with pytest.raises(CODE.CodeError, match="höchstens 50 MB"):
        asyncio.run(CODE.ui_read(server, NC, ENV_NC, "film.bin", 50))


def test_lesegrenze_und_meldung():
    assert CE.read_limit(50) == 50 * MB
    assert CE.read_limit(0) == CE.MAX_FILE_MB_LIMIT * MB   # „keine Grenze“ heißt nicht: beliebig viel Speicher
    assert CE.read_limit(5) == 30 * MB                     # eine kleine Schreibgrenze sperrt das Lesen nicht
    assert "ist 60,5 MB groß" in CE.read_too_big("a.zip", int(60.5 * MB), 50 * MB)
    assert "ist größer als 50 MB" in CE.read_too_big("a.zip", None, 50 * MB)

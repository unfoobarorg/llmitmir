"""GitLab-Projektauswahl (gitlabprojects.py, Durchsetzung in codeenv/tools.code) – ohne Home Assistant und ohne Netz."""
from __future__ import annotations

import asyncio
import json

import pytest

from _lm import load

GP = load("gitlabprojects")
CE = load("codeenv")
CODE = load("tools.code")

GL = {"id": "g1", "name": "GitLab privat", "type": "gitlab",
      "fields": {"url": "https://git.example.org", "token": "t0k3n"}}  # secret-scan:ignore
SEL = [{"id": 7, "path": "ich/notizen", "name": "Ich / Notizen"}, {"id": 9, "path": "team/App", "name": "Team / App"}]


def _cred(**kw):
    return {**GL, **kw}


def test_leere_auswahl_erlaubt_alles():
    assert not GP.restricted(GL)
    assert GP.allows(GL, "irgendwer/irgendwas") and GP.allows(GL, "42")
    assert GP.allows(_cred(projects=[]), "x/y")


def test_auswahl_erlaubt_nur_gewaehlte_nach_pfad_oder_nummer():
    c = _cred(projects=SEL)
    assert GP.allows(c, "ich/notizen") and GP.allows(c, "/ich/notizen/") and GP.allows(c, "TEAM/app")
    assert GP.allows(c, "7") and GP.allows(c, "9")
    assert not GP.allows(c, "ich/anderes") and not GP.allows(c, "8") and not GP.allows(c, "ich/notizen2")
    with pytest.raises(PermissionError, match="nicht freigegeben"):
        GP.check(c, "ich/anderes")
    GP.check(c, "ich/notizen")


def test_clean_selection():
    out = GP.clean_selection([{"id": "7", "path": "/a/b/", "name": "A"}, {"id": 7, "path": "A/B"}, {"id": 1, "path": "c/d"}])
    assert [p["path"] for p in out] == ["a/b", "c/d"] and out[0]["id"] == 7
    assert GP.clean_selection([]) == []
    for bad in ("x", [1], [{"id": 1, "path": "a b"}], [{"id": "x", "path": "a/b"}], [{"id": 1}]):
        with pytest.raises(ValueError):
            GP.clean_selection(bad)
    with pytest.raises(ValueError):
        GP.clean_selection([{"id": i, "path": f"g/p{i}"} for i in range(GP.MAX_PROJECTS + 1)])


def test_clean_env_prueft_auswahl_aber_nicht_bei_der_ordnerwahl():
    creds = {"g1": _cred(projects=SEL)}
    env = CE.clean_env({"art": "gitlab", "zugang": "g1", "projekt": "ich/notizen"}, creds)
    assert env["projekt"] == "ich/notizen"
    with pytest.raises(ValueError, match="nicht freigegeben"):
        CE.clean_env({"art": "gitlab", "zugang": "g1", "projekt": "ich/anderes"}, creds)
    CE.clean_env({"art": "gitlab", "zugang": "g1", "projekt": "x"}, creds, select=False)
    CE.clean_env({"art": "gitlab", "zugang": "g1", "projekt": "ich/anderes"}, {"g1": GL})  # ohne Auswahl wie bisher


def test_werkzeug_lehnt_nicht_gewaehltes_projekt_ab():
    e = {"art": "gitlab", "zugang": "g1", "projekt": "ich/anderes", "ordner": "", "branch": "main"}
    with pytest.raises(PermissionError, match="nicht freigegeben"):
        CODE.GitLab(object(), e, _cred(projects=SEL))
    CODE.GitLab(object(), {**e, "projekt": "ich/notizen"}, _cred(projects=SEL))
    CODE.GitLab(object(), e, GL)


def test_query_und_seiten():
    q = GP.query(3, "  not ")
    assert q["membership"] == "true" and q["page"] == 3 and q["search"] == "not" and q["per_page"] == GP.PER_PAGE
    assert "search" not in GP.query(1, "") and GP.query(0, "")["page"] == 1 and GP.query(10**6, "")["page"] == GP.MAX_PAGE


def test_parse_page_markiert_auswahl_und_naechste_seite():
    body = json.dumps([{"id": 7, "path_with_namespace": "ich/notizen", "name_with_namespace": "Ich / Notizen"},
                       {"id": 8, "path_with_namespace": "ich/x", "name": "x"}, {"kaputt": 1}]).encode()
    res = GP.parse_page(body, {"X-Next-Page": "2"}, 1, SEL)
    assert res["next"] == 2 and [i["selected"] for i in res["items"]] == [True, False] and len(res["items"]) == 2
    assert GP.parse_page(body, {"X-Next-Page": ""}, 1)["next"] is None
    with pytest.raises(ValueError):
        GP.parse_page(b"<html>", {}, 1)
    with pytest.raises(ValueError):
        GP.parse_page(b'{"message": "x"}', {}, 1)


class _Content:
    def __init__(self, b): self.b = b

    async def iter_chunked(self, n):
        yield self.b

    async def read(self, n=-1):
        return self.b


class _Resp:
    def __init__(self, status, body=b"[]", headers=None):
        self.status, self.headers, self.content, self._b = status, headers or {}, _Content(body), body

    async def __aenter__(self): return self
    async def __aexit__(self, *a): return False
    async def read(self): return self._b


class _Session:
    def __init__(self, resp): self.resp, self.calls = resp, []

    def get(self, url, **kw):
        self.calls.append((url, kw))
        assert kw.get("allow_redirects") is False
        return self.resp


def test_projects_page_anfrage_und_fehler():
    body = json.dumps([{"id": 7, "path_with_namespace": "ich/notizen", "name": "n"}]).encode()
    s = _Session(_Resp(200, body, {"X-Next-Page": "2"}))
    res = asyncio.run(CODE.projects_page(s, GL, 1, "not"))
    assert res["items"][0]["path"] == "ich/notizen" and res["next"] == 2
    url, kw = s.calls[0]
    assert url == "https://git.example.org/api/v4/projects" and kw["headers"]["Authorization"] == "Bearer t0k3n"
    assert kw["params"]["membership"] == "true" and kw["params"]["search"] == "not" and kw["timeout"].total <= 30
    for status, text in ((401, "abgelehnt"), (403, "read_api"), (404, "Adresse"), (302, "leitet weiter")):
        with pytest.raises(CODE.CodeError, match=text):
            asyncio.run(CODE.projects_page(_Session(_Resp(status)), GL))
    with pytest.raises(CODE.CodeError, match="Token"):
        asyncio.run(CODE.projects_page(s, _cred(fields={"url": "https://git.example.org", "token": ""})))


def test_browse_bietet_nur_die_auswahl_an():
    res = asyncio.run(CODE.browse(_Session(_Resp(200)), _cred(projects=SEL), "gitlab"))
    assert [p["pfad"] for p in res["projekte"]] == ["ich/notizen", "team/App"]

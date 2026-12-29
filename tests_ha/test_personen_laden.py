"""Daten einer Person: gleichzeitige erste Zugriffe laden nur einmal (Manager.user_store)."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest


@pytest.fixture
def langsam(monkeypatch):
    """``UserStore.async_load`` hält an, bis ``weiter`` gesetzt ist; ``geladen`` zählt die Aufrufe."""
    from custom_components.llmitmir.storage import UserStore

    z = SimpleNamespace(weiter=asyncio.Event(), geladen=[])
    echt = UserStore.async_load

    async def laden(self):
        z.geladen.append(self.user_id)
        await z.weiter.wait()
        await echt(self)

    monkeypatch.setattr(UserStore, "async_load", laden)
    return z


async def test_gleichzeitige_erste_zugriffe_teilen_einen_stand(hass, llmitmir, langsam):
    m = llmitmir["manager"]
    zugriffe = [asyncio.create_task(m.user_store("neu")) for _ in range(3)]
    andere = asyncio.create_task(m.user_store("andere"))
    await asyncio.sleep(0)
    langsam.weiter.set()
    a, b, c = await asyncio.gather(*zugriffe)
    assert a is b is c is m.users["neu"]
    assert (await andere) is m.users["andere"]           # andere Personen warten nicht aufeinander
    assert sorted(langsam.geladen) == ["andere", "neu"]


async def test_fehler_beim_laden_blockiert_nicht(hass, llmitmir, monkeypatch):
    from custom_components.llmitmir.storage import UserStore

    m = llmitmir["manager"]
    with monkeypatch.context() as mp:
        async def kaputt(self):
            raise OSError("Platte")

        mp.setattr(UserStore, "async_load", kaputt)
        with pytest.raises(OSError):
            await m.user_store("neu")
    assert "neu" not in m.users
    assert (await m.user_store("neu")) is m.users["neu"]


async def test_entladen_wartet_auf_laufendes_laden(hass, llmitmir, langsam):
    m = llmitmir["manager"]
    zugriff = asyncio.create_task(m.user_store("neu"))
    await asyncio.sleep(0)
    warten = asyncio.create_task(m.stores_loaded())
    await asyncio.sleep(0)
    assert not warten.done()
    langsam.weiter.set()
    await warten
    assert "neu" in m.users
    await zugriff

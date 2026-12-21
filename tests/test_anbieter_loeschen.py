"""Anbieter löschen (providers.remove): Zugang leeren, Verweise auf ``<anbieter>:…``-Modelle entfernen."""
from __future__ import annotations

import pytest

from _lm import load

PV = load("providers")


def _cfg():
    return {
        "providers": [
            {"id": "main", "type": "main"},
            {"id": "foundry", "type": "foundry", "enabled": False, "mode": "always", "endpoint": "https://x", "key": "k",
             "extra_models": ["a"], "models": [{"id": "claude-x"}]},
            {"id": "anthropic", "type": "anthropic", "enabled": True, "mode": "fallback", "key": "sk", "models": [{"id": "c"}]},
        ],
        "model_access": {"foundry:claude-x": ["u1"], "anthropic:c": ["u2"], "llama": ["u1"]},
        "billing": {"prices": {"foundry:claude-x": {"in": 1}, "anthropic:c": {"in": 2}}, "fallback_model": "foundry:claude-x",
                    "usd_eur": 0.86},
        "model_groups": {"assign": {"foundry:claude-x": "g", "llama": "g"}, "seen": {"foundry:claude-x": 1, "llama": 2},
                         "order": ["foundry:claude-x", "llama"]},
        "governance": {"modellzulassung": {"modelle": {"foundry:claude-x": {"zugelassen": True}, "llama": {}}}},
    }


def test_entfernt_zugang_und_verweise():
    cfg = _cfg()
    out = PV.remove(cfg, "foundry")
    f = next(p for p in out["providers"] if p["id"] == "foundry")
    assert f["enabled"] is False and f["key"] == "" and f["endpoint"] == "" and f["models"] == [] and f["extra_models"] == []
    assert out["model_access"] == {"anthropic:c": ["u2"], "llama": ["u1"]}
    assert out["billing"]["prices"] == {"anthropic:c": {"in": 2}}
    assert out["billing"]["fallback_model"] == "" and out["billing"]["usd_eur"] == 0.86
    assert out["model_groups"] == {"assign": {"llama": "g"}, "seen": {"llama": 2}, "order": ["llama"]}
    assert out["governance"]["modellzulassung"]["modelle"] == {"llama": {}}


def test_anderer_anbieter_und_eingabe_bleiben():
    cfg = _cfg()
    out = PV.remove(cfg, "foundry")
    a = next(p for p in out["providers"] if p["id"] == "anthropic")
    assert a["enabled"] and a["key"] == "sk"
    assert [p["id"] for p in out["providers"]] == ["main", "foundry", "anthropic"]
    assert "foundry:claude-x" in cfg["model_access"]  # Eingabe unverändert


def test_notfallmodell_eines_anderen_anbieters_bleibt():
    cfg = _cfg()
    cfg["billing"]["fallback_model"] = "anthropic:c"
    assert PV.remove(cfg, "foundry")["billing"]["fallback_model"] == "anthropic:c"


def test_hauptanbieter_nicht_loeschbar():
    with pytest.raises(ValueError):
        PV.remove(_cfg(), "main")


def test_leere_konfiguration():
    out = PV.remove({}, "anthropic")
    assert [p["id"] for p in out["providers"]] == ["main", "foundry", "anthropic"]

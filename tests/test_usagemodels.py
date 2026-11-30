"""Nutzung je Modell (usagemodels.py) – Seite „Nutzung“ in den persönlichen Einstellungen."""

from datetime import date

from _lm import load

UM = load("usagemodels")


def test_aufrufe_werden_je_modell_gezaehlt():
    day = {"requests": 0, "prompt": 0, "completion": 0}
    UM.add(day, "llama", 100, 20)
    UM.add(day, "llama", 50, 5, task=True)
    UM.add(day, "whisper", 0, 0)
    UM.add(day, "", 1, 1)
    assert day["models"]["llama"] == {"requests": 2, "prompt": 150, "completion": 25, "task_requests": 1}
    assert day["models"]["whisper"]["requests"] == 1
    assert day["models"][UM.OTHER]["requests"] == 1  # ohne Modellnamen: „anderes Modell“


def test_viele_modelle_an_einem_tag_wachsen_nicht_unbegrenzt():
    day = {}
    for i in range(UM.MAX_MODELS_PER_DAY + 5):
        UM.add(day, f"m{i}", 1, 1)
    assert len(day["models"]) == UM.MAX_MODELS_PER_DAY + 1
    assert day["models"][UM.OTHER]["requests"] == 5


def test_bericht_je_zeitraum_mit_kosten_und_ohne_alte_tage():
    usage = {
        "2026-11-01": {"requests": 3, "prompt": 30, "completion": 3, "models": {"llama": {"requests": 3, "prompt": 30, "completion": 3}}},
        "2026-11-29": {"requests": 2, "prompt": 200, "completion": 20,
                       "models": {"llama": {"requests": 1, "prompt": 100, "completion": 10},
                                  "foundry:gpt": {"requests": 1, "prompt": 100, "completion": 10}}},
        "2026-11-30": {"requests": 5, "prompt": 500, "completion": 50,
                       "models": {"qwen": {"requests": 4, "prompt": 400, "completion": 40, "task_requests": 1}}},
    }
    ledger = {"2026-11-29": {"foundry:gpt": {"requests": 1, "eur": 0.0123}}, "2026-10-01": {"foundry:gpt": {"eur": 5}}}
    today = date(2026, 11, 30)
    r = UM.ranges(usage, ledger, today)
    assert set(r) == {"1", "7", "30", "90"}
    assert [x["model"] for x in r["1"]["models"]] == ["qwen"]
    assert r["1"]["untracked"] == {"requests": 1, "tokens": 110}  # vor der Zählung je Modell
    week = {x["model"]: x for x in r["7"]["models"]}
    assert set(week) == {"qwen", "llama", "foundry:gpt"}
    assert week["foundry:gpt"]["eur"] == 0.0123
    assert week["qwen"]["task_requests"] == 1
    assert [x["model"] for x in r["7"]["models"]][0] == "qwen"  # nach Tokens sortiert
    month = {x["model"]: x for x in r["30"]["models"]}
    assert month["llama"]["requests"] == 4 and month["llama"]["days"] == 2
    assert month["foundry:gpt"]["eur"] == 0.0123  # Oktober zählt nicht
    assert r["90"]["since"] == "2026-09-02"


def test_kaputte_eintraege_stoeren_nicht():
    assert UM.report({"2026-11-30": None, "2026-11-29": {"models": {"x": None}}}, {"2026-11-30": {"y": None}}, "2026-01-01") == []
    assert UM.untracked({}, "2026-01-01") == {"requests": 0, "tokens": 0}

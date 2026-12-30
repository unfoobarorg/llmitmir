"""Constants for LLMitMir."""
from __future__ import annotations

DOMAIN = "llmitmir"
VERSION = "2.11.0"

PANEL_URL = "llmitmir"
PANEL_TITLE = "LLMitMir"
PANEL_ICON = "mdi:robot-outline"
STATIC_URL = "/llmitmir_static"
PANEL_ELEMENT = "llmitmir-panel"

STORAGE_VERSION = 1
CONFIG_STORE_KEY = "llmitmir.config"
BILLING_STORE_KEY = "llmitmir.billing"
EWS_STORE_KEY = "llmitmir.ews"
CTXSTATS_STORE_KEY = "llmitmir.ctxstats"  # Monitoring der Kontextauslastung (ctxstats.py): nur Zähler
MELDUNGEN_STORE_KEY = "llmitmir.meldungen"  # Meldestelle (meldestelle.py): Meldungen und Stand des Versands
# Admin-Einstellungen aller Governance-Pakete (governance.py) in CONFIG_STORE_KEY, je Paket ein Unterschlüssel
GOVERNANCE_KEY = "governance"

# Key modes chosen by the admin
KEY_SHARED = "shared"            # one central key for everybody
KEY_PER_USER_ADMIN = "per_user_admin"  # admin enters one key per user
KEY_PER_USER_OWN = "per_user_own"      # every user enters an own key
KEY_MODES = (KEY_SHARED, KEY_PER_USER_ADMIN, KEY_PER_USER_OWN)

# Key for scheduled tasks, chosen by the admin
TASK_KEY_SAME = "same"      # tasks use the normal key
TASK_KEY_SHARED = "shared"  # one central task key for all tasks of everybody
TASK_KEY_USER = "user"      # every user chooses (same / own task key / central task key)
TASK_KEY_OWN = "own"        # every user must use an own task key – no central key, no shared one
TASK_KEY_MODES = (TASK_KEY_SAME, TASK_KEY_SHARED, TASK_KEY_USER, TASK_KEY_OWN)
TASK_KEY_CHOICES = ("same", "own", "shared")  # per-user choice in TASK_KEY_USER and TASK_KEY_OWN mode
TASK_USAGE_DAYS = 60

# Presets for OpenAI-compatible providers
PRESETS = {
    "saia": {
        "name": "SAIA (GWDG / KISSKI)",
        "base_url": "https://chat-ai.academiccloud.de/v1",
        "transcription_model": "whisper-large-v3",
        "defaults": {
            "chat": "glm-5.3",
            "agent": "deepseek-v4.1-flash-1017",
            "vision": "qwen3.5-397b-a17b",
            "title": "deepseek-v4.1-flash-1017",
        },
        "hint": "Open-weight models on GWDG hardware. Limits: 10 requests/10 s, 800/hour, 800/day per key.",
    },
    "openai_compatible": {
        "name": "OpenAI-compatible (custom)",
        "base_url": "",
        "transcription_model": "whisper-1",
        "defaults": {},
        "hint": "",
    },
}

DEFAULT_CONTEXT = 128_000
# Context windows of known models (tokens); admins can override per model.
# Kontextfenster laut GWDG-Modellliste (docs.hpc.gwdg.de/services/ai-services/chat-ai/models/, Stand 25.11.2026).
# Das ist, was das Modell kann; nennt der Server bei einer zu langen Anfrage eine kleinere Grenze, gilt die (ctxlimit.py).
KNOWN_CONTEXT = {
    "deepseek-v4-flash-0731": 1_000_000,
    "glm-5.3-flash": 1_000_000,
    "qwen3.5-397b-a17b": 256_000,
    "qwen3.6-35b-a3b": 262_144,
    "qwen3.8-27b": 262_144,
    "qwen3-coder-next": 256_000,
    "qwen3-30b-a3b-instruct-2507": 256_000,
    "qwen3-omni-30b-a3b-instruct": 256_000,
    "gemma-4-31b-it": 256_000,
    "meta-llama-3.1-8b-instruct": 128_000,
    # nicht mehr in der GWDG-Liste; Werte aus der ersten Version, falls ein Anbieter sie noch hat
    "deepseek-v4.1-flash-1017": 128_000,
    "glm-5.3": 200_000,
    "eurollm-22b-instruct-2512": 32_000,
    "mistral-large-4-1t-a52b": 256_000,
}

# Agent limits
MAX_STEPS_CHAT = 30         # expert view: before the limit the person is asked whether more steps may be used
MAX_STEPS_CHAT_SIMPLE = 40  # simple view: a little more room before LLMitMir asks how to continue
MAX_STEPS_COWORK = 60
MAX_STEPS_TASK_HEAVY = 150  # geplante Aufgabe, die als besonders aufwaendig markiert ist
MAX_STEPS_SUB = 40          # Teilaufgabe (Unterchat): ein klar umrissener Auftrag
SUB_PARALLEL = 3            # so viele Teilaufgaben laufen je Person gleichzeitig (SAIA antwortet sonst schnell mit 429)
SUB_PER_RUN = 8             # so viele Teilaufgaben darf ein Lauf des Hauptchats starten
SUB_PER_RUN_SUB = 3         # so viele darf ein Lauf einer Teilaufgabe der ersten Ebene starten (zweite Ebene)
MAX_STEPS_MORE = 15         # steps added each time the person (expert view) allows a little more
MAX_STEPS_MORE_LOTS = 100   # … or a lot more, when the person does not want to be asked again soon
MORE_STEPS = {"once": MAX_STEPS_MORE, "lots": MAX_STEPS_MORE_LOTS}  # answer to "more steps?" -> steps added (deny: none)
# „Zum Ende kommen“ und „Stopp“ in der Meldung über dem Eingabefeld: so viele Modellaufrufe bleiben ab jetzt noch.
# Das Modell erfährt, dass es zum Ende kommen soll; die Frage kommt in diesem Lauf nicht wieder.
STEPS_LEFT = {"wrap": 15, "stop": 2}
PROGRESS_NUDGE_STEPS = 4  # remind the model when the visible step list has not moved for this many steps
WRAPUP_STEPS = 4  # from this many steps before the limit the model is told to wrap up; the last step has no tools
TOOL_RESULT_MAX_CHARS = 24_000

# Model choice
AUTO = "auto"                  # default model "automatic": best fit for the role right now (see models.py)
MODEL_POLL_SECONDS = 180       # reload /models (status, demand, new releases); SAIA does not count this call
SLOW_AFTER_INTERACTIVE = 20    # no output yet after this long in a chat/cowork: recommend a less loaded model
SLOW_AFTER_VOICE = 7           # Gespräch: nach so vielen Sekunden ohne Ausgabe übernimmt das nächste schnelle Modell
SLOW_AFTER_TASK = 180          # … in a scheduled task with an automatic model: switch to the alternative by itself
STALL_AFTER = 300              # schon begonnene Antwort: so lange ohne neues Token gilt sie als abgebrochen (Fehler im Chat)
SLOW_MEMORY = 600             # a model that hung counts as overloaded for this long (unless it answers quickly again)
FAST_FIRST_TOKEN = 10          # first output within this many seconds clears that mark
NEW_MODEL_DAYS = 14            # models first seen within this many days are marked "neu"

# External (usage-billed) models
EXT_MODELS_REFRESH = 6 * 3600  # look for new deployments / models this often
FALLBACK_AFTER = 30 * 60       # a scheduled task allowed to move to an external model does so once the main provider
                               # has been blocked (limit, 429) for longer than this
EFFORT_CHAT = "medium"         # Claude: Standard-Effort für Chats (sonst Chat → Admin-Standard des Modells, effort.py) …
EFFORT_AGENT = "high"          # … and for coworks and scheduled tasks

# Retry policies (seconds)
RETRY_INTERACTIVE_MAX_WAIT = 240
RETRY_TASK_MAX_WAIT = 6 * 3600

# Event names sent to subscribed frontends
EVT = "llmitmir_event"

KIND_CHAT = "chat"
KIND_CODE = "code"        # LLMitMir Code (ersetzt Cowork, ADR-0016)
KIND_COWORK = "cowork"    # frühere Art: wird beim Laden zu "code" (codeenv.migrate_kind)
KIND_TASK_RUN = "task_run"

PERM_ALLOW = "allow"
PERM_ASK = "ask"
PERM_DENY = "deny"

# Dashboards (dashboards.py, access.py, boards.py)
TILE_KINDS = ("stat", "chart", "alert", "table", "list", "progress", "matrix", "gauge", "scene", "text")
HA_MODES = ("state", "history", "statistics", "calendar", "todo", "template")
GRID_COLS = 12               # Desktop; Tablet (6) und Handy (4) leitet die Oberfläche daraus ab
MAX_DASHBOARDS = 20          # je Person
MAX_PLACEMENTS = 60          # je Dashboard
MAX_TILES = 100              # je Person (HA- und Modell-Kacheln zusammen)
MAX_SCENES = 4               # 3D-Kacheln je Dashboard (Browser erlauben nur rund 16 WebGL-Kontexte)
MAX_TILE_DATA = 64 * 1024    # Bytes je Datensatz
MAX_SHARE_USERS = 20         # persönliche Freigaben je Kachel / Dashboard
TILE_RUN_BUDGET = 96         # Modell-Läufe je Person und Tag (Admin einstellbar, 0 = ohne Grenze)
TILE_MIN_INTERVAL = 15 * 60  # kürzester Abstand zweier geplanter Läufe einer Kachel (Sekunden)
TILE_KEEP_RUNS = 10          # so viele Lauf-Chats behält eine Kachel-Aufgabe, ältere werden gelöscht
TILE_PARALLEL = 1            # gleichzeitige Läufe in der Kachel-Spur (Admin: 1–3)
MAX_STEPS_TILE = 30          # Schritte je Kachel-Lauf …
MAX_STEPS_TILE_HEAVY = 60    # … und je Lauf einer als aufwändig markierten Kachel
ORIGIN_DASHBOARD = "dashboard"  # Kennzeichen einer Kachel-Aufgabe (task["origin"])

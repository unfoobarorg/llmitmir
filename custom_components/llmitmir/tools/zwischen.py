"""Zwischenprompts: was während eines Laufs ankommt, ordnet das laufende Modell selbst ein (warteschlange.py).

Nur in der Expertenansicht und nur in Läufen, in die etwas eingeschleust wurde, steht das Werkzeug zur Wahl. Die
Entscheidung erscheint als graue Zeile unter dem Eintrag.
"""
from __future__ import annotations

from . import Tool, obj, register


async def zwischenprompt_einordnen(ctx, a: dict):
    return await ctx.manager.classify_queued(ctx, a)


register(Tool(
    "zwischenprompt_einordnen", "zwischen",
    "Ordnet einen Eintrag ein, der während deiner Arbeit dazukam (Nachricht der Person oder Meldung eines Unterchats): "
    "eingebaut (passt in die laufende Aufgabe), geaendert (ändert die Aufgabe, du richtest dich neu aus) oder danach "
    "(eigene Sache, kommt nach der laufenden Aufgabe). Unsicher → danach. Rufe es zusammen mit deinem nächsten "
    "Werkzeug auf, nicht als eigenen Schritt.",
    obj({"id": {"type": "string", "description": "id des Eintrags (aus dem Hinweis)"},
         "art": {"type": "string", "enum": ["eingebaut", "geaendert", "danach"]},
         "satz": {"type": "string", "description": "ein kurzer Satz für die Person, z. B. „Ich nehme Berlin statt "
                  "Hamburg.“"}}, ["id", "art", "satz"]),
    zwischenprompt_einordnen, label="Zwischenprompt einordnen", icon="mdi:call-merge"))

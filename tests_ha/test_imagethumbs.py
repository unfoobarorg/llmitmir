"""Miniaturen verarbeiteter Bilder (Rückmeldung L1): Liest ein Werkzeug ein Foto, hält der Werkzeugschritt eine kleine
Vorschau fest – mit der Datei im Arbeitsbereich, aber nie im Text für das Modell."""
from __future__ import annotations

import base64
import io
import json


async def test_file_read_on_a_photo_keeps_a_small_preview(hass, llmitmir, hass_admin_user):
    from PIL import Image

    from custom_components.llmitmir.agent import Run, ToolContext

    m = llmitmir["manager"]
    uid = hass_admin_user.id
    created = await m.create_chat(uid, "chat")
    st = await m.user_store(uid)
    chat = await st.async_get_chat(created["id"])
    b = io.BytesIO()
    Image.new("RGB", (1600, 1200), (10, 120, 200)).save(b, "PNG")
    await st.async_write_file("chat", chat["id"], "foto.png", b.getvalue())

    seen: list = []

    async def fake_complete(model, msgs, **kw):
        seen.append((model, msgs))
        return "Ein blaues Bild"

    m.default_model = lambda user_id, role: "bildmodell"
    ctx = ToolContext(m, hass_admin_user, st, chat, Run(id="r1", user_id=uid, chat_id=chat["id"], kind="chat"), None)
    ctx.complete = fake_complete
    msg = await ctx.execute({"id": "c1", "type": "function",
                             "function": {"name": "file_read", "arguments": json.dumps({"name": "foto.png"})}})

    assert msg["status"] == "ok" and "blaues Bild" in msg["content"] and seen and seen[0][0] == "bildmodell"
    (img,) = msg["images"]
    assert img["name"] == "foto.png" and img["file"] == {"scope": "chat", "owner": chat["id"], "name": "foto.png"}
    assert img["src"].startswith("data:image/jpeg;base64,")
    prev = Image.open(io.BytesIO(base64.b64decode(img["src"].split(",", 1)[1])))
    assert prev.format == "JPEG" and max(prev.size) == 480
    assert ctx.images_seen == []                                     # nichts hängt am nächsten Aufruf
    assert "data:image" not in ToolContext._tool_content(msg, set())  # das Modell bekommt nur den Text

    # ein Aufruf ohne Bild hat kein Feld „images“
    await st.async_write_file("chat", chat["id"], "notiz.txt", b"Hallo")
    msg2 = await ctx.execute({"id": "c2", "type": "function",
                              "function": {"name": "file_read", "arguments": json.dumps({"name": "notiz.txt"})}})
    assert msg2["status"] == "ok" and "images" not in msg2

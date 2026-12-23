"""Saving and deleting skills, credentials and scheduled tasks – shared by the panel (ws.py) and the model's tools."""
from __future__ import annotations

from . import credentials as C
from . import sharing as SH
from . import policy as P
from . import roletasks as RTK
from . import skillcheck as SK
from . import styleprofile as SP
from . import connectors as CN
from . import codeenv as CE
from . import datenklasse as DK
from . import klassenantrag as KA
from . import audit as AU
from . import modellgate as KG
from .const import ORIGIN_DASHBOARD
from .cron import schedule_to_cron
from .storage import new_id, now

MASK = "•••"


# ---------------------------------------------------------------- Datenklasse lockern (klassenantrag.py)
def klasse_protokoll(m, user_id: str, art: str, obj: dict, von: str, nach: str, tool: str, outcome: str = "ok", admin: bool = False) -> None:
    """Antrag, Entscheidung oder Änderung einer Datenklasse ins Zugriffsprotokoll – ohne Begründung."""
    agent = {"id": f"{'admin' if admin else 'person'}-{user_id}", "kind": "admin" if admin else "person", "owner": user_id}
    m.audit.record(AU.EV_ADMIN if admin else AU.EV_RULE, agent, "", tool=tool, target=KA.protokoll(art, obj, von, nach),
                   outcome=outcome, decision="rule")


def klasse_pruefen(m, user_id: str, art: str, alt: dict | None, neu: dict, admin: bool) -> None:
    """Direkt vor dem Ablegen eines Projekts oder Zugangs: Lockern nur als Admin, jede Änderung ins Protokoll."""
    cfg = m.config.data
    gewollt = KA.klasse(art, neu, cfg)
    try:
        wechsel = KA.anwenden(cfg, art, alt, neu, admin)
    except KA.NurAdmin:
        klasse_protokoll(m, user_id, art, neu, KA.klasse(art, alt, cfg), gewollt, "klasse_geaendert", "denied")
        raise
    if wechsel:
        klasse_protokoll(m, user_id, art, neu, *wechsel, "klasse_geaendert", admin=admin and KA.lockert(*wechsel))


async def klasse_vor_umzug(m, st, chat: dict) -> bool:
    """Bevor ein Chat sein Projekt verlässt: Bei aktiver Policy die Klasse festhalten, die er dort hat. Sonst verlöre ein
    Chat, der seit dem Einschalten noch nicht gelaufen ist, sie mit dem Umzug. Bei True speichert der Aufrufer den Chat."""
    cfg = m.config.data
    if not DK.policy_aktiv(cfg) or not chat.get("messages"):
        return False
    quellen = KG.stand(cfg, st, chat).quellen
    await KG.merken(m, st, chat, [{**q, "personenbezogen": bool(q.get("personenbezogen"))} for q in quellen])
    return bool(quellen)


async def save_skill(m, user_id: str, st, s: dict, check_delay: float = 0) -> dict:
    """Skill speichern. Die Zugangsliste (``credentials``) darf Verbindungen von Konnektoren enthalten: Das ordnet den Skill
    ihnen zu (n:n, ADR-0021) – der Skill bleibt ein normaler Skill."""
    sid = s.get("id") or new_id("s")
    old = st.meta["skills"].get(sid, {"created": now()})
    name = str(s.get("name") or old.get("name") or "").strip()
    if not name:
        raise ValueError("Name fehlt")
    if SK.name_conflict(name, m.config.data):
        raise ValueError(f"„{name}“ ist der Name einer zentralen Vorgabe dieser Installation – bitte einen anderen Namen wählen.")
    skill = dict(old, id=sid, name=name[:80], description=str(s.get("description") or "")[:1024],
                 body=str(s.get("body") or ""), credentials=list(s.get("credentials") or []),
                 enabled=bool(s.get("enabled", True)),
                 # „Nur für interne Modelle“ (datalock.py); fehlt das Feld (Änderung im Chat), bleibt es, wie es war
                 internal_only=bool(s.get("internal_only", old.get("internal_only", False))), updated=now())
    if s.get(SP.MARK):
        skill[SP.MARK] = True  # das Stilprofil der Person (styleprofile.py); bleibt es, auch wenn sie es umbenennt
    if SK.policies(m.config.data):
        # bis die Prüfung durch ist, sieht kein Modell den Skill (skillcheck.py); alte Befunde bleiben zum Vergleich
        skill["check"] = dict(old.get("check") or {}, pending=True, state="pending", hash="")
    st.meta["skills"][sid] = skill
    await st.async_save_meta()
    m.emit(user_id, {"type": "meta", "section": "skills"})
    SK.schedule(m, user_id, st, sid, delay=check_delay)
    return skill


async def link_skills(m, user_id: str, st, cred_id: str, add: list[str] | None = None, remove: list[str] | None = None) -> list[dict]:
    """Skills einer Verbindung zuordnen oder von ihr lösen (Seite „Plugins → Konnektoren“). Gibt die Skills der Verbindung
    danach zurück."""
    conn = st.meta["credentials"].get(cred_id)
    if not conn or not conn.get("connector_id"):
        raise ValueError("Diese Verbindung gibt es nicht (mehr).")
    unknown = [i for i in [*(add or []), *(remove or [])] if i not in st.meta["skills"]]
    if unknown:
        raise ValueError("Skill nicht gefunden.")
    for sid in CN.set_links(st.meta["skills"], cred_id, add, remove):
        sk = st.meta["skills"][sid]
        sk["updated"] = now()
        sk["rev"] = int(sk.get("rev") or 0) + 1  # offene Skill-Seiten merken die Änderung (Auto-Save-Version)
        sk["changed_by"] = user_id
    await st.async_save_meta()
    m.emit(user_id, {"type": "meta", "section": "skills"})
    return CN.skills_of(st.meta["skills"], cred_id)


async def delete_skill(m, user_id: str, st, sid: str) -> None:
    st.meta["skills"].pop(sid, None)
    await st.async_delete_scope("skill", sid)
    await st.async_save_meta()
    m.emit(user_id, {"type": "meta", "section": "skills"})


def allow_central(m) -> bool:
    """Hat der Admin zentrale Systemzugänge erlaubt?"""
    return bool((m.config.data.get("credentials_policy") or {}).get("allow_central"))


def build_credential(st, c: dict, allow_central: bool = False, require_scope: bool = False) -> dict:
    """Validated credential record from panel/tool input (secrets equal to MASK stay unchanged).

    Einstufung (policy.py): Pflicht für neue Zugänge aus dem Chat (``require_scope``), im Panel verlangt sie das
    Formular; zentrale Systemzugänge nur, wenn der Admin sie erlaubt."""
    cid = c.get("id") or new_id("k")
    old = st.meta["credentials"].get(cid, {"created": now(), "fields": {}})
    scope = P.clean_scope(c.get("scope"), allow_central, old.get("scope"), required=require_scope and not old.get("id"))
    typ = c.get("type") or old.get("type") or "other"
    if typ not in C.TYPES:
        raise ValueError(f"Unbekannter Typ „{typ}“ (möglich: {', '.join(C.TYPES)})")
    fields = dict(old.get("fields") or {})
    for k, v in (c.get("fields") or {}).items():
        if v == MASK:
            continue  # unchanged secret
        fields[str(k)[:60]] = str(v)
    for k in c.get("remove_fields") or []:
        fields.pop(k, None)
    svc = None
    if typ in ("gwdg", "ews"):
        known = C.TYPES[typ]["services"]
        raw = c["services"] if c.get("services") is not None else old.get("services")
        svc = [k for k in known if k in (raw if raw is not None else C.TYPES[typ]["default_services"])]
        if not svc:
            raise ValueError("Wähl aus, wofür der Zugang gilt: E-Mail-Postfach, Kalender und/oder Kontakte.")
    fields = C.normalize_fields(typ, fields, svc)
    if typ == "gwdg":
        if not fields.get("username"):
            raise ValueError("Für den GWDG-Zugang brauchen wir die GWDG-E-Mail-Adresse.")
        if not fields.get("password"):
            raise ValueError("Für den GWDG-Zugang brauchen wir dein GWDG-Passwort.")
    if typ == "ews":
        if not str(fields.get("url") or "").strip():
            raise ValueError("Für einen Exchange-Zugang brauchen wir die EWS-Adresse (…/EWS/Exchange.asmx).")
        if not str(fields.get("username") or "").strip():
            raise ValueError("Für einen Exchange-Zugang brauchen wir den Benutzernamen.")
        if not str(fields.get("password") or "").strip():
            raise ValueError("Für einen Exchange-Zugang brauchen wir das Passwort.")
    name = str(c.get("name") or old.get("name") or "").strip() or {"gwdg": "GWDG-Exchange", "ews": "Exchange"}.get(typ, "")
    if not name:
        raise ValueError("Name fehlt")
    for other in st.meta["credentials"].values():
        if other["id"] != cid and other.get("name", "").casefold() == name.casefold():
            raise ValueError("Es gibt schon einen Zugang mit diesem Namen")
    rotated = {}
    if old.get("id") and C.secret_changes(old, {"type": typ, "fields": fields,
                                               "secret_fields": c.get("secret_fields") or old.get("secret_fields")}):
        # new password/token: external use counts again from zero, so the person sees whether the new one was used
        rotated = {"secret_changed": now(), "ext_uses_since": 0,
                   "ext_uses_before": int(old.get("ext_uses") or 0)}
    cred = dict(old, **rotated, id=cid, name=name[:80], type=typ, fields=fields, notes=str(c.get("notes") or "")[:2000],
                # Ablaufdatum (optional, JJJJ-MM-TT): die Oberfläche warnt vorher, statt dass ein Lauf nachts scheitert
                valid_until=str(c.get("valid_until") or old.get("valid_until") or "")[:10],
                secret_fields=list(c.get("secret_fields") or old.get("secret_fields") or []),
                project_ids=list(c["project_ids"] or []) if "project_ids" in c else list(old.get("project_ids") or []),
                # released for external models (Claude, or models the main provider marks external)? Closed unless the person opens it explicitly.
                external=bool(c["external"]) if "external" in c else bool(old.get("external")),
                # weitere Server, an die der Zugang ohne Rückfrage gehen darf (die aus den Adressfeldern gelten immer)
                hosts=C.clean_hosts(c["hosts"]) if "hosts" in c else list(old.get("hosts") or []),
                # „nur lesen“ für Zugänge ohne Dienste (credentials.read_only): schreibende Aufrufe werden abgelehnt
                readonly=bool(c["readonly"]) if "readonly" in c else bool(old.get("readonly")),
                # Bearer-Token einer GitLab-Instanz: Ablauf und Rechte werden bei der Prüfung ausgelesen (credcheck.py);
                # ohne Haken erkennt LLMitMir sie am Vorsatz „glpat-“
                gitlab=bool(c["gitlab"]) if "gitlab" in c else bool(old.get("gitlab")),
                updated=now())
    # Datenklasse und „personenbezogen“ (KI-Strategie P0.3): wählbar bei eigenen Zugängen, bei Konnektor-Zugängen geerbt
    cred.update(DK.zugang_felder(c, old))
    if scope:
        cred["scope"] = scope  # eigener Zugang, persönliche Zugangsdaten oder zentraler Systemzugang
    if svc is not None:
        cred["services"] = svc  # GWDG: wofür der Zugang gilt (Postfach, Kalender, Kontakte)
        # … und je Dienst nur lesen (Standard) oder auch schreiben – die Werkzeuge halten sich daran
        raw_acc = c["access"] if isinstance(c.get("access"), dict) else (old.get("access") or {})
        cred["access"] = {k: ("write" if raw_acc.get(k) == "write" else "read") for k in svc}
    else:
        cred.pop("services", None)
        cred.pop("access", None)
    if rotated or (old.get("fields") or {}) != fields or old.get("services") != cred.get("services") \
            or bool(old.get("gitlab")) != bool(cred.get("gitlab")):
        # andere Adresse, anderer Benutzer oder neues Geheimnis: die alte Pruefung sagt nichts mehr aus
        cred.pop("check", None)
    return cred


def check_free(m, old: dict | None) -> None:
    """Neue freie Zugänge (ohne Konnektor) nur, wenn der Admin sie erlaubt."""
    if not old and not CN.free_allowed(m.config.data):
        raise ValueError("Eigene Zugänge ohne Konnektor hat der Admin abgeschaltet. Verbinde stattdessen einen Konnektor "
                         "(Seite „Plugins → Konnektoren“).")


async def save_credential(m, user_id: str, st, c: dict, connector: dict | None = None, admin: bool = False) -> dict:
    """Zugang speichern. ``admin``: Ein Admin speichert im Panel und darf die Datenklasse lockern (klassenantrag.py). Mit ``connector`` entsteht bzw. ändert sich eine Verbindung (connectors.py): dessen feste
    Felder gelten immer; ein vorhandener Konnektor-Zugang behält seine festen Felder, egal was das Formular schickt."""
    old = st.meta["credentials"].get(c.get("id") or "")
    if connector is None:
        check_free(m, old)
        c = matrix_guard(old, c)
    cred = build_credential(st, c, allow_central=allow_central(m))
    k = connector or CN.by_id(m.config.data, (old or {}).get("connector_id"))
    if connector is not None:
        cred["connector_id"] = connector["id"]
    if k is not None and cred.get("connector_id") == k["id"]:
        CN.enforce(cred, k)
    klasse_pruefen(m, user_id, KA.ZUGANG, old, cred, admin)
    st.meta["credentials"][cred["id"]] = cred
    await st.async_save_meta()
    m.emit(user_id, {"type": "meta", "section": "credentials"})
    return cred


def matrix_guard(old: dict | None, c: dict) -> dict:
    """Matrix-Zugänge entstehen nur über die Geräte-Anmeldung eines Konnektors (ws.py, matrix/*). Im Formular ändern
    sich nur Name, Notiz und Einstellungen – Konto, Gerät und Tresor bleiben, der Typ auch."""
    typ = c.get("type") or (old or {}).get("type")
    if (old or {}).get("type") == "matrix":
        if typ != "matrix":
            raise ValueError("Ein Matrix-Zugang lässt sich nicht in einen anderen Typ umwandeln.")
        return {k: v for k, v in c.items() if k not in ("fields", "remove_fields", "secret_fields")}
    if typ == "matrix":
        raise ValueError("Matrix-Zugänge entstehen über die Anmeldung beim Matrix-Konnektor (Seite „Plugins → "
                         "Konnektoren“), nicht über dieses Formular.")
    return c


async def rename_credential(m, user_id: str, st, cid: str, name: str) -> dict:
    """Nur den Namen ändern (Menü der Zugangsliste). Skills und Aufträge, die den Zugang mit seinem alten Namen
    ansprechen (``{{cred:Name:feld}}``), merken sich den neuen Namen nicht – die Ids der Verknüpfungen bleiben."""
    cred = st.meta["credentials"].get(cid)
    if not cred:
        raise ValueError("Zugang nicht gefunden")
    cred["name"] = C.clean_name(st.meta["credentials"], cid, name)
    cred["updated"] = now()
    await st.async_save_meta()
    m.emit(user_id, {"type": "meta", "section": "credentials"})
    return cred


async def duplicate_credential(m, user_id: str, st, cid: str, admin: bool = False) -> dict:
    """Kopie eines Zugangs ohne Geheimnisse (credentials.duplicate); sie gilt als neuer freier Zugang."""
    old = st.meta["credentials"].get(cid)
    if not old:
        raise ValueError("Zugang nicht gefunden")
    check_free(m, None)
    cred = C.duplicate(old, new_id("k"), C.copy_name(st.meta["credentials"], old.get("name") or ""), now())
    KA.neu_ohne_lockerung(m.config.data, cred, darf_lockern=admin)  # eine Genehmigung gilt nur für das Original
    st.meta["credentials"][cred["id"]] = cred
    await st.async_save_meta()
    m.emit(user_id, {"type": "meta", "section": "credentials"})
    return cred


async def delete_credential(m, user_id: str, st, cid: str) -> None:
    old = st.meta["credentials"].get(cid)
    if old and old.get("type") == "matrix":
        # Gerät abmelden (wenn entsperrt), Verbindung schließen, Schlüsselspeicher löschen
        await m.matrix.forget(user_id, old, m.session, st.base)
    st.meta["credentials"].pop(cid, None)
    # Skills der Verbindung bleiben (ADR-0021): nur die Zuordnung fällt weg (unten, aus der Zugangsliste)
    for p in st.meta["projects"].values():
        if cid in (p.get("credentials") or []):
            p["credentials"].remove(cid)
    for s in st.meta["skills"].values():
        if cid in (s.get("credentials") or []):
            s["credentials"].remove(cid)
    if hasattr(m, "sync_role_tasks"):  # Pflichtaufgaben, die den Zugang nutzten, warten wieder auf Einrichtung
        m.sync_role_tasks(user_id, st)
    await st.async_save_meta()
    m.emit(user_id, {"type": "meta", "section": "all"})


def build_task(st, t: dict, owner_id: str | None = None) -> dict:
    tid = t.get("id") or new_id("t")
    old = st.meta["tasks"].get(tid, {"created": now(), "runs": []})
    if RTK.is_role_task(old) or str(tid).startswith(RTK.PREFIX):
        # Pflichtaufgaben entstehen und ändern sich nur über die Definition des Admins (roletasks.sync)
        raise PermissionError(RTK.locked_error(old) if RTK.is_role_task(old) else "Diese Kennung ist vergeben.")
    sched = t.get("schedule") or old.get("schedule") or {"type": "daily", "time": "08:00"}
    schedule_to_cron(sched)  # validates
    # Sharing: the owner decides who else sees the task, who may change it and who gets a notification of their own
    share = dict(old.get("share") or {"users": {}})
    if t.get("share") is not None:
        share["users"] = SH.clean((t["share"] or {}).get("users") if isinstance(t["share"], dict) else t["share"])
    share["users"].pop(owner_id or "", None)  # the owner is never part of the share map
    task = dict(old, id=tid, name=str(t.get("name") or "Aufgabe")[:100], prompt=str(t.get("prompt") or ""),
                project_id=t.get("project_id") or None, model=t.get("model") or None, schedule=sched,
                enabled=bool(t.get("enabled", True)), allow_write=list(t.get("allow_write") or []),
                tool_groups=t.get("tool_groups") or None, notify=t.get("notify") or "always",
                requires=[r for r in (t.get("requires", old.get("requires")) or []) if r in ("werkbank",)],
                requires_note=str(t.get("requires_note", old.get("requires_note")) or "")[:1500],
                external_fallback=bool(t.get("external_fallback", old.get("external_fallback"))),
                # besonders aufwaendig: bis zu 150 statt 60 Schritte je Lauf
                heavy=bool(t.get("heavy", old.get("heavy"))),
                # Zugänge, die ein unbeaufsichtigter Lauf nutzen darf (policy.py) – fragen kann er nicht
                cred_allow=(P.clean_cred_allow(t["cred_allow"], st.meta["credentials"]) if t.get("cred_allow") is not None
                            else list(old.get("cred_allow") or [])),
                share=share, updated=now())
    # LLMitMir Code: Ordner, in dem die Läufe arbeiten (GitLab/Nextcloud); ohne Angabe der Arbeitsbereich wie bisher
    env = t["env"] if "env" in t else old.get("env")
    if env and (env.get("art") if isinstance(env, dict) else None) != CE.ART_WORKSPACE:
        task["env"] = CE.clean_env(env, st.meta["credentials"])
    else:
        task.pop("env", None)
    # Nach einem Vorschlag des Admins eingerichtet (skillcheck.py): Die Verknüpfung mit dem zentralen Skill setzt nur
    # der Einrichtungs-Chat (tools/manage.py prüft sie); das Panel lässt sie, wie sie ist.
    central_id = t["central_skill_id"] if "central_skill_id" in t else old.get("central_skill_id")
    if central_id:
        task["central_skill_id"] = str(central_id)[:40]
    else:
        task.pop("central_skill_id", None)
    # Kachel-Aufgabe (boards.py): Herkunft, Kachel und das Schreibrecht in die eigene Kachel bleiben, egal was
    # der Aufrufer schickt. Jede andere Aufgabe darf `dashboard_update` nie verwenden.
    origin = old.get("origin") or (ORIGIN_DASHBOARD if t.get("origin") == ORIGIN_DASHBOARD else None)
    if origin == ORIGIN_DASHBOARD:
        task["origin"] = ORIGIN_DASHBOARD
        task["tile_id"] = old.get("tile_id") or str(t.get("tile_id") or "")
        task["allow_write"] = sorted(set(task["allow_write"]) | {"dashboard_update"})
        task["share"] = {"users": {}}
        task.pop("central_skill_id", None)
    else:
        task["allow_write"] = [n for n in task["allow_write"] if n != "dashboard_update"]
    if not task["prompt"].strip():
        raise ValueError("Der Auftrag (Prompt) fehlt")
    if t.get("cred_allow") is not None:
        task.pop("cred_allow_migrated", None)  # die Person hat die Liste angesehen
    if task["heavy"] and not old.get("heavy"):
        task.pop("limit_hit", None)  # gerade freigegeben: die rote Markierung hat sich erledigt
    return task


async def save_task(m, user_id: str, st, t: dict) -> dict:
    task = build_task(st, t, owner_id=user_id)
    st.meta["tasks"][task["id"]] = task
    m.scheduler.plan(user_id, task)
    await st.async_save_meta()
    m.emit_task(user_id, task)
    return task


async def delete_task(m, user_id: str, st, tid: str) -> None:
    if RTK.is_role_task(st.meta["tasks"].get(tid)):
        raise PermissionError(RTK.locked_error(st.meta["tasks"][tid]))
    t = st.meta["tasks"].pop(tid, None)
    if t:
        t["enabled"] = False
        m.scheduler.plan(user_id, t)
    await st.async_save_meta()
    m.emit_task(user_id, t or {"id": tid, "share": {}})

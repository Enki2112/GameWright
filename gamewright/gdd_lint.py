"""GDD lint: what is missing or unclear before anything is generated."""
from typing import List

from .gamespec import GameSpec


def lint(g: GameSpec) -> List[dict]:
    out = []

    def add(sev, where, msg):
        out.append({"severity": sev, "where": where, "message": msg})

    if not g.genre:
        add("warn", "Overview", "No genre stated (e.g. 'Genre: third-person stealth shooter').")
    if not g.camera:
        add("warn", "Overview", "No camera stated (first-person, third-person, top-down).")
    if not g.levels:
        add("error", "Levels", "No levels found. Add '### Level: Name' with one bullet per room.")
    for L in g.levels:
        if not L.rooms:
            add("error", "Level " + L.name, "No rooms listed.")
        ids = {r.id for r in L.rooms}
        if L.rooms and not any("start" in r.tags for r in L.rooms):
            add("warn", "Level " + L.name, "No start room tagged; the first room will be used.")
        if L.rooms and not any("goal" in r.tags for r in L.rooms):
            add("warn", "Level " + L.name, "No goal/exit room tagged; the last mission objective's room will be used.")
        for r in L.rooms:
            if "size_missing" in r.tags:
                add("warn", "Room " + r.name, "No size: add e.g. '12 x 8 m'. A default 8 x 8 m will be used.")
            for c in r.connects:
                if c not in ids:
                    add("error", "Room " + r.name, "Connects to unknown room '{}'.".format(c))
            if not r.connects and len(L.rooms) > 1:
                add("warn", "Room " + r.name, "Not connected to anything; it will be placed but unreachable.")
        if not L.concept_images:
            add("info", "Level " + L.name, "No concept image; the 2D plan will be built from text only.")
    if not g.missions:
        add("warn", "Missions", "No missions found. Add '### Mission: Name (level: X)' with one bullet per objective.")
    for m in g.missions:
        if not m.objectives:
            add("error", "Mission " + m.name, "No objectives.")
        L = g.level(m.level) if m.level else None
        if m.level and L is None:
            add("error", "Mission " + m.name, "Refers to unknown level '{}'.".format(m.level))
        for o in m.objectives:
            if L is not None and o.kind == "reach" and o.target and not g.room(L, o.target):
                add("warn", "Objective " + o.id, "Target '{}' is not a room in {}.".format(o.target, L.name))
    if not any(a.role == "player" for a in g.actors):
        add("warn", "Characters", "No player character described.")
    if not g.ui:
        add("info", "UI", "No screens listed; default splash, main menu, settings, pause, HUD and game over will be generated.")
    for c in g.cutscenes:
        if not c.trigger:
            add("warn", "Cutscene " + c.name, "No trigger (objective, room or event).")
        if not c.exit:
            add("warn", "Cutscene " + c.name, "No exit state (what gameplay resumes into).")
        if c.level and g.level(c.level) is None:
            add("error", "Cutscene " + c.name, "Refers to unknown level '{}'.".format(c.level))
    if not g.music:
        add("info", "Music", "No music zones; one ambient zone per level will be created.")
    return out


def summary(issues: List[dict]) -> str:
    n = {s: sum(1 for i in issues if i["severity"] == s) for s in ("error", "warn", "info")}
    return "{error} error(s), {warn} warning(s), {info} note(s)".format(**n)

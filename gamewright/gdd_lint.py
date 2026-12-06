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
    _lint_props(g, add)
    _lint_placement(g, add)
    if not g.music:
        add("info", "Music", "No music zones; one ambient zone per level will be created.")
    return out


def _lint_placement(g: GameSpec, add) -> None:
    """Enemies, NPCs and items need a room ([[Room]] x N) before Wire can spawn them; never guessed."""
    ids = {r.id for L in g.levels for r in L.rooms}
    for kind, things in (("Actor", [a for a in g.actors if a.role not in ("player", "companion")]), ("Item", g.items)):
        for t in things:
            where = kind + " " + t.name
            if not t.rooms:
                add("info", where, "Not placed in any room; add '[[Room]] x N' so Wire can spawn it.")
            for ref in t.rooms:
                if ref["room"] not in ids:
                    add("error", where, "Placed in unknown room '{}'.".format(ref["room"]))


WALL = 0.2                         # same as blockout.WALL: rooms lose a wall thickness inside
CAPSULE_H, MAX_STEP = 1.92, 0.45   # layout2d.DEFAULT_METRICS


def _m(v: float) -> str:
    return ("%.2f" % v).rstrip("0").rstrip(".")


def _lint_props(g: GameSpec, add) -> None:
    """Props: a size, rooms that exist, fit under the ceiling and on the floor, cover and step heights."""
    for p in g.props:
        where = "Prop " + p.name
        if not p.size_m:
            add("warn", where, "No size: add 'W x D x H m' (e.g. '0.6 x 1.0 x 2.0 m'). It is not placed until it has one.")
        if not p.rooms:
            add("info", where, "Not placed in any room; add '[[Room]] x N' to place it.")
        for ref in p.rooms:
            rooms = [r for L in g.levels for r in L.rooms if r.id == ref["room"]]
            if not rooms:
                add("error", where, "Placed in unknown room '{}'.".format(ref["room"]))
            if not p.size_m:
                continue
            w, d, h = p.size_m
            for r in rooms:
                iw, idp = r.size_m[0] - WALL, r.size_m[1] - WALL
                if h > r.height_m:
                    add("error", where, "{} m tall: does not fit under the {} ceiling ({} m).".format(_m(h), r.name, _m(r.height_m)))
                if not ((w <= iw and d <= idp) or (d <= iw and w <= idp)):
                    add("error", where, "{} x {} m footprint does not fit inside {} ({} x {} m).".format(_m(w), _m(d), r.name, _m(r.size_m[0]), _m(r.size_m[1])))
        if not p.size_m:
            continue
        h = p.size_m[2]
        if p.role == "low_cover" and not 0.8 <= h <= 1.3:
            add("warn", where, "Low cover is usually 0.8 to 1.3 m tall (hidden when crouched, shoot over it standing); this is {} m.".format(_m(h)))
        if p.role == "full_cover" and h < CAPSULE_H:
            add("warn", where, "Full cover should hide a standing character ({} m capsule); this is {} m.".format(_m(CAPSULE_H), _m(h)))
        if p.role == "walkable" and h > MAX_STEP:
            add("info", where, "{} m is higher than the {} m step: the player needs a jump, ramp or steps to get on it.".format(_m(h), _m(MAX_STEP)))


def summary(issues: List[dict]) -> str:
    n = {s: sum(1 for i in issues if i["severity"] == s) for s in ("error", "warn", "info")}
    return "{error} error(s), {warn} warning(s), {info} note(s)".format(**n)

"""Stage 6, Wire: gameplay data for a dressed (or blockout) level, engine-neutral.

Everything comes from the GameSpec and the plan; nothing is invented. Where the GDD leaves a choice open (where in a
room an interactable stands when the objective names no prop, say) Wire uses a stated default and writes a note.

<level>.wire.json
    missions     data-driven state machines: objectives in order, each with the trigger that completes it, then rewards
    triggers     volumes the runtime watches: room (enter), exit, interact, pickup, defeat (spawner kills), talk
    locks        doors into a room that a key item "opens", locked until the player holds the key
    checkpoints  start room, rooms tagged checkpoint, and an autosave when each objective completes
    spawners     enemies / NPCs / animals at spread points in the rooms the GDD lists, clear of doors, props, stairs
    pickups      items in their rooms; the ones an objective collects are marked with it
    companions   follow the player from the start
    music        one zone per room with the GDD's music zone, crossfade time
    sfx          GDD SFX bound to runtime events (event name and why), or left unbound with a note
    ui           screens from templates (GDD list, or the default set)
    save         what a save holds and when the game autosaves
    cutscenes    their trigger bound to an objective or room event
Positions are plan space (metres, x right, y down the page, z up), like blockout.json.
"""
import json
import math
import re
from typing import Dict, List, Optional, Tuple

from .gamespec import GameSpec, slug
from .layout2d import Plan, PlacedRoom

SCHEMA = "gamewright.wire/1"
CROSSFADE = 2.0               # seconds between music zones
MARGIN = 0.8                  # spawn points keep this far from walls
POINT_GAP = 1.5               # and from each other
DOOR_CLEAR = 1.6              # and from door openings
INTERACT_REACH = 1.0          # interact volume grows the prop by this much
DEFAULT_UI = [("splash", "Splash", "splash"), ("main_menu", "Main menu", "main_menu"), ("settings", "Settings", "settings"),
              ("pause", "Pause", "pause"), ("hud", "HUD", "hud"), ("game_over", "Game over", "game_over")]
UI_TEMPLATES = {"splash": "UI_Splash", "main_menu": "UI_MainMenu", "settings": "UI_Settings", "pause": "UI_Pause",
                "hud": "UI_HUD", "game_over": "UI_GameOver", "credits": "UI_Credits", "loading": "UI_Loading", "menu": "UI_Menu"}
SFX_WORDS = [("player.footstep", ("footstep", "step")), ("player.jump", ("jump",)), ("player.land", ("land",)),
             ("player.hurt", ("hurt", "damage", "hit")), ("player.death", ("death", "die", "dies")),
             ("item.pickup", ("pickup", "pick up", "collect")), ("checkpoint.reached", ("checkpoint",)),
             ("door.unlocked", ("unlock", "unlocks")), ("door.opened", ("door opens", "opens a door")),
             ("mission.complete", ("mission complete", "level complete"))]
STOP = {"the", "a", "an", "in", "on", "at", "to", "of", "and", "through", "into", "find", "reach", "activate", "escape",
        "collect", "get", "take", "use", "open", "hack", "talk", "defeat", "kill", "with", "from", "when", "is", "it"}


def _words(text: str) -> set:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP and len(w) > 2}


def _named(things, text: str, room: Optional[PlacedRoom] = None):
    """The thing whose name shares the most words with the text (ties: longer name), or None. The words of the
    objective's room name do not count ("the console in the Generator Room" does not name the generator)."""
    if room is not None:
        text = re.sub(re.escape(room.name), " ", text, flags=re.I)
    tw = _words(text)
    best, score = None, 0
    for t in things:
        s = len(_words(t.name) & tw)
        if s > score or (s == score and s and best is not None and len(t.name) > len(best.name)):
            best, score = t, s
    return best


# ---------------------------------------------------------------- points

def _rect(p) -> Tuple[float, float, float, float]:
    (x, y, _), (sx, sy, _) = p["center"], p["size"]
    return (x - sx / 2, y - sy / 2, x + sx / 2, y + sy / 2)


class Points:
    """Free floor points per room: inside the walls, clear of doors, props and stairs, spread apart."""

    def __init__(self, plan: Plan, data: dict):
        self.plan, self.fh = plan, float(data.get("floor_height", 3.6))
        self.blocked: Dict[str, list] = {}
        for p in data.get("parts", []):
            if p["kind"] in ("prop", "stair"):
                self.blocked.setdefault(p["group"], []).append(_rect(p))
        for d in data.get("doors", []):
            (x, y, _z) = d["center"]
            for room in (d.get("room"), d.get("to")):
                if room:
                    self.blocked.setdefault(room, []).append((x - DOOR_CLEAR, y - DOOR_CLEAR, x + DOOR_CLEAR, y + DOOR_CLEAR))
        self.used: Dict[str, List[Tuple[float, float]]] = {}

    def _ok(self, rid, x, y):
        return not any(b[0] - 0.4 < x < b[2] + 0.4 and b[1] - 0.4 < y < b[3] + 0.4 for b in self.blocked.get(rid, []))

    def take(self, r: PlacedRoom, n: int, near: Optional[Tuple[float, float]] = None) -> List[List[float]]:
        """n points, farthest-first from what is already used (or nearest `near` first)."""
        step = 0.5
        xs = [r.x + MARGIN + step * i for i in range(int((r.w - 2 * MARGIN) / step) + 1)]
        ys = [r.y + MARGIN + step * j for j in range(int((r.d - 2 * MARGIN) / step) + 1)]
        cand = [(x, y) for x in xs for y in ys if self._ok(r.id, x, y)] or [(r.cx, r.cy)]
        used = self.used.setdefault(r.id, [])
        out = []
        for _ in range(n):
            free = [c for c in cand if all(math.hypot(c[0] - u[0], c[1] - u[1]) >= POINT_GAP for u in used)] or cand
            if near is not None and not out:
                pick = min(free, key=lambda c: (math.hypot(c[0] - near[0], c[1] - near[1]), c))
            elif used:
                pick = max(free, key=lambda c: (min(math.hypot(c[0] - u[0], c[1] - u[1]) for u in used), -c[0], -c[1]))
            else:
                pick = min(free, key=lambda c: (math.hypot(c[0] - r.cx, c[1] - r.cy), c))
            used.append(pick)
            out.append([round(pick[0], 3), round(pick[1], 3), round(r.floor * self.fh, 3)])
        return out


def _box(r: PlacedRoom, fh: float) -> Tuple[List[float], List[float]]:
    z0 = r.floor * fh
    return [round(r.cx, 3), round(r.cy, 3), round(z0 + r.height / 2, 3)], [round(r.w, 3), round(r.d, 3), round(r.height, 3)]


# ---------------------------------------------------------------- build

def build(spec: GameSpec, plan: Plan, data: dict) -> dict:
    fh = float(data.get("floor_height", 3.6))
    rooms = {r.id: r for r in plan.rooms}
    pts = Points(plan, data)
    notes: List[str] = []
    triggers: List[dict] = []
    level = plan.level
    gdd_rooms = {r.id: r for L in spec.levels if L.id == level for r in L.rooms}

    def room_of(rid: str) -> Optional[PlacedRoom]:
        return rooms.get(rid)

    # ---- props placed in the blockout, by prop id and room
    prop_parts: Dict[Tuple[str, str], List[dict]] = {}
    for p in data.get("parts", []):
        if p["kind"] == "prop":
            prop_parts.setdefault((p["prop"], p["group"]), []).append(p)

    # ---- pickups (items in rooms)
    pickups: List[dict] = []
    for it in spec.items:
        for ref in it.rooms:
            r = room_of(ref["room"])
            if r is None:
                continue
            for k, pos in enumerate(pts.take(r, int(ref.get("count", 1)))):
                pickups.append({"id": "pickup_%s_%s_%d" % (it.id, r.id, k + 1), "item": it.id, "name": it.name, "kind": it.kind,
                                "room": r.id, "position": pos, "objective": ""})

    # ---- locks: a key item whose notes say it opens a room
    locks: List[dict] = []
    for it in spec.items:
        if it.kind != "key":
            continue
        clean = re.sub(r"\[\[[^\]]*\]\]\s*(?:[x×]\s*\d+)?", "", it.notes).strip(" ,;")
        m = re.search(r"\b(?:opens?|unlocks?)\s+(?:the\s+)?(.+)$", clean, re.I)
        if not m:
            continue
        target = next((r for r in plan.rooms if slug(m.group(1).split(",")[0]) in (r.id, slug(r.name))), None)
        if target is None:
            notes.append("Key '%s' opens '%s', which is not a room in this level; no lock." % (it.name, m.group(1)))
            continue
        for d in data.get("doors", []):
            if d.get("to") == target.id:
                locks.append({"id": "lock_%s_%s" % (d["room"], target.id), "door": d["name"], "room": d["room"], "to": target.id,
                              "key": it.id, "center": d["center"], "size": d["size"],
                              "why": "%s: '%s'" % (it.name, clean)})

    # ---- spawners
    spawners: List[dict] = []
    companions: List[dict] = []
    start = data.get("player_start") or [plan.rooms[0].cx, plan.rooms[0].cy, 0.0]
    for a in spec.actors:
        if a.role == "player":
            continue
        if a.role == "companion":
            companions.append({"id": "companion_" + a.id, "actor": a.id, "name": a.name, "follow": "player",
                               "position": [round(start[0] + 1.0, 3), round(start[1] + 1.0, 3), round(start[2], 3)]})
            continue
        for ref in a.rooms:
            r = room_of(ref["room"])
            if r is None:
                continue
            n = int(ref.get("count", 1))
            spawners.append({"id": "spawn_%s_%s" % (a.id, r.id), "actor": a.id, "name": a.name, "role": a.role, "room": r.id,
                             "count": n, "points": pts.take(r, n), "behaviour": "patrol" if a.role in ("enemy", "boss", "animal") else "idle"})

    # ---- missions
    missions: List[dict] = []
    events: Dict[str, str] = {}             # words -> event, for SFX and cutscenes
    for m in spec.missions:
        if m.level and m.level != level:
            continue
        objs = []
        for i, o in enumerate(m.objectives):
            r = room_of(o.target) or (room_of(slug(o.target)) if o.target else None)
            obj = {"id": o.id, "text": o.text, "kind": o.kind, "room": r.id if r else "", "count": o.count,
                   "next": m.objectives[i + 1].id if i + 1 < len(m.objectives) else "", "trigger": "", "targets": []}
            tid = "trigger_" + o.id
            if o.kind in ("reach", "escape") and r is not None:
                c, s = _box(r, fh)
                triggers.append({"id": tid, "type": "exit" if o.kind == "escape" else "room", "objective": o.id, "room": r.id,
                                 "center": c, "size": s})
                obj["trigger"] = tid
            elif o.kind == "collect":
                it = _named(spec.items, o.text, r)
                if it is None:
                    notes.append("%s: no GDD item is named in '%s'; it completes on entering %s." % (o.id, o.text, r.name if r else "?"))
                if it is not None:
                    mine = [p for p in pickups if p["item"] == it.id and (r is None or p["room"] == r.id)]
                    if not mine and r is not None:
                        mine = [{"id": "pickup_%s_%s_%d" % (it.id, r.id, k + 1), "item": it.id, "name": it.name, "kind": it.kind,
                                 "room": r.id, "position": pos, "objective": ""} for k, pos in enumerate(pts.take(r, o.count))]
                        pickups.extend(mine)
                        notes.append("%s: %s is not placed in %s by the GDD; placed there for the objective." % (o.id, it.name, r.name))
                    for p in mine:
                        p["objective"] = o.id
                        triggers.append({"id": "trigger_" + p["id"], "type": "pickup", "objective": o.id, "room": p["room"],
                                         "item": it.id, "center": [p["position"][0], p["position"][1], p["position"][2] + 0.5],
                                         "size": [1.0, 1.0, 1.0]})
                    obj["targets"] = [p["id"] for p in mine]
                    obj["item"] = it.id
                elif r is not None:
                    c, s = _box(r, fh)
                    triggers.append({"id": tid, "type": "room", "objective": o.id, "room": r.id, "center": c, "size": s})
                    obj["trigger"] = tid
            elif o.kind == "interact" and r is not None:
                prop = _named(spec.props, o.text, r)
                parts = prop_parts.get((prop.id, r.id), []) if prop else []
                if parts:
                    p = parts[0]
                    c = list(p["center"])
                    s = [round(v + 2 * INTERACT_REACH, 3) for v in p["size"][:2]] + [p["size"][2]]
                    obj["prop"] = prop.id
                else:
                    pos = pts.take(r, 1)[0]
                    c, s = [pos[0], pos[1], pos[2] + 1.0], [1.5, 1.5, 2.0]
                    notes.append("%s: no placed prop is named in '%s'; the interactable stands at a free spot in %s." % (o.id, o.text, r.name))
                triggers.append({"id": tid, "type": "interact", "objective": o.id, "room": r.id, "center": c, "size": s})
                obj["trigger"] = tid
            elif o.kind == "defeat":
                foe = _named([a for a in spec.actors if a.role in ("enemy", "boss", "animal")], o.text, r)
                mine = [s_ for s_ in spawners if foe is not None and s_["actor"] == foe.id and (r is None or s_["room"] == r.id)]
                if not mine:
                    notes.append("%s: no spawner for an enemy named in '%s'; place the enemy with [[Room]] in the GDD." % (o.id, o.text))
                obj["targets"] = [s_["id"] for s_ in mine]
                obj["count"] = sum(s_["count"] for s_ in mine) or o.count
                triggers.append({"id": tid, "type": "defeat", "objective": o.id, "room": r.id if r else "", "spawners": obj["targets"],
                                 "count": obj["count"]})
                obj["trigger"] = tid
            elif o.kind == "talk":
                who = _named([a for a in spec.actors if a.role != "player"], o.text, r)
                point = None
                if who is not None:
                    sp = next((s_ for s_ in spawners if s_["actor"] == who.id), None)
                    point = sp["points"][0] if sp else (next((c_["position"] for c_ in companions if c_["actor"] == who.id), None))
                if point is None and r is not None:
                    point = pts.take(r, 1)[0]
                if point is not None:
                    triggers.append({"id": tid, "type": "talk", "objective": o.id, "room": r.id if r else "", "actor": who.id if who else "",
                                     "center": [point[0], point[1], point[2] + 1.0], "size": [2.5, 2.5, 2.0]})
                    obj["trigger"] = tid
            else:
                if r is not None:
                    c, s = _box(r, fh)
                    triggers.append({"id": tid, "type": "room", "objective": o.id, "room": r.id, "center": c, "size": s})
                    obj["trigger"] = tid
                notes.append("%s: '%s' objectives have no dedicated runtime yet; it completes on entering %s." % (
                    o.id, o.kind, r.name if r else "its room"))
            if not obj["trigger"] and not obj["targets"]:
                notes.append("%s: no room found for '%s'; this objective cannot complete." % (o.id, o.text))
            for w in _words(o.text):
                events.setdefault(w, "objective.%s.complete" % o.id)
            objs.append(obj)
        missions.append({"id": m.id, "name": m.name, "objectives": objs, "start": objs[0]["id"] if objs else "",
                         "rewards": list(m.rewards)})

    # ---- checkpoints
    checkpoints = []
    for r in plan.rooms:
        why = "start room" if "start" in r.tags else ("checkpoint tag" if "checkpoint" in r.tags else "")
        if why:
            p = pts.take(r, 1, near=(start[0], start[1]) if "start" in r.tags else None)[0]
            checkpoints.append({"id": "checkpoint_" + r.id, "room": r.id, "position": p, "why": why, "on": "enter"})
    for m in missions:
        for o in m["objectives"]:
            checkpoints.append({"id": "autosave_" + o["id"], "room": o["room"], "position": None, "why": "objective complete",
                                "on": "objective.%s.complete" % o["id"]})

    # ---- music
    zone_of = {}
    for z in spec.music:
        for rid in z.rooms:
            zone_of.setdefault(rid, z.name)
    default = "Ambient"
    music = []
    for r in plan.rooms:
        c, s = _box(r, fh)
        name = r.music or zone_of.get(r.id) or default
        music.append({"id": "music_" + r.id, "room": r.id, "zone": name, "center": c, "size": s, "crossfade": CROSSFADE,
                      "why": "room music" if r.music else ("GDD music zone" if r.id in zone_of else "no zone: level ambient")})

    # ---- sfx
    sfx = []
    for e in spec.sfx:
        text = (e.name + " " + e.trigger).lower()
        event, why = "", ""
        for ev, words in SFX_WORDS:
            if any(w in text for w in words):
                event, why = ev, "keyword"
                break
        if not event:
            for w in _words(e.trigger):
                if w in events:
                    event, why = events[w], "shares '%s' with the objective" % w
                    break
        if not event:
            notes.append("SFX '%s' (%s): no matching runtime event; bind it by hand." % (e.name, e.trigger))
        sfx.append({"id": e.id, "name": e.name, "trigger": e.trigger, "event": event, "why": why, "clip": "sfx_" + e.id})

    # ---- cutscenes
    cutscenes = []
    for c in spec.cutscenes:
        if c.level and c.level != level:
            continue
        ev = ""
        for m in missions:
            for o in m["objectives"]:
                if c.trigger and (c.trigger.strip().lower() == o["text"].strip().lower() or len(_words(c.trigger) & _words(o["text"])) >= 2):
                    ev = "objective.%s.complete" % o["id"]
                    break
            if ev:
                break
        if not ev:
            r = next((r for r in plan.rooms if r.name.lower() in c.trigger.lower()), None)
            ev = "room.%s.enter" % r.id if r else ""
        if not ev:
            notes.append("Cutscene '%s': trigger '%s' matches no objective or room; bind it by hand." % (c.name, c.trigger))
        cutscenes.append({"id": c.id, "name": c.name, "event": ev, "exit": c.exit, "boards": c.boards})

    # ---- ui and save
    screens = [(u.id, u.name, u.kind) for u in spec.ui] or DEFAULT_UI
    ui = [{"id": i, "name": n, "kind": k, "template": UI_TEMPLATES.get(k, "UI_Menu")} for i, n, k in screens]
    save = {"slots": 3, "autosave_on": ["checkpoint.reached"] + ["objective.%s.complete" % o["id"] for m in missions for o in m["objectives"]],
            "data": ["player.position", "player.health", "inventory", "mission.state", "spawners.defeated", "locks.open"]}

    return {"schema": SCHEMA, "level": level, "signature": data.get("signature", ""),
            "names": {r.id: r.name for r in plan.rooms}, "player_start": start,
            "missions": missions, "triggers": triggers, "locks": locks, "checkpoints": checkpoints, "spawners": spawners,
            "pickups": pickups, "companions": companions, "music": music, "sfx": sfx, "ui": ui, "save": save,
            "cutscenes": cutscenes, "notes": notes}


def write(spec: GameSpec, plan: Plan, blockout_path: str) -> Tuple[str, dict]:
    with open(blockout_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    w = build(spec, plan, data)
    path = blockout_path[: -len(".blockout.json")] + ".wire.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(w, f, indent=1)
    return path, w

"""Stage 7, Validate: can the level be played start to finish, and does it fit its platform budgets?

Reads the approved plan, <level>.blockout.json, <level>.wire.json and (when present) <level>.dress.json, and writes
<level>.validate.json and a <level>.validate.md report. Engine-neutral and static: it plays the mission on the room graph
(doors and stairs from the blockout's nav links, locked doors from Wire) with a bot that picks up whatever it can reach,
then hands the engines a route (rooms and waypoints per objective) for their NavMesh playtest bot.

Checks
    mission     every objective has something that completes it, its room is reachable in order (keys before their
                locks), collected items exist in the right number, defeat objectives have spawners
    soft-locks  from every room the player can reach, the remaining objectives stay reachable (one-way links)
    placement   triggers, pickups and spawn points sit inside their rooms; spawn points clear of door openings
    nav         door openings wide enough for the agent; rooms the start cannot reach
    data        wire/dress built from the current blockout (signatures match)
    budgets     instances, lights, shadowed lights, spawned actors, triggers per target platform

Budgets are GameWright's rules of thumb (stated in BUDGETS), not facts about your game; put a budgets.json next to the
plan ({"mobile": {"lights": 12}}) to use your own. Positions are plan space (metres, x right, y down, z up).
"""
import heapq
import json
import math
import os
import re
from typing import Dict, List, Optional, Tuple

from .layout2d import Plan

SCHEMA = "gamewright.validate/1"
DOOR_CLEAR = 1.2           # spawn points closer than this to a door opening block it
AGENT_GAP = 0.2            # a door must be this much wider than the agent's diameter
EDGE = 0.05                # tolerance for "inside the room"

# Per-platform rules of thumb for a single level; overridable with budgets.json.
BUDGETS = {
    "pc": {"instances": 20000, "lights": 64, "shadow_lights": 16, "spawned": 60, "triggers": 400},
    "console": {"instances": 15000, "lights": 48, "shadow_lights": 12, "spawned": 40, "triggers": 300},
    "mobile": {"instances": 3000, "lights": 8, "shadow_lights": 2, "spawned": 15, "triggers": 150},
    "webgl": {"instances": 2500, "lights": 8, "shadow_lights": 1, "spawned": 15, "triggers": 150},
}
PLATFORM_WORDS = {"pc": ("pc", "windows", "steam", "mac", "linux", "desktop"),
                  "console": ("console", "playstation", "ps5", "ps4", "xbox", "switch"),
                  "mobile": ("mobile", "ios", "android", "phone", "tablet", "quest"),
                  "webgl": ("webgl", "web", "browser")}
ACTIONS = {"collect": "take", "pickup": "take", "interact": "interact", "talk": "talk", "defeat": "defeat"}


def platforms_of(preferences: dict) -> List[str]:
    """Target platforms named in the GDD overview; [] when it names none."""
    text = " ".join(str(preferences.get(k, "")) for k in ("platform", "platforms")).lower()
    words = set(re.findall(r"[a-z0-9]+", text))
    return [p for p, names in PLATFORM_WORDS.items() if words & set(names)]


class Graph:
    """Rooms joined by nav links; a link may be locked by a key item, or one-way."""

    def __init__(self, nav: dict, locks: List[dict]):
        self.points = {r["id"]: r["point"] for r in nav.get("rooms", [])}
        self.edges: Dict[str, List[Tuple[str, dict]]] = {r: [] for r in self.points}
        lock_of = {}
        for l in locks:
            lock_of[frozenset((l["room"], l["to"]))] = l
        seen = set()
        for link in nav.get("links", []):
            a, b = link.get("room"), link.get("to")
            if a not in self.points or b not in self.points:
                continue
            key = (frozenset((a, b)), link.get("kind"))
            l = lock_of.get(frozenset((a, b)))
            edge = {"link": link, "key": l["key"] if l else "", "lock": l["id"] if l else ""}
            if link.get("one_way"):
                self.edges[a].append((b, edge))
                continue
            if key in seen:
                continue
            seen.add(key)
            self.edges[a].append((b, edge))
            self.edges[b].append((a, dict(edge, reverse=True)))

    def reachable(self, start: str, inv: set) -> set:
        out, todo = {start}, [start]
        while todo:
            r = todo.pop()
            for to, e in self.edges.get(r, []):
                if to not in out and (not e["key"] or e["key"] in inv):
                    out.add(to)
                    todo.append(to)
        return out

    def path(self, a: str, b: str, inv: set) -> Optional[List[Tuple[str, dict]]]:
        """Shortest walk (metres between room points) from a to b: [(room, edge used to enter it)]."""
        def dist(x, y):
            p, q = self.points[x], self.points[y]
            return math.dist(p, q)
        best = {a: 0.0}
        prev: Dict[str, Tuple[str, dict]] = {}
        heap = [(0.0, a)]
        while heap:
            d, r = heapq.heappop(heap)
            if r == b:
                break
            if d > best.get(r, math.inf):
                continue
            for to, e in self.edges.get(r, []):
                if e["key"] and e["key"] not in inv:
                    continue
                nd = d + dist(r, to)
                if nd < best.get(to, math.inf):
                    best[to] = nd
                    prev[to] = (r, e)
                    heapq.heappush(heap, (nd, to))
        if b not in best:
            return None
        out, r = [], b
        while r != a:
            p, e = prev[r]
            out.append((r, e))
            r = p
        return list(reversed(out))

    def blocking_locks(self, start: str, target: str) -> List[str]:
        """Locks on the way to target: the ones that open the way when every key is held."""
        everything = {e["key"] for es in self.edges.values() for _, e in es if e["key"]}
        p = self.path(start, target, everything)
        return [e["lock"] for _, e in (p or []) if e["key"]]


def _inside(point, room, fh, z_slack=0.6) -> bool:
    x, y = point[0], point[1]
    z = point[2] if len(point) > 2 else room.floor * fh
    return (room.x - EDGE <= x <= room.x + room.w + EDGE and room.y - EDGE <= y <= room.y + room.d + EDGE
            and room.floor * fh - z_slack <= z <= room.floor * fh + room.height + z_slack)


def _round(v):
    return [round(float(c), 3) for c in v]


def build(plan: Plan, data: dict, wire: dict, dress: Optional[dict] = None, platforms: Optional[List[str]] = None,
          budgets: Optional[dict] = None) -> dict:
    fh = float(data.get("floor_height", 3.6))
    rooms = {r.id: r for r in plan.rooms}
    names = {r.id: r.name for r in plan.rooms}
    nav = data.get("nav", {})
    checks: List[dict] = []

    def check(cid, severity, message, fix=""):
        checks.append({"id": cid, "severity": severity, "message": message, "fix": fix})

    def nm(rid):
        return names.get(rid, rid or "?")

    # ---- data freshness
    sig = data.get("signature", "")
    if wire.get("signature", sig) != sig:
        check("data.wire_stale", "warning", "wire.json was built from an older blockout.", "Run: python -m gamewright wire <out>")
    if dress is not None and dress.get("signature", sig) != sig:
        check("data.dress_stale", "warning", "dress.json was built from an older blockout.", "Run: python -m gamewright dress <out> --catalog ...")

    graph = Graph(nav, wire.get("locks", []))
    start = nav.get("start") or next((r.id for r in plan.rooms if "start" in r.tags), plan.rooms[0].id if plan.rooms else "")
    if start not in graph.points:
        check("nav.start", "error", "The player start room ({}) is not in the blockout's nav data.".format(nm(start)),
              "Rebuild the blockout from the approved plan.")
        start = next(iter(graph.points), "")

    # ---- nav: openings and reach
    agent = nav.get("agent", {})
    need = 2 * float(agent.get("radius", 0.4)) + AGENT_GAP
    for link in nav.get("links", []):
        if link.get("kind") in ("door", "stairs") and float(link.get("width", need)) < need:
            check("nav.narrow", "error", "{} is {:.2f} m wide; the agent needs {:.2f} m.".format(link["name"], link["width"], need),
                  "Widen the door in the GDD or the plan, or lower the agent radius.")
    all_keys = {l["key"] for l in wire.get("locks", [])}
    if start:
        cut = sorted(set(graph.points) - graph.reachable(start, all_keys))
        for rid in cut:
            check("nav.unreachable", "warning", "{} cannot be reached from the start, even with every key.".format(nm(rid)),
                  "Connect it in the GDD (\"connects to\") or remove it.")

    # ---- placement
    for t in wire.get("triggers", []):
        r = rooms.get(t.get("room"))
        if r is not None and t.get("center") and not _inside(t["center"], r, fh, z_slack=r.height):
            check("place.trigger", "error", "Trigger {} is outside {}.".format(t["id"], nm(r.id)), "Re-run Wire after the blockout.")
    for p in wire.get("pickups", []):
        r = rooms.get(p.get("room"))
        if r is not None and not _inside(p["position"], r, fh):
            check("place.pickup", "error", "{} in {} sits outside the room.".format(p["name"], nm(r.id)), "Re-run Wire after the blockout.")
    doors = [d for d in data.get("doors", []) if d.get("center")]
    for s in wire.get("spawners", []):
        r = rooms.get(s.get("room"))
        for pt in s.get("points", []):
            if r is not None and not _inside(pt, r, fh):
                check("place.spawn", "error", "A {} spawn point is outside {}.".format(s["name"], nm(r.id)), "Re-run Wire after the blockout.")
            near = [d for d in doors if s["room"] in (d.get("room"), d.get("to"))
                    and math.hypot(pt[0] - d["center"][0], pt[1] - d["center"][1]) < DOOR_CLEAR]
            if near:
                check("place.spawn_door", "warning", "A {} spawn point in {} stands in a door opening.".format(s["name"], nm(s["room"])),
                      "Move it in wire.json, or give the room more space.")

    # ---- locks need keys
    pickups_of: Dict[str, List[dict]] = {}
    for p in wire.get("pickups", []):
        pickups_of.setdefault(p["item"], []).append(p)
    for l in wire.get("locks", []):
        if not pickups_of.get(l["key"]):
            check("mission.key_missing", "error", "The lock {} -> {} needs {}, which is never placed.".format(nm(l["room"]), nm(l["to"]), l["key"]),
                  "Place the item in a room in the GDD (Items: [[Room]]).")

    # ---- mission: play it on the room graph
    triggers = {t["id"]: t for t in wire.get("triggers", [])}
    pickup_by_id = {p["id"]: p for p in wire.get("pickups", [])}
    route: List[dict] = []
    inv: set = set()
    taken: set = set()
    here = start

    def gather(at: str) -> set:
        """Pick up everything reachable (keys open more), like a thorough player."""
        while True:
            reach = graph.reachable(at, inv)
            new = [p for p in wire.get("pickups", []) if p["room"] in reach and p["id"] not in taken and p["item"] not in inv]
            if not new:
                return reach
            for p in new:
                inv.add(p["item"])

    missions = wire.get("missions", [])
    if not missions:
        check("mission.none", "warning", "The level has no mission, so there is nothing to complete.",
              "Add an objective to the level in the GDD.")
    held_before: Dict[str, str] = {}
    for m in missions[:1]:
        objs = m.get("objectives", [])
        for i, o in enumerate(objs):
            target_room = o.get("room", "")
            trig = triggers.get(o.get("trigger", ""))
            targets = [pickup_by_id[t] for t in o.get("targets", []) if t in pickup_by_id]
            if trig is None and not targets:
                check("mission.no_trigger", "error", "Objective \"{}\" has nothing in the level that completes it.".format(o["text"]),
                      "Name its room (and prop or item) in the GDD objective, then re-run Wire.")
                continue
            if target_room not in graph.points:
                check("mission.no_room", "error", "Objective \"{}\" is in a room the blockout does not have ({}).".format(o["text"], target_room),
                      "Name a room of this level in the objective.")
                continue
            if o.get("kind") == "collect":
                item = o.get("item", "")
                have = sum(1 for p in pickups_of.get(item, []) if p.get("objective") == o["id"])
                if have < max(1, int(o.get("count", 1))):
                    check("mission.too_few", "error", "\"{}\" needs {} {}, but {} are placed for it.".format(o["text"], o.get("count", 1), item, have),
                          "Place more in the GDD (Items: [[Room]] xN).")
                if item in inv and item not in held_before:
                    held_before[item] = o["id"]
            if trig is not None and trig.get("type") == "defeat" and not trig.get("spawners"):
                check("mission.no_enemies", "error", "\"{}\" asks to defeat enemies, but none spawn for it.".format(o["text"]),
                      "Place enemies in its room in the GDD (Enemies: [[Room]] xN).")
            reach = gather(here)
            stops = [p["room"] for p in targets] or [target_room]
            blocked = next((r for r in stops if r not in reach), None)
            if blocked is not None:
                locks = graph.blocking_locks(here, blocked)
                lock_info = [l for l in wire.get("locks", []) if l["id"] in locks]
                if lock_info:
                    keys = sorted({l["key"] for l in lock_info})
                    where = sorted({nm(p["room"]) for k in keys for p in pickups_of.get(k, [])})
                    check("mission.locked_out", "error",
                          "Soft-lock: \"{}\" ({}) is behind a door that needs {}, which the player cannot get first{}.".format(
                              o["text"], nm(blocked), ", ".join(keys), " (it is in " + ", ".join(where) + ")" if where else ""),
                          "Put the key before its lock in the mission order, or move it to a room reachable before the door.")
                else:
                    check("mission.unreachable", "error", "\"{}\": {} cannot be reached from {}.".format(o["text"], nm(blocked), nm(here)),
                          "Connect the rooms in the GDD.")
                route.append({"objective": o["id"], "text": o["text"], "ok": False})
                continue
            action = ACTIONS.get(o.get("kind"), "walk")
            if trig is not None and trig.get("type") in ("interact", "talk", "defeat", "pickup"):
                action = ACTIONS.get(trig["type"], action)
            if targets:
                goals = [(p["room"], _round(p["position"])) for p in targets]
            elif trig is not None and trig.get("type") in ("room", "exit"):
                goals = [(target_room, _round(graph.points[target_room]))]
            elif trig is not None and trig.get("center"):
                c = trig["center"]
                goals = [(target_room, _round([c[0], c[1], rooms[target_room].floor * fh if target_room in rooms else c[2]]))]
            else:
                goals = [(target_room, _round(graph.points[target_room]))]
            if trig is not None and trig.get("type") in ("room", "exit") and here == target_room:
                check("mission.already_inside", "info",
                      "\"{}\" starts with the player already in {}; the runtime completes it on start.".format(o["text"], nm(target_room)))
            rooms_walked, legs = [here], []
            for room_id, point in goals:
                walk = graph.path(here, room_id, inv) or []
                waypoints = []
                for _r, e in walk:
                    link = e["link"]
                    a, b = (link["end"], link["start"]) if e.get("reverse") else (link["start"], link["end"])
                    if link.get("kind") == "stairs":
                        waypoints += [_round(a), _round(b)]
                    else:
                        waypoints.append(_round([(a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2]))
                legs.append({"room": room_id, "waypoints": waypoints, "goal": point})
                rooms_walked += [r for r, _ in walk]
                here = room_id
            route.append({"objective": o["id"], "text": o["text"], "kind": o.get("kind", ""), "action": action,
                          "trigger": o.get("trigger", ""), "targets": o.get("targets", []), "room": target_room,
                          "rooms": rooms_walked, "legs": legs, "ok": True})
            for p in targets:
                taken.add(p["id"])
                inv.add(p["item"])
            # soft-locks: one-way links can strand the player
            later = [x.get("room") for x in objs[i + 1:] if x.get("room") in graph.points]
            for r in sorted(graph.reachable(here, inv)):
                back = graph.reachable(r, inv | {p["item"] for p in wire.get("pickups", [])})
                stuck = [x for x in later if x not in back]
                if stuck:
                    check("mission.one_way", "error", "Soft-lock: from {} the player can no longer reach {}.".format(nm(r), ", ".join(nm(x) for x in stuck)),
                          "Add a way back (a door or stairs) or move the later objective.")
                    break
    for item, oid in sorted(held_before.items()):
        check("mission.taken_early", "info",
              "{} can be picked up before its objective starts; the runtime counts what the player already holds.".format(item))

    # ---- budgets
    parts = data.get("parts", [])
    if dress is not None:
        instances = len(dress.get("instances", [])) + len(dress.get("kept", []))
    else:
        instances = len(parts)
    atmos = data.get("atmosphere", {})
    lights = atmos.get("lights", [])
    counts = {"instances": instances,
              "lights": len(lights),
              "shadow_lights": sum(1 for l in lights if l.get("shadows")),
              "spawned": sum(int(s.get("count", len(s.get("points", [])))) for s in wire.get("spawners", [])),
              "triggers": len(wire.get("triggers", [])) + len(wire.get("pickups", [])) + len(wire.get("music", []))}
    table = {k: dict(v) for k, v in BUDGETS.items()}
    for k, v in (budgets or {}).items():
        table.setdefault(k, {}).update(v)
    targets_named = list(platforms or [])
    if not targets_named:
        check("budget.platform", "info", "The GDD names no target platform; budgets are checked for PC.",
              "Add \"Platform: PC, Mobile\" (etc.) to the GDD overview.")
    budget_out = {}
    for plat in targets_named or ["pc"]:
        limits = table.get(plat, {})
        row = {}
        for metric, n in counts.items():
            lim = limits.get(metric)
            ok = lim is None or n <= lim
            row[metric] = {"count": n, "limit": lim, "ok": ok}
            if not ok:
                check("budget." + metric, "warning", "{}: {} {} over the {} budget of {}.".format(plat, n, metric.replace("_", " "), plat, lim),
                      FIXES.get(metric, ""))
        budget_out[plat] = row

    order = {"error": 0, "warning": 1, "info": 2}
    checks.sort(key=lambda c: order[c["severity"]])
    errors = sum(1 for c in checks if c["severity"] == "error")
    return {"schema": SCHEMA, "level": plan.level, "signature": sig, "ok": errors == 0,
            "summary": {"errors": errors, "warnings": sum(1 for c in checks if c["severity"] == "warning"),
                        "objectives": len(missions[0]["objectives"]) if missions else 0,
                        "completed": sum(1 for r in route if r.get("ok"))},
            "start": start, "player_start": wire.get("player_start") or data.get("player_start"),
            "agent": nav.get("agent", {}), "route": route, "bot": bot_legs(route), "checks": checks, "counts": counts,
            "budgets": budget_out, "names": names}


def bot_legs(route: List[dict]) -> List[dict]:
    """The route flattened for engine bots: one entry per objective, points as a flat [x, y, z, x, y, z, ...] list
    (waypoints then goal of every leg, plan space), which Unity's JsonUtility can read."""
    out = []
    for r in route:
        if not r.get("ok"):
            break
        pts = [c for leg in r["legs"] for p in leg["waypoints"] + [leg["goal"]] for c in p]
        out.append({"objective": r["objective"], "text": r["text"], "action": r["action"], "trigger": r["trigger"],
                    "targets": list(r["targets"]), "points": pts})
    return out


FIXES = {"instances": "Merge small clutter, lower clutter per_m2 in dress_catalog.json, or use instanced/HISM meshes.",
         "lights": "Merge room lights or bake lighting for this platform.",
         "shadow_lights": "Turn shadows off on fill lights; keep one shadowed light per room.",
         "spawned": "Spawn enemies in waves (per room trigger) instead of all at start.",
         "triggers": "Merge music zones or pickups, or stream the level in parts."}


def report_md(v: dict) -> str:
    s = v["summary"]
    lines = ["# Validate: {}".format(v["level"]), "",
             "**{}**: {} of {} objectives completed by the bot; {} error(s), {} warning(s).".format(
                 "Playable" if v["ok"] else "Not playable yet", s["completed"], s["objectives"], s["errors"], s["warnings"]), ""]
    if v["route"]:
        lines += ["## Route", "", "| # | Objective | Rooms | Action | |", "|---|---|---|---|---|"]
        for i, r in enumerate(v["route"], 1):
            rooms = " > ".join(v["names"].get(x, x) for x in r.get("rooms", []))
            lines.append("| {} | {} | {} | {} | {} |".format(i, r["text"], rooms or "-", r.get("action", "-"), "ok" if r.get("ok") else "**blocked**"))
        lines.append("")
    if v["checks"]:
        lines += ["## Findings", ""]
        for c in v["checks"]:
            lines.append("- **{}** {}{}".format(c["severity"], c["message"], (" Fix: " + c["fix"]) if c["fix"] else ""))
        lines.append("")
    lines += ["## Budgets", "", "| Platform | " + " | ".join(m.replace("_", " ") for m in v["counts"]) + " |",
              "|---|" + "---|" * len(v["counts"])]
    for plat, row in v["budgets"].items():
        cells = ["{}{} / {}".format("" if c["ok"] else "**over** ", c["count"], c["limit"] if c["limit"] is not None else "-") for c in row.values()]
        lines.append("| {} | {} |".format(plat, " | ".join(cells)))
    lines += ["", "Budgets are GameWright's rules of thumb; put a budgets.json next to the plan to use your own.",
              "The engines' Validate button walks this route on the real NavMesh and reports anything the room graph cannot see."]
    return "\n".join(lines) + "\n"


def write(plan: Plan, blockout_path: str, platforms: Optional[List[str]] = None) -> Tuple[str, dict]:
    base = blockout_path[: -len(".blockout.json")]
    with open(blockout_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    wire_path = base + ".wire.json"
    if not os.path.isfile(wire_path):
        raise FileNotFoundError("No {}; run: python -m gamewright wire <out>".format(os.path.basename(wire_path)))
    with open(wire_path, "r", encoding="utf-8") as f:
        wire = json.load(f)
    dress = None
    if os.path.isfile(base + ".dress.json"):
        with open(base + ".dress.json", "r", encoding="utf-8") as f:
            dress = json.load(f)
    budgets = None
    bpath = os.path.join(os.path.dirname(blockout_path), "budgets.json")
    if os.path.isfile(bpath):
        with open(bpath, "r", encoding="utf-8") as f:
            budgets = json.load(f)
    v = build(plan, data, wire, dress, platforms, budgets)
    with open(base + ".validate.json", "w", encoding="utf-8") as f:
        json.dump(v, f, indent=1)
    with open(base + ".validate.md", "w", encoding="utf-8") as f:
        f.write(report_md(v))
    return base + ".validate.json", v

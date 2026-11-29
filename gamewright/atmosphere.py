"""Blockout lighting and VFX: where lights and effects go, and in what mood, decided from what the plan already says.

Mood per room comes only from plan facts, never invented: kind (outdoor, arena), tags (boss, safe, start, checkpoint,
secret, goal) and the music zone's name (Combat, Tension, ...). The engines turn this into their own lights and effects:
Unity point/directional lights and ParticleSystems, Unreal point/directional/sky lights, fog and Niagara placeholders.

Intensities are relative (1.0 = a normally lit interior); each engine converts them to its own units.
All positions are plan space (metres, x right, y down the page, z up), like the rest of blockout.json.
"""
import math
from typing import Dict, List, Tuple

from .layout2d import Plan, PlacedRoom

FLOOR_HEIGHT = 3.6
LIGHT_SPACING = 6.0      # ceiling lights roughly every 6 m
CORRIDOR_LIGHT_EVERY = 8.0

MOODS: Dict[str, dict] = {
    # colour (linear RGB 0-1), relative intensity, what it is for
    "neutral": {"color": [1.0, 0.95, 0.88], "intensity": 1.0, "note": "plain work light"},
    "safe":    {"color": [1.0, 0.82, 0.6], "intensity": 1.1, "note": "warm and bright: rest, start, checkpoints"},
    "tension": {"color": [0.62, 0.78, 1.0], "intensity": 0.55, "note": "cool and dim: stealth, suspense"},
    "combat":  {"color": [1.0, 0.72, 0.45], "intensity": 1.3, "note": "hot and contrasty: fights"},
    "boss":    {"color": [1.0, 0.32, 0.22], "intensity": 1.2, "note": "red key light and low fog: the big fight"},
    "outdoor": {"color": [1.0, 0.97, 0.92], "intensity": 1.0, "note": "sun and sky"},
}
MUSIC_WORDS = [("boss", ["boss", "finale", "climax"]), ("combat", ["combat", "fight", "battle", "action", "chase"]),
               ("tension", ["tension", "stealth", "suspense", "dread", "creep", "horror", "explore"]),
               ("safe", ["calm", "safe", "rest", "peace", "hub", "town"])]


def mood(r: PlacedRoom) -> Tuple[str, str]:
    """(mood, why) from the room's kind, tags and music zone name."""
    tags = set(r.tags)
    if r.kind == "outdoor":
        return "outdoor", "outdoor room"
    if "boss" in tags or r.kind == "arena":
        return "boss", "boss tag" if "boss" in tags else "arena"
    music = (r.music or "").lower()
    for m, words in MUSIC_WORDS:
        if any(w in music for w in words):
            return m, "music zone '{}'".format(r.music)
    if tags & {"safe", "start", "checkpoint"}:
        return "safe", "{} tag".format(sorted(tags & {"safe", "start", "checkpoint"})[0])
    return "neutral", "no mood in the plan"


def _grid(length: float) -> List[float]:
    n = max(1, int(math.ceil((length - 1.0) / LIGHT_SPACING)))
    return [length * (i + 0.5) / n for i in range(n)]


def ceiling(plan: Plan, r: PlacedRoom) -> float:
    """Usable height: a room with another room over it (its stairs lead up) stops under that floor."""
    h = max(2.4, r.height)
    for o in plan.rooms:
        if o.floor > r.floor and r.x < o.x + o.w and o.x < r.x + r.w and r.y < o.y + o.d and o.y < r.y + r.d:
            h = min(h, (o.floor - r.floor) * FLOOR_HEIGHT - 0.2)
    return h


def _room_lights(plan: Plan, r: PlacedRoom, m: str, blocked: List[Tuple[float, float, float, float]]) -> List[dict]:
    """Ceiling grid, skipping spots over stair flights; a room left with none gets one over its clearest floor."""
    spec = MOODS[m]
    z0 = r.floor * FLOOR_HEIGHT
    h = ceiling(plan, r)
    xs, ys = _grid(r.w), _grid(r.d)
    spacing = max(r.w / len(xs), r.d / len(ys))

    def clear(x, y):
        return not any(b[0] - 0.3 < x < b[2] + 0.3 and b[1] - 0.3 < y < b[3] + 0.3 for b in blocked)

    spots = [(i, j, r.x + x, r.y + y) for i, x in enumerate(xs) for j, y in enumerate(ys)]
    free = [s_ for s_ in spots if clear(s_[2], s_[3])]
    if not free:
        cands = [(r.x + 0.6 + (r.w - 1.2) * a / 6, r.y + 0.6 + (r.d - 1.2) * b / 6) for a in range(7) for b in range(7)]
        ok = [c for c in cands if clear(*c)] or [(r.cx, r.cy)]
        best = min(ok, key=lambda c: (c[0] - r.cx) ** 2 + (c[1] - r.cy) ** 2)
        free = [(0, 0, best[0], best[1])]
    out = []
    first = True
    for i, j, px, py in free:
            out.append({"name": "Light_%d_%d" % (i + 1, j + 1), "room": r.id, "type": "point",
                        "position": [round(px, 3), round(py, 3), round(z0 + h - 0.3, 3)],
                        "range": round(max(spacing * 1.25, h * 1.5), 3), "color": spec["color"], "intensity": spec["intensity"],
                        "shadows": first})                                # one shadow caster per room keeps it cheap
            first = False
    return out


def _corridor_lights(c) -> List[dict]:
    pts = [tuple(map(float, p)) for p in c.points]
    segs = [(a, b, math.hypot(b[0] - a[0], b[1] - a[1])) for a, b in zip(pts, pts[1:])]
    total = sum(s[2] for s in segs)
    n = max(1, int(round(total / CORRIDOR_LIGHT_EVERY)))
    out = []
    for k in range(n):
        d = total * (k + 0.5) / n
        for a, b, length in segs:
            if d <= length + 1e-9 and length > 0:
                t = d / length
                out.append({"name": "Light_%d" % (k + 1), "room": "Corridor_%s_%s" % (c.a, c.b), "type": "point",
                            "position": [round(a[0] + (b[0] - a[0]) * t, 3), round(a[1] + (b[1] - a[1]) * t, 3),
                                         round(c.floor * FLOOR_HEIGHT + 2.7, 3)],
                            "range": 6.0, "color": MOODS["neutral"]["color"], "intensity": 0.7, "shadows": False})
                break
            d -= length
    return out


def _vfx(plan: Plan, moods: Dict[str, str]) -> List[dict]:
    out = []

    def add(kind, r, pos, size, why):
        out.append({"name": "VFX_%s" % kind, "kind": kind, "room": r.id, "position": [round(v, 3) for v in pos],
                    "size": [round(v, 3) for v in size], "why": why})

    objective_rooms = {}
    for n, rid, _text in plan.objectives:
        if rid:
            objective_rooms.setdefault(rid, []).append(int(n))
    for r in plan.rooms:
        z0 = r.floor * FLOOR_HEIGHT
        h = ceiling(plan, r)
        volume = [max(1.0, r.w - 1.0), max(1.0, r.d - 1.0)]
        m = moods[r.id]
        tags = set(r.tags)
        if "start" in tags:
            add("spawn_glow", r, (r.cx, r.cy, z0 + 0.05), (2.0, 2.0, 0.5), "start room")
        if "goal" in tags:
            add("objective_beacon", r, (r.cx, r.cy, z0), (1.0, 1.0, min(h, 6.0)), "goal room")
        if "checkpoint" in tags:
            add("checkpoint_glow", r, (r.cx, r.cy, z0), (0.8, 0.8, 2.0), "checkpoint tag")
        if "secret" in tags:
            add("sparkle", r, (r.cx, r.cy, z0 + 1.0), (0.8, 0.8, 0.8), "secret tag")
        for n in objective_rooms.get(r.id, []):
            if "goal" not in tags:
                add("objective_marker_%d" % n, r, (r.cx, r.cy, z0), (0.6, 0.6, 2.5), "objective %d" % n)
        if m == "tension":
            add("dust_motes", r, (r.cx, r.cy, z0 + h / 2), volume + [h - 0.4], "tension mood")
        elif m == "combat":
            add("embers", r, (r.cx, r.cy, z0 + h / 2), volume + [h - 0.4], "combat mood")
        elif m == "boss":
            add("ground_fog", r, (r.cx, r.cy, z0 + 0.5), volume + [1.0], "boss mood")
            add("embers", r, (r.cx, r.cy, z0 + h / 2), volume + [h - 0.4], "boss mood")
        elif m == "outdoor":
            add("wind_dust", r, (r.cx, r.cy, z0 + 1.5), volume + [3.0], "outdoor room")
    return out


def build(plan: Plan, blocked: Dict[str, list] = None) -> dict:
    """{"moods": {room: {mood, why}}, "lights": [...], "sun": {...} | None, "ambient": {...}, "vfx": [...]}.
    `blocked` maps room id -> stair footprints (x0, y0, x1, y1) that lights must not hang over."""
    moods, why = {}, {}
    for r in plan.rooms:
        moods[r.id], why[r.id] = mood(r)
    lights: List[dict] = []
    for r in plan.rooms:
        if moods[r.id] != "outdoor":
            lights += _room_lights(plan, r, moods[r.id], (blocked or {}).get(r.id, []))
    for c in plan.corridors:
        lights += _corridor_lights(c)
    outdoor = any(m == "outdoor" for m in moods.values())
    counts = {m: sum(1 for v in moods.values() if v == m) for m in MOODS}
    dominant = max((m for m in MOODS if m != "outdoor"), key=lambda m: (counts[m], m == "neutral"))
    amb = {"tension": [0.06, 0.07, 0.1], "boss": [0.08, 0.04, 0.04], "combat": [0.1, 0.08, 0.06], "safe": [0.12, 0.1, 0.08]}
    return {
        "moods": {rid: {"mood": moods[rid], "why": why[rid]} for rid in moods},
        "lights": lights,
        "sun": {"pitch": -50.0, "yaw": 35.0, "color": MOODS["outdoor"]["color"], "intensity": 1.0} if outdoor else None,
        "ambient": {"color": amb.get(dominant, [0.1, 0.1, 0.1]), "mood": dominant},
        "vfx": _vfx(plan, moods),
    }

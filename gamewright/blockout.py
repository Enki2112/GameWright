"""Blockout geometry from an approved 2D plan: engine-agnostic boxes the Unity and Unreal plugins build.

Every part is an axis-aligned box in plan space (metres): x right, y down the page (plan Y), z up.
- Rooms: a floor slab and, unless outdoor, four walls split around door openings, with a lintel above
  each opening. Walls sit centred on the room boundary; north/south walls run one wall thickness long
  so the corners close.
- Corridors: a floor slab per polyline segment and a wall on each side. At a turn the outer wall runs
  on past the corner and the inner wall stops short, so corners are closed without blocking the path.
- Stairs: one straight flight per stair link (18 cm risers max, 28 cm treads) inside the lower room against
  the long wall with fewer doors, bottom step at the door end. The upper room (the planner places it over
  the lower one) gets a hole in its floor over the flight, and the lower room's walls stop at the upper floor.
  A flight that does not fit is reported in `warnings`, not silently shortened.
- Doors: one marker per opening (centre and size of the opening, which room it leads to). Later stages
  (Wire) put door logic on them.

Engines map plan space to their own: Unity (x, z, -y), Unreal (x * 100, y * 100, z * 100).
`signature()` lets an engine check that the blockout data still matches the plan it is building from.
"""
import json
import math
from typing import Dict, List, Optional, Tuple

from .layout2d import Plan, PlacedRoom

FLOOR_HEIGHT = 3.6     # storey height used by the planner's elevation and the engine builders
WALL = 0.2             # wall thickness
SLAB = 0.2             # floor slab thickness (top of slab at floor level)
DOOR_H = 2.2           # door opening height
CORRIDOR_H = 3.0       # corridor wall height
RISER_MAX = 0.18       # stairs: tallest step
TREAD = 0.28           # stairs: step depth
STAIR_W = 1.2          # stairs: flight width
EPS = 1e-6


def _part(group: str, name: str, kind: str, cx: float, cy: float, cz: float, sx: float, sy: float, sz: float, **extra) -> dict:
    d = {"group": group, "name": name, "kind": kind,
         "center": [round(cx, 4), round(cy, 4), round(cz, 4)], "size": [round(sx, 4), round(sy, 4), round(sz, 4)]}
    d.update(extra)
    return d


def _side(r: PlacedRoom, x: float, y: float) -> Optional[str]:
    """Which wall a boundary point is on (N = smallest plan y)."""
    if abs(x - r.x) < 1e-4:
        return "W"
    if abs(x - (r.x + r.w)) < 1e-4:
        return "E"
    if abs(y - r.y) < 1e-4:
        return "N"
    if abs(y - (r.y + r.d)) < 1e-4:
        return "S"
    return None


def _openings(plan: Plan, r: PlacedRoom, door_w: float) -> Dict[str, List[Tuple[float, float, str]]]:
    """side -> [(start, end, other room)] along the side's axis (x for N/S, y for E/W)."""
    out: Dict[str, List[Tuple[float, float, str]]] = {"N": [], "S": [], "E": [], "W": []}
    for c in plan.corridors:
        if c.a == r.id:
            p, other = c.points[0], c.b
        elif c.b == r.id:
            p, other = c.points[-1], c.a
        else:
            continue
        side = _side(r, p[0], p[1])
        if side is None:
            continue
        t = p[0] if side in "NS" else p[1]
        lo, hi = (r.x, r.x + r.w) if side in "NS" else (r.y, r.y + r.d)
        half = min(door_w, c.width, hi - lo - 2 * WALL) / 2
        a, b = max(lo + WALL, t - half), min(hi - WALL, t + half)
        if b - a > EPS:
            out[side].append((a, b, other))
    for side in out:
        out[side].sort()
    return out


Rect = Tuple[float, float, float, float]   # x0, y0, x1, y1


def _subtract(rect: Rect, hole: Rect) -> List[Rect]:
    """rect minus hole as up to four rectangles."""
    x0, y0, x1, y1 = rect
    hx0, hy0, hx1, hy1 = max(x0, hole[0]), max(y0, hole[1]), min(x1, hole[2]), min(y1, hole[3])
    if hx1 - hx0 <= EPS or hy1 - hy0 <= EPS:
        return [rect]
    out = [(x0, y0, x1, hy0), (x0, hy1, x1, y1), (x0, hy0, hx0, hy1), (hx1, hy0, x1, hy1)]
    return [q for q in out if q[2] - q[0] > EPS and q[3] - q[1] > EPS]


def _room_parts(plan: Plan, r: PlacedRoom, door_w: float, door_h: float,
                holes: List[Rect] = (), wall_cap: Optional[float] = None) -> Tuple[List[dict], List[dict]]:
    parts, doors = [], []
    z0 = r.floor * FLOOR_HEIGHT
    g = r.id
    slabs = [(r.x, r.y, r.x + r.w, r.y + r.d)]
    for hole in holes:   # stair openings from the floor below
        slabs = [q for s in slabs for q in _subtract(s, hole)]
    for i, (x0, y0, x1, y1) in enumerate(slabs):
        parts.append(_part(g, "Floor" if len(slabs) == 1 else "Floor_%d" % (i + 1), "floor",
                           (x0 + x1) / 2, (y0 + y1) / 2, z0 - SLAB / 2, x1 - x0, y1 - y0, SLAB))
    if r.kind == "outdoor":
        return parts, doors
    h = r.height if wall_cap is None else min(r.height, wall_cap)
    dh = min(door_h, h)
    for side, gaps in _openings(plan, r, door_w).items():
        if side in "NS":
            line = r.y if side == "N" else r.y + r.d
            lo, hi = r.x - WALL / 2, r.x + r.w + WALL / 2
        else:
            line = r.x if side == "W" else r.x + r.w
            lo, hi = r.y + WALL / 2, r.y + r.d - WALL / 2

        def box(name, kind, a, b, zlo, zhi, **extra):
            mid, length = (a + b) / 2, b - a
            if side in "NS":
                return _part(g, name, kind, mid, line, z0 + (zlo + zhi) / 2, length, WALL, zhi - zlo, **extra)
            return _part(g, name, kind, line, mid, z0 + (zlo + zhi) / 2, WALL, length, zhi - zlo, **extra)

        cursor, k = lo, 0
        merged: List[Tuple[float, float, str]] = []
        for a, b, other in gaps:  # merge overlapping openings
            if merged and a <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(b, merged[-1][1]), merged[-1][2])
            else:
                merged.append((a, b, other))
        for a, b, other in merged:
            if a - cursor > EPS:
                k += 1
                parts.append(box("Wall_%s_%d" % (side, k), "wall", cursor, a, 0, h))
            if h - dh > EPS:
                parts.append(box("Lintel_%s_%s" % (side, other), "lintel", a, b, dh, h))
            doors.append(box("Door_%s" % other, "door", a, b, 0, dh, room=r.id, to=other, side=side))
            cursor = b
        if hi - cursor > EPS:
            k += 1
            parts.append(box("Wall_%s_%d" % (side, k), "wall", cursor, hi, 0, h))
    return parts, doors


def _corridor_parts(c, height: float) -> List[dict]:
    pts = [tuple(map(float, p)) for p in c.points]
    w, z0 = c.width, c.floor * FLOOR_HEIGHT
    g = "Corridor_%s_%s" % (c.a, c.b)
    n = len(pts) - 1
    dirs = []
    for i in range(n):
        dx, dy = pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]
        length = math.hypot(dx, dy)
        dirs.append((dx / length, dy / length, length) if length > EPS else None)
    parts = []
    for i in range(n):
        if dirs[i] is None:
            continue
        ux, uy, length = dirs[i]
        (px, py) = pts[i]
        nx, ny = -uy, ux                                   # one side's normal
        prev_turn = dirs[i - 1] if i > 0 else None         # direction of the segment before
        next_turn = dirs[i + 1] if i + 1 < n else None     # direction of the segment after
        # floor: extend into each corner so slabs overlap
        s0 = -w / 2 if prev_turn else 0.0
        s1 = length + (w / 2 if next_turn else 0.0)
        m = (s0 + s1) / 2
        sx, sy = (abs(ux) * (s1 - s0) + abs(nx) * w, abs(uy) * (s1 - s0) + abs(ny) * w)
        parts.append(_part(g, "Floor_%d" % (i + 1), "floor", px + ux * m, py + uy * m, z0 - SLAB / 2, sx, sy, SLAB))
        for sign, label in ((1, "L"), (-1, "R")):
            ox, oy = nx * sign, ny * sign
            a, b = 0.0, length
            # at a corner: this side is inner if the turn goes towards it; inner walls stop short, outer walls run on
            if prev_turn:
                inner = ox * -prev_turn[0] + oy * -prev_turn[1] > 0
                a = w / 2 if inner else -(w / 2 + WALL)
            if next_turn:
                inner = ox * next_turn[0] + oy * next_turn[1] > 0
                b = length - w / 2 if inner else length + w / 2 + WALL
            if b - a <= EPS:
                continue
            mid, run = (a + b) / 2, b - a
            off = w / 2 + WALL / 2
            cx, cy = px + ux * mid + ox * off, py + uy * mid + oy * off
            sx, sy = abs(ux) * run + abs(ox) * WALL, abs(uy) * run + abs(oy) * WALL
            parts.append(_part(g, "Wall_%s_%d" % (label, i + 1), "wall", cx, cy, z0 + height / 2, sx, sy, height))
    return parts


def build(plan: Plan) -> dict:
    """Blockout parts for an approved plan (the caller decides whether to require approval)."""
    m = plan.metrics
    door_w = float(m.get("door_w", 1.2))
    door_h = float(m.get("door_h", DOOR_H))
    corridor_h = float(m.get("corridor_h", CORRIDOR_H))
    parts, doors = [], []
    stair_parts, holes, caps, warnings = _stairs(plan, door_w)
    for r in plan.rooms:
        p, d = _room_parts(plan, r, door_w, door_h, holes.get(r.id, ()), caps.get(r.id))
        parts += p
        doors += d
    parts += stair_parts
    for c in plan.corridors:
        parts += _corridor_parts(c, corridor_h)
    starts = [r for r in plan.rooms if "start" in r.tags]
    return {
        "level": plan.level,
        "signature": signature(plan),
        "floor_height": FLOOR_HEIGHT,
        "parts": parts,
        "doors": doors,
        "stairs": [list(s) for s in plan.stairs],
        "warnings": warnings,
        "nav": _nav(plan, parts),
        "player_start": [starts[0].cx, starts[0].cy, starts[0].floor * FLOOR_HEIGHT] if starts else None,
    }


MAX_SLOPE = 45.0       # NavMesh agent max slope (degrees); the stairs here are about 33 degrees


def _nav(plan: Plan, parts: List[dict]) -> dict:
    """What the engines need to bake and check a NavMesh: the agent from the plan's capsule metrics, one check point
    per room (floor centre, which the stair flights and door openings leave clear) and the bounds of everything built."""
    m = plan.metrics
    lo = [min(p["center"][i] - p["size"][i] / 2 for p in parts) - 1.0 for i in range(3)] if parts else [0.0, 0.0, 0.0]
    hi = [max(p["center"][i] + p["size"][i] / 2 for p in parts) + 1.0 for i in range(3)] if parts else [0.0, 0.0, 0.0]
    return {
        "agent": {"radius": round(float(m.get("capsule_d", 0.84)) / 2, 4), "height": float(m.get("capsule_h", 1.92)),
                  "max_step": float(m.get("max_step", 0.45)), "max_slope": MAX_SLOPE},
        "start": next((r.id for r in plan.rooms if "start" in r.tags), plan.rooms[0].id if plan.rooms else ""),
        "rooms": [{"id": r.id, "name": r.name, "point": [round(r.cx, 4), round(r.cy, 4), r.floor * FLOOR_HEIGHT]} for r in plan.rooms],
        "bounds": [[round(v, 4) for v in lo], [round(v, 4) for v in hi]],
    }


def _f(v: float) -> str:
    return "%.3f" % (float(v) + 0.0)   # + 0.0 turns -0.0 into 0.0 so every engine formats it the same


def signature(plan: Plan) -> str:
    """Room geometry + door/corridor widths. The Unity builder recomputes this from the plan JSON
    (same field order, 3 decimals) and refuses stale blockout data."""
    m = plan.metrics
    rooms = ";".join("%s:%s,%s,%s,%s,%d,%s" % (r.id, _f(r.x), _f(r.y), _f(r.w), _f(r.d), r.floor, _f(r.height)) for r in plan.rooms)
    return rooms + "|" + _f(m.get("door_w", 1.2)) + "," + _f(m.get("corridor_w", 2.4))


def save(plan: Plan, path: str) -> dict:
    data = build(plan)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    return data


def _overlap(a: PlacedRoom, b: PlacedRoom) -> bool:
    return a.x < b.x + b.w - EPS and b.x < a.x + a.w - EPS and a.y < b.y + b.d - EPS and b.y < a.y + a.d - EPS


def _stairs(plan: Plan, door_w: float) -> Tuple[List[dict], Dict[str, List[Rect]], Dict[str, float], List[str]]:
    """One straight flight per stair link, inside the lower room against a long wall, bottom step at the end
    nearer that room's doors. Returns the step parts, holes to cut in the upper room's floor, wall caps for
    the lower room (its walls stop at the upper floor when that room sits over it) and warnings."""
    parts, holes, caps, warnings = [], {}, {}, []
    used: Dict[str, List[int]] = {}
    for pair in plan.stairs:
        ra, rb = plan.room(pair[0]), plan.room(pair[1])
        if ra is None or rb is None or ra.floor == rb.floor:
            continue
        lo, up = (ra, rb) if ra.floor < rb.floor else (rb, ra)
        rise = (up.floor - lo.floor) * FLOOR_HEIGHT
        n = int(math.ceil(rise / RISER_MAX - 1e-9))
        riser, run = rise / n, n * TREAD
        along_x = lo.w >= lo.d
        a0, a1 = (lo.x, lo.x + lo.w) if along_x else (lo.y, lo.y + lo.d)       # long axis
        c0, c1 = (lo.y, lo.y + lo.d) if along_x else (lo.x, lo.x + lo.w)       # cross axis
        inner0, inner1 = a0 + WALL / 2, a1 - WALL / 2
        width = max(0.6, min(STAIR_W, (c1 - c0) - WALL - 0.84))                # leave a capsule-wide walkway
        if run > inner1 - inner0 + EPS:
            warnings.append("Stairs {} -> {}: a {:.1f} m flight ({} steps) does not fit in {} ({:.1f} m inside); "
                            "make the room longer or add a landing by hand".format(lo.name, up.name, run, n, lo.name, inner1 - inner0))
        # long wall with fewer doors gets the flight; a second flight takes the other wall
        ops = _openings(plan, lo, door_w)
        long_sides = ("N", "S") if along_x else ("W", "E")
        taken = used.setdefault(lo.id, [])
        order = sorted((0, 1), key=lambda k: (len(ops[long_sides[k]]), k))
        side = next((k for k in order if k not in taken), order[0])
        if len(taken) >= 2:
            warnings.append("Stairs {} -> {}: {} already has two flights; this one overlaps".format(lo.name, up.name, lo.name))
        taken.append(side)
        v0 = c0 + WALL / 2 if side == 0 else c1 - WALL / 2 - width
        # bottom step at the end nearer the doors (doors on the short end walls count at that end)
        mids = [((a + b) / 2) for s_ in long_sides for (a, b, _o) in ops[s_]]
        ends = ("W", "E") if along_x else ("N", "S")
        mids += [a0] * len(ops[ends[0]]) + [a1] * len(ops[ends[1]])
        climb_up = not mids or sum(mids) / len(mids) <= (a0 + a1) / 2
        start = inner0 if climb_up else inner1
        z0 = lo.floor * FLOOR_HEIGHT
        name = "Stairs_to_" + up.id
        for i in range(n):
            s0, s1 = (start + i * TREAD, start + (i + 1) * TREAD) if climb_up else (start - (i + 1) * TREAD, start - i * TREAD)
            top = (i + 1) * riser
            if along_x:
                parts.append(_part(lo.id, "%s_%02d" % (name, i + 1), "stair", (s0 + s1) / 2, v0 + width / 2, z0 + top / 2, TREAD, width, top))
            else:
                parts.append(_part(lo.id, "%s_%02d" % (name, i + 1), "stair", v0 + width / 2, (s0 + s1) / 2, z0 + top / 2, width, TREAD, top))
        f0, f1 = (start, start + run) if climb_up else (start - run, start)
        hole = (f0, v0, f1, v0 + width) if along_x else (v0, f0, v0 + width, f1)
        holes.setdefault(up.id, []).append(hole)
        if _overlap(lo, up):
            caps[lo.id] = min(caps.get(lo.id, rise), rise)
        else:
            warnings.append("Stairs {} -> {}: {} is not above {}, so the top of the flight leads nowhere; "
                            "move it over the stairs in the plan".format(lo.name, up.name, up.name, lo.name))
    return parts, holes, caps, warnings

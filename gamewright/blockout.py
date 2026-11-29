"""Blockout geometry from an approved 2D plan: engine-agnostic boxes the Unity and Unreal plugins build.

Every part is an axis-aligned box in plan space (metres): x right, y down the page (plan Y), z up.
- Rooms: a floor slab and, unless outdoor, four walls split around door openings, with a lintel above
  each opening. Walls sit centred on the room boundary; north/south walls run one wall thickness long
  so the corners close.
- Corridors: a floor slab per polyline segment and a wall on each side. At a turn the outer wall runs
  on past the corner and the inner wall stops short, so corners are closed without blocking the path.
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


def _room_parts(plan: Plan, r: PlacedRoom, door_w: float, door_h: float) -> Tuple[List[dict], List[dict]]:
    parts, doors = [], []
    z0 = r.floor * FLOOR_HEIGHT
    g = r.id
    parts.append(_part(g, "Floor", "floor", r.x + r.w / 2, r.y + r.d / 2, z0 - SLAB / 2, r.w, r.d, SLAB))
    if r.kind == "outdoor":
        return parts, doors
    h = r.height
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
    for r in plan.rooms:
        p, d = _room_parts(plan, r, door_w, door_h)
        parts += p
        doors += d
    for c in plan.corridors:
        parts += _corridor_parts(c, corridor_h)
    starts = [r for r in plan.rooms if "start" in r.tags]
    return {
        "level": plan.level,
        "signature": signature(plan),
        "floor_height": FLOOR_HEIGHT,
        "parts": parts,
        "doors": doors,
        "stairs": [list(s) for s in plan.stairs],   # flights are a later pass; listed so engines can mark them
        "player_start": [starts[0].cx, starts[0].cy, starts[0].floor * FLOOR_HEIGHT] if starts else None,
    }


def _f(v: float) -> str:
    return "%.3f" % (float(v) + 0.0)   # + 0.0 turns -0.0 into 0.0 so every engine formats it the same


def signature(plan: Plan) -> str:
    """Room geometry + door/corridor widths. The Unity builder recomputes this from the plan JSON
    (same field order, 3 decimals) and refuses stale blockout data."""
    m = plan.metrics
    rooms = ";".join("%s:%s,%s,%s,%s,%d,%s" % (r.id, _f(r.x), _f(r.y), _f(r.w), _f(r.d), r.floor, _f(r.height)) for r in plan.rooms)
    return rooms + "|" + _f(m.get("door_w", 1.2)) + "," + _f(m.get("corridor_w", 2.4))


def save(plan: Plan, path: str) -> str:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(build(plan), f, indent=1)
    return path

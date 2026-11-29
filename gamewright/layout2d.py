"""2D-first level plan: lay rooms out from the GameSpec graph, check gameplay
metrics, and render a top-down map + side elevation as SVG.

The plan is data (`Plan`) so the engine plugins build the blockout from it, and
the user can edit positions (JSON) before approving. Units are metres.
"""
import json
import math
from collections import deque
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Tuple

from .gamespec import GameSpec, Level, slug

DEFAULT_METRICS = {"capsule_d": 0.84, "capsule_h": 1.92, "corridor_w": 2.4, "corridor_len": 4.0, "door_w": 1.2,
                   "min_room": 2.5, "min_height": 2.4, "walk_speed": 4.5, "max_step": 0.45, "mantle": [0.45, 1.4]}

ZONE_COLOURS = ["#1f6f6a", "#6a4c93", "#8a5a2b", "#2f5d8a", "#7a2e4a", "#4f6b2a", "#5a5f6a"]


@dataclass
class PlacedRoom:
    id: str
    name: str
    x: float
    y: float
    w: float
    d: float
    floor: int = 0
    height: float = 3.0
    kind: str = "room"
    tags: List[str] = field(default_factory=list)
    music: str = ""
    locked: bool = False        # position set by hand (plan editor / JSON); re-runs keep it

    @property
    def cx(self):
        return self.x + self.w / 2

    @property
    def cy(self):
        return self.y + self.d / 2

    def overlaps(self, o: "PlacedRoom", gap: float = 0.0) -> bool:
        return not (self.x + self.w + gap <= o.x or o.x + o.w + gap <= self.x or
                    self.y + self.d + gap <= o.y or o.y + o.d + gap <= self.y)


@dataclass
class Corridor:
    a: str
    b: str
    points: List[Tuple[float, float]]
    width: float
    floor: int = 0


@dataclass
class Plan:
    level: str
    rooms: List[PlacedRoom] = field(default_factory=list)
    corridors: List[Corridor] = field(default_factory=list)
    stairs: List[Tuple[str, str]] = field(default_factory=list)
    path: List[str] = field(default_factory=list)          # room ids along the critical path
    objectives: List[Tuple[int, str, str]] = field(default_factory=list)  # (n, room id, text)
    checks: List[dict] = field(default_factory=list)
    metrics: dict = field(default_factory=lambda: dict(DEFAULT_METRICS))
    approved: bool = False

    def room(self, rid: str) -> Optional[PlacedRoom]:
        return next((r for r in self.rooms if r.id == rid), None)

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2)

    def save(self, path: str) -> str:
        with open(path, "w", encoding="utf-8") as f:
            f.write(self.to_json())
        return path

    @classmethod
    def load(cls, path: str) -> "Plan":
        with open(path, "r", encoding="utf-8") as f:
            d = json.load(f)
        p = cls(level=d["level"], metrics=d.get("metrics", dict(DEFAULT_METRICS)), approved=d.get("approved", False))
        p.rooms = [PlacedRoom(**r) for r in d.get("rooms", [])]
        p.corridors = [Corridor(c["a"], c["b"], [tuple(x) for x in c["points"]], c["width"], c.get("floor", 0))
                       for c in d.get("corridors", [])]
        p.stairs = [tuple(s) for s in d.get("stairs", [])]
        p.path = d.get("path", [])
        p.objectives = [tuple(o) for o in d.get("objectives", [])]
        p.checks = d.get("checks", [])
        return p


# ------------------------------------------------------------------ layout

def _start_room(L: Level):
    return next((r for r in L.rooms if "start" in r.tags), L.rooms[0])


def layout(L: Level, metrics: Optional[dict] = None, overrides: Optional[Dict[str, Tuple[float, float]]] = None) -> Plan:
    """Place rooms from the level graph. `overrides` (room id -> (x, y)) pins hand-placed rooms; they are
    marked locked and corridors are routed to where they actually are."""
    m = dict(DEFAULT_METRICS, **(metrics or {}))
    plan = Plan(level=L.id, metrics=m)
    if not L.rooms:
        return plan
    by_id = {r.id: r for r in L.rooms}
    gap = m["corridor_len"]
    placed: Dict[str, PlacedRoom] = {}
    floors = sorted({r.floor for r in L.rooms})
    for fl in floors:
        rooms = [r for r in L.rooms if r.floor == fl]
        if not rooms:
            continue
        start = next((r for r in rooms if "start" in r.tags), None)
        if start is None:  # first room on this floor reached from another floor, else first listed
            start = next((r for r in rooms if any(by_id.get(c) and by_id[c].floor != fl for c in r.connects)), rooms[0])
        order = deque([start.id])
        seen = {start.id}
        floor_placed: List[PlacedRoom] = []

        def put(r, x, y):
            pr = PlacedRoom(r.id, r.name, x, y, r.size_m[0], r.size_m[1], r.floor, r.height_m, r.kind, list(r.tags), r.music)
            placed[r.id] = pr
            floor_placed.append(pr)
            return pr

        # a floor reached by stairs sits over (or under) the room its stairs come from, so 3D floors line up
        anchor = next((placed[c] for c in start.connects if c in placed and placed[c].floor != fl), None)
        if anchor is not None:
            put(start, anchor.cx - start.size_m[0] / 2, anchor.cy - start.size_m[1] / 2)
        else:
            put(start, 0.0, 0.0)
        pending = [r for r in rooms if r.id != start.id]
        while order or pending:
            if not order:  # disconnected component: place below everything
                r = pending[0]
                maxy = max(p.y + p.d for p in floor_placed)
                put(r, 0.0, maxy + gap * 2)
                seen.add(r.id)
                order.append(r.id)
                pending = [x for x in pending if x.id != r.id]
                continue
            cur = placed[order.popleft()]
            for nid in by_id[cur.id].connects:
                n = by_id.get(nid)
                if n is None or n.floor != fl or nid in seen:
                    continue
                w, d = n.size_m
                cands = [(cur.x + cur.w + gap, cur.cy - d / 2), (cur.cx - w / 2, cur.y + cur.d + gap),
                         (cur.x - gap - w, cur.cy - d / 2), (cur.cx - w / 2, cur.y - gap - d)]
                spot = None
                for mult in (1, 1.6, 2.4, 3.5, 5):
                    for (x, y) in cands:
                        x2 = cur.cx + (x + w / 2 - cur.cx) * mult - w / 2
                        y2 = cur.cy + (y + d / 2 - cur.cy) * mult - d / 2
                        trial = PlacedRoom(n.id, n.name, x2, y2, w, d)
                        if not any(trial.overlaps(p, 1.0) for p in floor_placed):
                            spot = (x2, y2)
                            break
                    if spot:
                        break
                if spot is None:
                    maxx = max(p.x + p.w for p in floor_placed)
                    spot = (maxx + gap, cur.y)
                put(n, *spot)
                seen.add(nid)
                order.append(nid)
                pending = [x for x in pending if x.id != nid]
    for rid, (x, y) in (overrides or {}).items():
        if rid in placed:
            placed[rid].x, placed[rid].y, placed[rid].locked = float(x), float(y), True
    plan.rooms = [placed[r.id] for r in L.rooms if r.id in placed]
    # corridors / stairs
    done = set()
    for r in L.rooms:
        for c in r.connects:
            key = tuple(sorted((r.id, c)))
            if key in done or c not in placed:
                continue
            done.add(key)
            a, b = placed[r.id], placed[c]
            if a.floor != b.floor:
                plan.stairs.append(key)
                continue
            plan.corridors.append(Corridor(a.id, b.id, _route(a, b), m["corridor_w"], a.floor))
    return plan


def _edge_point(r: PlacedRoom, tx: float, ty: float) -> Tuple[float, float]:
    dx, dy = tx - r.cx, ty - r.cy
    if abs(dx) * r.d >= abs(dy) * r.w:
        return (r.x + r.w if dx > 0 else r.x, min(max(ty, r.y + 1), r.y + r.d - 1))
    return (min(max(tx, r.x + 1), r.x + r.w - 1), r.y + r.d if dy > 0 else r.y)


def _route(a: PlacedRoom, b: PlacedRoom) -> List[Tuple[float, float]]:
    p1 = _edge_point(a, b.cx, b.cy)
    p2 = _edge_point(b, a.cx, a.cy)
    if abs(p1[0] - p2[0]) < 1e-6 or abs(p1[1] - p2[1]) < 1e-6:
        return [p1, p2]
    horizontal_first = p1[0] in (a.x, a.x + a.w)
    mid = (p2[0], p1[1]) if horizontal_first else (p1[0], p2[1])
    return [p1, mid, p2]


# ------------------------------------------------------------------ path + checks

def graph(L: Level) -> Dict[str, List[str]]:
    return {r.id: list(r.connects) for r in L.rooms}


def shortest(g: Dict[str, List[str]], a: str, b: str) -> List[str]:
    if a == b:
        return [a]
    prev = {a: None}
    q = deque([a])
    while q:
        c = q.popleft()
        for n in g.get(c, []):
            if n not in prev:
                prev[n] = c
                if n == b:
                    out = [b]
                    while prev[out[-1]] is not None:
                        out.append(prev[out[-1]])
                    return out[::-1]
                q.append(n)
    return []


def critical_path(spec: GameSpec, L: Level, plan: Plan) -> None:
    g = graph(L)
    start = _start_room(L).id
    targets = []
    n = 0
    for m in spec.missions:
        if m.level and m.level != L.id:
            continue
        for o in m.objectives:
            n += 1
            rid = o.target if o.target in g else ""
            if not rid:  # objective text may name a room
                rid = next((r.id for r in L.rooms if r.name.lower() in o.text.lower()), "")
            if rid:
                targets.append(rid)
            plan.objectives.append((n, rid, o.text))
    goal = next((r.id for r in L.rooms if "goal" in r.tags), None)
    if goal and (not targets or targets[-1] != goal):
        targets.append(goal)
    if not targets:
        targets = [L.rooms[-1].id]
    path = [start]
    for t in targets:
        seg = shortest(g, path[-1], t)
        if not seg:
            plan.checks.append({"severity": "error", "check": "reachability",
                                "message": "No route from {} to {}".format(path[-1], t)})
            continue
        path += seg[1:]
    plan.path = path


def run_checks(spec: GameSpec, L: Level, plan: Plan) -> List[dict]:
    m = plan.metrics
    out = plan.checks

    def add(sev, check, msg):
        out.append({"severity": sev, "check": check, "message": msg})

    g = graph(L)
    start = _start_room(L).id
    reach = set()
    q = deque([start])
    while q:
        c = q.popleft()
        if c in reach:
            continue
        reach.add(c)
        q.extend(g.get(c, []))
    for r in L.rooms:
        if r.id not in reach:
            add("error", "reachability", "{} cannot be reached from the start".format(r.name))
    for n, rid, text in plan.objectives:
        if rid and rid not in reach:
            add("error", "objectives", "Objective {} ({}) is in an unreachable room".format(n, text))
        if not rid:
            add("warn", "objectives", "Objective {} ({}) is not tied to a room; place its trigger by hand".format(n, text))
    for r in plan.rooms:
        if min(r.w, r.d) < m["min_room"]:
            add("warn", "metrics", "{} is {:.1f} m wide: tight for the {:.2f} m capsule to turn".format(r.name, min(r.w, r.d), m["capsule_d"]))
        if r.height < m["min_height"]:
            add("error", "metrics", "{} ceiling {:.1f} m is below the {:.1f} m minimum".format(r.name, r.height, m["min_height"]))
        deg = len(g.get(r.id, []))
        if deg == 1 and not set(r.tags) & {"start", "goal", "secret", "boss"}:
            add("info", "flow", "{} is a dead end (fine for loot/secrets, consider a loop)".format(r.name))
    if m["corridor_w"] < m["capsule_d"] * 2:
        add("warn", "metrics", "Corridors ({:.1f} m) fit one character at a time".format(m["corridor_w"]))
    if m["door_w"] < m["capsule_d"] + 0.1:
        add("error", "metrics", "Doors ({:.2f} m) are narrower than the capsule".format(m["door_w"]))
    for i, a in enumerate(plan.rooms):
        for b in plan.rooms[i + 1:]:
            if a.floor == b.floor and a.overlaps(b):
                add("error", "layout", "{} overlaps {}".format(a.name, b.name))
    # path length/time
    length = 0.0
    for a, b in zip(plan.path, plan.path[1:]):
        ra, rb = plan.room(a), plan.room(b)
        if ra and rb:
            length += abs(ra.cx - rb.cx) + abs(ra.cy - rb.cy) + (3.5 * abs(ra.floor - rb.floor))
    add("info", "pacing", "Critical path ≈ {:.0f} m, {:.0f} s at walking pace, through {} rooms".format(
        length, length / m["walk_speed"], len(plan.path)))
    return out


def plan_level(spec: GameSpec, L: Level, metrics: Optional[dict] = None, previous: Optional[Plan] = None) -> Plan:
    """Plan a level. With `previous` (the existing <level>.plan.json) a re-run keeps its metrics, its locked
    room positions and its approval, but approval only survives when the new plan is identical to the
    approved one; any change to what would be built sends it back to draft."""
    m = dict(previous.metrics) if previous else {}
    m.update(metrics or {})
    pins = {r.id: (r.x, r.y) for r in previous.rooms if r.locked} if previous else {}
    p = layout(L, m, pins)
    critical_path(spec, L, p)
    run_checks(spec, L, p)
    if previous and previous.approved:
        p.approved = fingerprint(p) == fingerprint(previous)
    return p


def fingerprint(plan: Plan) -> str:
    """What blockout builds from: room geometry, links, stairs, objectives and metrics (not checks or flags)."""
    rnd = lambda v: round(float(v), 3)
    rooms = sorted((r.id, rnd(r.x), rnd(r.y), rnd(r.w), rnd(r.d), r.floor, rnd(r.height), r.kind, sorted(r.tags)) for r in plan.rooms)
    links = sorted(tuple(sorted((c.a, c.b))) for c in plan.corridors)  # routes/widths follow from rooms + metrics
    stairs = sorted(tuple(sorted(s)) for s in plan.stairs)
    objs = [(int(n), rid, text) for n, rid, text in plan.objectives]
    metrics = sorted((k, json.dumps(v)) for k, v in plan.metrics.items())
    return json.dumps([rooms, links, stairs, objs, metrics])


# ------------------------------------------------------------------ SVG

def _esc(s: str) -> str:
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;"))


def render_svg(plan: Plan, spec: Optional[GameSpec] = None, title: str = "", max_px: int = 1100) -> str:
    if not plan.rooms:
        return '<svg xmlns="http://www.w3.org/2000/svg" width="400" height="80"><text x="10" y="40">No rooms</text></svg>'
    floors = sorted({r.floor for r in plan.rooms})
    panels = []
    for fl in floors:
        rs = [r for r in plan.rooms if r.floor == fl]
        cs = [c for c in plan.corridors if c.floor == fl]
        xs = [r.x for r in rs] + [p[0] for c in cs for p in c.points]
        ys = [r.y for r in rs] + [p[1] for c in cs for p in c.points]
        xe = [r.x + r.w for r in rs] + xs
        ye = [r.y + r.d for r in rs] + ys
        panels.append((fl, min(xs) - 4, min(ys) - 4, max(xe) + 4, max(ye) + 4, rs, cs))
    total_w = sum(p[3] - p[1] for p in panels) + 6 * (len(panels) - 1)
    max_h = max(p[4] - p[2] for p in panels)
    s = min(max_px / max(total_w, 1), 700 / max(max_h, 1), 40)
    legend_h = 150
    W = int(total_w * s) + 40
    H = int(max_h * s) + 70 + legend_h
    zones = sorted({r.music for r in plan.rooms if r.music})
    zcol = {z: ZONE_COLOURS[i % len(ZONE_COLOURS)] for i, z in enumerate(zones)}
    obj_rooms = {}
    for n, rid, text in plan.objectives:
        obj_rooms.setdefault(rid, []).append(n)
    o = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {} {}" width="{}" height="{}" font-family="Segoe UI,Arial,sans-serif">'.format(W, H, W, H),
         '<rect width="100%" height="100%" fill="#1d1f23"/>',
         '<text x="20" y="28" fill="#e3e6ea" font-size="18" font-weight="600">{}</text>'.format(_esc(title or plan.level)),
         '<text x="20" y="46" fill="#9aa3ad" font-size="12">Top-down plan · 1 m grid, 10 m major · {} · {}</text>'.format(
             "approved" if plan.approved else "draft: review before blockout", "{} floor(s)".format(len(floors)))]
    ox = 20.0
    for fl, x0, y0, x1, y1, rs, cs in panels:
        pw, ph = (x1 - x0) * s, (y1 - y0) * s
        oy = 60.0

        def X(v):
            return ox + (v - x0) * s

        def Y(v):
            return oy + (v - y0) * s
        o.append('<g>')
        o.append('<rect x="{:.1f}" y="{:.1f}" width="{:.1f}" height="{:.1f}" fill="#24272c" stroke="#3a3d43"/>'.format(ox, oy, pw, ph))
        if s >= 4:
            for gx in range(int(math.floor(x0)), int(math.ceil(x1)) + 1):
                o.append('<line x1="{0:.1f}" y1="{1:.1f}" x2="{0:.1f}" y2="{2:.1f}" stroke="{3}" stroke-width="{4}"/>'.format(
                    X(gx), oy, oy + ph, "#3b4048" if gx % 10 == 0 else "#2b2e33", 1 if gx % 10 == 0 else 0.5))
            for gy in range(int(math.floor(y0)), int(math.ceil(y1)) + 1):
                o.append('<line x1="{1:.1f}" y1="{0:.1f}" x2="{2:.1f}" y2="{0:.1f}" stroke="{3}" stroke-width="{4}"/>'.format(
                    Y(gy), ox, ox + pw, "#3b4048" if gy % 10 == 0 else "#2b2e33", 1 if gy % 10 == 0 else 0.5))
        for c in cs:
            pts = " ".join("{:.1f},{:.1f}".format(X(a), Y(b)) for a, b in c.points)
            o.append('<polyline points="{}" fill="none" stroke="#565b63" stroke-width="{:.1f}" stroke-linejoin="round"/>'.format(pts, c.width * s))
        for r in rs:
            fill = zcol.get(r.music, "#33363c")
            stroke = "#3fb68b" if "start" in r.tags else "#e05555" if "goal" in r.tags else "#8a9099"
            o.append('<rect x="{:.1f}" y="{:.1f}" width="{:.1f}" height="{:.1f}" rx="2" fill="{}" fill-opacity=".55" stroke="{}" stroke-width="{}"/>'.format(
                X(r.x), Y(r.y), r.w * s, r.d * s, fill, stroke, 2.5 if stroke != "#8a9099" else 1.2))
            fs = max(9, min(14, r.w * s / 8))
            o.append('<text x="{:.1f}" y="{:.1f}" fill="#f1f3f5" font-size="{:.0f}" text-anchor="middle" font-weight="600">{}</text>'.format(
                X(r.cx), Y(r.cy) - 2, fs, _esc(r.name)))
            o.append('<text x="{:.1f}" y="{:.1f}" fill="#b9c0c8" font-size="{:.0f}" text-anchor="middle">{:g} × {:g} m · h {:g}</text>'.format(
                X(r.cx), Y(r.cy) + fs, fs * .8, r.w, r.d, r.height))
            for k, n in enumerate(obj_rooms.get(r.id, [])):
                cx, cy = X(r.x) + 12 + k * 20, Y(r.y) + 12
                o.append('<circle cx="{:.1f}" cy="{:.1f}" r="8.5" fill="#f58c33"/><text x="{:.1f}" y="{:.1f}" fill="#111" font-size="10" font-weight="700" text-anchor="middle">{}</text>'.format(cx, cy, cx, cy + 3.5, n))
            if "start" in r.tags:
                o.append('<text x="{:.1f}" y="{:.1f}" fill="#3fb68b" font-size="11" font-weight="700" text-anchor="end">START</text>'.format(X(r.x + r.w) - 4, Y(r.y + r.d) - 4))
            if "goal" in r.tags:
                o.append('<text x="{:.1f}" y="{:.1f}" fill="#e05555" font-size="11" font-weight="700" text-anchor="end">GOAL</text>'.format(X(r.x + r.w) - 4, Y(r.y + r.d) - 4))
        pts = [(plan.room(a).cx, plan.room(a).cy) for a in plan.path if plan.room(a) and plan.room(a).floor == fl]
        if len(pts) > 1:
            o.append('<polyline points="{}" fill="none" stroke="#2bbfb3" stroke-width="2.5" stroke-dasharray="7 5"/>'.format(
                " ".join("{:.1f},{:.1f}".format(X(a), Y(b)) for a, b in pts)))
        for a, b in plan.stairs:
            for rid in (a, b):
                r = plan.room(rid)
                if r and r.floor == fl:
                    o.append('<text x="{:.1f}" y="{:.1f}" fill="#f2c14e" font-size="12" font-weight="700">⇅ stairs</text>'.format(X(r.x) + 4, Y(r.y + r.d) - 4))
        o.append('<text x="{:.1f}" y="{:.1f}" fill="#9aa3ad" font-size="12">Floor {}</text>'.format(ox + 4, oy + ph + 14, fl))
        # scale bar 10 m
        o.append('<line x1="{0:.1f}" y1="{1:.1f}" x2="{2:.1f}" y2="{1:.1f}" stroke="#e3e6ea" stroke-width="2"/><text x="{2:.1f}" y="{3:.1f}" fill="#e3e6ea" font-size="11" text-anchor="end">10 m</text>'.format(
            ox + pw - 10 * s - 6, oy + ph + 12, ox + pw - 6, oy + ph + 26))
        o.append('</g>')
        ox += pw + 6 * s
    ly = H - legend_h + 10
    items = [("#3fb68b", "Start room"), ("#e05555", "Goal room"), ("#2bbfb3", "Critical path"), ("#f58c33", "Objective (order)"), ("#565b63", "Corridor")]
    items += [(zcol[z], "Music: " + z) for z in zones]
    for i, (c, t) in enumerate(items):
        x = 20 + (i % 4) * 260
        y = ly + (i // 4) * 22
        o.append('<rect x="{}" y="{}" width="14" height="14" rx="3" fill="{}"/><text x="{}" y="{}" fill="#c9ced4" font-size="12">{}</text>'.format(x, y, c, x + 20, y + 12, _esc(t)))
    nerr = sum(1 for c in plan.checks if c["severity"] == "error")
    nw = sum(1 for c in plan.checks if c["severity"] == "warn")
    pace = next((c["message"] for c in plan.checks if c["check"] == "pacing"), "")
    o.append('<text x="20" y="{}" fill="{}" font-size="12">Checks: {} error(s), {} warning(s). {}</text>'.format(
        H - 16, "#e05555" if nerr else "#9aa3ad", nerr, nw, _esc(pace)))
    o.append('</svg>')
    return "\n".join(o)


def render_elevation(plan: Plan, title: str = "") -> str:
    """Side view along X: each room as a box of its height on its floor."""
    if not plan.rooms:
        return '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"/>'
    fh = 3.6
    x0 = min(r.x for r in plan.rooms) - 2
    x1 = max(r.x + r.w for r in plan.rooms) + 2
    top = max(r.floor * fh + r.height for r in plan.rooms) + 1
    bot = min(r.floor * fh for r in plan.rooms) - 1
    s = min(1000 / (x1 - x0), 360 / (top - bot), 30)
    W, H = int((x1 - x0) * s) + 40, int((top - bot) * s) + 70
    o = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {0} {1}" width="{0}" height="{1}" font-family="Segoe UI,Arial,sans-serif">'.format(W, H),
         '<rect width="100%" height="100%" fill="#1d1f23"/>',
         '<text x="20" y="26" fill="#e3e6ea" font-size="15" font-weight="600">{} · side elevation</text>'.format(_esc(title or plan.level))]

    def X(v):
        return 20 + (v - x0) * s

    def Y(v):
        return 40 + (top - v) * s
    m = plan.metrics
    for r in sorted(plan.rooms, key=lambda r: r.floor):
        z = r.floor * fh
        o.append('<rect x="{:.1f}" y="{:.1f}" width="{:.1f}" height="{:.1f}" fill="#33363c" fill-opacity=".7" stroke="#8a9099"/>'.format(X(r.x), Y(z + r.height), r.w * s, r.height * s))
        o.append('<text x="{:.1f}" y="{:.1f}" fill="#e3e6ea" font-size="11" text-anchor="middle">{}</text>'.format(X(r.cx), Y(z + r.height / 2), _esc(r.name)))
    o.append('<rect x="{:.1f}" y="{:.1f}" width="{:.1f}" height="{:.1f}" fill="none" stroke="#2bbfb3" stroke-dasharray="3 2"/>'.format(X(x0 + 1), Y(m["capsule_h"]), m["capsule_d"] * s, m["capsule_h"] * s))
    o.append('<text x="{:.1f}" y="{:.1f}" fill="#2bbfb3" font-size="10">capsule</text>'.format(X(x0 + 1), Y(m["capsule_h"]) - 3))
    o.append('<line x1="20" x2="{}" y1="{:.1f}" y2="{:.1f}" stroke="#565b63"/>'.format(W - 20, Y(0), Y(0)))
    o.append('</svg>')
    return "\n".join(o)

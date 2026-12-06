"""GameWright Room Kit for Unreal: one parametric blockout piece (a room with doors, a corridor, a stair flight or an
arena with pillars) built in front of the level viewport camera. Pieces are for sketching and skip the 2D plan and
approval; whole levels go through GDD templates and the approved plan.

The geometry is a port of RoomKit in the Unity package (unity/.../Editor/RoomKitWindow.cs), with the same metrics as
gamewright/blockout.py: 0.2 m walls and slabs, 1.2 x 2.2 m doors, risers of at most 18 cm, 28 cm treads.

Kit space is metres with north, east and up axes. Facing north, east is on the right, so in Unreal north is +X
(forward), east is +Y (right) and up is +Z; the Unity version uses north = +Z, east = +X, up = +Y.

The GameWright Room Kit tab (C++, GameWrightEditor module) calls build(piece, params). The pure helpers (room, corridor,
stairs, switchback, arena, parts_for, place, actions) have no Unreal dependency; tests/test_unreal_roomkit.py checks them.
"""
import json
import math

try:
    import unreal
except ImportError:          # outside the editor (tests)
    unreal = None

WALL = 0.2
SLAB = 0.2
RISER_MAX = 0.18
TREAD = 0.28
STOREY = 3.6
CM = 100.0
CUBE = "/Engine/BasicShapes/Cube.Cube"
PIECES = ("room", "corridor", "stairs", "arena")

DEFAULTS = {
    "room": {"width": 10.0, "depth": 8.0, "height": 3.4, "doors_n": 1, "doors_s": 1, "doors_e": 0, "doors_w": 0,
             "door_w": 1.2, "door_h": 2.2},
    "corridor": {"length": 8.0, "width": 2.4, "height": 3.0, "shape": "straight", "after_turn": 6.0},
    "stairs": {"storeys": 1, "width": 1.2, "switchback": False},
    "arena": {"size": 24.0, "height": 8.0, "doors": 1, "pillars": 3},
}


def part(name, kind, center, size):
    """One box: center and size are (east, north, up) in metres."""
    return {"name": name, "kind": kind, "center": tuple(float(v) for v in center), "size": tuple(float(v) for v in size)}


# ------------------------------------------------------------------ pieces (same layouts as the Unity RoomKit)

def _side(parts, side, doors, length, door_w, door_h, h, at, along_east):
    doors = max(0, min(int(doors), max(0, int(math.floor(length / (door_w + 0.6))))))
    dw, dh = min(door_w, length - 0.4), min(door_h, h)
    cuts = []
    for i in range(doors):
        c = -length / 2 + length * (i + 1) / (doors + 1)
        cuts.append((c - dw / 2, c + dw / 2))

    def box(name, kind, a, b, z0, z1):
        e, n = at((a + b) / 2)
        size = (b - a, WALL, z1 - z0) if along_east else (WALL, b - a, z1 - z0)
        parts.append(part(name, kind, (e, n, (z0 + z1) / 2), size))

    cursor, k = -length / 2, 0
    for c0, c1 in cuts:
        if c0 - cursor > 1e-4:
            k += 1
            box("Wall_%s_%d" % (side, k), "wall", cursor, c0, 0, h)
        if h - dh > 1e-4:
            box("Lintel_%s_%d" % (side, k), "lintel", c0, c1, dh, h)
        cursor = c1
    if length / 2 - cursor > 1e-4:
        k += 1
        box("Wall_%s_%d" % (side, k), "wall", cursor, length / 2, 0, h)


def room(w, d, h, doors_n=1, doors_s=1, doors_e=0, doors_w=0, door_w=1.2, door_h=2.2):
    """A w (east-west) x d (north-south) room with evenly spaced door openings per side and lintels above them."""
    parts = [part("Floor", "floor", (0, 0, -SLAB / 2), (w, d, SLAB))]
    _side(parts, "N", doors_n, w + WALL, door_w, door_h, h, lambda t: (t, d / 2), True)
    _side(parts, "S", doors_s, w + WALL, door_w, door_h, h, lambda t: (t, -d / 2), True)
    _side(parts, "E", doors_e, d - WALL, door_w, door_h, h, lambda t: (w / 2, t), False)
    _side(parts, "W", doors_w, d - WALL, door_w, door_h, h, lambda t: (-w / 2, t), False)
    return parts


def corridor(pts, width, height):
    """A corridor along a polyline of (east, north) points. At a turn the outer wall runs past the corner and the inner
    wall stops short, so the corner is sealed but walkable (as in gamewright/blockout.py)."""
    parts = []
    n = len(pts) - 1
    dirs, lens = [], []
    for i in range(n):
        vx, vy = pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]
        ln = math.hypot(vx, vy)
        lens.append(ln)
        dirs.append((vx / ln, vy / ln) if ln > 1e-4 else None)
    for i in range(n):
        if dirs[i] is None:
            continue
        u = dirs[i]
        nrm = (-u[1], u[0])
        prev = dirs[i - 1] if i > 0 else None
        nxt = dirs[i + 1] if i + 1 < n else None
        s0 = -width / 2 if prev else 0.0
        s1 = lens[i] + (width / 2 if nxt else 0.0)
        fm = (pts[i][0] + u[0] * (s0 + s1) / 2, pts[i][1] + u[1] * (s0 + s1) / 2)
        parts.append(part("Floor_%d" % (i + 1), "floor", (fm[0], fm[1], -SLAB / 2),
                          (abs(u[0]) * (s1 - s0) + abs(nrm[0]) * width, abs(u[1]) * (s1 - s0) + abs(nrm[1]) * width, SLAB)))
        for sign in (1.0, -1.0):
            o = (nrm[0] * sign, nrm[1] * sign)
            a, b = 0.0, lens[i]
            if prev:
                a = width / 2 if o[0] * -prev[0] + o[1] * -prev[1] > 0 else -(width / 2 + WALL)
            if nxt:
                b = lens[i] - width / 2 if o[0] * nxt[0] + o[1] * nxt[1] > 0 else lens[i] + width / 2 + WALL
            if b - a <= 1e-4:
                continue
            off = width / 2 + WALL / 2
            c = (pts[i][0] + u[0] * (a + b) / 2 + o[0] * off, pts[i][1] + u[1] * (a + b) / 2 + o[1] * off)
            parts.append(part("Wall_%s_%d" % ("L" if sign > 0 else "R", i + 1), "wall", (c[0], c[1], height / 2),
                              (abs(u[0]) * (b - a) + abs(o[0]) * WALL, abs(u[1]) * (b - a) + abs(o[1]) * WALL, height)))
    return parts


def stairs(rise, width, landing=1.2):
    """A straight flight climbing north from 0, with a landing slab at the top."""
    n = max(1, int(math.ceil(rise / RISER_MAX - 1e-4)))
    riser = rise / n
    parts = []
    for i in range(n):
        top = (i + 1) * riser
        parts.append(part("Step_%02d" % (i + 1), "stair", (0, (i + 0.5) * TREAD, top / 2), (width, TREAD, top)))
    if landing > 0:
        parts.append(part("Landing", "floor", (0, n * TREAD + landing / 2, rise - SLAB / 2), (width, landing, SLAB)))
    return parts


def switchback(rise, width, landing=1.2):
    """Flight A climbs half the rise north on the west side, a half landing turns, flight B climbs the rest back south
    on the east side and ends on a landing slab. Footprint: 2 x width across, ceil(steps / 2) treads + width along."""
    n = max(2, int(math.ceil(rise / RISER_MAX - 1e-4)))
    n1 = (n + 1) // 2
    n2 = n - n1
    riser, turn = rise / n, n1 * TREAD
    parts = []
    for i in range(n1):
        top = (i + 1) * riser
        parts.append(part("Step_%02d" % (i + 1), "stair", (-width / 2, (i + 0.5) * TREAD, top / 2), (width, TREAD, top)))
    parts.append(part("Half_Landing", "stair", (0, turn + width / 2, n1 * riser / 2), (2 * width, width, n1 * riser)))
    for j in range(n2):
        top = (n1 + j + 1) * riser
        parts.append(part("Step_%02d" % (n1 + j + 1), "stair", (width / 2, turn - (j + 0.5) * TREAD, top / 2), (width, TREAD, top)))
    if landing > 0:
        parts.append(part("Landing", "floor", (width / 2, turn - n2 * TREAD - landing / 2, rise - SLAB / 2), (width, landing, SLAB)))
    return parts


def arena(size, h, doors_per_side, pillars_per_row, pillar=1.0):
    """A square room with doors and a grid of cover pillars kept 4 m clear of the walls for the door approaches."""
    parts = room(size, size, h, doors_per_side, doors_per_side, doors_per_side, doors_per_side)
    if pillars_per_row <= 0:
        return parts
    inner = size - 8.0
    for i in range(pillars_per_row):
        for j in range(pillars_per_row):
            e = 0.0 if pillars_per_row == 1 else -inner / 2 + inner * i / (pillars_per_row - 1)
            nn = 0.0 if pillars_per_row == 1 else -inner / 2 + inner * j / (pillars_per_row - 1)
            parts.append(part("Pillar_%d_%d" % (i + 1, j + 1), "pillar", (e, nn, h / 2), (pillar, pillar, h)))
    return parts


# ------------------------------------------------------------------ from the tab's settings to boxes in Unreal

def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def settings(piece, params=None):
    """The piece's settings: defaults, overridden by `params`, clamped to the ranges the tab (and Unity's window) offers."""
    if piece not in PIECES:
        raise ValueError("Unknown Room Kit piece '{}' (use one of: {}).".format(piece, ", ".join(PIECES)))
    s = dict(DEFAULTS[piece])
    for k, v in (params or {}).items():
        if k in s:
            s[k] = type(s[k])(v) if not isinstance(s[k], bool) else bool(v)
    if piece == "room":
        s["width"], s["depth"] = _clamp(s["width"], 2.5, 40), _clamp(s["depth"], 2.5, 40)
        s["height"] = _clamp(s["height"], 2.4, 12)
        for k in ("doors_n", "doors_s", "doors_e", "doors_w"):
            s[k] = int(_clamp(s[k], 0, 3))
        s["door_w"], s["door_h"] = _clamp(s["door_w"], 0.9, 4), _clamp(s["door_h"], 2.0, 4)
    elif piece == "corridor":
        s["length"], s["width"], s["height"] = _clamp(s["length"], 1, 40), _clamp(s["width"], 1, 6), _clamp(s["height"], 2.4, 6)
        s["after_turn"] = _clamp(s["after_turn"], 1, 40)
        if s["shape"] not in ("straight", "left", "right"):
            s["shape"] = "straight"
    elif piece == "stairs":
        s["storeys"], s["width"] = int(_clamp(s["storeys"], 1, 3)), _clamp(s["width"], 0.9, 4)
    else:
        s["size"], s["height"] = _clamp(s["size"], 12, 60), _clamp(s["height"], 4, 20)
        s["doors"], s["pillars"] = int(_clamp(s["doors"], 0, 3)), int(_clamp(s["pillars"], 0, 5))
    return s


def parts_for(piece, params=None):
    s = settings(piece, params)
    if piece == "room":
        return room(s["width"], s["depth"], s["height"], s["doors_n"], s["doors_s"], s["doors_e"], s["doors_w"], s["door_w"], s["door_h"])
    if piece == "corridor":
        pts = [(0.0, 0.0), (0.0, s["length"])]
        if s["shape"] != "straight":
            pts.append((-s["after_turn"] if s["shape"] == "left" else s["after_turn"], s["length"]))
        return corridor(pts, s["width"], s["height"])
    if piece == "stairs":
        rise = s["storeys"] * STOREY
        return switchback(rise, s["width"]) if s["switchback"] else stairs(rise, s["width"])
    return arena(s["size"], s["height"], s["doors"], s["pillars"])


def summary(piece, params=None):
    """One line about the piece for the tab, e.g. the stair count and footprint."""
    s = settings(piece, params)
    if piece != "stairs":
        return ""
    steps = int(math.ceil(s["storeys"] * STOREY / RISER_MAX - 1e-4))
    if s["switchback"]:
        return "{} steps; footprint {:.1f} x {:.1f} m + 1.2 m landing".format(steps, 2 * s["width"], (steps + 1) // 2 * TREAD + s["width"])
    return "{} steps, {:.1f} m run + 1.2 m landing".format(steps, steps * TREAD)


def place(cam_loc, cam_forward, snap=True, distance_cm=1000.0, max_cm=10000.0):
    """Where to build, in cm: where the camera's view meets the ground (z = 0) if that is within max_cm, otherwise
    distance_cm in front of the camera on the ground. Snapped to 1 m when asked."""
    x, y, z = cam_loc
    fx, fy, fz = cam_forward
    hit = None
    if fz < -1e-3:
        t = -z / fz
        if 0 <= t <= max_cm:
            hit = (x + fx * t, y + fy * t, 0.0)
    if hit is None:
        flat = math.hypot(fx, fy)
        ux, uy = (fx / flat, fy / flat) if flat > 1e-6 else (1.0, 0.0)
        hit = (x + ux * distance_cm, y + uy * distance_cm, 0.0)
    if snap:
        hit = tuple(round(v / CM) * CM for v in hit)
    return tuple(float(v) + 0.0 for v in hit)


def to_unreal(p, origin=(0.0, 0.0, 0.0)):
    """A kit part as an Unreal box: location in cm (north -> +X, east -> +Y, up -> +Z) and cube scale (cube is 1 m)."""
    e, n, u = p["center"]
    se, sn, su = p["size"]
    return {"label": p["name"], "kind": p["kind"],
            "location": (origin[0] + n * CM, origin[1] + e * CM, origin[2] + u * CM), "scale": (sn, se, su)}


def actions(piece, params, origin, index=1):
    """Everything to spawn for one piece at `origin` (cm), in a World Outliner folder of its own."""
    folder = "GameWright/RoomKit/{}_{}".format(piece.title(), index)
    out = []
    for p in parts_for(piece, params):
        a = to_unreal(p, origin)
        a["folder"] = folder
        out.append(a)
    return folder, out


# ------------------------------------------------------------------ editor side

def _camera():
    """(location, forward) of the active level viewport camera, in cm; the world origin looking north if unknown."""
    try:
        loc, rot = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_level_viewport_camera_info()
        f = rot.get_forward_vector()
        return (loc.x, loc.y, loc.z), (f.x, f.y, f.z)
    except Exception:
        return (0.0, 0.0, 0.0), (1.0, 0.0, 0.0)


def _next_index(piece):
    import gamewright_blockout as gb
    prefix = "GameWright/RoomKit/{}_".format(piece.title())
    used = set()
    for a in gb._existing("GameWright/RoomKit/"):
        f = str(a.get_folder_path())
        if f.startswith(prefix):
            tail = f[len(prefix):].split("/")[0]
            if tail.isdigit():
                used.add(int(tail))
    i = 1
    while i in used:
        i += 1
    return i


def build(piece, params=None, snap=True):
    """Build one piece in front of the level viewport camera. `params` is a dict or a JSON string (the C++ tab sends
    JSON). One undo removes the whole piece. Returns the number of boxes spawned."""
    import gamewright_blockout as gb
    if isinstance(params, str):
        params = json.loads(params) if params.strip() else {}
    try:
        settings(piece, params)
    except ValueError as e:
        unreal.EditorDialog.show_message("GameWright Room Kit", str(e), unreal.AppMsgType.OK)
        return 0
    loc, fwd = _camera()
    origin = place(loc, fwd, snap)
    folder, todo = actions(piece, params, origin, _next_index(piece))
    cube = unreal.load_asset(CUBE)
    mats = gb._materials()
    spawned = []
    with unreal.ScopedEditorTransaction("GameWright Room Kit " + piece):
        for act in todo:
            actor = gb._spawn_object(cube, act["location"])
            actor.set_actor_scale3d(unreal.Vector(*act["scale"]))
            mat = mats.get(act["kind"]) or mats.get("wall")
            if mat is not None:
                actor.static_mesh_component.set_material(0, mat)
            actor.set_actor_label(act["label"])
            actor.set_folder_path(folder)
            spawned.append(actor)
    sub = gb._actor_subsystem()
    try:
        if sub is not None:
            sub.set_selected_level_actors(spawned)
    except Exception:
        pass
    unreal.log("[GameWright] Room Kit: {} with {} boxes at ({:.0f}, {:.0f}, {:.0f}) cm, in {}.".format(
        piece, len(spawned), origin[0], origin[1], origin[2], folder))
    return len(spawned)

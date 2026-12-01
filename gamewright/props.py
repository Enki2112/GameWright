"""Props: size-spec files and blockout placement.

Spec files
    The GDD's '## Props' section gives each prop a real-world size, a role and the rooms it goes in. The CLI writes one
    <out>/props/<prop>.spec.json per prop (schema `gamewright.asset_spec/1`). Asset skills and tools (concept
    reference packs, image-to-3D, import QA) read and update the same file, so a size measured in Blender or the
    engine can come back to GameWright: set `"authority": "measured"` (or "user"), or `"locked": true`, and re-runs
    keep that size and say when the GDD disagrees.

Placement
    Each prop is an axis-aligned grey box (part kind "prop") in plan space, base on the floor. Wall props stand with
    their back to a wall and their width along it; floor props (cover, blockers) stand in the open with a capsule-wide
    walkway all round. Nothing goes in front of a door or around a flight of stairs, and a prop is only kept if every
    door and stair foot in the room can still reach each other on foot (capsule radius) without walling off floor.
    What does not fit is reported, never squeezed in.
"""
import json
import math
import os
from collections import deque
from typing import Dict, List, Optional, Tuple

SCHEMA = "gamewright.asset_spec/1"
AUTHORITIES = ("gdd", "user", "measured", "inferred", "unknown")
KEEP_SIZE = ("user", "measured")          # a spec file with this authority keeps its size over the GDD's
GDD_FIELDS = ("name", "role", "place", "rooms", "concept", "notes")

GRID = 0.25           # walkability grid (m)
GAP = 0.1             # between two props
APPROACH = 1.2        # kept clear in front of a door
STAIR_CLEAR = 1.0     # kept clear around a flight
POCKET = 1.0          # m2 of floor a prop may cut off (gaps behind props too narrow to matter)

Rect = Tuple[float, float, float, float]


# ---------------------------------------------------------------- spec files

def spec_from_prop(p) -> dict:
    """A spec dict from a gamespec.Prop (or anything with the same attributes)."""
    return {
        "schema": SCHEMA, "id": p.id, "name": p.name,
        "size_m": list(p.size_m), "units": "m", "tolerance_m": 0.02,
        "authority": "gdd" if p.size_m else "unknown",
        "pivot": "base_center",
        "front": "faces the room; width runs along the wall, depth front to back",
        "role": p.role, "place": p.place, "rooms": [dict(r) for r in p.rooms],
        "collision": "box", "concept": p.concept, "scale_sheet": "",
        "notes": p.notes, "locked": False,
    }


def load(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        d = json.load(f)
    if d.get("schema") != SCHEMA:
        raise ValueError("{} is not a GameWright asset spec ({})".format(path, SCHEMA))
    return d


def save(d: dict, path: str) -> str:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(d, f, indent=2, ensure_ascii=False)
        f.write("\n")
    return path


def _fmt(size) -> str:
    return " x ".join(("%.2f" % v).rstrip("0").rstrip(".") for v in size) + " m"


def sync(props, out_dir: str) -> Tuple[List[dict], List[str]]:
    """Write <out_dir>/props/<id>.spec.json for every GDD prop and return (the specs to build from, notes).
    A locked spec file is left as it is; one with authority 'measured' or 'user' keeps its size (other GDD fields
    still update). Anything else a tool added to the file (scale_sheet, tolerance, collision, ...) is kept."""
    out, notes = [], []
    folder = os.path.join(out_dir, "props")
    for p in props:
        path = os.path.join(folder, p.id + ".spec.json")
        new = spec_from_prop(p)
        old = None
        if os.path.isfile(path):
            try:
                old = load(path)
            except (OSError, ValueError) as e:
                notes.append("{}: could not read {} ({}); writing a fresh one".format(p.name, os.path.basename(path), e))
        if old is not None and old.get("locked"):
            spec = old
        elif old is not None:
            spec = dict(old)
            spec.update({k: new[k] for k in GDD_FIELDS})
            if not new["concept"]:
                spec["concept"] = old.get("concept", "")
            if old.get("authority") in KEEP_SIZE and old.get("size_m"):
                spec["size_m"], spec["authority"] = old["size_m"], old["authority"]
            else:
                spec["size_m"], spec["authority"] = new["size_m"], new["authority"]
        else:
            spec = new
        if spec.get("size_m") and p.size_m and spec["size_m"] != new["size_m"]:
            tol = float(spec.get("tolerance_m", 0.02))
            if any(abs(a - b) > tol for a, b in zip(spec["size_m"], p.size_m)):
                notes.append("{}: the GDD says {}, {} says {} ({}); building with the spec file. Update the GDD to match, "
                             "or set the spec's authority to \"gdd\" to use the GDD's size.".format(
                                 p.name, _fmt(p.size_m), os.path.basename(path), _fmt(spec["size_m"]),
                                 "locked" if spec.get("locked") else spec.get("authority")))
        save(spec, path)
        out.append(spec)
    return out, notes


def load_folder(folder: str) -> List[dict]:
    """Every *.spec.json in a folder, sorted by file name."""
    return [load(os.path.join(folder, n)) for n in sorted(os.listdir(folder)) if n.endswith(".spec.json")]


# ---------------------------------------------------------------- placement

def default_place(role: str) -> str:
    return "floor" if role in ("low_cover", "full_cover", "cover", "blocker") else "wall"


def _overlaps(a: Rect, b: Rect, pad: float = 0.0) -> bool:
    return a[0] < b[2] + pad and b[0] < a[2] + pad and a[1] < b[3] + pad and b[1] < a[3] + pad


def _grow(r: Rect, k: float) -> Rect:
    return (r[0] - k, r[1] - k, r[2] + k, r[3] + k)


class _Walk:
    """Walkable cells of one room's floor for a capsule of the given radius."""

    def __init__(self, inner: Rect, radius: float, walls: bool):
        self.x0, self.y0 = inner[0], inner[1]
        self.nx = max(1, int((inner[2] - inner[0]) / GRID))
        self.ny = max(1, int((inner[3] - inner[1]) / GRID))
        self.radius = radius
        edge = radius if walls else 0.0
        self.free = [[edge - 1e-9 <= self.x(i) - inner[0] and edge - 1e-9 <= inner[2] - self.x(i) and
                      edge - 1e-9 <= self.y(j) - inner[1] and edge - 1e-9 <= inner[3] - self.y(j)
                      for j in range(self.ny)] for i in range(self.nx)]

    def x(self, i):
        return self.x0 + (i + 0.5) * GRID

    def y(self, j):
        return self.y0 + (j + 0.5) * GRID

    def cells(self, r: Rect):
        g = _grow(r, self.radius)
        i0, i1 = max(0, int((g[0] - self.x0) / GRID)), min(self.nx - 1, int((g[2] - self.x0) / GRID))
        j0, j1 = max(0, int((g[1] - self.y0) / GRID)), min(self.ny - 1, int((g[3] - self.y0) / GRID))
        return [(i, j) for i in range(i0, i1 + 1) for j in range(j0, j1 + 1)
                if g[0] < self.x(i) < g[2] and g[1] < self.y(j) < g[3]]

    def block(self, r: Rect):
        for i, j in self.cells(r):
            self.free[i][j] = False

    def nearest(self, p, free):
        best, bd = None, 1e18
        for i in range(self.nx):
            for j in range(self.ny):
                if free[i][j]:
                    d = (self.x(i) - p[0]) ** 2 + (self.y(j) - p[1]) ** 2
                    if d < bd:
                        best, bd = (i, j), d
        return best

    def check(self, targets, extra: Optional[Rect] = None):
        """(all targets reach each other, cells cut off) with `extra` also blocked."""
        free = [col[:] for col in self.free]
        if extra is not None:
            for i, j in self.cells(extra):
                free[i][j] = False
        cells = [self.nearest(t, free) for t in targets]
        if any(c is None for c in cells):
            return False, 0
        seen = {cells[0]}
        q = deque([cells[0]])
        while q:
            i, j = q.popleft()
            for a, b in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
                if 0 <= a < self.nx and 0 <= b < self.ny and free[a][b] and (a, b) not in seen:
                    seen.add((a, b))
                    q.append((a, b))
        total = sum(1 for col in free for v in col if v)
        return all(c in seen for c in cells), total - len(seen)


INWARD = {"N": (0.0, 1.0), "S": (0.0, -1.0), "W": (1.0, 0.0), "E": (-1.0, 0.0)}
FACING = {"N": "S", "S": "N", "W": "E", "E": "W"}       # a prop on the north wall faces south, into the room


def _candidates(inner: Rect, size, mode: str, walkway: float):
    """(rect, facing) positions for a prop of size (w, d, h) in a room interior."""
    w, d = size[0], size[1]
    x0, y0, x1, y1 = inner
    out = []
    if mode in ("wall", "corner"):
        for side in ("N", "S", "W", "E"):
            fx, fy = (w, d) if side in "NS" else (d, w)
            if side in "NS":
                lo, hi = x0, x1 - fx
                y = y0 if side == "N" else y1 - fy
                steps = [lo, hi] if mode == "corner" else [lo + k * GRID for k in range(int((hi - lo) / GRID + 1e-9) + 1)]
                out += [((a, y, a + fx, y + fy), FACING[side]) for a in steps if hi >= lo - 1e-9]
            else:
                lo, hi = y0, y1 - fy
                x = x0 if side == "W" else x1 - fx
                steps = [lo, hi] if mode == "corner" else [lo + k * GRID for k in range(int((hi - lo) / GRID + 1e-9) + 1)]
                out += [((x, a, x + fx, a + fy), FACING[side]) for a in steps if hi >= lo - 1e-9]
    else:
        for fx, fy, facing in ((w, d, "S"), (d, w, "E")):
            ax0, ay0, ax1, ay1 = x0 + walkway, y0 + walkway, x1 - walkway - fx, y1 - walkway - fy
            if ax1 < ax0 - 1e-9 or ay1 < ay0 - 1e-9:
                continue
            nxs, nys = int((ax1 - ax0) / (2 * GRID) + 1e-9) + 1, int((ay1 - ay0) / (2 * GRID) + 1e-9) + 1
            out += [((ax0 + i * 2 * GRID, ay0 + j * 2 * GRID, ax0 + i * 2 * GRID + fx, ay0 + j * 2 * GRID + fy), facing)
                    for i in range(nxs) for j in range(nys)]
    return out


def place(plan, props: List[dict], doors: List[dict], footprints: Dict[str, List[Rect]], links: List[dict],
          radius: float, wall: float, floor_height: float, part) -> Tuple[List[dict], List[str], Dict[str, List[Rect]], List[dict]]:
    """Proxy boxes for every sized prop in every room it lists. Returns (parts, warnings, prop footprints per room,
    per-prop summary {id, name, role, size_m, wanted, placed})."""
    parts, warnings, rects_by_room = [], [], {}
    summary = {p["id"]: {"id": p["id"], "name": p["name"], "role": p.get("role", "prop"), "size_m": list(p.get("size_m") or []),
                         "wanted": 0, "placed": 0} for p in props}
    for r in plan.rooms:
        wanted = [(p, ref.get("count", 1)) for p in props for ref in p.get("rooms", [])
                  if ref.get("room") == r.id and p.get("size_m")]
        if not wanted:
            continue
        outdoor = r.kind == "outdoor"
        k = 0.0 if outdoor else wall / 2
        inner = (r.x + k, r.y + k, r.x + r.w - k, r.y + r.d - k)
        z0 = r.floor * floor_height
        keep: List[Rect] = []
        targets = []
        for dr in doors:
            if dr["room"] != r.id:
                continue
            (x, y, _z), (sx, sy, _sz) = dr["center"], dr["size"]
            nx, ny = INWARD[dr["side"]]
            half = (sx if dr["side"] in "NS" else sy) / 2 + 0.3
            ex, ey = x + nx * APPROACH, y + ny * APPROACH
            if dr["side"] in "NS":
                keep.append((x - half, min(y, ey), x + half, max(y, ey)))
            else:
                keep.append((min(x, ex), y - half, max(x, ex), y + half))
            targets.append((x + nx * 0.6, y + ny * 0.6))
        for l in links:
            if l.get("kind") == "stairs" and l.get("room") == r.id:
                targets.append((l["start"][0], l["start"][1]))
        walk = _Walk(inner, radius, not outdoor)
        for f in footprints.get(r.id, []):
            keep.append(_grow(f, STAIR_CLEAR))
            walk.block(f)
        if not targets:
            targets = [(r.cx, r.cy)]
        _ok, base_cut = walk.check(targets)
        allowed_cut = base_cut + int(POCKET / (GRID * GRID))
        placed: List[Tuple[Rect, float, float]] = []
        anchors = [t for t in targets]
        queue = sorted(((p, n) for p, n in wanted), key=lambda pn: -(pn[0]["size_m"][0] * pn[0]["size_m"][1]))
        counters: Dict[str, int] = {}
        for p, n in queue:
            w, d, h = (float(v) for v in p["size_m"])
            summary[p["id"]]["wanted"] += n
            if h > r.height + 1e-6:
                warnings.append("{}: {} ({} m tall) does not fit under the {:.1f} m ceiling; not placed".format(r.name, p["name"], h, r.height))
                continue
            mode = p.get("place") or default_place(p.get("role", "prop"))
            walkway = 2 * radius + 0.1
            got = 0
            for _ in range(n):
                cands = []
                for rect, facing in _candidates(inner, (w, d, h), mode, walkway):
                    if any(_overlaps(rect, q) for q in keep) or any(_overlaps(rect, q[0], GAP) for q in placed):
                        continue
                    cx, cy = (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2
                    score = min(math.hypot(cx - a[0], cy - a[1]) for a in anchors)
                    cands.append((-round(score, 6), round(cx, 6), round(cy, 6), rect, facing))
                cands.sort(key=lambda c: c[:3])
                chosen = None
                for c in cands:
                    ok, cut = walk.check(targets, c[3])
                    if ok and cut <= allowed_cut:
                        chosen = c
                        break
                if chosen is None:
                    break
                rect, facing = chosen[3], chosen[4]
                walk.block(rect)
                cx, cy = (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2
                placed.append((rect, cx, cy))
                anchors.append((cx, cy))
                rects_by_room.setdefault(r.id, []).append(rect)
                counters[p["id"]] = counters.get(p["id"], 0) + 1
                parts.append(part(r.id, "Prop_%s_%02d" % (p["id"], counters[p["id"]]), "prop", cx, cy, z0 + h / 2,
                                  rect[2] - rect[0], rect[3] - rect[1], h, prop=p["id"], role=p.get("role", "prop"), facing=facing))
                got += 1
            summary[p["id"]]["placed"] += got
            if got < n:
                warnings.append("{}: placed {} of {} {}; no more room that keeps the doors, stairs and walkways clear".format(
                    r.name, got, n, p["name"]))
    return parts, warnings, rects_by_room, [s for s in summary.values() if s["wanted"]]

"""Stage 5, Dress: swap blockout boxes for tagged production assets.

Catalog
    A role-tagged list of assets, from a `dress_catalog.json` or from TrimForge Bridge manifests (`<Asset>.trimforge.json`
    with a "role"). Roles:
        wall, floor, lintel, stair          modular kit pieces, tiled along the blockout box to the asset's module size
        prop:<prop id>                      the production model for a GDD prop (or an asset whose id is the prop id)
        clutter                             small dressing scattered along room walls
    Optional per asset: size [w, d, h] m (module or footprint; w along the asset's local X), weight, kinds (room kinds
    it suits), rooms (room ids), unity (asset path or prefab name), unreal (asset path or name).
    Nothing is guessed: an asset without a role is listed as untagged and not used.

Output  <level>.dress.json
    instances   one per placed asset: the blockout part it replaces (group/part), centre and world size in plan space,
                yaw, and the asset's local size [along, across, up]. Engines fit each asset's bounds to that box, so pivots
                do not matter.
    hidden      blockout parts that were replaced (engines hide their boxes; collision and NavMesh stay)
    kept        parts with no tagged asset; they keep their blockout box and are listed in the report
    Convention: at yaw 0 an asset's width runs along plan x and its front faces plan -y (north, up the page), which is
    Unity +Z. Yaw turns clockwise seen from above. An asset authored another way sets "yaw_offset" (degrees) in the catalog.
"""
import glob
import hashlib
import json
import os
from typing import Dict, List, Optional, Tuple

from . import props as P

SCHEMA = "gamewright.dress/1"
CATALOG_SCHEMA = "gamewright.dress_catalog/1"
KIT_ROLES = ("wall", "floor", "lintel", "stair")
FALLBACK = {"lintel": "wall"}          # a lintel may use the wall piece when the kit has none
YAW = {"N": 0, "E": 90, "S": 180, "W": 270}    # facing -> yaw (clockwise seen from above)
CLUTTER_PER_M2 = 0.04                  # one piece per 25 m2 of floor, unless the catalog says otherwise
CLUTTER_MAX = 8
STRETCH_WARN = 0.25                    # tiles stretched or squashed more than this get a note


# ---------------------------------------------------------------- catalog

def _asset(raw: dict, source: str) -> dict:
    a = {"id": str(raw.get("id") or raw.get("asset") or raw.get("name")), "role": str(raw.get("role", "")).strip(),
         "size": [float(v) for v in raw["size"]] if raw.get("size") else None,
         "weight": float(raw.get("weight", 1.0)), "kinds": list(raw.get("kinds", [])), "rooms": list(raw.get("rooms", [])),
         "yaw_offset": float(raw.get("yaw_offset", 0.0)), "unity": raw.get("unity", ""), "unreal": raw.get("unreal", ""), "tags": list(raw.get("tags", [])), "source": source}
    if not a["unity"] and not a["unreal"]:
        a["unity"] = a["unreal"] = a["id"]          # engines look it up by name
    return a


def _manifest(path: str) -> Tuple[Optional[dict], Optional[str]]:
    """A TrimForge Bridge manifest -> catalog asset, or (None, name) when it carries no role."""
    with open(path, "r", encoding="utf-8") as f:
        m = json.load(f)
    gw = m.get("gamewright") or {}
    role = gw.get("role") or m.get("role")
    name = m.get("asset") or os.path.basename(path).replace(".trimforge.json", "")
    if not role:
        return None, name
    dims = m.get("dims_cm")
    raw = dict(gw, id=name, role=role)
    if dims and not raw.get("size"):
        raw["size"] = [round(float(v) / 100.0, 4) for v in dims]
    return _asset(raw, path), None


def load_catalog(path: str) -> dict:
    """{"assets": [...], "untagged": [...], "sources": [...], "clutter": {...}} from a catalog file or a folder (its
    dress_catalog.json plus every *.trimforge.json below it)."""
    out = {"assets": [], "untagged": [], "sources": [], "clutter": {"per_m2": CLUTTER_PER_M2, "max_per_room": CLUTTER_MAX}}
    files = []
    if os.path.isdir(path):
        main = os.path.join(path, "dress_catalog.json")
        if os.path.isfile(main):
            files.append(main)
        manifests = sorted(glob.glob(os.path.join(path, "**", "*.trimforge.json"), recursive=True))
    else:
        files.append(path)
        manifests = []
    for f in files:
        with open(f, "r", encoding="utf-8") as fh:
            d = json.load(fh)
        out["assets"] += [_asset(a, f) for a in d.get("assets", [])]
        out["clutter"].update(d.get("clutter", {}))
        out["sources"].append(f)
    for m in manifests:
        a, untagged = _manifest(m)
        if a:
            out["assets"].append(a)
        else:
            out["untagged"].append(untagged)
        out["sources"].append(m)
    for a in out["assets"]:
        if not a["role"]:
            out["untagged"].append(a["id"])
    out["assets"] = [a for a in out["assets"] if a["role"]]
    return out


# ---------------------------------------------------------------- choosing

def _pick(cands: List[dict], key: str) -> dict:
    """Deterministic weighted pick, so re-runs dress the same way."""
    total = sum(max(a["weight"], 0.0) for a in cands) or float(len(cands))
    h = int(hashlib.md5(key.encode("utf-8")).hexdigest()[:8], 16) / float(0xFFFFFFFF) * total
    for a in cands:
        h -= max(a["weight"], 0.0) or 1.0
        if h <= 0:
            return a
    return cands[-1]


def _candidates(catalog: dict, role: str, room_id: str, kind: str) -> List[dict]:
    def fits(a):
        return (not a["rooms"] or room_id in a["rooms"]) and (not a["kinds"] or kind in a["kinds"])
    return [a for a in catalog["assets"] if a["role"] == role and fits(a)]


def _choose(catalog: dict, role: str, room_id: str, kind: str, key: str) -> Tuple[Optional[dict], str]:
    for r in (role, FALLBACK.get(role)):
        if r:
            c = _candidates(catalog, r, room_id, kind)
            if c:
                return _pick(c, key), r
    return None, role


# ---------------------------------------------------------------- tiling

def _instance(part, asset, center, size, local, yaw, n, role):
    return {"id": "%s/%s/%d" % (part["group"], part["name"], n), "group": part["group"], "part": part["name"], "role": role,
            "asset": {"id": asset["id"], "unity": asset["unity"], "unreal": asset["unreal"], "yaw_offset": asset.get("yaw_offset", 0.0)},
            "center": [round(v, 4) for v in center], "size": [round(v, 4) for v in size],
            "local_size": [round(v, 4) for v in local], "yaw": yaw}


def _count(length: float, module: Optional[float]) -> int:
    return 1 if not module or module <= 0 else max(1, int(round(length / module)))


def tile_wall(part, asset, role) -> Tuple[List[dict], float]:
    """Wall/lintel box -> n pieces along its long side. Returns (instances, stretch factor of one piece)."""
    (cx, cy, cz), (sx, sy, sz) = part["center"], part["size"]
    along_x = sx >= sy
    length, thick = (sx, sy) if along_x else (sy, sx)
    module = asset["size"][0] if asset["size"] else None
    n = _count(length, module)
    piece = length / n
    out = []
    for i in range(n):
        off = -length / 2 + piece * (i + 0.5)
        c = (cx + off, cy, cz) if along_x else (cx, cy + off, cz)
        size = (piece, thick, sz) if along_x else (thick, piece, sz)
        out.append(_instance(part, asset, c, size, (piece, thick, sz), 0 if along_x else 90, i + 1, role))
    return out, (piece / module if module else 1.0)


def tile_floor(part, asset, role) -> Tuple[List[dict], float]:
    (cx, cy, cz), (sx, sy, sz) = part["center"], part["size"]
    mw, md = (asset["size"][0], asset["size"][1]) if asset["size"] else (None, None)
    nx, ny = _count(sx, mw), _count(sy, md)
    px, py = sx / nx, sy / ny
    out = []
    for i in range(nx):
        for j in range(ny):
            c = (cx - sx / 2 + px * (i + 0.5), cy - sy / 2 + py * (j + 0.5), cz)
            out.append(_instance(part, asset, c, (px, py, sz), (px, py, sz), 0, i * ny + j + 1, role))
    stretch = max(px / mw, py / md) if mw and md else 1.0
    return out, stretch


def fit_box(part, asset, role, yaw=0) -> dict:
    (sx, sy, sz) = part["size"]
    local = (sy, sx, sz) if yaw in (90, 270) else (sx, sy, sz)
    return _instance(part, asset, part["center"], (sx, sy, sz), local, yaw, 1, role)


# ---------------------------------------------------------------- clutter

def _rect(p) -> P.Rect:
    (x, y, _), (sx, sy, _) = p["center"], p["size"]
    return (x - sx / 2, y - sy / 2, x + sx / 2, y + sy / 2)


def scatter(plan, data: dict, catalog: dict, floor_height: float, wall: float) -> Tuple[List[dict], List[str]]:
    """Clutter along room walls with the same rules as props: clear of doors, stairs and walkways, never cutting a
    room in two. Counts come from floor area (catalog "clutter": per_m2, max_per_room)."""
    pieces = [a for a in catalog["assets"] if a["role"] == "clutter" and a["size"]]
    if not pieces:
        return [], []
    per_m2 = float(catalog["clutter"].get("per_m2", CLUTTER_PER_M2))
    cap = int(catalog["clutter"].get("max_per_room", CLUTTER_MAX))
    blocked: Dict[str, List[P.Rect]] = {}
    for p in data.get("parts", []):
        if p["kind"] in ("stair", "prop"):
            blocked.setdefault(p["group"], []).append(_rect(p))
    wanted = []
    for r in plan.rooms:
        n = min(cap, int(r.w * r.d * per_m2))
        if n <= 0:
            continue
        cands = [a for a in pieces if (not a["rooms"] or r.id in a["rooms"]) and (not a["kinds"] or r.kind in a["kinds"])]
        for k in range(n):
            a = _pick(cands, "%s/clutter/%d" % (r.id, k)) if cands else None
            if a:
                wanted.append((r.id, a))
    specs: Dict[str, dict] = {}
    for room, a in wanted:
        s = specs.setdefault(a["id"], {"id": a["id"], "name": a["id"], "role": "clutter", "size_m": a["size"], "place": "wall",
                                       "rooms": []})
        ref = next((x for x in s["rooms"] if x["room"] == room), None)
        if ref:
            ref["count"] += 1
        else:
            s["rooms"].append({"room": room, "count": 1})
    agent = (data.get("nav") or {}).get("agent") or {"radius": 0.42}

    def part(group, name, kind, x, y, z, w, d, h, **extra):
        return dict({"group": group, "name": name, "kind": kind, "center": [x, y, z], "size": [w, d, h]}, **extra)

    parts, warnings, _rects, _summary = P.place(plan, list(specs.values()), data.get("doors", []), blocked,
                                                (data.get("nav") or {}).get("links", []), agent["radius"], wall,
                                                floor_height, part)
    by_id = {a["id"]: a for a in pieces}
    out = []
    for p in parts:
        a = by_id[p["prop"]]
        yaw = YAW.get(p.get("facing", "S"), 0)
        p = dict(p, name=p["name"].replace("Prop_", "Clutter_", 1))
        out.append(fit_box(p, a, "clutter", yaw))
    return out, ["Clutter: " + w for w in warnings]


# ---------------------------------------------------------------- build

def build(plan, data: dict, catalog: dict, wall: float = 0.2) -> dict:
    """The dress file for one level from its plan, blockout data and a catalog."""
    kinds = {r.id: r.kind for r in plan.rooms}
    instances, hidden, kept, notes = [], [], [], []
    stats: Dict[str, Dict[str, int]] = {}
    room_choice: Dict[Tuple[str, str], Tuple[Optional[dict], str]] = {}
    bent: Dict[str, List[float]] = {}

    def tally(role, key):
        stats.setdefault(role, {"dressed": 0, "kept": 0})[key] += 1

    for p in data.get("parts", []):
        kind, group = p["kind"], p["group"]
        if min(p["size"]) <= 0:
            continue
        room_kind = kinds.get(group, "corridor")
        if kind in KIT_ROLES:
            if (group, kind) not in room_choice:          # one piece per role per room keeps a room consistent
                room_choice[(group, kind)] = _choose(catalog, kind, group, room_kind, group + "/" + kind)
            asset, used = room_choice[(group, kind)]
            if asset is None:
                kept.append({"group": group, "part": p["name"], "role": kind, "why": "no '%s' asset in the catalog" % kind})
                tally(kind, "kept")
                continue
            if kind == "floor":
                got, stretch = tile_floor(p, asset, kind)
            elif kind == "stair":
                got, stretch = [fit_box(p, asset, kind)], 1.0
            else:
                got, stretch = tile_wall(p, asset, kind)
            if abs(stretch - 1.0) > STRETCH_WARN:
                bent.setdefault(asset["id"], []).append(stretch)
            instances += got
            hidden.append({"group": group, "part": p["name"]})
            tally(kind, "dressed")
        elif kind == "prop":
            role = "prop:" + p.get("prop", "")
            asset, _ = _choose(catalog, role, group, room_kind, group + "/" + p["name"])
            if asset is None:
                asset = next((a for a in catalog["assets"] if a["id"] == p.get("prop") and a["role"].startswith("prop")), None)
            if asset is None:
                kept.append({"group": group, "part": p["name"], "role": role, "why": "no '%s' asset in the catalog" % role})
                tally("prop", "kept")
                continue
            instances.append(fit_box(p, asset, role, YAW.get(p.get("facing", "S"), 0)))
            hidden.append({"group": group, "part": p["name"]})
            tally("prop", "dressed")
    for aid, xs in sorted(bent.items()):
        notes.append("%s: %d part(s) fitted at %.0f%% to %.0f%% of the module; a %s piece would fit better" % (
            aid, len(xs), min(xs) * 100, max(xs) * 100, "shorter" if min(xs) < 1 else "longer"))
    clutter, warnings = scatter(plan, data, catalog, float(data.get("floor_height", 3.6)), wall)
    instances += clutter
    if clutter:
        stats["clutter"] = {"dressed": len(clutter), "kept": 0}
    return {
        "schema": SCHEMA, "level": data.get("level", plan.level), "signature": data.get("signature", ""),
        "names": {r.id: r.name for r in plan.rooms},
        "catalog": catalog["sources"], "instances": instances, "hidden": hidden, "kept": kept,
        "report": {"roles": stats, "untagged": sorted(set(catalog["untagged"])), "notes": notes, "warnings": warnings},
    }


def report_md(d: dict) -> str:
    lines = ["# Dress report: " + d["level"], "", "| Role | Dressed | Kept as blockout |", "|---|---|---|"]
    for role, s in sorted(d["report"]["roles"].items()):
        lines.append("| %s | %d | %d |" % (role, s["dressed"], s["kept"]))
    if d["kept"]:
        lines += ["", "## Kept as blockout (no tagged asset)"]
        missing: Dict[str, int] = {}
        for k in d["kept"]:
            missing[k["role"]] = missing.get(k["role"], 0) + 1
        lines += ["- `%s`: %d part(s). Tag an asset with this role to dress them." % (r, n) for r, n in sorted(missing.items())]
    if d["report"]["untagged"]:
        lines += ["", "## Untagged assets (not used)", "Give these a `role` in the catalog or their TrimForge manifest:"]
        lines += ["- " + u for u in d["report"]["untagged"]]
    for title, key in (("Notes", "notes"), ("Warnings", "warnings")):
        if d["report"][key]:
            lines += ["", "## " + title] + ["- " + w for w in d["report"][key]]
    return "\n".join(lines) + "\n"


def write(plan, blockout_path: str, catalog_path: str, wall: float = 0.2) -> Tuple[str, dict]:
    """Reads <level>.blockout.json, writes <level>.dress.json and <level>.dress.md beside it."""
    with open(blockout_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    d = build(plan, data, load_catalog(catalog_path), wall)
    base = blockout_path[: -len(".blockout.json")]
    with open(base + ".dress.json", "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    with open(base + ".dress.md", "w", encoding="utf-8") as f:
        f.write(report_md(d))
    return base + ".dress.json", d

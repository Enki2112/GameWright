"""Blockout geometry: doors where corridors meet rooms, walls split around them, corridors walkable."""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from gamewright import blockout, gdd_reader, layout2d  # noqa: E402
from gamewright.__main__ import main  # noqa: E402

TEMPLATE = open(os.path.join(ROOT, "docs", "GDD_TEMPLATE.md"), encoding="utf-8").read()


def _plan(md=TEMPLATE):
    g = gdd_reader.read(md)
    return layout2d.plan_level(g, g.levels[0])


def _box(p):
    (cx, cy, cz), (sx, sy, sz) = p["center"], p["size"]
    return (cx - sx / 2, cx + sx / 2, cy - sy / 2, cy + sy / 2, cz - sz / 2, cz + sz / 2)


def _inside(pt, b, tol=1e-6):
    x, y, z = pt
    return b[0] + tol < x < b[1] - tol and b[2] + tol < y < b[3] - tol and b[4] + tol < z < b[5] - tol


def test_every_corridor_end_gets_a_door_and_no_wall_blocks_it():
    plan = _plan()
    data = blockout.build(plan)
    walls = [_box(p) for p in data["parts"] if p["kind"] in ("wall", "lintel")]
    assert len(data["doors"]) == 2 * len(plan.corridors)  # no outdoor room sits on a corridor in the template
    for d in data["doors"]:
        assert abs(d["size"][0] - 1.2) < 1e-6 or abs(d["size"][1] - 1.2) < 1e-6
        cx, cy, cz = d["center"]
        # a point in the middle of the opening, at chest height, is not inside any wall or lintel
        assert not any(_inside((cx, cy, cz - d["size"][2] / 2 + 1.2), b) for b in walls), d["name"]


def test_room_walls_cover_the_side_except_the_openings():
    plan = _plan()
    data = blockout.build(plan)
    lobby = plan.room("lobby")
    for side in "NSEW":
        segs = [p for p in data["parts"] if p["group"] == "lobby" and p["kind"] == "wall" and p["name"].startswith("Wall_" + side)]
        gaps = [d for d in data["doors"] if d["room"] == "lobby" and d["side"] == side]
        axis = 0 if side in "NS" else 1
        covered = sum(p["size"][axis] for p in segs) + sum(d["size"][axis] for d in gaps)
        full = (lobby.w + blockout.WALL) if side in "NS" else (lobby.d - blockout.WALL)
        assert abs(covered - full) < 1e-6, side


def test_lintels_fill_above_doors():
    data = blockout.build(_plan())
    lintels = [p for p in data["parts"] if p["kind"] == "lintel"]
    assert lintels and all(abs(p["center"][2] - p["size"][2] / 2 - blockout.DOOR_H) < 1e-6 for p in lintels)


@pytest.mark.parametrize("pts", [
    [(0, 0), (10, 0), (10, 8)],     # right-angle turn one way
    [(0, 0), (10, 0), (10, -8)],    # and the other way
    [(0, 0), (0, 10), (-6, 10)],
    [(5, 5), (5, -5), (12, -5)],
])
def test_corridor_corner_is_closed_on_the_outside_and_open_inside(pts):
    w = 2.4
    bent = layout2d.Corridor("a", "b", pts, w)
    parts = blockout._corridor_parts(bent, 3.0)
    walls = [_box(p) for p in parts if p["kind"] == "wall"]
    floors = [_box(p) for p in parts if p["kind"] == "floor"]
    (x, y) = pts[1]
    # the corner point itself is walkable: on a floor slab and not inside a wall
    assert any(b[0] <= x <= b[1] and b[2] <= y <= b[3] for b in floors)
    assert not any(_inside((x, y, 1.0), b) for b in walls)
    # walking the centreline, and a body width either side of it, never hits a wall
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        ux, uy = (bx - ax), (by - ay)
        n = (ux * ux + uy * uy) ** 0.5
        nx, ny = -uy / n, ux / n
        for k in range(0, 21):
            t = k / 20
            for off in (-0.42, 0.0, 0.42):  # half the 0.84 m capsule
                q = (ax + ux * t + nx * off, ay + uy * t + ny * off, 1.0)
                assert not any(_inside(q, b) for b in walls), (q, pts)
    # the outer corner is closed: a point just outside the corridor at the outer corner is inside a wall
    (ax, ay), (bx, by) = pts[0], pts[2]
    d1 = ((x - ax) / abs(x - ax or 1), (y - ay) / abs(y - ay or 1))
    d2 = ((bx - x) / abs(bx - x or 1), (by - y) / abs(by - y or 1))
    outer = (x + d1[0] * (w / 2 + 0.1) - d2[0] * (w / 2 + 0.1), y + d1[1] * (w / 2 + 0.1) - d2[1] * (w / 2 + 0.1), 1.0)
    assert any(_inside(outer, b) for b in walls), outer


def test_outdoor_rooms_have_no_walls_and_floor_is_on_its_storey():
    data = blockout.build(_plan())
    roof = [p for p in data["parts"] if p["group"] == "roof_access"]
    assert roof and {p["kind"] for p in roof} == {"floor"}
    assert all(abs(p["center"][2] - (blockout.FLOOR_HEIGHT - blockout.SLAB / 2)) < 1e-6 for p in roof)
    assert data["stairs"] == [["roof_access", "stairwell"]]
    assert data["player_start"] is not None


def test_signature_tracks_geometry_and_widths():
    plan = _plan()
    s = blockout.signature(plan)
    assert s == blockout.signature(_plan())
    plan.rooms[0].x += 0.5
    assert blockout.signature(plan) != s
    plan.rooms[0].x -= 0.5
    plan.metrics["door_w"] = 1.0
    assert blockout.signature(plan) != s
    assert "-0.000" not in s


def test_cli_writes_blockout_json(tmp_path):
    gdd = tmp_path / "gdd.md"
    gdd.write_text(TEMPLATE, encoding="utf-8")
    out = tmp_path / "out"
    assert main([str(gdd), "--out", str(out)]) == 0
    d = json.loads((out / "research_station.blockout.json").read_text(encoding="utf-8"))
    plan = layout2d.Plan.load(str(out / "research_station.plan.json"))
    assert d["signature"] == blockout.signature(plan) and d["parts"] and d["doors"]


# ---------------------------------------------------------------- stairs

def _stair_data(md=TEMPLATE):
    plan = _plan(md)
    return plan, blockout.build(plan)


def test_upper_floor_sits_over_its_stair_room():
    plan = _plan()
    sw, roof = plan.room("stairwell"), plan.room("roof_access")
    assert abs(sw.cx - roof.cx) < 1e-9 and abs(sw.cy - roof.cy) < 1e-9


def test_stair_flight_climbs_one_storey_inside_the_stairwell():
    plan, data = _stair_data()
    sw = plan.room("stairwell")
    steps = [p for p in data["parts"] if p["kind"] == "stair"]
    assert len(steps) == 20 and data["warnings"] == []
    tops = sorted(p["center"][2] + p["size"][2] / 2 for p in steps)
    assert abs(tops[-1] - blockout.FLOOR_HEIGHT) < 1e-6
    assert all(t2 - t1 <= blockout.RISER_MAX + 1e-9 for t1, t2 in zip([0.0] + tops, tops))
    for p in steps:
        b = _box(p)
        assert sw.x + blockout.WALL / 2 - 1e-6 <= b[0] and b[1] <= sw.x + sw.w - blockout.WALL / 2 + 1e-6
        assert sw.y + blockout.WALL / 2 - 1e-6 <= b[2] and b[3] <= sw.y + sw.d - blockout.WALL / 2 + 1e-6


def test_upper_floor_has_a_hole_over_the_flight_and_headroom_on_the_way_up():
    plan, data = _stair_data()
    steps = sorted((p for p in data["parts"] if p["kind"] == "stair"), key=lambda p: p["center"][2])
    solids = [_box(p) for p in data["parts"] if p["kind"] in ("floor", "wall", "lintel")]
    for p in steps:
        x, y = p["center"][0], p["center"][1]
        top = p["center"][2] + p["size"][2] / 2
        for h in (0.3, 1.0, 1.9):  # feet to head of the 1.92 m capsule standing on this step
            assert not any(_inside((x, y, top + h), b) for b in solids), (p["name"], h)
    roof_floor = [_box(p) for p in data["parts"] if p["group"] == "roof_access" and p["kind"] == "floor"]
    assert len(roof_floor) > 1   # split around the opening


def test_stairwell_walls_stop_at_the_upper_floor_and_its_door_is_clear():
    plan, data = _stair_data()
    walls = [p for p in data["parts"] if p["group"] == "stairwell" and p["kind"] in ("wall", "lintel")]
    assert walls and max(p["center"][2] + p["size"][2] / 2 for p in walls) <= blockout.FLOOR_HEIGHT + 1e-6
    steps = [_box(p) for p in data["parts"] if p["kind"] == "stair"]
    sw = plan.room("stairwell")
    for d in (d for d in data["doors"] if d["room"] == "stairwell"):
        x, y = d["center"][0], d["center"][1]
        ix = x + (0.5 if abs(x - sw.x) < 1e-6 else -0.5 if abs(x - sw.x - sw.w) < 1e-6 else 0)
        iy = y + (0.5 if abs(y - sw.y) < 1e-6 else -0.5 if abs(y - sw.y - sw.d) < 1e-6 else 0)
        assert not any(_inside((ix, iy, 0.5), b) for b in steps), d["name"]


def test_a_stairwell_too_short_for_the_flight_is_reported():
    plan, data = _stair_data(TEMPLATE.replace("Stairwell (4 x 6 m", "Stairwell (4 x 4 m"))
    w = [w for w in data["warnings"] if "too small" in w]
    assert w and "3.5 x 4.2 m" in w[0] and "5.8 m long" in w[0]       # what a switchback would need


def test_nav_data_for_engines():
    plan = _plan()
    nav = blockout.build(plan)["nav"]
    assert nav["agent"] == {"radius": 0.42, "height": 1.92, "max_step": 0.45, "max_slope": blockout.MAX_SLOPE}
    assert nav["start"] == "airlock" and [r["id"] for r in nav["rooms"]] == [r.id for r in plan.rooms]
    roof = next(r for r in nav["rooms"] if r["id"] == "roof_access")
    assert roof["point"][2] == blockout.FLOOR_HEIGHT
    lo, hi = nav["bounds"]
    for p in blockout.build(plan)["parts"]:
        for i in range(3):
            assert lo[i] <= p["center"][i] - p["size"][i] / 2 and p["center"][i] + p["size"][i] / 2 <= hi[i]


def test_room_check_points_are_not_inside_anything_solid():
    plan = _plan()
    data = blockout.build(plan)
    solids = [_box(p) for p in data["parts"] if p["kind"] in ("wall", "lintel", "stair")]
    for r in data["nav"]["rooms"]:
        x, y, z = r["point"]
        assert not any(_inside((x, y, z + 0.5), b) for b in solids), r["name"]


# ---------------------------------------------------------------- switchback stairs with a half landing

SHORT = TEMPLATE.replace("Stairwell (4 x 6 m", "Stairwell (4 x 5 m")


def _flight(data):
    steps = [p for p in data["parts"] if p["kind"] == "stair" and not p["name"].endswith("Landing")]
    steps.sort(key=lambda p: int(p["name"].rsplit("_", 1)[1]))
    landing = [p for p in data["parts"] if p["name"].endswith("_Landing")]
    return steps, landing


def test_short_stairwell_gets_a_switchback_with_a_half_landing():
    plan, data = _stair_data(SHORT)
    assert data["warnings"] == []
    steps, landing = _flight(data)
    assert len(steps) == 20 and len(landing) == 1
    tops = [p["center"][2] + p["size"][2] / 2 for p in steps]
    assert all(abs(b - a - 0.18) < 1e-9 for a, b in zip([0.0] + tops, tops))          # every step one riser up
    assert abs(landing[0]["center"][2] + landing[0]["size"][2] / 2 - tops[9]) < 1e-9     # landing level with step 10
    sw = plan.room("stairwell")
    for p in steps + landing:
        b = _box(p)
        assert sw.x + 0.1 - 1e-6 <= b[0] and b[1] <= sw.x + sw.w - 0.1 + 1e-6
        assert sw.y + 0.1 - 1e-6 <= b[2] and b[3] <= sw.y + sw.d - 0.1 + 1e-6


def test_switchback_climb_has_headroom_and_lands_on_the_upper_floor():
    plan, data = _stair_data(SHORT)
    steps, landing = _flight(data)
    solids = [_box(p) for p in data["parts"] if p["kind"] in ("floor", "wall", "lintel")]
    for p in steps + landing:
        x, y = p["center"][0], p["center"][1]
        top = p["center"][2] + p["size"][2] / 2
        for h in (0.3, 1.0, 1.9):
            assert not any(_inside((x, y, top + h), b) for b in solids), (p["name"], h)
    # one tread past the last step, in the direction flight B climbs, there is upper floor to step onto
    last, prev = steps[-1], steps[-2]
    dx, dy = last["center"][0] - prev["center"][0], last["center"][1] - prev["center"][1]
    x, y = last["center"][0] + dx, last["center"][1] + dy
    upper = [_box(p) for p in data["parts"] if p["group"] == "roof_access" and p["kind"] == "floor"]
    assert any(b[0] <= x <= b[1] and b[2] <= y <= b[3] for b in upper)


def test_switchback_leaves_the_door_and_a_walkway_clear():
    plan, data = _stair_data(SHORT)
    sw = plan.room("stairwell")
    stair = [_box(p) for p in data["parts"] if p["kind"] == "stair"]
    for d in (d for d in data["doors"] if d["room"] == "stairwell"):
        x, y = d["center"][0], d["center"][1]
        ix = x + (0.5 if abs(x - sw.x) < 1e-6 else -0.5 if abs(x - sw.x - sw.w) < 1e-6 else 0)
        iy = y + (0.5 if abs(y - sw.y) < 1e-6 else -0.5 if abs(y - sw.y - sw.d) < 1e-6 else 0)
        assert not any(_inside((ix, iy, 0.5), b) for b in stair), d["name"]
    point = next(r for r in data["nav"]["rooms"] if r["id"] == "stairwell")["point"]
    assert not any(_inside((point[0], point[1], 0.5), b) for b in stair)      # NavMesh check point is on clear floor


# ---------------------------------------------------------------- NavMesh links

def _on_floor(pt, parts):
    x, y, z = pt
    return any(p["kind"] in ("floor",) and abs(p["center"][2] + p["size"][2] / 2 - z) < 1e-6 and
               abs(x - p["center"][0]) <= p["size"][0] / 2 and abs(y - p["center"][1]) <= p["size"][1] / 2 for p in parts)


def test_every_door_gets_a_link_through_its_opening():
    plan, data = _stair_data()
    links = [l for l in data["nav"]["links"] if l["kind"] == "door"]
    assert len(links) == len(data["doors"])
    solids = [_box(p) for p in data["parts"] if p["kind"] in ("wall", "lintel", "stair")]
    for l, d in zip(links, data["doors"]):
        assert l["room"] == d["room"] and l["to"] == d["to"] and abs(l["width"] - 1.2) < 1e-6
        axis = 1 if d["side"] in "NS" else 0
        wall = d["center"][axis]
        assert (l["start"][axis] - wall) * (l["end"][axis] - wall) < 0          # opposite sides of the wall
        for pt in (l["start"], l["end"]):
            assert _on_floor(pt, data["parts"]), (l["name"], pt)
            assert not any(_inside((pt[0], pt[1], pt[2] + 0.5), b) for b in solids), (l["name"], pt)


@pytest.mark.parametrize("md", [TEMPLATE, SHORT], ids=["straight", "switchback"])
def test_stair_link_runs_from_the_lower_floor_to_solid_upper_floor(md):
    plan, data = _stair_data(md)
    links = [l for l in data["nav"]["links"] if l["kind"] == "stairs"]
    assert len(links) == 1
    l = links[0]
    assert (l["room"], l["to"]) == ("stairwell", "roof_access")
    assert l["start"][2] == 0 and abs(l["end"][2] - blockout.FLOOR_HEIGHT) < 1e-6
    assert _on_floor(l["start"], data["parts"]) and _on_floor(l["end"], data["parts"])
    roof = plan.room("roof_access")
    assert roof.x <= l["end"][0] <= roof.x + roof.w and roof.y <= l["end"][1] <= roof.y + roof.d
    solids = [_box(p) for p in data["parts"] if p["kind"] in ("wall", "lintel", "stair", "floor")]
    for pt in (l["start"], l["end"]):
        assert not any(_inside((pt[0], pt[1], pt[2] + 0.5), b) for b in solids), pt

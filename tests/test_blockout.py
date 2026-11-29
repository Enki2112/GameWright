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
    assert [p["kind"] for p in roof] == ["floor"]
    assert abs(roof[0]["center"][2] - (blockout.FLOOR_HEIGHT - blockout.SLAB / 2)) < 1e-6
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

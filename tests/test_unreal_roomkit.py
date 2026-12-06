"""Unreal Room Kit, without the editor: the same geometry checks as tests/csharp/RoomKitCheck.cs (Unity), the mapping
to Unreal axes, placement in front of the camera, and the build flow against the stand-in `unreal` module."""
import importlib.util
import json
import math
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = os.path.join(ROOT, "unreal", "GameWright", "Content", "Python")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_unreal_blockout import _fake_unreal  # noqa: E402


def _module(name="gamewright_roomkit"):
    spec = importlib.util.spec_from_file_location(name, os.path.join(PY, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


rk = _module()


def _inside(p, b):
    return all(abs(p[i] - b["center"][i]) < b["size"][i] / 2 - 1e-4 for i in range(3))


def _overlap(a, b):
    return all(abs(a["center"][i] - b["center"][i]) < (a["size"][i] + b["size"][i]) / 2 - 1e-3 for i in range(3))


@pytest.mark.parametrize("turn", [0.0, -6.0, 6.0])
def test_corridor_is_clear_inside_and_sealed_at_the_corner(turn):
    pts = [(0.0, 0.0), (0.0, 8.0)] + ([(turn, 8.0)] if turn else [])
    parts = rk.corridor(pts, 2.4, 3.0)
    walls = [p for p in parts if p["kind"] == "wall"]
    for s in range(len(pts) - 1):
        a, b = pts[s], pts[s + 1]
        ln = math.hypot(b[0] - a[0], b[1] - a[1])
        u = ((b[0] - a[0]) / ln, (b[1] - a[1]) / ln)
        n = (-u[1], u[0])
        for k in range(21):
            for off in (-0.42, 0.0, 0.42):
                q = (a[0] + (b[0] - a[0]) * k / 20 + n[0] * off, a[1] + (b[1] - a[1]) * k / 20 + n[1] * off, 1.0)
                assert not any(_inside(q, w) for w in walls), (turn, q)
    if turn:
        c = pts[1]
        d2 = (math.copysign(1, turn), 0.0)
        outer = (c[0] - d2[0] * 1.3, c[1] + 1.3, 1.0)
        assert any(_inside(outer, w) for w in walls), "outer corner open"
        floors = [p for p in parts if p["kind"] == "floor"]
        assert any(abs(c[0] - f["center"][0]) <= f["size"][0] / 2 and abs(c[1] - f["center"][1]) <= f["size"][1] / 2 for f in floors)


def test_room_doors_leave_gaps_and_walls_cover_each_side():
    room = rk.room(10, 8, 3.4, 2, 1, 1, 0)
    solid = [p for p in room if p["kind"] != "floor"]
    for side, count, length, along_east in (("N", 2, 10.2, True), ("S", 1, 10.2, True), ("E", 1, 7.8, False), ("W", 0, 7.8, False)):
        segs = [p for p in room if p["kind"] == "wall" and p["name"].startswith("Wall_" + side)]
        covered = sum(p["size"][0] if along_east else p["size"][1] for p in segs) + count * 1.2
        assert abs(covered - length) < 1e-3, side
        assert sum(p["kind"] == "lintel" and p["name"].startswith("Lintel_" + side) for p in room) == count
        for i in range(count):
            t = -length / 2 + length * (i + 1) / (count + 1)
            door = {"N": (t, 4, 1.1), "S": (t, -4, 1.1), "E": (5, t, 1.1), "W": (-5, t, 1.1)}[side]
            assert not any(_inside(door, p) for p in solid), (side, i)


def test_stairs_one_storey():
    st = rk.stairs(3.6, 1.2)
    steps = [p for p in st if p["kind"] == "stair"]
    assert len(steps) == 20
    assert abs(max(p["center"][2] + p["size"][2] / 2 for p in steps) - 3.6) < 1e-3
    land = next(p for p in st if p["name"] == "Landing")
    assert abs(land["center"][2] + land["size"][2] / 2 - 3.6) < 1e-3


def test_switchback_climbs_evenly_side_by_side_without_overlaps():
    sb = rk.switchback(3.6, 1.2)
    steps = sorted((p for p in sb if p["name"].startswith("Step_")), key=lambda p: p["name"])
    assert len(steps) == 20
    prev = 0.0
    for p in steps:
        top = p["center"][2] + p["size"][2] / 2
        assert abs(top - prev - 0.18) < 1e-3, p["name"]
        prev = top
    half = next(p for p in sb if p["name"] == "Half_Landing")
    assert abs(half["center"][2] + half["size"][2] / 2 - 1.8) < 1e-3
    assert all(p["center"][0] < 0 for p in steps[:10]) and all(p["center"][0] > 0 for p in steps[10:])
    top = next(p for p in sb if p["name"] == "Landing")
    assert abs(top["center"][2] + top["size"][2] / 2 - 3.6) < 1e-3 and top["center"][1] < steps[-1]["center"][1]
    for i in range(len(sb)):
        for j in range(i + 1, len(sb)):
            assert not _overlap(sb[i], sb[j]), (sb[i]["name"], sb[j]["name"])


def test_arena_pillars_stay_clear_of_the_walls():
    arena = rk.arena(24, 8, 1, 3)
    pillars = [p for p in arena if p["kind"] == "pillar"]
    assert len(pillars) == 9
    for p in pillars:
        assert abs(p["center"][0]) + p["size"][0] / 2 <= 12 - 3.4 and abs(p["center"][1]) + p["size"][1] / 2 <= 12 - 3.4


def test_settings_defaults_clamps_and_unknown_piece():
    assert rk.settings("room")["width"] == 10.0
    s = rk.settings("room", {"width": 99, "doors_n": 7, "door_h": 1.0, "nonsense": 3})
    assert s["width"] == 40 and s["doors_n"] == 3 and s["door_h"] == 2.0 and "nonsense" not in s
    assert rk.settings("corridor", {"shape": "zigzag"})["shape"] == "straight"
    assert rk.settings("stairs", {"switchback": 1})["switchback"] is True
    with pytest.raises(ValueError):
        rk.settings("tower")
    assert rk.summary("stairs") == "20 steps, 5.6 m run + 1.2 m landing"
    assert rk.summary("stairs", {"switchback": True}).startswith("20 steps; footprint 2.4 x 4.0 m")
    assert rk.summary("room") == ""


def test_corridor_turns_match_unity_sides():
    """Facing north, a left turn heads west (-east), a right turn east, as TurnLeft/TurnRight in Unity."""
    left = rk.parts_for("corridor", {"shape": "left"})
    right = rk.parts_for("corridor", {"shape": "right"})
    assert min(p["center"][0] for p in left) < -3 and max(p["center"][0] for p in right) > 3


def test_unreal_axes_north_is_x_east_is_y():
    p = rk.part("Wall", "wall", (2.0, 5.0, 1.5), (0.2, 4.0, 3.0))   # east 2, north 5
    a = rk.to_unreal(p, (100.0, 200.0, 0.0))
    assert a["location"] == (600.0, 400.0, 150.0) and a["scale"] == (4.0, 0.2, 3.0)
    folder, acts = rk.actions("stairs", {}, (0.0, 0.0, 0.0), 3)
    assert folder == "GameWright/RoomKit/Stairs_3" and len(acts) == 21 and all(a["folder"] == folder for a in acts)
    assert max(a["location"][2] + a["scale"][2] * 50 for a in acts) == pytest.approx(360.0)


def test_place_on_the_ground_where_the_camera_looks():
    assert rk.place((0, 0, 1000), (0.6, 0.0, -0.8)) == (800.0, 0.0, 0.0)            # meets the ground 8 m ahead
    assert rk.place((0, 0, 1000), (1.0, 0.0, 0.0)) == (1000.0, 0.0, 0.0)            # level: 10 m ahead, on the ground
    assert rk.place((0, 0, 1000), (0.0, 0.0, 1.0)) == (1000.0, 0.0, 0.0)            # looking up: ahead along +X
    assert rk.place((0, 0, 1000000), (0.0, 0.6, -0.8)) == (0.0, 1000.0, 0.0)        # ground too far: 10 m ahead
    assert rk.place((12.3, 45.6, 0), (1, 0, 0), snap=False) == (1012.3, 45.6, 0.0)
    assert rk.place((149.0, 0.0, 0.0), (0, 1, 0)) == (100.0, 1000.0, 0.0)           # snapped to 1 m


def test_build_spawns_one_undoable_piece_in_its_own_folder(monkeypatch):
    u, world, log = _fake_unreal()
    ue_rk = _module()
    gb = _module("gamewright_blockout")
    monkeypatch.setattr(ue_rk, "unreal", u)
    monkeypatch.setattr(gb, "unreal", u)
    monkeypatch.setitem(sys.modules, "gamewright_blockout", gb)
    monkeypatch.setattr(ue_rk, "_camera", lambda: ((0.0, 0.0, 1000.0), (0.6, 0.0, -0.8)))
    n = ue_rk.build("room", json.dumps({"width": 6, "depth": 6, "doors_e": 1}))
    assert n == len(ue_rk.parts_for("room", {"width": 6, "depth": 6, "doors_e": 1})) == len(world)
    assert log["transactions"] == 1
    assert {a.folder for a in world} == {"GameWright/RoomKit/Room_1"}
    floor = next(a for a in world if a.label == "Floor")
    assert floor.loc == (800.0, 0.0, -10.0) and floor.scale == (6.0, 6.0, 0.2) and floor.material == "mi:MI_Blockout_Floor"
    assert ue_rk.build("room", {}) > 0
    assert any(a.folder == "GameWright/RoomKit/Room_2" for a in world)            # a second piece gets its own folder
    assert ue_rk.build("arena", "") > 0
    assert any(a.material == "mi:MI_Blockout_Pillar" for a in world)
    assert ue_rk.build("tower") == 0 and "Unknown Room Kit piece" in log["dialogs"][-1]

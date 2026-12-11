"""Unreal Dress: fitting maths, blockout labels, and the build flow against a stand-in unreal module."""
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "unreal", "GameWright", "Content", "Python"))
sys.path.insert(0, ROOT)

import gamewright_blockout as gb  # noqa: E402
import gamewright_dress as gd  # noqa: E402


def test_fit_scales_bounds_to_the_local_size():
    assert gd.fit([2.0, 0.2, 3.0], (50.0, 10.0, 150.0)) == (2.0, 1.0, 1.0)
    # a mesh authored with its length along Y (yaw_offset 90): the first two axes swap
    assert gd.fit([2.0, 0.2, 3.0], (10.0, 50.0, 150.0), 90) == (1.0, 2.0, 1.0)
    assert gd.fit([1.0, 1.0, 1.0], (0.0, 50.0, 50.0)) == (1.0, 1.0, 1.0)      # flat mesh: leave that axis


def test_labels_match_the_blockout_builder():
    d = {"level": "research_station", "names": {"lobby": "Lobby"}}
    root, names, of = gd.labels(d)
    plan = {"level": "research_station", "rooms": [{"id": "lobby", "name": "Lobby"}]}
    data = {"parts": [{"group": "lobby", "name": "Wall_N_1", "kind": "wall", "center": [0, 0, 0], "size": [1, 1, 1]}]}
    box = gb.actions(plan, data)[0]
    assert of("lobby", "Wall_N_1") == (box["label"], box["folder"]) and root == "GameWright/Blockout_research_station"


class _V:
    def __init__(self, x=0.0, y=0.0, z=0.0):
        self.x, self.y, self.z = x, y, z

    def __add__(self, o):
        return _V(self.x + o.x, self.y + o.y, self.z + o.z)

    def __sub__(self, o):
        return _V(self.x - o.x, self.y - o.y, self.z - o.z)


class _Actor:
    def __init__(self, world, label="", folder="", mesh=None, extent=(50.0, 50.0, 50.0)):
        self.label, self.folder, self.mesh, self.extent = label, folder, mesh, extent
        self.loc, self.scale, self.yaw, self.visible = _V(), (1.0, 1.0, 1.0), 0.0, True
        self.static_mesh_component = types.SimpleNamespace(set_visibility=lambda v, p: setattr(self, "visible", v))
        world.append(self)

    def get_folder_path(self):
        return self.folder

    def set_folder_path(self, f):
        self.folder = f

    def get_actor_label(self):
        return self.label

    def set_actor_label(self, s):
        self.label = s

    def set_actor_rotation(self, r, sweep):
        self.yaw = r[2]

    def set_actor_scale3d(self, v):
        self.scale = (v.x, v.y, v.z)

    def get_actor_bounds(self, only_colliding):
        e = self.extent
        return self.loc + _V(5.0, 0.0, 0.0), _V(e[0] * self.scale[0], e[1] * self.scale[1], e[2] * self.scale[2])

    def get_actor_location(self):
        return self.loc

    def set_actor_location(self, v, sweep, teleport):
        self.loc = v


def _fake(world, existing):
    sub = types.SimpleNamespace(get_all_level_actors=lambda: list(world),
                                spawn_actor_from_object=lambda obj, loc: _Actor(world, mesh=obj),
                                destroy_actors=lambda acts: [world.remove(a) for a in acts])

    class Tx:
        def __init__(self, n):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    log = {"warn": [], "log": []}
    u = types.SimpleNamespace(
        Vector=_V, Rotator=lambda *r: r, ScopedEditorTransaction=Tx, EditorActorSubsystem=object,
        get_editor_subsystem=lambda c: sub, load_asset=lambda p: "mesh:" + p,
        EditorAssetLibrary=types.SimpleNamespace(does_asset_exist=lambda p: p in existing,
                                                 list_assets=lambda root, recursive, include_folder: sorted(p + "." + p.rsplit("/", 1)[-1] for p in existing)),
        EditorDialog=types.SimpleNamespace(show_message=lambda *a: None), AppMsgType=types.SimpleNamespace(OK="OK"),
        log=lambda m: log["log"].append(m), log_warning=lambda m: log["warn"].append(m))
    return u, log


def test_build_places_fits_and_hides_only_dressed_boxes(tmp_path):
    import json
    root = "GameWright/Blockout_lvl"
    world = []
    wall = _Actor(world, "Lobby_Wall_N_1", root + "/Lobby")
    floor = _Actor(world, "Lobby_Floor", root + "/Lobby")
    stair = _Actor(world, "Lobby_Stairs_01", root + "/Lobby")
    d = {"level": "lvl", "names": {"lobby": "Lobby"},
         "instances": [
             {"group": "lobby", "part": "Wall_N_1", "role": "wall", "asset": {"id": "SM_Wall", "unreal": "SM_Wall", "yaw_offset": 0},
              "center": [1.0, 0.0, 1.5], "size": [2.0, 0.2, 3.0], "local_size": [2.0, 0.2, 3.0], "yaw": 90},
             {"group": "lobby", "part": "Floor", "role": "floor", "asset": {"id": "SM_Gone", "unreal": "/Game/Kit/SM_Gone", "yaw_offset": 0},
              "center": [0.0, 0.0, -0.1], "size": [2.0, 2.0, 0.2], "local_size": [2.0, 2.0, 0.2], "yaw": 0}],
         "hidden": [{"group": "lobby", "part": "Wall_N_1"}, {"group": "lobby", "part": "Floor"}],
         "kept": [{"group": "lobby", "part": "Stairs_01", "role": "stair", "why": "x"}]}
    plan = tmp_path / "lvl.plan.json"
    plan.write_text("{}", encoding="utf-8")
    (tmp_path / "lvl.dress.json").write_text(json.dumps(d), encoding="utf-8")
    gd.unreal, log = _fake(world, {"/Game/Kit/SM_Wall"})
    gb.unreal = gd.unreal
    assert gd.build(str(plan)) == 1
    placed = [a for a in world if a.mesh]
    assert len(placed) == 1 and placed[0].mesh == "mesh:/Game/Kit/SM_Wall" and placed[0].folder == root + "/Dress/Lobby"
    a = placed[0]
    assert a.scale == (2.0, 0.2, 3.0) and a.yaw == 90                          # 100 cm cube bounds -> 2 x 0.2 x 3 m
    origin, _ = a.get_actor_bounds(False)
    assert (round(origin.x, 6), round(origin.y, 6), round(origin.z, 6)) == (100.0, 0.0, 150.0)   # bounds centred on target
    assert wall.visible is False and floor.visible is True and stair.visible is True        # missing asset keeps its box
    assert any("SM_Gone" in w for w in log["warn"])
    gd.build(str(plan))                                                                     # a re-run replaces, not stacks
    assert len([x for x in world if x.mesh]) == 1


def test_supply_crate_canvas_catalog_twice(tmp_path, monkeypatch):
    import json
    from pathlib import Path
    from collections import Counter
    from gamewright.__main__ import main
    from gamewright import levelforge
    import gamewright_check_crate as verify
    root = Path(ROOT)
    kit = root / "unreal/GameWright/Resources/LevelForge/SupplyCrate"
    main([str(root / "docs/GDD_TEMPLATE.md"), "--out", str(tmp_path)])
    brief = kit / "supply_crate.reference.json"
    spec = tmp_path / "props/supply_crate.spec.json"
    ref = levelforge.inspect_brief(brief, spec)
    assert levelforge.request(brief, ref, "tripo", None)[0][1].is_file()
    plan = tmp_path / "research_station.plan.json"
    record = json.loads(plan.read_text())
    record["approved"] = True
    plan.write_text(json.dumps(record))
    main(["dress", str(tmp_path), "--catalog", str(kit)])
    data, why = gd.load(str(plan))
    assert not why
    assert Counter(i["group"] for i in data["instances"]) == {"lobby": 3, "server_hall": 2}
    world = []
    _, _, of = gd.labels(data)
    for inst in data["instances"]:
        label, folder = of(inst["group"], inst["part"])
        _Actor(world, label, folder)
    fake, _ = _fake(world, {verify.ASSET})
    class StaticMesh:
        pass
    mesh = StaticMesh()
    fake.StaticMesh = StaticMesh
    fake.load_asset = lambda path: mesh if path == verify.ASSET else None
    monkeypatch.setattr(gd, "unreal", fake)
    monkeypatch.setattr(gb, "unreal", fake)
    monkeypatch.setitem(sys.modules, "unreal", fake)
    for _ in range(2):
        assert gd.build(str(plan)) == 5
        for actor in world:
            actor.static_mesh_component.static_mesh = actor.mesh
        assert verify.check(str(plan)) == 5

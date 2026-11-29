"""GameWright blockout for Unreal: grey-box rooms from an approved <level>.plan.json (metres -> cm; plan Y -> UE Y)."""
import json

import unreal

FLOOR_H = 360.0
WALL = 20.0
CUBE = "/Engine/BasicShapes/Cube.Cube"


def _box(name, loc, size_cm, folder):
    cube = unreal.load_asset(CUBE)
    a = unreal.EditorLevelLibrary.spawn_actor_from_object(cube, unreal.Vector(*loc))
    a.set_actor_label(name)
    a.set_actor_scale3d(unreal.Vector(size_cm[0] / 100.0, size_cm[1] / 100.0, size_cm[2] / 100.0))
    a.set_folder_path(folder)
    return a


def build(plan_path):
    with open(plan_path, "r", encoding="utf-8") as f:
        plan = json.load(f)
    if not plan.get("approved"):
        unreal.EditorDialog.show_message("GameWright", "Approve the 2D plan first.", unreal.AppMsgType.OK)
        return 0
    folder = "GameWright/Blockout_" + plan["level"]
    with unreal.ScopedEditorTransaction("GameWright Blockout"):
        for r in plan["rooms"]:
            w, d, h = r["w"] * 100, r["d"] * 100, r["height"] * 100
            cx, cy, z = (r["x"] + r["w"] / 2) * 100, (r["y"] + r["d"] / 2) * 100, r["floor"] * FLOOR_H
            sub = folder + "/" + r["name"]
            _box(r["name"] + "_Floor", (cx, cy, z - 10), (w, d, 20), sub)
            if r.get("kind") != "outdoor":
                _box(r["name"] + "_WallN", (cx, cy - d / 2, z + h / 2), (w, WALL, h), sub)
                _box(r["name"] + "_WallS", (cx, cy + d / 2, z + h / 2), (w, WALL, h), sub)
                _box(r["name"] + "_WallE", (cx + w / 2, cy, z + h / 2), (WALL, d, h), sub)
                _box(r["name"] + "_WallW", (cx - w / 2, cy, z + h / 2), (WALL, d, h), sub)
            if "start" in r.get("tags", []):
                ps = unreal.EditorLevelLibrary.spawn_actor_from_class(unreal.PlayerStart, unreal.Vector(cx, cy, z + 100))
                ps.set_folder_path(folder)
    unreal.log("[GameWright] Blockout built: {} rooms (doors/corridors: next pass)".format(len(plan["rooms"])))
    return len(plan["rooms"])


def build_all():
    import glob
    import os
    folder = os.path.join(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()), "GameWright")
    n = 0
    for p in sorted(glob.glob(os.path.join(folder, "*.plan.json"))):
        with open(p, "r", encoding="utf-8") as f:
            if json.load(f).get("approved"):
                n += build(p)
    if not n:
        unreal.EditorDialog.show_message("GameWright", "No approved plans in " + folder, unreal.AppMsgType.OK)
    return n

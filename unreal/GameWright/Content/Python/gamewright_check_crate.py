"""Read-only editor acceptance check for the LevelForge supply-crate sample."""
import json
from pathlib import Path

import gamewright_dress as dress

ASSET = "/Game/GameWright/Generated/SM_SupplyCrate"


def check(plan_path, tolerance_cm=2.0):
    import unreal
    plan = json.loads(Path(plan_path).read_text(encoding="utf-8"))
    if not plan.get("approved") or plan.get("level") != "research_station":
        raise ValueError("Expected the approved research-station plan")
    data, error = dress.load(str(plan_path))
    if error:
        raise ValueError(error)
    root, names, _ = dress.labels(data)
    expected = {}
    for inst in data["instances"]:
        if inst["asset"]["id"] == "supply_crate":
            folder = root + "/Dress/" + names.get(inst["group"], inst["group"])
            expected[(folder, "supply_crate_" + inst["part"])] = inst
    if not expected:
        raise ValueError("Dress data contains no supply crates")
    mesh = unreal.load_asset(ASSET)
    if not isinstance(mesh, unreal.StaticMesh):
        raise ValueError("Import a Static Mesh at " + ASSET)
    seen = set()
    actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem).get_all_level_actors()
    for actor in actors:
        folder, label = str(actor.get_folder_path()), actor.get_actor_label()
        if not folder.startswith(root + "/Dress/"):
            continue
        component = getattr(actor, "static_mesh_component", None)
        uses_mesh = component is not None and component.static_mesh == mesh
        if not uses_mesh and not label.startswith("supply_crate_"):
            continue
        key = (folder, label)
        if key in seen or key not in expected or not uses_mesh:
            raise ValueError("Unexpected crate, duplicate or wrong mesh: " + str(key))
        seen.add(key)
        inst = expected[key]
        origin, extent = actor.get_actor_bounds(False)
        for vector, targets, multiplier in ((origin, inst["center"], 1), (extent, inst["size"], 2)):
            for actual, target in zip((vector.x, vector.y, vector.z), targets):
                if abs(actual * multiplier - 100 * target) > tolerance_cm:
                    raise ValueError("Bounds mismatch: " + str(key))
    if set(expected) != seen:
        raise ValueError("Missing crates: " + str(sorted(set(expected) - seen)))
    unreal.log("GameWright verified {} supply-crate placements".format(len(seen)))
    return len(seen)

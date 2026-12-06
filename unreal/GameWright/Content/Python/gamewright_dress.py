"""Stage 5, Dress, for Unreal: place the tagged assets from <level>.dress.json over the blockout.

Each asset is fitted to its box (actor bounds scaled to the target size, turned by yaw, centred), so pivots do not
matter. Replaced blockout boxes stop rendering but keep collision, so NavMesh and gameplay still work. Parts with no
tagged asset, or whose asset is not in the project, keep their box and are listed in the log.

Plan space -> Unreal: location = (x, y, z) * 100 cm; an asset's local size [along, across, up] maps to X, Y, Z.
"""
import json
import os

try:
    import unreal
except ImportError:          # tests import this module without the editor
    unreal = None

import gamewright_blockout as gb

CM = 100.0


def data_path(plan_path):
    return plan_path[: -len(".plan.json")] + ".dress.json"


def load(plan_path):
    """(dress data, None) or (None, why)."""
    path = data_path(plan_path)
    if not os.path.isfile(path):
        return None, "No {}. Run: python -m gamewright dress <out> --catalog <dress_catalog.json>".format(os.path.basename(path))
    with open(path, "r", encoding="utf-8") as f:
        d = json.load(f)
    if not d.get("instances") and not d.get("kept"):
        return None, "{} is empty.".format(os.path.basename(path))
    return d, None


def labels(d):
    """Blockout actor label and folder for each part, as gamewright_blockout names them."""
    names = d.get("names", {})
    root = "GameWright/Blockout_" + d["level"]

    def of(group, part):
        n = names.get(group, group)
        return "{}_{}".format(n, part), root + "/" + n
    return root, names, of


def fit(local_size_m, bounds_extent_cm, yaw_offset=0.0):
    """Scale that makes an actor whose unscaled half-extent is bounds_extent_cm (X, Y, Z) measure local_size_m.
    An offset of 90/270 means the mesh's Y runs along the wall, so the first two axes swap."""
    want = [v * CM for v in local_size_m]
    ex = list(bounds_extent_cm)
    swap = round(yaw_offset) % 180 == 90
    if swap:
        want[0], want[1] = want[1], want[0]
    return tuple(w / (2 * e) if e > 1e-3 else 1.0 for w, e in zip(want, ex))


# ------------------------------------------------------------------ editor side

def _asset_index():
    """Base name -> asset path for every StaticMesh / Blueprint under /Game (built once per run)."""
    out = {}
    for p in unreal.EditorAssetLibrary.list_assets("/Game", recursive=True, include_folder=False):
        base = p.rsplit("/", 1)[-1].split(".")[0]
        out.setdefault(base, p.split(".")[0])
    return out


def _resolve(ref, index, cache):
    key = ref.get("unreal") or ref["id"]
    if key in cache:
        return cache[key]
    path = key if key.startswith("/") else index.get(key.rsplit("/", 1)[-1])
    asset = unreal.load_asset(path) if path and unreal.EditorAssetLibrary.does_asset_exist(path) else None
    cache[key] = asset
    return asset


def _set_box_visible(actor, visible):
    comp = getattr(actor, "static_mesh_component", None)
    if comp is not None:
        comp.set_visibility(visible, True)


def build(plan_path):
    """Dress one level. Returns how many assets were placed."""
    d, why = load(plan_path)
    if d is None:
        unreal.EditorDialog.show_message("GameWright Dress", why, unreal.AppMsgType.OK)
        return 0
    root, names, of = labels(d)
    sub = gb._actor_subsystem()
    actors = sub.get_all_level_actors() if sub is not None else unreal.EditorLevelLibrary.get_all_level_actors()
    boxes = {(str(a.get_folder_path()), a.get_actor_label()): a for a in actors if str(a.get_folder_path()).startswith(root + "/")}
    if not boxes:
        unreal.EditorDialog.show_message("GameWright Dress", "Build the blockout for {} first.".format(d["level"]), unreal.AppMsgType.OK)
        return 0
    index, cache = _asset_index(), {}
    missing, failed = set(), set()
    placed = hidden = 0
    with unreal.ScopedEditorTransaction("GameWright Dress " + d["level"]):
        old = [a for a in actors if str(a.get_folder_path()).startswith(root + "/Dress")]
        if old:
            if sub is not None:
                sub.destroy_actors(old)
            else:
                for a in old:
                    unreal.EditorLevelLibrary.destroy_actor(a)
        for a in boxes.values():
            _set_box_visible(a, True)                       # a re-run starts from the boxes
        for inst in d.get("instances", []):
            asset = _resolve(inst["asset"], index, cache)
            if asset is None:
                missing.add(inst["asset"]["id"])
                failed.add((inst["group"], inst["part"]))
                continue
            actor = gb._spawn_object(asset, (0.0, 0.0, 0.0))
            actor.set_actor_rotation(unreal.Rotator(0.0, 0.0, 0.0), False)
            actor.set_actor_scale3d(unreal.Vector(1.0, 1.0, 1.0))
            _origin, extent = actor.get_actor_bounds(False)
            off = float(inst["asset"].get("yaw_offset", 0.0))
            actor.set_actor_scale3d(unreal.Vector(*fit(inst["local_size"], (extent.x, extent.y, extent.z), off)))
            actor.set_actor_rotation(unreal.Rotator(0.0, 0.0, inst["yaw"] + off), False)
            origin, _ = actor.get_actor_bounds(False)
            target = unreal.Vector(*(v * CM for v in inst["center"]))
            actor.set_actor_location(actor.get_actor_location() + (target - origin), False, False)
            actor.set_actor_label("{}_{}".format(inst["asset"]["id"], inst["part"]))
            actor.set_folder_path(root + "/Dress/" + names.get(inst["group"], inst["group"]))
            placed += 1
        for h in d.get("hidden", []):
            if (h["group"], h["part"]) in failed:
                continue
            label, folder = of(h["group"], h["part"])
            box = boxes.get((folder, label))
            if box is not None:
                _set_box_visible(box, False)
                hidden += 1
    kept = len(d.get("kept", [])) + len(failed)
    if missing:
        unreal.log_warning("[GameWright] Dress: not found in the project, so those boxes stay: " + ", ".join(sorted(missing)))
    unreal.log("[GameWright] Dress {}: {} assets placed, {} blockout boxes hidden (collision kept), {} kept as blockout "
               "(see {}.dress.md).".format(d["level"], placed, hidden, kept, d["level"]))
    return placed

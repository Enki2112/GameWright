"""Tools > GameWright: run Dress, Wire or Validate for every approved plan in <Project>/GameWright."""
import glob
import importlib
import json
import os

import unreal

MODULES = {"dress": "gamewright_dress", "wire": "gamewright_wire", "validate": "gamewright_validate"}


def approved_plans(folder=None):
    folder = folder or os.path.join(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()), "GameWright")
    out = []
    for p in sorted(glob.glob(os.path.join(folder, "*.plan.json"))):
        try:
            with open(p, "r", encoding="utf-8") as f:
                if json.load(f).get("approved"):
                    out.append(p)
        except (OSError, ValueError):
            unreal.log_warning("[GameWright] Could not read " + p)
    return folder, out


def run(stage):
    """Run one stage's build() on each approved plan that has its data file."""
    module = importlib.import_module(MODULES[stage])
    folder, plans = approved_plans()
    ready = [p for p in plans if os.path.isfile(module.data_path(p))]
    if not ready:
        unreal.EditorDialog.show_message("GameWright", "No approved plan in {} has its {} data yet. Run: python -m gamewright {} <out>".format(
            folder, stage.title(), stage), unreal.AppMsgType.OK)
        return 0
    return len([module.build(p) for p in ready])

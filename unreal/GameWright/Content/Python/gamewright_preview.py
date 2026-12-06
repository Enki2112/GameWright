"""Tools > GameWright: Preview blockouts in 3D. Opens every <level>.blockout.json in <Project>/GameWright in the
Blockout Preview (the 3D web viewer shipped in the plugin's Resources folder) in the default browser.

Read-only: nothing in the level changes. A browser cannot read local files from a file:// page, so the viewer is
copied with the levels filled in, to <Project>/Saved/GameWright/blockout_preview.html.
"""
import glob
import json
import os

import unreal

MARKER = "/*@@BLOCKOUT@@*/null"
STAGES = ("dress", "wire", "validate")
VIEWER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "Resources", "blockout_viewer.html")


def fill(viewer_html, levels):
    """The viewer page with `levels` ([(name, blockout data dict)]) filled in, or None when the page has no slot."""
    if MARKER not in viewer_html:
        return None
    payload = json.dumps([{"name": n, "data": d} for n, d in levels], separators=(",", ":"))
    return viewer_html.replace(MARKER, payload.replace("</", "<\\/"))   # "</" would end the <script> early


def levels_in(folder):
    """(name, data) for each plan in `folder` that has a readable blockout.json; draft plans are labelled."""
    out, skipped = [], []
    for plan_path in sorted(glob.glob(os.path.join(folder, "*.plan.json"))):
        data_path = plan_path[: -len(".plan.json")] + ".blockout.json"
        if not os.path.isfile(data_path):
            continue
        try:
            with open(data_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            with open(plan_path, "r", encoding="utf-8") as f:
                approved = json.load(f).get("approved")
        except (OSError, ValueError) as e:
            skipped.append("{} ({})".format(os.path.basename(data_path), e))
            continue
        if not isinstance(data, dict) or not data.get("parts"):
            skipped.append("{} (no parts)".format(os.path.basename(data_path)))
            continue
        for stage in STAGES:                         # later stages ride along: the viewer shows the mission and route
            extra = plan_path[: -len(".plan.json")] + "." + stage + ".json"
            try:
                with open(extra, "r", encoding="utf-8") as f:
                    data[stage] = json.load(f)
            except (OSError, ValueError):
                pass
        name = os.path.basename(plan_path)[: -len(".plan.json")]
        out.append((name if approved else name + " (draft plan)", data))
    return out, skipped


def preview(folder=None, plan=None):
    """Open the levels in `folder` (default <Project>/GameWright); with `plan` (a .plan.json path), only that level."""
    project = unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir())
    if plan:
        folder = os.path.dirname(os.path.abspath(plan))
    folder = folder or os.path.join(project, "GameWright")
    levels, skipped = levels_in(folder)
    if plan:
        want = os.path.basename(plan)[: -len(".plan.json")]
        levels = [(n, d) for n, d in levels if n == want or n == want + " (draft plan)"]
    for s in skipped:
        unreal.log_warning("[GameWright] Preview skipped " + s)
    if not levels:
        unreal.EditorDialog.show_message("GameWright", "No <level>.blockout.json in " + folder +
                                         ". Run the GameWright CLI with --out pointing there.", unreal.AppMsgType.OK)
        return None
    if not os.path.isfile(VIEWER):
        unreal.EditorDialog.show_message("GameWright", "The Blockout Preview page is missing from the plugin "
                                         "(Resources/blockout_viewer.html). Run `python web/build.py`.", unreal.AppMsgType.OK)
        return None
    with open(VIEWER, "r", encoding="utf-8") as f:
        page = fill(f.read(), levels)
    if page is None:
        unreal.EditorDialog.show_message("GameWright", "This copy of the Blockout Preview is too old to open your levels. "
                                         "Run `python web/build.py`.", unreal.AppMsgType.OK)
        return None
    out_dir = os.path.join(project, "Saved", "GameWright")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, "blockout_preview.html")
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(page)
    unreal.SystemLibrary.launch_url("file:///" + out.replace("\\", "/").replace(" ", "%20"))
    unreal.log("[GameWright] Blockout Preview: {} level(s) opened in the browser ({}).".format(len(levels), out))
    return out

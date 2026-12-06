"""Stage 7, Validate, for Unreal: check <level>.validate.json's route on the real NavMesh and place a playtest bot.

python -m gamewright validate <out> writes the route (rooms and waypoints per objective, plan space) and the static
findings. Here every leg is path-found on the level's NavMesh (locked doors do not cut the NavMesh, so this is the route
with the key held), the findings are logged, and an AGameWrightPlaytestBot is placed at the player start. Play in
Editor and the bot walks the route, takes, interacts and talks, and writes <level>.playtest.json.
Plan space -> Unreal: (x, y, z) * 100 cm.
"""
import json
import os

try:
    import unreal
except ImportError:          # tests import this module without the editor
    unreal = None

import gamewright_blockout as gb

CM = 100.0
BOT_HALF_HEIGHT = 96.0
EXTENT = (150.0, 150.0, 250.0)


def data_path(plan_path):
    return plan_path[: -len(".plan.json")] + ".validate.json"


def report_path(plan_path):
    return plan_path[: -len(".plan.json")] + ".playtest.json"


def _cm(v):
    return (v[0] * CM, v[1] * CM, v[2] * CM)


def legs(v):
    """The bot's legs, Unreal space: [{"objective", "text", "action", "trigger", "targets", "points": [(x, y, z) cm]}]."""
    out = []
    for b in v.get("bot", []):
        p = b.get("points", [])
        out.append({"objective": b["objective"], "text": b["text"], "action": b["action"], "trigger": b.get("trigger", ""),
                    "targets": list(b.get("targets", [])),
                    "points": [_cm(p[i:i + 3]) for i in range(0, len(p) - 2, 3)]})
    return out


def summary(v, nav_problems):
    s = v.get("summary", {})
    lines = ["{}: {}. The route completes {} of {} objectives; {} error(s), {} warning(s).".format(
        v.get("level", "?"), "playable on paper" if v.get("ok") else "NOT playable", s.get("completed", 0), s.get("objectives", 0),
        s.get("errors", 0), s.get("warnings", 0))]
    lines += ["- {}: {}".format(c["severity"], c["message"]) for c in v.get("checks", []) if c["severity"] != "info"]
    if nav_problems is None:
        lines.append("NavMesh: not checked (no navigation system in this editor world).")
    elif not nav_problems:
        lines.append("NavMesh: every leg of the route has a full path.")
    else:
        lines.append("NavMesh: {} leg(s) have no full path:".format(len(nav_problems)))
        lines += ["- " + p for p in nav_problems[:6]]
    return "\n".join(lines)


# ------------------------------------------------------------------ editor side

def _world():
    try:
        return unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    except Exception:
        return unreal.EditorLevelLibrary.get_editor_world()


def _project(world, point):
    """Nearest NavMesh point, or None. Tries the floor first: a tall box can snap onto the top of a prop on the goal."""
    for extent in ((EXTENT[0], EXTENT[1], 60.0), EXTENT):
        loc = _project_once(world, point, extent)
        if loc is not None:
            return loc
    return None


def _project_once(world, point, extent):
    try:
        loc = unreal.NavigationSystemV1.k2_project_point_to_navigation(world, unreal.Vector(*point), None, None, unreal.Vector(*extent))
    except Exception:
        return None
    if isinstance(loc, tuple):                       # (location, ok) on some engine versions
        loc, ok = (loc[0], loc[1]) if len(loc) == 2 else (loc[0], True)
        if not ok:
            return None
    return loc


def _ends_near(path, goal, flat=250.0, up=120.0):
    pts = list(path.path_points or [])
    if not pts:
        return False
    end = pts[-1]
    return ((end.x - goal.x) ** 2 + (end.y - goal.y) ** 2) ** 0.5 <= flat and abs(end.z - goal.z) <= up


def nav_check(world, start, bot_legs):
    """Path-find every leg on the NavMesh. Returns problem lines, or None without a navigation system."""
    if unreal.NavigationSystemV1.get_navigation_system(world) is None:
        return None
    try:
        if unreal.NavigationSystemV1.is_navigation_being_built(world):
            return ["the NavMesh is still building (Unreal builds it in the background); run Validate again when it finishes."]
    except Exception:
        pass
    problems = []
    here = _project(world, start)
    if here is None:
        return ["no NavMesh at the player start; build the blockout (it builds the NavMesh)."]
    for leg in bot_legs:
        for pt in leg["points"]:
            there = _project(world, pt)
            if there is None:
                problems.append("\"{}\": no NavMesh near {}.".format(leg["text"], tuple(round(c) for c in pt)))
                continue
            path = unreal.NavigationSystemV1.find_path_to_location_synchronously(world, here, there)
            if path is not None and path.is_valid() and path.is_partial() and _ends_near(path, there):
                there = path.path_points[-1]                 # the goal is on or beside an obstacle; walking up to it is enough
            elif path is None or not path.is_valid() or path.is_partial():
                problems.append("\"{}\": no full path from {} to {}.".format(
                    leg["text"], tuple(round(c) for c in (here.x, here.y, here.z)), tuple(round(c) for c in (there.x, there.y, there.z))))
            here = there
    return problems


def place_bot(v, plan_path, bot_legs):
    sub = gb._actor_subsystem()
    everything = sub.get_all_level_actors() if sub is not None else unreal.EditorLevelLibrary.get_all_level_actors()
    folder = "GameWright/Blockout_{}/Validate".format(v["level"])
    old = [a for a in everything if str(a.get_folder_path()).startswith(folder)]
    if old and sub is not None:
        sub.destroy_actors(old)
    start = v.get("player_start") or [0.0, 0.0, 0.0]
    loc = _cm(start)
    bot = gb._spawn_class(unreal.GameWrightPlaytestBot, (loc[0], loc[1], loc[2] + BOT_HALF_HEIGHT))
    structs = []
    for leg in bot_legs:
        s = unreal.GameWrightBotLeg()
        s.set_editor_property("objective", leg["objective"])
        s.set_editor_property("text", leg["text"])
        s.set_editor_property("action", leg["action"])
        s.set_editor_property("trigger", leg["trigger"])
        s.set_editor_property("targets", leg["targets"])
        s.set_editor_property("points", [unreal.Vector(*p) for p in leg["points"]])
        structs.append(s)
    bot.set_editor_property("legs", structs)
    bot.set_editor_property("level", v["level"])
    bot.set_editor_property("report_path", os.path.abspath(report_path(plan_path)))
    bot.set_actor_label("Playtest Bot")
    bot.set_folder_path(folder)
    return bot


def build(plan_path, show=True):
    """Check the route and place the bot. Returns (summary text, nav problems or None, bot or None)."""
    path = data_path(plan_path)
    if not os.path.isfile(path):
        unreal.EditorDialog.show_message("GameWright Validate", "No {}. Run: python -m gamewright validate <out>".format(
            os.path.basename(path)), unreal.AppMsgType.OK)
        return "", None, None
    with open(path, "r", encoding="utf-8") as f:
        v = json.load(f)
    if not hasattr(unreal, "GameWrightPlaytestBot"):
        unreal.EditorDialog.show_message("GameWright Validate", "The GameWrightRuntime module is not loaded; rebuild or reinstall the plugin.",
                                         unreal.AppMsgType.OK)
        return "", None, None
    for c in v.get("checks", []):
        text = "[GameWright] Validate: {}{}".format(c["message"], (" Fix: " + c["fix"]) if c.get("fix") else "")
        (unreal.log_error if c["severity"] == "error" else unreal.log_warning if c["severity"] == "warning" else unreal.log)(text)
    bot_legs = legs(v)
    world = _world()
    start = _cm(v.get("player_start") or [0.0, 0.0, 0.0])
    problems = nav_check(world, start, bot_legs) if bot_legs else []
    bot = None
    if bot_legs:
        with unreal.ScopedEditorTransaction("GameWright Validate " + v["level"]):
            bot = place_bot(v, plan_path, bot_legs)
    text = summary(v, problems)
    if bot is not None:
        text += "\n\nA playtest bot is at the player start. Play in Editor to watch it run the mission; it writes {}.".format(
            os.path.basename(report_path(plan_path)))
    for line in text.splitlines():
        unreal.log("[GameWright] " + line)
    if show:
        unreal.EditorDialog.show_message("GameWright Validate", text, unreal.AppMsgType.OK)
    return text, problems, bot

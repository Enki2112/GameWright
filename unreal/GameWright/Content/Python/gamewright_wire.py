"""Stage 6, Wire, for Unreal: place GameWright's runtime actors (GameWrightRuntime module) from <level>.wire.json.

Mission (state machine), triggers (room, exit, pickup, interact, talk, defeat), locked doors, spawners, checkpoints,
music zones and an audio director (music crossfades, SFX bound to events), cutscene hooks. Sounds and actor classes are
used when the project has them: /Game/GameWright/Audio/music_<zone> and sfx_<id>, a Blueprint named after the actor
id; otherwise placeholders, listed in the log. Plan space -> Unreal: (x, y, z) * 100 cm.
"""
import json
import os
import re

try:
    import unreal
except ImportError:          # tests import this module without the editor
    unreal = None

import gamewright_blockout as gb

CM = 100.0
AUDIO_DIR = "/Game/GameWright/Audio"


def data_path(plan_path):
    return plan_path[: -len(".plan.json")] + ".wire.json"


def _cm(v, dz=0.0):
    return (v[0] * CM, v[1] * CM, v[2] * CM + dz)


def _half(size):
    return tuple(s * CM / 2 for s in size)


def _slug(s):
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")


def actions(w):
    """Everything to spawn: [{"class", "label", "folder", "location", "props": {...}, "refs": {...}}]."""
    names = w.get("names", {})
    root = "GameWright/Blockout_{}/Wire".format(w["level"])

    def room(rid):
        return names.get(rid, rid or "")

    out = []
    start = w.get("player_start") or [0.0, 0.0, 0.0]
    for m in w.get("missions", [])[:1]:
        out.append({"class": "GameWrightMission", "label": "Mission " + m["name"], "folder": root, "location": _cm(start, 50.0),
                    "props": {"mission_id": m["id"], "mission_name": m["name"], "rewards": list(m.get("rewards", [])),
                              "autosave_on": list(w.get("save", {}).get("autosave_on", [])),
                              "ui_screens": [u["template"] for u in w.get("ui", [])]},
                    "objectives": [{"id": o["id"], "text": o["text"], "kind": o["kind"], "room": o.get("room", ""),
                                    "item": o.get("item", "") or "", "count": max(1, int(o.get("count", 1)))} for o in m["objectives"]]})
    out.append({"class": "GameWrightAudioDirector", "label": "Audio Director", "folder": root, "location": _cm(start, 300.0),
                "props": {}, "music": sorted({z["zone"] for z in w.get("music", [])}),
                "sfx": [(s["event"], s["clip"]) for s in w.get("sfx", []) if s.get("event")]})
    for s in w.get("spawners", []):
        out.append({"class": "GameWrightSpawner", "label": "Spawner {} {}".format(room(s["room"]), s["name"]), "folder": root + "/Spawners",
                    "location": _cm(s["points"][0]) if s["points"] else (0.0, 0.0, 0.0), "id": s["id"], "actor": s["actor"],
                    "props": {"spawner_id": s["id"], "actor_id": s["actor"], "actor_role": s["role"], "behaviour": s.get("behaviour", "idle")},
                    "points": [_cm(p) for p in s["points"]]})
    taken = set()
    for t in w.get("triggers", []):
        center = t.get("center")
        if center is None:                                          # defeat: no volume of its own
            r = next((m for m in w.get("music", []) if m["room"] == t.get("room")), None)
            center, size = (r["center"], [0.5, 0.5, 0.5]) if r else ([0.0, 0.0, 0.0], [0.5, 0.5, 0.5])
        else:
            size = t["size"]
        if t["type"] == "pickup":
            taken.add(t["id"])
        out.append({"class": "GameWrightTrigger", "label": "{} {}".format(t["type"].title(), room(t.get("room"))).strip(),
                    "folder": root + "/Triggers", "location": _cm(center),
                    "props": {"extent": _half(size), "trigger_id": t["id"], "trigger_type": t["type"],
                              "objective_id": t.get("objective", ""), "room": t.get("room", ""), "item": t.get("item", "") or "",
                              "actor_id": t.get("actor", "") or "", "show_marker": t["type"] in ("pickup", "interact", "talk")},
                    "spawners": list(t.get("spawners", []))})
    for p in w.get("pickups", []):
        if "trigger_" + p["id"] in taken:
            continue
        out.append({"class": "GameWrightTrigger", "label": "Pickup {} ({})".format(p["name"], room(p["room"])), "folder": root + "/Triggers",
                    "location": _cm(p["position"], 50.0),
                    "props": {"extent": (50.0, 50.0, 50.0), "trigger_id": "trigger_" + p["id"], "trigger_type": "pickup",
                              "objective_id": "", "room": p["room"], "item": p["item"], "actor_id": "", "show_marker": True},
                    "spawners": []})
    for l in w.get("locks", []):
        out.append({"class": "GameWrightLock", "label": "Lock {} -> {}".format(room(l["room"]), room(l["to"])), "folder": root + "/Locks",
                    "location": _cm(l["center"]), "props": {"door_extent": _half(l["size"]), "lock_id": l["id"], "key": l["key"], "to_room": l["to"]}})
    for c in w.get("checkpoints", []):
        if not c.get("position"):
            continue
        out.append({"class": "GameWrightCheckpoint", "label": "Checkpoint " + room(c["room"]), "folder": root + "/Checkpoints",
                    "location": _cm(c["position"], 100.0), "props": {"checkpoint_id": c["id"], "room": c["room"]}})
    for z in w.get("music", []):
        out.append({"class": "GameWrightMusicZone", "label": "Music {} ({})".format(room(z["room"]), z["zone"]), "folder": root + "/Music",
                    "location": _cm(z["center"]), "props": {"extent": _half(z["size"]), "zone": z["zone"], "room": z["room"],
                                                          "crossfade": float(z["crossfade"])}})
    for c in w.get("cutscenes", []):
        out.append({"class": "GameWrightCutsceneHook", "label": "Cutscene " + c["name"], "folder": root + "/Cutscenes",
                    "location": _cm(start, 300.0), "props": {"cutscene_id": c["id"], "event_name": c.get("event", "")}})
    return out


# ------------------------------------------------------------------ editor side

def _vector(v):
    return unreal.Vector(*v)


def _asset(path):
    return unreal.load_asset(path) if unreal.EditorAssetLibrary.does_asset_exist(path) else None


def _actor_class(actor_id, index):
    path = index.get(actor_id) or index.get("BP_" + "".join(p.title() for p in actor_id.split("_")))
    if not path:
        return None
    try:
        return unreal.EditorAssetLibrary.load_blueprint_class(path)
    except Exception:
        return None


def build(plan_path):
    """Wire one level. Returns how many actors were placed."""
    path = data_path(plan_path)
    if not os.path.isfile(path):
        unreal.EditorDialog.show_message("GameWright Wire", "No {}. Run: python -m gamewright wire <out>".format(os.path.basename(path)),
                                         unreal.AppMsgType.OK)
        return 0
    with open(path, "r", encoding="utf-8") as f:
        w = json.load(f)
    if not hasattr(unreal, "GameWrightMission"):
        unreal.EditorDialog.show_message("GameWright Wire", "The GameWrightRuntime module is not loaded; rebuild or reinstall the plugin.",
                                         unreal.AppMsgType.OK)
        return 0
    root = "GameWright/Blockout_{}/Wire".format(w["level"])
    sub = gb._actor_subsystem()
    everything = sub.get_all_level_actors() if sub is not None else unreal.EditorLevelLibrary.get_all_level_actors()
    index = {}
    for p in unreal.EditorAssetLibrary.list_assets("/Game", recursive=True, include_folder=False):
        index.setdefault(p.rsplit("/", 1)[-1].split(".")[0], p.split(".")[0])
    missing = set()
    spawners = {}
    placed = 0
    with unreal.ScopedEditorTransaction("GameWright Wire " + w["level"]):
        old = [a for a in everything if str(a.get_folder_path()).startswith(root)]
        if old and sub is not None:
            sub.destroy_actors(old)
        pending_triggers = []
        for a in actions(w):
            actor = gb._spawn_class(getattr(unreal, a["class"]), a["location"])
            for k, v in a.get("props", {}).items():
                if k in ("extent", "door_extent"):
                    v = _vector(v)
                elif k == "item" or k == "key":
                    v = unreal.Name(v) if v else unreal.Name("None")
                actor.set_editor_property(k, v)
            if a["class"] == "GameWrightMission":
                objs = []
                for o in a["objectives"]:
                    s = unreal.GameWrightObjective()
                    for k, v in o.items():
                        s.set_editor_property(k, v)
                    objs.append(s)
                actor.set_editor_property("objectives", objs)
            elif a["class"] == "GameWrightAudioDirector":
                music = {}
                for z in a["music"]:
                    snd = _asset("{}/music_{}".format(AUDIO_DIR, _slug(z)))
                    if snd is None:
                        missing.add("music_" + _slug(z))
                    else:
                        music[z] = snd
                sfx = {}
                for event, clip in a["sfx"]:
                    snd = _asset("{}/{}".format(AUDIO_DIR, clip))
                    if snd is None:
                        missing.add(clip)
                    else:
                        sfx[event] = snd
                actor.set_editor_property("music_zones", music)
                actor.set_editor_property("sfx", sfx)
            elif a["class"] == "GameWrightSpawner":
                actor.set_editor_property("points", [_vector(p) for p in a["points"]])
                cls = _actor_class(a["actor"], index)
                if cls is not None:
                    actor.set_editor_property("actor_class", cls)
                else:
                    missing.add("actor class for " + a["actor"])
                spawners[a["id"]] = actor
            elif a["class"] == "GameWrightTrigger" and a["spawners"]:
                pending_triggers.append((actor, a["spawners"]))
            actor.set_actor_label(a["label"])
            actor.set_folder_path(a["folder"])
            placed += 1
        for actor, ids in pending_triggers:
            actor.set_editor_property("spawners", [spawners[i] for i in ids if i in spawners])
    if missing:
        unreal.log_warning("[GameWright] Wire: placeholders used, add these to use your own: " + ", ".join(sorted(missing)))
    for n in w.get("notes", []):
        unreal.log("[GameWright] Wire note: " + n)
    unreal.log("[GameWright] Wire {}: {} actors ({} triggers, {} locks, {} spawners, {} music zones). Play in Editor with a player "
               "pawn to run the mission.".format(w["level"], placed, sum(1 for a in actions(w) if a["class"] == "GameWrightTrigger"),
                                                 len(w.get("locks", [])), len(w.get("spawners", [])), len(w.get("music", []))))
    return placed

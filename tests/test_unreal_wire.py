"""Unreal Wire: the action list placed from wire.json (pure; the editor run is checked in a real UE 5.8)."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "unreal", "GameWright", "Content", "Python"))
sys.path.insert(0, ROOT)

import gamewright_wire as gw  # noqa: E402
from gamewright import blockout, gdd_reader, layout2d, props, wire  # noqa: E402

TEMPLATE = open(os.path.join(ROOT, "docs", "GDD_TEMPLATE.md"), encoding="utf-8").read()


def _w():
    g = gdd_reader.read(TEMPLATE)
    plan = layout2d.plan_level(g, g.levels[0])
    return wire.build(g, plan, blockout.build(plan, [props.spec_from_prop(p) for p in g.props]))


def test_actions_cover_every_wire_record():
    w = _w()
    acts = gw.actions(w)
    count = {}
    for a in acts:
        count[a["class"]] = count.get(a["class"], 0) + 1
    extra_pickups = sum(1 for p in w["pickups"] if not p["objective"])
    assert count["GameWrightMission"] == 1 and count["GameWrightAudioDirector"] == 1
    assert count["GameWrightTrigger"] == len(w["triggers"]) + extra_pickups
    assert count["GameWrightLock"] == len(w["locks"]) and count["GameWrightSpawner"] == len(w["spawners"])
    assert count["GameWrightMusicZone"] == len(w["music"]) and count["GameWrightCutsceneHook"] == len(w["cutscenes"])
    assert count["GameWrightCheckpoint"] == sum(1 for c in w["checkpoints"] if c["position"])
    assert all(a["folder"].startswith("GameWright/Blockout_research_station/Wire") for a in acts)


def test_units_and_objectives():
    w = _w()
    acts = gw.actions(w)
    m = next(a for a in acts if a["class"] == "GameWrightMission")
    assert [o["id"] for o in m["objectives"]] == [o["id"] for o in w["missions"][0]["objectives"]]
    assert m["objectives"][0]["item"] == "security_keycard"
    lock = next(a for a in acts if a["class"] == "GameWrightLock")
    l0 = w["locks"][0]
    assert lock["location"] == tuple(v * 100 for v in l0["center"]) and lock["props"]["door_extent"] == tuple(s * 50 for s in l0["size"])
    zone = next(a for a in acts if a["class"] == "GameWrightMusicZone" and a["props"]["room"] == "server_hall")
    assert zone["props"]["zone"] == "Combat" and zone["props"]["crossfade"] == wire.CROSSFADE
    sp = next(a for a in acts if a["class"] == "GameWrightSpawner" and a["id"] == "spawn_station_guard_lobby")
    assert len(sp["points"]) == 2 and sp["points"][0][0] == w["spawners"][0]["points"][0][0] * 100
    audio = next(a for a in acts if a["class"] == "GameWrightAudioDirector")
    assert ("door.unlocked", "sfx_keycard_accept") in audio["sfx"] and audio["music"] == ["Ambient", "Combat", "Tension"]

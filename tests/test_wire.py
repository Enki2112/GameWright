"""Stage 6, Wire: missions as state machines, triggers, locks, spawners, pickups, checkpoints, music, SFX, UI, save."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from gamewright import blockout, gdd_reader, layout2d, props, wire  # noqa: E402
from gamewright.__main__ import main  # noqa: E402

TEMPLATE = open(os.path.join(ROOT, "docs", "GDD_TEMPLATE.md"), encoding="utf-8").read()


def _wire(md=TEMPLATE):
    g = gdd_reader.read(md)
    plan = layout2d.plan_level(g, g.levels[0])
    data = blockout.build(plan, [props.spec_from_prop(p) for p in g.props])
    return g, plan, data, wire.build(g, plan, data)


def _inside(pt, center, size):
    return all(abs(pt[i] - center[i]) <= size[i] / 2 + 1e-6 for i in range(3))


def test_mission_is_an_ordered_state_machine_with_a_trigger_per_objective():
    _, _, _, w = _wire()
    m = w["missions"][0]
    objs = m["objectives"]
    assert [o["kind"] for o in objs] == ["collect", "reach", "interact", "escape"]
    assert m["start"] == objs[0]["id"] and [o["next"] for o in objs] == [objs[1]["id"], objs[2]["id"], objs[3]["id"], ""]
    types = {t["objective"]: t["type"] for t in w["triggers"]}
    assert types == {objs[0]["id"]: "pickup", objs[1]["id"]: "room", objs[2]["id"]: "interact", objs[3]["id"]: "exit"}
    assert m["rewards"] == ["Thermal goggles"] and not w["notes"]


def test_collect_uses_the_named_item_where_the_gdd_puts_it():
    _, plan, _, w = _wire()
    o = w["missions"][0]["objectives"][0]
    assert o["item"] == "security_keycard"
    key = next(p for p in w["pickups"] if p["item"] == "security_keycard")
    assert key["room"] == "security_office" and key["objective"] == o["id"] and o["targets"] == [key["id"]]
    r = next(r for r in plan.rooms if r.id == "security_office")
    assert r.x < key["position"][0] < r.x + r.w and r.y < key["position"][1] < r.y + r.d


def test_interact_stands_on_the_named_prop():
    _, _, data, w = _wire()
    t = next(t for t in w["triggers"] if t["type"] == "interact")
    gen = next(p for p in data["parts"] if p["kind"] == "prop" and p["prop"] == "generator")
    assert t["room"] == "generator_room" and t["center"] == gen["center"]
    assert t["size"][0] == gen["size"][0] + 2 * wire.INTERACT_REACH


def test_keycard_locks_every_door_into_the_room_it_opens():
    _, _, data, w = _wire()
    doors = [d for d in data["doors"] if d["to"] == "server_hall"]
    assert {l["door"] + l["room"] for l in w["locks"]} == {d["name"] + d["room"] for d in doors}
    assert all(l["key"] == "security_keycard" and "[[" not in l["why"] for l in w["locks"])
    assert len({l["id"] for l in w["locks"]}) == len(w["locks"])


def test_spawners_and_pickups_stay_in_their_rooms_clear_of_doors_and_props():
    _, plan, data, w = _wire()
    rooms = {r.id: r for r in plan.rooms}
    guards = [s for s in w["spawners"] if s["actor"] == "station_guard"]
    assert sorted((s["room"], s["count"]) for s in guards) == [("lobby", 2), ("server_hall", 2)]
    assert all(len(s["points"]) == s["count"] for s in w["spawners"])
    points = [(s["room"], p) for s in w["spawners"] for p in s["points"]] + [(p["room"], p["position"]) for p in w["pickups"]]
    blockers = [p for p in data["parts"] if p["kind"] in ("prop", "stair")]
    for room, p in points:
        r = rooms[room]
        assert r.x + wire.MARGIN - 1e-6 <= p[0] <= r.x + r.w - wire.MARGIN + 1e-6
        assert not any(_inside([p[0], p[1], b["center"][2]], b["center"], b["size"]) for b in blockers)
        assert all(abs(p[0] - d["center"][0]) >= wire.DOOR_CLEAR or abs(p[1] - d["center"][1]) >= wire.DOOR_CLEAR for d in data["doors"])
    assert w["companions"][0]["actor"] == "doctor_venn" and w["companions"][0]["follow"] == "player"


def test_checkpoints_music_sfx_cutscenes_ui_and_save():
    _, _, _, w = _wire()
    assert w["checkpoints"][0]["room"] == "airlock" and w["checkpoints"][0]["why"] == "start room"
    assert sum(1 for c in w["checkpoints"] if c["on"].startswith("objective.")) == 4
    zones = {m["room"]: m["zone"] for m in w["music"]}
    assert zones["server_hall"] == "Combat" and zones["lobby"] == "Tension" and zones["roof_access"] == "Ambient"
    assert all(m["crossfade"] == wire.CROSSFADE for m in w["music"])
    sfx = {s["id"]: s["event"] for s in w["sfx"]}
    assert sfx == {"footstep": "player.footstep", "keycard_accept": "door.unlocked",
                   "generator_start": "objective.restore_power_o3.complete"}
    assert w["cutscenes"][0]["event"] == "objective.restore_power_o3.complete"
    assert [u["template"] for u in w["ui"]] == ["UI_Splash", "UI_MainMenu", "UI_Settings", "UI_Pause", "UI_HUD", "UI_GameOver"]
    assert "objective.restore_power_o4.complete" in w["save"]["autosave_on"] and "inventory" in w["save"]["data"]


def test_gaps_are_notes_not_inventions():
    md = TEMPLATE.replace("- Activate the generator in the Generator Room", "- Activate the console in the Generator Room")
    md = md.replace("- Footstep: on every step, by surface", "- Alarm: when the lights flicker")
    _, _, _, w = _wire(md)
    assert any("no placed prop is named" in n for n in w["notes"])
    assert any("SFX 'Alarm'" in n for n in w["notes"])
    assert next(s for s in w["sfx"] if s["id"] == "alarm")["event"] == ""


def test_defeat_counts_the_named_enemy_spawners():
    md = TEMPLATE.replace("- Reach the Server Hall", "- Defeat the station guards in the Server Hall")
    _, _, _, w = _wire(md)
    o = next(o for o in w["missions"][0]["objectives"] if o["kind"] == "defeat")
    assert o["targets"] == ["spawn_station_guard_server_hall"] and o["count"] == 2
    t = next(t for t in w["triggers"] if t["type"] == "defeat")
    assert t["spawners"] == o["targets"] and t["count"] == 2


def test_cli_writes_wire_json(tmp_path, capsys):
    out = tmp_path / "out"
    gdd = tmp_path / "gdd.md"
    gdd.write_text(TEMPLATE, encoding="utf-8")
    assert main([str(gdd), "--out", str(out)]) in (0, None)
    assert main(["wire", str(out)]) == 1                                 # not approved yet
    plan_path = out / "research_station.plan.json"
    d = json.loads(plan_path.read_text(encoding="utf-8"))
    d["approved"] = True
    plan_path.write_text(json.dumps(d), encoding="utf-8")
    assert main(["wire", str(out)]) == 0
    w = json.loads((out / "research_station.wire.json").read_text(encoding="utf-8"))
    assert w["schema"] == wire.SCHEMA and w["missions"][0]["id"] == "restore_power"

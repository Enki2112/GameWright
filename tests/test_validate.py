"""Stage 7, Validate: the bot plays the mission on the room graph; soft-locks, placement, nav and budget checks."""
import copy
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from gamewright import blockout, gdd_reader, layout2d, props, validate, wire  # noqa: E402
from gamewright.__main__ import main  # noqa: E402

TEMPLATE = open(os.path.join(ROOT, "docs", "GDD_TEMPLATE.md"), encoding="utf-8").read()


def _level():
    g = gdd_reader.read(TEMPLATE)
    plan = layout2d.plan_level(g, g.levels[0])
    data = blockout.build(plan, [props.spec_from_prop(p) for p in g.props])
    return g, plan, data, wire.build(g, plan, data)


def _ids(v, severity="error"):
    return [c["id"] for c in v["checks"] if c["severity"] == severity]


def test_template_level_is_playable_and_the_route_visits_keys_before_locks():
    _, plan, data, w = _level()
    v = validate.build(plan, data, w)
    assert v["ok"] and not _ids(v) and not _ids(v, "warning")
    assert v["summary"]["completed"] == v["summary"]["objectives"] == 4
    rooms = [r["room"] for r in v["route"]]
    assert rooms == ["security_office", "server_hall", "generator_room", "roof_access"]
    assert [r["action"] for r in v["route"]] == ["take", "walk", "interact", "walk"]
    escape = v["route"][-1]
    assert escape["rooms"][0] == "generator_room" and escape["rooms"][-1] == "roof_access"
    # stairs contribute both ends, so the bot climbs them; the last waypoint is upstairs
    assert escape["legs"][-1]["waypoints"][-1][2] > 3.0
    key_leg = v["route"][0]["legs"][0]
    key = next(p for p in w["pickups"] if p["item"] == "security_keycard")
    assert key_leg["goal"] == key["position"]
    bot = v["bot"]
    assert [b["objective"] for b in bot] == [r["objective"] for r in v["route"]]
    assert all(len(b["points"]) % 3 == 0 and b["points"] for b in bot) and bot[0]["points"][-3:] == key["position"]


def test_key_behind_its_own_lock_is_a_soft_lock_with_a_fix():
    _, plan, data, w = _level()
    w = copy.deepcopy(w)
    hall = next(r for r in plan.rooms if r.id == "server_hall")
    key = next(p for p in w["pickups"] if p["item"] == "security_keycard")
    key["room"], key["position"] = "server_hall", [hall.cx, hall.cy, 0.0]
    v = validate.build(plan, data, w)
    assert not v["ok"] and "mission.locked_out" in _ids(v)
    c = next(c for c in v["checks"] if c["id"] == "mission.locked_out")
    assert "security_keycard" in c["message"] and "Server Hall" in c["message"] and c["fix"]
    assert v["route"][0]["ok"] is False and v["bot"] == []


def test_lock_whose_key_is_never_placed():
    _, plan, data, w = _level()
    w = copy.deepcopy(w)
    w["pickups"] = [p for p in w["pickups"] if p["item"] != "security_keycard"]
    w["missions"][0]["objectives"][0]["targets"] = []
    v = validate.build(plan, data, w)
    assert "mission.key_missing" in _ids(v)


def test_one_way_link_that_strands_the_player():
    _, plan, data, w = _level()
    data = copy.deepcopy(data)
    links = data["nav"]["links"]
    data["nav"]["links"] = [l for l in links if (l["room"], l["to"]) != ("security_office", "lobby")]
    for l in data["nav"]["links"]:
        if (l["room"], l["to"]) == ("lobby", "security_office"):
            l["one_way"] = True
    v = validate.build(plan, data, w)
    assert "mission.one_way" in _ids(v)


def test_objective_with_nothing_to_complete_it_and_defeat_without_enemies():
    _, plan, data, w = _level()
    w = copy.deepcopy(w)
    o = w["missions"][0]["objectives"][2]
    o["trigger"] = ""
    w["triggers"] = [t for t in w["triggers"] if t["objective"] != o["id"]]
    v = validate.build(plan, data, w)
    assert "mission.no_trigger" in _ids(v)
    w = copy.deepcopy(_level()[3])
    t = next(t for t in w["triggers"] if t["type"] == "room")
    t["type"], t["spawners"] = "defeat", []
    assert "mission.no_enemies" in _ids(validate.build(plan, data, w))


def test_placement_and_narrow_doors():
    _, plan, data, w = _level()
    w = copy.deepcopy(w)
    w["pickups"][1]["position"] = [999.0, 999.0, 0.0]
    w["spawners"][0]["points"][0] = [999.0, 999.0, 0.0]
    data = copy.deepcopy(data)
    data["nav"]["agent"]["radius"] = 0.9
    v = validate.build(plan, data, w)
    ids = _ids(v)
    assert "place.pickup" in ids and "place.spawn" in ids and "nav.narrow" in ids


def test_stale_wire_is_flagged():
    _, plan, data, w = _level()
    w = dict(w, signature="old")
    assert "data.wire_stale" in _ids(validate.build(plan, data, w), "warning")


def test_budgets_per_platform_with_overrides():
    _, plan, data, w = _level()
    v = validate.build(plan, data, w, platforms=["mobile", "pc"])
    assert set(v["budgets"]) == {"mobile", "pc"}
    assert v["budgets"]["mobile"]["lights"]["ok"] is False and v["budgets"]["pc"]["lights"]["ok"]
    assert "budget.lights" in _ids(v, "warning") and v["ok"]     # budgets warn; they do not make a level unplayable
    v = validate.build(plan, data, w, platforms=["mobile"], budgets={"mobile": {"lights": 100, "shadow_lights": 100}})
    assert v["budgets"]["mobile"]["lights"]["ok"] and v["budgets"]["mobile"]["lights"]["limit"] == 100
    assert "budget.platform" in _ids(validate.build(plan, data, w), "info")


def test_platforms_from_the_gdd_overview():
    assert validate.platforms_of({"platform": "PC (Steam), PS5 and Android"}) == ["pc", "console", "mobile"]
    assert validate.platforms_of({"platforms": "WebGL"}) == ["webgl"]
    assert validate.platforms_of({}) == []


def test_cli_writes_report_and_fails_on_errors(tmp_path):
    out = str(tmp_path)
    gdd = tmp_path / "gdd.md"
    gdd.write_text(TEMPLATE, encoding="utf-8")
    assert main([str(gdd), "--out", out]) == 0
    plan_path = os.path.join(out, "research_station.plan.json")
    plan = layout2d.Plan.load(plan_path)
    plan.approved = True
    plan.save(plan_path)
    assert main([str(gdd), "--out", out]) == 0          # writes blockout.json for approved plans
    assert main(["validate", out]) == 1                   # no wire.json yet
    assert main(["wire", out]) == 0
    assert main(["validate", out]) == 0
    v = json.load(open(os.path.join(out, "research_station.validate.json"), encoding="utf-8"))
    assert v["ok"] and v["schema"] == validate.SCHEMA
    md = open(os.path.join(out, "research_station.validate.md"), encoding="utf-8").read()
    assert "Playable" in md and "| 4 | Escape through the Roof Access" in md
    w_path = os.path.join(out, "research_station.wire.json")
    w = json.load(open(w_path, encoding="utf-8"))
    w["pickups"] = [p for p in w["pickups"] if p["item"] != "security_keycard"]
    json.dump(w, open(w_path, "w", encoding="utf-8"))
    assert main(["validate", out]) == 1

"""Blockout lighting and VFX: placed from plan facts, inside the rooms, clear of walls and stairs."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from gamewright import atmosphere, blockout, gdd_reader, layout2d, templates  # noqa: E402

TEMPLATE = open(os.path.join(ROOT, "docs", "GDD_TEMPLATE.md"), encoding="utf-8").read()
SHORT = TEMPLATE.replace("Stairwell (4 x 6 m", "Stairwell (4 x 5 m")


def _build(md):
    g = gdd_reader.read(md)
    plan = layout2d.plan_level(g, g.levels[0])
    return plan, blockout.build(plan)


def _inside(pt, p, tol=1e-6):
    return all(abs(pt[i] - p["center"][i]) < p["size"][i] / 2 - tol for i in range(3))


def test_moods_come_from_plan_facts():
    plan, data = _build(TEMPLATE)
    moods = {k: v["mood"] for k, v in data["atmosphere"]["moods"].items()}
    assert moods["lobby"] == "tension" and moods["server_hall"] == "combat" and moods["roof_access"] == "outdoor"
    assert moods["security_office"] == "neutral"
    assert all(v["why"] for v in data["atmosphere"]["moods"].values())


@pytest.mark.parametrize("md", [TEMPLATE, SHORT], ids=["straight", "switchback"])
def test_every_indoor_room_is_lit_from_inside_below_its_ceiling(md):
    plan, data = _build(md)
    lights = data["atmosphere"]["lights"]
    solids = [p for p in data["parts"] if p["kind"] in ("wall", "lintel", "stair", "floor")]
    for r in plan.rooms:
        mine = [l for l in lights if l["room"] == r.id]
        if r.kind == "outdoor":
            assert not mine
            continue
        assert mine, r.name
        assert sum(l["shadows"] for l in mine) == 1
        top = r.floor * blockout.FLOOR_HEIGHT + atmosphere.ceiling(plan, r)
        for l in mine:
            x, y, z = l["position"]
            assert r.x < x < r.x + r.w and r.y < y < r.y + r.d and r.floor * blockout.FLOOR_HEIGHT < z < top, (r.name, l)
            assert not any(_inside(l["position"], p) for p in solids), (r.name, l)


def test_bigger_rooms_get_more_lights_and_corridors_are_lit():
    plan, data = _build(TEMPLATE)
    lights = data["atmosphere"]["lights"]
    count = lambda rid: sum(1 for l in lights if l["room"] == rid)
    assert count("server_hall") > count("security_office")       # 18 x 12 m vs 6 x 5 m
    for c in plan.corridors:
        assert count("Corridor_%s_%s" % (c.a, c.b)) >= 1


def test_stairwell_lights_stay_under_the_floor_above():
    plan, data = _build(TEMPLATE)
    sw = plan.room("stairwell")                                    # 7 m tall, but the roof sits over it at 3.6 m
    assert atmosphere.ceiling(plan, sw) < blockout.FLOOR_HEIGHT
    assert all(l["position"][2] < blockout.FLOOR_HEIGHT for l in data["atmosphere"]["lights"] if l["room"] == "stairwell")


def test_vfx_mark_start_goal_objectives_and_moods():
    plan, data = _build(TEMPLATE)
    vfx = {(v["kind"], v["room"]) for v in data["atmosphere"]["vfx"]}
    assert ("spawn_glow", "airlock") in vfx and ("objective_beacon", "roof_access") in vfx
    assert {("objective_marker_1", "security_office"), ("objective_marker_2", "server_hall"),
            ("objective_marker_3", "generator_room")} <= vfx
    assert ("dust_motes", "lobby") in vfx and ("embers", "server_hall") in vfx and ("wind_dust", "roof_access") in vfx
    for v in data["atmosphere"]["vfx"]:
        r = plan.room(v["room"])
        assert r.x <= v["position"][0] <= r.x + r.w and r.y <= v["position"][1] <= r.y + r.d


def test_boss_arena_gets_red_light_and_ground_fog_and_no_sun_indoors():
    g = gdd_reader.read("## Levels\n" + templates.generate("arena", 6, 3))
    plan = layout2d.plan_level(g, g.levels[0])
    a = blockout.build(plan)["atmosphere"]
    assert a["moods"]["arena"]["mood"] == "boss"
    assert any(l["room"] == "arena" and l["color"] == atmosphere.MOODS["boss"]["color"] for l in a["lights"])
    assert {"ground_fog", "embers"} <= {v["kind"] for v in a["vfx"] if v["room"] == "arena"}
    assert a["sun"] is None


def test_outdoor_level_gets_a_sun():
    plan, data = _build(TEMPLATE)
    assert data["atmosphere"]["sun"] and data["atmosphere"]["sun"]["pitch"] < 0

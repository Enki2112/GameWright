"""Unreal Validate: the bot legs and the summary built from validate.json (pure; the editor run is checked in UE 5.8)."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "unreal", "GameWright", "Content", "Python"))
sys.path.insert(0, ROOT)

import gamewright_validate as gv  # noqa: E402
from gamewright import blockout, gdd_reader, layout2d, props, validate, wire  # noqa: E402

TEMPLATE = open(os.path.join(ROOT, "docs", "GDD_TEMPLATE.md"), encoding="utf-8").read()


def _v():
    g = gdd_reader.read(TEMPLATE)
    plan = layout2d.plan_level(g, g.levels[0])
    data = blockout.build(plan, [props.spec_from_prop(p) for p in g.props])
    return validate.build(plan, data, wire.build(g, plan, data))


def test_legs_are_in_centimetres_and_end_at_the_goal():
    v = _v()
    legs = gv.legs(v)
    assert [l["objective"] for l in legs] == [r["objective"] for r in v["route"]]
    key = v["route"][0]["legs"][-1]["goal"]
    assert legs[0]["points"][-1] == tuple(c * 100 for c in key) and legs[0]["action"] == "take"
    climb = legs[-1]["points"]
    assert climb[-1][2] > 300                        # the roof is upstairs


def test_summary_reports_nav_problems_and_findings():
    v = _v()
    assert "playable on paper" in gv.summary(v, []) and "every leg" in gv.summary(v, [])
    assert "not checked" in gv.summary(v, None)
    v["checks"].append({"id": "x", "severity": "error", "message": "boom", "fix": ""})
    text = gv.summary(v, ["\"Reach\": no full path"])
    assert "- error: boom" in text and "1 leg(s) have no full path" in text


def test_paths():
    assert gv.data_path("a/b/lvl.plan.json") == "a/b/lvl.validate.json"
    assert gv.report_path("a/b/lvl.plan.json") == "a/b/lvl.playtest.json"

"""Procedural level templates: every generated level must pass lint, plan and blockout without errors."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from gamewright import blockout, gdd_lint, gdd_reader, layout2d, templates  # noqa: E402
from gamewright.__main__ import main  # noqa: E402

CASES = [(k, seed, rooms) for k in templates.KINDS for seed in (1, 2, 3, 7, 42) for rooms in (4, 6, 9)]


def _spec(level_md):
    return gdd_reader.read("## Levels\n" + level_md)


@pytest.mark.parametrize("kind,seed,rooms", CASES)
def test_template_levels_pass_lint_plan_and_blockout(kind, seed, rooms):
    md = templates.generate(kind, rooms=rooms, seed=seed, floors=3)
    g = _spec(md)
    assert len(g.levels) == 1
    L = g.levels[0]
    lint_errors = [f for f in gdd_lint.lint(g) if f["severity"] == "error"]
    assert not lint_errors, lint_errors
    assert not any("size_missing" in r.tags for r in L.rooms)
    assert sum("start" in r.tags for r in L.rooms) == 1 and sum("goal" in r.tags for r in L.rooms) == 1
    plan = layout2d.plan_level(g, L)
    errors = [c for c in plan.checks if c["severity"] == "error"]
    assert not errors, (md, errors)
    data = blockout.build(plan)
    assert data["warnings"] == [], (md, data["warnings"])
    assert len({r.id for r in L.rooms}) == len(L.rooms)   # unique names


def test_same_seed_same_level_and_seeds_differ():
    assert templates.generate("hub", 6, 3) == templates.generate("hub", 6, 3)
    assert templates.generate("hub", 6, 3) != templates.generate("hub", 6, 4)


def test_tower_has_one_flight_per_storey():
    g = _spec(templates.generate("tower", rooms=8, seed=5, floors=4))
    plan = layout2d.plan_level(g, g.levels[0])
    assert {r.floor for r in plan.rooms} == {0, 1, 2, 3}
    assert len(plan.stairs) == 3
    assert sum(p["name"].endswith("_01") for p in blockout.build(plan)["parts"] if p["kind"] == "stair") == 3


def test_unknown_template_is_rejected():
    with pytest.raises(ValueError):
        templates.generate("maze")


def test_insert_level_goes_inside_the_levels_section():
    md = "# Game\n\n## Levels\n### Level: Old\n- A (6 x 6 m, start, exit)\n\n## Missions\n### Mission: M\n- Reach A\n"
    out = templates.insert_level(md, templates.generate("loop", 4, 1, "New Wing"))
    assert out.index("### Level: New Wing") < out.index("## Missions")
    g = gdd_reader.read(out)
    assert [L.name for L in g.levels] == ["Old", "New Wing"] and g.missions
    fresh = templates.insert_level("# Game\n", templates.generate("hub", 4, 1))
    assert "## Levels" in fresh and gdd_reader.read(fresh).levels


def test_cli_template_into_gdd(tmp_path, capsys):
    gdd = tmp_path / "game.md"
    gdd.write_text("# Game\n\n## Overview\n- Genre: shooter\n", encoding="utf-8")
    assert main(["template", "arena", "--rooms", "7", "--seed", "9", "--name", "Pit", "--into", str(gdd)]) == 0
    g = gdd_reader.read(gdd.read_text(encoding="utf-8"))
    assert g.levels[0].name == "Pit" and g.genre == "shooter"
    assert main(["template", "tower", "--floors", "2"]) == 0
    assert "### Level: Tower 1" in capsys.readouterr().out

import ast
import glob
import json
import re
import os
import sys
import xml.dom.minidom

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from gamewright import gdd_reader, gdd_lint, layout2d, gamespec  # noqa: E402
from gamewright.__main__ import main  # noqa: E402

TEMPLATE = open(os.path.join(ROOT, "docs", "GDD_TEMPLATE.md"), encoding="utf-8").read()


def test_read_template():
    g = gdd_reader.read(TEMPLATE)
    assert g.title == "Signal Lost" and "stealth" in g.genre
    L = g.levels[0]
    assert L.name == "Research Station" and len(L.rooms) == 7 and L.concept_images
    lobby = g.room(L, "Lobby")
    assert lobby.size_m == [14.0, 10.0] and lobby.height_m == 4.0 and set(lobby.connects) >= {"security_office", "server_hall", "stairwell"}
    assert "start" in g.room(L, "Airlock").tags and "goal" in g.room(L, "Roof Access").tags
    assert g.room(L, "Roof Access").floor == 1 and g.room(L, "Roof Access").kind == "outdoor"
    m = g.missions[0]
    assert m.level == "research_station" and [o.kind for o in m.objectives] == ["collect", "reach", "interact", "escape"]
    assert m.rewards == ["Thermal goggles"]
    assert any(a.role == "player" and "hack" in a.abilities for a in g.actors)
    assert {u.kind for u in g.ui} >= {"splash", "main_menu", "settings", "pause", "hud", "game_over"}
    assert g.room(L, "Server Hall").music == "Combat"
    assert {"third_person", "stealth", "shooter"} <= set(g.needs)
    assert gdd_lint.lint(g) == []


def test_lint_flags_gaps():
    g = gdd_reader.read("# X\n## Levels\n### Level: Yard\n- Shed connects to Barn\n## Missions\n### Mission: Go (level: Nowhere)\n")
    msgs = " ".join(i["message"] for i in gdd_lint.lint(g))
    for frag in ("No genre", "No size", "unknown room 'barn'", "No objectives", "unknown level", "No player"):
        assert frag in msgs, frag


def test_plan_layout_and_checks():
    g = gdd_reader.read(TEMPLATE)
    L = g.levels[0]
    p = layout2d.plan_level(g, L)
    floor0 = [r for r in p.rooms if r.floor == 0]
    for i, a in enumerate(floor0):
        for b in floor0[i + 1:]:
            assert not a.overlaps(b), (a.name, b.name)
    assert p.path[0] == "airlock" and p.path[-1] == "roof_access"
    assert [o[1] for o in p.objectives] == ["security_office", "server_hall", "generator_room", "roof_access"]
    assert not [c for c in p.checks if c["severity"] == "error"]
    assert p.stairs == [("roof_access", "stairwell")]
    svg = layout2d.render_svg(p, g, "t")
    xml.dom.minidom.parseString(svg)
    assert "GOAL" in svg and "Music: Combat" in svg
    xml.dom.minidom.parseString(layout2d.render_elevation(p, "t"))


def test_plan_detects_problems():
    g = gdd_reader.read("# X\n## Overview\n- Genre: shooter\n- Camera: tps\n## Levels\n### Level: L\n"
                        "- A (6 x 6 m, start) connects to B\n- B (2 x 2 m, height 2 m) connects to A\n- C (5 x 5 m)\n")
    p = layout2d.plan_level(g, g.levels[0])
    text = " ".join(c["message"] for c in p.checks)
    assert "C cannot be reached" in text and "ceiling" in text and "tight" in text


def test_plan_roundtrip_and_merge(tmp_path):
    g = gdd_reader.read(TEMPLATE)
    p = layout2d.plan_level(g, g.levels[0])
    q = layout2d.Plan.load(p.save(str(tmp_path / "p.json")))
    assert q.path == p.path and len(q.rooms) == len(p.rooms)
    g.levels[0].rooms[0].size_m = [9, 9]
    g.levels[0].rooms[0].locked = True
    new = gdd_reader.read(TEMPLATE)
    merged = gamespec.merge(g, new)
    assert merged.levels[0].rooms[0].size_m == [9, 9]
    g2 = gamespec.GameSpec.load(merged.save(str(tmp_path / "s.json")))
    assert g2.levels[0].rooms[0].locked


def test_cli_end_to_end(tmp_path):
    proj = tmp_path / "U"
    for d in ("Assets/Blaze AI", "ProjectSettings", "Packages"):
        (proj / d).mkdir(parents=True)
    (proj / "Packages/manifest.json").write_text('{"dependencies":{}}')
    gdd = tmp_path / "gdd.md"
    gdd.write_text(TEMPLATE, encoding="utf-8")
    out = tmp_path / "out"
    assert main([str(gdd), "--out", str(out), "--project", str(proj)]) == 0
    spec = json.loads((out / "gamespec.json").read_text())
    assert spec["systems"]["engine"] == "unity" and spec["systems"]["ai"] == ["blaze_ai"]
    assert spec["systems"]["controller"] == "atpc"
    for f in ("gdd_lint.md", "systems.md", "research_station.plan.json", "research_station.plan.svg", "research_station.elevation.svg"):
        assert (out / f).is_file(), f
    assert main([str(gdd), "--out", str(out)]) == 0  # re-run keeps going


def test_engine_files_parse():
    for f in glob.glob(os.path.join(ROOT, "unreal", "**", "*.py"), recursive=True):
        ast.parse(open(f, encoding="utf-8").read(), f)
    for f in glob.glob(os.path.join(ROOT, "**", "*.uplugin"), recursive=True) + \
            glob.glob(os.path.join(ROOT, "unity", "**", "*.json"), recursive=True) + \
            glob.glob(os.path.join(ROOT, "unity", "**", "*.asmdef"), recursive=True):
        json.load(open(f, encoding="utf-8"))
    for f in glob.glob(os.path.join(ROOT, "unity", "**", "*.cs"), recursive=True):
        src = open(f, encoding="utf-8").read()
        # ignore braces inside string/char literals and comments
        code = re.sub(r'@"(?:[^"]|"")*"|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])\'|//[^\n]*|/\*.*?\*/', "", src, flags=re.S)
        assert code.count("{") == code.count("}"), f
        assert code.count("(") == code.count(")"), f


def test_cutscenes_prefs_appendix():
    g = gdd_reader.read(TEMPLATE)
    assert g.preferences == {"platform": "PC", "engine": "Unity 6 URP", "controller": "ATPC", "ai": "Blaze AI"}
    c = g.cutscenes[0]
    assert c.id == "c01_power_restored" and c.level == "research_station"
    assert c.participants == ["Mara Kade", "Doctor Venn"] and c.boards == ["boards/c01_power_restored.pdf"]
    assert c.exit.startswith("player control")
    assert len(g.sfx) == 3  # cutscene bullets did not leak into SFX
    assert gdd_lint.lint(g) == []
    g2 = gdd_reader.read("# X\n## Cutscenes\n### Cutscene: Intro (level: Nope)\n- Participants: A\n## Appendix\n- Room (3 x 3 m)\n")
    msgs = " ".join(i["message"] for i in gdd_lint.lint(g2))
    assert "No trigger" in msgs and "unknown level 'nope'" in msgs and not g2.levels


def test_mission_heading_label_is_stripped():
    g = gdd_reader.read("## Missions\n### Mission: Restore Power (level: Lab)\n- Reach the Lab\n### Quest - Find Ada\n- Talk to Ada\n")
    assert [(m.id, m.name) for m in g.missions] == [("restore_power", "Restore Power"), ("find_ada", "Find Ada")]
    assert g.missions[0].level == "lab"

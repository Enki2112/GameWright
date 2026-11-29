"""Re-running the CLI must not throw away review work, and the browser planner must stay in step with Python."""
import json
import os
import shutil
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from gamewright import gdd_reader, gdd_lint, layout2d  # noqa: E402
from gamewright.__main__ import main  # noqa: E402

TEMPLATE = open(os.path.join(ROOT, "docs", "GDD_TEMPLATE.md"), encoding="utf-8").read()
NODE = shutil.which("node")


def _run(tmp_path, gdd_text):
    gdd = tmp_path / "gdd.md"
    gdd.write_text(gdd_text, encoding="utf-8")
    out = tmp_path / "out"
    assert main([str(gdd), "--out", str(out)]) == 0
    return out / "research_station.plan.json"


def _review(plan_path, move=("generator_room", 3.5, 40.0), minify=True):
    """What a person does: move a room, approve, save (minified, as another tool might)."""
    d = json.loads(plan_path.read_text(encoding="utf-8"))
    for r in d["rooms"]:
        if r["id"] == move[0]:
            r["x"], r["y"], r["locked"] = move[1], move[2], True
    d["metrics"]["corridor_w"] = 3.0
    d["approved"] = True
    plan_path.write_text(json.dumps(d, separators=(",", ":")) if minify else json.dumps(d, indent=2), encoding="utf-8")


def _room(plan_path, rid):
    return next(r for r in json.loads(plan_path.read_text(encoding="utf-8"))["rooms"] if r["id"] == rid)


def test_rerun_keeps_locked_rooms_metrics_and_approval(tmp_path):
    plan_path = _run(tmp_path, TEMPLATE)
    _review(plan_path)
    _run(tmp_path, TEMPLATE)
    d = json.loads(plan_path.read_text(encoding="utf-8"))
    g = _room(plan_path, "generator_room")
    assert (g["x"], g["y"], g["locked"]) == (3.5, 40.0, True)
    assert d["metrics"]["corridor_w"] == 3.0
    assert d["approved"] is True
    assert '"approved": true' in plan_path.read_text(encoding="utf-8")


def test_rerun_after_gdd_change_drops_approval_but_keeps_locks(tmp_path):
    plan_path = _run(tmp_path, TEMPLATE)
    _review(plan_path)
    _run(tmp_path, TEMPLATE.replace("Lobby (14 x 10 m", "Lobby (16 x 10 m"))
    d = json.loads(plan_path.read_text(encoding="utf-8"))
    assert d["approved"] is False
    assert _room(plan_path, "generator_room")["locked"] is True
    assert _room(plan_path, "lobby")["w"] == 16.0


def test_unapproved_plan_stays_draft_and_unlocked_rooms_relayout(tmp_path):
    plan_path = _run(tmp_path, TEMPLATE)
    before = _room(plan_path, "lobby")
    _run(tmp_path, TEMPLATE)
    assert json.loads(plan_path.read_text(encoding="utf-8"))["approved"] is False
    assert _room(plan_path, "lobby") == before


def test_fingerprint_ignores_checks_but_not_geometry():
    g = gdd_reader.read(TEMPLATE)
    a = layout2d.plan_level(g, g.levels[0])
    b = layout2d.plan_level(g, g.levels[0])
    b.checks = []
    assert layout2d.fingerprint(a) == layout2d.fingerprint(b)
    b.rooms[0].x += 0.5
    assert layout2d.fingerprint(a) != layout2d.fingerprint(b)


# ---------------------------------------------------------------- browser planner parity

def _js(code):
    core = os.path.join(ROOT, "web", "src", "core.js").replace("\\", "/")
    res = subprocess.run([NODE, "-e", "const GW=require(%s);%s" % (json.dumps(core), code)],
                         input=TEMPLATE.encode("utf-8"), capture_output=True, timeout=60)  # bytes: no CRLF translation on Windows
    assert res.returncode == 0, res.stderr.decode("utf-8", "replace")
    return json.loads(res.stdout.decode("utf-8"))


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_web_core_matches_python():
    out = _js("const md=require('fs').readFileSync(0,'utf8');const g=GW.read(md);g.flags=GW.lint(g);"
              "const p=JSON.parse(GW.planJson(GW.planLevel(g,g.levels[0])));delete g.systems;"
              "process.stdout.write(JSON.stringify({spec:g,plan:p}))")
    g = gdd_reader.read(TEMPLATE)
    g.flags = gdd_lint.lint(g)
    spec = g.to_dict()
    spec.pop("systems")
    plan = json.loads(layout2d.plan_level(g, g.levels[0]).to_json())
    norm = lambda o: json.loads(json.dumps(o), parse_float=lambda v: round(float(v), 6))
    for key in spec:
        assert norm(out["spec"][key]) == norm(spec[key]), "GameSpec field differs: " + key
    for key in plan:
        assert norm(out["plan"][key]) == norm(plan[key]), "Plan field differs: " + key


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_web_export_survives_cli_rerun(tmp_path):
    """Approve in the browser planner, save the JSON, re-run the CLI: still approved, moves kept."""
    exported = _js("const md=require('fs').readFileSync(0,'utf8');const g=GW.read(md);"
                   "const p=GW.planLevel(g,g.levels[0],{},{security_office:{x:20,y:-14}});p.approved=true;"
                   "process.stdout.write(GW.planJson(p))")
    out = tmp_path / "out"
    out.mkdir()
    (out / "research_station.plan.json").write_text(json.dumps(exported, indent=2), encoding="utf-8")
    plan_path = _run(tmp_path, TEMPLATE)
    d = json.loads(plan_path.read_text(encoding="utf-8"))
    s = _room(plan_path, "security_office")
    assert d["approved"] is True and (s["x"], s["y"], s["locked"]) == (20, -14, True)


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_web_templates_match_python():
    from gamewright import templates
    cases = [(k, rooms, seed, floors, scale) for k in templates.KINDS for rooms in (3, 6, 10) for seed in (1, 9, 123456789)
             for floors in (2, 4) for scale in (0.7, 1.0, 1.5)]
    js = _js("const cases=%s;process.stdout.write(JSON.stringify(cases.map(c=>GW.generateLevel(c[0],c[1],c[2],'',c[3],c[4]))))" % json.dumps(cases))
    for case, text in zip(cases, js):
        assert text == templates.generate(case[0], case[1], case[2], "", case[3], case[4]), case
    md = TEMPLATE
    lvl = templates.generate("loop", 5, 3, "Extra")
    js_md = _js("process.stdout.write(JSON.stringify(GW.insertLevel(require('fs').readFileSync(0,'utf8'), %s)))" % json.dumps(lvl))
    assert js_md == templates.insert_level(md, lvl)

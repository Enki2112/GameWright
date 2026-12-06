"""Stage 5, Dress: tagged catalog, modular tiling, prop swaps, clutter clear of doors and stairs, the report."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from gamewright import blockout, dress, gdd_reader, layout2d, props  # noqa: E402
from gamewright.__main__ import main  # noqa: E402

TEMPLATE = open(os.path.join(ROOT, "docs", "GDD_TEMPLATE.md"), encoding="utf-8").read()
CATALOG = {"assets": [
    {"id": "SM_Wall_2m", "role": "wall", "size": [2, 0.2, 3]},
    {"id": "SM_Floor_2m", "role": "floor", "size": [2, 2, 0.2]},
    {"id": "SM_Crate", "role": "prop:supply_crate", "unity": "Assets/Kit/SM_Crate.prefab", "unreal": "/Game/Kit/SM_Crate"},
    {"id": "SM_Box", "role": "clutter", "size": [0.5, 0.5, 0.5]},
    {"id": "SM_Mystery"},
]}


def _level():
    g = gdd_reader.read(TEMPLATE)
    plan = layout2d.plan_level(g, g.levels[0])
    return plan, blockout.build(plan, [props.spec_from_prop(p) for p in g.props])


def _catalog(tmp_path, raw=CATALOG):
    path = tmp_path / "dress_catalog.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    return dress.load_catalog(str(path))


def test_catalog_needs_roles_and_reads_trimforge_manifests(tmp_path):
    (tmp_path / "Kit").mkdir()
    (tmp_path / "dress_catalog.json").write_text(json.dumps(CATALOG), encoding="utf-8")
    (tmp_path / "Kit" / "Stair.trimforge.json").write_text(json.dumps(
        {"asset": "SM_Stair", "dims_cm": [120, 28, 18], "gamewright": {"role": "stair"}}), encoding="utf-8")
    (tmp_path / "Kit" / "Rock.trimforge.json").write_text(json.dumps({"asset": "SM_Rock", "dims_cm": [50, 50, 40]}), encoding="utf-8")
    cat = dress.load_catalog(str(tmp_path))
    roles = {a["id"]: a["role"] for a in cat["assets"]}
    assert roles["SM_Stair"] == "stair" and "SM_Mystery" not in roles and "SM_Rock" not in roles
    assert next(a for a in cat["assets"] if a["id"] == "SM_Stair")["size"] == [1.2, 0.28, 0.18]
    assert set(cat["untagged"]) == {"SM_Mystery", "SM_Rock"}


def test_walls_tile_to_the_module_and_cover_the_box(tmp_path):
    plan, data = _level()
    d = dress.build(plan, data, _catalog(tmp_path))
    wall = next(p for p in data["parts"] if p["kind"] == "wall" and p["size"][0] > 10)
    pieces = [i for i in d["instances"] if i["group"] == wall["group"] and i["part"] == wall["name"]]
    assert len(pieces) == round(wall["size"][0] / 2)
    assert abs(sum(i["size"][0] for i in pieces) - wall["size"][0]) < 1e-3
    assert all(i["yaw"] == 0 and i["size"][2] == wall["size"][2] for i in pieces)
    side = next(p for p in data["parts"] if p["kind"] == "wall" and p["size"][1] > p["size"][0])
    s = next(i for i in d["instances"] if i["part"] == side["name"] and i["group"] == side["group"])
    assert s["yaw"] == 90 and s["local_size"][0] == s["size"][1]      # local width runs along the wall


def test_floor_grid_and_lintels_fall_back_to_wall(tmp_path):
    plan, data = _level()
    d = dress.build(plan, data, _catalog(tmp_path))
    lobby = next(p for p in data["parts"] if p["kind"] == "floor" and p["group"] == "lobby")
    tiles = [i for i in d["instances"] if i["group"] == "lobby" and i["part"] == lobby["name"]]
    assert len(tiles) == 7 * 5
    lintel = next(i for i in d["instances"] if i["role"] == "lintel")
    assert lintel["asset"]["id"] == "SM_Wall_2m"


def test_untagged_parts_keep_their_blockout_box(tmp_path):
    plan, data = _level()
    d = dress.build(plan, data, _catalog(tmp_path))
    hidden = {(h["group"], h["part"]) for h in d["hidden"]}
    kept = {(k["group"], k["part"]) for k in d["kept"]}
    assert not hidden & kept
    stairs = [p for p in data["parts"] if p["kind"] == "stair"]
    assert all((p["group"], p["name"]) in kept for p in stairs)
    racks = [k for k in d["kept"] if k["role"] == "prop:server_rack"]
    assert racks and "no 'prop:server_rack' asset" in racks[0]["why"]
    crates = [i for i in d["instances"] if i["role"] == "prop:supply_crate"]
    assert crates and crates[0]["asset"]["unreal"] == "/Game/Kit/SM_Crate"
    md = dress.report_md(d)
    assert "`stair`: 20 part(s)" in md and "SM_Mystery" in md


def test_clutter_stays_clear_of_doors_stairs_and_props(tmp_path):
    plan, data = _level()
    d = dress.build(plan, data, _catalog(tmp_path))
    clutter = [i for i in d["instances"] if i["role"] == "clutter"]
    assert clutter

    def rect(c, s, pad=0.0):
        return (c[0] - s[0] / 2 - pad, c[1] - s[1] / 2 - pad, c[0] + s[0] / 2 + pad, c[1] + s[1] / 2 + pad)

    def hit(a, b):
        return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]

    blockers = [rect(p["center"], p["size"]) for p in data["parts"] if p["kind"] in ("stair", "prop")]
    doors = [rect(dr["center"], dr["size"], props.APPROACH) for dr in data["doors"]]
    for c in clutter:
        r = rect(c["center"], c["size"])
        assert not any(hit(r, b) for b in blockers) and not any(hit(r, b) for b in doors), c["id"]
    rooms = {r.id: r for r in plan.rooms}
    for c in clutter:
        room = rooms[c["group"]]
        assert room.x <= c["center"][0] <= room.x + room.w and room.y <= c["center"][1] <= room.y + room.d


def test_dress_is_deterministic(tmp_path):
    plan, data = _level()
    cat = _catalog(tmp_path, dict(CATALOG, assets=CATALOG["assets"] + [{"id": "SM_Wall_B", "role": "wall", "size": [2, 0.2, 3]}]))
    a, b = dress.build(plan, data, cat), dress.build(plan, data, cat)
    assert a == b
    walls = {(i["group"], i["asset"]["id"]) for i in a["instances"] if i["role"] == "wall"}
    by_room = {}
    for g, aid in walls:
        by_room.setdefault(g, set()).add(aid)
    assert all(len(v) == 1 for v in by_room.values())          # one wall piece per room


def test_cli_requires_an_approved_plan(tmp_path, capsys):
    plan, data = _level()
    out = tmp_path / "out"
    out.mkdir()
    plan.approved = False
    plan.save(str(out / "research_station.plan.json"))
    (out / "research_station.blockout.json").write_text(json.dumps(data), encoding="utf-8")
    (tmp_path / "cat.json").write_text(json.dumps(CATALOG), encoding="utf-8")
    assert main(["dress", str(out), "--catalog", str(tmp_path / "cat.json")]) == 1
    assert "not approved" in capsys.readouterr().out
    plan.approved = True
    plan.save(str(out / "research_station.plan.json"))
    assert main(["dress", str(out), "--catalog", str(tmp_path / "cat.json")]) == 0
    d = json.loads((out / "research_station.dress.json").read_text(encoding="utf-8"))
    assert d["schema"] == dress.SCHEMA and (out / "research_station.dress.md").is_file()

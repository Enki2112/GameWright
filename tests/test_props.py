"""Props: the GDD '## Props' section, lint, spec files, blockout placement and scale sheets."""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from gamewright import blockout, gdd_lint, gdd_reader, layout2d, props as P  # noqa: E402
from gamewright.__main__ import main  # noqa: E402

TEMPLATE = open(os.path.join(ROOT, "docs", "GDD_TEMPLATE.md"), encoding="utf-8").read()


def _gdd(props_md):
    head, _, rest = TEMPLATE.partition("## Props")
    return head + "## Props\n" + props_md + "\n## Music" + rest.split("## Music", 1)[1]


def _build(md):
    g = gdd_reader.read(md)
    return g, blockout.build(layout2d.plan_level(g, g.levels[0]), [P.spec_from_prop(p) for p in g.props])


def test_props_section_reads_size_role_place_rooms_and_concept():
    g = gdd_reader.read(_gdd(
        "- Crate: 120 x 120 x 100 cm, cover, [[Lobby]] x3, [[Server Hall]], concept: refs/crate.png\n"
        "- Wall lamp: 0.3 x 0.2 x 0.4 m, decor, [[Lobby]]\n"
        "- Tall shelf: 1 x 0.4 x 2.2 m, cover, corner, [[Generator Room]] x2\n"
        "- Desk: [[Security Office]]\n"))
    crate, lamp, shelf, desk = g.props
    assert crate.size_m == [1.2, 1.2, 1.0] and crate.role == "low_cover" and crate.concept == "refs/crate.png"
    assert crate.rooms == [{"room": "lobby", "count": 3}, {"room": "server_hall", "count": 1}]
    assert lamp.role == "decor" and lamp.place == ""          # 'Wall' in the name does not make it a wall prop
    assert shelf.role == "full_cover" and shelf.place == "corner"
    assert desk.size_m == [] and desk.rooms == [{"room": "security_office", "count": 1}]


def test_props_lint_flags_missing_size_unknown_rooms_fit_and_role_heights():
    g = gdd_reader.read(_gdd(
        "- Desk: [[Security Office]]\n"
        "- Statue: 1 x 1 x 3.5 m, [[Generator Room]]\n"
        "- Barge: 12 x 9 x 1 m, [[Security Office]]\n"
        "- Sandbag: 1 x 0.5 x 0.5 m, low cover, [[Lobby]]\n"
        "- Pillar: 1 x 1 x 1.5 m, full cover, [[Lobby]]\n"
        "- Ledge: 2 x 1 x 0.9 m, walkable, [[Lobby]]\n"
        "- Ghost: 1 x 1 x 1 m, [[Nowhere]]\n"
        "- Loose: 1 x 1 x 1 m\n"))
    msgs = {(f["where"], f["severity"], f["message"].split(":")[0].split(" (")[0]) for f in gdd_lint.lint(g) if f["where"].startswith("Prop")}
    assert ("Prop Desk", "warn", "No size") in msgs
    assert ("Prop Statue", "error", "3.5 m tall") in msgs
    assert any(w == "Prop Barge" and s == "error" and "footprint" in m for w, s, m in msgs)
    assert any(w == "Prop Sandbag" and m.startswith("Low cover") for w, s, m in msgs)
    assert any(w == "Prop Pillar" and m.startswith("Full cover") for w, s, m in msgs)
    assert any(w == "Prop Ledge" and s == "info" for w, s, m in msgs)
    assert ("Prop Ghost", "error", "Placed in unknown room 'nowhere'.") in msgs
    assert any(w == "Prop Loose" and s == "info" for w, s, m in msgs)


def _rects(parts, kind, group=None):
    return [(p["center"][0] - p["size"][0] / 2, p["center"][1] - p["size"][1] / 2, p["center"][0] + p["size"][0] / 2,
             p["center"][1] + p["size"][1] / 2) for p in parts if p["kind"] == kind and (group is None or p["group"] == group)]


def test_sample_props_are_all_placed_inside_their_rooms_clear_of_doors_stairs_and_each_other():
    g, data = _build(TEMPLATE)
    assert not data["warnings"], data["warnings"]
    assert all(s["placed"] == s["wanted"] for s in data["props"]) and sum(s["placed"] for s in data["props"]) == 17
    plan = layout2d.plan_level(g, g.levels[0])
    props = [p for p in data["parts"] if p["kind"] == "prop"]
    for p in props:
        r = plan.room(p["group"])
        (x, y, z), (sx, sy, sz) = p["center"], p["size"]
        assert r.x <= x - sx / 2 and x + sx / 2 <= r.x + r.w and r.y <= y - sy / 2 and y + sy / 2 <= r.y + r.d
        assert abs((z - sz / 2) - r.floor * blockout.FLOOR_HEIGHT) < 1e-6           # on the floor
        assert {p["prop"], p["role"], p["facing"]} and p["facing"] in "NSEW"
    boxes = _rects(data["parts"], "prop")
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            assert not P._overlaps(boxes[i], boxes[j]), (props[i]["name"], props[j]["name"])
    radius = data["nav"]["agent"]["radius"]
    for l in data["nav"]["links"]:   # every door / stair foot keeps a capsule of room
        for b in boxes:
            sx_, sy_ = l["start"][0], l["start"][1]
            assert not (b[0] - radius < sx_ < b[2] + radius and b[1] - radius < sy_ < b[3] + radius), l["name"]
    stairs = _rects(data["parts"], "stair")
    assert not any(P._overlaps(b, s) for b in boxes for s in stairs)


def test_props_that_do_not_fit_are_reported_not_squeezed():
    _g, data = _build(_gdd("- Filing cabinet: 0.5 x 0.6 x 1.3 m, against wall, [[Security Office]] x40\n"
                          "- Crate: 1.2 x 1.2 x 1 m, low cover, [[Security Office]] x10\n"))
    placed = {s["id"]: s for s in data["props"]}
    assert placed["filing_cabinet"]["placed"] < 40 and placed["crate"]["placed"] < 10
    assert any("placed" in w and "Filing cabinet" in w for w in data["warnings"])
    assert any("placed" in w and "Crate" in w for w in data["warnings"])


def test_spec_files_keep_measured_sizes_locked_files_and_tool_fields(tmp_path):
    gdd = tmp_path / "gdd.md"
    gdd.write_text(TEMPLATE, encoding="utf-8")
    out = tmp_path / "out"
    assert main([str(gdd), "--out", str(out)]) == 0
    rack = out / "props" / "server_rack.spec.json"
    d = json.loads(rack.read_text(encoding="utf-8"))
    assert d["schema"] == P.SCHEMA and d["size_m"] == [0.6, 1.0, 2.0] and d["authority"] == "gdd" and d["pivot"] == "base_center"
    d.update(size_m=[0.6, 1.1, 2.1], authority="measured", scale_sheet="server_rack.scale_sheet.png")
    rack.write_text(json.dumps(d), encoding="utf-8")
    desk = out / "props" / "security_desk.spec.json"
    dd = json.loads(desk.read_text(encoding="utf-8"))
    dd.update(locked=True, role="decor")
    desk.write_text(json.dumps(dd), encoding="utf-8")
    assert main([str(gdd), "--out", str(out)]) == 0
    d2 = json.loads(rack.read_text(encoding="utf-8"))
    assert d2["size_m"] == [0.6, 1.1, 2.1] and d2["authority"] == "measured" and d2["scale_sheet"] == "server_rack.scale_sheet.png"
    assert json.loads(desk.read_text(encoding="utf-8"))["role"] == "decor"
    assert "Server rack: the GDD says 0.6 x 1 x 2 m" in (out / "gdd_lint.md").read_text(encoding="utf-8")
    data = json.loads((out / "research_station.blockout.json").read_text(encoding="utf-8"))
    racks = [p for p in data["parts"] if p.get("prop") == "server_rack"]
    assert racks and all(abs(p["size"][2] - 2.1) < 1e-9 and sorted(p["size"][:2]) == [0.6, 1.1] for p in racks)


def test_scale_sheets_concept_strip_and_lineup(tmp_path):
    pytest.importorskip("PIL")
    from PIL import Image, ImageDraw
    from gamewright import scale_sheet
    concept = tmp_path / "crate.png"
    im = Image.new("RGB", (400, 300), (120, 120, 120))
    ImageDraw.Draw(im).rectangle([100, 100, 300, 250], fill=(40, 30, 20))     # 200 x 150 object: 4:3
    im.save(concept)
    folder = tmp_path / "props"
    a = dict(P.spec_from_prop(type("X", (), dict(id="crate", name="Crate", size_m=[1.2, 0.8, 0.9], role="low_cover", place="",
                                                       rooms=[{"room": "lobby", "count": 2}], concept="../crate.png", notes=""))))
    b = dict(a, id="tall", name="Tall", size_m=[0.6, 0.5, 2.0], role="full_cover", concept="")
    P.save(a, str(folder / "crate.spec.json"))
    P.save(b, str(folder / "tall.spec.json"))
    assert main(["scale-sheet", str(folder)]) == 0
    for n in ("crate.scale_sheet.png", "crate.concept_sized.png", "tall.scale_sheet.png", "props_lineup.png"):
        assert (folder / n).is_file(), n
    assert Image.open(folder / "crate.scale_sheet.png").size == (1920, 1080)
    assert not (folder / "tall.concept_sized.png").exists()
    assert P.load(str(folder / "crate.spec.json"))["scale_sheet"] == "crate.scale_sheet.png"


def test_scale_sheet_front_view_matching_proportions_has_no_note(tmp_path):
    pytest.importorskip("PIL")
    from PIL import Image, ImageDraw
    from gamewright import scale_sheet
    concept = tmp_path / "front.png"
    im = Image.new("RGB", (500, 500), (120, 120, 120))
    ImageDraw.Draw(im).rectangle([100, 175, 400, 400], fill=(40, 30, 20))     # 300 x 225: 4:3, like 1.2 x 0.9
    im.save(concept)
    spec = dict(schema=P.SCHEMA, id="c", name="C", size_m=[1.2, 0.8, 0.9], role="low_cover",
                concept=str(concept), _base=str(tmp_path))
    _p, notes = scale_sheet.sheet(spec, str(tmp_path / "s.png"), front=True)
    assert notes == []
    spec["size_m"] = [2.4, 0.8, 0.9]
    _p, notes = scale_sheet.sheet(spec, str(tmp_path / "s2.png"), front=True)
    assert len(notes) == 1 and "1.33:1" in notes[0] and "2.67:1" in notes[0]

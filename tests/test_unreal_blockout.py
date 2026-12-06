"""Unreal blockout script, without the editor: the pure helpers against the Python blockout, and the build flow
against a stand-in `unreal` module that records what would be spawned."""
import importlib.util
import json
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from gamewright import blockout  # noqa: E402
from gamewright.__main__ import main  # noqa: E402

TEMPLATE = open(os.path.join(ROOT, "docs", "GDD_TEMPLATE.md"), encoding="utf-8").read()
SCRIPT = os.path.join(ROOT, "unreal", "GameWright", "Content", "Python", "gamewright_blockout.py")


def _module():
    spec = importlib.util.spec_from_file_location("gamewright_blockout_ue", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _project(tmp_path, approve=True):
    gdd = tmp_path / "gdd.md"
    gdd.write_text(TEMPLATE, encoding="utf-8")
    out = tmp_path / "Proj" / "GameWright"
    assert main([str(gdd), "--out", str(out)]) == 0
    plan_path = out / "research_station.plan.json"
    if approve:
        d = json.loads(plan_path.read_text(encoding="utf-8"))
        d["approved"] = True
        plan_path.write_text(json.dumps(d), encoding="utf-8")   # minified, as another tool might save it
    return plan_path


def test_signature_matches_python_blockout(tmp_path):
    ue = _module()
    plan_path = _project(tmp_path)
    data = json.loads((plan_path.parent / "research_station.blockout.json").read_text(encoding="utf-8"))
    assert ue.signature(json.loads(plan_path.read_text(encoding="utf-8"))) == data["signature"]


def test_load_job_refuses_unapproved_missing_and_stale(tmp_path):
    ue = _module()
    plan_path = _project(tmp_path, approve=False)
    assert "not approved" in ue.load_job(str(plan_path))[2]
    plan_path = _project(tmp_path)
    plan, data, why = ue.load_job(str(plan_path))
    assert why is None and data["parts"]
    d = json.loads(plan_path.read_text(encoding="utf-8"))
    d["rooms"][0]["x"] += 1.0                                       # moved after the CLI ran
    plan_path.write_text(json.dumps(d), encoding="utf-8")
    assert "different version" in ue.load_job(str(plan_path))[2]
    os.remove(plan_path.parent / "research_station.blockout.json")
    assert "No research_station.blockout.json" in ue.load_job(str(plan_path))[2]


def test_actions_cover_every_part_door_and_start_in_centimetres(tmp_path):
    ue = _module()
    plan, data, _ = ue.load_job(str(_project(tmp_path)))
    acts = ue.actions(plan, data)
    boxes = [a for a in acts if a["type"] == "box"]
    assert len(boxes) == len(data["parts"])
    assert sum(a["type"] == "door" for a in acts) == len(data["doors"])
    assert [a["type"] for a in acts].count("start") == 1
    p, a = data["parts"][0], boxes[0]
    assert a["location"] == tuple(v * 100 for v in p["center"]) and a["scale"] == tuple(p["size"])
    assert all(a["folder"].startswith("GameWright/Blockout_research_station/") for a in boxes)
    assert any(a["kind"] == "stair" and a["folder"].endswith("/Stairwell") for a in boxes)
    door = next(a for a in acts if a["type"] == "door")
    assert door["label"].startswith("Door_to_") and all(e > 0 for e in door["extent"])


# ---------------------------------------------------------------- build flow against a stand-in editor

class _Vec:
    def __init__(self, *v):
        self.v = v


class _Actor:
    def __init__(self, world, kind, loc):
        self.kind, self.loc, self.label, self.folder, self.scale, self.material, self.extent = kind, loc.v, "", "", None, None, None
        self.static_mesh_component = types.SimpleNamespace(set_material=lambda i, m: setattr(self, "material", m))
        self.light = {}
        comp = types.SimpleNamespace(set_intensity=lambda v: self.light.__setitem__("intensity", v),
                                     set_light_color=lambda c: self.light.__setitem__("color", c),
                                     set_attenuation_radius=lambda v: self.light.__setitem__("radius", v),
                                     set_cast_shadows=lambda v: self.light.__setitem__("shadows", v),
                                     set_fog_density=lambda v: self.light.__setitem__("fog", v))
        self.point_light_component = self.light_component = self.component = comp
        self.niagara_component = types.SimpleNamespace(set_asset=lambda a: self.light.__setitem__("asset", a))
        self.rotation = None
        world.append(self)

    def set_actor_rotation(self, r, sweep):
        self.rotation = r

    def set_actor_label(self, s):
        self.label = s

    def set_folder_path(self, s):
        self.folder = s

    def get_folder_path(self):
        return self.folder

    def set_actor_scale3d(self, v):
        self.scale = v.v

    def set_editor_property(self, k, v):
        setattr(self, "prop_" + k, v)

    def get_editor_property(self, k):
        if not hasattr(self, "struct_" + k):
            setattr(self, "struct_" + k, _Struct())
        return getattr(self, "struct_" + k)

    def get_component_by_class(self, cls):
        return types.SimpleNamespace(set_box_extent=lambda v: setattr(self, "extent", v.v))


class _Struct:
    def __init__(self):
        self.props = {}

    def set_editor_property(self, k, v):
        self.props[k] = v


class _Link:
    def __init__(self):
        self.props = {}

    def set_editor_property(self, k, v):
        self.props[k] = v.v if isinstance(v, _Vec) else v


class _Recast:
    def __init__(self):
        self.props = {}

    def set_editor_property(self, k, v):
        self.props[k] = v

    def get_folder_path(self):
        return ""


class _Path:
    unreachable = set()

    def __init__(self, goal):
        self.goal = goal

    def is_valid(self):
        return True

    def is_partial(self):
        return self.goal in _Path.unreachable


def _fake_unreal(answer="YES"):
    world, log = [], {"dialogs": [], "warnings": [], "transactions": 0, "destroyed": 0, "console": [], "paths": []}

    class Subsystem:
        def spawn_actor_from_object(self, obj, loc):
            return _Actor(world, "mesh", loc)

        def spawn_actor_from_class(self, cls, loc):
            return _Actor(world, cls, loc)

        def get_all_level_actors(self):
            return list(world)

        def destroy_actors(self, actors):
            for a in actors:
                world.remove(a)
                log["destroyed"] += 1

    class Transaction:
        def __init__(self, name):
            log["transactions"] += 1

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    sub = Subsystem()
    u = types.SimpleNamespace(
        Vector=_Vec, LinearColor=lambda *c: c, EditorActorSubsystem=object, TriggerBox="TriggerBox", PlayerStart="PlayerStart",
        BoxComponent=object, ScopedEditorTransaction=Transaction,
        get_editor_subsystem=lambda cls: sub,
        load_asset=lambda p: "asset:" + p,
        AppMsgType=types.SimpleNamespace(OK="OK", YES_NO="YES_NO"), AppReturnType=types.SimpleNamespace(YES="YES", NO="NO"),
        EditorDialog=types.SimpleNamespace(show_message=lambda t, m, k: log["dialogs"].append(m) or answer),
        log=lambda m: None, log_warning=lambda m: log["warnings"].append(m),
        AssetToolsHelpers=types.SimpleNamespace(get_asset_tools=lambda: types.SimpleNamespace(create_asset=lambda *a: "mi:" + a[0])),
        EditorAssetLibrary=types.SimpleNamespace(does_asset_exist=lambda p: False, save_loaded_asset=lambda a: True),
        MaterialEditingLibrary=types.SimpleNamespace(set_material_instance_parent=lambda *a: None,
                                                     set_material_instance_vector_parameter_value=lambda *a: True),
        MaterialInstanceConstant=object, MaterialInstanceConstantFactoryNew=lambda: None,
        NavMeshBoundsVolume="NavMeshBoundsVolume", RecastNavMesh=_Recast, UnrealEditorSubsystem=object,
        NavLinkProxy="NavLinkProxy", NavigationLink=_Link, NavLinkDirection=types.SimpleNamespace(BOTH_WAYS="both"),
        PointLight="PointLight", DirectionalLight="DirectionalLight", SkyLight="SkyLight", SkyAtmosphere="SkyAtmosphere",
        ExponentialHeightFog="ExponentialHeightFog", NiagaraActor="NiagaraActor", Rotator=lambda *r: r,
        PostProcessVolume="PostProcessVolume", AudioVolume="AudioVolume", AmbientSound="AmbientSound", Vector4=lambda *v: v,
        SystemLibrary=types.SimpleNamespace(execute_console_command=lambda w, c: log["console"].append(c)),
        NavigationSystemV1=types.SimpleNamespace(find_path_to_location_synchronously=lambda w, a, b: log["paths"].append(b.v) or _Path(b.v)),
        Paths=types.SimpleNamespace(project_dir=lambda: "", convert_relative_path_to_full=lambda p: log.get("project", p)),
    )
    sub.get_editor_world = lambda: "world"
    return u, world, log


def test_build_spawns_everything_in_one_transaction_and_replaces_on_rebuild(tmp_path):
    ue = _module()
    plan_path = str(_project(tmp_path))
    ue.unreal, world, log = _fake_unreal()
    assert ue.build(plan_path) == 7
    plan, data, _ = ue.load_job(plan_path)
    extra = len(ue.atmosphere_actions(plan, data)) + 1               # + SkyAtmosphere beside the sky light
    assert len(world) == len(data["parts"]) + len(data["doors"]) + 2 + len(data["nav"]["links"]) + extra and log["transactions"] == 1
    walls = [a for a in world if a.label.endswith("Wall_N_1")]
    assert walls and walls[0].material == "mi:MI_Blockout_Wall" and walls[0].scale
    assert sum(1 for a in world if a.kind == "TriggerBox" and a.extent) == len(data["doors"])
    assert sum(a.kind == "PlayerStart" for a in world) == 1
    before = len(world)
    assert ue.build(plan_path) == 7                      # rebuild: asks, removes the old actors, builds again
    assert len(world) == before and log["destroyed"] == before and any("Replace them?" in m for m in log["dialogs"])


def test_build_keeps_existing_blockout_when_replace_is_declined(tmp_path):
    ue = _module()
    plan_path = str(_project(tmp_path))
    ue.unreal, world, log = _fake_unreal(answer="NO")
    ue.build(plan_path)          # first build: nothing to replace, no question
    n = len(world)
    assert ue.build(plan_path) == 0 and len(world) == n and log["destroyed"] == 0


def test_build_reports_why_it_did_not_build(tmp_path):
    ue = _module()
    plan_path = str(_project(tmp_path, approve=False))
    ue.unreal, world, log = _fake_unreal()
    assert ue.build(plan_path) == 0 and not world and "not approved" in log["dialogs"][0]


def test_build_bounds_volume_matches_capsule_and_rebuilds_navigation(tmp_path):
    ue = _module()
    plan_path = str(_project(tmp_path))
    ue.unreal, world, log = _fake_unreal()
    recast = _Recast()
    world.append(recast)
    ue.build(plan_path)
    vol = next(a for a in world if getattr(a, "kind", None) == "NavMeshBoundsVolume")
    plan, data, _ = ue.load_job(plan_path)
    (lo, hi) = data["nav"]["bounds"]
    assert vol.folder == "GameWright/Blockout_research_station" and vol.label == "NavMeshBounds"
    assert all(abs(s - (b - a) * 100 / 200) < 1e-9 for s, a, b in zip(vol.scale, lo, hi))
    assert recast.props == {"agent_radius": 42.0, "agent_height": 192.0, "agent_max_slope": 45.0, "agent_max_step_height": 45.0}
    assert log["console"] == ["RebuildNavigation"]


def test_check_navigation_reports_unreachable_rooms(tmp_path):
    ue = _module()
    plan_path = _project(tmp_path)
    ue.unreal, world, log = _fake_unreal()
    log["project"] = str(plan_path.parent.parent)   # the project folder; the script looks in <project>/GameWright
    plan, data, _ = ue.load_job(str(plan_path))
    _, rooms = ue.nav_targets(plan, data)
    _Path.unreachable = {dict(rooms)["Roof Access"]}
    try:
        lines = ue.check_navigation()
    finally:
        _Path.unreachable = set()
    assert lines == ["research_station: 6 of 7 rooms reachable from Airlock (not: Roof Access)"]
    assert len(log["paths"]) == 7 and any("Roof Access" in m for m in log["dialogs"])


def test_build_adds_a_two_way_link_proxy_per_door_and_stair(tmp_path):
    ue = _module()
    plan_path = str(_project(tmp_path))
    ue.unreal, world, log = _fake_unreal()
    ue.build(plan_path)
    plan, data, _ = ue.load_job(plan_path)
    proxies = [a for a in world if getattr(a, "kind", None) == "NavLinkProxy"]
    assert proxies and len(proxies) == len(data["nav"]["links"])
    for a, l in zip(proxies, data["nav"]["links"]):
        (link,) = a.prop_point_links
        assert link.props["direction"] == "both"
        start = tuple(m + d for m, d in zip(a.loc, link.props["left"]))
        end = tuple(m + d for m, d in zip(a.loc, link.props["right"]))
        assert all(abs(p - q * 100) < 1e-6 for p, q in zip(start, l["start"]))
        assert all(abs(p - q * 100) < 1e-6 for p, q in zip(end, l["end"]))
        assert a.folder.endswith("/NavMesh Links") and a.label == "NavLink_" + l["name"]


def test_build_lights_rooms_and_places_vfx_placeholders(tmp_path):
    ue = _module()
    plan_path = str(_project(tmp_path))
    ue.unreal, world, log = _fake_unreal()
    ue.build(plan_path)
    plan, data, _ = ue.load_job(plan_path)
    points = [a for a in world if getattr(a, "kind", None) == "PointLight"]
    assert len(points) == len(data["atmosphere"]["lights"])
    hall = [a for a in points if a.label.startswith("Server Hall")]
    combat = tuple(next(l["color"] for l in data["atmosphere"]["lights"] if l["room"] == "server_hall"))
    assert hall and all(a.light["color"][:3] == combat for a in hall)          # Server Hall is in the Combat zone
    assert sum(1 for a in points if a.light["shadows"]) == sum(1 for l in data["atmosphere"]["lights"] if l["shadows"])
    sun = next(a for a in world if getattr(a, "kind", None) == "DirectionalLight")
    assert sun.rotation[1] < 0
    assert any(getattr(a, "kind", None) == "ExponentialHeightFog" for a in world)
    vfx = [a for a in world if getattr(a, "kind", None) == "NiagaraActor"]
    assert len(vfx) == len(data["atmosphere"]["vfx"]) and all(a.folder.endswith("/VFX") for a in vfx)
    assert any("Niagara system" in w and "NS_ObjectiveBeacon" in w for w in log["warnings"])
    marker = next(x for x in ue.atmosphere_actions(plan, data) if x["type"] == "vfx" and "Security Office" in x["label"])
    assert marker["asset"].endswith("NS_ObjectiveMarker")


def test_build_grades_rooms_and_adds_audio_volumes(tmp_path):
    ue = _module()
    plan_path = str(_project(tmp_path))
    ue.unreal, world, log = _fake_unreal()
    ue.build(plan_path)
    plan, data, _ = ue.load_job(plan_path)
    atm = data["atmosphere"]
    pp = [a for a in world if getattr(a, "kind", None) == "PostProcessVolume"]
    assert len(pp) == len(atm["post"]["volumes"]) + 1
    glob_ = next(a for a in pp if a.label.startswith("PostProcess Global"))
    assert glob_.prop_unbound is True and glob_.scale is None
    lobby = next(a for a in pp if a.label.startswith("PostProcess Lobby"))
    vol = next(v for v in atm["post"]["volumes"] if v["room"] == "lobby")
    assert lobby.prop_unbound is False and lobby.prop_blend_radius == vol["blend"] * 100
    assert lobby.scale == tuple(x * 100 / 200 for x in vol["size"])
    st = lobby.struct_settings.props
    assert st["override_auto_exposure_bias"] is True and st["auto_exposure_bias"] == vol["settings"]["exposure"]
    assert st["color_saturation"][0] == vol["settings"]["saturation"]
    audio = [a for a in world if getattr(a, "kind", None) == "AudioVolume"]
    assert len(audio) == len(atm["audio"]) and all(a.folder.endswith("/Audio") for a in audio)
    assert not any(getattr(a, "kind", None) == "AmbientSound" for a in world)          # no amb_* assets in the project
    assert any("Audio assets not found" in w and "Reverb_Auditorium" in w for w in log["warnings"])

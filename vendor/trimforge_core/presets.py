"""Presets: per asset-class settings plus user-saved presets (JSON).

A preset bundles everything a batch run needs so one click configures scale,
texel density, trim conversion, baking and naming for that kind of asset.
"""
import json
import os
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional

BAKE_MAPS = ["normal", "ao", "curvature", "thickness", "position", "world_normal", "height", "id", "basecolor"]


@dataclass
class BakeSettings:
    maps: List[str] = field(default_factory=lambda: ["normal", "ao", "curvature", "id"])
    resolution: int = 2048          # 0 = derive from texel density
    samples: int = 16
    cage_extrusion_cm: float = 1.0  # ray start offset outward from the low mesh
    max_ray_distance_cm: float = 5.0
    use_cage_object: bool = True    # use <name>_cage if present
    match_by_name: bool = True      # exploded bake: body_low <- body_high only
    normal_format: str = "auto"     # auto (from engine) | OpenGL | DirectX
    antialias: int = 2              # supersample factor (bake at Nx then downsample)
    margin_px: int = 16
    id_source: str = "material"     # material | vertex_color | object
    file_format: str = "png"
    bit_depth: int = 16             # 16 for normal/height, others written 8-bit


@dataclass
class Preset:
    name: str
    asset_class: str = "prop"
    description: str = ""
    texel_density_px_per_m: float = 512.0
    min_res: int = 256
    max_res: int = 2048
    scale_axis: str = "max"          # max | x | y | z
    reference: str = ""              # core.scale.REFERENCE_CM key
    apply_transforms: bool = True
    texel_fix: bool = True
    rebake: bool = True
    convert_to_trim: bool = False
    keep_original_uvs: bool = True
    edge_strips: bool = True
    color_id_k: int = 0              # 0 = auto
    name_kind: str = "mesh"          # mesh | skeletal
    lod_tris: List[int] = field(default_factory=list)
    bake: BakeSettings = field(default_factory=BakeSettings)
    builtin: bool = False

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Preset":
        d = dict(d)
        bake = d.pop("bake", {}) or {}
        p = cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})
        p.bake = BakeSettings(**{k: v for k, v in bake.items() if k in BakeSettings.__dataclass_fields__})
        return p


def _p(name, cls, desc, td, max_res, trim, maps, lods, **kw):
    b = BakeSettings(maps=list(maps), **kw.pop("bake", {}))
    return Preset(name=name, asset_class=cls, description=desc, texel_density_px_per_m=td, max_res=max_res,
                  convert_to_trim=trim, lod_tris=list(lods), bake=b, builtin=True, **kw)


BUILTIN: Dict[str, Preset] = {p.name: p for p in [
    _p("Hero Prop", "prop", "Close-up props: unique textures, full bake set.", 1024, 4096, False,
       ["normal", "ao", "curvature", "thickness", "id"], [20000, 10000, 5000]),
    _p("Standard Prop", "prop", "Everyday props at third-person distance.", 512, 2048, False,
       ["normal", "ao", "curvature", "id"], [8000, 4000, 1500]),
    _p("Background Prop", "prop", "Far props: low density, trim-sheet friendly.", 256, 1024, True,
       ["normal", "ao"], [2000, 800]),
    _p("Modular Kit", "modular", "Walls, floors, pipes: convert to shared trim sheets.", 512, 2048, True,
       ["normal", "ao", "curvature"], [3000, 1500], reference=""),
    _p("Weapon (FPS)", "weapon", "First-person weapons: highest density, DirectX/OpenGL per engine.", 1024, 4096, False,
       ["normal", "ao", "curvature", "thickness", "id", "position"], [30000, 15000, 6000],
       bake={"cage_extrusion_cm": 0.3, "max_ray_distance_cm": 1.5}),
    _p("Weapon (TPS)", "weapon", "Third-person / pickup weapons.", 512, 2048, False,
       ["normal", "ao", "curvature", "id"], [12000, 6000, 2500],
       bake={"cage_extrusion_cm": 0.3, "max_ray_distance_cm": 1.5}),
    _p("Character", "character", "Characters: skeletal naming, no trim conversion.", 1024, 4096, False,
       ["normal", "ao", "curvature", "thickness", "id"], [60000, 30000, 15000], name_kind="skeletal",
       reference="human_adult", scale_axis="z"),
    _p("Vehicle", "vehicle", "Cars and drivables: hull trims + unique details.", 512, 4096, True,
       ["normal", "ao", "curvature", "id"], [60000, 25000, 8000], reference="car_midsize", scale_axis="x"),
    _p("Foliage / Organic", "foliage", "Rocks, trees, organics: unique UVs, no trim.", 512, 2048, False,
       ["normal", "ao", "height"], [6000, 2500, 800]),
]}


def user_preset_dir() -> str:
    d = os.environ.get("TRIMFORGE_PRESETS") or os.path.join(os.path.expanduser("~"), "Documents", "TrimForge", "presets")
    os.makedirs(d, exist_ok=True)
    return d


def list_presets(extra_dir: str = "") -> Dict[str, Preset]:
    out = dict(BUILTIN)
    for d in filter(None, [user_preset_dir(), extra_dir]):
        if not os.path.isdir(d):
            continue
        for fn in sorted(os.listdir(d)):
            if fn.endswith(".tfpreset.json"):
                try:
                    with open(os.path.join(d, fn), "r", encoding="utf-8") as f:
                        p = Preset.from_dict(json.load(f))
                    p.builtin = False
                    out[p.name] = p
                except (OSError, ValueError, TypeError):
                    continue
    return out


def save_preset(p: Preset, folder: str = "") -> str:
    folder = folder or user_preset_dir()
    safe = "".join(c if c.isalnum() or c in "-_ " else "_" for c in p.name).strip().replace(" ", "_")
    path = os.path.join(folder, safe + ".tfpreset.json")
    d = p.to_dict()
    d["builtin"] = False
    with open(path, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=2)
    return path


def delete_preset(name: str, folder: str = "") -> bool:
    folder = folder or user_preset_dir()
    for fn in os.listdir(folder):
        if fn.endswith(".tfpreset.json"):
            path = os.path.join(folder, fn)
            try:
                with open(path, "r", encoding="utf-8") as f:
                    if json.load(f).get("name") == name:
                        os.remove(path)
                        return True
            except (OSError, ValueError):
                continue
    return False


def suggest_preset(name: str, dims_cm=None) -> str:
    """Guess a preset from an asset name and size."""
    n = name.lower()
    rules = [("Character", ["char", "body", "npc", "human", "creature", "sk_"]),
             ("Weapon (TPS)", ["gun", "rifle", "pistol", "sword", "blade", "weapon", "smg", "shotgun"]),
             ("Vehicle", ["car", "truck", "vehicle", "tank", "jeep", "bike"]),
             ("Modular Kit", ["wall", "floor", "pipe", "beam", "panel", "modular", "corner", "trim"]),
             ("Foliage / Organic", ["rock", "tree", "bush", "cliff", "stone", "plant", "log"])]
    for preset, words in rules:
        if any(w in n for w in words):
            return preset
    if dims_cm is not None and max(dims_cm) > 500:
        return "Background Prop"
    return "Standard Prop"


def engine_normal_format(engine: str, fmt: str = "auto") -> str:
    if fmt != "auto":
        return fmt
    return "DirectX" if engine == "unreal" else "OpenGL"

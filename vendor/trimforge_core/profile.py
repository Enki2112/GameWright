"""Project profile: the single source of truth for units, texel density and
trim sheet settings. Stored as JSON next to the project (trimforge_profile.json).
"""
import json
import os
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional

PROFILE_FILENAME = "trimforge_profile.json"

ENGINE_PRESETS = {
    "unreal": {"units": "cm", "unit_to_m": 0.01, "up_axis": "Z", "forward": "X",
               "fbx_scale": 1.0, "notes": "UE is Z-up, X-forward, centimetres."},
    "unity": {"units": "m", "unit_to_m": 1.0, "up_axis": "Y", "forward": "Z",
              "fbx_scale": 1.0, "notes": "Unity is Y-up, Z-forward, metres. Apply transforms on export."},
    "godot": {"units": "m", "unit_to_m": 1.0, "up_axis": "Y", "forward": "-Z",
              "fbx_scale": 1.0, "notes": "Godot is Y-up, -Z forward, metres. Prefer glTF."},
}

# texture pixels per metre of surface
TEXEL_TIERS = {
    "first_person": 1024.0,
    "hero": 1024.0,
    "third_person": 512.0,
    "standard": 512.0,
    "distant": 256.0,
    "background": 128.0,
}


@dataclass
class TrimSettings:
    sheet_resolution: int = 2048          # square sheet, px
    texel_density_px_per_m: float = 512.0  # density the sheet is authored at
    padding_px: int = 8                    # gutter between strips
    min_strip_px: int = 32
    edge_strips: bool = True               # add bevel/edge-wear strips
    tile_blend_px: int = 32                # cross-blend width when making patches tileable


@dataclass
class ProjectProfile:
    project: str = "Untitled"
    engine: str = "unreal"                 # unreal | unity | godot
    camera: str = "third_person"           # first_person | third_person | top_down
    human_reference_cm: float = 180.0
    texel_density_px_per_m: float = 512.0
    min_texture_res: int = 256
    max_texture_res: int = 4096
    naming: Dict[str, str] = field(default_factory=lambda: {
        "mesh_prefix": "SM_", "skeletal_prefix": "SK_", "material_prefix": "M_",
        "material_instance_prefix": "MI_", "texture_prefix": "T_", "trim_prefix": "TRIM_",
        "separator": "_", "case": "Pascal"})
    trim: TrimSettings = field(default_factory=TrimSettings)
    material_library: str = ""             # path to library JSON (sbsar/spsm map)
    sbsrender_path: str = ""               # optional override
    painter_path: str = ""                 # optional override
    game_metric_overrides: Dict[str, float] = field(default_factory=dict)
    notes: List[str] = field(default_factory=list)

    # ---- derived ----
    @property
    def engine_preset(self) -> dict:
        return ENGINE_PRESETS.get(self.engine, ENGINE_PRESETS["unreal"])

    @property
    def unit_to_m(self) -> float:
        return self.engine_preset["unit_to_m"]

    @property
    def texel_density_px_per_cm(self) -> float:
        return self.texel_density_px_per_m / 100.0

    # ---- io ----
    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "ProjectProfile":
        d = dict(d)
        trim = d.pop("trim", {}) or {}
        known = {k: v for k, v in d.items() if k in cls.__dataclass_fields__}
        p = cls(**known)
        p.trim = TrimSettings(**{k: v for k, v in trim.items() if k in TrimSettings.__dataclass_fields__})
        return p

    def save(self, path: str) -> str:
        if os.path.isdir(path):
            path = os.path.join(path, PROFILE_FILENAME)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, indent=2)
        return path

    @classmethod
    def load(cls, path: str) -> "ProjectProfile":
        if os.path.isdir(path):
            path = os.path.join(path, PROFILE_FILENAME)
        with open(path, "r", encoding="utf-8") as f:
            return cls.from_dict(json.load(f))


def default_profile(engine: str = "unreal", camera: str = "third_person") -> ProjectProfile:
    td = TEXEL_TIERS.get(camera, 512.0)
    p = ProjectProfile(engine=engine, camera=camera, texel_density_px_per_m=td)
    p.trim.texel_density_px_per_m = td
    return p


def find_profile(start_dir: str) -> Optional[str]:
    """Walk up from start_dir looking for trimforge_profile.json."""
    d = os.path.abspath(start_dir)
    while True:
        cand = os.path.join(d, PROFILE_FILENAME)
        if os.path.isfile(cand):
            return cand
        parent = os.path.dirname(d)
        if parent == d:
            return None
        d = parent

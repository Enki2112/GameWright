"""Real-world scale reference and checks (mirrors the game-scale-kit table)."""
from typing import Dict, Optional, Sequence, Tuple

# name -> (height_cm, width_cm, depth_cm); typical REAL sizes. Ranges collapsed to midpoints.
REFERENCE_CM: Dict[str, Tuple[float, float, float]] = {
    "human_adult": (175, 50, 30),
    "interior_door": (203, 84, 4),
    "double_door": (225, 165, 5),
    "stair_step": (17.5, 100, 29),
    "handrail": (91, 0, 0),
    "ceiling_home": (259, 0, 0),
    "table": (75, 150, 90),
    "kitchen_counter": (91, 60, 60),
    "chair": (85, 45, 50),
    "chair_seat": (45, 45, 45),
    "container_20ft": (259, 606, 244),
    "pallet_eu": (14.4, 120, 80),
    "pallet_us": (14.4, 122, 102),
    "drum_55gal": (88, 57, 57),
    "car_midsize": (145, 470, 182),
    "pistol": (14, 20, 3),
    "smg": (25, 60, 6),
    "rifle": (25, 92, 7),
    "shotgun": (25, 112, 7),
    "ammo_can": (19, 28, 15),
    "first_aid_kit": (9, 27, 19),
    "crate_wood": (60, 80, 60),
    "barrel_wood": (90, 60, 60),
    "fire_extinguisher": (50, 18, 15),
    "traffic_cone": (70, 36, 36),
    "street_lamp": (600, 40, 40),
    "bench": (80, 180, 60),
    "low_cover": (100, 200, 50),
    "high_cover": (190, 200, 50),
}


def scale_factor_to_target(current_dims: Sequence[float], target: float, axis: str = "max") -> float:
    """Uniform factor so that the chosen axis (x|y|z|max) equals target (same units)."""
    if axis == "max":
        cur = max(current_dims)
    else:
        cur = current_dims["xyz".index(axis)]
    return target / cur if cur > 1e-9 else 1.0


def guess_reference(name: str) -> Optional[str]:
    n = name.lower()
    for key in REFERENCE_CM:
        token = key.split("_")[0]
        if key.replace("_", "") in n.replace("_", "") or (len(token) > 3 and token in n):
            return key
    return None


def check_dims(dims_cm: Sequence[float], ref_key: str, up_axis_index: int = 2) -> dict:
    """PASS/WARN/FAIL of an object's height against a reference item."""
    ref = REFERENCE_CM[ref_key]
    h = dims_cm[up_axis_index]
    target = ref[0]
    err = abs(h - target) / target if target else 0
    status = "PASS" if err <= 0.10 else ("WARN" if err <= 0.25 else "FAIL")
    return {"reference": ref_key, "height_cm": round(h, 2), "expected_cm": target,
            "error_pct": round(err * 100, 1), "status": status,
            "fix_factor": round(target / h, 5) if h else None}


def is_uniform(scale_xyz: Sequence[float], tol: float = 1e-4) -> bool:
    return max(scale_xyz) - min(scale_xyz) <= tol * max(abs(max(scale_xyz)), 1)

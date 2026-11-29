"""Assembly-aware scaling, modular grid fitting and fit-to-opening (host-agnostic math).

Members are described by world-space bounds and pivots; hosts apply the
returned transforms to their own objects.
"""
import math
from typing import Dict, List, Sequence, Tuple

Vec = Tuple[float, float, float]


def combined_bounds(bounds: Sequence[Tuple[Vec, Vec]]) -> Tuple[Vec, Vec]:
    lo = tuple(min(b[0][i] for b in bounds) for i in range(3))
    hi = tuple(max(b[1][i] for b in bounds) for i in range(3))
    return lo, hi


def ground_pivot(lo: Vec, hi: Vec) -> Vec:
    """Centre of the bottom face: assemblies stay on the ground when scaled."""
    return ((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2])


def scale_about(point: Sequence[float], pivot: Sequence[float], f) -> Vec:
    fs = f if isinstance(f, (list, tuple)) else (f, f, f)
    return tuple(pivot[i] + (point[i] - pivot[i]) * fs[i] for i in range(3))


def assembly_factor(driver_dims: Sequence[float], target_dims: Sequence[float], axis: str = "z") -> float:
    """Uniform factor that makes the driver member (e.g. the door) hit its target size."""
    i = "xyz".index(axis) if axis in "xyz" else int(max(range(3), key=lambda k: driver_dims[k]))
    return target_dims[i] / driver_dims[i] if driver_dims[i] > 1e-9 else 1.0


def grid_fit(dims: Sequence[float], grid: float, axes: str = "xy", mode: str = "nearest") -> Dict[str, object]:
    """Uniform factor so the footprint's largest axis lands on a grid multiple,
    plus the per-axis leftover (cm) that would remain off-grid."""
    idx = ["xyz".index(a) for a in axes]
    main = max(idx, key=lambda i: dims[i])
    cur = dims[main]
    if cur <= 1e-9 or grid <= 0:
        return {"factor": 1.0, "axis": "xyz"[main], "target": cur, "off_grid": {}}
    mult = cur / grid
    n = max(1, math.ceil(mult) if mode == "up" else math.floor(mult) if mode == "down" else round(mult))
    target = n * grid
    f = target / cur
    off = {}
    for i in idx:
        new = dims[i] * f
        rem = new - round(new / grid) * grid
        if abs(rem) > 0.5 and i != main:
            off["xyz"[i]] = round(rem, 2)
    return {"factor": f, "axis": "xyz"[main], "target": target, "modules": n, "off_grid": off}


def snap_value(v: float, grid: float) -> float:
    return round(v / grid) * grid if grid > 0 else v


def fit_to_opening(piece_dims: Sequence[float], opening_dims: Sequence[float], mode: str = "uniform",
                   clearance: float = 0.0, axes: str = "xz") -> Dict[str, object]:
    """Scale a window/door to fit an opening.

    axes: the two axes spanning the opening face (default width x height).
    mode 'uniform' keeps proportions (fits the tighter axis); 'stretch' matches both
    (non-uniform; textures need a rebake); 'height' / 'width' match one axis.
    """
    ia, ib = ("xyz".index(axes[0]), "xyz".index(axes[1]))
    fa = (opening_dims[ia] - clearance) / piece_dims[ia] if piece_dims[ia] > 1e-9 else 1.0
    fb = (opening_dims[ib] - clearance) / piece_dims[ib] if piece_dims[ib] > 1e-9 else 1.0
    if mode == "stretch":
        f = [1.0, 1.0, 1.0]
        f[ia], f[ib] = fa, fb
        depth = 3 - ia - ib
        f[depth] = (fa + fb) / 2  # keep depth roughly proportional
        return {"factor": tuple(f), "uniform": False, "gap": (0.0, 0.0)}
    if mode == "height":
        u = fb
    elif mode == "width":
        u = fa
    else:
        u = min(fa, fb)
    gap = (round(opening_dims[ia] - piece_dims[ia] * u, 2), round(opening_dims[ib] - piece_dims[ib] * u, 2))
    return {"factor": (u, u, u), "uniform": True, "gap": gap}


def opening_centre(lo: Vec, hi: Vec) -> Vec:
    return tuple((lo[i] + hi[i]) / 2 for i in range(3))

"""Texel density math (no numpy needed)."""
import math
from typing import Sequence, Tuple


def texel_density(surface_area_m2: float, uv_area: float, texture_res: int) -> float:
    """Current texel density in px/m.

    surface_area_m2: total 3D area of the faces (m^2)
    uv_area: total UV area of the same faces in 0-1 UV space
    texture_res: texture width (square textures assumed)
    """
    if surface_area_m2 <= 0 or uv_area <= 0:
        return 0.0
    return math.sqrt(uv_area / surface_area_m2) * texture_res


def uv_scale_for_target(surface_area_m2: float, uv_area: float, texture_res: int,
                        target_px_per_m: float) -> float:
    """Uniform UV scale factor that brings islands to the target density."""
    cur = texel_density(surface_area_m2, uv_area, texture_res)
    return target_px_per_m / cur if cur > 0 else 1.0


def pow2_ceil(x: float) -> int:
    return 1 if x <= 1 else 2 ** int(math.ceil(math.log2(x)))


def pow2_round(x: float) -> int:
    """Nearest power of two in log space."""
    return 1 if x <= 1 else 2 ** int(round(math.log2(x)))


def resolution_for_asset(surface_area_m2: float, target_px_per_m: float, uv_utilization: float = 0.7,
                         min_res: int = 256, max_res: int = 4096) -> int:
    """Texture resolution needed so the asset hits the target density.

    uv_utilization: fraction of the 0-1 square actually covered by islands after packing.
    """
    if surface_area_m2 <= 0:
        return min_res
    side_px = math.sqrt(surface_area_m2 / max(uv_utilization, 0.05)) * target_px_per_m
    return int(min(max(pow2_round(side_px), min_res), max_res))


def density_report(surface_area_m2: float, uv_area: float, texture_res: int,
                   target_px_per_m: float, tolerance: float = 0.15) -> dict:
    cur = texel_density(surface_area_m2, uv_area, texture_res)
    ratio = cur / target_px_per_m if target_px_per_m else 0
    status = "PASS" if abs(ratio - 1) <= tolerance else ("LOW" if ratio < 1 else "HIGH")
    return {"current_px_per_m": round(cur, 2), "target_px_per_m": target_px_per_m,
            "ratio": round(ratio, 3), "status": status,
            "uv_scale_to_fix": round(1 / ratio, 4) if ratio else None}


def triangle_area_3d(a: Sequence[float], b: Sequence[float], c: Sequence[float]) -> float:
    ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    cx, cy, cz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    return 0.5 * math.sqrt(cx * cx + cy * cy + cz * cz)


def triangle_area_2d(a: Tuple[float, float], b: Tuple[float, float], c: Tuple[float, float]) -> float:
    return 0.5 * abs((b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1]))

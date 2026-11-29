"""UV remapping of mesh islands onto trim strips.

Hosts supply per-island data: original UV coords, 3D vertex positions (metres)
and the island's dominant colour ID / category. The math here is host-agnostic.
"""
from typing import Dict, List, Sequence, Tuple

import numpy as np

from .trimsheet import TrimLayout, TrimStrip


def island_world_scale(uv: np.ndarray, xyz: np.ndarray, tris: np.ndarray) -> float:
    """Metres per UV unit for an island: sqrt(3D area / UV area)."""
    a3 = 0.0
    a2 = 0.0
    for t in tris:
        p0, p1, p2 = xyz[t[0]], xyz[t[1]], xyz[t[2]]
        a3 += 0.5 * np.linalg.norm(np.cross(p1 - p0, p2 - p0))
        q0, q1, q2 = uv[t[0]], uv[t[1]], uv[t[2]]
        a2 += 0.5 * abs((q1[0] - q0[0]) * (q2[1] - q0[1]) - (q2[0] - q0[0]) * (q1[1] - q0[1]))
    return float(np.sqrt(a3 / a2)) if a2 > 1e-12 else 1.0


def principal_rotation(uv: np.ndarray) -> np.ndarray:
    """2x2 rotation that aligns the island's longest axis with U."""
    c = uv - uv.mean(0)
    if len(c) < 2:
        return np.eye(2, dtype=np.float32)
    cov = c.T @ c
    vals, vecs = np.linalg.eigh(cov)
    major = vecs[:, int(np.argmax(vals))]
    ang = np.arctan2(major[1], major[0])
    ca, sa = np.cos(-ang), np.sin(-ang)
    return np.array([[ca, -sa], [sa, ca]], dtype=np.float32)


def remap_island(uv: np.ndarray, metres_per_uv: float, layout: TrimLayout, strip: TrimStrip,
                 align: bool = True, fit_v: str = "fit", u_offset: float = 0.0) -> Tuple[np.ndarray, dict]:
    """Return new UVs for the island on the given strip.

    - U is scaled to real size: 1 sheet width == layout.width_m metres, so
      texel density matches the sheet. U may exceed 0-1 (the strip tiles in U).
    - V is placed inside [strip.v0, strip.v1].
      fit_v="fit": if the island is taller than the strip, it is squashed to fit
      (warning reported); "real": keep real scale and clamp (may smear);
      "stretch": always fill the strip height (good for edge strips).
    """
    pts = uv.astype(np.float64)
    if align:
        pts = (pts - pts.mean(0)) @ principal_rotation(pts).T.astype(np.float64)
    pts = pts * metres_per_uv                     # metres
    pts -= pts.min(0)
    width_m = layout.width_m
    strip_h = strip.v1 - strip.v0
    strip_h_m = strip_h * width_m                 # sheet is square
    island_h_m = float(pts[:, 1].max()) if len(pts) else 0.0
    info = {"strip": strip.name, "island_height_m": round(island_h_m, 4),
            "strip_height_m": round(strip_h_m, 4), "v_scale": 1.0, "warning": ""}
    u = pts[:, 0] / width_m + u_offset
    if fit_v == "stretch" or (fit_v == "fit" and island_h_m > strip_h_m * 0.98):
        k = (strip_h * 0.98) / (island_h_m / width_m) if island_h_m > 0 else 1.0
        if fit_v == "fit":
            info["warning"] = "island taller than strip; V compressed x{:.2f}".format(k)
        info["v_scale"] = round(k, 4)
        v = pts[:, 1] / width_m * k
    else:
        v = np.minimum(pts[:, 1] / width_m, strip_h * 0.98)
    v = v + strip.v0 + (strip_h - v.max()) * 0.5 if len(v) else v
    out = np.stack([u, v], -1).astype(np.float32)
    return out, info


def choose_strip(layout: TrimLayout, category: str, is_edge: bool = False) -> TrimStrip:
    s = layout.strip_for(category, "edge" if is_edge else "surface")
    if s is None:
        s = layout.strip_for(category, "surface")
    if s is None:
        fam = category.split("_")[0]
        s = next((x for x in layout.strips if x.category.split("_")[0] == fam and x.kind == "surface"), None)
    return s or next(x for x in layout.strips if x.kind == "surface")


def dominant_label(labels: np.ndarray, uv: np.ndarray) -> int:
    """Colour ID under an island: majority vote of labels sampled at its UV points
    and centroid (uv in 0-1, v up; labels row 0 = top)."""
    h, w = labels.shape
    pts = np.vstack([uv, uv.mean(0, keepdims=True).repeat(3, 0)])
    xs = np.clip((pts[:, 0] % 1.0) * w, 0, w - 1).astype(int)
    ys = np.clip((1 - pts[:, 1] % 1.0) * h, 0, h - 1).astype(int)
    vals = labels[ys, xs]
    vals = vals[vals >= 0]
    if len(vals) == 0:
        return -1
    return int(np.bincount(vals).argmax())


def edge_island_heuristic(uv: np.ndarray, metres_per_uv: float, max_width_m: float = 0.08,
                          min_aspect: float = 6.0) -> bool:
    """Long thin islands (bevels, chamfers, rims) go to edge strips."""
    pts = (uv - uv.mean(0)) @ principal_rotation(uv).T
    ext = (pts.max(0) - pts.min(0)) * metres_per_uv
    if ext[1] <= 1e-6:
        return True
    return ext[1] <= max_width_m and ext[0] / ext[1] >= min_aspect

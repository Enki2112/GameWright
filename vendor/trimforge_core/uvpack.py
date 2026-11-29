"""Host-independent UV helpers: island density averaging and a shelf packer.

Used where the host's own packer isn't scriptable headlessly (3ds Max batch,
the web app). Blender keeps using its built-in packer.
"""
from typing import List, Sequence, Tuple

import numpy as np

from .uvremap import island_world_scale, principal_rotation


def average_density(islands: List[dict]) -> None:
    """islands: [{"uv": Nx2, "xyz": Nx3, "tris": Mx3}] -> rescales each island's
    uv in place so all share the same metres-per-UV."""
    mpus = [island_world_scale(i["uv"], i["xyz"], i["tris"]) for i in islands]
    target = float(np.median(mpus)) if mpus else 1.0
    for isl, m in zip(islands, mpus):
        c = isl["uv"].mean(0)
        isl["uv"] = (isl["uv"] - c) * (m / target) + c


def shelf_pack(islands: List[dict], margin: float = 0.005, rotate: bool = True) -> float:
    """Pack islands into the 0-1 square (in place). Returns the uniform scale used."""
    boxes = []
    for i, isl in enumerate(islands):
        uv = isl["uv"]
        if rotate and len(uv) > 2:
            uv = (uv - uv.mean(0)) @ principal_rotation(uv).T
        uv = uv - uv.min(0)
        w, h = uv.max(0) if len(uv) else (0.0, 0.0)
        if h > w:  # lay islands flat for better shelves
            uv = np.stack([uv[:, 1], w - uv[:, 0]], -1)
            w, h = h, w
        isl["uv"] = uv
        boxes.append((i, float(w), float(h)))
    if not boxes:
        return 1.0
    total = sum((w + margin) * (h + margin) for _, w, h in boxes)
    side = np.sqrt(total) * 1.15
    order = sorted(boxes, key=lambda b: -b[2])
    for _ in range(30):
        x = y = shelf_h = 0.0
        pos = {}
        for i, w, h in order:
            if x + w > side and x > 0:
                y += shelf_h + margin
                x, shelf_h = 0.0, 0.0
            pos[i] = (x, y)
            x += w + margin
            shelf_h = max(shelf_h, h)
        used_h = y + shelf_h
        if used_h <= side:
            break
        side *= 1.05
    scale = 1.0 / max(side, used_h)
    for i, (px, py) in pos.items():
        islands[i]["uv"] = (islands[i]["uv"] + np.array([px, py])) * scale
    return scale


def islands_from_map_faces(map_faces: Sequence[Tuple[int, int, int]]) -> List[List[int]]:
    """Union-find of triangle map faces sharing a map vertex -> lists of face indices."""
    parent = {}

    def find(x):
        r = x
        while parent.setdefault(r, r) != r:
            r = parent[r]
        while parent[x] != r:
            parent[x], x = r, parent[x]
        return r

    for a, b, c in map_faces:
        ra, rb, rc = find(a), find(b), find(c)
        parent[rb] = ra
        parent[find(rc)] = ra
    groups = {}
    for i, f in enumerate(map_faces):
        groups.setdefault(find(f[0]), []).append(i)
    return list(groups.values())

"""Where target sizes come from, in priority order:

1. sidecar   <asset>.size.json next to the mesh  {"height_cm": 90} or {"dims_cm": [w, d, h]}
2. decisions trimforge_sizes.json in the project (sizes you approved before)
3. index     the shared asset index CSV (columns: name/key, height_cm or dims_cm)
4. custom    user-added reference items (custom_references in trimforge_sizes.json)
5. builtin   scale.REFERENCE_CM guessed from the object name
Every result says where it came from, so the UI can show it.
"""
import csv
import json
import os
import re
from typing import Dict, Optional

from . import scale
from .naming import clean_name

SIZES_FILE = "trimforge_sizes.json"


def _key(name: str) -> str:
    base = re.sub(r"^(sm|sk|bp|m|mi|t)_", "", os.path.splitext(os.path.basename(name))[0], flags=re.I)
    return re.sub(r"[^a-z0-9]", "", clean_name(base).lower())


def _load(path: str) -> dict:
    if path and os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            pass
    return {"decisions": {}, "custom_references": {}}


def _norm(entry: dict) -> Optional[dict]:
    if not entry:
        return None
    if "dims_cm" in entry:
        d = [float(x) for x in entry["dims_cm"]]
        return {"dims_cm": d, "height_cm": d[2], "axis": entry.get("axis", "z")}
    if "height_cm" in entry:
        return {"dims_cm": [0, 0, float(entry["height_cm"])], "height_cm": float(entry["height_cm"]),
                "axis": entry.get("axis", "z")}
    if "length_cm" in entry:
        return {"dims_cm": [0, float(entry["length_cm"]), 0], "height_cm": 0, "axis": "y"}
    return None


def sizes_path(project_dir: str) -> str:
    return os.path.join(project_dir, SIZES_FILE) if project_dir else ""


def resolve(name: str, mesh_path: str = "", project_dir: str = "", index_csv: str = "") -> Optional[dict]:
    """Best target size for an asset, or None. Result keys: dims_cm, height_cm, axis, source, ref."""
    k = _key(name)
    if mesh_path:
        side = os.path.splitext(mesh_path)[0] + ".size.json"
        n = _norm(_load(side) if os.path.isfile(side) else {})
        if n:
            n.update(source="sidecar", ref=os.path.basename(side))
            return n
    data = _load(sizes_path(project_dir))
    if k in data.get("decisions", {}):
        n = _norm(data["decisions"][k])
        if n:
            n.update(source="decision", ref=k)
            return n
    if index_csv and os.path.isfile(index_csv):
        try:
            with open(index_csv, "r", encoding="utf-8", newline="") as f:
                for row in csv.DictReader(f):
                    rk = _key(row.get("key") or row.get("name") or "")
                    if rk and rk == k:
                        if row.get("dims_cm"):
                            d = [float(x) for x in re.split(r"[x,; ]+", row["dims_cm"].strip()) if x]
                            n = _norm({"dims_cm": d})
                        elif row.get("height_cm"):
                            n = _norm({"height_cm": row["height_cm"]})
                        else:
                            n = None
                        if n:
                            n.update(source="asset index", ref=row.get("name") or rk)
                            return n
        except (OSError, ValueError):
            pass
    for ck, entry in data.get("custom_references", {}).items():
        if ck in k or k in ck:
            n = _norm(entry)
            if n:
                n.update(source="custom reference", ref=ck)
                return n
    ref = scale.guess_reference(name)
    if ref:
        h, w, d = scale.REFERENCE_CM[ref]
        return {"dims_cm": [w, d, h], "height_cm": h, "axis": "z", "source": "built-in reference", "ref": ref}
    return None


def record_decision(project_dir: str, name: str, dims_cm, axis: str = "z") -> str:
    """Remember an approved size so variants/regenerations get the same one."""
    path = sizes_path(project_dir)
    data = _load(path)
    data.setdefault("decisions", {})[_key(name)] = {"dims_cm": [round(float(x), 2) for x in dims_cm], "axis": axis}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    return path


def add_custom_reference(project_dir: str, key: str, dims_cm) -> str:
    path = sizes_path(project_dir)
    data = _load(path)
    data.setdefault("custom_references", {})[_key(key)] = {"dims_cm": [float(x) for x in dims_cm]}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    return path


def factor_for(current_dims_cm, target: dict) -> float:
    """Uniform scale factor for a resolve() result."""
    axis = target.get("axis", "z")
    idx = {"x": 0, "y": 1, "z": 2}.get(axis, 2)
    t = target["dims_cm"][idx]
    if not t:
        nz = [(i, v) for i, v in enumerate(target["dims_cm"]) if v]
        if not nz:
            return 1.0
        idx, t = nz[0]
    cur = current_dims_cm[idx]
    return t / cur if cur > 1e-9 else 1.0

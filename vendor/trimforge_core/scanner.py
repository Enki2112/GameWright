"""Project scanner: inventories meshes and textures, pairs them, flags missing
maps and lists the trim categories the project needs."""
import json
import os
import re
from typing import Dict, List

MESH_EXT = {".fbx", ".obj", ".glb", ".gltf", ".blend", ".max", ".usd", ".usdz", ".abc", ".ply", ".stl"}
TEX_EXT = {".png", ".jpg", ".jpeg", ".tga", ".tif", ".tiff", ".exr", ".bmp", ".webp", ".dds"}
SUB_EXT = {".sbsar", ".spsm", ".sbs"}

CHANNEL_PATTERNS = [
    ("BC", r"(basecolor|base_color|albedo|diffuse|_bc|_d$|_col|color)"),
    ("N", r"(normal|_nrm|_n$|_nor)"),
    ("ORM", r"(_orm|occlusionroughnessmetal)"),
    ("R", r"(rough|_r$|_rgh)"),
    ("M", r"(metal|_m$|_mtl)"),
    ("AO", r"(_ao|ambient|occlusion)"),
    ("H", r"(height|disp|_h$|bump)"),
    ("E", r"(emiss|emit|_e$|glow)"),
    ("ID", r"(_id$|colorid|matid|_mask)"),
]


def channel_of(filename: str) -> str:
    stem = os.path.splitext(os.path.basename(filename))[0].lower()
    for ch, pat in CHANNEL_PATTERNS:
        if re.search(pat, stem):
            return ch
    return "BC"


def asset_key(filename: str) -> str:
    stem = os.path.splitext(os.path.basename(filename))[0].lower()
    stem = re.sub(r"^(sm_|sk_|t_|m_|mi_)", "", stem)
    for _, pat in CHANNEL_PATTERNS:
        stem = re.sub(pat + r".*$", "", stem)
    return re.sub(r"[_\-\s.]+$", "", stem) or stem


def scan(root: str) -> dict:
    meshes, textures, substance = [], [], []
    skip = {".git", "library", "intermediate", "deriveddatacache", "temp", "saved", "binaries", "obj"}
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x.lower() not in skip]
        for fn in files:
            ext = os.path.splitext(fn)[1].lower()
            p = os.path.join(d, fn)
            if ext in MESH_EXT:
                meshes.append(p)
            elif ext in TEX_EXT:
                textures.append(p)
            elif ext in SUB_EXT:
                substance.append(p)
    by_key: Dict[str, dict] = {}
    for m in meshes:
        by_key.setdefault(asset_key(m), {"meshes": [], "textures": {}})["meshes"].append(m)
    for t in textures:
        k = asset_key(t)
        entry = by_key.get(k)
        if entry is None:  # loose match: texture key starts with a mesh key
            k2 = next((mk for mk in by_key if k.startswith(mk) or mk.startswith(k)), None)
            entry = by_key.setdefault(k2 or k, {"meshes": [], "textures": {}})
        entry["textures"].setdefault(channel_of(t), []).append(t)
    assets = []
    for k, e in sorted(by_key.items()):
        have = set(e["textures"])
        missing = [c for c in ("BC", "N") if c not in have]
        if "ORM" not in have and not ({"R"} <= have):
            missing.append("R/ORM")
        assets.append({"key": k, "meshes": e["meshes"], "textures": e["textures"],
                       "missing": missing if e["meshes"] else [],
                       "orphan_textures": not e["meshes"]})
    return {"root": root, "assets": assets, "substance": substance,
            "counts": {"meshes": len(meshes), "textures": len(textures), "substance": len(substance)}}


def needed_categories(regions_by_asset: Dict[str, List[dict]], min_coverage: float = 0.02) -> Dict[str, List[str]]:
    """category -> assets that need it (from per-asset classify results)."""
    need: Dict[str, List[str]] = {}
    for asset, regs in regions_by_asset.items():
        for r in regs:
            if r.get("coverage", 0) >= min_coverage:
                lst = need.setdefault(r["category"], [])
                if asset not in lst:
                    lst.append(asset)
    return need


def report_markdown(scan_result: dict, needs: Dict[str, List[str]] = None, library_cats: List[str] = ()) -> str:
    lines = ["# TrimForge project scan", "", "Root: `{}`".format(scan_result["root"]), "",
             "Meshes: {meshes} | Textures: {textures} | Substance files: {substance}".format(**scan_result["counts"]), ""]
    lines += ["## Assets", "", "| Asset | Meshes | Maps | Missing |", "|---|---|---|---|"]
    for a in scan_result["assets"]:
        if a["orphan_textures"]:
            continue
        lines.append("| {} | {} | {} | {} |".format(a["key"], len(a["meshes"]), ", ".join(sorted(a["textures"])) or "-",
                                                    ", ".join(a["missing"]) or "-"))
    if needs:
        lines += ["", "## Trim categories needed", "", "| Category | Assets | In library |", "|---|---|---|"]
        for cat, assets in sorted(needs.items(), key=lambda kv: -len(kv[1])):
            lines.append("| {} | {} | {} |".format(cat, len(assets), "yes" if cat in library_cats else "**no**"))
    return "\n".join(lines) + "\n"


def save_report(path: str, scan_result: dict, needs=None, library_cats=()) -> None:
    with open(path, "w", encoding="utf-8") as f:
        if path.endswith(".json"):
            json.dump({"scan": scan_result, "needs": needs or {}}, f, indent=2)
        else:
            f.write(report_markdown(scan_result, needs, library_cats))

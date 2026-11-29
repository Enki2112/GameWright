"""High/low pairing for baking.

Pairs meshes that share a base name and end with a low or high suffix, e.g.
  Crate_low / Crate_high, crate_lo / crate_hi, SM_Door_LP / SM_Door_HP,
  Barrel-low.fbx / Barrel-high.fbx, Gun_Body_low <- Gun_Body_high (exploded parts)
Optional cage: <base>_cage. Works on object names (scene) and file paths (project).
"""
import os
import re
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional

LOW_TOKENS = ("low", "lo", "lp", "lowpoly")
HIGH_TOKENS = ("high", "hi", "hp", "highpoly")
CAGE_TOKENS = ("cage",)

_SUFFIX = re.compile(r"^(?P<base>.+?)[ _\-.](?P<tag>[A-Za-z]+)(?P<num>[ _\-.]?\d+)?$")


def split_tag(name: str):
    """'SM_Door_LP.001' -> ('SM_Door', 'low', '.001'). Returns (base, role|None, extra)."""
    stem = os.path.splitext(os.path.basename(name))[0] if ("/" in name or "\\" in name or "." in name[-5:]) else name
    stem = re.sub(r"\.\d{3}$", "", stem)            # Blender duplicate suffix
    m = _SUFFIX.match(stem)
    if not m:
        return stem, None, ""
    tag = m.group("tag").lower()
    role = "low" if tag in LOW_TOKENS else "high" if tag in HIGH_TOKENS else "cage" if tag in CAGE_TOKENS else None
    if role is None:
        return stem, None, ""
    return m.group("base"), role, m.group("num") or ""


def norm_key(base: str) -> str:
    return re.sub(r"[ _\-.]+", "_", base.strip()).lower()


@dataclass
class BakePair:
    base: str
    low: str
    highs: List[str] = field(default_factory=list)
    cage: Optional[str] = None

    @property
    def ok(self) -> bool:
        return bool(self.low and self.highs)


def pair(names: Iterable[str]) -> dict:
    """Group names into bake pairs.

    Exploded/multi-part bakes: several highs may map to one low
    (Gun_Body_high, Gun_Body_high_01). A high whose base is a prefix of a low
    base is attached to that low only if no exact match exists.
    Returns {"pairs": [BakePair], "unmatched_low": [...], "unmatched_high": [...], "ignored": [...]}.
    """
    lows: Dict[str, str] = {}
    highs: Dict[str, List[str]] = {}
    cages: Dict[str, str] = {}
    ignored: List[str] = []
    display: Dict[str, str] = {}
    for n in names:
        base, role, _ = split_tag(n)
        k = norm_key(base)
        if role == "low":
            lows.setdefault(k, n)
            display.setdefault(k, base)
        elif role == "high":
            highs.setdefault(k, []).append(n)
            display.setdefault(k, base)
        elif role == "cage":
            cages.setdefault(k, n)
        else:
            ignored.append(n)
    pairs: List[BakePair] = []
    used_high = set()
    for k, low in sorted(lows.items()):
        hs = list(highs.get(k, []))
        if hs:
            used_high.add(k)
        pairs.append(BakePair(base=display.get(k, k), low=low, highs=hs, cage=cages.get(k)))
    # prefix fallback: 'gun' high feeding 'gun_body' & 'gun_trigger' lows is ambiguous -> skip;
    # but 'gun_body_part2' high -> 'gun_body' low is fine
    for hk, hs in highs.items():
        if hk in used_high:
            continue
        cands = [p for p in pairs if hk.startswith(norm_key(p.base) + "_")]
        if len(cands) == 1:
            cands[0].highs.extend(hs)
            used_high.add(hk)
    unmatched_low = [p.low for p in pairs if not p.highs]
    pairs = [p for p in pairs if p.highs]
    unmatched_high = [h for k, hs in highs.items() if k not in used_high for h in hs]
    return {"pairs": pairs, "unmatched_low": unmatched_low, "unmatched_high": unmatched_high, "ignored": ignored}


def pair_files(root: str, exts=(".fbx", ".obj", ".glb", ".gltf", ".abc", ".ply", ".usd")) -> dict:
    """Pair mesh files anywhere under root (low and high may live in different folders)."""
    files = []
    for d, dirs, fns in os.walk(root):
        dirs[:] = [x for x in dirs if not x.startswith(".")]
        files += [os.path.join(d, f) for f in fns if os.path.splitext(f)[1].lower() in exts]
    return pair(files)


def bake_output_name(base: str, map_name: str, texture_prefix: str = "T_") -> str:
    suffix = {"normal": "N", "ao": "AO", "curvature": "Curv", "thickness": "Thick", "position": "Pos",
              "world_normal": "WN", "height": "H", "id": "ID", "basecolor": "BC"}.get(map_name, map_name)
    from .naming import clean_name
    return "{}{}_{}".format(texture_prefix, clean_name(base), suffix)

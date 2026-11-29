"""Heuristic material classification of colour-ID regions.

Combines name keywords (object/material/texture names) with colour statistics.
The result is a category key used to look up .sbsar/.spsm materials in the library.
"""
from typing import Dict, List, Optional, Sequence

import numpy as np

from .colorshift import rgb_to_hsv

CATEGORIES = ["metal_bare", "metal_painted", "metal_rusty", "wood", "stone", "concrete",
              "brick", "fabric", "leather", "plastic", "rubber", "glass", "emissive",
              "skin", "ground", "foliage", "generic"]

KEYWORDS: Dict[str, List[str]] = {
    "metal_rusty": ["rust", "corrod", "oxid"],
    "metal_painted": ["painted", "panel", "hull", "locker", "car", "vehicle"],
    "metal_bare": ["metal", "steel", "iron", "chrome", "alumin", "brass", "copper", "gun", "bolt", "pipe", "blade"],
    "wood": ["wood", "plank", "crate", "barrel", "log", "oak", "pine", "table", "chair"],
    "stone": ["stone", "rock", "marble", "granite", "boulder"],
    "concrete": ["concrete", "cement", "bunker", "barrier", "wall"],
    "brick": ["brick"],
    "fabric": ["cloth", "fabric", "canvas", "sack", "cushion", "tarp", "rope"],
    "leather": ["leather", "strap", "holster", "belt"],
    "plastic": ["plastic", "polymer", "casing", "housing"],
    "rubber": ["rubber", "tire", "tyre", "grip"],
    "glass": ["glass", "window", "lens", "screen", "bottle"],
    "emissive": ["light", "lamp", "glow", "neon", "led"],
    "skin": ["skin", "body", "face", "hand"],
    "ground": ["ground", "dirt", "mud", "sand", "soil"],
    "foliage": ["leaf", "leaves", "grass", "plant", "moss", "bush"],
}


def keyword_scores(names: Sequence[str]) -> Dict[str, float]:
    text = " ".join(names).lower()
    return {cat: float(sum(text.count(w) for w in words)) for cat, words in KEYWORDS.items()}


def color_scores(mean_rgb: Sequence[float], roughness_hint: Optional[float] = None) -> Dict[str, float]:
    """Very rough priors from mean albedo colour."""
    h, s, v = [float(x) for x in rgb_to_hsv(np.asarray(mean_rgb, np.float32)[None])[0]]
    deg = h * 360
    sc = {c: 0.0 for c in CATEGORIES}
    if s < 0.15:  # greys
        sc["metal_bare"] += 0.6 if v > 0.45 else 0.2
        sc["concrete"] += 0.5 if 0.35 < v < 0.75 else 0.1
        sc["stone"] += 0.3
        sc["rubber"] += 0.6 if v < 0.18 else 0.0
        sc["plastic"] += 0.2
    else:
        if 10 <= deg <= 45:
            sc["wood"] += 0.6 if v < 0.75 else 0.2
            sc["metal_rusty"] += 0.5 if s > 0.45 and v < 0.6 else 0.1
            sc["leather"] += 0.4 if v < 0.45 else 0.1
            sc["brick"] += 0.3 if deg < 25 and s > 0.4 else 0.0
            sc["skin"] += 0.3 if v > 0.55 and s < 0.5 else 0.0
            sc["ground"] += 0.3 if s < 0.45 else 0.0
        if 60 <= deg <= 160:
            sc["foliage"] += 0.7 if s > 0.25 else 0.2
            sc["metal_painted"] += 0.3
        if s > 0.5 and v > 0.5:
            sc["metal_painted"] += 0.4
            sc["plastic"] += 0.4
        if v > 0.92 and s > 0.3:
            sc["emissive"] += 0.4
        sc["fabric"] += 0.2
    if roughness_hint is not None:
        if roughness_hint < 0.3:
            sc["metal_bare"] += 0.3
            sc["glass"] += 0.2
            sc["plastic"] += 0.1
        elif roughness_hint > 0.7:
            for c in ("concrete", "stone", "fabric", "wood", "ground"):
                sc[c] += 0.2
    sc["generic"] = 0.05
    return sc


def classify_region(mean_rgb, names: Sequence[str] = (), roughness_hint=None, keyword_weight: float = 1.5) -> dict:
    cs = color_scores(mean_rgb, roughness_hint)
    ks = keyword_scores(names)
    total = {c: cs.get(c, 0.0) + keyword_weight * min(ks.get(c, 0.0), 2.0) for c in CATEGORIES}
    ranked = sorted(total.items(), key=lambda kv: -kv[1])
    best, score = ranked[0]
    second = ranked[1][1] if len(ranked) > 1 else 0.0
    conf = 0.0 if score <= 0 else min(1.0, (score - second) / score + 0.3)
    return {"category": best, "confidence": round(conf, 2), "ranked": [k for k, _ in ranked[:4]]}


def classify_regions(centers_rgb: np.ndarray, coverage: Sequence[float], names: Sequence[str] = ()) -> List[dict]:
    """Classify every colour-ID region. Keywords only push the largest region,
    because a name like 'wooden crate' says nothing about its metal brackets."""
    out = []
    order = np.argsort(-np.asarray(coverage))
    for rank, idx in enumerate(order):
        res = classify_region(centers_rgb[idx], names if rank == 0 else (), keyword_weight=1.5)
        res.update({"id": int(idx), "coverage": round(float(coverage[idx]), 4),
                    "mean_rgb": [round(float(x), 4) for x in centers_rgb[idx]]})
        out.append(res)
    return sorted(out, key=lambda r: r["id"])

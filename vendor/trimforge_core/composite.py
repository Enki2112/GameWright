"""Composite several material texture sets into one set using colour-ID masks.
Used to apply .sbsar outputs (rendered by sbsrender) per mask channel."""
from typing import Dict, List

import numpy as np

from .colorid import mask_for
from .trimsheet import resize

CHANNELS = ("BC", "N", "R", "M", "AO", "H", "E")
DEFAULTS = {"BC": (0.5, 0.5, 0.5), "N": (0.5, 0.5, 1.0), "R": 0.6, "M": 0.0, "AO": 1.0, "H": 0.5, "E": 0.0}


def _ensure(img, w, h, ch):
    d = DEFAULTS[ch]
    if img is None:
        return np.full((h, w, 3), d, np.float32) if isinstance(d, tuple) else np.full((h, w), d, np.float32)
    img = resize(img if img.ndim == 3 else img[..., None], w, h)
    if isinstance(d, tuple):
        if img.shape[-1] == 1:
            img = np.repeat(img, 3, -1)
        return img[..., :3]
    return img[..., 0]


def composite(labels: np.ndarray, assignments: List[dict], base: Dict[str, np.ndarray] = None,
              feather_px: int = 2) -> Dict[str, np.ndarray]:
    """assignments: [{"ids": [0,2], "maps": {"BC": img, "N": img, ...}, "opacity": 1.0}]
    Later assignments paint over earlier ones. Normals are blended then renormalised."""
    h, w = labels.shape
    out = {ch: _ensure((base or {}).get(ch), w, h, ch) for ch in CHANNELS}
    for a in assignments:
        m = mask_for(labels, a["ids"], feather_px) * float(a.get("opacity", 1.0))
        for ch, img in a["maps"].items():
            if ch not in out or img is None:
                continue
            src = _ensure(img, w, h, ch)
            mm = m[..., None] if src.ndim == 3 else m
            out[ch] = out[ch] * (1 - mm) + src * mm
    n = out["N"] * 2 - 1
    n /= np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-6)
    out["N"] = n * 0.5 + 0.5
    return out


def pack_orm(ao: np.ndarray, rough: np.ndarray, metal: np.ndarray) -> np.ndarray:
    return np.stack([ao, rough, metal], -1).astype(np.float32)

"""Colour ID map generation from an albedo texture (numpy only).

Images are float32 arrays HxWx3 (or x4) in 0-1, row 0 = top of image.
"""
import colorsys
from typing import List, Optional, Tuple

import numpy as np


def distinct_palette(n: int, seed: int = 7) -> np.ndarray:
    """n maximally distinct, fully saturated ID colours (golden-ratio hues)."""
    cols = []
    h = (seed * 0.137) % 1.0
    for i in range(n):
        v = 1.0 if i % 2 == 0 else 0.75
        cols.append(colorsys.hsv_to_rgb(h, 1.0, v))
        h = (h + 0.61803398875) % 1.0
    return np.array(cols, dtype=np.float32)


def _rgb_to_lab(rgb: np.ndarray) -> np.ndarray:
    """sRGB (0-1) -> CIE Lab, for perceptual clustering."""
    a = np.where(rgb > 0.04045, ((rgb + 0.055) / 1.055) ** 2.4, rgb / 12.92)
    m = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]], np.float32)
    xyz = a @ m.T / np.array([0.95047, 1.0, 1.08883], np.float32)
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    L = 116 * f[..., 1] - 16
    A = 500 * (f[..., 0] - f[..., 1])
    B = 200 * (f[..., 1] - f[..., 2])
    return np.stack([L, A, B], -1)


def kmeans(data: np.ndarray, k: int, iters: int = 20, seed: int = 0) -> Tuple[np.ndarray, np.ndarray]:
    """Plain k-means++ (data: Nxd). Returns (centers kxd, labels N)."""
    rng = np.random.default_rng(seed)
    n = len(data)
    k = max(1, min(k, n))
    centers = [data[rng.integers(n)]]
    for _ in range(1, k):
        d2 = np.min(((data[:, None, :] - np.array(centers)[None]) ** 2).sum(-1), axis=1)
        p = d2 / d2.sum() if d2.sum() > 0 else None
        centers.append(data[rng.choice(n, p=p)])
    centers = np.array(centers, dtype=np.float32)
    labels = np.zeros(n, dtype=np.int32)
    for _ in range(iters):
        d = ((data[:, None, :] - centers[None]) ** 2).sum(-1)
        new = d.argmin(1).astype(np.int32)
        if np.array_equal(new, labels) and _ > 0:
            break
        labels = new
        for j in range(k):
            m = labels == j
            if m.any():
                centers[j] = data[m].mean(0)
    return centers, labels


def auto_k(lab_samples: np.ndarray, k_min: int = 2, k_max: int = 8, seed: int = 0) -> int:
    """Pick k with the elbow on within-cluster variance."""
    costs = []
    for k in range(k_min, k_max + 1):
        c, l = kmeans(lab_samples, k, iters=10, seed=seed)
        costs.append(((lab_samples - c[l]) ** 2).sum())
    costs = np.array(costs)
    if len(costs) < 3:
        return k_min
    drops = costs[:-1] - costs[1:]
    # stop when an extra cluster removes less than 12% of the first drop
    for i, d in enumerate(drops):
        if d < 0.12 * drops[0]:
            return k_min + i
    return k_max


def build_color_id(albedo: np.ndarray, k: Optional[int] = None, alpha_mask: Optional[np.ndarray] = None,
                   max_samples: int = 20000, smooth: int = 1, seed: int = 0) -> dict:
    """Cluster the albedo into material regions.

    Returns dict: labels (HxW int, -1 = empty), id_map (HxWx3), palette (kx3 ID colours),
    centers_rgb (kx3 mean albedo per region), coverage (k fractions).
    """
    rgb = albedo[..., :3].astype(np.float32)
    h, w = rgb.shape[:2]
    if alpha_mask is None:
        alpha_mask = albedo[..., 3] > 0.5 if albedo.shape[-1] == 4 else np.ones((h, w), bool)
    lab = _rgb_to_lab(rgb)
    # include a small dose of local luminance variance so rough vs smooth areas separate
    lum = lab[..., 0]
    var = _box_var(lum, 3)
    feats = np.concatenate([lab, (np.sqrt(var) * 0.5)[..., None]], -1)
    valid = feats[alpha_mask]
    rng = np.random.default_rng(seed)
    samples = valid if len(valid) <= max_samples else valid[rng.choice(len(valid), max_samples, replace=False)]
    if k is None:
        k = auto_k(samples, seed=seed)
    centers, _ = kmeans(samples, k, seed=seed)
    flat = feats.reshape(-1, feats.shape[-1])
    labels = np.empty(len(flat), np.int32)
    step = 262144
    for i in range(0, len(flat), step):
        d = ((flat[i:i + step, None, :] - centers[None]) ** 2).sum(-1)
        labels[i:i + step] = d.argmin(1)
    labels = labels.reshape(h, w)
    if smooth:
        labels = mode_filter(labels, smooth)
    labels[~alpha_mask] = -1
    palette = distinct_palette(k)
    id_map = np.zeros((h, w, 3), np.float32)
    centers_rgb = np.zeros((k, 3), np.float32)
    coverage = np.zeros(k, np.float32)
    total = max(alpha_mask.sum(), 1)
    for j in range(k):
        m = labels == j
        id_map[m] = palette[j]
        if m.any():
            centers_rgb[j] = rgb[m].mean(0)
        coverage[j] = m.sum() / total
    return {"labels": labels, "id_map": id_map, "palette": palette,
            "centers_rgb": centers_rgb, "coverage": coverage, "k": k}


def _box_var(x: np.ndarray, r: int) -> np.ndarray:
    def box(a):
        p = np.pad(a, r, mode="edge")
        c = p.cumsum(0).cumsum(1)
        c = np.pad(c, ((1, 0), (1, 0)))
        s = 2 * r + 1
        return (c[s:, s:] - c[:-s, s:] - c[s:, :-s] + c[:-s, :-s]) / (s * s)
    m = box(x)
    return np.maximum(box(x * x) - m * m, 0)


def mode_filter(labels: np.ndarray, r: int = 1) -> np.ndarray:
    """Majority filter to remove speckle (labels >= 0)."""
    k = labels.max() + 1
    if k <= 1:
        return labels
    h, w = labels.shape
    counts = np.zeros((k, h, w), np.int16)
    p = np.pad(labels, r, mode="edge")
    for dy in range(2 * r + 1):
        for dx in range(2 * r + 1):
            win = p[dy:dy + h, dx:dx + w]
            for j in range(k):
                counts[j] += (win == j)
    return counts.argmax(0).astype(np.int32)


def labels_from_id_map(id_map: np.ndarray, palette: Optional[np.ndarray] = None, tol: float = 0.08) -> Tuple[np.ndarray, np.ndarray]:
    """Read an existing (possibly hand-painted) ID map back into labels."""
    rgb = id_map[..., :3]
    if palette is None:
        q = np.round(rgb.reshape(-1, 3) * 255).astype(np.int32)
        uniq, cnt = np.unique(q, axis=0, return_counts=True)
        keep = uniq[cnt > cnt.sum() * 0.002]
        palette = keep.astype(np.float32) / 255.0
    d = ((rgb[..., None, :] - palette[None, None]) ** 2).sum(-1)
    labels = d.argmin(-1).astype(np.int32)
    labels[np.sqrt(d.min(-1)) > tol * 1.732] = -1
    return labels, palette


def mask_for(labels: np.ndarray, ids: List[int], feather_px: int = 0) -> np.ndarray:
    m = np.isin(labels, ids).astype(np.float32)
    if feather_px > 0:
        m = blur(m, feather_px)
    return m


def blur(a: np.ndarray, r: int) -> np.ndarray:
    """Separable box blur x2 (approximate gaussian)."""
    out = a.astype(np.float32)
    for _ in range(2):
        for axis in (0, 1):
            p = np.pad(out, [(r, r) if i == axis else (0, 0) for i in range(out.ndim)], mode="edge")
            c = np.cumsum(p, axis=axis)
            c = np.concatenate([np.zeros_like(np.take(c, [0], axis=axis)), c], axis=axis)
            n = out.shape[axis]
            out = (np.take(c, range(2 * r + 1, 2 * r + 1 + n), axis=axis) - np.take(c, range(0, n), axis=axis)) / (2 * r + 1)
    return out

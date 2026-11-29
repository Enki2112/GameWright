"""Colour map shifter: HSV shifts, per-ID recolouring, palette matching."""
from typing import Dict, Optional

import numpy as np


def rgb_to_hsv(rgb: np.ndarray) -> np.ndarray:
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    mx = np.max(rgb[..., :3], -1)
    mn = np.min(rgb[..., :3], -1)
    d = mx - mn
    h = np.zeros_like(mx)
    nz = d > 1e-8
    rc = np.where(nz, (mx - r) / np.where(nz, d, 1), 0)
    gc = np.where(nz, (mx - g) / np.where(nz, d, 1), 0)
    bc = np.where(nz, (mx - b) / np.where(nz, d, 1), 0)
    h = np.where(r == mx, bc - gc, np.where(g == mx, 2 + rc - bc, 4 + gc - rc))
    h = np.where(nz, (h / 6.0) % 1.0, 0)
    s = np.where(mx > 1e-8, d / np.where(mx > 1e-8, mx, 1), 0)
    return np.stack([h, s, mx], -1)


def hsv_to_rgb(hsv: np.ndarray) -> np.ndarray:
    h, s, v = hsv[..., 0] % 1.0, np.clip(hsv[..., 1], 0, 1), np.clip(hsv[..., 2], 0, 1)
    i = np.floor(h * 6).astype(np.int32) % 6
    f = h * 6 - np.floor(h * 6)
    p, q, t = v * (1 - s), v * (1 - s * f), v * (1 - s * (1 - f))
    choices = [np.stack(c, -1) for c in ((v, t, p), (q, v, p), (p, v, t), (p, q, v), (t, p, v), (v, p, q))]
    out = np.zeros(h.shape + (3,), np.float32)
    for k in range(6):
        out[i == k] = choices[k][i == k]
    return out


def shift_hsv(img: np.ndarray, hue: float = 0.0, sat: float = 1.0, val: float = 1.0,
              contrast: float = 1.0, mask: Optional[np.ndarray] = None) -> np.ndarray:
    """hue: rotation in turns (-0.5..0.5), sat/val: multipliers, contrast around 0.5.
    mask: HxW 0-1 weights; None = whole image."""
    rgb = img[..., :3].astype(np.float32)
    hsv = rgb_to_hsv(rgb)
    hsv[..., 0] = (hsv[..., 0] + hue) % 1.0
    hsv[..., 1] = np.clip(hsv[..., 1] * sat, 0, 1)
    hsv[..., 2] = np.clip(hsv[..., 2] * val, 0, 1)
    out = hsv_to_rgb(hsv)
    if contrast != 1.0:
        out = np.clip((out - 0.5) * contrast + 0.5, 0, 1)
    if mask is not None:
        m = mask[..., None].astype(np.float32)
        out = rgb * (1 - m) + out * m
    if img.shape[-1] == 4:
        out = np.concatenate([out, img[..., 3:4]], -1)
    return out.astype(np.float32)


def recolor_region(img: np.ndarray, mask: np.ndarray, target_rgb, keep_detail: float = 1.0) -> np.ndarray:
    """Tint a region to a target colour while keeping its luminance detail."""
    rgb = img[..., :3].astype(np.float32)
    lum = rgb @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    m = mask.astype(bool)
    mean_l = lum[m].mean() if m.any() else 0.5
    tgt = np.asarray(target_rgb, np.float32)
    tgt_l = float(tgt @ np.array([0.2126, 0.7152, 0.0722], np.float32))
    detail = (lum - mean_l) * keep_detail
    new = np.clip(tgt[None, None] * (1 + detail[..., None] / max(tgt_l, 0.05)), 0, 1)
    w = mask[..., None].astype(np.float32)
    out = rgb * (1 - w) + new * w
    if img.shape[-1] == 4:
        out = np.concatenate([out, img[..., 3:4]], -1)
    return out


def apply_id_recolors(img: np.ndarray, labels: np.ndarray, recolors: Dict[int, dict]) -> np.ndarray:
    """recolors: {id: {"hue":..,"sat":..,"val":..} or {"rgb":[r,g,b]}}"""
    out = img.copy()
    for idx, op in recolors.items():
        m = (labels == int(idx)).astype(np.float32)
        if "rgb" in op:
            out = recolor_region(out, m, op["rgb"], op.get("keep_detail", 1.0))
        else:
            out = shift_hsv(out, op.get("hue", 0), op.get("sat", 1), op.get("val", 1), op.get("contrast", 1), m)
    return out


def match_mean_std(img: np.ndarray, ref: np.ndarray, strength: float = 1.0) -> np.ndarray:
    """Reinhard-style colour transfer of img toward a reference image/palette."""
    a = img[..., :3].astype(np.float32)
    r = ref[..., :3].reshape(-1, 3).astype(np.float32)
    mu_a, sd_a = a.reshape(-1, 3).mean(0), a.reshape(-1, 3).std(0) + 1e-5
    mu_r, sd_r = r.mean(0), r.std(0) + 1e-5
    out = (a - mu_a) / sd_a * sd_r + mu_r
    out = np.clip(a * (1 - strength) + out * strength, 0, 1)
    if img.shape[-1] == 4:
        out = np.concatenate([out, img[..., 3:4]], -1)
    return out

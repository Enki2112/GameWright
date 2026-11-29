"""Trim sheet planning, packing and image building.

A trim sheet here is a square texture made of horizontal strips. Each strip
tiles seamlessly along U, so geometry mapped onto it can run any length. Strip
heights are expressed in metres of real surface, converted to pixels with the
sheet's texel density. That keeps every asset using the sheet at the same
texel density and physical detail scale.
"""
import json
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Sequence

import numpy as np

from .colorid import blur

# default physical heights (metres) per category for the main strip
DEFAULT_STRIP_HEIGHT_M = {
    "metal_bare": 0.5, "metal_painted": 0.5, "metal_rusty": 0.5, "wood": 0.5,
    "stone": 0.75, "concrete": 0.75, "brick": 0.75, "fabric": 0.5, "leather": 0.35,
    "plastic": 0.35, "rubber": 0.25, "glass": 0.25, "emissive": 0.12, "skin": 0.35,
    "ground": 0.75, "foliage": 0.5, "generic": 0.35,
}
EDGE_STRIP_HEIGHT_M = 0.06  # bevel / edge-wear strip per category


@dataclass
class TrimStrip:
    name: str
    category: str
    height_m: float
    kind: str = "surface"          # surface | edge
    source_ids: List[int] = field(default_factory=list)   # colour IDs feeding it
    sources: List[str] = field(default_factory=list)      # asset names feeding it
    # filled by pack():
    y_px: int = 0
    h_px: int = 0
    v0: float = 0.0                # UV space, v=0 bottom
    v1: float = 0.0


@dataclass
class TrimLayout:
    name: str
    resolution: int
    texel_density_px_per_m: float
    padding_px: int
    strips: List[TrimStrip] = field(default_factory=list)

    @property
    def width_m(self) -> float:
        """Real-world length covered by one horizontal repeat of the sheet."""
        return self.resolution / self.texel_density_px_per_m

    def strip(self, name: str) -> Optional[TrimStrip]:
        return next((s for s in self.strips if s.name == name), None)

    def strip_for(self, category: str, kind: str = "surface") -> Optional[TrimStrip]:
        return next((s for s in self.strips if s.category == category and s.kind == kind), None)

    def to_json(self) -> str:
        d = asdict(self)
        d["width_m"] = self.width_m
        return json.dumps(d, indent=2)

    def save(self, path: str) -> str:
        with open(path, "w", encoding="utf-8") as f:
            f.write(self.to_json())
        return path

    @classmethod
    def load(cls, path: str) -> "TrimLayout":
        with open(path, "r", encoding="utf-8") as f:
            d = json.load(f)
        d.pop("width_m", None)
        strips = [TrimStrip(**s) for s in d.pop("strips", [])]
        return cls(strips=strips, **d)


def plan_strips(regions: Sequence[dict], edge_strips: bool = True, min_coverage: float = 0.01,
                heights: Optional[Dict[str, float]] = None) -> List[TrimStrip]:
    """regions: output of classify.classify_regions (optionally from many assets,
    each with an extra 'asset' key). Merges same-category regions into one strip."""
    heights = dict(DEFAULT_STRIP_HEIGHT_M, **(heights or {}))
    by_cat: Dict[str, TrimStrip] = {}
    weight: Dict[str, float] = {}
    for r in regions:
        if r.get("coverage", 1) < min_coverage:
            continue
        cat = r["category"]
        s = by_cat.get(cat)
        if s is None:
            s = by_cat[cat] = TrimStrip(name="{}_surface".format(cat), category=cat,
                                        height_m=heights.get(cat, 0.35))
            weight[cat] = 0.0
        s.source_ids.append(int(r["id"]))
        if r.get("asset") and r["asset"] not in s.sources:
            s.sources.append(r["asset"])
        weight[cat] += r.get("coverage", 0)
    strips = sorted(by_cat.values(), key=lambda s: -weight[s.category])
    if edge_strips:
        for s in list(strips):
            if s.category in ("glass", "emissive", "foliage", "skin"):
                continue
            strips.append(TrimStrip(name="{}_edge".format(s.category), category=s.category,
                                    height_m=EDGE_STRIP_HEIGHT_M, kind="edge",
                                    source_ids=list(s.source_ids), sources=list(s.sources)))
    return strips


def pack(strips: List[TrimStrip], resolution: int = 2048, texel_density_px_per_m: float = 512.0,
         padding_px: int = 8, min_strip_px: int = 32, name: str = "TRIM_Sheet") -> TrimLayout:
    """Stack strips top-to-bottom. If they overflow, all surface strips are scaled
    down together (density is preserved; physical height per strip shrinks)."""
    def px(s, k=1.0):
        return max(min_strip_px, int(round(s.height_m * texel_density_px_per_m * k / 4.0)) * 4)

    k = 1.0
    for _ in range(40):
        total = sum(px(s, k if s.kind == "surface" else 1.0) for s in strips) + padding_px * (len(strips) + 1)
        if total <= resolution:
            break
        k *= 0.92
    y = padding_px
    for s in strips:
        s.h_px = px(s, k if s.kind == "surface" else 1.0)
        if s.kind == "surface" and k < 1.0:
            s.height_m = s.h_px / texel_density_px_per_m
        s.y_px = y
        y += s.h_px + padding_px
    if y > resolution:
        raise ValueError("Strips do not fit even at minimum size; use a larger sheet or fewer categories")
    # distribute leftover space to surface strips proportionally (keeps sheet full)
    spare = resolution - y
    surf = [s for s in strips if s.kind == "surface"]
    if spare > 16 and surf:
        tot = sum(s.h_px for s in surf)
        y = padding_px
        for s in strips:
            if s.kind == "surface":
                s.h_px += int(spare * s.h_px / tot) // 4 * 4
                s.height_m = s.h_px / texel_density_px_per_m
            s.y_px = y
            y += s.h_px + padding_px
    for s in strips:
        s.v1 = 1.0 - s.y_px / resolution
        s.v0 = 1.0 - (s.y_px + s.h_px) / resolution
    return TrimLayout(name=name, resolution=resolution, texel_density_px_per_m=texel_density_px_per_m,
                      padding_px=padding_px, strips=strips)


# ---------------------------------------------------------------- images

def extract_patch(texture: np.ndarray, mask: np.ndarray, out_w: int, out_h: int) -> np.ndarray:
    """Pull the largest clean rectangle of a region out of a texture and resample it
    to out_w x out_h. Falls back to the region's bounding box."""
    m = mask > 0.5
    if not m.any():
        return np.full((out_h, out_w, texture.shape[-1]), 0.5, np.float32)
    rect = _largest_rect(m)
    y0, x0, y1, x1 = rect
    if (y1 - y0) * (x1 - x0) < 64:
        ys, xs = np.where(m)
        y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    patch = texture[y0:y1, x0:x1]
    # tile the patch to the strip aspect before resampling so detail scale is preserved
    ph, pw = patch.shape[:2]
    reps_x = max(1, int(np.ceil((out_w / out_h) / max(pw / ph, 1e-3))))
    patch = np.concatenate([patch if i % 2 == 0 else patch[:, ::-1] for i in range(reps_x)], 1)
    return resize(patch, out_w, out_h)


def _largest_rect(m: np.ndarray, max_side: int = 256):
    """Largest axis-aligned rectangle fully inside a mask (histogram method on a
    downsampled mask). Returns y0, x0, y1, x1 in full-res pixels."""
    h, w = m.shape
    f = max(1, int(np.ceil(max(h, w) / max_side)))
    small = m[: h // f * f, : w // f * f].reshape(h // f, f, w // f, f).all(axis=(1, 3))
    sh, sw = small.shape
    heights = np.zeros(sw, np.int32)
    best = (0, 0, 0, 0, 0)
    for y in range(sh):
        heights = np.where(small[y], heights + 1, 0)
        stack = []
        for x in range(sw + 1):
            cur = heights[x] if x < sw else 0
            start = x
            while stack and stack[-1][1] >= cur:
                start, hh = stack.pop()
                area = hh * (x - start)
                if area > best[0]:
                    best = (area, y - hh + 1, start, y + 1, x)
            stack.append((start, cur))
    _, y0, x0, y1, x1 = best
    return y0 * f, x0 * f, y1 * f, x1 * f


def resize(img: np.ndarray, w: int, h: int) -> np.ndarray:
    """Bilinear resize (numpy only)."""
    ih, iw = img.shape[:2]
    if ih == h and iw == w:
        return img.astype(np.float32)
    ys = (np.arange(h) + 0.5) * ih / h - 0.5
    xs = (np.arange(w) + 0.5) * iw / w - 0.5
    y0 = np.clip(np.floor(ys).astype(int), 0, ih - 1)
    x0 = np.clip(np.floor(xs).astype(int), 0, iw - 1)
    y1 = np.clip(y0 + 1, 0, ih - 1)
    x1 = np.clip(x0 + 1, 0, iw - 1)
    wy = np.clip(ys - y0, 0, 1)[:, None, None]
    wx = np.clip(xs - x0, 0, 1)[None, :, None]
    a = img[y0][:, x0]
    b = img[y0][:, x1]
    c = img[y1][:, x0]
    d = img[y1][:, x1]
    out = (a * (1 - wx) + b * wx) * (1 - wy) + (c * (1 - wx) + d * wx) * wy
    return out.astype(np.float32)


def make_tileable_u(patch: np.ndarray, blend_px: int = 32) -> np.ndarray:
    """Seamless along U: cross-fade the right edge into the left edge."""
    h, w = patch.shape[:2]
    b = int(min(blend_px, w // 3))
    if b < 2:
        return patch
    out = patch[:, : w - b].copy()
    ramp = np.linspace(0, 1, b, dtype=np.float32)[None, :, None]
    out[:, :b] = patch[:, w - b:] * (1 - ramp) + patch[:, :b] * ramp
    return resize(out, w, h)


def make_edge_strip(surface: np.ndarray, out_h: int, wear: float = 0.35) -> dict:
    """Bevel strip from a surface strip: brightened worn centre line + a normal
    map that fakes a rounded 45-degree bevel across the strip height."""
    w = surface.shape[1]
    base = resize(surface, w, out_h)
    v = np.linspace(-1, 1, out_h, dtype=np.float32)
    prof = 1 - np.abs(v)                           # 0 at borders, 1 at centre
    lum = base[..., :3].mean(-1, keepdims=True)
    worn = np.clip(base[..., :3] + wear * prof[:, None, None] * (1 - lum), 0, 1)
    if base.shape[-1] == 4:
        worn = np.concatenate([worn, base[..., 3:]], -1)
    ny = np.clip(v, -0.7, 0.7)                     # tangent-space normal tilts along V
    nz = np.sqrt(1 - ny ** 2)
    normal = np.zeros((out_h, w, 3), np.float32)
    normal[..., 0] = 0.5
    normal[..., 1] = (ny[:, None] * -0.5 + 0.5)
    normal[..., 2] = nz[:, None] * 0.5 + 0.5
    rough = np.clip(0.6 - 0.3 * prof, 0, 1)[:, None].repeat(w, 1)
    return {"BC": worn, "N": normal, "R": rough}


def height_to_normal(height: np.ndarray, strength: float = 2.0) -> np.ndarray:
    gy, gx = np.gradient(height.astype(np.float32))
    n = np.stack([-gx * strength, gy * strength, np.ones_like(height)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    return n * 0.5 + 0.5


def build_sheet(layout: TrimLayout, strip_sources: Dict[str, Dict[str, np.ndarray]],
                blend_px: int = 32, fill=(0.5, 0.5, 0.5)) -> Dict[str, np.ndarray]:
    """Compose the sheet's channel images.

    strip_sources: {strip.name: {"BC": img, "N": img?, "R": img?, "M": img?, "AO": img?}}
    Images are already cropped patches of any size; they are tiled/resized to fit.
    Missing roughness is derived from albedo luminance variance; missing normal
    from albedo luminance (a weak height guess).
    Returns {"BC","N","ORM","ID"} full-resolution float images (ORM = AO,R,M).
    """
    R = layout.resolution
    bc = np.zeros((R, R, 3), np.float32) + np.array(fill, np.float32)
    nrm = np.zeros((R, R, 3), np.float32) + np.array([0.5, 0.5, 1.0], np.float32)
    orm = np.zeros((R, R, 3), np.float32) + np.array([1.0, 0.6, 0.0], np.float32)
    idm = np.zeros((R, R, 3), np.float32)
    from .colorid import distinct_palette
    pal = distinct_palette(max(len(layout.strips), 1))
    surfaces: Dict[str, Dict[str, np.ndarray]] = {}
    for i, s in enumerate(layout.strips):
        y0, y1 = s.y_px, s.y_px + s.h_px
        src = strip_sources.get(s.name) or (strip_sources.get(s.name.replace("_edge", "_surface"))
                                              if s.kind == "edge" else None)
        if s.kind == "edge" and s.category in surfaces:
            sset = make_edge_strip(surfaces[s.category]["BC"], s.h_px)
        elif src is not None and "BC" in src:
            sset = {}
            for ch, img in src.items():
                im = img if img.ndim == 3 else img[..., None]
                sset[ch] = make_tileable_u(resize(im, R, s.h_px), blend_px)
                if img.ndim == 2:
                    sset[ch] = sset[ch][..., 0]
        else:
            sset = {"BC": np.zeros((s.h_px, R, 3), np.float32) + np.array(fill, np.float32)}
        b = sset["BC"][..., :3]
        if s.kind == "surface":
            surfaces[s.category] = sset
        lum = b.mean(-1)
        if "N" not in sset:
            sset["N"] = height_to_normal(blur(lum, 1), 1.5)
        if "R" not in sset:
            var = np.abs(lum - blur(lum, 4))
            base_r = 0.35 if s.category.startswith("metal") or s.category in ("plastic", "glass") else 0.75
            sset["R"] = np.clip(base_r + var * 2.0, 0.05, 1.0)
        metal = sset.get("M")
        if metal is None:
            metal = np.full(lum.shape, 1.0 if s.category == "metal_bare" else 0.0, np.float32)
        ao = sset.get("AO")
        if ao is None:
            ao = np.clip(0.75 + (lum - blur(lum, 6)) * 2.0, 0.4, 1.0)
        bc[y0:y1] = b
        nrm[y0:y1] = sset["N"][..., :3]
        orm[y0:y1, :, 0] = ao if ao.ndim == 2 else ao[..., 0]
        orm[y0:y1, :, 1] = sset["R"] if sset["R"].ndim == 2 else sset["R"][..., 0]
        orm[y0:y1, :, 2] = metal if metal.ndim == 2 else metal[..., 0]
        idm[y0:y1] = pal[i]
    # bleed strips into padding so mips don't pull in grey
    _bleed_padding(layout, bc, nrm, orm)
    return {"BC": bc, "N": nrm, "ORM": orm, "ID": idm}


def _bleed_padding(layout: TrimLayout, *imgs: np.ndarray) -> None:
    for s in layout.strips:
        half = layout.padding_px // 2
        top = max(0, s.y_px - half)
        bot = min(layout.resolution, s.y_px + s.h_px + half)
        for im in imgs:
            im[top:s.y_px] = im[s.y_px]
            im[s.y_px + s.h_px:bot] = im[s.y_px + s.h_px - 1]


def tile_preview(strip_img: np.ndarray, reps: int = 3) -> np.ndarray:
    """3x horizontal repeat for seam checking."""
    return np.concatenate([strip_img] * reps, 1)

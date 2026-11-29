"""Procedural icon set (numpy + zlib PNG writer, no Pillow).

Run `python -m trimforge_max.icons` (or icons.generate()) to regenerate
trimforge_max/icons/*.png and the macroScript toolbar icons.
"""
import os
import struct
import zlib

import numpy as np

TEAL = (0.16, 0.75, 0.70)
ORANGE = (0.96, 0.55, 0.20)
LIGHT = (0.88, 0.90, 0.92)
DARK = (0.16, 0.17, 0.19)


def write_png(path, rgba):
    a = np.clip(np.asarray(rgba, np.float32) * 255 + 0.5, 0, 255).astype(np.uint8)
    if a.shape[-1] == 3:
        a = np.concatenate([a, np.full(a.shape[:2] + (1,), 255, np.uint8)], -1)
    h, w = a.shape[:2]
    raw = b"".join(b"\x00" + a[y].tobytes() for y in range(h))

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)
    return path


class Canvas(object):
    """Supersampled RGBA canvas with a few vector-ish primitives."""

    def __init__(self, size, ss=4):
        self.size, self.ss = size, ss
        n = size * ss
        self.img = np.zeros((n, n, 4), np.float32)
        y, x = np.mgrid[0:n, 0:n].astype(np.float32)
        self.x = (x + 0.5) / n   # 0-1 coordinates
        self.y = (y + 0.5) / n

    def fill(self, mask, color, alpha=1.0):
        m = mask.astype(np.float32) * alpha
        for i in range(3):
            self.img[..., i] = self.img[..., i] * (1 - m) + color[i] * m
        self.img[..., 3] = np.maximum(self.img[..., 3], m)

    def rrect(self, x0, y0, x1, y1, r, color, alpha=1.0):
        cx = np.clip(self.x, x0 + r, x1 - r)
        cy = np.clip(self.y, y0 + r, y1 - r)
        d = np.hypot(self.x - cx, self.y - cy)
        self.fill((d <= r) & (self.x >= x0) & (self.x <= x1) & (self.y >= y0) & (self.y <= y1), color, alpha)

    def circle(self, cx, cy, r, color, alpha=1.0, ring=0.0):
        d = np.hypot(self.x - cx, self.y - cy)
        m = d <= r
        if ring:
            m &= d >= r - ring
        self.fill(m, color, alpha)

    def line(self, x0, y0, x1, y1, w, color, alpha=1.0):
        px, py = self.x - x0, self.y - y0
        dx, dy = x1 - x0, y1 - y0
        t = np.clip((px * dx + py * dy) / max(dx * dx + dy * dy, 1e-9), 0, 1)
        d = np.hypot(px - t * dx, py - t * dy)
        self.fill(d <= w / 2, color, alpha)

    def result(self):
        s, n = self.ss, self.size
        return self.img.reshape(n, s, n, s, 4).mean((1, 3))


def glyph_logo(c):
    """Stacked trim strips with a diagonal UV cut: teal strips + orange edge strip."""
    c.rrect(0.04, 0.04, 0.96, 0.96, 0.18, DARK)
    c.rrect(0.16, 0.18, 0.84, 0.36, 0.04, TEAL)
    c.rrect(0.16, 0.42, 0.84, 0.54, 0.03, TEAL, 0.8)
    c.rrect(0.16, 0.60, 0.84, 0.66, 0.02, ORANGE)
    c.rrect(0.16, 0.72, 0.84, 0.82, 0.03, TEAL, 0.6)
    c.line(0.30, 0.86, 0.70, 0.12, 0.05, LIGHT, 0.9)


def glyph(name, c):
    if name == "logo":
        return glyph_logo(c)
    if name == "project":
        c.rrect(0.12, 0.22, 0.88, 0.84, 0.08, TEAL)
        c.rrect(0.12, 0.14, 0.46, 0.30, 0.06, TEAL)
        c.rrect(0.22, 0.40, 0.78, 0.48, 0.03, DARK)
    elif name == "scale":
        c.line(0.15, 0.85, 0.85, 0.15, 0.10, TEAL)
        for t in (0.3, 0.5, 0.7):
            c.line(t - 0.08, 1 - t - 0.08, t + 0.02, 1 - t + 0.02, 0.06, LIGHT)
        c.circle(0.80, 0.20, 0.10, ORANGE)
    elif name == "names":
        c.rrect(0.10, 0.30, 0.90, 0.70, 0.10, TEAL)
        c.line(0.25, 0.50, 0.60, 0.50, 0.08, DARK)
        c.line(0.70, 0.36, 0.70, 0.64, 0.06, ORANGE)
    elif name == "dims":
        c.rrect(0.25, 0.25, 0.75, 0.75, 0.04, TEAL, 0.9)
        c.line(0.10, 0.88, 0.90, 0.88, 0.05, ORANGE)
        c.line(0.10, 0.80, 0.10, 0.96, 0.05, ORANGE)
        c.line(0.90, 0.80, 0.90, 0.96, 0.05, ORANGE)
    elif name == "colorid":
        c.circle(0.36, 0.38, 0.22, (0.95, 0.25, 0.35))
        c.circle(0.64, 0.38, 0.22, (0.25, 0.85, 0.40), 0.85)
        c.circle(0.50, 0.64, 0.22, (0.25, 0.50, 0.95), 0.85)
    elif name == "trim":
        c.rrect(0.10, 0.12, 0.90, 0.34, 0.04, TEAL)
        c.rrect(0.10, 0.40, 0.90, 0.56, 0.04, TEAL, 0.75)
        c.rrect(0.10, 0.62, 0.90, 0.68, 0.02, ORANGE)
        c.rrect(0.10, 0.74, 0.90, 0.88, 0.04, TEAL, 0.55)
    elif name == "substance":
        c.circle(0.50, 0.50, 0.38, TEAL)
        c.circle(0.50, 0.50, 0.38, ORANGE, ring=0.08)
        c.rrect(0.36, 0.36, 0.64, 0.64, 0.06, DARK)
    elif name == "viewer":
        c.circle(0.50, 0.50, 0.40, TEAL, ring=0.09)
        c.circle(0.50, 0.50, 0.16, ORANGE)
    elif name == "help":
        c.circle(0.50, 0.50, 0.44, TEAL)
        c.line(0.40, 0.36, 0.50, 0.28, 0.10, DARK)
        c.line(0.50, 0.28, 0.60, 0.38, 0.10, DARK)
        c.line(0.60, 0.38, 0.50, 0.55, 0.10, DARK)
        c.circle(0.50, 0.72, 0.06, DARK)
    elif name == "render":
        c.rrect(0.08, 0.20, 0.92, 0.80, 0.08, TEAL)
        c.circle(0.50, 0.50, 0.20, DARK)
        c.circle(0.50, 0.50, 0.12, ORANGE)
        c.rrect(0.70, 0.12, 0.86, 0.22, 0.03, TEAL)
    elif name == "drop":
        c.rrect(0.12, 0.12, 0.88, 0.88, 0.12, TEAL, ring_alpha(c))
        c.line(0.50, 0.25, 0.50, 0.65, 0.10, ORANGE)
        c.line(0.32, 0.50, 0.50, 0.68, 0.10, ORANGE)
        c.line(0.68, 0.50, 0.50, 0.68, 0.10, ORANGE)
    else:
        c.circle(0.5, 0.5, 0.4, TEAL)


def ring_alpha(_c):
    return 0.35


ICON_NAMES = ["logo", "project", "scale", "names", "dims", "colorid", "trim", "substance",
              "viewer", "help", "render", "drop"]


def render_icon(name, size):
    c = Canvas(size)
    glyph(name, c)
    return c.result()


def generate(out_dir=None):
    out_dir = out_dir or os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons")
    if not os.path.isdir(out_dir):
        os.makedirs(out_dir)
    written = []
    for n in ICON_NAMES:
        written.append(write_png(os.path.join(out_dir, n + ".png"), render_icon(n, 32)))
    written.append(write_png(os.path.join(out_dir, "logo_64.png"), render_icon("logo", 64)))
    written.append(write_png(os.path.join(out_dir, "logo_128.png"), render_icon("logo", 128)))
    # macroScript toolbar icons: Max looks for <name>_24i.bmp/_16i.bmp in usericons;
    # since 2017 PNGs named <name>_24.png / _16.png work too (+ _on variants optional).
    written.append(write_png(os.path.join(out_dir, "TrimForge_24.png"), render_icon("logo", 24)))
    written.append(write_png(os.path.join(out_dir, "TrimForge_16.png"), render_icon("logo", 16)))
    written.append(write_png(os.path.join(out_dir, "TrimForge_32.png"), render_icon("logo", 32)))
    return written


if __name__ == "__main__":
    for p in generate():
        print(p)

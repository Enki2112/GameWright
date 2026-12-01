"""Scale sheets: a prop's real size drawn next to a person, a door and the level's step and cover heights.

    python -m gamewright scale-sheet <prop.spec.json | props folder> [--image concept.png] [--front] [--out folder]

For each spec file it writes, next to the spec (or in --out):
    <id>.scale_sheet.png    front, side and top views drawn from the numbers at one true scale, a 1.72 m reference
                            figure, the 1.2 x 2.2 m door, the 0.45 m step, the low-cover band and the 1.92 m capsule,
                            dimension lines, and the concept image beside them (labelled: not to scale)
    <id>.concept_sized.png  the concept image with a size strip under it: W x D x H, role, where the size came from,
                            and a small silhouette lineup at true scale
and, for a folder, props_lineup.png: every prop side by side with the figure.

The numbers come only from the spec file; nothing is measured from the picture, and the picture is never stretched to
fit. With --front (or "concept_view": "front" in the spec) the concept is a straight front view: it is fitted to the
front box by height and the sheet reports when its width-to-height ratio disagrees with the spec by more than 10 %.
Keep these sheets out of image-to-3D inputs: dimension lines and figures would be modelled too.
"""
import argparse
import os
from typing import List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

from . import props as P

FIGURE_H = 1.72        # reference figure (the asset skills' review anchor)
CAPSULE_H, CAPSULE_D = 1.92, 0.84
DOOR_W, DOOR_H = 1.2, 2.2
MAX_STEP = 0.45
LOW_COVER = (0.8, 1.3)

BG, PANEL, INK, MUTED, GRIDC = (13, 17, 28), (22, 28, 42), (236, 240, 247), (139, 150, 172), (40, 48, 66)
ACCENT, DIM = (255, 181, 71), (255, 214, 140)
ROLE_COL = {"low_cover": (111, 179, 138), "full_cover": (63, 143, 106), "walkable": (201, 178, 93), "interactable": (93, 184, 201),
            "blocker": (181, 101, 93), "decor": (154, 143, 184)}
PROP_COL = (93, 156, 201)
W, H = 1920, 1080


def _font(size: int, bold: bool = False, mono: bool = False):
    names = (["consolab.ttf", "consola.ttf", "DejaVuSansMono.ttf"] if mono else
             (["segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"] if bold else ["segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"]))
    for n in names:
        try:
            return ImageFont.truetype(n, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def _m(v: float) -> str:
    return ("%.2f" % v).rstrip("0").rstrip(".") + " m"


def _size_text(size) -> str:
    return " × ".join(("%.2f" % v).rstrip("0").rstrip(".") for v in size) + " m"


def _object_crop(img: Image.Image, pad: float = 0.0) -> Image.Image:
    """The picture cropped to the object, background made transparent: alpha if it has one, else everything that
    differs from the corner colour. `pad` keeps a margin (fraction of the object's size)."""
    im = img.convert("RGBA")
    a = im.getchannel("A")
    if a.getextrema()[0] < 250:
        box = a.point(lambda v: 255 if v > 16 else 0).getbbox()
    else:
        # background = everything joined to the border that is close to the corner colour (holes inside stay object)
        from PIL import ImageFilter
        rgb = im.convert("RGB")
        key = (255, 0, 255)
        for p in ((0, 0), (rgb.width - 1, 0), (0, rgb.height - 1), (rgb.width - 1, rgb.height - 1)):
            if rgb.getpixel(p) != key:
                ImageDraw.floodfill(rgb, p, key, thresh=18)
        r, g, b = rgb.split()
        bgmask = Image.eval(r, lambda v: 255 if v == 255 else 0)
        bgmask = Image.composite(bgmask, Image.new("L", rgb.size, 0), Image.eval(g, lambda v: 255 if v == 0 else 0))
        bgmask = Image.composite(bgmask, Image.new("L", rgb.size, 0), Image.eval(b, lambda v: 255 if v == 255 else 0))
        mask = Image.eval(bgmask, lambda v: 255 - v).filter(ImageFilter.GaussianBlur(0.7))
        box = mask.point(lambda v: 255 if v > 128 else 0).getbbox()
        im.putalpha(mask)
    if not box:
        return im
    if pad:
        px, py = int((box[2] - box[0]) * pad), int((box[3] - box[1]) * pad)
        box = (max(0, box[0] - px), max(0, box[1] - py), min(im.width, box[2] + px), min(im.height, box[3] + py))
    return im.crop(box)


def _arrow_line(d: ImageDraw.ImageDraw, a, b, label: str, font, col=DIM, label_side=1):
    """A dimension line from a to b with end ticks and a centred label."""
    d.line([a, b], fill=col, width=2)
    horiz = abs(a[1] - b[1]) < 1
    t = 7
    for p in (a, b):
        if horiz:
            d.line([(p[0], p[1] - t), (p[0], p[1] + t)], fill=col, width=2)
        else:
            d.line([(p[0] - t, p[1]), (p[0] + t, p[1])], fill=col, width=2)
    mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    tw, th = d.textbbox((0, 0), label, font=font)[2:]
    if horiz:
        x, y = mx - tw / 2, my + (8 if label_side > 0 else -th - 12)
    else:
        x, y = mx + (12 if label_side > 0 else -tw - 12), my - th / 2 - 4
    d.rounded_rectangle([x - 6, y - 2, x + tw + 6, y + th + 6], 5, fill=BG)
    d.text((x, y), label, font=font, fill=col)


def _figure(d: ImageDraw.ImageDraw, x: float, ground: float, s: float, col=(170, 180, 200)):
    """A plain 1.72 m standing figure, feet at (x, ground), s pixels per metre."""
    hh = FIGURE_H * s
    head = 0.115 * FIGURE_H * s
    cx = x
    d.ellipse([cx - head * 0.42, ground - hh, cx + head * 0.42, ground - hh + head], fill=col)
    sh = ground - hh + head * 1.1
    d.rounded_rectangle([cx - 0.21 * s, sh, cx + 0.21 * s, ground - 0.47 * hh], int(0.06 * s), fill=col)       # torso
    d.rounded_rectangle([cx - 0.27 * s, sh + 2, cx - 0.2 * s, sh + 0.33 * hh], int(0.03 * s), fill=col)         # arms
    d.rounded_rectangle([cx + 0.2 * s, sh + 2, cx + 0.27 * s, sh + 0.33 * hh], int(0.03 * s), fill=col)
    d.rounded_rectangle([cx - 0.17 * s, ground - 0.48 * hh, cx - 0.02 * s, ground], int(0.03 * s), fill=col)    # legs
    d.rounded_rectangle([cx + 0.02 * s, ground - 0.48 * hh, cx + 0.17 * s, ground], int(0.03 * s), fill=col)


def _dashed_rect(d, box, col, dash=10, width=2):
    x0, y0, x1, y1 = box
    for (ax, ay, bx, by) in ((x0, y0, x1, y0), (x1, y0, x1, y1), (x0, y1, x1, y1), (x0, y0, x0, y1)):
        length = max(abs(bx - ax), abs(by - ay))
        n = max(1, int(length / dash))
        for k in range(0, n, 2):
            t0, t1 = k / n, min(1.0, (k + 1) / n)
            d.line([(ax + (bx - ax) * t0, ay + (by - ay) * t0), (ax + (bx - ax) * t1, ay + (by - ay) * t1)], fill=col, width=width)


def _concept(spec: dict, image: Optional[str], base: str) -> Optional[str]:
    path = image or spec.get("concept") or ""
    if not path:
        return None
    if not os.path.isabs(path):
        for root in (base, os.path.dirname(base), os.getcwd()):
            if os.path.isfile(os.path.join(root, path)):
                return os.path.join(root, path)
    return path if os.path.isfile(path) else None


def sheet(spec: dict, out_path: str, image: Optional[str] = None, front: bool = False) -> Tuple[str, List[str]]:
    """Draw one scale sheet. Returns (path, notes)."""
    notes = []
    size = spec.get("size_m") or []
    if len(size) != 3:
        raise ValueError("{} has no size_m [W, D, H]; add one to the GDD or the spec file first".format(spec.get("name", spec.get("id"))))
    w, dep, h = (float(v) for v in size)
    role = spec.get("role", "prop")
    col = ROLE_COL.get(role, PROP_COL)
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    f_title, f_big, f_txt, f_small, f_mono = _font(40, True), _font(26, True), _font(21), _font(17), _font(20, mono=True)

    # header
    d.text((48, 30), spec.get("name", spec.get("id", "Prop")), font=f_title, fill=INK)
    sub = "{}  ·  {}  ·  size from: {}{}".format(_size_text(size), role.replace("_", " "), spec.get("authority", "unknown"),
                                                 "  ·  locked" if spec.get("locked") else "")
    d.text((50, 84), sub, font=f_txt, fill=ACCENT)
    d.text((W - 48, 40), "GameWright scale sheet", font=f_small, fill=MUTED, anchor="ra")
    d.text((W - 48, 64), spec.get("id", "") + ".spec.json", font=f_small, fill=MUTED, anchor="ra")

    # ---------------- elevation panel: figure, door, front, side at one scale
    px0, py0, px1, py1 = 40, 130, 1180, 1020
    d.rounded_rectangle([px0, py0, px1, py1], 16, fill=PANEL)
    d.text((px0 + 24, py0 + 16), "FRONT AND SIDE · one true scale", font=f_small, fill=MUTED)
    gap = 0.9
    span = 0.7 + DOOR_W + gap + w + gap + dep + gap + 0.6
    tall = max(h, DOOR_H, CAPSULE_H) + 0.45
    s = min((px1 - px0 - 170) / span, (py1 - py0 - 150) / tall)
    ground = py1 - 70 - max(0.0, (py1 - py0 - 150) - tall * s) / 2   # centre the drawing in the panel
    left = px0 + 110 + max(0.0, (px1 - px0 - 170) - span * s) / 2
    X = lambda m: left + m * s
    Y = lambda m: ground - m * s
    # grid and ruler
    for k in range(0, int(tall / 0.5) + 1):
        y = Y(k * 0.5)
        d.line([(left - 6, y), (px1 - 24, y)], fill=GRIDC, width=1)
        if k % 2 == 0:
            d.text((left - 16, y), "%d m" % (k // 2), font=f_small, fill=MUTED, anchor="rm")
    d.rectangle([X(-0.6), Y(LOW_COVER[1]), px1 - 24, Y(LOW_COVER[0])], fill=(28, 46, 44))
    d.text((px1 - 30, Y(LOW_COVER[1]) + 4), "low cover 0.8–1.3 m", font=f_small, fill=(111, 179, 138), anchor="ra")
    for v, label, c in ((MAX_STEP, "step 0.45 m", (201, 178, 93)), (CAPSULE_H, "capsule 1.92 m", (120, 160, 230))):
        for xx in range(int(left), int(px1 - 24), 14):
            d.line([(xx, Y(v)), (xx + 7, Y(v))], fill=c, width=1)
        d.text((px1 - 30, Y(v) - 22), label, font=f_small, fill=c, anchor="ra")
    d.line([(left - 6, ground), (px1 - 24, ground)], fill=MUTED, width=3)
    # figure and door
    _figure(d, X(0.25), ground, s)
    d.text((X(0.25), ground + 12), "1.72 m figure", font=f_small, fill=MUTED, anchor="ma")
    dx = 0.7
    _dashed_rect(d, (X(dx), Y(DOOR_H), X(dx + DOOR_W), ground), (63, 182, 139))
    d.text((X(dx + DOOR_W / 2), ground + 12), "door 1.2 × 2.2", font=f_small, fill=(63, 182, 139), anchor="ma")
    # front
    fx = dx + DOOR_W + gap
    front_box = [X(fx), Y(h), X(fx + w), ground]
    concept = _concept(spec, image, spec.get("_base", os.getcwd()))
    use_front = (front or spec.get("concept_view") == "front") and concept
    if use_front:
        crop = _object_crop(Image.open(concept))
        ratio_img, ratio_spec = crop.width / crop.height, w / h
        if abs(ratio_img / ratio_spec - 1) > 0.10:
            notes.append("{}: the front view is {:.2f}:1 wide-to-tall but the spec is {:.2f}:1; check the width or the height".format(
                spec.get("name"), ratio_img, ratio_spec))
        th = int(front_box[3] - front_box[1])
        tw = max(1, int(crop.width * th / crop.height))
        pic = crop.resize((tw, th), Image.LANCZOS)
        cxm = (front_box[0] + front_box[2]) / 2
        img.paste(pic, (int(cxm - tw / 2), int(front_box[1])), pic)
        d.rectangle(front_box, outline=col, width=3)
    else:
        d.rectangle(front_box, fill=tuple(int(c * 0.55) for c in col), outline=col, width=3)
    d.text(((front_box[0] + front_box[2]) / 2, ground + 12), "front", font=f_small, fill=INK, anchor="ma")
    # side
    sx = fx + w + gap
    side_box = [X(sx), Y(h), X(sx + dep), ground]
    d.rectangle(side_box, fill=tuple(int(c * 0.4) for c in col), outline=col, width=3)
    d.text(((side_box[0] + side_box[2]) / 2, ground + 12), "side", font=f_small, fill=INK, anchor="ma")
    # dimensions
    _arrow_line(d, (front_box[0], front_box[1] - 26), (front_box[2], front_box[1] - 26), "W " + _m(w), f_mono, label_side=-1)
    _arrow_line(d, (side_box[0], side_box[1] - 26), (side_box[2], side_box[1] - 26), "D " + _m(dep), f_mono, label_side=-1)
    _arrow_line(d, (side_box[2] + 22, side_box[1]), (side_box[2] + 22, ground), "H " + _m(h), f_mono)

    # ---------------- concept panel
    cx0, cy0, cx1, cy1 = 1210, 130, 1880, 640
    d.rounded_rectangle([cx0, cy0, cx1, cy1], 16, fill=PANEL)
    if concept:
        d.text((cx0 + 24, cy0 + 16), "CONCEPT · not to scale" if not use_front else "CONCEPT · used as the front view", font=f_small, fill=MUTED)
        pic = _object_crop(Image.open(concept))
        box_w, box_h = cx1 - cx0 - 60, cy1 - cy0 - 110
        k = min(box_w / pic.width, box_h / pic.height)
        pic = pic.resize((max(1, int(pic.width * k)), max(1, int(pic.height * k))), Image.LANCZOS)
        img.paste(pic, (int((cx0 + cx1) / 2 - pic.width / 2), int(cy0 + 50 + (box_h - pic.height) / 2)), pic)
        d.text((cx0 + 24, cy1 - 38), os.path.basename(concept), font=f_small, fill=MUTED)
    else:
        d.text(((cx0 + cx1) / 2, (cy0 + cy1) / 2), "No concept image\nadd 'concept: path.png' to the GDD bullet", font=f_txt,
               fill=MUTED, anchor="mm", align="center")

    # ---------------- top view and facts
    tx0, ty0, tx1, ty1 = 1210, 660, 1880, 1020
    d.rounded_rectangle([tx0, ty0, tx1, ty1], 16, fill=PANEL)
    d.text((tx0 + 24, ty0 + 16), "TOP · footprint and capsule", font=f_small, fill=MUTED)
    area = (tx0 + 30, ty0 + 56, tx0 + 330, ty1 - 30)
    ts = min((area[2] - area[0]) / (w + CAPSULE_D + 0.6), (area[3] - area[1]) / max(dep, CAPSULE_D))
    ox, oy = area[0], (area[1] + area[3]) / 2
    for gx in range(0, int((area[2] - area[0]) / ts) + 1):
        d.line([(ox + gx * ts, area[1]), (ox + gx * ts, area[3])], fill=GRIDC)
    d.rectangle([ox, oy - dep * ts / 2, ox + w * ts, oy + dep * ts / 2], fill=tuple(int(c * 0.55) for c in col), outline=col, width=3)
    ccx = ox + (w + 0.3 + CAPSULE_D / 2) * ts
    d.ellipse([ccx - CAPSULE_D * ts / 2, oy - CAPSULE_D * ts / 2, ccx + CAPSULE_D * ts / 2, oy + CAPSULE_D * ts / 2], outline=(120, 160, 230), width=3)
    d.text((ccx, oy + CAPSULE_D * ts / 2 + 8), "capsule 0.84 m wide", font=f_small, fill=(120, 160, 230), anchor="ma")
    rooms = ", ".join("{} ×{}".format(r["room"], r.get("count", 1)) for r in spec.get("rooms", [])) or "none"
    facts = [("Size", _size_text(size)), ("Tolerance", "± " + _m(float(spec.get("tolerance_m", 0.02)))),
             ("Pivot", spec.get("pivot", "base_center").replace("_", " ")), ("Collision", spec.get("collision", "box")),
             ("Place", spec.get("place") or P.default_place(role)), ("Rooms", rooms)]
    fy = ty0 + 56
    for k_, v in facts:
        d.text((tx0 + 360, fy), k_, font=f_small, fill=MUTED)
        d.text((tx0 + 470, fy), v if len(v) < 34 else v[:33] + "…", font=f_small, fill=INK)
        fy += 30
    checks = []
    if role == "low_cover" and not LOW_COVER[0] <= h <= LOW_COVER[1]:
        checks.append("low cover outside 0.8–1.3 m")
    if role == "full_cover" and h < CAPSULE_H:
        checks.append("full cover shorter than the capsule")
    if role == "walkable" and h > MAX_STEP:
        checks.append("needs a jump or ramp (> 0.45 m step)")
    checks += [n.split(": ", 1)[1] for n in notes]
    d.text((tx0 + 360, fy + 8), ("Check: " + "; ".join(checks)) if checks else "Checks: role height OK",
           font=f_small, fill=(255, 120, 100) if checks else (111, 179, 138))

    d.text((48, H - 44), "Sizes come from the spec file, never from the picture. Keep this sheet out of image-to-3D inputs.",
           font=f_small, fill=MUTED)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    img.save(out_path)
    return out_path, notes


def concept_sized(spec: dict, out_path: str, image: Optional[str] = None) -> Optional[str]:
    """The concept image with a size strip under it (W x D x H, role, authority, a true-scale silhouette lineup)."""
    concept = _concept(spec, image, spec.get("_base", os.getcwd()))
    if not concept or len(spec.get("size_m") or []) != 3:
        return None
    w, dep, h = (float(v) for v in spec["size_m"])
    pic = _object_crop(Image.open(concept), 0.12)
    flat = Image.new("RGB", pic.size, BG)
    flat.paste(pic, (0, 0), pic)
    pic = flat
    k = 1000 / max(pic.width, pic.height)
    pic = pic.resize((int(pic.width * k), int(pic.height * k)), Image.LANCZOS)
    strip = 230
    out = Image.new("RGB", (max(pic.width, 1000), pic.height + strip), BG)
    out.paste(pic, ((out.width - pic.width) // 2, 0))
    d = ImageDraw.Draw(out)
    col = ROLE_COL.get(spec.get("role", "prop"), PROP_COL)
    y0 = pic.height
    d.rectangle([0, y0, out.width, out.height], fill=PANEL)
    d.text((28, y0 + 20), spec.get("name", ""), font=_font(34, True), fill=INK)
    d.text((28, y0 + 66), "W × D × H  " + _size_text(spec["size_m"]), font=_font(30, mono=True), fill=ACCENT)
    d.text((28, y0 + 112), "{} · size from: {} · tolerance ± {}".format(spec.get("role", "prop").replace("_", " "),
                                                                         spec.get("authority", "unknown"), _m(float(spec.get("tolerance_m", 0.02)))),
           font=_font(20), fill=MUTED)
    d.text((28, y0 + strip - 36), "Concept not to scale; the size strip is.", font=_font(17), fill=MUTED)
    # silhouette lineup: figure + front box, true scale
    s = (strip - 50) / max(FIGURE_H, h)
    ground = out.height - 22
    xr = out.width - 40 - w * s
    _figure(d, xr - 0.6 * s, ground, s)
    d.rectangle([xr, ground - h * s, xr + w * s, ground], fill=tuple(int(c * 0.55) for c in col), outline=col, width=2)
    d.line([(xr - 1.1 * s, ground), (out.width - 20, ground)], fill=MUTED, width=2)
    out.save(out_path)
    return out_path


def lineup(specs: List[dict], out_path: str) -> str:
    """Every sized prop's front box side by side with the reference figure, one true scale."""
    sized = [x for x in specs if len(x.get("size_m") or []) == 3]
    span = 1.0 + sum(float(x["size_m"][0]) + 0.6 for x in sized)
    tall = max([FIGURE_H, DOOR_H] + [float(x["size_m"][2]) for x in sized]) + 0.6
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.text((48, 30), "Props lineup · one true scale", font=_font(40, True), fill=INK)
    s = min((W - 200) / span, (H - 260) / tall)
    ground = H - 120 - max(0.0, (H - 260) - tall * s) / 2
    for k in range(0, int(tall / 0.5) + 1):
        y = ground - k * 0.5 * s
        d.line([(80, y), (W - 40, y)], fill=GRIDC)
        if k % 2 == 0:
            d.text((70, y), "%d m" % (k // 2), font=_font(17), fill=MUTED, anchor="rm")
    d.line([(80, ground), (W - 40, ground)], fill=MUTED, width=3)
    x = 100
    _figure(d, x + 0.25 * s, ground, s)
    d.text((x + 0.25 * s, ground + 12), "1.72 m", font=_font(17), fill=MUTED, anchor="ma")
    x += 1.0 * s
    for sp in sized:
        w, _dep, h = (float(v) for v in sp["size_m"])
        col = ROLE_COL.get(sp.get("role", "prop"), PROP_COL)
        d.rectangle([x, ground - h * s, x + w * s, ground], fill=tuple(int(c * 0.55) for c in col), outline=col, width=3)
        d.text((x + w * s / 2, ground + 12), sp.get("name", sp["id"]), font=_font(17, True), fill=INK, anchor="ma")
        d.text((x + w * s / 2, ground + 36), _size_text(sp["size_m"]), font=_font(16), fill=MUTED, anchor="ma")
        x += (w + 0.6) * s
    img.save(out_path)
    return out_path


def main(args=None) -> int:
    ap = argparse.ArgumentParser(prog="gamewright scale-sheet", description="Draw scale sheets from GameWright prop spec files.")
    ap.add_argument("spec", help="a <prop>.spec.json, or a props folder")
    ap.add_argument("--image", default="", help="concept image (default: the spec's 'concept')")
    ap.add_argument("--front", action="store_true", help="the concept is a straight front view: fit it to the front box and check its proportions")
    ap.add_argument("--out", default="", help="output folder (default: next to the spec files)")
    a = ap.parse_args(args)
    paths = ([os.path.join(a.spec, n) for n in sorted(os.listdir(a.spec)) if n.endswith(".spec.json")]
             if os.path.isdir(a.spec) else [a.spec])
    if not paths:
        print("No *.spec.json in {}. Run: python -m gamewright <GDD.md> --out <folder> (it writes <folder>/props/).".format(a.spec))
        return 1
    specs, made, fails = [], 0, 0
    for path in paths:
        sp = P.load(path)
        base = os.path.dirname(os.path.abspath(path))
        sp["_base"] = base
        out_dir = a.out or base
        try:
            sheet_path, notes = sheet(sp, os.path.join(out_dir, sp["id"] + ".scale_sheet.png"), a.image or None, a.front)
        except ValueError as e:
            print("skipped: {}".format(e))
            fails += 1
            continue
        sized = concept_sized(sp, os.path.join(out_dir, sp["id"] + ".concept_sized.png"), a.image or None)
        for n in notes:
            print("check: " + n)
        print("{}: {}{}".format(sp["name"], sheet_path, " + " + sized if sized else ""))
        sp.pop("_base", None)
        if not sp.get("locked"):
            sp["scale_sheet"] = os.path.relpath(sheet_path, base).replace("\\", "/")
            P.save(sp, path)
        specs.append(sp)
        made += 1
    if len(specs) > 1:
        print("lineup: " + lineup(specs, os.path.join(a.out or os.path.dirname(os.path.abspath(paths[0])), "props_lineup.png")))
    return 0 if made and not fails else (1 if not made else 0)


if __name__ == "__main__":
    raise SystemExit(main())

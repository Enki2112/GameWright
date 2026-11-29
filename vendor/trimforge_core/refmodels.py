"""Scale reference models and preset scenes, described as simple primitives in
centimetres (Z up, Y forward, origin on the ground at the model's centre).

Every host (Blender, 3ds Max, web) builds these with its own primitives, so the
proxies are identical everywhere. Proportions follow typical real-world sizes
(see scale.REFERENCE_CM); they are deliberately abstract so they are never
mistaken for shippable assets.

Primitive: {"shape": box|cylinder|sphere|capsule, "size": [x, y, z] (cm, full
extents; cylinder/capsule use x as diameter, z as height), "pos": [x, y, z]
(centre, cm), "rot": [rx, ry, rz] degrees (optional), "tone": 0-1 grey shade}
"""
import copy
from typing import Dict, List


def _b(sx, sy, sz, x=0.0, y=0.0, z=None, tone=0.6, rot=None):
    return {"shape": "box", "size": [sx, sy, sz], "pos": [x, y, sz / 2 if z is None else z],
            "rot": rot or [0, 0, 0], "tone": tone}


def _c(d, h, x=0.0, y=0.0, z=None, tone=0.6, rot=None):
    return {"shape": "cylinder", "size": [d, d, h], "pos": [x, y, h / 2 if z is None else z],
            "rot": rot or [0, 0, 0], "tone": tone}


def _s(d, x=0.0, y=0.0, z=0.0, tone=0.6):
    return {"shape": "sphere", "size": [d, d, d], "pos": [x, y, z], "rot": [0, 0, 0], "tone": tone}


def _k(d, h, x=0.0, y=0.0, z=None, tone=0.6, rot=None):
    return {"shape": "capsule", "size": [d, d, h], "pos": [x, y, h / 2 if z is None else z],
            "rot": rot or [0, 0, 0], "tone": tone}


def human(height=175.0, tone=0.62):
    """Mannequin scaled from an 8-heads canon; eye height ~93%."""
    u = height / 8.0
    sh = height * 0.25 / 1.0  # shoulder width ~ 0.25 * height
    parts = [
        _s(u * 0.95, 0, 0, height - u * 0.5, tone),                         # head
        _c(u * 0.38, u * 0.35, 0, 0, height - u * 1.1, tone),              # neck
        _b(sh, u * 0.75, u * 2.2, 0, 0, height - u * 2.45, tone),           # torso
        _b(sh * 0.85, u * 0.7, u * 0.9, 0, 0, height - u * 4.0, tone),      # pelvis
        _k(u * 0.55, u * 3.9, -sh * 0.22, 0, u * 2.0, tone),               # legs
        _k(u * 0.55, u * 3.9, sh * 0.22, 0, u * 2.0, tone),
        _k(u * 0.38, u * 3.3, -sh * 0.62, 0, height - u * 3.05, tone),     # arms
        _k(u * 0.38, u * 3.3, sh * 0.62, 0, height - u * 3.05, tone),
        _b(u * 0.45, u * 1.1, u * 0.3, -sh * 0.22, u * 0.25, u * 0.15, tone),  # feet
        _b(u * 0.45, u * 1.1, u * 0.3, sh * 0.22, u * 0.25, u * 0.15, tone),
    ]
    return parts


def capsule_player(d=84.0, h=192.0):
    return [_k(d, h, tone=0.85)]


def dog():
    return [_b(28, 75, 30, 0, 0, 52), _b(22, 28, 22, 0, 45, 72), _b(12, 14, 10, 0, 62, 68),
            _c(9, 40, -9, 28, 20), _c(9, 40, 9, 28, 20), _c(9, 40, -9, -28, 20), _c(9, 40, 9, -28, 20),
            _c(5, 30, 0, -45, 62, rot=[60, 0, 0])]


def horse():
    return [_b(55, 170, 70, 0, 0, 120), _b(30, 60, 30, 0, 95, 165, rot=[-40, 0, 0]), _b(24, 55, 25, 0, 125, 185),
            _c(16, 90, -18, 65, 45), _c(16, 90, 18, 65, 45), _c(16, 90, -18, -65, 45), _c(16, 90, 18, -65, 45)]


def car():
    return [_b(182, 470, 65, 0, 0, 62), _b(165, 250, 50, 0, -20, 118, tone=0.5),
            _c(66, 22, -80, 150, 33, rot=[0, 90, 0], tone=0.3), _c(66, 22, 80, 150, 33, rot=[0, 90, 0], tone=0.3),
            _c(66, 22, -80, -140, 33, rot=[0, 90, 0], tone=0.3), _c(66, 22, 80, -140, 33, rot=[0, 90, 0], tone=0.3)]


def truck():
    return [_b(250, 220, 260, 0, 290, 170), _b(250, 600, 280, 0, -120, 190, tone=0.7)] + [
        _c(100, 30, sx * 110, sy, 50, rot=[0, 90, 0], tone=0.3) for sx in (-1, 1) for sy in (320, -50, -300)]


def motorbike():
    return [_c(62, 12, 0, 70, 31, rot=[0, 90, 0], tone=0.3), _c(62, 12, 0, -70, 31, rot=[0, 90, 0], tone=0.3),
            _b(30, 120, 35, 0, 0, 65), _b(25, 60, 12, 0, -20, 88), _b(70, 6, 6, 0, 55, 100)]


def door():
    return [_b(84, 4, 203, tone=0.7), _b(100, 12, 6, 0, 0, 206, tone=0.5),
            _b(6, 12, 209, -47, 0, None, 0.5), _b(6, 12, 209, 47, 0, None, 0.5)]


def table():
    return [_b(150, 90, 4, 0, 0, 73)] + [_b(6, 6, 71, sx * 68, sy * 38) for sx in (-1, 1) for sy in (-1, 1)]


def chair():
    return [_b(45, 45, 5, 0, 0, 45), _b(45, 5, 45, 0, -20, 70)] + [
        _b(4, 4, 43, sx * 19, sy * 19) for sx in (-1, 1) for sy in (-1, 1)]


def bed():
    return [_b(160, 205, 30, 0, 0, 35), _b(160, 205, 20, 0, 0, 60, tone=0.8), _b(160, 8, 100, 0, -100, None, 0.5)]


def sofa():
    return [_b(210, 90, 42), _b(210, 20, 45, 0, -35, 64), _b(20, 90, 22, -95, 0, 53), _b(20, 90, 22, 95, 0, 53)]


def kitchen_counter():
    return [_b(240, 60, 87), _b(244, 64, 4, 0, 0, 89, tone=0.8)]


def house():
    """Two-storey detached house, 10 x 8 m footprint, ridge ~8.5 m."""
    parts = [_b(1000, 800, 600, tone=0.7),
             _b(1040, 470, 20, 0, -210, 700, rot=[-32, 0, 0], tone=0.45),
             _b(1040, 470, 20, 0, 210, 700, rot=[32, 0, 0], tone=0.45),
             _b(100, 6, 210, 0, 401, None, 0.35)]
    for x in (-300, 300):
        for z in (150, 450):
            parts.append(_b(120, 6, 140, x, 401, z, 0.85))
    return parts


def building(floors=4, floor_h=350.0):
    w, d = 2000.0, 1500.0
    parts = [_b(w, d, floors * floor_h, tone=0.65)]
    for f in range(floors):
        z = f * floor_h + floor_h * 0.55
        for i in range(8):
            parts.append(_b(150, 6, 180, -w / 2 + 125 + i * 250, d / 2 + 1, z, 0.85))
    parts.append(_b(220, 6, 260, 0, d / 2 + 2, None, 0.35))
    return parts


def container():
    return [_b(244, 606, 259, tone=0.55)]


def pallet():
    return [_b(80, 120, 14.4, tone=0.7)]


def crate():
    return [_b(80, 60, 60, tone=0.7)]


def barrel():
    return [_c(57, 88, tone=0.55)]


def rifle():
    """~92 cm rifle lying along Y, held at 140 cm for readability."""
    z = 140.0
    return [_b(5, 50, 7, 0, 0, z), _c(2.5, 42, 0, 46, z, rot=[90, 0, 0], tone=0.3),
            _b(5, 22, 12, 0, -34, z - 2), _b(3.5, 6, 18, 0, -4, z - 11, rot=[20, 0, 0]), _b(4, 8, 14, 0, 8, z - 10)]


def pistol():
    z = 140.0
    return [_b(3, 20, 4, 0, 0, z), _b(3, 4.5, 11, 0, -6, z - 6, rot=[-15, 0, 0])]


def sword():
    z = 100.0
    return [_b(0.8, 5, 80, 0, 0, z + 50, tone=0.85), _b(2, 20, 2.5, 0, 0, z + 9), _c(3, 18, 0, 0, z, tone=0.35)]


def tree():
    return [_c(40, 500, tone=0.4), _s(450, 0, 0, 700, 0.55)]


def stairs(steps=10):
    return [_b(100, 29, 17.5 * (i + 1), 0, i * 29) for i in range(steps)]


REFERENCE_MODELS: Dict[str, dict] = {
    "Human male (178 cm)": {"cat": "People", "parts": human(178)},
    "Human female (165 cm)": {"cat": "People", "parts": human(165)},
    "Child (120 cm)": {"cat": "People", "parts": human(120)},
    "Player capsule (84 x 192 cm)": {"cat": "People", "parts": capsule_player()},
    "Dog (medium)": {"cat": "Animals", "parts": dog()},
    "Horse": {"cat": "Animals", "parts": horse()},
    "Car (mid-size)": {"cat": "Vehicles", "parts": car()},
    "Truck": {"cat": "Vehicles", "parts": truck()},
    "Motorbike": {"cat": "Vehicles", "parts": motorbike()},
    "Interior door": {"cat": "Architecture", "parts": door()},
    "Stairs (10 steps)": {"cat": "Architecture", "parts": stairs()},
    "House (2 storey)": {"cat": "Architecture", "parts": house()},
    "Building (4 storey)": {"cat": "Architecture", "parts": building()},
    "Table": {"cat": "Furniture", "parts": table()},
    "Chair": {"cat": "Furniture", "parts": chair()},
    "Bed (double)": {"cat": "Furniture", "parts": bed()},
    "Sofa": {"cat": "Furniture", "parts": sofa()},
    "Kitchen counter": {"cat": "Furniture", "parts": kitchen_counter()},
    "Shipping container (20 ft)": {"cat": "Props", "parts": container()},
    "Pallet (EU)": {"cat": "Props", "parts": pallet()},
    "Crate": {"cat": "Props", "parts": crate()},
    "Barrel (55 gal)": {"cat": "Props", "parts": barrel()},
    "Tree": {"cat": "Nature", "parts": tree()},
    "Rifle": {"cat": "Weapons", "parts": rifle()},
    "Pistol": {"cat": "Weapons", "parts": pistol()},
    "Sword": {"cat": "Weapons", "parts": sword()},
}


def _place(name, x=0.0, y=0.0, rz=0.0):
    return {"model": name, "pos": [x, y, 0.0], "rot_z": rz}


PRESET_SCENES: Dict[str, dict] = {
    "Interior room": {"desc": "4 x 5 m room, 270 cm ceiling, door, furniture and a person.",
                      "extra": [_b(400, 10, 270, 0, 250, None, 0.8), _b(10, 500, 270, -200, 0, None, 0.8),
                                _b(400, 500, 2, 0, 0, 0, 0.5)],
                      "items": [_place("Interior door", 100, 245), _place("Table", 0, 20), _place("Chair", 0, -40),
                                _place("Sofa", -130, -150, 90), _place("Human male (178 cm)", 60, -60)]},
    "Street block": {"desc": "Road, sidewalk, house, building, car, truck and people.",
                     "extra": [_b(3000, 700, 2, 0, 0, 0, 0.35), _b(3000, 300, 15, 0, 500, None, 0.6)],
                     "items": [_place("Car (mid-size)", -300, -150, 90), _place("Truck", 600, 150, 90),
                               _place("House (2 storey)", -900, 1100), _place("Building (4 storey)", 700, 1400),
                               _place("Human male (178 cm)", 0, 450), _place("Human female (165 cm)", 60, 470),
                               _place("Dog (medium)", 120, 460, 90), _place("Tree", -300, 550)]},
    "Weapon bench": {"desc": "Table with rifle, pistol and sword beside a person for hand-held scale.",
                     "extra": [],
                     "items": [_place("Table", 0, 0), _place("Rifle", -20, 0, 90), _place("Pistol", 50, 10),
                               _place("Sword", -60, 0), _place("Human male (178 cm)", 0, -90)]},
    "Modular kit grid": {"desc": "100 cm grid floor with a capsule, door and stairs for snapping modular pieces.",
                         "extra": [_b(1000, 1000, 1, 0, 0, 0, 0.5)] +
                                  [_b(1000, 2, 1.5, 0, y, 1.5, 0.3) for y in range(-500, 501, 100)] +
                                  [_b(2, 1000, 1.5, x, 0, 1.5, 0.3) for x in range(-500, 501, 100)],
                         "items": [_place("Player capsule (84 x 192 cm)", 0, 0), _place("Interior door", 200, 0),
                                   _place("Stairs (10 steps)", -200, -150), _place("Crate", 300, -200)]},
    "Vehicle lineup": {"desc": "Motorbike, car, truck and container side by side with a person.",
                       "extra": [_b(2400, 800, 1, 0, 0, 0, 0.4)],
                       "items": [_place("Human male (178 cm)", -900, 0), _place("Motorbike", -700, 0),
                                 _place("Car (mid-size)", -350, 0), _place("Truck", 150, 0),
                                 _place("Shipping container (20 ft)", 650, 0)]},
}


def categories() -> List[str]:
    seen = []
    for v in REFERENCE_MODELS.values():
        if v["cat"] not in seen:
            seen.append(v["cat"])
    return seen


def model_parts(name: str, unit_per_cm: float = 1.0) -> List[dict]:
    parts = copy.deepcopy(REFERENCE_MODELS[name]["parts"])
    for p in parts:
        p["size"] = [v * unit_per_cm for v in p["size"]]
        p["pos"] = [v * unit_per_cm for v in p["pos"]]
    return parts


def _rot_corners(p):
    """World-space corners of a part's box after its XYZ euler rotation (degrees)."""
    import math
    sx, sy, sz = [v / 2.0 for v in p["size"]]
    rx, ry, rz = [math.radians(a) for a in p.get("rot", [0, 0, 0])]
    cx, sx_, cy, sy_, cz, sz_ = math.cos(rx), math.sin(rx), math.cos(ry), math.sin(ry), math.cos(rz), math.sin(rz)
    out = []
    for x in (-sx, sx):
        for y in (-sy, sy):
            for z in (-sz, sz):
                y, z = y * cx - z * sx_, y * sx_ + z * cx          # X
                x, z = x * cy + z * sy_, -x * sy_ + z * cy         # Y
                x, y = x * cz - y * sz_, x * sz_ + y * cz          # Z
                out.append((x + p["pos"][0], y + p["pos"][1], z + p["pos"][2]))
    return out


def bounds_cm(name: str):
    pts = [c for p in REFERENCE_MODELS[name]["parts"] for c in _rot_corners(p)]
    return [max(c[i] for c in pts) - min(c[i] for c in pts) for i in range(3)]


def to_json() -> dict:
    """For the web app / other hosts."""
    return {"models": REFERENCE_MODELS, "scenes": PRESET_SCENES}

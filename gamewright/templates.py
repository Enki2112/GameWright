"""Procedural level templates: write a level's rooms as GDD Markdown, so a generated level goes through the same
gates as a hand-written one (lint -> 2D plan -> approve -> blockout). Nothing here touches an engine.

    python -m gamewright template hub --rooms 6 --seed 7 --name "Research Wing"            # print the section
    python -m gamewright template tower --floors 3 --into docs/MyGame.md                   # add it to a GDD

Templates (all deterministic for a given seed; web/src/core.js has the same generator, checked by tests):
- hub:    an entry, a central hub, and wings around it; the last wing is the goal.
- linear: a chain of rooms from start to goal with dead-end side rooms (secrets, checkpoints).
- arena:  a boss arena ringed by side rooms that also link to each other, an exit beyond the arena.
- loop:   rooms in a ring, so every room has two ways in; the goal sits opposite the start.
- tower:  stacked floors joined by stairwells (straight flights fit inside them); the roof is the goal.
"""
import math
import re
from typing import Callable, Dict, List

KINDS = ("hub", "linear", "arena", "loop", "tower")

# Room names avoid words the GDD reader treats as tags or kinds (start, exit, boss, hallway, floor, level, and).
NAMES = ["Atrium", "Archive", "Workshop", "Barracks", "Vault", "Laboratory", "Storeroom", "Control Room", "Gallery",
         "Chapel", "Armory", "Garden", "Library", "Mess Hall", "Generator Room", "Observatory", "Infirmary",
         "Cellar", "Foundry", "Courtroom", "Cistern", "Kitchen", "Dormitory", "Server Room", "Pump Room", "Shrine"]

M32 = 0xFFFFFFFF


def _r(x: float) -> int:
    """Round half up (Python's round() rounds half to even; JavaScript's Math.round does not)."""
    return int(math.floor(x + 0.5))


class Rng:
    """mulberry32: tiny, fast, and easy to reproduce exactly in JavaScript."""

    def __init__(self, seed: int):
        self.a = int(seed) & M32

    def random(self) -> float:
        self.a = (self.a + 0x6D2B79F5) & M32
        t = self.a
        t = ((t ^ (t >> 15)) * (t | 1)) & M32
        t ^= (t + (((t ^ (t >> 7)) * (t | 61)) & M32)) & M32
        return ((t ^ (t >> 14)) & M32) / 4294967296.0

    def int(self, lo: int, hi: int) -> int:
        return lo + int(self.random() * (hi - lo + 1))

    def shuffled(self, items: List[str]) -> List[str]:
        out = list(items)
        for i in range(len(out) - 1, 0, -1):
            j = int(self.random() * (i + 1))
            out[i], out[j] = out[j], out[i]
        return out


class _Level:
    def __init__(self, rng: Rng):
        self.rng = rng
        self.names = rng.shuffled(NAMES)
        self.rooms: List[dict] = []

    def name(self) -> str:
        return self.names.pop(0) if self.names else "Room %d" % (len(self.rooms) + 1)

    def room(self, name: str, w: int, d: int, height: float = 3.0, floor: int = 0, tags=(), kind: str = "") -> dict:
        r = {"name": name, "w": w, "d": d, "h": height, "floor": floor, "tags": list(tags), "kind": kind, "links": []}
        self.rooms.append(r)
        return r

    def size(self, scale: float = 1.0):
        return max(4, _r(self.rng.int(6, 14) * scale)), max(4, _r(self.rng.int(5, 12) * scale))

    @staticmethod
    def link(a: dict, b: dict):
        if b["name"] not in a["links"] and a["name"] not in b["links"]:
            a["links"].append(b["name"])


def _hub(L: _Level, rooms: int, floors: int, scale: float):
    entry = L.room("Entry", 6, 4, tags=["start"])
    hub = L.room("Central Hub", max(12, _r(16 * scale)), max(12, _r(16 * scale)), 5)
    L.link(entry, hub)
    wings = max(1, min(rooms - 2, 6))
    for i in range(wings):
        w, d = L.size(scale)
        r = L.room(L.name(), w, d, L.rng.int(3, 4), tags=["goal"] if i == wings - 1 else [])
        L.link(hub, r)


def _linear(L: _Level, rooms: int, floors: int, scale: float):
    main = max(2, rooms - max(0, (rooms - 2) // 3))
    chain = []
    for i in range(main):
        w, d = L.size(scale)
        tags = ["start"] if i == 0 else ["goal"] if i == main - 1 else ["checkpoint"] if i == main // 2 else []
        r = L.room("Entrance" if i == 0 else L.name(), w if i else 6, d if i else 5, L.rng.int(3, 4), tags=tags)
        if chain:
            L.link(chain[-1], r)
        chain.append(r)
    for k in range(rooms - main):
        host = chain[1 + (k * 3) % max(1, main - 2)]
        w, d = L.size(scale * 0.7)
        side = L.room(L.name(), w, d, 3, tags=["secret"] if k % 2 == 0 else [])
        L.link(host, side)


def _arena(L: _Level, rooms: int, floors: int, scale: float):
    entry = L.room("Entry", 6, 4, tags=["start"])
    arena = L.room("Arena", max(18, _r(24 * scale)), max(18, _r(24 * scale)), 8, tags=["boss"])
    ring = []
    for i in range(max(2, min(rooms - 3, 6))):
        w, d = L.size(scale * 0.8)
        r = L.room(L.name(), w, d, L.rng.int(3, 4))
        L.link(r, arena)
        if ring:
            L.link(ring[-1], r)
        ring.append(r)
    L.link(entry, ring[0])
    L.link(arena, L.room("Way Out", 6, 6, 3, tags=["goal"]))


def _loop(L: _Level, rooms: int, floors: int, scale: float):
    n = max(3, rooms)
    ring = []
    for i in range(n):
        w, d = L.size(scale)
        tags = ["start"] if i == 0 else ["goal"] if i == n // 2 else []
        ring.append(L.room("Gatehouse" if i == 0 else L.name(), w, d, L.rng.int(3, 4), tags=tags))
    for i in range(n):
        L.link(ring[i], ring[(i + 1) % n])


def _tower(L: _Level, rooms: int, floors: int, scale: float):
    floors = max(2, min(floors, 6))
    extra = max(0, rooms - 3 * floors)
    below = None
    for f in range(floors):
        top = f == floors - 1
        if f == 0:
            hall = L.room("Lobby", max(10, _r(12 * scale)), max(8, _r(10 * scale)), 3.4, f, tags=["start"])
        elif top:
            hall = L.room("Roof", max(12, _r(14 * scale)), max(12, _r(14 * scale)), 3, f, tags=["goal"], kind="outdoor")
        else:
            hall = L.room("Hall %d" % (f + 1), max(10, _r(12 * scale)), max(8, _r(10 * scale)), 3.4, f)
        if below is not None:
            L.link(below, hall)                      # the stairs arrive in this floor's hall
        if not top:
            for _ in range(1 if extra > 0 or f == 0 else 0):
                w, d = L.size(scale * 0.8)
                L.link(hall, L.room(L.name(), w, d, 3, f))
                extra -= 1
            below = L.room("Stairwell %d" % (f + 1), 4, 7, 3.6, f, kind="stairwell")
            L.link(hall, below)


GENERATORS: Dict[str, Callable] = {"hub": _hub, "linear": _linear, "arena": _arena, "loop": _loop, "tower": _tower}


def generate(kind: str, rooms: int = 6, seed: int = 1, name: str = "", floors: int = 3, scale: float = 1.0) -> str:
    """Markdown for one level ('### Level: ...' with one bullet per room), in docs/GDD_TEMPLATE.md form."""
    if kind not in GENERATORS:
        raise ValueError("unknown template '{}'; choose one of: {}".format(kind, ", ".join(KINDS)))
    L = _Level(Rng(seed))
    GENERATORS[kind](L, max(2, int(rooms)), int(floors), float(scale))
    title = name.strip() or "{} {}".format(kind.title(), seed)
    out = ["### Level: " + title, "- Setting: generated by the {} template (seed {}); describe it here".format(kind, seed)]
    for r in L.rooms:
        attrs = ["{} x {} m".format(r["w"], r["d"])]
        if r["h"] != 3:
            attrs.append("height {:g} m".format(r["h"]))
        if r["floor"]:
            attrs.append("floor {}".format(r["floor"]))
        if r["kind"]:
            attrs.append(r["kind"])
        attrs += ["exit" if t == "goal" else t for t in r["tags"]]
        line = "- {} ({})".format(r["name"], ", ".join(attrs))
        if r["links"]:
            line += " connects to " + ", ".join(r["links"])
        out.append(line)
    return "\n".join(out) + "\n"


def insert_level(md: str, level_md: str) -> str:
    """Add a level section at the end of the GDD's '## Levels' section (created at the end if missing)."""
    lines = md.split("\n")
    start = next((i for i, l in enumerate(lines) if re.match(r"^##\s+levels?\b", l, re.I)), None)
    block = level_md.rstrip("\n").split("\n")
    if start is None:
        body = md.rstrip("\n")
        return (body + "\n\n" if body else "") + "## Levels\n" + "\n".join(block) + "\n"
    end = next((i for i in range(start + 1, len(lines)) if re.match(r"^##\s", lines[i])), len(lines))
    while end > start + 1 and not lines[end - 1].strip():
        end -= 1
    return "\n".join(lines[:end] + [""] + block + [""] + lines[end:]).rstrip("\n") + "\n"

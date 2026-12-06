"""GameSpec: the single editable description of a game GameWright builds from.

Stored as JSON (always) or YAML (if PyYAML is installed). Every generated item
keeps a stable id so re-runs update instead of duplicating, and `locked: true`
on any item protects hand edits from being overwritten.
"""
import json
import os
from dataclasses import dataclass, field, asdict
from typing import List, Optional

SCHEMA_VERSION = 1


@dataclass
class Room:
    id: str
    name: str
    kind: str = "room"                    # room | corridor | outdoor | arena | hub | stairwell
    size_m: List[float] = field(default_factory=lambda: [8.0, 8.0])
    height_m: float = 3.0
    floor: int = 0
    connects: List[str] = field(default_factory=list)   # room ids
    tags: List[str] = field(default_factory=list)       # start, goal, safe, boss, secret, checkpoint
    music: str = ""
    locked: bool = False


@dataclass
class Level:
    id: str
    name: str
    setting: str = ""
    rooms: List[Room] = field(default_factory=list)
    concept_images: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)
    locked: bool = False


@dataclass
class Objective:
    id: str
    text: str
    kind: str = "reach"     # reach | collect | defeat | interact | escort | survive | escape | talk | defend
    target: str = ""        # room id / item / enemy
    count: int = 1


@dataclass
class Mission:
    id: str
    name: str
    level: str = ""         # level id
    objectives: List[Objective] = field(default_factory=list)
    rewards: List[str] = field(default_factory=list)
    locked: bool = False


@dataclass
class Actor:
    id: str
    name: str
    role: str = "npc"       # player | npc | enemy | boss | companion | animal
    abilities: List[str] = field(default_factory=list)
    notes: str = ""
    rooms: List[dict] = field(default_factory=list)     # [{"room": room id, "count": n}] from "[[Room]] xN"


@dataclass
class Item:
    id: str
    name: str
    kind: str = "pickup"    # pickup | weapon | key | consumable | collectible
    notes: str = ""
    rooms: List[dict] = field(default_factory=list)     # [{"room": room id, "count": n}] from "[[Room]] xN"


@dataclass
class Prop:
    """A prop, environmental prop or object with real-world size, from the GDD's '## Props' section.
    size_m is [width, depth, height] in metres (empty when the GDD gives none: it is then not placed)."""
    id: str
    name: str
    size_m: List[float] = field(default_factory=list)
    role: str = "prop"      # prop | low_cover | full_cover | cover | walkable | interactable | blocker | decor
    place: str = ""         # wall | floor | corner ("" = by role: cover and blockers on the floor, the rest on a wall)
    rooms: List[dict] = field(default_factory=list)     # [{"room": room id, "count": n}]
    concept: str = ""       # concept reference image
    notes: str = ""
    locked: bool = False


@dataclass
class MusicZone:
    id: str
    name: str
    mood: str = ""
    rooms: List[str] = field(default_factory=list)


@dataclass
class UIScreen:
    id: str
    name: str
    kind: str = "menu"      # splash | main_menu | settings | pause | hud | game_over | credits | loading


@dataclass
class SfxEvent:
    id: str
    name: str
    trigger: str = ""


@dataclass
class Cutscene:
    id: str
    name: str
    level: str = ""
    trigger: str = ""
    participants: List[str] = field(default_factory=list)
    boards: List[str] = field(default_factory=list)
    lines: str = ""
    exit: str = ""


@dataclass
class Systems:
    engine: str = "unity"
    controller: str = ""
    ai: List[str] = field(default_factory=list)
    frameworks: List[str] = field(default_factory=list)
    suggestions: dict = field(default_factory=dict)


@dataclass
class GameSpec:
    title: str = "Untitled"
    genre: str = ""
    camera: str = ""
    summary: str = ""
    needs: dict = field(default_factory=dict)
    levels: List[Level] = field(default_factory=list)
    missions: List[Mission] = field(default_factory=list)
    actors: List[Actor] = field(default_factory=list)
    items: List[Item] = field(default_factory=list)
    props: List[Prop] = field(default_factory=list)
    music: List[MusicZone] = field(default_factory=list)
    ui: List[UIScreen] = field(default_factory=list)
    sfx: List[SfxEvent] = field(default_factory=list)
    cutscenes: List[Cutscene] = field(default_factory=list)
    preferences: dict = field(default_factory=dict)      # engine / controller / ai / platform from Overview
    systems: Systems = field(default_factory=Systems)
    flags: List[dict] = field(default_factory=list)      # {"severity", "where", "message"} from lint
    version: int = SCHEMA_VERSION

    # ------------------------------------------------------------ lookup
    def level(self, key: str) -> Optional[Level]:
        k = key.lower()
        return next((l for l in self.levels if l.id == k or l.name.lower() == k), None)

    def room(self, level: Level, key: str) -> Optional[Room]:
        k = slug(key)
        return next((r for r in level.rooms if r.id == k or slug(r.name) == k), None)

    # ------------------------------------------------------------ io
    def to_dict(self) -> dict:
        return asdict(self)

    def save(self, path: str) -> str:
        d = self.to_dict()
        if path.endswith((".yaml", ".yml")):
            try:
                import yaml
                with open(path, "w", encoding="utf-8") as f:
                    yaml.safe_dump(d, f, sort_keys=False, allow_unicode=True)
                return path
            except ImportError:
                path = os.path.splitext(path)[0] + ".json"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=2, ensure_ascii=False)
        return path

    @classmethod
    def load(cls, path: str) -> "GameSpec":
        with open(path, "r", encoding="utf-8") as f:
            if path.endswith((".yaml", ".yml")):
                import yaml
                d = yaml.safe_load(f)
            else:
                d = json.load(f)
        return from_dict(d)


def from_dict(d: dict) -> GameSpec:
    d = dict(d)
    g = GameSpec(**{k: v for k, v in d.items() if k in ("title", "genre", "camera", "summary", "needs", "flags", "version", "preferences")})
    g.cutscenes = [Cutscene(**c) for c in d.get("cutscenes", [])]
    for L in d.get("levels", []):
        rooms = [Room(**r) for r in L.get("rooms", [])]
        g.levels.append(Level(**dict({k: v for k, v in L.items() if k != "rooms"}, rooms=rooms)))
    for m in d.get("missions", []):
        objs = [Objective(**o) for o in m.get("objectives", [])]
        g.missions.append(Mission(**dict({k: v for k, v in m.items() if k != "objectives"}, objectives=objs)))
    g.actors = [Actor(**a) for a in d.get("actors", [])]
    g.items = [Item(**a) for a in d.get("items", [])]
    g.props = [Prop(**a) for a in d.get("props", [])]
    g.music = [MusicZone(**a) for a in d.get("music", [])]
    g.ui = [UIScreen(**a) for a in d.get("ui", [])]
    g.sfx = [SfxEvent(**a) for a in d.get("sfx", [])]
    if d.get("systems"):
        g.systems = Systems(**d["systems"])
    return g


def slug(s: str) -> str:
    import re
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")


def merge(old: GameSpec, new: GameSpec) -> GameSpec:
    """Re-run safety: items marked locked in `old` replace their counterparts in `new`."""
    def keep(old_list, new_list):
        locked = {x.id: x for x in old_list if getattr(x, "locked", False)}
        out = [locked.get(x.id, x) for x in new_list]
        ids = {x.id for x in out}
        out += [x for i, x in locked.items() if i not in ids]
        return out
    new.levels = keep(old.levels, new.levels)
    for L in new.levels:
        oldL = next((l for l in old.levels if l.id == L.id), None)
        if oldL and not L.locked:
            L.rooms = keep(oldL.rooms, L.rooms)
    new.missions = keep(old.missions, new.missions)
    new.props = keep(old.props, new.props)
    if old.systems.controller and not new.systems.controller:
        new.systems = old.systems
    return new

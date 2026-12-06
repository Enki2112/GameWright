"""Read a GDD written in Markdown into a GameSpec.

Works best with docs/GDD_TEMPLATE.md, but tolerates free-form GDDs: sections are
recognised by heading keywords, rooms/objectives by bullet patterns. Anything it
can't place goes into flags (reported by gdd_lint), never silently invented.
An optional AI pass (Claude) can fill gaps; it is not required.
"""
import re
from typing import List, Optional, Tuple

from .gamespec import (GameSpec, Level, Room, Mission, Objective, Actor, Item, Prop, MusicZone, UIScreen, SfxEvent, Cutscene, slug)

SECTION_KEYS = [
    ("overview", ["overview", "summary", "concept", "pitch", "about"]),
    ("levels", ["level", "levels", "map", "maps", "world", "locations", "environments"]),
    ("missions", ["mission", "missions", "quest", "quests", "objectives", "story beats"]),
    ("characters", ["character", "characters", "player", "cast", "npc"]),
    ("enemies", ["enemy", "enemies", "ai", "bosses", "creatures"]),
    ("props", ["prop", "props", "set dressing", "furniture", "objects"]),
    ("items", ["item", "items", "weapons", "pickups", "loot", "inventory"]),
    ("music", ["music", "audio", "soundtrack"]),
    ("ui", ["ui", "menus", "menu", "screens", "hud", "interface"]),
    ("sfx", ["sfx", "sound effects", "sounds"]),
    ("cutscenes", ["cutscene", "cutscenes", "cinematic", "cinematics", "cinematics list"]),
    ("appendix", ["appendix", "lore", "notes", "business", "marketing", "references"]),
]

SIZE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:m)?\s*[x×*]\s*(\d+(?:\.\d+)?)\s*m\b", re.I)
HEIGHT = re.compile(r"(?:height|ceiling|tall)\s*[:=]?\s*(\d+(?:\.\d+)?)\s*m", re.I)
FLOOR = re.compile(r"(?:floor|level|storey)\s*[:=]?\s*(-?\d+)\b", re.I)
CONNECT = re.compile(r"(?:connects?\s+(?:to|with)|leads?\s+to|->|→|door\s+to)\s+(.+?)(?:[.;]|$)", re.I)
SIZE3 = re.compile(r"(\d+(?:\.\d+)?)\s*(?:cm|m)?\s*[x×*]\s*(\d+(?:\.\d+)?)\s*(?:cm|m)?\s*[x×*]\s*(\d+(?:\.\d+)?)\s*(cm|m)\b", re.I)
ROOM_REF = re.compile(r"\[\[([^\]]+)\]\]\s*(?:[x×]\s*(\d+))?", re.I)
CONCEPT_REF = re.compile(r"concept\s*[:=]\s*([^\s,;]+)", re.I)
PROP_ROLES = [("low_cover", ["low cover", "half cover"]), ("full_cover", ["full cover", "high cover", "tall cover"]), ("cover", ["cover"]),
              ("walkable", ["walkable", "climbable", "step on", "jump on"]), ("interactable", ["interactable", "interact", "usable"]),
              ("blocker", ["blocker", "obstacle"]), ("decor", ["decor", "decoration", "dressing"])]
PROP_PLACES = [("corner", ["corner"]), ("wall", ["against wall", "against the wall", "wall"]), ("floor", ["centre", "center", "middle", "open floor", "floor"])]
OBJ_KINDS = [("defeat", ["defeat", "kill", "destroy", "eliminate", "beat"]), ("collect", ["collect", "find", "gather", "pick up", "retrieve", "grab"]),
             ("interact", ["activate", "hack", "open", "use", "press", "unlock", "repair", "switch"]),
             ("escort", ["escort", "protect", "guide"]), ("survive", ["survive", "hold out", "wait"]),
             ("escape", ["escape", "flee", "get out", "exfil"]), ("talk", ["talk", "speak", "meet", "ask"]),
             ("defend", ["defend", "guard"]), ("reach", ["reach", "go to", "enter", "get to", "find your way", "head to"])]
UI_KINDS = [("splash", ["splash", "logo"]), ("main_menu", ["main menu", "title"]), ("settings", ["settings", "options"]),
            ("pause", ["pause"]), ("hud", ["hud"]), ("game_over", ["game over", "death"]), ("credits", ["credits"]),
            ("loading", ["loading"])]


def _section_of(title: str) -> Optional[str]:
    t = title.lower()
    for key, words in SECTION_KEYS:
        if any(re.search(r"\b" + re.escape(w) + r"\b", t) for w in words):
            return key
    return None


def _blocks(md: str) -> List[Tuple[int, str, List[str]]]:
    """(heading level, heading text, body lines)"""
    out, cur = [], (0, "", [])
    for line in md.splitlines():
        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m:
            out.append(cur)
            cur = (len(m.group(1)), m.group(2).strip(), [])
        else:
            cur[2].append(line)
    out.append(cur)
    return [b for b in out if b[1] or any(l.strip() for l in b[2])]


def _bullets(lines: List[str]) -> List[str]:
    res = []
    for l in lines:
        m = re.match(r"^\s*(?:[-*+]|\d+[.)])\s+(.*)$", l)
        if m:
            res.append(m.group(1).strip())
    return res


def _strip_label(text: str, label: str) -> str:
    return re.sub(r"^\s*(?:" + label + r")\s*[:\-–]\s*", "", text, flags=re.I).strip()


def _name_and_rest(b: str) -> Tuple[str, str]:
    m = re.match(r"^\*{0,2}([^:—–(]+?)\*{0,2}\s*(?:[:—–(]\s*(.*))?$", b)
    if not m:
        return b, ""
    return m.group(1).strip(" *"), (m.group(2) or "").rstrip(")")


def parse_room(text: str, idx: int) -> Room:
    t = _strip_label(text, "room")
    name, rest = _name_and_rest(t)
    r = Room(id=slug(name) or "room_{}".format(idx), name=name)
    sm = SIZE.search(t)
    if sm:
        r.size_m = [float(sm.group(1)), float(sm.group(2))]
    else:
        r.tags.append("size_missing")
    hm = HEIGHT.search(t)
    if hm:
        r.height_m = float(hm.group(1))
    fm = FLOOR.search(t)
    if fm:
        r.floor = int(fm.group(1))
    cm = CONNECT.search(t)
    low = (t[:cm.start()] if cm else t).lower()     # tags and kind describe this room, not the rooms it connects to
    for tag in ("start", "goal", "boss", "secret", "safe", "checkpoint", "spawn", "exit"):
        if re.search(r"\b" + tag + r"\b", low):
            r.tags.append("goal" if tag == "exit" else "start" if tag == "spawn" else tag)
    for kind in ("corridor", "hallway", "outdoor", "courtyard", "arena", "hub", "stairwell", "stairs"):
        if kind in low:
            r.kind = {"hallway": "corridor", "courtyard": "outdoor", "stairs": "stairwell"}.get(kind, kind)
            break
    if cm:
        r.connects = [slug(x) for x in re.split(r",|\band\b|/", cm.group(1)) if slug(x)]
    mm = re.search(r"music\s*[:=]\s*([^,;.)]+)", t, re.I)
    if mm:
        r.music = mm.group(1).strip()
    return r


def room_refs(text: str) -> List[dict]:
    """[{"room": id, "count": n}] for every "[[Room]]" or "[[Room]] xN" in the text."""
    return [{"room": slug(m.group(1)), "count": int(m.group(2)) if m.group(2) else 1} for m in ROOM_REF.finditer(text)]


ACTOR_FIRST_WORDS = {"player": "player", "protagonist": "player", "companion": "companion", "ally": "companion",
                     "boss": "boss", "animal": "animal", "npc": "npc", "enemy": "enemy"}


def actor_role(rest: str, section: str) -> str:
    """Role from the description. The first word decides when it names a role ('player, field engineer');
    otherwise boss / companion / animal words anywhere, never 'player' mid-sentence ('follows the player').
    Everything under ## Enemies is an enemy (or a boss)."""
    low = ROOM_REF.sub(" ", rest).lower()
    has = lambda w: re.search(r"\b" + w + r"\b", low) is not None
    if section == "enemies":
        return "boss" if has("boss") else "enemy"
    first = re.match(r"\W*([a-z]+)", low)
    if first and first.group(1) in ACTOR_FIRST_WORDS:
        return ACTOR_FIRST_WORDS[first.group(1)]
    if has("protagonist"):
        return "player"
    for word, role in (("boss", "boss"), ("companion", "companion"), ("ally", "companion"), ("animal", "animal")):
        if has(word):
            return role
    return "npc"


def parse_prop(text: str, idx: int) -> Prop:
    """'Server rack: 0.6 x 1.0 x 2.0 m, full cover, against wall, [[Server Hall]] x6, concept: refs/rack.png'"""
    name, rest = _name_and_rest(_strip_label(text, "prop"))
    p = Prop(id=slug(name) or "prop_{}".format(idx + 1), name=name, notes=rest)
    sm = SIZE3.search(text)
    if sm:
        k = 0.01 if sm.group(4).lower() == "cm" else 1.0
        p.size_m = [round(float(sm.group(i)) * k, 4) for i in (1, 2, 3)]
    p.rooms = room_refs(text)
    cm = CONCEPT_REF.search(text)
    if cm:
        p.concept = cm.group(1)
    low = CONCEPT_REF.sub(" ", ROOM_REF.sub(" ", rest)).lower()     # room names and paths do not set role/place
    has = lambda w: re.search(r"\b" + re.escape(w) + r"\b", low) is not None
    p.role = next((r for r, ws in PROP_ROLES if any(has(w) for w in ws)), "prop")
    if p.role == "cover" and p.size_m:
        p.role = "low_cover" if p.size_m[2] <= 1.3 else "full_cover"
    p.place = next((pl for pl, ws in PROP_PLACES if any(has(w) for w in ws)), "")
    return p


def parse_objective(text: str, idx: int, mid: str) -> Objective:
    low = text.lower()
    kind = "reach"
    for k, words in OBJ_KINDS:
        if any(re.search(r"\b" + w + r"\b", low) for w in words):
            kind = k
            break
    cm = re.search(r"\b(\d+)\b", text)
    tm = re.search(r"\b(?:in|at|to|from|the)\s+(?:the\s+)?([A-Z][\w ]+|[a-z][\w ]*room|[a-z][\w ]*hall\w*)", text)
    return Objective(id="{}_o{}".format(mid, idx + 1), text=text, kind=kind,
                     target=slug(tm.group(1)) if tm else "", count=int(cm.group(1)) if cm and kind == "collect" else 1)


def read(md: str, title_hint: str = "") -> GameSpec:
    g = GameSpec(title=title_hint or "Untitled")
    blocks = _blocks(md)
    section = None
    level: Optional[Level] = None
    mission: Optional[Mission] = None
    cut: Optional[Cutscene] = None
    for depth, head, lines in blocks:
        if depth == 1 and head:
            g.title = re.sub(r"\s*[:\-–]?\s*(game design document|gdd)\s*[:\-–]?\s*", "", head, flags=re.I).strip(" :-–") or g.title
        sec = _section_of(head) if head else None
        if depth <= 2 and head and depth >= 2:
            section, level, mission, cut = sec, None, None, None  # unknown H2 sections are skipped, not merged
        elif sec and depth <= 2:
            section, level, mission, cut = sec, None, None, None
        elif head and depth >= 3 and section == "levels":
            name = _strip_label(head, "level")
            level = Level(id=slug(name), name=name)
            g.levels.append(level)
        elif head and depth >= 3 and section == "missions":
            name, rest = _name_and_rest(_strip_label(head, "mission|quest"))
            mission = Mission(id=slug(name), name=name)
            lm = re.search(r"level\s*[:=]\s*([^)]+)", head, re.I)
            if lm:
                mission.level = slug(lm.group(1))
            g.missions.append(mission)
        if head and depth >= 3 and section == "cutscenes":
            name, _ = _name_and_rest(_strip_label(head, "cutscene"))
            cut = Cutscene(id=slug(name), name=name)
            lm = re.search(r"level\s*[:=]\s*([^)]+)", head, re.I)
            if lm:
                cut.level = slug(lm.group(1))
            g.cutscenes.append(cut)
        body = "\n".join(lines)
        bl = _bullets(lines)
        if section == "overview":
            for b in bl + [l for l in lines if ":" in l]:
                k, _, v = b.partition(":")
                kl = k.strip(" *-").lower()
                if kl in ("genre",):
                    g.genre = v.strip()
                elif kl in ("engine", "controller", "ai", "platform", "platforms", "render pipeline"):
                    g.preferences[kl.replace(" ", "_")] = v.strip()
                elif kl in ("camera", "perspective", "view"):
                    g.camera = v.strip()
            text = " ".join(l.strip() for l in lines if l.strip() and not l.strip().startswith(("-", "*")))
            if text and not g.summary:
                g.summary = text[:600]
        elif section == "levels" and level is not None:
            for i, b in enumerate(bl):
                if re.match(r"^\s*setting\s*:", b, re.I):
                    level.setting = _strip_label(b, "setting")
                elif re.match(r"^\s*concept\s*:", b, re.I):
                    level.concept_images.append(_strip_label(b, "concept"))
                else:
                    level.rooms.append(parse_room(b, len(level.rooms)))
            ims = re.findall(r"!\[[^\]]*\]\(([^)]+)\)", body)
            level.concept_images += [x for x in ims if x not in level.concept_images]
        elif section == "missions" and mission is not None:
            for b in bl:
                if re.match(r"^\s*rewards?\s*:", b, re.I):
                    mission.rewards += [x.strip() for x in _strip_label(b, "rewards?").split(",") if x.strip()]
                elif re.match(r"^\s*level\s*:", b, re.I):
                    mission.level = slug(_strip_label(b, "level"))
                else:
                    mission.objectives.append(parse_objective(b, len(mission.objectives), mission.id))
        elif section in ("characters", "enemies"):
            for b in bl:
                name, rest = _name_and_rest(b)
                ab = re.search(r"abilit(?:y|ies)\s*[:=]\s*(.+)$", b, re.I)
                g.actors.append(Actor(id=slug(name), name=name, role=actor_role(rest, section), notes=rest,
                                      abilities=[x.strip() for x in ab.group(1).split(",")] if ab else [],
                                      rooms=room_refs(b)))
        elif section == "items":
            for b in bl:
                name, rest = _name_and_rest(b)
                low = ROOM_REF.sub(" ", b).lower()
                kind = "weapon" if any(w in low for w in ("gun", "rifle", "sword", "weapon", "pistol", "bow")) else                     "key" if ("key" in low or "keycard" in low) else "consumable" if any(w in low for w in ("health", "potion", "medkit", "ammo")) else "pickup"
                g.items.append(Item(id=slug(name), name=name, kind=kind, notes=rest, rooms=room_refs(b)))
        elif section == "props":
            for b in bl:
                g.props.append(parse_prop(b, len(g.props)))
        elif section == "music":
            for b in bl:
                name, rest = _name_and_rest(b)
                rooms = re.findall(r"\[\[([^\]]+)\]\]", b)
                g.music.append(MusicZone(id=slug(name), name=name, mood=rest, rooms=[slug(r) for r in rooms]))
        elif section == "ui":
            for b in bl:
                name, _ = _name_and_rest(b)
                low = b.lower()
                kind = next((k for k, ws in UI_KINDS if any(w in low for w in ws)), "menu")
                g.ui.append(UIScreen(id=slug(name), name=name, kind=kind))
        elif section == "cutscenes" and cut is not None:
            for b in bl:
                k, _, v = b.partition(":")
                k = k.strip().lower()
                if k == "trigger":
                    cut.trigger = v.strip()
                elif k == "participants":
                    cut.participants = [x.strip() for x in v.split(",") if x.strip()]
                elif k == "boards":
                    cut.boards = [x.strip() for x in re.split(r",|\s+(?=https?://)", v) if x.strip()]
                elif k == "lines":
                    cut.lines = v.strip()
                elif k == "exit":
                    cut.exit = v.strip()
        elif section == "sfx":
            for b in bl:
                name, rest = _name_and_rest(b)
                g.sfx.append(SfxEvent(id=slug(name), name=name, trigger=rest))
    # link room music from music zones; default mission level when there is only one level
    for z in g.music:
        for L in g.levels:
            for r in L.rooms:
                if r.id in z.rooms and not r.music:
                    r.music = z.name
    if len(g.levels) == 1:
        for m in g.missions:
            if not m.level:
                m.level = g.levels[0].id
    # two-way connections
    for L in g.levels:
        ids = {r.id: r for r in L.rooms}
        for r in L.rooms:
            for c in list(r.connects):
                if c in ids and r.id not in ids[c].connects:
                    ids[c].connects.append(r.id)
    try:
        from trimforge_core.systems import needs_from_text
        g.needs = needs_from_text(md)
    except ImportError:
        g.needs = {}
    return g

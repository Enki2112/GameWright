"""Detect installed controller / AI / gameplay systems in a Unity or Unreal
project and suggest which to use for a game spec.

Detection is signature-based (folder names, .asmdef / .uplugin names, package
ids, C# namespaces), all case-insensitive, so it tolerates renamed folders. The
catalog is data: users extend it with <project>/trimforge_systems.json.
"""
import json
import os
import re
from typing import Dict, List, Optional, Sequence

# capability tags used to match a game spec
CATALOG: List[dict] = [
    # ---------------- Unity: player controllers
    {"id": "atpc", "name": "ATPC (your controller)", "engine": "unity", "kind": "controller",
     "sig": {"folders": ["atpc"], "asmdef": ["atpc"], "namespaces": ["ATPC"]},
     "caps": ["third_person", "shooter", "melee", "climbing", "swimming", "health"], "owned_by_user": True},
    {"id": "invector", "name": "Invector Third Person Controller", "engine": "unity", "kind": "controller",
     "sig": {"folders": ["invector-3rdpersoncontroller", "invector"], "namespaces": ["Invector"]},
     "caps": ["third_person", "shooter", "melee", "inventory", "health", "ai_basic", "climbing", "swimming"]},
    {"id": "opsive_ucc", "name": "Opsive Ultimate Character Controller", "engine": "unity", "kind": "controller",
     "sig": {"folders": ["opsive/ultimatecharactercontroller", "ultimatecharactercontroller"], "namespaces": ["Opsive.UltimateCharacterController"]},
     "caps": ["third_person", "first_person", "shooter", "melee", "inventory", "health", "multiplayer", "vehicles"]},
    {"id": "malbers_ac", "name": "Malbers Animal Controller / Human Controllers", "engine": "unity", "kind": "controller",
     "sig": {"folders": ["malbers animations", "malbers"], "namespaces": ["MalbersAnimations"]},
     "caps": ["third_person", "animals", "riding", "melee", "creatures", "flying", "swimming", "health"]},
    {"id": "gc2", "name": "Game Creator 2", "engine": "unity", "kind": "framework",
     "sig": {"folders": ["plugins/gamecreator", "gamecreator"], "packages": ["com.gamecreator"], "namespaces": ["GameCreator.Runtime"]},
     "caps": ["third_person", "visual_scripting", "quests", "dialogue", "inventory", "stats", "melee", "shooter", "save"]},
    {"id": "fs", "name": "FS (Fantacode) Shooter / Melee", "engine": "unity", "kind": "controller",
     "sig": {"folders": ["fantacode", "fs shooter", "fs melee"], "namespaces": ["FS_"]},
     "caps": ["third_person", "shooter", "melee", "parkour", "cover"]},
    {"id": "fps_engine", "name": "FPS Engine (Cowsins)", "engine": "unity", "kind": "controller",
     "sig": {"folders": ["cowsins", "fps engine"], "namespaces": ["cowsins"]},
     "caps": ["first_person", "shooter", "movement_advanced"]},
    {"id": "ufe2", "name": "Universal Fighting Engine 2", "engine": "unity", "kind": "framework",
     "sig": {"folders": ["ufe", "universal fighting engine"], "namespaces": ["UFE3D", "UFE"]},
     "caps": ["fighting", "versus", "combos", "menus"]},
    {"id": "starter_assets", "name": "Unity Starter Assets", "engine": "unity", "kind": "controller",
     "sig": {"folders": ["starterassets"], "namespaces": ["StarterAssets"]},
     "caps": ["third_person", "first_person", "prototype"]},
    # ---------------- Unity: AI
    {"id": "emerald_ai", "name": "Emerald AI", "engine": "unity", "kind": "ai",
     "sig": {"folders": ["emerald ai", "emeraldai"], "namespaces": ["EmeraldAI"]},
     "caps": ["ai_melee", "ai_ranged", "ai_factions", "ai_wildlife", "ai_companion"]},
    {"id": "blaze_ai", "name": "Blaze AI", "engine": "unity", "kind": "ai",
     "sig": {"folders": ["blaze ai", "blazeai"], "namespaces": ["BlazeAISpace", "BlazeAI"]},
     "caps": ["ai_melee", "ai_ranged", "ai_stealth", "ai_cover", "ai_squad"]},
    {"id": "behavior_designer", "name": "Behavior Designer", "engine": "unity", "kind": "ai",
     "sig": {"folders": ["behavior designer"], "namespaces": ["BehaviorDesigner"]}, "caps": ["ai_custom", "ai_behavior_trees"]},
    # ---------------- Unreal
    {"id": "gasp", "name": "Game Animation Sample (motion matching)", "engine": "unreal", "kind": "controller",
     "sig": {"plugins": ["posesearch", "motionwarping"], "folders": ["content/characters/ue5_mannequins", "gameanimationsample"]},
     "caps": ["third_person", "motion_matching", "traversal", "climbing"]},
    {"id": "als", "name": "ALS-Refactored", "engine": "unreal", "kind": "controller",
     "sig": {"plugins": ["als", "alsextras"], "folders": ["plugins/als"]}, "caps": ["third_person", "locomotion_advanced", "climbing"]},
    {"id": "lyra", "name": "Lyra framework", "engine": "unreal", "kind": "framework",
     "sig": {"plugins": ["commongame", "modularGameplayActors".lower(), "gameplayabilities"], "folders": ["content/lyra"]},
     "caps": ["third_person", "first_person", "shooter", "multiplayer", "abilities", "menus"]},
    {"id": "gas", "name": "Gameplay Ability System", "engine": "unreal", "kind": "framework",
     "sig": {"plugins": ["gameplayabilities"]}, "caps": ["abilities", "stats", "health"]},
    {"id": "statetree", "name": "StateTree + Smart Objects", "engine": "unreal", "kind": "ai",
     "sig": {"plugins": ["statetree", "gameplaystatetree", "smartobjects"]}, "caps": ["ai_custom", "ai_melee", "ai_ranged", "ai_behavior_trees"]},
    {"id": "mass_ai", "name": "Mass AI (crowds)", "engine": "unreal", "kind": "ai",
     "sig": {"plugins": ["massai", "masscrowd", "massgameplay"]}, "caps": ["ai_crowds"]},
]

# GDD words -> capability needs
NEED_WORDS: Dict[str, List[str]] = {
    "third_person": ["third-person", "third person", "over-the-shoulder", "tps"],
    "first_person": ["first-person", "first person", "fps"],
    "shooter": ["shooter", "gun", "rifle", "ammo", "shoot", "firearm"],
    "melee": ["melee", "sword", "combo", "parry", "blade", "axe"],
    "fighting": ["fighting game", "fighter", "versus", "1v1", "round-based"],
    "stealth": ["stealth", "sneak", "detection", "takedown"],
    "climbing": ["climb", "mantle", "ledge", "vault", "parkour", "traversal"],
    "swimming": ["swim", "underwater", "dive"],
    "animals": ["animal", "creature", "wolf", "horse", "dragon"],
    "riding": ["ride", "mount", "horse"],
    "vehicles": ["vehicle", "car", "drive", "truck", "airplane", "aircraft"],
    "multiplayer": ["multiplayer", "co-op", "coop", "online", "pvp"],
    "quests": ["quest", "mission", "objective"],
    "dialogue": ["dialogue", "dialog", "conversation", "npc talk"],
    "inventory": ["inventory", "loot", "crafting", "items"],
    "survival": ["survival", "hunger", "stamina", "thirst"],
    "ai_squad": ["squad", "flank", "suppress"],
    "ai_crowds": ["crowd", "civilians", "city population"],
    "ai_wildlife": ["wildlife", "predator", "prey"],
    "ai_companion": ["companion", "ally", "follower"],
}
NEED_TO_CAPS = {"stealth": ["ai_stealth"], "survival": ["stats", "health"], "fighting": ["fighting"]}


def _norm(s: str) -> str:
    return s.lower().replace("\\", "/")


def load_catalog(project_root: str = "") -> List[dict]:
    cat = [dict(c) for c in CATALOG]
    extra = os.path.join(project_root, "trimforge_systems.json") if project_root else ""
    if extra and os.path.isfile(extra):
        try:
            with open(extra, "r", encoding="utf-8") as f:
                for c in json.load(f):
                    cat = [x for x in cat if x["id"] != c.get("id")] + [c]
        except (OSError, ValueError):
            pass
    return cat


def _index_project(root: str, max_files: int = 60000, ns_scan_limit: int = 4000) -> dict:
    """Folder paths, asmdef/uplugin names, packages, and a sample of C# namespaces."""
    folders, asm, plugins, namespaces = set(), set(), set(), set()
    cs_seen = 0
    n = 0
    for base in ("Assets", "Packages", "Plugins", "Content", "Source"):
        top = os.path.join(root, base)
        if not os.path.isdir(top):
            continue
        for d, dirs, files in os.walk(top):
            dirs[:] = [x for x in dirs if x not in ("Library", "Intermediate", "Binaries", "Saved", ".git")]
            folders.add(_norm(os.path.relpath(d, root)))
            for fn in files:
                n += 1
                if n > max_files:
                    break
                low = fn.lower()
                if low.endswith(".asmdef"):
                    asm.add(low[:-7])
                elif low.endswith(".uplugin"):
                    plugins.add(low[:-8])
                elif low.endswith(".cs") and cs_seen < ns_scan_limit:
                    cs_seen += 1
                    try:
                        with open(os.path.join(d, fn), "r", encoding="utf-8", errors="ignore") as f:
                            head = f.read(4000)
                        for m in re.finditer(r"namespace\s+([A-Za-z_][\w.]*)", head):
                            namespaces.add(m.group(1))
                    except OSError:
                        pass
    pk = set()
    man = os.path.join(root, "Packages", "manifest.json")
    if os.path.isfile(man):
        try:
            with open(man, "r", encoding="utf-8") as f:
                pk = {k.lower() for k in json.load(f).get("dependencies", {})}
        except (OSError, ValueError):
            pass
    for up in [f for f in os.listdir(root) if f.endswith(".uproject")] if os.path.isdir(root) else []:
        try:
            with open(os.path.join(root, up), "r", encoding="utf-8") as f:
                for p in json.load(f).get("Plugins", []):
                    if p.get("Enabled"):
                        plugins.add(p.get("Name", "").lower())
        except (OSError, ValueError):
            pass
    return {"folders": folders, "asmdef": asm, "plugins": plugins, "packages": pk, "namespaces": namespaces}


def scan(project_root: str, engine: Optional[str] = None) -> List[dict]:
    """Installed systems with the evidence that matched."""
    idx = _index_project(project_root)
    found = []
    for c in load_catalog(project_root):
        if engine and c["engine"] != engine:
            continue
        ev = []
        sig = c.get("sig", {})
        for f in sig.get("folders", []):
            if any(fp.endswith(f) or ("/" + f + "/") in (fp + "/") or fp.split("/")[-1] == f for fp in idx["folders"]):
                ev.append("folder:" + f)
        ev += ["asmdef:" + a for a in sig.get("asmdef", []) if any(a in x for x in idx["asmdef"])]
        ev += ["plugin:" + p for p in sig.get("plugins", []) if p in idx["plugins"]]
        ev += ["package:" + p for p in sig.get("packages", []) if any(x.startswith(p) for x in idx["packages"])]
        ev += ["namespace:" + n for n in sig.get("namespaces", []) if any(x.startswith(n) for x in idx["namespaces"])]
        if ev:
            found.append(dict(c, evidence=sorted(set(ev))))
    return found


def needs_from_text(text: str) -> Dict[str, int]:
    t = text.lower()
    out = {}
    for need, words in NEED_WORDS.items():
        hits = sum(len(re.findall(r"(?<![a-z])" + re.escape(w) + r"(?:s|es|ing|ed)?(?![a-z])", t)) for w in words)
        if hits:
            out[need] = hits
    return out


def suggest(needs: Dict[str, int], installed: Sequence[dict], engine: str, prefer: Sequence[str] = ("atpc",),
            catalog: Optional[List[dict]] = None) -> Dict[str, List[dict]]:
    """Rank controllers / AI / frameworks for the spec. Installed systems score higher,
    then coverage of the GDD needs; 'prefer' ids (e.g. the user's own ATPC) win ties."""
    catalog = catalog or load_catalog()
    have = {s["id"] for s in installed}
    want = set()
    for n in needs:
        want.add(n)
        want.update(NEED_TO_CAPS.get(n, []))
    ai_want = {w for w in want if w.startswith("ai_")} | ({"ai_melee"} if "melee" in want else set()) | \
              ({"ai_ranged"} if "shooter" in want else set())
    out = {"controller": [], "ai": [], "framework": []}
    for c in catalog:
        if c["engine"] != engine:
            continue
        caps = set(c.get("caps", []))
        target = ai_want if c["kind"] == "ai" else {w for w in want if not w.startswith("ai_")}
        covered = sorted(caps & target)
        missing = sorted(target - caps)
        score = len(covered) * 2 + (5 if c["id"] in have else 0) + (2 if c["id"] in prefer else 0)
        if not covered and c["id"] not in have:
            continue
        why = []
        if c["id"] in have:
            why.append("installed")
        if c["id"] in prefer:
            why.append("your own system")
        if covered:
            why.append("covers " + ", ".join(x.replace("_", " ") for x in covered))
        out.setdefault(c["kind"], []).append({"id": c["id"], "name": c["name"], "score": score, "installed": c["id"] in have,
                                              "covers": covered, "gaps": missing, "why": "; ".join(why)})
    for k in out:
        out[k].sort(key=lambda r: (-r["score"], r["name"]))
    return out

"""CLI: python -m gamewright <GDD.md> --out <dir> [--project <Unity/Unreal project>] [--engine unity|unreal]
     python -m gamewright publish [--init] [--dry-run] [--live --yes] [--stores steam,itch,epic]

Writes gamespec.json, gdd_lint.md, systems.md and, per level, <level>.plan.json, <level>.plan.svg and
<level>.elevation.svg. Nothing is built in the engine until the plan is approved (set "approved": true
in the .plan.json or press Approve in the engine plugin).
"""
import argparse
import os

from . import blockout, gdd_reader, gdd_lint, layout2d, props
from .gamespec import GameSpec, merge


def main(argv=None):
    import sys
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] == "levelforge":
        from . import levelforge
        return levelforge.main(args[1:])
    if args and args[0] == "publish":
        from . import publish
        return publish.main(args[1:])
    if args and args[0] == "template":
        return template_main(args[1:])
    if args and args[0] == "dress":
        return dress_main(args[1:])
    if args and args[0] == "wire":
        return wire_main(args[1:])
    if args and args[0] == "validate":
        return validate_main(args[1:])
    if args and args[0] == "scale-sheet":
        from . import scale_sheet
        return scale_sheet.main(args[1:])
    ap = argparse.ArgumentParser(prog="gamewright")
    ap.add_argument("gdd")
    ap.add_argument("--out", default="gamewright_out")
    ap.add_argument("--project", default="")
    ap.add_argument("--engine", default="")
    ap.add_argument("--prefer", default="atpc", help="comma list of system ids to prefer")
    a = ap.parse_args(args)
    os.makedirs(a.out, exist_ok=True)
    with open(a.gdd, "r", encoding="utf-8") as f:
        md = f.read()
    spec = gdd_reader.read(md, os.path.splitext(os.path.basename(a.gdd))[0])
    old_path = os.path.join(a.out, "gamespec.json")
    if os.path.isfile(old_path):
        spec = merge(GameSpec.load(old_path), spec)
    spec.flags = gdd_lint.lint(spec)
    lines = ["# GDD lint: " + gdd_lint.summary(spec.flags), ""]
    lines += ["- **{}** · {} · {}".format(i["severity"].upper(), i["where"], i["message"]) for i in spec.flags]
    prop_specs, prop_notes = props.sync(spec.props, a.out)
    lines += ["- **NOTE** · Props · " + n for n in prop_notes]
    for n in prop_notes:
        print("props: " + n)
    if prop_specs:
        print("props: {} spec file(s) in {}".format(len(prop_specs), os.path.join(a.out, "props")))
    with open(os.path.join(a.out, "gdd_lint.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    # systems
    try:
        from trimforge_core import systems as SY, engine_send
        engine = a.engine
        installed = []
        if a.project:
            info = engine_send.detect(a.project)
            engine = engine or (info["engine"] if info else "unity")
            installed = SY.scan(info["root"] if info else a.project, engine)
        engine = engine or "unity"
        sug = SY.suggest(spec.needs, installed, engine, prefer=[x for x in a.prefer.split(",") if x])
        spec.systems.engine = engine
        spec.systems.suggestions = sug
        pref = {k: v.lower() for k, v in spec.preferences.items()}
        def pick(kind, wanted):
            for r in sug.get(kind, []):
                if wanted and (wanted in r["name"].lower() or wanted.replace(" ", "_") == r["id"]):
                    return r["id"]
            return sug[kind][0]["id"] if sug.get(kind) else ""
        if not spec.systems.controller:
            spec.systems.controller = pick("controller", pref.get("controller", ""))
        if not spec.systems.ai:
            ai_pick = pick("ai", pref.get("ai", ""))
            spec.systems.ai = [ai_pick] if ai_pick else []
        out = ["# Systems ({})".format(engine), "", "Installed: " + (", ".join(s["name"] for s in installed) or "none found"), ""]
        for kind in ("controller", "ai", "framework"):
            out.append("## " + kind.title())
            for r in sug.get(kind, [])[:6]:
                out.append("- {} {} · {}{}".format("✔" if r["installed"] else "○", r["name"], r["why"],
                                                  " · gaps: " + ", ".join(r["gaps"]) if r["gaps"] else ""))
            out.append("")
        with open(os.path.join(a.out, "systems.md"), "w", encoding="utf-8") as f:
            f.write("\n".join(out))
    except ImportError:
        pass
    for L in spec.levels:
        plan_path = os.path.join(a.out, L.id + ".plan.json")
        previous = None
        if os.path.isfile(plan_path):
            try:
                previous = layout2d.Plan.load(plan_path)
            except (OSError, ValueError, KeyError, TypeError) as e:
                print("{}: could not read the existing plan ({}); generating a fresh one".format(L.id, e))
        plan = layout2d.plan_level(spec, L, previous=previous)
        if previous is not None:
            kept = sum(1 for r in plan.rooms if r.locked)
            state = "still approved" if plan.approved else (
                "approval cleared: the plan changed, review and approve it again" if previous.approved else "draft")
            print("{}: kept {} hand-placed room(s) and your metrics; {}".format(L.id, kept, state))
        plan.save(plan_path)
        for w in blockout.save(plan, os.path.join(a.out, L.id + ".blockout.json"), prop_specs)["warnings"]:
            print("{}: blockout: {}".format(L.id, w))
        with open(os.path.join(a.out, L.id + ".plan.svg"), "w", encoding="utf-8") as f:
            f.write(layout2d.render_svg(plan, spec, "{} · {}".format(spec.title, L.name)))
        with open(os.path.join(a.out, L.id + ".elevation.svg"), "w", encoding="utf-8") as f:
            f.write(layout2d.render_elevation(plan, L.name))
    spec.save(old_path)
    print("{}: {} level(s), {} mission(s); lint: {}".format(spec.title, len(spec.levels), len(spec.missions),
                                                           gdd_lint.summary(spec.flags)))
    return 0


def dress_main(args):
    """python -m gamewright dress <out> --catalog <dress_catalog.json | folder> [--level X]"""
    import glob
    from . import dress, layout2d
    ap = argparse.ArgumentParser(prog="gamewright dress", description="Stage 5: swap blockout boxes for tagged assets.")
    ap.add_argument("out", help="GameWright output folder (with <level>.plan.json and <level>.blockout.json)")
    ap.add_argument("--catalog", required=True, help="dress_catalog.json, or a folder with one and/or TrimForge manifests")
    ap.add_argument("--level", default="", help="only this level id")
    a = ap.parse_args(args)
    done = 0
    for plan_path in sorted(glob.glob(os.path.join(a.out, "*.plan.json"))):
        plan = layout2d.Plan.load(plan_path)
        if a.level and plan.level != a.level:
            continue
        blockout_path = plan_path[: -len(".plan.json")] + ".blockout.json"
        if not plan.approved:
            print("{}: plan not approved; approve it (and build the blockout) before Dress.".format(plan.level))
            continue
        if not os.path.isfile(blockout_path):
            print("{}: no {} yet; run the GameWright CLI first.".format(plan.level, os.path.basename(blockout_path)))
            continue
        path, d = dress.write(plan, blockout_path, a.catalog)
        roles = ", ".join("{} {}/{}".format(r, s["dressed"], s["dressed"] + s["kept"]) for r, s in sorted(d["report"]["roles"].items()))
        print("{}: {} asset instances ({}); {} part(s) kept as blockout. Report: {}".format(
            plan.level, len(d["instances"]), roles or "nothing tagged", len(d["kept"]), path[:-5] + ".md"))
        done += 1
    return 0 if done else 1


def _approved_levels(out, level, what):
    """(plan, blockout path) for each approved level in an output folder that has blockout data."""
    import glob
    from . import layout2d
    for plan_path in sorted(glob.glob(os.path.join(out, "*.plan.json"))):
        plan = layout2d.Plan.load(plan_path)
        if level and plan.level != level:
            continue
        blockout_path = plan_path[: -len(".plan.json")] + ".blockout.json"
        if not plan.approved:
            print("{}: plan not approved; approve it (and build the blockout) before {}.".format(plan.level, what))
        elif not os.path.isfile(blockout_path):
            print("{}: no {} yet; run the GameWright CLI first.".format(plan.level, os.path.basename(blockout_path)))
        else:
            yield plan, blockout_path


def wire_main(args):
    """python -m gamewright wire <out> [--level X]"""
    from . import wire
    ap = argparse.ArgumentParser(prog="gamewright wire", description="Stage 6: missions, triggers, spawners, music, SFX, UI, saves.")
    ap.add_argument("out", help="GameWright output folder (gamespec.json, <level>.plan.json, <level>.blockout.json)")
    ap.add_argument("--level", default="")
    a = ap.parse_args(args)
    spec_path = os.path.join(a.out, "gamespec.json")
    if not os.path.isfile(spec_path):
        print("No gamespec.json in {}; run the GameWright CLI first.".format(a.out))
        return 1
    spec = GameSpec.load(spec_path)
    done = 0
    for plan, blockout_path in _approved_levels(a.out, a.level, "Wire"):
        path, w = wire.write(spec, plan, blockout_path)
        print("{}: {} mission(s), {} trigger(s), {} lock(s), {} spawner(s), {} pickup(s), {} checkpoint(s), {} music zone(s) -> {}".format(
            plan.level, len(w["missions"]), len(w["triggers"]), len(w["locks"]), len(w["spawners"]), len(w["pickups"]),
            len(w["checkpoints"]), len(w["music"]), path))
        for n in w["notes"]:
            print("{}: wire: {}".format(plan.level, n))
        done += 1
    return 0 if done else 1


def validate_main(args):
    """python -m gamewright validate <out> [--level X]"""
    from . import validate
    ap = argparse.ArgumentParser(prog="gamewright validate", description="Stage 7: can the level be completed, and does it fit its budgets?")
    ap.add_argument("out", help="GameWright output folder (plan, blockout.json, wire.json; dress.json when dressed)")
    ap.add_argument("--level", default="")
    a = ap.parse_args(args)
    spec_path = os.path.join(a.out, "gamespec.json")
    platforms = validate.platforms_of(GameSpec.load(spec_path).preferences) if os.path.isfile(spec_path) else []
    done, errors = 0, 0
    for plan, blockout_path in _approved_levels(a.out, a.level, "Validate"):
        try:
            path, v = validate.write(plan, blockout_path, platforms)
        except FileNotFoundError as e:
            print("{}: {}".format(plan.level, e))
            continue
        s = v["summary"]
        print("{}: {} - bot completed {}/{} objectives; {} error(s), {} warning(s). Report: {}".format(
            plan.level, "playable" if v["ok"] else "NOT playable", s["completed"], s["objectives"], s["errors"], s["warnings"],
            path[:-5] + ".md"))
        for c in v["checks"]:
            if c["severity"] != "info":
                print("  {}: {}".format(c["severity"], c["message"]))
        errors += s["errors"]
        done += 1
    return 0 if done and not errors else 1


def template_main(args):
    """python -m gamewright template <kind> [--rooms N] [--floors N] [--seed N] [--name X] [--scale F] [--into GDD.md]"""
    from . import templates
    ap = argparse.ArgumentParser(prog="gamewright template", description="Generate a level layout as GDD Markdown.")
    ap.add_argument("kind", choices=templates.KINDS)
    ap.add_argument("--rooms", type=int, default=6)
    ap.add_argument("--floors", type=int, default=3, help="tower only")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--name", default="")
    ap.add_argument("--scale", type=float, default=1.0, help="room size multiplier")
    ap.add_argument("--into", default="", help="add the level to this GDD's '## Levels' section instead of printing it")
    a = ap.parse_args(args)
    level = templates.generate(a.kind, a.rooms, a.seed, a.name, a.floors, a.scale)
    if not a.into:
        print(level, end="")
        return 0
    md = ""
    if os.path.isfile(a.into):
        with open(a.into, "r", encoding="utf-8") as f:
            md = f.read()
    with open(a.into, "w", encoding="utf-8") as f:
        f.write(templates.insert_level(md, level))
    print("Added {} to {}. Next: python -m gamewright {} --out <folder>".format(level.splitlines()[0][4:], a.into, a.into))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

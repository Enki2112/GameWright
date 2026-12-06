"""Build web/gamewright_planner.html: a single self-contained page from web/src (core.js + app.html),
the brand icons and docs/GDD_TEMPLATE.md as the sample GDD.

    python web/build.py
"""
import base64
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "web", "src")
ICONS = os.path.join(ROOT, "design", "brand", "gamewright", "icons", "32")


def read(*p):
    with open(os.path.join(*p), "r", encoding="utf-8") as f:
        return f.read()


def icon(name):
    with open(os.path.join(ICONS, name + ".png"), "rb") as f:
        return "data:image/png;base64," + base64.b64encode(f.read()).decode("ascii")


def build():
    html = read(SRC, "app.html")
    core = read(SRC, "core.js").replace("if (typeof module !== \"undefined\") module.exports = GW;", "")
    sample = json.dumps(read(ROOT, "docs", "GDD_TEMPLATE.md"), ensure_ascii=False).replace("</", "<\\/")
    html = html.replace("/*@@CORE@@*/", core).replace('/*@@SAMPLE@@*/""', sample)
    html = re.sub(r"@@ICON:(\w+)@@", lambda m: icon(m.group(1)), html)
    out = os.path.join(ROOT, "web", "gamewright_planner.html")
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(html)
    return out


def viewer_samples():
    """Blockout data for the preview's sample levels, made by the real Python blockout (so it never drifts)."""
    import sys
    sys.path.insert(0, ROOT)
    from gamewright import blockout, gdd_reader, layout2d, props, templates, validate, wire
    gdd = read(ROOT, "docs", "GDD_TEMPLATE.md")
    levels = [
        ("Research Station (sample GDD, 4 x 5 m stairwell)", gdd.replace("Stairwell (4 x 6 m", "Stairwell (4 x 5 m")),
        ("Boss Arena (arena template, seed 3)", "## Levels\n" + templates.generate("arena", 7, 3, "Boss Arena")),
        ("Signal Tower (tower template, 3 floors)", "## Levels\n" + templates.generate("tower", 8, 4, "Signal Tower", 3)),
    ]
    out = {}
    for label, md in levels:
        g = gdd_reader.read(md)
        plan = layout2d.plan_level(g, g.levels[0])
        data = blockout.build(plan, [props.spec_from_prop(p) for p in g.props])
        # Later stages ride along so the samples show the mission (Wire) and the playtest route (Validate).
        w = wire.build(g, plan, data)
        if w.get("objectives") or w.get("triggers"):
            data["wire"] = w
            data["validate"] = validate.build(plan, data, w)
        out[label] = data
    return out


def build_viewer():
    html = read(SRC, "viewer.html")
    html = html.replace("/*@@SAMPLES@@*/{}", json.dumps(viewer_samples(), separators=(",", ":")).replace("</", "<\\/"))
    out = os.path.join(ROOT, "web", "blockout_viewer.html")
    # The Unity package and the Unreal plugin ship a copy for their Preview buttons (they fill /*@@BLOCKOUT@@*/null).
    copies = [os.path.join(ROOT, "unity", "com.enki.gamewright", "Editor", "Preview", "blockout_viewer.html"),
              os.path.join(ROOT, "unreal", "GameWright", "Resources", "blockout_viewer.html")]
    for path in [out] + copies:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(html)
    return out


if __name__ == "__main__":
    print(build())
    print(build_viewer())

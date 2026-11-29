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


if __name__ == "__main__":
    print(build())

"""Record the narrated GameWright blockout tutorial on the Blockout Preview (web/blockout_viewer.html).

    python web/build.py                       # makes the preview with its sample levels
    python web/tutorial/record_blockout.py

Narration clips: dist/tutorial/audio_blockout/<scene id>.mp3 (script: web/tutorial/blockout_script.json).
The preview draws blockout.json, the same data Unity and Unreal build from; the narration says so.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import record  # noqa: E402
from record import nap  # noqa: E402

ROOT = record.ROOT
SCRIPT = json.load(open(os.path.join(ROOT, "web", "tutorial", "blockout_script.json"), encoding="utf-8"))
AUDIO = os.path.join(ROOT, "dist", "tutorial", "audio_blockout")
SAMPLE = "Research Station (sample GDD, 4 x 5 m stairwell)"
ARENA = "Boss Arena (arena template, seed 3)"
TOWER = "Signal Tower (tower template, 3 floors)"
CACHE = os.path.join(ROOT, "out", "chrome-cache")
GPU = ["--use-angle=d3d11", "--enable-gpu", "--ignore-gpu-blocklist", "--disk-cache-dir=" + CACHE, "--disable-gpu-shader-disk-cache"]


def scenes(d):
    p = d.p
    gw = lambda js: p.evaluate("() => { " + js + " }")

    def toggle(layer, on):
        """Click a layer checkbox with the visible cursor, only if it needs changing."""
        if p.evaluate("l => document.getElementById('ly_' + l).checked", layer) != on:
            d.click("#ly_" + layer, 0.1, 0.5, 0.6)
            nap(0.3)

    def pick(name):
        d.to("#dataset", 0.5, 0.5, 0.7)     # no click: a native <select> popup can crash headless Chrome
        d.spot("#dataset", 6)
        nap(0.4)
        p.select_option("#dataset", name)
        d.spot(None)
        nap(0.6)

    def b01_intro():
        gw("gw.view('persp', 0); gw.orbit(0.10);")
        nap(1.0)
        d.js("() => { tw.title(false); document.getElementById('tw-cap').style.maxWidth = '900px'; }")
        nap(3.5)
        d.spot("#note", 6)
        d.to("#note", 0.5, 0.5, 1.0)
        nap(3.0)
        d.spot(None)

    def b02_gate():
        gw("gw.orbit(0); gw.view('top', 1.6);")
        nap(1.8)
        d.spot("#stats", 6)
        d.to("#stats .ok", 0.3, 0.5, 1.0)
        d.expect("sample has no blockout warnings", "() => !!document.querySelector('#stats .ok')")
        nap(2.5)
        d.spot(None)

    def b03_doors():
        toggle("xray", True)
        toggle("doors", True)
        gw("gw.focusRoom('lobby', 1.6, 20, 0.45);")
        d.expect("door triggers drawn", "() => gw.data().doors.length > 0 && document.getElementById('ly_doors').checked")
        nap(2.2)
        d.to("#view", 0.55, 0.45, 1.2)

    def b04_corridors():
        toggle("doors", False)
        corner = p.evaluate("""() => { const parts = gw.data().parts;
            const bend = parts.find(q => q.group.startsWith('Corridor_') && q.name === 'Floor_2') || parts.find(q => q.group.startsWith('Corridor_'));
            return bend ? bend.center : null; }""")
        if corner:
            p.evaluate("c => gw.focusPoint(c, 1.6, 10, 0.5, 1.1)", corner)
        nap(2.0)
        gw("gw.orbit(0.18);")
        nap(4.0)
        gw("gw.orbit(0);")

    def b05_stairs():
        d.expect("switchback landing in the sample", "() => gw.data().parts.some(q => /_Landing$/.test(q.name))")
        toggle("upper", False)
        gw("gw.focusRoom('stairwell', 1.6, 8.5, 0.95);")
        nap(2.0)
        gw("gw.orbit(0.22);")
        nap(6.5)
        gw("gw.orbit(0);")
        toggle("upper", True)
        gw("gw.focusRoom('stairwell', 1.4, 12, 0.6);")

    def b06_navmesh():
        toggle("links", True)
        gw("gw.view('persp', 1.6);")
        d.expect("links drawn", "() => (gw.data().nav.links || []).length > 0")
        nap(2.0)
        d.spot("#legend", 6)
        d.to("#legend", 0.4, 0.75, 1.0)
        nap(2.5)
        d.spot(None)
        gw("gw.focusRoom('lobby', 1.6, 11, 0.4);")
        nap(2.5)
        gw("gw.orbit(0.16);")
        nap(3.0)
        gw("gw.orbit(0);")

    def b07_lighting():
        toggle("xray", False)
        d.click('#rooms [data-room="lobby"]', 0.3, 0.5, 0.8)
        nap(4.0)
        d.click('#rooms [data-room="server_hall"]', 0.3, 0.5, 0.8)
        d.expect("server hall is combat", "() => gw.rooms().find(r => r.id === 'server_hall').mood === 'combat'")
        nap(4.0)
        gw("gw.view('persp', 1.6);")

    def b08_vfx():
        d.click('#rooms [data-room="airlock"]', 0.3, 0.5, 0.7)
        nap(2.6)
        d.click('#rooms [data-room="security_office"]', 0.3, 0.5, 0.7)
        nap(2.6)
        d.click('#rooms [data-room="server_hall"]', 0.3, 0.5, 0.7)
        nap(2.4)
        d.click('#rooms [data-room="roof_access"]', 0.3, 0.5, 0.7)

    def b09_arena():
        pick(ARENA)
        d.expect("arena is boss mood", "() => gw.rooms().some(r => r.id === 'arena' && r.mood === 'boss')")
        gw("gw.focusRoom('arena', 1.8, 26, 0.6);")
        nap(2.2)
        gw("gw.orbit(0.15);")

    def b10_tower():
        gw("gw.orbit(0);")
        pick(TOWER)
        d.expect("tower has three floors", "() => new Set(gw.rooms().map(r => Math.round(r.point[2] / 3.6))).size === 3")
        toggle("xray", True)
        gw("gw.view('persp', 1.4); gw.orbit(0.2);")

    def b11_outro():
        nap(4.0)
        gw("gw.orbit(0.12);")

    return [b01_intro, b02_gate, b03_doors, b04_corridors, b05_stairs, b06_navmesh, b07_lighting, b08_vfx, b09_arena, b10_tower, b11_outro]


if __name__ == "__main__":
    record.produce(os.path.join(ROOT, "web", "blockout_viewer.html"), SCRIPT, AUDIO, "GameWright_Blockout_Tutorial.mp4", scenes,
                   "() => window.gw && document.fonts && document.fonts.status === 'loaded'",
                   title="Blockout tutorial · rooms, stairs, NavMesh, lighting and VFX from one approved plan",
                   launch_args=GPU, timeline_name="timeline_blockout.json", every_nth=2)   # 30 fps capture for a 60 fps 3D page

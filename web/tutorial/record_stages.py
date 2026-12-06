"""Record the narrated GameWright Dress / Wire / Validate tutorial on the Blockout Preview (web/blockout_viewer.html).

    python web/build.py                       # makes the preview; its samples carry wire.json and validate.json
    python web/tutorial/record_stages.py

Narration clips: dist/tutorial/audio_stages/<scene id>.mp3 (script: web/tutorial/stages_script.json).
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import record  # noqa: E402
from record import nap  # noqa: E402
from record_blockout import GPU, SAMPLE  # noqa: E402

ROOT = record.ROOT
SCRIPT = json.load(open(os.path.join(ROOT, "web", "tutorial", "stages_script.json"), encoding="utf-8"))
AUDIO = os.path.join(ROOT, "dist", "tutorial", "audio_stages")
ROUTE_SPEED = 6.5          # route units per second: the bot finishes early in the Unity/Unreal scene


def scenes(d):
    p = d.p
    gw = lambda js: p.evaluate("() => { " + js + " }")

    def toggle(layer, on):
        """Click a layer checkbox with the visible cursor, only if it needs changing."""
        if p.evaluate("l => document.getElementById('ly_' + l).checked", layer) != on:
            d.click("#ly_" + layer, 0.1, 0.5, 0.6)
            nap(0.3)

    def stats_to(section):
        """Scroll the stats card so a section heading (WIRE, VALIDATE) is at its top."""
        p.evaluate("""t => { const s = document.getElementById('stats');
            const h = [...s.querySelectorAll('h2')].find(e => e.textContent.trim().toUpperCase() === t);
            if (h) s.scrollTo({ top: h.offsetTop - 12, behavior: 'smooth' }); }""", section)
        nap(0.8)

    def s01_intro():
        gw("gw.set('mission', false); gw.set('route', false); gw.view('persp', 0); gw.orbit(0.10);")
        d.expect("sample carries wire and validate", "() => !!(gw.data().wire && gw.data().validate)")
        nap(1.0)
        d.js("() => { tw.title(false); document.getElementById('tw-cap').style.maxWidth = '900px'; }")
        nap(4.0)
        d.spot("#note", 6)
        d.to("#note", 0.5, 0.5, 1.0)
        nap(3.0)
        d.spot(None)

    def s02_dress():
        gw("gw.orbit(0); gw.focusRoom('server_hall', 1.6, 18, 0.55);")
        nap(2.4)
        d.spot("#layers", 6)
        d.to("#ly_props", 0.1, 0.5, 0.9)
        nap(2.0)
        d.spot(None)
        nap(2.0)
        gw("gw.orbit(0.14);")

    def s03_mission():
        gw("gw.orbit(0);")
        toggle("xray", True)
        toggle("mission", True)
        gw("gw.view('persp', 1.6);")
        nap(2.0)
        stats_to("WIRE")
        d.spot("#stats", 6)
        d.to("#stats", 0.5, 0.6, 1.0)
        nap(2.6)
        d.spot(None)

    def s04_triggers():
        d.expect("four objectives wired", "() => document.querySelectorAll('.lbl.obj').length === 4")
        gw("gw.focusRoom('security_office', 1.6, 13, 0.6);")
        nap(3.4)
        gw("gw.focusRoom('lobby', 1.6, 15, 0.55);")
        nap(3.0)

    def s05_locks():
        d.expect("two locks need the keycard", "() => [...document.querySelectorAll('.lbl.lock')].filter(e => /keycard/i.test(e.textContent)).length === 2")
        gw("gw.focusRoom('server_hall', 1.6, 20, 0.6);")
        nap(2.2)
        d.to(".lbl.lock", 0.5, 0.5, 1.0)                  # point at the first lock label
        nap(2.0)
        d.to(".lbl.lock >> nth=1", 0.5, 0.5, 1.0)          # then the second
        nap(1.5)

    def s06_more():
        gw("gw.view('persp', 1.6); gw.orbit(0.12);")
        nap(1.0)
        d.spot("#stats", 6)
        d.to("#stats", 0.5, 0.75, 1.0)
        nap(4.0)
        d.spot(None)

    def s07_validate():
        gw("gw.orbit(0);")
        toggle("route", True)
        gw("gw.view('top', 1.6);")
        nap(3.0)
        gw("gw.view('persp', 1.8); gw.orbit(0.10);")

    def s08_verdict():
        gw("gw.orbit(0);")
        stats_to("VALIDATE")
        d.expect("verdict is playable", "() => /Playable: 4 of 4/.test(document.getElementById('stats').textContent)")
        d.spot("#stats", 6)
        d.to("#stats", 0.4, 0.55, 1.0)
        nap(5.0)
        d.spot(None)

    def cap_top(on):
        """The route checklist sits bottom-centre, where the caption goes; move the caption up while it shows."""
        d.js("on => { const c = document.getElementById('tw-cap'); c.classList.toggle('top', on); c.style.maxWidth = on ? '820px' : '900px'; }", on)

    def s09_route():
        cap_top(True)
        gw("gw.view('persp', 1.4);")
        nap(1.6)
        d.spot("#btnRoute", 6)
        d.click("#btnRoute", 0.5, 0.5, 0.9)
        p.evaluate("s => gw.playRoute(s)", ROUTE_SPEED)    # same call as the button, at the recording's pace
        nap(0.8)
        d.spot(None)
        d.glide(record.W * 0.6, record.H * 0.4, 0.8)

    def s10_route2():
        nap(0.5)

    def s11_engines():
        nap(5.5)
        d.expect("bot finished the route", "() => { const b = gw.bot(); return !!b && b.done >= 4; }")
        gw("gw.orbit(0.10);")

    def s12_outro():
        cap_top(False)
        nap(1.0)
        gw("gw.orbit(0.14);")

    return [s01_intro, s02_dress, s03_mission, s04_triggers, s05_locks, s06_more, s07_validate, s08_verdict,
            s09_route, s10_route2, s11_engines, s12_outro]


if __name__ == "__main__":
    record.produce(os.path.join(ROOT, "web", "blockout_viewer.html"), SCRIPT, AUDIO, "GameWright_Dress_Wire_Validate_Tutorial.mp4", scenes,
                   "() => window.gw && document.fonts && document.fonts.status === 'loaded'",
                   title="Dress, Wire, Validate · a mission you can play and prove, from one approved plan",
                   launch_args=GPU, timeline_name="timeline_stages.json", every_nth=2)

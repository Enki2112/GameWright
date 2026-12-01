"""Record the narrated GameWright props tutorial: GDD '## Props', lint, spec files, scale sheets, blockout proxies,
measured sizes and the asset-skill hand-off.

    python web/build.py
    python web/tutorial/record_props.py [--concepts <folder with supply_chest.png and access_terminal.png>]

Everything on screen is real output: the script runs the GameWright CLI and the scale-sheet command on a demo copy of
docs/GDD_TEMPLATE.md (in out/props_tutorial), captures their console output and files, and shows the blockout in the
Blockout Preview. Narration: dist/tutorial/audio_props/<scene id>.mp3 (script: web/tutorial/props_script.json).
"""
import argparse
import base64
import contextlib
import html
import io
import json
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import record  # noqa: E402
from record import nap  # noqa: E402

ROOT = record.ROOT
sys.path.insert(0, ROOT)
from gamewright import blockout, gdd_reader, gdd_lint, layout2d, props as P  # noqa: E402
from gamewright.__main__ import main as gw_main  # noqa: E402

SCRIPT = json.load(open(os.path.join(HERE, "props_script.json"), encoding="utf-8"))
AUDIO = os.path.join(ROOT, "dist", "tutorial", "audio_props")
WORK = os.path.join(ROOT, "out", "props_tutorial")
CACHE = os.path.join(ROOT, "out", "chrome-cache")
ARGS = ["--use-angle=d3d11", "--enable-gpu", "--ignore-gpu-blocklist", "--disk-cache-dir=" + CACHE, "--disable-gpu-shader-disk-cache",
        "--allow-file-access-from-files", "--disable-web-security"]   # the guide drives the preview in an iframe (local files only)

DEMO_PROPS = '''## Props
- Server rack: 0.6 x 1.0 x 2.0 m, full cover, against wall, [[Server Hall]] x8
- Supply chest: 1.4 x 0.7 x 0.9 m, low cover, [[Lobby]] x3, [[Server Hall]] x2, concept: concept/supply_chest.png
- Access terminal: 0.6 x 0.5 x 1.8 m, interactable, against wall, [[Lobby]], [[Server Hall]] x2, concept: concept/access_terminal.png
- Security desk: 1.6 x 0.8 x 0.75 m, interactable, against wall, [[Security Office]]
- Filing cabinet: 0.5 x 0.6 x 1.3 m, against wall, [[Security Office]] x2
- Generator: 3 x 2 x 2.4 m, blocker, centre, [[Generator Room]]
'''
BAD_PROPS = '''## Props
- Desk: [[Security Office]]
- Statue: 1 x 1 x 3.5 m, decor, [[Generator Room]]
- Sandbag wall: 2 x 0.5 x 0.5 m, low cover, [[Lobby]]
- Crate: 1.2 x 1.2 x 1 m, low cover, [[Cargo Bay]]
'''


def _gdd(props_md):
    t = open(os.path.join(ROOT, "docs", "GDD_TEMPLATE.md"), encoding="utf-8").read()
    head, _, rest = t.partition("## Props")
    return head + props_md + "\n## Music" + rest.split("## Music", 1)[1]


def _run(args):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = gw_main(args)
    return code, buf.getvalue()


def _img(path):
    with open(path, "rb") as f:
        return "data:image/png;base64," + base64.b64encode(f.read()).decode("ascii")


def prepare(concepts):
    """Run GameWright on the demo GDD and return everything the guide shows."""
    shutil.rmtree(WORK, ignore_errors=True)
    os.makedirs(os.path.join(WORK, "concept"))
    for n in ("supply_chest.png", "access_terminal.png"):
        src = os.path.join(concepts, n)
        if not os.path.isfile(src):
            sys.exit("missing concept image: " + src)
        shutil.copy(src, os.path.join(WORK, "concept", n))
    gdd = os.path.join(WORK, "station.md")
    with open(gdd, "w", encoding="utf-8") as f:
        f.write(_gdd(DEMO_PROPS))
    out = os.path.join(WORK, "GameWright")
    cwd = os.getcwd()
    os.chdir(WORK)
    try:
        _code, cli = _run(["station.md", "--out", "GameWright"])
        _code, sheets = _run(["scale-sheet", os.path.join("GameWright", "props")])
    finally:
        os.chdir(cwd)
    assert os.path.isfile(os.path.join(out, "props", "supply_chest.scale_sheet.png")), sheets
    # lint of a GDD with mistakes
    bad = gdd_reader.read(_gdd(BAD_PROPS))
    lint = [f for f in gdd_lint.lint(bad) if f["where"].startswith("Prop")]
    # measured size round trip, on a copy
    meas = os.path.join(WORK, "measured")
    shutil.copytree(out, meas)
    rack = os.path.join(meas, "props", "server_rack.spec.json")
    d = P.load(rack)
    d.update(size_m=[0.6, 1.1, 2.1], authority="measured")
    P.save(d, rack)
    os.chdir(WORK)
    try:
        _code, measured = _run(["station.md", "--out", "measured"])
    finally:
        os.chdir(cwd)
    # preview: the demo level and an over-filled office
    main_bo = json.load(open(os.path.join(out, "research_station.blockout.json"), encoding="utf-8"))
    g = gdd_reader.read(_gdd(DEMO_PROPS.replace("[[Security Office]] x2", "[[Security Office]] x40")))
    full_bo = blockout.build(layout2d.plan_level(g, g.levels[0]), [P.spec_from_prop(p) for p in g.props])
    viewer = open(os.path.join(ROOT, "web", "blockout_viewer.html"), encoding="utf-8").read()
    levels = [{"name": "Research Station (props demo)", "data": main_bo}, {"name": "Security Office x40 cabinets", "data": full_bo}]
    viewer = viewer.replace("/*@@BLOCKOUT@@*/null", json.dumps(levels, separators=(",", ":")).replace("</", "<\\/"))
    vpath = os.path.join(WORK, "preview.html")
    with open(vpath, "w", encoding="utf-8", newline="\n") as f:
        f.write(viewer)
    files = sorted(os.listdir(os.path.join(out, "props")))
    return dict(gdd=_gdd(DEMO_PROPS), cli=cli, sheets=sheets, lint=lint, measured=measured, files=files,
                spec=open(os.path.join(out, "props", "supply_chest.spec.json"), encoding="utf-8").read(),
                spec_meas=open(rack, encoding="utf-8").read(), out=out, viewer=vpath,
                full_warn=[w for w in full_bo["warnings"] if "Filing" in w])


CSS = """
:root{--bg:#0d111c;--panel:#161c2a;--line:#273049;--ink:#eef2f8;--muted:#8b96ac;--accent:#ffb547;--ok:#6fb38a;--warn:#f2c14e;--err:#ff7a64;--mono:'Cascadia Mono',Consolas,monospace}
body{background:var(--bg);color:var(--ink);font:16px/1.45 'Segoe UI',Inter,sans-serif;height:100vh;overflow:hidden}
#top{position:fixed;left:0;right:0;top:0;height:64px;display:flex;align-items:center;gap:18px;padding:0 32px;border-bottom:1px solid var(--line);background:#0f1422}
#top b{font:700 22px 'Segoe UI',sans-serif} #top .step{color:var(--accent);font-weight:600} #top .crumbs{margin-left:auto;color:var(--muted);font-size:14px}
.slide{position:fixed;left:32px;right:32px;top:84px;bottom:128px;display:none;gap:20px}
.slide.on{display:flex;align-items:flex-start}
.slide .card{max-height:100%;box-sizing:border-box}
pre span[data-line],pre span[data-k]{display:block;min-height:1.55em}
#s_gdd .card,#s_spec .card,#s_view .card{height:100%}
.img{height:100%;box-sizing:border-box}
.card{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:18px 22px;overflow:hidden;position:relative}
.card h3{margin:0 0 10px;font:600 13px 'Segoe UI';letter-spacing:.08em;color:var(--muted);text-transform:uppercase}
pre{margin:0;font:15.5px/1.55 var(--mono);white-space:pre-wrap;color:#d6deeb}
.hl{background:rgba(255,181,71,.13);box-shadow:inset 3px 0 0 var(--accent);display:block;margin:0 -10px;padding:0 10px}
.dim{color:#5d6780}
.k{color:#9ec6ff}.s{color:#b9e3a8}.n{color:#ffcf8a}
.lint div{padding:9px 12px;border-radius:8px;margin-bottom:8px;background:#11172a;font-size:16.5px}
.sev{font:700 12px var(--mono);padding:2px 7px;border-radius:5px;margin-right:10px}
.error{background:#3a1d1d;color:var(--err)}.warn{background:#3a3218;color:var(--warn)}.info{background:#16303a;color:#7fd3e6}
.img{flex:1;display:flex;align-items:center;justify-content:center;padding:10px}
.img img{max-width:100%;max-height:100%;border-radius:10px;box-shadow:0 10px 40px rgba(0,0,0,.45)}
iframe{border:0;width:100%;height:100%;border-radius:12px}
.skill{display:flex;gap:14px;align-items:flex-start;padding:14px 0;border-bottom:1px solid var(--line)}
.skill b{color:var(--accent);font:600 17px var(--mono);min-width:420px}
.files span{display:inline-block;margin:4px 8px 4px 0;padding:5px 10px;border-radius:7px;background:#11172a;font:14px var(--mono)}
.files span.new{color:var(--accent)}
"""


def _gdd_html(md):
    lines, out, on = md.splitlines(), [], False
    for l in lines:
        if l.startswith("## Props"):
            on = True
        elif l.startswith("## ") and on:
            on = False
        cls = "hl" if on and l.startswith("- ") else ("" if on else "dim")
        out.append('<span class="%s" data-line>%s</span>' % (cls, html.escape(l) or "&nbsp;"))
    return "".join(out)


def _json_html(text, keys=()):
    out = []
    for l in text.splitlines():
        e = html.escape(l)
        e = re.sub(r"^(\s*)(&quot;[^&]+&quot;)(:)", r'\1<span class="k">\2</span>\3', e)
        e = re.sub(r"(: )(&quot;.*&quot;)", r'\1<span class="s">\2</span>', e)
        e = re.sub(r"(: |\[|, )(-?\d+(?:\.\d+)?)", r'\1<span class="n">\2</span>', e)
        key = re.match(r'\s*"([^"]+)"', l)
        cls = "hl" if key and key.group(1) in keys else ""
        out.append('<span class="%s" data-k="%s">%s</span>' % (cls, key.group(1) if key else "", e))
    return "".join(out)


def page(d):
    rel = lambda n: _img(os.path.join(d["out"], "props", n))
    lint_html = "".join('<div><span class="sev %s">%s</span><b>%s</b> · %s</div>' % (
        f["severity"], f["severity"].upper(), html.escape(f["where"][5:]), html.escape(f["message"])) for f in d["lint"])
    cli = html.escape(d["cli"].replace(WORK + os.sep, "").replace(WORK, "."))
    files = "".join('<span class="%s">%s</span>' % ("new" if n.endswith(".spec.json") else "", html.escape(n))
                    for n in d["files"] if n.endswith(".spec.json"))
    meas = html.escape(d["measured"].replace("measured" + os.sep + "props", "GameWright" + os.sep + "props"))
    skills = [("generate-image-to-3d-prop-pack", "reads size_m, role, pivot, tolerance from the spec; scale reviews with scale-sheet"),
              ("generate-environment-to-3d-level-pack", "same hand-off for environment modules and hero props"),
              ("game-asset-production-contract", "spec file = dimensions of record; measured bounds go back with authority measured"),
              ("gamewright-props (project skill)", "the whole procedure: GDD syntax, spec fields, placement rules, scale sheets"),
              ("gamewright-blockout (project skill)", "props are part of the blockout table: proxies, clearances, warnings")]
    skills_html = "".join('<div class="skill"><b>%s</b><span>%s</span></div>' % (html.escape(a), html.escape(b)) for a, b in skills)
    return """<style>%s</style>
<div id="top"><b>GameWright</b><span>Props with real sizes</span><span class="step" id="step"></span><span class="crumbs">GDD → lint → spec files → scale sheets → blockout</span></div>
<section class="slide" id="s_gdd"><div class="card" style="flex:1"><h3>station.md · design document</h3><pre id="gddpre">%s</pre></div></section>
<section class="slide" id="s_lint"><div class="card" style="flex:1"><h3>A Props section with mistakes</h3><pre>%s</pre></div>
  <div class="card lint" style="flex:1.25"><h3>GDD lint</h3>%s</div></section>
<section class="slide" id="s_cli"><div class="card" style="flex:1.3"><h3>Terminal</h3><pre><span class="n">&gt; python -m gamewright station.md --out GameWright</span>
%s</pre></div><div class="card files" style="flex:1"><h3>GameWright/props/</h3>%s</div></section>
<section class="slide" id="s_spec"><div class="card" style="flex:1"><h3>GameWright/props/supply_chest.spec.json</h3><pre>%s</pre></div></section>
<section class="slide" id="s_sheet"><div class="card img"><img id="sheet" src="%s"></div></section>
<section class="slide" id="s_concept"><div class="card img"><img src="%s"></div><div class="card img"><img src="%s"></div></section>
<section class="slide" id="s_lineup"><div class="card img"><img src="%s"></div></section>
<section class="slide" id="s_view"><div class="card" style="flex:1;padding:8px"><iframe id="pv" src="%s"></iframe></div></section>
<section class="slide" id="s_meas"><div class="card" style="flex:1"><h3>server_rack.spec.json (after measuring the model)</h3><pre>%s</pre></div>
  <div class="card" style="flex:1.3"><h3>Terminal</h3><pre><span class="n">&gt; python -m gamewright station.md --out GameWright</span>
%s</pre></div></section>
<section class="slide" id="s_skills"><div class="card" style="flex:1"><h3>Skills that use the spec files</h3>%s</div></section>
<script>
window.guide = { show(id, step) { document.querySelectorAll('.slide').forEach(s => s.classList.toggle('on', s.id === id));
  document.getElementById('step').textContent = step || ''; },
  pv() { const f = document.getElementById('pv'); return f && f.contentWindow && f.contentWindow.gw; } };
guide.show('s_gdd', 'Step 1 · the GDD');
</script>""" % (CSS, _gdd_html(d["gdd"]), html.escape(BAD_PROPS), lint_html, cli, files,
                _json_html(d["spec"], ("size_m", "tolerance_m", "authority", "pivot", "role", "rooms")),
                rel("supply_chest.scale_sheet.png"), rel("supply_chest.concept_sized.png"), rel("access_terminal.concept_sized.png"),
                rel("props_lineup.png"), "file:///" + d["viewer"].replace("\\", "/").replace(" ", "%20"),
                _json_html(d["spec_meas"], ("size_m", "authority")), meas, skills_html)


def scenes(dr):
    p = dr.p
    show = lambda sid, step: dr.js("([a, b]) => guide.show(a, b)", [sid, step])
    pv = lambda js: p.evaluate("() => { const gw = guide.pv(); " + js + " }")

    def p01_intro():
        nap(1.4)
        dr.js("() => tw.title(false)")
        nap(1.0)
        dr.center("#gddpre .hl", 1.2)

    def p02_gdd():
        dr.spot("#s_gdd .card", 6)
        nap(1.2)
        dr.center("#gddpre .hl", 0.8)
        for i in range(6):
            dr.to("#gddpre span.hl >> nth=%d" % i, 0.12, 0.5, 0.6)
            nap(0.9)
        dr.spot(None)

    def p03_lint():
        show("s_lint", "Step 2 · GDD lint")
        dr.expect("lint shows prop problems", "() => document.querySelectorAll('#s_lint .lint div').length >= 4")
        nap(1.5)
        dr.spot("#s_lint .lint", 6)
        dr.to("#s_lint .lint div >> nth=0", 0.2, 0.5, 0.8)
        nap(2.5)
        dr.to("#s_lint .lint div >> nth=1", 0.2, 0.5, 0.8)
        nap(2.0)
        dr.to("#s_lint .lint div >> nth=2", 0.2, 0.5, 0.8)
        nap(2.0)
        dr.spot(None)

    def p04_cli():
        show("s_cli", "Step 3 · run the CLI")
        nap(2.0)
        dr.spot("#s_cli .files", 6)
        dr.to("#s_cli .files span >> nth=0", 0.5, 0.5, 0.8)
        dr.expect("six spec files", "() => document.querySelectorAll('#s_cli .files span').length === 6")
        nap(2.0)
        dr.spot(None)

    def p05_spec():
        show("s_spec", "Step 4 · the spec file")
        nap(1.0)
        for k in ("size_m", "tolerance_m", "pivot", "role", "authority"):
            dr.to('#s_spec span[data-k="%s"]' % k, 0.25, 0.5, 0.6)
            nap(1.2)

    def p06_sheet():
        show("s_sheet", "Step 5 · scale sheets")
        nap(2.5)
        b = dr.box("#sheet")
        for fx, fy, t in ((0.10, 0.62, 2.4), (0.19, 0.62, 1.8), (0.40, 0.62, 2.2), (0.55, 0.55, 1.6), (0.80, 0.30, 3.0)):
            dr.glide(b["x"] + b["width"] * fx, b["y"] + b["height"] * fy, 0.8)
            nap(t)

    def p07_concept():
        show("s_concept", "Step 5 · concept with its size")
        nap(2.0)
        dr.to("#s_concept .card >> nth=0", 0.5, 0.88, 1.0)
        nap(3.0)
        dr.to("#s_concept .card >> nth=1", 0.5, 0.88, 1.0)

    def p08_lineup():
        show("s_lineup", "Step 5 · lineup")
        nap(1.0)
        dr.to("#s_lineup img", 0.4, 0.75, 1.2)

    def p09_blockout():
        show("s_view", "Step 6 · blockout")
        p.wait_for_function("() => { try { return !!guide.pv() } catch (e) { return false } }", timeout=60000)
        pv("gw.focusRoom('server_hall', 0, 24, 0.75);")
        nap(1.0)
        dr.expect("all demo props placed", "() => { const d = guide.pv().data(); return d.props.every(q => q.placed === q.wanted); }")
        pv("gw.orbit(0.16);")
        nap(5.0)
        pv("gw.orbit(0); gw.focusRoom('lobby', 1.6, 18, 0.7);")
        nap(3.0)

    def p10_fit():
        pv("gw.load('Security Office x40 cabinets');")
        nap(0.6)
        pv("gw.focusRoom('security_office', 1.4, 11, 0.95);")
        dr.expect("overfill reported", "() => guide.pv().data().warnings.some(w => /placed \\d+ of 40 Filing cabinet/.test(w))")
        nap(3.0)
        pv("gw.orbit(0.2);")
        nap(3.0)
        pv("gw.orbit(0);")

    def p11_measured():
        show("s_meas", "Step 7 · measured sizes")
        nap(1.0)
        dr.spot('#s_meas span[data-k="size_m"]', 6)
        nap(2.4)
        dr.spot('#s_meas span[data-k="authority"]', 6)
        nap(2.4)
        dr.spot("#s_meas .card:nth-child(2)", 6)
        nap(3.0)
        dr.spot(None)

    def p12_skills():
        show("s_skills", "Hand-off · asset skills")
        nap(1.0)
        for i in range(5):
            dr.to("#s_skills .skill >> nth=%d" % i, 0.15, 0.5, 0.6)
            nap(1.4)

    def p13_outro():
        show("s_lineup", "")
        nap(4.0)

    return [p01_intro, p02_gdd, p03_lint, p04_cli, p05_spec, p06_sheet, p07_concept, p08_lineup, p09_blockout, p10_fit, p11_measured, p12_skills, p13_outro]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--concepts", default=os.path.join(ROOT, "out", "demo", "concept"))
    a = ap.parse_args()
    data = prepare(a.concepts)
    print("full office:", data["full_warn"])
    frag = os.path.join(WORK, "guide.html")
    with open(frag, "w", encoding="utf-8", newline="\n") as f:
        f.write(page(data))
    record.produce(frag, SCRIPT, AUDIO, "GameWright_Props_Tutorial.mp4", scenes,
                   "() => window.guide && document.fonts && document.fonts.status === 'loaded'",
                   title="Props tutorial · real sizes from the design document to the blockout and scale sheets",
                   launch_args=ARGS, timeline_name="timeline_props.json", every_nth=2)

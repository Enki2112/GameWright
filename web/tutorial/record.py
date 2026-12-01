"""Record the narrated GameWright planner tutorial.

Drives web/gamewright_planner.html in Chrome (Playwright), times every scene to its narration clip in
dist/tutorial/audio/<scene id>.mp3, then muxes video + narration with ffmpeg into dist/tutorial/.

    python web/tutorial/record.py

Needs: Python playwright (uses the installed Chrome, no browser download), ffmpeg/ffprobe on PATH.
"""
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "dist", "tutorial")
AUDIO = os.path.join(OUT, "audio")
SCRIPT = json.load(open(os.path.join(ROOT, "web", "tutorial", "script.json"), encoding="utf-8"))
W, H = 1600, 900
PAGE = None


def nap(secs):
    """Wait while letting Playwright deliver events (screencast frames need acks)."""
    if secs > 0:
        PAGE.wait_for_timeout(secs * 1000)

OVERLAY = r"""
(() => {
  const css = `
  #tw-cursor{position:fixed;left:0;top:0;width:22px;height:22px;z-index:99999;pointer-events:none;transform:translate(-3px,-2px);
    filter:drop-shadow(0 2px 3px rgba(0,0,0,.6));transition:none}
  .tw-ripple{position:fixed;width:44px;height:44px;margin:-22px 0 0 -22px;border-radius:50%;border:3px solid #FFB547;z-index:99998;
    pointer-events:none;animation:tw-r .6s ease-out forwards}
  @keyframes tw-r{from{transform:scale(.3);opacity:1}to{transform:scale(1.4);opacity:0}}
  #tw-spot{position:fixed;z-index:99990;pointer-events:none;border-radius:12px;border:2px solid rgba(255,181,71,.95);
    box-shadow:0 0 0 9999px rgba(6,9,18,.48),0 0 24px rgba(255,181,71,.35);opacity:0;
    transition:left .55s cubic-bezier(.2,.8,.2,1),top .55s cubic-bezier(.2,.8,.2,1),width .55s cubic-bezier(.2,.8,.2,1),height .55s cubic-bezier(.2,.8,.2,1),opacity .35s}
  #tw-cap.top{bottom:auto;top:70px}
  #tw-cap{position:fixed;left:50%;bottom:26px;transform:translateX(-50%);max-width:1180px;width:max-content;z-index:99995;pointer-events:none;
    background:rgba(10,14,26,.9);border:1px solid rgba(255,255,255,.08);color:#F1F4FA;padding:12px 20px;border-radius:10px;
    font:500 21px/1.45 Inter,Segoe UI,sans-serif;text-align:center;opacity:0;transition:opacity .25s}
  #tw-title{position:fixed;inset:0;z-index:99996;display:grid;place-items:center;background:#0E1322;pointer-events:none;transition:opacity .6s}
  #tw-title div{text-align:center;color:#E6EBF5;font:700 64px/1.1 'Space Grotesk',sans-serif}
  #tw-title small{display:block;margin-top:14px;font:500 22px/1.4 Inter,sans-serif;color:#95A1BF}
  #tw-title i{display:block;width:120px;height:4px;background:#FFB547;margin:22px auto 0;border-radius:2px}`;
  const st = document.createElement('style'); st.textContent = css; document.head.appendChild(st);
  const c = document.createElement('div'); c.id = 'tw-cursor';
  c.innerHTML = '<svg viewBox="0 0 22 22" width="22" height="22"><path d="M2 1 L2 18 L6.5 13.8 L9.6 20.5 L12.6 19.2 L9.6 12.6 L15.8 12.6 Z" fill="#fff" stroke="#111" stroke-width="1.3" stroke-linejoin="round"/></svg>';
  document.body.appendChild(c);
  const sp = document.createElement('div'); sp.id = 'tw-spot'; document.body.appendChild(sp);
  const cap = document.createElement('div'); cap.id = 'tw-cap'; document.body.appendChild(cap);
  const move = e => { c.style.left = e.clientX + 'px'; c.style.top = e.clientY + 'px'; };
  window.addEventListener('pointermove', move, true); window.addEventListener('mousemove', move, true);
  window.addEventListener('pointerdown', e => { const r = document.createElement('div'); r.className = 'tw-ripple';
    r.style.left = e.clientX + 'px'; r.style.top = e.clientY + 'px'; document.body.appendChild(r); setTimeout(() => r.remove(), 700); }, true);
  let cur = [null, 8], st2 = 0;
  window.addEventListener('scroll', () => { sp.style.transition = 'none'; tw.spot(cur[0], cur[1]);
    clearTimeout(st2); st2 = setTimeout(() => sp.style.transition = '', 120); }, true);
  window.tw = {
    cap(t) { cap.textContent = t || ''; cap.style.opacity = t ? 1 : 0; },
    capTop(on) { cap.classList.toggle('top', !!on); },
    spot(sel, pad = 8) {
      cur = [sel, pad];
      const el = sel && document.querySelector(sel);
      if (!el) { sp.style.opacity = 0; return; }
      const b = el.getBoundingClientRect();
      Object.assign(sp.style, { left: (b.left - pad) + 'px', top: (b.top - pad) + 'px', width: (b.width + 2 * pad) + 'px', height: (b.height + 2 * pad) + 'px', opacity: 1 });
    },
    title(on, sub) {
      let t = document.getElementById('tw-title');
      if (on && !t) { t = document.createElement('div'); t.id = 'tw-title';
        t.innerHTML = '<div>GameWright<small>' + (sub || 'Plan editor tutorial · from design document to approved level plan') + '</small><i></i></div>'; document.body.appendChild(t); }
      if (!on && t) { t.style.opacity = 0; setTimeout(() => t.remove(), 700); }
    },
  };
})();
"""


def duration(path):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path])
    return float(out.strip())


class Director:
    def __init__(self, page):
        self.p = page
        self.x, self.y = W / 2, H / 2
        self.failures = []

    def js(self, code, arg=None):
        return self.p.evaluate(code, arg)

    def cap(self, text):
        self.js("t => tw.cap(t)", text)

    def spot(self, sel, pad=8):
        self.js("([s, p]) => tw.spot(s, p)", [sel, pad])

    def box(self, sel):
        return self.p.locator(sel).first.bounding_box()

    def glide(self, x, y, secs=0.7):
        steps = max(8, int(secs * 40))
        self.p.mouse.move(x, y, steps=steps)
        self.x, self.y = x, y

    def to(self, sel, fx=0.5, fy=0.5, secs=0.7):
        b = self.box(sel)
        self.glide(b["x"] + b["width"] * fx, b["y"] + b["height"] * fy, secs)
        return b

    def click(self, sel, fx=0.5, fy=0.5, secs=0.7):
        self.to(sel, fx, fy, secs)
        nap(0.15)
        self.p.mouse.click(self.x, self.y)

    def drag(self, x0, y0, x1, y1, secs=1.4):
        self.glide(x0, y0, 0.6)
        nap(0.2)
        self.p.mouse.down()
        self.glide(x1, y1, secs)
        nap(0.2)
        self.p.mouse.up()

    def scroll_to(self, y, secs=0.8):
        self.js("y => window.scrollTo({top: y, behavior: 'smooth'})", y)
        nap(secs)

    def center(self, sel, secs=1.0):
        self.js("s => document.querySelector(s).scrollIntoView({block: 'center', behavior: 'smooth'})", sel)
        nap(secs)

    def expect(self, what, js):
        ok = self.p.evaluate(js)
        print(("  ok   " if ok else "  FAIL ") + what)
        if not ok:
            self.failures.append(what)

    def room(self, rid):
        return self.box('#map [data-room="%s"] rect' % rid)


def scenes(d):
    p = d.p

    def s01_intro():
        nap(1.2)
        d.js("() => tw.title(false)")
        nap(0.9)
        d.spot(".top", 0)
        d.to("#rail li:nth-child(1)", secs=1.0)
        d.to("#rail li:nth-child(5)", secs=1.6)
        nap(0.6)
        d.spot(".plan .card", 6)
        d.to("#map", 0.45, 0.45, 1.0)

    def s02_gdd():
        d.spot("#gddCard", 6)
        d.to("#md", 0.5, 0.3, 0.8)
        nap(1.5)
        d.js("""() => { const t = document.getElementById('md'); const i = t.value.indexOf('## Levels');
                const lh = parseFloat(getComputedStyle(t).lineHeight); const lines = t.value.slice(0, i).split('\\n').length - 1;
                t.scrollTo({top: lines * lh - 8, behavior: 'smooth'}); }""")
        nap(1.2)
        d.to("#md", 0.55, 0.55, 1.2)
        nap(1.0)
        d.to("#md", 0.6, 0.75, 1.2)

    def s03_lint_bad():
        d.js("""() => { const t = document.getElementById('md'); const k = 'connects to Stairwell'; const i = t.value.indexOf(k) + k.length;
                t.focus(); t.setSelectionRange(i, i); }""")
        d.to("#md", 0.75, 0.62, 0.8)
        p.mouse.click(d.x, d.y)
        d.js("""() => { const t = document.getElementById('md'); const k = 'connects to Stairwell'; const i = t.value.indexOf(k) + k.length;
                t.setSelectionRange(i, i); }""")
        p.keyboard.type("\n- Observation Deck", delay=70)
        nap(0.8)
        d.spot(".gdd .card:nth-child(2)", 6)
        d.to(".gdd .card:nth-child(2) .issues", 0.5, 0.5, 1.0)
        d.expect("lint flags the Observation Deck", "() => document.getElementById('lint').textContent.includes('No size')")

    def s04_lint_fix():
        d.spot("#gddCard", 6)
        d.to("#md", 0.7, 0.66, 0.5)
        p.keyboard.type(" (8 x 6 m) connects to Server Hall", delay=45)
        nap(0.6)
        d.spot(".plan .card", 6)
        b = d.room("observation_deck")
        if b:
            d.glide(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2, 0.8)

    def s05_plan():
        d.spot("#map", 4)
        d.to('#map [data-room="airlock"] rect', secs=1.0)
        nap(1.6)
        d.to('#map [data-room="roof_access"] rect', secs=1.4)
        nap(1.4)
        for rid in ("lobby", "security_office", "lobby", "server_hall", "generator_room"):
            d.to('#map [data-room="%s"] rect' % rid, 0.5, 0.5, 0.7)
        nap(0.6)
        d.to('#map [data-room="stairwell"] rect', secs=0.9)
        nap(0.6)
        d.to('#map [data-room="roof_access"] rect', secs=1.0)

    def s06_drag():
        d.spot(".plan .card", 6)
        g, s = d.room("generator_room"), d.room("server_hall")
        gx, gy = g["x"] + g["width"] / 2, g["y"] + g["height"] / 2
        d.drag(gx, gy, s["x"] + s["width"] * 0.8, gy, 1.4)
        nap(0.4)
        d.expect("overlap error shown", "() => document.getElementById('checks').textContent.includes('overlaps')")
        d.spot("#checks", 4)
        d.to("#checks li:first-child", 0.4, 0.5, 0.9)
        nap(1.8)
        d.spot(".plan .card", 6)
        g = d.room("generator_room")
        d.drag(g["x"] + g["width"] / 2, g["y"] + g["height"] / 2, gx, gy + 40, 1.2)
        nap(0.6)
        g = d.room("generator_room")
        d.glide(g["x"] + g["width"] - 14, g["y"] + 14, 0.9)

    def s07_inspect():
        d.click('#map [data-room="lobby"] rect', 0.35, 0.4, 0.9)
        nap(0.5)
        d.spot("#inspector", 6)
        d.to("#inspBody dl", 0.4, 0.5, 0.9)
        nap(1.2)
        d.to("#inX", 0.5, 0.5, 0.8)

    def s08_metrics():
        d.spot(None)
        d.js("() => tw.capTop(true)")
        d.center(".plan .card:nth-child(2)", 1.0)
        d.spot(".plan .card:nth-child(2)", 6)
        d.to("#elev", 0.12, 0.7, 1.0)
        nap(1.4)
        d.center("details.card", 0.9)
        d.click("details.card summary", 0.3, 0.5, 0.7)
        nap(0.3)
        d.center("details.card", 0.8)
        d.spot("details.card", 6)
        d.click("#m_min_height", 0.5, 0.5, 0.7)
        p.keyboard.press("Control+A")
        p.keyboard.type("3.5", delay=90)
        p.keyboard.press("Tab")
        nap(0.4)
        d.expect("min ceiling 3.5 m raises ceiling errors", "() => [...document.querySelectorAll('#checks li')].some(l => /ceiling .* below the 3.5 m/.test(l.textContent))")
        d.center("#checks", 0.9)
        d.spot("#checks", 4)
        d.to("#checks li:first-child", 0.4, 0.5, 0.7)
        nap(1.2)
        d.center("#btnMetricsReset", 0.8)
        d.spot("details.card", 6)
        d.click("#btnMetricsReset", secs=0.7)
        nap(0.4)
        d.expect("metrics reset clears the errors", "() => !document.querySelector('#checks li[data-sev=error]')")
        d.spot(None)
        d.js("() => tw.capTop(false)")
        d.scroll_to(0, 0.8)

    def s09_approve():
        d.spot(".side .card:first-child", 6)
        d.click("#btnApprove", secs=0.9)
        nap(1.6)
        d.spot(".plan .card", 6)
        d.click('#map [data-room="security_office"] rect', 0.5, 0.5, 0.9)
        nap(0.3)
        d.expect("approved before the edit", "() => document.getElementById('stateBadge').textContent === 'Approved'")
        p.keyboard.press("ArrowUp")
        nap(0.6)
        d.expect("edit sends it back to draft", "() => document.getElementById('stateBadge').textContent === 'Draft'")
        d.spot(".side .card:first-child", 6)
        d.to("#stateBadge", secs=0.8)
        nap(0.8)
        d.click("#btnApprove", secs=0.7)
        nap(0.3)
        d.expect("re-approved", "() => document.getElementById('stateBadge').textContent === 'Approved'")

    def s10_export():
        d.click("#btnCopyPlan", secs=0.8)
        nap(0.6)
        d.spot("#fileHint", 6)
        d.to("#fileHint code", secs=0.9)
        nap(3.0)
        d.spot(".top", 0)
        d.to("#rail li.engine", 0.5, 0.5, 1.2)

    def s11_outro():
        d.spot(None)
        for i in (1, 2, 4, 5):
            d.to("#rail li:nth-child(%d)" % i, 0.5, 0.5, 0.7)
            nap(0.4)
        d.to("#rail li.engine", 0.5, 0.5, 0.8)

    return [s01_intro, s02_gdd, s03_lint_bad, s04_lint_fix, s05_plan, s06_drag, s07_inspect, s08_metrics, s09_approve, s10_export, s11_outro]


def produce(page_source, script, audio_dir, final_name, make_scenes, ready_js, title="", launch_args=(), timeline_name="timeline.json", every_nth=1):
    """Record make_scenes(director) on page_source, one scene per narration clip, and mux the narration in.
    Frames come from Chrome's screencast (each frame held until the next), so the video matches what the page did."""
    os.makedirs(OUT, exist_ok=True)
    clips = []
    for s_ in script:
        f = os.path.join(audio_dir, s_["id"] + ".mp3")
        if not os.path.isfile(f):
            sys.exit("missing narration clip: " + f)
        clips.append((s_, f, duration(f)))
    tmp = tempfile.mkdtemp(prefix="work_", dir=OUT)  # beside the output (C: may be short on space)
    page_html = os.path.join(tmp, "page.html")
    with open(page_source, encoding="utf-8") as f:
        body = f.read()
    with open(page_html, "w", encoding="utf-8") as f:
        f.write('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                '<style>[hidden]{display:none!important}body{margin:0}</style></head><body>' + body + "</body></html>")
    timeline = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True, args=list(launch_args))
        global PAGE
        ctx = browser.new_context(viewport={"width": W, "height": H})
        page = PAGE = ctx.new_page()
        frames_dir = os.path.join(tmp, "frames")
        os.makedirs(frames_dir)
        frames = []
        live = [True]
        cdp = ctx.new_cdp_session(page)

        def on_frame(ev):
            if not live[0]:
                return
            path = os.path.join(frames_dir, "%06d.jpg" % len(frames))
            with open(path, "wb") as fh:
                fh.write(base64.b64decode(ev["data"]))
            frames.append((ev["metadata"]["timestamp"], path))
            cdp.send("Page.screencastFrameAck", {"sessionId": ev["sessionId"]})
        cdp.on("Page.screencastFrame", on_frame)
        # top page only: an embedded page (iframe) must not get its own cursor, captions or title card
        page.add_init_script("if (window.top === window) document.addEventListener('DOMContentLoaded', () => {" + OVERLAY +
                             "; tw.title(true, %s); })" % json.dumps(title))
        page.goto("file:///" + page_html.replace("\\", "/"))
        cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 92, "maxWidth": W, "maxHeight": H, "everyNthFrame": every_nth})
        nap(0.3)
        t0 = time.monotonic() - (time.time() - frames[0][0]) if frames else time.monotonic()
        page.wait_for_function(ready_js, timeout=60000)
        d = Director(page)
        d.glide(W * 0.55, H * 0.5, 0.1)
        nap(0.6)
        for fn, (s_, f, dur) in zip(make_scenes(d), clips):
            start = time.monotonic() - t0
            timeline.append({"id": s_["id"], "start": round(start, 3), "dur": round(dur, 3)})
            d.cap(s_["text"])
            fn()
            left = start + dur + 0.6 - (time.monotonic() - t0)
            if left > 0:
                nap(left)
            print("%-14s start %6.2f  narration %5.2f  scene %5.2f" % (s_["id"], start, dur, time.monotonic() - t0 - start), flush=True)
        d.cap("")
        d.spot(None)
        nap(1.5)
        end_ts = time.time()
        live[0] = False
        print("recorded %d frames, closing browser" % len(frames), flush=True)
        browser.close()
    # frames -> constant 30 fps video; each frame holds until the next one arrives
    concat = os.path.join(tmp, "frames.ffconcat")
    with open(concat, "w", encoding="utf-8") as fh:
        fh.write("ffconcat version 1.0\n")
        for i, (ts, path) in enumerate(frames):
            nxt = frames[i + 1][0] if i + 1 < len(frames) else end_ts
            fh.write("file '%s'\nduration %.4f\n" % (path.replace("\\", "/"), max(0.001, nxt - ts)))
        fh.write("file '%s'\n" % frames[-1][1].replace("\\", "/"))
    raw = os.path.join(tmp, "video.mp4")
    subprocess.check_call(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", concat,
                           "-vf", "fps=30,scale=1920:1080:flags=lanczos", "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p", raw])
    print("encoded video from %d frames" % len(frames), flush=True)
    if d.failures:
        shutil.rmtree(tmp, ignore_errors=True)
        sys.exit("scene checks failed: " + "; ".join(d.failures))
    json.dump(timeline, open(os.path.join(OUT, timeline_name), "w"), indent=1)
    # mux: each clip delayed to its scene start
    args = ["ffmpeg", "-y", "-loglevel", "error", "-i", raw]
    for _, f, _ in clips:
        args += ["-i", f]
    parts, labels = [], []
    for i, t in enumerate(timeline):
        ms = int(t["start"] * 1000)
        parts.append("[%d:a]adelay=%d|%d,aresample=48000[a%d]" % (i + 1, ms, ms, i))
        labels.append("[a%d]" % i)
    fc = ";".join(parts) + ";" + "".join(labels) + "amix=inputs=%d:normalize=0:dropout_transition=0,loudnorm=I=-16:TP=-1.5[a]" % len(labels)
    final = os.path.join(OUT, final_name)
    args += ["-filter_complex", fc, "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
             "-movflags", "+faststart", final]
    try:
        subprocess.check_call(args)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(final)
    return final


def main():
    produce(os.path.join(ROOT, "web", "gamewright_planner.html"), SCRIPT, AUDIO, "GameWright_Planner_Tutorial.mp4", scenes,
            "() => document.fonts && document.fonts.status === 'loaded' && document.querySelector('#map .room')")


if __name__ == "__main__":
    main()

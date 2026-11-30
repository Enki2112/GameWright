"""Unreal 'Preview blockouts in 3D' menu entry, without the editor: a stand-in `unreal` module, the real CLI output,
and the page it writes opened in Chrome (that part is skipped without Playwright/Chrome)."""
import importlib.util
import json
import os
import shutil
import sys
import types

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from gamewright.__main__ import main  # noqa: E402

SCRIPT = os.path.join(ROOT, "unreal", "GameWright", "Content", "Python", "gamewright_preview.py")


def _module(log):
    sys.modules["unreal"] = types.SimpleNamespace(
        Paths=types.SimpleNamespace(project_dir=lambda: "", convert_relative_path_to_full=lambda p: log["project"]),
        SystemLibrary=types.SimpleNamespace(launch_url=lambda u: log["urls"].append(u)),
        EditorDialog=types.SimpleNamespace(show_message=lambda t, m, k: log["dialogs"].append(m)),
        AppMsgType=types.SimpleNamespace(OK="OK"),
        log=lambda m: None, log_warning=lambda m: log["warnings"].append(m))
    try:
        spec = importlib.util.spec_from_file_location("gamewright_preview_ue", SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        del sys.modules["unreal"]
    return mod


def _project(tmp_path):
    """<Proj>/GameWright with the sample level approved, a draft copy, a broken blockout and a plan without one."""
    gdd = tmp_path / "gdd.md"
    gdd.write_text(open(os.path.join(ROOT, "docs", "GDD_TEMPLATE.md"), encoding="utf-8").read(), encoding="utf-8")
    out = tmp_path / "My Proj" / "GameWright"
    assert main([str(gdd), "--out", str(out)]) == 0
    plan = out / "research_station.plan.json"
    d = json.loads(plan.read_text(encoding="utf-8"))
    d["approved"] = True
    plan.write_text(json.dumps(d), encoding="utf-8")
    d["approved"] = False
    (out / "annex.plan.json").write_text(json.dumps(d), encoding="utf-8")
    shutil.copy(out / "research_station.blockout.json", out / "annex.blockout.json")
    (out / "broken.plan.json").write_text(json.dumps(d), encoding="utf-8")
    (out / "broken.blockout.json").write_text("{not json", encoding="utf-8")
    (out / "empty.plan.json").write_text(json.dumps(d), encoding="utf-8")
    return tmp_path / "My Proj"


def _log(project):
    return {"project": str(project), "urls": [], "dialogs": [], "warnings": []}


def test_fill_refuses_a_page_without_a_slot_and_escapes_script_ends():
    ue = _module(_log(""))
    assert ue.fill("<script>const OWN = null;</script>", [("a", {"parts": [1]})]) is None
    page = ue.fill("<script>const OWN = /*@@BLOCKOUT@@*/null;</script>", [("a</script>", {"parts": [1]})])
    assert page.count("</script>") == 1 and "a<\\/script>" in page


def test_preview_writes_every_level_and_opens_the_browser(tmp_path):
    project = _project(tmp_path)
    log = _log(project)
    ue = _module(log)
    out = ue.preview()
    assert out == os.path.join(str(project), "Saved", "GameWright", "blockout_preview.html")
    assert log["urls"] == ["file:///" + out.replace("\\", "/").replace(" ", "%20")] and not log["dialogs"]
    assert any("broken.blockout.json" in w for w in log["warnings"])
    _check_page(out, ["annex (draft plan)", "research_station"])


def test_preview_says_so_when_there_is_nothing_to_show(tmp_path):
    (tmp_path / "GameWright").mkdir()
    log = _log(tmp_path)
    ue = _module(log)
    assert ue.preview() is None and not log["urls"] and "No <level>.blockout.json" in log["dialogs"][0]


def _check_page(page, expected_first):
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as pw:
        try:
            b = pw.chromium.launch(channel="chrome", headless=True, args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        except Exception as e:
            pytest.skip("no Chrome for the preview check: %s" % e)
        pg = b.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto("file:///" + page.replace("\\", "/"))
        pg.wait_for_function("() => window.gw", timeout=30000)
        options = pg.evaluate("() => [...document.querySelector('#dataset').options].map(o => o.text)")
        selected = pg.evaluate("() => document.querySelector('#dataset').value")
        b.close()
    assert not errors, errors
    assert options[:len(expected_first)] == expected_first and selected == expected_first[0]
    assert len(options) == len(expected_first) + 3          # the three samples follow

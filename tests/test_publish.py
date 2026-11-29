"""Publish: preflight, Steam VDF, command plans (no secrets on command lines), test vs live, log/no-duplicates."""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from gamewright import publish  # noqa: E402

ENV = {"STEAM_BUILD_USER": "builder", "BUTLER_API_KEY": "BUTLER-KEY-xyz", "EPIC_CLIENT_SECRET": "SECRET-EPIC-123"}


def which(_):
    return "/usr/bin/tool"


@pytest.fixture
def project(tmp_path):
    win = tmp_path / "Builds" / "Windows"
    (win / "MyGame_Data").mkdir(parents=True)
    (win / "MyGame.exe").write_bytes(b"x" * 1000)
    (win / "MyGame_Data" / "level0").write_bytes(b"y" * 500)
    (win / "MyGame.pdb").write_bytes(b"debug")
    (win / "MyGame_BurstDebugInformation_DoNotShip").mkdir()
    web = tmp_path / "Builds" / "Web"
    web.mkdir(parents=True)
    (web / "index.html").write_text("<html></html>")
    cfg = json.loads(json.dumps(publish.TEMPLATE))
    cfg["version"] = "1.2.0"
    cfg["builds"] = {"windows": "Builds/Windows", "web": "Builds/Web"}
    cfg["steam"].update(enabled=True, app_id="480", depots={"windows": "481"}, test_branch="beta")
    cfg["itch"].update(enabled=True, test_target="me/mygame-test", live_target="me/mygame")
    cfg["epic"].update(enabled=True, organization_id="o-1", product_id="p", artifact_id="a", client_id="c",
                       app_launch="MyGame.exe", sandbox_id="sb")
    p = tmp_path / "publish.json"
    p.write_text(json.dumps(cfg))
    return publish.load(str(p))


def test_init_writes_template_and_refuses_overwrite(tmp_path):
    p = str(tmp_path / "publish.json")
    publish.init(p)
    assert json.load(open(p))["steam"]["test_branch"] == "beta"
    with pytest.raises(FileExistsError):
        publish.init(p)


def test_preflight_passes_and_excludes_debug(project):
    problems, warnings, info = publish.preflight(project, which=which, env=ENV)
    assert problems == [], problems
    assert info["windows"]["files"] == 2  # exe + level0; pdb and Burst folder left out
    assert any("debug/backup" in w for w in warnings)


def test_preflight_blocks(project):
    project["steam"]["live_branch"] = "default"
    project["itch"]["test_target"] = project["itch"]["live_target"]
    project["epic"]["client_secret"] = "oops"
    problems, _, _ = publish.preflight(project, live=True, which=which, env={})
    text = " ".join(problems)
    assert "default branch" in text
    assert "don't store secrets" in text
    assert "STEAM_BUILD_USER" in text and "EPIC_CLIENT_SECRET" in text
    problems, _, _ = publish.preflight(project, live=False, which=which, env=ENV)
    assert any("same as live_target" in p for p in problems)
    problems, _, _ = publish.preflight(project, which=lambda _: None, env=ENV)
    assert any("steamcmd not found" in p for p in problems) and any("butler not found" in p for p in problems)


def test_missing_build_and_launcher(project, tmp_path):
    os.remove(str(tmp_path / "Builds" / "Windows" / "MyGame.exe"))
    problems, _, _ = publish.preflight(project, which=which, env=ENV)
    assert any("no launcher" in p for p in problems)
    project["builds"]["linux"] = "Builds/Nope"
    problems, _, _ = publish.preflight(project, which=which, env=ENV)
    assert any("missing or empty" in p for p in problems)


def test_steam_vdf(project, tmp_path):
    path = publish.steam_app_build_vdf(project, str(tmp_path / "out"))
    text = open(path).read()
    assert '"AppID" "480"' in text and '"SetLive" "beta"' in text and '"Preview" "0"' in text
    assert '"481"' in text and '"FileExclusion" "*.pdb"' in text
    project["steam"]["live_branch"] = "default"
    text = open(publish.steam_app_build_vdf(project, str(tmp_path / "out"), live=True)).read()
    assert '"SetLive" ""' in text  # never the default branch
    text = open(publish.steam_app_build_vdf(project, str(tmp_path / "out"), preview=True)).read()
    assert '"Preview" "1"' in text


def test_plan_test_vs_live_and_no_secrets(project):
    test = publish.plan(project, env=ENV)
    stores = [s["store"] for s in test]
    assert stores == ["steam", "itch", "itch", "epic"]  # itch: windows + html5 channels; epic: upload only
    assert any("me/mygame-test:windows" in " ".join(s["argv"]) for s in test)
    live = publish.plan(project, live=True, env=ENV)
    assert any("me/mygame:html5" in " ".join(s["argv"]) for s in live)
    assert any("-mode=LabelBinary" in s["argv"] for s in live)
    for s in test + live:
        joined = " ".join(s["argv"])
        assert "-ClientSecret=" not in joined and ENV["EPIC_CLIENT_SECRET"] not in joined
        assert ENV["BUTLER_API_KEY"] not in joined


def test_run_dry_run_logs_nothing(project):
    calls, out = [], []
    code = publish.run(project, dry_run=True, runner=calls.append, out=out.append, env=ENV, which=which)
    assert code == 0 and calls == [] and publish.read_log(project) == []
    assert any("would run" in o for o in out)


def test_run_uploads_logs_and_skips_duplicates(project, monkeypatch):
    monkeypatch.setattr(publish.shutil, "which", which)
    ran = []
    code = publish.run(project, runner=lambda argv: ran.append(argv) or 0, out=lambda *_: None, env=ENV)
    assert code == 0 and len(ran) == 4
    assert len(publish.read_log(project)) == 4
    ran.clear()
    publish.run(project, runner=lambda argv: ran.append(argv) or 0, out=lambda *_: None, env=ENV)
    assert ran == []  # same version, same destinations: skipped
    publish.run(project, force=True, runner=lambda argv: ran.append(argv) or 0, out=lambda *_: None, env=ENV)
    assert len(ran) == 4


def test_run_stops_on_failure_and_blocks(project, monkeypatch):
    monkeypatch.setattr(publish.shutil, "which", which)
    ran = []
    code = publish.run(project, runner=lambda argv: ran.append(argv) or 1, out=lambda *_: None, env=ENV)
    assert code == 2 and len(ran) == 1
    assert publish.read_log(project)[-1]["ok"] is False
    code = publish.run(project, runner=lambda argv: 0, out=lambda *_: None, env={})
    assert code == 1


def test_cli_routes_publish(tmp_path, monkeypatch):
    from gamewright.__main__ import main
    monkeypatch.chdir(tmp_path)
    assert main(["publish", "--init"]) == 0
    assert (tmp_path / "publish.json").is_file()

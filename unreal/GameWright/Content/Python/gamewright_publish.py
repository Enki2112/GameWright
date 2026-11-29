"""GameWright one-click publishing for Unreal: package with BuildCookRun, then run the GameWright publisher
(`python -m gamewright publish`), which checks the build and uploads it to Steam, itch.io and Epic.

Settings live in <Project>/publish.json (create it with "Publish: Create publish.json"). The packaged build is
archived to <Project>/Builds, so set "builds": {"windows": "Builds/Windows"} in publish.json.
Secrets never pass through the editor: the publisher reads them from environment variables or cached logins.
Long steps run in the background; progress goes to the Output Log (filter: GameWright).
"""
import os
import queue
import subprocess
import sys
import threading

import unreal

_proc = None
_lines = None
_queue = []
_tick = None


def _project_dir():
    return os.path.normpath(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))


def _uproject():
    return os.path.normpath(unreal.Paths.convert_relative_path_to_full(unreal.Paths.get_project_file_path()))


def _config():
    return os.path.join(_project_dir(), "publish.json")


def _python():
    # Unreal's own interpreter can run the publisher; GAMEWRIGHT_PYTHON overrides it.
    return os.environ.get("GAMEWRIGHT_PYTHON") or sys.executable


def _env():
    env = dict(os.environ)
    root = os.environ.get("GAMEWRIGHT_ROOT", "")  # folder that contains the gamewright package
    if root:
        env["PYTHONPATH"] = root + os.pathsep + env.get("PYTHONPATH", "")
    env["PYTHONUNBUFFERED"] = "1"
    return env


def _log(msg):
    unreal.log("GameWright: " + msg)


def _runuat():
    bat = "RunUAT.bat" if os.name == "nt" else "RunUAT.sh"
    return os.path.join(os.path.normpath(unreal.Paths.convert_relative_path_to_full(unreal.Paths.engine_dir())),
                        "Build", "BatchFiles", bat)


def _package_cmd(platform="Win64", config="Shipping"):
    return [_runuat(), "BuildCookRun", "-project=" + _uproject(), "-noP4", "-platform=" + platform,
            "-clientconfig=" + config, "-build", "-cook", "-stage", "-pak", "-archive",
            "-archivedirectory=" + os.path.join(_project_dir(), "Builds"), "-utf8output"]


def _publish_cmd(*args):
    return [_python(), "-m", "gamewright", "publish", "--config", _config()] + list(args) + [
        "--version", _project_version()]


def _project_version():
    cfg = unreal.get_default_object(unreal.GeneralProjectSettings)
    try:
        return str(cfg.get_editor_property("project_version")) or "1.0.0.0"
    except Exception:
        return "1.0.0.0"


def _reader(proc, lines):
    # A thread reads the pipe so the editor never blocks (Windows pipes can't be non-blocking).
    for ln in iter(proc.stdout.readline, ""):
        lines.put(ln.rstrip())
    proc.stdout.close()


def _start_next():
    global _proc, _lines
    if not _queue:
        _log("finished.")
        _stop_tick()
        return
    argv = _queue.pop(0)
    _log("running: " + " ".join(argv))
    try:
        _proc = subprocess.Popen(argv, cwd=_project_dir(), env=_env(), stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True, bufsize=1)
    except OSError as exc:
        _log("couldn't start {}: {}".format(argv[0], exc))
        _queue.clear()
        _stop_tick()
        return
    _lines = queue.Queue()
    threading.Thread(target=_reader, args=(_proc, _lines), daemon=True).start()


def _drain():
    while _lines is not None:
        try:
            unreal.log("GameWright: " + _lines.get_nowait())
        except queue.Empty:
            break


def _on_tick(_dt):
    global _proc
    if _proc is None:
        return
    _drain()
    if _proc.poll() is None:
        return
    _drain()
    code = _proc.returncode
    _proc = None
    if code != 0:
        _log("stopped (exit code {}). Later steps were not run.".format(code))
        _queue.clear()
        _stop_tick()
        unreal.EditorDialog.show_message("GameWright", "Publishing stopped. See the Output Log (GameWright).",
                                         unreal.AppMsgType.OK)
        return
    _start_next()


def _stop_tick():
    global _tick
    if _tick is not None:
        unreal.unregister_slate_post_tick_callback(_tick)
        _tick = None


def _run(steps):
    global _tick
    if _proc is not None or _queue:
        unreal.EditorDialog.show_message("GameWright", "Publishing is already running.", unreal.AppMsgType.OK)
        return
    _queue.extend(steps)
    _tick = unreal.register_slate_post_tick_callback(_on_tick)
    _start_next()


def _need_config():
    if os.path.isfile(_config()):
        return False
    unreal.EditorDialog.show_message("GameWright", "Create publish.json first (Tools > GameWright > Publish: "
                                     "Create publish.json) and fill in your store ids.", unreal.AppMsgType.OK)
    return True


def create_config():
    if os.path.isfile(_config()):
        _log("publish.json exists: " + _config())
        return
    _run([[_python(), "-m", "gamewright", "publish", "--init", "--config", _config()]])


def check():
    """Check the existing build and show what would be uploaded. Uploads nothing."""
    if not _need_config():
        _run([_publish_cmd("--dry-run")])


def publish_test(package=True):
    """Package (optional), check, and upload to the test destinations."""
    if _need_config():
        return
    _run(([_package_cmd()] if package else []) + [_publish_cmd()])


def publish_live(package=True):
    if _need_config():
        return
    ok = unreal.EditorDialog.show_message(
        "Publish live?",
        "Upload this build to the LIVE destinations in publish.json (Steam live branch, itch.io live page, "
        "Epic Live label)?\n\nSteam's default branch is still set live by you in Steamworks.",
        unreal.AppMsgType.YES_NO)
    if ok != unreal.AppReturnType.YES:
        return
    _run(([_package_cmd()] if package else []) + [_publish_cmd("--live", "--yes")])

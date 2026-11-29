"""One-click publishing: check a finished build, then upload it to Steam, itch.io and the Epic Games Store.

    python -m gamewright publish --init                 # writes publish.json to fill in
    python -m gamewright publish                        # check + upload to TEST destinations
    python -m gamewright publish --dry-run              # check + show exactly what would run
    python -m gamewright publish --live --yes           # upload to the LIVE destinations

Safety rules
- Default is a test destination: a Steam beta branch, a test itch.io channel or project, an Epic
  binary that is uploaded but not labelled. Going live needs --live and --yes (the engine buttons ask
  first). Steam never lets a script set the default branch live; the tool says where to do it.
- No secrets in publish.json or on any command line. Steam uses the cached steamcmd login of a
  dedicated build account; itch.io uses BUTLER_API_KEY or `butler login`; Epic reads its client secret
  from the environment variable named in the config (BuildPatchTool's -ClientSecretEnvVar).
- Every upload is recorded in publish_log.json. The same version is not uploaded to the same
  destination twice unless --force is given.
- Console stores are not handled here: they need the platform holder's own tools under NDA.
"""
import argparse
import datetime
import fnmatch
import json
import os
import shutil
import subprocess
import sys

STORES = ("steam", "itch", "epic")

# Never ship these (debug symbols, engine backup folders, logs, local saves).
DEFAULT_EXCLUDE = ["*.pdb", "*.log", "*.dmp", "*_BackUpThisFolder_ButDontShipItWithYourGame",
                   "*_BurstDebugInformation_DoNotShip", "*.debug", "Saved/Logs", "Saved/Crashes",
                   "steam_appid.txt"]

TEMPLATE = {
    "game": "My Game",
    "version": "0.1.0",
    "version_file": "",
    "release_notes": "",
    "builds": {"windows": "Builds/Windows", "linux": "", "mac": "", "web": ""},
    "exclude": DEFAULT_EXCLUDE,
    "steam": {
        "enabled": False,
        "app_id": "",
        "depots": {"windows": ""},
        "test_branch": "beta",
        "live_branch": "",
        "build_user_env": "STEAM_BUILD_USER",
        "steamcmd": "steamcmd",
        "_note": "Log in once by hand: steamcmd +login <build user> +quit (Steam Guard), then uploads reuse it. "
                 "Use a dedicated build account with only the upload permissions. Steam does not allow "
                 "scripts to set the default branch live: do that in Steamworks App Admin > Builds.",
    },
    "itch": {
        "enabled": False,
        "test_target": "user/game-test",
        "live_target": "user/game",
        "channels": {"windows": "windows", "linux": "linux", "mac": "mac", "web": "html5"},
        "butler": "butler",
        "_note": "Set BUTLER_API_KEY or run `butler login` once. Pushing to a channel of a public page updates "
                 "it at once, so the test target should be a restricted or draft project.",
    },
    "epic": {
        "enabled": False,
        "organization_id": "",
        "product_id": "",
        "artifact_id": "",
        "client_id": "",
        "client_secret_env": "EPIC_CLIENT_SECRET",
        "buildpatchtool": "BuildPatchTool",
        "cloud_dir": "Builds/EpicCloud",
        "platform": "windows",
        "app_launch": "MyGame.exe",
        "app_args": "",
        "live_label": "Live",
        "sandbox_id": "",
        "_note": "Test = upload the binary only. Live = upload, then label it (needs sandbox_id).",
    },
}


# ------------------------------------------------------------------ config
def init(path):
    if os.path.exists(path):
        raise FileExistsError(path + " already exists")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(TEMPLATE, f, indent=2)
    return path


def load(path):
    with open(path, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    base = os.path.dirname(os.path.abspath(path))
    cfg["_base"] = base
    if cfg.get("version_file"):
        vf = _abs(base, cfg["version_file"])
        if os.path.isfile(vf):
            with open(vf, "r", encoding="utf-8") as f:
                cfg["version"] = f.read().strip()
    return cfg


def _abs(base, p):
    return p if os.path.isabs(p) else os.path.normpath(os.path.join(base, p))


def builds(cfg):
    """platform -> absolute build folder, for platforms that have one configured."""
    return {k: _abs(cfg["_base"], v) for k, v in (cfg.get("builds") or {}).items() if v}


def enabled(cfg, only=None):
    out = [s for s in STORES if (cfg.get(s) or {}).get("enabled")]
    return [s for s in out if s in only] if only else out


# ------------------------------------------------------------------ checks
def _excluded(rel, patterns):
    rel = rel.replace("\\", "/")
    name = rel.split("/")[-1]
    return any(fnmatch.fnmatch(name, p) or fnmatch.fnmatch(rel, p) or rel.startswith(p.rstrip("/") + "/")
               for p in patterns)


def scan_build(folder, exclude):
    files, size, shipped_debug = 0, 0, []
    for root, dirs, names in os.walk(folder):
        for d in list(dirs):
            rel = os.path.relpath(os.path.join(root, d), folder)
            if _excluded(rel, exclude):
                shipped_debug.append(rel)
                dirs.remove(d)
        for n in names:
            rel = os.path.relpath(os.path.join(root, n), folder)
            if _excluded(rel, exclude):
                shipped_debug.append(rel)
                continue
            files += 1
            size += os.path.getsize(os.path.join(root, n))
    return {"files": files, "bytes": size, "excluded": shipped_debug}


def _has_launcher(platform, folder):
    if platform == "windows":
        return any(n.lower().endswith(".exe") for n in os.listdir(folder))
    if platform == "mac":
        return any(n.endswith(".app") for n in os.listdir(folder))
    if platform == "web":
        return os.path.isfile(os.path.join(folder, "index.html"))
    return True


def preflight(cfg, live=False, only=None, which=None, env=None):
    """Returns (problems, warnings, info). Problems block publishing."""
    env = os.environ if env is None else env
    which = which or shutil.which
    problems, warnings, info = [], [], {}
    if not str(cfg.get("version", "")).strip() or cfg.get("version") == "0.0.0":
        problems.append("Set a version (publish.json 'version' or 'version_file').")
    bl = builds(cfg)
    if not bl:
        problems.append("No build folders set in publish.json 'builds'.")
    excl = cfg.get("exclude") or DEFAULT_EXCLUDE
    for plat, folder in bl.items():
        if not os.path.isdir(folder) or not os.listdir(folder):
            problems.append("{} build folder is missing or empty: {}".format(plat, folder))
            continue
        sc = scan_build(folder, excl)
        info[plat] = sc
        if sc["files"] == 0:
            problems.append("{} build has nothing to ship after exclusions.".format(plat))
        if not _has_launcher(plat, folder):
            problems.append("{} build has no launcher (.exe / .app / index.html) at its top level.".format(plat))
        if sc["excluded"]:
            warnings.append("{}: {} debug/backup item(s) will be left out (e.g. {}).".format(
                plat, len(sc["excluded"]), sc["excluded"][0]))
    stores = enabled(cfg, only)
    if not stores:
        problems.append("No store enabled in publish.json.")
    # secrets must not live in the config
    for s in STORES:
        for k, v in (cfg.get(s) or {}).items():
            if isinstance(v, str) and v and any(w in k.lower() for w in ("password", "secret", "api_key", "token")) \
                    and not k.lower().endswith("_env"):
                problems.append("{}.{}: don't store secrets in publish.json; use an environment variable.".format(s, k))
    if "steam" in stores:
        st = cfg["steam"]
        if not st.get("app_id"):
            problems.append("steam.app_id is empty.")
        depots = {p: d for p, d in (st.get("depots") or {}).items() if d}
        if not depots:
            problems.append("steam.depots needs a depot id per platform.")
        for p in depots:
            if p not in bl:
                problems.append("steam depot for '{}' but no {} build folder.".format(p, p))
        branch = st.get("live_branch") if live else st.get("test_branch")
        if branch and branch.lower() == "default":
            problems.append("Steam can't set the default branch live from a script. Leave live_branch empty and "
                            "set the build live in Steamworks App Admin > Builds.")
        if live and not branch:
            warnings.append("Steam: the build is uploaded but not set live on any branch. Set it live for "
                            "customers in Steamworks App Admin > Builds (Steam asks you to confirm).")
        if not which(st.get("steamcmd") or "steamcmd"):
            problems.append("steamcmd not found: install it or set steam.steamcmd to its path.")
        if not env.get(st.get("build_user_env") or "STEAM_BUILD_USER"):
            problems.append("Set the {} environment variable to your Steam build account name.".format(
                st.get("build_user_env") or "STEAM_BUILD_USER"))
    if "itch" in stores:
        it = cfg["itch"]
        target = it.get("live_target") if live else it.get("test_target")
        if not target or "/" not in target:
            problems.append("itch.{} must look like user/game.".format("live_target" if live else "test_target"))
        if not live and target and target == it.get("live_target"):
            problems.append("itch.test_target is the same as live_target: a test push would update the live page.")
        if not which(it.get("butler") or "butler"):
            problems.append("butler not found: install the itch.io app or butler, or set itch.butler.")
        if not env.get("BUTLER_API_KEY"):
            warnings.append("BUTLER_API_KEY is not set; butler must already be logged in on this machine.")
        for p in bl:
            if p not in (it.get("channels") or {}):
                warnings.append("itch: no channel for the {} build; it won't be pushed.".format(p))
    if "epic" in stores:
        ep = cfg["epic"]
        for k in ("organization_id", "product_id", "artifact_id", "client_id", "app_launch"):
            if not ep.get(k):
                problems.append("epic.{} is empty.".format(k))
        if ep.get("platform", "windows") not in bl:
            problems.append("epic.platform is '{}' but there is no such build folder.".format(ep.get("platform")))
        if not env.get(ep.get("client_secret_env") or "EPIC_CLIENT_SECRET"):
            problems.append("Set the {} environment variable to your Epic client secret.".format(
                ep.get("client_secret_env") or "EPIC_CLIENT_SECRET"))
        if live and not ep.get("sandbox_id"):
            problems.append("epic.sandbox_id is needed to label the binary live.")
        if not which(ep.get("buildpatchtool") or "BuildPatchTool"):
            problems.append("BuildPatchTool not found: download it from the Epic Developer Portal and set epic.buildpatchtool.")
    return problems, warnings, info


# ------------------------------------------------------------------ steam
def _q(s):
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'


def steam_app_build_vdf(cfg, out_dir, live=False, preview=False):
    """Write app_build_<appid>.vdf with inline depots. Returns its path."""
    st = cfg["steam"]
    bl = builds(cfg)
    excl = cfg.get("exclude") or DEFAULT_EXCLUDE
    branch = (st.get("live_branch") if live else st.get("test_branch")) or ""
    if branch.lower() == "default":
        branch = ""  # never: Steam refuses it and it would bypass the confirmation step
    os.makedirs(out_dir, exist_ok=True)
    desc = "{} {}".format(cfg.get("game", ""), cfg.get("version", "")).strip()
    lines = ['"AppBuild"', "{",
             "\t\"AppID\" " + _q(st["app_id"]),
             "\t\"Desc\" " + _q(desc),
             "\t\"BuildOutput\" " + _q(os.path.join(out_dir, "output")),
             "\t\"Preview\" " + _q("1" if preview else "0"),
             "\t\"SetLive\" " + _q(branch),
             '\t"Depots"', "\t{"]
    for plat, depot in sorted((st.get("depots") or {}).items()):
        if not depot or plat not in bl:
            continue
        lines += ["\t\t" + _q(depot), "\t\t{",
                  "\t\t\t\"ContentRoot\" " + _q(bl[plat]),
                  '\t\t\t"FileMapping"', "\t\t\t{",
                  '\t\t\t\t"LocalPath" "*"', '\t\t\t\t"DepotPath" "."', '\t\t\t\t"Recursive" "1"',
                  "\t\t\t}"]
        for pat in excl:
            lines.append("\t\t\t\"FileExclusion\" " + _q(pat))
        lines.append("\t\t}")
    lines += ["\t}", "}"]
    path = os.path.join(out_dir, "app_build_{}.vdf".format(st["app_id"]))
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return path


# ------------------------------------------------------------------ plan
def plan(cfg, live=False, only=None, preview=False, work_dir=None, env=None):
    """Return the list of steps to run: dicts with store, label, argv, env_needed. No secrets in argv."""
    env = os.environ if env is None else env
    work_dir = work_dir or os.path.join(cfg["_base"], "Builds", "_publish")
    steps = []
    bl = builds(cfg)
    version = str(cfg.get("version", ""))
    for store in enabled(cfg, only):
        c = cfg[store]
        if store == "steam":
            vdf = steam_app_build_vdf(cfg, os.path.join(work_dir, "steam"), live=live, preview=preview)
            user = env.get(c.get("build_user_env") or "STEAM_BUILD_USER", "<build user>")
            steps.append({"store": "steam", "dest": (c.get("live_branch") if live else c.get("test_branch")) or "(uploaded, not set live)",
                          "label": "Upload to Steam app {}".format(c["app_id"]),
                          "argv": [c.get("steamcmd") or "steamcmd", "+login", user, "+run_app_build", vdf, "+quit"],
                          "env_needed": [c.get("build_user_env") or "STEAM_BUILD_USER"]})
        elif store == "itch":
            target = c.get("live_target") if live else c.get("test_target")
            for plat, folder in sorted(bl.items()):
                ch = (c.get("channels") or {}).get(plat)
                if not ch:
                    continue
                steps.append({"store": "itch", "dest": "{}:{}".format(target, ch),
                              "label": "Push {} build to itch.io {}:{}".format(plat, target, ch),
                              "argv": [c.get("butler") or "butler", "push", folder, "{}:{}".format(target, ch),
                                       "--userversion", version, "--ignore", "*.pdb"],
                              "env_needed": []})
        elif store == "epic":
            folder = bl.get(c.get("platform", "windows"), "")
            common = ["-OrganizationId=" + c["organization_id"], "-ProductId=" + c["product_id"],
                      "-ArtifactId=" + c["artifact_id"], "-ClientId=" + c["client_id"],
                      "-ClientSecretEnvVar=" + (c.get("client_secret_env") or "EPIC_CLIENT_SECRET")]
            bpt = c.get("buildpatchtool") or "BuildPatchTool"
            steps.append({"store": "epic", "dest": "artifact " + c["artifact_id"],
                          "label": "Upload binary {} to Epic".format(version),
                          "argv": [bpt] + common + ["-mode=UploadBinary", "-BuildRoot=" + folder,
                                                    "-CloudDir=" + _abs(cfg["_base"], c.get("cloud_dir") or "Builds/EpicCloud"),
                                                    "-BuildVersion=" + version, "-AppLaunch=" + c["app_launch"],
                                                    "-AppArgs=" + (c.get("app_args") or "")],
                          "env_needed": [c.get("client_secret_env") or "EPIC_CLIENT_SECRET"]})
            if live:
                steps.append({"store": "epic", "dest": "label " + (c.get("live_label") or "Live"),
                              "label": "Label Epic binary {} as {}".format(version, c.get("live_label") or "Live"),
                              "argv": [bpt] + common + ["-mode=LabelBinary", "-BuildVersion=" + version,
                                                        "-Label=" + (c.get("live_label") or "Live"),
                                                        "-Platform=" + _epic_platform(c.get("platform", "windows")),
                                                        "-SandboxId=" + c.get("sandbox_id", "")],
                              "env_needed": [c.get("client_secret_env") or "EPIC_CLIENT_SECRET"]})
    return steps


def _epic_platform(p):
    return {"windows": "Windows", "mac": "Mac", "linux": "Linux"}.get(p, p)


# ------------------------------------------------------------------ log
def _log_path(cfg):
    return os.path.join(cfg["_base"], "publish_log.json")


def read_log(cfg):
    p = _log_path(cfg)
    if os.path.isfile(p):
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)
    return []


def already_published(cfg, step, version):
    return any(e.get("version") == version and e.get("store") == step["store"] and e.get("dest") == step["dest"]
               and e.get("ok") for e in read_log(cfg))


def _append_log(cfg, entry):
    log = read_log(cfg)
    log.append(entry)
    with open(_log_path(cfg), "w", encoding="utf-8") as f:
        json.dump(log, f, indent=2)


# ------------------------------------------------------------------ run
def run(cfg, live=False, only=None, dry_run=False, preview=False, force=False, out=print, runner=None, env=None,
        which=None):
    """Check, then run each upload. Returns 0 on success, 1 if blocked, 2 if an upload failed."""
    env = os.environ if env is None else env
    runner = runner or (lambda argv: subprocess.run(argv, env=dict(env)).returncode)
    problems, warnings, info = preflight(cfg, live=live, only=only, env=env, which=which)
    out("{} {} · {} · stores: {}".format(cfg.get("game", ""), cfg.get("version", ""),
                                        "LIVE" if live else "test", ", ".join(enabled(cfg, only)) or "none"))
    for plat, sc in info.items():
        out("  {:<8} {} files, {:.1f} MB".format(plat, sc["files"], sc["bytes"] / 1e6))
    for w in warnings:
        out("  warning: " + w)
    if problems:
        for p in problems:
            out("  blocked: " + p)
        return 1
    steps = plan(cfg, live=live, only=only, preview=preview, env=env)
    version = str(cfg.get("version", ""))
    status = 0
    for s in steps:
        if already_published(cfg, s, version) and not force:
            out("  skip: {} (version {} already uploaded there; use --force to upload again)".format(s["label"], version))
            continue
        out("  {}: {}".format("would run" if dry_run else "running", s["label"]))
        out("    " + " ".join(s["argv"]))
        if dry_run:
            continue
        code = runner(s["argv"])
        ok = code == 0
        _append_log(cfg, {"time": datetime.datetime.now().isoformat(timespec="seconds"), "version": version,
                          "store": s["store"], "dest": s["dest"], "live": live, "ok": ok, "exit_code": code})
        out("    {}".format("done" if ok else "FAILED (exit code {})".format(code)))
        if not ok:
            status = 2
            break
    if status == 0 and not dry_run and "steam" in enabled(cfg, only) and (live and not cfg["steam"].get("live_branch")):
        out("  next: set the build live for customers in Steamworks App Admin > Builds.")
    return status


def main(argv=None):
    ap = argparse.ArgumentParser(prog="gamewright publish", description="Check a finished build and upload it to stores.")
    ap.add_argument("--config", default="publish.json")
    ap.add_argument("--init", action="store_true", help="write a publish.json to fill in")
    ap.add_argument("--stores", default="", help="comma list: steam,itch,epic (default: all enabled)")
    ap.add_argument("--dry-run", action="store_true", help="check and show the commands without uploading")
    ap.add_argument("--preview", action="store_true", help="Steam preview build: check depots without committing")
    ap.add_argument("--live", action="store_true", help="upload to the live destinations")
    ap.add_argument("--yes", action="store_true", help="confirm a live upload without asking")
    ap.add_argument("--force", action="store_true", help="upload again even if this version is in publish_log.json")
    ap.add_argument("--version", default="", help="override the version (the engine buttons pass the project's version)")
    a = ap.parse_args(argv)
    if a.init:
        print("Wrote " + init(a.config) + ". Fill it in, then run: python -m gamewright publish --dry-run")
        return 0
    cfg = load(a.config)
    if a.version:
        cfg["version"] = a.version
    only = [s.strip() for s in a.stores.split(",") if s.strip()] or None
    if a.live and not a.dry_run and not a.yes:
        ans = input("Upload {} {} to the LIVE destinations? Type 'live' to confirm: ".format(
            cfg.get("game", ""), cfg.get("version", "")))
        if ans.strip().lower() != "live":
            print("Cancelled.")
            return 1
    return run(cfg, live=a.live, only=only, dry_run=a.dry_run, preview=a.preview, force=a.force)


if __name__ == "__main__":
    sys.exit(main())

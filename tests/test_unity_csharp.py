"""Compile the Unity package with Roslyn against an installed Unity's assemblies, then run the Room Kit geometry
checks (tests/csharp/RoomKitCheck.cs) on the real UnityEngine types. Skipped when no Unity or dotnet SDK is found.

Not a substitute for opening the package in the Unity editor: it proves the C# compiles and the geometry is right,
not how it looks in a scene. Set GAMEWRIGHT_UNITY_DATA to an Editor/Data folder to choose the Unity version, and
GAMEWRIGHT_PROBUILDER_DLL to a Unity.ProBuilder.dll to also compile the ProBuilder assembly, and
GAMEWRIGHT_AI_NAVIGATION_DLL to a Unity.AI.Navigation.dll to also compile the NavMesh bake.
"""
import glob
import json
import os
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(ROOT, "unity", "com.enki.gamewright")


def _unity_data():
    env = os.environ.get("GAMEWRIGHT_UNITY_DATA")
    if env and os.path.isdir(env):
        return env
    found = sorted(glob.glob(r"C:\Program Files\Unity\Hub\Editor\6*\Editor\Data"))
    return found[-1] if found else None


def _csc():
    dotnet = shutil.which("dotnet")
    if not dotnet:
        return None, None
    found = sorted(glob.glob(os.path.join(os.path.dirname(dotnet), "sdk", "*", "Roslyn", "bincore", "csc.dll")))
    return (dotnet, found[-1]) if found else (None, None)


DATA = _unity_data()
DOTNET, CSC = _csc()
pytestmark = pytest.mark.skipif(not (DATA and CSC), reason="needs a Unity 6 install and the dotnet SDK")


def _compile(out_dir, args):
    rsp = os.path.join(out_dir, "csc.rsp")
    with open(rsp, "w", encoding="utf-8") as f:
        f.write("\n".join(args))
    env = dict(os.environ, DOTNET_CLI_HOME=str(out_dir), DOTNET_NOLOGO="1", TMP=str(out_dir), TEMP=str(out_dir))
    res = subprocess.run([DOTNET, CSC, "-noconfig", "@" + rsp], capture_output=True, timeout=300, env=env)
    out = res.stdout.decode("utf-8", "replace") + res.stderr.decode("utf-8", "replace")
    assert res.returncode == 0, out
    return env


def _engine_refs():
    refs = glob.glob(os.path.join(DATA, "Managed", "UnityEngine", "*.dll"))
    refs.append(os.path.join(DATA, "NetStandard", "ref", "2.1.0", "netstandard.dll"))
    return refs


def test_unity_package_compiles_and_room_kit_geometry_holds(tmp_path):
    refs = _engine_refs()
    pb = os.environ.get("GAMEWRIGHT_PROBUILDER_DLL")
    srcs = glob.glob(os.path.join(PKG, "**", "*.cs"), recursive=True)
    args = ["-target:library", "-nostdlib", "-nologo", "-langversion:9", "-nowarn:1701,1702,0649",
            '-out:"%s"' % (tmp_path / "gw.dll")]
    if pb and os.path.isfile(pb):
        args.append("-define:GAMEWRIGHT_PROBUILDER")
        refs = refs + [pb]
    nav = os.environ.get("GAMEWRIGHT_AI_NAVIGATION_DLL")
    if nav and os.path.isfile(nav):
        args.append("-define:GAMEWRIGHT_AI_NAVIGATION")
        refs = refs + [nav]
    args += ['-r:"%s"' % r for r in refs] + ['"%s"' % s for s in srcs]
    env = _compile(tmp_path, args)

    core = os.path.join(DATA, "Managed", "UnityEngine", "UnityEngine.CoreModule.dll")
    _compile(tmp_path, ["-target:exe", "-nostdlib", "-nologo", "-langversion:9", '-out:"%s"' % (tmp_path / "kit.dll"),
                        '-r:"%s"' % os.path.join(DATA, "NetStandard", "ref", "2.1.0", "netstandard.dll"),
                        '-r:"%s"' % core, '-r:"%s"' % (tmp_path / "gw.dll"),
                        '"%s"' % os.path.join(ROOT, "tests", "csharp", "RoomKitCheck.cs")])
    shutil.copy(core, tmp_path)
    runtimes = sorted(glob.glob(os.path.join(os.path.dirname(DOTNET), "shared", "Microsoft.NETCore.App", "*")))
    if not runtimes:
        pytest.skip("no .NET runtime to run the geometry checks")
    version = os.path.basename(runtimes[-1])
    cfg = tmp_path / "kit.runtimeconfig.json"
    cfg.write_text(json.dumps({"runtimeOptions": {"tfm": "net%s.0" % version.split(".")[0],
                                                  "framework": {"name": "Microsoft.NETCore.App", "version": version}}}))
    res = subprocess.run([DOTNET, "exec", "--runtimeconfig", str(cfg), str(tmp_path / "kit.dll")], capture_output=True, timeout=120, env=env)
    out = res.stdout.decode("utf-8", "replace") + res.stderr.decode("utf-8", "replace")
    assert res.returncode == 0 and "ALL OK" in out, out

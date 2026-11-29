"""Send finished assets into a Unity or Unreal project.

Unity  : files go to Assets/<sub>/<Asset>/ (Meshes, Textures) with an
         <Asset>.trimforge.json manifest. The TrimForge Unity package's
         AssetPostprocessor reads it on import (scale 1, materials for the
         project's render pipeline, normal/ORM import settings, collider hint).
Unreal : files go to <Project>/SourceArt/TrimForge/<Asset>/ and an entry is
         appended to Saved/TrimForge/import_queue.json. The TrimForge Unreal
         plugin imports queued assets into /Game/<sub>/<Asset> (or run
         UnrealEditor-Cmd with -run=pythonscript for a headless import).
"""
import glob
import json
import os
import shutil
import time
from typing import Dict, List, Optional

TEX_EXT = (".png", ".tga", ".jpg", ".jpeg", ".exr", ".tif", ".tiff")
MESH_EXT = (".fbx", ".glb", ".gltf", ".obj")


def detect(project_root: str) -> Optional[dict]:
    """{'engine': 'unity'|'unreal', 'root', 'name', 'content'} or None."""
    r = os.path.abspath(project_root)
    for _ in range(4):  # allow pointing at a sub-folder of the project
        if os.path.isdir(os.path.join(r, "Assets")) and os.path.isdir(os.path.join(r, "ProjectSettings")):
            pipeline = _unity_pipeline(r)
            return {"engine": "unity", "root": r, "name": os.path.basename(r), "content": os.path.join(r, "Assets"),
                    "pipeline": pipeline}
        up = glob.glob(os.path.join(r, "*.uproject"))
        if up:
            return {"engine": "unreal", "root": r, "name": os.path.splitext(os.path.basename(up[0]))[0],
                    "content": os.path.join(r, "Content"), "uproject": up[0]}
        parent = os.path.dirname(r)
        if parent == r:
            break
        r = parent
    return None


def _unity_pipeline(root: str) -> str:
    man = os.path.join(root, "Packages", "manifest.json")
    try:
        with open(man, "r", encoding="utf-8") as f:
            deps = json.load(f).get("dependencies", {})
    except (OSError, ValueError):
        return "unknown"
    if "com.unity.render-pipelines.high-definition" in deps:
        return "hdrp"
    if "com.unity.render-pipelines.universal" in deps:
        return "urp"
    return "builtin"


def send(project_root: str, asset_name: str, files: List[str], sub: str = "TrimForge", meta: Optional[dict] = None,
         overwrite: bool = True) -> dict:
    """Copy mesh/texture files for one asset into the project and write the
    engine-side manifest/queue. Returns a summary dict."""
    info = detect(project_root)
    if info is None:
        raise ValueError("Not a Unity project (Assets + ProjectSettings) or an Unreal project (*.uproject): "
                         + project_root)
    meta = dict(meta or {})
    meta.update({"asset": asset_name, "sent": time.strftime("%Y-%m-%dT%H:%M:%S"), "tool": "TrimForge"})
    if info["engine"] == "unity":
        dest = os.path.join(info["content"], sub, asset_name)
    else:
        dest = os.path.join(info["root"], "SourceArt", "TrimForge", asset_name)
    copied = []
    for f in files:
        if not f or not os.path.isfile(f):
            continue
        ext = os.path.splitext(f)[1].lower()
        folder = "Meshes" if ext in MESH_EXT else "Textures" if ext in TEX_EXT else ""
        d = os.path.join(dest, folder) if info["engine"] == "unity" and folder else dest
        os.makedirs(d, exist_ok=True)
        tgt = os.path.join(d, os.path.basename(f))
        if os.path.exists(tgt) and not overwrite:
            continue
        shutil.copy2(f, tgt)
        copied.append(tgt)
    meta["files"] = [os.path.relpath(p, info["root"]).replace("\\", "/") for p in copied]
    if info["engine"] == "unity":
        meta.setdefault("normal_format", "OpenGL")
        mpath = os.path.join(dest, asset_name + ".trimforge.json")
        with open(mpath, "w", encoding="utf-8") as fh:
            json.dump(meta, fh, indent=2)
        result = {"engine": "unity", "folder": dest, "manifest": mpath}
    else:
        meta.setdefault("normal_format", "DirectX")
        meta["destination"] = "/Game/{}/{}".format(sub.strip("/"), asset_name)
        qdir = os.path.join(info["root"], "Saved", "TrimForge")
        os.makedirs(qdir, exist_ok=True)
        qpath = os.path.join(qdir, "import_queue.json")
        queue = []
        if os.path.isfile(qpath):
            try:
                with open(qpath, "r", encoding="utf-8") as fh:
                    queue = json.load(fh)
            except (OSError, ValueError):
                queue = []
        queue = [q for q in queue if q.get("asset") != asset_name] + [dict(meta, status="pending")]
        with open(qpath, "w", encoding="utf-8") as fh:
            json.dump(queue, fh, indent=2)
        result = {"engine": "unreal", "folder": dest, "queue": qpath, "destination": meta["destination"]}
    result.update(project=info["name"], copied=len(copied))
    return result


def recent_projects(path: str = "") -> List[str]:
    path = path or os.path.join(os.path.expanduser("~"), "Documents", "TrimForge", "recent_projects.json")
    try:
        with open(path, "r", encoding="utf-8") as f:
            return [p for p in json.load(f) if os.path.isdir(p)]
    except (OSError, ValueError):
        return []


def remember_project(root: str, path: str = "") -> None:
    path = path or os.path.join(os.path.expanduser("~"), "Documents", "TrimForge", "recent_projects.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    lst = [root] + [p for p in recent_projects(path) if p != root]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(lst[:10], f, indent=2)


def fbx_axes(engine: str) -> Dict[str, str]:
    """Blender FBX exporter axis settings per engine."""
    if engine == "unity":
        return {"axis_forward": "-Z", "axis_up": "Y", "bake_space_transform": True}
    return {"axis_forward": "-Y", "axis_up": "Z", "bake_space_transform": False}

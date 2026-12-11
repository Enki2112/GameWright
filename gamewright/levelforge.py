"""Generate a referenced prop or register an imported mesh for GameWright Dress."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import tempfile

MODELS = {"rodin": "fal-ai/hyper3d/rodin/v2.5", "tripo": "tripo3d/p2/image-to-3d",
          "hunyuan": "hunyuan-3d/v3.6/image-to-3d"}
VIEWS = ("front", "left", "rear", "top", "three-quarter")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, data):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False, encoding="utf-8") as f:
        temp = Path(f.name)
    try:
        temp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()


def inspect_brief(path, spec=None):
    data = read(path)
    if data.get("schema") != "levelforge.reference_brief/1":
        raise ValueError("Unsupported reference brief")
    asset = data["asset_id"]
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", asset):
        raise ValueError("Invalid asset ID")
    size = data["size_wdh_m"]
    if len(size) != 3 or not all(type(n) in (int, float) and math.isfinite(n) and n > 0 for n in size):
        raise ValueError("Expected positive width, depth and height in metres")
    if spec:
        record = read(spec)
        if record["id"] != asset or record.get("size_m") != size:
            raise ValueError("Brief must match the ID and dimensions of the GameWright spec")
    if data["role"] not in ("wall", "floor", "lintel", "stair", "clutter", "prop:" + asset):
        raise ValueError("Choose a supported Dress role or prop:<asset_id>")
    return data


def request(path, data, model, view):
    names = [view] if view else [v for v in VIEWS if v in data["views"]]
    if model != "rodin":
        names = names[:1]
    files = []
    for v in names:
        filename = data["views"][v]["file"]
        if Path(filename).name != filename or not filename.lower().endswith(".png"):
            raise ValueError("Expected an adjacent canvas PNG")
        image = path.parent / filename
        raw = image.read_bytes()
        if not raw.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("Invalid PNG: " + filename)
        files.append((v, image, hashlib.sha256(raw).hexdigest()))
    if not files:
        raise ValueError("Export at least one assigned view")
    return files


def generate(args, data):
    files = request(args.brief, data, args.model, args.view)
    endpoint = MODELS[args.model]
    identity = [data["asset_id"], endpoint, [(v, h) for v, _, h in files]]
    key = hashlib.sha256(json.dumps(identity).encode()).hexdigest()
    job = args.brief.parent / (data["asset_id"] + "." + key[:16] + ".job.json")
    print(endpoint, "views:", ", ".join(v for v, _, _ in files), "job:", job)
    if not args.submit:
        return
    import fal_client
    if job.exists():
        state = read(job)
        if "result" in state:
            print(json.dumps(state["result"], indent=2))
            return
        if not state.get("request_id"):
            raise ValueError("Unconfirmed submission. Reconcile the job with fal history before retrying.")
    else:
        urls = [fal_client.upload_file(str(image)) for _, image, _ in files]
        payload = {"image_urls": urls, "geometry_file_format": "glb"} if args.model == "rodin" else {"image_url": urls[0]}
        state = {"identity": identity, "endpoint": endpoint}
        with job.open("x", encoding="utf-8") as f:
            json.dump(state, f)
        handle = fal_client.submit(endpoint, arguments=payload)
        state["request_id"] = handle.request_id
        write(job, state)
    state["result"] = fal_client.result(endpoint, state["request_id"])
    write(job, state)
    print(json.dumps(state["result"], indent=2))


def register(args, data):
    if not (args.unity or args.unreal):
        raise ValueError("Supply an imported Unity or Unreal asset path")
    if args.unity and not args.unity.startswith(("Assets/", "Packages/")):
        raise ValueError("Expected Unity Assets/ or Packages/ path")
    if args.unreal and not args.unreal.startswith("/Game/"):
        raise ValueError("Expected Unreal /Game/ asset path")
    folder = args.catalog / "LevelForge"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (data["asset_id"] + ".trimforge.json")
    value = {"asset": data["asset_id"], "gamewright": {"role": data["role"], "size": data["size_wdh_m"],
             "unity": args.unity or "", "unreal": args.unreal or ""}}
    if path.exists():
        if read(path) != value:
            raise ValueError("Different manifest already exists. Review it before replacing.")
    else:
        with path.open("x", encoding="utf-8") as f:
            json.dump(value, f, indent=2)
    print(path)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="gamewright levelforge")
    cmds = parser.add_subparsers(dest="action", required=True)
    gen = cmds.add_parser("generate")
    gen.add_argument("--model", choices=MODELS, default="rodin")
    gen.add_argument("--view", choices=VIEWS)
    gen.add_argument("--submit", action="store_true", help="Upload views and authorize a billable fal generation")
    reg = cmds.add_parser("register")
    reg.add_argument("--catalog", required=True, type=Path)
    reg.add_argument("--unity")
    reg.add_argument("--unreal")
    for cmd in (gen, reg):
        cmd.add_argument("brief", type=Path)
        cmd.add_argument("--spec", type=Path)
    args = parser.parse_args(argv)
    try:
        data = inspect_brief(args.brief, args.spec)
        (generate if args.action == "generate" else register)(args, data)
    except (ValueError, KeyError, OSError, ImportError) as exc:
        parser.exit(2, str(exc) + "\n")
    return 0

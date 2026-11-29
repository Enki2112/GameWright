"""Render .sbsar files headlessly with Adobe's sbsrender (ships with Substance 3D
Designer and the Substance Automation Toolkit). Outputs are mapped to TrimForge
channel keys so they can be composited per colour-ID mask or packed into strips."""
import glob
import json
import os
import shutil
import subprocess
from typing import Dict, List, Optional

USAGE_TO_CHANNEL = {
    "basecolor": "BC", "baseColor": "BC", "diffuse": "BC", "albedo": "BC",
    "normal": "N", "roughness": "R", "metallic": "M", "metalness": "M",
    "ambientocclusion": "AO", "ambientOcclusion": "AO", "ao": "AO",
    "height": "H", "displacement": "H", "emissive": "E", "emission": "E",
    "opacity": "A",
}

CANDIDATE_PATHS = [
    r"C:\Program Files\Adobe\Adobe Substance 3D Designer\sbsrender.exe",
    r"C:\Program Files\Allegorithmic\Substance Designer\sbsrender.exe",
    r"C:\Program Files\Adobe\Adobe Substance 3D Automation Toolkit\sbsrender.exe",
    "/Applications/Adobe Substance 3D Designer/Adobe Substance 3D Designer.app/Contents/MacOS/sbsrender",
    "/opt/Adobe/Adobe_Substance_3D_Designer/sbsrender",
]


def find_sbsrender(override: str = "") -> Optional[str]:
    if override and os.path.isfile(override):
        return override
    env = os.environ.get("SBSRENDER")
    if env and os.path.isfile(env):
        return env
    w = shutil.which("sbsrender")
    if w:
        return w
    for p in CANDIDATE_PATHS:
        if os.path.isfile(p):
            return p
    for p in glob.glob(r"C:\Program Files\Adobe\*Substance*\sbsrender.exe"):
        return p
    return None


def _run(cmd: List[str], timeout: int = 600) -> subprocess.CompletedProcess:
    flags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, creationflags=flags)


def info(sbsar: str, exe: Optional[str] = None) -> dict:
    """List graphs, inputs and outputs of an .sbsar."""
    exe = exe or find_sbsrender()
    if not exe:
        raise FileNotFoundError("sbsrender not found; install Substance 3D Designer or set SBSRENDER")
    r = _run([exe, "info", sbsar])
    graphs: List[dict] = []
    cur = None
    for line in r.stdout.splitlines():
        s = line.strip()
        if s.startswith("GRAPH-URL"):
            cur = {"url": s.split(None, 1)[1], "inputs": [], "outputs": []}
            graphs.append(cur)
        elif s.startswith("INPUT") and cur is not None:
            parts = s.split()
            cur["inputs"].append({"id": parts[1], "type": parts[2] if len(parts) > 2 else ""})
        elif s.startswith("OUTPUT") and cur is not None:
            parts = s.split()
            cur["outputs"].append({"id": parts[1], "usage": parts[-1] if len(parts) > 2 else parts[1]})
    return {"graphs": graphs, "raw": r.stdout if not graphs else ""}


def render(sbsar: str, out_dir: str, resolution: int = 2048, graph: str = "",
           params: Optional[Dict[str, object]] = None, exe: Optional[str] = None,
           name: str = "") -> Dict[str, str]:
    """Render all outputs. Returns {channel: file path}."""
    exe = exe or find_sbsrender()
    if not exe:
        raise FileNotFoundError("sbsrender not found; install Substance 3D Designer or set SBSRENDER")
    os.makedirs(out_dir, exist_ok=True)
    log2 = max(0, resolution.bit_length() - 1)
    base = name or os.path.splitext(os.path.basename(sbsar))[0]
    cmd = [exe, "render", "--input", sbsar, "--output-path", out_dir,
           "--output-name", base + "_{outputNodeName}", "--output-format", "png",
           "--set-value", "$outputsize@{},{}".format(log2, log2)]
    if graph:
        cmd += ["--input-graph", graph]
    for k, v in (params or {}).items():
        if isinstance(v, (list, tuple)):
            v = ",".join(str(x) for x in v)
        cmd += ["--set-value", "{}@{}".format(k, v)]
    r = _run(cmd)
    if r.returncode != 0:
        raise RuntimeError("sbsrender failed:\n" + r.stderr[-2000:])
    return collect_outputs(out_dir, base)


def collect_outputs(out_dir: str, base: str) -> Dict[str, str]:
    found: Dict[str, str] = {}
    for fn in os.listdir(out_dir):
        if not fn.startswith(base + "_"):
            continue
        key = os.path.splitext(fn[len(base) + 1:])[0]
        ch = USAGE_TO_CHANNEL.get(key) or USAGE_TO_CHANNEL.get(key.lower().replace("_", ""))
        if ch and ch not in found:
            found[ch] = os.path.join(out_dir, fn)
    return found


def write_manifest(path: str, entries: Dict[str, Dict[str, str]]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(entries, f, indent=2)

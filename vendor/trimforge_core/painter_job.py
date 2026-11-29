"""Job file exchanged between the DCC tools / web app and the Substance Painter
plugin. A job asks Painter to open a mesh, use a colour ID map as a mask source,
apply one smart material (.spsm) per ID colour and export textures back."""
import json
import os
import shutil
import subprocess
import time
from dataclasses import dataclass, field, asdict
from typing import List, Optional

JOB_DIR_ENV = "TRIMFORGE_JOBS"


def default_job_dir() -> str:
    d = os.environ.get(JOB_DIR_ENV) or os.path.join(os.path.expanduser("~"), "Documents", "TrimForge", "jobs")
    os.makedirs(d, exist_ok=True)
    return d


@dataclass
class Assignment:
    id_color: List[float]          # 0-1 RGB of the ID region
    spsm: str                      # .spsm path, or a Painter shelf resource name
    category: str = ""
    label: str = ""


@dataclass
class PainterJob:
    mesh: str
    id_map: str                    # PNG baked/painted colour ID map in the mesh's UV0
    output_dir: str
    assignments: List[Assignment] = field(default_factory=list)
    resolution: int = 2048
    texture_set: str = ""          # empty = all texture sets
    export_preset: str = "PBR Metallic Roughness"   # Painter built-in preset name
    file_format: str = "png"
    normal_format: str = "OpenGL"  # OpenGL (Unity/Blender) | DirectX (Unreal/Max)
    bake_mesh_maps: bool = True    # curvature/AO/etc so smart material generators work
    save_project: str = ""         # optional .spp path
    status: str = "pending"        # pending | running | done | failed
    message: str = ""
    created: float = field(default_factory=time.time)
    engine: str = "unreal"

    def save(self, path: str = "") -> str:
        if not path:
            stem = os.path.splitext(os.path.basename(self.mesh))[0]
            path = os.path.join(default_job_dir(), "{}_{}.tfjob.json".format(stem, int(self.created)))
        with open(path, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, indent=2)
        return path

    @classmethod
    def load(cls, path: str) -> "PainterJob":
        with open(path, "r", encoding="utf-8") as f:
            d = json.load(f)
        d["assignments"] = [Assignment(**a) for a in d.get("assignments", [])]
        return cls(**d)


PAINTER_CANDIDATES = [
    r"C:\Program Files\Adobe\Adobe Substance 3D Painter\Adobe Substance 3D Painter.exe",
    r"C:\Program Files\Allegorithmic\Substance Painter\Substance Painter.exe",
    "/Applications/Adobe Substance 3D Painter.app/Contents/MacOS/Adobe Substance 3D Painter",
]


def find_painter(override: str = "") -> Optional[str]:
    if override and os.path.isfile(override):
        return override
    for p in PAINTER_CANDIDATES:
        if os.path.isfile(p):
            return p
    return shutil.which("Adobe Substance 3D Painter")


def launch_painter(job_path: str, painter_exe: str = "") -> bool:
    """Start Painter; the TrimForge Painter plugin picks the job up on startup
    via the TRIMFORGE_JOB environment variable (or watches the job folder)."""
    exe = find_painter(painter_exe)
    if not exe:
        return False
    env = dict(os.environ, TRIMFORGE_JOB=os.path.abspath(job_path))
    subprocess.Popen([exe], env=env)
    return True


def wait_for(job_path: str, timeout: float = 1800, poll: float = 2.0) -> PainterJob:
    t0 = time.time()
    while time.time() - t0 < timeout:
        j = PainterJob.load(job_path)
        if j.status in ("done", "failed"):
            return j
        time.sleep(poll)
    raise TimeoutError("Painter job did not finish: " + job_path)

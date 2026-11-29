"""Copy trimforge_core from the sibling TrimForge repo into vendor/ (one source of truth).
Replace with a git submodule once both repos are on GitHub:
  git submodule add https://github.com/Enki2112/TrimForge external/TrimForge
"""
import os
import shutil

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.normpath(os.path.join(HERE, "..", "TrimForge", "core", "trimforge_core"))
DST = os.path.join(HERE, "vendor", "trimforge_core")

if __name__ == "__main__":
    if not os.path.isdir(SRC):
        raise SystemExit("TrimForge repo not found next to this one: " + SRC)
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    print("synced", DST)

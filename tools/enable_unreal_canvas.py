"""Enable the four Canvas plugins in a UE 5.9 project using installed UE descriptors."""
import argparse
import json
import os
from pathlib import Path
import tempfile


PLUGINS = {
    "Unreal Canvas Bridge": {"unrealcanvasbridge"},
    "Unreal Canvas Graph": {"unrealcanvasgraph"},
    "Unreal Canvas Spatial Annotations": {"unrealcanvasspatialannotations", "canvasspatialannotations"},
    "Unreal MCP": {"modelcontextprotocol", "unrealmodelcontextprotocol", "unrealmcp"},
}


def norm(name):
    return "".join(c.lower() for c in name if c.isalnum())


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def enable(project, engine, check=False):
    version = read(engine / "Engine/Build/Build.version")
    if (version["MajorVersion"], version["MinorVersion"]) != (5, 9):
        raise ValueError("Select the UE 5.9 installation directory")
    if project.suffix.lower() != ".uproject":
        raise ValueError("Select the project's .uproject file")
    data = read(project)
    found = {label: set() for label in PLUGINS}
    for root in [engine / "Engine/Plugins", project.parent / "Plugins"]:
        for path in root.rglob("*.uplugin"):
            try:
                friendly = read(path).get("FriendlyName", "")
            except (UnicodeError, ValueError):
                friendly = ""
            for label, aliases in PLUGINS.items():
                if {norm(path.stem), norm(friendly)} & aliases:
                    found[label].add(path.stem)
    for label, ids in found.items():
        if len(ids) != 1:
            raise ValueError(f"{label}: expected one installed plugin ID, found {sorted(ids)}. Check the engine build and plugin installation.")
    entries = data.setdefault("Plugins", [])
    changed = False
    for label, ids in found.items():
        plugin_id, = ids
        matches = [v for v in entries if v["Name"].casefold() == plugin_id.casefold()]
        if len(matches) > 1:
            raise ValueError("Duplicate project entries for " + plugin_id)
        entry = matches[0] if matches else {"Name": plugin_id}
        enabled = entry.get("Enabled") is True
        print(f"{label} ({plugin_id}): {'enabled' if enabled else 'requires activation'}")
        if not enabled:
            if not matches:
                entries.append(entry)
            entry["Enabled"] = True
            changed = True
    if changed and not check:
        with tempfile.NamedTemporaryFile(dir=project.parent, delete=False) as tmp:
            temp = Path(tmp.name)
        try:
            temp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            os.replace(temp, project)
        finally:
            temp.unlink(missing_ok=True)
        print("Enabled in project descriptor. Restart Unreal Editor to load the plugins.")
    return 1 if check and changed else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--engine", type=Path, default=Path("C:/Program Files/Epic Games/UE_5.9"))
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    try:
        raise SystemExit(enable(args.project, args.engine, args.check))
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(2, str(exc) + "\n")

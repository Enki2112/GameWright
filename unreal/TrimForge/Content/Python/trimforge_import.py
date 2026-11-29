"""TrimForge import for Unreal (editor Python).

Reads <Project>/Saved/TrimForge/import_queue.json (written by TrimForge's Send to game project),
imports each pending asset into its /Game destination, builds a Material Instance from
/TrimForge/M_TrimForge_Master if present (BC / N / ORM parameters), and marks the entry done.

Run inside the editor (Tools > TrimForge > Import queue) or headless:
  UnrealEditor-Cmd.exe <Project>.uproject -run=pythonscript -script="trimforge_import.py"
"""
import json
import os

import unreal

MASTER = "/TrimForge/M_TrimForge_Master"


def _queue_path():
    return os.path.join(unreal.Paths.project_saved_dir(), "TrimForge", "import_queue.json")


def _task(src, dest, options=None):
    t = unreal.AssetImportTask()
    t.filename = src
    t.destination_path = dest
    t.automated = True
    t.replace_existing = True
    t.save = True
    if options:
        t.options = options
    return t


def _fbx_options():
    o = unreal.FbxImportUI()
    o.import_mesh = True
    o.import_materials = False
    o.import_textures = False
    o.import_as_skeletal = False
    o.static_mesh_import_data.combine_meshes = True
    o.static_mesh_import_data.auto_generate_collision = True
    o.static_mesh_import_data.import_uniform_scale = 1.0
    return o


def import_entry(entry, root):
    dest = entry["destination"]
    files = [os.path.join(root, f) for f in entry.get("files", [])]
    meshes = [f for f in files if f.lower().endswith((".fbx", ".obj", ".glb", ".gltf"))]
    texs = [f for f in files if f.lower().endswith((".png", ".tga", ".jpg", ".exr"))]
    tasks = [_task(f, dest + "/Textures") for f in texs] + [_task(f, dest, _fbx_options()) for f in meshes]
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks(tasks)
    imported = [p for t in tasks for p in (t.imported_object_paths or [])]
    textures = {}
    for p in imported:
        a = unreal.load_asset(p)
        if isinstance(a, unreal.Texture2D):
            n = a.get_name().upper()
            if n.endswith("_N"):
                a.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
            elif n.endswith(("_ORM", "_ID", "_R", "_M", "_AO", "_H")):
                a.set_editor_property("srgb", False)
                a.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_MASKS)
            textures[n.rsplit("_", 1)[-1]] = a
    master = unreal.load_asset(MASTER)
    mi = None
    if master:
        tools = unreal.AssetToolsHelpers.get_asset_tools()
        mi = tools.create_asset("MI_" + entry["asset"], dest, unreal.MaterialInstanceConstant,
                                unreal.MaterialInstanceConstantFactoryNew())
        mel = unreal.MaterialEditingLibrary
        mel.set_material_instance_parent(mi, master)
        for key, param in (("BC", "BaseColor"), ("N", "Normal"), ("ORM", "ORM")):
            if key in textures:
                mel.set_material_instance_texture_parameter_value(mi, param, textures[key])
        unreal.EditorAssetLibrary.save_loaded_asset(mi)
    for p in imported:
        a = unreal.load_asset(p)
        if isinstance(a, unreal.StaticMesh):
            if mi:
                a.set_material(0, mi)
            if entry.get("preset") in ("Modular Kit", "Background Prop", "Vehicle"):
                ns = a.get_editor_property("nanite_settings")
                ns.enabled = True
                a.set_editor_property("nanite_settings", ns)
            unreal.EditorAssetLibrary.save_loaded_asset(a)
    return imported


def run():
    q = _queue_path()
    if not os.path.isfile(q):
        unreal.log("[TrimForge] No import queue at " + q)
        return 0
    root = unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir())
    with open(q, "r", encoding="utf-8") as f:
        queue = json.load(f)
    done = 0
    for e in queue:
        if e.get("status") != "pending":
            continue
        try:
            import_entry(e, root)
            e["status"] = "done"
            done += 1
        except Exception as exc:  # report in the queue so the DCC side can show it
            e["status"] = "failed"
            e["message"] = str(exc)
            unreal.log_error("[TrimForge] {}: {}".format(e.get("asset"), exc))
    with open(q, "w", encoding="utf-8") as f:
        json.dump(queue, f, indent=2)
    unreal.log("[TrimForge] Imported {} asset(s)".format(done))
    return done


if __name__ == "__main__":
    run()

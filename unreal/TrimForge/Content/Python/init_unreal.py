"""Adds Tools > TrimForge menu entries and polls the import queue every few seconds while the editor runs."""
import os

import unreal

_LAST = {"mtime": 0.0, "acc": 0.0}


def _tick(dt):
    _LAST["acc"] += dt
    if _LAST["acc"] < 3.0:
        return
    _LAST["acc"] = 0.0
    q = os.path.join(unreal.Paths.project_saved_dir(), "TrimForge", "import_queue.json")
    if os.path.isfile(q) and os.path.getmtime(q) > _LAST["mtime"]:
        _LAST["mtime"] = os.path.getmtime(q)
        import trimforge_import
        if trimforge_import.run():
            _LAST["mtime"] = os.path.getmtime(q)


def _menu():
    menus = unreal.ToolMenus.get()
    tools = menus.find_menu("LevelEditor.MainMenu.Tools")
    if not tools:
        return
    sec = "TrimForge"
    tools.add_section(sec, "TrimForge")
    e = unreal.ToolMenuEntry(name="TrimForgeImport", type=unreal.MultiBlockType.MENU_ENTRY)
    e.set_label("TrimForge: Import queue")
    e.set_tool_tip("Import assets sent from Blender / 3ds Max with TrimForge")
    e.set_string_command(unreal.ToolMenuStringCommandType.PYTHON, "", "import trimforge_import; trimforge_import.run()")
    tools.add_menu_entry(sec, e)
    menus.refresh_all_widgets()


_menu()
unreal.register_slate_post_tick_callback(_tick)

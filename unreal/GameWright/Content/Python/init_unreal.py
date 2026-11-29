"""Tools > GameWright menu. Plans are read from <Project>/GameWright/*.plan.json
(point the GameWright CLI's --out there)."""
import unreal


def _menu():
    menus = unreal.ToolMenus.get()
    tools = menus.find_menu("LevelEditor.MainMenu.Tools")
    if not tools:
        return
    tools.add_section("GameWright", "GameWright")
    e = unreal.ToolMenuEntry(name="GameWrightBlockout", type=unreal.MultiBlockType.MENU_ENTRY)
    e.set_label("GameWright: Blockout approved plans")
    e.set_tool_tip("Build grey-box rooms from every approved plan in <Project>/GameWright")
    e.set_string_command(unreal.ToolMenuStringCommandType.PYTHON, "", "import gamewright_blockout as g; g.build_all()")
    tools.add_menu_entry("GameWright", e)
    menus.refresh_all_widgets()


_menu()

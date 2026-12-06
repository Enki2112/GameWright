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
    e.set_tool_tip("Build rooms, door openings, corridors and stairs from every approved plan in <Project>/GameWright "
                   "(needs the <level>.blockout.json the GameWright CLI writes next to each plan)")
    e.set_string_command(unreal.ToolMenuStringCommandType.PYTHON, "", "import gamewright_blockout as g; g.build_all()")
    tools.add_menu_entry("GameWright", e)
    e = unreal.ToolMenuEntry(name="GameWrightCheckNavMesh", type=unreal.MultiBlockType.MENU_ENTRY)
    e.set_label("GameWright: Check NavMesh")
    e.set_tool_tip("Find a path from each level's start room to every room on the built NavMesh and list the rooms the player cannot reach")
    e.set_string_command(unreal.ToolMenuStringCommandType.PYTHON, "", "import gamewright_blockout as g; g.check_navigation()")
    tools.add_menu_entry("GameWright", e)
    e = unreal.ToolMenuEntry(name="GameWrightPreview", type=unreal.MultiBlockType.MENU_ENTRY)
    e.set_label("GameWright: Preview blockouts in 3D")
    e.set_tool_tip("Look at every <level>.blockout.json in <Project>/GameWright in 3D in your browser (walls, doors, "
                   "stairs, NavMesh links, lights, VFX). Changes nothing in the level.")
    e.set_string_command(unreal.ToolMenuStringCommandType.PYTHON, "", "import gamewright_preview as g; g.preview()")
    tools.add_menu_entry("GameWright", e)
    for name, label, tip, cmd in (
            ("GameWrightDress", "GameWright: Dress approved plans",
             "Place the tagged assets from each <level>.dress.json (python -m gamewright dress <out> --catalog ...)",
             "import gamewright_stages as s; s.run('dress')"),
            ("GameWrightWire", "GameWright: Wire approved plans",
             "Place the mission, triggers, locked doors, spawners, pickups, checkpoints, music zones, SFX map and cutscene "
             "hooks from each <level>.wire.json (python -m gamewright wire <out>)",
             "import gamewright_stages as s; s.run('wire')"),
            ("GameWrightValidate", "GameWright: Validate approved plans",
             "Show each <level>.validate.json's findings, check its route on the NavMesh and place the playtest bot "
             "(python -m gamewright validate <out>); Play in Editor to run it",
             "import gamewright_stages as s; s.run('validate')"),
            ("GameWrightPublishConfig", "GameWright: Publish › Create publish.json",
             "Write <Project>/publish.json to fill in with your Steam, itch.io and Epic ids",
             "import gamewright_publish as p; p.create_config()"),
            ("GameWrightPublishCheck", "GameWright: Publish › Check",
             "Check the packaged build and show what would be uploaded. Uploads nothing.",
             "import gamewright_publish as p; p.check()"),
            ("GameWrightPublishTest", "GameWright: Publish › Package + publish to test",
             "Package (Shipping), check, and upload to the test destinations (Steam beta branch, itch.io test project, "
             "Epic unlabelled)", "import gamewright_publish as p; p.publish_test()"),
            ("GameWrightPublishLive", "GameWright: Publish › Go live…",
             "Package, check, and upload to the live destinations after you confirm",
             "import gamewright_publish as p; p.publish_live()")):
        e = unreal.ToolMenuEntry(name=name, type=unreal.MultiBlockType.MENU_ENTRY)
        e.set_label(label)
        e.set_tool_tip(tip)
        e.set_string_command(unreal.ToolMenuStringCommandType.PYTHON, "", cmd)
        tools.add_menu_entry("GameWright", e)
    menus.refresh_all_widgets()


_menu()

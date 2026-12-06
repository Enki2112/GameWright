# GameWright

From a game design document to a playable level in Unity or Unreal, in reviewed stages:

1. **Read** the GDD (Markdown) into an editable GameSpec, with **GDD lint** for anything missing.
2. **Systems**: scan the project for installed controllers / AI systems and suggest what to use.
3. **2D plan**: a top-down map, a side elevation and gameplay-metric checks. Nothing goes into 3D until you **approve** it.
4. **Blockout**, then 5. **Dress**, then 6. **Wire** (missions, triggers, music zones, UI, SFX), then 7. **Validate** with a playtest bot.

Companion to [TrimForge](https://github.com/Enki2112/TrimForge), which prepares the assets. It shares `trimforge_core` (vendored in `vendor/`, synced with `tools/sync_core.py`).

## Status
| Part | State |
|---|---|
| GameSpec, GDD reader, GDD lint, 2D planner (SVG map + elevation + checks), systems scan/suggest, CLI | Built, tested (pytest) |
| Unity package `com.enki.gamewright`: GameWright window (lint, systems, plans, approve), blockout with door openings, corridors, straight/switchback stairs, NavMesh bake + links + reachability, mood lighting, per-room post-process grades, reverb/ambience zones and VFX (ProBuilder meshes and AI Navigation when installed), `GameWrightRoom` markers | Compiles against Unity 6000.6 + ProBuilder (csc); **not yet run in the editor** |
| Unreal plugin `GameWright`: GameWright window and Room Kit tabs (C++ Slate), Tools > GameWright menu; blockout from approved plans (rooms, door openings, corridors, stairs, props, NavMesh, lights, VFX from `<level>.blockout.json`), post-process and audio volumes, Room Kit pieces, 3D preview, publish | Compiles against UE 5.8 (BuildPlugin); blockout (with post-process and audio volumes), Room Kit and preview run in a headless UE 5.8 editor; **tabs not yet looked at in the editor UI** |
| Asset import from TrimForge | Lives in TrimForge as **TrimForge Bridge** (`engine/` in the TrimForge repo); GameWright reads its data when present |
| Dress: role-tagged catalog (`dress_catalog.json` or TrimForge manifests), modular wall/floor tiling, prop swaps, clutter scatter, report; Unity and Unreal builders | Built, tested (pytest); Unreal Dress runs in a headless UE 5.8 editor; Unity compiles (csc) |
| Wire: missions (ordered objectives), triggers, locked doors with keys, spawners, pickups, checkpoints and autosave, music zones with crossfades, SFX bound to events, HUD, cutscene hooks; GameWright runtime components (Unity) and `GameWrightRuntime` module (Unreal) | Built, tested (pytest); Unreal Wire runs in a headless UE 5.8 editor (mission completes in order); Unity compiles (csc) |
| Validate stage | Spec only (docs/SPEC.md) |

## Try it
```
python -m gamewright docs/GDD_TEMPLATE.md --out "D:/Game Projects/MyGame/GameWright" --project "D:/Game Projects/MyUnityGame"
```
Open `out/research_station.plan.svg`. In Unity: Window > GameWright, browse to `out`, Approve, Blockout. In Unreal: point
`--out` at `<Project>/GameWright`, then Window > GameWright (or Tools > GameWright > GameWright window): Approve,
Blockout, Preview.

Video guide (2 min 9 s, narrated): [From approved plan to blockout](https://claude.ai/artifact/Kf5EhA9YbKbxXwGfkpXt6J).

Unity install: Package Manager > Add package from disk > `unity/com.enki.gamewright/package.json`.
Unreal install: unzip the prebuilt plugin (UE 5.8, Win64) into `<Project>/Plugins/GameWright`, or copy
`unreal/GameWright` there and let the editor compile it (C++ project and Visual Studio needed), enable it, restart.
The tabs are C++ (Slate); the building is the plugin's Python, so the Python Editor Script Plugin must stay enabled.

## Level templates and Room Kit
- **Templates** write a level's rooms into the GDD, so they go through lint, the 2D plan and approval like any level:
  `python -m gamewright template hub|linear|arena|loop|tower [--rooms 6] [--floors 3] [--seed 1] [--name X] [--into GDD.md]`.
  The web planner has the same templates under **Template**, with **Try another seed**.
- **Room Kit** (Window > GameWright Room Kit, in Unity and Unreal) drops one parametric piece: a room with doors per
  side, a straight or L-shaped corridor, a stair flight (straight or switchback), or an arena with pillars. Unity
  builds at the Scene view pivot (ProBuilder meshes when ProBuilder is installed); Unreal builds where the level
  viewport looks at the ground, in the World Outliner folder `GameWright/RoomKit`. Pieces are for sketching and skip
  the plan gate.

## Props and scale sheets
Video guide (2 min 42 s, narrated): [Props with real sizes](https://claude.ai/artifact/LEtDcdLDjYhz3zEhp12Wrc).

- List props in the GDD under `## Props`, one per bullet with a real size, role, placement and rooms:
  `- Supply chest: 1.4 x 0.7 x 0.9 m, low cover, [[Lobby]] x3, concept: concept/supply_chest.png`. Lint checks the size
  against room ceilings and floors and against cover and step heights.
- The CLI writes `props/<prop>.spec.json` (the prop's size of record, shared with asset tools) and places grey-box
  proxies in the blockout, clear of doors, stairs and walkways. Measured sizes written back to a spec file win over
  the GDD, with a note.
- `python -m gamewright scale-sheet <out>/props` draws a scale sheet per prop (front, side and top at true scale next
  to a 1.72 m figure, the door, step and cover heights, with the concept beside it), the concept with a size strip,
  and a lineup of every prop. See `.claude/skills/gamewright-props`.

## Dress (stage 5)
List your kit in a `dress_catalog.json` (or give TrimForge Bridge manifests a `"gamewright": {"role": ...}`):
```json
{"assets": [
  {"id": "SM_Wall_2m", "role": "wall", "size": [2, 0.2, 3], "unity": "Assets/Kit/SM_Wall_2m.prefab", "unreal": "/Game/Kit/SM_Wall_2m"},
  {"id": "SM_Floor_2m", "role": "floor", "size": [2, 2, 0.2]},
  {"id": "SM_Crate", "role": "prop:supply_crate"},
  {"id": "SM_Bucket", "role": "clutter", "size": [0.4, 0.4, 0.5], "kinds": ["room"]}],
 "clutter": {"per_m2": 0.04, "max_per_room": 8}}
```
Roles: `wall`, `floor`, `lintel` (falls back to `wall`), `stair`, `prop:<prop id>`, `clutter`. Then
`python -m gamewright dress <out> --catalog <dress_catalog.json | folder>` writes `<level>.dress.json` and a
`<level>.dress.md` report, and the **Dress** button (Unity window, Unreal GameWright tab) places the assets. Each asset
is fitted to its box, so pivots do not matter. At yaw 0 an asset faces plan north (Unity +Z); set `yaw_offset` for
assets authored another way. Anything without a tagged asset keeps its blockout box and is listed in the report.
Replaced boxes stop rendering but keep collision, so NavMesh and gameplay still work.

## Wire (stage 6)
`python -m gamewright wire <out> [--level id]` reads the approved plan, blockout and GDD and writes `<level>.wire.json`:
the mission's objectives in order, a trigger for each (enter a room, reach the exit, pick up, interact, talk, defeat),
locked doors for key items whose notes say "opens X", spawners from the enemies placed in the GDD (`[[Room]] x2`),
pickups, checkpoints (start, `checkpoint` tag, autosave after each objective), music zones from room moods, SFX bound
to events, the HUD screens and cutscene hooks. Anything the GDD does not say is listed under `notes`, not invented.
The **Wire** button (Unity window, Unreal GameWright tab) places GameWright's own runtime pieces, which need no
controller or AI plugin: the player is any player-controlled pawn (or a GameObject tagged `Player`). Use your own
assets by name: `Audio/music_<zone>` and `sfx_<id>` clips, and a prefab or Blueprint named after the actor id
(`station_guard` or `BP_StationGuard`); otherwise placeholders are used and listed.

## Web plan editor
`web/gamewright_planner.html` runs the GDD reader, lint, systems pick and 2D planner in the browser (a JS port of
`gamewright/`, kept in step with the Python on `docs/GDD_TEMPLATE.md`). Drag rooms, watch the checks update, approve,
then copy `<level>.plan.json` into your output folder for Blockout. Rebuild it with `python web/build.py` after editing
`web/src/`.

## Publish
One click to check a finished build and upload it to Steam (beta branch), itch.io and Epic. Going live needs confirmation. See [docs/PUBLISH.md](docs/PUBLISH.md).

---
name: gamewright-dress-wire-validate
description: Run and change GameWright stages 5-7 - Dress (swap blockout boxes for role-tagged assets, wall/floor tiling, clutter), Wire (mission objectives, triggers, locked doors and keys, spawners, pickups, checkpoints, music zones, SFX map, HUD, cutscene hooks) and Validate (route played on the room graph, soft-lock and reachability checks, per-platform budgets, NavMesh playtest bot in Unity and Unreal). Use when dressing a GameWright level, wiring its mission, checking a level can be finished, reading a validate or playtest report, or changing gamewright/dress.py, wire.py, validate.py or their engine builders.
---

# GameWright stages 5-7: Dress, Wire, Validate

Repo `D:\Game Projects\GameWright` (`Enki2112/GameWright`). Read `CLAUDE.md` first; stage 4 is the
`gamewright-blockout` skill and prop sizes are `gamewright-props`.

## Order and data
```
approved <level>.plan.json -> blockout.json -> dress.json -> wire.json -> validate.json (+ .md) -> playtest.json
```
Each stage reads the files before it. A stage whose input changed afterwards is flagged stale by Validate
(`data.wire_stale`, `data.dress_stale`): re-run it. Re-runs merge and keep items marked `locked`.

## 1. Dress
`python -m gamewright dress <out> --catalog <dress_catalog.json | folder>`
- Only role-tagged assets are used (`role` in the catalog, or `"gamewright": {"role": ...}` in a TrimForge Bridge
  manifest). Untagged assets are listed, never guessed. Parts with no asset keep their blockout box.
- Engine: **Dress** button (Unity window, Unreal GameWright tab). One undo removes it.

## 2. Wire
`python -m gamewright wire <out>` builds the mission from the GDD objectives: triggers per objective, locks with the key
that opens them, spawners for combat objectives, pickups, checkpoints, music zones, SFX map, HUD and cutscene hooks.
- Engine: **Wire** button. The runtime (`GameWrightMission`, `GameWrightTrigger`, locks, spawners) is engine-neutral;
  the player is whatever carries `GameWrightPlayer` (Unity) or the `Player` tag (Unreal).
- Objectives catch up when they start: items already held, or the player already inside the trigger, complete them.
- Lock doors: Unity carves the NavMesh at runtime (Wire's root is excluded from the bake); Unreal's lock blocks movement
  only and leaves the static NavMesh open.

## 3. Validate
`python -m gamewright validate <out> [--level id]` exits 1 when the level cannot be finished. Check ids:
`nav.*` (start, narrow openings, unreachable rooms), `place.*` (triggers, pickups, spawns), `mission.*` (key missing,
locked out, unreachable, one-way, too few objectives), `budget.*` (per platform from the GDD; override with `budgets.json`).
The `.validate.md` report gives each problem with a fix. The route has one entry per objective, with legs through rooms.

Engine **Validate** button: shows the findings, path-finds every route leg on the NavMesh, and places
`GameWright Playtest Bot` at the player start. Press Play: the bot walks each leg, takes/interacts/defeats, waits for the
mission to move on, and writes `<level>.playtest.json` (passed, seconds, metres, log). A goal on or beside a prop counts
as reached when the path ends within 2.5 m of it. Defeat is scripted (the bot removes spawned actors).

## Headless Unreal check (no editor UI)
`UnrealEditor.exe <proj>.uproject -ExecCmds="py <script>.py" -unattended -nullrhi -nosplash -nosound -log=X.log`
keeps the editor ticking (`-ExecutePythonScript` quits right after the script). Start PIE from a slate post-tick
callback with `LevelEditorSubsystem.editor_request_begin_play()`. A headless editor has no editor-world NavMesh, so the
editor-side check reports "no NavMesh"; PIE builds one asynchronously and the bot waits for it.

## Verify before calling it done
- `python -m pytest -q tests` (set `GAMEWRIGHT_AI_NAVIGATION_DLL` for the Unity compile with NavMesh code).
- Rebuild the UE plugin (RunUAT BuildPlugin), copy Binaries + uplugin + Content/Python into a test project, run the bot.
- Run it in the real Unity editor and record a playtest video at milestones.

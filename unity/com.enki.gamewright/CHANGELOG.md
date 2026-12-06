# Changelog

## 0.2.0
- Dress: places tagged assets from `<level>.dress.json` over the blockout; one undo restores the boxes.
- Wire: mission, triggers, locked doors, spawners, pickups, checkpoints, music zones, SFX map, HUD and cutscene hooks
  from `<level>.wire.json`, with GameWright's runtime components (no controller or AI plugin needed).
- Validate: findings from `<level>.validate.json`, the route checked on the baked NavMesh, and a playtest bot that
  runs the mission in Play mode and writes `<level>.playtest.json`.
- Atmosphere: per-room post-process grades and reverb/ambience zones.
- A collect objective counts items picked up early, and a reach objective completes if the player is already there.
- Wire's markers and locked doors stay out of NavMesh bakes; locked doors carve the NavMesh at runtime.
- Window: stage buttons on their own row, a stage line that follows the furthest stage, per-project settings,
  full help text.

## 0.1.0
- GameWright window: GDD lint, systems, 2D plans, approve, blockout (rooms, doors, corridors, stairs, NavMesh and links,
  mood lighting, VFX), 3D preview, Room Kit, publish.

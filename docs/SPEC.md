# Game Configurator spec

(Moved from TrimForge docs/HANDOFF.md; this repo is the source of truth now.)

## Unity / Unreal: TrimForge Game Configurator

### 4.1 Asset intake (both engines)
- **Unity package** (`com.enki.trimforge`, Unity 2022.3+ / 6, Built-in/URP/HDRP): `AssetPostprocessor` reads
  `<Asset>.trimforge.json` (written by `core/engine_send.py`): model scale factor 1, no unit conversion surprises,
  materials created for the detected pipeline (BC, N with OpenGL, ORM split → Mask Map for HDRP / metallic-smoothness for URP+Built-in),
  normal maps set to Normal type, ORM/ID sRGB off, colliders from preset (box/convex/mesh), prefab generated, asset labels.
- **Unreal plugin** (UE 5.8, editor Python + small C++ module for UI): polls `Saved/TrimForge/import_queue.json`,
  imports with `AssetImportTask` into `/Game/<folder>/<Asset>`, creates Material Instances from a TrimForge master material
  (BC, N DirectX, ORM), Nanite toggle by preset, simple collision, marks queue entries done. Headless:
  `UnrealEditor-Cmd.exe <uproject> -run=pythonscript -script=trimforge_import.py`.

### 4.2 Stages (each produces editable data; re-running keeps hand edits)
1. **Read** GDD/markdown/docs + concept images → `GameSpec` (JSON/ScriptableObject/DataAsset): levels, zones, missions + objectives, characters + abilities, enemies, items, music zones, UI screens, SFX events. Unstated items are flagged, never invented.
2. **Tag assets** in the project folder: role (kit wall/floor/door/window/stairs, cover, prop, pickup, enemy, hero prop, VFX, audio) + **skills** from a library: Health, Damageable, Destructible, Interactable, Pickup, Door, Ladder, Climbable, Cover, VehicleSeat, LootDrop, AudioEmitter, Checkpoint. Confirm in a table.
3. **Plan in 2D first (hard gate: nothing is placed in 3D until the 2D plan is approved).** From the level text + concept art, render:
   - a **top-down map** (SVG/PNG + editable data) at real scale with a 1 m / 10 m grid: rooms, walls, doors, critical path, side paths, chokepoints, cover, sightlines, spawns, pickups, checkpoints, mission objectives in order, trigger volumes, music/ambience zones, enemy patrols, and a legend;
   - **side elevations** per area for verticality (floors, stairs, jumps, mantles, drops) against the gameplay metrics;
   - an optional **concept overlay** to compare the layout with the reference art;
   - a **flow graph** of the mission beats.
   Checks run on the 2D plan before approval: path length/time, dead ends, unreachable objectives, door/corridor widths vs the capsule, jump/mantle heights. The user edits on the map (drag rooms, move doors and triggers, redraw paths). The approved plan drives Blockout; 2D and 3D stay in sync on re-runs.
4. **Blockout** at gameplay metrics (capsule, step, jump, mantle, cover heights, door widths from the TrimForge profile) and playtest.
5. **Dress**: replace blockout with tagged assets via the modular grid + scatter rules.
6. **Wire**: missions as a data-driven state machine (objectives, conditions, rewards), triggers, checkpoints, spawners, navmesh, music/ambience zones with crossfades, SFX event map, menu/settings/pause/splash screens from templates, save/load hooks.
7. **Validate**: mission completable, no soft-locks, navmesh covers objectives, triggers reachable, perf/memory budgets; report with fixes.

### 4.3 Controller & AI system selection (scan + smart suggestions)
- **Built and tested in core**: `core/trimforge_core/systems.py`.
  - `scan(project)` detects installed systems by folder, .asmdef/.uplugin, package id, enabled .uproject plugins and C# namespaces (case-insensitive), with the evidence it matched.
  - `needs_from_text(gdd)` extracts needs: third/first person, shooter, melee, fighting, stealth, climbing, swimming, animals/riding, vehicles, multiplayer, quests, dialogue, inventory, survival, squad/crowd/wildlife/companion AI.
  - `suggest(needs, installed, engine)` ranks controllers, AI and frameworks: installed systems first, then coverage, preferring his own ATPC. Each result lists what it covers and what it doesn't.
  - Users extend the catalog with `<project>/trimforge_systems.json`.
- **Catalog now**:
  - Unity: ATPC, Invector, Opsive UCC, Malbers (Animal and Human controllers), Game Creator 2, FS (Fantacode), FPS Engine, UFE2, Starter Assets; Emerald AI, Blaze AI, Behavior Designer.
  - Unreal: Game Animation Sample (motion matching), ALS-Refactored, Lyra, GAS, StateTree + Smart Objects, Mass AI.
- **To build in the engine plugins**: a "Systems" step after Read:
  - the scan results shown as cards (installed / not installed, evidence);
  - the ranked suggestions with a one-line why and the gaps (e.g. "Invector: no riding. Pair with Malbers for the horse");
  - the user picks one player controller, one or more AI systems and optional frameworks;
  - picks are saved in the GameSpec.
- **Combinations and conflicts**: warn about known conflicts (two player controllers driving one character, duplicate health systems). Offer bridging adapters (health/damage, interaction, inventory events) so the chosen systems talk to each other, and to his kits.
- **Adapters per system**:
  - spawn player and AI prefabs;
  - map the skills (Health, Damageable, Interactable, Pickup, Door, Ladder, Cover, VehicleSeat) to each system's own components;
  - route mission events to it.
  - His kits plug in as optional skills: XWA, ForceField Pro, quicksand, healing-factor, grunge, portal.
- **Not installed but suggested**: show the Asset Store / Fab page name and what it would add. Never auto-purchase or auto-download.

### 4.4 Integrations
- Player/AI controller adapters: ATPC (his own, default in Unity), Invector, Opsive UCC, Malbers, Game Creator 2, FS, FPS Engine, Emerald AI 2026, Blaze AI; his kits (XWA, ForceField Pro, quicksand, healing-factor, grunge) as optional skills.
- AI steps (reading the GDD, interpreting concept art, layout proposals) run through the Anthropic API with the user's key, or through Claude Code itself; every AI output is shown for approval before it changes the scene.

### 4.5 Open questions to ask Rodney before building
- Engine order: Unity first (ATPC), Unreal first (ALLOSTASIS on 5.8), or both together?
- Default Unity render pipeline(s) and Unity version.
- Which controller(s) the configurator should wire by default.
- Should the configurator ship as a separate product from TrimForge (e.g. "TrimForge Configurator" / a new name)?


## Improvement plan (agreed 2026-11-29)
**Priorities**
1. Two products, one slice at a time: ship TrimForge (DCC) first; the Game Configurator is a separate repo
   (`TrimForge-Configurator`). Configurator first slice: one indoor mission level, Unity + ATPC + one AI system, end to end.
2. One-click **Make game-ready** (orient → Mesh Doctor → size → texel → rebake → names → send to engine) with preview,
   driven by the active preset.
3. Golden test assets (10–20 real models: Tripo, scan, fused building, weapon, character) + GitHub Actions running
   headless Blender with render/report diffs.
4. Authored trims first (from the .sbsar library or a curated trim set); patch extraction only as fallback.
5. Configurator playtest bot: navmesh agent walks the critical path after blockout and after dressing, triggers every
   objective, records video; reports soft-locks.

**Standards**
6. Engine-native systems: Unreal PCG, World Partition, StateTree, Common UI; Unity Splines, ProBuilder, NavMesh, UI Toolkit.
7. GDD template + GDD lint; GameSpec as versioned, human-readable YAML/JSON that survives re-runs and hand edits.
8. Provenance and licence per asset in the manifest; warn before shipping restricted assets.
9. Per-platform budgets (tris, texture memory, draw calls) for PC / console / mobile / WebGL, checked at send and level validation.
10. Accessibility defaults in generated UI: subtitles, remapping, colour-blind-safe palettes, scalable text.

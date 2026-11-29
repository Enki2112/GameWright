# Handoff (2026-11-29)

## Built here
- `configurator/`: GameSpec (JSON/YAML, ids, `locked` merge), GDD reader (template + free-form), GDD lint,
  2D planner (room graph layout, corridors, stairs, critical path through mission objectives, checks for
  reachability, ceilings, tight rooms, dead ends, door/corridor width vs capsule, pacing), SVG top-down map +
  side elevation, CLI, systems scan/suggest via trimforge_core.
- `unity/com.enki.trimforge`: manifest-driven importer, materials per pipeline, ORM repack, colliders, prefabs,
  `TrimForgeAssetInfo`, Configurator window (lint, systems, plans, approve), room blockout from approved plans.
- `unreal/TrimForge`: import-queue importer (meshes, textures, MI from `/TrimForge/M_TrimForge_Master`, Nanite by preset),
  Tools menu and auto-poll.
- 7 pytest tests pass. The C# and Unreal Python are unverified.

## First tasks for Claude Code
1. Compile the Unity package in Unity 6 / 2022.3 (URP, HDRP, Built-in). Fix it. Test with assets sent from TrimForge.
2. Install the Unreal plugin in a UE 5.8 project. Create `M_TrimForge_Master` (BaseColor, Normal, ORM params). Test the import queue.
3. Blockout pass 2: doors and corridors (ProBuilder/CSG in Unity; Geometry Script or modeling tools in UE), stairs between floors, NavMesh bake.
4. Interactive 2D plan editor (Unity UI Toolkit window and/or a web page): drag rooms, move doors and triggers, then Approve.
5. Then Dress → Wire → Validate per docs/SPEC.md. First slice: one indoor mission level, Unity + ATPC + one AI system.
6. Ask Rodney the open questions in docs/SPEC.md before choosing engine order and default controllers.

## Kickoff prompt
> Open D:\Game Projects\TrimForge-Configurator (next to D:\Game Projects\TrimForge). Read CLAUDE.md, docs/HANDOFF.md
> and docs/SPEC.md. Run the tests. Ask me the open questions. Then do the first tasks in order, verifying in my real
> Unity and Unreal editors, and push to a new private repo Enki2112/TrimForge-Configurator.

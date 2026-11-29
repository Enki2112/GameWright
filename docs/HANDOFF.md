# Handoff (2026-11-29)

## Built here
- `gamewright/`: GameSpec (JSON/YAML, ids, `locked` merge), GDD reader (template + free-form), GDD lint,
  2D planner (room graph layout, corridors, stairs, critical path through mission objectives, checks for
  reachability, ceilings, tight rooms, dead ends, door/corridor width vs capsule, pacing), SVG top-down map +
  side elevation, CLI, systems scan/suggest via trimforge_core.
- `unity/com.enki.gamewright`: GameWright window (lint, systems, plans, approve), room blockout from approved plans.
- `unreal/GameWright`: Tools > GameWright > Blockout (all approved plans in <Project>/GameWright).
- Asset import from TrimForge moved to the TrimForge repo as **TrimForge Bridge** (`engine/unity`, `engine/unreal`).
- 7 pytest tests pass. The C# and Unreal Python are unverified.

## First tasks for Claude Code
1. Compile `com.enki.gamewright` in Unity 6 / 2022.3 (URP, HDRP, Built-in); fix; run Blockout from the sample plan.
2. Install `unreal/GameWright` in a UE 5.8 project; run Blockout. (TrimForge Bridge is verified from the TrimForge repo.)
3. Blockout pass 2: doors and corridors (ProBuilder/CSG in Unity; Geometry Script or modeling tools in UE), stairs between floors, NavMesh bake.
4. Interactive 2D plan editor (Unity UI Toolkit window and/or a web page): drag rooms, move doors and triggers, then Approve.
5. Then Dress → Wire → Validate per docs/SPEC.md. First slice: one indoor mission level, Unity + ATPC + one AI system.
6. Ask Rodney the open questions in docs/SPEC.md before choosing engine order and default controllers.

## Kickoff prompt
> Open D:\Game Projects\GameWright (next to D:\Game Projects\TrimForge). Read CLAUDE.md, docs/HANDOFF.md
> and docs/SPEC.md. Run the tests. Ask me the open questions. Then do the first tasks in order, verifying in my real
> Unity and Unreal editors, and push to a new private repo Enki2112/GameWright.

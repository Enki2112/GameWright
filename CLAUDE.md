# GameWright: notes for Claude Code

Owner: Rodney (Enki2112), Windows. Unity (his controller ATPC; also Invector, Opsive, Malbers, GC2, FS, FPS Engine,
Emerald AI 2026, Blaze AI in his assets) and Unreal Engine 5.8 (ALLOSTASIS). Read docs/HANDOFF.md, then docs/SPEC.md.

Rules
- Stages are gates: GDD lint → systems → 2D plan (must be approved) → blockout → dress → wire → validate. Each stage writes
  editable data; re-runs merge and never overwrite items marked `locked`.
- Never invent missing design facts: flag them (lint) and ask.
- Prefer engine-native systems (Unity Splines/ProBuilder/NavMesh/UI Toolkit; UE PCG/World Partition/StateTree/Common UI).
- Python logic in `gamewright/` stays engine-agnostic and tested; engine code is thin.
- Shared code comes from TrimForge's `core/trimforge_core` (`python tools/sync_core.py`), later a git submodule.
- Verify in the real editors before calling a stage done; record a playtest video at milestones.

Skills
- `.claude/skills/gamewright-blockout`: stage 4 end to end (templates, blockout, stairs, NavMesh + links, lighting/VFX, checks).
- `.claude/skills/gamewright-props`: prop sizes (GDD `## Props`, `props/<id>.spec.json`, blockout proxies, scale sheets).
- `.claude/skills/gamewright-dress-wire-validate`: stages 5-7 (tagged dressing, mission wiring, route checks, playtest bot).

Commands
- `python -m pytest -q tests`
- `python -m gamewright <GDD.md> --out <dir> [--project <unity/unreal>] [--engine unity|unreal]`
- `python -m gamewright scale-sheet <out>/props [--image concept.png] [--front]` (prop scale sheets, concept size strips, lineup)
- `python -m gamewright template <hub|linear|arena|loop|tower> [--into <GDD.md>]` (procedural level layouts)
- `python -m gamewright dress|wire|validate <out> [--level id]` (stages 5-7 data; validate exits 1 when the level cannot be finished)
- `python web/build.py` after editing `web/src/` (the browser planner mirrors `gamewright/`; tests check parity)
- `tests/test_unity_csharp.py` compiles the Unity package against an installed Unity 6 (set `GAMEWRIGHT_PROBUILDER_DLL`
  and `GAMEWRIGHT_AI_NAVIGATION_DLL` to include the ProBuilder and NavMesh assemblies) and runs the Room Kit geometry checks; it still has to be run in the real editor.

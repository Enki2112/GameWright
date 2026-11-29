# TrimForge Game Configurator: notes for Claude Code

Owner: Rodney (Enki2112), Windows. Unity (his controller ATPC; also Invector, Opsive, Malbers, GC2, FS, FPS Engine,
Emerald AI 2026, Blaze AI in his assets) and Unreal Engine 5.8 (ALLOSTASIS). Read docs/HANDOFF.md, then docs/SPEC.md.

Rules
- Stages are gates: GDD lint → systems → 2D plan (must be approved) → blockout → dress → wire → validate. Each stage writes
  editable data; re-runs merge and never overwrite items marked `locked`.
- Never invent missing design facts: flag them (lint) and ask.
- Prefer engine-native systems (Unity Splines/ProBuilder/NavMesh/UI Toolkit; UE PCG/World Partition/StateTree/Common UI).
- Python logic in `configurator/` stays engine-agnostic and tested; engine code is thin.
- Shared code comes from TrimForge's `core/trimforge_core` (`python tools/sync_core.py`), later a git submodule.
- Verify in the real editors before calling a stage done; record a playtest video at milestones.

Commands
- `python -m pytest -q tests`
- `python -m configurator <GDD.md> --out <dir> [--project <unity/unreal>] [--engine unity|unreal]`

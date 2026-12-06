---
name: gamewright-blockout
description: Build and verify a GameWright blockout in Unity or Unreal from an approved 2D plan - procedural level templates, rooms with door openings, corridors, straight or switchback stairs, NavMesh bake, NavMesh links for doors and stairs, reachability checks, and mood-based lighting and VFX. Use for GameWright stage 4 (Blockout), for generating level layouts from templates, for the Room Kit (Unity and Unreal), or when changing any of these systems.
---

# GameWright blockout (stage 4)

This is the working procedure for GameWright's Blockout stage in `D:\Game Projects\GameWright` (repo `Enki2112/GameWright`).
It extends the `gamewright-level-build` skill's stage 4; read the repo's `CLAUDE.md` and `docs/HANDOFF.md` first.

## How it fits together
One source of truth, two thin engine builders:

```
GDD.md --(CLI: read, lint, plan)--> <level>.plan.json --(approve)--> <level>.blockout.json --> Unity / Unreal build it
                                     (web planner edits)              written by gamewright/blockout.py
```

- Geometry, stairs, NavMesh data, links, lighting and VFX are all decided in Python (`gamewright/blockout.py`,
  `gamewright/atmosphere.py`) and written into `<level>.blockout.json`. Engines only place what it describes.
- Every engine build first checks the plan is **approved** and that `blockout.json` was made from **this version of
  the plan** (signature of rooms + door/corridor widths). If either fails it stops and says to re-run the CLI.
- Change behaviour in Python first, with tests; then update the engine builders. The web planner (`web/src/core.js`)
  mirrors the Python reader/lint/planner/templates and a parity test keeps them identical.

## Gates (never skip)
1. GDD lint has zero errors (`python -m gamewright <GDD.md> --out <Project>/GameWright`).
2. The 2D plan is reviewed and **approved** (web planner, Unity GameWright window, or `"approved": true`).
   Re-running the CLI keeps locked room positions and metrics; approval survives only if the plan is unchanged.
3. Only then build the blockout in the engine.

## Making a level layout
- **From the GDD:** rooms under `### Level:` (see `docs/GDD_TEMPLATE.md`).
- **From a template:** `python -m gamewright template hub|linear|arena|loop|tower [--rooms N] [--floors N] [--seed N]
  [--name X] [--scale F] [--into GDD.md]`, or **Template** in the web planner (**Try another seed** rerolls).
  Templates write ordinary GDD rooms, so lint and plan checks apply. Every template x seed passes lint, plan and
  blockout without errors (tests/test_templates.py); keep it that way when adding templates.
- **Sketch pieces:** Window > GameWright Room Kit drops a room with doors, a straight or L corridor, straight or
  switchback stairs, or a pillared arena. Unity: at the Scene view pivot (`RoomKitWindow.cs`). Unreal: where the level
  viewport looks at the ground, in folder `GameWright/RoomKit/<Piece>_<n>` (C++ tab `SRoomKitPanel`, geometry in
  `Content/Python/gamewright_roomkit.py`, a port of the Unity RoomKit with north = +X, east = +Y; keep both in step,
  tests/test_unreal_roomkit.py mirrors tests/csharp/RoomKitCheck.cs). These skip the plan gate on purpose; never
  present them as an approved level.

## What the blockout builds
| Part | Rule |
|---|---|
| Rooms | Floor slab; walls (0.2 m) centred on the boundary, split around 1.2 x 2.2 m door openings with lintels; outdoor rooms get only a floor |
| Corridors | Floor + side walls per segment; outer wall runs past a corner, inner wall stops short |
| Stairs | 18 cm max risers, 28 cm treads, inside the lower room against the long wall with fewer doors, bottom at the door end. Too short for a straight flight -> **switchback**: half flight, half landing, half flight back. Too small for either -> warning with the size needed (rounded up). Upper floors are laid out over their stair room; the floor above gets openings over flights and landing; lower-room walls stop under it |
| Doors | Trigger volume per opening (for the Wire stage) |
| Props | Grey-box proxies at real size from the GDD's `## Props` / `props/<id>.spec.json`, clear of doors, stairs and walkways; what does not fit is a warning. See the `gamewright-props` skill |
| NavMesh | Agent = plan capsule (radius 0.42, height 1.92, step 0.45, slope 45). Unity: NavMeshSurface bake (needs `com.unity.ai.navigation`), saved as `NavMesh-Blockout_<level>.asset` beside the scene. Unreal: NavMeshBoundsVolume + RecastNavMesh agent + `RebuildNavigation` |
| NavMesh links | One two-way link per door opening and per stair flight (Unity NavMeshLink, Unreal NavLinkProxy) |
| Reachability | Unity: start room -> every room, **on foot first, then with links**; a room only reachable through links means a doorway/corridor/stair is too tight for the agent. Unreal: Tools > GameWright: Check NavMesh after the background build |
| Lighting | Mood per room from plan facts only (kind, tags, music zone name; reason recorded): neutral, safe, tension, combat, boss, outdoor. Ceiling light grid sized to the room, one shadow caster per room, kept under any floor above and off stair flights; corridor lights; sun + sky for outdoor levels; ambient from the dominant mood (Unity Built-in/URP) |
| Post-process | One grade per room by mood (exposure, saturation, contrast, tint, vignette, bloom, grain; `atmosphere.POST`), a 1 m blend at the room's walls, plus a global grade from the dominant mood. Unity URP/HDRP: local Volume + box trigger, profiles in `Assets/GameWright/Volumes/<level>` (set by reflection; Built-in is skipped). Unreal: PostProcessVolume per room (override flags on) and one unbound |
| Audio zones | Per room and corridor segment: reverb preset by kind and size (outdoor Plain, stairwell StoneCorridor, corridor Hallway, arena Arena, else Room / Stoneroom / Auditorium / Hangar by volume), ambience bed `amb_<mood>`, the room's music zone. Unity: AudioReverbZone + box trigger, AudioSource when a clip named `amb_<mood>` exists. Unreal: AudioVolume with `/Game/GameWright/Audio/Reverb_<Preset>` and an AmbientSound for `amb_<mood>` when they exist (missing ones are listed in the log) |
| VFX | Spawn glow (start), beacon (goal), numbered objective markers, checkpoint glow, secret sparkle, dust (tension), embers (combat/boss), ground fog (boss), wind dust (outdoor). Unity: configured ParticleSystems. Unreal: NiagaraActor using `/Game/GameWright/VFX/NS_<Kind>` if it exists, else a labelled placeholder (listed in the log) |

ProBuilder (Unity) is optional: with `com.unity.probuilder` 5.x every part is an editable ProBuilder mesh, otherwise cubes.

## Running it
- Unity: Window > GameWright, choose the output folder, Approve, **Blockout**. Read the Console summary:
  parts, door openings, stair flights, lights/VFX, NavMesh agent, rooms reachable on foot vs with links.
- Unreal: put the plugin in `<Project>/Plugins` (prebuilt zip, or source compiled by the editor), Window >
  **GameWright** (C++ tab `SGameWrightPanel`: lint, systems, plans with Open / Approve / Blockout / Preview, Check
  NavMesh, Publish), or Tools > **GameWright: Blockout approved plans**. Wait for navigation to build, then **Check
  NavMesh**. Rebuilding asks before replacing actors; one undo. The tabs only call the plugin's Python
  (`gamewright_blockout.build(plan)`, `gamewright_preview.preview(plan=...)`, `gamewright_roomkit.build(...)`).
- Compile check for the Unreal module: `RunUAT BuildPlugin -Plugin=<repo>/unreal/GameWright/GameWright.uplugin
  -Package=<short path> -TargetPlatforms=Win64` (keep the package path short; long paths fail the build).

## Verify before calling the stage done
- [ ] `python -m pytest -q tests` passes (set `TMP`/`TEMP` and `--basetemp` to another drive if C: is full).
- [ ] `tests/test_unity_csharp.py` compiles the Unity package against the installed Unity 6; set
      `GAMEWRIGHT_PROBUILDER_DLL` and `GAMEWRIGHT_AI_NAVIGATION_DLL` to include the optional assemblies.
- [ ] No blockout warnings (stairs that do not fit, rooms not over their stairs).
- [ ] In the real editor: every room reachable **on foot**; if only with links, widen the opening or use a smaller agent.
- [ ] Walk the critical path in play mode; capture a short clip (milestone videos per `CLAUDE.md`).
- [ ] Report: gate status, what was built, NavMesh results, lighting moods (and why), VFX placeholders still
      needing Niagara systems / final particle materials, what was verified in the editor vs only generated.

## Known limits (say them, do not hide them)
- Unity HDRP: lights use HDRP units but sky/exposure need a Volume; particles need an HDRP material.
- Unreal: spawning a NavMeshBoundsVolume from Python may leave it without a brush on some versions (resize once by
  hand); RecastNavMesh property names vary by version (logged); no engine VFX ships, so Niagara systems are placeholders.
- The Unreal Python API is tested against a stand-in module; turn on Python Developer Mode in a project to get
  `Intermediate/PythonStub/unreal.py` and check the calls against the real engine.
- Mood never comes from guesses: a room with no tags or music zone is `neutral`. Add music zones or tags to the GDD
  to change it.

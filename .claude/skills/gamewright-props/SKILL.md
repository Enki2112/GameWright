---
name: gamewright-props
description: Give GameWright props, environmental props and objects real-world sizes - the GDD '## Props' section, <prop>.spec.json size-spec files, grey-box proxies placed in the blockout, and scale sheets that put concept reference images next to a 1.72 m figure, the door, step and cover heights. Use when adding size specs to concept reference images, sizing props for a level, preparing props for image-to-3D or DCC modelling, writing measured sizes back after import, or changing gamewright/props.py or gamewright/scale_sheet.py.
---

# GameWright props: sizes, spec files and scale sheets

Working procedure for props in `D:\Game Projects\GameWright` (repo `Enki2112/GameWright`). Read the repo's `CLAUDE.md`
first; blockout details are in the `gamewright-blockout` skill.

## One size, one file, every tool
```
GDD '## Props'  --CLI-->  <out>/props/<prop>.spec.json  --> blockout proxies (<level>.blockout.json, kind "prop")
                                   ^        |            --> scale sheets (python -m gamewright scale-sheet)
                 measured size     |        v
   DCC / engine import QA ---------+   concept, image-to-3D and modelling skills read size_m, role, pivot
```
The spec file is the single place a prop's size lives. Asset skills read it instead of guessing, and write a measured
size back into it. Never take a size from a picture, and never let an image model draw dimension text.

## 1. Write the props in the GDD
One bullet per prop under `## Props` (also read under "Furniture", "Objects", "Set dressing"):

```
- Server rack: 0.6 x 1.0 x 2.0 m, full cover, against wall, [[Server Hall]] x8, concept: concept/props/server_rack.png
- Supply chest: 140 x 70 x 90 cm, low cover, [[Lobby]] x3, [[Server Hall]] x2
- Generator: 3 x 2 x 2.4 m, blocker, centre, [[Generator Room]]
```
- Size is **W x D x H** in m or cm: width along the wall/front, depth front to back, height.
- Role: `low cover`, `full cover`, `cover` (low if 1.3 m or less, else full), `walkable`, `interactable`, `blocker`,
  `decor`; default `prop`.
- Where: `against wall`, `corner`, `centre`. Default: cover and blockers on the open floor, everything else on a wall.
- Rooms: `[[Room]] x N` (rooms from `## Levels`). Optional `concept: path.png`.

No size = lint warning and the prop is not placed (nothing is invented). Lint also flags: unknown rooms, taller than
the room's ceiling, footprint bigger than the room, low cover outside 0.8-1.3 m, full cover under the 1.92 m capsule,
walkable props above the 0.45 m step. The browser planner reads and lints the same syntax (parity test).

## 2. Run the CLI
`python -m gamewright <GDD.md> --out <Project>/GameWright` writes `props/<id>.spec.json` (schema
`gamewright.asset_spec/1`):

| Field | Meaning |
|---|---|
| `size_m` | [W, D, H] metres; `units` "m", `tolerance_m` (default 0.02) |
| `authority` | where the size came from: `gdd`, `user`, `measured`, `inferred`, `unknown` |
| `pivot` | `base_center` (engines and DCC exports must match) |
| `role`, `place`, `rooms` | from the GDD |
| `collision` | `box` |
| `concept`, `scale_sheet` | image paths (the scale-sheet command fills `scale_sheet`) |
| `locked` | true = re-runs never touch the file |

Re-runs: GDD fields update; a file with authority `measured` or `user` keeps its size, and a file with `locked: true`
is left alone. When the GDD disagrees beyond the tolerance, the CLI prints a note (also in `gdd_lint.md`) and builds
with the spec file. Any other field a tool adds is kept.

## 3. Blockout proxies
`<level>.blockout.json` gets one box per placed prop (kind `prop`, with `prop`, `role`, `facing`) and a `props` summary
(`wanted` / `placed`). Placement rules: wall props stand with their back to a wall, width along it; floor props keep a
capsule-wide walkway all round; nothing goes within 1.2 m in front of a door or 1 m round a flight; a prop is kept
only if every door and stair foot in the room can still reach each other for the capsule (radius 0.42 m) without
walling off more than 1 m2 of floor. What does not fit is a warning ("placed 4 of 6"), never squeezed in. Unity and
Unreal build them with the `prop` material; the Blockout Preview tints them by role (Props layer).

## 4. Scale sheets (the "size specs on concept images")
`python -m gamewright scale-sheet <Project>/GameWright/props [--image concept.png] [--front] [--out folder]`
- `<id>.scale_sheet.png`: front, side and top drawn from the numbers at one true scale, with the 1.72 m figure, the
  1.2 x 2.2 m door, step 0.45 m, low-cover band 0.8-1.3 m, capsule 1.92 m / 0.84 m wide, dimension lines, and the
  concept beside it labelled **not to scale**.
- `<id>.concept_sized.png`: the concept, background removed, with a size strip (W x D x H, role, authority,
  tolerance, true-scale silhouette next to the figure). Use this as the reference to hand to people.
- `props_lineup.png`: every prop side by side with the figure.
- `--front` (or `"concept_view": "front"`) only for a straight front orthographic view: it is fitted to the front box
  and the sheet flags a width-to-height ratio more than 10 % off the spec. 3/4 views are never stretched.

Keep scale sheets and concept_sized images **out of image-to-3D inputs**: figures, rulers and text get modelled.
Feed converters the clean concept only.

## 5. Asset skills hand-off
- Concept / reference packs (`generate-image-to-3d-prop-pack`, `image-reference-workflow`): if a GameWright spec file
  exists, its `size_m`, `role`, `pivot` and `tolerance_m` are the dimensions of record; put the spec path in the pack
  manifest; make scale reviews with `scale-sheet`, not with an image model.
- After modelling or import (Blender, Unity, Unreal, `asset-import-qa`): measure the real bounds with the base-centre
  pivot, write them to `size_m`, set `authority` to `measured`, re-run the CLI and the scale sheets, and fix the GDD
  if the CLI reports a mismatch. A difference beyond `tolerance_m` is a finding, not a silent rescale.

## Verify
- [ ] `python -m pytest -q tests` (tests/test_props.py: parsing, lint, placement clearances, spec round trip, sheets).
- [ ] `python web/build.py` after changing `web/src/` (planner parity, preview samples include the template props).
- [ ] Lint has no prop errors; blockout has no "placed k of n" warnings you did not expect.
- [ ] Open the scale sheets; check the concept matches the role (a "low cover" crate should sit in the green band).
- [ ] In the engine: proxies stand on the floor with the expected facing; NavMesh still reaches every room.

## Known limits
- Proxies are boxes; rotation is in 90-degree steps (`facing`), sizes already swapped for E/W walls.
- Placement spreads props out (farthest point from doors and other props); it does not make rows or clusters yet.
- Background removal assumes a plain backdrop that touches the image edge (or real alpha).

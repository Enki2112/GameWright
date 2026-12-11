# Research-station supply crate in Unreal Canvas

This authoring kit describes a reusable native Toolbox graph and supplies its reference and GameWright catalog entry. These JSON files are inputs to GameWright. Author and save the native graph using the target editor's Canvas Toolbox.

## Author the reusable graph in UE 5.9

1. Open the Unreal Canvas tab, enable its fal provider and verify the provider health check. In Toolbox create a graph named GameWright Supply Crate. Expose an image input. Import supply_crate.png as the reference image.
2. Add the compatible image-to-mesh generator offered by this installation. Select fal Tripo P2 Image to 3D if present. Connect the image input to the generator image pin and expose its mesh result. Inspect the graph inputs to confirm the isolated crate image is bound. Save a reusable copy in Toolbox. Reopen the saved copy and check that the reference is replaceable.
3. Run once. Record the model and request ID. Inspect the result through Open Viewer. Import to Content Browser as a Static Mesh at /Game/GameWright/Generated/SM_SupplyCrate. A previously downloaded GLB can be imported to exercise Dress without another paid generation. Confirm its upright orientation, shape and materials before dressing.
4. From the checkout run `python -m gamewright docs/GDD_TEMPLATE.md --out work/station`. In GameWright review and approve the plan and build the research-station blockout. From the checkout run `python -m gamewright dress work/station --catalog unreal/GameWright/Resources/LevelForge/SupplyCrate`. This sample catalog dresses the crate role only.
5. In a disposable map containing that blockout, click Dress. In Unreal's Python console run the following with the actual absolute plan path. The check reads scene actors, compares their mesh identity, bounds and centre against the plan, and fails on duplicate, missing or unexpected crate placements.

```python
import gamewright_check_crate
gamewright_check_crate.check(r"D:/Game Projects/GameWright/work/station/research_station.plan.json")
```

Repeat Dress and the check. The stock fixture specifies three crates in the lobby and two in the server hall. Use Undo and inspect the proxies and walkable routes before saving the test map.

Epic reference: https://dev.epicgames.com/documentation/en-us/unreal-engine/unreal-canvas-in-unreal-engine

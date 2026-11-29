# One-click publishing

GameWright checks a finished build and uploads it to **Steam**, **itch.io** and the **Epic Games Store**.

- **Unity:** Window › GameWright › Publish (Check · Publish to test · Go live…).
- **Unreal:** Tools › GameWright › Publish.
- **Command line:**
  - `python -m gamewright publish --init` writes `publish.json`;
  - `python -m gamewright publish --dry-run` checks and shows the commands;
  - `python -m gamewright publish` uploads to the test destinations;
  - `python -m gamewright publish --live` uploads live (asks you to type "live").

## What one click does
1. **Build** (optional) every platform in `publish.json`. Unity uses BuildPipeline; Unreal uses BuildCookRun (Shipping), archived to `Builds/`.
2. **Check** before anything is uploaded:
   - version set; build folders present with a launcher;
   - debug symbols and engine backup folders left out (`*.pdb`, `*_BurstDebugInformation_DoNotShip`, `*_BackUpThisFolder_ButDontShipItWithYourGame`, logs);
   - store ids filled in; tools installed;
   - no secrets inside `publish.json`;
   - the test itch.io target differs from the live one.
3. **Upload** to each enabled store:

   | Store | Test (default) | Live (after confirming) |
   |---|---|---|
   | Steam | `steamcmd +run_app_build` with a generated `app_build_<appid>.vdf`, set live on `test_branch` (e.g. `beta`) | set live on `live_branch` if given. Steam never lets a script set the **default** branch live: do that in Steamworks › App Admin › Builds |
   | itch.io | `butler push` to `test_target` (use a restricted/draft project) | `butler push` to `live_target` |
   | Epic | BuildPatchTool `UploadBinary` (not labelled) | `UploadBinary`, then `LabelBinary` with `live_label` (needs `sandbox_id`) |

4. **Record** each upload in `publish_log.json`. The same version isn't uploaded to the same destination twice unless you pass `--force`.

## One-time setup
- **Steam:**
  - Create a dedicated build account with only the upload/publish permissions.
  - Install steamcmd and run `steamcmd +login <account> +quit` once to pass Steam Guard.
  - Set `STEAM_BUILD_USER` to the account name.
  - Create the beta branch in Steamworks.
- **itch.io:** install butler, then `butler login`, or set `BUTLER_API_KEY`.
- **Epic:** download BuildPatchTool from the Epic Developer Portal; set `EPIC_CLIENT_SECRET` (the name is configurable).
- Keep `publish.json` free of passwords and keys. Commit it; don't commit `publish_log.json` if you don't want history in git.

## Not covered
- **Consoles** (PlayStation, Xbox, Nintendo): they need the platform holders' own submission tools under NDA. See the `console-porting` skill and the Port Check task.
- **GOG, Microsoft Store (PC), mobile stores:** add them as further stores in `gamewright/publish.py` following the same check → plan → run → log pattern.

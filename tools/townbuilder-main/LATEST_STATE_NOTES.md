# TownBuilder Main — Latest state notes

As of 2026-12-18; included version **1.5.1**. Sidebar: **TownBuilder**.

**Status:** Preserved 0.5.6 generator with 1.5.1 wrapper/export-path hotfix; end-to-end validation incomplete.

## Purpose

Generates a simplified geographic town scene and prepares the Blender → FBX → ksEditor → KN5 → metres-corrected Assetto Corsa install workflow.

## Latest recorded changes

- 1.5.1 addresses Windows long paths in corrected-ZIP packaging, including UNC/already-prefixed paths. Non-Windows handling is unchanged.
- 1.5's startup adapter avoids restricted Blender startup context. Do not run the original standalone script and the installed Main add-on simultaneously.
- The frozen generator remains 0.5.6; the nine-tool distribution does not change its geometry, data acquisition or exporter code.

## Install and use

- Install this numbered ZIP directly, enable Main, restart Blender after updating. Save a .blend backup first.
- Use the ORIGINAL generated town scene and metre-scale geometry. Save work before export.
- Prepare AC Source Package → open that package's source/town.fbx in ksEditor → inspect materials/scale/spawn → save KN5 to THAT package's required path → Build Metres-Corrected Install ZIP.
- Do not manually rescale the intermediate FBX/KN5. Use a newly generated corrected track ZIP in Content Manager; test Practice with one car and no AI.

## Known issues and limits

- No universal/global data-coverage guarantee; source availability varies. Imagery resolution and complete valid coverage are different things.
- Water remains unresolved. General bridge reconstruction is approximate; limited historical special cases are not a universal bridge fix.
- Buildings, vegetation and materials are simplified; no photogrammetry, guaranteed scenery collision, working traffic, AI race setup or complete sidewalks/kerbs.
- Each generated map needs actual scale, spawn, physics, material, collision and drive checks. External ksEditor/Content Manager long-path limits are not fixed by this hotfix.

## Validation evidence

Historical 1.5.1 record: 11 isolated Windows-path/POSIX-filesystem ZIP tests with mocked KN5 repair. Earlier 1.5 startup record: 13 isolated/mocked tests. User previously reported successful generation at two coordinate sets, but complete 0.5.6 bake/FBX/KN5/game validation is not established. These tests were not rerun as Blender tests for this packaging release.

## Distribution and provenance

Install `01_TownBuilder_Main_1.5.1.zip` directly; do not extract the inner ZIP. Only the outer master ZIP needs extraction.

Source record: `ashleyoddi847-ydcwm/assetto-corsa-tools/townbuilder-master:v8`. Original Python source is unchanged; this distribution adds latest-state documentation and removes only the diagnostic snapshot files listed in the root manifest. Installer ZIP hashes therefore differ from historical originals.

Historical instructions/validation inside the add-on are source records, not evidence of new testing. Current filenames, status and limits above take precedence over older release wording. No new Blender/Windows/ksEditor/Assetto Corsa runtime test is claimed.

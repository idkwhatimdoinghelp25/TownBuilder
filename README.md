# TownBuilder

a townbuilder for Assetto Corsa, bit rough plz help

## Nine-tool preview distribution

**Download the master ZIP from [Releases](https://github.com/idkwhatimdoinghelp25/TownBuilder/releases). Extract that ZIP once. Install the numbered ZIPs inside it directly in Blender—do not extract those inner ZIPs.**

This distribution brings the original seven-tool **Master V8 / Main 1.5.1** together with **Quick Resize 0.1.1** and **Road Markings 0.2.2**. It is nine installable tools total (Main plus eight companions), matching the nine TownBuilder-related Blender sidebar tabs. It is a packaging/documentation release, not nine new software versions. The original W&B master and every Python source file remain unchanged.

> **Preview/test status:** Several add-ons have only synthetic or mocked validation. **Road Markings is known to produce overlapping/offset zebras and is NOT a finished paint tool.** It is included for completeness, not automatically enabled or approved. No new in-Blender or Assetto Corsa validation is claimed by publishing this repository.

| Installer / source and notes | Included version | Status |
|---|---|---|
| [01 TownBuilder Main](tools/townbuilder-main/LATEST_STATE_NOTES.md) | 1.5.1 | Preserved 0.5.6 generator with 1.5.1 wrapper/export-path hotfix; end-to-end validation incomplete. |
| [02 Street Sign Tool / Streetside](tools/street-sign-tool/LATEST_STATE_NOTES.md) | 0.2.2 | Whole-map validation build; visual review and PC testing required. |
| [03 STOP / GIVE WAY Tool](tools/stop-give-way/LATEST_STATE_NOTES.md) | 0.1.4 | Coverage-fix PC-validation candidate; position fitting is unchanged. |
| [04 Traffic Light Tool](tools/traffic-lights/LATEST_STATE_NOTES.md) | 0.1.0 | Static traffic-light set placement; PC-validation candidate, not a working signal system. |
| [05 Named Buildings Gap Filler / Named Places](tools/named-places/LATEST_STATE_NOTES.md) | 0.2 TEST | Experimental additive gap-building preview with explicit batch export approval. |
| [06 Missing Buildings Name Fill](tools/missing-buildings/LATEST_STATE_NOTES.md) | 0.3.0 PREVIEW | Generic name-first placeholder PREVIEW; no export-approval integration. |
| [07 Tree Fix](tools/tree-fix/LATEST_STATE_NOTES.md) | 0.2 SCENE TEST | Current-scene simplification/batching TEST; replaces the older wrong-workflow FBX postprocessor. |
| [08 Quick Resize](tools/quick-resize/LATEST_STATE_NOTES.md) | 0.1.1 TEST | Standalone matching-assembly resize TEST, newly included in this expanded distribution. |
| [09 Road Markings](tools/road-markings/LATEST_STATE_NOTES.md) | 0.2.2 PREVIEW TEST | KNOWN BAD VISUAL OUTPUT / EXPERIMENTAL. Included for completeness, not recommended as finished or accurate road paint. |


## Install: one extraction only

1. Save a backup copy of your `.blend` and finish any active tool session. In particular, Keep or Restore a Quick Resize session before disabling/updating that add-on.
2. Download `TownBuilder_Master_1.5.1_Nine_Tools_PREVIEW.zip` from the GitHub release.
3. Extract **only that outer ZIP**. The nine numbered files in its top folder are each complete Blender add-on installers.
4. Blender → **Edit → Preferences → Add-ons → Install from Disk**: select the relevant numbered ZIP, without extracting it. Repeat for the tools you actually want; all nine are optional except Main for generating towns. This is not a single all-add-ons installer.
5. When updating, replace the same existing add-on module, not a second renamed copy. Restart Blender after updates so cached helper modules do not mix. Confirm the panel's version.
6. Open the original generated town in Object Mode. Installation does not mean previews have been reviewed or accepted. Follow each tool's `LATEST_STATE_NOTES.md`.

Most tools declare Blender **4.2+**. Quick Resize declares **3.6+**. Prior user screenshots show Blender **5.2.2 LTS**, but declaration/screenshots do not establish that every function works on every version.

### Where to find the notes and source

- Every installable ZIP contains `<addon_module>/LATEST_STATE_NOTES.md`.
- The master ZIP also has `Tool_Info/<tool-name>/LATEST_STATE_NOTES.md` for all nine tools, plus the available detailed source instructions under `reference/`.
- This repository has browsable source and notes under [`tools/`](tools/), plus the installable ZIPs under [`installers/`](installers/).
- [`docs/WORKFLOW.md`](docs/WORKFLOW.md): safe whole-project workflow and export boundaries.
- [`docs/KNOWN_ISSUES.md`](docs/KNOWN_ISSUES.md): unresolved problems and test limitations.
- [`docs/COREWEAVE_SOURCE_INDEX.md`](docs/COREWEAVE_SOURCE_INDEX.md): reviewed artifact versions and what was included versus retained as historical/reference material.
- [`docs/HISTORICAL_HELPERS.md`](docs/HISTORICAL_HELPERS.md): older diagnostics and recovery tools that are not extra members of these nine.
- [`docs/ATTRIBUTION_AND_LICENSING.md`](docs/ATTRIBUTION_AND_LICENSING.md): source-data attribution and licensing boundaries.
- [`docs/BUILD_VALIDATION.json`](docs/BUILD_VALIDATION.json): checks performed for this distribution; historical test counts are labelled as historical in the tool notes.

## Normal Assetto Corsa export route

**Original generated scene → inspect/review supported tool previews → explicitly approve where the tool supports export → Prepare AC Source Package → open its `source/town.fbx` in ksEditor → inspect materials, orientation, scale and spawn → save KN5 at that package's required path → Build Metres-Corrected Install ZIP → test the new track in Content Manager.**

Do not manually rescale the intermediate FBX/KN5. Do not mix one package's FBX with another package's KN5 path. **Missing Buildings Name Fill 0.3.0 has no export-approval integration**; seeing a preview does not mean it is exported. Never approve Road Markings merely because generation completed.

## Reporting a problem

Include the tool and displayed version, Blender version, what button was clicked, the exact error, and the relevant compact summary/report. For visual placement issues include a close-up and that tool's JSON report; a popup alone rarely explains source association or road geometry. Remove credentials, personal paths and unrelated information before posting public issues.

No game/editor binaries, map caches, imagery, credentials or personal `.blend` files are bundled. This publication does not select a new blanket software licence or grant rights to third-party data. Review the attribution notes before sharing generated tracks.
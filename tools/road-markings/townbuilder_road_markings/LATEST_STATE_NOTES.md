# Road Markings — Latest state notes

As of 2026-12-18; included version **0.2.2 PREVIEW TEST**. Sidebar: **Road Markings**.

**Status:** KNOWN BAD VISUAL OUTPUT / EXPERIMENTAL. Included for completeness, not recommended as finished or accurate road paint.

## Purpose

Estimates supported STOP/GIVE WAY road lines, explicitly mapped zebras and optional inferred roundabout-entry give-way lines on the generated road mesh.

## Latest recorded changes

- 0.2.2 addresses a reproduced missing-source_node candidate-schema crash, reloads helper modules on enable, and adds detailed failure tracebacks.
- Deleted previews remain deleted: missing references are forgotten; old collections are not searched, adopted, reconstructed or restored. A new explicit scan creates new output.
- User's 2026-12-03 screenshot confirmed TEST 0.2.2 still generated unacceptable overlapping/offset zebra stripes. The earlier crash hotfix did NOT fix paint quality.
- Subsequent investigation reproduced two nearby mapped zebra nodes generating overlapping 3 m-long crossings. A local draft overlap guard passed 10 new regressions (78 total local checks), but was NOT packaged/published, NOT checked against the user's JSON report and is NOT included here. This distribution preserves the published 0.2.2 code.

## Install and use

- Optional installation only; enabling this add-on does not require using or accepting its output.
- Save a separate .blend copy; N → Road Markings → Scan Scene & Build Preview. No town rebuild or old-preview restoration is required.
- Treat the result as an untrusted visual preview. Use Deny rather than approving visibly wrong paint; never export solely because a test count passed.
- For diagnosis, send the ROAD_MARKINGS_REPORT_*.json named in the panel. It records fitted/skipped features, source audit and helper versions/tracebacks on failure.

## Known issues and limits

- Unresolved duplicate/overlapping zebra placement and broader visual correctness. Exact cause of every screenshot artifact has not been confirmed from the user's scene/report.
- No aerial paint extraction, double/centre/edge lines, turn arrows, STOP text, painted islands or circulating roundabout lane markings.
- OSM positions/dimensions and connected-junction setbacks are estimates, not surveyed paint, complete coverage or standards certification.
- Requires original metre-scale/untransformed supported road mesh; bridges/tunnels unsupported. Existing third-party/forgotten paint is not automatically deduplicated.
- Accept explicitly links reviewed output into the export collection. Preview remains outside export; Deny hides/retains it. No automatic object deletion.

## Validation evidence

Published 0.2.2 record: 68 local synthetic/mocked checks. Separate unpublished overlap-guard draft: 78 local checks. Neither establishes a real Blender/Windows/Assetto Corsa run or visually correct output. User feedback overrides any implication that automated checks made this tool good enough.

## Distribution and provenance

Install `09_Road_Markings_0.2.2_PREVIEW_TEST.zip` directly; do not extract the inner ZIP. Only the outer master ZIP needs extraction.

Source record: `ashleyoddi847-ydcwm/assetto-corsa-tools/townbuilder-road-markings-preview:v3`. Original Python source is unchanged; this distribution adds latest-state documentation and removes only the diagnostic snapshot files listed in the root manifest. Installer ZIP hashes therefore differ from historical originals.

Historical instructions/validation inside the add-on are source records, not evidence of new testing. Current filenames, status and limits above take precedence over older release wording. No new Blender/Windows/ksEditor/Assetto Corsa runtime test is claimed.

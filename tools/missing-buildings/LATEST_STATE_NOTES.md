# Missing Buildings Name Fill — Latest state notes

As of 2026-12-18; included version **0.3.0 PREVIEW**. Sidebar: **Missing Buildings**.

**Status:** Generic name-first placeholder PREVIEW; no export-approval integration.

## Purpose

Places an estimated generic house under supported building-type names that have no existing house, without moving the names or reconstructing architecture.

## Latest recorded changes

- Uses active Named Places markers at their current positions, or saved-coordinate OSM premises fallback if no supported active marker collection exists.
- Starts with an estimated 8×10 m shell, 3 m high by default, with smaller centered alternatives for constrained gaps.
- Existing/hidden preview houses are checked to avoid duplicates. Several names may share one new generic shell.
- Copy Small Summary provides capped diagnostics instead of requiring an enormous report.

## Install and use

- N → Missing Buildings; check header 0.3.0 — Name Fill.
- Fill Names With Placeholder Houses; inspect amber MBA_PREVIEW geometry outside the original export hierarchy.
- Copy Small Summary for diagnosis. Do not assume these preview houses are included in a Main export.

## Known issues and limits

- No automatic Master integration or export approval. Render-disabled/outside-export previews are intentional.
- Not an unnamed-footprint filler, name editor or reconstruction of real-world geometry. Outdoor/non-premises/ambiguous names may be skipped.
- Road clearance uses tested samples rather than every polygon intersection; actual edited scenes remain unvalidated.
- Existing scene geometry is protected; unfit names are review cases, not permission to force overlapping houses.

## Validation evidence

Historical record: 98 deterministic/static/simulated-Blender tests passed across five arbitrary origins. Actual Blender, user-scene roads/terrain, live source acquisition for this release and export/game behavior are unverified.

## Distribution and provenance

Install `06_Missing_Buildings_Name_Fill_0.3.0_PREVIEW.zip` directly; do not extract the inner ZIP. Only the outer master ZIP needs extraction.

Source record: `ashleyoddi847-ydcwm/assetto-corsa-tools/townbuilder-missing-buildings-additive-preview:v2`. Original Python source is unchanged; this distribution adds latest-state documentation and removes only the diagnostic snapshot files listed in the root manifest. Installer ZIP hashes therefore differ from historical originals.

Historical instructions/validation inside the add-on are source records, not evidence of new testing. Current filenames, status and limits above take precedence over older release wording. No new Blender/Windows/ksEditor/Assetto Corsa runtime test is claimed.

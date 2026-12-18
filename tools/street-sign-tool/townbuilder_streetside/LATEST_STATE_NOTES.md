# Street Sign Tool / Streetside — Latest state notes

As of 2026-12-18; included version **0.2.2**. Sidebar: **Streetside**.

**Status:** Whole-map validation build; visual review and PC testing required.

## Purpose

Creates editable street-name furniture and supported static control/light scenery from saved map coordinates and mapped evidence.

## Latest recorded changes

- Clusters name blades into multi-blade junction posts and suppresses nearby repeated same-name/same-axis blades (default 80 m).
- Checks generated road/building footprints, conservative assembly radius and verge clearance. Bounded 20 m placement search skips unsafe candidates.
- Works from persisted scene metadata after reopening. Partial control-download warnings do not establish an absence of real controls.
- Temporarily disables current-screen Relationship Lines overlays to reduce visual clutter; this is a reversible viewport setting, not geometry deletion.

## Install and use

- Open the original generated map; N → Streetside → Build Signs & Lights — Whole Map.
- Inspect poles, blade orientation, road/house clearance and density. Review the report and any placement adjustments.
- Approve Preview for Existing AC Export only after review. Recheck after manual changes or Quick Resize.

## Known issues and limits

- Default dimensions and placement are estimates, not surveyed furniture or Australian standards certification.
- Not general collision detection against every tree/fence/custom mesh. XY/yaw changes do not automatically re-snap height.
- May overlap in FUNCTION with the dedicated STOP/GIVE WAY and Traffic Lights tools. Inspect for duplicate legacy furniture before approving multiple tools.
- Does not repair a public-data-service outage or implement functional traffic.

## Validation evidence

Historical record: 67 synthetic/mocked tests passed. No independently completed real Blender, actual-town placement, FBX/ksEditor/KN5 or drive test is established.

## Distribution and provenance

Install `02_Street_Sign_Tool_0.2.2.zip` directly; do not extract the inner ZIP. Only the outer master ZIP needs extraction.

Source record: `ashleyoddi847-ydcwm/assetto-corsa-tools/townbuilder-streetside-validation:v3`. Original Python source is unchanged; this distribution adds latest-state documentation and removes only the diagnostic snapshot files listed in the root manifest. Installer ZIP hashes therefore differ from historical originals.

Historical instructions/validation inside the add-on are source records, not evidence of new testing. Current filenames, status and limits above take precedence over older release wording. No new Blender/Windows/ksEditor/Assetto Corsa runtime test is claimed.

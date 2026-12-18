# STOP / GIVE WAY Tool — Latest state notes

As of 2026-12-18; included version **0.1.4**. Sidebar: **STOP Give Way**.

**Status:** Coverage-fix PC-validation candidate; position fitting is unchanged.

## Purpose

Builds supported mapped STOP and GIVE WAY signs as static editable scenery across the saved map.

## Latest recorded changes

- Recognizes text traffic_sign=stop/give_way, directional variants and supported semicolon-separated forms as well as prior supported sign forms.
- Uses bounded official OSM map requests with Overpass fallback; acquisition runs off the UI thread. Complete download does not imply complete real-world mapping.
- Existing full map caches can be reclassified; old narrow point-only queries may not contain the newly recognized evidence.

## Install and use

- N → STOP Give Way → BUILD WHOLE MAP — STOP / GIVE WAY on the existing generated town, Object Mode.
- Inspect ground contact, AU-left verge, sign face direction and road/house clearance. Review SGW_REPORT text in Blender.
- Review and explicitly approve the preview for the existing AC exporter; do not regenerate the town just to install this tool.

## Known issues and limits

- Only STOP/GIVE WAY sign evidence is supported. This is not road paint or functional driving rules.
- Unmapped controls remain absent; ambiguous directions and unsafe supported placements may be skipped.
- Check for legacy Streetside duplicates. A missing/failed download is not proof there are no signs.

## Validation evidence

Historical record: 116 deterministic/mocked/static tests passed, with inherited live source acquisition and archived-payload reclassification evidence. Actual Blender, FBX, KN5 and game behavior remain unverified.

## Distribution and provenance

Install `03_Stop_Give_Way_Tool_0.1.4.zip` directly; do not extract the inner ZIP. Only the outer master ZIP needs extraction.

Source record: `ashleyoddi847-ydcwm/assetto-corsa-tools/townbuilder-stop-give-way-validation:v4`. Original Python source is unchanged; this distribution adds latest-state documentation and removes only the diagnostic snapshot files listed in the root manifest. Installer ZIP hashes therefore differ from historical originals.

Historical instructions/validation inside the add-on are source records, not evidence of new testing. Current filenames, status and limits above take precedence over older release wording. No new Blender/Windows/ksEditor/Assetto Corsa runtime test is claimed.

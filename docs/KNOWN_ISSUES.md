# Known issues and validation boundaries

As of 2026-12-18. This is a nine-tool packaging/documentation preview, not a new engine or a claim that all tools work well.

## Road Markings 0.2.2: unresolved, visibly bad output

User screenshots on 2026-12-03 confirmed overlapping/offset zebra stripes while the panel explicitly displayed TEST 0.2.2. Do not dismiss this as an old-version installation. The missing-`source_node` runtime fix did not repair placement quality.

Code investigation reproduced nearby separate mapped zebra nodes generating overlapping crossings: zebra candidates did not participate in duplicate checks. A separate local draft introduced identical-footprint suppression and withheld ambiguous overlapping footprints; ten new synthetic tests passed alongside the previous 68. That draft was **not published, not checked against the user's actual JSON report, and is not included**. This distribution contains the published 0.2.2 Python source unchanged.

The exact origin of every screenshot stripe has not been confirmed. Existing paint and candidate geometry need the actual report/scene evidence; no general visual fix is claimed. Do not approve/export bad paint. New scans must not depend on restoring deleted previews.

## Main/generator

- Water is not fixed. Bridge logic is not general surveyed reconstruction.
- Geography/imagery coverage and public service availability vary; a larger image size does not create higher source detail.
- Buildings/vegetation/materials are simplified; no complete sidewalks/kerbs, working traffic, AI race setup or universal collision guarantee.
- The Windows path hotfix affects TownBuilder corrected-ZIP handling, not every external tool.
- Complete current-engine Blender bake → FBX → ksEditor → KN5 → drive validation is not independently established. An older foundation's successful drive is not proof for the current nine-tool set.

## Interactions and preview boundaries

- Streetside may overlap dedicated STOP/GIVE WAY and Traffic Light output. Inspect actual furniture before approving multiple generators.
- Named Places Gap Filler and Missing Buildings Name Fill serve different roles. The latter has no export approval. Avoid accidental duplicate batches.
- Quick Resize can invalidate furniture review. Its captured Restore baseline is lost on disable; Keep or Restore first. It cannot individually scale joined Tree Fix batches.
- Tree Fix preserves off-scene archives for Restore and may consume memory/time. Do not purge archives if restoration is required.
- Visibility is not export inclusion. Preview/approval rules are per tool, not one global approval button.

## What the tests mean

Historical counts in each `LATEST_STATE_NOTES.md` come from stored validation records. They are not freshly rerun Blender tests. Pure Python, API doubles, source replays, static metadata checks and sampled real geometry comparisons cover different things. A high test count is not visual accuracy or game compatibility.

This publication checks archive integrity, exactly nine installable add-on layouts, literal Blender metadata, source parsing and unchanged Python source hashes, plus notes/checksum presence. No Blender, Windows, ksEditor, KN5 conversion or Assetto Corsa gameplay is executed by that packaging validation.
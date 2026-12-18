# Tree Fix — Latest state notes

As of 2026-12-18; included version **0.2 SCENE TEST**. Sidebar: **Tree Fix**.

**Status:** Current-scene simplification/batching TEST; replaces the older wrong-workflow FBX postprocessor.

## Purpose

Visibly simplifies supported source-tree geometry and batches it in the original town scene while retaining source placements and a Restore route.

## Latest recorded changes

- Optimize Trees IN THIS SCENE is the correct workflow; this is not an FBX file picker.
- Recognizes the current 432-vertex/848-triangle, two-material tree topology; reduces to 128 triangles per tree and batches by materials/200 m cells.
- Original trees and optimized output are retained in off-scene archives rather than deleted.

## Install and use

- Save As a separate .blend; use the ORIGINAL generated town scene, not a tidy/export/imported-FBX diagnostic scene.
- N → Tree Fix → Optimize Trees IN THIS SCENE; inspect the visible result, save, then use normal Prepare AC Source Package and ksEditor.
- Restore Original Trees before editing individual source trees or regenerating. Resize originals BEFORE Tree Fix if individual resizing is needed.

## Known issues and limits

- Changes tree silhouettes and recomputes normals; not a guarantee of identical shading or reduced .blend size.
- Only supported topology/transforms/data are accepted. Edited, shared, linked, animated or otherwise unsupported trees can be refused.
- Do not purge, rename or move retained archives if Restore is needed. Batching can take minutes and substantial memory.
- Does not approve companion previews or fix missing textures, unrelated meshes or all ksEditor crashes.

## Validation evidence

Historical record: 13 geometry/mocked-scene checks plus comparisons on four uploaded tree pairs. This is not a real Blender registration/save-reopen/performance/export/ksEditor/Assetto Corsa validation.

## Distribution and provenance

Install `07_Tree_Fix_0.2_SCENE_TEST.zip` directly; do not extract the inner ZIP. Only the outer master ZIP needs extraction.

Source record: `ashleyoddi847-ydcwm/assetto-corsa-tools/townbuilder-tree-fix:v1`. Original Python source is unchanged; this distribution adds latest-state documentation and removes only the diagnostic snapshot files listed in the root manifest. Installer ZIP hashes therefore differ from historical originals.

Historical instructions/validation inside the add-on are source records, not evidence of new testing. Current filenames, status and limits above take precedence over older release wording. No new Blender/Windows/ksEditor/Assetto Corsa runtime test is claimed.

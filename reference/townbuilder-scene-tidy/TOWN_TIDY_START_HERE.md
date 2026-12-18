> Historical source documentation, retained for reference. For this nine-tool distribution, root installation instructions and each tool's LATEST_STATE_NOTES.md override old filenames/status claims. Not new runtime validation.

# TownBuilder Scene Tidy 0.1 — TEST CANDIDATE

Standalone helper for TownBuilder Master 1.3 / main engine 0.5.6.
It does NOT replace or modify Master or any of its six installers.

## Install
1. Save your original .blend.
2. Blender: Edit > Preferences > Add-ons > menu > Install from Disk.
3. Select TownBuilder_Scene_Tidy_0.1.zip and enable TownBuilder Scene Tidy.
4. Return to Layout. Hover the 3D viewport, press N, open Town Tidy.
5. Work from the ORIGINAL generated map scene, in Object Mode.

## Buttons
- Scan original town: counts categorized objects, visible meshes and triangles.
  Full JSON report is a new TT_SCAN text block in Blender's Text Editor.
- Organized copy: makes a NEW scene, grouping objects into Trees, Buildings,
  Ground, Roads and markings, Spawn markers, Other - preserved.
  This tidies the hierarchy only; it is not a performance optimization.
- No-tree test copy: creates an organized NEW scene without generated tree
  candidates. This is the recommended first diagnostic for the import crash.
  Original scene and all its trees remain available in the scene selector.
- Batch trees in a copy: creates an organized NEW scene with supported visible
  tree candidates combined into spatial/material batches. Keeps tree geometry,
  transforms, smooth flags, corner normals and a single UV map if present.
  Each batch has at most 48,000 triangle corners. Main-tool houses and all other
  objects are kept as separate objects in their appropriate subcollections.

## Export
The helper switches to the new scene when ready. In that scene use the existing
TownBuilder > AC Export + Metres Fix > Prepare AC Source Package button.
Open the NEW source/town.fbx in ksEditor with its own sidecar and texture folder.
Do not reuse an older package or KN5. Unit/axis/metres correction is unchanged.
The helper deliberately does not carry over the old last-package pointer.
To try another mode, choose the ORIGINAL scene in Blender's top scene selector.
Do NOT run generation or companion subtools on the tidy/test copy.

## Important limitations
- TEST CANDIDATE: Python syntax and mocked logic tests passed, but real Blender
  UI, geometry output, FBX, ksEditor and game execution have NOT been tested.
- Batching reduces object count, NOT triangles. A large map may still crash
  ksEditor. No-tree import success is the strongest immediate diagnostic.
- Batching 10,000 trees may take several minutes and temporarily freeze Blender's
  UI. It adds mesh data and therefore needs additional memory. Save first.
- Only TREE_AERIAL_CANDIDATE-prefixed base-generator tree meshes are batched.
  Trees with modifiers, shape keys, animation, constraints, children, sharp
  attributes, color attributes, multiple UV layers, missing materials or
  nonpositive transforms are retained individually and listed in the report.
- Only the generated base collection and its descendants are copied. Sibling
  companion previews and named-building labels remain in the ORIGINAL scene;
  this does not approve them or put them into export. Unknown objects within
  the base are preserved, not deleted or guessed to be duplicates.
- The tool NEVER deletes source objects, collections, files, scenes or caches.
  Failed partial scenes are retained and marked FAILED; do not export them.
- New mesh geometry is independent. Materials and other non-mesh datablocks
  can be shared with the original: do not manually edit their shared settings.
- Copies use new names; no automatic promise of companion-tool metadata or
  future regeneration support. Keep the original town as the editable master.
- Read TT_RESULT text blocks for before/after object counts and any skipped trees.

## What this is not
No automatic decimation, house merging, ground cleanup, deletion of alleged
duplicates, or removal of your future street/traffic/naming tools. Those need
separate validation rather than risking road topology or tool ownership data.

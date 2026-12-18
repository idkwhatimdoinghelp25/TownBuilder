> Historical source documentation, retained for reference. For this nine-tool distribution, root installation instructions and each tool's LATEST_STATE_NOTES.md override old filenames/status claims. Not new runtime validation.

# Tree Fix 0.2 TEST — CURRENT SCENE

This replaces the wrong-workflow 0.1 FBX postprocessor. It changes the tree
geometry you SEE in the original Blender town scene. No FBX picker. No extra
post-export processing. Prepare AC Source Package normally afterward.

## Install / replace 0.1

Disable TownBuilder Tree Fix 0.1 in Preferences > Add-ons. Install the new
`07_Tree_Fix_0.2_SCENE_TEST.zip` with Install from Disk. Restart Blender and
enable **TownBuilder Tree Fix 0.2 — CURRENT SCENE TEST**. It uses the same module
name as 0.1, intentionally replacing it. Other six Master installers unchanged.
The panel heading must say CURRENT SCENE, not Prepared FBX.

## Use

1. Open your latest original town .blend, not an AC_EXPORT/TT diagnostic scene
   and not a newly imported FBX. Save As a separate .blend copy first.
2. In the 3D Viewport press N > Tree Fix. Click Scan Current Scene if wanted.
3. Click Optimize Trees IN THIS SCENE and confirm the dialog. Wait; Blender
   may be busy for several minutes. Do not close it during processing.
4. The viewport now shows lower-detail trees; the source town collection gains
   a TREEFIX_OPTIMIZED_* subcollection instead of thousands of loose trees.
   Roads, houses, signs, traffic lights and other non-tree objects are not edited.
5. Save your .blend. Use your normal Prepare AC Source Package button.
6. Open that package's normal source/town.fbx in ksEditor; no Tree Fix FBX step.
   Check materials, signs, scale/orientation and trees. Save town.kn5 to THAT
   package's instructed INSTALL_AFTER_KN5/content/tracks/<id>/town.kn5 path.
7. Build Metres-Corrected Install ZIP as usual. Install/select that new track.

## Restore

Restore Original Trees relinks the original objects to their original
collections, and removes the optimized batches from this scene's hierarchy.
Nothing is deleted: originals and optimized batches are retained in separate
off-scene archive collections with fake users, so they persist in saved .blend
files. Do not manually purge or delete these archives if Restore is needed.
The archive is outside the source scene/collection and therefore not picked up
by the checked TownBuilder Prepare exporter. This is not just eye-icon hiding.

Original objects/meshes and positions are preserved. Optimized tree geometry
has world placement baked into its mesh vertices and identity object transforms.
Restore before individually editing original trees or regenerating the map.
Run again after those edits if desired. Repeated clicking without Restore is
blocked. Do not rename/move archived originals or their source collections.

## Scope / limitations

- Recognizes current TownBuilder TREE_AERIAL_CANDIDATE source meshes.
- Current tree topology only: 432 vertices, 848 triangles, two material slots,
  one trunk and three foliage lobes. Reduced to 128 triangles per tree.
- Keeps placements; changes silhouettes and recomputes smooth mesh normals.
- Batches by material and 200m cells; max 48,000 triangle corners per mesh.
- Requires original generated scene and its tb2_collection reference.
- Edited topology, UV seams, modifiers, parents, animation, mirrored transforms,
  library-linked or cross-scene-shared trees are rejected rather than guessed.
- Only visible/render-enabled source trees are processed. It cannot approve
  subtool previews, fix missing textures, or reconstruct absent scene content.
- It doesn't automatically save, export, install, write files to disk or delete
  data. A report is stored in Blender Text data and Copy Scene Fix Summary.
- Large operations can take minutes and need additional memory. Restorable
  archive objects are intentionally retained, so file size need not shrink.

## Validation — read before trying

13 geometry/mocked-scene tests passed: scene membership changes, restore,
repeat protection, batch limits, and simulated-failure rollback. Four tree
pairs from the real uploaded map were checked; sampled local vertices exactly
match the previous working FBX reduction. This does NOT establish identical
shading, FBX export or ksEditor behavior for this new scene route.

No real Blender runtime is available here. Actual Blender registration, mesh
API behavior, save/reopen persistence, full-map performance and the new scene
export -> ksEditor -> AC flow remain untested. This is a TEST release: use a
Save As copy and report any error rather than trying to force an export.

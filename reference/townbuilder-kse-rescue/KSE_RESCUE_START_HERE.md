> Historical source documentation, retained for reference. For this nine-tool distribution, root installation instructions and each tool's LATEST_STATE_NOTES.md override old filenames/status claims. Not new runtime validation.

# TownBuilder ksEditor Rescue 0.1 — TEST BUILD

Uses an existing TownBuilder AC package. No town regeneration and no ground bake.
Not tested in real Blender or ksEditor by the author. Seven deterministic/mocked
tests passed; these do not establish successful Blender execution or ksEditor import.

## Install
1. Save your .blend.
2. Blender > Edit > Preferences > Add-ons > Install from Disk.
3. Select `TownBuilder_KSE_Rescue_0.1_TEST.zip` and enable the add-on.
4. In the 3D viewport, Object Mode, press N > KSE Rescue.
5. Click **Rescue last package — NO BAKE**.
   If that package is not available, use **Choose AC_PACKAGE folder…** and select
   the already prepared `AC_PACKAGE_...` folder, NOT its `source` subfolder.

Required existing files: `PACKAGE_REPORT.json`, `source/export_scene.blend`,
`source/town.fbx.ini` and `source/texture/`.

## What happens
- Appends the saved, baked export scene from a private copy of export_scene.blend.
- Batches only generated TREE_AERIAL_CANDIDATE and HOUSE_ objects, by material,
  UV layout and 200m spatial cells. Each new batch has at most 24,000 triangle corners.
- Preserves positions, UVs and corner normals, including reflected transforms.
- Does NOT reduce polygon count or tree count in the main output.
- Roads, terrain, spawn markers and other objects remain separate. Existing
  unbatched meshes retain the original maximum 48,000 triangle-corner budget.
- Checks mesh limits, finite positions/transforms and triangle-count preservation.
- Writes new `KSE_RESCUE_<timestamp>/source/town.fbx` and `town_no_trees.fbx` with
  matching material sidecars and a private texture folder.
- Restores the original active scene. Added test scenes remain for inspection.
- Does not overwrite files, remove any objects, save over your .blend or install
  anything into Steam. It uses memory and disk space and may still take time.

The tool only includes objects ALREADY IN THE PREPARED PACKAGE. It does not
silently approve or include sibling sign/light/building preview collections.

## Try in ksEditor
The output folder opens automatically after success.

1. Open the NEW `source/town.fbx` (all previously exported trees retained).
2. If it still closes, open the NEW `source/town_no_trees.fbx`. It is generated
   in the same pass, so no further package preparation is necessary.
3. A no-tree import succeeding while the batched full import fails implicates
   tree content/load; it does not prove a specific RAM or polygon limit.
4. Send `RESCUE_REPORT.json` or the Blender result message if there is trouble.
   On an operation error, keep `FAILED.txt` and its partial output for diagnosis.

## KN5 and installation
This is an alternative FBX source, NOT a complete track installation package.
Inspect the import for scale, orientation, FBX_MATERIAL/NULL, diffuse textures
and spawn markers. Do not save an incomplete KN5 or manually rescale the FBX.

After a clean import, save KN5 to the ORIGINAL package's `required_kn5` path.
That exact path is printed in the generated START_HERE.txt. Use the ORIGINAL
TownBuilder package's metres-correction workflow afterward. Do not install the
raw KN5. The original exporter FBX axis/unit settings are retained, but actual
scale, spawn and in-game behaviour still need validation on the user's PC.

## Limits
This addresses object-count overhead without claiming to fix the observed native
AccessViolationException. A corrupt/unsupported mesh, excessive triangle or texture
load, driver issue or other importer defect can still cause a crash.
Opening the saved export library and building batches needs substantial RAM.
If all-tree AND no-tree FBXs fail, preserve both and their report rather than
regenerating the town or repeatedly exporting the same input.

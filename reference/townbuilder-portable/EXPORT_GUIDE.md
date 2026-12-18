> Historical source documentation, retained for reference. For this nine-tool distribution, root installation instructions and each tool's LATEST_STATE_NOTES.md override old filenames/status claims. Not new runtime validation.

# TownBuilder 0.5.6 — Blender to Assetto Corsa

**Use this guide for the frozen final-release bundle.** The generator itself
is unchanged from the user-tested 0.5.6 script. Menu wording inside ksEditor
can differ between SDK versions; use the generated paths, not a guessed menu.

## The whole route

**Generate map → Prepare AC Source Package → open FBX in ksEditor → check
materials → save KN5 → Build Metres-Corrected Install ZIP → Content Manager.**

There are TWO different things to keep separate:

- **Tool ZIP:** `TownBuilder_056_FINAL.zip`. Extract this to run the script.
- **Track ZIP:** `TownBuilder_<project>_056_metres_<unique-id>.zip`. The tool
  creates this after KN5 conversion. This is what Content Manager installs.

## 1. Pick the correct map in Blender

1. Finish generation and inspect the result. Save any work you want to keep.
2. Select the generated map's scene using Blender's scene selector. If you have
   built several towns, do not leave a different town or an `AC_EXPORT_*` scene
   active. The export panel's **Project:** line should name the intended map.
3. Switch to **Object Mode**. The tool refuses packaging from Edit Mode.
4. In a 3D Viewport press **N → TownBuilder**.
5. Open **TownBuilder 0.5.6 — AC Export + Metres Fix**.
6. Set **Ground bake size = 2048 — first test**. Use 4096 only after the first
   full export/drive works. The bake size is not the imagery-download size.
7. Leave **Spawn heading correction = 0** unless a prior drive showed a heading
   issue. This is an angle correction, not a scale control.

## 2. Prepare the source package

Click **Prepare AC Source Package** and let it finish. It bakes ground diffuse
colour on the CPU, makes export copies, splits material assignments and large
meshes, and writes the source package. This can take several minutes.

It also makes a `BEFORE_AC_EXPORT.blend` safety copy. The package operation is
not an installation into your game. On failure it can leave a partial folder
with `FAILED.txt`; do not treat that folder as a finished export.

Use **Open Last Package Folder**. The NEW folder looks like this:

```text
AC_PACKAGE_<timestamp>_<id>/
├── READ_ME_FIRST.txt                 exact paths for THIS package
├── PACKAGE_REPORT.json               project + FBX + required KN5 path
├── MATERIAL_ASSIGNMENTS.csv          object/material/PNG lookup
├── BEFORE_AC_EXPORT.blend            safety copy
├── source/
│   ├── town.fbx                      OPEN THIS in ksEditor
│   ├── town.fbx.ini                  material settings sidecar
│   ├── export_scene.blend            export-scene dependencies
│   └── texture/
│       ├── tb_ground_albedo.png
│       └── tb_colour_*.png
└── INSTALL_AFTER_KN5/
    └── content/tracks/<unique-track-id>/
        ├── models.ini
        ├── data/
        └── ui/
```

Additional source manifests and optional minimap files can be present.
**Each press of Prepare creates another uniquely named package.** Keep one
package open and finish it; do not mix its FBX with another package's KN5 path.

Do not move/rename the FBX, its `.ini`, or its `texture` folder independently.
Do not substitute the old **Export FBX Source** operation or a manual Blender
FBX export: the prepared route handles baking, materials and mesh limits.

## 3. Open the FBX in ksEditor

1. Open the package's **READ_ME_FIRST.txt**. It contains your actual absolute
   paths. Keep it visible alongside ksEditor.
2. Launch **ksEditor.exe**, using Blender's **Open ksEditor** button if set up.
3. In ksEditor choose **File → Open** and open the **new package's**
   `source/town.fbx`. Do not open the Blender file or a previous package's FBX.
4. Allow the import to finish. Check that the map is upright.

### Important: do NOT fix the apparent size by hand

This workflow deliberately expects the recovered **100× intermediate** unit
convention. The last Blender step checks that scale and normalises a NEW copy
of the KN5 to metres. Do not set a manual 0.01 scale, change FBX export units,
or rescale the model to make the editor view look more convenient.

An unexpected scale is a reason to stop and inspect the import, not to disable
the final width guard. The editor preview alone is not a reliable scale test.

## 4. Check materials BEFORE saving KN5

The generated `town.fbx.ini` requests explicit AC materials. Its presence is
not proof that your editor loaded them. Inspect the imported materials:

- Shader should be **ksPerPixel** for the generated material setup.
- **ksSpecular should be 0** for this release's diffuse setup.
- **txDiffuse** should reference the appropriate generated PNG in
  `source/texture/`.
- Check the ground material and several building/tree/road materials.
- There must not be unresolved **FBX_MATERIAL**, **NULL**, empty diffuse slots,
  missing-image errors, or unexpected fallback materials.

`MATERIAL_ASSIGNMENTS.csv` gives the expected object → material → PNG mapping.
If materials are unresolved, confirm you opened the right FBX with its sidecar
and texture folder still alongside it. Stop if the import remains unresolved.
Do not assign one guessed texture to everything or use an old material-fix
script to force the export through.

The exporter budgets at most **48,000 triangle corners per exported mesh**,
leaving headroom for the editor's FBX vertex splitting. If ksEditor still
reports a vertex/mesh-limit error, **do not save an incomplete model**. Preserve
the package, record the error and object name, and investigate that export.

Blender procedural bump/roughness does not automatically become AC detail or
normal maps. This package bakes ground colour and creates explicit diffuse
PNGs for the other generator materials. Do not expect identical Blender light,
weather, shadows, exposure or specular appearance in AC.

## 5. Save the intermediate town.kn5 in the EXACT location

Use ksEditor's KN5 save/export command. If your editor distinguishes track and
car exports, choose the track option. Follow the installed editor's wording.

The destination must be the **required KN5 path in READ_ME_FIRST.txt**, also
recorded as `required_kn5` in `PACKAGE_REPORT.json`:

```text
AC_PACKAGE_<this-package>/INSTALL_AFTER_KN5/content/tracks/<this-track-id>/town.kn5
```

It is **not** `source/town.kn5`, your desktop, an already installed track, or
the last map's folder. Check that the filename is `town.kn5`, not
`town.kn5.kn5` (turn on Windows filename extensions if necessary).

The folder's historical name **INSTALL_AFTER_KN5 is misleading on its own**:
you must still complete the correction below. Do not install that folder.

## 6. Return to Blender and build the CORRECTED install ZIP

1. Return to the same generated map scene/session used to prepare this package.
2. In the AC Export + Metres Fix panel, click
   **Build Metres-Corrected Install ZIP**.
3. The tool reads that package's saved KN5, checks its expected width, bakes
   mesh world transforms, applies the 0.01 normalisation, and rebuilds upright
   unit-scale spawn frames with clearance. It writes a **new corrected copy**;
   it checks that the original intermediate KN5 was not changed.
4. Open Last Package Folder and find the new **CORRECTED_*** subfolder.

```text
AC_PACKAGE_<this-package>/
└── CORRECTED_<timestamp>_<id>/
    ├── TownBuilder_<project>_056_metres_<unique-id>.zip   INSTALL THIS ZIP
    ├── BASELINE_REPAIR_REPORT.json
    ├── content/tracks/<corrected-track-id>/...
    └── apps/...                                      if minimap enabled
```

If the width/scale check refuses the model, stop. Do not rename a raw ZIP as
"corrected", install the intermediate folder, or change the guard to accept it.
The report provides source/corrected scale and spawn evidence; keep it.

If you close Blender between preparation and final packaging, the most reliable
route is to open your generated map, run the frozen script if needed, and
prepare a fresh package. Use that new FBX and its new required KN5 path. An old
package can remain on disk even if the scene's last-package pointer was not
saved. Do not guess which folder the button will use.

## 7. Install in Content Manager

1. Drag **only the corrected track ZIP** into Content Manager.
2. Review what it proposes to install, then complete installation.
3. Select the new location-named TownBuilder track. Each corrected export has a
   unique track identifier, so older generated copies can remain in the list.
4. Start **Practice**, **one car**, **no AI opponents**.

This is a free-roam development track, not a configured race event. No traffic,
AI racing line, timed-lap gates, cameras or preview picture are supplied by
this release. Custom Shaders Patch is not a substitute for missing track data.

## 8. First-drive checklist

- Spawn above a road, settle normally, and face sensibly along it.
- Check car size against road width and buildings. No giant/tiny map.
- Drive a straight, an intersection, a ground transition, and any bridge.
- Watch for holes, spikes, bad seams, collision problems and bridge joins.
- Buildings/trees are scenery, not guaranteed collision walls.
- If spawn faces backwards/sideways, adjust **Spawn heading correction** in
  Blender, prepare a NEW package, and repeat the FBX → KN5 → corrected ZIP
  workflow. Do not mix the old KN5 with the new package.
- Keep the working scene, its package and corrected ZIP as a matched set.

## Optional minimap

If **Include minimap + optional Python app** was enabled during generation,
the corrected ZIP includes `TownBuilderMap046` and map data.

1. In Content Manager: **Settings → Assetto Corsa → Apps**, enable
   **TownBuilderMap046**.
2. In a driving session, open **TownBuilder Map** from the right-hand apps bar.
3. Drag its title bar to move it, use **+ / -** to zoom, and **Follow / Whole**
   to switch centring. It is north-up; the red arrow represents car 0.
4. If CM installed the track but not the app, inspect the corrected ZIP and
   merge its `apps` folder into the Assetto Corsa root **alongside `content`**.
   Inspect any overwrite prompt before accepting it; do not replace unrelated
   game/app files. No external Python package is needed by the map app.

Native map behaviour without an AI line can vary with AC/CSP. Use the supplied
optional app rather than assuming every native map widget will work.

## The shortest safe checklist

**Correct scene → Object Mode → 2048 bake → Prepare → NEW town.fbx → material
checks → EXACT town.kn5 path → Build Metres-Corrected ZIP → install that ZIP →
Practice, one car, no AI.**

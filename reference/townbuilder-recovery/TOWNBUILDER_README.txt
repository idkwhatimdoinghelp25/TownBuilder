> Historical source documentation, retained for reference. For this nine-tool distribution, root installation instructions and each tool's LATEST_STATE_NOTES.md override old filenames/status claims. Not new runtime validation.

TOWNBUILDER 0.4.5 — FRESH-SCENE BASELINE REPRODUCTION TEST

PURPOSE
Reproduce the driveable metres/spawn-test pipeline recovered from your files.
Full standalone tool: empty Blender scene -> source generation -> baked FBX ->
manual ksEditor KN5 conversion -> integrated metres/spawn repair -> install ZIP.
No old blend, installed track, previous package or separate repair script needed.

WHAT IS RETAINED
- Recovered 0.4.4 generation behaviour: procedural ground, roads, approximate
  bridge decks/buildings/trees, evidence-guided estimated markings.
- No upper extent cap; fixed-resolution source rasters and 10000-tree limit remain.
- Single-material, independent export meshes; 48000-corner partition budget.
- Material sidecar with txDiffuse and zero specular, and baked ground colour PNG.
- Recovered TXT3 whole-map .01 scale, world-transform baking, upright unit-scale
  spawn frames, recovered heading, and additional .85m spawn clearance.

FIRST TEST SETTINGS
Location: -26.5500,151.8340 (the recovered generator's default; not a new survey).
Half extent: 800m -> full width 1600m, matching the successful audit/test width.
These defaults do not certify the exact previous centre; check Location if needed.
Source acquisition requires Internet on your PC; cached geographic source files
can be reused. No earlier generated scene is used as a geometry source.

STEPS
1. Start with your new/empty Blender file. Open the COMPLETE downloaded
   townbuilder_standalone.py in the Text Editor and Run Script (Alt+P).
2. In a 3D View press N -> TownBuilder -> TownBuilder 0.4.5 — Generate Baseline.
   Check Location and Half extent; click Generate From Source Data and wait.
3. Under TownBuilder 0.4.5 — AC Export + Metres Fix, keep bake size2048 and click
   Prepare AC Source Package. It makes an automatic safety copy and unique folder.
4. Open Last Package Folder and read READ_ME_FIRST.txt for the exact paths.
   Open ksEditor. File > Open: choose THIS package's source/town.fbx.
5. Check no vertex-limit errors and no FBX_MATERIAL/NULL fallback materials.
   Verify the sidecar's ksPerPixel, txDiffuse PNGs and ksSpecular=0 loaded.
   Recovered editor setup: clear weather, neutral PPfx, Exposure1 not40;
   Page Up/Page Down move the preview camera vertically.
6. Save town.kn5 at the EXACT INSTALL_AFTER_KN5/content/tracks/.../town.kn5 path
   shown in the instructions. This is still an UNCORRECTED intermediate model.
   DO NOT install this folder directly and do not run your old repair scripts.
7. Return to Blender and click Build Metres-Corrected Install ZIP.
   It reads THIS new package's KN5, checks for the recovered100x-scale condition,
   applies the TXT3 correction to a NEW COPY, verifies map width/spawn frames,
   and writes CORRECTED_*/TownBuilder_BASELINE_metres_*.zip.
   The original intermediate KN5 and all previously installed tracks stay intact.
8. Open Last Package Folder -> the new CORRECTED_* folder. Drag ONLY its
   TownBuilder_BASELINE_metres_*.zip into Content Manager and review installation.
9. Choose Kingaroy — 0.4.5 BASELINE METRES <suffix>. Practice, one car, no AI.
   Check normal spawn, plausible scale, road/ground collision and usable controls.

IF IT STOPS
- If the scale guard says the KN5 is NOT100x the generated width, do NOT rescale
  manually or bypass it. Send the error. This build deliberately reproduces the
  known repair path rather than silently guessing other unit conventions.
- Missing/truncated/unsupported KN5 nodes, bad markers or material import errors:
  stop and share the exact error. Do not save an incomplete KN5 or install partials.
- BASELINE_REPAIR_REPORT.json in CORRECTED_* records scale, markers, input hash,
  output paths and the fact that this new build still needs an in-game test.

DELIBERATELY NOT CHANGED IN THIS BASELINE TEST
Road widths, bridge elevations, dirt/grass colour balance and brightness.
No minimap is added. These are the next requested improvements, AFTER reproducing
the working pipeline. In particular the reported collapsed bridge near Baron
Street is NOT claimed fixed by this release.

VALIDATION
Your older TXT3-corrected map was reported driveable with no ground fall-through
in explored areas. That does not certify every bridge or this new integration.
Assistant tests: synthetic KN5 v5/v6 transforms/UV/material/index preservation,
spawn frames, guards, ZIP layout/CRC, original-file retention, and existing pure
geometry/source helper regressions. No Blender, ksEditor or AC runtime available
in the assistant sandbox. This new combined build needs your fresh-scene test.

LIMITATIONS / ATTRIBUTION
No AI/traffic, timed laps, minimap, cameras, or solid building/tree collision walls.
No detailed normal-map bake; source heights/materials/trees/roof forms approximate.
OSM contributors: ODbL. Microsoft building footprints: CDLA-Permissive-2.0.
Queensland imagery/elevation: verify relevant licences and attribution before
redistribution. Automatic aerial/DEM acquisition remains Queensland-only.

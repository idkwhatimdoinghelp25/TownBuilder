> Historical source documentation, retained for reference. For this nine-tool distribution, root installation instructions and each tool's LATEST_STATE_NOTES.md override old filenames/status claims. Not new runtime validation.

TOWNBUILDER0.4.7 — BOTH RIVER ROAD BRIDGES TEST

Complete standalone generator. No old generated map/blend or patch chain needed.
Previous versions are retained. This release is NOT yet Blender/AC-tested.

ONLY FUNCTIONAL CHANGE FROM0.4.6
Bank-supported correction now covers BOTH River Road spans253924790 and253924791.
Each uses its OWN connected approach roads for bank-height anchors,35m default
blend, extra.35m above bank grade, and dirt shoulder fills on both approaches.
The existing selected253924791 retains its correction;253924790 no longer uses
the old low endpoint-DEM deck method. Other bridge IDs keep previous behaviour.
Missing/unsafe approaches stop generation rather than guess a disconnected slab.
This is an approximate road/deck profile, NOT a surveyed bridge structure.
No excavation, engineered supports or railings added.

UNCHANGED FROM0.4.6
Colours and all material palette calls, ground classification, albedo strength.8,
road/deck width multiplier1.06,35m approach blend and.35m bank-lift defaults.
Working KN5 metres/spawn normalization is unchanged from drive-tested0.4.5.
Export mesh partitioning, sidecar, diffuse bake and source acquisition unchanged.
Minimap app unchanged: deliberately still named TownBuilderMap046; NOT a second
new app. Includes per-track map data, north-up car0 marker, zoom/follow/whole map.
Unique output/track names; original KN5 and older tracks are not deleted/changed.
Internal tb046 setting/helper identifiers remain for compatibility, not old code.

FRESH BUILD STEPS — BLENDER5.2.2
1. Download/extract this ZIP, open complete townbuilder_standalone.py in Blender's
   Text Editor and Run Script. Prefer an empty scene; old generated files not used.
2. N > TownBuilder > TownBuilder0.4.7 — Generate.
3. Keep your successful0.4.6 settings. Defaults: location-26.5500,151.8340,
   half extent800m (=1600m full width), width1.06, bridge blend35m, bank lift.35m,
   ground albedo.8, aerial-photo ground OFF, minimap ON.
4. Generate From Source Data. Inspect both neighbouring bridges in Blender.
   Generation report should list bank-supported IDs[253924790,253924791] at this
   location. A fresh map elsewhere only lists target bridges actually present.
   TWEAKS_047.json records separate bridge profiles and connected approaches.
5. TownBuilder0.4.7 — AC Export + Metres Fix > Prepare AC Source Package.
6. Open THIS new package's source/town.fbx in ksEditor. Check no NULL/material or
   vertex-limit errors and txDiffuse PNGs/sidecar loaded. Keep comparable exposure,
   weather and PP settings. Procedural Blender material appearance alone is NOT
   proof of matching appearance in AC.
7. Save town.kn5 to THIS package's exact READ_ME_FIRST path under INSTALL_AFTER_KN5.
8. In Blender click Build Metres-Corrected Install ZIP. Do not apply old patches
   or manually rescale. Guards require the recovered100x intermediate convention.
9. Install only CORRECTED_*/TownBuilder_047_metres_*.zip through Content Manager.
   NOT the uncorrected intermediate folder or an old ZIP.
10. Select Kingaroy —0.4.7 BRIDGES<suffix>, Practice, one car, no AI.
    Check spawn, short lap, BOTH bridges and every road/deck seam in each direction.

MINIMAP
Enable TownBuilderMap046 in CM Settings > Assetto Corsa > Apps (Python apps), then
open TownBuilder Map from the in-game right apps bar. Same app as0.4.6, by design.
Drag title to move, +/- zoom, Follow / Whole toggle. Window fixed340x375, north-up.
If CM installs only the track, merge ZIP apps folder into the AC root alongside
content, reviewing overwrite prompts for this app. No external Python dependency.
Native map.png/data/map.ini also included; native behaviour without AI may vary.
App runtime still unverified in real AC. Driving does not require the app.

VALIDATION
Cached real geometry confirms bridge253924790 approaches102141840/253924792 and
bridge253924791 approaches102141829/253924793. Both profile selections tested from
actual generation AST; combined-plan edge tie-ins and outer anchors within5mm in
archived fixtures. New deck heights approximate, not surveyed. Synthetic KN5v5/v6
repair, ZIP incl app, polygon/source helpers, mesh partition mocks and minimap
mock tests pass. Palette calls/settings and normalization verified unchanged.
NO assistant Blender, FBX, ksEditor or AC runtime check. User praised0.4.6 colours
in Blender; that does not certify AC appearance or collisions in0.4.7.

LIMITS / DATA
Queensland imagery/DEM coverage; cached sources reusable, no old generated map
required. OSM contributors ODbL; Microsoft footprints CDLA-Permissive-2.0; check
Queensland attribution/reuse conditions before redistribution. Heights, roof/tree
geometry, ground masks and markings approximate. No AI/traffic/timed laps or solid
building/tree collision walls added. No exact clearance/structure claims.

If either bridge still dips or creates a lip, send a side screenshot identifying
the selected object ID plus the two bridge entries from TWEAKS_047.json (paste in
chat). Do not blindly increase the shared bank-lift slider to fix a local seam.

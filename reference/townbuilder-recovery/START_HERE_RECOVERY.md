> Historical source documentation, retained for reference. For this nine-tool distribution, root installation instructions and each tool's LATEST_STATE_NOTES.md override old filenames/status claims. Not new runtime validation.

# TownBuilder recovery checkpoint — 2026-11-25, 01:16 UTC

## START HERE — current, user-drive-tested baseline

**Software 0.4.5 is the current working baseline.** The user generated a new map
from an empty Blender scene, converted through ksEditor, built the corrected ZIP,
spawned on the road in Assetto Corsa, and completed a lap with no foundation faults
or fall-through reported. The specific bridge below is still down and NOT fixed.

This status supersedes the pre-test validation wording in the bundled original
README. That README and the working script are retained unchanged for provenance.
Do not confuse software versions with W&B artifact version numbers.

- Project: `ashleyoddi847-ydcwm/assetto-corsa-tools`.
- Working source: `standalone-townbuilder:v6`, software **0.4.5-baseline**.
- Script SHA256: `69e1b6e727003e84a17ff6cd92d539d7a0465993d51e6fc8e60fcb767122c26f`.
- Source file: https://forge.coreweave.com/wandb/ashleyoddi847-ydcwm/assetto-corsa-tools/artifacts/tool/standalone-townbuilder/v6/files/townbuilder_standalone.py
- Existing archived predecessor `standalone-townbuilder:v5` is software0.4.3,
  NOT the current tool. No need to revert to it.

## What this recovery upload does and does NOT contain

Contains the exact published 0.4.5 full standalone script, its original README,
this recovery/handoff document, a machine-readable checkpoint manifest, SHA256
checksums and a ZIP containing those files. The full script includes the recovered
KN5 repair, so the old separate patches are NOT prerequisites.

**Does not contain the user's local `.blend`, `.fbx`, `.kn5`, corrected install ZIP,
cached geographic data, screenshots or every historical chat/script.** Those local
files have not been uploaded to the assistant. This is a code-and-notes backup,
not a binary backup of the installed map. Do not claim otherwise.

## User's environment and workflow requirements

- Original Assetto Corsa, Content Manager, Windows account `krabz`.
- Blender **5.2.2 LTS**, despite the much earlier discussion starting with Unity.
- ksEditor: `D:\SteamLibrary\steamapps\common\assettocorsa\sdk\editor\ksEditor.exe`.
[Machine/build-specific example omitted. Use the paths and report for your own saved map/package.]
- Complete reusable tool required. Must work with an empty/unsaved Blender scene;
  no dependency on old scenes, manually kept objects or old generated files.
- User often discards generated results. Never assume old files are available or
  recover an old blend instead of fixing fresh generation.
- Keep working output separate from experiments; unique output folders/track IDs,
  automatic safety snapshots, no automatic writes into Steam, no deletions.
- Deliver complete downloadable versions rather than many fragile tiny patches.

## Exact successful 0.4.5 build/package reported this session

Build folder:
[Machine/build-specific example omitted. Use the paths and report for your own saved map/package.]

Package folder inside that build:
`AC_PACKAGE_20261125_105045_a10558`

FBX relative to package: `source\town.fbx`.
Sidecar: `source\town.fbx.ini`; textures: `source\texture`.

Uncorrected KN5 destination relative to package:
`INSTALL_AFTER_KN5\content\tracks\kingaroy_tb_20261125_105045_a10558\town.kn5`.

The user showed ksEditor's saved-KN5 confirmation. These paths identify this
historical successful test ONLY. Future builds must use their OWN generated paths.

Corrected output: `CORRECTED_<timestamp>\TownBuilder_BASELINE_metres_<timestamp>.zip`
inside the package. **Exact corrected timestamp/installed ID was not supplied.**
Content Manager display name: `Kingaroy — 0.4.5 BASELINE METRES <suffix>`.

## Reproduce the working path

1. In an empty Blender file, open/run the complete bundled script.
2. `N > TownBuilder > TownBuilder 0.4.5 — Generate Baseline`.
3. Default location `-26.5500,151.8340`; half extent **800m**, full width **1600m**.
   This is the recovered default and matching test width, not a surveyed centre.
4. Generate From Source Data. Geographic source caches may be reused, but generated
   geometry comes from the sources, not an earlier blend or installed track.
5. `TownBuilder 0.4.5 — AC Export + Metres Fix > Prepare AC Source Package`.
   Start with bake size2048. Follow this NEW package's READ_ME_FIRST paths.
6. ksEditor opens the new FBX with its sidecar/textures. User reported no NULL
   materials on the successful fresh0.4.5 import. Stop on vertex-limit/null errors.
7. Save `town.kn5` at the package's exact `INSTALL_AFTER_KN5` destination.
8. Back in Blender, click **Build Metres-Corrected Install ZIP**.
9. Install ONLY the ZIP in the new `CORRECTED_*` subfolder using Content Manager.
   Do NOT install the uncorrected folder directly. Do NOT reapply old repair scripts.
10. Practice, one car, no AI. Verify spawn, road scale, support and a short lap.

## Why the KN5 repair must remain in the pipeline

Earlier export produced a160000-unit-wide KN5 for a1600m map. Spawn axes had length100
and their old local-Y road-heading vector was horizontal. Moving only the marker
or scaling only its translation was not a valid whole-map correction.

Recovered `TXT3` produced a NEW test track with:
- Whole-map world-transform baking, then all positions scaled by **0.01**.
- Normals transformed by inverse-transpose; tangents transformed and normalized.
- Mesh bounding spheres updated; transform/base nodes reset to identity.
- AC_START_0 and AC_PIT_0 rebuilt with unit axes and world-up Y, recovering road
  heading from the old local-Y vector; another **0.85m** spawn clearance added.
- Materials, textures, UVs, triangle indices and mesh names retained.

The user drove that older repaired track successfully, then separately confirmed
the integrated0.4.5 fresh-map pipeline. Keep those two pieces of evidence distinct.

0.4.5 integrates that correction when packaging THIS build's newly saved KN5.
It checks the width equals100x the generated width, marker scales are100, then
verifies corrected width/unit/up frames. It STOPS on a different unit convention,
unsupported/truncated KN5, duplicate/missing markers or unexpected hierarchy.
Never bypass these guards or apply the0.01 correction twice.

## Export/import details recovered from 0.4.4

- One material per final mesh (split wall/roof, bark/leaves).
- Independent final mesh datablocks, avoiding shared-geometry import hypotheses.
- At most48000 triangle corners per object, conservative for ksEditor's65536
  vertex limit after FBX UV/normal/material splitting. No detail decimation.
- CPU diffuse-COLOR-only ground bake; no baked shadows or detailed normal map.
- Explicit diffuse PNGs for remaining flat materials.
- Sidecar uses **txDiffuse** (not texDiffuse), ksPerPixel and ksSpecular=0.
- Generated shaders/geometry are generic approximations, not photogrammetry.
- No upper map-extent cap; fixed-resolution rasters mean larger maps are coarser.
- Existing10000-tree safety cap remains.

### Confirmed ksEditor controls/settings
- **Page Up / Page Down:** preview camera vertical movement.
- Clear weather, neutral PPfx, **Exposure1 rather than40** was the usable setup.
- Right-mouse/WASD suggestions did NOT work for this user's editor. Do not repeat
  unverified camera bindings as facts.

## NEXT PRIORITY — specific bridge, not gully excavation

User's latest screenshots select **`1ROAD_BRIDGE_253924791`** in Blender. This is
the generated bridge object/OSM-way-ID target. Exact coordinates and endpoint
heights have NOT yet been queried or measured in the current scene.

Location described by user: just off **Baron Street / River Road intersection**,
earlier described as about75m from Baron Street. The screenshots show a depressed
deck and dips in its road approaches. Do not substitute a different crossing.

User explains this is a **gully**, not merely a shallow long ditch. Estimated drop
from bridge centre to gully is roughly **2–3m, perhaps4m**. This is an approximate
observation of clearance, **NOT an instruction to raise the deck by4m**.

User explicitly prioritizes getting the bridge right over precise gully depth.
Correct deck height together with smooth approach tie-ins; blindly translating
the slab upward could create steps/gaps. No measured fix or new bridge code has
been delivered at this checkpoint.

Current algorithm `deck_profile` samples DEM at the ends of the OSM bridge way
and linearly interpolates between them; slab thickness is assumed0.45m. Endpoint
samples may themselves be low in the gully. This is a hypothesis to investigate,
NOT a verified cause. Do not alter global working scale/spawn/collision handling
to compensate for one local elevation problem.

### Other requested improvements, after/alongside bridge work
1. Slightly wider roads (amount not yet agreed; no width change in0.4.5).
2. Richer, less pale/bright appearance; dirt visibly dirtier, ground-colour divisions
   improved. Distinguish material colours from editor/game exposure and lighting.
3. Small adjustable minimap is optional/lower priority.

## Test evidence and limitations

- User 2026-11-25: fresh0.4.5 generation/import had no NULL textures/materials,
  spawned on road, completed a lap with **no foundation faults** reported.
- Bridge above remains down. The user's impression it is slightly higher than
  the night before is NOT a confirmed deliberate change.
- Assistant tested deterministic geometry/source helpers, mocked partitioning,
  and synthetic KN5v5/v6 correction/ZIP preservation/guards, not actual Blender,
  ksEditor or Assetto Corsa runtime. The drive test is user-reported evidence.
- No AI/traffic, timed laps, minimap, cameras, or solid building/tree collision
  walls. General bridges, roof forms, trees, road paint and material classes are
  approximations. A clean lap is not proof of every surface/crossing.

## Data sources / reuse

QLD ImageServer aerial/DEM acquisition is Queensland-only; OSM/Overpass roads and
mapped features; Microsoft ML building footprints. Missing mandatory sources
abort rather than silently falling back to a flat/sparse map. Downloads/cache
run on the user's PC when the Blender script runs.

OSM contributors: ODbL. Microsoft building footprints: CDLA-Permissive-2.0.
Check QLD source-specific licences/attribution before redistribution.

## If the chat is lost again

Open this recovery artifact/ZIP, provide this document and the bundled full script
to the next assistant. Say: **"Continue from the user-drive-tested0.4.5 baseline.
Fix bridge1ROAD_BRIDGE_253924791 and its approaches; do not regress the integrated
metres/spawn correction. No need to repeat the fresh-generation baseline test."**

Keep local working map/install ZIP if convenient, but no generated file is a
prerequisite for the standalone generator. Any future upload must say explicitly
whether it includes local map binaries or only code/notes.

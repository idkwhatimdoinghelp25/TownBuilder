> Historical source documentation, retained for reference. For this nine-tool distribution, root installation instructions and each tool's LATEST_STATE_NOTES.md override old filenames/status claims. Not new runtime validation.

# Missing Buildings 0.3.0 — Name Fill

User-directed scope: fill the shoes, not tie the laces. A building-type name
without a building underneath gets a generic placeholder house. Do not change
the names, move the labels or reconstruct real architecture. The separate
Named Building Placement subtool owns naming/placement refinement.

## Install and use
1. Back up the .blend. Install TownBuilder_Missing_Buildings_0.3.0_PREVIEW.zip
   as an update to Missing Buildings only. Do not extract it or change Master.
2. Restart Blender. The panel MUST say **Missing Buildings 0.3.0 — Name Fill**.
   If it does not, the new version is not loaded; do not run an older button.
3. Open your generated map. N > Missing Buildings >
   **Fill Names With Placeholder Houses**.
4. Inspect the new MBA_PREVIEW collection, a sibling outside export. New houses
   are amber generic massing; earlier objects are not replaced or deleted.
5. Click **Copy Small Summary**, then paste in ARIA. No Python console, editor
   changes or 80,000-line report required. Summary capped at 60 KB; truncation
   explicit. The panel displays version and house count even without a report.

## What it does
- Uses the active Named Places preview's root markers and their CURRENT world
  positions, not archived label collections, neighbouring labels or town rules.
  Reads marker metadata only; does not edit the naming subtool or its labels.
- If there is no active supported marker collection, reads OSM named premises
  for the saved map coordinates using the existing validated OSM acquisition.
  Names with no usable geometry are reported, not assigned a guessed location.
- Checks actual supported scene footprints at each name, including old/hidden
  preview houses. A name already inside a house gets no duplicate.
- A missing building-type name gets a generic 8×10 m flat-roof house, 3 m high
  by default. Height is adjustable. Size is an estimate, NOT a source footprint.
  Smaller centered houses (6×7.5, 4×5, 2×2.5 m) can fit tight gaps. Names are not
  moved. No Microsoft download or source outline is required for this action.
- Several names inside one new house share it. Computational grouping is not a
  claim of tenancy. Unnamed missing footprints are deliberately NOT filled.
- Explicit outdoor features and unclassified non-premises names are skipped:
  parks, parking, charging points etc. Explicit building tags establish a
  building even if other category tags are present. This is not error correction
  of upstream labels; ambiguous category metadata is shown as skipped.
- Original buildings/unknown meshes remain protected. If a minimum-size house
  cannot fit without overlap, or tested road/terrain samples block it, that name
  is an explicit review case. Do not force geometry through existing objects.
- Requires original TownBuilder scene metadata, terrain/road meshes, metre
  units and original untransformed terrain. Coordinates/bounds from the opened
  saved map; no town names, fixed geographic coordinates or machine paths.
- Terrain rays ground the estimated shell. Road checks sample corners/center,
  not every polygon intersection. The house is generic preview geometry, not
  surveyed architecture and not tested game-ready/export-approved geometry.
- New-name planning and geometry run on Blender's main thread; a dense map may
  pause during that phase. Source fallback downloads run in a worker.
- No old files, collections, labels, trees or buildings are deleted/modified.
  New previews are render-disabled and outside the original export collection.
  No export approval or automatic Master integration.

## Validation and provenance
See VALIDATION.json / TEST_RESULTS.txt. Tests include deterministic planning,
arbitrary origins and simulated Blender datablocks. Actual Blender execution,
your edited scene and game/export workflow are NOT independently tested here.
SOURCE_EVIDENCE.json contains HISTORICAL 0.2 source diagnosis only, not proof
that 0.3 executed in Blender. Test data never drives production placement.

Source attribution for OSM fallback: © OpenStreetMap contributors, ODbL 1.0,
https://www.openstreetmap.org/copyright . No imagery/LLM API is used.

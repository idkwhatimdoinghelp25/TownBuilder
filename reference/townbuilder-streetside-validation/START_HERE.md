> Historical source documentation, retained for reference. For this nine-tool distribution, root installation instructions and each tool's LATEST_STATE_NOTES.md override old filenames/status claims. Not new runtime validation.

# TownBuilder Streetside 0.2.2 — Verge & Density Fix

**One automatic whole-map build. No node IDs, intersection selection or chunks.**
Separate companion for TownBuilder 0.5.6 and original Assetto Corsa. The original
generator, downloads, caches, base geometry and FBX/KN5/metres-corrected ZIP code
are not replaced or patched. No game/editor binaries or geographic packs included.

## What your 0.2.1 screenshot established

The build completed with 206 name assemblies; it did not crash. The warning said
the control download was unavailable, so STOP/GIVE WAY/lights could be missing.
It did NOT establish that there are no mapped controls in your town.

Placement did have a companion bug: inferred OSM widths/setbacks were not checked
against the actual generated road footprint. Some poles were on the asphalt.
Separate name posts per road also made intersections unnecessarily crowded.

## Changes in 0.2.2

- One multi-blade name post per nearby junction cluster instead of a pole for
  each road name. Blades keep their road-axis orientation and readable backs.
- Nearby same-name/same-axis blades suppressed within 80m by default. Different
  cross-street names retained; advanced repeat spacing is adjustable.
- Actual generated `1ROAD*` meshes projected into an XY footprint. Candidate
  placement must clear that footprint by the sign's entire conservative horizontal
  radius PLUS the selected verge clearance, not just by the thin pole's radius.
  This also handles imagery-shifted roads and wide intersection asphalt.
- Existing `HOUSE_*` footprints and other newly placed assemblies are avoided.
  This is not general collision detection against every tree/fence/custom object.
- Search is bounded to 20m from the inferred seed. No safe candidate means the
  assembly is SKIPPED and recorded, never silently dropped on the carriageway.
- Road/building clearance is checked again at approval, including after XY/yaw
  preview adjustments. Manually edited mesh extents/height are still your review.
- Counts now distinguish name POSTS from name BLADES.
- Turns off current-screen 3D Viewport **Overlays > Relationship Lines** so parent
  links do not look like extra scenery. This is a reversible viewport setting;
  it does not hide/export/delete geometry. Re-enable that overlay if wanted.
- The incomplete-control-data message now explicitly says the build succeeded
  with partial data. This release does NOT claim to repair an Overpass outage.
- Retains the saved-scene fix: building does not require TownBuilder's runtime
  `scene.tb048` registration after reopening Blender.

## Install and use on your existing town

1. Save your .blend (preferably a copy). Disable the old **TownBuilder Streetside**
   add-on in Preferences. Do not change TownBuilder 0.5.6 itself.
2. Install `TownBuilder_Streetside_022_VERGE_FIX.zip` using **Install from Disk**.
   This updates the existing companion module. Enable it and restart Blender so
   old Python modules cannot remain in memory.
3. Reopen the saved generated town and select its original map scene.
   **Do not regenerate your map.**
4. In a 3D Viewport open **N > Streetside**. Check the header says
   **0.2.2 — Verge Placement**. Click **Build Signs & Lights — Whole Map**.
5. Old companion preview/approved sets are archived hidden, not stacked on top of
   the new preview. Review a few representative junctions at street level first.
   Look for clear pole bases, readable blades and sensible corners/approaches.
6. If useful, adjust **Placement adjustments > Same-name repeat spacing (m)** or
   **Verge clearance (m)** and rebuild. All furniture remains individually editable.
   Moving XY/yaw does not automatically re-snap its height; inspect slopes.
7. Only once satisfied, tick the review checkbox and choose
   **Approve Preview for Existing AC Export**. Approval refuses road/building
   overlap introduced by moving whole assemblies or the map-wide preview.
8. Use original **Prepare AC Source Package → ksEditor → KN5 → Build
   Metres-Corrected Install ZIP**. If the original export panel is absent after a
   restart, run the unchanged TownBuilder 0.5.6 script to register that panel,
   NOT to generate the town again. Never manually rescale for AC.

## Data, cache and the warning

OSM road names are real mapped strings. Pole positions, arrangement, style,
dimensions and final mesh-fitted verge locations are inferred, not surveyed.
Mapped controls retain their OSM source IDs internally. A mapped signalised
junction can receive inferred approach-light geometry, labelled as such. Unmapped
STOP/GIVE WAY/signal controls are not invented to fill in missing data.

The exact original v8 validated road cache is reused read-only where available.
No DEM/aerial/building download is repeated. A separate automatic tagged-control
request is cached under `streetside_cache/`; subsequent offline reuse is supported.
If requests fail, cached names can still build but controls are explicitly marked
incomplete. Click Build later with **Offline OFF** to retry. No API key, pip,
external font/model installation or manual town-specific pack is required.

Downloads are synchronous and can pause Blender. With cached roads the control
request tries two endpoints with 25-second socket timeouts each; these are not
a guaranteed total wall-clock bound. If no exact road cache is present, automatic
full-road acquisition is needed. Malformed/partial cache responses are rejected;
existing cache files are preserved and valid recovery files are separate.

## Safe regeneration and export

The preview stays outside the base export collection until approval. A complete
new set is constructed before the previous preview is archived. Old manual edits
stay in hidden archives outside the export tree; they are not merged into the
new automatic layout. Archives consume memory/disk. There is only one approved
export-active Streetside set. No object/data deletion is used for regeneration.

`STREETSIDE_PLAN_*.json` Blender Text datablocks record mapped IDs, original and
fitted positions, road gap, inferred flags, post/blade reduction, skipped items
and data completeness. IDs are internal provenance, never required user input.
The UI reports placed counts, not a guarantee of a complete real-world inventory.

Frozen baseline read: `ashleyoddi847-ydcwm/assetto-corsa-tools/townbuilder-portable:v8`
(0.5.6), source SHA256
`1f2448823b6981e60ad84177de069429aa327142b6b81525befa9ad8b6fe9358`.
Not the old v5 page. Geographic origin: `scene['tb048_project']` latitude/longitude.
`x=(lon-lon0)*111320*cos(radians(lat0))`, `y=(lat-lat0)*111320`.
**X east, Y north, Z up; one Blender unit = one metre.**

Pole bases sample existing scene surfaces, avoiding DEM datum mismatch. Approval
links only companion geometry under `scene['tb2_collection']`; the unchanged
prepared exporter recursively copies visible mesh/empty objects at world transforms.
Lettering/borders/lenses are actual meshes because this exporter flattens other
materials into diffuse PNGs. Original axes, texture sidecar, 48,000-corner limits,
the recovered 100x intermediate and final KN5 metres correction remain unchanged.
Lights are static scenery: no animated phases, AI, CSP controls or collision promise.

## What is and is not tested

67 automated tests pass in the assistant environment: deterministic planning,
name-post grouping/repeat suppression, broad and offset road-footprint fixtures,
conservative board clearance, no-safe-position skips, building/assembly exclusion,
approval-source checks, cache/failure handling and saved-scene settings recovery.
Coordinates/roads/names in fixtures are synthetic, network responses are mocked.
Baseline source checksum, syntax, ZIP integrity and uploaded ZIP bytes are verified.

**Not tested here:** actual Blender 5.2.2 UI/mesh generation, your town's geometry,
live Overpass availability, FBX, ksEditor, KN5 normalisation or Assetto Corsa.
User screenshots validate 0.2.1's runtime build, not 0.2.2's new placement.
The radius search is a conservative approximation, not a surveyed kerb detector.
Complex bridges/roundabouts/grade separations and unsupported controls may be skipped.
Some safe candidates may be on grass/private frontage; visually inspect them.

Before exporting, inspect representative intersections at street level. In
ksEditor check ksPerPixel, correct txDiffuse, no NULL/FBX_MATERIAL/missing textures
and no vertex-limit warnings. After original metres correction, check pole size
and both driving directions in original AC. Keep the first successful validation
package separate before doing a final full-town install.

OSM data: **© OpenStreetMap contributors, ODbL 1.0**.
https://www.openstreetmap.org/copyright
Retain attribution when sharing generated scenery; derived database distribution
can carry additional ODbL obligations.

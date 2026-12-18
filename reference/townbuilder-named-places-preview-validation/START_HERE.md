> Historical source documentation, retained for reference. For this nine-tool distribution, root installation instructions and each tool's LATEST_STATE_NOTES.md override old filenames/status claims. Not new runtime validation.

# Named Buildings — Gap Filler (Test Build 0.2)

**Separate installer. No TownBuilder map rebuild required.** This adds simple
missing-building placeholders; it does not reconstruct real branded premises or
replace/delete your existing buildings. Master 1.1 and the other tools stay as-is.

## Install — please restart Blender
1. Save a backup of your `.blend`.
2. Update the SAME Named Places add-on using **Install from Disk** and
   `Named_Building_Gap_Filler_TEST.zip`. Do not install the outer master.
3. Close Blender completely and reopen your saved map. Python can retain the old
   add-on code in a running session even after reporting a ZIP was installed.
4. In **N > Named Places**, confirm the header says
   **Named Buildings — Gap Filler 0.2 TEST**. If it still says “Named Places 0.1”
   or has no Fill Missing Buildings button, stop: the old code is still loaded.

Installation/enabling alone does not scan, generate, approve or alter the map.

## First test
1. Check the displayed origin and full map width match this map.
2. Leave the starting dimensions at 12 m depth, 9 m isolated-shop width, 4 m
   height, 26 m maximum row spacing. These are visibly inferred parameters,
   NOT dimensions looked up from a business name. Adjust for another scan if
   needed; changes do not automatically alter existing output.
3. Click **Fill Missing Buildings — Whole Map**. Wait for download/processing.
4. Inspect **Missing Buildings — Preview** in the Outliner:
   - **Orange/brown material:** inferred shop/strip outline.
   - **Grey material:** mapped footprint, simple placeholder height/flat roof.
   - Object names use business/place names, not source IDs. Multiple tenants
     of one mapped shell share one object; names are retained in its metadata.
5. Inspect the block, road clearance and rear access in top view and perspective.
   Materials must be visible in Material Preview to show the colour distinction.
6. Only if satisfied, click **Approve Gap Buildings for Export**. This approves
   the CURRENT BATCH, not just the selected object. Approval rechecks overlap
   with existing buildings/roads/paved surfaces and other chunks.

Unapproved previews and archives remain outside the original export hierarchy.
Names-only lookup remains available below the gap-filler controls; the new
building preview itself does not automatically regenerate the old label overlay.

## What it builds and what it skips
- Reads this saved map's own coordinates/extent; there is no default town,
  fixed business list, required business ID or manual scan/chunk selection.
- Checks actual generated HOUSE meshes. Existing shell coverage is retained,
  including multiple tenants within one shell. Unsupported edited HOUSE meshes
  conservatively block infill using their bounds instead of being ignored.
- Prefers mapped building footprints; multiple tenants deduplicate to one shell.
  Mapped multipolygons/holes are processed without filling courtyards.
- Where a name has only a point, proposes a street-aligned simple box. Nearby
  same-side points along the same mapped road can form touching strip sections.
  It does not turn every named park, ATM, parking lot or site boundary into a
  building. Inactive/conflicting/date-review listings are held out.
- Different frontages can meet at a corner; crossing-road blockers and existing
  structures are trimmed away. It does NOT reliably reconstruct every corner L
  or automatically infer a complete roof from scattered pins. If the corner
  does not meet, edit the mesh preview or adjust dimensions/rebuild; report it.
- Preserves existing geometry; subtracts existing-building, road and available
  mapped paved-surface areas from proposed geometry. Partially present mapped
  shells can get only the missing portion, not a second overlapping shell.
- Uses actual ground/road surface hits, not roof heights or a zero-datum guess.
  Missing ground hits, over-3 m ground variation and excessive fragmentation
  are reported/skipped rather than creating floating buildings.
- Explicitly labelled inferred strip depth, orientation and chunk boundaries are
  not exact tenancy boundaries, architectural measurements or surveyed entrances.

## Delete/rescan/edit
- You may delete this tool's preview and scan again. A stale saved reference to a
  deleted collection no longer blocks either lookup or gap scans.
- Successful regeneration archives only this tool's previous active preview,
  retaining its meshes and manual edits, hidden and outside export. Edits are
  NOT transferred automatically into the new generation.
- Empty/failed builds retain the previous successful active preview. Failed or
  empty stages can remain hidden for inspection; nothing is automatically deleted.
- Foreign/shared/nested objects or collection links inside an owned batch still
  block rebuilding/approval. That is different from deleting a preview entirely.
- Approved infill is detected on later scans to avoid duplicating it. For safety,
  edited approved infill can block nearby proposals with its bounding rectangle.
- To withdraw approval, select one building from that approved batch and click
  **Return Selected Approved Batch to Preview**. It returns the WHOLE BATCH,
  without deleting meshes/edits. An existing active preview must first be moved
  aside/archived outside the original export hierarchy or deleted by you.

Use Edit Mode on the generated mesh to adjust a section without moving the
complete map. Different clipped subparts within one object may be disconnected;
use normal mesh selection/editing. No pedestrian alleys are deliberately inserted
between strip chunks, but inferred placement can still leave inaccurate seams.

## Access, caches and evidence
Official OSM map API first, automatically tiled; named-place/building/site/road
Overpass fallback and relation completion. Acquisition runs in the background;
scene geometry/collision processing is on Blender's main thread and can pause
the UI on a large map. ESC cancels acquisition after an in-flight request returns;
do not close Blender mid-build or repeatedly start a scan.

Existing portable `named_places_cache` stays intact. Offline uses valid matching
caches. Moved/cache root is optional for a moved output folder; it does not modify
TownBuilder's original output path. No Google account/API key, fixed-town payloads,
paid model service, or chat network grants are required by the installed tool.

Detailed proposal/skip reasons are in the Text Editor's newest
**Missing Buildings — Report.json**. It is an OSM snapshot, not a complete or
independently verified business directory.

## Export and validation honesty
The original prepared exporter is NOT patched: -Z/Y axes, 48,000 triangle-corner
partitioning, flat-colour non-ground materials, 100x intermediate and final KN5
metres correction remain unchanged. Do not manually pre-scale. After approval,
use your normal Prepare AC Source Package -> FBX -> ksEditor -> corrected KN5 ZIP
route. Audit FONT labels remain outside the approved infill batches.

This is an early test build. Deterministic geometry/parser tests and mocked
Blender collection/rollback tests are not actual Blender validation. No independent
Blender runtime, FBX, ksEditor, KN5 or game test was performed for this version.
Previous user screenshots show the older LOOKUP preview running in reported
Blender 5.2.2 LTS; they do not validate this new mesh/approval implementation.

Known limits: road widths and missing roof depths can be inferred incorrectly;
unmapped driveways/courtyards/parking cannot always be protected; nearby buildings
renamed beyond the frozen HOUSE convention may not be identified. Trees/scenery
are not removed or relocated. Missing service/site boundaries, multi-storey
tenancies and street alignment can need manual review. No guaranteed L shape,
exact branch appearance, complete coverage or in-game compatibility is claimed.

© OpenStreetMap contributors / ODbL: https://www.openstreetmap.org/copyright
No Google imagery, business logos, photographs or third-party asset packs bundled.

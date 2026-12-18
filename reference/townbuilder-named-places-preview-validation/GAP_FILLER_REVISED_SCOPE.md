> Historical source documentation, retained for reference. For this nine-tool distribution, root installation instructions and each tool's LATEST_STATE_NOTES.md override old filenames/status claims. Not new runtime validation.

# Revised user scope: Named Building Gap Filler

## User direction — 2026-11-25, 16:02–16:09 UTC
User reports comparing the illustrated shop block against aerial reference and
confirming that the base map lacks building geometry there. They now prefer
simple named-building infill over replacing generated buildings with faithful
branch reconstructions.

Desired normal workflow: saved map coordinates -> whole-map named-place lookup
-> inspect existing scene buildings -> keep existing buildings -> propose missing
placeholder geometry -> editable preview -> explicit export approval.

User supplied an aerial screenshot and corresponding Blender preview for a dense
retail block. The aerial shows near-contiguous shop roofs around a corner and
along a frontage, with access/parking behind. User accepts a simplified L-like
mass split into touching chunks for this example, rather than artificial walking
gaps between each shop. It is not an instruction to copy imagery into assets,
an exact surveyed footprint, or a town-specific polygon to bundle in the tool.

## General modes
1. Existing building at the named location: keep it; report existing. An existing
   multi-tenant shell covers multiple names without one new building per pin.
2. Missing standalone building with usable mapped footprint: simple extrusion of
   that footprint; heights/roof form inferred unless source-supported.
3. Missing dense retail strip: a proposed shared envelope with simple frontage
   chunks. Straight rows, corners/Ls and separate rows depend on source geometry
   and site context, not a forced universal shape or named-town special case.
4. Only name/point, insufficient footprint evidence: clearly inferred proposal
   requiring review, or unresolved if no safe envelope can be established.

## Strip model
- Treat the building strip as the massing unit; tenant names are annotations or
  provisional frontage sections, not proof of separate freestanding premises.
- Prefer actual source footprints; otherwise infer frontage alignment/depth only
  when evidence/context supports a plausible envelope. Business points alone
  do not establish roof depth, precise boundaries, entrances or number of shells.
- Chunk cuts are seams/divisions; no invented pedestrian alleys between shops
  that form a continuous strip. Do not claim precise tenancy boundaries.
- Preserve genuine roads, access lanes, driveways, parking and courtyards.
  Proximity alone must not merge shops across a street or fill a whole block.
- Avoid overlaps with existing buildings; partly present strips need partial
  infill/review, not duplication or replacement of the existing whole structure.
- A corner L is an allowed result, not a default or hard-coded template.

## Preservation and UX requirements carried forward
- Whole-map, coordinate-driven use anywhere; no fixed business IDs/town payloads.
- Existing four tools/master/exporter remain frozen and unrelated geometry stays
  untouched. Installation alone does not scan or alter the map.
- Human-readable names; stable source/cluster identity in metadata only.
- Delete preview and rescan must work. A stale missing npv_preview pointer should
  not demand reconstructing a deleted hierarchy. This is a known required fix;
  not implemented in the released Revision 1.
- Regeneration retains remaining tool-owned edits in excluded archives. No
  destructive cleanup of originals, foreign content or user caches.
- Re-scans detect owned prior/approved infill to avoid duplicating it.
- Failure leaves prior output intact. Preview stays outside export until explicit
  approval. Newly added placeholders need no suppression of existing originals.
- Keep discovery preview as a reusable component of the gap filler; separate
  future master inclusion remains an option, not a current master change.

## Acceptance scenarios
- Standalone existing shop: zero new overlapping building geometry.
- Standalone missing shop: editable, named placeholder with geometry provenance.
- Multiple tenant points inside an existing shell: zero duplicate shells.
- Missing continuous strip: contiguous simple envelope/chunks, not a row of
  detached boxes separated by invented walking gaps.
- Two perpendicular frontages around a corner: possible L proposal without
  filling the rear parking/access area.
- Two rows across a road: never merged into one shell.
- Partially missing strip: no overlap or removal of existing sections.
- Missing preview collection after manual deletion: fresh scan remains possible.
- Different geographic map: same installed code reads that map's own origin.

## Release status
Gap Filler 0.2 TEST is now packaged separately as
`Named_Building_Gap_Filler_TEST.zip`. It adds mapped/inferred mesh infill,
same-frontage touching strip sections, explicit reversible batch export approval,
deduplication against approved output and missing-preview-pointer recovery.
It does NOT replace/suppress originals, guarantee corner L reconstruction,
provide faithful branch branding or change the master/four installers.

183 automated tests pass, including deterministic geometry/parsing and mocked
Blender collection transaction/rollback checks. Two historical OSM areas replayed
offline with synthetic mapped shells present/absent and flat ground for extrusion;
these are NOT actual scene/ground or Blender runtime tests. No actual Blender,
FBX/ksEditor/KN5/game test was performed for the gap filler. See its validation
receipt and install/restart instructions. Discovery pins alone remain insufficient
evidence for surveyed missing footprints.

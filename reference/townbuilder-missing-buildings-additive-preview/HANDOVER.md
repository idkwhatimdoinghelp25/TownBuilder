> Historical source documentation, retained for reference. For this nine-tool distribution, root installation instructions and each tool's LATEST_STATE_NOTES.md override old filenames/status claims. Not new runtime validation.

# Handover — Missing Buildings 0.3.0, Name Fill

## User's revised direction, 2026-11-25
"if it is a named building with no building, it gets a placeholder house just
like every other building in this track. your job is to fill the shoes not tie
the laces. aria from subtool named building placemnent has that job"

This explicitly supersedes the former no-footprint/no-house requirement for
THIS subtool. Use generic estimated houses at named indoor premises. Do not
continue requiring Microsoft footprints, infer facade details or revise names.
Separate naming/placement agent owns that refinement. Original map/Master stays
unchanged. Arbitrary saved maps/coordinates, not one town.

## Prior investigation / failed field handoff
0.1 was OSM-only; user saw 28 previews but no missing shop block. Original
source replay showed the block inside a Microsoft footprint wrongly suppressed
by the original bbox duplicate filter. Exact source replay totals 1818 built /
236 skipped match their report. 0.2 subtracted protected footprints from ML
outlines; source replay recovered 3888.7 m², 80 Python/simulated tests passed.
User still saw no target block, reported no small summary and another 80k-line
report. Actual running version and exact field rejection are UNRESOLVED. Do not
claim 0.2 worked in Blender or the source replay inspected their actual scene.

## New 0.3 default path
UI visibly versioned 0.3.0, action Fill Names With Placeholder Houses.
Reads active npv_preview roots with npv_feature, npv_kind AUDIT_MARKER_NOT_ARCHITECTURE;
uses current world XY, never modifies them. If no supported active markers,
falls back to coordinate-routed OSM names. No Microsoft download required.
Indoor named premises only; check actual supported footprints at the point.
No house there -> centered estimated 8×10 m, adjustable default 3 m high.
Shrink (never move name) if protected geometry or sampled road edges conflict.
Explicit road/terrain/unknown-obstacle failures remain review cases. Shares
one proposed house for names already covered by it; repeat previews protected.
Legacy planners remain packaged for regression only, not UI action defaults.

The Copy Small Summary button writes bounded <=60KB diagnostic JSON to the
user clipboard. New name-fill reports are compact, not full scene dumps.
No editor/workspace manipulation. The user had repeated trouble switching
Blender panels and clipping; do not send them to the Python console casually.

Preserve original Master 1.1/four installers; same separate development artifact
collection, new immutable version. Old artifacts remain. Render-disabled preview
outside export. No deletion, export approval or master integration requested.

## Pending
User's first real 0.3 install/run/screenshot+clipboard summary. Automated tests
and source-snapshot replay do not replace Blender runtime/export testing.
Do not promise all names will fill despite true physical obstacle/terrain
errors; use explicit per-name statuses. No facade/tenant/sign/label refinement.

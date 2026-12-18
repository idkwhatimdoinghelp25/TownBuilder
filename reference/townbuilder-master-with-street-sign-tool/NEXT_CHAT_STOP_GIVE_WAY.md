> Historical source documentation, retained for reference. For this nine-tool distribution, root installation instructions and each tool's LATEST_STATE_NOTES.md override old filenames/status claims. Not new runtime validation.

# New-tool brief: STOP and GIVE WAY only

## User's agreed split

The current TownBuilder Streetside 0.2.2 companion is accepted for now for
street-name signs and is bundled alongside the frozen master as **Street Sign
Tool**. The user wants a NEW chat and a SEPARATE tool solely for STOP and GIVE WAY.
Traffic lights and further street-name-sign development are outside this new scope.

## Pinned sources

- Project: `ashleyoddi847-ydcwm/assetto-corsa-tools`.
- Frozen master: `townbuilder-portable:v8`, TownBuilder 0.5.6.
- Master artifact digest: `de9d27b84576b53bf5f2fa3afc562b7f`.
- Master source `townbuilder_standalone.py` SHA256:
  `1f2448823b6981e60ad84177de069429aa327142b6b81525befa9ad8b6fe9358`.
- Current street-name companion: `townbuilder-streetside-validation:v3`, 0.2.2.
- Companion digest: `5474b51e78563c863a1d6d1c8a1b43bb`.
- Companion ZIP: `TownBuilder_Streetside_022_VERGE_FIX.zip`.

## Preserve

Keep both existing tools/downloads, base geometry and existing export behavior
unchanged. The new tool needs its own module, operators, settings and ownership
namespace so its regeneration/archive process cannot replace street-name signs.
Do not mutate the old companion to become this new tool.

## Integration facts to verify in the pinned sources

- `scene['tb048_project']`: JSON geographic origin; X east, Y north, Z up.
- Local metres: `x=(lon-lon0)*111320*cos(radians(lat0))`;
  `y=(lat-lat0)*111320`.
- `scene['tb045_expected_width_m']`: full map width.
- `scene['tb2_collection']`: generated map/export collection.
- `scene['tb2_output']`: original build output folder.
- Saved scenes may not have runtime `scene.tb048` after restart. Recover raw
  settings/project-verified manifests as the current companion does.
- Actual generated `1ROAD*` footprints can differ from OSM inferred alignments.
  Check real scene asphalt/house geometry; do not place controls using OSM widths
  alone. Missing safe verge position should skip/report, not place on the road.
- Prepared exporter includes visible MESH/EMPTY objects recursively in child
  collections. Keep preview separate until approved, then integrate without patches.
- Use mesh lettering/material geometry: non-ground textures are flattened to
  flat-colour PNGs by the original prepared exporter.
- Preserve original FBX axes/units, 48,000-corner partitioning, the 100x intermediate
  convention and original final KN5 metres correction. No manual pre-scaling.

## Critical unresolved issue

User-reported 0.2.2 generated 76 name posts / 123 blades but control acquisition
failed: 0 STOP, 0 GIVE WAY and 0 lights with an explicit partial-data warning.
This is NOT evidence that the map has no mapped controls. Investigate acquisition,
cache payloads and OSM control/direction semantics before claiming STOP/GIVE WAY
coverage. Never fill missing evidence with unlabeled invented road rules.

Desired behavior: automatic coordinate-driven downloads, reusable portable caches,
real mapped STOP/GIVE WAY evidence where available, clearly separated inferred
placement/direction, editable objects and idempotent active output. No manual town
packs or required node IDs/chunk selection. Respect Australian left-hand traffic.

## Evidence and limits

User used Blender 5.2.2 LTS and accepted the current street-name preview as good
enough/editable later. The distant screenshot does not prove every verge position.
The 0.2.2 companion passed 67 automated synthetic/mocked Python tests; actual
Blender runtime of its new geometry was user-reported, not run in the assistant.
No end-to-end FBX/ksEditor/KN5/Assetto Corsa validation or successful control
download has been demonstrated. Be explicit about what needs checking on PC.

Start the new tool with a small validation case before declaring map-wide
STOP/GIVE WAY placement ready; do not impose manual geographic IDs as normal UX.

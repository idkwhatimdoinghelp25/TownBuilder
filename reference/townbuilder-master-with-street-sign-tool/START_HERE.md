> Historical source documentation, retained for reference. For this nine-tool distribution, root installation instructions and each tool's LATEST_STATE_NOTES.md override old filenames/status claims. Not new runtime validation.

# TownBuilder Master Portable + Street Sign Tool

Two separate tools, packaged together for convenience. No generator, companion
source code, previous artifact or existing download has been overwritten.

## Master Portable

`Master Portable/TownBuilder_056_FINAL.zip` is the unchanged TownBuilder 0.5.6
release from `ashleyoddi847-ydcwm/assetto-corsa-tools/townbuilder-portable:v8`.
The original source, guides, release validation and checksums are alongside it.
Use its existing generation and prepared FBX → ksEditor → KN5 → metres-corrected
install ZIP workflow. Do not substitute this outer tools bundle for an AC track ZIP.

## Street Sign Tool

`Street Sign Tool/TownBuilder_Streetside_022_VERGE_FIX.zip` is the unchanged
0.2.2 companion from `townbuilder-streetside-validation:v3`, labelled here as
**Street Sign Tool** for its accepted street-name-sign use.

Install that INNER companion ZIP in Blender, not this outer bundle. Its Blender
panel/module still uses the original name TownBuilder Streetside 0.2.2; this is
a packaging label, not another add-on or a code/UI rename. Do not install a second
copy if 0.2.2 is already installed. No map regeneration is needed for existing towns.

This packages the user's accepted street-name-sign preview, not a claim of finished
STOP/GIVE WAY/traffic-light support. The unchanged code still contains its earlier
control-related options, labels and warnings; those have NOT been removed or
promoted to validated features by this bundle. Control acquisition was unavailable
in the reported test. New STOP/GIVE WAY work belongs in a separate tool/chat.

Mapped road names are OSM-derived; pole placement, styling and dimensions are
inferred and editable. Rebuilding archives previous sets and does not merge edits.
Save your .blend before another pass. Existing export approval is still required.

## Validation and limits

- Both input releases are pinned; bundled input files are byte-for-byte copies.
- This bundle adds packaging, labels and a handoff note only, not new tool logic.
- Companion release included 67 automated Python tests. Its original test report
  is retained; this packaging operation does not imply a new Blender/AC test.
- User screenshot showed a completed 0.2.2 Blender preview with 76 name posts and
  123 blades. STOP/GIVE WAY/lights were zero with an explicit partial-data warning.
- Another coordinate set, live control acquisition, complete FBX/ksEditor/KN5
  export and an Assetto Corsa drive with this companion remain unverified here.
- No town-specific packs, credentials, game/editor binaries or new dependencies
  are bundled. Existing caches and original downloads remain intact.

`BUNDLE_MANIFEST.json` records pinned sources and per-file SHA256 hashes.
`NEXT_CHAT_STOP_GIVE_WAY.md` is the brief for a separate STOP/GIVE WAY-only tool.

OSM attribution: © OpenStreetMap contributors, ODbL 1.0.
https://www.openstreetmap.org/copyright

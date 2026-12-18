> Historical source documentation, retained for reference. For this nine-tool distribution, root installation instructions and each tool's LATEST_STATE_NOTES.md override old filenames/status claims. Not new runtime validation.

# TownBuilder Traffic Light Tool 0.1.0 — separate PC-validation candidate

**Light sets first.** This version builds static, editable pole-and-three-lens
assemblies from mapped signal evidence. It does not implement switching phases,
emission, CSP configuration, AI compliance or traffic simulation. CSP is not
required for this placement version. Generic styling is not a surveyed or
certified Australian signal asset.

## Install ONLY the separate traffic-light ZIP

1. Save a backup copy of the current `.blend` and fully exit Blender.
2. Download `TownBuilder_Traffic_Light_Tool_0.1.0_INSTALL_THIS.zip`.
3. Blender > Edit > Preferences > Add-ons > Install from Disk: install that ZIP
   directly (do not extract it first). Enable **TownBuilder Traffic Light Tool**.
4. Restart Blender and open the existing generated map in Object Mode.
5. In a 3D View press **N > Traffic Lights**. Check **TRAFFIC LIGHT SETS 0.1.0**.
6. Click **BUILD WHOLE MAP — TRAFFIC LIGHT SETS**. No town name, node ID,
   intersection selection, chunk selection or master regeneration is required.
7. Inspect the complete preview. Select a `TL_SET_osm_*` empty in the Outliner
   to move/rotate a whole set. Individual mesh parts remain editable. Keep roots
   upright, unparented and at scale 1. Keep mesh parts parented to their set.
8. Check ground contact, face direction, road/building clearance and possible
   legacy Streetside light duplicates. Read the latest report for skipped
   evidence. Tick the review checkbox, then **Approve Preview for Existing AC Export**.
9. Use the original TownBuilder **Prepare AC Source Package → FBX → ksEditor →
   KN5 → Build Metres-Corrected Install ZIP** route. No manual pre-scaling.

**Do not reinstall/rebuild the master, regenerate your map, or replace either
existing companion to use this tool.** Its module is `townbuilder_traffic_lights`;
operators/settings/collections use only this new tool's namespace.

## What “sets” means here

Each supported mapped directional road approach gets one generic pole and signal
head with separately editable red, amber and green lens meshes. This is NOT a
claim about the number of real poles, overhead heads, repeated heads, turn-arrow
heads or their exact positions. Lenses are dark coloured materials, not lit
simultaneously and not a working red/amber/green sequence.

A junction-centre signal tag can generate labelled inferred incoming-arm sets,
respecting mapped one-way travel and Australian left-hand placement. Nearby
mapped approach signals on the same connected arm suppress an extra inferred
set. Complex/ambiguous branches, split-way direction associations, numeric/both
directions, and absent direction on two-way roads are reported rather than guessed.
The first version deliberately does not infer operational rules, turning phases,
timings or pedestrian signal head layouts.

Crossings are retained as context, not converted into extra vehicle heads.
Pedestrian-only, busway/restricted-road, bridge/tunnel/roundabout and off-way
signals without a supported association are reported/skipped. An off-way signal
point is not silently snapped to whichever road happens to be nearest. This
conservative association is a known coverage limitation of 0.1.0.

## Coordinates, acquisition and mesh placement

The tool reads saved `tb048_project` and `tb045_expected_width_m` metadata even
without the original script's runtime settings registration. It reads
`tb2_collection` and `tb2_output` without changing them. Coordinates match the
frozen engine: metres, X east / Y north / Z up. Supported half extent: 30–3,200 m.

First acquisition route: official OSM bounded map API GETs, automatically tiled.
Second route: signal/crossing-specific Overpass inventory plus highway member
geometry, using two fallback endpoints. No old STOP/GIVE WAY-only query is used.
Whole-map completion is required: a missing/invalid tile blocks the new preview,
not a silent partial build. Complete empty evidence and unavailable data are
different results. Neither means every physical light is accounted for.

Downloads run off the Blender UI thread; scene and mesh work stays on the main
thread. ESC cancels preview construction. An in-flight request can finish caching
only. The map identity is checked again before construction. Public APIs may
still fail or be overloaded; the report includes errors and diagnostic receipts.
Requests are sequential, capped at 16 MiB, 50-second map/30-second Overpass socket
timeouts, with one retry for transient failures. Large maps may take minutes.

Portable, query/bounds-specific downloads and append-only receipts go under
`<cache-root>/traffic_lights_cache/`. **Offline** uses only matching valid caches;
**Refresh** appends new versions and retains old ones. Existing tools' caches are
not read as signal inventories, overwritten or removed. If a saved folder moved,
set **Acquisition / placement options > Moved cache root**; no map rebuild needed.

Fitting uses actual `1ROAD*`, `1GRASS*`/`1DIRT*`/`1CONCRETE*` and `HOUSE_*` meshes,
not OSM road-width tags. It searches the AU-left verge within 12 m lateral and
3 m along the approach. No safe position/ground means skip/report, not forced
placement. Geometry with unsupported surface/building modifiers or constraints
blocks verified placement rather than applying/changing your map. Building
classes other than the frozen engine's `HOUSE_*` naming are not recognized.

## Preservation and approval

Preview collections sit directly under the scene, outside `tb2_collection`.
Approval rechecks geometry, map identity, ownership, ground contact and visibility
before linking this preview under the existing export collection.

Rebuilds archive only the tool's previous preview. Earlier approved sets remain
active until another preview is approved, then are archived outside export.
Archives retain objects, meshes and manual edits; regeneration does not transfer
those edits into a new set. No prior output or cache is deleted. Failed/empty
builds leave previous preview and approved output in place. Foreign objects,
nested collections or unexpected cross-scene links block archival/relinking.

The frozen Streetside 0.2.2 tool retains legacy lights. This tool reports its
detectable signal roots and potential nearby duplicates but never removes,
hides, edits or automatically resolves the old tool's objects. Check visually
before approving both outputs. Moved/renamed/untagged legacy objects may escape
automatic warnings.

Reports are appended as `TL_REPORT_*.json` in Blender's Text data. The panel's
**Open Latest Traffic Light Report** switches that area to the Text Editor;
use Shift+F5 in that area to return to 3D View.

## Export remains frozen

No prepared exporter, FBX axes (-Z forward / Y up), metric scene units,
48,000-corner partitioning, 100× intermediate convention, final KN5 metres
correction, existing output directory or install route has been patched.
Do not manually scale the new objects or map. Single-colour mesh pieces use
explicit materials and UV layers, compatible in design with the current
flat-colour texture export. Blender shader emission/animation is not promised:
the pinned exporter writes `ksEmissive=0` and FBX `bake_anim=False`.

## Exactly what has and has not been tested

See `VALIDATION.json`, `TEST_RESULTS.txt`, `SOURCE_REPLAY.json` and
`PRESERVATION.json` beside the installer in the release artifact. Tests include
deterministic Python, mocked network/cache checks, execution of actual adapter
functions against minimal Blender API doubles, syntax and ZIP integrity checks,
and planning against two real official-OSM responses downloaded during review.
The source diagnostic areas are historical examples, NOT proof of the currently
open scene's coordinates or current scene mesh fit. Their coordinates and raw
hashes are recorded in evidence outside the installer. No town data is bundled.

**This candidate has not run in real Blender (including the user's reported
5.2.2 LTS), FBX/ksEditor, KN5 conversion or Assetto Corsa.** Main-thread mesh
creation, saved-scene reload, final ground contact, export scale/orientation and
materials require PC checking. The earlier master's 13 adapter tests and
STOP/GIVE WAY's 116 tests do not validate this new tool end to end.

First PC check: open a backup of the existing map, build the WHOLE MAP preview,
inspect placements and the report, save/reopen to check persistence, then approve
only when satisfied. Rebuild once to verify prior edits remain in archives. Use
the original prepared export and test the corrected install in Practice with
one car/no AI. Small automated development fixtures do not impose a one-junction
gate on normal use.

Geographic data attribution: © OpenStreetMap contributors, ODbL 1.0.
Check applicable source-data conditions before redistributing maps/cache data.

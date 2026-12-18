> Historical source documentation, retained for reference. For this nine-tool distribution, root installation instructions and each tool's LATEST_STATE_NOTES.md override old filenames/status claims. Not new runtime validation.

TownBuilder Road Markings 0.2.2 — SOURCE_NODE / HELPER VERSION HOTFIX
================================================================

STANDALONE TEST INSTALLER. Master V8 remains unchanged.

WHAT THIS FIXES
The screenshot from 0.2.1 reports KeyError 'source_node'. The failure was
reproduced locally by sending an older-format, newly generated candidate into
the newer fitter. That proves the failure path, not the exact module state on
the user's computer (the old popup did not include a traceback).

- Reloads bundled planner/placement Python helpers on add-on enable, and checks
  their versions agree with 0.2.2 before registering the UI. This prevents a new
  panel from silently using stale in-memory helper code across upgrades.
- Validates each newly generated candidate before fitting it.
- For older-format candidates only: an absent source_node field can be supplied
  from its exact OSM feature ID, after verifying that node belongs to its current
  road way in this scan's map context. NO nearest-node/location guessing.
- Missing/conflicting/ambiguous candidate information produces a per-candidate
  skipped reason instead of the bare source_node crash aborting the whole scan.
- Unexpected scan failures now record error type, full traceback and helper
  versions in ROAD_MARKINGS_REPORT_*.json for a useful next diagnosis.

DELETED PREVIEWS STAY DELETED
This change concerns dictionaries generated DURING A NEW SCAN. It does not read
saved preview geometry, search old collections, adopt renamed collections or
restore anything deleted. If a saved preview name is missing, it is forgotten.
Fresh output is generated only when YOU click Scan Scene. Old previews are not
required. Existing old/untracked geometry is left alone, not restored or deleted.

INSTALL / UPDATE
1. Save a backup .blend. No town rebuild, Undo or preview restoration needed.
2. Edit > Preferences > Add-ons: disable the existing Road Markings add-on.
3. Add-ons menu > Install from Disk: select
   TownBuilder_Road_Markings_0.2.2_PREVIEW_TEST.zip without extracting it.
4. Enable the Road Markings add-on. It now refreshes its own helper modules.
   If Blender requests a restart for installation, restart it and re-enable.
5. Open your existing generated town, Object Mode, N > Road Markings.
6. Confirm TEST 0.2.2 and click Scan Scene & Build Preview.
7. Inspect the preview, then Accept or Deny. The base town/1ROAD geometry must
   still exist, but no previous marking preview needs to exist.

WORKFLOW / SCOPE
Scan reads saved coordinates/bounds, downloads or reuses audited OSM cache,
and fits supported marking candidates to the original road mesh.
Preview remains outside town export until explicitly reviewed/accepted.
Accept links reviewed paint into the existing town export collection; Deny hides
and retains the current preview outside export. No automatic object deletion.
Missing old accepted-output references do not block new acceptance.
Use the TownBuilder exporter, not an indiscriminate whole-scene exporter.
Save the .blend to persist your decision. Accept/Deny have Blender Undo support.

Generation remains based on 0.2.0's connected-junction/road-edge fitter:
- Supported mapped STOP/GIVE WAY: follow approach to a junction within 100 m;
  estimate mouth from crossing-road width/angle, fit to mesh/upstream width.
- One-way uses full carriageway; two-way uses incoming AU-left lane share.
- Explicit zebras support simple way splits and contiguous carriageway width.
- Optional roundabout ENTRY give-way estimates exclude exit-only one-way arms.
- Existing same-tool mapped/inferred approach duplicates are skipped; unrelated
  third-party/manual/forgotten old paint is NOT automatically deduplicated.

LIMITS (UNCHANGED)
OSM controls/coordinates are not surveyed paint. All positions/dimensions require
visual review; source coverage is incomplete. Complex junctions may be skipped.
No invented zebras at crossings whose type is unspecified. No aerial paint
extraction, centre/double/edge lines, arrows, STOP text, painted islands or
circulating roundabout lane lines. Static scenery, not legal traffic-rule design,
standards certification or functional game traffic rules.
Requires original road transforms/metre scale and saved town identity. Original
1ROAD ground mesh only; bridges/tunnels/unsupported layers excluded. Map half
extent 30–3200 m. Sampling is not proof against sub-sample mesh gaps.
Default "Behind junction mouth" is 1 m; previously saved values may persist.
Final Blender/Assetto Corsa material/export appearance remains unverified.

DIAGNOSTICS / CACHE
The panel names a ROAD_MARKINGS_REPORT_*.json text in Blender's Text Editor.
Reports separate candidates, fitted features, skipped reasons and source audit.
New failed-scan reports include helper versions and traceback: send that report
if a new error appears, rather than having to guess from a short popup.
Moved cache root is optional for a moved TownBuilder cache. Cached-only never
calls the network and needs exact cached bounds; do not combine with Refresh.
ESC cancels download results (in-flight HTTP may finish caching only).
Finish or ESC-cancel a scan before disabling the add-on.

VALIDATION
68 local automated checks passed: 21 planner, 17 synthetic placement,
10 candidate-schema regression, 20 mocked lifecycle/registration checks.
Includes the reproduced missing-source_node case, no-nearest-node guessing,
invalid-candidate isolation, helper reload/version checks and seven tests that
deleted/renamed previews are not searched/adopted/restored.
ZIP CRC/layout/source parsing and uploaded checksums verified.
NOT a real Blender/Windows/Assetto Corsa runtime test or test on your .blend.

DATA
OSM data © OpenStreetMap contributors, ODbL 1.0.
https://www.openstreetmap.org/copyright
Blender requests the saved map area from the official OSM API, Overpass fallback;
no API key. The requested bounds disclose the requested geographic area.
Downloader source_core.py remains byte-identical to V8's STOP/GIVE WAY 0.1.4
core, including stop_give_way_cache reuse. Sign-tool output is not modified.
Installing/accepting this tool never updates any master version, alias or ZIP.

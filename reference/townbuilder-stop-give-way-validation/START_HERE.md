> Historical source documentation, retained for reference. For this nine-tool distribution, root installation instructions and each tool's LATEST_STATE_NOTES.md override old filenames/status claims. Not new runtime validation.

# TownBuilder STOP & GIVE WAY MAP 0.1.4 — mapped text-sign coverage fix

This is a **new independent add-on**, not an update to TownBuilder 0.5.6 or
Street Sign Tool / Streetside 0.2.2. Only STOP and GIVE WAY are supported here.
It creates static editable mesh scenery, not functional traffic rules.

## Important release status

Automated Python tests passed (core tests plus Blender API-double contract
tests); see VALIDATION.json and TEST_RESULTS.txt for exact results. Syntax
compilation passed. **Blender itself is not available in the
build environment.** This add-on has NOT been run in Blender 5.2.2, exported to
FBX, imported in ksEditor, converted to KN5 or driven in Assetto Corsa.
The official OSM map API successfully returned tagged controls in a live check.
This release uses that independent bounded GET first, then automatically falls
back to Overpass if necessary. Live acquisition does not validate Blender geometry.
Treat this as a PC-validation candidate, not a map-wide validated release.

## No town-specific setup — any generated map in the supported size range

The tool does not need to know your town name. Each click reads the CURRENT
scene's persisted geographic origin and map width and constructs that area's
requests automatically. There are no fixed town coordinates, bundled town
payloads, manual node IDs, town packs or chunk-selection steps in the installer.
Switching to a different generated map means different requests/cache keys.
Automated tests cover 12 varied unnamed origins and isolate caches between maps.

## Coverage correction in 0.1.4 — positioning unchanged

Earlier versions ignored mapped `traffic_sign=stop` and `traffic_sign=give_way`
text values, recognizing only the highway form and supported AU sign codes.
0.1.4 recognizes these text values on `traffic_sign`, `traffic_sign:forward`
and `traffic_sign:backward`, including semicolon-separated values. Both the
official-map classifier and the Overpass fallback query were corrected.
`bus_stop`, `stop_position`, warning signs and unrelated tags are NOT treated
as STOP/GIVE WAY evidence. Conflicting rules remain reported/skipped.

Existing full map-API caches retain tagged nodes and are reclassified
automatically; there is no need to delete caches or download a town pack.
Narrower old Overpass point caches cannot satisfy the expanded query.
The position fitting, geometry and export approval logic are unchanged.
Download complete does NOT mean every real sign is mapped in OSM, and mapped
controls can still be skipped for ambiguity or lack of a safe supported verge.

## Install and build the WHOLE MAP

1. Save a copy of your existing .blend using your normal Blender workflow.
2. Leave the existing master portable and Street Sign Tool installed/unchanged.
   Install **STOP_GIVE_WAY_MAP_014_COVERAGE_FIX_INSTALL_THIS.zip** as a separate Blender
   add-on. If updating the earlier STOP/GIVE WAY add-on, update ONLY
   `townbuilder_stop_give_way`, not `townbuilder_streetside`.
3. Open the existing generated TownBuilder scene in Object Mode. No map
   regeneration, town packs, manual node IDs or chunk selection are required.
4. Open the 3D View sidebar tab **STOP Give Way**. Click
   **BUILD WHOLE MAP — STOP / GIVE WAY**. This processes ALL supported mapped
   controls across the entire saved map. There is NO small-case prerequisite,
   intersection selector or one-per-kind cap. It does not invent missing rules.
   The panel header must say **STOP & GIVE WAY MAP 0.1.4**.
   Network work runs off the UI thread;
   actual mesh checks/construction run on Blender's main thread.
5. If acquisition is unavailable, do not interpret zero as absence. The old
   output remains intact. Look at the named **SGW_REPORT_*.json** in Blender's
   Text Editor for server status, error excerpts and the portable diagnostic path.
   Public data services can still fail; retry later if all sources fail.
   ESC cancels the preview; the current
   request may finish caching, but subsequent requests stop.
6. Inspect actual ground contact, left verge, sign face direction and distance
   from asphalt/houses. Select an **SGW_stop_osm_node_*** or
   **SGW_give_way_osm_node_*** empty to move/rotate the whole sign. Mesh parts
   remain individually editable. Keep scale 1 and posts upright. Geometry and
   lettering dimensions are inferred scenery styling, not certified road assets.
7. Tick **I checked positions, facing and ground contact**, then
   **Approve Preview for Existing AC Export**. Approval rechecks actual road and
   house footprints, map bounds, post height and visibility after edits.
8. Revise the map-wide output as needed, then rebuild/review/approve another pass.
   Rebuild preserves this tool's older edits in excluded archives. There is no
   gate requiring you to approve a single intersection first.

## Existing Street Sign Tool — leave it alone

The **Streetside** tab and `SS_PREVIEW_*` objects belong to the separate Street
Sign Tool, not this new STOP/GIVE WAY add-on. Do not replace or regenerate them
to install this tool. We cannot inspect your local installed add-ons from here.

The accepted Street Sign Tool source is Streetside **0.2.2**, not 0.1. If you need
to restore that add-on's code/UI, the artifact includes a separate optional
**Street_Sign_Tool_ORIGINAL_022_UNCHANGED.zip**, byte-identical to the pinned
accepted ZIP (in the prior v1 artifact). Do not install that optional recovery ZIP as the STOP/GIVE WAY tool.
Save your .blend first. It restores add-on code, not any lost object edits; do not
regenerate or delete street-name objects just to change the installed version.

The new STOP/GIVE WAY installer contains ONLY `townbuilder_stop_give_way/`.
The original Street Sign Tool installer contains ONLY `townbuilder_streetside/`.
They do not share operator IDs, classes, settings or ownership tokens.

## Earlier operator hotfix retained

Version 0.1.1 failed with `bpy_struct: attribute "options" ... is read-only`.
That was an add-on bug, NOT an OSM download failure or a missing map setting.
Blender owns `Operator.options`; 0.1.1 incorrectly assigned a settings dictionary
to it before submitting any download. That failed click never reached sign
generation or the archive/export code.

All temporary preview-operator state now uses private `_sgw_*` attributes,
including `_sgw_build_settings`. Regression tests use a read-only `options`
descriptor and exercise invocation, modal completion, download error, cancellation
and duplicate-click handling. They do not substitute for a real Blender test.

Update ONLY the STOP/GIVE WAY add-on with this new ZIP. Keep the .blend and other
tools. If an older header remains after updating, save and restart Blender
so it loads the updated module, then check for the **0.1.4** header and click
**BUILD WHOLE MAP — STOP / GIVE WAY**. No one-intersection step has been reintroduced.

## Export remains the ORIGINAL workflow

Preview collections are outside the base `tb2_collection`, so the original
prepared exporter does not select them. Approval links only this new tool's
owned collection beneath the existing export collection. Use the unchanged
**Prepare AC Source Package → FBX → ksEditor → KN5 → original metres-corrected
install ZIP** workflow. Original -Z forward / Y up FBX axes, scene units,
48,000-corner partitioning, 100x intermediate convention and final KN5 metres
correction are not patched or replaced. Never manually pre-scale these signs.
Lettering and sign colours are meshes/materials, not decals or external fonts.

## Acquisition, evidence and caches

- Coordinates use persisted `tb048_project`, X east/Y north/Z up, and the exact
  master local-metres formula. Width comes from `tb045_expected_width_m`.
- Works without runtime `scene.tb048` registration after reopening a saved map.
  Cache root is recovered from saved raw settings/build location; use **Moved
  cache root** only if the saved folder moved. Existing `tb2_output` is read,
  never changed.
- First source: the official read-only OSM map API, using a bounded GET for each
  automatic tile. It returns tagged nodes and complete road members together.
  No master terrain/roads/imagery is regenerated. Way-member nodes outside the
  requested box are used only for topology, not counted as in-map controls.
- If the first source is unavailable/over-dense/invalid, the tool automatically
  tries the two Overpass services. In that fallback, controls and road topology
  have separate requests/caches. A road-context failure does not erase a
  successful control cache. The master's skeleton-only cache is never treated
  as a tagged control inventory. Failures of ALL sources block the build, not
  silently produce a partial map or fabricated signs.
- Downloads and append-only diagnostic receipts live in the new
  `<cache-root>/stop_give_way_cache/` folder. Copy this folder alongside your
  project to reuse it on another PC. **Offline** uses only exact-query valid
  caches. **Refresh** appends fresh responses without overwriting old files.
  No cache, base geometry or prior download is deleted by this tool.
- Large areas tile automatically (supported half extent 30–3,200 m, subject to
  valid geographic bounds). Requests are sequential and capped at 16 MiB each.
  The official API uses a 50-second socket timeout; Overpass uses 30 seconds.
  One bounded retry is allowed for transient failures; dense-area API limits
  trigger Overpass fallback, not a flood of API requests. A large map can take several minutes;
  ESC stops after the current in-flight request. Failed tiles block preview;
  there is no silently partial map-wide build.
- A complete successful empty query is recorded separately from unavailable
  data. It means no queried mapped evidence, NOT that the real town lacks signs.
- Supported evidence: `highway=stop`, `highway=give_way`, `traffic_sign=stop`,
  `traffic_sign=give_way`, AU R1-1/R1-2 sign tags,
  including `traffic_sign:forward` / `traffic_sign:backward`. Conflicting rules
  are reported and skipped. Untagged intersections never become invented rules.
- `forward/backward` direction is relative to OSM way order. If direction is
  absent, an optional nearest-unique-connected-junction inference is labelled
  explicitly. Disable **Allow labelled inferred direction** for stricter output.
  Numeric/compass/bidirectional ambiguity, all-way layouts, junction-centre nodes,
  off-way poles, bridges/tunnels/roundabouts and unsupported roads are skipped.
  The report preserves their source tags/reasons; skipped does not mean absent.
- Control/context version or position conflicts are reported separately from
  download errors. No forced fusion with stale master node locations occurs.
- AU left-hand approach placement is an **inference**. Search stays on the left
  (12 m maximum lateral, 3 m along-road) and checks actual `1ROAD*`, terrain and
  `HOUSE_*` mesh footprints rather than OSM road-width guesses. No safe verge
  means skip, never place in the road or hop to the opposite verge.
- Modified base surfaces require verified applied geometry; transformed base
  surfaces are rejected because geographic alignment can no longer be trusted.

## Ownership and manual edits

Module: `townbuilder_stop_give_way`. Operators: `stop_give_way.*`.
Settings: `scene.sgw_settings`. Objects/materials/collections use `SGW_` and
`sgw_owner=TownBuilderStopGiveWay-1`. No `ss_*` settings or collections are written.
Rebuild archives only this tool's previous preview AFTER new geometry is built.
Approval archives only its previous active set. Hidden archives remain at the
scene root outside the export hierarchy, preserving manual edits; regeneration
does not transfer those edits to new signs. Foreign objects/nested collections
block replacement. Do not manually link previews or archives into the base map.

## What to report from the next PC test

Send the named SGW_REPORT JSON text, any Blender traceback, and a close view of
the map-wide result, plus a close view showing asphalt edge and sign facing. A completed preview alone
does not validate the downstream FBX/KN5/game pipeline. If network acquisition
fails, its report is useful even without a sign preview.

OSM attribution: © OpenStreetMap contributors, ODbL 1.0.
https://www.openstreetmap.org/copyright

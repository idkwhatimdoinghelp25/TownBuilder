> Historical source documentation, retained for reference. For this nine-tool distribution, root installation instructions and each tool's LATEST_STATE_NOTES.md override old filenames/status claims. Not new runtime validation.

# TownBuilder 0.5.6 — Troubleshooting

**Preserve the current files and completed downloads.** A failed run is useful
evidence; deleting the cache or mixing versions usually makes diagnosis harder.

## The TownBuilder tab is missing / script registration errors

- Save your work. Restart Blender, open the extracted release's
  `townbuilder_standalone.py`, and run it once in the Scripting workspace.
- In a **3D Viewport**, press **N** and look for **TownBuilder**.
- Do not run old and new copies repeatedly in the same session. Internal
  settings/operator identifiers retain historical version names by design.
- Record the actual Blender version and the exact error if this fails.

## Generation fails with HTTP 502, 503, a timeout, or a login page

These are different failures. Do not label all of them "no coverage".

- 502/503: an unsuccessful response from that request path at that time.
- Timeout: the request did not complete within the timeout.
- Login redirect: authentication is being requested, not proof of an outage.
- Successful metadata: the directory works, but imagery pixels remain untested.
- No catalogue records: no records returned for that search, not proof that
  every possible provider has no imagery anywhere in that town.

On 25 November 2026, the research environment received repeated 503 responses
while the user subsequently loaded service metadata AND actual 256x256 and
1600x1600 image exports in their browser. Generation then succeeded on their
PC at two locations. Do not assume a blanket Queensland outage from those
earlier research-environment results. Timing/network-path differences were
not isolated conclusively; no browser-only requirement was established.

For a NEW failure, keep these files under the selected output/source cache root
when present (the precise path is also reported by the tool):

- `LAST_DOWNLOAD.log`
- `LAST_IMAGERY_ATTEMPT.json`
- `LAST_IMAGERY_SOURCE.json` for a successful imagery acquisition
- `LAST_TERRAIN_ATTEMPT.json`

Record version, coordinates, half extent, time and whether the same request
works in a browser at that time. Share diagnostics with support; redact local
user/path details if posting publicly. Do not share cookies or credentials.
Compare the same location, bounds, pixel dimensions and operation—not just
whether an unrelated map viewer or metadata page loads.

Do not disable HTTPS verification or try to work around a sign-in gate.
OpenAerialMap is sparse and the reader intentionally supports only selected
formats; a fallback can legitimately find no acceptable imagery.

## Strict terrain or imagery validation refuses the location

The strict terrain default seeks a named source at 5 m native spacing or
better; an output's pixel/grid count does not establish the source's detail.
Leave **Allow mixed-detail terrain fallback** OFF unless you intentionally
accept unknown/coarser local detail. Turning it on can admit a mixed statewide
terrain mosaic, not magically improve its detail. It never means flat terrain.

For missing imagery coverage/rights, unsupported formats, no-data holes or
insufficient source detail, investigate the report. Do not stretch a small
image, silently switch to a coarse satellite layer, or fill missing pixels to
pretend the same quality was obtained.

## Blender looks stuck while generating or preparing the package

Download, mesh creation, baking and export are synchronous and can make the UI
busy. Preparation explicitly uses a CPU colour bake. Check the console/log for
progress and the last reported stage; lack of repaint alone is not a crash.
On Windows, Blender's **Window → Toggle System Console** can show script output
if that menu is available in your build. Do not press Generate/Prepare again
and create overlapping expectations. Capture the error/stage if it fails.

For diagnosis, start at 800 m half extent and 2048 ground bake. Increasing half
extent doubles width but quadruples area. There is no tool upper extent cap,
but RAM, disk, service limits and fixed output grids remain practical limits.

## Can't find the FBX / there are too many package folders

Use **Open Last Package Folder** in the intended generated map's scene.
Open its `READ_ME_FIRST.txt` and `PACKAGE_REPORT.json`.
The prepared FBX is `source/town.fbx`. Its required KN5 path belongs to the
SAME uniquely named `AC_PACKAGE_*` folder. Do not pick whichever folder is
nearest in Windows Explorer without checking its name/time/project.

## ksEditor shows FBX_MATERIAL / NULL / missing textures

Stop before saving KN5. Confirm `source/` still contains all three together:

1. `town.fbx`
2. `town.fbx.ini`
3. `texture/` and the generated PNGs

Open the correct prepared FBX. Check ksPerPixel, txDiffuse and ksSpecular=0.
Use `MATERIAL_ASSIGNMENTS.csv` to verify mappings. Do not run the historical
material-fix script or assign guessed textures to force completion. Report
the imported material names and editor errors if the sidecar is not honoured.

## ksEditor reports too many vertices / an incomplete mesh

Stop. The prepared exporter uses one material per mesh, unique mesh data and
48,000-corner partitions, but an editor error must still be investigated.
Record the exact object and message. Do not accept a partly imported model,
merge all meshes to "simplify" it, or proceed to KN5 with missing geometry.

## Build Metres-Corrected Install ZIP says KN5 is missing

Open the latest package's `READ_ME_FIRST.txt`. Save/export **town.kn5** to the
exact `required_kn5` location inside its `INSTALL_AFTER_KN5/content/tracks/...`.
Check filename extensions and ensure you are not using another package's file.
If you prepared another package after exporting KN5, the button now expects
the new package. Complete the matching new FBX/KN5 flow instead of guessing.

## Scale / width guard refuses the KN5

Do not bypass it. Check that you used the prepared FBX with no manual unit or
scale changes. The final step expects the 100x intermediate convention, then
corrects a new copy. Installing an already manually scaled model or using
another FBX route can violate that expectation. Keep the package and error.

## Car is huge/tiny, falls through, or spawns wrong in AC

- Ensure you installed the **ZIP inside CORRECTED_***, not the raw
  `INSTALL_AFTER_KN5` folder, source FBX folder, or outer tool ZIP.
- Select the newly generated track identifier in Content Manager; old builds
  can coexist. Inspect `BASELINE_REPAIR_REPORT.json` and your selected package.
- Test Practice with one car and no AI. New geometry still requires collision
  and spawn validation. Do not infer game validity from an error-free export.
- For heading only, change Spawn heading correction and prepare/convert a
  new matching package. Do not silently edit unrelated scale or spawn guards.

## Black/shiny ground, different colours, missing photo textures

Check diffuse PNG assignments and ksSpecular=0 in ksEditor before assuming a
generation problem. Start with neutral exposure/weather/PPfx for comparison.
This workflow does not promise identical Blender and AC lighting. Ground colour
is baked without lighting/shadows. Houses/trees use simplified materials, not
photogrammetry; shader bump/roughness is not exported as AC detail maps.

## Water, bridges, buildings or trees look wrong

These are known reconstruction limits, not problems a KN5 rescale will fix.
No new water correction was added to this release. Only two historical River
Road bridge IDs have the special bank-grade profile logic; other bridges use
the older approximate method. Buildings, roofs, heights, trees and markings
are approximations. Keep an image/location note for a separate geometry fix.

## What to send when asking for help

Generation issue: tool/Blender versions, coordinates and half extent, stage,
exact error, relevant `LAST_*` diagnostics.

Export issue: current package's `READ_ME_FIRST.txt`, `PACKAGE_REPORT.json`,
`MATERIAL_ASSIGNMENTS.csv`, exact ksEditor error/object, and a screenshot of
material/texture settings. Add `BASELINE_REPAIR_REPORT.json` if correction ran.

Game issue: corrected ZIP filename/track ID, screenshot, car/session type,
spawn/scale/collision symptoms and where on the map it occurs. A screenshot
alone does not expose the local files for inspection; provide diagnostics
through chat or an appropriate shared artifact when needed.

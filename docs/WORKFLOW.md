# Working with all nine tools

## Original scene first

Keep the original generated TownBuilder map scene as the editing source. Save a separate `.blend` before experimenting. Most tools rely on its saved origin, map bounds, source collection and original metre-scale ground/road meshes. A tidy copy, imported FBX or `AC_EXPORT_*` scene is not interchangeable with that source scene.

Updating/installing an add-on does not require regenerating a working town. Confirm versions after restarting Blender. Do not run the standalone generator script alongside installed Main.

## Practical sequence

1. Generate or reopen the intended original map in Main. Inspect terrain, roads, water, bridges, scale and basic buildings.
2. Add the supported signs/light furniture you need with Streetside, STOP/GIVE WAY and Traffic Lights. These overlap in scope: check for duplicate legacy controls, not merely successful download counts.
3. Use Named Places / Gap Filler for supported named-premises lookup and estimated infill. Missing Buildings Name Fill is a separate, simpler name-first placeholder preview; do not assume it inherits the other tool's approval/export workflow.
4. Use Quick Resize on selected matching sign/light assemblies, inspecting the captured scope before Preview. Keep/Restore the session before disabling the tool; changes invalidate review and need another visual check.
5. Resize individual original trees BEFORE Tree Fix. Tree Fix's batches have baked placements and are intentionally rejected by per-item Quick Resize.
6. Run Tree Fix in the current original scene only if its topology and workflow fit. Inspect, save and preserve its Restore archives. It is not the older FBX-postprocessor route.
7. Road Markings is experimental and known to produce bad output. Its scans do not require old previews, and deleted previews must not be restored. Only a deliberate Scan creates fresh paint. Inspect and Deny wrong output; absence of a crash is not accuracy.
8. Explicitly approve only reviewed previews for tools that implement export approval. Approval is not implicit from object visibility or a matching sidebar tab. Missing Buildings 0.3.0 does not implement export approval.

## Export

Use Main's existing **Prepare AC Source Package → ksEditor → KN5 → Build Metres-Corrected Install ZIP** route. Start with the guide's modest bake size before large bakes. Each press of Prepare creates a new uniquely named package; finish one package without mixing paths.

The prepared package contains its own `READ_ME_FIRST.txt`, `PACKAGE_REPORT.json`, `source/town.fbx`, `.ini` material sidecar and `source/texture/`. Those files define the exact paths for YOUR package. Preserve them together. Save KN5 to that package's required `INSTALL_AFTER_KN5/content/tracks/<id>/town.kn5` path, then build the corrected track ZIP. Do not install the raw intermediate KN5 as a substitute.

The 1.5.1 Windows long-path hotfix may let an existing failed corrected-ZIP attempt be retried without regeneration or another ksEditor pass if the last-package pointer, report and KN5 still exist. Read the current Main instructions; never paste somebody else's machine-specific recovery path. The hotfix creates a fresh corrected output and does not change external editor/game path limits.

Preserve the source manifests and imagery attribution emitted for the build. Test the selected new track in Practice with one car/no AI; check scale, spawn, collisions and materials. A successful conversion alone is not a drive test.

## Detailed inherited guides

`reference/` contains the frozen engine's export/troubleshooting guides and retained instructions from the relevant source artifacts. They are historical guidance, not new validation. Older standalone-extraction instructions and filenames in those documents are superseded for THIS distribution by the root README and the numbered installable ZIPs. Latest state notes override obsolete status claims.
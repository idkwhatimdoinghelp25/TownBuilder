> Historical source documentation, retained for reference. For this nine-tool distribution, root installation instructions and each tool's LATEST_STATE_NOTES.md override old filenames/status claims. Not new runtime validation.

TownBuilder Quick Resize 0.1.1 — TEST
=================================

Standalone companion for townbuilder-master:v7 / Master 1.5.
Does NOT replace Main, Street Sign Tool, Traffic Light Tool or Master v7.

INSTALL
-------
Save As a separate .blend before testing.
Install 08_Quick_Resize_0.1.1_TEST.zip directly as a Blender add-on; do not unzip it.
Blender 4.2+: Edit > Preferences > Add-ons > menu > Install from Disk.
Older Blender: Edit > Preferences > Add-ons > Install.
Enable TownBuilder Quick Resize 0.1.1 TEST.
Installation hotfix: bl_info now uses a literal dictionary, as expected by
Blender's static add-on metadata discovery. Version 0.1 used dict(...), which
does not pass static literal metadata extraction. No resize behavior changed.
In the 3D viewport press N and open the Quick Resize tab. Object Mode required.
Blender 3.6+ is the declared target; real version/runtime compatibility is untested.

QUICK USE: STREET-NAME SIGNS
--------------------------
1. Expand SS_PREVIEW_... in the Outliner. Select an actual sign or its lettering,
   not the collection row and not SS_PREVIEW_ADJUSTMENTS.
2. In Quick Resize click Use Selected Item. A child mesh resolves to its complete
   sign-assembly parent using the original generator metadata.
3. Keep Affect = Same kind as example. Confirm Within collection = SS_PREVIEW_...
4. Click Capture Matching Items. Read the assembly count. Nothing resizes yet.
5. Overall size = 1.5 makes every captured assembly 50% bigger. Local X/Y/Z let
   you stretch width/depth/height separately. Factors multiply: Overall 1.5 and
   X 2.0 gives 3x X, 1.5x Y and Z. Leave unwanted controls at 1.0.
6. Click Preview Sizes. Adjust numbers and click Preview again as needed.
   Preview always uses captured original scales; it does not compound clicks.
7. Restore Original returns to the session's captured sizes. Keep Current accepts
   the last APPLIED preview (not unapplied numbers). Save your .blend yourself.

TRAFFIC LIGHTS
--------------
Repeat with an object under TL_PREVIEW_... . All matching traffic-light SETS
inside that collection resize around each set's root. A set may contain several
poles/heads: their spacing changes WITHIN that set; the junction anchor stays
fixed. This is not individual head-only resizing.

WHAT IS RESIZED
---------------
Street-name signs match other street-name assemblies, not street lamps/STOP
signs simply because they share a collection. A sign's pole, plates, lettering
and children scale together. Plate-only sizing is not included in this version.
Each root keeps its location/rotation; linked meshes are not edited or made
single-user. Local axes follow each assembly's rotation, not global map axes.
Signs pivot around the generator's assembly root, not their bounding-box center.
Only visible matching roots in the current scene/view layer are captured.
Hidden/excluded siblings are skipped. Children of a captured assembly inherit
its scale, including hidden children; objects shared across scenes are rejected.
Roads/houses remain untouched in default sign/light matching mode.
The map-wide SS_PREVIEW_ADJUSTMENTS parent is never used as a resize target.

FUTURE / GENERIC OBJECTS
-----------------------
Unknown types match exact numbered name families (tree5763 / tree19.001) in the
chosen collection. This is NOT semantic recognition; inspect captured counts.
Whole chosen collection is an explicit advanced option affecting ALL visible
roots there, including roads/houses if you choose their collection. It uses
existing parent hierarchy/origins; it cannot infer missing assemblies or pivots.
Do not choose a whole-map collection unless that broad change is intended.
Instancers resize the instance, not the source collection's individual items.
Joined/batched geometry cannot be resized per item by this tool. In particular,
TREEFIX_LOW_DETAIL batches are rejected: individual tree positions are baked
into their mesh. Resize original trees before optimizing them instead.

SAFETY / LIMITS
---------------
No deletion, joining, generation, file export, game installation or automatic save.
Operators request Blender Undo; real Undo behavior has NOT been runtime-tested.
Session baselines use scene properties. Keep or Restore before disabling or
upgrading the add-on; disabling removes its Restore data but leaves object sizes.
Do not reparent/rebuild/regenerate objects during a captured session. Manual scale
edits are detected and rejected rather than overwritten: undo those edits first.
Linked/overridden, multi-scene, scale-locked, animated or constrained affected
objects are rejected. Parent constraints/animation are rejected too.
Modifiers, nonuniformly-scaled parents and custom rigging can change the visual
result: inspect the actual preview. Existing geometry/material data is unchanged.
Generator review flags are unchecked after applying/restoring sizes; inspect
positions, facing and ground contact again before re-approving/exporting.
Regenerating signs/lights replaces them and does NOT retain resize settings.
Use on the original source town scene before the normal AC export workflow.

VALIDATION
----------
Python syntax compilation: PASS.
12 deterministic Python/mocked-scene and metadata tests: PASS (source supplied).
Includes static literal extraction of Blender bl_info from the packaged source.
Tests cover metadata matching, child-to-root resolution, traffic-light sets,
non-compounding previews, restore, keep/new baseline, unrelated-object scale
preservation, hidden-root exclusion, constraint preflight, external-edit rejection,
global sign parent exclusion, tree-batch rejection and 10,000-item matching.
Mocks are NOT Blender. No real Blender UI/registration, .blend save/reload, undo,
evaluated geometry, ksEditor or Assetto Corsa export test has been performed.
Recommended first check: a separate .blend copy, a small sign collection,
Overall 1.1 > Preview > inspect > Restore; then try the full collection.

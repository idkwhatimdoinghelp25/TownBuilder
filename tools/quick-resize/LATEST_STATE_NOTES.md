# Quick Resize — Latest state notes

As of 2026-12-18; included version **0.1.1 TEST**. Sidebar: **Quick Resize**.

**Status:** Standalone matching-assembly resize TEST, newly included in this expanded distribution.

## Purpose

Captures matching visible sign/light assembly roots and previews non-compounding overall/local-axis scale changes while retaining root positions/rotations.

## Latest recorded changes

- 0.1.1 fixes literal bl_info discovery for Blender installation; resize behavior is unchanged from 0.1.
- A selected child resolves to its supported assembly root. Default Same kind matching does not mean every object in a shared collection.
- Preview always uses captured baseline scales; Restore Original and Keep Current control the captured session.

## Install and use

- Save a .blend copy. N → Quick Resize → select an actual sign/light mesh → Use Selected Item.
- Confirm Same kind / collection scope → Capture Matching Items → inspect count → Preview Sizes.
- Restore Original or Keep Current, then save the .blend yourself and re-review the generator's export approval.
- Keep or Restore BEFORE disabling/updating the add-on: disabling removes session Restore data while leaving object scales.

## Known issues and limits

- Not plate-only or individual-head resizing. Whole collection is an explicit advanced scope that may affect roads/houses if selected.
- Unknown types use name-family matching, not semantic recognition. No missing pivots/assemblies are inferred.
- Joined Tree Fix batches are rejected; individual tree positions are baked into mesh geometry. Resize original trees first.
- Shared/linked/animated/constrained/scale-locked or externally edited session objects can be refused. No generation, deletion, export or automatic save.

## Validation evidence

Historical record: 12 deterministic/mocked-scene/metadata tests passed, including 10,000-item matching. Real Blender UI/Undo/save-reload/evaluated geometry and export/game compatibility remain unverified. Declared minimum is Blender 3.6; other included tools declare 4.2.

## Distribution and provenance

Install `08_Quick_Resize_0.1.1_TEST.zip` directly; do not extract the inner ZIP. Only the outer master ZIP needs extraction.

Source record: `ashleyoddi847-ydcwm/assetto-corsa-tools/townbuilder-quick-resize:v1`. Original Python source is unchanged; this distribution adds latest-state documentation and removes only the diagnostic snapshot files listed in the root manifest. Installer ZIP hashes therefore differ from historical originals.

Historical instructions/validation inside the add-on are source records, not evidence of new testing. Current filenames, status and limits above take precedence over older release wording. No new Blender/Windows/ksEditor/Assetto Corsa runtime test is claimed.

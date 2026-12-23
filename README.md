# TownBuilder

A free **nine-tool Blender add-on suite** for generating and detailing towns/maps for **Assetto Corsa** — covering town generation, street signs, traffic lights, building fills, tree optimization, resizing, and experimental road markings.

> **Download the master bundle from [Releases](https://github.com/idkwhatimdoinghelp25/TownBuilder/releases/tag/v1.5.1-nine-tools-preview).**  
> Extract **`TownBuilder_Master_1.5.1_Nine_Tools_PREVIEW.zip`** **once**, then install the numbered inner ZIPs directly in Blender (do **not** extract those inner ZIPs).

---

## Preview status

This release packages the original seven-tool **Master V8 / Main 1.5.1** together with **Quick Resize 0.1.1** and **Road Markings 0.2.2** — nine installable add-ons total (Main plus eight companions), matching the nine TownBuilder-related Blender sidebar tabs. It is a packaging/documentation release rather than nine newly rewritten versions; the original W&B master and every Python source file remain unchanged.

> **Heads up:** Several add-ons have only synthetic or mocked validation. **Road Markings is known to produce overlapping/offset zebras and is NOT a finished paint tool.** It is included for completeness, not automatically enabled or approved. No new in-Blender or Assetto Corsa validation is claimed by publishing this repository.

---

## Included tools

| # | Tool | Version | Status |
|---|---|---|---|
| 01 | [TownBuilder Main](tools/townbuilder-main/LATEST_STATE_NOTES.md) | 1.5.1 | Preserved 0.5.6 generator with 1.5.1 wrapper/export-path hotfix; end-to-end validation incomplete. |
| 02 | [Street Sign Tool / Streetside](tools/street-sign-tool/LATEST_STATE_NOTES.md) | 0.2.2 | Whole-map validation build; visual review and PC testing required. |
| 03 | [STOP / GIVE WAY Tool](tools/stop-give-way/LATEST_STATE_NOTES.md) | 0.1.4 | Coverage-fix PC-validation candidate; position fitting unchanged. |
| 04 | [Traffic Light Tool](tools/traffic-lights/LATEST_STATE_NOTES.md) | 0.1.0 | Static traffic-light set placement; PC-validation candidate, not a working signal system. |
| 05 | [Named Buildings Gap Filler / Named Places](tools/named-places/LATEST_STATE_NOTES.md) | 0.2 TEST | Experimental additive gap-building preview with explicit batch export approval. |
| 06 | [Missing Buildings Name Fill](tools/missing-buildings/LATEST_STATE_NOTES.md) | 0.3.0 PREVIEW | Generic name-first placeholder preview; **no export-approval integration yet**. |
| 07 | [Tree Fix](tools/tree-fix/LATEST_STATE_NOTES.md) | 0.2 SCENE TEST | Current-scene simplification/batching test; replaces older FBX postprocessor workflow. |
| 08 | [Quick Resize](tools/quick-resize/LATEST_STATE_NOTES.md) | 0.1.1 TEST | Standalone matching-assembly resize test. |
| 09 | [Road Markings](tools/road-markings/LATEST_STATE_NOTES.md) | 0.2.2 PREVIEW TEST | **Known bad visual output / experimental.** Not recommended as finished road paint. |

Most tools declare **Blender 4.2+**. Quick Resize declares **3.6+**. Prior screenshots show **Blender 5.2.2 LTS**, though declared versions/screenshots do not guarantee every function works on every Blender release.

---

## Install (extract once only)

1. Save a backup copy of your `.blend` and finish any active tool session (especially **Keep** or **Restore** in Quick Resize before disabling/updating).
2. Download **`TownBuilder_Master_1.5.1_Nine_Tools_PREVIEW.zip`** from [Releases](https://github.com/idkwhatimdoinghelp25/TownBuilder/releases/tag/v1.5.1-nine-tools-preview).
3. Extract **only that outer ZIP**. Inside are nine numbered ZIPs — each is a complete Blender add-on installer.
4. In Blender: **Edit → Preferences → Add-ons → Install from Disk**, then pick the numbered ZIPs you want without extracting them. Only **Main** is required for generating towns; the rest are optional.
5. When updating, replace the same existing add-on module (not a renamed second copy) and **restart Blender** so cached helper modules don't mix. Confirm the panel version.
6. Open your generated town in **Object Mode** and check each tool's `LATEST_STATE_NOTES.md` before approving previews.

---

## Assetto Corsa export workflow

**Original generated scene → inspect/review previews → explicitly approve supported tools → Prepare AC Source Package → open `source/town.fbx` in ksEditor → inspect materials, orientation, scale, and spawn → save KN5 at that package's required path → Build Metres-Corrected Install ZIP → test in Content Manager.**

- Do **not** manually rescale intermediate FBX/KN5 files.
- Do **not** mix one package's FBX with another package's KN5 path.
- **Missing Buildings Name Fill 0.3.0** has no export-approval integration — seeing a preview does not mean it exports.
- Never approve **Road Markings** just because generation finished.

---

## Docs & source layout

- [`tools/`](tools/) — browsable source and per-tool `LATEST_STATE_NOTES.md`
- [`installers/`](installers/) — individual installable add-on ZIPs
- [`docs/WORKFLOW.md`](docs/WORKFLOW.md) — safe whole-project workflow and export boundaries
- [`docs/KNOWN_ISSUES.md`](docs/KNOWN_ISSUES.md) — unresolved problems and test limitations
- [`docs/COREWEAVE_SOURCE_INDEX.md`](docs/COREWEAVE_SOURCE_INDEX.md) — reviewed artifact versions vs. historical/reference material
- [`docs/HISTORICAL_HELPERS.md`](docs/HISTORICAL_HELPERS.md) — older diagnostics/recovery tools outside the nine
- [`docs/ATTRIBUTION_AND_LICENSING.md`](docs/ATTRIBUTION_AND_LICENSING.md) — source-data attribution and licensing boundaries
- [`docs/BUILD_VALIDATION.json`](docs/BUILD_VALIDATION.json) — packaging checks performed for this distribution

Inside the master ZIP, notes also appear under `Tool_Info/<tool-name>/LATEST_STATE_NOTES.md` alongside detailed reference docs in `reference/`.

---

## Reporting issues

Include: tool name & displayed version, Blender version, the button clicked, the exact error, and the relevant JSON report/summary (plus a close-up screenshot for placement issues). Strip credentials, personal paths, and unrelated info before posting publicly.

No game/editor binaries, map caches, imagery, credentials, or personal `.blend` files are bundled. This publication does not select a new blanket software license or grant rights to third-party data; review the attribution notes before sharing generated tracks.

---

## Support

TownBuilder stays free and open for fellow tinkerers — nobody likes paying just to build a track in peace.  
If it saved you a few hours (or even gave you a head start), you can optionally drop a tip via **[GitHub Sponsors](https://github.com/sponsors/idkwhatimdoinghelp25)**. Feedback, bug reports, and PRs are always welcome too!

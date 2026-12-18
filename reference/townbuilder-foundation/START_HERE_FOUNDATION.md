> Historical source documentation, retained for reference. For this nine-tool distribution, root installation instructions and each tool's LATEST_STATE_NOTES.md override old filenames/status claims. Not new runtime validation.

# TownBuilder0.4.7 — confirmed foundation archive

## Frozen source
This archive preserves the complete published0.4.7 script from
`ashleyoddi847-ydcwm/assetto-corsa-tools/standalone-townbuilder:v8` byte-for-byte.

Script SHA256:
`c9f9edd4849c9b7ef3507026227a6a8553336c90b58bfd002b8157604bcf8a73`

The original0.4.7 README is preserved as ORIGINAL_047_README.txt. Its pre-test
wording is historical: this status note records the subsequent user confirmation.
No fixes or portability changes are applied to this frozen script.

## User confirmation —2026-11-25,02:15 UTC
The user reported that0.4.7 works in Assetto Corsa, the colours are much better,
and the bridge is functional, calling it a solid town-foundation building tool.
This follows the shown Blender5.2.2 generation, manual ksEditor conversion and
metres-corrected install workflow. It is not exhaustive collision or map QA.
Assistant did not run Blender/ksEditor/AC and has not inspected the local binaries.
Do not infer that minimap operation, every road or every bridge was tested.

## Working foundation features
- Fresh source-based generation of terrain, roads, mapped hardstand surfaces,
  approximate buildings, roof colours and imagery-derived tree candidates.
- Improved ground/asphalt palette;6percent road/deck widening by default.
- Bank-supported profiles for neighbouring River Road spans253924790/253924791
  with separate connected approaches and dirt shoulders. Other bridges unchanged.
- Diffuse bake, conservative48000-corner mesh partitions, single material per
  final export mesh, explicit txDiffuse sidecar with zero specular.
- Recovered whole-map metres/spawn correction, new-copy packaging and guards.
- Optional minimap assets/app; app operation not specifically user-confirmed.

## How to reproduce this exact foundation
Use this complete script in Blender, N > TownBuilder0.4.7, default Kingaroy
location-26.5500,151.8340, half extent800m. Generate, Prepare AC Source Package,
open new source/town.fbx in ksEditor, check materials, save town.kn5 at generated
READ_ME_FIRST destination, Build Metres-Corrected Install ZIP, install only the
CORRECTED_*/TownBuilder_047_metres_*.zip. No separate historical patches required.
Read ORIGINAL_047_README.txt for detailed instructions and limitations.

## Personal defaults deliberately retained AS IS
This frozen version still has the original ksEditor default on D:\SteamLibrary,
the Kingaroy coordinate default and Kingaroy naming. It is the exact recovery
baseline, NOT the friend-ready portable edition. Set paths when reproducing on
another PC, or use the separately cloned0.4.8 portable edition for new projects.

## Scope / limitations
Code and documentation only. No user's .blend/.fbx/.kn5/installed map/Steam files,
source cache, screenshots or credentials included. Not a backup of map binaries.
Queensland imagery/DEM coverage only; source availability and licences apply.
No signs, working traffic lights, detailed house textures, AI/traffic/racing or
solid building/tree collision walls. Foundation is not a finished visual map.
No claim that all remaining issues are cosmetic on every future location.

## Separate continuation
0.4.8 PORTABLE is a CLONE for per-PC setup and location-based naming. Its new
workflow needs a fresh Blender/new-location test. Do not overwrite this archive
or treat the clone as already AC-confirmed merely because its parent was.

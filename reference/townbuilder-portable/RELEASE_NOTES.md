> Historical source documentation, retained for reference. For this nine-tool distribution, root installation instructions and each tool's LATEST_STATE_NOTES.md override old filenames/status claims. Not new runtime validation.

# TownBuilder 0.5.6 — Final Release Bundle

**Release date:** 25 November 2026. **Scope:** freeze and document the current
portable generator. This is not a new geometry/data-source rewrite and not a
claim that arbitrary locations produce finished, race-ready tracks.

## What is in this release

- The complete single-file `townbuilder_standalone.py` generator.
- Installation, PC setup and coordinate-input instructions in START_HERE.txt.
- A dedicated Blender → FBX → ksEditor → KN5 → corrected-ZIP walkthrough.
- Troubleshooting, scope/limitations, integrity checks and validation evidence.
- No town-specific cache pack, finished map, imagery, terrain, editor/game
  binaries, credentials, personal PC paths or generated local scenes bundled.

**Executable source SHA-256:**

```text
1f2448823b6981e60ad84177de069429aa327142b6b81525befa9ad8b6fe9358
```

This is byte-identical to the 0.5.6 independent-imagery test delivery and the
local source retained for that delivery. No last-minute changes were made to
working acquisition, geometry, materials, baking, FBX, KN5 or spawn code.
Internal identifiers, some generated notes and console messages retain older
`TEST`, `development`, `048` or `046` wording. In particular, the optional
minimap app is still called **TownBuilderMap046**. Do not rename internal
identifiers to match a marketing label.

The exact paths in each generated READ_ME_FIRST.txt remain authoritative for
that package. Its historical validation/status footer is not an up-to-date
test ledger; use this release's VALIDATION.json and the evidence below. Safety
instructions and import/scale checks still apply in full.

## Why this build is being frozen

The user reported successful map generation in their Blender at the known
Logan-area coordinates, then at another undisclosed coordinate set, on
25 November 2026. No coordinates or exact place name were supplied for the
second run, so it is recorded as a user report, not independently inspected.

The user also supplied browser screenshots showing actual Queensland aerial
exports at 256x256 and 1600x1600 pixels at the first location. Prior repeated
503s from the research environment did not establish a universal service
outage. The cause of that connection/timing difference was not established.
**This release does not replace the working Queensland provider based on those
earlier failures and makes no claim of a newly repaired network path.**

## What was tested — and by whom

### User-reported / user-shown

- Two successful generation runs with version 0.5.6, at different coordinates.
- Blender reported by the user as 5.2.2 LTS; not independently version-checked.
- Browser metadata/WMTS and actual imagery responses at the known location.
- The older 0.4.7 foundation was previously reported working in Assetto Corsa.

These are NOT a report that the user completed all 0.5.6 bake, FBX, ksEditor,
KN5, corrected-ZIP and drive stages for both new maps. Each generated track
still requires those checks.

### Assistant-side code/data checks

- Source compilation, assembly audit and prior nine inherited helper suites.
- The 0.5.6 acquisition changes preserve 0.5.5's geometry/export helper logic;
  the assembly audit records the two changed existing functions.
- Real, empty-cache OpenAerialMap discovery/range acquisition for a small
  licensed test crop, output 1600x1600, plus a network-disabled cache repeat.
- Production JPEG-adapter logic exercised with a Pillow-backed **mock Blender
  image API**. That is not execution of Blender's actual JPEG decoder.
- Range/identity/size/deadline/format checks, actual sparse-mask rejection,
  source routing/cache tests and attribution retained in a corrected ZIP
  constructed with a synthetic KN5 test fixture.

Blender, ksEditor and Assetto Corsa were not run in the assistant environment.
Regressions are helper/fixture tests, not a substitute for an end-to-end game
test. VALIDATION.json records the exact evidence used for this bundle.

## Current capability and quality limits

- Coordinate-driven downloads and per-location builds; no hardcoded tested
  town as the default source package. Location names can be overridden.
- Portable PC paths with per-Blender-user Save/Load PC Settings.
- Queensland-first imagery with an independent but sparse OpenAerialMap
  fallback. Coverage, format and rights are checked; imagery is not universal.
- Strict terrain defaults to a named source at 5 m native spacing or better
  using available Queensland/Geoscience Australia routes. Mixed-detail
  fallback is optional and OFF by default; it can be much coarser/unknown.
- Runtime sources, network, RAM and disk remain requirements. There is no
  fixed tool upper area cap, but larger areas have real costs and fixed-grid
  outputs cannot retain arbitrary detail as map area grows.
- Simplified buildings/roofs/heights, vegetation, roads and material classes.
  Not photogrammetry, surveyed geometry or complete facade reconstruction.
- Evidence-guided inferred markings, not exact surveyed road paint.
- Ground colour bake and explicit diffuse PNGs. No promise to transfer every
  Blender procedural shader property or match AC lighting.
- Export copies with material splitting, conservative corner budgets and
  unique mesh data. Manual ksEditor import checks and KN5 saving remain.
- Guarded metre/spawn normalisation into a new corrected model/ZIP.
- Optional minimap/app, still requiring the user's AC app installation check.

## Known unfinished items — not silently fixed by this release

- **Water:** no new water-geometry/classification correction was implemented.
- **Bridges:** special bank-supported logic remains specific to historical
  OSM way IDs 253924790 and 253924791. Other spans retain the older approximate
  method. No general bridge-clearance, structure or railing guarantee.
- **Buildings/trees:** scenery, not guaranteed solid collision walls. Trees
  are inferred candidates; shadows/hedges can cause misclassification.
- No complete sidewalks, kerbs, driveways, signs, traffic lights or traffic.
- No AI race line, AI opponents, lap timing gates, cameras or preview picture.
- Surface friction is a conservative starting configuration, not measurement.
- A good export does not certify topology, seams, physics, collisions or spawn.

## OpenAerialMap fallback: deliberately limited

The supported reader subset is classic TIFF, explicitly north-up EPSG:3857
metre/PixelIsArea georeferencing, uint8 RGB, tiled 256/512 JPEG or DEFLATE,
with matching internal 1-bit DEFLATE validity masks. Unsupported CRSs, BigTIFF,
missing masks, incompatible imagery or ambiguous/unsupported rights are
refused. A catalogue record alone is not proof of usable pixels.

Discovery is bounded to 3 pages x 25 records and 2 candidate attempts. Source
files are capped at 512 MiB advertised size; range blocks are 64 KiB with up
to 32 MiB / 512 requests and 120-second reader scheduling, plus a 180-second
candidate scheduling budget and a 64-RGB-tile processing cap. Blocking work
can extend beyond scheduling deadlines. These limits can reject a source;
the tool does not silently reduce detail to make it fit.

Mask guarantees concern the selected overview and required interpolation
neighbours, not every full-native-resolution source cell or survey accuracy.
The positive real reader test was about 65 m across, not a full town-sized
fallback acquisition. It does not establish fallback coverage at new towns.

## Data attribution and sharing

- OpenStreetMap contributors: ODbL.
- Microsoft Global ML Building Footprints: CDLA-Permissive-2.0.
- Queensland imagery/elevation: check the actual selected dataset's terms and
  attribution. A mosaic can contain sources with different conditions,
  including Planet imagery; public access is not blanket redistribution
  permission for every underlying image.
- Geoscience Australia terrain and accepted OpenAerialMap imagery: retain the
  source-specific attribution/licence/modification information actually used.

Preserve build source manifests. Where emitted by this source path, keep
`data/IMAGERY_SOURCE.json` and `data/IMAGERY_ATTRIBUTION.txt` in the corrected
track package. Attribution being present is not by itself proof that every
upstream licence condition has been satisfied. Check before publishing maps.
This bundle is not a grant of new third-party geographic-data rights or a
third-party SDK/game licence. No new blanket software licence is declared
by the release packaging.

## Preservation and release delivery

Older artifact versions, source downloads, map files and installed tracks are
not deleted by this release. Use the existing cache root to reuse completed
downloads. Each prepared/corrected package has a unique identifier; old tracks
can coexist. The final bundle is published as a new version in the existing
`townbuilder-portable` tool collection, with source lineage to the 0.5.6 test
artifact. SHA256SUMS.txt covers its payload; uploaded files are read back and
hash-checked before delivery is claimed.

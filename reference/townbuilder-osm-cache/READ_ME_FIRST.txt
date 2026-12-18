> Historical source documentation, retained for reference. For this nine-tool distribution, root installation instructions and each tool's LATEST_STATE_NOTES.md override old filenames/status claims. Not new runtime validation.

FRESH GC ROAD CACHE — FOR YOUR EXISTING TOWNBUILDER0.5.3

This is NOT a new script and NOT an old town map. It contains the fresh,
unmodified OpenStreetMap response fetched for your current coordinates:
28°00'39.8"S153°22'08.2"E; half extent800m / full width1600m.

HOW TO USE
1. Keep the existing0.5.3 script. In its TownBuilder panel, note the current
   Cache / output folder you used for the successful imagery download.
   Normally this is Downloads\TownBuilder; use YOUR selected folder.
2. Open this ZIP. Copy its sources folder INTO that output folder. Merge
   folders; do NOT delete or replace the existing sources folder.
   The new file must end up directly at:
   <your-output-folder>\sources\5289dab29e10f42c862ee827834dd2dfc212e480b07e7fbdc2115284e793fdae
   Not inside another GC_... folder. Leave the filename without an extension.
   If asked to overwrite an existing file, keep the existing file and report
   that conflict instead. Nothing else from your cache needs changing.
3. In Blender use the SAME coordinates, half extent800m and same output
   folder. Project nameGC is fine. Click Generate From Source Data once.
4. The road-download line should say 'using cached completed request'.
   Existing terrain/imagery caches remain available. The script may still
   attempt its normal aerial export before reaching the cached tile route,
   so the entire rerun is NOT guaranteed to take only2seconds.

WHAT WAS VERIFIED
The exact existing053 coordinate parser, rounded coordinates, bounding-box
math and query were used to derive this filename. The raw server data has
8700 elements and397 highway ways; every way's referenced nodes are present.
The actual053 js()/download() functions loaded this file successfully with
network access explicitly disabled. This is a cache handoff, not new geometry.
The next unchanged Microsoft building-footprint download also succeeded for
the area and returned528 footprint polygons during the separate preflight.
No full Blender scene build, bake, FBX, ksEditor or driving test was performed.

This response only matches this coordinate/extent/query combination.
Other places need their own downloads; the generator is not hardcoded toGC.
The original road server recovered during testing; the alternate server
timed out. This handoff bypasses the road request for this build, not every
possible service outage or later-stage geometry failure.

SOURCE / LICENSE
© OpenStreetMap contributors. Data available under ODbL1.0.
https://www.openstreetmap.org/copyright
https://opendatacommons.org/licenses/odbl/1-0/
Retain attribution and follow ODbL requirements when redistributing data or
derived databases. CACHE_MANIFEST.json records source, query, hashes and time.
No credentials, terrain, aerial photos or executable program are included.

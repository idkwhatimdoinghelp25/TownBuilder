"""Read saved map metadata without importing/registering the original engine."""
import json
import math
from . import acquisition


def read_map(scene):
    """scene supports Blender ID-property .get; no town fallback exists."""
    saved=scene.get('tb048_project')
    try:
        project=json.loads(saved) if isinstance(saved,str) else dict(saved)
    except (TypeError,ValueError) as exc:
        raise ValueError('Saved TownBuilder geographic origin is missing/invalid. Open the generated map, or restore its original map metadata; no fallback location was used.') from exc
    origin={k:project.get(k) for k in ('latitude','longitude')}
    width=scene.get('tb045_expected_width_m')
    if type(width) not in (float,int) or not math.isfinite(width):
        raise ValueError('Saved full map width is missing/invalid; no default extent was used')
    acquisition.boxes(origin,width/2)
    collection=scene.get('tb2_collection')
    output=scene.get('tb2_output')
    if not isinstance(collection,str) or not collection.strip():
        raise ValueError('Saved generated/export collection is missing')
    if not isinstance(output,str) or not output.strip():
        raise ValueError('Saved output path is missing; select a portable cache root before acquisition')
    return {'origin':origin,'half_extent_m':width/2,'collection':collection,
            'output':output,'project_label':project.get('name','Unnamed saved map')}


def identity(scene):
    saved=read_map(scene)
    # Moving a portable output/cache directory does not move the geographic map.
    return json.dumps({k:saved[k] for k in ('origin','half_extent_m','collection')},sort_keys=True)
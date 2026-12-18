"""Pure geometry planning: one source footprint, at most one new shell. No bpy."""
from collections import Counter
import math
import re
from . import core, matching, presentation

OWNER = 'TownBuilderMissingBuildings-0.1'
VERSION = '0.3.0'
OVERLAP_EPS_M2 = 1e-5
MAX_COMPARISONS = 4_000_000


def height_for(tags, default_height=3.0):
    if type(default_height) not in (float, int) or not math.isfinite(default_height) or not 2 <= default_height <= 30:
        raise ValueError('Estimated default height must be 2–30 metres')
    text = str(tags.get('height', '')).strip().lower()
    match = re.fullmatch(r'(\d+(?:\.\d+)?)\s*(m|metres|meters|ft|feet|\x27)?', text)
    if match:
        value = float(match[1]) * (0.3048 if match[2] in ('ft', 'feet', "'") else 1)
        if 2 <= value <= 100:
            return value, 'OSM mapped height; not independently verified'
    try:
        levels = float(tags.get('building:levels', ''))
        if math.isfinite(levels) and 1 <= levels <= 33:
            return 3 * levels, 'OSM mapped levels × assumed 3 m; estimated height'
    except (ValueError, TypeError):
        pass
    return float(default_height), 'User-adjustable default; estimated height, not surveyed'


def shape_points(shape):
    return [p for polygon in shape['polygons'] for ring in [polygon['outer']] + polygon['holes'] for p in ring]


def pair_overlap(a, b):
    return matching.bounds_overlap(matching.bounds(a), matching.bounds(b)) and matching.intersection(a, b) > OVERLAP_EPS_M2


def plan(records, config, existing, unsupported=(), default_height=3.0):
    """Existing: name -> {footprint,...}; unsupported: {object,bounds}.

    Unsupported buildings conservatively block their XY boxes (never grant a
    false match). True polygon intersections decide supported-building overlap.
    No business-point boxes or neighbour snaps are generated.
    """
    height_for({}, default_height)
    origin, radius = config['origin'], config['half_extent_m']
    inventory = core.inventory(records, origin, radius)
    shapes = inventory['building_footprints']
    if len(shapes) * (len(shapes) + len(existing) + len(unsupported)) > MAX_COMPARISONS:
        raise ValueError('Map too complex for this bounded preview; no additions made')
    source_records = {core.source_id(record): record for record in records.values()}
    associated = {}
    for place in inventory['places']:
        if place['association'] in ('named_source_footprint', 'point_inside_source_building'):
            for bid in place['source_buildings']:
                associated.setdefault(bid, []).append({'id': place['id'], 'name': place['name'],
                    'association': place['association'], 'lifecycle': place['lifecycle']})
    entries = []
    for sid, shape in sorted(shapes.items()):
        tags = source_records[sid]['tags']
        entry = {'source_id': sid, 'shape': shape, 'source_tags': tags,
                 'associated_places': associated.get(sid, []), 'overlaps': [],
                 'status': 'candidate_missing_footprint', 'export_approved': False,
                 'identity': 'Mapped footprint and place associations, not verified tenancy or appearance'}
        entries.append(entry)
        points = shape_points(shape)
        if any(abs(value) >= radius - 1e-5 for point in points for value in point):
            entry['status'] = 'boundary_crossing_review'
            continue
        if core.lifecycle(tags) != 'mapped_current_unverified' or tags.get('building') in (
                'construction', 'proposed', 'ruins', 'demolished', 'roof') or tags.get('location') == 'underground':
            entry['status'] = 'lifecycle_or_nonstandard_building_review'
            continue
        # V0.1 intentionally does NOT fill courtyards or bridge separate outers.
        if len(shape['polygons']) != 1 or shape['polygons'][0]['holes']:
            entry['status'] = 'complex_footprint_review'
            continue
        if matching.area(shape) < 2:
            entry['status'] = 'tiny_footprint_review'
            continue
        box = matching.bounds(shape)
        try:
            for name, building in existing.items():
                if matching.bounds_overlap(box, matching.bounds(building['footprint'])):
                    score = matching.similarity(shape, building['footprint'])
                    if score['intersection_m2'] > OVERLAP_EPS_M2:
                        entry['overlaps'].append({'object': name, **score})
            if entry['overlaps']:
                entry['status'] = ('existing_building_covered' if any(
                    score['source_coverage'] >= .90 for score in entry['overlaps']) else 'partial_scene_overlap_review')
                continue
            blockers = [item['object'] for item in unsupported if item.get('bounds') is None or
                        matching.bounds_overlap(box, item['bounds'])]
            if blockers:
                entry.update(status='unsupported_scene_object_review', blockers=blockers)
                continue
            rivals = [other for other, footprint in shapes.items() if other != sid and pair_overlap(shape, footprint)]
            if rivals:
                entry.update(status='overlapping_source_footprints_review', source_rivals=rivals)
                continue
            entry['height_m'], entry['height_basis'] = height_for(tags, default_height)
            entry['anchor_xy'], entry['anchor_basis'] = presentation.anchor(shape)
            # Force a validated concave triangulation now, before any scene write.
            matching.triangulate(shape['polygons'][0]['outer'])
        except (ValueError, RuntimeError) as exc:
            entry.update(status='geometry_comparison_review', error=str(exc))
    associated_ids = {p['id'] for entry in entries for p in entry['associated_places']}
    unassociated = [{'id': p['id'], 'name': p['name'], 'association': p['association'],
                    'tags': p['tags'], 'reason': 'No unique indoor source-footprint association; no building invented'}
                   for p in inventory['places'] if p['id'] not in associated_ids]
    report = {'tool': OWNER, 'version': VERSION, 'map': config, 'buildings': entries,
              'unassociated_places': unassociated, 'unresolved_places': inventory['unresolved_geometry'],
              'source_geometry_errors': inventory['geometry_errors'], 'unsupported_scene_objects': list(unsupported),
              'source_coverage': inventory['source_coverage'], 'export_approved': False,
              'limitations': ['OSM footprints only in v0.1; no Microsoft-footprint acquisition',
                'No footprint means no invented building, even with a valid business point',
                'No reconstruction of facades, roof forms, signs, entrances or tenancy boundaries',
                'No claim of current real-world completeness; no Google imagery traced or downloaded']}
    recount(report)
    return report


def recount(report):
    report['counts'] = dict(sorted(Counter(e['status'] for e in report['buildings']).items()))
    report['counts']['unassociated_named_places'] = len(report['unassociated_places'])


def prism(ring, ground_z, height):
    """Flat-roof massing with bottom at lowest sampled ground, top over highest.

    An embedding skirt avoids hovering on slopes. Not fitted architecture.
    """
    ring = list(ring)
    core.validate_ring(ring)
    if len(ground_z) != len(ring) + 1 or any(type(z) not in (int, float) or not math.isfinite(z) for z in ground_z):
        raise ValueError('Every vertex and interior anchor needs a terrain hit; no guessed ground')
    if not 2 <= height <= 100 or not math.isfinite(height):
        raise ValueError('Invalid shell height')
    if max(ground_z) - min(ground_z) > 5:
        raise ValueError('More than 5 m terrain relief across footprint; manual review required')
    if core.signed_area(ring) < 0:
        ring.reverse()
    count = len(ring)
    bottom, top = min(ground_z) - .2, max(ground_z) + height
    vertices = [(x, y, bottom) for x, y in ring] + [(x, y, top) for x, y in ring]
    index = {tuple(point): i for i, point in enumerate(ring)}
    roof = [tuple(index[tuple(point)] + count for point in triangle) for triangle in matching.triangulate(ring)]
    walls = [(i, (i + 1) % count, (i + 1) % count + count, i + count) for i in range(count)]
    bottom_faces = [tuple(i - count for i in reversed(face)) for face in roof]
    return vertices, walls + roof + bottom_faces